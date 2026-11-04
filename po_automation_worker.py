"""Bounded scheduled consumer of ERP-owned PDF jobs. No cloud credentials or APIs."""

import argparse
from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import tempfile
import time
import uuid

import review_po_pdfs as reader

PROTOCOL = "ERP-PO-AUTOMATION-1"
CONTENT_PROTOCOL = "ERP-DOCUMENT-CONTENT-1"
MAX_RESULT_BYTES = 1024 * 1024
MAX_NOTE_CHARS = 50000
MAX_LINES = 200
SYNC_WAIT_SECONDS = 60
SYNC_POLL_INTERVAL = 5
JOB_ID = r"[0-9a-f]{8}-(?:[0-9a-f]{4}-){3}[0-9a-f]{12}-[0-9]{18}"


def encode(value):
    return json.dumps(value, ensure_ascii=True, separators=(",", ":"), allow_nan=False)


def atomic_json(path, value):
    pending = path.with_suffix(path.suffix + ".pending")
    if (path.is_symlink() or pending.is_symlink() or
            pending.resolve().parent != path.parent.resolve()):
        raise ValueError("Linked report/state files are not allowed.")
    data = encode(value).encode("ascii")
    if len(data) > MAX_RESULT_BYTES:
        raise ValueError("Result exceeds the 1 MB automation limit.")
    with pending.open("wb") as handle:
        handle.write(data)
        handle.flush()
        os.fsync(handle.fileno())
    pending.replace(path)


def contained(path, root):
    if path.is_symlink() or path.resolve().parent != root.resolve():
        raise ValueError(f"Linked/outside path is not allowed: {path.name}")
    return path


@contextmanager
def exclusive_lock(path):
    """OS lock is released even if the task crashes; no stale lock directory."""
    with path.open("a+b") as handle:
        if path.stat().st_size == 0:
            handle.write(b"0")
            handle.flush()
        handle.seek(0)
        if os.name == "nt":
            import msvcrt
            msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
        else:
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        try:
            yield
        finally:
            handle.seek(0)
            if os.name == "nt":
                msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
            else:
                fcntl.flock(handle, fcntl.LOCK_UN)


def read_manifest(job):
    path = contained(job / "manifest.json", job)
    if path.stat().st_size > 16384:
        raise ValueError("Job manifest exceeds 16 KB.")
    manifest = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(manifest, dict) or any(not isinstance(manifest.get(key), str) for key in (
            "schemaVersion", "jobId", "projectNumber", "sourceName", "sourcePath",
            "sourceModified", "sourceLibraryRoot")):
        raise ValueError("Manifest requires string-valued identity, project, and source fields.")
    if manifest.get("schemaVersion") not in (PROTOCOL, CONTENT_PROTOCOL) or manifest.get("jobId") != job.name:
        raise ValueError("Manifest protocol or job identity does not match the job folder.")
    if not re.fullmatch(JOB_ID, job.name):
        raise ValueError("Invalid job identity.")
    uuid.UUID(job.name[:36])
    project = manifest.get("projectNumber", "")
    if not re.fullmatch(r"(?:\d{6}[A-Z]*|NES-AMS\d{4})", project):
        raise ValueError("Manifest project number is invalid.")
    name = manifest.get("sourceName", "")
    content_job = manifest["schemaVersion"] == CONTENT_PROTOCOL
    supported_content = (
        manifest.get("documentFamily") == "PURCHASE_REQUISITION" and name.lower().endswith(".xlsx") or
        manifest.get("documentFamily") == "INVOICE" and name.lower().endswith(".pdf"))
    if ((not supported_content if content_job else not re.fullmatch(r"PO[0-9 _-].*\.pdf", name, re.I)) or
            any(c in name for c in '\\/:*?"<>|') or name in (".", "..")):
        raise ValueError("Manifest source filename is not a supported PO PDF name.")
    source_path = manifest.get("sourcePath", "")
    library_root = manifest.get("sourceLibraryRoot", "")
    if (not re.fullmatch(r"/sites/SystemsIntegrationProjects/(?:\d{6}(?: Projects)?|900000 Projects Dubai)",
                         library_root, re.I) or
            not source_path.startswith(library_root + "/") or
            source_path[len(library_root) + 1:].split("/")[0].split(" ")[0].upper() != project.upper() or
            source_path.rsplit("/", 1)[-1] != name):
        raise ValueError("Manifest source path does not match the allowed library/project/file.")
    size = manifest.get("sourceBytes")
    if type(size) is not int or not 0 < size <= reader.MAX_BYTES:
        raise ValueError("Manifest size must be a positive integer within the PDF size limit.")
    modified = manifest.get("sourceModified", "")
    stamp = datetime.fromisoformat(modified.replace("Z", "+00:00"))
    if stamp.tzinfo is None:
        raise ValueError("Manifest modification time needs a timezone.")
    # SharePoint ticks are 100 ns intervals since 0001-01-01.
    delta = stamp.astimezone(timezone.utc) - datetime(1, 1, 1, tzinfo=timezone.utc)
    ticks = ((delta.days * 86400 + delta.seconds) * 10_000_000 +
             delta.microseconds * 10)
    fraction = re.search(r"\.(\d+)", modified)
    if fraction:
        if len(fraction[1]) > 7:
            raise ValueError("Modification time exceeds SharePoint's 100 ns precision.")
        ticks += int(fraction[1][6]) if len(fraction[1]) == 7 else 0
    if str(ticks) != job.name[37:]:
        raise ValueError("Job identity does not match its source modification time.")
    return manifest


