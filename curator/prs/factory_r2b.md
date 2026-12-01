# Give each paying company its program-year-specific name for single-year lists

## What changed

- Added `gold.dim_manufacturer_years` (materialized table), built with `ref()` from the three existing fact models. One row per `manufacturer_id` x `program_year`: the name that company reports itself under **in that program year** (the spelling used on the most records that year across the general, research and ownership files), plus that year's name variants and record count. Tested surrogate key `manufacturer_year_id` (unique, not null).
- Documented it in `_gold.yml` and updated the `manufacturer_canonical_name` descriptions on `fct_general_payments`, `dim_manufacturers`, and the `general_payments` / `general_payment_products` / `research_payments` / `ownership_interests` semantic models to say: for a question about **one program year**, join `dim_manufacturer_years` on `manufacturer_id` + `program_year` and show `manufacturer_year_name`, because `manufacturer_canonical_name` is the all-years spelling.
- Dropped the earlier attempt: deleted `gold.fct_general_payment_company_state` and its semantic model and two metrics, and removed the "page a result set with LIMIT/OFFSET" text. That diagnosis was wrong — the incorrect runs did return the complete list, so paging and pre-aggregation did not change the answer.

## Why

`manufacturer_canonical_name` is the spelling a making-payment ID uses on the most records across **all** program years. When a company renames itself, the dominant spelling is frequently an older name, so a per-company list restricted to a single year showed several companies under a name they did not report that year (e.g. an entity that now reports as one name is displayed under a prior company name; others under stale capitalization). The year-specific name fixes the result: a single-year company list now shows each company as it reported itself that year, still keeping each making-payment ID separate (no affiliate rollup).

## How checked

- `dbt_build` passes: models, data tests, MetricFlow validation, and the CMS national reconciliation.
- `dim_manufacturer_years` has one row per `manufacturer_id` x `program_year` (unique, non-null key) and no null year-names; its per-group `n_records` and its total record count reconcile exactly with the sum of the three fact models.
- The per-year dominant names match the per-year dominant names recomputed directly from the cleaned source for the great majority of companies; the only differences are a handful of IDs where research/ownership records outnumber general-payment records that year, which is exactly the documented all-files semantics (same basis as the existing all-years canonical name).

Nothing existing was renamed or redefined; no existing model SQL was changed; no source-only data was needed.
