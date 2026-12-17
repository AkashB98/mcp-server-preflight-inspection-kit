"""Command line: inspect (print report) / check (exit code gate)."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from preflight import load_and_inspect  # noqa: E402


def _print_report(path: str, report: dict) -> None:
    inv = report["inventory"]
    print(f"Server: {inv['server_name'] or '(unnamed)'} {inv['server_version']}".rstrip())
    print(
        f"Inventory: {inv['tools']} tools, {inv['resources']} resources, "
        f"{inv['prompts']} prompts ({inv['total_capabilities']} total)"
    )
    print(f"Source: {path}")
    if not report["findings"]:
        print("Findings: 0 — clean")
        return
    print(f"Findings: {report['summary']['total_findings']} {report['summary']['by_class']}")
    for f in report["findings"]:
        line = f"  [{f['severity']}] {f['class']} {f['item_type']}:{f['item_name']} — {f['message']}"
        print(line)
        if "snippet" in f:
            print(f'      snippet: "{f["snippet"]}"')
        for reason in f.get("reasons", []):
            print(f"      - {reason}")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(prog="preflight", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)
    for name in ("inspect", "check"):
        p = sub.add_parser(name)
        p.add_argument("path", help="Path to an MCP server descriptor JSON file")
        p.add_argument("--json", action="store_true", help="Print the full report as JSON")
    args = parser.parse_args(argv)

    report = load_and_inspect(args.path)
    if args.json:
        print(json.dumps(report, indent=2, sort_keys=True))
    else:
        _print_report(args.path, report)
    if args.command == "check":
        return 1 if report["findings"] else 0
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
