# Pilot robustness checks: results

Run 2026-10-18/19 on the G06F pilot (157,266 patents filed 2001–2010, 1,340 litigated).
Code: `src/robustness.py`, `src/docket_flags.py`; numbers: `output/robustness.csv`; hand
check: `handcheck/`. Models match the pilot's model 4 unless stated: linear probability,
CPC group × filing-year fixed effects, controls for claims, backward citations, family links
and applicant type, errors clustered by assignee, β in percentage points per unit of
log(1 + citations) counted before the suit (or cut) date.

## 1. Matched cohorts instead of placebo cut dates
Each sued patent forms a set with up to ten patents from the same CPC group and grant
quarter that had not been sued by its suit date. Every patent in a set counts only
citations granted before that suit date, so sued and unsued patents face the same
truncation without a drawn placebo date. The model has set fixed effects. There are 1,305
sets, averaging 9.9 controls each, and the sued patent is 9.1% of each set.

| Regressor | β | 95% CI | β ÷ base rate | pilot model 4, β ÷ base rate |
| --- | --- | --- | --- | --- |
| all pre-suit citations | 5.15 | 3.98 – 6.32 | 0.56 | 0.44 (model 2) |
| examiner | 2.14 | 0.95 – 3.33 | 0.23 | 0.19 |
| applicant | 2.43 | 1.35 – 3.51 | 0.27 | 0.29 |
| self | 1.16 | −0.57 – 2.88 | 0.13 | 0.08 |

In 65.6% of sets the sued patent has more pre-suit citations than the median control.
Relative to their base rates, the cohort and placebo designs give nearly the same effects,
so the placebo dates did not create the pilot's result.

## 2. Examiner effects
| Check | examiner β | applicant β | self β |
| --- | --- | --- | --- |
| litigation, model 4 | 0.16 (0.03 – 0.29) | 0.25 (0.12 – 0.38) | 0.07 (−0.11 – 0.25) |
| litigation, + focal-examiner FE | 0.18 (0.05 – 0.31) | 0.24 (0.11 – 0.37) | 0.07 (−0.11 – 0.24) |
| renewal, model 4 | 4.7 (2.9 – 6.5) | 3.2 (2.2 – 4.3) | 1.9 (−0.2 – 4.0) |
| renewal, + focal-examiner FE | 5.2 (3.4 – 7.1) | 3.0 (1.9 – 4.0) | 1.6 (−0.4 – 3.7) |

Alternative counts of examiner citations, for litigation:
- weighted by the citing examiner's fixed effect (examiner-added citations per patent, net
  of art group × year, shrunk): 0.15 (0.02 – 0.28)
- distinct citing examiners instead of citations: 0.17 (0.03 – 0.30)
- dropping citations made by the focal patent's own examiner (2.6% of examiner
  citations): 0.15 (0.01 – 0.28)

The examiner signal does not come from lenient or prolific examiners on either side.

## 3. Fuzzy firm matching
Firms are matched on a key built from the normalized name: its first word when that word
is distinctive, otherwise its first two words. Microsoft Technology Licensing matches
Microsoft, EMC IP Holding matches EMC, and Amazon Technologies matches Amazon.com.
Generic first words (university, advanced, shenzhen and about 90 others) use two words.

| Quantity | exact names | fuzzy key |
| --- | --- | --- |
| share of 5-year citations classed as self | 20.4% | 21.2% |
| pre-suit non-self citations from the patent's own defendants | 5.3% | 6.2% |
| first suits brought by the original assignee | 37% | 44% |
| applicant cites from ever-defendant firms, β | 0.08 (−0.07 – 0.23) | 0.11 (−0.03 – 0.26) |
| applicant cites from other firms, β | 0.40 (0.20 – 0.60) | 0.49 (0.27 – 0.72) |
| litigation model 4, examiner / applicant / self | 0.16 / 0.25 / 0.07 | 0.15 / 0.26 / 0.08 |
| renewal model 4, self | 1.9 (−0.2 – 4.0) | 2.2 (0.1 – 4.3) |
| sued by original assignee: examiner β | −0.05 (−0.13 – 0.04) | −0.05 (−0.14 – 0.04) |
| sued by a later owner: examiner β | 0.20 (0.10 – 0.31) | 0.20 (0.10 – 0.30) |

PatentsView's inventor and assignee disambiguation already caught most related-firm
citations, so fuzzy matching changes little. The defendant-leakage share stays near 6%,
and the later-owner pattern for examiner citations holds.

## 4. Hand check of keyword-flagged docket entries
Claude read 100 entries sampled from the keyword flags (40 claim construction, 30 trial,
30 invalidity) on pilot cases and labeled whether each records the milestone or shows the
case reached it. Labels: `handcheck/docket_sample_labeled.csv`.

| Flag | entries that show the milestone |
| --- | --- |
| claim construction | 6 of 40 |
| trial or verdict | 11 of 30 (14 counting likely) |
| invalidity ruling | 2 of 30 (3 counting likely) |

Most flagged entries were scheduling orders, party motions, briefs and proposed orders.
`src/docket_flags.py` replaces the flags with stricter rules that accept only
court-authored orders, verdicts, trial minutes and post-trial motions. On fresh samples of
20 entries each (`handcheck/docket_sample_strict_labeled.csv`), the strict flags were right
for 14 of 20 claim-construction entries (after one revision), 20 of 20 trial entries and
16 of 20 validity-ruling entries. Precision per case is likely higher, because a case
needs only one correct entry.

| Outcome (base) | examiner β | applicant β |
| --- | --- | --- |
| claim construction, loose (0.45%) | 0.10 (0.01 – 0.20) | 0.11 (0.01 – 0.20) |
| claim construction, strict (0.25%) | 0.04 (−0.03 – 0.12) | 0.07 (−0.00 – 0.14) |
| trial, strict (0.08%) | 0.01 (−0.03 – 0.05) | −0.01 (−0.04 – 0.02) |
| validity ruling, strict (0.05%) | −0.03 (−0.05 – −0.00) | 0.00 (−0.02 – 0.02) |

With the strict flag, the claim-construction coefficients halve along with the base rate
and lose significance. Relative to the base rate the applicant effect barely moves (24% per log
unit loose, 27% strict), so the strict outcome mainly costs power. FOLLOWUP_RESULTS.md section 5 should
be read as "suits that became active", not "suits that reached claim construction".

## What this changes
- The pilot's main litigation and renewal results survive matched cohorts, examiner fixed
  effects on both sides, and fuzzy firm matching.
- Self citations predict renewal slightly once subsidiaries count as the same firm.
- The docket-milestone results were built on flags that mostly caught motions and
  schedules. With accurate flags, too few G06F suits reach claim construction, trial or a
  validity ruling to test citations against those milestones.

## What would overturn these readings
- A human review of the 160 labeled docket entries disagrees with Claude's labels.
- Matching on finer technology (CPC subgroup) or on assignee type changes the cohort
  result. These cohorts match only on main group and grant quarter.
- The fuzzy key misses parent–subsidiary pairs with unrelated names, such as Google and
  Motorola Mobility after 2012, which would understate own-defendant citations.
