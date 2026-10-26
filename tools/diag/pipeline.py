"""Whole-system pipeline map: intakes -> processors -> routers -> list logic.

Built offline from flow packages (and the schema baseline). For every flow it records what
triggers it, which lists/libraries it reads and writes (resolving GUIDs, getbytitle titles,
Compose-built request bodies and Source_Contract style references), which fields it writes,
filters on and uses, and its routing decisions. Across flows it derives the hand-offs
(flow A writes list L, flow B is triggered by or reads L) and list-logic findings.

Everything here is DERIVED from repository packages; it describes what the built flows would
do, not what the tenant did.
"""

from __future__ import annotations

import collections
import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import DIAGNOSTIC_SCHEMA_VERSION, ENGINE_VERSION
from .flowpkg import Action, Flow, load_package, is_expression, iter_strings
from .manifest import WRITE_METHODS, WRITE_OPERATIONS, load_components, match_component

ROOT = Path(__file__).resolve().parents[2]
RELEASES = ROOT / "packages" / "releases"
DEFAULT_BASELINE = Path(__file__).parent / "registry" / "schema_baseline_20261020.json"
ERP_SITE = "HoustonOperationsERP"

GUID = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
URI_GUID_RE = re.compile(r"lists\(guid'+(" + GUID + r")'+\)", re.IGNORECASE)
URI_TITLE_RE = re.compile(r"getbytitle\('+([^'@{}]+?)'+\)", re.IGNORECASE)
URI_REF_RE = re.compile(r"lists\(guid'+(?:@\{|\s*,\s*)?outputs\('([^']+)'\)\?\['id'\]", re.IGNORECASE)
LISTS_PATH_RE = re.compile(r"/Lists/([^/'\"?@{}]+)")
SITE_RE = re.compile(r"/sites/([A-Za-z0-9_\-]+)", re.IGNORECASE)
WHOLE_REF_RE = re.compile(r"(?:outputs|body)\('([^']+)'\)(?:\?\['inputs'\])?(?!\?\[)")
SELECT_RE = re.compile(r"\$select=([^&'\"]+)", re.IGNORECASE)
FILTER_URI_RE = re.compile(r"\$filter=([^&\"]+)", re.IGNORECASE)
FILTER_FIELD_RE = re.compile(r"([A-Za-z_][A-Za-z0-9_]*)(?:/[A-Za-z0-9_]+)?\s+(?:eq|ne|gt|ge|lt|le)\s", re.IGNORECASE)
FILTER_FUNC_FIELD_RE = re.compile(r"(?:startswith|substringof)\(\s*(?:'[^']*'\s*,\s*)?([A-Za-z_][A-Za-z0-9_]*)",
                                  re.IGNORECASE)
SERVER_REL_RE = re.compile(r"(?:GetFolderByServerRelative|GetFileByServerRelative)(?:Url|Path)\(", re.IGNORECASE)
DYNAMIC_LIST_RE = re.compile(r"(?:lists\(guid|getbytitle\()'+(?:@\{|\s*,\s*)?(?:body|outputs|items)\('([^']+)'\)((?:\?\['[^']+'\])+)",
                             re.IGNORECASE)
ITEM_URI_RE = re.compile(r"/items\b|/items\(", re.IGNORECASE)
WEB_RE = re.compile(r"_api/(?:web|site)(?:/|\?|$)", re.IGNORECASE)
LOOKUP_TYPES = {"Lookup", "LookupMulti", "User", "UserMulti"}
JSON_KEY_RE = re.compile(r"[\"']([A-Za-z_][A-Za-z0-9_]*)[\"']\s*:")
PROP_CHAIN_RE = re.compile(r"(?:body|outputs|items)\('([^']+)'\)((?:\?\['[^']+'\])+)")
FIRST_VALUE_RE = re.compile(r"first\(body\('([^']+)'\)\?\['value'\]\)((?:\?\['[^']+'\])+)")
KEY_RE = re.compile(r"\?\['([^']+)'\]")
LITERAL_RE = re.compile(r"'((?:[^']|'')*)'")
WRAPPER_KEYS = {"value", "d", "body", "results", "$content", "$content-type", "statusCode", "headers"}
NOT_FIELDS = {"__metadata", "__next", "type", "odata.type", "formValues", "bNewDocumentUpdate", "listItemCreateInfo",
              "FolderPath", "DecodedUrl", "UnderlyingObjectType", "FieldName", "FieldValue", "parameters",
              "inputs", "Title_Template"}
# Fields every SharePoint item has; never reported as "consumed but not produced".
SYSTEM_FIELDS = {"ID", "Id", "Title", "Created", "Modified", "Author", "Editor", "FileLeafRef", "FileRef",
                 "FSObjType", "File", "Folder", "GUID", "UniqueId", "ContentType", "ContentTypeId", "Attachments",
                 "FileDirRef", "ServerRedirectedEmbedUrl", "OData__UIVersionString", "EncodedAbsUrl",
                 "__metadata", "ETag", "Etag", "etag", "odata.etag", "Name", "Size", "Length", "TimeLastModified"}
