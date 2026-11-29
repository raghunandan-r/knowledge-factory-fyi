"""Reference tables: the committed family CSV, and a build on toy inputs. No network."""

from __future__ import annotations

import csv
import re

import duckdb
import pytest

from ingest import build_ref
from ingest.common import ROOT

FAMILY_CSV = ROOT / "ref" / "manufacturer_family.csv"
NUCC = {"version": "0.0", "url": "https://example.invalid/nucc.csv"}
NUCC_HEADER = "Code,Grouping,Classification,Specialization,Definition,Notes,Display Name,Section\n"


def test_committed_family_csv_is_well_formed():
    with open(FAMILY_CSV, newline="") as f:
        reader = csv.DictReader(f)
        assert reader.fieldnames == build_ref.FAMILY_COLS
        rows = list(reader)
    assert len(rows) > 100
    for r in rows:
        assert re.fullmatch(r"\d{12}", r["making_payment_id"]), r
        assert r["family"].strip() and r["making_payment_name"].strip() and r["source"].strip(), r
    for pid in {r["making_payment_id"] for r in rows}:  # exactly one family per program year
        periods = [r for r in rows if r["making_payment_id"] == pid]
        for y in (2023, 2024, 2025):
            hits = [
                r for r in periods if int(r["from_year"] or 0) <= y <= int(r["to_year"] or 9999)
            ]
            assert len(hits) == 1, (pid, y)


def _inputs(d, family_rows, nucc_rows):
    d.mkdir()
    fam = d / "fam.csv"
    with open(fam, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(build_ref.FAMILY_COLS)
        w.writerows(family_rows)
    nucc = d / "nucc.csv"
    nucc.write_text(NUCC_HEADER + "".join(f"{c},G,C,,D,,N,Individual\n" for c in nucc_rows))
    wh = d / "w.duckdb"
    con = duckdb.connect(str(wh))
    con.execute("CREATE SCHEMA bronze")
    for t in ("op_general", "op_research"):
        con.execute(
            f"CREATE TABLE bronze.{t} AS SELECT * FROM (VALUES ('1', '2024'), ('2', '2025'), "
            "('9', '2019')) v(applicable_manufacturer_or_applicable_gpo_making_payment_id, "
            "program_year)"
        )
    con.close()
    return fam, nucc, wh


def test_build_types_and_is_idempotent(tmp_path):
    fam, nucc, wh = _inputs(
        tmp_path / "in",
        [
            ["1", "Axonics, Inc.", "Axonics", "", "2023", "owner before"],
            ["1", "Axonics, Inc.", "Boston Scientific", "2024", "", "press release"],
            ["2", "X", "X", "", "", "s"],
        ],
        ["207K00000X", "193200000X"],
    )
    db = tmp_path / "ref.duckdb"
    for _ in range(2):
        assert build_ref.build(db, fam, nucc, wh, NUCC) == {
            "manufacturer_family": 3,
            "nucc_taxonomy": 2,
        }
    con = duckdb.connect(str(db), read_only=True)
    in_2025 = (
        "making_payment_id = '1' AND coalesce(from_year, 0) <= 2025 "
        "AND 2025 <= coalesce(to_year, 9999)"
    )
    assert con.execute(f"SELECT family FROM manufacturer_family WHERE {in_2025}").fetchone() == (
        "Boston Scientific",
    )
    con.close()


@pytest.mark.parametrize(
    ("family_rows", "nucc_rows", "match"),
    [
        ([["9", "Old", "Old", "", "", "s"]], ["207K00000X"], "not in bronze"),
        ([["1", "A", "", "", "", "s"]], ["207K00000X"], "NOT NULL|empty field"),
        (
            [["1", "A", "A", "", "", "s"], ["1", "A", "A", "", "", "s"]],
            ["207K00000X"],
            "one family",
        ),
        ([["1", "A", "A", "", "2023", "s"]], ["207K00000X"], "one family"),  # 2024-25 uncovered
        ([["1", "A", "A", "", "", "s"]], ["207K00000X", "207K00000X"], "PRIMARY KEY"),
        ([["1", "A", "A", "2019", "", "s"]], ["207K00000X"], "out-of-range year"),
    ],
)
def test_build_rejects_bad_input_and_keeps_old_tables(tmp_path, family_rows, nucc_rows, match):
    db = tmp_path / "ref.duckdb"
    good = _inputs(tmp_path / "good", [["1", "A", "A", "", "", "s"]], ["207K00000X"])
    build_ref.build(db, *good, NUCC)
    bad = _inputs(tmp_path / "bad", family_rows, nucc_rows)
    with pytest.raises(Exception, match=match):
        build_ref.build(db, *bad, NUCC)
    con = duckdb.connect(str(db), read_only=True)
    assert con.execute("SELECT family FROM manufacturer_family").fetchall() == [("A",)]
    con.close()
