"""Expand eval/templates.yaml into held-out questions and their gold SQL.

Each params entry of template tNN becomes question tNNa, tNNb, ... (in list order) in
eval/questions/templated.yaml, with gold SQL in eval/gold_sql/<id>.sql. Output is a pure
function of templates.yaml, so `--check` (and tests/test_templates.py) can tell whether the
generated files are stale.

Usage: uv run python -m eval.expand_templates [--check]
"""

from __future__ import annotations

import argparse
import re
import string
import sys
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parent.parent
TEMPLATES = ROOT / "eval" / "templates.yaml"
QUESTIONS_OUT = ROOT / "eval" / "questions" / "templated.yaml"
GOLD_SQL_DIR = ROOT / "eval" / "gold_sql"
PLACEHOLDER = re.compile(r"\{(\w+)\}")
GENERATED_SQL = re.compile(r"^t\d+[a-z]\.sql$")
HEADER = (
    "# Generated from eval/templates.yaml by make templates; don't edit.\n"
    "# One held-out question per template parameter (template: tNN).\n"
)


def _literal(v: Any) -> str:
    if isinstance(v, list):
        return ", ".join("'" + str(x).replace("'", "''") + "'" for x in v)
    return str(v)


def render(text: str, params: dict[str, Any], used: set[str]) -> str:
    def sub(m: re.Match[str]) -> str:
        key = m.group(1)
        if key not in params:
            raise KeyError(f"placeholder {{{key}}} has no parameter")
        used.add(key)
        return _literal(params[key])

    return PLACEHOLDER.sub(sub, text)


def _text(text: str, params: dict[str, Any], used: set[str]) -> str:
    """Rendered prose on one line: a multi-line parameter doesn't break the sentence."""
    return " ".join(render(text, params, used).split())


def expand(templates: list[dict[str, Any]]) -> tuple[list[dict[str, Any]], dict[str, str]]:
    """(questions, {question id: gold SQL}) for every template parameter."""
    questions: list[dict[str, Any]] = []
    sql: dict[str, str] = {}
    for t in templates:
        tid = t["id"]
        if len(t["params"]) > len(string.ascii_lowercase):
            raise ValueError(f"{tid}: more than 26 parameter sets")
        for letter, params in zip(string.ascii_lowercase, t["params"], strict=False):
            qid, used = f"{tid}{letter}", set()
            questions.append(
                {
                    "id": qid,
                    "template": tid,
                    "split": "holdout",
                    "persona": t["persona"],
                    "difficulty": t["difficulty"],
                    "traps": list(t["traps"]),
                    "question": _text(t["question"], params, used),
                    "answer": dict(t["answer"]),  # a copy, so YAML writes no anchors
                    "expert_note": _text(t["expert_note"], params, used),
                    "sources": [render(s, params, used) for s in t["sources"]],
                }
            )
            sql[qid] = (
                f"-- Generated from eval/templates.yaml ({tid}) by make templates; don't edit.\n"
                + render(t["sql"], params, used)
            )
            if unused := set(params) - used:
                raise ValueError(f"{qid}: parameters never used: {sorted(unused)}")
    return questions, sql


def questions_yaml(questions: list[dict[str, Any]]) -> str:
    body = yaml.safe_dump(
        {"questions": questions},
        sort_keys=False,
        allow_unicode=True,
        width=100,
        default_flow_style=None,  # leaf lists and shapes inline, as in draft.yaml
    )
    return HEADER + "\n" + body


def load_templates(path: Path = TEMPLATES) -> list[dict[str, Any]]:
    return yaml.safe_load(path.read_text())["templates"]


def outputs(path: Path = TEMPLATES) -> dict[Path, str]:
    """Every generated file and its content."""
    questions, sql = expand(load_templates(path))
    out = {QUESTIONS_OUT: questions_yaml(questions)}
    out |= {GOLD_SQL_DIR / f"{qid}.sql": text for qid, text in sql.items()}
    return out


def stale_files(expected: dict[Path, str]) -> list[Path]:
    """Generated SQL files no template produces any more."""
    return sorted(
        p for p in GOLD_SQL_DIR.glob("t*.sql") if GENERATED_SQL.match(p.name) and p not in expected
    )


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Expand eval/templates.yaml.")
    ap.add_argument("--check", action="store_true", help="exit 1 if generated files are stale")
    args = ap.parse_args(argv)
    expected = outputs()
    changed = [p for p, text in expected.items() if not p.exists() or p.read_text() != text]
    extra = stale_files(expected)
    if args.check:
        for p in changed + extra:
            print(f"stale: {p.relative_to(ROOT)}")
        return 1 if changed or extra else 0
    for p in changed:
        p.write_text(expected[p])
    for p in extra:
        p.unlink()
    n = len(expected) - 1
    print(f"{n} questions; wrote {len(changed)} files, removed {len(extra)}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
