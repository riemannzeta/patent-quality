# Interim result: forward citations vs. KPSS market value, G06F filings 2001–2010

Status (2026-10-18): a substitute run, not the litigation pilot in README.md. The USPTO
tables still cannot be downloaded (see README), so this run uses the only reachable patent
outcome data: the KPSS extended dataset (Kogan, Papanikolaou, Seru & Stoffman 2017, updated
through 2025), which covers patents granted to CRSP-listed firms.

## Sample
133,089 patents with an inventive G06F code (main groups G06F1–G06F40; indexing codes
G06F2xxx excluded), filed 2001–2010, granted to 1,180 listed firms. KPSS lists CPC codes
alphabetically, so the primary class is unknown; each patent takes its first inventive G06F
main group as its group.

## Results
Outcome: log KPSS value (1982 $M). Regressor: log(1 + lifetime forward citations through 2025).
Standard errors clustered by firm.

| Model | β (log cites) | 95% CI | within R² |
| --- | --- | --- | --- |
| 1 group × filing-year FE | 0.296 | 0.165 – 0.427 | 0.04 |
| 2 + grant-year FE | 0.312 | 0.169 – 0.455 | 0.04 |
| 3 + log patents per firm-day | 0.225 | 0.119 – 0.331 | 0.15 |
| 4 + firm FE | −0.001 | −0.005 – 0.003 | 0.55 |
| 5 + firm × grant-year FE | 0.000 | −0.001 – 0.001 | 0.83 |

Citations rank patents into the top value decile with AUC 0.61 across firms and 0.505
within a firm's own patents granted in the same year.

![binned means](output/kpss_value_by_cites.png)

Highly cited G06F patents belong to firms whose patents the stock market values highly;
within a firm, citations carry no information about value. The whole association runs
between firms.

## Why this does not settle the question
- KPSS splits a firm's grant-day stock return equally across all patents granted that day,
  so it cannot see patent-level differences within a firm-day, and the market sets it
  before nearly any citation exists. A within-firm null therefore fits three stories:
  citations do not track value; the market cannot see quality at grant; or KPSS is too
  coarse at the patent level.
- `cites` is a lifetime count with no examiner / applicant / self split, so the planned
  corrections (models 2–6 in README) cannot run on it.
- Only listed firms appear; universities, startups and individual inventors are absent.

What would overturn the between-firm reading: a within-firm citation effect on litigation,
maintenance-fee payment, or rejection-grounded citations once the USPTO tables arrive.
What would confirm it: those outcomes also go flat once firm fixed effects enter.

## Reproduce
```
uv sync
uv run python src/kpss_build.py RAW_DIR data/kpss_g06f_2001_2010.parquet
uv run python src/kpss_models.py data/kpss_g06f_2001_2010.parquet output
```
RAW_DIR holds KPSS_2025.zip and Match_patent_cpc_2025.zip from
raw.githubusercontent.com/KPSS2017/Technological-Innovation-Resource-Allocation-and-Growth-Extended-Data/master/.