def note(value):
    text = encode(value)
    if len(text) > MAX_NOTE_CHARS:
        raise ValueError("Evidence exceeds the 50,000-character SharePoint note limit.")
    return text


def read_synced_input(source, expected_bytes):
    deadline = time.monotonic() + SYNC_WAIT_SECONDS
    while True:
        try:
            before = source.stat()
            if before.st_size != expected_bytes:
                raise ValueError("Input is not fully synced: byte count differs from the manifest.")
            with source.open("rb") as handle:
                content = handle.read(reader.MAX_BYTES + 1)
            after = source.stat()
            if (len(content) != expected_bytes or
                    (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns)):
                raise ValueError("Input changed during reading; wait for OneDrive.")
            return content
        except (OSError, ValueError):
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise
            time.sleep(min(SYNC_POLL_INTERVAL, remaining))


def process_job(job):
    manifest = read_manifest(job)
    content_job = manifest["schemaVersion"] == CONTENT_PROTOCOL
    source = contained(job / ("input.bin" if content_job else "input.pdf"), job)
    content = read_synced_input(source, manifest["sourceBytes"])
    if content_job:
        import document_content
        extracted = document_content.extract(
            content, manifest["sourceName"], manifest["projectNumber"], manifest["documentFamily"])
        if extracted["outcome"] == "READY":
            header = extracted["header"]
            if manifest["documentFamily"] == "PURCHASE_REQUISITION":
                header["requisitionNumber"] = "PR " + header["requisitionNumber"].upper()
                for field in ("description", "supplier1", "supplier2", "requester", "approver"):
                    header.setdefault(field, "")
            else:
                for field in ("netAmount", "taxAmount", "grossAmount"):
                    header[field] = float(header[field])
                header.setdefault("poNumber", "")
        message = extracted["message"]
        if len(message) > 4000:
            extracted["message"] = message[:3900] + " [Truncated summary; full field evidence retained in result.json.]"
        output = {
            **extracted, "schemaVersion": CONTENT_PROTOCOL, "jobId": job.name,
            "projectNumber": manifest["projectNumber"], "sourcePath": manifest["sourcePath"],
            "sourceModified": manifest["sourceModified"], "documentFamily": manifest["documentFamily"],
            "sha256": hashlib.sha256(content).hexdigest(),
        }
        if len(output.get("lines", [])) > MAX_LINES:
            raise ValueError("Document exceeds the bounded 200-line import limit.")
        atomic_json(contained(job / "result.json", job), output)
        return
    with tempfile.TemporaryDirectory(prefix="nessco-po-job-") as tmp:
        snapshot = Path(tmp) / manifest["sourceName"]
        snapshot.write_bytes(content)
        report = reader.review_pdf(snapshot, manifest["projectNumber"], ocr=True)
    report["sourcePath"] = manifest["sourcePath"]
    report["sourceModified"] = manifest["sourceModified"]
    if len(report["lines"]) > MAX_LINES:
        raise ValueError(f"PDF exceeds the {MAX_LINES}-line review limit.")
    lines = []
    for line in report["lines"]:
        key = f"{job.name}|p={line['page']}|t={line['table']}|r={line['tableRow']}"
        payload = {"key": key, "evidenceJson": note(line),
                   "itemNumber": line["printedItemNumber"], "description": line["description"],
                   "partNumber": line["vendorPartNumber"], "qty": line["qty"],
                   "unitPrice": line["unitPrice"], "lineTotal": line["lineTotal"], "uom": line["uom"]}
        if (len(payload["description"]) > MAX_NOTE_CHARS or
                any(value is not None and len(value) > 255 for key, value in payload.items()
                    if key not in ("description", "evidenceJson"))):
            raise ValueError("A line exceeds the SharePoint field size limit.")
        lines.append(payload)
    if len({line["key"] for line in lines}) != len(lines):
        raise ValueError("Duplicate line evidence identities.")
    metadata = {key: value for key, value in report.items() if key not in ("lines", "ocrPages")}
    # Full OCR text/word boxes stay in a separate report, not a SharePoint note field.
    metadata["ocrPageCount"] = len(report["ocrPages"])
    metadata["lineCount"] = len(lines)
    metadata["jobId"] = job.name
    output = {
        "schemaVersion": PROTOCOL, "jobId": job.name, "outcome": "NEEDS_REVIEW",
        "projectNumber": manifest["projectNumber"], "sourcePath": manifest["sourcePath"],
        "sourceModified": manifest["sourceModified"],
        "sha256": hashlib.sha256(content).hexdigest(), "publishable": False,
        "route": report["route"], "metadataJson": note(metadata), "lines": lines,
        "message": "Evidence only. Not approved; no ERP PO Lines or financial totals updated.",
    }
    # Check all sizes before publishing either complete file.
    if len(encode(report)) > MAX_RESULT_BYTES or len(encode(output)) > MAX_RESULT_BYTES:
        raise ValueError("Evidence exceeds the 1 MB result limit.")
    atomic_json(contained(job / "review.json", job), report)
    # Self-contained commit: importer needs only result.json, never a racing second file.
    atomic_json(contained(job / "result.json", job), output)


