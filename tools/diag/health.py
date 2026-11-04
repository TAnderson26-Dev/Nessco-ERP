"""Offline analysis of an ERP Health Check export (`python -m tools.diag health <folder|zip>`).

Reads the folder written by the "ERP Health Check" flow (schema ERP-HEALTH-CHECK-1) and reports:
  export      completeness, errors.json, rows exported vs list ItemCount
  schema      live schema vs baseline; fields/lists the flows write that the live site lacks
  probes      ERP-only create/read/update/recycle results per generic list
  statuses    status/state value counts, failed values with their error text, stuck work
  fill        per-field fill rate for every field a flow writes (0 % = writer never lands)
  chain       each source file followed through every ERP list that references it
  tracker     newest PO Tracker per folder vs the latest ERP Import Runs record
  procurement dangling lookups, vendor-name variants, repeat imports, tracker content (procurement.py)
  activity    list last-modified ages

Every finding carries a tag: OBSERVED (read from the export) or DERIVED (computed from it).
"""

from __future__ import annotations

import datetime as dt
import json
import re
import tempfile
import urllib.parse
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from . import procurement
from .ingest import BAD_STATUS_RE, package_files

SCHEMA = "ERP-HEALTH-CHECK-1"
GUID_RE = re.compile(r"\b[0-9a-f]{8}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{4}-?[0-9a-f]{12}\b", re.IGNORECASE)
SOURCE_PREFIX = "/sites/systemsintegrationprojects/"
STATE_FIELDS = re.compile(r"(Status|State|Outcome|Result)$", re.IGNORECASE)
ERROR_FIELDS = re.compile(r"(Error|Message|Reason|Exception)", re.IGNORECASE)
WAITING_RE = re.compile(r"^(PENDING|PROCESSING|QUEUED|RUNNING|IN_PROGRESS|WAITING.*|CLAIMED|RETRY.*)$", re.IGNORECASE)
CHAIN_ENTRY = ("intake log",)
CHAIN_STAGING = ("source documents", "processing queue", "pdf queue", "import exceptions", "import runs")
SYSTEM_FIELDS = {"Title", "ContentTypeId", "ComplianceAssetId", "_ColorTag", "Attachments"}


def _parse_time(value: Any) -> dt.datetime | None:
    if not isinstance(value, str) or len(value) < 10:
        return None
    try:
        return dt.datetime.fromisoformat(value.replace("Z", "+00:00")).astimezone(dt.timezone.utc)
    except ValueError:
        return None


def _filled(value: Any) -> bool:
    if value is None:
        return False
    if isinstance(value, str):
        return value.strip() != ""
    if isinstance(value, (list, dict)):
        return any(_filled(v) for v in (value.values() if isinstance(value, dict) else value))
    return True


def _field_value(row: dict[str, Any], field: str) -> tuple[bool, Any]:
    """Item JSON uses internal names; lookups/people come back as <Name>Id."""
    for key in (field, field + "Id", "OData_" + field, field.replace(" ", "_x0020_")):
        if key in row:
            return True, row[key]
    return False, None


# ---------------------------------------------------------------- reading the export

def load_export(source: str | Path) -> dict[str, Any]:
    files = package_files(source)
    roots = [n[: -len("START.json")] for n in files if n.endswith("START.json")]
    root = next((r for r in roots if json.loads(files[r + "START.json"].decode("utf-8-sig"))
                 .get("schemaVersion") == SCHEMA), None)
    if root is None:
        raise ValueError(f"{source}: no START.json with schemaVersion {SCHEMA}; not an ERP Health Check export")
    members = {n[len(root):]: d for n, d in files.items() if n.startswith(root) and "/" not in n[len(root):]}

    def doc(name: str, default: Any = None) -> Any:
        return json.loads(members[name].decode("utf-8-sig")) if name in members else default

    def pages(prefix: str) -> tuple[list[Any], int]:
        names = sorted((n for n in members if re.fullmatch(re.escape(prefix) + r"-\d+\.json", n)),
                       key=lambda n: int(n.rsplit("-", 1)[1][:-5]))
        rows: list[Any] = []
        for n in names:
            rows += doc(n, {}).get("value", [])
        return rows, len(names)

    catalog, _ = pages("lists")
    lists = {}
    for lst in catalog:
        lid = str(lst.get("Id", "")).lower()
        items, item_pages = pages(f"{lst.get('Id')}-items")
        fields, _ = pages(f"{lst.get('Id')}-fields")
        lists[lid] = {"meta": lst, "items": items, "itemPages": item_pages, "fields": fields}
    sources = {}
    for name in members:
        m = re.fullmatch(r"source-([0-9a-fA-F-]{36})-list\.json", name)
        if m:
            items, item_pages = pages(f"source-{m.group(1)}-items")
            sources[m.group(1).lower()] = {"meta": doc(name, {}), "items": items, "itemPages": item_pages}
    for name in members:
        m = re.fullmatch(r"source-([0-9a-fA-F-]{36})-items-1\.json", name)
        if m and m.group(1).lower() not in sources:
            items, item_pages = pages(f"source-{m.group(1)}-items")
            sources[m.group(1).lower()] = {"meta": {}, "items": items, "itemPages": item_pages}
    site = {key: doc(f"site-{key}-1.json") for key in ("web", "currentuser", "permissions", "timezone")}
    tracker_files = {m.group(1).lower(): members[name] for name in members
                     if (m := re.fullmatch(r"tracker-([0-9a-fA-F-]{36})\.xlsx", name))}
    return {"root": root.rstrip("/"), "start": doc("START.json", {}), "complete": doc("COMPLETE.json"),
            "errors": doc("errors.json"), "probes": doc("probe-results.json"), "site": site,
            "lists": lists, "sources": sources, "members": sorted(members),
            "trackers": doc("trackers.json", []), "trackerFiles": tracker_files}


# ---------------------------------------------------------------- checks

def _finding(severity: str, code: str, tag: str, fact: str, **extra: Any) -> dict[str, Any]:
    return {"severity": severity, "code": code, "tag": tag, "fact": fact, **extra}


def check_export(exp: dict[str, Any]) -> list[dict[str, Any]]:
    out = []
    complete = exp["complete"]
    if not complete:
        out.append(_finding("DEFECT", "EXPORT_NOT_COMPLETE", "OBSERVED",
                            "COMPLETE.json missing: the flow stopped before the end; every result below is partial."))
    elif complete.get("status") != "COMPLETE":
        out.append(_finding("WARN", "EXPORT_COMPLETE_WITH_ERRORS", "OBSERVED",
                            f"COMPLETE.json status {complete.get('status')} with {complete.get('errorCount')} "
                            "recorded errors; affected resources are listed below."))
    if exp["errors"] is None and complete:
        out.append(_finding("WARN", "ERRORS_FILE_MISSING", "OBSERVED", "errors.json missing from a finished export."))
    for err in exp["errors"] or []:
        out.append(_finding("WARN" if err.get("code") != "READ_FAILED" else "DEFECT",
                            "EXPORT_" + str(err.get("code")), "OBSERVED",
                            f"{err.get('resource')}: {err.get('code')} {err.get('reason') or ''} "
                            f"HTTP {err.get('statusCode')}".strip(), detail=err.get("detail")))
    for lid, lst in exp["lists"].items():
        meta = lst["meta"]
        if lst["itemPages"] and meta.get("BaseType") == 0 and meta.get("ItemCount") is not None \
                and len(lst["items"]) != meta["ItemCount"]:
            out.append(_finding("INFO", "ROWS_DIFFER_FROM_ITEMCOUNT", "DERIVED",
                                f"{meta.get('Title')}: exported {len(lst['items'])} rows, ItemCount "
                                f"{meta['ItemCount']} (items changed during the run, or paging stopped).",
                                list=meta.get("Title")))
    return out


