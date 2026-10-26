"""Take in everything an evidence package carries, not just the failed run.

An evidence package (folder or ZIP) may hold, besides evidence.json / COMPLETE.json:
  records        list-item snapshots along the chain, in evidence.json "records" or as files under
                 records/ (*.csv list-view exports or *.json item/REST outputs)
  exports        deployed flow export ZIPs (compared with the built package of the same component)
  inventories    ERP Site Inventory exports (compared with the schema baseline)
  anything else  inventoried with size and hash so nothing supplied is silently ignored

Record analysis follows one item through the lists it passed through: values that are present
upstream and blank or different downstream are located between the two lists, and the pipeline
map names the flow/action/expression that writes the downstream value.
"""

from __future__ import annotations

import csv
import hashlib
import io
import json
import re
import zipfile
from pathlib import Path
from typing import Any

from .manifest import load_components, match_component

ROOT = Path(__file__).resolve().parents[2]
RELEASES = ROOT / "packages" / "releases"
CORE_FILES = {"evidence.json", "COMPLETE.json", "expected.json"}
BAD_STATUS_RE = re.compile(r"FAIL|ERROR|EXCEPTION|STOP|BLOCK|REJECT|UNSUPPORTED|INVALID|MISMATCH|TIMEOUT|"
                           r"NOT_RESOLVED|UNVERIFIED|PARTIAL|CORRUPT", re.IGNORECASE)
STATUS_FIELD_RE = re.compile(r"(Status|State|Outcome|Result|Error|Exception|Basis|Reason)$", re.IGNORECASE)
ORDER_PREFIX_RE = re.compile(r"^(\d+)[ _.-]+(.+)$")
IGNORED_COMPARE = {"ID", "Id", "Title", "Created", "Modified", "Author", "Editor", "GUID", "UniqueId", "ItemId",
                   "itemId", "_UIVersionString", "Attachments", "ContentType", "Version", "Item Type", "Path",
                   "Created By", "Modified By"}


# ---------------------------------------------------------------- reading the package

def package_files(source: str | Path) -> dict[str, bytes]:
    source = Path(source)
    if source.is_dir():
        return {str(p.relative_to(source)).replace("\\", "/"): p.read_bytes()
                for p in sorted(source.rglob("*")) if p.is_file()}
    with zipfile.ZipFile(source) as zf:
        return {n: zf.read(n) for n in zf.namelist() if not n.endswith("/")}


def _list_from_file(name: str) -> tuple[str, int | None]:
    """'records/02 ERP Processing Queue.csv' -> ('ERP Processing Queue', 2): the prefix sets chain order."""
    stem = Path(name).stem
    m = ORDER_PREFIX_RE.match(stem)
    return (m.group(2), int(m.group(1))) if m else (stem, None)


def _records_from_csv(name: str, data: bytes) -> list[dict[str, Any]]:
    text = data.decode("utf-8-sig", errors="replace")
    rows = list(csv.DictReader(io.StringIO(text)))
    list_name, order = _list_from_file(name)
    return [{"list": list_name, "order": order, "source": name, "row": i + 1,
             "itemId": row.get("ID") or row.get("Id"), "fields": {k: v for k, v in row.items() if k}}
            for i, row in enumerate(rows)]


def _records_from_json(name: str, data: bytes) -> list[dict[str, Any]]:
    doc = json.loads(data.decode("utf-8-sig"))
    list_name, order = _list_from_file(name)
    if isinstance(doc, dict) and isinstance(doc.get("records"), list):
        return [dict(r, source=name) for r in doc["records"]]
    if isinstance(doc, dict):
        items = doc.get("value") or (doc.get("d") or {}).get("results") or ([doc.get("d")] if doc.get("d") else [doc])
    else:
        items = doc
    out = []
    for i, item in enumerate(items if isinstance(items, list) else []):
        if isinstance(item, dict):
            fields = {k: v for k, v in item.items() if not k.startswith(("__", "odata.", "@odata"))}
            out.append({"list": list_name, "order": order, "source": name, "row": i + 1,
                        "itemId": item.get("ID") or item.get("Id"), "fields": fields})
    return out


