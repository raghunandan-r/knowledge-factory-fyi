# Gold audit B (q035–q064 subset)

Read-only audit. Every number below comes from read-only DuckDB queries on `data/warehouse.duckdb`. Agent answers were re-graded with `eval/grader.grade` against the current `data/gold_results`.

Cross-cutting (affects q041 and q055): `eval/bronze_pin.json` does not exist, and no gold JSON has a `bronze` key. The grader docstring counts on that pin to stop an NPPES weekly update from quietly moving NPPES answers, so for now nothing does. NPPES in bronze holds `npidata_pfile_20050523-20261102.csv` (9,872,894 rows) plus `npidata_pfile_20261109-20261115.csv` (29,288 rows). No file for 11/03–11/08 is applied. That may be a real gap; check it before pinning.

### q035 — OK
- Gold: month 2, $316,382,288.54. Agents: both arms gave exactly this.
- Findings: February leads May ($254.1M) by 24%, so there is no tie. Calendar 2024 and PY2024 give the same February total, and no PY2025 record is dated in 2024. Gold groups by month without filtering on year. That is safe today, because no PY2024 record is dated in February of another year. Wording: "physicians" is stated. A reading that includes NPPs or all recipients gives $335M or $390M, which the grader rejects.
- Suggested fix: none needed. For robustness, add `AND year(...) = 2024` to the SQL.

### q036 — OK
- Gold: 305 records, $1,301,839.46 (all recipient types). Agents: 305 / $1,301,839.46 (two starter runs). The raw run gave no answer.
- Findings: `Dispute_Status_for_Publication` holds only Yes/No, and there is one publication per PY. The question names no recipient type, so including all types follows from plain English. Physicians only would give 174 / $218,743.31, and the grader tells the two apart.

