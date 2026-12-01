"""CI checks on a curator pull request (PLAN.md §3).

    python -m curator.guardrails data/curator/<round>     # exit 1 if the PR fails

Three kinds of check:
- `check_pr`: the PR's added lines and description must not contain a question ID, text from
  a held-out question, or a gold answer value. This reads gold, so it runs after the curator
  is done; its findings go to the reviewer, never back to the curator.
- `unsafe_files`: model SQL, macros and YAML must reach data only through dbt's ref() and
  source(). The build runs DuckDB with file access, so a model that called read_text() on
  eval/ could hand the curator gold SQL through its own table. Checked before every build.
- `scope_problems`: what config/curator.yml lets a round change (new models read only ref(),
  existing SQL and sources stay as they are, allowed materializations). Reads no gold, so it
  also runs before every build and the curator sees its findings. Round 1 (`factory_r1`)
  predates it and fails it.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from collections import Counter
from pathlib import Path
from typing import Any

QID = re.compile(r"\b(?:q\d{3}|t\d{2}[a-c])\b", re.IGNORECASE)
_FILE_FNS = r"\b(?:read_\w+|glob|sniff_csv|parquet_\w+|getenv)\s*\("
_DB_CMDS = r"^\s*(?:attach|detach|install|load|copy|export|import|pragma|set)\b"
_JINJA = r"\b(?:run_query|env_var|statement|load_result)\s*\(|\b(?:adapter|modules)\.\w"
_PATHS = r"\beval/|gold_sql|gold_results|\bdata/|\.\./|'/\w"
_UNSAFE = [  # (pattern, why, file suffixes it applies to; None = every file)
    (re.compile(_FILE_FNS, re.I), "reads files", None),
    (re.compile(_DB_CMDS, re.I | re.M), "runs a database command", {".sql"}),
    (re.compile(_JINJA, re.I), "runs Jinja side effects", None),
    (re.compile(_PATHS), "names a path", {".sql"}),
]
HELDOUT_NGRAM = 8  # words: long enough that ordinary descriptions don't collide
# Dev questions are checked closer, at submit time too: the curator sees them, so it can be told
# which phrase to reword. A run of words that several questions share is an eval-wide
# definition ("count each paying company as it reports itself"), not one question's wording.
DEV_NGRAM = 6
SHARED_BY = 3
_YEARS = range(2000, 2031)


def unsafe_files(root: Path, writable: list[str]) -> list[str]:
    out = []
    for top in writable:
        for p in sorted((root / top).rglob("*")) if (root / top).is_dir() else []:
            if not p.is_file():
                continue
            text = p.read_text(errors="replace")
            for pat, why, suffixes in _UNSAFE:
                if (suffixes is None or p.suffix in suffixes) and (m := pat.search(text)):
                    out.append(f"{p.relative_to(root)}: {why} ({m.group(0).strip()!r})")
    return out


_SOURCE = re.compile(r"\bsource\s*\(|\bbronze\"?\s*\.\s*\"?\w", re.I)  # bronze, either way
_SOURCES_YML = re.compile(r"^sources\s*:", re.M)
_MATERIALIZED = re.compile(r"""\bmaterialized\s*[=:]\s*['"]?(\w+)""", re.I)


def scope_problems(base: Path, head: Path, cfg: dict[str, Any]) -> list[str]:
    """Where the project at `head` leaves the scope config/curator.yml gives a round started
    from `base`. Compares whole files, so it doesn't depend on how a diff is cut."""
    from curator.loop import project_files

    new_models, a, b = cfg["new_models"], project_files(base), project_files(head)
    allowed = set(new_models["materializations"])
    out = []
    for rel in sorted(a.keys() | b.keys()):
        old = a[rel].read_text(errors="replace") if rel in a else None
        cur = b[rel].read_text(errors="replace") if rel in b else None
        if old == cur:
            continue
        if Path(rel).suffix == ".sql":
            if old is not None and cfg["existing_sql"] == "read_only":
                out.append(f"{rel}: {'deletes' if cur is None else 'changes'} existing SQL")
                continue
            if cur is None:
                continue
            if new_models["inputs"] == "ref_only" and (m := _SOURCE.search(cur)):
                out.append(f"{rel}: reads a source, not ref() ({m.group(0)!r})")
            added = cur
        elif Path(rel).suffix in (".yml", ".yaml"):
            if new_models["inputs"] == "ref_only" and any(
                t is not None and _SOURCES_YML.search(t) for t in (old, cur)
            ):
                out.append(f"{rel}: changes the declared sources")
            old_lines = set((old or "").splitlines())
            added = "\n".join(ln for ln in (cur or "").splitlines() if ln not in old_lines)
        else:
            continue
        for m in _MATERIALIZED.finditer(added):
            if m.group(1).lower() not in allowed:
                out.append(f"{rel}: materialized {m.group(1)!r}, allowed {sorted(allowed)}")
    return out


def added_text(diff: str) -> str:
    return "\n".join(
        ln[1:] for ln in diff.splitlines() if ln.startswith("+") and not ln.startswith("+++")
    )


def _words(s: str) -> list[str]:
    return re.findall(r"[a-z0-9]+", s.casefold())


def _ngrams(words: list[str], n: int) -> set[tuple[str, ...]]:
    return {tuple(words[i : i + n]) for i in range(len(words) - n + 1)}


_NUM = re.compile(r"(?<![\w.])-?\d{1,3}(?:,\d{3})+(?:\.\d+)?(?![\w])|(?<![\w.,])-?\d+(?:\.\d+)?")


def _numbers(text: str) -> set[float]:
    return {float(m.group(0).replace(",", "")) for m in _NUM.finditer(text)}


def _gold_leaves(v: Any) -> list[Any]:
    if isinstance(v, dict):
        return [x for w in v.values() for x in _gold_leaves(w)]
    if isinstance(v, list):
        return [x for w in v for x in _gold_leaves(w)]
    return [v]


def _number_hit(g: float, found: set[float]) -> bool:
    """A gold number as written, to the cent, or rounded to the dollar when it's large."""
    if float(g).is_integer():
        if abs(g) < 100 or int(g) in _YEARS:
            return False  # small counts and years are everywhere in ordinary text
        return g in found
    return any(abs(v - g) < 0.005 or (abs(g) >= 1000 and v == round(g)) for v in found)


def computed_values(text: str) -> list[str]:
    """Specific values a PR shouldn't state: any decimal, or a whole number of 1,000 or more
    that isn't a year. Evidence is "matched the source", not the totals, which for a dev
    question are its answer. Checked at submit time, without gold."""
    out = []
    for m in _NUM.finditer(text):
        v = float(m.group(0).replace(",", ""))
        if "." in m.group(0) or (abs(v) >= 1000 and int(v) not in _YEARS):
            out.append(m.group(0))
    return sorted(set(out))


def wording_exempt(questions: dict[str, dict[str, Any]], public: str) -> set[tuple[str, ...]]:
    """Word runs a PR may share with a dev question: CMS's own text and eval-wide definitions."""
    runs = (_ngrams(_words(q["question"]), DEV_NGRAM) for q in questions.values())
    counts = Counter(g for r in runs for g in r)
    return {g for g, n in counts.items() if n >= SHARED_BY} | _ngrams(_words(public), DEV_NGRAM)


def dev_wording(
    text: str, questions: dict[str, dict[str, Any]], exempt: set[tuple[str, ...]]
) -> list[str]:
    grams = _ngrams(_words(text), DEV_NGRAM) - exempt
    out = []
    for qid, q in sorted(questions.items()):
        if q.get("split") == "dev" and (hit := _ngrams(_words(q["question"]), DEV_NGRAM) & grams):
            out.append(f"wording of dev question {qid}: {' '.join(sorted(hit)[0])!r}")
    return out


def check_pr(
    diff: str,
    description: str,
    questions: dict[str, dict[str, Any]],
    gold: dict[str, Any],
    public_text: str = "",
) -> list[str]:
    """Problems with a curator PR; empty if it passes. Held-out wording that also appears in
    `public_text` (CMS's docs, the base project) is CMS's, such as a category label, and
    doesn't count."""
    from eval.grader import norm_str

    text = added_text(diff) + "\n" + description
    problems = [f"question ID {m.group(0)!r}" for m in QID.finditer(text)]
    grams = _ngrams(_words(text), HELDOUT_NGRAM) - _ngrams(_words(public_text), HELDOUT_NGRAM)
    for q in questions.values():
        if q.get("split") == "holdout":
            hit = _ngrams(_words(q["question"]), HELDOUT_NGRAM) & grams
            if hit:
                problems.append(f"held-out question text: {' '.join(sorted(hit)[0])!r}")
    problems += dev_wording(text, questions, wording_exempt(questions, public_text))
    found, norm = _numbers(text), f" {norm_str(text)} "
    for qid, answer in sorted(gold.items()):
        for leaf in _gold_leaves(answer):
            if isinstance(leaf, bool) or leaf is None:
                continue
            if isinstance(leaf, int | float):
                if _number_hit(float(leaf), found):
                    problems.append(f"gold answer value of {qid}")
            elif len(n := norm_str(leaf)) >= 6 and f" {n} " in norm:
                problems.append(f"gold answer name of {qid}")
    return sorted(set(problems))


def load_all_gold(questions: dict[str, dict[str, Any]]) -> dict[str, Any]:
    from eval.grader import load_gold

    out = {}
    for qid in questions:
        try:
            out[qid] = load_gold(qid)["answer"]
        except (FileNotFoundError, ValueError):
            continue  # no gold SQL yet, or stale: nothing to match against
    return out


# Category labels CMS publishes as data values; held-out questions quote some of them.
CMS_LABELS = {
    "op_general": ["nature_of_payment_or_transfer_of_value", "form_of_payment_or_transfer_of_value",
                   "covered_recipient_type"],
    "op_research": ["form_of_payment_or_transfer_of_value", "covered_recipient_type"],
}  # fmt: skip


def public_text(docs_dir: Path, base_project: Path, warehouse: Path | None = None) -> str:
    from curator.loop import project_files

    yml = [f for k, f in project_files(base_project).items() if f.suffix in (".yml", ".yaml")]
    files = [*sorted(docs_dir.glob("*.md")), *yml]
    parts = [p.read_text(errors="replace") for p in files]
    if warehouse is not None:
        import duckdb

        con = duckdb.connect(str(warehouse), read_only=True)
        try:
            for table, cols in CMS_LABELS.items():
                for c in cols:
                    rows = con.execute(f"SELECT DISTINCT {c} FROM bronze.{table}").fetchall()
                    parts += [str(r[0]) for r in rows if r[0]]
        finally:
            con.close()
    return "\n".join(parts)


def check_round(out_dir: Path, base_project: Path) -> list[str]:
    from agents.harness import _path
    from agents.pilot import load_questions
    from curator.loop import load_curator_config

    questions = load_questions()
    diff = (out_dir / "pr.diff").read_text()
    description = (out_dir / "pr.md").read_text()
    cfg = load_curator_config()
    public = public_text(_path(cfg, "docs"), base_project, _path(cfg, "warehouse"))
    problems = check_pr(diff, description, questions, load_all_gold(questions), public)
    return problems + scope_problems(base_project, out_dir / "dbt", cfg)


def main(argv: list[str] | None = None) -> int:
    from curator.loop import base_project, load_curator_config

    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("round_dir", help="data/curator/<round>")
    ap.add_argument("--base", default="starter", help="the layer the round started from")
    args = ap.parse_args(argv)
    problems = check_round(Path(args.round_dir), base_project(load_curator_config(), args.base))
    print(json.dumps({"passed": not problems, "problems": problems}, indent=1))
    return 1 if problems else 0


if __name__ == "__main__":
    sys.exit(main())
