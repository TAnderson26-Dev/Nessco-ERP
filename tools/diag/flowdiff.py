"""Deployed-vs-built flow definition diff (Addendum A7, design Phase 9).

Typical use: compare a live export (Power Automate > Export > Package) with the
release ZIP the repository built, to prove what is actually running.
"""

from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path
from typing import Any

from .flowpkg import Flow, load_package

# Values that legitimately differ between import and export of the same flow.
_VOLATILE_KEYS = {"metadata", "operationMetadataId", "trackedProperties", "description"}
_CONNECTION_RE = re.compile(r"(shared_[a-z0-9]+)(?:[-_][0-9a-f-]{8,}|_\d+)?", re.IGNORECASE)


def _normalize(value: Any) -> Any:
    if isinstance(value, dict):
        out = {}
        for k, v in value.items():
            if k in _VOLATILE_KEYS:
                continue
            if k == "runAfter" and not v:
                continue
            if k == "connectionName" or k == "connection":
                out[k] = "<connection>"
                continue
            if k == "host" and isinstance(v, dict):
                v = {hk: hv for hk, hv in v.items() if hk not in ("connectionName", "connection")}
                v["apiId"] = _CONNECTION_RE.sub(r"\1", str(v.get("apiId", ""))) if v.get("apiId") else None
                v = {hk: hv for hk, hv in v.items() if hv is not None}
            out[k] = _normalize(v)
        return out
    if isinstance(value, list):
        return [_normalize(v) for v in value]
    return value


def _digest(value: Any) -> str:
    return hashlib.sha256(json.dumps(value, sort_keys=True).encode()).hexdigest()[:16]


def _shallow(raw: dict[str, Any]) -> dict[str, Any]:
    """Action body without nested child actions, so a child change is reported once, on the child."""
    return {k: v for k, v in raw.items() if k not in ("actions", "else", "cases", "default")}


def _changed_keys(a: Any, b: Any, prefix: str = "") -> list[str]:
    if isinstance(a, dict) and isinstance(b, dict):
        keys = []
        for k in sorted(set(a) | set(b)):
            if a.get(k) != b.get(k):
                keys.extend(_changed_keys(a.get(k), b.get(k), f"{prefix}{k}."))
        return keys
    return [prefix.rstrip(".") or "<value>"] if a != b else []


def diff_flows(built: Flow, deployed: Flow) -> dict[str, Any]:
    b_actions = {a.path: _normalize(_shallow(a.raw)) for a in built.actions}
    d_actions = {a.path: _normalize(_shallow(a.raw)) for a in deployed.actions}
    changed = []
    for path in sorted(set(b_actions) & set(d_actions)):
        if b_actions[path] != d_actions[path]:
            changed.append({"path": path, "changedKeys": _changed_keys(b_actions[path], d_actions[path])[:25],
                            "builtDigest": _digest(b_actions[path]), "deployedDigest": _digest(d_actions[path])})
    trig_b, trig_d = _normalize(built.triggers), _normalize(deployed.triggers)
    params_b = _normalize(built.definition.get("parameters", {}))
    params_d = _normalize(deployed.definition.get("parameters", {}))
    result = {
        "built": {"flowId": built.flow_id, "displayName": built.display_name, "actionCount": len(b_actions)},
        "deployed": {"flowId": deployed.flow_id, "displayName": deployed.display_name, "actionCount": len(d_actions)},
        "addedInDeployed": sorted(set(d_actions) - set(b_actions)),
        "missingFromDeployed": sorted(set(b_actions) - set(d_actions)),
        "changed": changed,
        "triggerChangedKeys": _changed_keys(trig_b, trig_d),
        "parameterChangedKeys": [k for k in _changed_keys(params_b, params_d) if not k.startswith("$connections")],
    }
    result["identical"] = not any(result[k] for k in
                                  ("addedInDeployed", "missingFromDeployed", "changed",
                                   "triggerChangedKeys", "parameterChangedKeys"))
    result["code"] = "DEPLOYED_MATCHES_BUILT" if result["identical"] else "DEPLOYED_DEFINITION_DRIFT"
    return result


def _pair(built_flows: list[Flow], deployed_flows: list[Flow]) -> list[tuple[Flow, Flow]]:
    if len(built_flows) == 1 and len(deployed_flows) == 1:
        return [(built_flows[0], deployed_flows[0])]
    by_name = {f.display_name: f for f in deployed_flows}
    return [(b, by_name[b.display_name]) for b in built_flows if b.display_name in by_name]


def diff_packages(built: str | Path, deployed: str | Path) -> dict[str, Any]:
    b_pkg, d_pkg = load_package(built), load_package(deployed)
    pairs = _pair(b_pkg.flows, d_pkg.flows)
    paired_b = {b.flow_id for b, _ in pairs}
    paired_d = {d.flow_id for _, d in pairs}
    diffs = [diff_flows(b, d) for b, d in pairs]
    return {
        "built": {"file": b_pkg.source.name, "sha256": b_pkg.sha256},
        "deployed": {"file": d_pkg.source.name, "sha256": d_pkg.sha256},
        "flows": diffs,
        "unpairedBuilt": [f.display_name for f in b_pkg.flows if f.flow_id not in paired_b],
        "unpairedDeployed": [f.display_name for f in d_pkg.flows if f.flow_id not in paired_d],
        "code": "DEPLOYED_MATCHES_BUILT" if diffs and all(d["identical"] for d in diffs)
                and len(diffs) == len(b_pkg.flows) == len(d_pkg.flows) else "DEPLOYED_DEFINITION_DRIFT",
    }


def render_text(result: dict[str, Any]) -> str:
    lines = [f"{result['code']}: built {result['built']['file']} vs deployed {result['deployed']['file']}"]
    for f in result["flows"]:
        lines.append(f"- {f['built']['displayName']}: {f['code']} "
                     f"(built {f['built']['actionCount']} actions, deployed {f['deployed']['actionCount']})")
        for p in f["missingFromDeployed"][:40]:
            lines.append(f"    missing in deployed: {p}")
        for p in f["addedInDeployed"][:40]:
            lines.append(f"    added in deployed:   {p}")
        for c in f["changed"][:60]:
            lines.append(f"    changed: {c['path']} [{', '.join(c['changedKeys'][:6])}]")
        if f["triggerChangedKeys"]:
            lines.append(f"    trigger changed: {', '.join(f['triggerChangedKeys'][:10])}")
    for name in result["unpairedBuilt"]:
        lines.append(f"- built flow with no deployed match: {name}")
    for name in result["unpairedDeployed"]:
        lines.append(f"- deployed flow with no built match: {name}")
    return "\n".join(lines)
