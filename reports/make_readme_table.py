"""Render README.md's tables from reports/results.json, between <!-- results:NAME --> markers.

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
        "me, week-one effort, from CMS docs only",
    ),
    ("factory", "**Factory** final round", "curator agent, I approved or rejected"),
]
BUILD_COST = {"raw": DASH, "starter": f"{DASH} hours"}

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
        "| Context given to the agent | Built by | Held-out right | 95% CI | Wrong→right vs "
        "starter | Right→wrong vs starter | Cost / correct answer | Build cost |",
        "|---|---|---|---|---|---|---|---|",
    ]
    for arm, label, built_by in HEADLINE_ROWS:
        h = _arm(res, arm).get("holdout")
        build_cost = BUILD_COST.get(arm, f"{DASH} hours")
        if arm == "factory":
            spent = res.get("curator_cost_usd")
            build_cost = f"{_usd(spent) if res.get('rounds') else DASH} curator"
        if h is None:
            cells = [DASH] * 5
        else:
            if arm == "starter":
                w2r = r2w = "(baseline)"
            else:
                vs = h["vs_starter"]
                w2r, r2w = str(len(vs["wrong_to_right"])), str(len(vs["right_to_wrong"]))
            cells = [
                _pct(h["right"], h["questions"]),
                f"{h['ci95'][0]}–{h['ci95'][1]}",
                w2r,
                r2w,
                _usd(h["cost_per_correct_run_usd"]),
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


BLOCKS = {"headline": headline, "rounds": rounds, "traps": traps, "model": model}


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
