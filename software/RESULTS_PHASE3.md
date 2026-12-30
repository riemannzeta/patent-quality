# Phase 3: first-fee lapses, examiner leniency (H2), Alice (H3) and a Q index

Run 2026-10-25 on the core software sample (filed 2001–2014, class rule AND text rule).
Tables are in `output/core/`. The buyer-kind split the project lead asked for after H1 now sits in
the panel itself (`transfers`, `decisions` and `patent_years` carry `buyer_kind`), so
every later model can condition on it.

## Summary

1. **Pre-grant features sort lapses within a holder's own portfolio, though weakly.**
   With holder × grant-year fixed effects, a first independent claim one SD longer
   (narrower) raises the chance of lapse at the first fee by 2.9 pp on a 13.3% base. An
   extra SD of independent claims lowers it by 0.6 pp. A patent from an examiner one SD
   more lenient lapses 0.6 pp more often, holding its claim length fixed.
2. **H2: lenient examiners grant broader claims on patents that are worth less.**
   Applications assigned to more lenient examiners are granted more often and with less
   narrowing. The patents they grant at the margin, which a strict examiner would have
   refused, are as likely as the average grant to survive the 4th-year fee (88% against
   88%) but less likely to survive the 12th-year fee (40% against 48%). The plan's
   refutation ("leniency widens claims but moves neither renewal nor PTAB survival")
   fails: leniency moves renewal, and moves it down.
3. **H3: Alice moved suits more than renewals.** Patents the classifier scores as more
   vulnerable did not lapse faster at their 4th- or 8th-year fees after Alice. Suits on
   them fell by about 0.03 pp per patent-year per SD of vulnerability (about 18% of the
   base rate), but that decline began around 2011, before Alice. Sales did not change.
   The plan's reading of that pattern: renewal does not price validity, so suits, sales
   or PTAB must carry the validity test.
4. **A pre-grant Q index carries across holders.** An index fit to first-fee lapses on
   half the holders predicts the 8th- and 12th-year fees of the other half (+3.2 and
   +5.5 pp per SD) and fees paid by a later buyer (+2.8 pp per SD). The common factor among
   the indicators is weak: the first eigenvalue takes 34% of their variance, against 25%
   for four unrelated indicators.

## Data

| | |
| --- | --- |
| Software art units (≥200 grants, ≥50% core patents) | 127 |
| Applications filed 2001–2014 in them, granted or abandoned (expedited excluded) | 516,287 |
| … with leave-one-out examiner leniency (examiner has ≥10 other applications in the art unit-year) | 449,093; 2,214 examiners |
| Grant rate | 64.3% |
| SD of examiner leniency | 16 pp of grant probability |
| Core patents with first-fee decisions due by April 2026 | 384,192; 27,817 holders |
| Lapse at the first fee | 13.3% |
| Training set for the Alice classifier (an office action mailed July 2014 – June 2017) | 126,350 applications; 13.4% got an Alice §101 rejection |

Claim measures come from PatentsView claim text at grant (`g_claims`) and at publication
(`pg_claims`). The median first independent claim grows from 108 words at publication to
199 at grant; examination roughly doubles its length.

## First-fee lapses within a holder

`src/lapse.py`. Percentage points of lapse per SD of each indicator. Fixed effects:
holder × grant year, CPC subclass × grant year, entity status at filing. 95% intervals
clustered by holder.

| Indicator | Alone, within holder | Alone, across holders | Joint, within holder |
| --- | --- | --- | --- |
| First independent claim, log words (more = narrower) | **+2.9** (0.1, 5.7) | +2.8 (−0.1, 5.7) | +3.3 (−0.4, 7.0) |
| Shortest independent claim, log words | +2.5 (−0.0, 5.1) | +3.0 (−0.4, 6.3) | |
| Independent claims | **−0.57** (−1.0, −0.1) | −1.6 (−3.4, 0.3) | **−0.51** (−1.0, −0.0) |
| Narrowing in examination | +1.0 (−0.1, 2.2) | +1.3 (−0.3, 3.0) | +0.4 (−0.1, 0.9) |
| Examiner leniency | +0.08 (−0.03, 0.18) | +0.17 (−0.2, 0.6) | **+0.65** (0.06, 1.2) |
| Alice vulnerability (pre-Alice grants) | +0.14 (−0.05, 0.32) | −0.75 (−1.6, 0.1) | |

The joint model uses the 170,351 decisions with all four indicators. Among patents held
by NPEs (4,875 decisions) no indicator is distinguishable from zero.

Intervals are wide because a few holders with tens of thousands of patents dominate the
clustered errors. Claim length keeps its effect when holder effects enter, so it varies
within holders. The number of independent claims and Alice vulnerability lose most of
theirs: holders that file many independent claims, or hold business-method patents,
also renew differently.

