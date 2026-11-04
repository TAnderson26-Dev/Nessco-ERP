"""SharePoint schema baseline and audit from ERP Site Inventory exports (design Phases 5 and 13).

Privacy: only list/field *schema* is read. ``*-items-*.json`` files are never opened,
and ``ItemCount``/modified dates are not copied into the baseline.
"""

from __future__ import annotations

import json
import re
import zipfile
from pathlib import Path
from typing import Any

from . import DIAGNOSTIC_SCHEMA_VERSION
from .flowpkg import GUID, is_expression

LIST_KEYS = ["Id", "Title", "BaseTemplate", "Hidden", "EntityTypeName", "EnableVersioning",
             "EnableModeration", "ForceCheckout", "HasUniqueRoleAssignments"]
FIELD_KEYS = ["InternalName", "Title", "TypeAsString", "Required", "EnforceUniqueValues", "Indexed",
              "ReadOnlyField", "Hidden", "FromBaseType", "Id"]
_CHOICE_RE = re.compile(r"<CHOICE>(.*?)</CHOICE>")
_LOOKUP_RE = re.compile(r'\bList="\{?(' + GUID + r')\}?"', re.IGNORECASE)
_FIELDS_FILE_RE = re.compile(r"(" + GUID + r")-fields-\d+\.json$", re.IGNORECASE)
_TRACKED_FIELD_CHANGES = ("TypeAsString", "Required", "EnforceUniqueValues", "Indexed", "ReadOnlyField",
                          "Title", "choices", "lookupList")


class InventoryError(ValueError):
    pass


def _members(source: Path) -> dict[str, Path | tuple[zipfile.ZipFile, str]]:
    """Map base file name -> handle, without reading anything yet."""
    if source.is_dir():
        return {p.name: p for p in source.rglob("*.json")}
    zf = zipfile.ZipFile(source)
    return {n.split("/")[-1]: (zf, n) for n in zf.namelist() if n.endswith(".json")}


def _read(handle) -> Any:
    raw = handle.read_bytes() if isinstance(handle, Path) else handle[0].read(handle[1])
    return json.loads(raw.decode("utf-8-sig"))


def read_inventory(source: str | Path) -> dict[str, Any]:
    source = Path(source)
    members = _members(source)
    if "START.json" not in members:
        raise InventoryError(f"{source}: START.json not found; not an ERP Site Inventory export")
    start = _read(members["START.json"])
    complete = _read(members["COMPLETE.json"]) if "COMPLETE.json" in members else None
    if "lists-1.json" not in members:
        raise InventoryError(f"{source}: lists-1.json missing")
    lists = {}
    for lst in _read(members["lists-1.json"]).get("value", []):
        lists[lst["Id"].lower()] = {k: lst.get(k) for k in LIST_KEYS}
        lists[lst["Id"].lower()]["fields"] = {}
    for name, handle in members.items():
        m = _FIELDS_FILE_RE.search(name)
        if not m:
            continue
        list_id = m.group(1).lower()
        target = lists.setdefault(list_id, {"Id": list_id, "Title": None, "fields": {}})
        for field in _read(handle).get("value", []):
            # Store only non-default attributes so the committed baseline stays reviewable.
            entry = {k: field.get(k) for k in FIELD_KEYS
                     if k not in ("InternalName", "Id") and field.get(k) not in (False, None, "")}
            if entry.get("Title") == field["InternalName"]:
                entry.pop("Title")
            schema_xml = field.get("SchemaXml") or ""
            choices = _CHOICE_RE.findall(schema_xml)
            if choices:
                entry["choices"] = choices
            lookup = _LOOKUP_RE.search(schema_xml)
            if lookup and field.get("TypeAsString", "").startswith("Lookup"):
                entry["lookupList"] = lookup.group(1).lower()
            target["fields"][field["InternalName"]] = entry
    return {
        "diagnosticSchemaVersion": DIAGNOSTIC_SCHEMA_VERSION,
        "inventoryRunId": start.get("runId"),
        "inventorySchemaVersion": start.get("schemaVersion"),
        "site": start.get("site"),
        "startedUtc": start.get("startedUtc"),
        "complete": bool(complete and complete.get("status") == "COMPLETE"),
        # v1.1.0 RECORDS mode completes without reading fields; v1.0.0 always read them.
        "schemaExported": bool(complete) and complete.get("schemaExported", True) is not False,
        "completeSummary": {k: complete.get(k) for k in ("status", "catalogListCount", "mode")
                            if k in complete} if complete else None,
        "lists": dict(sorted(lists.items(), key=lambda kv: (kv[1].get("Title") or "", kv[0]))),
    }


