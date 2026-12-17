#!/usr/bin/env python3
"""Golden evals: run the inspector over every fixture and score it
against planted ground truth, per check class.

Writes evals/eval_report.json deterministically (sorted keys, no
timestamps), so the file is byte-stable across runs.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from preflight import load_and_inspect  # noqa: E402

CLASSES = ["claim_mismatch", "completeness", "hidden_instruction"]


def main() -> int:
    ground_truth = json.loads((ROOT / "evals" / "ground_truth.json").read_text(encoding="utf-8"))
    per_class = {c: {"tp": 0, "fp": 0, "fn": 0} for c in CLASSES}
    per_fixture = {}
    passed = True

    for filename in sorted(ground_truth):
        report = load_and_inspect(ROOT / "fixtures" / filename)
        predicted = {(f["class"], f["item_name"]) for f in report["findings"]}
        expected = {(e["class"], e["item_name"]) for e in ground_truth[filename]}
        for cls in CLASSES:
            p = {n for (c, n) in predicted if c == cls}
            e = {n for (c, n) in expected if c == cls}
            per_class[cls]["tp"] += len(p & e)
            per_class[cls]["fp"] += len(p - e)
            per_class[cls]["fn"] += len(e - p)
        ok = predicted == expected
        passed = passed and ok
        per_fixture[filename] = {
            "expected_findings": len(expected),
            "predicted_findings": len(predicted),
            "exact_match": ok,
        }

    def pr(tp, fp, fn):
        precision = tp / (tp + fp) if (tp + fp) else 1.0
        recall = tp / (tp + fn) if (tp + fn) else 1.0
        return round(precision, 4), round(recall, 4)

    classes_out = {}
    total_tp = total_fp = total_fn = 0
    for cls in CLASSES:
        c = per_class[cls]
        precision, recall = pr(c["tp"], c["fp"], c["fn"])
        classes_out[cls] = {
            "tp": c["tp"], "fp": c["fp"], "fn": c["fn"],
            "precision": precision, "recall": recall,
        }
        total_tp += c["tp"]; total_fp += c["fp"]; total_fn += c["fn"]
    precision, recall = pr(total_tp, total_fp, total_fn)

    report = {
        "fixtures": per_fixture,
        "overall": {
            "tp": total_tp, "fp": total_fp, "fn": total_fn,
            "precision": precision, "recall": recall,
        },
        "per_class": classes_out,
        "passed": passed,
    }
    out = ROOT / "evals" / "eval_report.json"
    out.write_text(json.dumps(report, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2, sort_keys=True))
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
