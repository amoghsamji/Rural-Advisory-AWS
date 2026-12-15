# Scheme matrix: every applicant combination checked against the official terms

Generated 15-12-2026 by `scripts/scheme_matrix_report.py`. Each combination is run through the finance engine and compared with an independent oracle (`tests/scheme_oracle.py`) whose values are typed from the official pages, not read from the rule files. The same matrix runs as `tests/test_scheme_matrix.py`.

## Result

| Scheme | Combinations | Disagree with oracle |
|---|---:|---:|
| National corporation loans (category × gender × income × cost) | 1,152 | 0 |
| PMEGP (category × gender × area × special status × cost × activity × age × education) | 139,968 | 0 |
| MUDRA (cost) | 12 | 0 |
| **Total** | **141,132** | **0** |

Axes: categories General, SC, ST, OBC, Minority and not stated; gender man, woman, transgender, not stated; family income ₹1 lakh, ₹4 lakh, ₹6 lakh, not stated; project costs ₹50,000, ₹1,40,000, ₹1,40,001, ₹2,29,000, ₹5,00,000, ₹10,00,000, ₹10,00,001, ₹20,00,000, ₹20,00,001, ₹25,00,000, ₹50,00,000, ₹50,00,001; activities flour mill, tailoring, dairy, goat rearing, kirana shop, mobile repair service; age 17, 18, not stated; 8th pass yes, no, not stated.

## 1. Which corporation each category is sent to

Family income ₹1 lakh, project cost ₹2,29,000.

| Category | Corporation | Result |
|---|---|---|
| General | — | none (no_corporation_for_category) |
| SC | NSFDC | NSFDC_TERM_LOAN: ₹2,06,100 at 8%, 26 qtrs of ₹10,243 |
| ST | NSTFDC | NSTFDC_TERM_LOAN: ₹2,06,100 at 6%, 20 qtrs of ₹12,004 |
| OBC | NBCFDC | NBCFDC_INDIVIDUAL: ₹1,94,650 at 8%, 27 qtrs of ₹9,400 |
| Minority | NMDFC | none (not_verified) |
| (not stated) | — | none (category_missing) |

General-category applicants have no national finance corporation; minorities' NMDFC terms are not yet verified from an official source, so none are shown; with no category stated, no corporation is chosen.

## 2. Corporation loan by project cost

Family income ₹1 lakh. ST is shown for a man (Term Loan) and a woman (AMSY applies while the loan is up to ₹1 lakh).

