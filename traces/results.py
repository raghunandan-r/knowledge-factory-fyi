"""Phases 5-6: the memory arms against raw, starter and factory_r2b on held-out questions.

    python -m traces.results --set pilot     # traces/pilot_small.yaml's 16 questions
    python -m traces.results --set holdout   # all held-out questions

Reads the graded runs in reports/baseline.json and reports/memory_runs.json (make pilot-report
with --out reports/memory_runs.json) and the trace warehouse (make traces) for memory-tool use.
Right = right in at least 2 of 3 runs; flips on the same questions are the headline, with a 95%
bootstrap CI over questions on the number right (PLAN.md §6). Writes reports/memory.json.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from typing import Any

import duckdb
import yaml

from reports.build_results import bootstrap_ci
from traces.build import DB, ROOT
from traces.report import update

BASELINE = ROOT / "reports" / "baseline.json"
MEMORY_RUNS = ROOT / "reports" / "memory_runs.json"
DRIFT_RUNS = ROOT / "reports" / "memory_drift.json"
SETS = {
    "pilot": ROOT / "traces" / "pilot_small.yaml",
    "holdout": ROOT / "traces" / "pilot_holdout.yaml",
}
BASE_ARMS = ["raw", "starter", "factory_r2b"]
MEM_ARMS = ["raw+mem0", "raw+mem1", "starter+mem1", "factory_r2b+mem1"]


def _right(results: list[bool]) -> bool:
    return bool(results) and sum(results) >= math.ceil(2 * len(results) / 3)


def per_question(reports: list[dict], qids: list[str]) -> dict[str, dict[str, dict[str, Any]]]:
    """{arm: {qid: {runs, right, cost, turns}}} over the graded runs of the given questions."""
    out: dict[str, dict[str, dict[str, Any]]] = {}
    for rep in reports:
        for r in rep["runs"]:
            if r["question_id"] not in qids or r["correct"] is None:
                continue
            q = out.setdefault(r["arm"], {}).setdefault(
                r["question_id"], {"runs": [], "cost": [], "turns": []}
            )
            q["runs"].append(bool(r["correct"]))
            q["cost"].append(r["cost_usd"])
            q["turns"].append(r["turns"])
    for qs in out.values():
        for q in qs.values():
            q["right"] = _right(q["runs"])
    return out


def flips(a: dict[str, dict], b: dict[str, dict], qids: list[str]) -> dict[str, list[str]]:
    """Questions wrong in a and right in b, and the reverse."""
    both = [q for q in qids if q in a and q in b]
    return {
        "wrong_to_right": [q for q in both if not a[q]["right"] and b[q]["right"]],
        "right_to_wrong": [q for q in both if a[q]["right"] and not b[q]["right"]],
        "compared": len(both),
    }


def tool_use(arm: str, qids: list[str]) -> dict[str, Any] | None:
    if not DB.exists():
        return None
    con = duckdb.connect(str(DB), read_only=True)
    try:
        row = con.execute(
            """WITH runs AS (
                 SELECT r.qid, r.run,
                   count(t.name) FILTER (t.name = 'search_memory') AS searches,
                   count(t.name) FILTER (t.name = 'memory_sql') AS mem_sql
                 FROM silver.runs r LEFT JOIN silver.tool_calls t USING (pilot, arm, run, qid)
                 WHERE r.pilot = 'memory-v1' AND r.arm = $arm AND list_contains($qids, r.qid)
                 GROUP BY ALL)
               SELECT count(*), count(*) FILTER (searches + mem_sql > 0),
                      count(*) FILTER (searches > 0), count(*) FILTER (mem_sql > 0),
                      round(avg(searches), 2), round(avg(mem_sql), 2)
               FROM runs""",
            {"arm": arm, "qids": qids},
        ).fetchone()
    finally:
        con.close()
    if not row[0]:
        return None
    keys = ["runs", "used_memory", "searched", "used_memory_sql", "searches_per_run",
            "memory_sql_per_run"]  # fmt: skip
    return dict(zip(keys, row, strict=True))


MECHANISM = r"""
WITH mem AS (
    SELECT pilot, arm, run, qid,
        count(*) FILTER (name IN ('search_memory', 'memory_sql')) AS calls,
        bool_or(name IN ('search_memory', 'memory_sql') AND (
            regexp_matches(lower(output), 'reviewer correction:[^\n]*profile_id')
            OR regexp_matches(lower(output), 'count\s*\(\s*distinct\s+covered_recipient_profile_id')
        )) AS fix_seen
    FROM silver.tool_calls WHERE pilot = 'memory-v1' GROUP BY ALL
)
SELECT CASE WHEN coalesce(calls, 0) = 0 THEN 'no_memory_call'
            WHEN fix_seen THEN 'fix_seen'
            ELSE 'memory_used_fix_not_seen' END AS kind,
       count(*) AS runs, count(*) FILTER (correct) AS right_runs
