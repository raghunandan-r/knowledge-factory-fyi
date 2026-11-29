# Draft-question check against bronze (2026-11-26)

Data: Open Payments release `P06302026_06032026` (all of PY2023-2025), NPPES full file through 2026-11-02 plus weekly 2026-11-09..15 (9,902,182 rows, NPI unique), Part D DY2023/DY2024.
"Physicians" = `covered_recipient_type = 'Covered Recipient Physician'`; amounts cast to DECIMAL(18,2). Read-only queries; no repo files changed.
Gap % = (rank k minus rank k+1) / rank k.

## A. Near ties and degenerate answers

### q016: top device PY2024 (held-out): PROBLEM
- Device indicator value is exactly `Device` (see B). Rank by product name (upper/trim), each record counted once per device:
  1. `ARTHREX` $80,548,629.93 (1,175 records), 2. `DA VINCI SURGICAL SYSTEM` $54,287,992.27, 3. `ATTUNE` $30,737,080.49. Gap 1-2 is 32.6%, so no tie.
- **The winner isn't a device.** `ARTHREX` is the company name typed into the product field: $80.36M of the $80.55M is Arthrex, Inc. **Royalty or License**. The question asks "which medical device", and a careful agent will reasonably skip it.
- **Name variants split da Vinci:** `DA VINCI SURGICAL SYSTEM` $54.29M + `DAVINCI XI` $18.83M + `DA VINCI SP` $1.03M = $74.15M, still below Arthrex (8% gap).
- Leaving out royalties: da Vinci Surgical System $54,192,443.81 comes first, then DAVINCI XI $18.8M and INVISALIGN $16.6M.
- Physicians only, instead of all recipients: Arthrex $80,302,420.02, then da Vinci $49.1M. Same winner, but the amount changes. The expert_note doesn't say which recipient types count.
- Fix: say whether royalties count and which recipients count, and say whether product names are taken as reported. Or ask for "the product name listed as a device".

### q033: top Intuitive Surgical physician PY2025 (held-out): OK
- One making-payment ID, 100000005384 ('INTUITIVE SURGICAL, INC.').
- Top physician: profile 1009455, NPI 1699095125, $578,150.71. Next is $465,069.47, a 19.6% gap. The other gaps in the top 6 are 11.3%, 26.1%, 14.4% and 2.9%. Every top profile has one NPI.

### q034: physicians with more than 10 companies PY2025 (held-out): OK (but the ENTITY trap barely bites)
- Using `> 10` distinct making-payment IDs: **79,476**. Exactly 10: 12,343, so `>= 10` gives 91,819, a large difference that the grader catches. Exactly 11: 10,537. The maximum is 73.
- Grouping by company name instead of ID gives 79,489, only 13 more. The ENTITY trap bites by 0.02%. It still fails under exact-int grading, but by accident rather than by a real misunderstanding.

### q052: top-5 median speaker fee (held-out): NEAR TIE
- Physicians, speaker nature as in q051. 65 companies have at least 500 speaker payments. 9 companies sit at 450-550 payments, and Tarsus (595) is in rank 6.
- Ranking (median fee per record):
  1. Arthrex $5,775.00
  2. Merck Sharp & Dohme $5,220.00
  3. Mallinckrodt Hospital Products $4,400.00
  4. Takeda $4,381.00
  5. Ipsen $4,312.00
  6. Tarsus $4,200.00
  7. Jazz $4,092.00
- **Rank 3 vs 4 differ by 0.43%** (below 1%). Rank 4 vs 5 differ by 1.57%, and rank 5 vs 6 by 2.6%.
- A record-level median and a transfer-level median agree here: every top company has payments == records (Number_of_Payments is always 1 for speakers). `quantile_cont` and `quantile_disc` also agree. Medians are round fee tiers, which is how near ties arise.
- If this is kept, drop to k=3 with a gap check, or grade the set rather than the order.

