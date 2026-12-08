"""results.json is built from reviewed labels only, and README.md stays in sync with it."""

from __future__ import annotations

import json
import re

import pytest

from agents.pilot import load_questions
from reports import build_replay, build_results, build_site, make_readme_table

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
    assert (ho["right_every_run"], ho["cost_per_run_usd"]) == (1, 0.01)
    assert ho["vs_starter"] == {"wrong_to_right": [], "right_to_wrong": ["q001"]}


def test_build_refuses_unreviewed_or_stale_labels():
    pending = build_results.parse_taxonomy(TAXONOMY.format(status="pre"))
    with pytest.raises(SystemExit, match="not reviewed"):
        build_results.build(_report(["q001"]), QUESTIONS, pending, "m")
    ok = build_results.parse_taxonomy(TAXONOMY.format(status="ok"))
    with pytest.raises(SystemExit, match="not wrong"):
        build_results.build(_report([]), QUESTIONS, ok, "m")


def test_rounds_flip_against_the_previous_approved_round_and_count_rejected_cost():
    t = build_results.parse_taxonomy(TAXONOMY.format(status="ok"))
    rep = _report(["q001"])
    rep["by_arm"]["r1"] = {"wrong_questions": []}
    for q in rep["questions"]:
        rep["by_question"][q]["arms"]["r1"] = {"right": True}
    rep["runs"] += [
        {"arm": "r1", "question_id": q, "run": 1, "cost_usd": 0.01, "correct": True}
        for q in rep["questions"]
    ]
    rounds = [
        {"prs": [{"name": "r0", "title": "x", "cost_usd": 0.5}], "approved": None},
        {
            "prs": [
                {"name": "r1a", "title": "a", "cost_usd": 0.25},
                {"name": "r1", "title": "b", "cost_usd": 0.25},
            ],
            "approved": "r1",
        },
    ]
    rep["by_arm"]["r1a"] = {"wrong_questions": ["q001"]}  # dev-only runs, no labels
    res = build_results.build(rep, QUESTIONS, t | {"r1": {}}, "m", rounds)
    assert res["factory"] == "r1" and res["curator_cost_usd"] == 1.0
    assert "r1a" not in res["arms"]
    assert "holdout_vs_previous" not in res["rounds"][0]
    assert res["rounds"][1]["holdout_vs_previous"]["previous"] == "starter"
    table = make_readme_table.rounds(res)
    assert "| 1 | `r0` | no | x |" in table and "| 2 | `r1a`, `r1` | yes (`r1`) | b |" in table


def test_readme_matches_results_json():
    if not make_readme_table.RESULTS.exists():
        pytest.skip("no reports/results.json yet")
    res = json.loads(make_readme_table.RESULTS.read_text())
    readme = make_readme_table.README.read_text()
    assert make_readme_table.render(readme, res) == readme, "run make report"


def test_worked_example_is_a_dev_question_with_every_run(monkeypatch):
    t = build_results.parse_taxonomy(TAXONOMY.format(status="ok"))
    rep = _report(["q001"])
    for r in rep["runs"]:
        r["answer"] = {"n": 1}
    monkeypatch.setattr(build_results, "EXAMPLE", "q002")
    assert build_results.build(rep, QUESTIONS, t, "m")["example"] is None  # held-out: not shown
    dev = QUESTIONS | {"q002": {"split": "dev", "question": "How many?"}}
    ex = build_results.build(rep, dev, t, "m")["example"]
    assert ex["question"] == "How many?"
    assert ex["answers"]["starter"] == [{"run": 1, "answer": {"n": 1}, "correct": True}]


def test_site_data_leaves_out_held_out_question_text(tmp_path):
    t = build_results.parse_taxonomy(TAXONOMY.format(status="ok"))
    rep = _report(["q001"])
    for q in rep["questions"]:
        rep["by_question"][q]["trap"] = "GRAIN"
        for arm in rep["by_question"][q]["arms"].values():
            arm["runs"] = [arm["right"]]
    for r in rep["runs"]:
        r["flags"] = 1
    questions = {
        "q001": {"split": "holdout", "question": "secret exam wording"},
        "q002": {"split": "dev", "question": "practice wording"},
    }
    res = build_results.build(rep, questions, t, "m")
    data = build_site.site_data(res, rep, questions, t, tmp_path)
    assert "secret exam wording" not in json.dumps(data)
    by_id = {q["id"]: q for q in data["questions"]}
    assert by_id["q002"]["text"] == "practice wording"
    assert by_id["q001"]["why_wrong"] == {"raw": {"label": "ENTITY", "cause": "agent"}}
    assert data["arms"]["raw"]["holdout"]["flags"] == 1
    page = '<script type="application/json" id="kf-data">{}</script>'
    assert json.loads(build_site.render(page, data).split(">", 1)[1].rsplit("<", 1)[0]) == data


