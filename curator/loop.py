"""The curator: one tool loop that turns dev failures into a semantic-layer pull request.

    python -m curator.loop --round probe_r1 --base starter [--pilot curator/probe.yaml] [--dry-run]

1. Copies the base layer's dbt project (`dbt/` for the starter, else data/curator/<base>/dbt)
   to data/curator/<round>/dbt.
2. Gives the curator model (config/agent.yml's model, config/curator.yml's prompt) the base
   arm's dev runs from the pilot: right or wrong per run, answers, notes, flags, traces on
   request, and the reviewer correction of each question wrong in most runs.
3. The curator edits models/macros/seeds, builds the layer into data/layers/<round>.duckdb
   (dbt build incl. reconciliation, mf validate-configs, manifest snapshot) and submits.
4. Writes the PR to data/curator/<round>/ (pr.md, pr.diff, transcript.jsonl, result.json) and
   runs curator.guardrails on it. Then `make pilot ARM=<round>` reruns dev on the new layer.

What the curator never gets (PLAN.md §3): gold SQL or answers, expert notes, traps, or any
held-out question. Right/wrong is computed here from gold and only the boolean is passed on.
"""

from __future__ import annotations

import argparse
import datetime as dt
import difflib
import json
import os
import re
import shutil
import subprocess
import sys
import time
from pathlib import Path
from typing import Any

import yaml

from agents.harness import (
    ROOT,
    USAGE_KEYS,
    LayerArm,
    Trace,
    _duckdb_settings,
    _jsonable,
    _path,
    cost_usd,
    limits_from,
    load_config,
    load_pricing,
)
from agents.pilot import _right, all_records, load_pilot, load_questions, resolve_pilot_id
from agents.tools import DocsTool, SqlTool, ToolError, clip
from curator import guardrails

CURATOR_CONFIG = ROOT / "config" / "curator.yml"
PROBE_PATH = ROOT / "curator" / "probe.yaml"
_SKIP = {"target", "logs", "__pycache__", ".user.yml"}  # build output, not the project
_SPIN = "⠋⠙⠹⠸⠼⠴⠦⠧⠇⠏"  # mf's progress spinner lines
_SUFFIXES = {".sql", ".yml", ".yaml", ".csv", ".md"}  # no .py: a dbt Python model runs code


def load_curator_config(path: Path = CURATOR_CONFIG) -> dict[str, Any]:
    """The agents' model, API, provider, paths and limits, with the curator's own settings."""
    cur = yaml.safe_load(path.read_text())
    # A typo here would silently turn the scope check off.
    if cur["new_models"]["inputs"] not in ("ref_only", "any"):
        raise ValueError(f"new_models.inputs must be ref_only or any, not {cur['new_models']}")
    if cur["existing_sql"] not in ("read_only", "writable"):
        raise ValueError(f"existing_sql must be read_only or writable, not {cur['existing_sql']}")
    cfg = {**load_config(), **cur}
    cfg["system_prompt"] = (
        cur["system_prompt"]
        .replace("{max_turns}", str(cur["max_turns"]))
        .replace("{writable}", ", ".join(f"{w}/" for w in cur["writable"]))
    )
    return cfg


def round_dir(cfg: dict[str, Any], name: str) -> Path:
    return _path(cfg, "layers").parent / "curator" / name


def base_project(cfg: dict[str, Any], base: str) -> Path:
    return ROOT / "dbt" if base == "starter" else round_dir(cfg, base) / "dbt"


# ── the project copy and its diff ────────────────────────────────────────────


def project_files(root: Path) -> dict[str, Path]:
    return {
        p.relative_to(root).as_posix(): p
        for p in sorted(root.rglob("*"))
        if p.is_file() and not _SKIP & set(p.relative_to(root).parts)
    }


def _lines(p: Path | None) -> list[str]:
    if p is None:
        return []
    return [ln if ln.endswith("\n") else ln + "\n" for ln in p.read_text().splitlines(True)]


