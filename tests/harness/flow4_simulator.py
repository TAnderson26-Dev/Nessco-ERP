"""Offline executor for the Flow 4 workflow definition.

Implements the Logic Apps action types and WDL functions that Flow 4 uses, with mocked
SharePoint and OneDrive connectors. It is a contract harness, not a Power Automate runtime:
it proves that every generated expression evaluates against realistic data and produces
the report document, snapshot, and baseline.
"""
import base64
import copy
import datetime as dt
import json
import re
from decimal import ROUND_HALF_EVEN, ROUND_HALF_UP, Decimal, localcontext
from zoneinfo import ZoneInfo

EPOCH = dt.datetime(1, 1, 1, tzinfo=dt.timezone.utc)
ZONES = {"Central Standard Time": "America/Chicago", "UTC": "UTC"}


class ActionFailed(Exception):
    pass


SITE_PREFIX = "/sites/HoustonOperationsERP/"


def library_path(path):
    """Server-relative or dataset-relative SharePoint path -> 'ERP Reports/...'."""
    path = path[len(SITE_PREFIX):] if path.startswith(SITE_PREFIX) else path.lstrip("/")
    return path.rstrip("/")


def parents(path):
    parts = path.split("/")[:-1]
    return {"/".join(parts[:i]) for i in range(1, len(parts) + 1)}


def sp_unquote(text):
    return text.replace("''", "'")


def parse_time(value):
    if isinstance(value, dt.datetime):
        return value
    text = str(value)
    if re.fullmatch(r"\d{4}-\d{2}-\d{2}", text):
        text += "T00:00:00Z"
    stamp = dt.datetime.fromisoformat(text.replace("Z", "+00:00"))
    return stamp if stamp.tzinfo else stamp.replace(tzinfo=dt.timezone.utc)