def run(staging, state):
    staging = Path(staging).resolve(strict=True)
    if staging.name != "Houston Operations ERP - ERP Staging":
        raise ValueError("Select the confirmed ERP Staging library root.")
    automation = contained(staging / "PO Automation", staging)
    jobs = contained(automation / "Jobs", automation)
    if not jobs.is_dir():
        raise FileNotFoundError("PO Automation/Jobs is missing. Run the intake flow setup first.")
    state = Path(state)
    state.mkdir(parents=True, exist_ok=True)
    failures = 0
    handled = 0
    with exclusive_lock(state / "worker.lock"):
        for job in sorted(jobs.iterdir(), key=lambda p: p.name):
            try:
                contained(job, jobs)
                if not job.is_dir() or not re.fullmatch(JOB_ID, job.name):
                    raise ValueError("Unexpected entry in the job queue.")
                result_path = contained(job / "result.json", job)
                if result_path.exists():
                    if result_path.stat().st_size > MAX_RESULT_BYTES:
                        raise ValueError("Existing result exceeds the size limit.")
                    existing = json.loads(result_path.read_text(encoding="utf-8"))
                    if (not isinstance(existing, dict) or existing.get("jobId") != job.name or
                            existing.get("schemaVersion") not in (PROTOCOL, CONTENT_PROTOCOL) or
                            existing.get("outcome") not in ("READY", "UNSUPPORTED", "NEEDS_REVIEW", "WORKER_FAILED")):
                        raise ValueError("Invalid existing result; not overwritten.")
                    continue
                if not contained(job / "manifest.json", job).exists():
                    continue  # Intake publishes the manifest last.
                attempt_path = contained(state / (job.name + ".json"), state)
                if attempt_path.exists():
                    if attempt_path.stat().st_size > MAX_RESULT_BYTES:
                        raise ValueError("Attempt state exceeds the size limit.")
                    attempt_state = json.loads(attempt_path.read_text())
                    attempts = attempt_state.get("attempts") if isinstance(attempt_state, dict) else None
                    if type(attempts) is not int or attempts < 0:
                        raise ValueError("Invalid attempt state; repair this job's state explicitly.")
                else:
                    attempts = 0
            except (OSError, ValueError) as error:
                failures += 1
                print(f"{job.name}: queue/state validation failed: {type(error).__name__}: {error}",
                      file=sys.stderr)
                continue
            if handled == reader.MAX_FILES:
                break
            handled += 1
            try:
                process_job(job)
                print(f"{job.name}: result committed; check cloud processing status.")
            except (OSError, ValueError, RuntimeError) as error:
                failures += 1
                attempts += 1
                message = f"{type(error).__name__}: {error}"
                atomic_json(attempt_path, {"attempts": attempts, "lastError": message,
                                          "lastAttemptUtc": datetime.now(timezone.utc).isoformat()})
                print(f"{job.name}: attempt {attempts} failed: {message}", file=sys.stderr)
                if attempts >= 3:
                    atomic_json(result_path, {
                        "schemaVersion": PROTOCOL, "jobId": job.name,
                        "outcome": "WORKER_FAILED", "message": message[:4000],
                    })
    print(f"Jobs attempted: {handled}; failed attempts: {failures}. Verify cloud flow run history.")
    return 1 if failures else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--staging", type=Path, required=True)
    parser.add_argument("--state", type=Path, required=True)
    args = parser.parse_args()
    return run(args.staging, args.state)


if __name__ == "__main__":
    sys.exit(main())
