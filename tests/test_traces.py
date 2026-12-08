"""The trace warehouse, the trap rules, the memory files' leak boundary, and the memory arm."""

from __future__ import annotations

import glob
import re
from pathlib import Path

import duckdb
import pytest
import yaml

from agents.harness import Arm, MemoryArm, load_config, make_arm
from agents.tools import ToolError
from traces import build as tb
from traces import memory as tm
from traces import page as tp

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "tests" / "fixtures" / "traces"


@pytest.fixture(scope="module")
def warehouse(tmp_path_factory) -> Path:
    db = tmp_path_factory.mktemp("wh") / "traces.duckdb"
    tb.build(
        db,
        runs=FIX / "runs",
        curator=FIX / "curator",
        reports=[FIX / "report.json"],
        qdir=FIX / "questions",
        taxonomy=FIX / "taxonomy.md",
    )
    return db


@pytest.fixture(scope="module")
def memory_files(warehouse, tmp_path_factory) -> dict[str, Path]:
    out = tmp_path_factory.mktemp("mem")
    for variant in tm.VARIANTS:
        tm.build("raw", variant, warehouse=warehouse, out=out, pilot="fixture-v1")
    return {v: tm.memory_path("raw", v, out) for v in tm.VARIANTS}


def _q(db: Path, sql: str) -> list[tuple]:
    con = duckdb.connect(str(db), read_only=True)
    try:
        return con.execute(sql).fetchall()
    finally:
        con.close()


# ── warehouse ────────────────────────────────────────────────────────────────


def test_every_run_lands_once_with_its_grade(warehouse):
    rows = _q(warehouse, "SELECT qid, run, split, correct FROM silver.runs ORDER BY qid, run")
    assert rows == [
        ("q001", 1, "dev", False),
        ("q001", 2, "dev", True),
        ("q001", 3, "dev", False),
        ("q002", 1, "dev", True),
        ("q005", 1, "holdout", False),
    ]
    assert _q(warehouse, "SELECT count(*) FROM silver.flags") == [(1,)]


def test_sql_is_parsed_into_keys_slots_and_filters(warehouse):
    f = dict(
        (r[0], r[1:])
        for r in _q(
            warehouse,
            "SELECT qid || '/' || run, final_key, keys_counted, product_slots, physician_filter "
            "FROM gold.run_features",
        )
    )
    assert f["q001/1"][0] == "npi"
    assert f["q001/2"][0] == "profile_id"  # the last call that counted people decides
    assert sorted(f["q001/2"][1]) == ["npi", "profile_id"]
    assert f["q002/1"][2] == ["1"]
    assert f["q001/1"][3] is True
    tables = _q(warehouse, "SELECT DISTINCT unnest(tables_read) FROM gold.sql_features")
    assert ("bronze.op_general",) in tables


def test_trap_rules_label_from_behavior(warehouse):
    guess = dict(
        _q(warehouse, "SELECT qid || '/' || run, guess FROM gold.trap_guess WHERE NOT correct")
    )
    assert guess["q001/1"] == "ENTITY"
    assert guess["q005/1"] == "ENTITY"


def test_failed_checks_leave_the_old_warehouse(tmp_path):
    db = tmp_path / "t.duckdb"
    db.write_text("old")
    bad = tmp_path / "report.json"
    bad.write_text('{"pilot_id": "fixture-v1", "runs": [{"question_id": "q009", "arm": "raw", '
                   '"run": 1, "correct": true}]}')  # fmt: skip
    with pytest.raises(SystemExit, match="no trace"):
        tb.build(db, FIX / "runs", FIX / "curator", [bad], FIX / "questions", FIX / "taxonomy.md")
    assert db.read_text() == "old"


def test_taxonomy_rows_are_read_per_pilot_and_arm():
    rows = tb.load_taxonomy(FIX / "taxonomy.md")
    assert rows == [
        ("fixture-v1", "raw", "q001", "dev", "ENTITY", "ok"),
        ("fixture-v1", "raw", "q005", "holdout", "ENTITY", "ok"),
    ]