FROM silver.runs r LEFT JOIN mem USING (pilot, arm, run, qid)
WHERE r.pilot = 'memory-v1' AND r.arm = $arm AND list_contains($qids, r.qid)
GROUP BY 1 ORDER BY 1
"""


def mechanism(arm: str, qids: list[str]) -> dict[str, Any] | None:
    """On the base arm's ENTITY misses: runs right, split by what memory showed the agent.

    `fix_seen`: a memory result held a reviewer correction naming profile ID, or a past query
    counting distinct profile IDs.
    """
    if not DB.exists() or not qids:
        return None
    con = duckdb.connect(str(DB), read_only=True)
    try:
        rows = con.execute(MECHANISM, {"arm": arm, "qids": qids}).fetchall()
    finally:
        con.close()
    return {k: {"runs": n, "right_runs": r} for k, n, r in rows}


def config_hashes(arm: str) -> list[str]:
    if not DB.exists():
        return []
    con = duckdb.connect(str(DB), read_only=True)
    try:
        return [
            r[0]
            for r in con.execute(
                "SELECT DISTINCT config_hash FROM silver.runs WHERE arm = ? ORDER BY 1", [arm]
            ).fetchall()
        ]
    finally:
        con.close()


def labels(arm: str) -> dict[str, str]:
    if not DB.exists():
        return {}
    con = duckdb.connect(str(DB), read_only=True)
    try:
        return dict(
            con.execute(
                "SELECT qid, label FROM bronze.taxonomy WHERE pilot = 'baseline-v1' AND arm = ?",
                [arm],
            ).fetchall()
        )
    finally:
        con.close()


def predictions(arms: dict[str, Any]) -> list[dict[str, Any]]:
    """plan2.md §7, judged on the numbers below. None when an arm wasn't run."""

    def get(arm: str, vs: str) -> dict | None:
        return arms.get(arm, {}).get("flips", {}).get(vs)

    out = []
    f = get("raw+mem0", "raw")
    out.append({"arm": "raw+mem0 vs raw", "predicted": "at most 2 of raw's wrong flip to right",
                "wrong_if": "4 or more flip",
                "observed": f and len(f["wrong_to_right"]),
                "held": f and len(f["wrong_to_right"]) <= 2,
                "proved_wrong": f and len(f["wrong_to_right"]) >= 4})  # fmt: skip
    f = get("raw+mem1", "raw")
    ent = arms.get("raw+mem1", {}).get("entity_flips")
    out.append({"arm": "raw+mem1 vs raw", "predicted": "5 or more of the 10 ENTITY misses flip",
                "wrong_if": "2 or fewer flip", "observed": ent,
                "held": ent is not None and ent >= 5,
                "proved_wrong": ent is not None and ent <= 2})  # fmt: skip
    m, fr = arms.get("raw+mem1"), arms.get("factory_r2b")
    if m and fr and m.get("right") is not None:
        gap = fr["right"] - m["right"]
        ratio = (m["cost_per_run_usd"] / fr["cost_per_run_usd"]) if fr["cost_per_run_usd"] else None
        out.append({"arm": "raw+mem1 vs factory_r2b",
                    "predicted": "behind by 3 or more questions, at higher cost per query",
                    "wrong_if": "within 1 question at no more than 1.2x the cost",
                    "observed": {"questions_behind": gap, "cost_ratio": ratio and round(ratio, 2)},
                    "held": gap >= 3 and (ratio or 0) > 1,
                    "proved_wrong": gap <= 1 and ratio is not None and ratio <= 1.2})  # fmt: skip
    f = get("starter+mem1", "starter")
    if f:
        sup = arms["starter+mem1"].get("suppr_flips")
        out.append({"arm": "starter+mem1 vs starter",
                    "predicted": "at most 1 flip; no SUPPR question flips",
                    "wrong_if": "any SUPPR question flips",
                    "observed": {"wrong_to_right": len(f["wrong_to_right"]), "suppr": sup},
                    "held": len(f["wrong_to_right"]) <= 1 and not sup,
                    "proved_wrong": bool(sup)})  # fmt: skip
    f = get("factory_r2b+mem1", "factory_r2b")
    if f:
        out.append({"arm": "factory_r2b+mem1 vs factory_r2b", "predicted": "0 right to wrong",
                    "wrong_if": "2 or more right to wrong",
                    "observed": len(f["right_to_wrong"]),
                    "held": not f["right_to_wrong"],
                    "proved_wrong": len(f["right_to_wrong"]) >= 2})  # fmt: skip
    return out


