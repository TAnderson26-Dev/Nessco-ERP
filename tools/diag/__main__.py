"""python -m tools.diag <command> ...   (run from the repository root)"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from . import ENGINE_VERSION

ROOT = Path(__file__).resolve().parents[2]
RELEASES = ROOT / "packages" / "releases"
MANIFESTS = ROOT / "packages" / "manifests"
REGISTRY = Path(__file__).parent / "registry"
DEFAULT_BASELINE = REGISTRY / "schema_baseline_20261020.json"


def _zips(paths: list[str]) -> list[Path]:
    return [Path(p) for p in paths] if paths else sorted(RELEASES.glob("*.zip"))


def cmd_manifest(args) -> int:
    from .manifest import write_manifest
    failures = 0
    for path in _zips(args.packages):
        try:
            out = write_manifest(path, args.out)
            print(f"OK   {path.name} -> {out.relative_to(ROOT) if out.is_relative_to(ROOT) else out}")
        except (ValueError, OSError) as exc:
            print(f"SKIP {path.name}: {exc}")
            failures += 0 if "no Microsoft.Flow" in str(exc) else 1
    return 1 if failures else 0


def cmd_flow_diff(args) -> int:
    from .flowdiff import diff_packages, render_text
    result = diff_packages(args.built, args.deployed)
    print(json.dumps(result, indent=2) if args.json else render_text(result))
    return 0 if result["code"] == "DEPLOYED_MATCHES_BUILT" else 2


def cmd_schema_baseline(args) -> int:
    from .schema import build_baseline, dump_baseline
    baseline = build_baseline(args.inventory)
    Path(args.out).write_text(dump_baseline(baseline))
    print(f"Baseline {baseline['inventoryRunId']}: {len(baseline['lists'])} lists -> {args.out}")
    return 0


def cmd_schema_audit(args) -> int:
    from .flowpkg import load_package
    from .manifest import build_manifest
    from .schema import audit
    manifests = []
    for path in _zips(args.packages) if args.check_packages or args.packages else []:
        try:
            manifests.append(build_manifest(load_package(path)))
        except ValueError:
            continue
    result = audit(args.inventory, args.baseline, manifests)
    if args.json:
        print(json.dumps(result, indent=2))
    else:
        print(f"{result['status']}: inventory {result['inventoryRunId']} vs baseline {result['baselineRunId']}")
        for f in result["findings"]:
            if f["severity"] == "INFO" and not args.verbose:
                continue
            where = f.get("package", "")
            what = " ".join(str(f[k]) for k in ("list", "field", "attribute") if f.get(k))
            print(f"  {f['severity']:4} {f['code']} {what} {where} {f.get('action', '')} {f.get('detail', '')}".rstrip())
    return {"PASS": 0, "WARN": 0}.get(result["status"], 2)


def cmd_error_codes(args) -> int:
    from .errcodes import update_registry
    merged = update_registry(_zips(args.packages))
    undocumented = [c for c, e in merged["codes"].items() if not e.get("meaning")]
    print(f"{len(merged['codes'])} codes in registry; {len(undocumented)} without a hand-written meaning")
    return 0


def cmd_analyze(args) -> int:
    from .analyze import render_human, run_analysis
    source = Path(args.package)
    out = Path(args.out) if args.out else ROOT / "diagnostics" / "analysis" / source.stem
    pipeline = {"auto": "auto", "none": None}.get(args.pipeline, args.pipeline)
    result = run_analysis(source, out, pipeline=pipeline)
    print(render_human(result))
    print(f"Analysis written to {out}")
    return 0


def cmd_pipeline(args) -> int:
    from .pipeline import write_pipeline
    packages = _zips(args.packages) if args.packages else None
    out, p = write_pipeline(args.out, packages, args.baseline)
    flows = [f for f in p["flows"] if "error" not in f]
    ops = [a for f in flows for a in f["access"]]
    resolved = sum(1 for a in ops if any(not (l["title"] or "").startswith("<") for l in a["lists"]))
    print(f"{len(p['packages'])} packages, {len(flows)} flows, {len(p['lists'])} list targets, "
          f"{len(p['handoffs'])} hand-offs; {resolved}/{len(ops)} data operations resolved to a list")
    by_code: dict[str, int] = {}
    for x in p["findings"]:
        by_code[f"{x['severity']} {x['code']}"] = by_code.get(f"{x['severity']} {x['code']}", 0) + 1
    for code, n in sorted(by_code.items()):
        print(f"  {code}: {n}")
    print(f"Pipeline map written to {out} (pipeline.json, pipeline.md)")
    return 0


def cmd_health(args) -> int:
    from .health import analyze_export, library_roots, write_report
    from .pipeline import build_pipeline, latest_packages
    if args.pipeline == "auto":
        pipeline = build_pipeline() if latest_packages() else None
    elif args.pipeline == "none":
        pipeline = None
    else:
        pipeline = json.loads(Path(args.pipeline).read_text(encoding="utf-8-sig"))
    result = analyze_export(args.export, pipeline=pipeline, baseline=args.baseline,
                            library_roots=library_roots(), stuck_hours=args.stuck_hours,
                            stale_days=args.stale_days)
    out = Path(args.out) if args.out else ROOT / "diagnostics" / "health" / (result["runId"] or Path(args.export).stem)
    write_report(result, out)
    e = result["export"]
    print(f"Health {result['runId']}: export {e['status']}, {e['lists']} lists, {e['sourceFiles']} source rows, "
          f"{e['errors']} export errors")
    print("  " + ", ".join(f"{k} {v}" for k, v in sorted(result["counts"].items())))
    for f in result["findings"]:
        if f["severity"] != "INFO" or args.verbose:
            print(f"  {f['severity']:6} {f['code']}: {f['fact']}")
    print(f"Report written to {out} (health-report.md, summary.json)")
    return 2 if result["counts"].get("DEFECT") else 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m tools.diag",
                                     description=f"Nessco ERP Diagnostic Engine {ENGINE_VERSION} (offline)")
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("manifest", help="Generate manifests from built flow ZIPs")
    p.add_argument("packages", nargs="*", help="ZIPs (default: packages/releases/*.zip)")
    p.add_argument("--out", default=str(MANIFESTS))
    p.set_defaults(func=cmd_manifest)

    p = sub.add_parser("flow-diff", help="Compare a deployed export with the built package")
    p.add_argument("built")
    p.add_argument("deployed")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_flow_diff)

    p = sub.add_parser("schema-baseline", help="Write a schema baseline from a COMPLETE site inventory")
    p.add_argument("inventory")
    p.add_argument("--out", default=str(DEFAULT_BASELINE))
    p.set_defaults(func=cmd_schema_baseline)

    p = sub.add_parser("schema-audit", help="Compare an inventory with the baseline and check package field writes")
    p.add_argument("inventory")
    p.add_argument("packages", nargs="*", help="ZIPs whose field writes to check")
    p.add_argument("--baseline", default=str(DEFAULT_BASELINE))
    p.add_argument("--check-packages", action="store_true", help="Check all packages/releases/*.zip")
    p.add_argument("--json", action="store_true")
    p.add_argument("--verbose", action="store_true", help="Include INFO findings")
    p.set_defaults(func=cmd_schema_audit)

    p = sub.add_parser("error-codes", help="Refresh registry/error_codes.json from sources and packages")
    p.add_argument("packages", nargs="*", help="ZIPs (default: packages/releases/*.zip)")
    p.set_defaults(func=cmd_error_codes)

    p = sub.add_parser("analyze", help="Analyze an evidence package (folder or ZIP)")
    p.add_argument("package")
    p.add_argument("--out", help="Output folder (default: diagnostics/analysis/<package>)")
    p.add_argument("--pipeline", default="auto",
                   help="auto (build from packages/releases), none, or a pipeline.json path")
    p.set_defaults(func=cmd_analyze)

    p = sub.add_parser("pipeline", help="Map every flow's list reads/writes, hand-offs, routes and findings")
    p.add_argument("packages", nargs="*", help="ZIPs or folders (default: latest of each component)")
    p.add_argument("--out", default=str(ROOT / "diagnostics" / "pipeline"))
    p.add_argument("--baseline", default=str(DEFAULT_BASELINE))
    p.set_defaults(func=cmd_pipeline)

    p = sub.add_parser("health", help="Analyze an ERP Health Check export (folder or ZIP)")
    p.add_argument("export")
    p.add_argument("--out", help="Output folder (default: diagnostics/health/<runId>)")
    p.add_argument("--pipeline", default="auto",
                   help="auto (build from packages/releases), none, or a pipeline.json path")
    p.add_argument("--baseline", default=str(DEFAULT_BASELINE))
    p.add_argument("--stuck-hours", type=float, default=24, help="Waiting/processing age that counts as stuck")
    p.add_argument("--stale-days", type=float, default=7, help="PO Tracker age reported as not updated")
    p.add_argument("--verbose", action="store_true", help="Print INFO findings too")
    p.set_defaults(func=cmd_health)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
