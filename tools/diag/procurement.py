"""Procurement data-quality checks on an ERP Health Check export.

  lookups   every lookup value must point at an existing record of its target list (any list)
  vendors   Supplier spellings that split one vendor's totals; values that are not vendors
  imports   PO Tracker import runs that re-read the same file; imported file vs newest tracker
  content   tracker workbooks copied by the flow, read with the importer's own header rules,
            to tell a blank source cell from a column the importer never reads

Field names come from tools/build_procurement_import_flow.py LIST_SCHEMA (the importer creates them);
lookup targets come from the exported field schema (LookupList), never from a guess.
"""

from __future__ import annotations

import io
import re
import urllib.parse
import zipfile
from collections import Counter, defaultdict
from typing import Any, Callable

SOURCE_PREFIX = "/sites/systemsintegrationprojects/"
PROJECT_RE = re.compile(r"^(\d{6}[A-Z]?)\b")
NOT_VENDOR = {"shipped", "received", "open", "closed", "cancelled", "canceled", "pending", "backordered",
              "delivered", "partially received", "gr", "n/a", "na", "tbd", "tba", "none", "unknown", "charge"}
DATE_HINT = re.compile(r"\b(due|eta|etd|deliver\w*|promis\w*|expect\w*|ship\w*|arriv\w*|need\w*|lead|"
                       r"required|req'?d|dispatch\w*|ex.?works|target)\b", re.IGNORECASE)
IMPORTED_DATES = {"due date", "received date", "po date"}


def _finding(severity: str, code: str, tag: str, fact: str, **extra: Any) -> dict[str, Any]:
    return {"severity": severity, "code": code, "tag": tag, "fact": fact, **extra}


def _list(exp: dict[str, Any], test: Callable[[str], bool]) -> dict[str, Any] | None:
    return next((l for l in exp["lists"].values()
                 if l["itemPages"] and test(str(l["meta"].get("Title", "")).lower())), None)


def _rows(lst: dict[str, Any] | None) -> list[dict[str, Any]]:
    return [r for r in (lst or {}).get("items", []) if not str(r.get("Title", "")).startswith("DIAG-PROBE")]


def _num(value: Any) -> float:
    if isinstance(value, str):
        value = re.sub(r"[$,\s]", "", value)
    try:
        return float(value)
    except (TypeError, ValueError):
        return 0.0


def _base(name: Any) -> str:
    return urllib.parse.unquote(str(name or "")).replace("\\", "/").rsplit("/", 1)[-1].strip().lower()


# ---------------------------------------------------------------- lookups

def check_lookups(exp: dict[str, Any]) -> tuple[list, dict]:
    out, table = [], {}
    ids = {lid: {str(r.get("Id")) for r in lst["items"]} for lid, lst in exp["lists"].items() if lst["itemPages"]}
    titles = {lid: lst["meta"].get("Title") for lid, lst in exp["lists"].items()}
    for lid, lst in exp["lists"].items():
        if not lst["itemPages"]:
            continue
        for field in lst["fields"]:
            if not str(field.get("TypeAsString", "")).startswith("Lookup"):
                continue
            target = str(field.get("LookupList") or "").strip("{}").lower()
            if target not in ids:
                continue
            key = str(field.get("InternalName")) + "Id"
            dangling: list[dict[str, Any]] = []
            empty = 0
            for row in _rows(lst):
                value = row.get(key)
                values = value if isinstance(value, list) else [value]
                values = [v for v in values if v not in (None, "", 0)]
                if not values:
                    empty += 1
                for v in values:
                    if str(v) not in ids[target]:
                        dangling.append({"id": row.get("Id"), "title": row.get("Title"), key: v})
            name = f"{lst['meta'].get('Title')}.{field.get('InternalName')}"
            table[name] = {"target": titles[target], "rows": len(_rows(lst)), "empty": empty,
                           "dangling": len(dangling)}
            if dangling:
                out.append(_finding("DEFECT", "LOOKUP_TARGET_MISSING", "DERIVED",
                                    f"{len(dangling)} {lst['meta'].get('Title')} record(s) point {field.get('Title')} "
                                    f"at {titles[target]} records that no longer exist (IDs "
                                    + ", ".join(sorted({str(d[key]) for d in dangling})[:10])
                                    + "); reports that group by this lookup drop them silently.",
                                    list=lst["meta"].get("Title"), field=field.get("InternalName"),
                                    count=len(dangling), examples=dangling[:10]))
    return out, table