def build_baseline(source: str | Path) -> dict[str, Any]:
    inv = read_inventory(source)
    if not inv["complete"]:
        raise InventoryError("INCOMPLETE_PACKAGE: inventory has no COMPLETE.json; refuse to baseline a partial read")
    if not inv["schemaExported"]:
        raise InventoryError("NO_SCHEMA: inventory was run in RECORDS mode and holds no field definitions; "
                             "run ERP Site Inventory in SCHEMA or PAGES mode for a baseline")
    inv.pop("schemaExported")
    inv["note"] = ("Schema only. No list items, item counts or user data. Regenerate with "
                   "`python -m tools.diag schema-baseline <inventory.zip>` after an approved schema change.")
    return inv


def dump_baseline(baseline: dict[str, Any]) -> str:
    """One field per line: small, stable diffs when the schema changes."""
    head = {k: v for k, v in baseline.items() if k != "lists"}
    lines = ["{"]
    for k, v in head.items():
        lines.append(f"  {json.dumps(k)}: {json.dumps(v)},")
    lines.append('  "lists": {')
    list_items = list(baseline["lists"].items())
    for i, (list_id, lst) in enumerate(list_items):
        meta = {k: v for k, v in lst.items() if k != "fields"}
        lines.append(f"    {json.dumps(list_id)}: {{")
        lines.append(f"      \"meta\": {json.dumps(meta, sort_keys=True)},")
        lines.append('      "fields": {')
        fields = sorted(lst["fields"].items())
        for j, (name, f) in enumerate(fields):
            lines.append(f"        {json.dumps(name)}: {json.dumps(f, sort_keys=True)}{',' if j < len(fields) - 1 else ''}")
        lines.append("      }")
        lines.append(f"    }}{',' if i < len(list_items) - 1 else ''}")
    lines.append("  }")
    lines.append("}")
    return "\n".join(lines) + "\n"


def load_baseline(path: str | Path) -> dict[str, Any]:
    raw = json.loads(Path(path).read_text())
    raw["lists"] = {k: {**v.get("meta", {}), "fields": v["fields"]} if "meta" in v else v
                    for k, v in raw["lists"].items()}
    return raw


def _field_label(list_entry: dict[str, Any], list_id: str) -> str:
    return f"{list_entry.get('Title') or list_id}"


def compare_schema(baseline: dict[str, Any], current: dict[str, Any]) -> list[dict[str, Any]]:
    findings = []
    b_lists, c_lists = baseline["lists"], current["lists"]
    for list_id in sorted(set(b_lists) - set(c_lists)):
        findings.append({"code": "SHAREPOINT_LIST_MISSING", "severity": "FAIL", "list": b_lists[list_id]["Title"],
                         "listId": list_id})
    for list_id in sorted(set(c_lists) - set(b_lists)):
        findings.append({"code": "SHAREPOINT_LIST_ADDED", "severity": "INFO", "list": c_lists[list_id]["Title"],
                         "listId": list_id})
    for list_id in sorted(set(b_lists) & set(c_lists)):
        b, c = b_lists[list_id], c_lists[list_id]
        label = _field_label(c, list_id)
        if b.get("Title") != c.get("Title"):
            findings.append({"code": "SHAREPOINT_LIST_RENAMED", "severity": "WARN", "listId": list_id,
                             "baseline": b.get("Title"), "current": c.get("Title")})
        for name in sorted(set(b["fields"]) - set(c["fields"])):
            findings.append({"code": "SHAREPOINT_FIELD_MISSING", "severity": "FAIL", "list": label, "field": name})
        for name in sorted(set(c["fields"]) - set(b["fields"])):
            findings.append({"code": "SHAREPOINT_FIELD_ADDED", "severity": "INFO", "list": label, "field": name})
        for name in sorted(set(b["fields"]) & set(c["fields"])):
            bf, cf = b["fields"][name], c["fields"][name]
            for key in _TRACKED_FIELD_CHANGES:
                if bf.get(key) != cf.get(key):
                    severity = "FAIL" if key in ("TypeAsString", "Required", "EnforceUniqueValues") else "WARN"
                    findings.append({"code": "SHAREPOINT_FIELD_CHANGED", "severity": severity, "list": label,
                                     "field": name, "attribute": key,
                                     "baseline": bf.get(key), "current": cf.get(key)})
    return findings


