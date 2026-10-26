"""Analyze a diagnostic evidence package (design Phases 4, 5, 7, 17, 24).

Input folder (or ZIP) layout::

    evidence.json   run records + checkpoints + captured errors (schemas/evidence-package.schema.json)
    COMPLETE.json   written last by the collector; absence => INCOMPLETE_PACKAGE
    anything else   taken in by tools/diag/ingest.py: list rows (records/*.csv|*.json or evidence
                    "records"), deployed flow export ZIPs, site inventories, and an inventory of
                    every other file (nothing supplied is ignored)

With the pipeline map (tools/diag/pipeline.py) the result also names the upstream writers,
downstream consumers, routes and field producers around the failure.

The analyzer only reports what the evidence supports. Every finding is tagged
OBSERVED (read from evidence), DERIVED (computed from observed facts),
INFERRED (a hypothesis to confirm in code/tests) or UNKNOWN (evidence absent).
"""

from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path
from typing import Any
from urllib.parse import unquote

from . import DIAGNOSTIC_SCHEMA_VERSION, ENGINE_VERSION
from .errcodes import load_registry, lookup
from .manifest import load_components, match_component
from .sanitize import sanitize

ROOT = Path(__file__).resolve().parents[2]
PASS_VALUES = {"PASS", "SUCCEEDED", "OK"}
FAIL_VALUES = {"FAIL", "FAILED", "ERROR"}
SAFE_STOP_PREFIXES = ("PORTAL STOP:", "INVENTORY STOP:", "ERP PDF STOP:", "PAIRED INTAKE:")
INT_GUARD_MESSAGE = "The template language function 'int' was invoked with a parameter that is not valid"
JSON_GUARD_MESSAGE = "The template language function 'json' parameter is not valid"
PDF_SIGNATURE = "%PDF-"
BASE64_PDF_SIGNATURE = "JVBERi0"
# Requirements §3 checkpoint -> §26 class, used only when nothing more specific is known (DERIVED).
CHECKPOINT_CLASS = {"CP-010": "TRIGGER_FAILURE", "CP-020": "INPUT_SCHEMA_MISMATCH",
                    "CP-070": "ROUTING_LOGIC_FAILURE", "CP-080": "DESTINATION_CALCULATION_FAILURE",
                    "CP-090": "WRITE_FAILURE", "CP-100": "WRITE_FAILURE", "CP-110": "READBACK_MISMATCH",
                    "CP-130": "BUTTON_TRIGGER_FAILURE"}


class EvidenceError(ValueError):
    pass


# ---------------------------------------------------------------- loading

def load_evidence(source: str | Path) -> tuple[dict[str, Any], dict[str, Any] | None]:
    source = Path(source)
    if source.is_dir():
        ev_path, done_path = source / "evidence.json", source / "COMPLETE.json"
        if not ev_path.exists():
            raise EvidenceError(f"{source}: evidence.json not found")
        evidence = json.loads(ev_path.read_text(encoding="utf-8-sig"))
        complete = json.loads(done_path.read_text(encoding="utf-8-sig")) if done_path.exists() else None
        return evidence, complete
    with zipfile.ZipFile(source) as zf:
        names = {n.split("/")[-1]: n for n in zf.namelist()}
        if "evidence.json" not in names:
            raise EvidenceError(f"{source}: evidence.json not found in ZIP")
        evidence = json.loads(zf.read(names["evidence.json"]).decode("utf-8-sig"))
        complete = json.loads(zf.read(names["COMPLETE.json"]).decode("utf-8-sig")) \
            if "COMPLETE.json" in names else None
        return evidence, complete


def repository_versions(releases: Path = ROOT / "packages" / "releases") -> dict[str, str]:
    """Latest built version per component from local release ZIPs (git-ignored; may be empty)."""
    latest: dict[str, tuple[tuple, str]] = {}
    components = load_components()
    for path in sorted(releases.glob("*.zip")) if releases.exists() else []:
        comp = match_component(path.name, components)
        if comp["componentId"] == "UNKNOWN" or not comp["version"]:
            continue
        key = _version_key(comp["version"])
        if comp["componentId"] not in latest or key > latest[comp["componentId"]][0]:
            latest[comp["componentId"]] = (key, comp["version"])
    return {k: v[1] for k, v in latest.items()}


def _version_key(version: str) -> tuple:
    return tuple(int(p) if p.isdigit() else p for p in re.split(r"[.\-]", version.lstrip("v")))


# ---------------------------------------------------------------- analysis helpers

def _status(value: Any) -> str:
    return str(value or "").upper()


def _is_bad(cp: dict[str, Any]) -> bool:
    return _status(cp.get("rt")) in FAIL_VALUES or _status(cp.get("bv")) in FAIL_VALUES


def _is_good(cp: dict[str, Any]) -> bool:
    return _status(cp.get("rt")) in PASS_VALUES and _status(cp.get("bv")) in PASS_VALUES | {"", "NOT_EVALUATED"}


def _cp_order(cp: dict[str, Any]) -> tuple:
    return (cp.get("seq") if cp.get("seq") is not None else 10**9, cp.get("cp", ""))


