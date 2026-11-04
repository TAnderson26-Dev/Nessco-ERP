"""Analyze an ERP Flow Inventory export: which flows run in the tenant, which repo version each one is,
and whether the flows the pipeline depends on are actually on.

Facts tagged OBSERVED come straight from the Power Automate Management connector. Version identification
is DERIVED when full definitions were exported (exact diff against every built package) and INFERRED when
only the connector's definition summary was available (action/operation fingerprint).
"""

from __future__ import annotations

from collections import Counter, defaultdict
from pathlib import Path
import json
import re
from typing import Any
import zipfile

from .flowdiff import diff_flows
from .flowpkg import Flow, load_package, walk_actions
from .ingest import package_files
from .manifest import load_components, match_component
from .pipeline import DEFAULT_BASELINE, RELEASES, _ListResolver, describe_flow, load_lists

SCHEMA = "ERP-FLOW-INVENTORY-1"
NON_DEPLOYABLE = ("STARTER-", "WORKER", "UNKNOWN")
CHAIN_HOLDING = ("intake log", "source documents", "processing queue", "pdf queue", "import exceptions",
                 "import runs", "staging")


def _vkey(version: str | None) -> tuple[int, ...]:
    """Numeric sort key; non-numeric parts (export, r2) sort as 0 so mixed versions never raise."""
    return tuple(int(p) if p.isdigit() else 0 for p in re.split(r"[.\-r]+", str(version or "0").lstrip("v")) if p)


def _finding(severity: str, code: str, tag: str, fact: str, **extra: Any) -> dict[str, Any]:
    return {"severity": severity, "code": code, "tag": tag, "fact": fact, **extra}


def load_flow_export(source: str | Path) -> dict[str, Any]:
    files = package_files(source)
    roots = []
    for name, data in files.items():
        if name.rsplit("/", 1)[-1] == "START.json":
            try:
                doc = json.loads(data.decode("utf-8-sig"))
            except ValueError:
                continue
            if doc.get("schemaVersion") == SCHEMA:
                roots.append(name.rsplit("/", 1)[0] if "/" in name else "")
    if not roots:
        raise ValueError(f"{source}: no START.json with schemaVersion {SCHEMA}")
    root = sorted(roots)[-1]
    prefix = root + "/" if root else ""

    def doc(name: str) -> Any:
        data = files.get(prefix + name)
        return json.loads(data.decode("utf-8-sig")) if data is not None else None

    exp: dict[str, Any] = {"root": root, "start": doc("START.json"), "complete": doc("COMPLETE.json"),
                           "errors": doc("errors.json") or [], "environments": doc("environments.json") or {},
                           "mine": {}, "admin": {}, "definitions": {}}
    for name, data in files.items():
        if not name.startswith(prefix):
            continue
        base = name[len(prefix):]
        if "/" in base or not base.endswith(".json"):
            continue
        for kind, pat in (("mine", r"^flows-(.+)\.json$"), ("admin", r"^admin-flows-(.+)\.json$"),
                          ("definitions", r"^definition-(.+)\.json$")):
            m = re.match(pat, base)
            if m:
                exp[kind][m.group(1)] = json.loads(data.decode("utf-8-sig"))
    return exp


def _fingerprint_summary(summary: dict[str, Any] | None) -> Counter:
    return Counter((str(a.get("type", "")).lower(), str(a.get("swaggerOperationId") or "").lower())
                   for a in (summary or {}).get("actions") or [])


def _fingerprint_flow(flow: Flow) -> Counter:
    return Counter((a.type.lower(), str((a.inputs or {}).get("host", {}).get("operationId", "") if
                                        isinstance(a.inputs, dict) else "").lower()) for a in flow.actions)


def _similarity(a: Counter, b: Counter) -> float:
    if not a and not b:
        return 1.0
    inter = sum((a & b).values())
    union = sum((a | b).values())
    return inter / union if union else 0.0