### q054: travel abroad PY2025 (held-out): PROBLEM (tolerance)
- Countries other than 'United States' and 'United States Minor Outlying Islands' total **$25,568,940.24**.
- **'Virgin Islands' (5 rows, $100.00, city 'Saint Thomas') is the US Virgin Islands**, so it belongs inside the US: **$25,568,840.24**. The answer is above $1,000, so the tolerance is ±1, and the $100 decides pass or fail. The expert_note has to name 'Virgin Islands'.
- 'United States Minor Outlying Islands' is misused: its 18 rows ($7,301.88) have cities San Juan, St. Thomas Island, Puerto Rico and Irvine. Treating it as US, as the note says, is still right.
- Puerto Rico, Guam and the USVI also appear as country 'United States' with state PR/GU/VI/MP (1,103 rows). That's fine.
- Top 3 countries: Germany $3,174,448.43, Spain $2,311,738.17, France $2,060,193.59. The next is Ireland at $1,730,363.33. Gaps are 27.2%, 10.9% and 16.0%, so no ties.
- There are 96 distinct countries and no blank country values.

### q058: third-party entity payments PY2025 (held-out): OK, with one wording risk
- Physicians with `Third_Party_Payment_Recipient_Indicator = 'Entity'`: 110,120 records, **$342,681,426.58**. 'Individual' is $15.35M.
- Top company: Stryker Corporation (100000010503) $39,141,904.42. Next is Medtronic at $30,921,782.25, a 21.0% gap.
- Rank 3 vs 4 (AbbVie $22.52M vs DePuy Synthes $22.42M) differ by 0.47%. That doesn't matter for top-1. AbbVie has 2 name strings under one ID.
- Wording risk: 8,099 of these records ($30,591,064.05) have `Third_Party_Equals_Covered_Recipient_Indicator = 'Yes'`. There the entity is the physician's own company, so "instead of the physician" is arguable. The expert_note should say they're included.

### q017: physicians with more than one specialty PY2025 (held-out, count): DEGENERATE
- **Answer = 2.** Specialty_2 through Specialty_6 are almost empty in every year. Non-empty Specialty_2 records: 6 in PY2023, 5 in PY2024 and 27 in PY2025, across all recipient types.
- The interesting version of the question is different: **130,131 physicians have more than one distinct Specialty_1 across their PY2025 records.** Replace the question or redefine it.

### q027: distinct physicians in any PY2025 file (held-out, count): OK
- Total **673,159**. By source: general 666,748, research recipient 4,722, physician PI 31,087, ownership 2,223.
- Including NPP principal investigators gives 673,366 (+207). The note says physicians, so `PI_type = 'Covered Recipient Physician'` should be stated in the gold.
- Ownership primary types include dentists (124), podiatrists (64), optometrists (4) and chiropractors (2). These are statutory "physicians", which is consistent with the general file.

### q044: physicians named Smith PY2025 (held-out, count): OK
- Upper/trim exact 'SMITH': **3,169**. Case-sensitive 'SMITH' gives 3,130 and 'Smith' gives 287, so case-insensitive matching matters.
- Using LIKE '%SMITH%' gives 3,511 (Goldsmith 44, Smithson 15, …). Hyphenated names such as 'CHANG-SMITH' or 'SMITH-HARRISON' fall outside the exact rule, which is fine but should be stated.
- 51 Smith profile IDs carry more than one last name across records.

## B. verify items

### q005: NP label: RESOLVED
`Covered_Recipient_Primary_Type_1 = 'Nurse Practitioner'`. PY2025 NPP distinct profile IDs by primary type:

| Primary type | Profile IDs |
|---|---|
| Nurse Practitioner | **247,615** |
| Physician Assistant | 98,764 |
| CRNA | 20,925 |
| Certified Nurse-Midwife | 5,107 |
| Clinical Nurse Specialist | 2,811 |
| Anesthesiologist Assistant | 977 |

### q007: NEW vs ADD: RESOLVED, but the question is DEGENERATE as worded
- Methodology Table 2 says NEW = "submitted during the most recent submission window and is being published for the first time". ADD = "submitted prior to the most recent submission window but was not eligible for publication until the current publication".
- The data value is `ADD`, not 'ADDED'. 'ADDED' appears only in the field description.
- Change_Type counts, general file:

| PY | NEW | ADD | CHANGED | UNCHANGED |
|---|---|---|---|---|
| 2023 | 33,653 | 0 | 145,835 | 14,554,633 |
| 2024 | 273,413 | **0** | 151,161 | 15,074,113 |
| 2025 (first publication) | 16,126,871 | 4,985 | 0 | 0 |

- Research file PY2024 has ADD 43,737. Ownership has no ADD in any year.
- **For PY2024 general, "added" = ADD gives 0.** If the gold uses ADD, the answer is trivially 0. An agent reading "added" as plain English would use NEW (273,413) or NEW + ADD.
- Fix: ask for `{changed, new}`, or define added = NEW + ADD = 273,413 and say so in the expert_note. Changed = 151,161.

### q009: archived PY2023 first publication: NOT AVAILABLE (as far as I could find)
- The CMS metastore (openpaymentsdata.cms.gov, 74 datasets) lists only release P06302026_06032026 for PY2023. Plain curl to that API is blocked as bot traffic, so I read it through WebFetch.
- The cms.gov archived page holds closed program years only.
- HEAD requests on download.cms.gov for likely June 2024 first-publication names all return 404. I tried `PGYR2023_P06{26,27,28,30}2024_{05,06}{01..31}2024.zip`, and the commonly cited `PGYR2023_P06282024_06122024` as both zip and csv.
- **These do exist (HEAD 200):**
  - `PGYR2023_P06302025_06162025.zip` (818,609,848 bytes): PY2023 as republished in June 2025.
  - `PGYR2024_P06302025_06162025.zip` (835,454,277 bytes): **PY2024's first publication**.
- Recommendation: replace q009 with "PY2024, first publication (June 2025) vs current". The current one is already in bronze, and CMS publishes the release ID for the first publication. The alternative is "PY2023, June 2025 vs June 2026". Either needs one extra file synced into bronze, as a separate `_release`.

### q016: device indicator: RESOLVED
Values are exactly `Biological`, `Device`, `Drug` and `Medical Supply`, plus NULL, in every year and slot. PY2024 slot 1 has Device 3,200,678 and Medical Supply 86,864. Adding Medical Supply doesn't change the top 6.

### q030: skipped as instructed.

### q041: 207RI0011X: PRESENT
- 12,298 NPPES rows carry it in some slot: 9,495 entity type 1, 45 with a deactivation date, and 46 from the weekly file.
- Open Payments uses the matching NUCC string 'Allopathic & Osteopathic Physicians|Internal Medicine|Interventional Cardiology' (7,331 PY2025 physicians). The code is live in the data.
- I didn't fetch the NUCC list itself.

### q045: cardiology strings in PY2025 Specialty_1: RESOLVED, but seed:specialty_groups doesn't exist yet
- Internal Medicine cardiology strings (physicians, distinct profile IDs, USD):

| Specialty_1 (after 'Allopathic & Osteopathic Physicians\|Internal Medicine\|') | Physicians | USD |
|---|---|---|
| Cardiovascular Disease | 22,526 | $85,537,989.84 |
| Interventional Cardiology | 7,331 | $43,969,573.71 |
| Clinical Cardiac Electrophysiology | 3,287 | $34,716,431.63 |
| Advanced Heart Failure and Transplant Cardiology | 1,026 | $9,533,768.02 |
| Adult Congenital Heart Disease | 57 | $91,821.53 |

- These five sum to **$173,849,584.73**.
- Borderline strings outside Internal Medicine:
  - `Pediatrics|Pediatric Cardiology`: 1,214 physicians, $3,251,196.47.
  - `Nuclear Medicine|Nuclear Cardiology`: 175 physicians, $263,064.04.
- Adding both gives $177,363,844.24. Either way, the seed has to decide pediatric and nuclear cardiology explicitly.
- No seed files are committed yet (`git ls-files` shows no seeds). q030, q032, q045, q047, q049 and q050 depend on them.

## C. New journalist questions