FILE_OPS = {"CreateFile": True, "UpdateFile": True, "DeleteFile": True, "CopyFileAsync": True,
            "MoveFileAsync": True, "CreateFolder": True, "GetFileContentByPath": False,
            "GetFileMetadataByPath": False, "GetFileContent": False, "GetFileMetadata": False,
            "ListFolder": False, "ListRootFolder": False}
PATH_PARAMS = ("path", "folderPath", "parameters/destinationFolderPath", "parameters/folderPath", "file")


# ---------------------------------------------------------------- baseline

def load_lists(baseline_path: str | Path | None = DEFAULT_BASELINE) -> dict[str, dict[str, Any]]:
    """GUID (lowercase) -> {title, fields{internal: attrs}} from a schema baseline (schema only)."""
    if not baseline_path or not Path(baseline_path).exists():
        return {}
    data = json.loads(Path(baseline_path).read_text(encoding="utf-8-sig"))
    return {gid.lower(): {"title": entry.get("meta", {}).get("Title"), "fields": entry.get("fields", {}),
                          "entity": entry.get("meta", {}).get("EntityTypeName")}
            for gid, entry in data.get("lists", {}).items()}


# ---------------------------------------------------------------- per-action extraction

def _compose_literal(flow_index: dict[str, Action], name: str) -> Any:
    action = flow_index.get(name)
    if action is None or action.type != "Compose":
        return None
    return action.raw.get("inputs")


def _resolve_body(value: Any, index: dict[str, Action], depth: int = 0) -> list[Any]:
    """Expand a request body into the Compose structures it is built from.

    Only whole-output references (outputs('X') or outputs('X')?['inputs']) are followed, so a body that
    merely reads a property of a contract object does not inherit that object's keys as fields.
    """
    out = [value]
    if depth >= 3 or not isinstance(value, str):
        return out
    for name in WHOLE_REF_RE.findall(value):
        lit = _compose_literal(index, name)
        if isinstance(lit, (dict, list)) or (isinstance(lit, str) and not lit.startswith("@")):
            out.extend(_resolve_body(lit, index, depth + 1))
    return out


def _body_fields(parts: list[Any]) -> tuple[dict[str, Any], list[str]]:
    """({field: value expression}, list names from listItemCreateInfo/DecodedUrl) from resolved body parts."""
    fields: dict[str, Any] = {}
    lists: set[str] = set()
    for part in parts:
        if isinstance(part, list):
            part = next((x for x in part if isinstance(x, dict)), None)
        if isinstance(part, dict):
            for text in iter_strings(part.get("listItemCreateInfo")):
                lists.update(LISTS_PATH_RE.findall(text))
            if isinstance(part.get("formValues"), list):
                fields.update({fv["FieldName"]: fv.get("FieldValue") for fv in part["formValues"]
                               if isinstance(fv, dict) and isinstance(fv.get("FieldName"), str)
                               and not is_expression(fv["FieldName"])})
                continue
            for k, v in part.items():
                if k in NOT_FIELDS or k.startswith(("__", "@")) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", k):
                    continue
                if not isinstance(v, (dict, list)) or (isinstance(v, dict) and set(v) <= {"results", "__metadata"}):
                    fields[k] = v
        elif isinstance(part, str):
            fields.update({k: None for k in JSON_KEY_RE.findall(part)
                           if k not in NOT_FIELDS and not k.startswith("__") and k not in fields})
    return fields, sorted(lists)


def _filter_fields(filters: list[str]) -> list[str]:
    found: set[str] = set()
    for f in filters:
        f = re.sub(r"@\{[^}]*\}", "X", f)
        found.update(FILTER_FIELD_RE.findall(f))
        found.update(FILTER_FUNC_FIELD_RE.findall(f))
    return sorted(x for x in found if x.lower() not in {"and", "or", "not", "x"})


def _select_fields(uri: str) -> list[str]:
    out: set[str] = set()
    for sel in SELECT_RE.findall(uri):
        for part in sel.split(","):
            part = part.strip().split("/")[0]
            if re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", part):
                out.add(part)
    return sorted(out)


def _site_of(dataset: Any) -> str | None:
    if not isinstance(dataset, str) or is_expression(dataset):
        return None
    m = SITE_RE.search(dataset)
    return m.group(1) if m else None


def _path_target(value: Any) -> tuple[str | None, str | None]:
    """(library, folder) from a file path parameter or expression (literal parts only)."""
    if not isinstance(value, str):
        return None, None
    candidates = LITERAL_RE.findall(value) if "'" in value else [value]
    candidates = [c.replace("''", "'") for c in candidates if "/" in c]
    if not candidates:
        return None, None
    path = max(candidates, key=len)
    path = re.sub(r"^/?sites/[^/]+", "", path.strip())
    segments = [s for s in path.split("/") if s]
    if not segments:
        return None, None
    if segments[0].lower() == "lists" and len(segments) > 1:
        segments = segments[1:]
    library = segments[0]
    folder = "/".join(segments[1:]) or None
    if folder and "." in segments[-1] and len(segments) > 1:
        folder = "/".join(segments[1:-1]) or None
    return library, folder


