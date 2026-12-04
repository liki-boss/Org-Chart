# Evaluation report

_Generated 2026-12-03T23:33:46 by `run.py`. All numbers are on companies the model never saw: 162 held-out test companies, plus a separate stress set of 120 companies._

Operating point: direct lines need calibrated confidence ≥ **0.87**, "reports up through" lines ≥ **0.79**. Both were picked on 146 calibration companies to reach 95% precision.

## Headline

| | records | lines correct | direct lines exact | exact manager found | correct line (any level) | wrong lines / 100 people |
|---|---:|---:|---:|---:|---:|---:|
| Test companies | 37,229 | 95.1% | 94.0% | 13.0% | 70.3% | 3.5 |
| Stress set (shifted) | 24,735 | 88.0% | 86.1% | 8.8% | 46.0% | 5.6 |
| Stress set: titles in unseen phrasing | 4,161 | 87.8% | 79.3% | 6.9% | 43.1% | 5.5 |

Test: 95% company-bootstrap intervals (162 companies): lines correct 93.8%–96.1%, correct line (any level) 66.4%–74.0%, wrong / 100 2.8–4.4.

Stress: 95% company-bootstrap intervals (120 companies): lines correct 85.4%–90.4%, correct line (any level) 41.7%–50.2%, wrong / 100 4.6–6.8.

## Throughput and tiers (one CPU core)

| stage | records | seconds | records / s |
|---|---:|---:|---:|
| tier 1: parse, dedupe, exclusions (all 520 companies) | 112,749 | 57.1 | 1,975 |
| tier 2: rank, chain of command, decide (test companies) | 37,229 | 32.4 | 1,149 |

8.9% of records have a title tier 1 can't read confidently (5,919 unique strings). Sending all of them once to gemini-3.5-flash-lite is estimated at $0.12; answers are cached, so repeat titles cost nothing.

## Gemini title reader: with vs without (same seeds, splits and target)

The product reads titles with the rules and fills the ones they can't read from Gemini's answers. The rules-only rows come from `run.py --title-tier none`.

| | records | lines correct | direct lines exact | exact manager found | correct line (any level) | wrong lines / 100 people |
|---|---:|---:|---:|---:|---:|---:|
| Test: rules only | 37,229 | 95.6% | 95.0% | 12.0% | 71.5% | 3.1 |
| Test: with Gemini (the product) | 37,229 | 95.1% | 94.0% | 13.0% | 70.3% | 3.5 |
| Stress: rules only | 24,735 | 88.1% | 88.5% | 7.7% | 46.5% | 5.6 |
| Stress: with Gemini (the product) | 24,735 | 88.0% | 86.1% | 8.8% | 46.0% | 5.6 |
| Stress `dialect` titles: rules only | 4,161 | 86.5% | 80.5% | 5.9% | 42.9% | 6.2 |
| Stress `dialect` titles: with Gemini | 4,161 | 87.8% | 79.3% | 6.9% | 43.1% | 5.5 |
| Stress `typo` titles: rules only | 1,354 | 88.0% | 84.5% | 7.1% | 47.4% | 5.8 |
| Stress `typo` titles: with Gemini | 1,354 | 88.0% | 86.2% | 8.6% | 47.2% | 5.8 |
| Stress `vague` titles: rules only | 323 | 87.5% | 100.0% | 2.0% | 41.6% | 5.6 |
| Stress `vague` titles: with Gemini | 323 | 86.2% | 100.0% | 3.6% | 45.5% | 6.8 |
| Stress `generic` titles: rules only | 659 | 71.3% | 75.0% | 0.5% | 12.0% | 4.7 |
| Stress `generic` titles: with Gemini | 659 | 64.9% | 80.0% | 0.6% | 11.2% | 5.9 |
| Stress `missing` titles: rules only | 696 | 84.7% | 90.0% | 1.3% | 15.5% | 2.7 |
| Stress `missing` titles: with Gemini | 696 | 83.2% | 92.3% | 1.8% | 12.4% | 2.4 |

## Real-data hold-out (frozen unless stated)

