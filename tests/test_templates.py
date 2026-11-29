"""Static checks on the templated held-out variants. No data needed."""

from __future__ import annotations

import re
from pathlib import Path

import pytest
import yaml

from eval import expand_templates as et

ROOT = Path(__file__).resolve().parent.parent
QUESTIONS = ROOT / "eval" / "questions"


def generated() -> tuple[list[dict], dict[str, str]]:
    return et.expand(et.load_templates())


def test_generated_files_are_up_to_date():
    for path, text in et.outputs().items():
        assert path.exists(), f"{path.name} missing; run `make templates`"
        assert path.read_text() == text, f"{path.name} is stale; run `make templates`"
    assert not et.stale_files(et.outputs()), "gold SQL for a removed variant; run `make templates`"


def test_ids_are_unique_and_never_collide_with_other_questions():
    qs, _ = generated()
    ids = [q["id"] for q in qs]
    assert len(ids) == len(set(ids))
    others = set()
    for p in QUESTIONS.glob("*.yaml"):
        if p != et.QUESTIONS_OUT:
            others |= {q["id"] for q in yaml.safe_load(p.read_text())["questions"]}
    assert others and not others & set(ids)
    tids = [t["id"] for t in et.load_templates()]
    assert len(tids) == len(set(tids))


def test_every_variant_is_holdout_and_names_its_template():
    for q in generated()[0]:
        assert q["split"] == "holdout", q["id"]
        assert re.fullmatch(rf"{q['template']}[a-z]", q["id"]), q["id"]


def test_variants_of_a_template_ask_different_questions():
    for t in et.load_templates():
        assert len(t["params"]) >= 2, t["id"]
        texts = [q["question"] for q in generated()[0] if q["template"] == t["id"]]
        assert len(texts) == len(set(texts)) == len(t["params"]), t["id"]


def test_every_placeholder_is_filled():
    qs, sql = generated()
    for q in qs:
        for text in (q["question"], q["expert_note"], *q["sources"], sql[q["id"]]):
            assert not et.PLACEHOLDER.search(text), (q["id"], text)


def test_gold_sql_reads_bronze_and_ref_only():
    for qid, sql in generated()[1].items():
        low = re.sub(r"--[^\n]*", "", sql).lower()
        ctes = set(re.findall(r"(\w+)\s+as\s*\(", low))
        for name in re.findall(r"\b(?:from|join)\s+([\w.]+)", low):
            schema = name.split(".")[0] if "." in name else None
            assert schema in ("bronze", "ref") or name in ctes, f"{qid} reads {name}"
        for schema in ("silver.", "gold.", "wh."):
            assert schema not in low, f"{qid} reads {schema}"


def test_gold_sql_files_start_with_a_generated_from_comment():
    for qid in generated()[1]:
        first = (et.GOLD_SQL_DIR / f"{qid}.sql").read_text().splitlines()[0]
        assert first.startswith("-- Generated from eval/templates.yaml"), qid


# ── expansion rules ──────────────────────────────────────────────────────────

TINY = {
    "id": "t99",
    "persona": "policy",
    "difficulty": "lookup",
    "traps": ["GRAIN"],
    "question": "How many in PY{year}?",
    "answer": {"count": "int"},
    "expert_note": "Rows with {cols}.",
    "sources": ["{file}"],
    "sql": "SELECT count(*) AS count FROM bronze.op_{file} WHERE x IN ({cols})",
    "params": [{"year": 2024, "file": "general", "cols": ["a", "it's"]}],
}


def test_expand_renders_ids_lists_and_sources():
    qs, sql = et.expand([TINY])
    assert [q["id"] for q in qs] == ["t99a"]
    assert qs[0]["sources"] == ["general"] and qs[0]["question"] == "How many in PY2024?"
    assert "IN ('a', 'it''s')" in sql["t99a"] and "bronze.op_general" in sql["t99a"]


@pytest.mark.parametrize(
    "params, error",
    [
        ({"year": 2024, "file": "general"}, KeyError),  # {cols} has no value
        ({"year": 2024, "file": "general", "cols": ["a"], "extra": 1}, ValueError),
    ],
)
def test_expand_rejects_missing_and_unused_parameters(params, error):
    with pytest.raises(error):
        et.expand([{**TINY, "params": [params]}])