class _ListResolver:
    def __init__(self, lists: dict[str, dict[str, Any]]):
        self.lists = lists
        self.by_title = {}
        for gid, v in lists.items():
            entity = v.get("entity") or ""
            # URL names (SitePages, Shared Documents, ERP Intake Log via EntityTypeName) resolve to the title.
            for alias in (entity, re.sub(r"List$", "", entity.replace("_x0020_", " "))):
                if alias:
                    self.by_title.setdefault(alias.lower(), gid)
        for gid, v in lists.items():
            if v.get("title"):
                self.by_title[v["title"].lower()] = gid

    def key(self, site: str | None, guid: str | None = None, title: str | None = None,
            label: str | None = None) -> dict[str, Any]:
        """Canonical list reference. ERP lists are keyed by baseline title when known."""
        site = site or "?"
        if guid and guid.lower() in self.lists:
            t = self.lists[guid.lower()]["title"]
            return {"key": f"{site}:{t}", "site": site, "title": t, "id": guid.lower(), "inBaseline": True}
        if title and site == ERP_SITE and title.lower() in self.by_title:
            gid = self.by_title[title.lower()]
            t = self.lists[gid]["title"]
            return {"key": f"{site}:{t}", "site": site, "title": t, "id": gid, "inBaseline": True}
        name = guid.lower() if guid else (title or label or "?")
        return {"key": f"{site}:{name}", "site": site, "title": title or label, "id": guid.lower() if guid else None,
                "inBaseline": False if site == ERP_SITE else None}


def _list_refs(action: Action, params: dict[str, Any], index: dict[str, Action], resolver: _ListResolver,
               site: str | None, body_lists: list[str]) -> list[dict[str, Any]]:
    refs = []
    table = params.get("table")
    if isinstance(table, str):
        if not is_expression(table):
            refs.append(resolver.key(site, guid=table) if re.fullmatch(GUID, table)
                        else resolver.key(site, title=table))
        else:
            m = re.match(r"^@outputs\('([^']+)'\)\?\['id'\]$", table)
            lit = _compose_literal(index, m.group(1)) if m else None
            if isinstance(lit, dict) and lit.get("id"):
                refs.append(resolver.key(site, guid=lit["id"], label=lit.get("root")))
    uri = params.get("parameters/uri")
    if isinstance(uri, str):
        for g in URI_GUID_RE.findall(uri):
            refs.append(resolver.key(site, guid=g))
        for t in URI_TITLE_RE.findall(uri):
            refs.append(resolver.key(site, title=t.replace("''", "'")))
        for name in URI_REF_RE.findall(uri):
            lit = _compose_literal(index, name)
            if isinstance(lit, dict) and lit.get("id"):
                refs.append(resolver.key(site, guid=lit["id"], label=lit.get("root")))
        if re.search(r"_api/web/lists/?(\?|'|$)", uri, re.IGNORECASE):
            refs.append({"key": f"{site or '?'}:<lists collection>", "site": site, "title": "<lists collection>",
                         "id": None, "inBaseline": None})
    for name in body_lists:
        refs.append(resolver.key(site, title=name))
    seen, out = set(), []
    for r in refs:
        if r["key"] not in seen:
            seen.add(r["key"])
            out.append(r)
    return out


def _field_name(text: str) -> str:
    return text.split("/")[0]