def collect(source: str | Path, evidence: dict[str, Any]) -> dict[str, Any]:
    """Records, exports, inventories and an inventory of every other supplied file."""
    files = package_files(source)
    records = [dict(r, source=r.get("source", "evidence.json")) for r in evidence.get("records", []) or []]
    exports, inventories, attachments, errors = [], [], [], []
    folders: dict[str, set[str]] = {}
    for n in files:
        folder, _, base = n.rpartition("/")
        folders.setdefault(folder, set()).add(base)
    inventory_roots = {f for f, bases in folders.items() if f and {"START.json", "lists-1.json"} <= bases}
    for name, data in files.items():
        base = name.rsplit("/", 1)[-1]
        folder = name.rsplit("/", 1)[0] if "/" in name else ""
        if base in CORE_FILES and folder == "":
            continue
        entry = {"file": name, "bytes": len(data), "sha256": hashlib.sha256(data).hexdigest()}
        try:
            if folder in inventory_roots and folder:
                entry["kind"] = "site-inventory-member"
            elif base.lower().endswith(".csv"):
                rows = _records_from_csv(name, data)
                records += rows
                entry.update(kind="records-csv", rows=len(rows))
            elif base.lower().endswith(".json") and (folder.split("/")[0] == "records"):
                rows = _records_from_json(name, data)
                records += rows
                entry.update(kind="records-json", rows=len(rows))
            elif base.lower().endswith(".zip"):
                with zipfile.ZipFile(io.BytesIO(data)) as zf:
                    names = zf.namelist()
                if any("Microsoft.Flow/flows/" in n for n in names) or any(n.endswith(".zip") for n in names):
                    entry["kind"] = "flow-export"
                    exports.append((name, data))
                elif any(n.endswith("START.json") for n in names):
                    entry["kind"] = "site-inventory"
                    inventories.append((name, data))
                else:
                    entry["kind"] = "zip"
            elif base.lower().endswith((".png", ".jpg", ".jpeg", ".gif", ".bmp")):
                entry["kind"] = "screenshot (not machine-readable; transcribe the values it shows)"
            elif base.lower().endswith((".json", ".txt", ".log", ".md")):
                entry["kind"] = "text"
                entry["preview"] = data[:300].decode("utf-8", errors="replace")
            else:
                entry["kind"] = "other"
        except (ValueError, zipfile.BadZipFile, json.JSONDecodeError, UnicodeDecodeError) as exc:
            entry["kind"] = "unreadable"
            errors.append(f"{name}: {exc}")
        attachments.append(entry)
    for root in sorted(r for r in inventory_roots if r):
        inventories.append((root, {n[len(root) + 1:]: d for n, d in files.items() if n.startswith(root + "/")}))
    return {"records": records, "exports": exports, "inventories": inventories, "attachments": attachments,
            "errors": errors}


# ---------------------------------------------------------------- exports and inventories

def _repo_package(component_id: str, version: str | None) -> Path | None:
    from .analyze import _version_key
    comps = load_components()
    best = None
    for path in sorted(RELEASES.glob("*.zip")) if RELEASES.exists() else []:
        c = match_component(path.name, comps)
        if c["componentId"] != component_id or not c["version"]:
            continue
        if version and _version_key(c["version"]) == _version_key(version):
            return path
        if best is None or _version_key(c["version"]) > _version_key(match_component(best.name, comps)["version"]):
            best = path
    return best


def compare_exports(exports: list[tuple[str, bytes]], tmp: Path) -> list[dict[str, Any]]:
    from .flowdiff import diff_packages
    results = []
    tmp.mkdir(parents=True, exist_ok=True)
    for name, data in exports:
        local = tmp / Path(name).name
        local.write_bytes(data)
        comp = match_component(local.name)
        built = _repo_package(comp["componentId"], comp["version"]) if comp["componentId"] != "UNKNOWN" else None
        if not built:
            results.append({"export": name, "componentId": comp["componentId"], "code": "BUILT_PACKAGE_NOT_FOUND",
                            "tag": "UNKNOWN", "fact": f"{name}: no local built package to compare with "
                                                      f"(name it like the release ZIP, or run flow-diff by hand)"})
            continue
        try:
            diff = diff_packages(built, local)
        except (ValueError, OSError, zipfile.BadZipFile) as exc:
            results.append({"export": name, "code": "EXPORT_UNREADABLE", "tag": "OBSERVED", "fact": str(exc)})
            continue
        changed = sum(len(f["changed"]) + len(f["addedInDeployed"]) + len(f["missingFromDeployed"])
                      for f in diff["flows"])
        results.append({"export": name, "componentId": comp["componentId"], "built": built.name,
                        "code": diff["code"], "tag": "DERIVED", "actionsDiffering": changed,
                        "fact": f"Deployed export {name} vs built {built.name}: {diff['code']}"
                                + (f" ({changed} actions differ)" if changed else ""),
                        "detail": diff})
    return results