def repo_flows(releases: Path = RELEASES, exports: Path | None = RELEASES.parent / "exports") -> list[dict[str, Any]]:
    """Every flow in every built package (and saved deployed exports), with its component and version.

    Bundles (e.g. Processor Handoffs) ship other components' flows; those map to the component whose
    stand-alone package has the same display name."""
    comps = load_components()
    out = []
    for folder, kind in ((releases, "BUILT"), (exports, "EXPORT")):
        for path in sorted(folder.glob("*.zip")) if folder and folder.exists() else []:
            comp = match_component(path.name, comps)
            if comp["componentId"].startswith(NON_DEPLOYABLE):
                continue
            try:
                pkg = load_package(path)
            except (ValueError, OSError, KeyError, json.JSONDecodeError, zipfile.BadZipFile):
                continue
            for flow in pkg.flows:
                out.append({"package": path.name, "kind": kind, "componentId": comp["componentId"],
                            "version": comp["version"] or (None if kind == "BUILT" else "export"),
                            "bundle": len(pkg.flows) > 1, "displayName": flow.display_name, "flow": flow,
                            "fingerprint": _fingerprint_flow(flow)})
    owner = {}
    # Superseded stand-alone packages in packages/archive still name the components their bundled copies belong to.
    archive = releases.parent / "archive" if releases else None
    for path in sorted(archive.glob("*.zip")) if archive and archive.exists() else []:
        comp = match_component(path.name, comps)
        try:
            pkg = load_package(path)
        except (ValueError, OSError, KeyError, json.JSONDecodeError, zipfile.BadZipFile):
            continue
        if len(pkg.flows) == 1 and not comp["componentId"].startswith(NON_DEPLOYABLE):
            owner[pkg.flows[0].display_name.strip().lower()] = comp["componentId"]
    owner.update({r["displayName"].strip().lower(): r["componentId"] for r in out if not r["bundle"]})
    for r in out:
        if r["bundle"]:
            r["componentId"] = owner.get(r["displayName"].strip().lower(), r["componentId"])
    return out


def _deployed_flow(raw: dict[str, Any]) -> Flow | None:
    props = raw.get("properties") or {}
    definition = props.get("definition") or raw.get("definition")
    if not isinstance(definition, dict) or not definition.get("actions"):
        return None
    flow = Flow(flow_id=raw.get("name", ""), display_name=props.get("displayName", ""),
                definition=definition, triggers=definition.get("triggers", {}))
    flow.actions = list(walk_actions(definition.get("actions", {})))
    return flow


def _identify(entry: dict[str, Any], deployed: Flow | None, repo: list[dict[str, Any]]) -> dict[str, Any]:
    by_name = [r for r in repo if r["displayName"].strip().lower() == entry["displayName"].strip().lower()]
    basis = "DISPLAY_NAME"
    candidates = by_name
    fp = _fingerprint_flow(deployed) if deployed else _fingerprint_summary(entry.get("definitionSummary"))
    if not candidates and fp:
        scored = sorted(((r, _similarity(fp, r["fingerprint"])) for r in repo), key=lambda x: -x[1])
        candidates = [r for r, s in scored if s >= 0.85 and s == scored[0][1]]
        basis = "FINGERPRINT"
    if not candidates:
        return {"componentId": None, "basis": None}
    if deployed:
        diffs = []
        for r in candidates:
            d = diff_flows(r["flow"], deployed)
            changes = len(d["addedInDeployed"]) + len(d["missingFromDeployed"]) + len(d["changed"]) + \
                len(d["triggerChangedKeys"]) + len(d["parameterChangedKeys"])
            diffs.append((changes, r, d))
        diffs.sort(key=lambda x: (x[0], [-p for p in _vkey(x[1]["version"])]))
        changes, best, d = diffs[0]
        return {"componentId": best["componentId"], "basis": basis, "versionTag": "DERIVED",
                "version": best["version"], "package": best["package"], "identical": changes == 0,
                "changes": changes, "diff": {k: d[k] for k in ("addedInDeployed", "missingFromDeployed",
                                                              "triggerChangedKeys")} | {
                    "changed": [c["path"] for c in d["changed"]][:25]}}
    scored = sorted(((_similarity(fp, r["fingerprint"]), r) for r in candidates),
                    key=lambda x: (-x[0], [-p for p in _vkey(x[1]["version"])]))
    sim, best = scored[0]
    ties = [r["version"] for s, r in scored if s == sim]
    return {"componentId": best["componentId"], "basis": basis, "versionTag": "INFERRED",
            "version": best["version"] if len(ties) == 1 else None, "versionCandidates": ties,
            "package": best["package"], "similarity": round(sim, 3)}