def pr_diff(base: Path, head: Path) -> str:
    a, b = project_files(base), project_files(head)
    out: list[str] = []
    for rel in sorted(a.keys() | b.keys()):
        out += difflib.unified_diff(
            _lines(a.get(rel)),
            _lines(b.get(rel)),
            f"a/dbt/{rel}" if rel in a else "/dev/null",
            f"b/dbt/{rel}" if rel in b else "/dev/null",
        )
    return "".join(out)


# ── what the curator is told ─────────────────────────────────────────────────


def _cut(s: Any, n: int) -> str:
    s = s if isinstance(s, str) else json.dumps(s, default=str)
    return s if len(s) <= n else s[:n] + f"… [{len(s) - n} more chars]"


def graded_runs(
    cfg: dict[str, Any], pilot_id: str, arm: str, qids: list[str], questions: dict
) -> dict[str, list[dict[str, Any]]]:
    """The arm's finished runs per question, each with `correct` from the grader."""
    from eval.grader import grade, load_gold

    not_dev = [q for q in qids if questions[q].get("split") != "dev"]
    if not_dev:
        raise ValueError(f"the curator sees dev questions only, not {not_dev}")
    out: dict[str, list[dict[str, Any]]] = {q: [] for q in qids}
    for r in all_records(cfg, pilot_id):
        q = questions.get(r["question_id"])
        if r["arm"] != arm or r["question_id"] not in out or r["stop_reason"] == "error":
            continue
        verdict = grade(r["answer"], load_gold(q["id"])["answer"], q["answer"], q.get("tolerance"))
        out[q["id"]].append({**r, "correct": bool(verdict["correct"])})
    for rs in out.values():
        rs.sort(key=lambda r: r["run"])
    return out


def packet(runs: dict[str, list[dict[str, Any]]], questions: dict, base: str) -> str:
    """The curator's first message. Only question text, run records and corrections."""
    wrong = [q for q, rs in runs.items() if rs and not _right([r["correct"] for r in rs])]
    lines = [
        f"# Dev runs on the current layer (`{base}`)",
        "",
        "Each question was answered by an analyst agent several times on the current layer. "
        "A question is wrong when most of its runs are wrong.",
        "",
        "| question | right runs | status | question text |",
        "|---|---|---|---|",
    ]
    for qid, rs in runs.items():
        if not rs:
            continue
        n = sum(r["correct"] for r in rs)
        status = "WRONG" if qid in wrong else "right"
        text = " ".join(questions[qid]["question"].split())
        lines.append(f"| {qid} | {n}/{len(rs)} | {status} | {_cut(text, 240)} |")
    lines += ["", f"# The {len(wrong)} wrong questions", ""]
    for qid in wrong:
        q = questions[qid]
        shape = yaml.safe_dump(q["answer"], default_flow_style=True, sort_keys=False).strip()
        lines += [
            f"## {qid}",
            f"Question: {' '.join(q['question'].split())}",
            f"Answer shape: {shape}",
            f"Reviewer correction: {' '.join(q['correction'].split())}",
            "Runs:",
        ]
        for r in runs[qid]:
            lines.append(
                f"- run {r['run']}: {'right' if r['correct'] else 'WRONG'}, stopped "
                f"{r['stop_reason']} after {r['turns']} turns. Answer: {_cut(r['answer'], 1500)}"
            )
            if r.get("notes"):
                lines.append(f"  Notes: {_cut(' '.join(r['notes'].split()), 1500)}")
            for f in r["flags"]:
                lines.append(
                    f"  Flag: {_cut(f.get('what_was_missing'), 800)} "
                    f"Evidence: {_cut(f.get('evidence'), 800)}"
                )
        lines.append("")
    lines += [
        "Read any run's full trace with read_trace(question_id, run). Start by finding out why "
        "the wrong questions went wrong, then change the layer.",
    ]
    return "\n".join(lines)


def revision_note(previous_pr: str, review: str) -> str:
    return (
        "\n\n# Review of your previous pull request: changes requested\n\n"
        "Your project already contains the change you submitted (below), and `candidate` is "
        "empty until you build. Address every point of the review, rebuild, and submit the whole "
        "change again: the description covers the full change, not only the fixes.\n\n"
        f"## Your previous pull request\n\n{previous_pr.strip()}\n\n## Review\n\n{review.strip()}\n"
    )