# ── memory files: the leak boundary ──────────────────────────────────────────


def _cells(path: Path) -> list[str]:
    con = duckdb.connect(str(path), read_only=True)
    try:
        out = []
        for (table,) in con.execute(
            "SELECT schema_name || '.' || table_name FROM duckdb_tables()"
        ).fetchall():
            for row in con.execute(f"SELECT * FROM {table}").fetchall():
                out += [str(v) for v in row if v is not None]
        return out
    finally:
        con.close()


def _columns(path: Path) -> set[str]:
    con = duckdb.connect(str(path), read_only=True)
    try:
        return {
            r[0]
            for r in con.execute(
                "SELECT column_name FROM information_schema.columns WHERE table_name = 'past_runs'"
            ).fetchall()
        }
    finally:
        con.close()


def test_memory_holds_dev_runs_only(memory_files):
    for path in memory_files.values():
        cells = " ".join(_cells(path))
        assert "q005" not in cells and "HOLDOUT" not in cells
        for marker in ("EXPERT-MARKER", "VERIFY-MARKER", "GRAIN"):
            assert marker not in cells


def test_mem0_has_no_feedback_and_mem1_has_the_curators(memory_files):
    assert not _columns(memory_files["mem0"]) & set(tm.FEEDBACK_COLUMNS)
    assert set(tm.FEEDBACK_COLUMNS) <= _columns(memory_files["mem1"])
    rows = _q(
        memory_files["mem1"],
        "SELECT question_id, run, graded, question_right_runs, reviewer_correction "
        "FROM past_runs ORDER BY 1, 2",
    )
    # q001 is wrong in most runs, so its correction is there; q002 is right, so it isn't.
    assert rows[0][:4] == ("q001", 1, "wrong", "1/3") and "Profile_ID" in rows[0][4]
    assert rows[3] == ("q002", 1, "right", "1/1", None)


MEMORY_FILES = sorted(glob.glob(str(ROOT / "data" / "memory" / "*.duckdb")))


def _norm(s: str) -> str:
    return " ".join(re.sub(r"--[^\n]*", "", s).split()).lower()


def _assert_no_heldout_or_hidden(cells: list[str], columns: set[str], where: str) -> None:
    qs = [
        q
        for p in sorted((ROOT / "eval" / "questions").glob("*.yaml"))
        for q in yaml.safe_load(p.read_text())["questions"]
    ]
    text = _norm(" ".join(cells))
    ids = set(re.findall(r"\b[qt]\d{2,3}[a-c]?\b", " ".join(cells)))
    held = {q["id"] for q in qs if q.get("split") != "dev"}
    assert not ids & held, f"held-out ids in {where}: {sorted(ids & held)}"
    for q in qs:
        if q.get("split") != "dev":
            assert _norm(q["question"])[:80] not in text, q["id"]
        for k in ("expert_note", "verify"):  # whole text: a note may open with plain SQL
            if q.get(k):
                assert _norm(str(q[k])) not in text, (q["id"], k)
    for p in (ROOT / "eval" / "gold_sql").glob("*.sql"):
        assert _norm(p.read_text()) not in text, p.name
    assert not columns & {"traps", "expert_note", "verify", "split", "gold_sql"}


@pytest.mark.skipif(not MEMORY_FILES, reason="no memory files built (make memory)")
@pytest.mark.parametrize("path", MEMORY_FILES, ids=lambda p: Path(p).name)
def test_real_memory_files_hold_no_heldout_or_hidden_field(path):
    _assert_no_heldout_or_hidden(_cells(Path(path)), _columns(Path(path)), path)
    if Path(path).name.endswith("-mem0.duckdb"):
        assert not _columns(Path(path)) & set(tm.FEEDBACK_COLUMNS)