def audit_inventories(inventories: list[tuple[str, Any]], tmp: Path, baseline: Path) -> list[dict[str, Any]]:
    from .schema import audit
    results = []
    tmp.mkdir(parents=True, exist_ok=True)
    for name, payload in inventories:
        if isinstance(payload, bytes):
            local = tmp / Path(name).name
            local.write_bytes(payload)
        else:
            local = tmp / (Path(name).name or "inventory")
            for member, data in payload.items():
                target = local / member
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
        try:
            res = audit(local, baseline)
        except (ValueError, OSError, KeyError) as exc:
            results.append({"inventory": name, "status": "UNREADABLE", "tag": "OBSERVED", "fact": str(exc)})
            continue
        results.append({"inventory": name, "status": res["status"], "tag": "DERIVED",
                        "fact": f"Site inventory {name} vs schema baseline: {res['status']} "
                                f"({len(res['findings'])} findings)", "findings": res["findings"]})
    return results


# ---------------------------------------------------------------- records along the chain

def _norm(value: Any) -> str:
    if value is None:
        return ""
    if isinstance(value, dict):
        value = value.get("Url") or value.get("Title") or value.get("LookupValue") or json.dumps(value, sort_keys=True)
    return re.sub(r"\s+", " ", str(value)).strip()


def _internal_names(list_name: str, lists_meta: dict[str, dict[str, Any]]) -> dict[str, str] | None:
    """display or internal name -> internal name for a baseline list, or None when the list is unknown."""
    for meta in lists_meta.values():
        if (meta.get("title") or "").lower() == list_name.lower():
            mapping = {}
            for internal, attrs in meta["fields"].items():
                mapping[internal] = internal
                if attrs.get("Title"):
                    mapping.setdefault(attrs["Title"], internal)
            return mapping
    return None


def _pipeline_depth(pipeline: dict[str, Any] | None) -> dict[str, int]:
    """list title (lower) -> hand-off depth: a list written by a flow that consumes list L is deeper than L."""
    if not pipeline:
        return {}
    writes: dict[str, set[str]] = {}
    for key, n in pipeline["lists"].items():
        for w in n["writers"]:
            writes.setdefault(w, set()).add(key)
    depth = {key: 0 for key in pipeline["lists"]}
    for _ in range(12):  # bounded: hand-off graphs contain cycles (status write-backs)
        changed = False
        for e in pipeline["handoffs"]:
            for target in writes.get(e["to"], ()):
                if target != e["via"] and depth[target] < min(depth[e["via"]] + 1, 12):
                    depth[target] = depth[e["via"]] + 1
                    changed = True
        if not changed:
            break
    return {(pipeline["lists"][k]["title"] or k.split(":", 1)[-1]).lower(): d for k, d in depth.items()}


def order_records(records: list[dict[str, Any]], chain: list[str] | None,
                  pipeline: dict[str, Any] | None) -> tuple[list[dict[str, Any]], str]:
    """Chain order: evidence "chain" list, else numeric file prefixes, else pipeline depth, else as supplied."""
    inf = float("inf")
    chain_idx = {c.lower(): i for i, c in enumerate(chain or [])}
    depth = _pipeline_depth(pipeline)
    basis = "chain" if chain_idx else "explicit order" if any(r.get("order") is not None for r in records) \
        else "pipeline hand-off depth" if any((r.get("list") or "").lower() in depth for r in records) \
        else "as supplied"

    def key(item):
        i, r = item
        name = (r.get("list") or "").lower()
        explicit = chain_idx.get(name, r.get("order"))
        return (explicit if explicit is not None else inf, depth.get(name, inf) if not chain_idx else inf, i)
    return [r for _, r in sorted(enumerate(records), key=key)], basis


