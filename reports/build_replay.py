"""Cut the worked example's replay out of the gitignored traces into reports/replay.json.

    python -m reports.build_replay

The web page steps through one dev question (EXAMPLE in reports/build_results.py): the agent's
tool calls on the starter, the curator's on the round that fixed it, and the agent's again on
that round's layer. PICKS names which calls; this module copies them, shortened, and adds
nothing of its own. Run it once per change of PICKS, on a machine that has data/runs and
data/curator, and commit the result: the page build reads only the committed file.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

from agents.harness import ROOT
from reports.build_results import EXAMPLE

OUT = ROOT / "reports" / "replay.json"
RUNS = ROOT / "data" / "runs" / "baseline-v1"
CURATOR = ROOT / "data" / "curator"
BEFORE = ("starter", 2)  # the run that saw a product named twice on one record, and flagged it
FIX = "factory_r1"
AFTER = (FIX, 1)
# key: (source, turn, tool, which call of that tool in the turn, text the shown input starts at)
PICKS: dict[str, tuple[str, int, str, int, str]] = {
    "look": ("before", 8, "sql", 0, ""),
    "guess": ("before", 12, "sql", 1, ""),
    "flag": ("before", 21, "flag_gap", 0, ""),
    "submit": ("before", 22, "submit_answer", 0, ""),
    "find": ("curator", 36, "sql", 0, ""),
    "write": ("curator", 54, "edit_file", 0, "  - name: general_payment_multiproduct_records"),
    "refused": ("curator", 90, "submit_change", 0, ""),
    "read": ("after", 2, "explain_metric", 0, ""),
    "query": ("after", 3, "query_metrics", 0, ""),
    "answer": ("after", 5, "submit_answer", 0, ""),
}
MAX_CHARS, MAX_LINES = 700, 14


def clip(text: str, chars: int = MAX_CHARS, lines: int = MAX_LINES) -> str:
    kept = text.strip().splitlines()[:lines]
    out = "\n".join(kept)[:chars].rstrip()
    return out if out == text.strip() else out + " …"


def events(path: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in path.read_text().splitlines()]


def said(evs: list[dict[str, Any]], turn: int) -> str:
    for e in evs:
        if e.get("type") == "response" and e["turn"] == turn:
            return " ".join(
                c["text"].strip() for c in e["message"]["content"] if c.get("type") == "text"
            )
    return ""


def pick(
    evs: list[dict[str, Any]], turn: int, tool: str, nth: int, start: str = ""
) -> dict[str, Any]:
    calls = [e for e in evs if e.get("type") == "tool" and e["turn"] == turn and e["name"] == tool]
    e = calls[nth]
    inp = e["input"]
    out: dict[str, Any] = {"turn": turn, "tool": tool, "says": clip(said(evs, turn), 300, 3)}
    if tool == "sql":
        out["input"] = clip(inp["query"])
    elif tool in ("write_file", "edit_file"):
        text = inp.get("content", inp.get("new", ""))
        text = text[text.index(start) :]
        if start:  # stop before the next item at the same indent, so one YAML entry shows
            item = start[: len(start) - len(start.lstrip())] + "- "
            end = text.find("\n" + item, 1)
            text = text if end < 0 else text[:end]
        out["path"], out["input"] = inp["path"], clip(text)
    elif tool == "flag_gap":
        out["input"] = inp["what_was_missing"]
    elif tool == "submit_answer":
        out["answer"], out["input"] = inp["answer"], clip(inp.get("notes", ""), 320, 4)
    elif tool == "submit_change":
        out["input"] = clip(inp.get("title", ""))
    else:
        out["input"] = clip(json.dumps(inp))
    result = e["output"] if isinstance(e["output"], str) else json.dumps(e["output"])
    out["output"] = clip(result, 420, 6)
    return out


def counts(evs: list[dict[str, Any]]) -> dict[str, int]:
    tools = [e for e in evs if e.get("type") == "tool"]
    return {"turns": max(e["turn"] for e in tools), "tool_calls": len(tools)}


def build() -> dict[str, Any]:
    src = {
        "before": events(RUNS / BEFORE[0] / f"run{BEFORE[1]}" / f"{EXAMPLE}.jsonl"),
        "curator": events(CURATOR / FIX / "transcript.jsonl"),
        "after": events(RUNS / AFTER[0] / f"run{AFTER[1]}" / f"{EXAMPLE}.jsonl"),
    }
    submits = [
        e for e in src["curator"] if e.get("type") == "tool" and e["name"] == "submit_change"
    ]
    return {
        "question_id": EXAMPLE,
        "before": {"arm": BEFORE[0], "run": BEFORE[1]} | counts(src["before"]),
        "after": {"arm": AFTER[0], "run": AFTER[1]} | counts(src["after"]),
        "curator": {
            "pr": FIX,
            "submits_refused": sum(1 for e in submits if e["output"].startswith("Not submitted")),
        }
        | counts(src["curator"]),
        "steps": {
            k: {"source": s} | pick(src[s], t, tool, n, start)
            for k, (s, t, tool, n, start) in PICKS.items()
        },
    }


def main() -> int:
    OUT.write_text(json.dumps(build(), indent=1) + "\n")
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