| | records | lines correct | direct lines exact | exact manager found | correct line (any level) | wrong lines / 100 people |
|---|---:|---:|---:|---:|---:|---:|
| AdventureWorks: rules only | 290 | 89.7% | 10.5% | 7.6% | 81.3% | 9.3 |
| UK tune half (4 departments): rules only | 1,459 | 19.7% | 12.5% | 0.2% | 3.2% | 12.8 |
| UK tune half (4 departments) + civil-service ladder: rules only | 1,459 | 57.5% | 68.3% | 1.9% | 22.1% | 16.2 |
| UK test half (8 departments) + civil-service ladder: rules only | 2,048 | 77.6% | 29.8% | 1.7% | 38.3% | 11.0 |
| ... recalibrated on the tune half, 95% target: rules only | 2,048 | 97.8% | – | 0.0% | 25.6% | 0.6 |
| AdventureWorks: with Gemini | 290 | 98.4% | 13.8% | 10.0% | 84.4% | 1.4 |
| UK tune half (4 departments): with Gemini | 1,459 | 50.0% | 13.0% | 0.4% | 4.4% | 4.4 |
| UK tune half (4 departments) + civil-service ladder: with Gemini | 1,459 | 46.8% | 32.3% | 2.2% | 16.7% | 18.9 |
| UK test half (8 departments) + civil-service ladder: with Gemini | 2,048 | 76.4% | 32.8% | 2.8% | 39.0% | 12.0 |

The UK test half (8 departments) was downloaded after the tune/test split was fixed and scored once; "recalibrated" refits only the confidence models and cut-offs on the 4 tune departments. Gemini has no saved answers for the test half (its key was refused before they were fetched), so the product reads those titles with the rules alone.
Gemini spend for the whole project: $0.17 over 82 calls (6,553 title strings).

## Gemini's answers, title by title (`py -m evaluation.gemini_eval`)

Scored on a frozen golden set (`data/eval/gemini_golden.csv`): 12,239 synthetic records whose titles go to Gemini, with the generator's true level, department and status, plus 3,797 real people with their official grade. "Gap" rows are the titles where the rules gave no answer, so Gemini's answer is the one used.

| synthetic titles | as Gemini gave it | after the guardrails |
|---|---:|---:|
| level exactly right (gap titles, n=1,394) | 35.2% | 35.2% |
| level right or one step off (gap titles) | 86.3% | 86.3% |
| manager vs individual contributor right | 94.4% | 94.4% |
| department right (gap titles, n=4,068) | 71.9% | 71.9% |
| "has left" flag right when raised | 52.1% (167 flags) | 100.0% (85 flags) |
| "has left": share of leavers caught | 20.8% | 20.3% |
| board flag right when raised | 95.6% | 95.6% |
| said "unknown" for the level | 6.9% | 6.9% |

| real titles (official grade as the answer) | people Gemini levelled | right order when it orders two people | tied | senior civil servant placed director or above |
|---|---:|---:|---:|---:|
| UK, 4 tune departments: Gemini (hard titles) | 729 | 84.6% | 47.1% | 89.7% |
| UK, 4 tune departments: rules (titles they read) | 1,303 | 75.1% | 66.4% | 84.3% |
| AdventureWorks: Gemini (hard titles) | 34 | 89.8% | 25.6% | – |
| AdventureWorks: rules (titles they read) | 280 | 81.6% | 37.0% | – |

The UK test half has no saved Gemini answers (3 of 1,477 hard titles), so it is scored only once Gemini is asked afresh (`--live`). Every saved answer was well formed (100.0%). The guardrails removed 82 "has left" flags the title didn't support (mostly a previous-employer tag such as "| Ex-Deloitte"), 1 board flag and 3 team words.

| gate (after the guardrails) | value | floor | |
|---|---:|---:|---|
| well formed | 1.0 | 0.99 | pass |
| answered | 1.0 | 0.95 | pass |
| gap level within one | 0.863 | 0.82 | pass |
| manager vs worker | 0.9441 | 0.92 | pass |
| gap function exact | 0.7188 | 0.66 | pass |
| has left precision | 1.0 | 0.9 | pass |
| board precision | 0.9562 | 0.9 | pass |
| uk senior band | 0.8971 | 0.85 | pass |
| uk order at least rules | 0.8459 | 0.7513 | pass |

### What the guardrails change downstream (frozen product model, not retrained)

| | records | lines correct | direct lines exact | exact manager found | correct line (any level) | wrong lines / 100 people |
|---|---:|---:|---:|---:|---:|---:|
| Test: answers as given | 37,229 | 95.1% | 94.0% | 13.0% | 70.3% | 3.5 |
| Test: after the guardrails | 37,229 | 95.1% | 94.0% | 13.0% | 70.3% | 3.5 |
| Stress: answers as given | 24,735 | 88.0% | 86.1% | 8.8% | 46.0% | 5.6 |
| Stress: after the guardrails | 24,735 | 88.0% | 86.1% | 8.8% | 46.0% | 5.6 |
| AdventureWorks: answers as given | 290 | 98.4% | 13.8% | 10.0% | 84.4% | 1.4 |
| AdventureWorks: after the guardrails | 290 | 98.4% | 13.8% | 10.0% | 84.4% | 1.4 |
| UK tune half: answers as given | 1,459 | 50.0% | 13.0% | 0.4% | 4.4% | 4.4 |
| UK tune half: after the guardrails | 1,459 | 50.0% | 13.0% | 0.4% | 4.4% | 4.4 |