def analyze_records(records: list[dict[str, Any]], lists_meta: dict[str, dict[str, Any]],
                    pipeline: dict[str, Any] | None, correlation_keys: list[str] | None = None,
                    chain: list[str] | None = None) -> dict[str, Any]:
    keys = [k for k in (correlation_keys or []) if k]
    records, basis = order_records(records, chain, pipeline)
    if keys:
        records = [r for r in records if r.get("source") == "evidence.json"
                   or any(k in _norm(v) for v in (r.get("fields") or {}).values() for k in keys)]
    findings: list[dict[str, Any]] = []
    normalized = []
    for r in records:
        mapping = _internal_names(r.get("list", ""), lists_meta)
        fields = {}
        for name, value in (r.get("fields") or {}).items():
            internal = mapping.get(name, name) if mapping else name
            fields[internal] = value
            if mapping is not None and name not in mapping and not name.startswith(("_", "odata", "@")) \
                    and name not in IGNORED_COMPARE:
                findings.append({"code": "RECORD_FIELD_NOT_IN_SCHEMA", "tag": "OBSERVED", "list": r.get("list"),
                                 "field": name, "fact": f"{r.get('list')} record has '{name}', which is neither an "
                                                         f"internal nor a display name in the schema baseline"})
            if STATUS_FIELD_RE.search(internal) and BAD_STATUS_RE.search(_norm(value)):
                findings.append({"code": "RECORD_STATUS", "tag": "OBSERVED", "list": r.get("list"),
                                 "itemId": r.get("itemId"), "field": internal,
                                 "fact": f"{r.get('list')} item {r.get('itemId') or '?'}: {internal} = "
                                         f"{_norm(value)[:200]}"})
        normalized.append({"list": r.get("list"), "itemId": r.get("itemId"), "componentId": r.get("componentId"),
                           "stage": r.get("stage"), "source": r.get("source"), "fields": fields})

    # Compare the same field across consecutive stages of the chain (records are in chain order).
    stage_lists = []
    for r in normalized:
        if not stage_lists or stage_lists[-1]["list"] != r["list"]:
            stage_lists.append(r)
    seen: set[tuple[str, str, str]] = set()
    for i, later in enumerate(stage_lists):
        for earlier in stage_lists[:i]:
            for name, value in later["fields"].items():
                if name in IGNORED_COMPARE or name not in earlier["fields"]:
                    continue
                before, after = _norm(earlier["fields"][name]), _norm(value)
                if not before or before == after or (name, earlier["list"], later["list"]) in seen:
                    continue
                seen.add((name, earlier["list"], later["list"]))
                kind = "LOST" if not after else ("ENCODING_DIFFERENCE" if _decoded(before) == _decoded(after)
                                                 else "CHANGED")
                writers = _writers(pipeline, later["list"], name)
                findings.append({
                    "code": "RECORD_VALUE_LOST" if kind == "LOST" else "RECORD_VALUE_CHANGED", "tag": "DERIVED",
                    "field": name, "from": earlier["list"], "to": later["list"], "kind": kind,
                    "orderBasis": basis,
                    "before": before[:300], "after": after[:300], "writers": writers,
                    "fact": f"{name} is '{before[:120]}' in {earlier['list']} but "
                            f"{'blank' if kind == 'LOST' else repr(after[:120])} in {later['list']}"
                            + (f"; written there by " + ", ".join(sorted({w['family'] for w in writers}))
                               if writers else "; no packaged flow writes it there" if pipeline
                               else "; writer unknown (no pipeline map)")})
    return {"records": normalized, "findings": findings, "orderBasis": basis}


def _decoded(text: str) -> str:
    from urllib.parse import unquote
    return unquote(text)


def _writers(pipeline: dict[str, Any] | None, list_name: str, field: str) -> list[dict[str, Any]]:
    """Which packaged flow writes <list>.<field>, with the action path and value expression."""
    if not pipeline:
        return []
    out, families = [], set()
    for f in pipeline["flows"]:
        if "error" in f:
            continue
        fam = re.sub(r"-\d+$", "", f["componentId"])
        for a in f["access"]:
            if not a.get("isWrite") or field not in (a.get("fieldValues") or {}):
                continue
            if not any((l.get("title") or "").lower() == list_name.lower() or l["key"].lower().endswith(
                    ":" + list_name.lower()) for l in a["lists"]):
                continue
            if (fam, a["path"]) in families:
                continue
            families.add((fam, a["path"]))
            value = a["fieldValues"][field]
            sources = {ref: f["valueSources"][ref] for ref in f.get("valueSources", {})
                       if isinstance(value, str) and ref in value}
            out.append({"family": fam, "componentId": f["componentId"], "flowName": f["flowName"],
                        "action": a["path"], "value": value, "valueSources": sources})
    return out[:12]