def _written_internal_name(key: str) -> str:
    # item/Project/Id, item/Status/Value and item/Owner/Claims write the Project/Status/Owner fields.
    return key.split("/")[0]


def check_manifest(manifest: dict[str, Any], schema: dict[str, Any]) -> list[dict[str, Any]]:
    """Verify every ERP-site list and written field the package references exists in the schema."""
    lists = schema["lists"]
    by_title = {(v.get("Title") or "").lower(): k for k, v in lists.items()}
    findings = []
    for flow in manifest.get("flows", []):
        for access in flow.get("dataAccess", []):
            if not access.get("targetsErpSite"):
                continue
            refs = [access["table"]] if access.get("table") else []
            refs += access.get("listGuids", []) + access.get("listTitles", [])
            for ref in refs:
                if is_expression(ref):
                    continue
                list_id = ref.lower() if re.fullmatch(GUID, ref) else by_title.get(ref.lower())
                base = {"package": manifest["package"]["file"], "flow": flow["displayName"],
                        "action": access["path"], "listRef": ref}
                if not list_id or list_id not in lists:
                    findings.append({**base, "code": "SHAREPOINT_LIST_NOT_IN_INVENTORY", "severity": "WARN",
                                     "evidence": "INFERRED",
                                     "detail": "Referenced list not in this inventory. Inventories exclude hidden "
                                               "lists, and lists created after the inventory date are absent. "
                                               "Confirm with a newer inventory before treating as missing."})
                    continue
                fields = lists[list_id]["fields"]
                for key in access.get("writtenFields", []):
                    name = _written_internal_name(key)
                    if is_expression(name):
                        continue
                    if name not in fields and name.endswith("Id") and \
                            str(fields.get(name[:-2], {}).get("TypeAsString", "")).startswith("Lookup"):
                        continue  # connector writes lookup <Field> as <Field>Id
                    if name not in fields:
                        findings.append({**base, "code": "SHAREPOINT_SCHEMA_MISMATCH", "severity": "FAIL",
                                         "evidence": "OBSERVED", "list": lists[list_id]["Title"], "field": name,
                                         "detail": "Written field InternalName not found"})
                    elif fields[name].get("ReadOnlyField"):
                        findings.append({**base, "code": "SHAREPOINT_FIELD_READ_ONLY", "severity": "WARN",
                                         "evidence": "OBSERVED", "list": lists[list_id]["Title"], "field": name,
                                         "detail": "Package writes a field the inventory marks ReadOnlyField; "
                                                   "a direct item write can fail or be ignored"})
    return findings


def audit(current_source: str | Path, baseline_path: str | Path,
          manifests: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    current = read_inventory(current_source)
    baseline = load_baseline(baseline_path)
    findings = []
    if not current["complete"]:
        findings.append({"code": "INCOMPLETE_PACKAGE", "severity": "FAIL",
                         "detail": "Inventory has no COMPLETE.json; results below may be partial"})
    elif not current["schemaExported"]:
        findings.append({"code": "NO_SCHEMA", "severity": "FAIL",
                         "detail": "Inventory ran in RECORDS mode and holds no field definitions; "
                                   "missing-field results below are not meaningful"})
    findings += compare_schema(baseline, current)
    for manifest in manifests or []:
        findings += check_manifest(manifest, current)
    worst = "PASS"
    if any(f["severity"] == "FAIL" for f in findings):
        worst = "FAIL"
    elif any(f["severity"] == "WARN" for f in findings):
        worst = "WARN"
    return {"inventoryRunId": current["inventoryRunId"], "baselineRunId": baseline.get("inventoryRunId"),
            "status": worst, "findings": findings}
