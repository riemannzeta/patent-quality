# Phase 1 pilot: computing patents (CPC G06F), filed 2001–2010

Status (2026-10-19): robustness checks in ROBUSTNESS_RESULTS.md; Study 2 inventor pilot in
STUDY2_RESULTS.md.
Status (2026-10-18): models 1–6 have run on USPTO Open Data Portal data (api.uspto.gov
with the environment's USPTO_ODP_API_KEY; PatentsView tables now live there). Results in
RESULTS.md; an earlier KPSS market-value check is in RESULTS_kpss.md.

## Goal
Replicate the litigation–forward-citation link (Lanjouw & Schankerman 2001; Allison et al. 2004)
for G06F patents filed 2001–2010, then re-estimate it after each correction in the study plan.

## Inputs (to download once access exists)
| Dataset | Host | Tables needed |
| --- | --- | --- |
| PatentsView granted + pre-grant | data.uspto.gov / patentsview.org | patent, application, us_patent_citation (with citation category), inventor (disambiguated), assignee, cpc_current, pg_published_application |
| PatEx | data.uspto.gov | application_data, transactions, continuity |
| Office Action Research Dataset | data.uspto.gov | office_actions, rejections, citations |
| Patent Litigation Docket Reports | data.uspto.gov | cases, documents/patents |
| Maintenance fee events | data.uspto.gov | MaintFeeEvents |
| KPSS patent values | kelley.iu.edu (Stoffman) or GitHub mirror | patent_values |

## Models (in order)
1. Raw: P(litigated) ~ log(1 + forward cites within 5 yrs of publication) + CPC group × filing-year FE.
2. + pre-complaint citations only.
3. + split by citer type: examiner / applicant-unrelated / self (inventor, assignee, family).
4. + family size, claim count, backward cites, applicant type.
5. + examiner and art-unit × year FE on the citing side; heavy-citer downweighting.
6. Rejection-grounded citations (office actions ≥ 2008) as the regressor.
Exclusions: Track One, accelerated exam, make-special, PPH.
Report coefficient and AUC at each step.

## Stack
uv project; DuckDB for joins over the TSVs; pandas/statsmodels for models; matplotlib for figures.
Disk: ~30 GB free in the container, so download only needed tables and filter to G06F early.