def condense_trace(path: Path) -> str:
    """An analyst run as the curator reads it: the question, reasoning, tool calls, results."""
    out: list[str] = []
    for line in path.read_text().splitlines():
        d = json.loads(line)
        kind, turn = d["type"], d.get("turn")
        if kind == "request" and turn == 1:
            for m in d["new_messages"]:
                if m["role"] == "user" and isinstance(m["content"], str):
                    out.append(f"[prompt] {m['content']}")
        elif kind == "response":
            for b in d["message"].get("content", []):
                if b["type"] == "text" and b.get("text", "").strip():
                    out.append(f"[turn {turn} analyst] {_cut(b['text'], 2000)}")
                elif b["type"] == "thinking" and b.get("thinking", "").strip():
                    out.append(f"[turn {turn} thinking] {_cut(b['thinking'], 1000)}")
        elif kind == "tool":
            err = "ERROR " if d.get("is_error") else ""
            out.append(f"[turn {turn} {d['name']}] {_cut(d['input'], 2000)}")
            if d.get("compiled_sql"):
                out.append(f"  compiled SQL: {_cut(d['compiled_sql'], 1500)}")
            out.append(f"  → {err}{_cut(d['output'], 2500)}")
        elif kind == "error":
            out.append(f"[harness error] {d['error']}")
        elif kind == "end":
            rec = d["record"]
            out.append(f"[end] stopped {rec['stop_reason']}; answer {_cut(rec['answer'], 2000)}")
    return "\n".join(out)


def _near(text: str, old: str) -> str:
    """Where the first line of a failed edit's `old` probably is, so the next try can match."""
    first = next((ln.strip() for ln in old.splitlines() if ln.strip()), "")
    lines = text.splitlines()
    hits = difflib.get_close_matches(first, [ln.strip() for ln in lines], n=3, cutoff=0.6)
    if not hits:
        return " Read the file again and copy `old` exactly, including indentation."
    at = [i for i, ln in enumerate(lines, 1) if ln.strip() in hits][:3]
    shown = "\n".join(f"{i:>5}\t{lines[i - 1]}" for i in at)
    return f" Closest lines (number, tab, the line exactly as stored):\n{shown}"


def _pages(text: str, size: int) -> list[str]:
    pages, cur = [], ""
    for ln in text.splitlines(True):
        if cur and len(cur) + len(ln) > size:
            pages.append(cur)
            cur = ""
        cur += ln
    return [*pages, cur] if cur else pages or [""]


# ── tools ────────────────────────────────────────────────────────────────────


def _obj(props: dict[str, Any], required: list[str]) -> dict[str, Any]:
    return {"type": "object", "properties": props, "required": required}


_S = {"type": "string"}
_I = {"type": "integer"}