# ---------------------------------------------------------------- vendors

def _compact(name: str) -> str:
    return re.sub(r"[^a-z0-9]", "", name.lower())


def _tokens(name: str) -> list[str]:
    return [t for t in re.split(r"[^a-z0-9]+", name.lower().replace("'", "")) if t]


def _same_vendor(a: str, b: str) -> str | None:
    ca, cb = _compact(a), _compact(b)
    if not ca or not cb:
        return None
    if ca == cb:
        return "same letters"
    short, long_ = sorted((ca, cb), key=len)
    if len(short) >= 3 and long_.startswith(short):
        return "prefix"
    ta, tb = _tokens(a), _tokens(b)
    if len(ta) == len(tb) > 1 and all(x.startswith(y) or y.startswith(x) for x, y in zip(ta, tb)) \
            and min(len(t) for t in ta + tb) >= 3:
        return "abbreviation"
    return None


def check_vendors(exp: dict[str, Any]) -> tuple[list, dict]:
    lines = _list(exp, lambda t: t.endswith("po lines"))
    if lines is None:
        return [], {}
    rows = [r for r in _rows(lines) if r.get("IsActive") is not False]
    stats: dict[str, dict[str, Any]] = defaultdict(lambda: {"lines": 0, "total": 0.0, "pos": set(), "projects": set()})
    for r in rows:
        name = str(r.get("Supplier") or "").strip()
        s = stats[name]
        s["lines"] += 1
        s["total"] += _num(r.get("LineTotal"))
        s["pos"].add(str(r.get("PoNumber") or ""))
        s["projects"].add(str(r.get("ProjectNumber") or ""))
    statuses = {str(r.get(k) or "").strip().lower() for r in rows for k in ("PoStatus", "LineStatus")} - {""}
    out = []
    names = sorted(n for n in stats if n)
    parent = {n: n for n in names}

    def root(n: str) -> str:
        while parent[n] != n:
            n = parent[n]
        return n

    reasons: dict[frozenset, str] = {}
    for i, a in enumerate(names):
        for b in names[i + 1:]:
            why = _same_vendor(a, b)
            if why:
                ra, rb = root(a), root(b)
                if ra != rb:
                    parent[rb] = ra
                reasons[frozenset((a, b))] = why
    groups: dict[str, list[str]] = defaultdict(list)
    for n in names:
        groups[root(n)].append(n)
    variant_groups = []
    for members in groups.values():
        if len(members) < 2:
            continue
        members.sort(key=lambda n: -stats[n]["total"])
        detail = [{"supplier": n, "lines": stats[n]["lines"], "pos": len(stats[n]["pos"]),
                   "commitment": round(stats[n]["total"], 2)} for n in members]
        why = sorted({w for k, w in reasons.items() if k <= set(members)})
        variant_groups.append(detail)
        out.append(_finding("WARN", "VENDOR_NAME_VARIANT", "DERIVED",
                            "Supplier spellings likely name one vendor and split its totals: "
                            + "; ".join(f"'{d['supplier']}' {d['lines']} lines {d['commitment']:,.2f}" for d in detail)
                            + f" ({', '.join(why)}). Confirm, then normalize at import.",
                            suppliers=members, examples=detail))
    for n in names:
        lower = n.lower().strip()
        reason = ("status value" if lower in statuses else "known non-vendor word" if lower in NOT_VENDOR
                  else "wrapped in parentheses" if re.fullmatch(r"\(.*\)", n)
                  else "numeric" if re.fullmatch(r"[\d.\-/ ]+", n) else None)
        if reason:
            pos = sorted(stats[n]["pos"])
            out.append(_finding("WARN", "SUPPLIER_NOT_A_VENDOR", "DERIVED",
                                f"Supplier '{n}' ({reason}) on {stats[n]['lines']} line(s), "
                                f"{stats[n]['total']:,.2f} committed, PO {', '.join(pos[:5])}: the tracker's supplier "
                                "cell holds something else, so this commitment has no real vendor.",
                                supplier=n, reason=reason, pos=pos[:10]))
    blank = stats.get("")
    if blank and blank["lines"]:
        out.append(_finding("WARN", "SUPPLIER_BLANK", "OBSERVED",
                            f"{blank['lines']} active PO line(s) have no Supplier ({blank['total']:,.2f}).",
                            count=blank["lines"]))
    summary = {"activeLines": len(rows), "suppliers": len(names), "variantGroups": variant_groups,
               "bySupplier": {n: {"lines": s["lines"], "pos": len(s["pos"]), "commitment": round(s["total"], 2)}
                              for n, s in sorted(stats.items())}}
    return out, summary