## Against baselines (test companies)

| | records | lines correct | direct lines exact | exact manager found | correct line (any level) | wrong lines / 100 people |
|---|---:|---:|---:|---:|---:|---:|
| **Our model (operating point)** | 37,229 | 95.1% | 94.0% | 13.0% | 70.3% | 3.5 |
| Our model, always guess (no abstention) | 37,229 | 45.8% | 37.9% | 38.4% | 46.4% | 52.5 |
| Baseline: most senior person in the same function | 37,229 | 83.8% | 22.3% | 22.1% | 83.1% | 15.4 |
| Baseline: nearest more-senior person in the same function | 37,229 | 38.1% | 31.0% | 30.8% | 37.8% | 58.7 |

## Ablations (retrained and recalibrated without each signal group; test companies)

| | records | lines correct | direct lines exact | exact manager found | correct line (any level) | wrong lines / 100 people |
|---|---:|---:|---:|---:|---:|---:|
| full model | 37,229 | 95.1% | 94.0% | 13.0% | 70.3% | 3.5 |
| no headline evidence | 37,229 | 95.0% | 93.8% | 11.6% | 69.5% | 3.5 |
| no team tokens | 37,229 | 95.0% | 94.5% | 12.1% | 70.1% | 3.5 |
| no location | 37,229 | 95.2% | 94.1% | 13.2% | 70.9% | 3.4 |
| no tenure | 37,229 | 95.2% | 94.2% | 12.6% | 70.3% | 3.4 |
| no structure counts | 37,229 | 95.0% | 94.1% | 12.7% | 70.7% | 3.6 |
| no function affinity | 37,229 | 95.0% | 94.0% | 11.8% | 69.4% | 3.5 |

## Precision / coverage trade-off (the slider in the app)

| threshold | lines correct (test) | correct line, any level (test) | wrong / 100 (test) | lines correct (stress) | correct line (stress) |
|---:|---:|---:|---:|---:|---:|
| 0.3 | 63.7% | 60.6% | 33.1 | 49.3% | 44.6% |
| 0.4 | 74.8% | 67.8% | 21.9 | 58.2% | 47.9% |
| 0.5 | 83.6% | 71.5% | 13.4 | 67.1% | 50.2% |
| 0.6 | 91.0% | 73.0% | 6.9 | 77.5% | 50.1% |
| 0.7 | 94.3% | 71.7% | 4.2 | 85.1% | 48.4% |
| 0.75 | 94.8% | 71.0% | 3.7 | 86.9% | 47.3% |
| 0.8 | 95.1% | 70.0% | 3.4 | 88.3% | 45.8% |
| 0.85 | 95.5% | 69.0% | 3.1 | 89.7% | 44.3% |
| 0.9 | 96.3% | 65.1% | 2.4 | 90.8% | 41.5% |
| 0.93 | 97.3% | 57.6% | 1.5 | 92.2% | 36.7% |
| 0.95 | 97.7% | 49.3% | 1.1 | 93.8% | 30.8% |
| 0.97 | 98.6% | 31.4% | 0.4 | 95.9% | 20.1% |
| 0.98 | 99.2% | 18.4% | 0.1 | 96.8% | 11.7% |
| 0.99 | 99.6% | 7.0% | 0.0 | 97.6% | 3.4% |

## Calibration (direct lines, test)

Expected calibration error: **1.1%** (stress: 5.4%). Up-through lines: 0.8% (stress 4.6%).

| confidence bin | edges | mean stated confidence | observed accuracy |
|---|---:|---:|---:|
| 0.0–0.1 | 7,819 | 5.1% | 6.0% |
| 0.1–0.2 | 5,785 | 14.5% | 15.0% |
| 0.2–0.3 | 4,107 | 25.1% | 24.9% |
| 0.3–0.4 | 3,854 | 34.5% | 34.6% |
| 0.4–0.5 | 3,046 | 44.9% | 41.8% |
| 0.5–0.6 | 1,991 | 54.6% | 50.8% |
| 0.6–0.7 | 1,733 | 65.1% | 64.3% |
| 0.7–0.8 | 1,333 | 74.9% | 72.5% |
| 0.8–0.9 | 1,608 | 85.4% | 83.5% |
| 0.9–1.0 | 4,313 | 96.0% | 94.9% |

