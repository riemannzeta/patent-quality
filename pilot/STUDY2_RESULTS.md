# Study 2 pilot: do G06F inventors differ within firms, and does it persist?

Run 2026-10-19. Code: `src/study2_build.py`, `src/study2_firms.py`, `src/study2_models.py`;
data: `data/study2_g06f_apps.parquet` (+ `_team`, `study2_firm`); numbers:
`output/study2_value_added.csv`, `output/study2_persistence.csv`.

## Sample
The sample holds 161,335 published utility applications filed 2001–2010 whose primary
current CPC subclass is G06F, after dropping expedited applications. It includes every
outcome of examination, so it does not condition on grant: 67% issued.
- **Inventors** are PatentsView's disambiguated pre-grant inventors: 166,574 people, 2.6
  per application.
- **Firms** come from the first assignment recorded within two years of filing (82%), else
  the assignee on the publication (8%). The remaining 10% have no assignee, so each lead
  inventor counts as their own firm. Most pre-2012 publications name no assignee, which is
  why the assignment records matter. The two-year limit keeps later sales out of the firm
  definition.
- **Examiner and art unit** come from PatEx. Prosecution events come from PatEx
  transactions.

| Outcome | Mean | Notes |
| --- | --- | --- |
| granted | 67.1% | |
| allowed on first action | 6.0% | first merits action was a notice of allowance |
| rejections mailed | 2.48 | non-final plus final |
| granted and 8th-year fee paid | 42.8% | missing if granted after 2018 (0.3%) |
| granted and 12th-year fee paid | 26.4% | missing if granted after 2014 (6.3%) |
| §102/103 rejection citations | 0.74 (log) | later applications' rejections citing this publication or its patent, 2008–mid-2017 |
| forward citations, 5 years from publication | 0.63 / 0.46 / 0.27 (log) | examiner / applicant / self, to the publication or its patent |

Every citation measure counts citations to the published application as well as to the
patent, so abandoned applications contribute citations too.

## Model
Each outcome is residualized on firm × filing-year and CPC group × filing-year fixed
effects. Prosecution outcomes (grant, first-action allowance, rejections) also get examiner
fixed effects. Each application's residual is credited equally to its inventors (weight 1/n).
An inventor's value-added is the weighted mean of those residuals, shrunk toward zero by
empirical Bayes. The signal variance τ² comes from the covariance between each inventor's
odd- and even-numbered applications.

## 1. Inventors differ within firm-years
| Outcome | τ (SD of true inventor effect) | τ ÷ residual SD | mean reliability, inventors with 3+ applications |
| --- | --- | --- | --- |
| granted | 7.8 pp | 0.22 | 0.21 |
| allowed on first action | 1.6 pp | 0.08 | 0.03 |
| rejections mailed | 0.33 | 0.23 | 0.21 |
| 8th-year renewal | 11.2 pp | 0.29 | 0.30 |
| 12th-year renewal | 10.4 pp | 0.30 | 0.32 |
| rejection citations | 0.21 | 0.35 | 0.38 |
| examiner citations | 0.18 | 0.33 | 0.36 |
| applicant citations | 0.18 | 0.29 | 0.30 |
| self citations | 0.24 | 0.51 | 0.55 |

Within the same firm, year and technology group, an inventor one SD above average has a
renewal rate about 10 points higher (26% base) and a grant rate about 8 points higher (67%
base). First-action allowance barely varies by inventor; examiners drive it.

## 2. Persistence: 2001–2005 estimates predict 2006–2010 outcomes
Value-added is re-estimated from applications filed 2001–2005 only. Then each 2006–2010
application gets the mean of its inventors' earlier estimates; 52% of later applications
have at least one inventor with earlier filings. The forecast coefficient is the slope of
later outcomes on that team mean. A slope of 1 means the earlier estimate predicts without
bias, and 0 means no persistence.

| Outcome | forecast coefficient | 95% CI |
| --- | --- | --- |
| 12th-year renewal | 0.97 | 0.81 – 1.14 |
| 8th-year renewal | 0.92 | 0.79 – 1.05 |
| granted | 0.81 | 0.58 – 1.03 |
| rejection citations | 0.79 | 0.70 – 0.88 |
| applicant citations | 0.71 | 0.52 – 0.89 |
| rejections mailed | 0.71 | 0.56 – 0.86 |
| examiner citations | 0.67 | 0.56 – 0.77 |
| self citations | 0.57 | 0.47 – 0.68 |
| allowed on first action | 1.8 | −1.2 – 4.8 |

Every outcome but first-action allowance persists. The renewal estimates forecast almost
without bias.

## 3. Scouting: do early-citation measures predict later value?
Effect on later outcomes of a one-SD higher earlier inventor estimate (team mean):

| Earlier measure | later 12th-year renewal (pp, base 26.4) | later grant (pp, base 73.2) | later rejection citations (log) |
| --- | --- | --- | --- |
| renewal (12th-year) | 3.3 (2.8 – 3.9) | 1.2 (0.7 – 1.7) | 0.016 (0.007 – 0.025) |
| grant | 1.0 (0.4 – 1.5) | 2.0 (1.5 – 2.6) | 0.005 (−0.011 – 0.020) |
| rejection citations | 0.8 (0.3 – 1.2) | 0.4 (−0.2 – 1.0) | 0.073 (0.064 – 0.081) |
| examiner citations | 0.6 (0.2 – 1.0) | 0.5 (−0.1 – 1.1) | 0.044 (0.037 – 0.051) |
| applicant citations | 0.5 (0.1 – 0.8) | 0.1 (−0.2 – 0.5) | 0.034 (0.024 – 0.044) |
| self citations | 0.7 (0.1 – 1.3) | 1.1 (0.6 – 1.6) | 0.010 (−0.004 – 0.025) |

An inventor's citation record predicts the later citation record well and later renewal
weakly. A one-SD better citation record raises the later renewal rate by 0.5–0.8 points.
A one-SD better renewal record raises it by 3.3 points, four to seven times more. So
citations identify inventors whose work later examiners and applicants cite, but those
inventors' patents are only slightly more likely to be kept in force. Whether an owner pays
to keep an inventor's patents is the stronger signal of that inventor's value.

## Caveats
- **Not a real-time test.** Earlier-period renewal of 2001–2005 filings is observed around
  2013–2019, and their five-year citations by about 2012. The test measures whether
  inventor differences are stable. It does not show what a scout in 2006 could have known.
  A real-time version should use only information dated before each later filing.
- **Teams carry over.** Coinventors who work together in both periods share credit, so part
  of the persistence may belong to stable teams rather than individuals. A leave-coinventor
  version would score each later application using only earlier work done without the
  current coinventors.
- **Attorneys and in-house practice** are not controlled. They may explain part of the
  persistence in rejections and grant.
- **Self citations** are partly mechanical: prolific inventors cite their own later work.
  The firm part of the self-citation test uses PatentsView pre-grant assignees, which miss
  most pre-2012 firms, so some firm self citations count as applicant citations.
- **Publication.** Applications with a non-publication request, and those abandoned before
  18 months, are not public and are absent.
- **Equal credit** ignores inventor order, which is noisy anyway (IBM lists inventors
  alphabetically).

## What would overturn these readings
- A leave-coinventor persistence test that drives the renewal forecast coefficient toward
  zero would mean teams, not inventors, persist.
- A real-time test in which citation measures available before a filing predict its renewal
  as well as past renewal does would reverse the scouting conclusion.
- Attorney fixed effects that absorb most of τ for grant and rejections would mean those
  outcomes measure the prosecutor rather than the inventor.
