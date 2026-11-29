"""Static checks on the eval files. No data needed."""

from __future__ import annotations

import re
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
EVAL = ROOT / "eval"


def drafts() -> dict[str, dict]:
    qs = yaml.safe_load((EVAL / "questions" / "draft.yaml").read_text())["questions"]
    return {q["id"]: q for q in qs}


def test_pilot_questions_are_dev_have_gold_and_cover_every_trap():
    pilot = yaml.safe_load((EVAL / "pilot.yaml").read_text())["questions"]
    qs = drafts()
    assert len(pilot) == len(set(pilot)) == 20
    for qid in pilot:
        q = qs[qid]
        # held-out drafts never run before the freeze
        assert q["split"] in ("dev", "pilot_only"), qid
        assert "REPUB" not in q["traps"], qid  # one release loaded: REPUB can't fail
        assert (EVAL / "gold_sql" / f"{qid}.sql").exists(), qid
        assert not any(s.startswith("seed:") for s in q["sources"]), qid
    primary = {qs[qid]["traps"][0] for qid in pilot}
    assert primary >= {"GRAIN", "WIDE", "RTYPE", "FILES", "ENTITY", "TIME", "TAXON", "SUPPR"}


def test_gold_sql_reads_bronze_only():
    for f in (EVAL / "gold_sql").glob("*.sql"):
        sql = f.read_text().lower()
        for schema in ("silver.", "gold.", "wh."):
            assert schema not in sql, f"{f.name} reads {schema}"


def test_every_dev_question_has_a_correction_without_question_ids():
    for qid, q in drafts().items():
        if q["split"] != "dev":
            continue
        correction = q.get("correction", "")
        assert correction.strip(), qid
        assert not re.search(r"q\d{3}", correction), qid  # curator guardrails reject question IDs


def test_every_scored_question_has_gold_sql_and_cut_ones_have_none():
    qs = drafts()
    for p in (EVAL / "questions").glob("*.yaml"):
        qs |= {q["id"]: q for q in yaml.safe_load(p.read_text())["questions"]}
    for qid, q in qs.items():
        has_gold = (EVAL / "gold_sql" / f"{qid}.sql").exists()
        if q["split"] in ("dev", "holdout"):
            assert has_gold, f"{qid} is scored but has no gold SQL"
        elif q["split"] == "cut":
            assert not has_gold, f"{qid} is cut but still has gold SQL"
