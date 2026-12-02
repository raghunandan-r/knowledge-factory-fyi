# knowledge-factory-fyi

**AI agents that answer data questions rely on a semantic layer. This repo measures whether agents can fill the gaps in that semantic layer themselves, while a person only approves or rejects each change.**

There is a one-page visual version in [`docs/index.html`](docs/index.html): scroll to follow one real question through the loop, with the agent's actual queries, its flag, the curator's fix and the rerun.

## The result

<!-- results:summary -->
- **No semantic layer** (raw tables plus CMS's documentation): 50 of 61 hold-out questions right.
- **An initial semantic layer:** 56 of 61.
- **The same layer after 2 factory rounds:** 60 of 61. The factory fixed 4 hold-out questions and broke 0.
- **What the upkeep cost:** $1.07 of curator API spend across 3 pull requests, 1 of them rejected. I approved or rejected each one and wrote none of them.
<!-- /results:summary -->

"Hold-out questions" are questions the fixing agent never saw. A question counts as right when the agent gets it right in at least two of three runs. The full tables are [further down](#results-in-full).

## The problem

The US government publishes every payment that drug and device companies make to doctors ([Open Payments](https://openpaymentsdata.cms.gov/)). It is full of traps. Two examples:

- One row can bundle several payments, so counting rows undercounts payments.
- A payment can name up to five products in five separate columns, so reading only the first column misses money.

An AI agent pointed at the raw tables falls into these traps. The usual fix is a **semantic layer**: cleaned tables plus written definitions, such as "a payment is this column, not a row." 

A semantic layer is never finished. Someone has to notice each gap and write each fix. That work is what this repo hands to agents, and then measures.

## The idea: a knowledge factory

The name comes from Harrison Chase ([LangChain blog](https://www.langchain.com/blog/knowledge-factory), 2026-11-21). 

```mermaid
flowchart LR
    L[(The semantic layer)] --> A[Agents answer<br/>questions]
    A -->|answers| G[Graded against<br/>locked answers]
    A -->|flags: what was missing| C[Curator agent<br/>writes a fix]
    G -->|right or wrong,<br/>practice questions only| C
    C -->|pull request| H{I approve<br/>or reject}
    H -->|approved| L
    H -->|rejected, with a review| C
```

1. **Agents answer questions** using only the semantic layer.
2. **They flag what was missing.** When the semantic layer can't answer, the agent files a flag that says what it needed.
3. **Every answer is graded** against correct answers that were locked in advance.
4. **A curator agent writes a fix** as a pull request. It reads the flags, the agents' work, and which practice answers were wrong. It never sees a correct answer or a hold-out question.
5. **I approve or reject.** I never edit a pull request.
6. **Everything reruns** on the new version, and the loop starts again.

The agent is the same in every comparison: <!-- results:model -->`particle-ai/particle-1`<!-- /results:model -->, same prompt, same settings.

## One real example

A payment record has five product slots, and the same drug often fills two of them, once per drug code. This practice question depends on whether that counts as one product or two:

<!-- results:example -->
> How many PY2025 general payment records list more than one product?

| Run | Initial layer answered | After the factory |
|---|---|---|
| 1 | ✗ count 2,343,321 | ✓ count 2,275,314 |
| 2 | ✗ count 2,343,321 | ✓ count 2,275,314 |
| 3 | ✗ count 2,345,125 | ✓ count 2,275,314 |
<!-- /results:example -->

On the initial semantic layer, every run counted filled slots, so a record naming RELISTOR twice counted as two products. One run even found such records, but nothing in the semantic layer said what to do with them.

The agents flagged the gap. One flag reads: *"The documentation does not define whether a product repeated in multiple of the five product slots counts as more than one product."*

The curator read the flags and the reviewer's correction (a definition, never a number), checked the rule against the raw data, and added a metric to the semantic layer with the rule written into its description ([`curator/prs/factory_r1.md`](curator/prs/factory_r1.md)). I approved it. On the new version the agent looked up that metric and answered in a few turns instead of improvising a rule.

## How the test is kept fair

- **Answers came first.** Correct answers were written as SQL against the raw data and frozen at tag `eval-v1` ([`eval/MANIFEST.sha256`](eval/MANIFEST.sha256)) before the first scored run. A test fails if any of them changes.
- **Practice and hold-out questions are separate.** The curator gets feedback from practice questions only. The hold-out questions are run only on a version I have already approved, so their results can't influence an approval.
- **The curator works blind.** It never sees a correct answer, a hold-out question, or a hold-out result. Automatic checks reject any pull request that contains an answer value or hold-out question wording ([`curator/guardrails.py`](curator/guardrails.py)).
- **Corrections are definitions, never numbers.** When agents keep getting a practice question wrong, the curator is told what a domain expert would say, such as "count all five product columns."
- **The semantic layer has to add up.** Every version must match the government's published national totals, or `make report` refuses to run ([`dbt/tests/reconcile_national_summary.sql`](dbt/tests/reconcile_national_summary.sql)).
- **Every round is reported,** including the rejected pull request and the round that fixed nothing new on the hold-out questions.
- **No number in this file is typed by hand.** `make report` renders them from [`reports/results.json`](reports/results.json), and a test fails if this file drifts from it.

## Results in full

Words used in the tables:

| In the tables | Meaning |
|---|---|
| Held-out | The hold-out questions: the ones the curator never saw |
| Dev | The practice questions the curator got feedback on |
| Raw | No semantic layer: the agent gets the raw tables and the government's documentation |
| Starter | The initial semantic layer, tag `starter-v1` |
| Factory | The starter plus every pull request I approved |
| Trap | A specific way this data misleads, such as counting rows when the question means payments |

### What did the factory fix and break?

Held-out questions only. The claim is the factory row: questions fixed (wrong→right) and broken (right→wrong) against the starter, and what the curator cost.

<!-- results:headline -->
| Context given to the agent | Built by | Held-out right | 95% CI | Right on every run | Wrong→right vs starter | Right→wrong vs starter | Cost / query | Curator spend |
|---|---|---|---|---|---|---|---|---|
| **Raw** tables + CMS docs | nobody | 50/61 (82%) | 44–56 | 44/61 | 4 | 10 | $0.0087 | — |
| **Starter** semantic layer (`starter-v1`) | a separate agent that saw only CMS docs | 56/61 (92%) | 51–60 | 49/61 | (baseline) | (baseline) | $0.0111 | — |
| **Factory** final round | curator agent, I approved or rejected | 60/61 (98%) | 58–61 | 57/61 | 4 | 0 | $0.0096 | $1.066 |
<!-- /results:headline -->

### Round by round

Each round's fixes are counted against the previous approved round. Curator cost includes rejected pull requests. A practice score that rises while the hold-out score stays flat would mean the curator is fitting the practice questions instead of fixing the semantic layer.

<!-- results:rounds -->
| Round | Curator PR | Approved? | What changed | Dev right | Held-out right | Held-out wrong→right | Held-out right→wrong | Curator cost |
|---|---|---|---|---|---|---|---|---|
| 0 (= starter) | — | — | — | 25/32 (78%) | 56/61 (92%) | — | — | — |
| 1 | `factory_r1` | yes (`factory_r1`) | Expose all product slots, ID-level company and hospital names, and CMS national Part D totals per drug | 31/32 (97%) | 60/61 (98%) | 4 | 0 | $0.545 |
| 2 | `factory_r2`, `factory_r2b` | yes (`factory_r2b`) | Give each paying company its program-year-specific name for single-year lists | 32/32 (100%) | 60/61 (98%) | 0 | 0 | $0.521 |
| 3 | — | — | — | — | — | — | — | — |
<!-- /results:rounds -->

Every pull request, its diff and its build record are in [`curator/prs/`](curator/prs/). The review I sent with the rejection is in [`curator/reviews/`](curator/reviews/).

### Why answers were wrong

Wrong hold-out answers by cause ([`eval/taxonomy.md`](eval/taxonomy.md) labels every one). One trap was kept out of the practice questions entirely, to see whether the factory learns anything it wasn't told.

<!-- results:traps -->
| Trap | What goes wrong | Raw | Starter | Factory |
|---|---|---|---|---|
| `GRAIN` | Counts rows instead of payments or distinct recipients | 0 | 0 | 0 |
| `WIDE` | Reads only product/specialty column 1 of 5–6 | 0 | 0 | 0 |
| `RTYPE` | Mixes physicians, NPPs and teaching hospitals | 1 | 1 | 1 |
| `FILES` | Misses or double-counts across General/Research/Ownership | 0 | 0 | 0 |
| `ENTITY` | Splits one company or recipient across IDs and names; NPI instead of profile ID | 10 | 0 | 0 |
| `TIME` | Confuses program year with payment date | 0 | 0 | 0 |
| `SUPPR` | Treats Part D rows under 11 claims as absent or zero | 0 | 4 | 0 |
| `TAXON` (held-out trap) | Matches specialty strings instead of taxonomy codes | 0 | 0 | 0 |
| Other / agent reasoning | Not one of the traps | 0 | 0 | 0 |
<!-- /results:traps -->

## How each number is measured

- **Right or wrong:** the answer matches the frozen answer. Whole numbers must match exactly, dollar amounts to the cent (to the dollar for large totals), sets as sets, rankings in order ([`eval/grader.py`](eval/grader.py)). The correct answers are computed from the raw data, so no semantic layer is graded against itself.
- **Wrong→right and right→wrong:** the same hold-out questions compared between two versions. At this sample size that is more trustworthy than comparing two percentages.
- **Hold-out questions:** hand-written questions plus templated variants (one pattern, several drugs, states or years).
- **95% CI:** a bootstrap over questions.
- **Right on every run:** questions the agent got right in all of its runs, not just most of them. It measures consistency.
- **Cost per query:** agent API spend ÷ runs, where one run is one question asked once. Spend is the `usage` fields × [`config/pricing.yml`](config/pricing.yml). **Curator spend** is priced the same way and includes rejected pull requests.

## The data

All public, loaded from bulk files. Agents never call a government API.

- **Open Payments** (program years 2023–2025): payments from drug and device makers to doctors, other practitioners and teaching hospitals.
- **NPPES:** the national registry of healthcare providers and their specialties.
- **Medicare Part D prescribers** (2023 and 2024): what each prescriber's Medicare patients were prescribed.

## Find your way around

[`index.md`](index.md) maps each question about this repo to the file that answers it. The short version:

| Folder | What's in it |
|---|---|
| `ingest/` | Loads the public files into a local DuckDB warehouse |
| `dbt/` | The initial semantic layer: models and metric definitions |
| `agents/` | The agent loop and the tools each version gives it |
| `eval/` | Questions, locked answers, grader, and the label on every wrong answer |
| `curator/` | The curator loop, its guardrails, and every pull request it wrote |
| `reports/` | Builds `results.json`, cuts the web page's replay out of the traces, and renders this README and the page |

## Run it

Python 3.12 and [uv](https://docs.astral.sh/uv/). Agent runs need an API key (see `.env.example`).

```bash
make setup
make probe && make sync && make verify      # download and check the data
make layer LAYER=starter                    # build the initial semantic layer
make gold                                   # compute the locked answers
make pilot ARM=starter RUNS=3               # run the agent
make curate ROUND=my_round BASE=starter     # one curator pull request
make report                                 # results.json, this README, docs/index.html
make check                                  # lint and tests
```
