# Gold audit A: q002 q003 q004 q012 q013 q014 q018 q019 q020 q023 q024 q025 q026 q029 q031

Checked against bronze (one release, P06302026_06032026; no duplicate record_ids in any PY).
Tolerance: ±0.01, or ±1 when gold ≥ 1000; ints exact; ranked = names in order + numbers in tolerance.

### q002 — OK (minor: lookup shortcut; secondary ENTITY trap not tagged)
- Gold: 173.11. Agents: raw 173.76 (grouped by NPI), starter 173.11.
- Findings: gold matches the CMS national summary row exactly (`op_national_summary` PY2024 General physician median 173.11, 654,047 physicians). Grouping by NPI drops 2,134 physicians who have no NPI (6,161 records, $8.71M) → 173.76, outside tolerance. That is a real data-hidden trap (blank NPI), but q002 is tagged GRAIN only. The answer can also be read straight from `bronze.op_national_summary.median_total_payment_amount_physician`, so the GRAIN trap can be skipped entirely.
- Suggested fix: add ENTITY to traps. Optionally note in expert_note that the summary table gives it directly (the question still has value as a check).

### q003 — OK (rounding risk)
- Gold: 64.7523. Agents: raw 64.75, starter 64.75.
- Findings: n = 666,748 physicians, top = ceil → 6,668 = 64.7523. floor/round(0.01n) = 6,668 too → 64.7497; quantile_cont(0.99) cutoff → 64.7523. All within ±0.01, so the grader cannot tell those apart (fine; they are all reasonable). Grouping by NPI → 64.6856 (fails, rightly). Rounding a correct answer to one decimal (64.8) fails.
- Suggested fix: ask for "percent, to two decimal places", or add `tolerance: {percent: 0.001}` (relative) so 64.8 is not marked wrong.

### q004 — OK
- Gold: 31.09 (exact 31.0943). Agents: raw 31.09, starter 31.09.
- Findings: per-record mean is 31.77, median 20.18; neither lands in tolerance. No null/zero/non-integer counts; single nature label 'Food and Beverage'.

### q012 — OK
- Gold: 6,970,742.34. Agents: raw and starter both 6,970,742.34.
- Findings: only one spelling ('Ozempic'; no 'semaglutide' or variants). Slot 1 only → 5,531,973.00, so the WIDE trap works. All recipient types included (physicians 4.84M, NPP 2.12M, TH 5k), which "total value of general payments" plainly means.