# ---------------------------------------------------------------- import runs vs trackers

def _trackers_by_project(exp: dict[str, Any]) -> dict[str, list[dict[str, Any]]]:
    found: dict[str, list[dict[str, Any]]] = defaultdict(list)
    seen = set()
    rows = list(exp.get("trackers") or [])
    for src in exp["sources"].values():
        rows += src["items"]
    for f in rows:
        ref = urllib.parse.unquote(str(f.get("FileRef") or ""))
        name = ref.rsplit("/", 1)[-1].lower()
        if str(f.get("FSObjType")) != "0" or not name.startswith("po tracker") or not name.endswith(".xlsx"):
            continue
        uid = str(f.get("UniqueId") or ref).lower()
        if uid in seen:
            continue
        seen.add(uid)
        parts = ref.lower().split(SOURCE_PREFIX, 1)[-1].split("/")
        m = PROJECT_RE.match(parts[1].upper()) if len(parts) > 2 else None
        if m:
            found[m.group(1)].append(f)
    for files in found.values():
        files.sort(key=lambda f: str(f.get("Modified") or ""), reverse=True)
    return found


def check_imports(exp: dict[str, Any]) -> tuple[list, dict]:
    runs_lists = [l for l in exp["lists"].values()
                  if l["itemPages"] and str(l["meta"].get("Title", "")).lower().endswith("import runs")]
    trackers = _trackers_by_project(exp)
    by_project: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in (row for lst in runs_lists for row in _rows(lst)):
        if r.get("ProjectNumber"):
            by_project[str(r["ProjectNumber"])].append(r)
    out, summary = [], {}
    for project, runs in sorted(by_project.items()):
        runs.sort(key=lambda r: str(r.get("Created") or ""))
        ok = [r for r in runs if str(r.get("RunStatus") or "").upper().startswith("SUCCEEDED")]
        files = Counter(_base(r.get("SourceFile")) for r in ok)
        idle = [r for r in ok if not any(_num(r.get(k)) for k in ("LinesCreated", "LinesUpdated", "LinesDeactivated"))]
        last = ok[-1] if ok else None
        newest = (trackers.get(project) or [None])[0]
        entry = {"runs": len(runs), "succeeded": len(ok), "noChangeRuns": len(idle), "files": dict(files),
                 "lastRunUtc": last.get("Created") if last else None,
                 "lastFile": last.get("SourceFile") if last else None,
                 "newestTracker": newest.get("FileRef") if newest else None,
                 "newestTrackerModified": newest.get("Modified") if newest else None,
                 "trackersInFolder": len(trackers.get(project) or [])}
        summary[project] = entry
        if last and len(files) == 1 and len(idle) >= 2:
            out.append(_finding("INFO", "IMPORT_REREADS_SAME_FILE", "DERIVED",
                                f"{project}: {len(idle)} of {len(ok)} successful imports re-read "
                                f"'{last.get('SourceFile')}' and changed nothing; 'Current' import status means the "
                                "importer ran, not that procurement data is newer.", project=project, **entry))
        if last and newest and _base(newest.get("FileLeafRef") or newest.get("FileRef")) != _base(last.get("SourceFile")):
            out.append(_finding("WARN", "IMPORTED_FILE_NOT_NEWEST_TRACKER", "DERIVED",
                                f"{project}: latest import read '{last.get('SourceFile')}' but the newest tracker in the "
                                f"project folder is '{newest.get('FileRef')}' (modified {newest.get('Modified')}).",
                                project=project, **entry))
    return out, summary