### q065: speaker programs ≥ $100k PY2025: OK
- Answer: **1,320** physicians, out of 22,760 paid speakers.
- Exactly $100,000.00: 1 physician, so `>` gives 1,319. The answer is an int graded exactly, so the wording "or more" must stay.
- 199 physicians fall within $95k-$105k: 19 in $99k-$100k and 21 in $100k-$101k.
- Adding CME speaking ('Compensation for serving as faculty or as a speaker for a medical education program') gives 1,383. That makes a good discriminator.

### q066: PY2024 excluding royalty: OK, with one ambiguity
- Total $2,503,044,925.94. Excluding royalty: **$2,007,009,715.90**. Royalty or License: $496,035,210.04, a **19.82%** share (19.8173).
- There is exactly one royalty nature value and no NULL natures.
- "Physicians" has to be in the expert_note; the question says it, which is fine.

### q067: ≥ $1M across PY2023-2025: OK
- By profile ID: **789**. By NPI: 782; 7 of the ≥$1M profiles have no NPI on any record.
- Profile ID is stable across years: only 4 profile IDs carry more than one NPI, and only 6 NPIs map to more than one profile ID.
- 97 physicians sit at $0.95M-$1.05M, 12 of them in $990k-$1M.
- Single-year counts: 165, 163 and 175. Summing years instead of people would be badly wrong, so it's a good trap.

### q068: paid in all 3 years vs only 1: OK
- By profile ID: all three years **409,387**, exactly one year **303,018**, two years 211,156. Total 923,561.
- By NPI: 409,168 / 299,996 / 210,184. Different, so the identifier must be specified (profile ID per the conventions).

### q069: ≥ 100 distinct payment dates PY2025: OK
- Answer: **11,021**.
- 3,438 physicians sit at 95-105: exactly 100 is 348 and exactly 99 is 331. `> 100` gives 10,673, so the wording is load-bearing but unambiguous.
- Maximum is 259. All dates are MM/DD/YYYY and within 2025.

### q070: GLP-1 total PY2025: AMBIGUOUS recipient scope
- Raw spellings are clean, with one spelling per brand and no generics or suffixes found:

| Spelling | Slots |
|---|---|
| `Ozempic` | 262,039 |
| `MOUNJARO` | 187,419 |
| `ZEPBOUND` | 186,426 |
| `Wegovy` | 183,294 |
| `Rybelsus` | 161,521 |
| `Saxenda` | 2,536 |
| `TRULICITY` | 74 |
| `BYETTA` | 60 |
| `Victoza` | 22 |

- **No 'Bydureon' at all in PY2025.** Novo uses title case and Lilly upper case, so matching must be case-insensitive. Case-insensitive exact matching and substring matching give the same result.
- Distinct records, counted once each:
  - All recipients: **$48,235,887.17** (678,051 records).
  - Physicians only: **$39,411,738.55** (389,218 records).
- The question doesn't say "to physicians". That 18% difference must be fixed in the wording.
- Per-brand totals for physicians sum to more than the total, because records list several brands. Ozempic is $13.30M and Zepbound $10.57M.

## D. Data stability (would a later sync change the answer?)

- **Every Open Payments question changes with the next CMS publication**, whether the January refresh or the June 2027 publication. All PY2023-2025 records stay editable. That covers q005, q007, q016, q017, q027, q033, q034, q044, q045, q052, q054, q058 and q065-q070. q067 and q068 span all three years, so a change in any year moves them.
- **Most fragile are the Change_Type questions** q007, q010 and q059. On the next publication every value is re-based: PY2025 becomes CHANGED/UNCHANGED/ADD and PY2024's NEW turns into UNCHANGED. q009 is fragile in the same way.
- Gold results must be pinned to `_release = 'P06302026_06032026'`, and bronze sync should be frozen for the life of eval-v1, or each new release becomes a new eval version.
- **NPPES weekly updates** change q041 (46 matching rows came from the weekly file), q048 and q055. None of the held-out questions checked here use NPPES.
- **Part D** is one file per data year, but CMS re-versions files: prescriber_2023 is v20, modified 2026-08-03. This affects q060-q064 only.
