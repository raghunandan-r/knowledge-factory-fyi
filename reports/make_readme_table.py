"""Render README.md's numbers from reports/results.json, between <!-- results:NAME --> markers.

    python -m reports.make_readme_table          # rewrite README.md
    python -m reports.make_readme_table --check  # exit 1 if README.md is out of date

Arms with no results yet render as "—". The factory row and column are the last approved
curator round (`factory` in results.json); round flips are against the previous approved round.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from typing import Any

from agents.harness import ROOT

README = ROOT / "README.md"
RESULTS = ROOT / "reports" / "results.json"
DASH = "—"

HEADLINE_ROWS = [
    ("raw", "**Raw** tables + CMS docs", "nobody"),
    (
        "starter",
        "**Starter** semantic layer (`starter-v1`)",
        "a separate agent that saw only CMS docs",
    ),
    ("factory", "**Factory** final round", "curator agent, I approved or rejected"),
]

# REPUB is left out: it was cut with one release loaded (PLAN.md §8, D3).
TRAPS = [
    ("GRAIN", "Counts rows instead of payments or distinct recipients"),
    ("WIDE", "Reads only product/specialty column 1 of 5–6"),
    ("RTYPE", "Mixes physicians, NPPs and teaching hospitals"),
    ("FILES", "Misses or double-counts across General/Research/Ownership"),
    ("ENTITY", "Splits one company or recipient across IDs and names; NPI instead of profile ID"),
    ("TIME", "Confuses program year with payment date"),
    ("SUPPR", "Treats Part D rows under 11 claims as absent or zero"),
]
HELD_OUT_TRAP = ("TAXON", "Matches specialty strings instead of taxonomy codes")
TRAP_ARMS = ["raw", "starter", "factory"]


def _pct(n: int, d: int) -> str:
    return f"{n}/{d} ({100 * n / d:.0f}%)" if d else DASH


def _usd(x: float | None) -> str:
    return DASH if x is None else f"${x:.3f}"


def _arm(res: dict[str, Any], arm: str) -> dict[str, Any]:
    name = res.get("factory") if arm == "factory" else arm
    return res["arms"].get(name, {}) if name else {}


def headline(res: dict[str, Any]) -> str:
    lines = [
        "| Context given to the agent | Built by | Held-out right | 95% CI | Right on every run | "
        "Wrong→right vs starter | Right→wrong vs starter | Analytics agent cost per query | "
        "Curator total, paid once |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for arm, label, built_by in HEADLINE_ROWS:
        h = _arm(res, arm).get("holdout")
        build_cost = DASH
        if arm == "factory" and res.get("rounds"):
            build_cost = _usd(res.get("curator_cost_usd"))
        if h is None:
            cells = [DASH] * 6
        else:
            if arm == "starter":
                w2r = r2w = "(baseline)"
            else:
                vs = h["vs_starter"]
                w2r, r2w = str(len(vs["wrong_to_right"])), str(len(vs["right_to_wrong"]))
            cells = [
                _pct(h["right"], h["questions"]),
                f"{h['ci95'][0]}–{h['ci95'][1]}",
                f"{h['right_every_run']}/{h['questions']}",
                w2r,
                r2w,
                DASH if h["cost_per_run_usd"] is None else f"${h['cost_per_run_usd']:.4f}",
            ]
        lines.append(f"| {label} | {built_by} | " + " | ".join(cells) + f" | {build_cost} |")
    return "\n".join(lines)


def rounds(res: dict[str, Any]) -> str:
    lines = [
        "| Round | Curator PR | Approved? | What changed | Dev right | Held-out right | "
        "Held-out wrong→right | Held-out right→wrong | Curator cost |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    s = res["arms"].get("starter")
    if s:
        dev, ho = s["dev"], s["holdout"]
        cells = [DASH] * 3 + [
            _pct(dev["right"], dev["questions"]),
            _pct(ho["right"], ho["questions"]),
        ]
        lines.append("| 0 (= starter) | " + " | ".join(cells + [DASH] * 3) + " |")
    else:
        lines.append("| 0 (= starter) | " + " | ".join([DASH] * 8) + " |")
    done = {r["round"]: r for r in res.get("rounds", [])}
    for n in sorted({1, 2, 3} | set(done)):
        r = done.get(n)
        if r is None:
            lines.append(f"| {n} | " + " | ".join([DASH] * 8) + " |")
            continue
        prs = ", ".join(f"`{p['name']}`" for p in r["prs"])
        ok = r["approved"]
        title = next((p["title"] for p in r["prs"] if p["name"] == ok), r["prs"][-1]["title"])
        a = res["arms"].get(ok, {}) if ok else {}
        vs = r.get("holdout_vs_previous")
        cells = [
            prs,
            f"yes (`{ok}`)" if ok else "no",
            title.replace("|", "/"),
            _pct(a["dev"]["right"], a["dev"]["questions"]) if a else DASH,
            _pct(a["holdout"]["right"], a["holdout"]["questions"]) if a else DASH,
            str(len(vs["wrong_to_right"])) if vs else DASH,
            str(len(vs["right_to_wrong"])) if vs else DASH,
            _usd(r["curator_cost_usd"]),
        ]
        lines.append(f"| {n} | " + " | ".join(cells) + " |")
    return "\n".join(lines)


def traps(res: dict[str, Any]) -> str:
    head = "| Trap | What goes wrong | " + " | ".join(a.capitalize() for a in TRAP_ARMS) + " |"
    lines = [head, "|---|---|" + "---|" * len(TRAP_ARMS)]

    def cell(arm: str, label: str) -> str:
        h = _arm(res, arm).get("holdout")
        return DASH if h is None else str(h["wrong_by_label"].get(label, 0))

    rows = [(f"`{t}`", t, d) for t, d in TRAPS]
    rows.append((f"`{HELD_OUT_TRAP[0]}` (held-out trap)", HELD_OUT_TRAP[0], HELD_OUT_TRAP[1]))
    rows.append(("Other / agent reasoning", "none", "Not one of the traps"))
    for name, label, desc in rows:
        lines.append(f"| {name} | {desc} | " + " | ".join(cell(a, label) for a in TRAP_ARMS) + " |")
    return "\n".join(lines)


def model(res: dict[str, Any]) -> str:
    return f"`{res['model']}`"


def summary(res: dict[str, Any]) -> str:
    """The result in sentences, for a reader who skips the tables."""
    raw, starter, fac = (_arm(res, a).get("holdout") for a in ("raw", "starter", "factory"))
    if not (raw and starter and fac):
        return "Results pending: run `make report`."
    prs = [p for r in res["rounds"] for p in r["prs"]]
    rejected = len(prs) - sum(1 for r in res["rounds"] if r["approved"])
    vs = fac["vs_starter"]
    return "\n".join(
        [
            f"- **No semantic layer** (raw tables plus CMS's documentation): "
            f"{raw['right']} of {raw['questions']} hold-out questions right.",
            f"- **An initial semantic layer:** {starter['right']} of {starter['questions']}.",
            f"- **The same layer after {len(res['rounds'])} factory rounds:** "
            f"{fac['right']} of {fac['questions']}. The factory fixed "
            f"{len(vs['wrong_to_right'])} hold-out questions and broke "
            f"{len(vs['right_to_wrong'])}.",
            f"- **What the upkeep cost:** ${res['curator_cost_usd']:.2f} of curator API spend "
            f"across {len(prs)} pull requests, {rejected} of them rejected. "
            "I approved or rejected each one and wrote none of them.",
        ]
    )


def _answer(run: dict[str, Any]) -> str:
    a = run["answer"]
    if isinstance(a, dict):
        a = ", ".join(
            f"{k.replace('_', ' ')} {v:,}" if isinstance(v, int) else f"{k} {v}"
            for k, v in a.items()
        )
    return f"{'✓' if run['correct'] else '✗'} {a}"


def example(res: dict[str, Any]) -> str:
    """One dev question: each run's answer on the starter and on the final factory layer."""
    ex, fac = res.get("example"), res.get("factory")
    if not ex or not {"starter", fac} <= set(ex["answers"]):
        return "Example pending: run `make report`."
    lines = [
        f"> {ex['question']}",
        "",
        "| Run | Initial layer answered | After the factory |",
        "|---|---|---|",
    ]
    for before, after in zip(ex["answers"]["starter"], ex["answers"][fac], strict=True):
        lines.append(f"| {before['run']} | {_answer(before)} | {_answer(after)} |")
    return "\n".join(lines)


BLOCKS = {
    "summary": summary,
    "example": example,
    "headline": headline,
    "rounds": rounds,
    "traps": traps,
    "model": model,
}


def render(readme: str, res: dict[str, Any]) -> str:
    for name, fn in BLOCKS.items():
        pat = re.compile(rf"(<!-- results:{name} -->)(.*?)(<!-- /results:{name} -->)", re.S)
        if not pat.search(readme):
            raise SystemExit(f"README.md has no <!-- results:{name} --> block")
        body = fn(res)
        sep = "" if name == "model" else "\n"
        readme = pat.sub(lambda m, b=body, s=sep: f"{m.group(1)}{s}{b}{s}{m.group(3)}", readme)
    return readme


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    res = json.loads(RESULTS.read_text())
    old = README.read_text()
    new = render(old, res)
    if args.check:
        if new != old:
            print("README.md is out of date: run make report", file=sys.stderr)
            return 1
        return 0
    README.write_text(new)
    print("rendered README.md from reports/results.json")
    return 0


if __name__ == "__main__":
    sys.exit(main())