def field_lineage(checkpoints: list[dict[str, Any]], expected: dict[str, list[str]] | None = None) -> list[dict[str, Any]]:
    """Track each observed field across checkpoints; report the first unexpected mutation."""
    expected = expected or {}
    history: dict[str, list[tuple[str, Any, bool]]] = {}
    for cp in checkpoints:
        for name, value in (cp.get("obs") or {}).items():
            truncated = bool(cp.get("trunc")) and isinstance(value, dict) and value.get("truncated")
            history.setdefault(name, []).append((cp.get("cp"), value, truncated))
    out = []
    for name, points in history.items():
        entry = {"field": name, "observations": [{"checkpoint": c, "value": v} for c, v, _ in points],
                 "mutation": None}
        for (c0, v0, _), (c1, v1, t1) in zip(points, points[1:]):
            if v0 == v1:
                continue
            if f"{c0}->{c1}" in expected.get(name, []) or "*" in expected.get(name, []):
                continue
            if isinstance(v0, str) and isinstance(v1, str) and v0.strip() == v1.strip():
                continue
            if t1:
                kind = "TRUNCATED"
            elif v0 not in (None, "") and v1 in (None, ""):
                kind = "VALUE_LOST"
            elif v0 in (None, "") and v1 not in (None, ""):
                kind = "VALUE_ADDED"
            elif isinstance(v0, str) and isinstance(v1, str) and unquote(v0) == unquote(v1):
                kind = "ENCODING_DIFFERENCE"
            elif isinstance(v0, str) and isinstance(v1, str) and v0.lower() == v1.lower():
                kind = "CASE_MISMATCH"
            else:
                kind = "VALUE_CHANGED"
            entry["mutation"] = {"type": kind, "between": [c0, c1], "previous": v0, "current": v1,
                                 "tag": "DERIVED"}
            break
        out.append(entry)
    return out