def describe_access(action: Action, index: dict[str, Action], resolver: _ListResolver) -> dict[str, Any] | None:
    if action.type not in ("OpenApiConnection", "OpenApiConnectionWebhook", "Http"):
        return None
    inputs = action.inputs if isinstance(action.inputs, dict) else {}
    params = inputs.get("parameters", {}) or {}
    op = (inputs.get("host") or {}).get("operationId") or action.type
    dataset = params.get("dataset") or params.get("source")
    site = _site_of(dataset)
    fact: dict[str, Any] = {"path": action.path, "operation": op, "site": site}
    written: dict[str, Any] = {}
    body_lists: list[str] = []
    read_fields: list[str] = []
    filters: list[str] = []
    if op == "HttpRequest":
        method = str(params.get("parameters/method", "GET")).upper()
        uri = str(params.get("parameters/uri", ""))
        fact["method"] = method
        is_write = method in WRITE_METHODS
        if is_write and "parameters/body" in params:
            written, body_lists = _body_fields(_resolve_body(params["parameters/body"], index))
            if re.search(r"/fields|_api/web/lists/?(\?|'|$)|/folders|/files|/views|/roleassignments|breakroleinheritance",
                         uri, re.IGNORECASE):
                fact["structural"] = True
                written = {}
        fact["itemLevel"] = bool(ITEM_URI_RE.search(uri.split("?")[0] + "/")) or "validateUpdateListItem" in uri \
            or "AddValidateUpdateItemUsingPath" in uri
        read_fields = _select_fields(uri) if fact["itemLevel"] else []
        filters = FILTER_URI_RE.findall(uri) if fact["itemLevel"] else []
        lib, folder = None, None
        m = SERVER_REL_RE.search(uri)
        if m:
            lib, folder = _path_target(uri[m.end():])
        elif re.search(r"_api/web/folders", uri, re.IGNORECASE) and isinstance(params.get("parameters/body"), dict):
            for part in _resolve_body(params["parameters/body"].get("ServerRelativeUrl"), index):
                lib, folder = _path_target(part) if isinstance(part, str) and not part.startswith("@") \
                    else (None, None)
                if lib:
                    break
    else:
        fact["itemLevel"] = op not in FILE_OPS
        is_write = op in WRITE_OPERATIONS or FILE_OPS.get(op, False)
        written = {_field_name(k[5:]): v for k, v in params.items() if k.startswith("item/")}
        if "$filter" in params:
            filters = [str(params["$filter"])]
        if "$select" in params:
            read_fields = [_field_name(s.strip()) for s in str(params["$select"]).split(",") if s.strip()]
        lib, folder = None, None
        for p in PATH_PARAMS:
            if p in params:
                lib, folder = _path_target(params[p])
                if lib:
                    break
        if op in ("CopyFileAsync", "CopyFolderAsync") and params.get("parameters/destinationDataset"):
            fact["readsSite"] = site
            site = fact["site"] = _site_of(params["parameters/destinationDataset"])
    fact["isWrite"] = bool(is_write)
    lists = _list_refs(action, params, index, resolver, site, body_lists)
    uri_text = str(params.get("parameters/uri", ""))
    if not lists and lib:
        lists = [resolver.key(site, title=lib)]
    if not lists:
        dyn = DYNAMIC_LIST_RE.search(uri_text) or next(
            (DYNAMIC_LIST_RE.search("lists(guid'@{" + str(params[k])[1:]) for k in ("table",)
             if isinstance(params.get(k), str) and is_expression(params[k])), None)
        if dyn:
            last = [k for k in KEY_RE.findall(dyn.group(2)) if k not in WRAPPER_KEYS][-1:] or ["?"]
            label = f"<dynamic {last[0]} from {dyn.group(1)}>"
            lists = [{"key": f"{site or '?'}:{label}", "site": site, "title": label, "id": None,
                      "inBaseline": None, "dynamic": True}]
            fact["dynamicList"] = True
    if not lists and op == "HttpRequest" and WEB_RE.search(uri_text):
        lists = [{"key": f"{site or '?'}:<web>", "site": site, "title": "<web>", "id": None, "inBaseline": None}]
        fact["webLevel"] = True
    if lib and folder:
        fact["folder"] = f"{lib}/{folder}"
    fact["lists"] = lists
    if written:
        fact["fieldsWritten"] = sorted({_field_name(w) for w in written})
        fact["fieldValues"] = {_field_name(k): (v if isinstance(v, (str, int, float, bool)) or v is None
                                                else json.dumps(v))[:400] if isinstance(v, str) else v
                               for k, v in sorted(written.items())}
    if read_fields:
        fact["fieldsSelected"] = sorted(set(read_fields))
    if filters:
        fact["filter"] = filters
        fact["fieldsFiltered"] = _filter_fields(filters)
    return fact


def _fields_used(flow: Flow, access_by_name: dict[str, dict[str, Any]]) -> dict[str, set[str]]:
    """list key -> fields the flow reads from results of its read actions (body('Get_X')?['Field'])."""
    loop_source: dict[str, str] = {}
    for a in flow.actions:
        if a.type == "Foreach" and isinstance(a.raw.get("foreach"), str):
            m = re.search(r"body\('([^']+)'\)", a.raw["foreach"])
            if m:
                loop_source[a.name] = m.group(1)
    used: dict[str, set[str]] = collections.defaultdict(set)
    for a in flow.actions:
        for text in iter_strings(a.raw.get("inputs")) if a.type != "Foreach" else []:
            matches = PROP_CHAIN_RE.findall(text) + FIRST_VALUE_RE.findall(text)
            for name, chain in matches:
                src = loop_source.get(name, name)
                fact = access_by_name.get(src)
                if not fact or fact.get("isWrite") or not fact.get("lists") or not fact.get("itemLevel"):
                    continue
                keys = [k for k in KEY_RE.findall(chain) if k not in WRAPPER_KEYS]
                if keys and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", keys[0]):
                    used[fact["lists"][0]["key"]].add(keys[0])
    for a in flow.actions:
        expr = a.raw.get("expression")
        for text in iter_strings(expr) if expr is not None else []:
            for name, chain in PROP_CHAIN_RE.findall(text) + FIRST_VALUE_RE.findall(text):
                src = loop_source.get(name, name)
                fact = access_by_name.get(src)
                if fact and not fact.get("isWrite") and fact.get("lists") and fact.get("itemLevel"):
                    keys = [k for k in KEY_RE.findall(chain) if k not in WRAPPER_KEYS]
                    if keys and re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", keys[0]):
                        used[fact["lists"][0]["key"]].add(keys[0])
    return used


def _branch_writes(raw: dict[str, Any], index_access: dict[str, dict[str, Any]], prefix: str) -> list[str]:
    from .flowpkg import walk_actions
    out = []
    for a in walk_actions(raw or {}, prefix):
        fact = index_access.get(a.path)
        if fact and fact.get("isWrite"):
            out.extend(l["key"] for l in fact["lists"])
            if not fact["lists"] and fact.get("folder"):
                out.append(fact["folder"])
    return sorted(set(out))