def build(qset: str) -> dict[str, Any]:
    qids = [str(q) for q in yaml.safe_load(SETS[qset].read_text())["questions"]]
    reports = [json.loads(BASELINE.read_text())]
    if MEMORY_RUNS.exists():
        reports.append(json.loads(MEMORY_RUNS.read_text()))
    pq = per_question(reports, qids)
    arms: dict[str, Any] = {}
    for arm in BASE_ARMS + MEM_ARMS:
        if arm not in pq:
            continue
        a = pq[arm]
        graded = [q for q in qids if q in a]
        complete = all(len(a[q]["runs"]) == 3 for q in graded) and len(graded) == len(qids)
        right = [q for q in graded if a[q]["right"]]
        runs = sum(len(a[q]["runs"]) for q in graded)
        cost = sum(sum(a[q]["cost"]) for q in graded)
        turns = sum(sum(a[q]["turns"]) for q in graded)
        arms[arm] = {
            "graded_questions": len(graded),
            "complete": complete,
            "right": len(right),
            "right_ci95": bootstrap_ci([a[q]["right"] for q in graded]) if graded else None,
            "wrong_questions": [q for q in graded if not a[q]["right"]],
            "right_every_run": sum(all(a[q]["runs"]) for q in graded),
            "runs": runs,
            "cost_usd": round(cost, 4),
            "cost_per_run_usd": round(cost / runs, 4) if runs else None,
            "turns_per_run": round(turns / runs, 2) if runs else None,
        }
        if "+" in arm:
            base = arm.split("+")[0]
            arms[arm]["flips"] = {
                vs: flips(pq[vs], a, qids) for vs in dict.fromkeys([base, "raw", "factory_r2b"])
            }
            arms[arm]["memory_tool_use"] = tool_use(arm, qids)
            arms[arm]["config_hashes"] = config_hashes(arm)
            lab = labels(base)
            w2r = arms[arm]["flips"][base]["wrong_to_right"]
            by_label: dict[str, dict[str, int]] = {}
            for q in qids:
                if q in lab and q in pq[base] and not pq[base][q]["right"] and q in a:
                    d = by_label.setdefault(lab[q], {"base_wrong": 0, "flipped": 0})
                    d["base_wrong"] += 1
                    d["flipped"] += q in w2r
            arms[arm]["flips_by_base_label"] = by_label
            arms[arm]["entity_flips"] = by_label.get("ENTITY", {}).get("flipped")
            entity_wrong = [
                q for q in qids
                if lab.get(q) == "ENTITY" and q in pq[base] and not pq[base][q]["right"]
            ]  # fmt: skip
            arms[arm]["runs_by_what_memory_showed"] = mechanism(arm, entity_wrong)
            arms[arm]["suppr_flips"] = by_label.get("SUPPR", {}).get("flipped")
    # The runs behind runs_by_what_memory_showed, and how the arms without memory did on them.
    raw_lab = labels("raw")
    raw_pq = pq.get("raw", {})
    ent = [q for q in qids if raw_lab.get(q) == "ENTITY" and q in raw_pq and not raw_pq[q]["right"]]
    entity_misses = {
        "questions": len(ent),
        "runs": {a: sum(len(pq[a][q]["runs"]) for q in ent if q in pq[a]) for a in arms},
        "runs_right": {a: sum(sum(pq[a][q]["runs"]) for q in ent if q in pq[a]) for a in arms},
    }
    drift = None
    if DRIFT_RUNS.exists():
        d = per_question([json.loads(DRIFT_RUNS.read_text())], qids).get("raw", {})
        same = [q for q in qids if q in d and q in pq.get("raw", {})]
        drift = {
            "what": "plain raw rerun today (pilot drift-v1) on raw's wrong held-out questions",
            "questions": len(same),
            "right_then": sum(pq["raw"][q]["right"] for q in same),
            "right_now": sum(d[q]["right"] for q in same),
            "runs_right_then": sum(sum(pq["raw"][q]["runs"]) for q in same),
            "runs_right_now": sum(sum(d[q]["runs"]) for q in same),
            "runs": sum(len(d[q]["runs"]) for q in same),
        }
    return {
        "set": qset,
        "raw_drift_check": drift,
        "questions": qids,
        "baseline_config_hash": (config_hashes("raw") or [None])[0],
        "arms": arms,
        "entity_misses": entity_misses,
        "predictions": predictions(arms),
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--set", choices=sorted(SETS), required=True)
    out = build(ap.parse_args(argv).set)
    update(f"memory_{out['set']}", out)
    for arm, a in out["arms"].items():
        line = (f"{arm:<17} right {a['right']}/{a['graded_questions']} CI {a['right_ci95']} "
                f"${a['cost_per_run_usd']}/run {a['turns_per_run']} turns")  # fmt: skip
        if "flips" in a:
            line += " · " + "; ".join(
                f"vs {vs}: +{len(f['wrong_to_right'])} -{len(f['right_to_wrong'])}"
                for vs, f in a["flips"].items()
            )
        print(line)
    for p in out["predictions"]:
        print(f"  {p['arm']}: observed {p['observed']} · held {p['held']} · "
              f"proved wrong {p['proved_wrong']}")  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