### q037 — OK (minor tolerance note)
- Gold: $261,870,727.70, $294,814,597.28, 12.5802%. Agents: exact match (two starter runs). The raw run gave no answer.
- Findings: there is one `Food and Beverage` string and no variants, and calendar year equals program year for these records (8 junk rows dated year 0002 in PY2024 don't touch 2023 or 2025). The percent tolerance is ±0.01, so 12.58 passes but 12.6 fails. Rounding a correct answer to one decimal therefore fails.
- Suggested fix: append "(percent change to two decimals)", or set `tolerance: {percent_change: 0.001}`.

### q040 — OK
- Gold: 3,259. Agents: 3,259 (both arms).
- Findings: the state is only ever stored as `CA`, and every physician record has a profile ID. Threshold: 4 physicians sit at exactly $10,000.00 (3,263 with >=). "More than" is stated, so the answer is settled. Alternatives: grouping by NPI gives 3,251, and totalling all states for any physician with a CA record gives 3,536. The question settles both ("on records listing a California address"). Grouping by profile ID versus NPI is unstated, but NPI is blank on only a few records.

### q041 — WORDING GAP, NPPES-VOLATILE
- Gold: npis 7,492, paid 6,515. Agents: starter 7,492 / 6,515. Raw 7,460 / 6,488 (it excluded every NPI that has a deactivation date).
- Findings: the SQL is correct. Each NPI has exactly one 'Y' switch, no deactivated-and-not-reactivated NPI carries a taxonomy (all 360,649 such rows are blank), and no reactivation date falls before its deactivation date. The whole 32-NPI gap between the arms is reactivated NPIs: the gold counts them as active, the raw agent did not. "Active" is the unstated choice. The gold reading is right, but the question doesn't say it.
- **NPPES dependence:** 22 of the 7,492 NPIs come from the weekly file. Any further weekly update (new IC registrations, taxonomy changes, deactivations) moves both numbers, and with no bronze pin nothing flags the stale gold.
- Suggested fix: "How many individual-provider NPIs in the NPPES file loaded in the warehouse are currently active (never deactivated, or reactivated since) and list interventional cardiology as their primary taxonomy, and how many of them received any PY2025 general payment?" Pin NPPES before the freeze, or move this question to a frozen NPPES snapshot.

### q042 — WORDING GAP (company grain)
- Gold: 254 rows (one per making-payment ID), total $1,821,071.66. Agents: dev-rest starter returned 256 rows and failed on the row count. The free-dev-rest arms gave no answer.
- Findings: 254 IDs carry 256 names. The two extra names are case variants: Vertex Pharmaceuticals Incorporated / VERTEX PHARMACEUTICALS INCORPORATED and TOPCON HEALTHCARE / Topcon Healthcare. The agent kept these as separate rows. If its rows are merged by `norm_str`, the agent's answer matches all 254 gold rows, so the gold and the key matching are sound. After normalisation, no two gold rows collide, and no row's name list holds two different normalised names. The VT state values are clean.
- Unstated choice: what "company" means. Gold uses the reporting entity, so it keeps Janssen Biotech / Janssen R&D / Janssen Scientific Affairs / Janssen Pharmaceuticals, Merck KGaA / Merck Healthcare KGaA / MSD, Novo Nordisk Inc / Novo Nordisk AS, Regeneron x2, Cook x2, Bayer x2, J&J Vision x2, and Medical Device Business Services (a J&J entity) as separate rows. An analyst who groups by parent company produces fewer rows and fails the whole table. Name risk: "Smith & Nephew" normalises to "smith and nephew", while the data's "Smith+Nephew, Inc." normalises to "smith nephew", so they don't match.
- Suggested fix: "List every paying company (each manufacturer or GPO as it reports itself in Open Payments; don't combine affiliates of one parent) that made a general payment to a physician with a Vermont address in PY2025, with each company's total." Add common spellings, such as "Smith & Nephew", as accepted name variants.

### q046 — WORDING GAP, TOLERANCE
- Gold: Body Imaging $107,749.10, Adult Reconstructive Ortho $73,454.78, … #10 Pediatric Dermatology $17,199.38. Agents: starter matched. Raw failed: it grouped by NPI and dropped blank-NPI rows, which gives #1 $108,462.18 (+0.66%), #5 +0.75% and #9 +0.06%. Its names and order were all correct.
- Findings: three choices the question leaves open:
  1. Which specialty slot. Gold uses Specialty_1 only; the question says "specialties".
  2. Granularity. Gold uses the full taxonomy string, not the parent specialty.
  3. Multi-specialty physicians. 666,748 physicians make 834,977 (physician, Specialty_1) pairs, so about 20% have more than one. Gold counts such a physician in every specialty their records carry. Assigning each physician one specialty (the most frequent) gives a different list: Body Imaging $115,321, Plastic Head & Neck moves to #3 at $69,400, Pediatric Dermatology to #5, and Hepatology enters the top 10.
  - On top of these, the choice of person ID (profile versus NPI) alone moves #1 by 0.66%, far outside ±$1.
  - Gaps between neighbouring ranks are all above 4%. #10 versus #11 (Neurological Surgery, $16,180.79) is 6.3%. Two specialties sit at exactly n=100, but both are far below the top 10 (about $11.7K).
- Suggested fix: "By primary specialty (the first specialty listed, as the full specialty string), which 10 specialties had the highest PY2025 general payment dollars per paid physician, among specialties with at least 100 paid physicians? Count a physician in every primary specialty that appears on their records." Optionally set `tolerance: {usd_per_physician: 0.01}` so the ID choice alone doesn't fail an answer.

### q051 — WORDING GAP
- Gold: 1,066. Agents: reworded raw 1,066 x3, reworded starter 1,066 x2 and 1,053 x1 (counted records). Pilot v1 gave 1,095 and 1,108 (CME category included, before the rewording).
- Findings: the SQL matches the expert_note, and grouping by ID, by lowercased name, or by NPI all give 1,066. The other units give 1,053 (records) and 429 (distinct payment dates); any company instead of a single one gives 2,002. Threshold: 97 physicians reach exactly 25 with some company (989 with >25). "25 or more" is stated.
- The word "talks" does not match what the gold counts. The category also covers device faculty and proctoring work. Boston Scientific's 95 qualifying pairs hold 4,250 records on only 1,424 distinct dates, with several fee instalments on one day (for example 8 records on 11/20/2025 for one physician). Gold counts discrete payments (the sum of Number_of_Payments), which is defensible as the GRAIN trap. But "talks" invites counting events or dates, which the data can't identify.
- Suggested fix: "In PY2025, how many physicians received 25 or more separate payments from a single company for speaking or faculty services outside accredited or certified continuing-education programs?" ("Separate payments" keeps the bundling trap.)

### q053 — OK
- Gold: 3,250. Agents: free-dev-rest starter 3,250. Dev-rest starter 2,847 (counted records).
- Findings: the SQL matches the definition. Counting records instead gives 2,847, and distinct dates give 1,343, so the GRAIN trap separates methods clearly. Threshold: 226 physicians reach exactly 50 with some company (3,024 with >50); "50 or more" is stated. The plain word "transfers" is the Open Payments term for a payment, and a record can bundle several of them, so the trap is something the data hides.

### q055 — OK (fixed earlier). Low NPPES risk.
- Gold: 2,218 records, $3,819,888.69. Agents: both arms gave exactly this.
- Findings: the answer has 12 records with a same-day deactivation (excluded: "before" is strict) and 4 with a same-day reactivation (excluded). Using <= would give 2,230. Another 148 records have a reactivation after the payment date and correctly count. 20 records have an NPI missing from NPPES. Every matched NPPES row comes from the full file, none from the weekly file. A future weekly update can't add records, because any new deactivation date falls after every payment date. It could remove some: if an NPI that was reactivated is deactivated again, its old deactivation date may be overwritten. Pin NPPES anyway.

### q057 — OK
- Gold: 72.1089%. Agents: 72.1089 and 72.11 (both pass).
- Findings: clinical records split into 588,193 with a NULL identifier ($6.78B), 340,560 with a valid NCT ID, and 1 record with a lowercase `nct05216250` ($6.16), which the gold counts as "no identifier". That record's effect is negligible. Preclinical holds only Yes/No, and there is one publication. Weighting by records instead would give 63.33%, but the question says "dollars". Rounding to 72.1 still passes.

### q059 — OK (name-variant note)
- Gold: {Smith+Nephew, ZIMVIE, Paratek}. Agents: the same set (both arms).
- Findings: the margins are huge. The three companies are 99.9–100% CHANGED, and the next company with at least 10,000 records sits near 0%. Counting NEW as changed would push Medtronic only to 45.8%, still under half. Grouping by ID, by name, or physicians only gives the same set. Risk: an agent writing "Smith & Nephew" fails `norm_str` ("smith and nephew" versus "smith nephew").
- Suggested fix: add "Smith & Nephew" (and "ZimVie") as accepted variants in the gold list.

### q062 — OK (traps not tested)
- Gold: paid 144, no_row 19. Agents: both arms gave 144 / 19.
- Findings: the only product spelling is `OZEMPIC`. No NPI is blank, the Part D NPI list holds no NULL (so NOT IN is safe), and no physician sits within $0 of the threshold (4 within ±$100). There are no CME-speaker or Honoraria records for Ozempic, so how "speaking" is read doesn't matter. Including NPPs would give 150 / 19. However, slot 1 only gives the same 144 / 19, so the WIDE trap doesn't discriminate. The SUPPR point ("no row" doesn't mean "never prescribed") lives only in notes and is not graded.
- Suggested fix: none for the gold. Retag as RTYPE/SUPPR, or accept that it tests little.

### q064 — OK
- Gold: 10,413,554 / 9,930,484 / 483,070. Agents: raw exact. Starter invented a national figure of 10,430,484 because the starter layer lacks the by-geography table (a gap in the layer, not in the gold).
- Findings: there is one National row for 2024. Summing the State rows gives 10,413,544, 10 short, which fails an exact int. "CMS's national total" points to the National row, so this is acceptable. The minimum Tot_Clms in the prescriber file is 11, consistent with suppression of smaller rows.
