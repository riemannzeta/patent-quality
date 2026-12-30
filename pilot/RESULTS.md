# Phase 1 pilot results: G06F patents filed 2001–2010

Run 2026-10-18 on USPTO Open Data Portal data (PatentsView granted-patent tables, Patent
Litigation Docket Reports through 2020, Office Action Research Dataset 2008–2017,
maintenance-fee events through Oct 2026, PatEx 2025 prosecution events).

## Sample
157,266 utility patents whose primary current CPC subclass is G06F, filed 2001–2010, after
dropping 1,789 expedited applications (accelerated exam, granted make-special petitions,
Track One, PPH decisions). 1,340 (0.85%) were litigated.

Forward citations count US patents granted within five years of the focal grant.
Citations divide into three types: **self** (citing patent shares a disambiguated
inventor or assignee, or names the focal patent as a family parent), **examiner** (citation
category "cited by examiner", not self) and **applicant** (all other, not self).
**Pre-suit** counts keep citations granted before the first complaint. So that the
comparison is not mechanical, every unlitigated patent gets a placebo suit date: grant
plus a lag drawn from the litigated patents' grant-to-suit lags.

## Litigation
Linear probability models with CPC main group × filing-year fixed effects; errors clustered
by first assignee. β is the change in litigation probability, in percentage points, per
unit of log(1 + citations). Base rate 0.85%.

| Model | Regressor | β (pp) | 95% CI | AUC, model | AUC, citations alone |
| --- | --- | --- | --- | --- | --- |
| 1 raw | all 5-yr cites | 0.63 | 0.47 – 0.78 | 0.746 | 0.696 |
| 2 pre-suit | pre-suit cites | 0.37 | 0.25 – 0.49 | 0.701 | 0.598 |
| 3 split | examiner | 0.21 | 0.07 – 0.34 | 0.702 | 0.579 |
| | applicant | 0.35 | 0.21 – 0.50 | | 0.575 |
| | self | 0.18 | −0.02 – 0.38 | | 0.533 |
| 4 + claims, backward cites, family, applicant type | examiner | 0.16 | 0.03 – 0.29 | 0.830 | |
| | applicant | 0.25 | 0.12 – 0.39 | | |
| | self | 0.07 | −0.11 – 0.25 | | |
| 5 examiner cites reweighted by examiner propensity | examiner (weighted) | 0.18 | 0.06 – 0.31 | 0.830 | |
| 6a model 4, grants 2008–2012 | examiner | −0.09 | −0.25 – 0.07 | 0.832 | |
| | applicant | 0.17 | 0.01 – 0.32 | | |
| 6b + rejection-grounded cites | §102/103 rejections | 0.13 | −0.11 – 0.36 | 0.833 | |

Baselines without citations: fixed effects alone give AUC 0.689; fixed effects plus controls give 0.822.

![litigation by citations](output/litigation_by_cites.png)

1. **Post-suit citations inflate the textbook result.** Removing citations granted after
   the first complaint cuts the coefficient by 40% (0.63 → 0.37). It also cuts what
   citations add to AUC from 0.057 to 0.012. Among litigated patents, 60% of five-year
   citations arrive after the suit.
2. **The pre-suit signal that remains is real but weak.** The model is linear in
   log(1 + citations), so going from 0 to 10 pre-suit citations adds β × ln(11) =
   0.37 × 2.40 ≈ 0.9 pp. Patents with no pre-suit citations are litigated at 0.64%;
   patents with 9–11 are litigated at 1.36%. A logit with the same fixed effects gives an
   odds ratio of 2.3 for 10 citations versus none. Citations still add only 0.008 AUC beyond
   claims, backward citations, family size and applicant type.
3. **Applicant citations may carry more of it than examiner citations, but the evidence is
   thin.** With controls, the applicant coefficient (0.25, CI 0.12–0.39) exceeds the examiner
   coefficient (0.16, CI 0.03–0.29), but the intervals overlap. In the 2008–2012 grants, the
   examiner coefficient is −0.09 (CI −0.25–0.07), the applicant coefficient is 0.17
   (CI 0.01–0.32), and rejection-grounded citations are not significant. One reading is that
   litigation selects patents other firms know about, not patents that teach the most. That
   reading is an inference: no model here tests it directly.
4. **Only citations granted before the suit count.** A citing application that is still
   pending when the suit is filed can add the litigated patent afterward, so dating citations
   by the citing application's filing date would sample on the outcome. Under that rule
   (models 2f and 4f in `output/models.csv`, kept only to show the contamination), β returns
   to 0.60. The grant-date rule errs the other way: it drops citations that were made before
   the suit but granted after it, so it biases β down. Exact citation dates (IDS and
   examiner-action dates from the file wrapper) would remove both errors.

## Renewal (12th-year maintenance fee, grants through 2014; base rate 45.7%)
Owners decide whether to renew after the citation window closes, so renewal reveals their
private valuation without the reverse-causation problem.

| Model | Regressor | β (pp) | 95% CI |
| --- | --- | --- | --- |
| 1 | all 5-yr cites | 6.2 | 5.2 – 7.3 |
| 4 (+ controls) | examiner | 4.7 | 2.9 – 6.5 |
| | applicant | 3.2 | 2.2 – 4.3 |
| | self | 1.9 | −0.2 – 4.0 |
| 6b (grants 2008–2012) | §102/103 rejection cites | 5.0 | 2.5 – 7.5 |
| | examiner | 3.1 | 1.9 – 4.4 |

For renewal, examiner citations beat applicant and self citations, and citations in
§102/103 rejections carry the most information per citation, the ordering the study plan
predicted. Their ranking power is still small: AUC 0.636 versus 0.623 for fixed effects and
controls alone.

## What would overturn these readings
- If examiner citations predict litigation once examiner identity enters as a fixed effect
  (not just reweighting), the "commercial exposure, not contribution" reading weakens.
- If the placebo lag distribution is wrong (litigated patents are sued earlier than
  unlitigated ones would have been), pre-suit counts for litigated patents are
  under-counted and β is biased down. A matched-cohort design (each litigated patent against
  same-group, same-grant-month controls censored at its date) would test this.
- Renewal is decided mostly by large firms managing portfolios; 93% of the sample is
  large-entity. If small-entity patents show a different citation gradient, the renewal
  result does not generalize to inventors.

## Limits
- One field (G06F), primary CPC only.
- Litigation coverage ends with 2020 filings, so grants after about 2012 have shorter exposure
  (absorbed only by filing-year fixed effects).
- Linear probability models with in-sample AUC; no held-out evaluation yet.
- Self-citation misses family links that appear only in PatEx continuity data.
- The PPH exclusion uses decision events that include denials.

## Reproduce
```
uv sync
uv run python src/odp_download.py RAW            # needs USPTO_ODP_API_KEY
uv run python src/convert_citations.py RAW WORK
uv run python src/build.py RAW WORK WORK/pilot.parquet
uv run python src/exclusions.py RAW WORK WORK/pilot.parquet
uv run python src/models.py WORK/pilot.parquet output
uv run python src/figure.py WORK/pilot.parquet output/litigation_by_cites.png
```
The built table is in `data/pilot_g06f_2001_2010.parquet` in the project folder (not in git).
