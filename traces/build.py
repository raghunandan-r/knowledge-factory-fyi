"""The trace warehouse: every agent run and curator round, as bronze → silver → gold in DuckDB.

    python -m traces.build            # rebuild data/traces.duckdb from data/runs, data/curator

Rebuilt from scratch each time, into a temp file that replaces the old one only when the build
and its checks pass. No watermark: a run's files never change after it ends.

- bronze: trace events exactly as read (`read_json`, one row per line), curator transcripts,
  graded runs from the pilot reports, and the question files.
- silver: one row per run, tool call, SQL call (with its parsed AST) and flag.
- gold: per-run behavior features (which person key was counted, product slots, payment
  counts, recipient-type filter) built by the rules in `traces/rules.sql`.

The warehouse holds held-out rows and every question field: it is local analysis only. Nothing
an agent reads is built from it except through `traces/memory.py`, which keeps dev rows only.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import sys
from pathlib import Path
from typing import Any

import duckdb
import yaml

ROOT = Path(__file__).resolve().parent.parent
DB = ROOT / "data" / "traces.duckdb"
RUNS = ROOT / "data" / "runs"
CURATOR = ROOT / "data" / "curator"
QUESTIONS = ROOT / "eval" / "questions"
REPORTS = [ROOT / "reports" / f"{n}.json" for n in ("baseline", "memory_runs", "memory_drift")]
RULES = Path(__file__).with_name("rules.sql")
TAXONOMY = ROOT / "eval" / "taxonomy.md"

# Event lines can hold a whole tool result (up to tool_results.max_chars) or a curator file.
READ_OPTS = (
    "filename = true, union_by_name = true, sample_size = -1, "
    "format = 'newline_delimited', maximum_object_size = 200000000"
)


def _q(p: Path | str) -> str:
    s = str(p)
    if "'" in s:
        raise ValueError(f"unsafe path {s!r}")
    return f"'{s}'"


def pilot_globs(runs: Path) -> list[str]:
    """Trace files of every pilot but smoke tests (another model; never scored)."""
    return [
        str(d / "*" / "run*" / "*.jsonl")
        for d in sorted(runs.iterdir())
        if d.is_dir() and not d.name.startswith("smoke-") and any(d.glob("*/run*/*.jsonl"))
    ]


def load_questions(qdir: Path) -> list[dict[str, Any]]:
    out = []
    for p in sorted(qdir.glob("*.yaml")):
        for q in (yaml.safe_load(p.read_text()) or {}).get("questions", []):
            out.append(
                {
                    "qid": q["id"],
                    "split": q.get("split"),
                    "template": q.get("template"),
                    "traps": list(q.get("traps") or []),
                    "question": " ".join(q["question"].split()),
                    "correction": " ".join((q.get("correction") or "").split()) or None,
                }
            )
    return out


def bronze(con: duckdb.DuckDBPyConnection, runs: Path, curator: Path, reports: list[Path],
           qdir: Path, taxonomy: Path) -> None:  # fmt: skip
    con.execute("CREATE SCHEMA bronze")
    globs = ", ".join(_q(g) for g in pilot_globs(runs))
    con.execute(
        f"CREATE TABLE bronze.run_events AS SELECT * FROM read_json([{globs}], {READ_OPTS})"
    )
    # Only layer arms write compiled_sql; union_by_name leaves it out when none ran.
    con.execute("ALTER TABLE bronze.run_events ADD COLUMN IF NOT EXISTS compiled_sql VARCHAR")
    transcripts = sorted(curator.glob("*/transcript.jsonl"))
    if transcripts:
        files = ", ".join(_q(p) for p in transcripts)
        con.execute(
            f"CREATE TABLE bronze.curator_events AS SELECT * FROM read_json([{files}], {READ_OPTS})"
        )
    else:
        con.execute("CREATE TABLE bronze.curator_events (type VARCHAR, filename VARCHAR)")
    # Each pilot report is one JSON object whose `runs` list holds one graded run each.
    found = [p for p in reports if p.exists()]
    con.execute(
        "CREATE TABLE bronze.grades (pilot VARCHAR, arm VARCHAR, run INTEGER, qid VARCHAR, "
        "correct BOOLEAN, report VARCHAR)"
    )
    for p in found:
        con.execute(
            f"""INSERT INTO bronze.grades
            SELECT pilot_id, r.arm, r.run, r.question_id, r.correct, filename
            FROM (SELECT pilot_id, unnest(runs) r, filename
                  FROM read_json({_q(p)}, filename = true, maximum_object_size = 500000000))"""
        )
    qs = load_questions(qdir)
    con.execute(
        "CREATE TABLE bronze.questions (qid VARCHAR PRIMARY KEY, split VARCHAR, template VARCHAR, "
        "traps VARCHAR[], question VARCHAR, correction VARCHAR)"
    )
    con.executemany(
        "INSERT INTO bronze.questions VALUES (?, ?, ?, ?, ?, ?)",
        [tuple(q.values()) for q in qs],
    )
    con.execute(
        "CREATE TABLE bronze.taxonomy (pilot VARCHAR, arm VARCHAR, qid VARCHAR, split VARCHAR, "
        "label VARCHAR, status VARCHAR)"
    )
    con.executemany(
        "INSERT INTO bronze.taxonomy VALUES (?, ?, ?, ?, ?, ?)", load_taxonomy(taxonomy)
    )


def load_taxonomy(path: Path) -> list[tuple[str, ...]]:
    """Hand labels of wrong answers: `## <pilot> (...)`, `### <Arm> arm`, then table rows."""
    rows, pilot, arm = [], None, None
    for line in path.read_text().splitlines() if path.exists() else []:
        if m := re.match(r"## ([\w.-]+) \(", line):
            pilot, arm = m.group(1), None
        elif m := re.match(r"### ([\w+]+) arm", line):
            arm = m.group(1).lower()
        elif line.startswith("#"):
            arm = None
        elif pilot and arm and re.match(r"\| [qt]\d", line):
            c = [x.strip() for x in line.strip().strip("|").split("|")]
            rows.append((pilot, arm, c[0], c[1], c[3], c[-1]))
    return rows


SILVER = r"""
CREATE SCHEMA silver;