**Weakest-link check.** The model says value is a product of factors, so breadth should
matter less for a patent Alice made vulnerable. For decisions due after Alice on pre-Alice
grants, the claim-length × vulnerability interaction on lapse is −0.22 pp (−0.43, −0.01)
against a main effect of +2.8: claim length matters a little less for vulnerable
patents, the sign the multiplicative model predicts, but the interaction is small.

## H2: examiner leniency

`src/h2.py`. Leniency is the examiner's grant rate on their other applications in the
same art unit and filing year, minus the art unit-year rate. Coefficients are per 10 pp
of leniency, with art unit × filing year cells and, in the second column, firm effects
(firm = employer assignee recorded within two years of filing). Errors are clustered by
examiner.

| Outcome | Art unit × year | + firm | Mean |
| --- | --- | --- | --- |
| Balance: first claim log words at publication | −0.013 | −0.011 | 4.53 |
| Balance: independent claims at publication | +0.018 | +0.007 (n.s.) | 3.68 |
| Balance: small or micro entity | −0.008 | −0.002 | 0.17 |
| Balance: published at all | −0.008 | −0.003 | 0.90 |
| First stage: granted | **+0.074** | **+0.064** | 0.64 |
| Reduced form: alive after 4th-year fee | +0.065 | +0.056 | 0.57 |
| Reduced form: alive after 8th-year fee | +0.053 | +0.045 | 0.45 |
| Reduced form: alive after 12th-year fee | +0.032 | +0.027 | 0.26 |
| Among granted: narrowing (log words) | −0.048 | −0.049 | 0.74 |
| Among granted: first claim log words at grant | −0.067 | −0.066 | 5.28 |
| Among granted: independent claims at grant | +0.026 | +0.027 | 3.22 |

Balance holds closely but not perfectly. The imbalances are statistically detectable
with 450,000 applications and small in size: 10 pp of leniency goes with 1% shorter
filed claims and 0.2 pp fewer small entities once firm effects enter. Firm effects
absorb most of it, so the firm column is the one to read.

![Renewal of the marginal grant](output/core/h2_marginal.png)

**The marginal grant.** Instrumenting grant with leniency gives the survival rate of the
patents that only a lenient examiner grants:

| Fee | Marginal grant (IV, + firm) | Average granted patent |
| --- | --- | --- |
| 4th year | 87.6% (86.4, 88.9) | 88.5% |
| 8th year | 67.3% (65.1, 69.5) | 71.4% |
| 12th year | 40.4% (37.5, 43.3) | 48.3% |

The margin renews as often as the average at the first fee, then falls behind: by the
12th year it lags by 8 pp, a sixth of the average survival. Lenient examiners therefore
add patents with broader claims and lower value to their holders. The comparison holds
the originating firm fixed, so it is not a difference in who files with lenient
examiners.

The rows "among granted" condition on grant, which leniency itself moves, so they
describe the patents that issue rather than estimate an effect on scope.

## H3: Alice

`src/alice.py` trains a TF-IDF + logistic classifier on the published first independent
claim. Folds are grouped by art unit, so the score never learns an art unit's habits from
its own examiners.

| | |
| --- | --- |
| Cross-validated AUC | 0.80 |
| AUC within art units (weighted mean) | 0.57 |
| Alice rejection rate, top decile of score / bottom half | 46.7% / 4.0% |

The terms that raise the score are business vocabulary (hire, advertisement, workflow
management, dispute, postage, job candidate, expense, voter); the terms that lower it are
hardware and systems vocabulary (cores, voltage, cache, circuit, processor). The score
therefore separates kinds of technology well and patents within one art unit poorly. It
measures exposure to Alice as a technology, not each claim's drafting.

`src/h3.py` scores the 224,924 core patents granted before June 19, 2014 on their
granted claim, standardizes the score, and runs difference-in-differences.

| Outcome (per SD of vulnerability, after vs before Alice) | Estimate | 95% interval | Base |
| --- | --- | --- | --- |
| Fee paid, all stages (pp) | −0.38 | (−0.75, −0.02) | 79.5% |
| 4th-year fee | −0.07 | (−0.51, 0.36) | |
| 8th-year fee | −0.68 | (−1.57, 0.21) | |
| 12th-year fee | −2.2 | (−8.1, 3.8) | |
| … operating-company holders | −0.36 | (−0.73, 0.02) | |
| … NPE holders | −0.17 | (−1.56, 1.22) | |
| Suit by holder (pp per patent-year) | −0.024 | (−0.047, −0.000) | 0.16 |
| Sale (pp per patent-year) | −0.068 | (−0.138, 0.002) | 2.67 |

Renewal compares patents of one holder at the same fee stage (holder × stage effects),
within CPC subclass × grant year × stage cells and stage × due-year effects. Suits and
sales use patent and subclass × year effects.

![Event study around Alice](output/core/h3_event.png)