| Cost | SC (NSFDC) | OBC (NBCFDC) | ST man (NSTFDC) | ST woman (NSTFDC) |
|---|---|---|---|---|
| ₹50,000 | NSFDC_MICRO_FINANCE: ₹45,000 at 6.5%, 11 qtrs of ₹4,500 | NBCFDC_INDIVIDUAL: ₹42,500 at 7%, 15 qtrs of ₹3,246 | NSTFDC_TERM_LOAN: ₹45,000 at 6%, 20 qtrs of ₹2,621 | NSTFDC_AMSY: ₹45,000 at 4%, 20 qtrs of ₹2,494 |
| ₹1,40,000 | NSFDC_MICRO_FINANCE: ₹1,25,000 at 6.5%, 11 qtrs of ₹12,501 | NBCFDC_INDIVIDUAL: ₹1,19,000 at 7%, 15 qtrs of ₹9,089 | NSTFDC_TERM_LOAN: ₹1,26,000 at 6%, 20 qtrs of ₹7,339 | NSTFDC_TERM_LOAN: ₹1,26,000 at 6%, 20 qtrs of ₹7,339 |
| ₹1,40,001 | NSFDC_TERM_LOAN: ₹1,26,001 at 8%, 26 qtrs of ₹6,262 | NBCFDC_INDIVIDUAL: ₹1,19,001 at 7%, 15 qtrs of ₹9,089 | NSTFDC_TERM_LOAN: ₹1,26,001 at 6%, 20 qtrs of ₹7,339 | NSTFDC_TERM_LOAN: ₹1,26,001 at 6%, 20 qtrs of ₹7,339 |
| ₹2,29,000 | NSFDC_TERM_LOAN: ₹2,06,100 at 8%, 26 qtrs of ₹10,243 | NBCFDC_INDIVIDUAL: ₹1,94,650 at 8%, 27 qtrs of ₹9,400 | NSTFDC_TERM_LOAN: ₹2,06,100 at 6%, 20 qtrs of ₹12,004 | NSTFDC_TERM_LOAN: ₹2,06,100 at 6%, 20 qtrs of ₹12,004 |
| ₹5,00,000 | NSFDC_TERM_LOAN: ₹4,50,000 at 8%, 26 qtrs of ₹22,365 | NBCFDC_INDIVIDUAL: ₹4,25,000 at 8%, 27 qtrs of ₹20,525 | NSTFDC_TERM_LOAN: ₹4,50,000 at 6%, 20 qtrs of ₹26,211 | NSTFDC_TERM_LOAN: ₹4,50,000 at 6%, 20 qtrs of ₹26,211 |
| ₹10,00,000 | NSFDC_TERM_LOAN: ₹9,00,000 at 8%, 26 qtrs of ₹44,729 | NBCFDC_INDIVIDUAL: ₹8,50,000 at 8%, 27 qtrs of ₹41,049 | NSTFDC_TERM_LOAN: ₹9,00,000 at 8%, 20 qtrs of ₹55,041 | NSTFDC_TERM_LOAN: ₹9,00,000 at 8%, 20 qtrs of ₹55,041 |
| ₹10,00,001 | NSFDC_TERM_LOAN: ₹9,00,001 at 8%, 26 qtrs of ₹44,729 | NBCFDC_INDIVIDUAL: ₹8,50,001 at 8%, 27 qtrs of ₹41,049 | NSTFDC_TERM_LOAN: ₹9,00,001 at 8%, 20 qtrs of ₹55,041 | NSTFDC_TERM_LOAN: ₹9,00,001 at 8%, 20 qtrs of ₹55,041 |
| ₹20,00,000 | NSFDC_TERM_LOAN: ₹18,00,000 at 8%, 26 qtrs of ₹89,459 | NBCFDC_INDIVIDUAL: ₹17,00,000 at 8%, 27 qtrs of ₹82,098 | NSTFDC_TERM_LOAN: ₹18,00,000 at 10%, 20 qtrs of ₹1,15,465 | NSTFDC_TERM_LOAN: ₹18,00,000 at 10%, 20 qtrs of ₹1,15,465 |
| ₹20,00,001 | NSFDC_TERM_LOAN: ₹18,00,001 at 8%, 26 qtrs of ₹89,459 | NBCFDC_INDIVIDUAL: ₹17,00,001 at 8%, 27 qtrs of ₹82,098 | NSTFDC_TERM_LOAN: ₹18,00,001 at 10%, 20 qtrs of ₹1,15,465 | NSTFDC_TERM_LOAN: ₹18,00,001 at 10%, 20 qtrs of ₹1,15,465 |
| ₹25,00,000 | NSFDC_TERM_LOAN: ₹22,50,000 at 8%, 26 qtrs of ₹1,11,823 | NBCFDC_INDIVIDUAL: ₹21,25,000 at 8%, 27 qtrs of ₹1,02,623 | NSTFDC_TERM_LOAN: ₹22,50,000 at 10%, 20 qtrs of ₹1,44,331 | NSTFDC_TERM_LOAN: ₹22,50,000 at 10%, 20 qtrs of ₹1,44,331 |
| ₹50,00,000 | NSFDC_TERM_LOAN: ₹45,00,000 at 8%, 26 qtrs of ₹2,23,647 | NBCFDC_INDIVIDUAL: ₹25,00,000 at 8%, 27 qtrs of ₹1,20,733 | NSTFDC_TERM_LOAN: ₹45,00,000 at 10%, 20 qtrs of ₹2,88,662 | NSTFDC_TERM_LOAN: ₹45,00,000 at 10%, 20 qtrs of ₹2,88,662 |
| ₹50,00,001 | none (cost_above_ceiling) | NBCFDC_INDIVIDUAL: ₹25,00,000 at 8%, 27 qtrs of ₹1,20,733 | none (cost_above_ceiling) | none (cost_above_ceiling) |

## 3. Family-income limits

Project cost ₹2,29,000.