class Workspace:
    """The curator's tools: its project copy, the data, the docs, the traces, the build."""

    def __init__(
        self,
        cfg: dict[str, Any],
        name: str,
        project: Path,
        base_db: Path,
        traces: dict[tuple[str, int], Path],
        *,
        base_project: Path | None = None,
        questions: dict[str, dict[str, Any]] | None = None,
        wording_exempt: set[tuple[str, ...]] = frozenset(),
    ) -> None:
        self.cfg, self.name, self.project = cfg, name, project.resolve()
        self.writable = list(cfg["writable"])
        self.limits = limits_from(cfg)
        self.docs = DocsTool(_path(cfg, "docs"), self.limits)
        self.base_db = base_db
        self.candidate_db = _path(cfg, "layers") / f"{name}.duckdb"
        self.traces = traces
        self.edits = 0
        self.built = False  # a build passed and nothing was edited since
        self.ever_built = False
        self.builds: list[dict[str, Any]] = []
        self.submission: dict[str, str] | None = None
        self.base_project = base_project  # for the submit-time wording check
        self.questions = questions or {}
        self.wording_exempt = wording_exempt

    def tool_specs(self) -> list[dict[str, Any]]:
        lim = self.limits
        w = ", ".join(f"{d}/" for d in self.writable)
        return [
            {
                "name": "list_files",
                "description": "List the dbt project's files (paths relative to the project).",
                "input_schema": _obj({"dir": {**_S, "description": "Default: whole project."}}, []),
            },
            {
                "name": "read_file",
                "description": "Read a project file with line numbers.",
                "input_schema": _obj(
                    {
                        "path": _S,
                        "offset": {**_I, "description": "First line, 1-based."},
                        "limit": {**_I, "description": "Lines, default 400."},
                    },
                    ["path"],
                ),  # fmt: skip
            },
            {
                "name": "write_file",
                "description": (
                    f"Create or overwrite a file under {w} ({', '.join(sorted(_SUFFIXES))})."
                ),
                "input_schema": _obj({"path": _S, "content": _S}, ["path", "content"]),
            },
            {
                "name": "edit_file",
                "description": "Replace one exact, unique occurrence of old with new in a file.",
                "input_schema": _obj({"path": _S, "old": _S, "new": _S}, ["path", "old", "new"]),
            },
            {
                "name": "delete_file",
                "description": f"Delete a file under {w}.",
                "input_schema": _obj({"path": _S}, ["path"]),
            },
            {
                "name": "sql",
                "description": (
                    "One read-only DuckDB query. Unqualified names resolve to the raw source "
                    "tables in schema bronze (all text, as CMS publishes them). The current "
                    "layer is attached as `base` (base.silver.*, base.gold.*), your last "
                    "successful build as `candidate`, and the reference tables as `ref`. "
                    f"Results show at most {lim.max_rows} rows; queries stop after "
                    f"{int(lim.timeout_s)} s."
                ),
                "input_schema": _obj({"query": _S}, ["query"]),
            },
            {
                "name": "list_docs",
                "description": "List the CMS documentation (data dictionaries, methodology).",
                "input_schema": _obj({}, []),
            },
            {
                "name": "search_docs",
                "description": "Find CMS documentation lines containing all the given words.",
                "input_schema": _obj({"query": _S}, ["query"]),
            },
            {
                "name": "read_doc",
                "description": "Read lines of one CMS document.",
                "input_schema": _obj({"name": _S, "offset": _I, "limit": _I}, ["name"]),
            },
            {
                "name": "read_trace",
                "description": (
                    "Read an analyst run's trace: its reasoning, tool calls and results, in pages."
                ),
                "input_schema": _obj(
                    {"question_id": _S, "run": _I, "page": {**_I, "description": "Default 1."}},
                    ["question_id", "run"],
                ),
            },
            {
                "name": "dbt_build",
                "description": (
                    "Rebuild the whole layer from your project into `candidate`: dbt build (models "
                    "and tests, including reconciliation to CMS national totals), MetricFlow "
                    "validation, and a check that analysts can load it. Takes minutes."
                ),
                "input_schema": _obj({}, []),
            },
            {
                "name": "submit_change",
                "description": (
                    "Submit your change as a pull request. Allowed only after a passing build "
                    "with no edits since. Ends the round."
                ),
                "input_schema": _obj(
                    {"title": _S, "description": {**_S, "description": "What, why, how checked."}},
                    ["title", "description"],
                ),
            },
        ]

    def call(self, tool: str, args: dict[str, Any]) -> str:
        if tool == "list_files":
            return self.list_files(args.get("dir", ""))
        if tool == "read_file":
            return self.read_file(args["path"], args.get("offset", 1), args.get("limit", 400))
        if tool == "write_file":
            return self.write_file(args["path"], args["content"])
        if tool == "edit_file":
            return self.edit_file(args["path"], args["old"], args["new"])
        if tool == "delete_file":
            return self.delete_file(args["path"])
        if tool == "sql":
            return self.sql(args["query"])
        if tool == "list_docs":
            return self.docs.list_docs()
        if tool == "search_docs":
            return self.docs.search_docs(args["query"])
        if tool == "read_doc":
            return self.docs.read_doc(args["name"], args.get("offset", 1), args.get("limit", 200))
        if tool == "read_trace":
            return self.read_trace(args["question_id"], int(args["run"]), int(args.get("page", 1)))
        if tool == "dbt_build":
            return self.dbt_build()
        if tool == "submit_change":
            return self.submit(args["title"], args["description"])
        raise ToolError(f"Unknown tool {tool!r}")

    # files

    def _resolve(self, rel: str, *, write: bool = False) -> Path:
        p = (self.project / rel.strip().lstrip("/")).resolve()
        if not p.is_relative_to(self.project):
            raise ToolError(f"{rel!r} is outside the project.")
        parts = p.relative_to(self.project).parts
        if _SKIP & set(parts):
            raise ToolError(f"{rel!r} is build output, not part of the project.")
        if write:
            if not parts or parts[0] not in self.writable:
                raise ToolError(f"{rel!r} is read-only. You may write under {self.writable}.")
            if p.suffix not in _SUFFIXES:
                raise ToolError(f"Only {sorted(_SUFFIXES)} files may be written.")
        return p

    def list_files(self, rel: str) -> str:
        root = self._resolve(rel) if rel else self.project
        files = [k for k, p in project_files(self.project).items() if p.is_relative_to(root)]
        return "\n".join(f"{k} ({(self.project / k).stat().st_size} B)" for k in files) or "none"

    def read_file(self, rel: str, offset: int, limit: int) -> str:
        p = self._resolve(rel)
        if not p.is_file():
            raise ToolError(f"No file {rel!r}.")
        lines = p.read_text().splitlines()
        start, limit = max(int(offset), 1), max(1, min(int(limit), 2000))
        chunk = lines[start - 1 : start - 1 + limit]
        body = "\n".join(f"{i:>5}\t{ln}" for i, ln in enumerate(chunk, start))
        return clip(f"[{rel}: lines {start}-{start - 1 + len(chunk)} of {len(lines)}]\n{body}",
                    self.limits.max_chars)  # fmt: skip

    def _changed(self) -> None:
        self.edits += 1
        self.built = False

    def write_file(self, rel: str, content: str) -> str:
        p = self._resolve(rel, write=True)
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)
        self._changed()
        return f"Wrote {rel} ({len(content.splitlines())} lines)."

    def edit_file(self, rel: str, old: str, new: str) -> str:
        p = self._resolve(rel, write=True)
        if not p.is_file():
            raise ToolError(f"No file {rel!r}.")
        text = p.read_text()
        n = text.count(old)
        if n > 1:
            raise ToolError(f"`old` occurs {n} times in {rel}; add context so it occurs once.")
        if n == 0:
            raise ToolError(f"`old` doesn't occur in {rel}." + _near(text, old))
        p.write_text(text.replace(old, new))
        self._changed()
        return f"Edited {rel}."

    def delete_file(self, rel: str) -> str:
        p = self._resolve(rel, write=True)
        if not p.is_file():
            raise ToolError(f"No file {rel!r}.")
        p.unlink()
        self._changed()
        return f"Deleted {rel}."

    # data

    def sql(self, query: str) -> str:
        cfg = self.cfg
        attach = {"base": self.base_db, "ref": _path(cfg, "ref")}
        if self.ever_built and self.candidate_db.exists():
            attach["candidate"] = self.candidate_db
        db = SqlTool(  # opened per call, so a build can take the candidate file in between
            _path(cfg, "warehouse"),
            "wh",
            default_schema="bronze",
            allowed_schemas={"bronze"},
            blocked_schemas=frozenset({"meta"}),
            limits=self.limits,
            duckdb_settings=_duckdb_settings(cfg),
            attach=attach,
        )
        try:
            return db.run(query)
        finally:
            db.close()

    def read_trace(self, qid: str, run: int, page: int) -> str:
        path = self.traces.get((qid, run))
        if path is None:
            raise ToolError(f"No trace for {qid} run {run}.")
        pages = _pages(condense_trace(path), self.cfg["trace_page_chars"])
        if not 1 <= page <= len(pages):
            raise ToolError(f"Page {page} doesn't exist; this trace has {len(pages)}.")
        return f"[{qid} run {run}: page {page} of {len(pages)}]\n{pages[page - 1]}"

    # build

    def _run(self, cmd: list[str], env: dict[str, str]) -> subprocess.CompletedProcess:
        return subprocess.run(  # noqa: S603 - our own dbt and mf binaries
            cmd,
            cwd=ROOT,
            env={**os.environ, **env},
            capture_output=True,
            text=True,
            timeout=self.cfg["build_timeout_s"],
        )

    def dbt_build(self) -> str:
        t0 = time.monotonic()
        unsafe = guardrails.unsafe_files(self.project, self.writable)
        if unsafe:
            raise ToolError(
                "Not built: models may read data only through ref() and source(), and may not "
                "run commands or name paths.\n" + "\n".join(unsafe)
            )
        if self.base_project is not None and (
            out := guardrails.scope_problems(self.base_project, self.project, self.cfg)
        ):
            raise ToolError(
                "Not built: new models read existing models through ref() only, existing SQL and "
                "sources stay as they are, and materializations are "
                f"{self.cfg['new_models']['materializations']}. Fix:\n" + "\n".join(out)
            )
        self.built = False
        for suffix in ("", ".wal"):
            Path(f"{self.candidate_db}{suffix}").unlink(missing_ok=True)
        bin_dir = Path(sys.executable).parent
        env = {"KF_LAYER": self.name, "DBT_PROFILES_DIR": str(ROOT / "dbt")}
        build = self._run(
            [str(bin_dir / "dbt"), "build", "--project-dir", str(self.project), "--no-use-colors"],
            env,
        )
        steps = [("dbt build", build)]
        if build.returncode == 0:
            env |= {"KF_TARGET": "query", "DBT_PROJECT_DIR": str(self.project)}
            mf = self._run([str(bin_dir / "mf"), "validate-configs"], env)
            steps.append(("mf validate-configs", mf))
        ok = all(p.returncode == 0 for _, p in steps)
        note = ""
        if ok:
            layers = _path(self.cfg, "layers")
            for kind in ("semantic_manifest", "manifest"):
                shutil.copy(self.project / "target" / f"{kind}.json",
                            layers / f"{self.name}.{kind}.json")  # fmt: skip
            try:
                LayerArm(self.cfg, self.name).close()
            except Exception as e:  # what an analyst arm would hit
                ok, note = False, f"\nAnalysts can't load the layer: {type(e).__name__}: {e}"
        self.builds.append({"ok": ok, "edits": self.edits, "s": round(time.monotonic() - t0)})
        self.built = self.ever_built = ok  # a failed build leaves a partial file: don't attach it
        out = []
        for label, p in steps:
            text = re.sub(r"\x1b\[[0-9;]*m", "", (p.stdout or "") + (p.stderr or ""))
            text = "\n".join(ln for ln in text.splitlines() if ln.strip() and ln[0] not in _SPIN)
            status = "passed" if p.returncode == 0 else f"FAILED (exit {p.returncode})"
            out.append(f"== {label}: {status}\n{text[-6000:] if p.returncode else text[-1200:]}")
        verdict = "Build passed." if ok else "Build FAILED."
        return clip(f"{verdict}{note}\n" + "\n".join(out), self.limits.max_chars)

    def submit(self, title: str, description: str) -> str:
        changed = (
            bool(pr_diff(self.base_project, self.project)) if self.base_project else self.edits
        )
        if not changed:
            raise ToolError("Nothing changed: edit the project first.")
        if not self.built:
            raise ToolError("Run dbt_build after your last edit, and make it pass, first.")
        if self.base_project is not None:
            text = guardrails.added_text(pr_diff(self.base_project, self.project))
            text += f"\n{title}\n{description}"
            issues = [f"question ID {m.group(0)!r}" for m in guardrails.QID.finditer(text)]
            issues += guardrails.dev_wording(text, self.questions, self.wording_exempt)
            if values := guardrails.computed_values(text):
                issues.append(f"specific values: {', '.join(values[:10])}")
            if issues:
                raise ToolError(
                    "Not submitted. Describe what things mean in general terms; don't quote or "
                    "closely paraphrase a dev question or name question IDs, and report checks as "
                    "what you compared and whether it matched, without the computed totals, "
                    "amounts or decimals. Fix:\n" + "\n".join(issues)
                )
        self.submission = {"title": title.strip(), "description": description.strip()}
        return "Pull request submitted."