# ── the memory search page (docs/memory.html): published, so the same leak boundary ──

BM25_SQL = (ROOT / "docs" / "memory" / "bm25.sql").read_text()
NO_FEEDBACK = set(tm.FEEDBACK_COLUMNS) | {"correct", "right_runs", "correction"}


def _parquet(folder: Path, sql: str) -> list[tuple]:
    con = duckdb.connect()
    try:
        return con.execute(sql.replace("{dir}", str(folder))).fetchall()
    finally:
        con.close()


def _parquet_cells(folder: Path) -> list[str]:
    return [str(v) for t in tp.TABLES for row in _parquet(folder, f"FROM '{{dir}}/{t}.parquet'")
            for v in row if v is not None]  # fmt: skip


def _parquet_columns(folder: Path) -> set[str]:
    return {
        r[0] for t in tp.TABLES for r in _parquet(folder, f"DESCRIBE FROM '{{dir}}/{t}.parquet'")
    }


def _assert_breakdown_is_match_bm25(folder: Path, memory_file: Path) -> None:
    page = duckdb.connect()
    mem = duckdb.connect(str(memory_file), read_only=True)
    try:
        page.execute("LOAD fts")
        mem.execute("LOAD fts")
        for t in tp.TABLES:
            page.execute(f"CREATE TABLE {t} AS FROM '{folder}/{t}.parquet'")
        texts = [r[0] for r in page.execute("SELECT DISTINCT question FROM runs").fetchall()]
        for text in [*texts, "count distinct physicians by npi or profile id", "xyzzy"]:
            mine = dict(page.execute(
                f"SELECT r.run_key, any_value(b.run_score) FROM ({BM25_SQL}) b "
                "JOIN runs r USING (docid) GROUP BY ALL", [text]).fetchall())  # fmt: skip
            ref = dict(mem.execute(
                "SELECT * FROM (SELECT run_key, fts_main_past_runs.match_bm25(run_key, ?) AS s "
                "FROM past_runs) WHERE s IS NOT NULL", [text]).fetchall())  # fmt: skip
            assert mine.keys() == ref.keys(), text
            for k, v in ref.items():
                assert mine[k] == pytest.approx(v, abs=1e-9), (text, k)
    finally:
        page.close()
        mem.close()


@pytest.fixture(scope="module")
def page_files(memory_files, warehouse, tmp_path_factory) -> dict[str, Path]:
    out = tmp_path_factory.mktemp("page")
    for v in tm.VARIANTS:
        tp.export("raw", v, memory=memory_files[v], warehouse=warehouse, out=out,
                  pilot="fixture-v1")  # fmt: skip
    return {v: out / f"raw-{v}" for v in tm.VARIANTS}


def test_page_data_is_practice_runs_with_keys_and_mem1_adds_feedback(page_files):
    for folder in page_files.values():
        cells = " ".join(_parquet_cells(folder))
        assert "q005" not in cells and "HOLDOUT" not in cells
        for marker in ("EXPERT-MARKER", "VERIFY-MARKER"):
            assert marker not in cells
        keys = dict(_parquet(folder, "SELECT run_key, key FROM '{dir}/runs.parquet'"))
        assert keys["q001/run1"] == "npi" and keys["q001/run2"] == "profile_id"
    assert not _parquet_columns(page_files["mem0"]) & NO_FEEDBACK
    rows = _parquet(page_files["mem1"], "SELECT run_key, graded, reviewer_correction "
                    "FROM '{dir}/runs.parquet' ORDER BY run_key")  # fmt: skip
    assert rows[0][:2] == ("q001/run1", "wrong") and "Profile_ID" in rows[0][2]
    assert not _parquet_columns(page_files["mem1"]) & {"correct", "right_runs", "correction"}