# ---------------------------------------------------------------- tracker content

def _header(value: Any) -> str:
    return re.sub(r"\s+", " ", str(value if value is not None else "").replace("\u00a0", " ").strip()).lower()


def _is_header(row: list[Any]) -> bool:
    names = {_header(v) for v in row}
    return "status" in names and "po number" in names


def _filled(value: Any) -> bool:
    return value is not None and str(value).replace("\u00a0", " ").strip() != ""


def read_workbook(data: bytes) -> dict[str, Any]:
    """Applies the importer's rules: first sheet with a header row; a line has part, description or qty."""
    import openpyxl
    wb = openpyxl.load_workbook(io.BytesIO(data), data_only=True, read_only=True)
    try:
        sheets = []
        for ws in wb.worksheets:
            rows = [list(r) for r in ws.iter_rows(values_only=True)]
            sheets.append({"name": ws.title, "rows": rows, "headers": sum(1 for r in rows if _is_header(r))})
    finally:
        wb.close()
    imported = next((s for s in sheets if s["headers"]), None)
    result = {"sheets": [{"name": s["name"], "rows": len(s["rows"]), "headerRows": s["headers"]} for s in sheets],
              "importedSheet": imported["name"] if imported else None, "blocks": 0, "lineRows": 0,
              "columns": {}, "blocksWithoutDueDate": 0, "otherTrackerSheets": []}
    for s in sheets:
        if s is not imported and s["headers"]:
            result["otherTrackerSheets"].append(s["name"])
    if not imported:
        return result
    cols: dict[int, str] | None = None
    fill: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    samples: dict[str, list[str]] = defaultdict(list)
    for row in imported["rows"]:
        if _is_header(row):
            cols = {c: _header(v) for c, v in enumerate(row) if _header(v)}
            result["blocks"] += 1
            if "due date" not in cols.values():
                result["blocksWithoutDueDate"] += 1
            continue
        if cols is None:
            continue
        by_name = {name: c for c, name in reversed(list(cols.items()))}

        def cell(*names: str) -> Any:
            c = next((by_name[n] for n in names if n in by_name), None)
            return row[c] if c is not None and c < len(row) else None
        if not any(_filled(cell(*n)) for n in (("part number", "item"), ("item description", "description"), ("qty",))):
            continue
        result["lineRows"] += 1
        for c, name in cols.items():
            fill[name][1] += 1
            value = row[c] if c < len(row) else None
            if _filled(value):
                fill[name][0] += 1
                if len(samples[name]) < 3:
                    samples[name].append(str(value)[:40])
    result["columns"] = {n: {"filled": f, "lines": t, "samples": samples[n]} for n, (f, t) in fill.items()}
    return result


