"""Build ERP Site Facelift Restore v1.1.3-r2 from the archived v1.1.3 Restore.

r2 = r1 (null-field schema fix) plus shared preflight, recovery and diagnostics
for the known partial v1.1.2 tenant apply:

* Page preflight is self-diagnosing: every page is checked with named checks,
  every failing page/view is collected, and the run stops once, listing them all
  in the Restore_Preflight_Problems output, before any write.
* Canvas comparisons also normalize %20, which SharePoint applies to URLs it
  stores inside web-part data. A page is also accepted when its list-item
  version is at most two past the backup (v1.1.2 write + publish), so other
  SharePoint re-serialization cannot block the restore of an untouched page.
* Description and CustomFormatter compare null and empty as equal; view writes
  never send null.
* The site logo is only written when it differs from the backup and is verified
  case-insensitively; read-only web properties are never sent.
* A new restore lock is owned by the backup run, so a restore that fails part
  way can be rerun with the same backup instead of being blocked by its own lock.
* Optional Description repair failures become journaled warnings. Critical
  content/published/checkout state is reverified afterwards; unsafe publishing
  policies are rejected before writes.
* Every deliberate stop has a preceding Details output; failure diagnostics
  still run when the recovery homepage read fails.
"""

import hashlib
import io
import json
from contextlib import contextmanager
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

import build_erp_facelift_flow as flow
import build_erp_facelift_restore_v113r1 as r1
import facelift_restore_hardening as hardening

ROOT = Path(__file__).resolve().parent.parent
SOURCE = r1.SOURCE
TARGET = ROOT / "packages/releases/ERP_Site_Facelift_Restore_v1.1.3-r2.zip"
REVISION = "1.1.3-r2"
# r2 ran successfully on the tenant on October 23; its bytes are frozen.
LIVE_SHA256 = "69e645a62b31c80ca9ac3747367f8a0a4940447760a6f7f1d9c58a5e5ed1aee9"
GROUP_IMAGE = "/_api/groupservice/getgroupimage"


def _same_url_r2(actual, expected):
    return f"or(equals({actual},{expected}),equals({actual},concat('{flow.SITE_ORIGIN}',{expected})))"


def _logo_matches_r2(live, saved):
    def lower(value):
        return f"toLower(coalesce({value},''))"
    both_group = (f"and(contains({lower(saved)},'{GROUP_IMAGE}'),"
                  f"contains({lower(live)},'{GROUP_IMAGE}'))")
    return f"or(equals({lower(live)},{lower(saved)}),{both_group})"


@contextmanager
def _frozen_helpers():
    """Shared helpers keep evolving for v1.1.7; r2 must keep its live-run expressions."""
    saved = flow.same_url, hardening.logo_matches
    flow.same_url, hardening.logo_matches = _same_url_r2, _logo_matches_r2
    try:
        yield
    finally:
        flow.same_url, hardening.logo_matches = saved


def patch_definition(document):
    with _frozen_helpers():
        document = r1.patch_definition(document)
        hardening.harden(document["properties"]["definition"]["actions"])
    return document


def build():
    buffer = io.BytesIO()
    with ZipFile(SOURCE) as source, ZipFile(buffer, "w", ZIP_DEFLATED) as target:
        for info in source.infolist():
            raw = source.read(info.filename)
            document = json.loads(raw)
            if json.dumps(document, indent=2).encode() != raw:
                raise ValueError(f"Archived {info.filename} does not round-trip; refusing to rewrite it")
            if info.filename.endswith("/definition.json"):
                document = patch_definition(document)
            elif info.filename == "manifest.json":
                details = document["details"]
                details["description"] = details["description"].replace("1.1.3", REVISION, 1)
            target.writestr(info, json.dumps(document, indent=2))
    data = buffer.getvalue()
    if hashlib.sha256(data).hexdigest() != LIVE_SHA256:
        raise ValueError("r2 rebuild differs from the live-run package; refusing to overwrite it")
    if not TARGET.exists() or TARGET.read_bytes() != data:
        TARGET.write_bytes(data)
    return TARGET


if __name__ == "__main__":
    print(build())
