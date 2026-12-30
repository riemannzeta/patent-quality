# Applicant-citation follow-ups: results

Run 2026-10-18 on the pilot table (157,266 G06F patents filed 2001–2010, 1,340 litigated)
plus PTLITIG party names and docket entries, PatEx IDS and allowance events, and
PatentsView assignee names. Code: `src/followups.py`; numbers: `output/followup_tests.csv`,
`output/followup_oos.csv`, `output/A61K/models.csv`, `output/F16/models.csv`.

Each test uses the same setup as the pilot's model 4. Outcomes are linear probabilities with
CPC group × filing-year fixed effects. Controls are claims, backward citations, family links and
applicant type. Errors are clustered by assignee. β is percentage points per unit of
log(1 + citations), counting only citations granted before the actual or placebo suit date.

## 1. Breadth: distinct citing firms vs citation counts
| Regressor (applicant, non-self) | β | 95% CI |
| --- | --- | --- |
| citation count alone | 0.25 | 0.12 – 0.39 |
| distinct citing firms alone | 0.46 | 0.24 – 0.69 |
| both together: count | 0.08 | −0.15 – 0.31 |
| both together: firms | 0.35 | −0.06 – 0.75 |

The two measures are too collinear to separate cleanly. When both enter, the point estimate
moves to the firm count, which suggests breadth rather than repetition carries the signal.
The evidence is suggestive, not decisive.

## 2. Are the citers the eventual defendants?
- Only **5.3%** of pre-suit non-self citations to litigated patents come from that patent's
  own defendants, and 5.4% of litigated patents have any such citation.
- Applicant citations from firms ever sued on any G06F pilot patent do not predict litigation
  (β 0.08, CI −0.07 – 0.23). Citations from all other firms do (β 0.40, CI 0.20 – 0.60).

So demand letters leaking into citations (reading 3) explain little. The repeat defendants,
mostly large technology firms, cite widely and indiscriminately, so their citations carry no
signal. The signal comes from citations by firms that never become defendants.

Caveat: names are matched exactly after removing legal-form words. Subsidiaries filed under
different names (Amazon Technologies vs Amazon.com) do not match, so 5.3% is a lower bound.

## 3. Who sues: original assignee vs a later owner
37% of first suits name the original assignee as a plaintiff. That figure is a lower bound,
because it uses the same name matching.

| Outcome | examiner β | applicant β | self β |
| --- | --- | --- | --- |
| sued by original assignee (base 0.32%) | −0.05 (−0.13 – 0.04) | 0.10 (0.02 – 0.18) | 0.08 (−0.04 – 0.21) |
| sued by a later owner (base 0.53%) | 0.20 (0.10 – 0.31) | 0.16 (0.06 – 0.25) | −0.01 (−0.13 – 0.11) |

Examiner citations predict suits only when a later owner brings them. Examiner citations
print on the face of the patent, where a buyer screening portfolios can see them. This fits
reading 4, that acquirers select on citations. Applicant citations predict both kinds of
suit, which fits readings 1–2, that the patent sits in a crowded commercial space.

## 4. Exact dating with IDS and allowance dates
A citation counts as certainly pre-suit when the citing application's last IDS and its notice
of allowance both predate the suit. Under that rule, β is examiner 0.16 (0.04 – 0.29),
applicant 0.25 (0.12 – 0.38) and self 0.08 (−0.09 – 0.26). These are nearly identical to the
grant-date rule, so its downward bias is negligible in practice.

## 5. Stronger litigation outcomes
Docket entries are flagged by keyword, which is approximate.

| Outcome (base) | examiner β | applicant β |
| --- | --- | --- |
| suit reached a claim-construction order (0.44%) | 0.11 (0.01 – 0.20) | 0.11 (0.01 – 0.20) |
| suit reached trial or verdict (0.12%) | −0.01 (−0.06 – 0.03) | −0.01 (−0.04 – 0.02) |
| suit reached an invalidity ruling (0.30%) | 0.04 (−0.04 – 0.11) | 0.04 (−0.02 – 0.11) |

Among suits that last long enough for claim construction, examiner citations matter as much
as applicant citations. Neither predicts reaching trial. Trials are rare (about 190 patents),
so the test has little power.

## 6. Out-of-sample prediction (fit on 2001–2006 filings, rank 2007–2010)
| Outcome | controls only | + pre-suit citations by type | + distinct applicant firms |
| --- | --- | --- | --- |
| litigated (395 test positives) | 0.836 | 0.840 | 0.840 |
| claim construction (213) | 0.816 | 0.826 | 0.826 |

The citation signal survives out of sample, but it adds 0.004–0.010 AUC. Claims, backward
citations, family size and applicant type do most of the ranking.

## 7. Other fields
| | G06F computing | A61K pharma | F16 mechanical |
| --- | --- | --- | --- |
| patents (after exclusions) | 157,266 | 37,020 | 43,050 |
| litigated | 0.85% | 2.84% | 0.60% |
| raw 5-yr cites β | 0.63 | 2.21 | 0.31 |
| pre-suit cites β | 0.37 | 1.77 | 0.14 (−0.00 – 0.28) |
| model 4: examiner | 0.16 | −0.11 (−1.30 – 1.08) | 0.13 (−0.09 – 0.36) |
| model 4: applicant | 0.25 | 0.76 (0.13 – 1.39) | −0.21 (−0.47 – 0.06) |
| model 4: self | 0.07 (n.s.) | 1.41 (0.60 – 2.22) | 0.32 (0.03 – 0.60) |
| renewal, model 4: self | 1.9 (n.s.) | 8.1 (6.5 – 9.7) | 8.1 (6.7 – 9.6) |
| renewal, model 4: examiner | 4.7 | 4.1 (1.7 – 6.5) | 1.2 (0.2 – 2.2) |

The applicant-citation signal is specific to software. In pharma and mechanical patents,
**self citations** carry the signal for both litigation and renewal. A firm that keeps
patenting on top of its own patent is building a product line. In pharma that is the
follow-on patents around a marketed drug, the patents Hatch-Waxman suits target. In G06F,
self citations predict little, perhaps because large software firms self-cite as routine.

## What this changes
- Applicant citations in software look like a measure of commercial crowding: many unrelated
  firms working near the patent. They do not look like leakage from disputes, and they do
  not measure technical teaching.
- Examiner citations predict litigation mainly through later owners, which fits acquirers
  screening on visible citations. That makes litigation a contaminated proxy for quality.
- No single citation type works across fields. A field-specific weighting (applicant
  breadth in software, self citations in pharma and mechanical) is the next model to try.
- Across every test, citations add at most about 0.01 AUC beyond basic patent features. As a
  standalone leading indicator of litigation, forward citations are weak.

## What would overturn these readings
- Fuzzy name matching (subsidiaries, parents) raises the own-defendant share well above 5%.
- Assignment records show that later-owner plaintiffs bought patents for reasons unrelated
  to citation counts, such as portfolio deals.
- The keyword flags misclassify docket entries. A hand check of 100 flagged cases would
  measure the error.