def describe_routes(flow: Flow, access_by_path: dict[str, dict[str, Any]]) -> list[dict[str, Any]]:
    """Routing decisions: conditions whose branches lead to different writes."""
    routes = []
    for a in flow.actions:
        if a.type not in ("If", "Switch"):
            continue
        expr = a.raw.get("expression")
        text = json.dumps(expr) if not isinstance(expr, str) else expr
        fields = sorted({k for k in KEY_RE.findall(text) if k not in WRAPPER_KEYS})
        literals = sorted({l for l in LITERAL_RE.findall(text) if l and len(l) <= 60})[:20]
        variables = sorted(set(re.findall(r"variables\('([^']+)'\)", text)))
        if a.type == "If":
            branches = {"true": _branch_writes(a.raw.get("actions"), access_by_path, f"{a.path}/"),
                        "false": _branch_writes((a.raw.get("else") or {}).get("actions"), access_by_path,
                                                f"{a.path}/else/")}
        else:
            branches = {f"case:{c.get('case')}": _branch_writes(c.get("actions"), access_by_path,
                                                                f"{a.path}/case:{n}/")
                        for n, c in (a.raw.get("cases") or {}).items()}
            branches["default"] = _branch_writes((a.raw.get("default") or {}).get("actions"), access_by_path,
                                                 f"{a.path}/default/")
        if len({tuple(v) for v in branches.values()}) <= 1:
            continue
        routes.append({"path": a.path, "type": a.type, "expression": text[:600], "fieldsTested": fields,
                       "variablesTested": variables, "literals": literals, "branchWrites": branches,
                       "isNamedRoute": bool(re.match(r"(Route|Dispatch|Branch|Switch)", a.name))})
    return routes


def describe_triggers(flow: Flow, resolver: _ListResolver) -> list[dict[str, Any]]:
    out = []
    for name, t in flow.triggers.items():
        inputs = t.get("inputs") or {}
        params = inputs.get("parameters", {}) or {}
        op = (inputs.get("host") or {}).get("operationId")
        site = _site_of(params.get("dataset"))
        entry: dict[str, Any] = {"name": name, "type": t.get("type"), "operation": op, "site": site}
        if isinstance(params.get("table"), str) and not is_expression(params["table"]):
            entry["list"] = resolver.key(site, guid=params["table"]) if re.fullmatch(GUID, params["table"]) \
                else resolver.key(site, title=params["table"])
        if params.get("folderId") or params.get("folder"):
            entry["folder"] = params.get("folderId") or params.get("folder")
        if t.get("recurrence"):
            entry["recurrence"] = t["recurrence"]
        conditions = t.get("conditions") or []
        if conditions:
            entry["conditions"] = [c.get("expression") for c in conditions if isinstance(c, dict)]
        if t.get("splitOn"):
            entry["splitOn"] = t["splitOn"]
        out.append(entry)
    return out


VAR_REF_RE = re.compile(r"variables\('([^']+)'\)")
OUT_REF_RE = re.compile(r"outputs\('([^']+)'\)")


def _value_sources(flow: Flow, access: list[dict[str, Any]], depth: int = 2) -> dict[str, list[dict[str, Any]]]:
    """How the values written to lists are computed: variable assignments and Compose outputs they reference."""
    assignments: dict[str, list[tuple[str, Any]]] = collections.defaultdict(list)
    composes: dict[str, tuple[str, Any]] = {}
    for a in flow.actions:
        inputs = a.raw.get("inputs")
        if a.type == "InitializeVariable" and isinstance(inputs, dict):
            for v in inputs.get("variables", []) or []:
                assignments[f"variables('{v.get('name')}')"].append((a.path, v.get("value")))
        elif a.type in ("SetVariable", "AppendToStringVariable", "AppendToArrayVariable", "IncrementVariable") \
                and isinstance(inputs, dict):
            assignments[f"variables('{inputs.get('name')}')"].append((a.path, inputs.get("value")))
        elif a.type == "Compose":
            composes[f"outputs('{a.name}')"] = (a.path, inputs)
    wanted: set[str] = set()
    frontier = [v for a in access for v in (a.get("fieldValues") or {}).values() if isinstance(v, str)]
    out: dict[str, list[dict[str, Any]]] = {}
    for _ in range(depth):
        refs = {f"variables('{n}')" for t in frontier for n in VAR_REF_RE.findall(t)} | \
               {f"outputs('{n}')" for t in frontier for n in OUT_REF_RE.findall(t)}
        refs -= wanted
        wanted |= refs
        frontier = []
        for ref in sorted(refs):
            entries = assignments.get(ref) or ([composes[ref]] if ref in composes else [])
            if not entries:
                continue
            rendered = []
            for path, value in entries[:12]:
                text = value if isinstance(value, str) else json.dumps(value)
                rendered.append({"path": path, "value": (text or "")[:500]})
                frontier.append(text or "")
            out[ref] = rendered
    return out


