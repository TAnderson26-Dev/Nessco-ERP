"""Generate diagnostic manifests from built flow packages (design Phase 3, Addendum A2)."""

from __future__ import annotations

import collections
import json
import re
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from . import DIAGNOSTIC_SCHEMA_VERSION, ENGINE_VERSION
from .flowpkg import (FILTER_RE, LIST_GUID_RE, LIST_TITLE_RE, Action, FlowPackage, extract_stops,
                      is_expression, load_package)

REGISTRY = Path(__file__).parent / "registry"
ERP_SITE_MARKER = "/sites/HoustonOperationsERP"
WRITE_OPERATIONS = {"PostItem", "PatchItem", "DeleteItem", "CreateFile", "UpdateFile", "DeleteFile",
                    "CopyFileAsync", "MoveFileAsync", "CreateFolder", "UpdateFileProperties"}
WRITE_METHODS = {"POST", "PATCH", "MERGE", "PUT", "DELETE"}


def load_components() -> list[dict[str, Any]]:
    return json.loads((REGISTRY / "components.json").read_text())["components"]


def match_component(file_name: str, components: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    for comp in components or load_components():
        pattern = comp.get("packagePattern")
        if not pattern:
            continue
        m = re.match(pattern, file_name)
        if m:
            groups = m.groupdict()
            cid = comp["componentId"]
            for key, val in groups.items():
                if val:
                    cid = cid.replace(f"<{key}>", val)
            return {"componentId": cid, "version": groups.get("version"), "registry": comp}
    return {"componentId": "UNKNOWN", "version": None, "registry": None}


def git_commit() -> str | None:
    try:
        out = subprocess.run(["git", "rev-parse", "HEAD"], capture_output=True, text=True, check=True,
                             cwd=Path(__file__).resolve().parents[2])
        dirty = subprocess.run(["git", "status", "--porcelain"], capture_output=True, text=True,
                               cwd=Path(__file__).resolve().parents[2]).stdout.strip()
        return out.stdout.strip() + ("+dirty" if dirty else "")
    except (OSError, subprocess.CalledProcessError):
        return None


def _params(action: Action) -> dict[str, Any]:
    inputs = action.inputs if isinstance(action.inputs, dict) else {}
    return inputs.get("parameters", {}) or {}


def describe_action(action: Action) -> dict[str, Any] | None:
    """Return the data-access facts for one connector action, or None for non-connector actions."""
    if action.type not in ("OpenApiConnection", "OpenApiConnectionWebhook", "Http"):
        return None
    inputs = action.inputs if isinstance(action.inputs, dict) else {}
    params = _params(action)
    op = (inputs.get("host") or {}).get("operationId") or action.type
    dataset = params.get("dataset") or params.get("source")
    fact: dict[str, Any] = {"path": action.path, "operation": op, "dataset": dataset}
    table = params.get("table")
    if table:
        fact["table"] = table
    if op == "HttpRequest":
        method = str(params.get("parameters/method", "GET")).upper()
        uri = str(params.get("parameters/uri", ""))
        fact["method"] = method
        fact["uri"] = uri
        guids = LIST_GUID_RE.findall(uri)
        titles = LIST_TITLE_RE.findall(uri)
        if guids:
            fact["listGuids"] = guids
        if titles:
            fact["listTitles"] = titles
        filt = FILTER_RE.findall(uri)
        if filt:
            fact["filter"] = filt
        body = params.get("parameters/body")
        if isinstance(body, dict) and method in WRITE_METHODS:
            if isinstance(body.get("formValues"), list):
                # ValidateUpdateListItem: the fields are the FieldName entries, not the wrapper keys.
                fact["writtenFields"] = sorted({fv.get("FieldName") for fv in body["formValues"]
                                                if isinstance(fv, dict) and fv.get("FieldName")})
            elif re.search(r"/items(\(|$|\?|/ValidateUpdateListItem)", uri.split("?")[0] + "?", re.IGNORECASE) \
                    and "/fields" not in uri.lower():
                fact["writtenFields"] = sorted(k for k in body if not k.startswith("__") and k != "odata.type")
            else:
                fact["bodyKeys"] = sorted(body)
        fact["isWrite"] = method in WRITE_METHODS
    else:
        if "$filter" in params:
            fact["filter"] = [params["$filter"]]
        written = sorted(k[5:] for k in params if k.startswith("item/"))
        if written:
            fact["writtenFields"] = written
        fact["isWrite"] = op in WRITE_OPERATIONS
        if op in ("CopyFileAsync", "CopyFolderAsync") and params.get("parameters/destinationDataset"):
            # A copy only writes at the destination; the source site is read.
            fact["readsDataset"] = dataset
            dataset = fact["dataset"] = params["parameters/destinationDataset"]
    fact["targetsErpSite"] = bool(dataset and ERP_SITE_MARKER.lower() in str(dataset).lower())
    return fact


def build_flow_manifest(flow) -> dict[str, Any]:
    access = [fact for fact in (describe_action(a) for a in flow.actions) if fact]
    stops = extract_stops(flow)
    source_writes = [a["path"] for a in access if a.get("isWrite") and a.get("dataset")
                     and not a["targetsErpSite"] and not is_expression(str(a["dataset"]))]
    lists: dict[str, set[str]] = collections.defaultdict(set)
    for a in access:
        for key in ("table",):
            if a.get(key) and not is_expression(a[key]):
                lists[a[key]].add(a["operation"])
        for g in a.get("listGuids", []):
            if not is_expression(g):
                lists[g].add(a["operation"])
        for t in a.get("listTitles", []):
            if not is_expression(t):
                lists[t].add(a["operation"])
    written_by_list: dict[str, set[str]] = collections.defaultdict(set)
    for a in access:
        target = a.get("table") or (a.get("listGuids") or a.get("listTitles") or [None])[0]
        if target and a.get("writtenFields"):
            written_by_list[target].update(a["writtenFields"])
    return {
        "flowId": flow.flow_id,
        "displayName": flow.display_name,
        "triggers": {name: {"type": t.get("type"),
                            "operation": ((t.get("inputs") or {}).get("host") or {}).get("operationId"),
                            "recurrence": t.get("recurrence")}
                     for name, t in flow.triggers.items()},
        "actionCount": len(flow.actions),
        "actionTypes": dict(sorted(collections.Counter(a.type for a in flow.actions).items())),
        "scopes": [a.path for a in flow.actions if a.type == "Scope"],
        "dataAccess": access,
        "listsReferenced": {k: sorted(v) for k, v in sorted(lists.items())},
        "fieldsWritten": {k: sorted(v) for k, v in sorted(written_by_list.items())},
        "assertCodes": sorted({s["code"] for s in stops}),
        "stops": stops,
        "terminates": [{"path": a.path, "status": (a.inputs or {}).get("runStatus")}
                       for a in flow.actions if a.type == "Terminate"],
        "nonErpSiteWrites": source_writes,
    }


def build_manifest(package: FlowPackage) -> dict[str, Any]:
    comp = match_component(package.source.name)
    reg = comp["registry"] or {}
    flows = [build_flow_manifest(f) for f in package.flows]
    return {
        "diagnosticSchemaVersion": DIAGNOSTIC_SCHEMA_VERSION,
        "engineVersion": ENGINE_VERSION,
        "generatedUtc": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
        "manifestGenerationCommit": git_commit(),
        "commitNote": "Commit at manifest generation time, not necessarily the commit that built the package.",
        "package": {"file": package.source.name, "sha256": package.sha256,
                    "displayName": package.details.get("displayName"),
                    "createdTime": package.details.get("createdTime")},
        "componentId": comp["componentId"],
        "packageVersion": comp["version"],
        "builders": reg.get("builders", []),
        "tests": reg.get("tests", []),
        "dependsOn": reg.get("dependsOn", []),
        "outputsTo": reg.get("outputsTo", []),
        "flows": flows,
        "warnings": [f"NON_ERP_SITE_WRITE: {p}" for f in flows for p in f["nonErpSiteWrites"]]
                    + ([] if comp["registry"] else ["COMPONENT_UNREGISTERED: add a pattern to registry/components.json"]),
    }


def write_manifest(source: str | Path, out_dir: str | Path) -> Path:
    package = load_package(source)
    manifest = build_manifest(package)
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    out = out_dir / f"{Path(source).stem}.manifest.json"
    out.write_text(json.dumps(manifest, indent=2) + "\n")
    return out
