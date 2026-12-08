"""Memory files for the memory arms (plan2.md): an arm's own past dev runs, full-text indexed.

    python -m traces.memory                      # every arm × variant in ARMS
    python -m traces.memory --arm raw --variant mem1

This is the leak boundary. A file holds only baseline-v1 dev runs of one arm, so no held-out
row exists in it for any query or bug to reach. `mem0` holds the runs alone; `mem1` adds
the feedback the curator gets (`packet()` in curator/loop.py): each run's right or wrong, and
the reviewer correction of each question wrong in most runs. No `expert_note`, `verify`,
`traps` or gold SQL is ever selected. The file and its index are frozen for the experiment, so
held-out runs never learn from each other and order doesn't matter.
"""

from __future__ import annotations

import argparse
import os
import sys
from pathlib import Path

import duckdb

from traces.build import DB, ROOT, _q

OUT = ROOT / "data" / "memory"
SOURCE_PILOT = "baseline-v1"
ARMS = [("raw", "mem0"), ("raw", "mem1"), ("starter", "mem1"), ("factory_r2b", "mem1")]
VARIANTS = ("mem0", "mem1")
TEXT_COLUMNS = ["question", "final_sql", "answer", "notes", "flags"]
FEEDBACK_COLUMNS = ["graded", "question_right_runs", "reviewer_correction"]

# A question is right when at least 2 of its 3 runs are (agents/pilot.py `_right`).
PAST_RUNS = """
WITH runs AS (
    SELECT f.qid, f.run, f.correct, f.final_sql, f.n_sql, r.answer, r.notes, q.question,
           q.correction,
           count(*) FILTER (f.correct) OVER (PARTITION BY f.qid) AS right_runs,
           count(*) OVER (PARTITION BY f.qid) AS graded_runs
    FROM wh.gold.run_features f
    JOIN wh.silver.runs r USING (pilot, arm, run, qid)
    JOIN wh.bronze.questions q USING (qid)
    WHERE f.pilot = $pilot AND f.arm = $arm AND f.split = 'dev' AND q.split = 'dev'
      AND f.correct IS NOT NULL
),
flags AS (
    SELECT qid, run,
           string_agg(what_was_missing || ' Evidence: ' || evidence, ' | ' ORDER BY turn) AS flags
    FROM wh.silver.flags
    WHERE pilot = $pilot AND arm = $arm AND split = 'dev'
    GROUP BY ALL
)
SELECT
    qid || '/run' || run AS run_key,
    qid AS question_id,
    run,
    question,
    final_sql,
    n_sql AS sql_calls,
    answer::VARCHAR AS answer,
    notes,
    flags.flags,
    CASE WHEN correct THEN 'right' ELSE 'wrong' END AS graded,
    right_runs || '/' || graded_runs AS question_right_runs,
    CASE WHEN right_runs < ceil(2 * graded_runs / 3) THEN correction END AS reviewer_correction
FROM runs LEFT JOIN flags USING (qid, run)
ORDER BY qid, run
"""


def memory_path(arm: str, variant: str, out: Path = OUT) -> Path:
    return out / f"{arm}-{variant}.duckdb"


def build(
    arm: str, variant: str, warehouse: Path = DB, out: Path = OUT, pilot: str = SOURCE_PILOT
) -> dict[str, int]:
    if variant not in VARIANTS:
        raise ValueError(f"variant must be one of {VARIANTS}")
    out.mkdir(parents=True, exist_ok=True)
    dest = memory_path(arm, variant, out)
    tmp = dest.with_suffix(".building.duckdb")
    tmp.unlink(missing_ok=True)
    con = duckdb.connect(str(tmp))
    try:
        con.execute(f"ATTACH {_q(warehouse)} AS wh (READ_ONLY)")
        cols = ["run_key", "question_id", "run", "sql_calls", *TEXT_COLUMNS]
        if variant == "mem1":
            cols += FEEDBACK_COLUMNS
        con.execute(
            f"CREATE TABLE past_runs AS SELECT {', '.join(cols)} FROM ({PAST_RUNS})",
            {"pilot": pilot, "arm": arm},
        )
        con.execute("DETACH wh")
        n = con.execute("SELECT count(*) FROM past_runs").fetchone()[0]
        if not n:
            raise SystemExit(f"no graded {pilot} dev runs for arm {arm!r}")
        indexed = TEXT_COLUMNS + (["reviewer_correction"] if variant == "mem1" else [])
        con.execute("INSTALL fts")
        con.execute("LOAD fts")
        con.execute(
            "PRAGMA create_fts_index('past_runs', 'run_key', "
            + ", ".join(f"'{c}'" for c in indexed)
            + ", stemmer = 'english', stopwords = 'english', overwrite = 1)"
        )
        questions = con.execute("SELECT count(DISTINCT question_id) FROM past_runs").fetchone()[0]
    finally:
        con.close()
    os.replace(tmp, dest)
    return {"runs": n, "questions": questions}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--arm")
    ap.add_argument("--variant", choices=VARIANTS)
    a = ap.parse_args(argv)
    todo = [(a.arm, a.variant)] if a.arm and a.variant else ARMS
    for arm, variant in todo:
        s = build(arm, variant)
        print(f"{memory_path(arm, variant).relative_to(ROOT)}: {s['runs']} runs, "
              f"{s['questions']} dev questions")  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main())