def _is_manual(flow: Flow) -> bool:
    """Button/HTTP-request triggered flows are one-shot tools; their absence from the tenant is not a gap."""
    return bool(flow.triggers) and all(str(t.get("type", "")).lower() == "request" for t in flow.triggers.values())


def _trigger_key(flow: Flow) -> tuple | None:
    for t in flow.triggers.values():
        inputs = t.get("inputs") or {}
        params = inputs.get("parameters") or {}
        op = (inputs.get("host") or {}).get("operationId")
        if op and params.get("dataset"):
            return (op, str(params.get("dataset")).lower().rstrip("/"), str(params.get("table", "")).lower())
    return None


def analyze_flows(source: str | Path, pipeline: dict[str, Any] | None = None,
                  releases: Path = RELEASES, baseline: str | Path | None = None) -> dict[str, Any]:
    exp = load_flow_export(source)
    repo = repo_flows(releases)
    findings: list[dict[str, Any]] = []
    complete = exp["complete"] or {}
    if not exp["complete"]:
        findings.append(_finding("DEFECT", "EXPORT_NOT_COMPLETE", "OBSERVED",
                                 "COMPLETE.json is missing: the inventory run stopped before the end."))
    for e in exp["errors"]:
        code = e.get("code", "ERROR")
        sev = "INFO" if code in ("DEFINITIONS_NOT_AVAILABLE", "ADMIN_LIST_NOT_AVAILABLE") else "WARN"
        findings.append(_finding(sev, "EXPORT_" + code, "OBSERVED",
                                 f"{e.get('resource')}: {code} (HTTP {e.get('statusCode')}).",
                                 detail=e.get("detail")))
    env_names = {e.get("name"): (e.get("properties") or {}).get("displayName")
                 for e in (exp["environments"].get("value") or [])}

    flows: dict[str, dict[str, Any]] = {}
    for env, doc in exp["mine"].items():
        for raw in doc.get("value") or []:
            p = raw.get("properties") or {}
            flows[raw.get("name")] = {
                "flowId": raw.get("name"), "environment": env, "environmentName": env_names.get(env),
                "displayName": p.get("displayName", ""), "state": p.get("state"), "mine": True,
                "createdTime": p.get("createdTime"), "lastModifiedTime": p.get("lastModifiedTime"),
                "connectors": sorted({str((c or {}).get("id", k)).rsplit("/", 1)[-1] for k, c in
                                      (p.get("connectionReferences") or {}).items()}) if isinstance(
                    p.get("connectionReferences"), dict) else None,
                "triggers": [f"{t.get('type')}/{t.get('kind')}" for t in
                             (p.get("definitionSummary") or {}).get("triggers") or []],
                "definitionSummary": p.get("definitionSummary"),
                "suspension": p.get("estimatedSuspensionData")}
    others = []
    for env, doc in exp["admin"].items():
        for raw in doc.get("value") or []:
            if raw.get("name") not in flows:
                p = raw.get("properties") or {}
                others.append({"flowId": raw.get("name"), "environment": env, "displayName": p.get("displayName"),
                               "state": p.get("state"), "creator": (p.get("creator") or {}).get("userId")})

    resolver = _ListResolver(load_lists(baseline or DEFAULT_BASELINE)) if exp["definitions"] else None
    deployed_access: dict[str, Any] = {}
    for fid, f in flows.items():
        raw = exp["definitions"].get(fid)
        deployed = _deployed_flow(raw) if raw else None
        f["definitionExported"] = deployed is not None
        f["identity"] = _identify(f, deployed, repo)
        if deployed:
            f["triggerKey"] = _trigger_key(deployed)
            try:
                d = describe_flow(deployed, resolver)
                writes = sorted({ref.get("title") or ref.get("key") for a in d["access"] if a["isWrite"]
                                 for ref in a["lists"]})
                reads = sorted({ref.get("title") or ref.get("key") for a in d["access"] if not a["isWrite"]
                                for ref in a["lists"]})
                deployed_access[f"{f['displayName']} [{fid}]"] = {"writes": writes, "reads": reads, "triggers": [
                    (t.get("list") or {}).get("title") or t.get("type") for t in d["triggers"]]}
            except Exception as exc:  # deployed definitions may hold shapes the repo builders never emit
                deployed_access[f"{f['displayName']} [{fid}]"] = {"error": f"{type(exc).__name__}: {exc}"}

    started = [f for f in flows.values() if f["state"] == "Started"]
    for f in flows.values():
        s = f.get("suspension") or {}
        if f["state"] == "Suspended":
            findings.append(_finding("DEFECT", "FLOW_SUSPENDED", "OBSERVED",
                                     f"'{f['displayName']}' is Suspended and does not run.", flow=f["displayName"],
                                     suspension=s))
        elif s.get("reason") and f["state"] == "Started":
            findings.append(_finding("WARN", "FLOW_SUSPENSION_PENDING", "OBSERVED",
                                     f"'{f['displayName']}' is estimated to be suspended ({s.get('reason')}, "
                                     f"{s.get('time')}).", flow=f["displayName"], suspension=s))
    by_comp: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for f in started:
        if f["identity"].get("componentId"):
            by_comp[f["identity"]["componentId"]].append(f)
    for comp, fs in sorted(by_comp.items()):
        if len(fs) > 1:
            findings.append(_finding("WARN", "DUPLICATE_ACTIVE_FLOWS", fs[0]["identity"].get("versionTag", "OBSERVED"),
                                     f"{len(fs)} started flows are {comp}: " + ", ".join(
                                         f"'{x['displayName']}' ({x['identity'].get('version') or '?'})" for x in fs)
                                     + "; the same work may be done twice.", componentId=comp,
                                     flows=[x["displayName"] for x in fs]))
    same_trigger: dict[tuple, list[str]] = defaultdict(list)
    for f in started:
        if f.get("triggerKey"):
            same_trigger[f["triggerKey"]].append(f["displayName"])
    for key, names in same_trigger.items():
        if len(names) > 1:
            findings.append(_finding("WARN", "SAME_SOURCE_TRIGGER", "DERIVED",
                                     f"{len(names)} started flows fire on the same trigger {key[0]} "
                                     f"{key[1]} {key[2]}: {', '.join(names)}.", flows=names))
    for f in flows.values():
        ident = f["identity"]
        if ident.get("versionTag") == "DERIVED" and not ident.get("identical"):
            findings.append(_finding("WARN", "DEPLOYED_DEFINITION_DRIFT", "DERIVED",
                                     f"'{f['displayName']}' ({f['state']}) matches no built package exactly; closest "
                                     f"is {ident['package']} with {ident['changes']} difference(s).",
                                     flow=f["displayName"], **ident))
        if not ident.get("componentId") and f["state"] == "Started":
            findings.append(_finding("INFO", "UNMAPPED_FLOW", "OBSERVED",
                                     f"Started flow '{f['displayName']}' matches no repository component.",
                                     flow=f["displayName"], triggers=f["triggers"], connectors=f["connectors"]))
    latest: dict[str, dict[str, Any]] = {}
    for r in repo:
        if r["kind"] != "BUILT" or _is_manual(r["flow"]):
            continue
        cur = latest.get(r["componentId"])
        if not cur or _vkey(r["version"]) > _vkey(cur["version"]):
            latest[r["componentId"]] = r
    deployed_comps = {f["identity"].get("componentId") for f in flows.values()}
    not_deployed = sorted(c for c in latest if c not in deployed_comps)
    if flows and not_deployed:
        findings.append(_finding("INFO", "COMPONENT_NOT_DEPLOYED", "DERIVED",
                                 f"{len(not_deployed)} built automatic (non-manual) component(s) have no flow with a matching name or "
                                 "fingerprint: " + ", ".join(not_deployed) + ".", components=not_deployed))
    for comp, r in sorted(latest.items()):
        live = [f for f in by_comp.get(comp, []) if f["identity"].get("version")]
        if live and all(f["identity"]["version"] != r["version"] for f in live):
            findings.append(_finding("INFO", "OLDER_VERSION_RUNNING", live[0]["identity"]["versionTag"],
                                     f"{comp}: running {', '.join(sorted({f['identity']['version'] for f in live}))}; "
                                     f"latest built is {r['version']} ({r['package']}).", componentId=comp))
    order = {"DEFECT": 0, "WARN": 1, "INFO": 2}
    findings.sort(key=lambda f: (order.get(f["severity"], 3), f["code"]))
    return {
        "schemaVersion": "ERP-FLOW-REPORT-1", "runId": (exp["start"] or {}).get("runId"),
        "export": {"status": complete.get("status", "NOT_COMPLETE"), "environments": len(env_names),
                   "flows": len(flows), "definitions": sum(1 for f in flows.values() if f["definitionExported"]),
                   "otherUsersFlows": len(others), "errors": len(exp["errors"])},
        "counts": dict(Counter(f["severity"] for f in findings)), "findings": findings,
        "flows": sorted(({k: v for k, v in f.items() if k not in ("definitionSummary", "triggerKey")}
                         for f in flows.values()), key=lambda f: (f["state"] != "Started", f["displayName"])),
        "otherFlows": others, "deployedAccess": deployed_access,
        "startedComponents": {c: [f["displayName"] for f in fs] for c, fs in sorted(by_comp.items())},
    }