def describe_flow(flow: Flow, resolver: _ListResolver) -> dict[str, Any]:
    index = {a.name: a for a in flow.actions}
    access = []
    by_path: dict[str, dict[str, Any]] = {}
    by_name: dict[str, dict[str, Any]] = {}
    for a in flow.actions:
        fact = describe_access(a, index, resolver)
        if fact:
            access.append(fact)
            by_path[a.path] = fact
            by_name[a.name] = fact
    used = _fields_used(flow, by_name)
    return {"flowName": flow.display_name, "flowId": flow.flow_id, "valueSources": _value_sources(flow, access),
            "triggers": describe_triggers(flow, resolver), "access": access,
            "fieldsUsed": {k: sorted(v) for k, v in sorted(used.items())},
            "routes": describe_routes(flow, by_path),
            "childFlowCalls": [a.path for a in flow.actions if a.type == "Workflow"],
            "httpCallbacks": [a.path for a in flow.actions if a.type == "Http"]}


# ---------------------------------------------------------------- whole system

def latest_packages(releases: Path = RELEASES) -> list[Path]:
    from .analyze import _version_key
    best: dict[str, tuple[tuple, Path]] = {}
    comps = load_components()
    for path in sorted(releases.glob("*.zip")) if releases.exists() else []:
        comp = match_component(path.name, comps)
        if comp["componentId"] == "UNKNOWN" or not comp["version"]:
            continue
        key = _version_key(comp["version"])
        if comp["componentId"] not in best or key > best[comp["componentId"]][0]:
            best[comp["componentId"]] = (key, path)
    return [v[1] for _, v in sorted(best.items())]


def _family(component_id: str) -> str:
    return re.sub(r"-\d+$", "", component_id)


def build_pipeline(packages: list[str | Path] | None = None,
                   baseline_path: str | Path | None = DEFAULT_BASELINE) -> dict[str, Any]:
    paths = [Path(p) for p in packages] if packages else latest_packages()
    lists_meta = load_lists(baseline_path)
    resolver = _ListResolver(lists_meta)
    components = load_components()
    flows = []
    for path in paths:
        try:
            pkg = load_package(path)
        except (ValueError, OSError) as exc:
            flows.append({"package": path.name, "error": str(exc)})
            continue
        comp = match_component(path.name, components)
        for flow in pkg.flows:
            entry = describe_flow(flow, resolver)
            entry.update({"package": path.name, "componentId": comp["componentId"], "version": comp["version"]})
            flows.append(entry)

    lists: dict[str, dict[str, Any]] = {}

    def node(ref: dict[str, Any]) -> dict[str, Any]:
        n = lists.setdefault(ref["key"], {"site": ref["site"], "title": ref["title"], "id": ref["id"],
                                          "inBaseline": ref["inBaseline"], "triggers": [], "writers": {},
                                          "readers": {}, "fieldsWritten": {}, "fieldsRead": {},
                                          "folders": set(), "structuralWriters": set()})
        if not n["title"] and ref.get("title"):
            n["title"] = ref["title"]
        return n

    for f in flows:
        if "error" in f:
            continue
        who = f["componentId"]
        for t in f["triggers"]:
            if t.get("list"):
                node(t["list"])["triggers"].append(who)
        for a in f["access"]:
            for ref in a["lists"]:
                n = node(ref)
                bucket = "writers" if a["isWrite"] else "readers"
                n[bucket].setdefault(who, []).append(a["path"])
                if a.get("folder"):
                    n["folders"].add(a["folder"])
                if a.get("structural"):
                    n["structuralWriters"].add(who)
                for fld in a.get("fieldsWritten", []) if a["isWrite"] else []:
                    n["fieldsWritten"].setdefault(fld, set()).add(who)
                for fld in a.get("fieldsSelected", []) + a.get("fieldsFiltered", []):
                    n["fieldsRead"].setdefault(fld, set()).add(who)
        for key, fields in f["fieldsUsed"].items():
            if key in lists:
                for fld in fields:
                    lists[key]["fieldsRead"].setdefault(fld, set()).add(who)

    # Hand-offs: A writes list L; B is triggered by L or reads L.
    edges = []
    for key, n in sorted(lists.items()):
        if (n["title"] or "").startswith("<"):
            continue  # site-level and runtime-resolved targets are not hand-offs
        consumers = set(n["triggers"]) | set(n["readers"])
        for producer in sorted(n["writers"]):
            for consumer in sorted(c for c in consumers if _family(c) != _family(producer)):
                shared = sorted(fld for fld, readers in n["fieldsRead"].items()
                                if consumer in readers and producer in n["fieldsWritten"].get(fld, set()))
                edges.append({"from": producer, "to": consumer, "via": key,
                              "kind": "TRIGGER" if consumer in n["triggers"] else "READ", "fields": shared})

    findings = _findings(lists, lists_meta, flows)
    serial_lists = {}
    for key, n in sorted(lists.items()):
        serial_lists[key] = {
            "site": n["site"], "title": n["title"], "id": n["id"], "inBaseline": n["inBaseline"],
            "triggers": sorted(set(n["triggers"])),
            "writers": {k: sorted(set(v)) for k, v in sorted(n["writers"].items())},
            "readers": {k: sorted(set(v)) for k, v in sorted(n["readers"].items())},
            "structuralWriters": sorted(n["structuralWriters"]),
            "folders": sorted(n["folders"]),
            "fieldsWritten": {k: sorted(v) for k, v in sorted(n["fieldsWritten"].items())},
            "fieldsRead": {k: sorted(v) for k, v in sorted(n["fieldsRead"].items())},
        }
    return {
        "diagnosticSchemaVersion": DIAGNOSTIC_SCHEMA_VERSION, "engineVersion": ENGINE_VERSION,
        "generatedUtc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "tag": "DERIVED",
        "note": "Derived from built packages and the schema baseline; describes what the built flows would do, "
                "not what the tenant did.",
        "baseline": Path(baseline_path).name if baseline_path else None,
        "baselinePath": str(baseline_path) if baseline_path else None,
        "packages": sorted({f["package"] for f in flows}),
        "flows": flows, "lists": serial_lists, "handoffs": edges, "findings": findings,
    }


