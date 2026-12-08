"""Data for docs/memory.html: frozen memory files and their full-text indexes, as Parquet.

    python -m traces.page            # raw-mem1 → docs/memory/raw-mem1/*.parquet

The page runs the memory search in the browser (DuckDB-Wasm) against the same index the agent
searched, so it ships the index's own tables rather than rebuilding one: a rebuilt index in
another DuckDB version could score differently. Columns are picked one by one, because these
files are published. Only practice (dev) runs exist in a memory file; `mem1` adds the
feedback the curator gets on them (each run's grade, the question's tally, the reviewer
correction), which the page shows on purpose, as the memory the `raw+mem1` agent searched.
The page shows that memory only; `export` still writes `mem0` for the tests.
"""

from __future__ import annotations

import argparse
import shutil
import sys
from pathlib import Path

import duckdb

from traces.build import DB, ROOT, _q
from traces.memory import FEEDBACK_COLUMNS, SOURCE_PILOT, VARIANTS, memory_path

OUT = ROOT / "docs" / "memory"
PUBLISHED = ("mem1",)
FTS = "fts_main_past_runs"

# table → SELECT. `key` is the person key the run's last counting query used (gold.run_features).
RUNS = """
        SELECT d.docid, p.run_key, p.question_id, p.run, p.question, p.final_sql, p.answer,
               p.notes, p.flags, f.final_key AS key{feedback}
        FROM mem.past_runs p
        JOIN mem.fts_main_past_runs.docs d ON d.name = p.run_key
        LEFT JOIN wh.gold.run_features f
          ON f.pilot = $pilot AND f.arm = $arm AND f.split = 'dev'
         AND f.qid = p.question_id AND f.run = p.run
        ORDER BY d.docid"""
TABLES = {
    "runs": RUNS,
    "dict": f"SELECT termid, term, df FROM mem.{FTS}.dict ORDER BY termid",
    "terms": f"SELECT termid, docid, fieldid FROM mem.{FTS}.terms ORDER BY docid, fieldid",
    "docs": f"SELECT docid, name, len, field_lens FROM mem.{FTS}.docs ORDER BY docid",
    "fields": f"SELECT fieldid, field FROM mem.{FTS}.fields ORDER BY fieldid",
    "stats": f"SELECT num_docs, avgdl, avg_field_lens FROM mem.{FTS}.stats",
    "stopwords": f"SELECT sw FROM mem.{FTS}.stopwords ORDER BY sw",
}


def export(
    arm: str = "raw",
    variant: str = "mem1",
    memory: Path | None = None,
    warehouse: Path = DB,
    out: Path = OUT,
    pilot: str = SOURCE_PILOT,
) -> dict[str, int]:
    if variant not in VARIANTS:
        raise ValueError(f"variant must be one of {VARIANTS}")
    feedback = "".join(f", p.{c}" for c in FEEDBACK_COLUMNS) if variant == "mem1" else ""
    src = memory or memory_path(arm, variant)
    dest = out / f"{arm}-{variant}"
    tmp = dest.with_name(dest.name + ".building")
    shutil.rmtree(tmp, ignore_errors=True)
    tmp.mkdir(parents=True)
    con = duckdb.connect()
    try:
        con.execute(f"ATTACH {_q(src)} AS mem (READ_ONLY)")
        con.execute(f"ATTACH {_q(warehouse)} AS wh (READ_ONLY)")
        counts = {}
        for name, sql in TABLES.items():
            params = {"pilot": pilot, "arm": arm} if "$pilot" in sql else {}
            sql = sql.replace("{feedback}", feedback)
            path = tmp / f"{name}.parquet"
            con.execute(f"COPY ({sql}) TO {_q(path)} (FORMAT parquet, COMPRESSION zstd)", params)
            counts[name] = con.execute(f"SELECT count(*) FROM {_q(path)}").fetchone()[0]
        if counts["runs"] != counts["docs"]:
            raise SystemExit(f"runs and index disagree: {counts}")
    finally:
        con.close()
    shutil.rmtree(dest, ignore_errors=True)
    tmp.rename(dest)
    return counts


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--arm", default="raw")
    a = ap.parse_args(argv)
    for variant in PUBLISHED:
        counts = export(a.arm, variant)
        print(f"{(OUT / f'{a.arm}-{variant}').relative_to(ROOT)}: "
              + ", ".join(f"{k} {v}" for k, v in counts.items()))  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main())
