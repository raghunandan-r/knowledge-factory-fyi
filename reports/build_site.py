"""Render the data block of docs/index.html from reports/results.json and reports/baseline.json.

    python -m reports.build_site          # rewrite the block
    python -m reports.build_site --check  # exit 1 if the page is out of date

The page's words and drawing are hand-written. Every number it shows is read by its script from
the JSON inside <script type="application/json" id="kf-data">, which only this module writes.
Held-out question text is left out of the block: the page shows it for dev questions only.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from agents.harness import ROOT
from agents.pilot import load_questions
from reports.build_results import BASELINE, PRS, RESULTS, TAXONOMY, parse_taxonomy

PAGE = ROOT / "docs" / "index.html"
REPLAY = ROOT / "reports" / "replay.json"  # written by reports/build_replay.py, committed
BLOCK = re.compile(r'(<script type="application/json" id="kf-data">)(.*?)(</script>)', re.S)


def site_data(
    res: dict[str, Any],
    rep: dict[str, Any],
    questions: dict,
    taxonomy: dict,
    prs_dir: Path,
    replay: dict[str, Any] | None = None,
) -> dict[str, Any]:
    arms = ["raw", "starter", *(r["approved"] for r in res["rounds"] if r["approved"])]
    arms = [a for a in arms if a in res["arms"]]
    out_arms = {}
    for a in arms:
        flags = {"dev": 0, "holdout": 0}
        for r in rep["runs"]:
            if r["arm"] == a:
                flags[questions[r["question_id"]]["split"]] += r["flags"]
        out_arms[a] = {
            s: {
                k: res["arms"][a][s][k]
                for k in (
                    "questions",
                    "right",
                    "ci95",
                    "runs",
                    "runs_correct",
                    "right_every_run",
                    "cost_per_run_usd",
                    "turns_per_run",
                )
            }
            | {"flags": flags[s]}
            for s in ("dev", "holdout")
        }
    out_questions = []
    for qid in rep["questions"]:
        q, by_arm = questions[qid], rep["by_question"][qid]["arms"]
        row: dict[str, Any] = {
            "id": qid,
            "split": q["split"],
            "trap": rep["by_question"][qid]["trap"],
            "right": {a: by_arm[a]["right"] for a in arms},
            "runs_right": {a: sum(by_arm[a]["runs"]) for a in arms},
            "why_wrong": {
                a: {k: taxonomy[a][qid][k] for k in ("label", "cause")}
                for a in arms
                if qid in taxonomy.get(a, {})
            },
        }
        if q["split"] == "dev":
            row["text"] = q["question"]
        out_questions.append(row)
    out_rounds = []
    for r in res["rounds"]:
        prs = []
        for p in r["prs"]:
            done = json.loads((prs_dir / f"{p['name']}.result.json").read_text())
            builds = done.get("builds", [])
            prs.append(
                p
                | {
                    "approved": p["name"] == r["approved"],
                    "turns": done["turns"],
                    "edits": done["edits"],
                    "builds": len(builds),
                    "builds_passed": sum(1 for b in builds if b["ok"]),
                    "minutes": round(done["wall_s"] / 60),
                }
            )
        out_rounds.append({"round": r["round"], "approved": r["approved"], "prs": prs})
    return {
        "generated_at": res["generated_at"],
        "eval_version": res["eval_version"],
        "model": res["model"],
        "runs_per_question": res["runs_per_question"],
        "arm_order": arms,
        "arms": out_arms,
        "questions": out_questions,
        "rounds": out_rounds,
        "curator_cost_usd": res["curator_cost_usd"],
        "example": res.get("example"),
        "replay": replay,
    }


def render(page: str, data: dict[str, Any]) -> str:
    if not BLOCK.search(page):
        raise SystemExit(f"{PAGE} has no kf-data block")
    body = json.dumps(data, separators=(",", ":")).replace("</", "<\\/")
    return BLOCK.sub(lambda m: f"{m.group(1)}{body}{m.group(3)}", page, count=1)


def current() -> dict[str, Any]:
    """The data block as the committed reports say it should be."""
    replay = json.loads(REPLAY.read_text())
    if replay["question_id"] != json.loads(RESULTS.read_text())["example"]["question_id"]:
        raise SystemExit("reports/replay.json is for another question: run reports.build_replay")
    return site_data(
        json.loads(RESULTS.read_text()),
        json.loads(BASELINE.read_text()),
        load_questions(),
        parse_taxonomy(TAXONOMY.read_text()),
        PRS,
        replay,
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    data = current()
    old = PAGE.read_text()
    new = render(old, data)
    if args.check:
        if new != old:
            print("docs/index.html is out of date: run make report", file=sys.stderr)
            return 1
        return 0
    PAGE.write_text(new)
    print("rendered docs/index.html from reports/results.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