@pytest.mark.parametrize("variant", tm.VARIANTS)
def test_page_breakdown_adds_up_to_duckdbs_own_score(page_files, memory_files, variant):
    _assert_breakdown_is_match_bm25(page_files[variant], memory_files[variant])


PAGE_DIRS = sorted(p for p in (ROOT / "docs" / "memory").glob("*-mem[01]") if p.is_dir())


@pytest.mark.skipif(not PAGE_DIRS, reason="no page data exported (make memory-page)")
@pytest.mark.parametrize("folder", PAGE_DIRS, ids=lambda p: p.name)
def test_published_page_data_holds_no_heldout_or_hidden_field(folder):
    _assert_no_heldout_or_hidden(_parquet_cells(folder), _parquet_columns(folder), str(folder))
    if folder.name.endswith("-mem0"):
        assert not _parquet_columns(folder) & NO_FEEDBACK
    source = tm.memory_path(*folder.name.split("-"))
    if source.exists():
        _assert_breakdown_is_match_bm25(folder, source)


# ── the memory arm ───────────────────────────────────────────────────────────


class _Base(Arm):
    name = "base"
    last_compiled_sql = None

    def tool_specs(self):
        return [{"name": "sql", "description": "x", "input_schema": {"type": "object"}}]

    def call(self, tool, args):
        return f"base {tool}"


def test_memory_arm_adds_two_tools_and_searches(memory_files):
    arm = MemoryArm(load_config(), _Base(), "mem1", path=memory_files["mem1"])
    try:
        assert arm.name == "base+mem1"
        names = [t["name"] for t in arm.tool_specs()]
        assert names == ["sql", "search_memory", "memory_sql"]
        assert "reviewer" in arm.tool_specs()[1]["description"]
        out = arm.call("search_memory", {"query": "distinct physicians", "k": 2})
        assert out.startswith("[1] q001") and "graded" in out
        assert "question_id" in arm.call(
            "memory_sql", {"query": "SELECT question_id FROM past_runs"}
        )
        with pytest.raises(ToolError, match="Read-only"):
            arm.call("memory_sql", {"query": "DELETE FROM past_runs"})
        assert arm.call("sql", {"query": "x"}) == "base sql"
        arm.last_compiled_sql = "SELECT 1"
        assert arm.base.last_compiled_sql == "SELECT 1"
    finally:
        arm.close()


def test_mem0_arm_never_mentions_grades(memory_files):
    arm = MemoryArm(load_config(), _Base(), "mem0", path=memory_files["mem0"])
    try:
        assert "graded" not in arm.tool_specs()[1]["description"]
        assert "graded" not in arm.call("search_memory", {"query": "physicians"})
    finally:
        arm.close()


def test_make_arm_rejects_an_unknown_variant():
    with pytest.raises(ValueError, match="memory variant"):
        make_arm("raw+mem9", load_config())


# ── results ──────────────────────────────────────────────────────────────────


def test_results_count_right_2_of_3_and_flips():
    from traces.results import flips, per_question

    def runs(arm, qid, oks):
        return [
            {"arm": arm, "question_id": qid, "run": i, "correct": ok, "cost_usd": 0.01, "turns": 5}
            for i, ok in enumerate(oks, 1)
        ]

    rep = {
        "runs": runs("raw", "q1", [False, False, True])
        + runs("raw", "q2", [True, True, False])
        + runs("raw+mem1", "q1", [True, True, False])
        + runs("raw+mem1", "q2", [False, False, True])
        + runs("raw+mem1", "q9", [True, True, True])  # not in the set: ignored
    }
    pq = per_question([rep], ["q1", "q2"])
    assert pq["raw"]["q1"]["right"] is False and pq["raw"]["q2"]["right"] is True
    assert "q9" not in pq["raw+mem1"]
    f = flips(pq["raw"], pq["raw+mem1"], ["q1", "q2"])
    assert f == {"wrong_to_right": ["q1"], "right_to_wrong": ["q2"], "compared": 2}
