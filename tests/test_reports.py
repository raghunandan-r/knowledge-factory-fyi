"""results.json is built from reviewed labels only, and README.md stays in sync with it."""

from __future__ import annotations

import json

import pytest

from reports import build_results, make_readme_table

TAXONOMY = """
### Raw arm: 1 wrong

| Question | Split | Question's traps | Label | Wrong runs | What went wrong | Cause | Status |
|---|---|---|---|---|---|---|---|
| q001 | holdout | GRAIN | ENTITY | 3/3 | NPIs | agent | {status} |

### Counts by label

| ENTITY | 1 | 0 |
"""


def _report(wrong_raw: list[str]) -> dict:
    qs = ["q001", "q002"]
    right = {
        "raw": {"q001": "q001" not in wrong_raw, "q002": True},
        "starter": dict.fromkeys(qs, True),
    }
    return {
        "pilot_id": "t",
        "questions": qs,
        "by_arm": {
            "raw": {"wrong_questions": wrong_raw},
            "starter": {"wrong_questions": []},
        },
        "by_question": {q: {"arms": {a: {"right": right[a][q]} for a in right}} for q in qs},
        "runs": [
            {"arm": a, "question_id": q, "run": 1, "cost_usd": 0.01, "correct": right[a][q]}
            for a in right
            for q in qs
        ],
    }


QUESTIONS = {"q001": {"split": "holdout"}, "q002": {"split": "holdout"}}


def test_taxonomy_rows_are_read_per_arm_and_count_tables_ignored():
    t = build_results.parse_taxonomy(TAXONOMY.format(status="ok"))
    assert t == {"raw": {"q001": {"label": "ENTITY", "cause": "agent", "status": "ok"}}}


def test_build_counts_wrong_answers_under_the_reviewed_label():
    t = build_results.parse_taxonomy(TAXONOMY.format(status="ok"))
    res = build_results.build(_report(["q001"]), QUESTIONS, t, "m")
    ho = res["arms"]["raw"]["holdout"]
    assert (ho["right"], ho["questions"], ho["wrong_by_label"]) == (1, 2, {"ENTITY": 1})
    assert ho["vs_starter"] == {"wrong_to_right": [], "right_to_wrong": ["q001"]}


def test_build_refuses_unreviewed_or_stale_labels():
    pending = build_results.parse_taxonomy(TAXONOMY.format(status="pre"))
    with pytest.raises(SystemExit, match="not reviewed"):
        build_results.build(_report(["q001"]), QUESTIONS, pending, "m")
    ok = build_results.parse_taxonomy(TAXONOMY.format(status="ok"))
    with pytest.raises(SystemExit, match="not wrong"):
        build_results.build(_report([]), QUESTIONS, ok, "m")


def test_readme_matches_results_json():
    if not make_readme_table.RESULTS.exists():
        pytest.skip("no reports/results.json yet")
    res = json.loads(make_readme_table.RESULTS.read_text())
    readme = make_readme_table.README.read_text()
    assert make_readme_table.render(readme, res) == readme, "run make report"
