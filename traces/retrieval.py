"""Phase 4 ($0, no model calls): can memory search surface the fix for raw's wrong held-out answers?

    python -m traces.retrieval      # needs data/traces.duckdb and data/memory (make traces memory)

For each held-out question an arm got wrong (eval/taxonomy.md), run the memory arm's search
with the question text exactly as the agent would see it, top 5, and ask whether a hit shows
the right move for the trap the wrong runs fell into:

- ENTITY: a past run whose SQL counted physicians by profile ID (its last people-counting
  call), or, in mem1, a reviewer correction naming Covered_Recipient_Profile_ID.
- RTYPE: a past run that filtered to physicians only, or a correction about recipient type.

A hit "shows the right move" in mem0 only by its SQL (there are no grades to tell good from
bad); in mem1 a right-graded run with the move, or a correction that names it, counts.
Also counted: hits that show the mistake (an NPI count), which an agent could copy instead.
Stop rule (plan2.md): fewer than 5 of 11 with a useful hit means retrieval can't help.
"""

from __future__ import annotations

import json
import sys

import duckdb

from traces.build import DB, _q
from traces.memory import memory_path
from traces.report import update

K = 5
STOP_BELOW = 5

HITS = """
SELECT m.question_id, m.run, m.score, f.final_key, f.physician_filter, f.correct,
       {feedback}
FROM (SELECT *, fts_main_past_runs.match_bm25(run_key, $q) AS score FROM mem.past_runs) m
JOIN wh.gold.run_features f
  ON (f.pilot, f.arm, f.qid, f.run) = ('baseline-v1', $arm, m.question_id, m.run)
WHERE m.score IS NOT NULL
ORDER BY m.score DESC, m.run_key
LIMIT $k
"""


def useful(label: str, hit: dict, graded: bool) -> bool:
    shows = {
        "ENTITY": hit["final_key"] == "profile_id",
        "RTYPE": bool(hit["physician_filter"]),
    }.get(label, False)
    if not graded:
        return shows
    corr = (hit.get("reviewer_correction") or "").lower()
    names = {
        "ENTITY": "profile_id" in corr,
        "RTYPE": "recipient_type" in corr or "physicians only" in corr,
    }.get(label, False)
    return (shows and hit["correct"]) or names


def check(arm: str, variant: str) -> dict:
    con = duckdb.connect(":memory:")
    con.execute("LOAD fts")
    con.execute(f"ATTACH {_q(DB)} AS wh (READ_ONLY)")
    con.execute(f"ATTACH {_q(memory_path(arm, variant))} AS mem (READ_ONLY)")
    con.execute("USE mem")  # the FTS macro resolves its index tables in the current database
    graded = variant == "mem1"
    feedback = "m.graded, m.reviewer_correction" if graded else "NULL AS graded, NULL AS r"
    wrong = con.execute(
        """SELECT t.qid, t.label, q.question FROM wh.bronze.taxonomy t
           JOIN wh.bronze.questions q USING (qid)
           WHERE t.pilot = 'baseline-v1' AND t.arm = ? AND t.split = 'holdout' ORDER BY t.qid""",
        [arm],
    ).fetchall()
    rows = []
    for qid, label, text in wrong:
        cur = con.execute(HITS.format(feedback=feedback), {"q": text, "arm": arm, "k": K})
        names = [d[0] for d in cur.description]
        hits = [dict(zip(names, r, strict=True)) for r in cur.fetchall()]
        rows.append(
            {
                "qid": qid,
                "label": label,
                "useful_hits": sum(useful(label, h, graded) for h in hits),
                "mistake_hits": sum(h["final_key"] == "npi" for h in hits)
                if label == "ENTITY"
                else None,
                "hits": [
                    f"{h['question_id']}/run{h['run']}"
                    + (f" {h['graded']}" if graded else "")
                    + (" +correction" if graded and h.get("reviewer_correction") else "")
                    + f" key={h['final_key']}"
                    for h in hits
                ],
            }
        )
    con.close()
    n_useful = sum(r["useful_hits"] > 0 for r in rows)
    return {
        "arm": f"{arm}+{variant}",
        "k": K,
        "wrong_heldout": len(rows),
        "with_useful_hit": n_useful,
        "stop_rule_met": n_useful < STOP_BELOW,
        "questions": rows,
    }


def main(argv: list[str] | None = None) -> int:
    out = {"rule": f"stop if fewer than {STOP_BELOW} wrong held-out questions get a useful hit"}
    for variant in ("mem0", "mem1"):
        r = check("raw", variant)
        out[r["arm"]] = r
        print(f"{r['arm']}: {r['with_useful_hit']}/{r['wrong_heldout']} with a useful top-{K} hit")
        for q in r["questions"]:
            print(f"  {q['qid']:<5} {q['label']:<7} useful {q['useful_hits']}  mistake "
                  f"{q['mistake_hits']}  {', '.join(q['hits'])}")  # fmt: skip
    update("retrieval_check", out)
    print(json.dumps({k: v.get("stop_rule_met") for k, v in out.items() if isinstance(v, dict)}))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
