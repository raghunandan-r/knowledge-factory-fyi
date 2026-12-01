"""Build reports/results.json, the only source of README numbers, from graded run reports.

    python -m reports.build_results [--baseline reports/baseline.json]

Wrong answers are counted under the label in eval/taxonomy.md, not the question's own first
trap. The build stops if a label is still unreviewed (`pre`) or the taxonomy's wrong set
doesn't match the report's, so a stale taxonomy can't reach the README.
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import random
import re
import sys
from pathlib import Path
from typing import Any

from agents.harness import ROOT, load_config
from agents.pilot import load_questions

BASELINE = ROOT / "reports" / "baseline.json"
TAXONOMY = ROOT / "eval" / "taxonomy.md"
RESULTS = ROOT / "reports" / "results.json"
BOOTSTRAP_RESAMPLES = 10_000
BOOTSTRAP_SEED = 0


def parse_taxonomy(text: str) -> dict[str, dict[str, dict[str, str]]]:
    """{arm: {question_id: {"label", "cause", "status"}}} from the '### <Arm> arm' tables."""
    out: dict[str, dict[str, dict[str, str]]] = {}
    arm = None
    for line in text.splitlines():
        if m := re.match(r"^###\s+(\S+)\s+arm\b", line):
            arm = m.group(1).lower()
            out.setdefault(arm, {})
            continue
        if line.startswith("#"):
            arm = None
            continue
        if arm is None or not re.match(r"^\|\s*[qt]\d", line):
            continue
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        out[arm][cells[0]] = {"label": cells[3], "cause": cells[6], "status": cells[7]}
    return out


def bootstrap_ci(right: list[bool]) -> list[int]:
    """95% percentile interval for the number right, resampling questions."""
    rng = random.Random(BOOTSTRAP_SEED)  # noqa: S311 (seeded so the CI is reproducible)
    n = len(right)
    counts = sorted(sum(rng.choices(right, k=n)) for _ in range(BOOTSTRAP_RESAMPLES))
    return [counts[int(0.025 * BOOTSTRAP_RESAMPLES)], counts[int(0.975 * BOOTSTRAP_RESAMPLES) - 1]]


def build(rep: dict[str, Any], questions: dict, taxonomy: dict, model: str) -> dict[str, Any]:
    split = {q: questions[q]["split"] for q in rep["questions"]}
    arms: dict[str, Any] = {}
    for arm, summary in rep["by_arm"].items():
        labels = taxonomy.get(arm, {})
        wrong = set(summary["wrong_questions"])
        if set(labels) != wrong:
            raise SystemExit(
                f"{arm}: eval/taxonomy.md labels {sorted(set(labels) - wrong)} not wrong, "
                f"misses {sorted(wrong - set(labels))}"
            )
        pending = sorted(q for q, v in labels.items() if v["status"] == "pre")
        if pending:
            raise SystemExit(f"{arm}: labels not reviewed yet: {pending}")
        arm_out: dict[str, Any] = {}
        for s in ("dev", "holdout"):
            qids = [q for q in rep["questions"] if split[q] == s]
            right = [rep["by_question"][q]["arms"][arm]["right"] for q in qids]
            runs = [r for r in rep["runs"] if r["arm"] == arm and split[r["question_id"]] == s]
            cost = sum(r["cost_usd"] for r in runs)
            correct_runs = sum(1 for r in runs if r["correct"])
            by_label: dict[str, int] = {}
            for q in qids:
                if q in wrong:
                    by_label[labels[q]["label"]] = by_label.get(labels[q]["label"], 0) + 1
            arm_out[s] = {
                "questions": len(qids),
                "right": sum(right),
                "ci95": bootstrap_ci(right),
                "right_questions": [q for q, ok in zip(qids, right, strict=True) if ok],
                "wrong_by_label": dict(sorted(by_label.items())),
                "runs": len(runs),
                "runs_correct": correct_runs,
                "cost_usd": round(cost, 4),
                "cost_per_correct_run_usd": round(cost / correct_runs, 4) if correct_runs else None,
            }
        arms[arm] = arm_out
    if "starter" in arms:
        base = set(arms["starter"]["holdout"]["right_questions"])
        for arm, a in arms.items():
            if arm == "starter":
                continue
            mine = set(a["holdout"]["right_questions"])
            a["holdout"]["vs_starter"] = {
                "wrong_to_right": sorted(mine - base),
                "right_to_wrong": sorted(base - mine),
            }
    return {
        "generated_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "eval_version": "eval-v1",
        "model": model,
        "runs_per_question": max(r["run"] for r in rep["runs"]) if rep["runs"] else 0,
        "sources": {"baseline": rep["pilot_id"], "taxonomy": "eval/taxonomy.md"},
        "bootstrap": {"resamples": BOOTSTRAP_RESAMPLES, "seed": BOOTSTRAP_SEED},
        "arms": arms,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--baseline", default=str(BASELINE))
    ap.add_argument("--out", default=str(RESULTS))
    args = ap.parse_args(argv)
    rep = json.loads(Path(args.baseline).read_text())
    res = build(rep, load_questions(), parse_taxonomy(TAXONOMY.read_text()), load_config()["model"])
    Path(args.out).write_text(json.dumps(res, indent=1) + "\n")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