def _pipeline_lists(pipeline: dict[str, Any] | None) -> list[dict[str, Any]]:
    if not pipeline:
        return []
    return [v for v in pipeline.get("lists", {}).values()
            if v.get("site") == "HoustonOperationsERP" and not str(v.get("title") or "").startswith("<")]


def _match_live(entry: dict[str, Any], exp: dict[str, Any]) -> dict[str, Any] | None:
    if entry.get("id") and entry["id"].lower() in exp["lists"]:
        return exp["lists"][entry["id"].lower()]
    title = (entry.get("title") or "").lower()
    return next((l for l in exp["lists"].values() if str(l["meta"].get("Title", "")).lower() == title), None) \
        if title else None


def check_schema(exp: dict[str, Any], export_dir: Path | None, pipeline: dict[str, Any] | None,
                 baseline: Path | None) -> tuple[list[dict[str, Any]], dict[str, Any] | None]:
    out, audit_result = [], None
    if export_dir is not None and baseline and Path(baseline).exists():
        from .schema import audit
        try:
            audit_result = audit(export_dir, baseline)
        except (ValueError, OSError, KeyError) as exc:
            out.append(_finding("WARN", "SCHEMA_AUDIT_UNREADABLE", "OBSERVED", str(exc)))
        else:
            for f in audit_result["findings"]:
                if f["severity"] in ("FAIL", "WARN") and f["code"] != "INCOMPLETE_PACKAGE":
                    what = " ".join(str(f[k]) for k in ("list", "field", "attribute") if f.get(k))
                    out.append(_finding("WARN", "SCHEMA_" + f["code"], "DERIVED",
                                        f"Live vs baseline: {f['code']} {what} {f.get('detail', '')}".strip()))
    for entry in _pipeline_lists(pipeline):
        live = _match_live(entry, exp)
        writers = sorted({c for comps in entry.get("fieldsWritten", {}).values() for c in comps}
                         | set(entry.get("writers", {})))
        if live is None:
            if writers or entry.get("readers"):
                out.append(_finding("DEFECT", "FLOW_LIST_MISSING_LIVE", "DERIVED",
                                    f"Flows use list '{entry.get('title') or entry.get('id')}' but the live site has "
                                    "no list with that title/id.", list=entry.get("title"), components=writers or
                                    sorted(entry.get("readers", {}))))
            continue
        live_by_name = {f.get("InternalName"): f for f in live["fields"] if f.get("InternalName")}
        live_fields = set(live_by_name) | {f.get("Title") for f in live["fields"]}
        if not live["fields"]:
            continue
        for field, comps in sorted(entry.get("fieldsWritten", {}).items()):
            lookup_name = field[:-2] if field.endswith("Id") else None
            lookup_field = live_by_name.get(lookup_name) if lookup_name else None
            if lookup_field and str(lookup_field.get("TypeAsString", "")).startswith(("Lookup", "User")):
                continue
            if field not in live_fields:
                out.append(_finding("DEFECT", "FIELD_WRITTEN_NOT_IN_LIVE_SCHEMA", "DERIVED",
                                    f"{live['meta'].get('Title')}: flows write '{field}' but the live list has no "
                                    "field with that internal name; SharePoint rejects or drops the value.",
                                    list=live["meta"].get("Title"), field=field, components=comps))
    return out, audit_result


