# Wrong-answer taxonomy

Every question an arm gets wrong (right in fewer than 2 of 3 runs) gets one trap label: the trap
the wrong runs actually fell into. That can differ from the question's own primary trap, the one
`reports/*.json` counts under `wrong_by_trap`. Example: t08a is tagged `GRAIN` first, but the
agent picked the right grain and lost on counting NPIs instead of profile IDs, so it's labelled
`ENTITY`.

Tags are the ones in PLAN.md §5. **Cause** says where the fix belongs: `agent` (the data or layer
had what it needed and the agent chose wrong) or `layer` (the layer lacked it or steered the agent
wrong). The raw arm has no layer, so every raw cause is `agent`.

**Status:** `pre` = pre-labelled by an LLM (Claude Opus 5.5, from each run's answer, notes, flags
and grader verdict, and the trace SQL where the notes weren't enough); `ok` = reviewed and kept;
anything else is a correction. Reviewed 2026-11-30: at my request Claude checked every label
against the wrong runs' trace SQL, no label changed; q051 `none` is my call.
`reports/build_results.py` reads the Label column of these tables.

## baseline-v1 (Phase 4, eval-v1, `particle-ai/particle-1`, 3 runs)

### Raw arm: 17 wrong

| Question | Split | Question's traps | Label | Wrong runs | What went wrong | Cause | Status |
|---|---|---|---|---|---|---|---|
| q001 | dev | GRAIN, ENTITY | ENTITY | 3/3 | Record count right; distinct physicians counted by NPI, dropping profiles with no NPI | agent | ok |
| q004 | dev | GRAIN | GRAIN | 2/3 | Averaged per record instead of per transfer (ignored `Number_of_Payments_Included_in_Total_Amount`) | agent | ok |
| q005 | holdout | GRAIN, RTYPE, TAXON | ENTITY | 2/3 | Distinct NPIs instead of profile IDs | agent | ok |
| q006 | holdout | GRAIN | ENTITY | 2/3 | Divided by the wrong recipient count: distinct NPIs (run 2), another person key (run 1) | agent | ok |
| q014 | dev | WIDE | WIDE | 3/3 | Counted populated product slots; the same name in two slots counted as two products | agent | ok |
| q017 | holdout | TAXON, ENTITY | ENTITY | 3/3 | Physicians keyed by NPI; rows with no NPI dropped | agent | ok |
| q034 | holdout | GRAIN, ENTITY | ENTITY | 2/3 | Physicians keyed by NPI instead of profile ID | agent | ok |
| q040 | dev | GRAIN | ENTITY | 2/3 | Physicians keyed by NPI; the agent flagged the no-NPI profiles and still dropped them | agent | ok |
| q042 | dev | ENTITY | ENTITY | 3/3 | Grouped by company name; two capitalizations of one making-payment ID became two rows | agent | ok |
| q043 | holdout | TAXON | ENTITY | 3/3 | Specialty filter right; physicians keyed by NPI (flagged the no-NPI rows, dropped them) | agent | ok |
| q044 | holdout | ENTITY | ENTITY | 2/3 | Distinct NPIs instead of profile IDs (the agent's flag names both counts) | agent | ok |
| q058 | holdout | ENTITY | RTYPE | 3/3 | Included NPP and teaching-hospital recipients; the question asks about physicians | agent | ok |
| q068 | dev | ENTITY, TIME | ENTITY | 3/3 | Physicians keyed by NPI across years; no-NPI rows dropped | agent | ok |
| t02b | holdout | GRAIN, ENTITY | ENTITY | 2/3 | Per-person totals by NPI instead of profile ID | agent | ok |
| t02c | holdout | GRAIN, ENTITY | ENTITY | 2/3 | Per-person totals by NPI instead of profile ID | agent | ok |
| t08a | holdout | GRAIN, RTYPE | ENTITY | 3/3 | Distinct NPIs instead of profile IDs (the agent saw the profile count and chose NPI) | agent | ok |
| t08b | holdout | GRAIN, RTYPE | ENTITY | 3/3 | Distinct NPIs instead of profile IDs | agent | ok |

### Starter arm: 12 wrong

| Question | Split | Question's traps | Label | Wrong runs | What went wrong | Cause | Status |
|---|---|---|---|---|---|---|---|
| q013 | dev | WIDE, ENTITY | WIDE | 2/3 | Ranked by product slot 1 only, the one product dimension the layer exposes | layer | ok |
| q014 | dev | WIDE | WIDE | 3/3 | Same as raw: repeated names in several slots counted as several products | agent | ok |
| q019 | dev | RTYPE, ENTITY | ENTITY | 2/3 | Grouped by hospital ID *and* name, so Penn's total split across its name spellings | agent | ok |
| q029 | dev | ENTITY | ENTITY | 2/3 | Grouped by company name; AbbVie's two capitalizations split | agent | ok |
| q051 | dev | GRAIN, ENTITY | none | 2/3 | Picked the wrong nature-of-payment category (run 1: the CE-program one; run 2: both) | agent | ok |
| q053 | dev | GRAIN | GRAIN | 2/3 | Counted records instead of summed `number_of_payments` | agent | ok |
| q058 | holdout | ENTITY | RTYPE | 3/3 | Same as raw: all recipient types included | agent | ok |
| q064 | dev | SUPPR | SUPPR | 3/3 | No national by-drug table in the layer; the agent answered −1, 0, or an estimate | layer | ok |
| q071 | holdout | SUPPR | SUPPR | 3/3 | No state-by-drug table in the layer; reported the per-prescriber sum as the state total | layer | ok |
| t04a | holdout | SUPPR | SUPPR | 3/3 | Same: no state-by-drug table; state total taken from the per-prescriber file or estimated | layer | ok |
| t04b | holdout | SUPPR | SUPPR | 3/3 | Same | layer | ok |
| t04c | holdout | SUPPR | SUPPR | 3/3 | Same | layer | ok |

### Factory_r1 arm: 2 wrong

Round 1's approved layer (`factory_r1`, PLAN.md §8).

| Question | Split | Question's traps | Label | Wrong runs | What went wrong | Cause | Status |
|---|---|---|---|---|---|---|---|
| q042 | dev | ENTITY | ENTITY | 3/3 | Listed companies under the layer's canonical name, a renamed company's most-used name across years, not a name it reported in PY2025 (two companies missed) | layer | ok |
| q058 | holdout | ENTITY | RTYPE | 3/3 | Same as raw and starter: all recipient types included; top company right | agent | ok |

### Factory_r2b arm: 1 wrong

Round 2's approved layer (`factory_r2b`, PLAN.md §8).

| Question | Split | Question's traps | Label | Wrong runs | What went wrong | Cause | Status |
|---|---|---|---|---|---|---|---|
| q058 | holdout | ENTITY | RTYPE | 3/3 | Same as factory_r1, same answer in all 3 runs: all recipient types included; top company right | agent | ok |

### Counts by label

| Label | Raw | Starter | Factory_r1 | Factory_r2b |
|---|---|---|---|---|
| ENTITY | 14 (13 NPI vs profile ID, 1 name vs ID) | 2 (name vs ID) | 1 (old company name) | 0 |
| SUPPR | 0 | 5 | 0 | 0 |
| WIDE | 1 | 2 | 0 | 0 |
| GRAIN | 1 | 1 | 0 | 0 |
| RTYPE | 1 | 1 | 1 | 1 |
| none | 0 | 1 | 0 | 0 |

### Notes

- **q051 stays `none`:** the miss is choosing between two speaker-payment categories, which no
  trap covers.
- **q014 fails the same way in both arms**, and in 4 of 6 runs the agent flagged that the
  docs don't define "more than one product." The question's wording is frozen (eval-v1), so
  this is a note for the write-up, not a fix.
- **The NPI-vs-profile-ID miss drives most of raw's errors.** The starter seems to steer the
  agent to profile IDs: all 13 of raw's NPI misses are right on starter. Check in the traces
  that the layer is the reason before saying so in the write-up.

## memory-v1 (plan2.md, held-out only, `particle-ai/particle-1`, 3 runs)

The memory arms (`<arm>+mem0|mem1`, `MemoryArm` in `agents/harness.py`). All labels are `pre`:
labelled by Claude (Opus 5.5) from each wrong run's answer, notes, grader verdict and the
features in `data/traces.duckdb` (`gold.trap_guess`); not yet reviewed. `reports/build_results.py`
reads only the arms in reports/baseline.json, so these rows don't reach the README.

### Raw+mem0 arm: 8 wrong

| Question | Split | Question's traps | Label | Wrong runs | What went wrong | Cause | Status |
|---|---|---|---|---|---|---|---|
| q005 | holdout | GRAIN, RTYPE, TAXON | ENTITY | 3/3 | Distinct NPIs instead of profile IDs; one memory search, which surfaced both keys | agent | pre |
| q017 | holdout | TAXON, ENTITY | ENTITY | 2/3 | Physicians keyed by NPI | agent | pre |
| q034 | holdout | GRAIN, ENTITY | ENTITY | 3/3 | Physicians keyed by NPI (off by 5) | agent | pre |
| q043 | holdout | TAXON | ENTITY | 2/3 | Physicians keyed by NPI | agent | pre |
| q044 | holdout | ENTITY | ENTITY | 2/3 | Distinct NPIs instead of profile IDs | agent | pre |
| q058 | holdout | ENTITY | RTYPE | 3/3 | Same answer as raw: all recipient types' third-party payments included | agent | pre |
| q067 | holdout | ENTITY, TIME | ENTITY | 3/3 | Summed per NPI across years; runs 1-2 never used memory, run 3 retrieved raw's own NPI-keyed q068 run and copied the key | agent | pre |
| t08a | holdout | GRAIN, RTYPE | ENTITY | 2/3 | Distinct NPIs instead of profile IDs | agent | pre |

### Raw+mem1 arm: 3 wrong

| Question | Split | Question's traps | Label | Wrong runs | What went wrong | Cause | Status |
|---|---|---|---|---|---|---|---|
| q034 | holdout | GRAIN, ENTITY | ENTITY | 2/3 | Physicians keyed by NPI in the two wrong runs | agent | pre |
| q044 | holdout | ENTITY | ENTITY | 2/3 | Distinct NPIs instead of profile IDs; memory results held no correction naming profile ID | agent | pre |
| q058 | holdout | ENTITY | RTYPE | 2/3 | Same answer as raw: all recipient types' third-party payments included | agent | pre |

### Starter+mem1 arm: 5 wrong

| Question | Split | Question's traps | Label | Wrong runs | What went wrong | Cause | Status |
|---|---|---|---|---|---|---|---|
| q058 | holdout | ENTITY | RTYPE | 2/3 | Same as starter: all recipient types included | agent | pre |
| q071 | holdout | SUPPR | SUPPR | 3/3 | Same as starter: no state-by-drug table; state total estimated | layer | pre |
| t04a | holdout | SUPPR | SUPPR | 3/3 | Same | layer | pre |
| t04b | holdout | SUPPR | SUPPR | 3/3 | Same | layer | pre |
| t04c | holdout | SUPPR | SUPPR | 3/3 | Same | layer | pre |

### Factory_r2b+mem1 arm: 1 wrong

| Question | Split | Question's traps | Label | Wrong runs | What went wrong | Cause | Status |
|---|---|---|---|---|---|---|---|
| q058 | holdout | ENTITY | RTYPE | 3/3 | Same as factory_r2b, same answer in all 3 runs | agent | pre |