def _content_findings(checkpoints: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Content checks. Accepts raw values (Signature, ByteLength/SourceByteLength) or, when only the
    outcome of a check was recorded, the booleans SignatureValid / ByteCountMatches."""
    findings = []
    for cp in checkpoints:
        obs = cp.get("obs") or {}
        where = cp.get("cp")
        sig = obs.get("Signature")
        is_pdf = "pdf" in str(obs.get("ContentType", "pdf")).lower()
        if isinstance(sig, str) and sig and is_pdf and not sig.startswith(PDF_SIGNATURE):
            fact = f"{where}: Signature {sig[:12]!r}, expected {PDF_SIGNATURE!r}"
            if sig.startswith(BASE64_PDF_SIGNATURE):
                fact += " (this is base64 text of a PDF header: binary was written as text)"
            findings.append({"code": "CONTENT_SIGNATURE_INVALID", "checkpoint": where, "tag": "OBSERVED", "fact": fact})
        elif obs.get("SignatureValid") is False:
            findings.append({"code": "CONTENT_SIGNATURE_INVALID", "checkpoint": where, "tag": "OBSERVED",
                             "fact": f"{where}: content signature check failed (value not captured)"})
        stored, source = obs.get("ByteLength"), obs.get("SourceByteLength")
        if isinstance(stored, int) and isinstance(source, int) and stored != source:
            findings.append({"code": "CONTENT_LENGTH_MISMATCH", "checkpoint": where, "tag": "OBSERVED",
                             "fact": f"{where}: stored {stored} bytes, source {source} bytes"})
        elif obs.get("ByteCountMatches") is False:
            findings.append({"code": "CONTENT_LENGTH_MISMATCH", "checkpoint": where, "tag": "OBSERVED",
                             "fact": f"{where}: stored byte count differs from source (values not captured)"})
    return findings


def _candidate_codes_near_action(action: str, builders: list[str], window: int = 40) -> list[dict[str, Any]]:
    """For an unreadable int()/json() guard failure, list stop literals written near the action's definition."""
    candidates = []
    pattern = re.compile(r"int\('([^'@$]{3,200})'\)")
    definition_marks = (f'["{action}"]', f'"{action}": {{', f'"{action}":{{', f"'{action}'] =")
    for rel in builders:
        path = ROOT / rel
        if not path.is_file():
            continue
        lines = path.read_text(encoding="utf-8", errors="replace").splitlines()
        hits = [i for i, line in enumerate(lines) if any(m in line for m in definition_marks)]
        found: dict[str, dict[str, Any]] = {}
        for i in hits:
            for j in range(max(0, i - window), min(len(lines), i + window)):
                for code in pattern.findall(lines[j]):
                    distance = abs(j - i)
                    if code not in found or distance < found[code]["distance"]:
                        found[code] = {"code": code, "file": rel, "line": j + 1, "distance": distance}
        candidates += sorted(found.values(), key=lambda c: c["distance"])
    return candidates


# ---------------------------------------------------------------- main analysis

def analyze_run(run: dict[str, Any], registry: dict[str, Any], components: list[dict[str, Any]]) -> dict[str, Any]:
    cps = sorted(run.get("checkpoints", []), key=_cp_order)
    observed_ids = [c.get("cp") for c in cps]
    expected = run.get("expectedCheckpoints") or []
    content = _content_findings(cps)
    content_bad = {f["checkpoint"] for f in content}
    first_bad = next((c for c in cps if _is_bad(c) or c.get("cp") in content_bad), None)
    bad_index = cps.index(first_bad) if first_bad else len(cps)
    last_good = next((c for c in reversed(cps[:bad_index]) if _is_good(c)), None)

    gaps = []
    if expected:
        last_seen = max((expected.index(c) for c in observed_ids if c in expected), default=-1)
        bad_pos = expected.index(first_bad["cp"]) if first_bad and first_bad.get("cp") in expected else None
        for pos, cp_id in enumerate(expected):
            if cp_id in observed_ids:
                continue
            if bad_pos is not None and pos > bad_pos:
                continue  # after the failure: absence is a consequence, not a gap
            if bad_pos is None and pos > last_seen and _status(run.get("runtimeStatus")) in PASS_VALUES:
                continue  # run legitimately ended (e.g. preflight-only)
            gaps.append({"code": "EVIDENCE_GAP", "checkpoint": cp_id, "tag": "UNKNOWN",
                         "fact": f"{cp_id} expected but not observed"})

    errors = list(run.get("errors", []))
    if first_bad and first_bad.get("err"):
        errors.insert(0, {**first_bad["err"], "checkpoint": first_bad.get("cp")})
    primary = errors[0] if errors else None

    comp_reg = next((c for c in components if c["componentId"] == run.get("componentId")
                     or re.sub(r"<\w+>", "", c["componentId"]).rstrip("-")
                     == re.sub(r"-\d+$", "", run.get("componentId", ""))), None)
    builders = (comp_reg or {}).get("builders", [])
    lineage = field_lineage(cps, run.get("expectedTransforms"))
    mutated = any(c.get("mut") for c in cps[: bad_index + 1]) or bool(run.get("writesPerformed"))
    code = primary.get("code") if primary else None
    message = (primary or {}).get("message") or ""
    reg_entry = lookup(code, registry) if code else None
    if not reg_entry and message:
        reg_entry = lookup(message, registry)

    evidence: list[dict[str, str]] = []
    if last_good:
        evidence.append({"tag": "OBSERVED", "fact": f"Last passing checkpoint {last_good.get('cp')}"})
    if first_bad:
        evidence.append({"tag": "OBSERVED", "fact": f"First failing checkpoint {first_bad.get('cp')} "
                                                     f"(rt={first_bad.get('rt')}, bv={first_bad.get('bv')})"})
    if primary:
        evidence.append({"tag": "OBSERVED", "fact": f"Error at {primary.get('action') or primary.get('checkpoint')}: "
                                                     f"{(code or message)[:300]}"})
    evidence += [{"tag": f["tag"], "fact": f["fact"]} for f in content]

    candidates = []
    outcome, classification, failure_code = "PASS", None, code
    if content:
        outcome, classification = "DEFECT", "DATA_TRANSFORMATION_FAILURE"
        failure_code = next((f["code"] for f in content if f["code"] == "CONTENT_SIGNATURE_INVALID"),
                            content[0]["code"])

    elif primary and (str(code or "").startswith(SAFE_STOP_PREFIXES) or message.startswith(SAFE_STOP_PREFIXES)
                      or (reg_entry or {}).get("safeStop")):
        if mutated:
            outcome, classification = "PARTIAL_APPLY", (reg_entry or {}).get("rootCauseClass") or "UNKNOWN"
            evidence.append({"tag": "OBSERVED", "fact": "Writes were performed before the stop; state is partial"})
        else:
            outcome, classification = "SAFE_STOP", None
            evidence.append({"tag": "OBSERVED", "fact": "Deliberate guard stop with no writes performed"})
    elif primary and (INT_GUARD_MESSAGE in message or JSON_GUARD_MESSAGE in message) and not reg_entry:
        outcome, classification = ("PARTIAL_APPLY" if mutated else "DEFECT"), "UNKNOWN"
        failure_code = "DELIBERATE_GUARD_CODE_NOT_CAPTURED"
        action = primary.get("action") or ""
        candidates = _candidate_codes_near_action(action, builders) if action else []
        known = {c["code"] for c in candidates}
        candidates += [{"code": k, "file": "tools/diag/registry/error_codes.json", "origin": v.get("origin")}
                       for k, v in registry.items() if action and action in (v.get("actions") or []) and k not in known]
        evidence.append({"tag": "DERIVED", "fact": "Platform message is the generic int()/json() conversion error, "
                                                   "which this repository uses as a deliberate stop; the stop code "
                                                   "itself was not captured"})
        if candidates:
            evidence.append({"tag": "INFERRED", "fact": f"Candidate stop codes written near '{action}': "
                                                        + ", ".join(c["code"] for c in candidates[:5])})
    elif primary:
        outcome = "PARTIAL_APPLY" if mutated else "DEFECT"
        classification = (reg_entry or {}).get("rootCauseClass") or primary.get("rootCauseClass") or "UNKNOWN"
        if mutated:
            evidence.append({"tag": "OBSERVED", "fact": "Writes were performed before the failure; state is partial"})
    elif gaps:
        outcome, classification, failure_code = "UNKNOWN", "UNKNOWN", "EVIDENCE_GAP"
    lost = [l for l in lineage if l["mutation"] and l["mutation"]["type"] in ("VALUE_LOST", "TRUNCATED")]
    for l in lineage:
        if l["mutation"]:
            evidence.append({"tag": "DERIVED", "fact": f"{l['field']} {l['mutation']['type']} between "
                                                       f"{' -> '.join(map(str, l['mutation']['between']))}"})
    if lost and classification in (None, "UNKNOWN") and outcome in ("PASS", "DEFECT", "UNKNOWN"):
        outcome = "DEFECT" if outcome == "PASS" else outcome
        classification = "METADATA_LOSS"
        failure_code = failure_code or "METADATA_LOSS"
    if classification == "UNKNOWN" and first_bad:
        base_cp = str(first_bad.get("cp", "")).split(".")[0]
        if base_cp in CHECKPOINT_CLASS:
            classification = CHECKPOINT_CLASS[base_cp]
            evidence.append({"tag": "DERIVED", "fact": f"Class {classification} from failing checkpoint {base_cp}"})
    if code and not reg_entry and failure_code == code:
        evidence.append({"tag": "OBSERVED", "fact": f"Code {code!r} is not in the error-code registry "
                                                    "(UNREGISTERED_ERROR_CODE)"})
    if reg_entry and reg_entry.get("meaning"):
        evidence.append({"tag": "DERIVED", "fact": f"Registry: {reg_entry['code']} = {reg_entry['meaning']}"})

    return {
        "runId": run.get("runId"), "componentId": run.get("componentId"), "flow": run.get("flowName"),
        "deployedVersion": run.get("version"), "mode": run.get("mode"),
        "runtimeStatus": run.get("runtimeStatus"),
        "businessValidationStatus": "FAILED" if any(_status(c.get("bv")) in FAIL_VALUES for c in cps) else
                                    ("PASSED" if cps else "NOT_EVALUATED"),
        "outcome": outcome, "rootCauseClassification": classification, "failureCode": failure_code,
        "registryEntry": reg_entry,
        "lastKnownGoodCheckpoint": last_good.get("cp") if last_good else None,
        "firstKnownBadCheckpoint": first_bad.get("cp") if first_bad else None,
        "failedAction": (primary or {}).get("action"),
        "primaryError": primary, "secondaryErrors": errors[1:],
        "gaps": gaps, "contentFindings": content, "candidateStopCodes": candidates, "lineage": lineage,
        "writesPerformed": mutated,
        "evidence": evidence,
        "builders": builders, "tests": (comp_reg or {}).get("tests", []),
        "searchTokens": (comp_reg or {}).get("searchTokens", []),
    }


_SEVERITY = {"PARTIAL_APPLY": 4, "DEFECT": 3, "UNKNOWN": 2, "SAFE_STOP": 1, "PASS": 0}


def analyze(evidence: dict[str, Any], complete: dict[str, Any] | None,
            repo_versions: dict[str, str] | None = None, pipeline: dict[str, Any] | None = None,
            intake: dict[str, Any] | None = None) -> dict[str, Any]:
    """pipeline: output of pipeline.build_pipeline (None = no system map).
    intake: output of run_analysis' ingest step (records, export/inventory results, attachments)."""
    version = str(evidence.get("diagnosticSchemaVersion", ""))
    if version.split(".")[0] != DIAGNOSTIC_SCHEMA_VERSION.split(".")[0]:
        # Never guess at an unknown format (design Phase 15).
        summary = {"diagnosticSchemaVersion": DIAGNOSTIC_SCHEMA_VERSION, "engineVersion": ENGINE_VERSION,
                   "packageId": evidence.get("packageId"), "provenance": evidence.get("provenance"),
                   "overallStatus": "UNKNOWN", "outcome": "UNKNOWN", "runtimeStatus": None,
                   "businessValidationStatus": None, "lastKnownGoodCheckpoint": None,
                   "firstKnownBadCheckpoint": None, "failureBoundary": None, "failedAction": None,
                   "failureCode": "SCHEMA_VERSION_MISMATCH", "rootCauseClassification": None,
                   "evidence": [{"tag": "OBSERVED", "fact": f"diagnosticSchemaVersion {version!r} is not "
                                                            f"{DIAGNOSTIC_SCHEMA_VERSION.split('.')[0]}.x"}],
                   "missingEvidence": [], "drift": [], "repositorySearchTargets": [],
                   "recommendedNextActions": ["Upgrade tools/diag or re-export with a supported collector"]}
        return {"summary": summary, "runs": [], "evidence": {}, "complete": complete}
    evidence = sanitize(evidence)
    registry = load_registry()
    components = load_components()
    repo_versions = repo_versions if repo_versions is not None else repository_versions()
    runs = [analyze_run(r, registry, components) for r in evidence.get("runs", [])]

    drift = []
    for dep in evidence.get("deployed", []) + [{"componentId": r["componentId"], "version": r["deployedVersion"]}
                                               for r in runs]:
        cid, ver = dep.get("componentId"), dep.get("version")
        if not cid or any(d["componentId"] == cid for d in drift):
            continue
        repo = repo_versions.get(cid)
        if not ver:
            result = "DEPLOYED_VERSION_UNKNOWN"
        elif not repo:
            result = "REPOSITORY_VERSION_UNKNOWN"
        elif _version_key(ver) == _version_key(repo):
            result = "MATCH"
        else:
            result = "SOURCE_RUNTIME_MISMATCH"
        drift.append({"componentId": cid, "runtime": ver, "repository": repo, "result": result,
                      "tag": "DERIVED" if result in ("MATCH", "SOURCE_RUNTIME_MISMATCH") else "UNKNOWN"})

    package_findings = []
    if not complete or _status(complete.get("status")) != "COMPLETE":
        package_findings.append({"code": "INCOMPLETE_PACKAGE", "tag": "OBSERVED",
                                 "fact": "COMPLETE.json missing or not COMPLETE; evidence may be partial"})

    primary_run = max(runs, key=lambda r: _SEVERITY[r["outcome"]], default=None)
    outcome = primary_run["outcome"] if primary_run else "UNKNOWN"
    overall = {"PASS": "PASS", "SAFE_STOP": "WARN", "UNKNOWN": "UNKNOWN"}.get(outcome, "FAIL")
    if package_findings and overall == "PASS":
        overall = "WARN"
    mismatch = [d for d in drift if d["result"] == "SOURCE_RUNTIME_MISMATCH"]
    next_actions = []
    if mismatch:
        next_actions.append("Resolve deployed version first: " + "; ".join(
            f"{d['componentId']} runtime {d['runtime']} vs repository {d['repository']}" for d in mismatch))
    if package_findings:
        next_actions.append("Re-export: the evidence package is incomplete")
    if primary_run:
        if outcome == "SAFE_STOP":
            next_actions.append("Not a defect by itself: read the stop details and decide whether the guard's "
                                "premise or the site state is wrong before changing code")
        if outcome == "PARTIAL_APPLY":
            next_actions.append("Do not rerun blindly: writes happened before the failure. Preserve backups/locks "
                                "and use the documented restore/recovery path")
        if primary_run["failureCode"] == "DELIBERATE_GUARD_CODE_NOT_CAPTURED":
            next_actions.append("Capture the failing action's input values (or adopt readable stops) so the "
                                "exact guard is known; confirm the candidate code in the builder")
        if primary_run["gaps"]:
            next_actions.append("Evidence gaps exist before the failure: the boundary is uncertain")
        if primary_run["builders"]:
            next_actions.append("Open: " + ", ".join(primary_run["builders"]))

    whole = _whole_system(evidence, runs, pipeline, intake or {})
    record_loss = [f for f in whole["recordFindings"] if f["code"] == "RECORD_VALUE_LOST"]
    record_failure = None
    if record_loss and (not primary_run or outcome == "UNKNOWN"):
        # No run evidence pins the failure, but the rows show where a value disappeared.
        record_failure = record_loss[0]
        outcome, overall = "DEFECT", "FAIL"
    next_actions += whole["nextActions"]

    summary = {
        "diagnosticSchemaVersion": DIAGNOSTIC_SCHEMA_VERSION, "engineVersion": ENGINE_VERSION,
        "packageId": evidence.get("packageId"), "provenance": evidence.get("provenance", "CAPTURED"),
        "overallStatus": overall, "outcome": outcome,
        "runtimeStatus": primary_run["runtimeStatus"] if primary_run else None,
        "businessValidationStatus": primary_run["businessValidationStatus"] if primary_run else None,
        "lastKnownGoodCheckpoint": primary_run["lastKnownGoodCheckpoint"] if primary_run else None,
        "firstKnownBadCheckpoint": primary_run["firstKnownBadCheckpoint"] if primary_run else None,
        "failureBoundary": primary_run["componentId"] if primary_run and outcome != "PASS" else None,
        "failedAction": primary_run["failedAction"] if primary_run else None,
        "failureCode": primary_run["failureCode"] if primary_run else None,
        "rootCauseClassification": primary_run["rootCauseClassification"] if primary_run else None,
        "evidence": (primary_run["evidence"] if primary_run else []) + package_findings,
        "missingEvidence": [g["fact"] for r in runs for g in r["gaps"]] + list(evidence.get("missingEvidence", [])),
        "drift": drift,
        "repositorySearchTargets": list(dict.fromkeys(
            (primary_run or {}).get("builders", []) +
            ([primary_run["failedAction"]] if primary_run and primary_run["failedAction"] else []) +
            [c["code"] for c in (primary_run or {}).get("candidateStopCodes", [])] +
            (primary_run or {}).get("searchTokens", []))),
        "recommendedNextActions": list(dict.fromkeys(next_actions)),
    }
    if record_failure:
        writers = record_failure["writers"]
        summary.update({
            "failureBoundary": ", ".join(sorted({w["family"] for w in writers})) or
                               f"between {record_failure['from']} and {record_failure['to']}",
            "failedAction": writers[0]["action"] if len(writers) == 1 else summary["failedAction"],
            "failureCode": "RECORD_VALUE_LOST", "rootCauseClassification": "METADATA_LOSS"})
    summary["evidence"] = summary["evidence"] + whole["evidence"]
    summary["missingEvidence"] = summary["missingEvidence"] + whole["missingEvidence"]
    summary["repositorySearchTargets"] = list(dict.fromkeys(summary["repositorySearchTargets"] +
                                                            whole["searchTargets"]))
    for key in ("pipelineContext", "recordFindings", "deployedExports", "siteInventories", "attachments",
                "intakeErrors"):
        summary[key] = whole[key]
    return {"summary": summary, "runs": runs, "evidence": evidence, "complete": complete,
            "records": whole["records"], "exportDetail": whole["exportDetail"],
            "inventoryDetail": whole["inventoryDetail"]}


def _whole_system(evidence: dict[str, Any], runs: list[dict[str, Any]], pipeline: dict[str, Any] | None,
                  intake: dict[str, Any]) -> dict[str, Any]:
    """Records, deployed exports, inventories, attachments and the pipeline neighbourhood."""
    from .ingest import analyze_records
    from .pipeline import context_for, load_lists
    facts, missing, targets, actions = [], [], [], []
    records = intake.get("records")
    if records is None:
        records = [dict(r, source="evidence.json") for r in evidence.get("records", []) or []]
    else:
        records = sanitize(records)
    records = [dict(r, order=i) if r.get("source") == "evidence.json" and r.get("order") is None else r
               for i, r in enumerate(records)]  # evidence.json rows are listed in chain order
    baseline = (pipeline or {}).get("baselinePath")
    lists_meta = load_lists(baseline) if baseline and Path(baseline).exists() else load_lists()
    rec = analyze_records(records, lists_meta, pipeline, evidence.get("correlationKeys"), evidence.get("chain")) \
        if records else {"records": [], "findings": [], "orderBasis": None}
    if rec["orderBasis"] == "as supplied" and len({r["list"] for r in rec["records"]}) > 1:
        missing.append("List rows have no chain order (add \"chain\" to evidence.json or prefix the CSV names "
                       "1 , 2 , ...): upstream/downstream direction of record differences is uncertain")
    for f in rec["findings"]:
        facts.append({"tag": f["tag"], "fact": f["fact"]})
        for w in f.get("writers", []):
            targets += [w["action"].rsplit("/", 1)[-1], w["componentId"]]
    lost = [f for f in rec["findings"] if f["code"] == "RECORD_VALUE_LOST"]
    for f in lost[:5]:
        where = "; ".join(f"{w['family']} {w['action']} sets it to {str(w['value'])[:160]}" for w in f["writers"])
        actions.append(f"{f['field']} lost between {f['from']} and {f['to']}: "
                       + (f"check {where}" if where else "no packaged flow writes it there - find who does"
                          if pipeline else "load the pipeline map to name the writer"))

    exports = intake.get("exportResults", [])
    for x in exports:
        facts.append({"tag": x["tag"], "fact": x["fact"]})
        if x["code"] == "DEPLOYED_DEFINITION_DRIFT":
            actions.append(f"Deployed {x['componentId']} differs from {x['built']}: read deployedExports detail "
                           f"before debugging the built package")
    inventories = intake.get("inventoryResults", [])
    for x in inventories:
        facts.append({"tag": x["tag"], "fact": x["fact"]})

    context = None
    if pipeline:
        mapped = {f["componentId"] for f in pipeline["flows"] if "error" not in f}
        comps = [c for c in dict.fromkeys([r["componentId"] for r in runs]
                                          + [d.get("componentId") for d in evidence.get("deployed", [])]
                                          + [r.get("componentId") for r in rec["records"]]) if c]
        for c in comps:
            if c not in mapped:
                missing.append(f"{c} has no built package in the pipeline map (not in packages/releases or not "
                               f"the latest version); its own reads/writes are not mapped")
        if not any(c in mapped for c in comps):
            comps += [w["componentId"] for f in rec["findings"] for w in f.get("writers", [])]
        fields = [l["field"] for r in runs for l in r.get("lineage", []) if l["mutation"]] \
            + [f["field"] for f in rec["findings"] if f.get("field")]
        context = context_for(pipeline, list(dict.fromkeys(comps)), list(dict.fromkeys(fields)))
        bad = any(r["outcome"] != "PASS" for r in runs) or lost
        grouped: dict[tuple[str, str], dict[str, set[str]]] = {}
        for e in context["upstream"] if bad else []:
            g = grouped.setdefault((re.sub(r"-\d+$", "", e["from"]), e["via"].split(":", 1)[-1]),
                                   {"from": set(), "to": set(), "fields": set()})
            g["from"].add(e["from"]); g["to"].add(e["to"]); g["fields"].update(e["fields"])
        for (fam, via), g in list(grouped.items())[:6]:
            actions.append(f"Check upstream: {', '.join(sorted(g['from']))} write {via}"
                           + (f" ({', '.join(sorted(g['fields'])[:6])})" if g["fields"] else "")
                           + f", read by {', '.join(sorted(g['to']))}")
        for x in context["findings"]:
            facts.append({"tag": "DERIVED", "fact": f"pipeline {x['code']}: {x['fact']}"})
        chain = sorted({k for k, v in context["listsTouched"].items() if not k.split(":", 1)[-1].startswith("<")})
        if bad and not records and chain:
            missing.append("No list rows supplied: export the rows for this item from " + ", ".join(
                k.split(":", 1)[-1] for k in chain[:12]) + " (records/<List>.csv) so values can be followed "
                "along the chain")
        targets += [r["path"].rsplit("/", 1)[-1] for r in context["routes"][:8]]
    elif any(r["outcome"] != "PASS" for r in runs):
        missing.append("Pipeline map not available (no local release ZIPs): upstream/downstream not evaluated")
    return {"records": rec["records"], "recordFindings": rec["findings"], "pipelineContext": context,
            "deployedExports": [{k: v for k, v in x.items() if k != "detail"} for x in exports],
            "siteInventories": [{k: v for k, v in x.items() if k != "findings"} | {
                "findingCount": len(x.get("findings", []))} for x in inventories],
            "attachments": intake.get("attachments", []), "intakeErrors": intake.get("errors", []),
            "evidence": facts, "missingEvidence": missing, "searchTargets": targets, "nextActions": actions,
            "exportDetail": exports, "inventoryDetail": inventories}


# ---------------------------------------------------------------- rendering

def _timeline(result: dict[str, Any]) -> list[dict[str, Any]]:
    rows = []
    for run in result["evidence"].get("runs", []):
        for cp in sorted(run.get("checkpoints", []), key=_cp_order):
            rows.append({"runId": run.get("runId"), "componentId": run.get("componentId"), "seq": cp.get("seq"),
                         "checkpoint": cp.get("cp"), "ts": cp.get("ts"), "rt": cp.get("rt"), "bv": cp.get("bv"),
                         "mut": bool(cp.get("mut")), "err": (cp.get("err") or {}).get("code")})
    return rows


def render_human(result: dict[str, Any]) -> str:
    s = result["summary"]
    run = max(result["runs"], key=lambda r: _SEVERITY[r["outcome"]], default=None)
    drift = [d for d in s["drift"] if d["result"] != "MATCH"]
    what = next((e["fact"] for e in s["evidence"] if e["tag"] in ("OBSERVED",) and "Error" in e["fact"]), None) \
        or next((e["fact"] for e in s["evidence"]), "No failure evidence")
    sections = [
        ("SYSTEM HEALTH", f"{s['overallStatus']} ({s['outcome']})"),
        ("FIRST FAILURE", f"{s['failureBoundary'] or '-'} at {s['firstKnownBadCheckpoint'] or '-'}"
                          + (f" / action {s['failedAction']}" if s["failedAction"] else "")),
        ("WHAT BROKE", what),
        ("FAILURE CODE", f"{s['failureCode'] or '-'} (class {s['rootCauseClassification'] or '-'})"),
        ("LAST KNOWN GOOD", s["lastKnownGoodCheckpoint"] or "-"),
        ("WRITES BEFORE FAILURE", "YES - partial state" if run and run["writesPerformed"] else "No"),
        ("ENVIRONMENT DRIFT", "; ".join(f"{d['componentId']}: {d['result']}" for d in drift) or "None detected"),
        ("EVIDENCE GAPS", "; ".join(s["missingEvidence"]) or "None"),
        ("AI REPAIR TARGET", ", ".join(s["repositorySearchTargets"][:4]) or "UNKNOWN"),
        ("NEXT", " | ".join(s["recommendedNextActions"]) or "-"),
        ("UPSTREAM", "; ".join(sorted({f"{e['from']} via {e['via'].split(':', 1)[-1]}"
                                        for e in (s.get("pipelineContext") or {}).get("upstream", [])})[:6])
                     or ("not mapped" if not s.get("pipelineContext") else "none")),
        ("LIST RECORDS", f"{len(result.get('records', []))} rows, "
                         f"{len(s.get('recordFindings', []))} findings"
                         + (": " + "; ".join(f["fact"] for f in s["recordFindings"][:3])
                            if s.get("recordFindings") else "")),
        ("DIAGNOSTIC PACKAGE", s["packageId"] or "-"),
    ]
    return "\n".join(f"{k}:\n  {v}\n" for k, v in sections)


def render_ai_analysis(result: dict[str, Any]) -> str:
    s = result["summary"]
    run = max(result["runs"], key=lambda r: _SEVERITY[r["outcome"]], default=None) or {}
    ev = s["evidence"]

    def facts(tag: str) -> str:
        items = [f"- {e['fact']}" for e in ev if e["tag"] == tag]
        return "\n".join(items) or "- none"

    lineage = [l for r in result["runs"] for l in r.get("lineage", []) if l["mutation"]]
    out = [
        "# Diagnostic Result", "",
        f"Provenance: **{s['provenance']}**. Engine {s['engineVersion']}. "
        "Treat INFERRED items as hypotheses; confirm in code or tests before changing anything.", "",
        "## Overall Status", f"{s['overallStatus']} - outcome {s['outcome']}, runtime {s['runtimeStatus']}, "
                             f"business validation {s['businessValidationStatus']}", "",
        "## Environment", str(result["evidence"].get("environment") or "UNKNOWN"), "",
        "## Deployment Version", "\n".join(f"- {d['componentId']}: runtime {d['runtime'] or 'UNKNOWN'}"
                                           for d in s["drift"]) or "UNKNOWN", "",
        "## Repository Commit", str(result["evidence"].get("repositoryCommit") or "UNKNOWN (not captured)"), "",
        "## Last Known Good Checkpoint", str(s["lastKnownGoodCheckpoint"] or "none observed"), "",
        "## First Known Bad Checkpoint", str(s["firstKnownBadCheckpoint"] or "none observed"), "",
        "## Primary Failure", f"{s['failureCode'] or '-'} at action `{s['failedAction'] or '-'}` "
                              f"(component {s['failureBoundary'] or '-'}, class {s['rootCauseClassification'] or '-'})",
        "",
        "## Secondary Failures", "\n".join(f"- {e.get('action')}: {e.get('code') or e.get('message')}"
                                           for e in run.get("secondaryErrors", [])) or "- none", "",
        "## Downstream Symptoms", "\n".join(f"- {x}" for x in result["evidence"].get("downstreamSymptoms", []))
                                  or "- none recorded", "",
        "## Affected Fields", "\n".join(f"- {l['field']}" for l in lineage) or "- none detected", "",
        "## Field Lineage", "\n".join(f"- {l['field']}: {l['mutation']['type']} between "
                                      f"{' -> '.join(l['mutation']['between'])}" for l in lineage) or "- no mutations", "",
        "## SharePoint Health", str(result["evidence"].get("sharepointHealth") or "UNKNOWN (no probe in package)"), "",
        "## Connector Health", str(result["evidence"].get("connectorHealth") or "UNKNOWN (no probe in package)"), "",
        "## Concurrency Findings", "- not evaluated (Release 3)", "",
        "## Version / Configuration Drift", "\n".join(f"- {d['componentId']}: {d['result']} (runtime "
                                                      f"{d['runtime']}, repository {d['repository']})"
                                                      for d in s["drift"]) or "- none", "",
        "## Changes Since Known-Good", "- not evaluated (use `python -m tools.diag flow-diff` / `schema-audit`)", "",
        "## Diagnostic Coverage Gaps", "\n".join(f"- {g}" for g in s["missingEvidence"]) or "- none", "",
        "## Observed Facts", facts("OBSERVED"), "",
        "## Derived Conclusions", facts("DERIVED"), "",
        "## Inferences", facts("INFERRED"), "",
        "## Upstream / Downstream (pipeline map, DERIVED)", _render_context(s.get("pipelineContext")), "",
        "## List Records", _render_records(result), "",
        "## Supplied Files", "\n".join(
            f"- {a['file']} ({a['bytes']} bytes, {a.get('kind')})" + (f", {a['rows']} rows" if "rows" in a else "")
            for a in s.get("attachments", [])) or "- only evidence.json", "",
        "## Deployed Exports and Inventories", "\n".join(
            f"- {x['fact']}" for x in s.get("deployedExports", []) + s.get("siteInventories", []))
        or "- none supplied", "",
        "## Repository Search Targets", "\n".join(f"- `{t}`" for t in s["repositorySearchTargets"]) or "- UNKNOWN", "",
        "## Recommended Investigation", "\n".join(f"{i}. {a}" for i, a in
                                                  enumerate(s["recommendedNextActions"], 1)) or "- none", "",
        "## Recommended Regression Test",
        ("- Add this package (sanitized) under `tests/fixtures/diagnostics/` and assert the summary in "
         "`tests/test_diag_incidents.py`" + (f"; add a builder test in {', '.join(run.get('tests', []))}"
                                             if run.get("tests") else "")), "",
    ]
    return "\n".join(out)


def _render_context(ctx: dict[str, Any] | None) -> str:
    if not ctx:
        return "- not available (run with local release ZIPs, or `python -m tools.diag pipeline`)"
    out = [f"Components: {', '.join(ctx['components']) or '-'}", "", "Upstream (writes something these read):"]
    out += [f"- {e['from']} -> {e['to']} via {e['via']} ({e['kind']})"
            + (f", fields {', '.join(e['fields'][:8])}" if e["fields"] else "") for e in ctx["upstream"][:20]] \
        or ["- none"]
    out += ["", "Downstream (reads what these write):"]
    out += [f"- {e['from']} -> {e['to']} via {e['via']} ({e['kind']})" for e in ctx["downstream"][:20]] or ["- none"]
    out += ["", "Lists touched:"]
    out += [f"- {k}: {'/'.join(v['roles'])}; other writers {', '.join(v['otherWriters']) or '-'}"
            for k, v in ctx["listsTouched"].items()] or ["- none"]
    if ctx["fields"]:
        out += ["", "Field producers/consumers:"]
        for fld, hits in ctx["fields"].items():
            out += [f"- {fld} in {h['list']}: written by {', '.join(h['writtenBy']) or '-'}; "
                    f"read by {', '.join(h['readBy']) or '-'}" for h in hits]
    if ctx["routes"]:
        out += ["", "Named routes:"]
        out += [f"- {r['componentId']} `{r['path']}` tests {', '.join(r['fieldsTested']) or '-'}"
                for r in ctx["routes"][:12]]
    if ctx["findings"]:
        out += ["", "Static findings near this failure:"]
        out += [f"- {x['severity']} {x['code']}: {x['fact']}" for x in ctx["findings"][:20]]
    return "\n".join(out)


def _render_records(result: dict[str, Any]) -> str:
    recs = result.get("records", [])
    if not recs:
        return "- none supplied (export the item's rows from each list along the chain)"
    out = [f"- {r['list']} item {r.get('itemId') or '?'} ({r.get('source')}): {len(r['fields'])} fields"
           for r in recs[:30]]
    for f in result["summary"].get("recordFindings", []):
        out.append(f"- **{f['code']}** ({f['tag']}): {f['fact']}")
        for w in f.get("writers", []):
            out.append(f"  - {w['componentId']} `{w['action']}` = `{str(w['value'])[:200]}`")
            for ref, src in w.get("valueSources", {}).items():
                out.append(f"    - {ref} <- {json.dumps(src)[:240]}")
    return "\n".join(out)


def write_outputs(result: dict[str, Any], out_dir: str | Path) -> Path:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    s = result["summary"]
    files = {
        "summary.json": s,
        "timeline.json": _timeline(result),
        "field-lineage.json": [l for r in result["runs"] for l in r.get("lineage", [])],
        "coverage.json": {"gaps": [g for r in result["runs"] for g in r["gaps"]],
                          "complete": result["complete"]},
        "errors.json": [{"runId": r["runId"], "primary": r["primaryError"], "secondary": r["secondaryErrors"],
                         "registryEntry": r["registryEntry"], "candidateStopCodes": r["candidateStopCodes"]}
                        for r in result["runs"]],
        "versions.json": s["drift"],
        "repository-map.json": [{"componentId": r["componentId"], "builders": r["builders"], "tests": r["tests"],
                                 "searchTokens": r["searchTokens"] + ([r["failedAction"]] if r["failedAction"] else []),
                                 "errorCodeSources": (r["registryEntry"] or {}).get("sources", [])}
                                for r in result["runs"] if r["outcome"] != "PASS"],
        "regression-test.json": {"expect": {k: s[k] for k in ("overallStatus", "outcome", "failureCode",
                                                               "firstKnownBadCheckpoint", "failedAction")}},
    }
    if s.get("pipelineContext"):
        files["pipeline-context.json"] = s["pipelineContext"]
    if result.get("records"):
        files["records.json"] = {"records": result["records"], "findings": s.get("recordFindings", [])}
    if result.get("exportDetail") or result.get("inventoryDetail"):
        files["supplied-artifacts.json"] = {"exports": result.get("exportDetail", []),
                                            "inventories": result.get("inventoryDetail", [])}
    for stale in ("pipeline-context.json", "records.json", "supplied-artifacts.json"):
        if stale not in files and (out / stale).exists():
            (out / stale).unlink()
    for name, data in files.items():
        (out / name).write_text(json.dumps(data, indent=2, default=str) + "\n")
    (out / "ai-analysis.md").write_text(render_ai_analysis(result) + "\n")
    (out / "human-summary.txt").write_text(render_human(result))
    return out


def run_analysis(source: str | Path, out_dir: str | Path | None = None,
                 repo_versions: dict[str, str] | None = None,
                 pipeline: str | Path | dict[str, Any] | None = "auto") -> dict[str, Any]:
    """pipeline: "auto" (build from local release ZIPs when present), None, a pipeline.json path,
    or an already-built pipeline dict."""
    import tempfile
    from .ingest import audit_inventories, collect, compare_exports
    from .pipeline import DEFAULT_BASELINE, build_pipeline, latest_packages
    evidence, complete = load_evidence(source)
    intake = collect(source, evidence)
    with tempfile.TemporaryDirectory() as tmp:
        intake["exportResults"] = compare_exports(intake["exports"], Path(tmp) / "exports")
        intake["inventoryResults"] = audit_inventories(intake["inventories"], Path(tmp) / "inv", DEFAULT_BASELINE)
    if pipeline == "auto":
        pipeline = build_pipeline() if latest_packages() else None
    elif isinstance(pipeline, (str, Path)):
        pipeline = json.loads(Path(pipeline).read_text(encoding="utf-8-sig"))
    result = analyze(evidence, complete, repo_versions, pipeline, intake)
    if out_dir:
        write_outputs(result, out_dir)
    return result