def link_chain(health: dict[str, Any], flows: dict[str, Any], pipeline: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Files that stall at a holding list: are the flows that should move them on actually running?"""
    if not pipeline:
        return []
    started = set(flows.get("startedComponents") or {})
    out = []
    lists = pipeline.get("lists") or {}
    for f in health.get("findings") or []:
        if f["code"] != "STALLED_BEFORE_TARGET_LISTS":
            continue
        reached = {l.lower() for ex in f.get("examples") or [] for l in ex.get("lists", [])}
        for key, node in lists.items():
            title = str(node.get("title") or "")
            if title.lower() not in reached:
                continue
            consumers = set(node.get("readers") or {}) | set(node.get("triggers") or [])
            movers = sorted(c for c in consumers if any(
                c in (n.get("writers") or {}) and not any(h in str(n.get("title", "")).lower() for h in CHAIN_HOLDING)
                for n in lists.values()))
            lib_num = re.match(r"\d{6}", str(f.get("library") or ""))
            movers = [c for c in movers if not re.fullmatch(r"INTAKE-\d{6}", c)
                      or (lib_num and c == f"INTAKE-{lib_num.group(0)}")]
            if not movers:
                continue
            running = [c for c in movers if c in started]
            sev, code = ("WARN", "CHAIN_CONSUMER_RUNNING") if running else ("DEFECT", "CHAIN_CONSUMER_NOT_RUNNING")
            out.append(_finding(sev, code, "DERIVED",
                                f"{f['library']}: {f['count']} {f['extension']} file(s) stop at {title}. Flows that read "
                                f"it and write onward lists: {', '.join(movers)}; started in the tenant: "
                                f"{', '.join(running) or 'none'}.", library=f["library"], list=title,
                                movers=movers, running=running))
    return out


def render_markdown(r: dict[str, Any]) -> str:
    e = r["export"]
    lines = [f"# ERP Flow Inventory — {r['runId']}", "",
             f"Export {e['status']} · {e['environments']} environment(s) · {e['flows']} flows owned by the run "
             f"account · {e['definitions']} full definitions · {e['otherUsersFlows']} other users' flows · "
             f"{e['errors']} export errors", "",
             "Severity counts: " + ", ".join(f"{k} {v}" for k, v in sorted(r["counts"].items())), "",
             "## Findings", ""]
    for f in r["findings"]:
        lines.append(f"- **{f['severity']} {f['code']}** [{f['tag']}] {f['fact']}")
        if f.get("detail"):
            lines.append(f"  - detail: `{str(f['detail'])[:400]}`")
    lines += ["", "## Flows", "", "| Flow | State | Component | Version | Basis | Modified | Triggers |",
              "|---|---|---|---|---|---|---|"]
    for f in r["flows"]:
        i = f["identity"]
        version = i.get("version") or "/".join(v for v in i.get("versionCandidates") or [] if v) or ""
        if i.get("versionTag") == "DERIVED":
            version += " (exact)" if i.get("identical") else f" (+{i.get('changes')} changes)"
        lines.append(f"| {f['displayName']} | {f['state']} | {i.get('componentId') or ''} | {version} | "
                     f"{(i.get('basis') or '') + (' ' + i.get('versionTag', '') if i.get('versionTag') else '')} | "
                     f"{f['lastModifiedTime']} | {', '.join(f['triggers'])} |")
    if r["deployedAccess"]:
        lines += ["", "## What the deployed definitions read and write", ""]
        for name, a in sorted(r["deployedAccess"].items()):
            if "error" in a:
                lines.append(f"- {name}: not mapped ({a['error']})")
            else:
                lines.append(f"- {name}: triggers {a['triggers']}; writes {a['writes']}; reads {a['reads']}")
    return "\n".join(lines) + "\n"
