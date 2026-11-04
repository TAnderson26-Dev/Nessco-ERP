"""Read Power Automate flow packages (import/export ZIPs or extracted folders)."""

from __future__ import annotations

import hashlib
import io
import json
import re
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Iterator

GUID = r"[0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}"
ASSERT_RE = re.compile(r"int\('([^'@]{3,200})'\)")
LIST_GUID_RE = re.compile(r"lists\(guid'(" + GUID + r")'\)", re.IGNORECASE)
LIST_TITLE_RE = re.compile(r"getbytitle\('([^']+)'\)", re.IGNORECASE)
FILTER_RE = re.compile(r"[?&]\$filter=([^&'\"]+)")


class NoFlowDefinitionsError(ValueError):
    """The package is readable but contains no flow definitions."""


@dataclass
class Action:
    name: str
    path: str
    type: str
    raw: dict[str, Any]
    parent: str | None

    @property
    def inputs(self) -> Any:
        return self.raw.get("inputs", {})

    @property
    def run_after(self) -> dict[str, list[str]]:
        return self.raw.get("runAfter", {}) or {}


@dataclass
class Flow:
    flow_id: str
    display_name: str
    definition: dict[str, Any]
    triggers: dict[str, Any]
    actions: list[Action] = field(default_factory=list)


@dataclass
class FlowPackage:
    source: Path
    sha256: str
    details: dict[str, Any]
    flows: list[Flow]


def _read_members(source: Path) -> dict[str, bytes]:
    if source.is_dir():
        return {str(p.relative_to(source)).replace("\\", "/"): p.read_bytes()
                for p in source.rglob("*") if p.is_file()}
    with zipfile.ZipFile(source) as zf:
        return {n: zf.read(n) for n in zf.namelist() if not n.endswith("/")}


def _sha256(source: Path) -> str:
    h = hashlib.sha256()
    if source.is_dir():
        for p in sorted(source.rglob("*")):
            if p.is_file():
                h.update(str(p.relative_to(source)).encode())
                h.update(p.read_bytes())
    else:
        h.update(source.read_bytes())
    return h.hexdigest()


def walk_actions(actions: dict[str, Any], prefix: str = "", parent: str | None = None) -> Iterator[Action]:
    """Yield every action, including those nested in Scope/If/Foreach/Switch/Until."""
    for name, raw in (actions or {}).items():
        path = f"{prefix}{name}"
        yield Action(name=name, path=path, type=raw.get("type", ""), raw=raw, parent=parent)
        yield from walk_actions(raw.get("actions", {}), f"{path}/", name)
        if "else" in raw:
            yield from walk_actions(raw["else"].get("actions", {}), f"{path}/else/", name)
        for case_name, case in (raw.get("cases") or {}).items():
            yield from walk_actions(case.get("actions", {}), f"{path}/case:{case_name}/", name)
        if "default" in raw:
            yield from walk_actions(raw["default"].get("actions", {}), f"{path}/default/", name)


def _flows_from_members(members: dict[str, bytes], prefix: str = "") -> list[Flow]:
    flows = []
    for name, data in sorted(members.items()):
        if name.lower().endswith(".zip"):
            # Bundles such as ERP_Processor_Handoffs ship several import ZIPs inside one ZIP.
            with zipfile.ZipFile(io.BytesIO(data)) as inner:
                inner_members = {n: inner.read(n) for n in inner.namelist() if not n.endswith("/")}
            flows.extend(_flows_from_members(inner_members, f"{prefix}{name}:"))
            continue
        if not name.endswith("/definition.json") or "Microsoft.Flow/flows/" not in name:
            continue
        doc = json.loads(data.decode("utf-8-sig"))
        props = doc.get("properties", {})
        definition = props.get("definition", {})
        flow = Flow(
            flow_id=prefix + name.split("/")[-2],
            display_name=props.get("displayName", ""),
            definition=definition,
            triggers=definition.get("triggers", {}),
        )
        flow.actions = list(walk_actions(definition.get("actions", {})))
        flows.append(flow)
    return flows


def load_package(source: str | Path) -> FlowPackage:
    source = Path(source)
    members = _read_members(source)
    details = {}
    if "manifest.json" in members:
        details = json.loads(members["manifest.json"].decode("utf-8-sig")).get("details", {})
    flows = _flows_from_members(members)
    if not flows:
        raise NoFlowDefinitionsError(f"{source}: no Microsoft.Flow/flows/*/definition.json found")
    return FlowPackage(source=source, sha256=_sha256(source), details=details, flows=flows)


def iter_strings(value: Any) -> Iterator[str]:
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for k, v in value.items():
            yield from iter_strings(k)
            yield from iter_strings(v)
    elif isinstance(value, list):
        for v in value:
            yield from iter_strings(v)


def is_expression(text: str) -> bool:
    return text.startswith("@") or "@{" in text


READABLE_STOP_RE = re.compile(r"^@(?:json|int)\(outputs\('([^']+)'\)\)$")
STOP_PREFIXES = ("PORTAL STOP:", "INVENTORY STOP:", "ERP PDF STOP:", "PAIRED INTAKE:")


def extract_stops(flow: Flow) -> list[dict[str, Any]]:
    """Find every deliberate failure point and the code an operator would see.

    Three idioms exist in this repository:
      INT_LITERAL    int('CODE or message') inside any expression (older builders, PowerShell flows)
      READABLE_STOP  Compose <Name> = @json(outputs('<Name>_Details')) where <Name>_Details is the
                     literal message (build_erp_portal.stop, facelift v1.1.7+, restore r2+), or a
                     concat() that starts with a stop prefix and names the item (message None)
      TERMINATE      Terminate with runError.code
    """
    by_name = {a.name: a for a in flow.actions}
    stops = []
    for action in flow.actions:
        inputs = action.raw.get("inputs")
        if action.type == "Terminate" and isinstance(inputs, dict):
            err = inputs.get("runError") or {}
            if err.get("code"):
                stops.append({"kind": "TERMINATE", "code": err["code"], "path": action.path,
                              "message": err.get("message") if not is_expression(str(err.get("message", ""))) else None})
            continue
        if action.type == "Compose" and isinstance(inputs, str):
            m = READABLE_STOP_RE.match(inputs)
            source = by_name.get(m.group(1)) if m else None
            text = source.raw.get("inputs") if source is not None else None
            if isinstance(text, str) and not is_expression(text):
                stops.append({"kind": "READABLE_STOP", "code": action.name, "path": action.path,
                              "message": text})
                continue
            # Per-item readbacks build the message with the page name (Migrated_Canvas_Mismatch fired
            # live 2026-11-02 unregistered, ERR-0057).
            if isinstance(text, str) and m.group(1) == f"{action.name}_Details" \
                    and any(f"'{prefix}" in text for prefix in STOP_PREFIXES):
                stops.append({"kind": "READABLE_STOP", "code": action.name, "path": action.path,
                              "message": None})
                continue
        for text in iter_strings(inputs):
            for literal in ASSERT_RE.findall(text):
                stops.append({"kind": "INT_LITERAL", "code": literal, "path": action.path, "message": literal})
    return stops