-- One row per finished question-run, from its `end` event.
CREATE TABLE silver.runs AS
SELECT
    e.record.pilot_id                      AS pilot,
    e.record.arm                           AS arm,
    e.record.run::INTEGER                  AS run,
    e.record.question_id                   AS qid,
    q.split,
    e.record.config_hash                   AS config_hash,
    e.record.model                         AS model,
    e.record.turns::INTEGER                AS turns,
    e.record.tool_calls::INTEGER           AS tool_calls,
    e.record.cost_usd::DECIMAL(12, 6)      AS cost_usd,
    e.record.stop_reason                   AS stop_reason,
    to_json(e.record.answer)               AS answer,
    e.record.notes                         AS notes,
    len(e.record.flags)                    AS n_flags,
    g.correct,
    e.filename                             AS trace
FROM bronze.run_events e
LEFT JOIN bronze.questions q ON q.qid = e.record.question_id
LEFT JOIN bronze.grades g
       ON (g.pilot, g.arm, g.run, g.qid)
        = (e.record.pilot_id, e.record.arm, e.record.run, e.record.question_id)
WHERE e.type = 'end';

-- One row per tool call, in the order the harness ran them.
CREATE TABLE silver.tool_calls AS
SELECT
    r.pilot, r.arm, r.run, r.qid, r.split,
    row_number() OVER (PARTITION BY e.filename ORDER BY e.t) AS seq,
    e.turn::INTEGER AS turn,
    e.name,
    to_json(e.input) AS input,
    e.output,
    e.is_error,
    e.compiled_sql
FROM bronze.run_events e
JOIN silver.runs r ON r.trace = e.filename
WHERE e.type = 'tool';

-- SQL the agent's question actually ran: its own `sql` calls, and what MetricFlow compiled.
CREATE TABLE silver.sql_calls AS
SELECT
    pilot, arm, run, qid, split, seq, turn, name AS tool, is_error,
    sql_text,
    json_serialize_sql(sql_text)::JSON AS ast,
    NOT (json_serialize_sql(sql_text)::JSON ->> 'error')::BOOLEAN AS parsed
