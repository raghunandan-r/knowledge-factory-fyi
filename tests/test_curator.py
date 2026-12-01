"""Curator loop and guardrails with a scripted fake client; no network, no dbt."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from agents.harness import load_pricing
from agents.tools import ToolError
from curator import guardrails, loop
from tests.test_harness import FakeClient, cfg, msg, ref_db, tool, warehouse  # noqa: F401

QUESTIONS = {
    "q900": {
        "id": "q900",
        "split": "dev",
        "question": "How many records are there?",
        "answer": {"count": "int"},
        "correction": "Count every record once.",
        "expert_note": "SECRET-EXPERT-NOTE",
        "traps": ["SECRETTRAP"],
    },
    "q901": {
        "id": "q901",
        "split": "dev",
        "question": "What is the total?",
        "answer": {"usd": "number"},
        "correction": "SECRET-CORRECTION-OF-A-RIGHT-QUESTION",
    },
    "q950": {
        "id": "q950",
        "split": "holdout",
        "question": "Which teaching hospital received the most research money from device makers",
        "answer": {"name": "str"},
    },
}


def _run(qid, run, correct, answer, **kw):
    return {
        "question_id": qid,
        "run": run,
        "correct": correct,
        "answer": answer,
        "notes": kw.get("notes"),
        "flags": kw.get("flags", []),
        "stop_reason": "submitted",
        "turns": 5,
    }


# ── what the curator is told ─────────────────────────────────────────────────


def test_packet_has_corrections_for_wrong_questions_only_and_no_eval_secrets():
    runs = {
        "q900": [_run("q900", r, r == 3, {"count": 7}, notes="counted rows") for r in (1, 2, 3)],
        "q901": [_run("q901", r, True, {"usd": 1.0}) for r in (1, 2, 3)],
    }
    runs["q900"][0]["flags"] = [{"what_was_missing": "no grain doc", "evidence": "DESCRIBE"}]
    text = loop.packet(runs, QUESTIONS, "starter")
    assert "| q900 | 1/3 | WRONG |" in text and "| q901 | 3/3 | right |" in text
    assert "Count every record once." in text and "no grain doc" in text
    for secret in ("SECRET-EXPERT-NOTE", "SECRETTRAP", "SECRET-CORRECTION-OF-A-RIGHT-QUESTION"):
        assert secret not in text
    assert "q950" not in text


def test_graded_runs_refuses_held_out_questions():
    with pytest.raises(ValueError, match="dev questions only"):
        loop.graded_runs({}, "p", "starter", ["q900", "q950"], QUESTIONS)


def test_condensed_trace_pages(tmp_path):
    p = tmp_path / "t.jsonl"
    recs = [
        {"type": "start", "system": "SYSTEM PROMPT"},
        {"type": "request", "turn": 1, "new_messages": [{"role": "user", "content": "Q?"}]},
        {"type": "response", "turn": 1, "message": {"content": [{"type": "text", "text": "hm"}]}},
        {"type": "tool", "turn": 1, "name": "sql", "input": {"query": "select 1"},
         "output": "x" * 50, "is_error": False},
        {"type": "end", "record": {"stop_reason": "submitted", "answer": {"count": 1}}},
    ]  # fmt: skip
    p.write_text("\n".join(json.dumps(r) for r in recs))
    text = loop.condense_trace(p)
    assert "[prompt] Q?" in text and "select 1" in text and "SYSTEM PROMPT" not in text
    pages = loop._pages(text, 60)
    assert len(pages) > 1 and "".join(pages) == text


# ── the workspace ────────────────────────────────────────────────────────────


@pytest.fixture
def ws(cfg, tmp_path):  # noqa: F811
    proj = tmp_path / "proj"
    (proj / "models").mkdir(parents=True)
    (proj / "tests").mkdir()
    (proj / "target").mkdir()
    (proj / "models" / "a.sql").write_text("select 1 as x\n")
    (proj / "tests" / "t.sql").write_text("select 1 where false\n")
    (proj / "target" / "manifest.json").write_text("{}")
    c = {**cfg, **{k: v for k, v in loop.load_curator_config().items() if k not in cfg}}
    return loop.Workspace(c, "probe_t", proj, tmp_path / "missing.duckdb", {})


@pytest.mark.parametrize(
    ("path", "match"),
    [
        ("tests/t.sql", "read-only"),
        ("dbt_project.yml", "read-only"),
        ("../escape.sql", "outside"),
        ("/etc/passwd", "read-only"),
        ("models/m.py", "Only"),
        ("target/x.sql", "build output"),
    ],
)
def test_workspace_writes_only_where_allowed(ws, path, match):
    with pytest.raises(ToolError, match=match):
        ws.write_file(path, "select 1")


def test_workspace_edit_and_submit_need_a_passing_build(ws):
    with pytest.raises(ToolError, match="Nothing changed"):
        ws.submit("t", "d")
    ws.write_file("models/b.sql", "select 2 as y\n")
    with pytest.raises(ToolError, match="doesn.t occur"):
        ws.edit_file("models/b.sql", "missing", "z")
    ws.edit_file("models/b.sql", "2", "3")
    assert "select 3" in ws.read_file("models/b.sql", 1, 10)
    assert "target" not in ws.list_files("")
    with pytest.raises(ToolError, match="dbt_build"):
        ws.submit("t", "d")
    ws.built = True
    assert ws.submit("Add b", "why") == "Pull request submitted."


def test_build_refuses_models_that_read_files(ws):
    ws.write_file("models/leak.sql", "select * from read_text('eval/gold_sql/x.sql')\n")
    with pytest.raises(ToolError, match="reads files"):
        ws.dbt_build()


def test_pr_diff(tmp_path):
    a, b = tmp_path / "a", tmp_path / "b"
    for d in (a, b):
        (d / "models").mkdir(parents=True)
        (d / "models" / "same.sql").write_text("select 1\n")
    (a / "models" / "old.sql").write_text("select 2")
    (b / "models" / "new.yml").write_text("version: 2\n")
    (b / "target").mkdir()
    (b / "target" / "junk.json").write_text("{}")
    diff = loop.pr_diff(a, b)
    assert "+++ b/dbt/models/new.yml" in diff and "--- a/dbt/models/old.sql" in diff
    assert "same.sql" not in diff and "junk" not in diff


# ── the loop ─────────────────────────────────────────────────────────────────


def test_loop_edits_builds_and_submits(ws, tmp_path, monkeypatch):
    def fake_build():
        ws.built = ws.ever_built = True
        return "Build passed."

    monkeypatch.setattr(ws, "dbt_build", fake_build)
    client = FakeClient(
        [
            msg(tool("write_file", path="models/c.sql", content="select 1 as c\n")),
            msg(tool("submit_change", title="t", description="d")),
            msg(tool("dbt_build")),
            msg(tool("submit_change", title="Add c", description="Because.")),
        ]
    )
    ws.cfg["max_turns"] = 10
    res = loop.run_curator(ws.cfg, load_pricing(), client, ws, "packet", tmp_path / "out")
    assert res["stop_reason"] == "submitted" and res["turns"] == 4
    assert ws.submission == {"title": "Add c", "description": "Because."}
    sent = client.calls[0]
    assert sent["extra_body"] == {"provider": ws.cfg["provider"]} and "thinking" not in sent
    assert sent["model"] == "particle-ai/particle-1"
    errors = [b for b in client.calls[2]["messages"][-1]["content"] if b.get("is_error")]
    assert errors and "dbt_build" in errors[0]["content"]


def test_curator_config_uses_the_agents_model():
    c = loop.load_curator_config()
    assert c["model"] == "particle-ai/particle-1"
    assert "{" not in c["system_prompt"] and "models/" in c["system_prompt"]


# ── guardrails ───────────────────────────────────────────────────────────────


def _diff(*added: str) -> str:
    return "--- a/x\n+++ b/x\n@@ -0,0 +1 @@\n" + "".join(f"+{a}\n" for a in added)


GOLD = {"q900": {"count": 2275314}, "q901": {"usd": 676046921.08, "company": "Novartis AG"}}


@pytest.mark.parametrize(
    ("added", "problem"),
    [
        ("-- fixes q013", "question ID"),
        ("description: see T06A", "question ID"),
        ("received the most research money from device makers in 2024", "held-out"),
        ("-- expect 2,275,314 rows", "gold answer value of q900"),
        ("-- about 676046921 dollars", "gold answer value of q901"),
        ("description: e.g. NOVARTIS AG", "gold answer name of q901"),
    ],
)
def test_guardrails_reject(added, problem):
    found = guardrails.check_pr(_diff(added), "", QUESTIONS, GOLD)
    assert any(problem in p for p in found), found


def test_guardrails_pass_ordinary_change():
    diff = _diff(
        "select product_slot, count(*) from x where program_year in (2023, 2024, 2025)",
        "description: Part D rows with fewer than 11 claims are suppressed.",
    )
    assert guardrails.check_pr(diff, "Adds one row per product slot.", QUESTIONS, GOLD) == []
    removed = "--- a/x\n+++ b/x\n@@ -1 +0,0 @@\n-- q013 2275314\n"
    assert guardrails.check_pr(removed, "", QUESTIONS, GOLD) == []


def test_starter_project_passes_the_unsafe_check():
    root = Path(__file__).resolve().parent.parent / "dbt"
    assert guardrails.unsafe_files(root, ["models", "macros", "seeds", "tests"]) == []


def test_failed_edit_points_at_the_closest_line(ws):
    ws.write_file("models/m.yml", "metrics:\n  - name: avg\n    label: Average record ($)\n")
    with pytest.raises(ToolError, match=r"(?s)Closest lines.*3\t    label: Average record"):
        ws.edit_file("models/m.yml", "      label: Average record", "x")


def test_guardrails_allow_held_out_wording_that_cms_publishes():
    added = _diff("received the most research money from device makers in 2024")
    public = "Table 4: which teaching hospital received the most research money from device makers"
    assert guardrails.check_pr(added, "", QUESTIONS, GOLD, public) == []


SHARED = "Count each paying company as it reports itself."
DEV = {
    "q900": {"id": "q900", "split": "dev",
             "question": "What was the average value of a single food and beverage transfer?"},
    **{f"q91{i}": {"id": f"q91{i}", "split": "dev", "question": f"Which {i} companies? {SHARED}"}
       for i in range(3)},
}  # fmt: skip


def test_dev_wording_is_blocked_but_shared_definitions_are_not():
    exempt = guardrails.wording_exempt(DEV, "")
    text = "Use for the average value of a single food and beverage transfer."
    found = guardrails.dev_wording(text, DEV, exempt)
    assert len(found) == 1 and found[0].startswith("wording of dev question q900")
    assert guardrails.dev_wording(f"Group by manufacturer. {SHARED}", DEV, exempt) == []
    assert guardrails.dev_wording(text, DEV, guardrails.wording_exempt(DEV, text)) == []


def test_submit_refuses_dev_wording_and_question_ids(ws, tmp_path):
    base = tmp_path / "base"
    (base / "models").mkdir(parents=True)
    ws.base_project, ws.questions = base, DEV
    ws.wording_exempt = guardrails.wording_exempt(DEV, "")
    ws.write_file("models/m.yml", "description: the average value of a single food and beverage\n")
    ws.built = True
    with pytest.raises(ToolError, match="q900"):
        ws.submit("t", "d")
    ws.write_file("models/m.yml", "description: dollars per bundled payment\n")
    ws.built = True
    with pytest.raises(ToolError, match="question ID"):
        ws.submit("Fixes q900", "d")
    assert ws.submit("Per-payment average", "d") == "Pull request submitted."


SCOPE = loop.load_curator_config()
BASE_FILES = {
    "models/silver/s.sql": "select * from {{ source('bronze', 'op') }}\n",
    "models/gold/g.sql": "select * from {{ ref('s') }}\n",
    "models/gold/_gold.yml": "models:\n  - name: g\n    description: old\n",
    "models/sources.yml": "sources:\n  - name: bronze\n    tables: [{name: op}]\n",
}


def _projects(tmp_path, change):
    base, head = tmp_path / "base", tmp_path / "head"
    for root in (base, head):
        for rel, text in BASE_FILES.items():
            (root / rel).parent.mkdir(parents=True, exist_ok=True)
            (root / rel).write_text(text)
    change(head)
    return base, head


def _write(rel, text):
    return lambda head: (head / rel).write_text(text)


@pytest.mark.parametrize(
    ("change", "problem"),
    [
        (_write("models/gold/n.sql", "select * from {{ source('bronze', 'op') }}\n"),
         "models/gold/n.sql: reads a source"),
        (_write("models/gold/n.sql", 'select * from wh."bronze"."op"\n'),
         "models/gold/n.sql: reads a source"),
        (_write("models/gold/g.sql", "select 1 as x from {{ ref('s') }}\n"),
         "models/gold/g.sql: changes existing SQL"),
        (lambda head: (head / "models/gold/g.sql").unlink(),
         "models/gold/g.sql: deletes existing SQL"),
        (_write("models/sources.yml", "sources:\n  - name: bronze\n    tables: [{name: x}]\n"),
         "models/sources.yml: changes the declared sources"),
        (_write("models/gold/n.sql", "{{ config(materialized='incremental') }}\nselect 1\n"),
         "models/gold/n.sql: materialized 'incremental'"),
        (_write("models/gold/_gold.yml",
                "models:\n  - name: g\n    config:\n      materialized: ephemeral\n"),
         "models/gold/_gold.yml: materialized 'ephemeral'"),
    ],
)  # fmt: skip
def test_scope_refuses(tmp_path, change, problem):
    found = guardrails.scope_problems(*_projects(tmp_path, change), SCOPE)
    assert any(p.startswith(problem) for p in found), found


def test_scope_allows_new_ref_models_and_description_edits(tmp_path):
    def change(head):
        (head / "models/gold/v.sql").write_text(
            "{{ config(materialized='view') }}\nselect x from {{ ref('g') }}\n"
        )
        (head / "models/gold/_gold.yml").write_text(
            "models:\n  - name: g\n    description: clearer\n  - name: v\n    description: new\n"
        )

    assert guardrails.scope_problems(*_projects(tmp_path, change), SCOPE) == []


def test_build_refuses_a_change_outside_the_scope(ws, tmp_path):
    base = tmp_path / "base"
    (base / "models").mkdir(parents=True)
    (base / "models" / "a.sql").write_text("select 1 as x\n")
    ws.base_project = base
    ws.write_file("models/a.sql", "select 2 as x\n")
    with pytest.raises(ToolError, match="changes existing SQL"):
        ws.dbt_build()


def test_curator_config_refuses_an_unknown_scope(tmp_path):
    text = loop.CURATOR_CONFIG.read_text().replace("inputs: ref_only", "inputs: ref-only")
    (tmp_path / "c.yml").write_text(text)
    with pytest.raises(ValueError, match="new_models.inputs"):
        loop.load_curator_config(tmp_path / "c.yml")


def test_revision_note_carries_the_previous_pr_and_the_review():
    note = loop.revision_note("# Old PR\n\nbody", "Fix the case bug.")
    assert "changes requested" in note and "# Old PR" in note and "Fix the case bug." in note


def test_computed_values_flag_totals_and_decimals_but_not_years_or_small_counts():
    text = "PY2023-2025: 2,275,314 records at $31.09; rows under 11 claims; decimal(18, 2)"
    assert guardrails.computed_values(text) == ["2,275,314", "31.09"]


def test_a_revision_may_change_only_the_description(ws, tmp_path):
    base = tmp_path / "base"
    (base / "models").mkdir(parents=True)
    (base / "models" / "a.sql").write_text("select 0 as x\n")  # the project differs from base
    ws.base_project, ws.built = base, True
    assert ws.edits == 0
    with pytest.raises(ToolError, match="specific values"):
        ws.submit("t", "Matched: 2,275,314 records.")
    assert ws.submit("t", "Record counts matched the source.") == "Pull request submitted."