The event study tells more than the pooled rows:
- **Fees** show no response in 2014–2019. Vulnerable patents fall behind only for
  decisions due 2020–2024, most of them 12th-year fees on patents granted 2008–2013.
  This may be a delayed pricing of validity at the expensive last fee, or a trend in
  business-method patents unrelated to Alice; the design cannot separate the two.
- **Suits** by vulnerable patents' holders ran above trend in 2008–2010 and fell to the
  2013 level by 2011, then stayed about 0.03 pp below it after Alice. Part of the drop
  predates Alice, when Bilski (2010), the America Invents Act's joinder rule (2011) and
  covered business method review (2012) already targeted the same patents.
- **Sales** show no change.

By the plan's own refutation, "vulnerable patents renew and sell at the same rates after
Alice" holds for the first two fees and for sales. Renewal at those stages does not price
validity, which fits H1: early renewal is a holder's habit, and a fee of a few thousand
dollars is cheap insurance. Validity shows up, if at all, in suits.

## Q index and its reliability

`src/q_index.py`. Four pre-grant indicators enter: first-claim length, independent
claims, narrowing and leniency (Alice vulnerability exists only for pre-Alice grants, so
it is left out).

Correlations within holder × grant year:

| | Claim length | Indep. claims | Narrowing | Leniency |
| --- | --- | --- | --- | --- |
| Claim length | 1 | −0.05 | 0.26 | −0.19 |
| Independent claims | | 1 | −0.04 | −0.00 |
| Narrowing | | | 1 | −0.06 |
| Leniency | | | | 1 |

Three of the four share a scope factor: strict examiners narrow claims and the claims
that issue are longer. Independent claims stand apart. The first eigenvalue takes 34% of
the variance, so a composite of these four indicators has low reliability as a measure of
a single latent quality. That ceiling is itself a result the plan anticipated.

The index weights come from first-fee renewal on a random half of holders (holder ×
grant-year effects, original holders only): per SD, claim length −4.9 pp, independent
claims +0.8, narrowing −0.6, leniency −0.9. On the other half of holders, the index
standardized to SD 1:

| Outcome, held-out holders | pp per SD of index | 95% interval |
| --- | --- | --- |
| 4th-year fee (original holder) | +1.1 | (0.7, 1.6) |
| 8th-year fee | +3.2 | (1.5, 4.9) |
| 12th-year fee | +5.5 | (1.4, 9.6) |
| Any fee after a transfer, decided by the buyer | +3.1 | (1.8, 4.5) |
| Holder suit per patent-year (holder × year effects) | +0.014 | (0.002, 0.027) |

The index predicts outcomes it was not fit to, on holders it never saw, and under new
owners. That answers the plan's separability worry in part: a patent-level component
survives a change of holder. In size, though, one SD of the index moves the 12th-year fee
by about 5 pp, where one SD of holder identity moves renewal by 15.7 pp (H1) and one SD
of inventor by about 10 pp (Study 2). Claim text read at grant is a weak scout.

## What would overturn these readings

- **H2.** If examiners were not assigned as if at random, the marginal-grant comparison
  would mix examiner quality with application quality. The firm-effects version shrinks
  every balance coefficient toward zero, but a test on prior-art citations in the filed
  application (unaffected by the examiner) would strengthen it. A second check: lenient
  examiners' patents should also lose more often at PTAB (Feng & Jaravel); that test
  needs the PTAB data, not yet joined.
- **H3.** The score mostly separates business methods from systems. Any shock that hit
  business-method patents after 2014 for other reasons (CBM review, a shift in which
  firms held them) would load on it. A within-art-unit score, trained with art-unit
  effects, would separate claim drafting from technology; the current within-unit AUC of
  0.57 is too weak for that test.
- **Lapse study.** Holders might choose claim length and the number of independent claims
  with the expected value of the invention in mind, so claim scope partly measures what
  the holder already knew. Leniency is the one indicator the holder did not choose, and
  its within-holder effect (+0.65 pp per SD) is the cleanest.
- **Q index.** If the buyer-renewal result came from buyers who select patents by the
  same features, it would be selection, not separability. Restricting to mergers and
  lots of 1,000+ patents (as in H1) would test this; not yet run.

## Not yet done
- PTAB survival for H2 (the API is reachable; not joined).
- Alice classifier with art-unit effects, so vulnerability varies within technology.
- Q index with Alice vulnerability for pre-Alice grants, and with citations (H8–H9).
- Hand check of holder-type and buyer-kind labels before H4–H6.

## Files
- `output/core/lapse.csv`, `lapse_descriptives.csv`: lapse models
- `output/core/h2.csv`, `h2_marginal.png`: leniency
- `output/core/alice_cv.csv`, `alice_terms.csv`: classifier
- `output/core/h3.csv`, `h3_event.csv`, `h3_event.png`, `h3_descriptives.csv`: Alice DiD
- `output/core/q_corr.csv`, `q_weights.csv`, `q_validity.csv`, `q_summary.csv`: Q index