FROM (
    SELECT *,
        CASE name WHEN 'sql' THEN input ->> 'query' ELSE compiled_sql END AS sql_text
    FROM silver.tool_calls
    WHERE name = 'sql' OR compiled_sql IS NOT NULL
)
WHERE sql_text IS NOT NULL;

CREATE TABLE silver.flags AS
SELECT r.pilot, r.arm, r.run, r.qid, r.split,
       f.turn::INTEGER AS turn, f.what_was_missing, f.evidence
FROM (SELECT filename, unnest(record.flags) AS f FROM bronze.run_events WHERE type = 'end')
JOIN silver.runs r ON r.trace = filename;

-- Curator rounds: which tools the curator called, per round.
CREATE TABLE silver.curator_tool_calls AS
SELECT regexp_extract(filename, '([^/]+)/transcript\.jsonl$', 1) AS round, *
EXCLUDE (filename)
FROM bronze.curator_events
WHERE type = 'tool';
"""


def silver(con: duckdb.DuckDBPyConnection) -> None:
    con.execute(SILVER)


def gold(con: duckdb.DuckDBPyConnection) -> None:
    con.execute("CREATE SCHEMA gold")
    con.execute(RULES.read_text())


def checks(con: duckdb.DuckDBPyConnection) -> list[str]:
    """Problems that make the warehouse wrong; empty when it is sound."""
    out = []
    unjoined = con.execute(
        """SELECT count(*) FROM bronze.grades g ANTI JOIN silver.runs r
           ON (r.pilot, r.arm, r.run, r.qid) = (g.pilot, g.arm, g.run, g.qid)"""
    ).fetchone()[0]
    if unjoined:
        out.append(f"{unjoined} graded runs have no trace")
    for pilot, graded, runs in con.execute(
        """SELECT g.pilot, count(*), (SELECT count(*) FROM silver.runs r WHERE r.pilot = g.pilot)
           FROM bronze.grades g GROUP BY ALL"""
    ).fetchall():
        if graded != runs:
            out.append(f"{pilot}: {runs} runs in silver, {graded} in the report")
    dup = con.execute(
        "SELECT count(*) FROM (SELECT 1 FROM silver.runs GROUP BY pilot, arm, run, qid "
        "HAVING count(*) > 1)"
    ).fetchone()[0]
    if dup:
        out.append(f"{dup} runs appear twice")
    no_split = con.execute("SELECT count(*) FROM silver.runs WHERE split IS NULL").fetchone()[0]
    if no_split:
        out.append(f"{no_split} runs have a question id not in eval/questions")
    return out


def build(
    db: Path = DB,
    runs: Path = RUNS,
    curator: Path = CURATOR,
    reports: list[Path] | None = None,
    qdir: Path = QUESTIONS,
    taxonomy: Path = TAXONOMY,
) -> dict[str, Any]:
    db.parent.mkdir(parents=True, exist_ok=True)
    tmp = db.with_suffix(".building.duckdb")
    tmp.unlink(missing_ok=True)
    con = duckdb.connect(str(tmp))
    try:
        bronze(con, runs, curator, REPORTS if reports is None else reports, qdir, taxonomy)
        silver(con)
        gold(con)
        problems = checks(con)
        summary = {
            t: con.execute(f"SELECT count(*) FROM {t}").fetchone()[0]
            for t in (
                "bronze.run_events", "silver.runs", "silver.tool_calls", "silver.sql_calls",
                "silver.flags", "gold.run_features",
            )
        }  # fmt: skip
    finally:
        con.close()
    if problems:
        tmp.unlink(missing_ok=True)
        raise SystemExit("trace warehouse failed its checks:\n  " + "\n  ".join(problems))
    os.replace(tmp, db)
    return summary


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--db", default=str(DB))
    summary = build(Path(ap.parse_args(argv).db))
    print(json.dumps(summary, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