# ── the loop ─────────────────────────────────────────────────────────────────


def run_curator(
    cfg: dict[str, Any],
    pricing: dict[str, Any],
    client: Any,
    ws: Workspace,
    first_message: str,
    out_dir: Path,
) -> dict[str, Any]:
    params: dict[str, Any] = {
        "model": cfg["model"],
        "max_tokens": cfg["max_tokens"],
        "system": cfg["system_prompt"],
        "tools": ws.tool_specs(),
    }
    if cfg.get("api", "anthropic") == "anthropic" and not cfg.get("smoke"):
        params |= {
            "thinking": {"type": "adaptive", "display": cfg["thinking_display"]},
            "output_config": {"effort": cfg["effort"]},
        }
    if cfg.get("provider") and not cfg.get("smoke"):
        params["extra_body"] = {"provider": cfg["provider"]}
    usage = dict.fromkeys(USAGE_KEYS, 0)
    messages: list[dict[str, Any]] = [{"role": "user", "content": first_message}]
    trace = Trace(out_dir / "transcript.jsonl")
    trace.write("start", round=ws.name, **{k: v for k, v in params.items() if k != "tools"})
    t0, turns, sent, stop, error = time.monotonic(), 0, 0, "max_turns", None
    try:
        while turns < cfg["max_turns"]:
            trace.write("request", turn=turns + 1, new_messages=_jsonable(messages[sent:]))
            sent = len(messages)
            with client.messages.stream(messages=messages, **params) as stream:
                resp = stream.get_final_message()
            turns += 1
            for k in USAGE_KEYS:
                usage[k] += getattr(resp.usage, k, None) or 0
            trace.write("response", turn=turns, message=_jsonable(resp))
            messages.append({"role": "assistant", "content": resp.content})
            if resp.stop_reason in ("refusal", "max_tokens"):
                stop, error = resp.stop_reason, f"model stopped with {resp.stop_reason}"
                break
            uses = [b for b in resp.content if b.type == "tool_use"]
            if not uses:
                content: list[dict[str, Any]] = [{
                    "type": "text",
                    "text": "Continue with the tools; finish with submit_change.",
                }]  # fmt: skip
            else:
                content = []
                for tu in uses:
                    args = tu.input if isinstance(tu.input, dict) else {}
                    is_error = False
                    try:
                        out = ws.call(tu.name, args)
                    except ToolError as e:
                        out, is_error = str(e), True
                    except (KeyError, TypeError, ValueError) as e:
                        out, is_error = f"Bad arguments for {tu.name}: {e}", True
                    except subprocess.TimeoutExpired:
                        out, is_error = "The build timed out.", True
                    trace.write("tool", turn=turns, name=tu.name, input=args, output=out,
                                is_error=is_error)  # fmt: skip
                    res = {"type": "tool_result", "tool_use_id": tu.id, "content": out}
                    content.append(res | ({"is_error": True} if is_error else {}))
            if ws.submission:
                stop = "submitted"
                break
            left = cfg["max_turns"] - turns
            if left in (10, 1):
                note = (
                    "Last turn: submit_change now if your last build passed."
                    if left == 1
                    else "10 turns left: finish your edits, run dbt_build, then submit_change."
                )
                content.append({"type": "text", "text": note})
            messages.append({"role": "user", "content": content})
    except Exception as e:  # API failure: record it; the round is lost, not retried
        stop, error = "error", f"{type(e).__name__}: {e}"
        trace.write("error", error=error)
    result = {
        "round": ws.name,
        "model": cfg["model"],
        "stop_reason": stop,
        "error": error,
        "turns": turns,
        "edits": ws.edits,
        "builds": ws.builds,
        "usage": usage,
        "cost_usd": cost_usd(usage, cfg["model"], pricing),
        "wall_s": round(time.monotonic() - t0),
        "finished_at": dt.datetime.now(dt.UTC).isoformat(),
    }
    trace.write("end", result=result)
    trace.close()
    return result


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter
    )
    ap.add_argument("--round", required=True, help="name of the new layer, e.g. probe_r1")
    ap.add_argument("--base", default="starter", help="layer the round starts from")
    ap.add_argument("--pilot", default=str(PROBE_PATH), help="dev questions and runs to read")
    ap.add_argument("--revise", help="a submitted round to revise: its project is the start")
    ap.add_argument("--review", help="review sent with --revise; default curator/reviews/<it>.md")
    ap.add_argument("--dry-run", action="store_true", help="print the first message and stop")
    args = ap.parse_args(argv)
    if not re.fullmatch(r"[a-z][a-z0-9_]*", args.round) or args.round == args.base:
        raise SystemExit("--round must be a new lower_snake name")
    cfg, pricing = load_curator_config(), load_pricing()
    pilot_id, qids = load_pilot(Path(args.pilot))
    pilot_id = resolve_pilot_id(cfg, pilot_id)
    questions = load_questions()
    runs = graded_runs(cfg, pilot_id, args.base, qids, questions)
    if not any(runs.values()):
        raise SystemExit(f"no {args.base} runs in {pilot_id}: run `make pilot ARM={args.base}`")
    first = packet(runs, questions, args.base)
    src = base_project(cfg, args.base)
    public = guardrails.public_text(_path(cfg, "docs"), src, _path(cfg, "warehouse"))
    start = src
    if args.revise:
        start = round_dir(cfg, args.revise) / "dbt"
        review = Path(args.review or ROOT / "curator" / "reviews" / f"{args.revise}.md").read_text()
        gold = guardrails.load_all_gold(questions)
        leaks = [  # the reviewer is held to the curator's rules, except quoting dev wording to fix
            p
            for p in guardrails.check_pr("", review, questions, gold, public)
            if not p.startswith("wording of dev question")
        ]
        if leaks:
            raise SystemExit(f"the review can't go to the curator: {leaks}")
        first += revision_note((start.parent / "pr.md").read_text(), review)
    if args.dry_run:
        print(first)
        return 0
    out_dir = round_dir(cfg, args.round)
    if out_dir.exists():
        raise SystemExit(f"{out_dir} exists: pick a new --round")
    shutil.copytree(start, out_dir / "dbt", ignore=shutil.ignore_patterns(*_SKIP))
    (out_dir / "packet.md").write_text(first)
    traces = {(r["question_id"], r["run"]): ROOT / r["trace"] for rs in runs.values() for r in rs}
    ws = Workspace(
        cfg,
        args.round,
        out_dir / "dbt",
        _path(cfg, "layers") / f"{args.base}.duckdb",
        traces,
        base_project=src,
        questions={q: questions[q] for q in qids},
        wording_exempt=guardrails.wording_exempt(questions, public),
    )
    if cfg.get("api") == "openrouter" and "openrouter.ai" not in os.environ.get(
        "ANTHROPIC_BASE_URL", ""
    ):
        raise SystemExit("config/agent.yml says api: openrouter; set ANTHROPIC_BASE_URL in .env")
    import anthropic

    result = run_curator(cfg, pricing, anthropic.Anthropic(), ws, first, out_dir)
    sub = ws.submission or {"title": "(not submitted)", "description": ""}
    (out_dir / "pr.md").write_text(f"# {sub['title']}\n\n{sub['description']}\n")
    (out_dir / "pr.diff").write_text(pr_diff(src, out_dir / "dbt"))
    problems = guardrails.check_round(out_dir, src)
    result |= {"submitted": bool(ws.submission), "guardrails": problems}
    (out_dir / "result.json").write_text(json.dumps(result, indent=1))
    keys = ("stop_reason", "error", "turns", "edits", "builds", "cost_usd", "submitted")
    print(json.dumps({k: result[k] for k in (*keys, "guardrails")}))
    return 0 if ws.submission and not problems else 1


if __name__ == "__main__":
    sys.exit(main())