def format_time(stamp, fmt=None):
    if fmt is None:
        return stamp.astimezone(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.%f0Z")
    tokens = {"yyyy": "%Y", "MMM": "%b", "MM": "%m", "dd": "%d", "HH": "%H", "mm": "%M", "ss": "%S"}
    out, i = "", 0
    while i < len(fmt):
        for token, code in tokens.items():
            if fmt.startswith(token, i):
                out += stamp.strftime(code)
                i += len(token)
                break
        else:
            out += fmt[i]
            i += 1
    return out


def format_number(value, fmt):
    with localcontext() as context:
        context.prec = 60
        return _format_number(Decimal(str(value)), fmt)


def _format_number(value, fmt):
    if fmt in ("N0", "N2"):
        places = int(fmt[1])
        return f"{value.quantize(Decimal(1).scaleb(-places), ROUND_HALF_UP):,.{places}f}"
    if re.fullmatch(r"0{2,}", fmt):
        return f"{value.quantize(Decimal(1), ROUND_HALF_UP):0{len(fmt)}.0f}"
    if re.fullmatch(r"0(\.0+)?", fmt):
        places = len(fmt) - 2 if "." in fmt else 0
        return f"{value.quantize(Decimal(1).scaleb(-places), ROUND_HALF_UP):.{places}f}"
    if re.fullmatch(r"(#,##)?0\.#+", fmt):
        places = len(fmt.split(".")[1])
        text = f"{value.quantize(Decimal(1).scaleb(-places), ROUND_HALF_EVEN):{',' if fmt.startswith('#') else ''}.{places}f}"
        return text.rstrip("0").rstrip(".")
    raise ActionFailed(f"Unsupported number format {fmt}")


def to_string(value):
    if value is None:
        return ""
    if isinstance(value, bool):
        return "True" if value else "False"
    if isinstance(value, float) and value.is_integer():
        return str(int(value))
    if isinstance(value, (dict, list)):
        return json.dumps(value, separators=(",", ":"))
    return str(value)


def wdl_equals(a, b):
    if isinstance(a, bool) or isinstance(b, bool):
        return a is b
    if isinstance(a, (int, float)) and isinstance(b, (int, float)):
        return a == b
    return a == b


def distinct(values):
    out = []
    for value in values:
        if not any(wdl_equals(value, seen) and type(value) is type(seen) for seen in out):
            out.append(value)
    return out


def number(value):
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise ActionFailed(f"Expected number, got {value!r}")
    return value


def wdl_int(value):
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return int(value)
    try:
        return int(str(value))
    except ValueError as exc:
        raise ActionFailed(f"int() could not convert {value!r}") from exc


def wdl_substring(text, start, length=None):
    """Power Automate rejects any range outside the string."""
    start = wdl_int(start)
    length = len(text) - start if length is None else wdl_int(length)
    if start < 0 or length < 0 or start + length > len(text):
        raise ValueError(f"substring range {start}+{length} outside length {len(text)}")
    return text[start:start + length]


def wdl_json(value):
    if not isinstance(value, str):
        return value
    try:
        return json.loads(value)
    except ValueError as exc:
        raise ActionFailed(f"json() The provided value '{value}' cannot be parsed") from exc


def compare(a, b):
    if isinstance(a, str) and isinstance(b, str):
        return (a > b) - (a < b)
    return (number(a) > number(b)) - (number(a) < number(b))


def xpath_sum(document, path):
    match = re.fullmatch(r"sum\(/root/row/(\w+)\)", path)
    if not match or not isinstance(document, dict) or "xml" not in document:
        raise ActionFailed(f"Unsupported xpath {path}")
    rows = document["xml"]["root"]["row"]
    rows = rows if isinstance(rows, list) else [rows]
    return sum(float(r[match.group(1)]) for r in rows)


class Expression:
    def __init__(self, text):
        self.tokens = re.findall(r"'(?:[^']|'')*'|[A-Za-z_$][\w$]*|-?\d+(?:\.\d+)?|[^\s]", text)
        self.pos = 0

    def pop(self, expected=None):
        token = self.tokens[self.pos]
        self.pos += 1
        if expected is not None and token != expected:
            raise ActionFailed(f"Expected {expected}, got {token}")
        return token

    def parse(self):
        token = self.pop()
        if token.startswith("'"):
            node = ("lit", token[1:-1].replace("''", "'"))
        elif token in ("true", "false", "null"):
            node = ("lit", {"true": True, "false": False, "null": None}[token])
        elif re.fullmatch(r"-?\d+", token):
            node = ("lit", int(token))
        elif re.fullmatch(r"-?\d+\.\d+", token):
            node = ("lit", float(token))
        else:
            self.pop("(")
            args = []
            if self.tokens[self.pos] != ")":
                while True:
                    args.append(self.parse())
                    if self.tokens[self.pos] != ",":
                        break
                    self.pop(",")
            self.pop(")")
            node = ("call", token, args)
        while self.pos < len(self.tokens) and self.tokens[self.pos] in ("?", "["):
            safe = self.tokens[self.pos] == "?"
            if safe:
                self.pop("?")
            self.pop("[")
            key = self.parse()
            self.pop("]")
            node = ("prop", node, key, safe)
        return node

    def complete(self):
        node = self.parse()
        if self.pos != len(self.tokens):
            raise ActionFailed(f"Trailing tokens {self.tokens[self.pos:]}")
        return node


class Simulator:
    def __init__(self, definition, lists, files=None, folders=None, now="2026-10-16T16:28:20Z", run="08584094387858153312"):
        self.definition = definition
        self.lists = lists
        # SharePoint files keyed by library path ("ERP Reports/<folder>/<name>"); folders must exist.
        self.files = dict(files or {})
        self.folders = {"ERP Reports"} | {f for path in self.files for f in parents(path)}
        self.folders |= set(folders or ())
        self.staged = {}
        self.recycled = []
        self.now = parse_time(now)
        self.run_name = run
        self.variables = {}
        self.results = {}
        self.items = {}
        self.item_stack = []
        self.writes = []
        self.failed = []

    # ---- expressions -------------------------------------------------
    def evaluate(self, value):
        if isinstance(value, dict):
            return {k: self.evaluate(v) for k, v in value.items()}
        if isinstance(value, list):
            return [self.evaluate(v) for v in value]
        if not isinstance(value, str):
            return value
        if value.startswith("@@"):
            return value[1:]
        if value.startswith("@") and not value.startswith("@{"):
            return self.expr(value[1:])
        if "@{" in value:
            return re.sub(r"@\{(.*?)\}", lambda m: to_string(self.expr(m.group(1))), value)
        return value

    def expr(self, text):
        return self.visit(Expression(text).complete())

    def visit(self, node):
        kind = node[0]
        if kind == "lit":
            return node[1]
        if kind == "prop":
            obj, key = self.visit(node[1]), self.visit(node[2])
            if self.STRICT_PROPERTIES:
                return self.strict_property(obj, key, node[3])
            if isinstance(obj, dict):
                return obj.get(key)
            if isinstance(obj, list) and isinstance(key, int):
                return obj[key] if 0 <= key < len(obj) else None
            return None
        name, args = node[1], node[2]
        if name == "if":
            # WDL evaluates both branches; mirror that so unsafe branches fail here too.
            cond, yes, no = (self.visit(a) for a in args)
            return yes if cond else no
        return self.call(name, [self.visit(a) for a in args])

    # Power Automate: x['k'] fails when x is null, not a container, or lacks k;
    # x?['k'] yields null for a null x or missing k. Array indexes must be in range.
    STRICT_PROPERTIES = False

    @staticmethod
    def strict_property(obj, key, safe):
        if obj is None:
            if safe:
                return None
            raise ActionFailed(f"Cannot select property {key!r} of null (use ?[ ])")
        if isinstance(obj, dict):
            if key in obj:
                return obj[key]
            if safe:
                return None
            raise ActionFailed(f"Property {key!r} doesn't exist; available: {sorted(obj)[:12]}")
        if isinstance(obj, list) and isinstance(key, int) and not isinstance(key, bool):
            if 0 <= key < len(obj):
                return obj[key]
            raise ActionFailed(f"Array index {key} out of range (length {len(obj)})")
        raise ActionFailed(f"Cannot select {key!r} from {type(obj).__name__}")

    def call(self, name, v):
        r = self.results
        f = {
            "variables": lambda k: self.variables[k],
            "outputs": lambda k: r[k]["outputs"], "body": lambda k: r[k]["body"],
            "items": lambda k: self.items[k], "item": lambda: self.item_stack[-1],
            "parameters": lambda k: {},
            "workflow": lambda: {"run": {"name": self.run_name}},
            "utcNow": lambda: format_time(self.now),
            "concat": lambda *a: "".join(to_string(x) for x in a),
            "string": to_string, "int": wdl_int,
            "float": lambda x: float(str(x)),
            "json": wdl_json,
            "length": lambda x: len(x), "empty": lambda x: x is None or len(x) == 0,
            "equals": wdl_equals, "not": lambda x: not x,
            "and": lambda *a: all(a), "or": lambda *a: any(a),
            "greater": lambda a, b: compare(a, b) > 0, "less": lambda a, b: compare(a, b) < 0,
            "greaterOrEquals": lambda a, b: compare(a, b) >= 0,
            "contains": lambda a, b: (b in a) if a is not None else False,
            "coalesce": lambda *a: next((x for x in a if x is not None), None),
            "createArray": lambda *a: list(a),
            "union": lambda a, b: distinct(list(a) + list(b)) if isinstance(a, list) else {**a, **b},
            "sort": lambda a, k=None: sorted(a, key=(lambda x: x[k]) if k else None),
            "reverse": lambda a: list(reversed(a)),
            "take": lambda a, n: a[:max(0, n)],
            "last": lambda a: a[-1] if a else None,
            "first": lambda a: a[0] if a else None,
            "join": lambda a, s: s.join(to_string(x) for x in a),
            "split": lambda s, d: s.split(d),
            "replace": lambda s, a, b: s.replace(a, b),
            "toLower": lambda s: s.lower(),
            "startsWith": lambda s, p: s.startswith(p),
            "max": lambda *a: max(number(x) for x in a), "min": lambda *a: min(number(x) for x in a),
            "add": lambda a, b: number(a) + number(b), "sub": lambda a, b: number(a) - number(b),
            "mul": lambda a, b: number(a) * number(b),
            "div": lambda a, b: (number(a) // number(b) if isinstance(a, int) and isinstance(b, int)
                                 else number(a) / number(b)),
            "setProperty": lambda o, k, x: {**o, k: x},
            "removeProperty": lambda o, k: {key: x for key, x in o.items() if key != k},
            "formatNumber": lambda x, fmt, loc="en-US": format_number(number(x), fmt),
            "formatDateTime": lambda t, fmt=None: format_time(parse_time(t), fmt),
            "convertFromUtc": lambda t, tz, fmt=None: format_time(
                parse_time(t).astimezone(ZoneInfo(ZONES[tz])), fmt),
            "addHours": lambda t, h: format_time(parse_time(t) + dt.timedelta(hours=h)),
            "addDays": lambda t, n, fmt=None: format_time(parse_time(t) + dt.timedelta(days=wdl_int(n)), fmt),
            "dayOfWeek": lambda t: (parse_time(t).weekday() + 1) % 7,
            "dayOfYear": lambda t: parse_time(t).timetuple().tm_yday,
            "mod": lambda a, b: number(a) % number(b) if number(a) >= 0 else -(-number(a) % number(b)),
            "ticks": lambda t: (parse_time(t) - EPOCH) // dt.timedelta(microseconds=1) * 10,
            "xml": lambda o: {"xml": o}, "xpath": xpath_sum,
            "base64ToString": lambda s: base64.b64decode(s).decode("utf-8"),
            "indexOf": lambda s, x: s.lower().find(x.lower()),
            "lastIndexOf": lambda s, x: s.lower().rfind(x.lower()),
            "substring": wdl_substring,
            "skip": lambda a, n: a[max(0, n):],
        }
        if name not in f:
            raise ActionFailed(f"Unsupported function {name}")
        try:
            return f[name](*v)
        except ActionFailed:
            raise
        except Exception as exc:
            raise ActionFailed(f"{name}{tuple(v)!r:.200}: {exc}") from exc

    def with_item(self, item, func):
        self.item_stack.append(item)
        try:
            return func()
        finally:
            self.item_stack.pop()

    # ---- connectors --------------------------------------------------
    def connector(self, name, inputs):
        op = inputs["host"]["operationId"]
        params = self.evaluate(inputs["parameters"])
        if op == "HttpRequest":
            uri, method = params["parameters/uri"], params["parameters/method"]
            if method == "POST":
                return self.sharepoint_post(name, uri, params.get("parameters/body"))
            if uri.startswith("_api/web/lists?"):
                return {"value": [{"Title": t} for t in self.lists]}
            if "/Files?" in uri or "/Folders?" in uri:
                folder = self.folder_arg(uri, "GetFolderByServerRelativeUrl")
                if folder not in self.folders:
                    raise ActionFailed(f"404 folder not found: {folder}")
                found = sp_unquote(re.search(r"Name eq '((?:[^']|'')+)'", uri).group(1))
                pool = self.files if "/Files?" in uri else self.folders
                return {"value": [{"Name": found}] if f"{folder}/{found}" in pool else []}
            title = re.search(r"getbytitle\('([^']+)'\)", uri).group(1)
            rows = self.lists[title]
            if uri.endswith("$top=5000") and "/fields" in uri:
                names = {"ID"} | {k for row in rows for k in row} | self.field_names(title)
                return {"value": [{"InternalName": n} for n in sorted(names - {"Id"})]}
            cursor = int(re.search(r"Id gt (\d+)", uri).group(1))
            page = [r for r in sorted(rows, key=lambda r: r["Id"]) if r["Id"] > cursor][:1000]
            return {"value": copy.deepcopy(page)}
        if op == "GetFileContentByPath":
            path = library_path(params["path"])
            if path not in self.files:
                raise ActionFailed(f"404 file not found: {path}")
            return {"$content": base64.b64encode(self.files[path].encode()).decode()}
        if op == "CreateFile" and inputs["host"]["connectionName"].endswith("onedriveforbusiness"):
            target = params["name"]
            self.staged[target] = params["body"]
            self.writes.append((name, target))
            return {"Id": "staged:" + target}
        if op == "CreateFile":
            folder = library_path(params["folderPath"])
            if folder not in self.folders:
                raise ActionFailed(f"404 folder not found: {folder}")
            path = f"{folder}/{params['name']}"
            if path in self.files:
                raise ActionFailed(f"File already exists: {path}")
            self.files[path] = params["body"]
            self.writes.append((name, path))
            return {"Id": path}
        if op == "ConvertFile":
            source = params["id"].split(":", 1)[1]
            self.converted = self.staged[source]
            return {"$content-type": "application/pdf", "$content": "JVBERi0xLjQK"}
        raise ActionFailed(f"Unsupported connector operation {op}")

    @staticmethod
    def folder_arg(uri, function):
        return library_path(sp_unquote(re.search(function + r"\('((?:[^']|'')+)'\)", uri).group(1)))

    def sharepoint_post(self, name, uri, body):
        if uri.startswith("_api/web/folders/add("):
            folder = library_path(sp_unquote(re.search(r"add\('((?:[^']|'')+)'\)", uri).group(1)))
            if folder.rsplit("/", 1)[0] not in self.folders or folder in self.folders:
                raise ActionFailed(f"Cannot create folder: {folder}")
            self.folders.add(folder)
            self.writes.append((name, folder + "/"))
            return {}
        if "/Files/add(" in uri:
            folder = self.folder_arg(uri, "GetFolderByServerRelativeUrl")
            if folder not in self.folders or "overwrite=true" not in uri:
                raise ActionFailed(f"Cannot add file in {folder}")
            path = folder + "/" + sp_unquote(re.search(r"add\(url='((?:[^']|'')+)'", uri).group(1))
            self.files[path] = body
            self.writes.append((name, path))
            return {}
        source = self.folder_arg(uri, "GetFileByServerRelativeUrl")
        if source not in self.files:
            raise ActionFailed(f"404 file not found: {source}")
        if uri.endswith("/recycle()"):
            self.recycled.append((source, self.files.pop(source)))
            self.writes.append((name, source))
            return {}
        move = re.search(r"/moveto\(newurl='((?:[^']|'')+)',flags=1\)$", uri)
        if move:
            target = library_path(sp_unquote(move.group(1)))
            if target.rsplit("/", 1)[0] not in self.folders or target in self.files:
                raise ActionFailed(f"Cannot move to {target}")
            self.files[target] = self.files.pop(source)
            self.writes.append((name, target))
            return {}
        raise ActionFailed(f"Unsupported SharePoint POST {uri}")

    def field_names(self, title):
        return getattr(self, "declared_fields", {}).get(title, set())

    # ---- actions -----------------------------------------------------
    def run_group(self, actions):
        pending = dict(actions)
        status = {}
        while pending:
            ready = [n for n, a in pending.items() if all(d in status for d in a.get("runAfter", {}))]
            if not ready:
                raise RuntimeError(f"Unresolvable runAfter: {sorted(pending)}")
            for name in ready:
                action = pending.pop(name)
                allowed = all(status[d] in s for d, s in action.get("runAfter", {}).items())
                status[name] = self.run_action(name, action) if allowed else "Skipped"
        return "Failed" if "Failed" in status.values() else "Succeeded"

    def run_action(self, name, action):
        kind = action["type"]
        inputs = action.get("inputs")
        try:
            if kind in ("Scope", "If", "Foreach", "Until"):
                outcome = getattr(self, "run_" + kind.lower())(name, action)
                self.results[name] = {"outputs": None, "body": None, "status": outcome}
                if outcome == "Failed":
                    self.failed.append(name)
                return outcome
            outputs = body = None
            if kind == "InitializeVariable":
                var = inputs["variables"][0]
                self.variables[var["name"]] = self.evaluate(copy.deepcopy(var["value"]))
            elif kind == "SetVariable":
                self.variables[inputs["name"]] = self.evaluate(inputs["value"])
            elif kind == "AppendToArrayVariable":
                self.variables[inputs["name"]].append(self.evaluate(inputs["value"]))
            elif kind == "AppendToStringVariable":
                self.variables[inputs["name"]] += to_string(self.evaluate(inputs["value"]))
            elif kind == "Compose":
                outputs = body = self.evaluate(inputs)
            elif kind == "Query":
                rows = self.evaluate(inputs["from"])
                body = [r for r in rows if self.with_item(r, lambda: self.evaluate(inputs["where"]))]
                outputs = body
            elif kind == "Select":
                rows = self.evaluate(inputs["from"])
                body = [self.with_item(r, lambda: self.evaluate(inputs["select"])) for r in rows]
                outputs = body
            elif kind == "ParseJson":
                outputs = body = self.evaluate(inputs["content"])
            elif kind == "OpenApiConnection":
                outputs = body = self.connector(name, inputs)
            elif kind == "Wait":
                pass
            elif kind == "Terminate":
                self.terminated = self.evaluate(inputs)
            else:
                raise ActionFailed(f"Unsupported action type {kind}")
            self.results[name] = {"outputs": outputs, "body": body, "status": "Succeeded"}
            return "Succeeded"
        except ActionFailed as exc:
            self.results[name] = {"outputs": None, "body": None, "status": "Failed", "error": str(exc)}
            self.failed.append(f"{name}: {exc}")
            return "Failed"

    def run_scope(self, name, action):
        return self.run_group(action["actions"])

    def run_if(self, name, action):
        branch = action["actions"] if self.evaluate(action["expression"]) else action["else"]["actions"]
        return self.run_group(branch)

    def run_foreach(self, name, action):
        outcome = "Succeeded"
        for item in self.evaluate(action["foreach"]):
            self.items[name] = item
            if self.run_group(action["actions"]) == "Failed":
                outcome = "Failed"
        return outcome

    def run_until(self, name, action):
        for _ in range(action["limit"]["count"]):
            if self.run_group(action["actions"]) == "Failed":
                return "Failed"
            if self.evaluate(action["expression"]):
                return "Succeeded"
        return "Succeeded"

    def run(self):
        self.terminated = None
        self.run_group(self.definition["actions"])
        return self