## Sales questions

| question | test | stress |
|---|---|---|
| "Who runs the X team?" (answered / correct) | 84.1% / 95.2% | 72.1% / 87.0% |
| Economic buyer above an IC: answered | 70.3% | 46.2% |
| … returned person is a true Director+ above them | 96.2% | 92.4% |
| … and is the *nearest* Director+ | 61.4% | 65.2% |

## Pipeline stages

| stage | metric | test | stress |
|---|---|---:|---:|
| title parsing | function correct | 94.2% | 91.1% |
| title parsing | true manager parsed as more senior | 98.1% | 93.2% |
| candidate generation | true manager among candidates | 95.9% | 87.9% |
| dedupe | precision / recall | 83.0% / 89.3% | 87.4% / 85.7% |
| board & ex-employee exclusion | precision / recall | 100.0% / 68.2% | 88.9% / 65.9% |

## By true level (test)

| | records | lines correct | direct lines exact | exact manager found | correct line (any level) | wrong lines / 100 people |
|---|---:|---:|---:|---:|---:|---:|
| IC | 29,842 | 95.1% | 92.5% | 7.8% | 70.1% | 3.5 |
| Manager | 4,300 | 94.8% | 94.7% | 32.1% | 69.7% | 3.7 |
| Head/VP | 1,386 | 97.1% | 96.0% | 39.9% | 77.2% | 2.2 |
| Director | 447 | 88.4% | 94.5% | 46.7% | 58.7% | 7.6 |
| board | 391 | 0.0% | – | – | – | 0.3 |
| Lead | 375 | 94.2% | 85.7% | 3.3% | 61.8% | 3.7 |
| C-suite | 330 | 98.4% | 98.6% | 89.1% | 94.4% | 1.5 |
| CEO | 158 | – | – | – | – | 0.0 |

## By industry (test)

| | records | lines correct | direct lines exact | exact manager found | correct line (any level) | wrong lines / 100 people |
|---|---:|---:|---:|---:|---:|---:|
| Software | 6,824 | 97.6% | 96.3% | 16.8% | 78.3% | 1.8 |
| Retail | 4,773 | 97.3% | 93.0% | 10.3% | 81.3% | 2.2 |
| Mining | 4,529 | 84.7% | 93.4% | 9.1% | 49.3% | 8.5 |
| Healthcare | 4,038 | 98.0% | 95.5% | 12.7% | 81.4% | 1.6 |
| Professional Services | 3,938 | 91.6% | 91.4% | 11.3% | 38.0% | 3.4 |
| Logistics | 3,826 | 96.1% | 94.2% | 14.2% | 81.4% | 3.2 |
| Manufacturing | 2,877 | 94.7% | 93.7% | 13.9% | 67.8% | 3.7 |
| Education | 2,434 | 96.1% | 90.2% | 12.6% | 78.7% | 3.1 |
| Banking | 2,131 | 91.5% | 92.9% | 14.7% | 73.4% | 6.5 |
| Fintech | 1,859 | 97.0% | 94.1% | 15.4% | 75.4% | 2.2 |

## By company size (test)

| | records | lines correct | direct lines exact | exact manager found | correct line (any level) | wrong lines / 100 people |
|---|---:|---:|---:|---:|---:|---:|
| 200-499 | 16,151 | 95.0% | 92.4% | 11.2% | 75.4% | 3.8 |
| 100-199 | 16,110 | 94.4% | 94.8% | 17.5% | 64.3% | 3.6 |
| 500-999 | 4,968 | 97.4% | 96.7% | 4.8% | 73.4% | 1.9 |

## By injected noise (hidden from the engine) (test)

