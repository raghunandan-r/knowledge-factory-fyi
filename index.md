# index.md: where to look

| Question | Go to |
|---|---|
| Plan, phases, gates, decision log | `PLAN.md` (local only, gitignored) |
| Which sources, years, paths and limits? | `config/sources.yml` |
| What did the API probe find? | `ingest/api_probe.py` → `reports/api_probe.json` |
| How does Open Payments get into bronze? | `ingest/sync_open_payments.py` |
| How does NPPES get into bronze? | `ingest/sync_nppes.py` |
| How does Medicare Part D get into bronze? | `ingest/sync_part_d.py` |
| Watermarks, sync runs, schema registry | `ingest/watermark.py`, `ingest/common.py` |
| Phase 1 gate checks | `ingest/verify.py` |
| Why bulk files, per-release sync, all-text bronze | `docs/adr/0001-ingest-design.md` |
| How does the CMS national summary get into bronze? | `ingest/sync_op_summary.py` |
| Which CMS docs do agents get, and how are they fetched? | `ingest/fetch_docs.py`, `config/sources.yml` (`docs:`) |
| Which corporate family is a paying manufacturer in? (hand-authored, with coverage rule) | `ref/manufacturer_family.csv`, docstring of `ingest/build_ref.py` |
| Which NUCC taxonomy version, and how are the reference tables built and checked? | `ingest/build_ref.py`, `config/sources.yml` (`ref:`) |
| Draft eval questions | `eval/questions/draft.yaml` |
| Which questions are in the pilot? | `eval/pilot.yaml` |
| Gold answers (SQL on bronze) | `eval/gold_sql/qNNN.sql`; `tNNx.sql` are generated from templates |
| Templated held-out questions: patterns, frozen parameters, gold SQL templates | `eval/templates.yaml` |
| How templates become questions and gold SQL (`make templates`) | `eval/expand_templates.py` → `eval/questions/templated.yaml` |
| How is an answer graded? Gold SQL output convention? | `eval/grader.py` |
| Which bronze data gold assumes; what stops a sync from moving gold | `eval/bronze_pin.json`, `check_bronze_pin` in `eval/grader.py` |
| Eval draft review before the freeze | `eval/REVIEW-2026-11-26.md` |
| Which files the eval-v1 freeze covers, and how a change is caught | `eval/manifest.py` → `eval/MANIFEST.sha256`, `tests/test_manifest.py` |
| Number tolerances and per-question overrides | `compare_scalar` in `eval/grader.py`; `tolerance:` in `eval/questions/draft.yaml` |
| Starter semantic layer: models, metrics, profile | `dbt/models/`, `dbt/profiles.yml` |
| Does a layer reconcile to CMS totals? | `dbt/tests/reconcile_national_summary.sql` |
| Agent model, prompt, effort, limits | `config/agent.yml` |
| The agent loop, arms and what each arm can see | `agents/harness.py`, `agents/tools.py` |
| How do agents and gold SQL see the reference tables (`ref.<table>`)? | `attach` in `SqlTool` (`agents/tools.py`), `REF_DB` in `eval/grader.py` |
| Where layer agents see table and column descriptions (DESCRIBE, SHOW TABLES) | `TableDocs` in `agents/tools.py`, `LayerArm._sql` in `agents/harness.py` |
| How an `answer:` shape becomes the submit schema | `agents/shapes.py` |
| Running and scoring the pilot | `agents/pilot.py` → `reports/pilot.json` |
| Phase 4 baselines: which questions, and the graded results | `eval/baseline.yaml` → `reports/baseline.json` (`make pilot-report PILOT_ARGS="--pilot eval/baseline.yaml --out reports/baseline.json"`) |
| Trap label of every wrong answer, by arm | `eval/taxonomy.md` |
| Where README and web page numbers come from (CI, flips, cost, wrong by label) | `reports/build_results.py` → `reports/results.json` |
| How README numbers are rendered and kept in sync (`make report`) | `reports/make_readme_table.py` (`<!-- results:NAME -->` blocks), `tests/test_reports.py` |
| Which question is the worked example, and why it must be a dev question | `EXAMPLE` in `reports/build_results.py` |
| The web page: copy, and how scroll position picks the scene | `docs/index.html` (one file; GitHub Pages serves `docs/` as is, because `docs/.nojekyll` turns Jekyll off), `where` and `MARK` in its script |
| The stack: the exploded-view drawing of the five layers (pull-apart on scroll, cards beside layers) | `geom` (spacing), `ANCHOR` and `lay` (card and leader line), `EX`/`B`/`OUT` (scroll timeline) in the script of `docs/index.html` |
| What the drawing shows at each step: lit layers, wires, flag, stamp, practice and hold-out dots on 04 Traces & Tests | `ON`, `MARK` and `RUN` in the script of `docs/index.html`; `inner[4]` draws the dots (`.pd` practice, `.qd` hold-out) |
| The phone version: camera zoom per step, short cards, "Show the details" | `CAM` and `camera` (which layers each step frames), `place` and `glide` (the drawing eases to each scroll position instead of jumping), `reading` (details toggle), `placeIntro` in the script of `docs/index.html`; each scene's `.gist` holds its short line; CSS block after `/* Phones and small tablets` |
| Which trace steps the web page replays, and how they're cut from the traces (`make replay`) | `PICKS` in `reports/build_replay.py` → `reports/replay.json` |
| Per-query metrics (cost per query, turns per query, right on every run) | `build` in `reports/build_results.py` |
| How the web page gets its numbers, and what keeps held-out text off it | `reports/build_site.py` (the `kf-data` block), `tests/test_reports.py` |
| Token prices used for cost | `config/pricing.yml` |
| Smoke-testing with another model (OpenRouter) | `.env.example`, `load_config` in `agents/harness.py` |
| The curator loop: what it sees, its tools, the build, the PR | `curator/loop.py`, `config/curator.yml` |
| What a curator PR may not contain; what model SQL may not do | `curator/guardrails.py` |
| What a round may change: ref-only new models, read-only existing SQL, materializations | `new_models`, `existing_sql` in `config/curator.yml`; `scope_problems` in `curator/guardrails.py` |
| Reviews sent back to the curator (`make curate ... CURATOR_ARGS="--revise <round>"`) | `curator/reviews/<round>.md`, `revision_note` in `curator/loop.py` |
| Which dev questions the curator probe runs | `curator/probe.yaml` |
| Which dev runs a Phase 6 factory round reads (`make curate ... CURATOR_ARGS="--pilot curator/rounds.yaml"`) | `curator/rounds.yaml` |
| Every factory round's PRs, which one was approved, and how rounds reach the README | `rounds:` in `curator/rounds.yaml`, `load_rounds` in `reports/build_results.py` |
| What a factory PR changed (diff, description, turns, cost) | `curator/prs/<pr>.diff`, `.md`, `.result.json` |
| Tests | `tests/` |

Bronze tables live in `data/warehouse.duckdb` (schemas `bronze`, `meta`); query it read-only.
Reference tables (`manufacturer_family`, `nucc_taxonomy`) live in `data/ref.duckdb` (schema `main`).
Each semantic layer is built to `data/layers/<layer>.duckdb` (schemas `silver`, `gold`; no bronze).
Run traces: `data/runs/<pilot_id>/<arm>/run<k>/`.
Curator rounds: `data/curator/<round>/` (its dbt project copy, `packet.md`, `pr.md`, `pr.diff`, `transcript.jsonl`, `result.json`).