def check_tracker_content(exp: dict[str, Any]) -> tuple[list, dict]:
    files = exp.get("trackerFiles") or {}
    if not files:
        return [], {}
    meta = {str(f.get("UniqueId") or "").lower(): f for f in exp.get("trackers") or []}
    for src in exp["sources"].values():
        for f in src["items"]:
            meta.setdefault(str(f.get("UniqueId") or "").lower(), f)
    newest = {project: str(fs[0].get("UniqueId") or "").lower() for project, fs in _trackers_by_project(exp).items()}
    lines_list = _list(exp, lambda t: t.endswith("po lines"))
    erp_due: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for r in _rows(lines_list):
        if r.get("IsActive") is False:
            continue
        e = erp_due[str(r.get("ProjectNumber") or "")]
        e[1] += 1
        e[0] += 1 if _filled(r.get("DueDateText")) else 0
    out, summary = [], {}
    for uid, data in sorted(files.items()):
        f = meta.get(uid, {})
        ref = str(f.get("FileRef") or uid)
        parts = urllib.parse.unquote(ref).lower().split(SOURCE_PREFIX, 1)[-1].split("/")
        m = PROJECT_RE.match(parts[1].upper()) if len(parts) > 2 else None
        project = m.group(1) if m else None
        try:
            book = read_workbook(data)
        except (zipfile.BadZipFile, KeyError, ValueError, OSError) as exc:
            out.append(_finding("WARN", "TRACKER_CONTENT_UNREADABLE", "OBSERVED",
                                f"{ref}: copied content is not a readable workbook ({type(exc).__name__}); first bytes "
                                f"{data[:12]!r}.", file=ref))
            continue
        book.update({"file": ref, "project": project, "modified": f.get("Modified"),
                     "importerReads": newest.get(project) == uid})
        summary[ref] = book
        if book["otherTrackerSheets"]:
            out.append(_finding("WARN", "TRACKER_SHEET_NOT_IMPORTED", "DERIVED",
                                f"{ref}: sheet(s) {', '.join(book['otherTrackerSheets'])} also have PO headers, but the "
                                f"importer stops at the first ('{book['importedSheet']}').", file=ref))
        if not book["importedSheet"]:
            out.append(_finding("WARN", "TRACKER_HEADER_NOT_FOUND", "OBSERVED",
                                f"{ref}: no sheet has both 'Status' and 'PO Number' headers.", file=ref))
            continue
        lines = book["lineRows"]
        due = book["columns"].get("due date", {}).get("filled", 0)
        alternatives = {n: c for n, c in book["columns"].items()
                        if n not in IMPORTED_DATES and DATE_HINT.search(n) and c["filled"]}
        if book["blocksWithoutDueDate"]:
            out.append(_finding("WARN", "TRACKER_DUE_COLUMN_MISSING", "OBSERVED",
                                f"{ref}: {book['blocksWithoutDueDate']} of {book['blocks']} PO blocks have no exact "
                                "'Due Date' header, so the importer reads no due date for their lines.", file=ref))
        best = max(alternatives.items(), key=lambda kv: kv[1]["filled"], default=None)
        if best and best[1]["filled"] >= max(5, 2 * due):
            out.append(_finding("WARN", "TRACKER_DATE_COLUMN_NOT_IMPORTED", "DERIVED",
                                f"{ref}: column '{best[0]}' is filled on {best[1]['filled']} of {lines} line rows "
                                f"(e.g. {best[1]['samples']}) but the importer reads only 'Due Date' "
                                f"({due} filled).", file=ref, column=best[0], filled=best[1]["filled"],
                                dueFilled=due, lineRows=lines))
        elif lines and due / lines < 0.2:
            out.append(_finding("INFO", "TRACKER_DUE_DATES_BLANK_IN_SOURCE", "OBSERVED",
                                f"{ref}: 'Due Date' is filled on {due} of {lines} line rows and no other date-like "
                                "column is filled; missing due dates are a tracker data-entry gap, not an import "
                                "defect.", file=ref, dueFilled=due, lineRows=lines))
        if book["importerReads"] and project in erp_due:
            got, total = erp_due[project]
            if due > got + max(2, 0.05 * due):
                out.append(_finding("DEFECT", "DUE_DATE_DROPPED_BY_IMPORT", "DERIVED",
                                    f"{project}: the tracker the importer reads has {due} filled 'Due Date' cells but "
                                    f"only {got} of {total} active ERP PO Lines keep a due date as written.",
                                    file=ref, project=project, dueFilled=due, erpFilled=got))
            if abs(lines - total) > max(2, 0.02 * lines):
                out.append(_finding("WARN", "TRACKER_LINES_DIFFER_FROM_ERP", "DERIVED",
                                    f"{project}: tracker has {lines} line rows; ERP has {total} active PO Lines.",
                                    file=ref, project=project, lineRows=lines, erpLines=total))
    return out, summary
