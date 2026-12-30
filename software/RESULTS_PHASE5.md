# Phase 5: where citations sit in the model (H8, H9)

Core software sample (class AND text rule, filed 2001–2014, expedited applications
excluded; 384,457 patents). Design and decision rules were written into `README.md`
("Phase 5") and pushed before any Phase 5 data was built. Holder labels are main's after PR #9:
The project lead's reviewed batch-2 labels, the `defensive` type, and lender assignments read as pledges
(`common.LIEN`). An earlier run on the pre-batch-2 labels gave the same verdicts, with every
number within about 0.01 (see "Rerun on batch-2 labels"). Intervals are 95%, clustered by holder.

## Verdicts

| Hypothesis | Verdict | Governing number |
|---|---|---|
| H8: citations proxy teaching only once nearby filing N is held fixed | **REFUTED** | adding N and novelty shrinks the citation coefficient on the 12th-year fee by 4.5% (bootstrap interval 3.0–5.7%), below the 10% floor |
| H9: buyers screen on the citations they can see | **REFUTED** | in patent-only sales, later citations predict sale (+0.043 pp per log unit, 0.012 to 0.075) at least as well as visible ones (+0.014, −0.025 to 0.053); difference −0.030 (−0.089 to 0.029) |
| Study 3 rerun (no verdict) | citations add little to Q and holder | 12th-year AUC 0.690 → 0.694 (+0.004, 0.002 to 0.008); N and novelty add nothing more |

Both refutations favor the same reading. Citations measure something about the patent
that nearby filing does not explain and that buyers do not appear to read off the face of
the patent. That fits citations as a noisy proxy for latent Q (the plan's own refutation
wording for H9) better than citations as a market-volume artifact or as a signal.

## H8: does nearby filing confound citations?

Unit: 8th- and 12th-year fee decisions, by the holder of record at the due date, with
holder × grant year × stage and CPC subclass × grant year × stage effects and `q_claim` as
the Q control. Citations come from patents granted within five years of the cited patent's
grant. N counts filings in the patent's primary CPC subgroup, by other holders, in the five
years after (N_post) and before (N_pre) its filing year. The main spec drops filings that
cite the patent. Sample A (grants 2008–2012, 90,456 12th-year decisions) governs, because
its rejection-grounded counts are complete.

Shrink S = 1 − β(M1)/β(M0), with a 200-draw holder bootstrap:

| Sample, fee | Measure | β M0 (pp per log unit) | β M1 | S | interval |
|---|---|---|---|---|---|
| A, 12th (governs) | all non-self | 3.11 | 2.97 | 0.045 | 0.031–0.057 |
| A, 12th | examiner | 4.30 | 4.11 | 0.045 | 0.032–0.058 |
| A, 12th | applicant | 2.59 | 2.46 | 0.052 | 0.034–0.066 |
| A, 12th | self | 3.54 | 3.40 | 0.037 | 0.024–0.050 |
| A, 12th | rejection-grounded | 6.18 | 5.94 | 0.039 | 0.027–0.053 |
| A, 12th, N keeps citing filings | all non-self | 3.11 | 2.97 | 0.046 | 0.035–0.061 |
| A, 8th | all non-self | 1.64 | 1.56 | 0.046 | 0.027–0.073 |
| B (2002–2013), 12th | all non-self | 3.23 | 3.07 | 0.047 | 0.034–0.056 |
| B, 8th | all non-self | 1.81 | 1.72 | 0.052 | 0.036–0.078 |

Every cell agrees. The coefficient moves (the intervals exclude zero), but by about a
twentieth, not the quarter the plan predicted. Rejection-grounded citations shrink a
little less than the total (0.039 against 0.045), the direction the plan predicted, but
the gap is inside the noise.

**Why so little moves.** N raises renewal on its own. On the 12th-year fee, N_post adds
+1.9 pp per log unit (1.2 to 2.5) and N_pre subtracts 1.6 (1.1 to 2.1), so growth in the
subgroup, not its size, carries value. That is the backdoor's second arrow (N → W). Its
first arrow (N → citations) is nearly absent. Within subclass × grant year, log citations
correlate 0.04 with N_post and −0.03 with N_pre. A confounder that barely moves the
treatment cannot bias its coefficient much.

**What would overturn this.** The test refutes the claim for this N: filings in the cited
patent's own primary subgroup. Citations arrive from wherever the citing patents sit, so
a better N might count filings in the citing patents' subgroups, in all of the patent's
CPC codes, or among its text neighbors. A post-hoc check (not part of the rule) on main
groups gives the same picture: log citations correlate 0.03 with main-group filings
within subclass × grant year. If an N built on citing-side technology or text similarity
correlated strongly with citations and absorbed their coefficient, H8 would be back.

Novelty is weak. Only 2.9% of core patents put a word into their title or abstract that no
earlier filing used. Its coefficient is +2.3 pp on the 12th-year fee (0.5 to 4.1), but it
correlates 0.02 with citations, so it could not absorb them. Arts, Hou & Gomez's measure
uses claims and descriptions, and a version built on those might do better.

Jointly, with all four citation types in one model (A, 12th-year fee, M1): examiner
+2.3 pp, applicant +1.0, self +2.6, rejection-grounded +3.0 per log unit. All four
intervals exclude zero. Rejection-grounded citations carry the most per unit, as the
pilot found for G06F.

## Study 3 rerun: do citations add to Q and holder?

The logit was fit on 12th-year fees for grants 2002–2007 (29,905 decisions) and scored on
grants 2008–2013 (116,551). AUC is computed within each grant year and then averaged, with
a holder bootstrap on the gains.

