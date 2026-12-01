# Expose all product slots, ID-level company and hospital names, and CMS national Part D totals per drug

Layer fixes for the causes visible in the analyst traces.

1. Product attribution. gold.fct_general_payments now exposes all five product slots plus a distinct-product-name count and a multi-product flag, and a new gold.fct_general_payment_products unpivots the slots to one row per record and distinct product: names are matched case-insensitively on trimmed text, a repeated name counts once per record, and the record's full amount is credited to every product it names. The new general_payment_products semantic model adds drug/biological-only amount and record measures, so product rankings and multi-product record counts have one documented definition.

2. Entity identity. gold.dim_manufacturers and gold.dim_teaching_hospitals hold one row per making-payment ID and per Teaching_Hospital_ID, with the most common spelling, its variants and record counts, and manufacturer_canonical_name / teaching_hospital_canonical_name are joined into the general, research and ownership facts. Descriptions mark the raw name columns as display-only and the ID as the identity; explicit IDs are never merged into affiliates.

3. Counting unit. The measures, metrics and model description now document which counting unit each one uses, and the two speaking/faculty nature-of-payment categories are distinguished.

4. Part D national totals. The by-Geography-and-Drug file existed in the warehouse but not in the layer, so added silver.partd_geo_drug, gold.fct_partd_geo_drug and a partd_geo_drug semantic model with claim, prescriber, fill, cost and beneficiary metrics, documented as CMS's national figures per drug and as the reference for what the per-prescriber files omit through small-cell suppression.

Nothing existing was renamed, removed or redefined; existing descriptions were clarified only.

How checked: dbt build passes all models and tests including the reconciliation to CMS national totals, and MetricFlow validation passes for every model, dimension, measure and metric. Against candidate I compared each new table with the raw source files: distinct-product record counts match a direct unpivot of the slots, product-level dollar totals match the slot-by-slot attribution rule, hospital and company rankings by ID match ID-level sums taken straight from the source and recover the spellings that name-based grouping splits, and the national Part D claim counts reproduce CMS's published rows and exceed the per-prescriber sum by the documented suppression gap.