| | records | lines correct | direct lines exact | exact manager found | correct line (any level) | wrong lines / 100 people |
|---|---:|---:|---:|---:|---:|---:|
| clean | 13,149 | 96.5% | 93.7% | 11.1% | 70.4% | 2.5 |
| abbr | 8,874 | 94.7% | 93.4% | 13.5% | 70.8% | 3.9 |
| bio_generic | 3,623 | 94.4% | 91.4% | 8.5% | 69.5% | 3.9 |
| team_in_title | 3,515 | 95.1% | 88.4% | 8.1% | 74.7% | 3.9 |
| case | 2,870 | 95.7% | 93.2% | 13.3% | 72.5% | 3.2 |
| fluff | 2,742 | 94.7% | 91.2% | 12.5% | 71.7% | 3.9 |
| bio_team | 2,524 | 94.4% | 94.6% | 10.1% | 71.2% | 4.1 |
| wrong_dept | 1,294 | 92.2% | 93.8% | 14.4% | 68.8% | 5.6 |
| no_team | 1,232 | 98.0% | 98.3% | 33.1% | 73.5% | 1.5 |
| typo | 1,057 | 96.5% | 90.2% | 11.7% | 70.9% | 2.5 |
| bank_ladder | 967 | 90.6% | 93.9% | 12.8% | 70.0% | 7.2 |
| bio_name_ref | 921 | 96.8% | 97.8% | 54.2% | 81.8% | 2.7 |
| sep | 735 | 94.5% | 91.5% | 16.7% | 69.8% | 3.9 |
| missing | 534 | 85.4% | 88.9% | 1.5% | 25.2% | 4.3 |
| bio_title_ref | 527 | 98.7% | 99.3% | 84.1% | 88.9% | 1.1 |
| contract | 505 | 96.3% | 80.0% | 9.5% | 77.4% | 3.0 |
| generic | 503 | 78.9% | 100.0% | 2.0% | 29.1% | 7.8 |
| former_end_date | 459 | – | – | – | – | 0.0 |
| duplicate | 449 | 97.0% | 94.3% | 11.2% | 72.3% | 2.2 |
| numeric_level | 438 | 98.0% | 91.7% | 2.5% | 76.7% | 1.6 |
| former_unmarked | 421 | 0.0% | 0.0% | – | – | 51.8 |
| bio_misleading | 278 | 92.8% | 80.8% | 9.4% | 74.6% | 4.7 |
| bio_span | 274 | 96.4% | 98.9% | 33.2% | 71.4% | 2.6 |
| vague | 251 | 94.6% | 100.0% | 6.7% | 66.8% | 3.6 |
| former_title | 174 | – | – | – | – | 0.0 |
| translated | 165 | 98.4% | 97.8% | 28.8% | 78.8% | 1.2 |
| stale_title | 114 | 95.3% | 85.7% | 5.3% | 71.0% | 3.5 |
| acting | 113 | 95.4% | 98.0% | 43.8% | 74.1% | 3.5 |
| multi | 32 | 100.0% | 95.7% | 88.0% | 96.0% | 0.0 |

## Learned ranking weights

| feature | weight |
|---|---:|
| `null_x_left` | +6.82 |
| `bio_name` | +6.01 |
| `bio_first` | +5.74 |
| `bio_title` | +5.40 |
| `q_contract` | -3.42 |
| `null` | -3.18 |
| `ea_match` | +2.22 |
| `tok_jaccard` | +2.18 |
| `func_unknown` | -2.18 |
| `null_x_exec` | -2.01 |
| `region_conflict` | -1.78 |
| `q_left` | -1.73 |
| `null_x_no_same_func` | -1.52 |
| `diff_city` | -1.51 |
| `null_x_no_senior_same_func` | +1.42 |
| `gap2_exec` | +1.26 |
| `affinity` | +0.97 |
| `gap1_ic` | -0.89 |
| `p_head_x_exec` | +0.81 |
| `tok_conflict` | -0.78 |
| `gap1_exec` | +0.74 |
| `null_x_noroot` | +0.66 |
| `gap3_ic` | +0.58 |
| `remote` | -0.56 |
| `gap4_ic` | +0.51 |
| `gap3_lead` | +0.50 |
| `null_x_logn` | +0.43 |
| `null_x_dirmgr` | -0.42 |
| `same_city` | +0.38 |
| `null_x_stale` | +0.35 |
| `gap5_lead` | -0.35 |
| `dept_match` | +0.35 |
| `region_match` | +0.33 |
| `null_x_lead` | -0.32 |
| `q_generic_title` | -0.32 |
| `null_x_ic` | -0.32 |
| `p_head_x_root` | +0.29 |
| `closest_same_func` | +0.27 |
| `n_between` | -0.26 |
| `gap2_lead` | +0.22 |
| `gap1_dirmgr` | +0.20 |
| `q_is_root` | -0.19 |
| `q_func_src_weak` | +0.15 |
| `gap2_ic` | +0.15 |
| `q_siblings` | -0.14 |
| `null_x_unk` | -0.11 |
| `gap5_unk` | +0.10 |
| `gap4_lead` | -0.09 |
| `same_func` | -0.09 |
| `q_is_exec` | -0.08 |
| `gap2_dirmgr` | +0.08 |
| `gap3_dirmgr` | +0.08 |
| `q_acting` | +0.07 |
| `gap4_dirmgr` | +0.07 |
| `gap1_lead` | +0.05 |