### q013 — OK, TIE RISK
- Gold: PLUVICTO 65.31M, DUPIXENT 43.92M, TECENTRIQ 43.18M, BOTOX 33.98M, TREMFYA 30.95M, VRAYLAR 18.10M, INGREZZA 17.47M, RINVOQ 17.40M, CAPLYTA 16.86M, SKYRIZI 16.82M. Agents: raw had LYBALVI at #6 (25.11M) and DUPIXENT 47.27M; starter used slot 1 only (CAPLYTA/RINVOQ swapped, BIMZELX at #10). Both fail.
- Findings: gold's per-record DISTINCT is correct and matters: LYBALVI is listed in up to 4 slots of one record (one slot per NDC/strength), 159,616 slots on 93,930 records → 25.11M undeduped vs 7.44M deduped. That is a good data-hidden WIDE trap. Robust to the covered/non-covered filter and to the Drug/Biological filter (same top 11). Near ties inside top k: #7 INGREZZA vs #8 RINVOQ 0.41%; #9 CAPLYTA vs #10 SKYRIZI 0.21% ($34,950). #10 vs #11 (OZEMPIC 16.43M) 2.35%. Any deviation (equal split, slot-1 only) flips 7/8 or 9/10.
- Suggested fix: reduce k to 6 (gap #6 VRAYLAR 18.10M vs #7 17.47M = 3.5%; #5→#6 is 71%), or grade the top-10 as a set plus the top-5 in order.

### q014 — GOLD BUG (or WORDING GAP)
- Gold: 2,343,321. Agents: dev-rest starter 2,343,321 (same slot-count method).
- Findings: gold counts filled slots, not products. 68,007 PY2025 records repeat the same product name in 2+ slots (LYBALVI 21,896, XIFAXAN 6,836, FISHER & PAYKEL HEALTHCARE 5,349, OPTIMIZER 4,504, NEFFY 3,552, DUPIXENT 3,533 …), typically one slot per NDC/strength. They list one product. Count of records with ≥2 distinct upper(trim) names = 2,275,314. This is the same class of bug as the earlier slot-1-empty fix, and q013's gold already treats repeated names as one product, so the two golds disagree with each other.
- Suggested fix: SQL counts `len(list_distinct(list_filter([upper(trim(name_1..5))], x not null/blank))) >= 2` → 2,275,314; add to expert_note "the same name repeated in several slots (one per NDC) is one product". If slot count is really intended, reword to "How many PY2025 general payment records have two or more product slots filled?"

### q018 — OK (rounding risk)
- Gold: 9.344 (exact 9.3440). Agents: raw 9.344, starter 9.344.
- Findings: NPP 270,515,603.54 / (NPP + physician 2,624,554,749.77); both totals match the CMS national summary. Including teaching hospitals gives 6.9 (fails, rightly). 9.34 passes; 9.3 fails.
- Suggested fix: same as q003 (ask for two decimals or a relative tolerance).

### q019 — OK (minor: accepted-name list)
- Gold: total 679,244,407.11; top = Hospital of the Univ of Penna (id 15218, CCN 390111), 190,029,248.91. Agents: raw = gold; starter grouped by exact name string → 187,538,768.63 (fails, as the trap intends).
- Findings: ID, CCN and upper(name) grouping all give 190.03M; #2 Dana-Farber 72.63M (62% gap). No physician/NPP record carries a teaching_hospital_id.
- Suggested fix: add "Hospital of the University of Pennsylvania" (and "Penn Medicine"/"HUP" if wanted) to the accepted names; the grader's normalization won't map "Univ"/"Penna" to the expanded name.

### q020 — OK
- Gold: 2023 PA 69,680,513.00 / NP 137,151,927.33; 2025 PA 88,589,855.28 / NP 176,019,802.84. Agents: dev-rest starter = gold.
- Findings: primary_type_1 labels are clean (6 NPP labels, no case variants). Also counting NPPs whose PA/NP label is in primary_type_2/3 would add $2.1k (2023) / $0.3k (2025), which is outside ±1, but primary type 1 is the natural choice and the gap is tiny. The answer shape tells the agent to return dollars per year.

### q023 — OK
- Gold: 9,497,235,058.89. Agents: dev-rest starter and free starter both = gold.
- Findings: all five recipient types summed (non-covered entities 7.56B, teaching hospitals 1.88B, physicians 62.5M, NPP 0.58M, non-covered individuals 0.67M). The CMS summary alternative ($63.1M) is the FILES trap; "total value of research payments" plainly means the whole file.

### q024 — OK
- Gold: direct 62,512,736.88; as_pi 9,249,191,739.88. Agents: reworded raw ×3 and starter ×3 all = gold (pre-reword runs gave 9,252,506,395.86, which includes 169 records where the recipient is itself a physician PI, $3.31M).
- Findings: NULL handling in `IN (pi1..pi5)` is safe (NULL → filtered out). "Other recipients" includes NPPs and non-covered individuals ($0.69M across 696 records); an analyst reading "such as hospitals" as institutions only would land at 9,248,499,131 (outside ±1). Minor; "other recipients" with "such as" reads as everyone else.
- Suggested fix (optional): "…paid to any other recipient (hospitals, other institutions or individuals)…".

### q025 — TIE RISK, WORDING GAP
- Gold: Novartis Pharmaceuticals Corporation, 676,046,921.08. Agents: raw = gold; starter grouped by exact name → 673,872,486.73 (fails, as intended).
- Findings: #1 Novartis 676.05M vs #2 Pfizer 673.66M: gap 0.35%. #3 ModernaTX 665.27M (1.25% below Pfizer). The winner survives name grouping and family rollup, but the usd does not: Novartis family (+ Advanced Accelerator Applications 63.93M, Novartis Pharma AG, Novartis Gene Therapies) = 740.61M; Lilly family (+ Lilly USA, Lilly Export PR) = 715.96M. "Company" (reporting entity vs corporate parent) is unstated, and the eval itself uses families in q030/q032, so a careful analyst could roll up. Also "Novartis" alone fails the grader (norm keeps "pharmaceuticals").
- Suggested fix: "Which paying company (the reporting manufacturer, not its corporate parent) made the largest combined total of general and research payments in PY2024?" Add "Novartis" to accepted names.

### q026 — WORDING GAP
- Gold: physicians 2,223; usd 1,250,199,170.40. Agents: raw and starter both = gold.
- Findings: 204 records (176 physicians, $347,422,133.80 = 28% of value) are interests held by an immediate family member (`interest_held_by_physician_or_an_immediate_family_member`), not the physician. "How many physicians held…" plainly excludes those: self-held only = 2,125 physicians and $902,777,036.60. Example: profile 250040 has the same $68.8M TriMed interest twice, once via a sibling's trust and once his own. Also one disputed record carries $109.8M (8.8% of the total); gold includes it, which is fine for published data.
- Suggested fix: either reword to "How many physicians had an ownership or investment interest reported in PY2025, whether held by them or an immediate family member, and what was the total value of those interests?" (gold unchanged), or keep "held" and change gold to filter `= 'Physician Covered Recipient'` (2,125 / 902,777,036.60). The reword is cleaner; the family-member field could become its own trap question.

### q029 — WORDING GAP (minor)
- Gold: AbbVie 159,408,752.49; Stryker 119,911,317.20; Arthrex 105,086,786.85; Medtronic 102,565,997.55; Boston Scientific 85,941,513.80. Agents: raw and starter both = gold.
- Findings: gaps 1→2 25%, 2→3 12%, 3→4 2.4%, 4→5 16%, 5→6 (Zimmer Biomet 78.16M) 9.1%; no tie risk. Grouping by raw name only moves AbbVie's usd (159,327,431.47, fails). "Made the most general payments" could mean record count (by count: AbbVie, Pfizer, AstraZeneca, Amgen, Novo Nordisk Inc); the usd answer shape resolves it. A corporate-family reading changes membership: J&J family (DePuy Synthes 61.50M + Janssen Biotech 30.45M + Janssen Pharma, Ethicon, Synthes … ≈ 115M) would rank #3 above Arthrex.
- Suggested fix: "Which 5 paying companies (reporting manufacturers, not corporate parents) made the largest total dollar value of general payments to physicians in PY2025?"

### q031 — WORDING GAP
- Gold: companies 1,757; names 1,854. Agents: both starter runs = gold.
- Findings: 96 of the 97 extra names are casing variants only ('ABBVIE INC.' vs 'AbbVie Inc.'): case-insensitive distinct names = 1,758; removing punctuation too = 1,757. No whitespace variants, no nulls. A careful analyst counting "distinct company names" would likely casefold and answer 1,758 (int, exact → fails). Also a second name column exists (`submitting_applicable_manufacturer_or_applicable_gpo_name`, 1,773 distinct).
- Suggested fix: "How many distinct paying companies (by making-payment ID) reported general payments in PY2025, and how many distinct spellings of the paying company's name appear exactly as reported, counting case differences as different?" Or change gold to case-insensitive (1,758) and say "ignoring capitalization".