def _is_lookup_id(field: str, schema: dict[str, Any]) -> bool:
    """REST writes a lookup/person field as <Name>Id."""
    return field.endswith("Id") and (schema.get(field[:-2]) or {}).get("TypeAsString") in LOOKUP_TYPES


def _findings(lists: dict[str, dict[str, Any]], meta: dict[str, dict[str, Any]],
              flows: list[dict[str, Any]]) -> list[dict[str, Any]]:
    out = []
    for key, n in sorted(lists.items()):
        if n["site"] == ERP_SITE and n["inBaseline"] is False and not (n["title"] or "").startswith("<"):
            out.append({"code": "LIST_NOT_IN_BASELINE", "severity": "WARN", "list": key,
                        "components": sorted(set(n["writers"]) | set(n["readers"]) | set(n["triggers"])),
                        "fact": (f"{key} is referenced only by GUID and is not in the schema baseline; its title "
                                 f"is unknown until a site inventory includes it (it may be a list that other "
                                 f"flows use by title)" if not n["title"] else
                                 f"{key} is used by flows but is not in the schema baseline (created after the "
                                 f"inventory, renamed, or missing in the tenant)")})
        schema = meta.get((n["id"] or "").lower(), {}).get("fields") if n["id"] else None
        if schema:
            for fld, writers in sorted(n["fieldsWritten"].items()):
                attrs = schema.get(fld)
                if attrs is None and _is_lookup_id(fld, schema):
                    continue
                if attrs is None:
                    out.append({"code": "FIELD_NOT_IN_SCHEMA", "severity": "FAIL", "list": key, "field": fld,
                                "components": sorted(writers),
                                "fact": f"{', '.join(sorted(writers))} write {key}.{fld}, which is not an internal "
                                        f"name in the baseline (the write fails at runtime unless the field was "
                                        f"provisioned after the baseline)"})
                elif attrs.get("ReadOnlyField"):
                    out.append({"code": "READONLY_FIELD_WRITE", "severity": "WARN", "list": key, "field": fld,
                                "components": sorted(writers),
                                "fact": f"{', '.join(sorted(writers))} write {key}.{fld}, which is ReadOnlyField "
                                        f"in the baseline"})
            for fld, readers in sorted(n["fieldsRead"].items()):
                if fld not in schema and fld not in SYSTEM_FIELDS and not _is_lookup_id(fld, schema):
                    out.append({"code": "READ_FIELD_NOT_IN_SCHEMA", "severity": "WARN", "list": key, "field": fld,
                                "components": sorted(readers),
                                "fact": f"{', '.join(sorted(readers))} read/filter {key}.{fld}, which is not an "
                                        f"internal name in the baseline (empty values or a 400 at runtime)"})
        for fld, readers in sorted(n["fieldsRead"].items()):
            if n["site"] != ERP_SITE or fld in SYSTEM_FIELDS or fld in n["fieldsWritten"] \
                    or (n["title"] or "").startswith("<"):
                continue
            attrs = (schema or {}).get(fld) or {}
            if attrs.get("FromBaseType") or attrs.get("ReadOnlyField"):
                continue
            if schema is not None and fld not in schema:
                continue
            out.append({"code": "CONSUMED_NOT_PRODUCED", "severity": "INFO", "list": key, "field": fld,
                        "components": sorted(readers),
                        "fact": f"{', '.join(sorted(readers))} depend on {key}.{fld} but no packaged flow writes "
                                f"it (user-entered, set by a script, or missing a producer)"})
        families = collections.defaultdict(set)
        for fld, writers in n["fieldsWritten"].items():
            fams = {_family(w) for w in writers}
            if len(fams) > 1:
                families[tuple(sorted(fams))].add(fld)
        for fams, fields in sorted(families.items()):
            out.append({"code": "SHARED_FIELD_WRITERS", "severity": "INFO", "list": key, "fields": sorted(fields),
                        "components": list(fams),
                        "fact": f"{' and '.join(fams)} both write {key} fields {', '.join(sorted(fields)[:12])}"
                                + (" ..." if len(fields) > 12 else "") + " (ordering/overwrite risk)"})
        if n["site"] and n["site"] != ERP_SITE and n["writers"]:
            out.append({"code": "NON_ERP_SITE_WRITE", "severity": "FAIL", "list": key,
                        "components": sorted(n["writers"]),
                        "fact": f"{', '.join(sorted(n['writers']))} write to {key}; source sites are read-only"})
    return out


