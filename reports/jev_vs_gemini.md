# Jev vs Gemini: which AI helper is better?

*Written 3 Dec 2026. Every number below comes from files in `reports/` and can be re-made without an API key, because all AI answers are cached in `data/`.*

## In short

- **Reading job titles: no clear winner, and neither beats our rules alone on the practice data.** Jev is more accurate when it answers and is much better at naming the department. Gemini answers more often. On the finished org chart both land within the margin of error of the rules-only version.
- **On real company data, Gemini did better.** On the UK government data without our UK word list, Gemini lifted correct lines from 20% to 50%, while Jev changed nothing. With the UK word list, both made things worse, Jev more so.
- **Picking someone's boss: only Jev was tested,** because Jev gives a probability for every option out of the box. On its own it is no better than our system and it overstates how sure it is. As a second opinion added to ours, it lifted the share of correct picks from 38% to 47%.
- **Cost: both are tiny.** Gemini is about $0.03 per 1,000 titles and Jev about $0.07 per 1,000. Jev is faster per title (0.5 s against Gemini's 9 s per batch of 80).

**Recommendation:** keep the rules-only version as the shipped default. If one AI helper is used for titles, use Gemini: it is cheaper and better on real data. Jev's real strength is as a **second opinion when picking the boss**, and that is worth a proper follow-up test.

---

## 1. What each one is

| | Gemini (gemini-3.5-flash-lite) | Jev (typesafe/jev-1.14) |
|---|---|---|
| What kind of model | General chat model, asked to fill in a form (JSON) | Model built for picking from a list, with a probability for each option |
| How we asked | 80 titles per request, one written instruction | One title per request, a multiple-choice question for level and department, and a yes/no question for "board member?" and "has left?" |
| What came back | An answer, no confidence | An answer plus how sure it is (0 to 1) |
| Answers it gave | 6,553 titles (it was never run on the UK test half) | All 7,063 titles |

## 2. Test 1: reading the titles our rules cannot read

The practice data has a hidden answer key, so each AI's reading of every unclear title can be checked directly. "Level" means seniority (CEO, director, manager, worker and so on); "department" means engineering, sales, finance and so on.

**Main practice set (8,759 people with unclear titles)**

| | Rules alone | Gemini | Jev (all answers) | Jev (only when ≥ 50% sure) |
|---|---|---|---|---|
| Gave a level | 85% | **93%** | 83% | 79% |
| ...and the level was exactly right | **77%** | 65% | 68% | 68% |
| ...right or one step off | **96%** | 92% | 93% | 94% |
| Gave a department | 45% | **81%** | 78% | 76% |
| ...and it was right | **96%** | 81% | 85% | **87%** |
| Titles the rules could not level at all: AI gave a level | – | **73%** | 12% | 6% |
| ...and it was exactly right | – | 34% | 38% | 40% |

**Hard practice set (stress set, 3,480 people, messier titles)**

| | Rules alone | Gemini | Jev (all) | Jev (≥ 50% sure) |
|---|---|---|---|---|
| Level exactly right, when given | 60% | 68% | 74% | **76%** |
| Department right, when given | **94%** | 80% | 84% | 86% |

**When the two disagree, who is right?**

| | Gemini right | Jev right |
|---|---|---|
| Department, main set (698 disagreements) | 204 | **398** |
| Department, stress set (378) | 121 | **202** |
| Level, main set (1,337) | **586** | 513 |
| Level, stress set (621) | 235 | **287** |

**Is Jev's "how sure am I" honest?** Only partly. When Jev said it was 90–100% sure of a level, it was right 75% of the time on the main set and 82% on the stress set. Between 50% and 80% sure it was right only about 40% of the time. So the confidence helps sort good answers from bad, but should not be read as a true percentage.

**What this means:** Jev is the more careful reader. It is right more often when it answers, and clearly better at departments. Gemini is the more willing one: it gives an answer for almost every title, including the hardest ones, but a third of those hard-case answers are wrong. The rules beat both whenever the rules can answer at all, which is why the AI is only used to fill gaps.

## 3. Test 2: the finished org chart (practice data)

Each version was re-trained and its thresholds re-set on the calibration companies, then scored on the 162 test companies and the 120 stress-test companies. Numbers in brackets are the 95% range from re-sampling companies.

| | Rules alone | Rules + Gemini | Rules + Jev |
|---|---|---|---|
| **Test companies:** lines that are correct | 95.6% (94.5–96.4) | 95.1% (93.8–96.1) | 95.2% (94.0–96.2) |
| Wrong lines per 100 people | 3.1 | 3.5 | 3.4 |
| People with a solid "reports to" line | 12.0% | **13.0%** | 12.6% |
| People with any line (solid or "somewhere above") | **71.5%** | 70.3% | 70.9% |
| **Stress companies:** lines that are correct | 88.1% (85.9–90.1) | 88.0% (85.4–90.4) | **88.9%** (86.2–91.3) |
| Wrong lines per 100 people | 5.6 | 5.6 | **5.1** |
| People with a solid line | 7.7% | **8.8%** | 8.5% |

**What this means:** all three are within each other's margin of error. Both AI helpers add about 1 percentage point of solid lines. Jev is slightly the best on the stress set (fewer wrong lines), but the difference is smaller than the noise.

## 4. Test 3: real data (never used for tuning)

| Real data set | Rules alone | Rules + Gemini | Rules + Jev |
|---|---|---|---|
| **AdventureWorks** (290 people, a sample company): lines correct / people with a line / wrong per 100 | 89.7% / 81% / 9.3 | 98.4% / **84%** / 1.4 | **100%** / 78% / **0** |
| **UK government, no UK word list** (1,459 posts): lines correct / wrong per 100 | 19.7% / 12.8 | **50.0%** / **4.4** | 19.6% / 12.7 |
| **UK government, with UK word list:** lines correct / wrong per 100 | **57.5%** / **16.2** | 46.8% / 18.9 | 42.4% / 27.3 |
| **UK test half** (2,048 posts, kept apart from all UK tuning), frozen model: lines correct / wrong per 100 | **77.6%** / **11.0** | not comparable* | 73.6% / 14.6 |
| UK test half, thresholds re-set on the UK tuning half for 95% | **97.8% correct, 25.6% placed** | not comparable* | 86.1% correct, 9.7% placed |

\* Gemini was never asked about the UK test half's titles (its key stopped working first), so it cannot be compared there.

**What this means:**
- On AdventureWorks both fix most of the rules' mistakes. Jev made no mistakes but drew fewer lines; Gemini drew a few more lines with a few mistakes.
- On the UK data without our UK word list, Gemini helped a lot and Jev not at all. Both gave a level for most UK titles and agreed on about 80% of them, so the gap comes from the other 20%. Two differences stand out:
  - **The very top jobs.** Gemini read "Director General" and "Second Permanent Secretary" as top executives. Jev was unsure (below 50%, so ignored) or ranked them one step lower. These are the bosses that many lines run up through, so getting them wrong is costly.
  - **Departments.** Jev declined to name a department for over half of the UK titles, while Gemini usually gave one, often "operations".

  This is the most likely explanation, but it hasn't been tested by changing one thing at a time.
- Once the UK word list is in place, both AI helpers make things worse. The rules already read those titles correctly, and the AI's extra guesses on the leftovers led to more wrong lines. Jev added more lines, and more wrong ones.

## 5. Test 4: picking someone's boss (Jev only)

For 2,000 people in the test companies, Jev was shown the same shortlist of up to 12 possible bosses that our system ranks, in shuffled order, plus a "none of these" option.

| | Our system | Jev | Both averaged |
|---|---|---|---|
| Right boss on the first pick | 38.0% | 38.8% | **47.1%** |
| Honesty of confidence (average gap between stated and real accuracy) | **2%** | 12% | 4% |
| Correct, when each draws the same number of solid lines (237, about 12%) | 94.9% | 84.0% | **98.3%** |
| People we leave blank: right boss on first pick | 30.3% | 33.0% | – |

(First-pick accuracy looks low because it counts everyone, including people whose real boss is not in the data. Every method gets those wrong.)

**What this means:** Jev alone is not good enough. It is no more accurate than our system and is overconfident: when it says 90%, it is right about 81% of the time. But the two make different mistakes (they agree only 35% of the time), so averaging them works noticeably better than either. The 50/50 mix was picked by hand and measured on the test companies, so before relying on it the mix must be set on the calibration companies and checked again on test.

Gemini was not tried for this job. It does not give a probability for each option, which is what the averaging needs.

## 6. Cost and speed (actual, from the call logs)

| | Gemini | Jev |
|---|---|---|
| Titles read | 6,553 in 82 requests | 7,215 requests (7,063 unique titles; about 150 paid answers were lost in the first, interrupted run) |
| Total cost | $0.17 | $0.50 |
| Cost per 1,000 titles | **$0.026** | $0.069 |
| Time per request | 9 s for 80 titles | **0.55 s for 1 title** |
| Boss-picking test (2,000 people) | – | $0.06 |

Jev costs more per title because every request repeats the descriptions of all 37 departments (about 1,650 words' worth of tokens). Gemini spreads one instruction across 80 titles. At either price, cost is not a deciding factor.

## 7. Verdict

| Job | Better choice | Why |
|---|---|---|
| Reading unclear titles, practice data | Tie | Jev is more accurate per answer; Gemini answers more; the finished chart is the same within the noise |
| Reading unclear titles, real data | **Gemini** | Big gain on UK data without the word list (it read the top civil-service ranks correctly); Jev added nothing there and did more harm with it |
| Naming the department | **Jev** | Wins about 2 to 1 when they disagree |
| Knowing when it is unsure | **Jev** | Gives a confidence (rough, but usable); Gemini gives none |
| Picking the boss, as a second opinion | **Jev** (only one tested) | Averaged with ours: 47% right first pick against 38% |
| Cost | Gemini | 2.6 times cheaper, though both cost cents |

**Overall:** for the shipped product, keep the rules-only version. Neither AI helper reliably improves the finished chart, and the rules are the most accurate wherever they can answer. The most promising lead is **Jev as a second opinion for picking the boss**, which is a different job from reading titles.

## 8. Follow-up: does a stricter Jev cut-off help?

By default a Jev answer is used if Jev is at least 50% sure. We re-ran everything with the bar at 70% and at 90% (`JEV_MIN_CONF=0.7` / `0.9`). No new API calls were needed; the saved answers were re-used.

**Title reading first.** A stricter bar makes Jev answer less often, but the answers the system actually uses (for titles where the rules found nothing) do not get more accurate:

| Titles where the rules found no department (main set) | 50% bar | 70% bar | 90% bar |
|---|---|---|---|
| Jev gives one | 57% | 42% | 25% |
| ...and it is right | 79% | 78% | 72% |

So Jev's confidence sorts good answers from bad on easy titles, but not on the hard ones where its answers matter.

**The finished org chart:**

| | Rules only | Jev, 50% bar | Jev, 70% bar | Jev, 90% bar |
|---|---|---|---|---|
| Test companies: lines correct | **95.6%** | 95.2% | 95.3% | **95.6%** |
| Test companies: wrong per 100 people | 3.1 | 3.4 | 3.4 | **3.1** |
| Stress companies: lines correct | 88.1% | **88.9%** | 88.1% | 87.7% |
| Stress companies: wrong per 100 people | 5.6 | **5.1** | 5.6 | 5.8 |
| AdventureWorks: lines correct / wrong per 100 | 89.7% / 9.3 | **100% / 0** | 97.8% / 1.7 | 97.1% / 2.4 |
| UK, no word list: lines correct | **19.7%** | 19.6% | 16.4% | 17.5% |
| UK, with word list: lines correct / wrong per 100 | **57.5% / 16.2** | 42.4% / 27.3 | 51.0% / 22.1 | 50.6% / 20.1 |
| UK test half, frozen: lines correct / wrong per 100 | 77.6% / 11.0 | 73.6% / 14.6 | **78.6% / 10.8** | 78.4% / 10.2 |
| UK test half, 95% setting re-set on UK tuning half | **97.8% correct, 26% placed** | 86.1%, 10% | 96.0%, 31% | collapsed* |

\* With the 90% bar, the setting chosen on the UK tuning half was so strict that only 2 lines were drawn on the test half. The tuning half had too few lines that cleared 95%, so this tells us little about Jev itself.

**What this means:**
- A stricter bar takes away most of the harm Jev did at 50%. At 90%, Jev barely changes anything: on the practice data the result is the same as rules alone.
- **No bar beats rules alone everywhere.** At 90% Jev still helps AdventureWorks (wrong lines down from 9.3 to 2.4 per 100) and is level on the UK test half. It is still worse on the UK data with our word list (20 wrong per 100 against 16).
- Most differences are smaller than the margin of error. The one clear and repeated win is AdventureWorks, which is only 290 people.

**Decision for "be right rather than wrong":** rules alone stays the safest choice. If Jev is switched on, use the 90% bar: it is close to harmless and keeps the AdventureWorks gain.

## Files

- `reports/title_tier_compare.json`: title-reading scores (`evaluation/compare_title_tiers.py`)
- `reports/metrics.json` (product: rules + Gemini), `metrics_rules.json` (rules only), `metrics_jev.json`: finished-chart scores
- `reports/real_holdout*.json`, `uk_split_adapted*.json`: real-data scores
- `reports/jev_boss.json`: boss-picking test (`evaluation/jev_boss.py`)
- `data/llm_cache.json`, `data/jev_cache.json`, `data/jev_boss_cache.json`: cached AI answers; `data/*calls.jsonl`: per-call cost logs
