"""Build reports/results.json, the only source of README and site numbers, from graded run reports.

    python -m reports.build_results [--baseline reports/baseline.json]

Wrong answers are counted under the label in eval/taxonomy.md, not the question's own first
trap. The build stops if a label is still unreviewed (`pre`) or the taxonomy's wrong set
doesn't match the report's, so a stale taxonomy can't reach the README.

Factory rounds come from curator/rounds.yaml (every PR, and the approved one) and each PR's
committed copy in curator/prs/ (<pr>.md, <pr>.result.json), not the gitignored data/curator/.
The factory arm is the last approved round.

The memory experiment (plan2.md) comes from reports/memory.json (traces/results.py). It reaches
results.json only when every arm is graded on every held-out question on the baseline's config,
and its base arms agree with the baseline here; it reports right/wrong and flips, not labels.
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

import yaml

from agents.harness import ROOT, load_config
from agents.pilot import load_questions

BASELINE = ROOT / "reports" / "baseline.json"
TAXONOMY = ROOT / "eval" / "taxonomy.md"
RESULTS = ROOT / "reports" / "results.json"
MEMORY = ROOT / "reports" / "memory.json"
ROUNDS = ROOT / "curator" / "rounds.yaml"
PRS = ROOT / "curator" / "prs"
BOOTSTRAP_RESAMPLES = 10_000
BOOTSTRAP_SEED = 0
# The worked example in README and docs/index.html. It must be a dev question: showing its
# text and answers gives nothing away, while a held-out question's would.
EXAMPLE = "q014"


def worked_example(rep: dict[str, Any], questions: dict, arms: dict) -> dict[str, Any] | None:
    """The example question's text and every run's answer, per results arm."""
    q = questions.get(EXAMPLE)
    if EXAMPLE not in rep["questions"] or not q or q["split"] != "dev":
        return None
    answers: dict[str, list] = {}
    for r in sorted(rep["runs"], key=lambda r: r["run"]):
        if r["question_id"] == EXAMPLE and r["arm"] in arms:
            answers.setdefault(r["arm"], []).append(
                {"run": r["run"], "answer": r.get("answer"), "correct": r["correct"]}
            )
    return {
        "question_id": EXAMPLE,
        "question": q["question"],
        "correction": q.get("correction"),
        "answers": dict(sorted(answers.items())),
    }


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


def load_rounds(path: Path, prs_dir: Path) -> list[dict[str, Any]]:
    """[{prs: [{name, title, cost_usd}], approved}] from rounds.yaml and curator/prs/."""
    out = []
    for r in yaml.safe_load(path.read_text()).get("rounds") or []:
        prs = []
        for name in r["prs"]:
            missing = [
                f for f in (f"{name}.md", f"{name}.result.json") if not (prs_dir / f).exists()
            ]
            if missing:
                raise SystemExit(f"copy {name}'s pr.md and result.json to {prs_dir}: {missing}")
            title = (prs_dir / f"{name}.md").read_text().splitlines()[0].lstrip("# ").strip()
            cost = json.loads((prs_dir / f"{name}.result.json").read_text())["cost_usd"]
            prs.append({"name": name, "title": title, "cost_usd": round(cost, 4)})
        if r.get("approved") and r["approved"] not in r["prs"]:
            raise SystemExit(
                f"curator/rounds.yaml: approved {r['approved']} isn't one of {r['prs']}"
            )
        out.append({"prs": prs, "approved": r.get("approved")})
    return out


def memory_section(
    mem: dict[str, Any] | None, arms: dict[str, Any], factory: str | None
) -> dict[str, Any] | None:
    h = (mem or {}).get("memory_holdout")
    if not h:
        return None
    for arm, a in h["arms"].items():
        if not a["complete"]:
            raise SystemExit(f"memory: {arm} isn't graded on every held-out question")
        if "+" in arm and a["config_hashes"] != [h["baseline_config_hash"]]:
            raise SystemExit(f"memory: {arm} ran on another config: {a['config_hashes']}")
        if arm in arms and arms[arm]["holdout"]["right"] != a["right"]:
            raise SystemExit(f"memory: {arm} right differs from the baseline: rerun traces.results")
    if factory not in h["arms"]:
        raise SystemExit(f"memory: compared with an older factory than {factory}: rerun the arms")
    out_arms = {}
    for arm, a in h["arms"].items():
        row = {
            "questions": a["graded_questions"],
            "right": a["right"],
            "ci95": a["right_ci95"],
            "runs": a["runs"],
            "cost_per_run_usd": a["cost_per_run_usd"],
            "turns_per_run": a["turns_per_run"],
        }
        if "+" in arm:
            row["memory_tool_use"] = a["memory_tool_use"]
            row["flips"] = {
                vs: {k: len(f[k]) for k in ("wrong_to_right", "right_to_wrong")}
                for vs, f in a["flips"].items()
            }
        out_arms[arm] = row
    ent = h["entity_misses"]
    return {
        "source": "reports/memory.json",
        "factory": factory,
        "arms": out_arms,
        "entity_misses": ent
        | {
            "by_what_memory_showed": {
                arm: a["runs_by_what_memory_showed"]
                for arm, a in h["arms"].items()
                if a.get("runs_by_what_memory_showed")
            }
        },
        "drift": h["raw_drift_check"],
        "predictions": h["predictions"],
    }


def build(
    rep: dict[str, Any],
    questions: dict,
    taxonomy: dict,
    model: str,
    rounds: list[dict[str, Any]] | None = None,
    memory: dict[str, Any] | None = None,
) -> dict[str, Any]:
    split = {q: questions[q]["split"] for q in rep["questions"]}
    # A rejected PR's layer runs on dev only, for the approval: it's no arm of the results.
    rejected = {p["name"] for r in rounds or [] for p in r["prs"]} - {
        r["approved"] for r in rounds or []
    }
    arms: dict[str, Any] = {}
    for arm, summary in rep["by_arm"].items():
        if arm in rejected:
            continue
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
            by_q: dict[str, list[bool]] = {}
            for r in runs:
                by_q.setdefault(r["question_id"], []).append(r["correct"])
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
                # per query = per run: one question asked once
                "right_every_run": sum(1 for v in by_q.values() if all(v)),
                "cost_per_run_usd": round(cost / len(runs), 4) if runs else None,
                "turns_per_run": round(sum(r.get("turns", 0) for r in runs) / len(runs), 1)
                if runs
                else None,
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
    out_rounds, prev, factory = [], "starter", None
    for n, r in enumerate(rounds or [], 1):
        row: dict[str, Any] = {
            "round": n,
            "prs": r["prs"],
            "approved": r["approved"],
            "curator_cost_usd": round(sum(p["cost_usd"] for p in r["prs"]), 4),
        }
        if r["approved"] in arms and prev in arms:
            mine = set(arms[r["approved"]]["holdout"]["right_questions"])
            base = set(arms[prev]["holdout"]["right_questions"])
            row["holdout_vs_previous"] = {
                "previous": prev,
                "wrong_to_right": sorted(mine - base),
                "right_to_wrong": sorted(base - mine),
            }
            prev = factory = r["approved"]
        out_rounds.append(row)
    return {
        "generated_at": dt.datetime.now(dt.UTC).isoformat(timespec="seconds"),
        "eval_version": "eval-v1",
        "model": model,
        "runs_per_question": max(r["run"] for r in rep["runs"]) if rep["runs"] else 0,
        "sources": {"baseline": rep["pilot_id"], "taxonomy": "eval/taxonomy.md"},
        "bootstrap": {"resamples": BOOTSTRAP_RESAMPLES, "seed": BOOTSTRAP_SEED},
        "arms": arms,
        "rounds": out_rounds,
        "factory": factory,
        "curator_cost_usd": round(sum(r["curator_cost_usd"] for r in out_rounds), 4),
        "example": worked_example(rep, questions, arms),
        "memory": memory_section(memory, arms, factory),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--baseline", default=str(BASELINE))
    ap.add_argument("--out", default=str(RESULTS))
    args = ap.parse_args(argv)
    rep = json.loads(Path(args.baseline).read_text())
    rounds = load_rounds(ROUNDS, PRS)
    memory = json.loads(MEMORY.read_text()) if MEMORY.exists() else None
    res = build(
        rep,
        load_questions(),
        parse_taxonomy(TAXONOMY.read_text()),
        load_config()["model"],
        rounds,
        memory,
    )
    Path(args.out).write_text(json.dumps(res, indent=1) + "\n")
    print(f"wrote {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
