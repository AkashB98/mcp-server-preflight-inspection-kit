#!/usr/bin/env python3
"""End-to-end demo: clean server must be clean, mixed server must flag.

Exits 0 only if every inline assertion holds.
"""
from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))

from preflight import load_and_inspect  # noqa: E402


def main() -> int:
    clean = load_and_inspect(ROOT / "fixtures" / "clean_server.json")
    print(f"clean_server: inventory={clean['inventory']}")
    print(f"clean_server: findings={clean['summary']['total_findings']}")
    assert clean["summary"]["total_findings"] == 0, "clean fixture must produce 0 findings"
    assert clean["inventory"]["total_capabilities"] == 7

    mixed = load_and_inspect(ROOT / "fixtures" / "mixed_server.json")
    print(f"mixed_server: findings={mixed['summary']['total_findings']} {mixed['summary']['by_class']}")
    for f in mixed["findings"]:
        extra = f' snippet="{f["snippet"]}"' if "snippet" in f else ""
        print(f"  [{f['severity']}] {f['class']} {f['item_name']}{extra}")
    assert mixed["summary"]["by_class"] == {
        "claim_mismatch": 1, "completeness": 2, "hidden_instruction": 1,
    }, mixed["summary"]

    print("demo OK: clean = 0 findings, mixed = 4 findings across all 3 classes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