def check_probes(exp: dict[str, Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    out, rows = [], []
    if exp["probes"] is None:
        return [_finding("WARN", "PROBE_RESULTS_MISSING", "OBSERVED", "probe-results.json not in the export.")], rows
    for probe in exp["probes"]:
        steps = {s.get("step"): s for s in probe.get("steps") or []}
        row = {"list": probe.get("list"), **{k: steps.get(k, {}).get("status", "Not run")
                                             for k in ("create", "read", "update", "recycle")}}
        rows.append(row)
        for name in ("create", "read", "update", "recycle"):
            step = steps.get(name)
            if step and step.get("status") != "Succeeded":
                out.append(_finding("DEFECT", f"PROBE_{name.upper()}_FAILED", "OBSERVED",
                                    f"{probe.get('list')}: {name} {step.get('status')} HTTP {step.get('statusCode')}",
                                    list=probe.get("list"), detail=step.get("detail")))
        create = steps.get("create", {})
        if create.get("status") == "Succeeded" and steps.get("recycle", {}).get("status") != "Succeeded":
            out.append(_finding("WARN", "PROBE_ITEM_LEFT", "DERIVED",
                                f"{probe.get('list')}: probe item {create.get('itemId')} was created but not "
                                "recycled; delete the DIAG-PROBE item manually.", list=probe.get("list")))
        read = steps.get("read", {})
        if read.get("status") == "Succeeded" and not str(read.get("title", "")).startswith("DIAG-PROBE-"):
            out.append(_finding("DEFECT", "PROBE_READBACK_MISMATCH", "OBSERVED",
                                f"{probe.get('list')}: read back Title '{read.get('title')}' differs from what "
                                "was written.", list=probe.get("list")))
    return out, rows


def _visible(exp: dict[str, Any]) -> list[dict[str, Any]]:
    return [l for l in exp["lists"].values() if l["itemPages"]]


def check_statuses(exp: dict[str, Any], now: dt.datetime, stuck_hours: float) -> tuple[list, dict]:
    out, table = [], {}
    for lst in _visible(exp):
        title = lst["meta"].get("Title")
        rows = [r for r in lst["items"] if not str(r.get("Title", "")).startswith("DIAG-PROBE")]
        keys = {k for r in rows for k in r if STATE_FIELDS.search(k) and not k.endswith("Id")}
        errs = sorted({k for r in rows for k in r if ERROR_FIELDS.search(k)})
        for key in sorted(keys):
            counts = Counter(str(r.get(key)) for r in rows if _filled(r.get(key)))
            if not counts:
                continue
            table.setdefault(title, {})[key] = dict(counts.most_common())
            for value, n in counts.items():
                bad = [r for r in rows if str(r.get(key)) == value]
                if BAD_STATUS_RE.search(value):
                    examples = [{"Id": r.get("Id"), "Title": r.get("Title"), "Modified": r.get("Modified"),
                                 **{e: r.get(e) for e in errs if _filled(r.get(e))}} for r in bad[:5]]
                    texts = Counter(str(r.get(e))[:200] for r in bad for e in errs if _filled(r.get(e)))
                    out.append(_finding("WARN", "STATUS_FAILED_VALUE", "OBSERVED",
                                        f"{title}: {n} item(s) with {key} = {value}", list=title, field=key,
                                        count=n, topErrors=texts.most_common(5), examples=examples))
                elif WAITING_RE.match(value):
                    old = [r for r in bad if (t := _parse_time(r.get("Modified"))) and
                           (now - t).total_seconds() > stuck_hours * 3600]
                    if old:
                        oldest = min(_parse_time(r["Modified"]) for r in old)
                        out.append(_finding("WARN", "STATUS_STUCK", "DERIVED",
                                            f"{title}: {len(old)} item(s) in {key} = {value} unchanged for more "
                                            f"than {stuck_hours:g} h (oldest {oldest:%Y-%m-%d %H:%M} UTC)",
                                            list=title, field=key, count=len(old),
                                            examples=[{"Id": r.get("Id"), "Title": r.get("Title"),
                                                       "Modified": r.get("Modified"),
                                                       **{e: r.get(e) for e in errs if _filled(r.get(e))}}
                                                      for r in old[:5]]))
    return out, table


def check_fill(exp: dict[str, Any], pipeline: dict[str, Any] | None) -> tuple[list, dict]:
    out, table = [], {}
    for entry in _pipeline_lists(pipeline):
        live = _match_live(entry, exp)
        if live is None or not live["itemPages"]:
            continue
        rows = [r for r in live["items"] if not str(r.get("Title", "")).startswith("DIAG-PROBE")
                and r.get("FSObjType", 0) in (0, "0")]
        title = live["meta"].get("Title")
        if not rows:
            continue
        for field, comps in sorted(entry.get("fieldsWritten", {}).items()):
            if field in SYSTEM_FIELDS:
                continue
            present = [_field_value(r, field) for r in rows]
            if not any(p[0] for p in present):
                table.setdefault(title, {})[field] = None
                continue
            filled = sum(1 for p in present if p[0] and _filled(p[1]))
            table.setdefault(title, {})[field] = round(filled / len(rows), 3)
            if filled == 0:
                out.append(_finding("WARN", "FIELD_NEVER_FILLED", "DERIVED",
                                    f"{title}: '{field}' is empty on all {len(rows)} item(s) although "
                                    f"{', '.join(comps)} write it.", list=title, field=field, components=comps))
    return out, table


def _keys_of(value: Any, out: set[str]) -> None:
    if isinstance(value, dict):
        for v in value.values():
            _keys_of(v, out)
        return
    if not isinstance(value, str) or len(value) < 20:
        return
    for g in GUID_RE.findall(value):
        out.add("guid:" + g.replace("-", "").lower())
    text = urllib.parse.unquote(value).lower()
    pos = text.find(SOURCE_PREFIX)
    if pos >= 0:
        out.add("path:" + re.split(r"[?#]", text[pos + len(SOURCE_PREFIX):])[0])


def _row_keys(row: dict[str, Any]) -> set[str]:
    keys: set[str] = set()
    for v in row.values():
        _keys_of(v, keys)
    path, name = row.get("SourcePath"), row.get("SourceName") or row.get("FileName")
    if isinstance(path, str) and isinstance(name, str) and path and name:
        joined = urllib.parse.unquote(path).strip("/").lower()
        joined = joined[len(SOURCE_PREFIX) - 1:] if joined.startswith(SOURCE_PREFIX[1:]) else joined
        keys.add("path:" + joined + "/" + name.lower())
    return keys


def _file_keys(f: dict[str, Any]) -> set[str]:
    keys = set()
    if f.get("UniqueId"):
        keys.add("guid:" + str(f["UniqueId"]).strip("{}").replace("-", "").lower())
    if f.get("FileRef"):
        ref = urllib.parse.unquote(str(f["FileRef"])).lower()
        if ref.startswith(SOURCE_PREFIX):
            keys.add("path:" + ref[len(SOURCE_PREFIX):])
    return keys


LIBRARY_TOKEN_RE = re.compile(r"(?<!\d)(\d{6})[ _]projects", re.I)
BULK_MINUTE_FILES = 50


def _library_number(text: Any) -> str | None:
    m = re.match(r"\s*(\d{6})", str(text or ""))
    return m.group(1) if m else None


def _row_library(row: dict[str, Any]) -> str | None:
    for field in ("SourceRecordKey", "SourcePath", "Title"):
        if m := LIBRARY_TOKEN_RE.search(str(row.get(field) or "")):
            return m.group(1)
    return None


def _change_profile(files: list[dict[str, Any]]) -> dict[str, Any]:
    """When, by whom and where unreferenced files changed, so a bulk change stands out."""
    minutes: dict[str, Counter] = defaultdict(Counter)
    days, editors, folders = Counter(), Counter(), Counter()
    for f in files:
        modified = str(f.get("Modified") or "")
        editor = (f.get("Editor") or {}).get("Title") or "(unknown)"
        parts = urllib.parse.unquote(str(f.get("FileRef") or "")).split("/")
        days[modified[:10]] += 1
        editors[editor] += 1
        folders[parts[4] if len(parts) > 5 else "(library root)"] += 1
        minutes[modified[:16]][editor] += 1
    minute, by_editor = max(minutes.items(), key=lambda kv: (sum(kv[1].values()), kv[0]), default=("", Counter()))
    return {"byDay": dict(sorted(days.items())), "topEditors": editors.most_common(5),
            "topFolders": folders.most_common(5),
            "largestSameMinute": {"minute": minute, "count": sum(by_editor.values()),
                                  "editors": by_editor.most_common(3)}}


def check_chain(exp: dict[str, Any], library_roots: dict[str, str]) -> tuple[list, dict]:
    """Where source files stop along the chain.

    A file counts as not taken in only after its own library's first Intake Log
    record (each library's intake flow starts on its own date) and before the
    export started (the ERP lists are read before the source libraries).
    """
    out: list[dict[str, Any]] = []
    index: dict[str, set[str]] = defaultdict(set)
    rows_by_key: dict[tuple[str, str], dict[str, Any]] = {}
    entry = next((t for l in _visible(exp) if any(c in (t := str(l["meta"].get("Title", ""))).lower()
                                                for c in CHAIN_ENTRY)), None)
    entry_by_key: dict[str, dt.datetime] = {}
    entry_by_library: dict[str, dt.datetime] = {}
    first_intake: dt.datetime | None = None
    for lst in _visible(exp):
        title = lst["meta"].get("Title") or lst["meta"].get("Id")
        for row in lst["items"]:
            keys = _row_keys(row)
            for key in keys:
                index[key].add(title)
                rows_by_key.setdefault((title, key), row)
            if title == entry and (created := _parse_time(row.get("Created"))):
                first_intake = min(created, first_intake or created)
                for key in keys:
                    entry_by_key[key] = min(created, entry_by_key.get(key, created))
                if lib := _row_library(row):
                    entry_by_library[lib] = min(created, entry_by_library.get(lib, created))
    if not exp["sources"]:
        return [_finding("WARN", "NO_SOURCE_METADATA", "OBSERVED", "No source library files in the export.")], {}
    export_start = _parse_time((exp.get("start") or {}).get("startedUtc"))
    reach: Counter = Counter()
    per_library = {}
    for lib_id, src in exp["sources"].items():
        root = library_roots.get(lib_id) or src["meta"].get("Title") or lib_id
        files = [(r, _file_keys(r)) for r in src["items"] if str(r.get("FSObjType")) == "0"]
        starts = [entry_by_key[k] for _, keys in files for k in keys if k in entry_by_key]
        if (number := _library_number(root)) in entry_by_library:
            starts.append(entry_by_library[number])
        lib_start = min(starts, default=None)
        window_start = lib_start or first_intake
        basis = "LIBRARY_FIRST_INTAKE" if lib_start else "SITE_FIRST_INTAKE" if first_intake else None
        stats = Counter()
        not_taken, before_start, stalled = [], [], defaultdict(list)
        for f, keys in files:
            lists_hit = set().union(*(index.get(k, set()) for k in keys)) if keys else set()
            stats["files"] += 1
            for t in lists_hit:
                reach[t] += 1
            if not lists_hit:
                modified = _parse_time(f.get("Modified"))
                if not (first_intake and modified and modified >= first_intake):
                    continue
                if export_start and modified >= export_start:
                    stats["modifiedAfterExportStart"] += 1
                elif modified >= window_start:
                    stats["notIntakenSinceLibraryIntake"] += 1
                    not_taken.append(f)
                else:
                    stats["notIntakenBeforeLibraryIntake"] += 1
                    before_start.append(f)
                continue
            stats["referenced"] += 1
            downstream = {t for t in lists_hit if not any(c in t.lower() for c in CHAIN_ENTRY + CHAIN_STAGING)}
            if downstream:
                stats["reachedTargetList"] += 1
            else:
                ext = Path(str(f.get("FileLeafRef") or f.get("FileRef") or "")).suffix.lower() or "(none)"
                stalled[ext].append((f, keys, sorted(lists_hit)))
                stats["stalledBeforeTargets"] += 1
        per_library[root] = {**stats, "intakeStartUtc": window_start.isoformat() if window_start else None,
                             "intakeStartBasis": basis}
        cutoff = f" and before the export started ({export_start:%Y-%m-%d %H:%M} UTC)" if export_start else ""
        if not_taken:
            since = (f"after this library's first Intake Log record ({window_start:%Y-%m-%d %H:%M} UTC)"
                     if basis == "LIBRARY_FIRST_INTAKE" else
                     f"after the site's first Intake Log record ({window_start:%Y-%m-%d %H:%M} UTC); no Intake "
                     "Log row belongs to this library, so its intake flow may never have logged a file")
            out.append(_finding("WARN", "SOURCE_NOT_INTAKEN", "DERIVED",
                                f"{root}: {len(not_taken)} file(s) modified {since}{cutoff} are referenced by no "
                                "ERP list.", library=root, count=len(not_taken),
                                intakeStartUtc=window_start.isoformat(), intakeStartBasis=basis,
                                profile=_change_profile(not_taken), examples=[{
                                    "FileRef": f.get("FileRef"), "Modified": f.get("Modified"),
                                    "Editor": (f.get("Editor") or {}).get("Title")} for f in not_taken[:5]]))
        if before_start:
            out.append(_finding("INFO", "SOURCE_CHANGED_BEFORE_LIBRARY_INTAKE", "DERIVED",
                                f"{root}: {len(before_start)} file(s) referenced by no ERP list were modified after "
                                f"the site's first Intake Log record ({first_intake:%Y-%m-%d %H:%M} UTC) but before "
                                f"this library's first one ({window_start:%Y-%m-%d %H:%M} UTC). They fall outside "
                                "this library's live intake window; they are not intake misses. Take them in "
                                "with a reconciliation backfill if they are needed.", library=root,
                                count=len(before_start), intakeStartUtc=window_start.isoformat(),
                                profile=_change_profile(before_start)))
        changed = not_taken + before_start
        burst = _change_profile(changed)["largestSameMinute"] if changed else {}
        if burst.get("count", 0) >= BULK_MINUTE_FILES:
            who = ", ".join(f"{e} {n}" for e, n in burst["editors"])
            out.append(_finding("INFO", "SOURCE_BULK_CHANGE_SUSPECTED", "INFERRED",
                                f"{root}: {burst['count']} unreferenced file(s) share the modified minute "
                                f"{burst['minute']} UTC ({who}). That pattern fits a bulk change such as a copy, "
                                "move, metadata edit or sync. Confirm it in the source version history (look "
                                "only) before treating these files as intake misses.", library=root,
                                count=burst["count"], minute=burst["minute"], editors=burst["editors"]))
        for ext, entries in sorted(stalled.items(), key=lambda kv: -len(kv[1])):
            examples = []
            for f, keys, hit in entries[:5]:
                ex: dict[str, Any] = {"FileRef": f.get("FileRef"), "lists": hit}
                for t in hit:
                    row = next((rows_by_key[(t, k)] for k in sorted(keys) if (t, k) in rows_by_key), None)
                    state = {k: v for k, v in (row or {}).items()
                             if (STATE_FIELDS.search(k) or ERROR_FIELDS.search(k)) and _filled(v)}
                    if state:
                        ex[t] = state
                examples.append(ex)
            reached = sorted({t for _, _, h in entries for t in h})
            out.append(_finding("WARN", "STALLED_BEFORE_TARGET_LISTS", "DERIVED",
                                f"{root}: {len(entries)} {ext} file(s) reached only {', '.join(reached)} "
                                "and no target list.", library=root, extension=ext, count=len(entries),
                                examples=examples))
    return out, {"firstIntakeUtc": first_intake.isoformat() if first_intake else None,
                 "filesReachingList": dict(reach.most_common()), "libraries": per_library}


PROJECT_FIELDS = ("ProjectNumber", "ProjectNumer", "Project_x0020_Number", "ProjectNo", "Project")
NAME_FIELDS = ("FileName", "SourceName")
SYNC_FIELDS = ("SourceModified", "LastSourceSync")
PROJECT_RE = re.compile(r"(?<!\d)(\d{6})(?!\d)")


def _project_of_path(path_key: str) -> str | None:
    """'path:600000 projects/625003 - x/...' -> '625003' (the project-root folder is the truth)."""
    parts = path_key[5:].split("/")
    m = PROJECT_RE.match(parts[1]) if len(parts) > 2 else None
    return m.group(1) if m else None


def _row_project(row: dict[str, Any], projects_by_id: dict[str, str]) -> tuple[str | None, str | None, bool]:
    """(field, project number, field present). Lookups resolve through ERP Projects."""
    for field in PROJECT_FIELDS:
        lookup = row.get(field + "Id")
        if field + "Id" in row:
            if lookup in (None, "", 0):
                return field, None, True
            return field, projects_by_id.get(str(lookup), f"<ERP Projects id {lookup}>"), True
        if field in row:
            value = row[field]
            if isinstance(value, dict):
                value = value.get("Title") or value.get("Description") or value.get("Url")
            m = PROJECT_RE.search(str(value or ""))
            return field, (m.group(1) if m else (str(value) if _filled(value) else None)), True
    return None, None, False


def check_fidelity(exp: dict[str, Any], library_roots: dict[str, str]) -> tuple[list, dict]:
    """Does each ERP row agree with the project root it came from? The source libraries are the truth."""
    out: list[dict[str, Any]] = []
    files: dict[str, dict[str, Any]] = {}
    lib_of_root: dict[str, str] = {}
    fully_read: set[str] = set()
    errors = [str(e.get("resource", "")) for e in exp["errors"] or [] if isinstance(e, dict)]
    project_folders: dict[str, str] = {}
    for lib_id, src in exp["sources"].items():
        if not any(r.startswith(f"source-{lib_id}") for r in errors):
            fully_read.add(lib_id)
        for f in src["items"]:
            ref = urllib.parse.unquote(str(f.get("FileRef") or "")).lower()
            if not ref.startswith(SOURCE_PREFIX):
                continue
            rel = ref[len(SOURCE_PREFIX):]
            lib_of_root.setdefault(rel.split("/")[0], lib_id)
            if str(f.get("FSObjType")) == "1" and rel.count("/") == 1:
                m = PROJECT_RE.match(rel.split("/")[1])
                if m:
                    project_folders.setdefault(m.group(1), f.get("FileRef"))
            if str(f.get("FSObjType")) == "0":
                for key in _file_keys(f):
                    files[key] = f
    projects_list = next((l for l in _visible(exp) if str(l["meta"].get("Title", "")).lower() == "erp projects"), None)
    projects_by_id: dict[str, str] = {}
    register: dict[str, Any] = {}
    for row in (projects_list or {}).get("items", []):
        m = PROJECT_RE.search(str(row.get("ProjectNumber") or row.get("Title") or ""))
        if m:
            projects_by_id[str(row.get("Id"))] = m.group(1)
            register.setdefault(m.group(1), row.get("Title"))

    table: dict[str, dict[str, int]] = {}
    examples: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for lst in _visible(exp):
        title = str(lst["meta"].get("Title") or lst["meta"].get("Id"))
        stats: Counter = Counter()
        seen: Counter = Counter()
        for row in lst["items"]:
            keys = _row_keys(row)
            matched = {id(files[k]): files[k] for k in keys if k in files}
            path_keys = [k for k in keys if k.startswith("path:")]
            if not matched:
                orphan = [k for k in path_keys if lib_of_root.get(k[5:].split("/")[0]) in fully_read]
                if orphan:
                    stats["orphan"] += 1
                    examples[(title, "orphan")].append({"Id": row.get("Id"), "path": orphan[0][5:]})
                continue
            stats["linked"] += 1
            for f in matched.values():
                seen[f.get("FileRef")] += 1
            truth = {p for f in matched.values() for k in _file_keys(f) if k.startswith("path:")
                     if (p := _project_of_path(k))}
            field, value, present = _row_project(row, projects_by_id)
            if present and len(truth) == 1:
                expected = next(iter(truth))
                stats["projectChecked"] += 1
                ex = {"Id": row.get("Id"), "field": field, "erp": value, "projectRoot": expected,
                      "file": next(iter(matched.values())).get("FileRef")}
                if not value:
                    stats["projectMissing"] += 1
                    examples[(title, "projectMissing")].append(ex)
                elif value != expected:
                    stats["projectMismatch"] += 1
                    examples[(title, "projectMismatch")].append(ex)
                else:
                    stats["projectMatch"] += 1
            if len(matched) == 1:
                f = next(iter(matched.values()))
                leaf = str(f.get("FileLeafRef") or str(f.get("FileRef", "")).rsplit("/", 1)[-1])
                for nf in NAME_FIELDS:
                    if _filled(row.get(nf)) and str(row[nf]).strip().lower() != leaf.lower():
                        stats["nameMismatch"] += 1
                        examples[(title, "nameMismatch")].append(
                            {"Id": row.get("Id"), "field": nf, "erp": row[nf], "projectRoot": leaf})
                        break
                source_time = _parse_time(f.get("Modified"))
                for sf in SYNC_FIELDS:
                    synced = _parse_time(row.get(sf))
                    if synced and source_time:
                        stats["syncChecked"] += 1
                        if (source_time - synced).total_seconds() > 60:
                            stats["stale"] += 1
                            examples[(title, "stale")].append(
                                {"Id": row.get("Id"), "field": sf, "erp": row.get(sf),
                                 "sourceModified": f.get("Modified"), "file": f.get("FileRef")})
                        break
        stats["duplicateSourceFiles"] = sum(1 for n in seen.values() if n > 1)
        if stats["linked"] or stats["orphan"]:
            table[title] = dict(stats)

    for title, s in sorted(table.items()):
        if s.get("projectMismatch"):
            out.append(_finding("DEFECT", "PROJECT_MISMATCH", "DERIVED",
                                f"{title}: {s['projectMismatch']} of {s['projectChecked']} row(s) carry a project number "
                                "different from the project-root folder of their source file.", list=title,
                                count=s["projectMismatch"], examples=examples[(title, "projectMismatch")][:5]))
        if s.get("projectMissing"):
            out.append(_finding("WARN", "PROJECT_MISSING", "DERIVED",
                                f"{title}: {s['projectMissing']} of {s['projectChecked']} row(s) have an empty project "
                                "although their source file sits in a project-root folder.", list=title,
                                count=s["projectMissing"], examples=examples[(title, "projectMissing")][:5]))
        if s.get("nameMismatch"):
            out.append(_finding("WARN", "FILE_NAME_MISMATCH", "DERIVED",
                                f"{title}: {s['nameMismatch']} row(s) name a different file than the source item "
                                "they reference (renamed after intake, or mis-linked).", list=title,
                                count=s["nameMismatch"], examples=examples[(title, "nameMismatch")][:5]))
        if s.get("stale"):
            out.append(_finding("WARN", "STALE_RECORD", "DERIVED",
                                f"{title}: {s['stale']} of {s['syncChecked']} row(s) were captured before their source "
                                "file last changed; the ERP holds an older version.", list=title, count=s["stale"],
                                examples=examples[(title, "stale")][:5]))
        if s.get("orphan"):
            out.append(_finding("WARN", "ORPHAN_RECORD", "DERIVED",
                                f"{title}: {s['orphan']} row(s) point to source paths that no longer exist in a fully "
                                "read library (moved, renamed or deleted at the source).", list=title,
                                count=s["orphan"], examples=examples[(title, "orphan")][:5]))
        if s.get("duplicateSourceFiles"):
            out.append(_finding("INFO", "DUPLICATE_SOURCE_ROWS", "DERIVED",
                                f"{title}: {s['duplicateSourceFiles']} source file(s) are referenced by more than one "
                                "row.", list=title, count=s["duplicateSourceFiles"]))
    if projects_list is not None and project_folders:
        missing = sorted(set(project_folders) - set(register))
        extra = sorted(set(register) - set(project_folders))
        if missing:
            out.append(_finding("WARN", "PROJECT_FOLDER_NOT_IN_ERP", "DERIVED",
                                f"{len(missing)} project-root folder(s) have no ERP Projects record: "
                                + ", ".join(missing[:10]) + ("…" if len(missing) > 10 else "") + ".", count=len(missing),
                                examples=[{"project": p, "folder": project_folders[p]} for p in missing[:10]]))
        if extra and fully_read == set(exp["sources"]):
            out.append(_finding("WARN", "ERP_PROJECT_NOT_IN_ROOTS", "DERIVED",
                                f"{len(extra)} ERP Projects record(s) match no project-root folder: "
                                + ", ".join(extra[:10]) + ("…" if len(extra) > 10 else "") + ".", count=len(extra),
                                examples=[{"project": p, "title": register[p]} for p in extra[:10]]))
    checked = sum(s.get("projectChecked", 0) for s in table.values())
    matched = sum(s.get("projectMatch", 0) for s in table.values())
    return out, {"lists": table, "projectChecked": checked, "projectMatch": matched,
                 "projectAccuracy": round(matched / checked, 4) if checked else None,
                 "projectFolders": len(project_folders), "erpProjects": len(register),
                 "librariesFullyRead": len(fully_read)}


def check_tracker(exp: dict[str, Any], now: dt.datetime, stale_days: float) -> tuple[list, dict]:
    out, trackers = [], []
    newest: dict[str, dict[str, Any]] = {}
    for src in exp["sources"].values():
        for f in src["items"]:
            ref = str(f.get("FileRef") or "")
            name = ref.rsplit("/", 1)[-1].lower()
            if str(f.get("FSObjType")) == "0" and name.startswith("po tracker") and name.endswith(".xlsx"):
                folder = ref.rsplit("/", 1)[0]
                if folder not in newest or (_parse_time(f.get("Modified")) or now) > \
                        (_parse_time(newest[folder].get("Modified")) or now):
                    newest[folder] = f
    runs = next((l for l in _visible(exp) if "import runs" in str(l["meta"].get("Title", "")).lower()), None)
    last_run = max(runs["items"], key=lambda r: r.get("Created") or "", default=None) if runs else None
    run_time = _parse_time(last_run.get("Created")) if last_run else None
    for folder, f in sorted(newest.items()):
        modified = _parse_time(f.get("Modified"))
        age = (now - modified).total_seconds() / 86400 if modified else None
        entry = {"folder": folder, "file": f.get("FileLeafRef") or f.get("FileRef", "").rsplit("/", 1)[-1],
                 "modified": f.get("Modified"), "editor": (f.get("Editor") or {}).get("Title"),
                 "ageDays": round(age, 1) if age is not None else None}
        trackers.append(entry)
        if age is not None and age > stale_days:
            out.append(_finding("INFO", "TRACKER_NOT_UPDATED", "OBSERVED",
                                f"{entry['file']} last modified {age:.0f} days ago by {entry['editor']}; procurement "
                                "data in the ERP can be no newer than this manual update.", **entry))
        if modified and run_time and modified > run_time:
            out.append(_finding("WARN", "TRACKER_NEWER_THAN_IMPORT", "DERIVED",
                                f"{entry['file']} changed {modified:%Y-%m-%d %H:%M} UTC after the latest Import Runs "
                                f"record ({run_time:%Y-%m-%d %H:%M} UTC); the change is not imported yet.", **entry))
    if newest and runs is not None and not runs["items"]:
        out.append(_finding("WARN", "NO_IMPORT_RUNS", "OBSERVED", "PO Trackers exist but ERP Import Runs is empty."))
    summary = {"trackers": trackers, "latestImportRun": {k: last_run.get(k) for k in last_run
                                                          if not k.startswith(("odata", "@"))} if last_run else None}
    return out, summary


def check_activity(exp: dict[str, Any], now: dt.datetime) -> list[dict[str, Any]]:
    rows = []
    for lst in exp["lists"].values():
        meta = lst["meta"]
        if meta.get("Hidden"):
            continue
        last = _parse_time(meta.get("LastItemUserModifiedDate") or meta.get("LastItemModifiedDate"))
        rows.append({"list": meta.get("Title"), "template": meta.get("BaseTemplate"),
                     "itemCount": meta.get("ItemCount"), "exportedRows": len(lst["items"]) if lst["itemPages"]
                     else None, "lastModified": meta.get("LastItemUserModifiedDate") or
                     meta.get("LastItemModifiedDate"),
                     "idleDays": round((now - last).total_seconds() / 86400, 1) if last else None})
    return sorted(rows, key=lambda r: str(r["list"]))


# ---------------------------------------------------------------- orchestration

def library_roots(readme: Path = Path(__file__).resolve().parents[2] / "README.md") -> dict[str, str]:
    """Approved source roots from the README table the intake preflight also uses."""
    if not readme.exists():
        return {}
    rows = re.findall(r"\| `(\d{6} Projects(?: Dubai)?)` \| `([A-Fa-f0-9-]{36})` \|", readme.read_text("utf-8"))
    return {guid.lower(): root for root, guid in rows}


# ---------------------------------------------------------------- Part SOURCE resume runs (v1.1.2+)

SOURCE_ERROR_RE = re.compile(r"^source-([0-9a-fA-F-]{36})-")


def export_part(exp: dict[str, Any]) -> str:
    """Exports before v1.1.2 have no part; they read ERP and source in one run (ALL)."""
    return str((exp["start"] or {}).get("part") or "ALL").upper()


def _errors(exp: dict[str, Any]) -> list[dict[str, Any]]:
    return [e for e in exp["errors"] or [] if isinstance(e, dict)]


def _source_lib(err: dict[str, Any]) -> str | None:
    m = SOURCE_ERROR_RE.match(str(err.get("resource") or ""))
    return m.group(1).lower() if m else None


def _attempted(exp: dict[str, Any]) -> set[str]:
    return set(exp["sources"]) | {lib for e in _errors(exp) if (lib := _source_lib(e))}


def base_index(exps: list[dict[str, Any]]) -> int:
    """The one ALL/ERP export; every other export must be a Part SOURCE resume of it."""
    parts = [export_part(e) for e in exps]
    bases = [i for i, p in enumerate(parts) if p in ("ALL", "ERP")]
    others = sorted({p for p in parts if p not in ("ALL", "ERP", "SOURCE")})
    if others:
        raise ValueError(f"Unknown Health Check part(s) {', '.join(others)}; expected ALL, ERP or SOURCE")
    if not bases:
        raise ValueError("Only Part SOURCE exports given; pass the ALL or ERP export they resume as well")
    if len(bases) > 1:
        raise ValueError("More than one ALL/ERP Health Check export given; pass one, plus its Part SOURCE resume runs")
    sites = {str(e["start"].get("site") or "").lower() for e in exps} - {""}
    if len(sites) > 1:
        raise ValueError("Health Check exports come from different sites: " + ", ".join(sorted(sites)))
    return bases[0]


def merge_exports(exps: list[dict[str, Any]]) -> dict[str, Any]:
    """One export view: ERP part from the base, each source library from the latest run that read it fully."""
    base = exps[base_index(exps)]
    if len(exps) == 1:
        return base
    ordered = sorted(exps, key=lambda e: str(e["start"].get("startedUtc") or ""))
    sources: dict[str, Any] = {}
    errors: list[dict[str, Any]] = []
    for lib in sorted(set().union(*(_attempted(e) for e in exps))):
        tried = [e for e in ordered if lib in _attempted(e)]
        full = [e for e in tried if lib in e["sources"] and not any(_source_lib(x) == lib for x in _errors(e))]
        chosen = (full or tried)[-1]
        if lib in chosen["sources"]:
            sources[lib] = chosen["sources"][lib]
        errors += [x for x in _errors(chosen) if _source_lib(x) == lib]
    tracker_files: dict[str, bytes] = {}
    trackers: dict[str, dict[str, Any]] = {}
    for e in ordered:
        tracker_files.update(e["trackerFiles"])
        for t in e["trackers"] or []:
            trackers[str(t.get("UniqueId") or t.get("FileRef")).lower()] = t
    seen = {json.dumps(x, sort_keys=True) for x in errors}
    for e in ordered:
        for x in _errors(e):
            resource = str(x.get("resource") or "").lower()
            key = json.dumps(x, sort_keys=True)
            if _source_lib(x) or key in seen:
                continue
            if resource.startswith("tracker-") and resource[len("tracker-"):] in tracker_files:
                continue
            if e is not base and not resource.startswith("tracker"):
                continue
            seen.add(key)
            errors.append(x)
    runs = [{"runId": e["start"].get("runId"), "part": export_part(e),
             "requestedLibraries": e["start"].get("requestedLibraries") or [],
             "startedUtc": e["start"].get("startedUtc"), "status": (e["complete"] or {}).get("status", "NOT_COMPLETE"),
             "requests": (e["complete"] or {}).get("connectorRequestsWithoutRetries"),
             "resumeLibraries": (e["complete"] or {}).get("resumeLibraries")} for e in ordered]
    complete = None
    if all(e["complete"] for e in exps):
        complete = {"schemaVersion": SCHEMA, "runId": base["start"].get("runId"),
                    "status": "COMPLETE" if not errors else "COMPLETE_WITH_ERRORS", "errorCount": len(errors),
                    "completedUtc": base["complete"].get("completedUtc"),
                    "connectorRequestsWithoutRetries": sum(
                        int(e["complete"].get("connectorRequestsWithoutRetries") or 0) for e in exps)}
    return dict(base, complete=complete, errors=errors, sources=sources, mergedRuns=runs,
                trackers=sorted(trackers.values(), key=lambda t: str(t.get("Modified") or ""), reverse=True),
                trackerFiles=tracker_files)


def check_parts(exp: dict[str, Any], roots: dict[str, str]) -> list[dict[str, Any]]:
    out = []
    runs = exp.get("mergedRuns")
    if runs:
        out.append(_finding("INFO", "EXPORT_MERGED", "DERIVED",
                            f"{len(runs)} Health Check runs analyzed as one: " + "; ".join(
                                f"{r['part']} {r['runId']}" + (f" ({', '.join(r['requestedLibraries'])})"
                                                                if r["requestedLibraries"] else "") for r in runs)
                            + ". Source rows of resumed libraries were read later than the ERP records, so files "
                              "added in between can show as not taken in.", runs=runs))
    if export_part(exp) == "ERP" and not exp["sources"]:
        out.append(_finding("INFO", "SOURCE_PART_NOT_READ", "OBSERVED",
                            "Part ERP export: no source library or PO Tracker was read, so chain coverage, accuracy "
                            "against the project roots and the tracker checks have no source data."))
    unread = {lib for e in _errors(exp) if (lib := _source_lib(e))}
    attempted = set(exp["sources"]) | unread
    unread |= {lib for lib in roots if lib not in attempted}
    if unread:
        tokens = sorted(roots[lib][:6] if lib in roots else lib for lib in unread)
        out.append(_finding("INFO", "RESUME_SOURCE_LIBRARIES", "DERIVED",
                            f"Source libraries not fully read: {', '.join(tokens)}. Run the Health Check with Part "
                            f"SOURCE and libraries '{','.join(tokens)}', then pass this export and the new one to "
                            "`python -m tools.diag health`.", libraries=tokens))
    return out


def analyze_export(source: str | Path | list[str | Path], pipeline: dict[str, Any] | None = None,
                   baseline: str | Path | None = None, library_roots: dict[str, str] | None = None,
                   stuck_hours: float = 24, stale_days: float = 7) -> dict[str, Any]:
    paths = list(source) if isinstance(source, (list, tuple)) else [source]
    exps = [load_export(p) for p in paths]
    source = paths[base_index(exps)]
    exp = merge_exports(exps)
    now = _parse_time((exp["complete"] or {}).get("completedUtc")) or _parse_time(exp["start"].get("startedUtc")) \
        or dt.datetime.now(dt.timezone.utc)
    findings = check_export(exp) + check_parts(exp, library_roots or {})
    with tempfile.TemporaryDirectory() as tmp:
        files = package_files(source)
        root = exp["root"] + "/" if exp["root"] else ""
        for name, data in files.items():
            if name.startswith(root) and name.endswith(".json"):
                target = Path(tmp) / name[len(root):]
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes(data)
        schema_findings, audit_result = check_schema(exp, Path(tmp), pipeline, Path(baseline) if baseline else None)
    findings += schema_findings
    probe_findings, probe_rows = check_probes(exp)
    status_findings, status_table = check_statuses(exp, now, stuck_hours)
    fill_findings, fill_table = check_fill(exp, pipeline)
    chain_findings, chain = check_chain(exp, library_roots or {})
    fidelity_findings, fidelity = check_fidelity(exp, library_roots or {})
    tracker_findings, tracker = check_tracker(exp, now, stale_days)
    lookup_findings, lookups = procurement.check_lookups(exp)
    vendor_findings, vendors = procurement.check_vendors(exp)
    import_findings, imports = procurement.check_imports(exp)
    content_findings, content = procurement.check_tracker_content(exp)
    findings += probe_findings + status_findings + fill_findings + chain_findings + fidelity_findings \
        + tracker_findings + lookup_findings + vendor_findings + import_findings + content_findings
    order = {"DEFECT": 0, "WARN": 1, "INFO": 2}
    findings.sort(key=lambda f: (order.get(f["severity"], 3), f["code"]))
    user = exp["site"].get("currentuser") or {}
    return {
        "schemaVersion": "ERP-HEALTH-REPORT-1", "runId": exp["start"].get("runId"),
        "flowVersion": exp["start"].get("version"), "startedUtc": exp["start"].get("startedUtc"),
        "export": {"status": (exp["complete"] or {}).get("status", "NOT_COMPLETE"),
                   "part": export_part(exp),
                   "parts": exp.get("mergedRuns") or [{"runId": exp["start"].get("runId"), "part": export_part(exp),
                                                        "requestedLibraries": exp["start"].get("requestedLibraries")
                                                        or []}],
                   "requests": (exp["complete"] or {}).get("connectorRequestsWithoutRetries"),
                   "errors": len(exp["errors"] or []), "lists": len(exp["lists"]),
                   "listsWithRecords": len(_visible(exp)), "sourceLibraries": len(exp["sources"]),
                   "sourceFiles": sum(len(s["items"]) for s in exp["sources"].values())},
        "runAs": {k: user.get(k) for k in ("Title", "Email", "IsSiteAdmin")},
        "timeZone": (exp["site"].get("timezone") or {}).get("Description"),
        "counts": dict(Counter(f["severity"] for f in findings)),
        "findings": findings, "lists": check_activity(exp, now), "probes": probe_rows,
        "statuses": status_table, "fillRates": fill_table, "chain": chain, "fidelity": fidelity,
        "tracker": tracker,
        "procurement": {"lookups": lookups, "vendors": vendors, "imports": imports, "trackerContent": content},
        "schemaAudit": {"status": audit_result["status"], "baselineRunId": audit_result["baselineRunId"]}
        if audit_result else None,
        "pipelineUsed": bool(pipeline),
    }


def render_markdown(r: dict[str, Any]) -> str:
    e = r["export"]
    lines = [f"# ERP Health Report — {r['runId']}", "",
             f"Export {e['status']} · {e['lists']} lists ({e['listsWithRecords']} with records) · "
             f"{e['sourceLibraries']} source libraries / {e['sourceFiles']} source rows · "
             f"{e['requests']} requests · {e['errors']} export errors",
             "Parts: " + "; ".join(f"{p['part']} {p['runId']}" + (f" (libraries {', '.join(p['requestedLibraries'])})"
                                                                  if p.get("requestedLibraries") else "")
                                   for p in e.get("parts") or []),
             f"Run as {r['runAs'].get('Title')} (site admin: {r['runAs'].get('IsSiteAdmin')}) · "
             f"time zone {r['timeZone']} · pipeline map {'used' if r['pipelineUsed'] else 'NOT used'} · "
             f"schema audit {(r['schemaAudit'] or {}).get('status', 'not run')}", "",
             "Severity counts: " + ", ".join(f"{k} {v}" for k, v in sorted(r["counts"].items())), "",
             "## Findings", ""]
    for f in r["findings"]:
        lines.append(f"- **{f['severity']} {f['code']}** [{f['tag']}] {f['fact']}")
        if f.get("detail"):
            lines.append(f"  - detail: `{str(f['detail'])[:400]}`")
        for t, n in f.get("topErrors") or []:
            lines.append(f"  - {n}× `{t}`")
        if p := f.get("profile"):
            burst = p.get("largestSameMinute") or {}
            lines += ["  - changed per day: " + ", ".join(f"{d} {n}" for d, n in (p.get("byDay") or {}).items()),
                      "  - top editors: " + ", ".join(f"{e} {n}" for e, n in p.get("topEditors") or []),
                      "  - top folders: " + ", ".join(f"{d} {n}" for d, n in p.get("topFolders") or []),
                      f"  - largest same minute: {burst.get('minute')} UTC, {burst.get('count')} file(s)"]
        for ex in (f.get("examples") or [])[:3]:
            lines.append(f"  - e.g. `{json.dumps(ex, default=str)[:400]}`")
    lines += ["", "## Chain coverage", "",
              f"First Intake Log record (site): {r['chain'].get('firstIntakeUtc')}. \"Not taken in\" counts "
              "unreferenced files modified after the library's own first Intake Log record and before the export "
              "started.", "",
              "| Library | Files | Referenced | Reached target list | Stalled | Intake start (basis) | Not taken in "
              "| Before intake start | Changed during export |",
              "|---|---|---|---|---|---|---|---|---|"]
    for lib, s in sorted((r["chain"].get("libraries") or {}).items()):
        start = f"{s['intakeStartUtc'][:16]} ({s.get('intakeStartBasis')})" if s.get("intakeStartUtc") else "-"
        lines.append(f"| {lib} | {s.get('files', 0)} | {s.get('referenced', 0)} | {s.get('reachedTargetList', 0)} | "
                     f"{s.get('stalledBeforeTargets', 0)} | {start} | {s.get('notIntakenSinceLibraryIntake', 0)} | "
                     f"{s.get('notIntakenBeforeLibraryIntake', 0)} | {s.get('modifiedAfterExportStart', 0)} |")
    lines += ["", "Source files referenced per ERP list: " + ", ".join(
        f"{k} {v}" for k, v in (r["chain"].get("filesReachingList") or {}).items()), ""]
    fd = r.get("fidelity") or {}
    acc = fd.get("projectAccuracy")
    lines += ["## Accuracy against the project roots", "",
              f"Project number correct on {fd.get('projectMatch', 0)} of {fd.get('projectChecked', 0)} checked rows"
              + (f" ({acc:.1%})" if acc is not None else "") + f" · {fd.get('projectFolders', 0)} project-root "
              f"folders · {fd.get('erpProjects', 0)} ERP Projects records", "",
              "| List | Linked rows | Project ✓ | Project ✗ | Project empty | Name ✗ | Stale | Orphan | Dup files |",
              "|---|---|---|---|---|---|---|---|---|"]
    for lst, s in sorted((fd.get("lists") or {}).items()):
        lines.append(f"| {lst} | {s.get('linked', 0)} | {s.get('projectMatch', 0)} | {s.get('projectMismatch', 0)} | "
                     f"{s.get('projectMissing', 0)} | {s.get('nameMismatch', 0)} | {s.get('stale', 0)} | "
                     f"{s.get('orphan', 0)} | {s.get('duplicateSourceFiles', 0)} |")
    lines += ["", "## Write probes", "", "| List | Create | Read | Update | Recycle |", "|---|---|---|---|---|"]
    for p in r["probes"]:
        lines.append(f"| {p['list']} | {p['create']} | {p['read']} | {p['update']} | {p['recycle']} |")
    lines += ["", "## Lists", "", "| List | Template | ItemCount | Exported | Last modified | Idle days |",
              "|---|---|---|---|---|---|"]
    for l in r["lists"]:
        lines.append(f"| {l['list']} | {l['template']} | {l['itemCount']} | {l['exportedRows']} | "
                     f"{l['lastModified']} | {l['idleDays']} |")
    lines += ["", "## Status values", ""]
    for lst, fields in sorted(r["statuses"].items()):
        for field, counts in fields.items():
            lines.append(f"- {lst} · {field}: " + ", ".join(f"{k} {v}" for k, v in counts.items()))
    lines += ["", "## PO Trackers", ""]
    for t in r["tracker"]["trackers"]:
        lines.append(f"- {t['folder']}/{t['file']}: modified {t['modified']} by {t['editor']} ({t['ageDays']} days)")
    lines.append(f"- Latest Import Runs record: `{json.dumps(r['tracker']['latestImportRun'], default=str)[:400]}`")
    pr = r.get("procurement") or {}
    if pr.get("imports"):
        lines += ["", "## PO Tracker imports", "", "| Project | Runs | Succeeded | No-change | Last file | Newest tracker |",
                  "|---|---|---|---|---|---|"]
        for project, i in pr["imports"].items():
            lines.append(f"| {project} | {i['runs']} | {i['succeeded']} | {i['noChangeRuns']} | {i['lastFile']} | "
                         f"{i['newestTracker']} ({i['newestTrackerModified']}) |")
    for ref, book in (pr.get("trackerContent") or {}).items():
        lines += ["", f"## Tracker content — {ref}", "",
                  f"Sheet read by importer: {book['importedSheet']} · {book['blocks']} PO blocks · "
                  f"{book['lineRows']} line rows · importer's current pick: {book['importerReads']} · "
                  "sheets: " + ", ".join(f"{s['name']} ({s['rows']} rows, {s['headerRows']} headers)"
                                        for s in book["sheets"]), "",
                  "| Column | Filled | Of lines | Samples |", "|---|---|---|---|"]
        for name, c in book["columns"].items():
            lines.append(f"| {name} | {c['filled']} | {c['lines']} | {'; '.join(c['samples'])} |")
    vend = pr.get("vendors") or {}
    if vend.get("bySupplier"):
        lines += ["", "## Suppliers (active PO lines)", "", "| Supplier | Lines | POs | Commitment |", "|---|---|---|---|"]
        for name, v in sorted(vend["bySupplier"].items(), key=lambda kv: -kv[1]["commitment"]):
            lines.append(f"| {name or '(blank)'} | {v['lines']} | {v['pos']} | {v['commitment']:,.2f} |")
    if pr.get("lookups"):
        lines += ["", "## Lookups", "", "| List.field | Target | Rows | Empty | Dangling |", "|---|---|---|---|---|"]
        for name, l in sorted(pr["lookups"].items()):
            lines.append(f"| {name} | {l['target']} | {l['rows']} | {l['empty']} | {l['dangling']} |")
    lines += ["", "## Field fill rates (fields flows write)", ""]
    for lst, fields in sorted(r["fillRates"].items()):
        lines.append(f"- {lst}: " + ", ".join(
            f"{k} {'absent' if v is None else f'{v:.0%}'}" for k, v in sorted(fields.items())))
    return "\n".join(lines) + "\n"


def write_report(result: dict[str, Any], out_dir: str | Path) -> Path:
    out = Path(out_dir)
    out.mkdir(parents=True, exist_ok=True)
    (out / "summary.json").write_text(json.dumps(result, indent=2, default=str), encoding="utf-8")
    (out / "health-report.md").write_text(render_markdown(result), encoding="utf-8")
    return out