| Model | AUC | Gain | Interval |
|---|---|---|---|
| q_claim + subclass + holder's past renewal | 0.690 | — | — |
| + citations (non-self, examiner, self) | 0.694 | +0.004 | 0.002–0.008 |
| + N and novelty | 0.694 | +0.004 | 0.002–0.008 |

The pilot's answer holds once the holder's own renewal habit enters: citations add
about 0.004 of AUC for value outcomes. The gain is real (its interval excludes zero) but
small.

## H9: do buyers screen on visible citations?

At-risk set: 2,267,774 core patent-years while the original holder held the patent
(373,909 patents), 2003–2020. Sales run 2.57 pp per patent-year, and 1.69 of those are
patent-only sales (0.98 to operating companies, 0.71 to non-practicing buyers).
Holder × year effects compare patents inside one seller's portfolio in one year.
V counts non-self citations granted in t−3 to t−1, which a buyer could see. L counts
those granted in t to t+2, from parties other than later owners and defendants.

Coefficients in pp of annual sale probability per log unit (about 2.7 times the count):

| Buyer | V (visible) | L (later) | V − L |
|---|---|---|---|
| patent-only (governs) | +0.014 (−0.025, 0.053) | +0.043 (0.012, 0.075) | −0.030 (−0.089, 0.029) |
| operating-company purchase | −0.001 (−0.035, 0.032) | +0.026 (0.003, 0.049) | −0.027 (−0.070, 0.016) |
| non-practicing | +0.015 (−0.002, 0.031) | +0.017 (−0.003, 0.038) | −0.003 (−0.032, 0.027) |
| business acquisition (placebo) | +0.006 (−0.002, 0.015) | −0.003 (−0.019, 0.014) | +0.009 (−0.008, 0.026) |
| defensive | −0.000 (−0.003, 0.002) | −0.001 (−0.003, 0.001) | +0.001 (−0.004, 0.005) |

Examiner-only versions agree. In patent-only sales, V_ex is +0.020 (−0.043, 0.083) and L_ex
is +0.047 (0.005, 0.089). The plan's sub-claim that examiner citations predict sales to
NPEs fails: V_ex on non-practicing sales is +0.011 (−0.011, 0.034), and L_ex is +0.021
(−0.003, 0.044). For non-practicing buyers alone, neither count clears zero. Dropping
patent-years with a suit in t to t+2 changes nothing (patent-only V +0.014, L +0.042). That check conditions on a later suit, so it only describes.

Two cautions keep this from being a strong refutation of screening:
- **The effects are tiny.** One log unit of later citations raises the sale rate by
  0.043 pp on a 1.69 pp base, about 2.5%. Ninety-five percent of transfers are bundles
  (Phase 1), so the choice inside a seller-year is mostly which lot to sell, not which
  patent. A buyer could still screen lots on citations, a margin this design cannot see.
- **L is later, so it may track Q better than V.** Citation flows persist (corr 0.61
  between log V and log L), and L comes from a later, larger window (mean 3.7 against 2.1
  citations). If both proxy Q and L proxies it better, L wins even if buyers do read V.
  The rule anticipated this reading and calls it "citations proxy unobserved Q". What
  separates it from screening is that V adds nothing once L is held, which a buyer reading
  V would not produce.

## What Phase 5 changes in the model

- **Citations stay as a Q proxy, not a confounded one.** Nearby filing growth enters W
  directly (H8's N coefficients), so value models should carry subgroup growth as a
  control in its own right. Holding it barely changes what citations say.
- **Citations are not a market signal in this data.** The arrow citations → sale can come
  out of the graph. Sales follow later citations as much as visible ones, which is what a
  latent Q driving both would produce.
- **Rejection-grounded citations remain the strongest citation per unit** (+3.0 pp per
  log unit jointly). H10 (continuation families) is the place to test whether they track
  teaching within a shared specification.

## Data notes
- This container rebuilt the Phase 1–4 pipeline from the raw ODP files. The core sample
  matched exactly (384,457). `q_index.py` draws its fit half of holders from an unordered
  duckdb result, so the rebuilt split differs from Phase 4's. The claim-text Q weights
  came out −3.6 pp per SD of first-claim words (Phase 4: −4.2) and +0.64 per independent
  claim (+0.64), with corr 0.977 with the Q index. Its held-out 12th-year validity is
  +2.0 pp per SD (1.4 to 2.6; Phase 4: +4.1, wider interval).
- Rejection-grounded counts cover granted applications only (the Office Action dataset has
  no assignee for abandoned ones). 22% of sample A patents have one.
- Self citations: the citing patent's holder at grant had held the cited patent by the
  citing grant date (holder ids from `holders.py`, including initials aliases).

## Rerun on batch-2 labels (2026-10-27)
The first Phase 5 run used the holder panel from before PR #9. After main was merged in, the
holder panel, fee decisions, Q scores and citation measures were rebuilt, and H8 and H9 were
rerun. All verdicts held. The shrink S stayed at 0.045. In patent-only sales, V moved from
+0.015 to +0.014 and L from +0.044 to +0.043. The one visible change is in sales to
non-practicing buyers, whose rate fell from 0.77 to 0.71 pp. L there went from +0.020
(0.001 to 0.040) to +0.017 (−0.003 to 0.038), so it no longer clears zero. The
pre-batch-2 outputs are kept in `WORK/pre_batch2_p5/`.

## Reproduce
```
uv run python src/download.py RAW      # now also g_us_patent_citation, g_patent_abstract
# Phase 1-4 steps as in README.md (holders, text_rule, sample, panel, claims, apps,
# alice, features, lapse, q_index, q_claim)
uv run python src/cites.py RAW WORK    # cit_core, rej_core, n_core, novelty
uv run python src/h8.py WORK output/core
uv run python src/h9.py WORK output/core
```