# ---------------------------------------------------------------- context for an incident

def context_for(pipeline: dict[str, Any], component_ids: list[str], fields: list[str] | None = None) -> dict[str, Any]:
    """Upstream/downstream neighbourhood of the given components, and producers/consumers of fields."""
    comps = set(component_ids)
    upstream, downstream = [], []
    for e in pipeline["handoffs"]:
        if e["to"] in comps and e["from"] not in comps:
            upstream.append(e)
        if e["from"] in comps and e["to"] not in comps:
            downstream.append(e)
    touched = {}
    for key, n in pipeline["lists"].items():
        roles = []
        if comps & set(n["triggers"]):
            roles.append("TRIGGER")
        if comps & set(n["readers"]):
            roles.append("READ")
        if comps & set(n["writers"]):
            roles.append("WRITE")
        if roles:
            touched[key] = {"roles": roles,
                            "otherWriters": sorted(set(n["writers"]) - comps),
                            "otherReaders": sorted((set(n["readers"]) | set(n["triggers"])) - comps)}
    field_map = {}
    for fld in fields or []:
        hits = []
        for key, n in pipeline["lists"].items():
            if fld in n["fieldsWritten"] or fld in n["fieldsRead"]:
                hits.append({"list": key, "writtenBy": n["fieldsWritten"].get(fld, []),
                             "readBy": n["fieldsRead"].get(fld, [])})
        if hits:
            field_map[fld] = hits
    routes = [{"componentId": f["componentId"], "flowName": f["flowName"], **{k: r[k] for k in
              ("path", "fieldsTested", "literals", "branchWrites")}}
              for f in pipeline["flows"] if "error" not in f and f["componentId"] in comps
              for r in f["routes"] if r["isNamedRoute"]]
    findings = [x for x in pipeline["findings"] if comps & set(x.get("components", []))
                or any(x.get("field") == fld or fld in x.get("fields", []) for fld in fields or [])]
    return {"tag": "DERIVED", "components": sorted(comps), "upstream": upstream, "downstream": downstream,
            "listsTouched": touched, "fields": field_map, "routes": routes, "findings": findings}


# ---------------------------------------------------------------- rendering

def render_markdown(p: dict[str, Any]) -> str:
    lines = ["# ERP pipeline map (DERIVED)", "",
             f"Generated {p['generatedUtc']} by tools/diag {p['engineVersion']} from {len(p['packages'])} packages "
             f"and baseline {p['baseline']}. {p['note']}", "", "## Flows", "",
             "| Component | Version | Flow | Triggered by | Writes | Named routes |", "|---|---|---|---|---|---|"]
    for f in p["flows"]:
        if "error" in f:
            lines.append(f"| ? | ? | {f['package']} | load error: {f['error']} | | |")
            continue
        trig = "; ".join((t.get("list") or {}).get("key") or t.get("type") or "?" for t in f["triggers"])
        writes = sorted({l["key"] for a in f["access"] if a["isWrite"] for l in a["lists"]})
        named = sum(1 for r in f["routes"] if r["isNamedRoute"])
        lines.append(f"| {f['componentId']} | {f['version']} | {f['flowName']} | {trig} | "
                     f"{', '.join(writes) or '-'} | {named} of {len(f['routes'])} |")
    lines += ["", "## Hand-offs (writer -> consumer via list)", "", "```mermaid", "flowchart LR"]
    seen = set()
    for e in p["handoffs"]:
        k = (_family(e["from"]), _family(e["to"]), e["via"])
        if k in seen:
            continue
        seen.add(k)
        via = e["via"].split(":", 1)[-1]
        lines.append(f"  {k[0].replace('-', '_')} -- \"{via}\" --> {k[1].replace('-', '_')}")
    lines += ["```", "", "## Lists", ""]
    for key, n in p["lists"].items():
        lines.append(f"### {key}" + ("" if n["inBaseline"] is not False else "  (NOT IN BASELINE)"))
        lines.append(f"- triggers: {', '.join(n['triggers']) or '-'}")
        lines.append(f"- writers: {', '.join(n['writers']) or '-'}")
        lines.append(f"- readers: {', '.join(n['readers']) or '-'}")
        if n["folders"]:
            lines.append(f"- folders: {', '.join(n['folders'][:10])}")
        if n["fieldsWritten"]:
            lines.append(f"- fields written: {', '.join(sorted(n['fieldsWritten']))}")
        lines.append("")
    lines += ["## Findings", ""]
    for x in p["findings"]:
        lines.append(f"- **{x['severity']} {x['code']}**: {x['fact']}")
    return "\n".join(lines) + "\n"


def write_pipeline(out_dir: str | Path, packages: list[str | Path] | None = None,
                   baseline_path: str | Path | None = DEFAULT_BASELINE) -> tuple[Path, dict[str, Any]]:
    p = build_pipeline(packages, baseline_path)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "pipeline.json").write_text(json.dumps(p, indent=2) + "\n")
    (out_dir / "pipeline.md").write_text(render_markdown(p))
    return out_dir, p
