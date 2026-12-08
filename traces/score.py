"""Phase 2: score the trap rules (`gold.trap_guess`) against the hand labels in eval/taxonomy.md.

    python -m traces.score        # needs data/traces.duckdb (make traces)

A wrong question's guessed label is the most common guess over its wrong runs. Precision and
recall are per label, over every (arm, question) the taxonomy labels. Also reported: how often
the rules fire on right runs (a signal without gold would fire there too), how often flags
go up on wrong vs right runs, and where a regex on the SQL text and the parsed AST disagree
about counting profile IDs.
"""

from __future__ import annotations

import json
import sys
from typing import Any

import duckdb

from traces.build import DB
from traces.report import update

LABELS = ["ENTITY", "WIDE", "GRAIN", "RTYPE"]

PREDICTED = """
WITH wrong_runs AS (
    SELECT g.pilot, g.arm, g.qid, g.guess
    FROM gold.trap_guess g
    WHERE NOT g.correct
),
votes AS (
    SELECT pilot, arm, qid, guess, count(*) AS n
    FROM wrong_runs WHERE guess IS NOT NULL GROUP BY ALL
)
SELECT t.pilot, t.arm, t.qid, t.split, t.label,
    (SELECT arg_max(v.guess, (v.n, v.guess)) FROM votes v
     WHERE (v.pilot, v.arm, v.qid) = (t.pilot, t.arm, t.qid)) AS predicted
FROM bronze.taxonomy t
WHERE t.status <> 'pre'  -- reviewed labels only: `pre` ones were made with these rules' features
"""


def score(con: duckdb.DuckDBPyConnection) -> dict[str, Any]:
    con.execute(f"CREATE OR REPLACE TEMP TABLE pred AS {PREDICTED}")
    per_label = {}
    for label in LABELS:
        tp, pred_n, true_n = con.execute(
            """SELECT count(*) FILTER (label = $l AND predicted = $l),
                      count(*) FILTER (predicted = $l), count(*) FILTER (label = $l)
               FROM pred""",
            {"l": label},
        ).fetchone()
        per_label[label] = {
            "hand_labelled": true_n,
            "guessed": pred_n,
            "both": tp,
            "precision": round(tp / pred_n, 3) if pred_n else None,
            "recall": round(tp / true_n, 3) if true_n else None,
        }
    rows = con.execute(
        "SELECT arm, qid, split, label, predicted FROM pred ORDER BY arm, qid"
    ).fetchall()
    fire = con.execute(
        """SELECT correct, count(*) AS runs, count(*) FILTER (guess IS NOT NULL) AS fired,
                  count(*) FILTER (n_flags > 0) AS flagged
           FROM gold.trap_guess WHERE pilot = 'baseline-v1' AND correct IS NOT NULL
           GROUP BY ALL ORDER BY correct"""
    ).fetchall()
    fires = {
        ("right" if c else "wrong") + "_runs": {
            "runs": n,
            "rule_fired": f,
            "rule_fired_share": round(f / n, 3),
            "flagged": fl,
            "flagged_share": round(fl / n, 3),
        }
        for c, n, f, fl in fire
    }
    regex_vs_ast = con.execute(
        r"""SELECT
              count(*) FILTER (rx AND ast) AS both,
              count(*) FILTER (rx AND NOT ast) AS regex_only,
              count(*) FILTER (ast AND NOT rx) AS ast_only,
              count(*) AS calls
            FROM (SELECT
                regexp_matches(lower(sql_text), 'count\s*\(\s*distinct[^)]*profile_id') AS rx,
                list_contains(list_transform(distinct_cols, lambda c: gold.person_key(c)),
                              'profile_id') AS ast
              FROM gold.sql_features WHERE parsed)"""
    ).fetchone()
    return {
        "rules": "traces/rules.sql (gold.trap_guess)",
        "unit": "an (arm, question) wrong in the hand taxonomy, reviewed labels only; guess = most "
        "common rule over its wrong runs",
        "per_label": per_label,
        "labelled_questions": len(rows),
        "any_guess": sum(1 for r in rows if r[4]),
        "exact": sum(1 for r in rows if r[3] == r[4]),
        "questions": [
            dict(zip(["arm", "qid", "split", "label", "guess"], r, strict=True)) for r in rows
        ],  # fmt: skip
        "fires_by_outcome": fires,
        "profile_id_count_regex_vs_ast": dict(
            zip(["both", "regex_only", "ast_only", "calls"], regex_vs_ast, strict=True)
        ),
    }


def main(argv: list[str] | None = None) -> int:
    con = duckdb.connect(str(DB), read_only=True)
    try:
        out = score(con)
    finally:
        con.close()
    update("trace_rules", out)
    print(json.dumps({k: v for k, v in out.items() if k != "questions"}, indent=1))
    for q in out["questions"]:
        mark = "=" if q["label"] == q["guess"] else " "
        print(f"  {mark} {q['arm']:<12}{q['qid']:<6}{q['split']:<8}{q['label']:<7}→ {q['guess']}")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
