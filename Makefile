.PHONY: setup probe sync sync-op sync-nppes sync-partd sync-summary sync-check verify test lint fmt check

-include .env      # API settings for make pilot (gitignored); see .env.example
export ANTHROPIC_API_KEY ANTHROPIC_AUTH_TOKEN ANTHROPIC_BASE_URL KF_SMOKE_MODEL

UV := PYTHONUNBUFFERED=1 uv run  # stream progress into logs as it happens

setup:            ## install pinned deps into .venv (Python 3.12)
	uv sync --all-extras

probe:            ## re-check API facts; exit 1 if any changed
	$(UV) python -m ingest.api_probe

sync: sync-op sync-nppes sync-partd sync-summary   ## incremental sync of all sources

sync-op:
	$(UV) python -m ingest.sync_open_payments

sync-nppes:
	$(UV) python -m ingest.sync_nppes

sync-partd:
	$(UV) python -m ingest.sync_part_d

sync-summary:     ## CMS national summary, for reconciliation
	$(UV) python -m ingest.sync_op_summary

sync-check:       ## show what a sync would load, download nothing
	$(UV) python -m ingest.sync_open_payments --check-only
	$(UV) python -m ingest.sync_nppes --check-only
	$(UV) python -m ingest.sync_part_d --check-only
	$(UV) python -m ingest.sync_op_summary --check-only

verify:           ## Phase 1 gate
	$(UV) python -m ingest.verify

test:
	$(UV) pytest -q

lint:
	$(UV) ruff check .
	$(UV) ruff format --check .

fmt:
	$(UV) ruff check --fix .
	$(UV) ruff format .

check: lint test  ## what pre-commit and CI run

# ── docs, reference tables and semantic layers (ingest/fetch_docs.py, ingest/build_ref.py, dbt/) ──
.PHONY: docs ref layer reconcile
LAYER ?= starter
DBT := KF_LAYER=$(LAYER) DBT_PROFILES_DIR=dbt $(UV) --extra transform dbt
MF := KF_LAYER=$(LAYER) KF_TARGET=query DBT_PROFILES_DIR=dbt DBT_PROJECT_DIR=dbt $(UV) --extra transform mf

docs:             ## download CMS docs to data/docs, text to data/docs/text
	$(UV) python -m ingest.fetch_docs

ref:              ## rebuild data/ref.duckdb (manufacturer families, NUCC taxonomy) for every arm
	$(UV) python -m ingest.build_ref

layer:            ## build data/layers/$(LAYER).duckdb (dbt build) and validate MetricFlow
	mkdir -p data/layers data/tmp
	$(DBT) build --project-dir dbt
	$(MF) validate-configs

reconcile:        ## layer vs CMS national summary (PY2023-25 x General/Research x Physician/NPP)
	$(DBT) test --project-dir dbt --select reconcile_national_summary

# ── agent harness and pilot (agents/, eval/grader.py) ──
.PHONY: gold templates bronze-pin pilot pilot-report layer-manifest
ARM ?= raw
RUNS ?= 3
PILOT_ARGS ?=
LAYER ?= starter

templates:        ## expand eval/templates.yaml into eval/questions/templated.yaml and eval/gold_sql/tNNx.sql
	$(UV) python -m eval.expand_templates

gold:             ## (re)compute gold results from eval/gold_sql into data/gold_results
	$(UV) python -m eval.grader

bronze-pin:       ## record bronze releases and row counts in eval/bronze_pin.json (once, before eval-v1)
	$(UV) python -m eval.grader --pin

pilot:            ## make pilot ARM=raw|starter RUNS=3 [PILOT_ARGS="--limit 2 --dry-run"]
	$(UV) --extra transform python -m agents.pilot run --arm $(ARM) --runs $(RUNS) $(PILOT_ARGS)

pilot-report:     ## grade every pilot run into reports/pilot.json [PILOT_ARGS="--pilot eval/dev_rest.yaml"]
	$(UV) python -m agents.pilot report $(PILOT_ARGS)

layer-manifest:   ## snapshot dbt's semantic manifest and model docs for LAYER into data/layers
	$(DBT) parse --project-dir dbt --quiet
	mkdir -p data/layers
	cp dbt/target/semantic_manifest.json data/layers/$(LAYER).semantic_manifest.json
	cp dbt/target/manifest.json data/layers/$(LAYER).manifest.json

# ── results and README tables (reports/) ──
.PHONY: report replay
# the starter plus every approved curator round in curator/rounds.yaml
REPORT_LAYERS ?= starter $(shell sed -n 's/^ *approved: *\([a-z0-9_]*\).*/\1/p' curator/rounds.yaml)

report:           ## reconcile every layer arm, build reports/results.json, render README, docs/index.html and docs/memory.html
	@for l in $(REPORT_LAYERS); do $(MAKE) --no-print-directory reconcile LAYER=$$l || exit 1; done
	$(UV) python -m reports.build_results
	$(UV) python -m reports.make_readme_table
	$(UV) python -m reports.build_site

replay:           ## cut the web page's worked example out of data/runs and data/curator (commit reports/replay.json)
	$(UV) python -m reports.build_replay

# ── curator (curator/, config/curator.yml) ──
.PHONY: curate guardrails
ROUND ?=
BASE ?= starter
CURATOR_ARGS ?=

curate:           ## curator round: make curate ROUND=probe_r1 BASE=starter [CURATOR_ARGS=--dry-run]
	$(UV) --extra transform python -m curator.loop --round $(ROUND) --base $(BASE) $(CURATOR_ARGS)

guardrails:       ## re-run CI checks on a curator PR: make guardrails ROUND=factory_r2 BASE=factory_r1
	$(UV) python -m curator.guardrails data/curator/$(ROUND) --base $(BASE)

# ── the eval freeze (eval/manifest.py) ──
.PHONY: manifest
manifest:         ## write eval/MANIFEST.sha256 (once, at the eval-v1 freeze); make check verifies it
	$(UV) python -m eval.manifest

# ── trace warehouse and memory arms (traces/, plan2.md) ──
.PHONY: traces memory memory-page
traces:           ## rebuild data/traces.duckdb from data/runs, data/curator and graded reports; score the trap rules
	$(UV) python -m traces.build
	$(UV) python -m traces.score

memory:           ## rebuild the frozen memory files data/memory/<arm>-<mem0|mem1>.duckdb (baseline-v1 dev runs only)
	$(UV) python -m traces.memory

memory-page:      ## export the raw-mem1 index to docs/memory/raw-mem1/*.parquet for docs/memory.html (practice runs only)
	$(UV) python -m traces.page
