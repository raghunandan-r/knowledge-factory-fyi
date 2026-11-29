"""Build data/ref.duckdb: reference tables every agent arm gets.

- manufacturer_family, from the hand-authored ref/manufacturer_family.csv. One row per
  Open Payments making-payment ID and ownership period. Coverage: (a) every ID with
  >= $1,000,000 combined general + research payments in PY2023-2025; (b) for every family
  with 2+ IDs, every other ID in bronze that belongs to it, whatever its size.
  An ID counts in a family for program year Y when from_year <= Y <= to_year (blank =
  open-ended): the family it belonged to on December 31 of Y. So a company acquired in
  April 2025 counts in its new family for PY2025 and in its old one for PY2023-2024. Every
  ID has exactly one family in each of PY2023-2025. Private-equity and investment-firm
  owners are not families: the operating company is. An ID whose parent could not be
  confirmed is its own family, with "unverified" in source.
- nucc_taxonomy, the NUCC Health Care Provider Taxonomy code set (config/sources.yml
  `ref:`), downloaded to data/raw/nucc/.

Both tables are rebuilt in one transaction and validated before commit.

Usage: uv run python -m ingest.build_ref
"""

from __future__ import annotations

import sys
from pathlib import Path

import duckdb

from ingest.common import ROOT, download, http_client, load_config, path

FAMILY_COLS = [
    "making_payment_id", "making_payment_name", "family", "from_year", "to_year", "source",
]  # fmt: skip
NUCC_COLS = [
    "code",
    "grouping",
    "classification",
    "specialization",
    "definition",
    "notes",
    "display_name",
    "section",
]
PY = ("2023", "2024", "2025")


def build(ref_db: Path, family_csv: Path, nucc_csv: Path, warehouse: Path, nucc: dict) -> dict:
    """Replace both tables in ref_db; roll back if any check fails. Returns row counts."""
    ref_db.parent.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(ref_db))
    try:
        con.execute("ATTACH ? AS wh (READ_ONLY)", [str(warehouse)])
        con.execute("BEGIN TRANSACTION")
        try:
            _load_family(con, family_csv)
            _load_nucc(con, nucc_csv, nucc)
            counts = _validate(con)
            con.execute("COMMIT")
        except Exception:
            con.execute("ROLLBACK")
            raise
    finally:
        con.close()
    return counts


def _load_family(con, csv: Path) -> None:
    src = "read_csv(?, header = true, all_varchar = true, strict_mode = true)"
    cols = list(con.sql(f"SELECT * FROM {src} LIMIT 0", params=[str(csv)]).columns)
    if cols != FAMILY_COLS:
        raise ValueError(f"{csv.name}: columns {cols} != {FAMILY_COLS}")
    con.execute(
        "CREATE OR REPLACE TABLE main.manufacturer_family ("
        "making_payment_id VARCHAR NOT NULL, making_payment_name VARCHAR NOT NULL, "
        "family VARCHAR NOT NULL, from_year INTEGER, to_year INTEGER, source VARCHAR NOT NULL)"
    )
    con.execute(
        "INSERT INTO main.manufacturer_family SELECT trim(making_payment_id), "
        "trim(making_payment_name), trim(family), CAST(nullif(trim(from_year), '') AS INTEGER), "
        f"CAST(nullif(trim(to_year), '') AS INTEGER), trim(source) FROM {src}",
        [str(csv)],
    )
    con.execute(
        "COMMENT ON TABLE main.manufacturer_family IS 'Open Payments making-payment ID -> "
        "corporate family by program year: the ID counts in family for program year Y when "
        "coalesce(from_year, 0) <= Y <= coalesce(to_year, 9999), i.e. its owner on December 31 "
        "of Y. Hand-authored: ref/manufacturer_family.csv'"
    )


def _load_nucc(con, csv: Path, nucc: dict) -> None:
    src = "read_csv(?, header = true, all_varchar = true, normalize_names = true)"
    cols = list(con.sql(f"SELECT * FROM {src} LIMIT 0", params=[str(csv)]).columns)
    if cols != NUCC_COLS:
        raise ValueError(f"{csv.name}: columns {cols} != {NUCC_COLS}")
    col_defs = ", ".join(f"{c} VARCHAR" for c in NUCC_COLS)
    con.execute(f"CREATE OR REPLACE TABLE main.nucc_taxonomy ({col_defs}, PRIMARY KEY (code))")
    con.execute(f"INSERT INTO main.nucc_taxonomy SELECT * FROM {src}", [str(csv)])
    note = f"NUCC Health Care Provider Taxonomy v{nucc['version']} ({nucc['url']})"
    con.execute(f"COMMENT ON TABLE main.nucc_taxonomy IS '{note.replace(chr(39), '')}'")


def _validate(con) -> dict:
    """PRIMARY KEY/NOT NULL already enforce uniqueness and presence; check the rest."""
    bad = con.execute(
        "SELECT making_payment_id FROM main.manufacturer_family "
        "WHERE family = '' OR making_payment_name = '' OR source = '' "
        "OR from_year NOT BETWEEN 2023 AND 2025 OR to_year NOT BETWEEN 2023 AND 2025 "
        "OR from_year > to_year"
    ).fetchall()
    if bad:
        raise ValueError(f"manufacturer_family: empty field or out-of-range year: {bad[:10]}")
    gaps = con.execute(
        "SELECT i.making_payment_id, y, count(f.family) AS n "
        "FROM (SELECT DISTINCT making_payment_id FROM main.manufacturer_family) i "
        f"CROSS JOIN (SELECT unnest([{', '.join(PY)}]) AS y) "
        "LEFT JOIN main.manufacturer_family f ON f.making_payment_id = i.making_payment_id "
        "AND coalesce(f.from_year, 0) <= y AND y <= coalesce(f.to_year, 9999) "
        "GROUP BY ALL HAVING n <> 1"
    ).fetchall()
    if gaps:
        raise ValueError(
            f"manufacturer_family: not exactly one family per ID and year: {gaps[:10]}"
        )
    pid = "applicable_manufacturer_or_applicable_gpo_making_payment_id"
    years = ", ".join(f"'{y}'" for y in PY)
    missing = con.execute(
        "SELECT making_payment_id FROM main.manufacturer_family EXCEPT ("
        f"SELECT {pid} FROM wh.bronze.op_general WHERE program_year IN ({years}) UNION "
        f"SELECT {pid} FROM wh.bronze.op_research WHERE program_year IN ({years}))"
    ).fetchall()
    if missing:
        raise ValueError(f"manufacturer_family: IDs not in bronze PY2023-25: {missing[:10]}")
    if con.execute("SELECT count(*) FROM main.nucc_taxonomy WHERE code = ''").fetchone()[0]:
        raise ValueError("nucc_taxonomy: empty code")
    return {
        t: con.execute(f"SELECT count(*) FROM main.{t}").fetchone()[0]
        for t in ("manufacturer_family", "nucc_taxonomy")
    }


def main(argv: list[str] | None = None) -> int:
    cfg = load_config()
    ref = cfg["ref"]
    nucc = ref["nucc_taxonomy"]
    dest = path(cfg, "raw_dir") / "nucc" / Path(nucc["url"]).name
    with http_client(cfg) as client:
        download(client, nucc["url"], dest, cfg["http"]["retries"])
    counts = build(
        ROOT / ref["db"],
        ROOT / ref["manufacturer_family_csv"],
        dest,
        path(cfg, "warehouse"),
        nucc,
    )
    for t, n in counts.items():
        print(f"  {t}: {n} rows")
    return 0


if __name__ == "__main__":
    sys.exit(main())