def test_site_matches_results_json():
    if not (build_site.RESULTS.exists() and build_site.PAGE.exists()):
        pytest.skip("no results or page yet")
    page = build_site.PAGE.read_text()
    assert build_site.render(page, build_site.current()) == page, "run make report"


def test_replay_copies_the_picked_call_and_shortens_it():
    evs = [
        {"type": "response", "turn": 2, "message": {"content": [{"type": "text", "text": "hm"}]}},
        {"type": "tool", "turn": 2, "name": "sql", "input": {"query": "select 1"}, "output": "1"},
        {"type": "tool", "turn": 2, "name": "sql", "input": {"query": "x" * 2000}, "output": "o"},
    ]
    assert build_replay.pick(evs, 2, "sql", 0) == {
        "turn": 2,
        "tool": "sql",
        "says": "hm",
        "input": "select 1",
        "output": "1",
    }
    long = build_replay.pick(evs, 2, "sql", 1)["input"]
    assert long.endswith(" …") and len(long) <= build_replay.MAX_CHARS + 2
    assert build_replay.counts(evs) == {"turns": 2, "tool_calls": 2}


def test_committed_replay_is_the_example_question():
    if not (build_site.REPLAY.exists() and build_site.RESULTS.exists()):
        pytest.skip("no replay or results yet")
    replay = json.loads(build_site.REPLAY.read_text())
    assert replay["question_id"] == build_results.EXAMPLE
    assert set(replay["steps"]) == set(build_replay.PICKS)


# ── docs/memory.html: the memory experiment, from results.json's memory section ──


def _memory(**over) -> dict:
    base = {"complete": True, "graded_questions": 2, "right": 1, "right_ci95": [0, 2], "runs": 6,
            "cost_per_run_usd": 0.01, "turns_per_run": 9.0}  # fmt: skip
    mem = base | {
        "config_hashes": ["h"],
        "memory_tool_use": {"runs": 6, "used_memory": 3},
        "flips": {"raw": {"wrong_to_right": ["q001"], "right_to_wrong": []}},
        "runs_by_what_memory_showed": {"fix_seen": {"runs": 3, "right_runs": 3}},
    }
    h = {
        "baseline_config_hash": "h",
        "arms": {"raw": base, "f": base | {"right": 2}, "raw+mem1": mem | over},
        "entity_misses": {"questions": 1, "runs": {"raw": 3}, "runs_right": {"raw": 0}},
        "raw_drift_check": None,
        "predictions": [],
    }
    return {"memory_holdout": h}


def _arms(raw: int = 1) -> dict:
    return {"raw": {"holdout": {"right": raw}}}


def test_memory_section_keeps_counts_and_drops_question_ids():
    out = build_results.memory_section(_memory(), _arms(), "f")
    assert out["arms"]["raw+mem1"]["flips"] == {"raw": {"wrong_to_right": 1, "right_to_wrong": 0}}
    assert out["entity_misses"]["by_what_memory_showed"]["raw+mem1"]["fix_seen"]["right_runs"] == 3
    assert "q001" not in json.dumps(out)
    assert build_results.memory_section(None, _arms(), "f") is None


@pytest.mark.parametrize(
    ("mem", "arms", "factory", "error"),
    [
        (_memory(complete=False), _arms(), "f", "graded on every"),
        (_memory(config_hashes=["other"]), _arms(), "f", "another config"),
        (_memory(), _arms(raw=2), "f", "differs from the baseline"),
        (_memory(), _arms(), "newer", "older factory"),
    ],
)
def test_memory_section_refuses_partial_drifted_or_stale_runs(mem, arms, factory, error):
    with pytest.raises(SystemExit, match=error):
        build_results.memory_section(mem, arms, factory)


def test_memory_page_matches_results_json():
    if not (build_site.RESULTS.exists() and build_site.MEMORY_PAGE.exists()):
        pytest.skip("no results or memory page yet")
    page = build_site.MEMORY_PAGE.read_text()
    data = build_site.memory_data(json.loads(build_site.RESULTS.read_text()))
    assert build_site.render(page, data) == page, "run make report"
    shown = json.dumps(data)
    assert "+mem0" not in shown and "starter" not in shown
    assert not {"predictions", "drift", "source"} & set(data)


def test_memory_page_types_no_number_and_holds_no_held_out_text():
    if not build_site.MEMORY_PAGE.exists():
        pytest.skip("no memory page yet")
    page = build_site.MEMORY_PAGE.read_text()
    body = page.split("<body>", 1)[1]
    hidden = r"<script\b.*?</script>|<style\b.*?</style>|<code>.*?</code>"  # code, not prose
    prose = re.sub(hidden, "", body, flags=re.S)
    prose = re.sub(r'<span class="n">\d</span>', "", prose)  # section numbers
    text = re.sub(r"<[^>]+>", " ", prose)
    assert not re.findall(r"\d", text), "numbers on the page come from its kf-data block"
    held = [q["question"] for q in load_questions().values() if q["split"] != "dev"]
    flat = " ".join(page.split())
    for q in held:
        assert " ".join(q.split())[:80] not in flat
