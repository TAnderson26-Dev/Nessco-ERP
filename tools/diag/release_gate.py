"""Release gate: scan flow packages for constructs Power Automate has rejected before.

Every check maps to an ERROR LOG prevention rule. The gate runs on every flow in
packages/releases/ (tests/test_release_gate.py), including flows nested in bundle ZIPs,
so a lesson learned in one builder protects every package (ERR-0029, rule 23).
It is static: passing it is not import or tenant acceptance.
"""

from __future__ import annotations

import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator

from .flowpkg import Action, NoFlowDefinitionsError, iter_strings, load_package, walk_actions

EXPRESSION_LIMIT = 8192  # rule 13 / ERR-0016: expressions must stay under 8,192 characters
MAX_ACTION_DEPTH = 8  # Power Automate nesting limit for actions

# Function headings in Microsoft's "Reference for functions in workflow expressions"
# (MicrosoftDocs azure-docs, articles/logic-apps/expression-functions-reference.md,
# ms.date 07/21/2026). A name outside this list cannot be valid (rule 15 / ERR-0022);
# a name inside it is not proof that Power Automate supports it.
WDL_FUNCTIONS = frozenset(name.lower() for name in """
action actions add addDays addHours addMinutes addProperty addSeconds addToTime and array
base64 base64ToBinary base64ToJson base64ToString binary body bool chunk coalesce concat
contains convertFromUtc convertTimeZone convertToUtc createArray dataUri dataUriToBinary
dataUriToString dateDifference dayOfMonth dayOfWeek dayOfYear decimal decodeDataUri
decodeUriComponent decodeXmlName decodeXmlValue div empty encodeBase64 encodeUriComponent
encodeXmlName encodeXmlValue endsWith equals first float formatDateTime formatNumber
formatTimeSpan formDataMultiValues formDataValue getFutureTime getPastTime greater
greaterOrEquals guid if indexOf int intersection isFloat isInt item items iterationIndexes
join json last lastIndexOf length less lessOrEquals listCallbackUrl max mergeObjects min mod
mul multipartBody not nthIndexOf or outputs parameters parseDateTime pow rand range
removeProperty replace result reverse setProperty skip slice sort split startOfDay
startOfHour startOfMonth startsWith string strongEquals sub substring subtractFromTime take
ticks toLower toUpper trigger triggerBody triggerFormDataMultiValues triggerFormDataValue
triggerMultipartBody triggerOutputs trim trimByteOrderMark union uriComponent
uriComponentToBinary uriComponentToString uriHost uriPath uriPathAndQuery uriPort uriQuery
uriScheme utcNow variables workflow xml xpath
""".split())

_LITERAL = re.compile(r"'(?:[^']|'')*'")
_FUNCTION_CALL = re.compile(r"(?<![\w.?\]])([A-Za-z_][A-Za-z0-9_]*)\s*\(")
_ZERO_ARG_CREATEARRAY = re.compile(r"(?<![\w.])createArray\s*\(\s*\)", re.IGNORECASE)
_CONTAINERS = ("actions", "else", "cases", "default")


@dataclass(frozen=True)
class GateFinding:
    code: str
    package: str
    flow: str
    action: str
    detail: str = ""

    def __str__(self) -> str:
        where = " / ".join(part for part in (self.package, self.flow, self.action) if part)
        return f"{self.code}: {where}" + (f" ({self.detail})" if self.detail else "")


def expression_code(text: str) -> list[str]:
    """Return the expression code in a workflow string, with quoted literals blanked.

    "@expr" is one expression; "text @{expr} text" holds one per interpolation; "@@..."
    is an escaped literal.
    """
    if text.startswith("@@"):
        return []
    if text.startswith("@") and not text.startswith("@{"):
        parts = [text[1:]]
    else:
        parts, start = [], 0
        while (open_at := text.find("@{", start)) >= 0:
            index, depth, quoted = open_at + 2, 1, False
            while index < len(text) and depth:
                char = text[index]
                if char == "'":
                    quoted = not quoted
                elif not quoted:
                    depth += {"{": 1, "}": -1}.get(char, 0)
                index += 1
            parts.append(text[open_at + 2:index - 1])
            start = index
    return [_LITERAL.sub("''", part) for part in parts]


def _is_expression(text: str) -> bool:
    return text.startswith("@") or "@{" in text


def _own_properties(action: Action) -> dict[str, Any]:
    return {key: value for key, value in action.raw.items() if key not in _CONTAINERS}


def _depth(action: Action) -> int:
    return sum(1 for part in action.path.split("/")
               if part not in ("else", "default") and not part.startswith("case:"))