| Category | Income ₹1 lakh | Income ₹4 lakh | Income ₹6 lakh | Not stated |
|---|---|---|---|---|
| SC | eligible | eligible | income_above_limit | eligible |
| OBC | eligible | eligible | income_above_limit | eligible |
| ST | eligible | income_above_limit | income_above_limit | eligible |

Limits: NSFDC ₹5 lakh, NBCFDC ₹5 lakh, NSTFDC ₹3 lakh (NSTFDC's site also gives ₹98,000 rural / ₹1,20,000 urban; the answer tells the applicant the SCA will confirm). When income is not stated, the loan is shown with the limit as a condition ("For: SC applicants with family income up to ₹5,00,000").

## 4. PMEGP subsidy by applicant

Dairy (allowed activity), project cost ₹2,29,000, age 30.

| Applicant | Rural | Urban |
|---|---|---|
| General man (not ex-serviceman / PH) | 25% = ₹57,250; own ₹22,900; bank ₹2,06,100 | 15% = ₹34,350; own ₹22,900; bank ₹2,06,100 |
| General woman | 35% = ₹80,150; own ₹11,450; bank ₹2,17,550 | 25% = ₹57,250; own ₹11,450; bank ₹2,17,550 |
| SC / ST / OBC / Minority man | 35% = ₹80,150; own ₹11,450; bank ₹2,17,550 | 25% = ₹57,250; own ₹11,450; bank ₹2,17,550 |
| General man, ex-serviceman or PH | 35% = ₹80,150; own ₹11,450; bank ₹2,17,550 | 25% = ₹57,250; own ₹11,450; bank ₹2,17,550 |
| General man, special status not stated | not computed (asks first) | not computed (asks first) |

| Activity | PMEGP result |
|---|---|
| flour mill | eligible |
| tailoring | eligible |
| dairy | eligible |
| goat rearing | not eligible: animal_husbandry |
| kirana shop | not eligible: trading |
| mobile repair service | eligible |

Age 17 is not eligible (para 4.1(i)); above ₹10 lakh (manufacturing) or ₹5 lakh (other) the applicant must be 8th pass (para 4.1(iii)); subsidy is computed on at most ₹50 lakh (manufacturing) or ₹20 lakh (other); above ₹20 lakh for a non-manufacturing unit the amount is left to the DIC.

## 5. MUDRA category by project cost

| Cost | Category | Max loan |
|---|---|---|
| ₹50,000 | Shishu | ₹50,000 |
| ₹1,40,000 | Kishore | ₹1,40,000 |
| ₹1,40,001 | Kishore | ₹1,40,001 |
| ₹2,29,000 | Kishore | ₹2,29,000 |
| ₹5,00,000 | Kishore | ₹5,00,000 |
| ₹10,00,000 | Tarun | ₹10,00,000 |
| ₹10,00,001 | Tarun Plus | ₹10,00,001 |
| ₹20,00,000 | Tarun Plus | ₹20,00,000 |
| ₹20,00,001 | Tarun Plus | ₹20,00,000 |
| ₹25,00,000 | Tarun Plus | ₹20,00,000 |
| ₹50,00,000 | Tarun Plus | ₹20,00,000 |
| ₹50,00,001 | Tarun Plus | ₹20,00,000 |

Tarun Plus (₹10–20 lakh) is only for borrowers who repaid an earlier Tarun loan; the answer says so. MUDRA's interest rate and own share are set by the bank, so none is shown.

## 6. Freshness of each scheme's terms on the report date

| Scheme | Status | Last verified | Review by | Valid until |
|---|---|---|---|---|
| NSFDC loans (Scheduled Castes) | CURRENT | 15-12-2026 | 15-03-2027 | — |
| NBCFDC loans (Backward Classes) | CURRENT | 15-12-2026 | 15-03-2027 | — |
| NSTFDC loans (Scheduled Tribes) | CURRENT | 15-12-2026 | 15-03-2027 | — |
| PMEGP subsidy | EXPIRED | 15-12-2026 | 15-03-2027 | 31-03-2026 |
| MUDRA loans | CURRENT | 15-12-2026 | 15-03-2027 | — |

PMEGP is EXPIRED: its approved period ended on 31-03-2026 and no continuation had been published when last checked. Every PMEGP figure in the bot, the DPR and the website carries that warning.


Full corporation matrix: `docs/scheme_matrix_corporation.csv` (1,152 rows).
