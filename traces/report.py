"""reports/memory.json: the memory experiment's numbers (plan2.md), one section per script.

Kept apart from reports/results.json until the results are reviewed, so `make report`, the
README and docs/index.html don't change. Every number comes from a script; none is typed.
"""

from __future__ import annotations

import datetime as dt
import json
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
OUT = ROOT / "reports" / "memory.json"


def update(section: str, data: Any, path: Path = OUT) -> None:
    doc = json.loads(path.read_text()) if path.exists() else {}
    doc[section] = {"generated_at": dt.datetime.now(dt.UTC).isoformat(), **data}
    path.write_text(json.dumps(dict(sorted(doc.items())), indent=1, default=str) + "\n")