def _schema_patterns(schema: Any, path: str = "schema") -> Iterator[str]:
    """Yield schema paths that use pattern/patternProperties (rule 12 / ERR-0015).

    Keys directly under "properties" are field names, so a field called "pattern" is fine.
    """
    if isinstance(schema, dict):
        for keyword in ("pattern", "patternProperties"):
            if keyword in schema:
                yield f"{path}.{keyword}"
        for key, value in schema.items():
            if key == "properties" and isinstance(value, dict):
                for field, sub in value.items():
                    yield from _schema_patterns(sub, f"{path}.properties.{field}")
            elif key not in ("pattern", "patternProperties"):
                yield from _schema_patterns(value, f"{path}.{key}")
    elif isinstance(schema, list):
        for index, item in enumerate(schema):
            yield from _schema_patterns(item, f"{path}[{index}]")


def _formatter_raw_lt(value: Any) -> bool:
    """True when SharePoint formatter JSON carries a raw '<' (rule 16 / ERR-0021)."""
    if isinstance(value, str):
        return "elmType" in value and "<" in value
    if isinstance(value, dict) and "elmType" in value:
        return any("<" in text for text in iter_strings(value))
    if isinstance(value, dict):
        return any(_formatter_raw_lt(item) for item in value.values())
    if isinstance(value, list):
        return any(_formatter_raw_lt(item) for item in value)
    return False


def _string_findings(value: Any, package: str, flow: str, where: str) -> Iterator[GateFinding]:
    for text in iter_strings(value):
        if not _is_expression(text):
            continue
        if len(text) >= EXPRESSION_LIMIT:
            yield GateFinding("EXPRESSION_TOO_LONG", package, flow, where, f"{len(text)} characters")
        for code in expression_code(text):
            if _ZERO_ARG_CREATEARRAY.search(code):
                yield GateFinding("ZERO_ARGUMENT_CREATEARRAY", package, flow, where,
                                  "use a literal [] (rule 35)")
            for name in _FUNCTION_CALL.findall(code):
                if name.lower() not in WDL_FUNCTIONS:
                    yield GateFinding("UNKNOWN_FUNCTION", package, flow, where, name)


def check_definition(definition: dict[str, Any], package: str = "", flow: str = "") -> list[GateFinding]:
    """Check one flow definition (the properties.definition object)."""
    findings: list[GateFinding] = []
    actions = list(walk_actions(definition.get("actions", {})))

    names = Counter(action.name.lower() for action in actions)
    for action in actions:
        if names[action.name.lower()] > 1:
            findings.append(GateFinding("DUPLICATE_ACTION_NAME", package, flow, action.path,
                                        "action names must be unique ignoring case (rule 15)"))

    for action in actions:
        own = _own_properties(action)
        inputs = action.inputs if isinstance(action.inputs, dict) else {}
        if _depth(action) > MAX_ACTION_DEPTH:
            findings.append(GateFinding("ACTION_DEPTH_OVER_LIMIT", package, flow, action.path,
                                        f"depth {_depth(action)} > {MAX_ACTION_DEPTH}"))
        if action.type == "ParseJson":
            for where in _schema_patterns(inputs.get("schema", {})):
                findings.append(GateFinding("PARSE_JSON_PATTERN", package, flow, action.path, where))
        if action.type == "SetVariable" and inputs.get("value", "") == "":
            findings.append(GateFinding("BLANK_SET_VARIABLE", package, flow, action.path,
                                        "the designer treats a blank value as missing (rule 15)"))
        if _formatter_raw_lt(own):
            findings.append(GateFinding("FORMATTER_RAW_LT", package, flow, action.path,
                                        "raw '<' in SharePoint formatter JSON (rule 16)"))
        findings.extend(_string_findings(own, package, flow, action.path))

    for name, trigger in (definition.get("triggers") or {}).items():
        findings.extend(_string_findings(trigger, package, flow, f"trigger:{name}"))
    findings.extend(_string_findings(definition.get("outputs") or {}, package, flow, "outputs"))
    return findings


def check_package(source: str | Path, label: str | None = None) -> list[GateFinding]:
    """Check every flow in an import ZIP, export folder or bundle ZIP."""
    source = Path(source)
    package = load_package(source)
    label = label or source.name
    findings: list[GateFinding] = []
    for flow in package.flows:
        nested = flow.flow_id.rsplit(":", 1)[0] if ":" in flow.flow_id else ""
        flow_label = f"{nested}:{flow.display_name}" if nested else flow.display_name
        findings.extend(check_definition(flow.definition, label, flow_label))
    return findings


def check_folder(folder: str | Path) -> tuple[list[str], list[GateFinding]]:
    """Check every flow ZIP in a folder. Returns (checked ZIP names, findings).

    Readable ZIPs without a flow definition are skipped; malformed packages fail the scan.
    """
    checked: list[str] = []
    findings: list[GateFinding] = []
    for path in sorted(Path(folder).glob("*.zip")):
        try:
            findings.extend(check_package(path))
        except NoFlowDefinitionsError:
            continue
        checked.append(path.name)
    return checked, findings
