"""The eval freeze: hashes of every file the eval-v1 claim depends on.

    python -m eval.manifest          # write eval/MANIFEST.sha256 (once, at the freeze)
    python -m eval.manifest --check  # exit 1 if a frozen file changed, appeared or vanished

The format is `shasum -a 256` output, so `shasum -a 256 -c eval/MANIFEST.sha256` also checks it.
The bronze pin is frozen too: gold answers mean nothing on other data.
"""

from __future__ import annotations

import argparse
import hashlib
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "eval" / "MANIFEST.sha256"
FROZEN = [
    "eval/questions/*.yaml",
    "eval/gold_sql/*.sql",
    "eval/templates.yaml",
    "eval/bronze_pin.json",
    "ref/manufacturer_family.csv",
]


def frozen_files(root: Path = ROOT) -> list[str]:
    return sorted({p.relative_to(root).as_posix() for g in FROZEN for p in root.glob(g)})


def render(root: Path = ROOT) -> str:
    lines = [
        f"{hashlib.sha256((root / f).read_bytes()).hexdigest()}  {f}" for f in frozen_files(root)
    ]
    return "\n".join(lines) + "\n"


def check(root: Path = ROOT, manifest: Path | None = None) -> list[str]:
    """Differences between the manifest and the files now; empty if nothing changed."""
    manifest = manifest or root / MANIFEST.relative_to(ROOT)
    want = dict(reversed(ln.split("  ", 1)) for ln in manifest.read_text().splitlines() if ln)
    have = dict(reversed(ln.split("  ", 1)) for ln in render(root).splitlines())
    out = [f"changed: {f}" for f in sorted(want.keys() & have.keys()) if want[f] != have[f]]
    out += [f"missing: {f}" for f in sorted(want.keys() - have.keys())]
    out += [f"not in manifest: {f}" for f in sorted(have.keys() - want.keys())]
    return out


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true", help="compare instead of writing")
    args = ap.parse_args(argv)
    if args.check:
        problems = check()
        print("\n".join(problems) or f"{MANIFEST.relative_to(ROOT)}: all files match")
        return 1 if problems else 0
    MANIFEST.write_text(render())
    print(f"wrote {MANIFEST.relative_to(ROOT)} ({len(frozen_files())} files)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
