# Phase 4: holder terms (H4–H7) and PTAB survival

Run 2026-10-26 on the core software sample (filed 2001–2014, class rule AND text rule;
384,471 patents), plus 61,121 core-rule patents filed 1995–2000 for the *eBay* test only.
The designs and decision rules were committed to `README.md` (commit 71847e5) before any
Phase 4 model ran. Two robustness checks were added after the first run, and each is marked
below. Tables are in `output/core/` (`h4*`, `h5*`, `h6*`, `h7*`, `ptab*`).

The earlier phases' raw data did not survive the old container, so Phase 4 rebuilt the
panel from the same sources. The rebuild reproduces Phase 3: 384,471 core patents
against 384,457, and the Q index predicts held-out holders' 12th-year fees at +5.7 pp per
SD against +5.5 pp.

## Rerun with batch-2 labels and the lien fix (2026-10-27; supersedes the H1, H4 and H5 numbers below)

The project lead reviewed all 200 batch-2 holders on 2026-10-27, accepting every proposal and
resolved the 20 rows Claude had marked unsure: 12 as NPEs (Global Equity, Blue Sky, T-Rex,
Longhorn and others) and 8 as operating companies. Three changes followed.
- **Labels.** `labels/holder_labels.csv` grows from 119 to 336 rows (197 NPE, 136
  operating, 3 defensive).
- **Name collisions.** Fifteen more shared first words now key on three words (Monument,
  IPG, Polaris, Saturn, Sovereign, CDC, Constellation, Daedalus, BSG, Location, EON, BE,
  Far, Lone, Lighthouse). The assertion halves are labeled NPE (Monument Peak Ventures,
  IPG Electronics 502–504, Polaris Innovations, Saturn Licensing, Sovereign Peak Ventures,
  Daedalus Blue and others) and the product halves operating (Polaris Industries, IPG
  Photonics, BE Aerospace and others).
- **Liens.** An assignment whose assignee is a lender, an agent or a trustee is now a
  pledge, and the assignment back is a release (`common.LIEN`). The pattern covers "as
  collateral/administrative agent", "as trustee", the five lenders in batch 2 (Wilmington
  Trust, Credit Suisse, Highbridge, the KIP P1 funds, KPS) and banks that record liens as
  plain assignments (JPMorgan Chase Bank N.A., Bank of America N.A., Wells Fargo, PNC,
  Silicon Valley Bank). The fix removes 13,094 false sales on 6,340 patents, more than
  the 4,800 estimated, because of the banks. Patents banks obtain from their own employees
  are untouched.

Holders, panel, H1, H1 by buyer, H4, H5, H6, H7 and the PTAB models were rerun.
Pre-rerun tables are kept outside the repo.

| | Hand-check rerun (10-26) | Batch-2 rerun (10-27) | Verdict now |
| --- | --- | --- | --- |
| H1 renewal pass-through, all | 0.78 | 0.78 (0.47, 1.08) | passes |
| H1 renewal, non-practicing buyers | 0.57 (0.45, 0.69); 76 buyers | 0.63 (0.49, 0.77); 60 buyers | |
| H1 suits, patent-only purchase | 0.76 | 0.77 (0.26, 1.28) | suits follow the buyer |
| H1 suits, acquisition | 0.05 | 0.05 (−0.06, 0.16) | seller's habits stay |
| Holder suits after sale, NPE buyer | +0.88 pp | +1.02 pp (se 0.07) | |
| Holder suits after sale, defensive buyer | −0.86 pp | −0.85 pp (se 0.32) | |
| H4 suits, *eBay* | +0.12 (−0.47, 0.71); leads fail | +1.98 (−0.48, 4.45); holder suits +2.56 (0.37, 4.75); leads pass (p = 0.73, 0.11) | wrong sign, small group |
| H4 suits, *Octane*, holder | −1.44 (−2.37, −0.52) | −1.39 (−2.39, −0.39); −0.86 (−2.18, 0.46) with 2013 dropped | fragile, as before |
| H4 renewal, IPR | −4.5 pp; leads pass | −4.0 (−7.8, −0.3); leads pass (p = 0.44) | decline |
| H4 renewal, *Octane* | −9.1 pp; leads fail | −10.3 (−18.5, −2.0); leads fail (p = 0.015) | does not stand |
| H4 renewal, *TC Heartland* | −7.5 pp; leads pass | −9.4 (−17.4, −1.5); leads pass (p = 0.36) | decline |
| H5 NPE minus operating slope (rule) | 0.70 (0.33, 1.07) | 0.80 (0.37, 1.23) | **support** |
| H5 gap, controls × NPE | 0.30 (0.05, 0.55) | 0.23 (−0.06, 0.52) | weaker |
| H5 bought-op minus NPE | −0.62 (−1.01, −0.23) | −0.70 (−1.15, −0.26) | deterrence holds |
| Countersued within 2 years | NPE 2.0%, operating 4.3% | NPE 1.5% (11,401 suits), operating 4.5% | |
| H6, H7 | | every coefficient moves by less than its se | unchanged |

**H1 holds.** The buyer split reads as before. Patent-only buyers bring their own suit
habits, in business acquisitions neither party's suit habit carries over, and non-practicing buyers raise holder suits by about
1 pp a year. Sixteen former NPE buyers left that group, most of them spin-offs and banks,
and the remaining NPE buyers pass through a little more of their renewal habit.

**H5 holds under its rule but leans on overlap.** Exposure still raises suits by NPEs (0.81
pp per log unit) and leaves operating companies flat (0.014). When every control is allowed
to differ by holder type, the exposure gap shrinks to 0.23 and its interval now touches
zero. The newly labeled NPEs sue where their technology overlaps the defendant's (overlap ×
NPE rises from 0.08 to 0.13), so exposure and overlap share the signal. The countersuit
check sharpens: operating plaintiffs are countersued three times as often as NPEs.

**H4 stays mixed, and *eBay* now points the wrong way.** Batch 2 moved more than half of the
pre-2006 NPE group to operating, leaving 470 patents in 70 holders. On that group, NPE-held
patents drew *more* suits after *eBay*, by about 2–2.6 pp a year, with leads that pass.
H4 predicted fewer. Its interval is wide, the group is small, and one significant
coefficient among a dozen ruling-by-outcome tests is about what chance delivers, so it reads
as no support rather than a finding. The renewal declines after IPR and *TC Heartland*
survive and grow; *Octane*'s still fails its lead test.

Falsifiers to watch: if a suit-based NPE rule (originates nothing, sues on most holdings)
puts the batch-2 NPEs back into the *eBay* window and the sign returns to zero, the *eBay*
result is a composition artifact. If the H5 gap disappears once overlap is interacted
with exposure, the deterrence reading weakens to a targeting reading.

## Rerun with hand-checked holder labels (supersedes H4, H5 and PTAB-by-holder numbers below)

A hand check of the 62 holders that drive H4 and H5 found mislabels in both directions.
The rule called Compaq, GlobalFoundries, Lenovo, JDA, UBS and other product companies NPEs.
Compaq alone was about half the *eBay* treated group. The rule also called heavy
plaintiffs such as Melvino, PersonalWeb and Blue Spike operating companies. Six or more
name keys merged unrelated firms, among them Phoenix Licensing and Phoenix Contact, and
Marathon Patent Group and Marathon Oil. The project lead reviewed the 28 holders in H4's NPE group
on 2026-10-26 and changed two of them. Rockstar is now **defensive**, a syndicate of
operating companies, and Core Wireless (NPE) is split from Core Mobility (operating).
Claude's proposals stand for the 34 heavy plaintiffs, which the project lead did not mark.

Code changes:
- `common.COLLIDE` keys 14 shared first words on three words.
- A new `defensive` holder type (RPX, Rockstar, CPTN) sits out of every NPE-versus-operating
  contrast. Buyers of that type form their own buyer kind.
- `labels/holder_labels.csv` now has 119 rows.

Holders, panel, H4, H5 and the PTAB models were rerun. Pre-rerun tables are kept outside
the repo.

The relabel sharpens the NPE group. Before each ruling, NPE-held patents now draw suits at
3.6–3.7% a year around IPR and *Octane*, against 0.26% for operating holders. The first
run showed 0.6–1.2% against 0.28%.

| | First run | Rerun | Verdict now |
| --- | --- | --- | --- |
| H4 suits, *eBay* | −0.03 | +0.12 (−0.47, 0.71); leads fail (p = 0.04) | no effect |
| H4 suits, IPR | −0.23 | +0.11 (−1.81, 2.03) | no effect |
| H4 suits, *Octane* | −0.55 (−1.02, −0.07) | −1.00 (−2.01, 0.02); holder-plaintiff suits −1.44 (−2.37, −0.52); both lose significance with 2013 dropped (−0.41, −0.79) | meets the rule only for holder suits, still fragile |
| H4 low-Q triple, *Octane* | +1.45 (wrong sign) | +2.17 (0.13, 4.21), wrong sign | refuted |
| H4 suits, *TC Heartland* | +0.26 (wrong sign) | −0.11 (−0.58, 0.37) | no effect |
| H4 renewal, IPR | −0.04 | −4.5 pp (−8.5, −0.6); leads pass (p = 0.29) | decline |
| H4 renewal, *Octane* | −12.1 pp | −9.1 pp (−17.5, −0.6); **leads fail** (p = 0.02, mean lead +6.4) | does not stand |
| H4 renewal, *TC Heartland* | −12.1 pp | −7.5 pp (−14.7, −0.4); leads pass (p = 0.78) | decline |
| H5 NPE exposure slope | 0.56 (0.30, 0.81) | 0.72 (0.36, 1.08) | |
| H5 operating slope | 0.008 | 0.014 (−0.013, 0.040) | |
| H5 gap, controls × NPE | 0.27 (0.10, 0.44) | 0.30 (0.05, 0.55) | **support**, stronger |
| H5 bought-op minus NPE | −0.50 (−0.80, −0.20) | −0.62 (−1.01, −0.23) | deterrence holds |
| Countersued within 2 years | NPE 4.0%, operating 4.2% | NPE 2.0%, operating 4.3% | now informative |
| PTAB petitions per patent-year, NPE-held | +0.12 (−0.00, 0.24) | +0.26 (0.09, 0.44) | |

**H4 stays mixed.** No ruling moved NPE suit rates as predicted, except *Octane* for suits the
holder itself files, and that result disappears when 2013 is dropped. Renewal of NPE-held
patents now declines after IPR and *TC Heartland*, with clean leads. *Octane*'s renewal
decline fails its lead test once Compaq and the other product companies leave the NPE
group: NPE renewal ran 5–9 pp high in 2010–14 and then fell. All three renewal windows
share the 2015–20 slide, so the data still cannot assign it to one ruling.

**H5 is stronger.** With the true assertion entities in the NPE group, exposure raises their
suit rate by 0.72 pp per log unit while it leaves operating companies flat. The countersuit
check, uninformative before, now runs the predicted way. Operating plaintiffs are countersued
within two years twice as often as NPEs (4.3% against 2.0%), which is what χ needs.
Operating companies' bought patents still behave like their originated ones, so the gap
reflects deterrence rather than portfolio aim.

Limits: only the 62 most influential holders were checked. The rule still labels the
remaining 1,000-odd NPE and 4,000-odd operating holders. The key "coding technologies" still
merges Coding Technologies AB (Dolby) with the assertion LLC of the same name, and both are
labeled NPE.

### Other phases on the new labels

H1, its buyer split, H6 and H7 were rerun on the new labels.
- **H1 still passes.** Renewal pass-through is unchanged (0.78 all, 0.92 with buyer effects
  from all holdings).
- **Non-practicing buyers.** Renewal pass-through to them falls from 0.91 to 0.57 (0.45,
  0.69), now that product companies have left that group.
- **Defensive buyers.** RPX, Rockstar and CPTN are now a buyer kind of their own. Holder
  suits on the 615 patents they bought fall 0.86 pp (se 0.32) from before to after the
  transfer. Every other buyer kind raises them.
- **H6 and H7.** Every coefficient moves by less than its standard error, so both verdicts
  stand.

### PTAB survival corrected for petition selection (rule in README.md, written before running)

The instrument is the project lead's choice, the defendant's leave-one-out petition propensity.
Petitions by Unified Patents, RPX and other third-party filers are credited to the
defendants sued on the patent in the prior 24 months. The sample is core patents first
sued between September 2012 and June 2019 that have a Q index (`ptab_iv.csv`,
`ptab_iv_counts.csv`).

| | Third-party credited | Own petitions only |
| --- | --- | --- |
| Patents (petitioned within 15 months / reached an FWD) | 831 (272 / 73) | same |
| First stage: petition, pp per unit Z | 74 (F = 93) | 73 (F = 90) |
| Balance: q_z per unit Z | +0.59 (se 0.18) | +0.52 (se 0.18) |
| Survived given FWD, naive, pp per SD of Q | −4.9 (−18.4, 8.6) | same |
| Survived given FWD, Heckit, pp per SD of Q | −2.7 (−19.9, 16.3) | −1.9 (−17.5, 16.5) |
| Lee bounds, high- minus low-Q survival, pp | −2.9 to +5.7 | same |

**Verdict: inconclusive.** The instrument is strong, but neither the corrected coefficient nor
the Lee bounds exclude zero. Crediting the third-party channel does not change the verdict.
It adds 1,896 defendant-patent pairs to the 5,213 that defendants petitioned themselves, yet
only 18 of the 272 petitioned patents drew a third-party petition.

Three problems limit the test:
- **Too few FWDs.** The Q index needs every pre-grant indicator, and only 831 of the 5,915
  core patents first sued in the window have one. Those 831 yield 73 final decisions, and 18
  patents survived.
- **Balance fails.** Defendants that petition often are sued on higher-Q patents, so Z may
  not be excluded from survival. Large, frequently sued firms both petition more and face
  better patents, which the survival equation cannot separate from Q.
- **Survival given an FWD also selects on institution and on settlement.** The instrument
  moves only the petition.

A larger test would score Q from the claim indicators alone, which cover most sued
patents. That choice comes after the result, so it would need its own rule written first.

### PTAB follow-up 2: Q from claim text alone (rule in README.md, written before running)

Q_claim reruns the Q index method with only the two claim-text indicators: words in the
first independent claim (−4.2 pp per SD) and the number of independent claims (+0.6). It
correlates 0.98 with the full Q index and passes its pre-stated check. On held-out holders
it predicts the 12th-year fee at +4.1 pp per SD (1.2, 7.0). Because it needs only the grant
text, it scores 1.1 million software-sample patents (`q_claim_*.csv`, `ptab_iv_q_claim_*.csv`).

| | A: core (governs) | B: whole software sample |
| --- | --- | --- |
| Patents first sued 2012–19 (petitioned / FWD / survived) | 1,824 (607 / 189 / 49) | 5,365 (1,619 / 511 / 132) |
| First stage F | 341 | 1,031 |
| Balance: q_z per unit Z | +0.49 (se 0.13), fails | −0.03 (se 0.07), passes |
| Survived given FWD, Heckit, pp per SD of Q | −2.4 (−9.6, 4.9) | +0.4 (−3.8, 4.8) |
| Lee bounds, high- minus low-Q survival, pp | −19.0 to +6.0 | +3.2 to +8.4 |

Crediting third-party petitions moves no number by more than 0.2 pp.

**Verdict: inconclusive in both samples, and A decides.** With 511 decisions, the corrected
slope rules out effects larger than about ±4–5 pp per SD of Q, on a survival base of 26%.
In B, the Lee bounds put high-Q survival 3 to 8 pp above low-Q survival. The rule requires
the corrected slope to agree, and it does not. The bounds also carry no sampling interval,
so they cannot decide the test alone.

The null fits the structural model. Q_claim scores short, few-word claims as worth more,
and short claims are broad, and broad claims are easier to invalidate. Q multiplies
validity by scope (royalty base). An index built to predict renewal loads on scope, so its
link to validity can be zero or negative even while it tracks value. PTAB survival measures
the validity factor alone, and a scope-heavy Q should not predict it. A test of the
validity factor needs a validity-specific predictor, such as the prior-art density the
examiner faced. It should not reuse the renewal-weighted index.

### PTAB follow-up 3: prior-art crowding as a validity predictor (rule in README.md, written before running)

D measures how crowded the art was at examination: the log count of utility patents, in
every field, filed in the patent's CPC main group during the five years before it was
filed (`crowding.py`). Cells of subclass × filing year absorb field size and trend. D
enters the selection-corrected survival model of follow-up 2 beside Q_claim
(`ptab_validity_*.csv`, `crowding_renewal.csv`).

| | Whole sample (governs) | Core |
| --- | --- | --- |
| FWDs (survival rate) | 511 (25.8%) | 189 (25.9%) |
| Survived given FWD, Heckit, pp per SD of D | −0.3 (−4.9, 3.5) | −1.8 (−7.7, 3.1) |
| Lee bounds, high- minus low-D survival, pp | 0.0 to +1.2 | +1.1 to +6.5 |
| Same, pp per SD of Q_claim (with D held fixed) | +0.3 (−4.3, 4.7) | −2.8 (−9.8, 4.9) |
| Petitioned within 15 months, pp per SD of D | +1.6 (0.5, 2.7) | −0.7 (−2.7, 1.3) |

**Verdict: inconclusive. D is not a validity predictor at this resolution.** The corrected
slope is near zero, and the Lee bounds, if anything, put high-D patents' survival slightly
above low-D patents'. That is the wrong side for a validity measure. Crowded art draws
more petitions in the whole sample, so challengers act as if crowding signals
vulnerability. The Board's decisions do not bear them out once petition selection is
corrected.

**The crowded-art conjecture on value.** Within holder, D raises the 4th-year fee by 0.5 pp per SD
(0.2, 0.8). Its effect on the 12th-year fee is +0.4 (−0.2, 1.0), not distinguishable from
zero. R, the count of §102/§103 rejection actions, raises the 4th-year fee by 0.24 pp per SD
(0.03, 0.45) in the 2008–17 subset. Crowding leans toward value, but weakly.

Limits:
- A CPC main group is coarse. Two patents in the same group can face very different
  references.
- A sharper measure would count the references the examiner actually cited, or the text
  overlap with prior filings. Neither is built yet.
- R exists only for prosecutions with office actions in 2008–2017, which few of the sued
  patents have.

### Holder labels, batch 2 (applied 2026-10-27; see the batch-2 rerun at the top)

The next 200 most influential unchecked holders are proposed in
`labels/batch2_proposed.csv`. The project lead reviewed them on the review page, and they are
now applied.
- **Holders the rule codes NPE.** These are the 100 unchecked holders with the most
  NPE-coded patent-years. The proposals overturn the rule for 52 of them. Most are
  spin-offs or acquirers that bought a parent's patents: PayPal, Keysight, Veritas, Avaya,
  Freescale, Snapchat. Five more are lenders. 28 are confirmed NPEs, mostly Intellectual
  Ventures shells, and 8 are name collisions.
- **Heavy plaintiffs the rule codes operating.** These are the 100 unchecked
  operating-coded holders that file the most suits. The proposals overturn the rule for
  55 of them, all assertion entities such as Lodsys, GeoTag, Walker Digital and
  Blackbird. 7 more are collisions and 15 are unsure.

The NPE rule (acquires at least 10 patents from at least 3 sellers and originates under 10%)
has two systematic failures:
- It misreads spin-offs that take a parent's portfolio.
- It never sees assertion entities that hold only a handful of patents.

A suit-based rule would catch the second group: a holder that originated nothing and files
suits on most of what it holds.

**Chain-of-title bug.** About 4,800 patents have a security interest recorded as an
assignment to a collateral agent, such as "Wilmington Trust, as collateral agent", JPMorgan
or Credit Suisse. The pipeline treats those as sales. Lenders then look like NPEs, since
they acquire from many sellers and originate nothing. The fix is to reclassify assignments
whose assignee name says "as … agent" or "as trustee" as pledges. Applied 2026-10-27.

## Summary (first run)

| | Pre-stated verdict | What the data say |
| --- | --- | --- |
| H4 enforcement rulings | **Mixed** (1 of 4 rulings) | Suits on NPE-held patents did not respond to *eBay*, IPR or *TC Heartland* as predicted. *Octane* meets the rule, but the result rests on 2013 being a peak year. Renewal of NPE-held patents fell 12 pp after *Octane* and after *TC Heartland*. |
| H5 counterclaim dyads | **Support** | Exposure to a defendant's patents leaves operating companies' suit rate flat but raises NPEs' suit rate roughly tenfold. The difference has the predicted sign. The countersuit check could not separate infringement countersuits from declaratory actions. |
| H6 financing | **Mixed**, leaning against | Pledged holders sell more across holders but not within a holder. Nothing widens in 2008–09. Constrained sellers' patents go to operating-company purchasers, not NPEs. Without the holder-size control, small entities sell to NPEs about twice as often. |
| H7 portfolio overlap | **Refuted** | Within a lot, overlap predicts neither which patents the buyer keeps nor which it asserts. The estimate for keeping is a tight null. |
| PTAB survival | **Usable only conditionally** | Higher-Q patents are petitioned more, so they lose more often unconditionally. Among patents that reach a final decision, higher Q survives more often (+6.9 pp per SD), and lenient examiners' patents survive less often (−8.3 pp). Patents bought by non-practicing buyers draw petitions at about six times the base rate. |

Read together, the holder terms that carry weight are holder *type* (who can credibly sue
without fear of a countersuit, and who keeps paying fees when the law changes). The
finer terms, financing (φ) and portfolio redundancy (ω), barely show up in what holders
do with their patents.

## H4: enforcement rulings by holder type

`src/h4.py`. Treated patents were held by an NPE one year before each ruling; controls were
held by operating companies. Suits are counted for any plaintiff, per patent-year, four
years either side, with patent effects and CPC subclass × grant year × year cells.
Clustered by the holder at the reference date. Coefficients are in percentage points of
suit probability per patent-year.

| Ruling | NPE patents (holders) | Pre-period suit rate, NPE / operating | NPE × post, any suit | Leads p | Year before dropped † | NPE × post, renewal (pp) |
| --- | --- | --- | --- | --- | --- | --- |
| *eBay* (May 2006) | 1,935 (75) | 0.21 / 0.40 | −0.03 (−0.27, 0.22) | 0.12 | −0.09 (−0.26, 0.09) | +3.8 (−2.4, 9.9) |
| IPR (Sept 2012) | 2,186 (116) | 0.63 / 0.28 | −0.23 (−0.59, 0.13) | **0.03** | −0.32 (−0.75, 0.11) | −0.0 (−6.0, 5.9) |
| *Octane* (Apr 2014) | 2,661 (161) | 1.21 / 0.29 | **−0.55 (−1.02, −0.07)** | 0.43 | −0.24 (−1.04, 0.56) | **−12.1 (−22.2, −1.9)** |
| *TC Heartland* (May 2017) | 11,662 (245) | 0.38 / 0.19 | +0.26 (0.03, 0.49) | 0.25 | +0.26 (−0.03, 0.55) | **−12.1 (−20.0, −4.1)** |

† Added after the first run. The event study's base year is the year before each ruling,
and for *Octane* that year (2013) was the peak of NPE suits.

- **The pre-stated rule says mixed.** Only *Octane* gives a negative NPE × post with an
  interval below zero and flat leads. *TC Heartland* has the wrong sign, and *eBay* and
  IPR are null.
- **The *Octane* result is fragile.** Every lead (2010–2012) sits 0.6–1.0 pp below
  2013, and dropping 2013 leaves −0.24 (−1.04, 0.56). The plan predicted that the drop
  would concentrate in low-Q patents, but the low-Q triple interaction has the wrong sign
  (+1.4, CI 0.5 to 2.4), so the high-Q NPE patents fell instead. The *Alice* control
  (vulnerability × post) is null.
- **Renewal tells a cleaner story.** After *Octane* and *TC Heartland*, NPEs paid fees on
  their patents 12 pp less often than operating companies did, on a base near 90–97%.
  This fits the W model's prediction that a fall in an NPE's enforcement value shows up
  first as lapses. No event study was run for renewal, so a pre-existing NPE decline
  cannot be ruled out.
- **Where NPEs file.** E.D. Texas took 40% of NPE holder suits on core patents in 2016
  and 56% in 2017, then 38%, 29% and 16% in 2018–2020 (`h4_edtx.csv`). The venue shift is
  visible, but suit counts on NPE-held patents did not fall.
- Treated groups are small: 75 to 245 NPE holders, and in the *eBay* window NPE-held
  patents were sued less often than operating-held ones. Phase 1 documented that the
  NPE rule and its label overrides are unchecked, so the plan's hand check of holder labels
  is still owed.

![H4 event studies](output/core/h4_event.png)

## H5: counterclaim exposure, holder × defendant × year

`src/h5.py`. 18.5M dyad-years over 2009–2020 (under the 30M threshold, so nothing was
sampled), with 4,053 holders (278 NPEs) and 4,017 suits. Exposure E is the log of
1 + the defendant's live patents cited in §102/103 rejections of the holder's
applications. The model has holder × year and defendant × year effects and is clustered
by holder. The base suit rate is 0.020 pp per dyad-year for operating holders and 0.060
pp for NPEs.

| | Exposure slope (pp per log unit) |
| --- | --- |
| Operating holders | 0.008 (−0.019, 0.035) |
| NPE holders | 0.556 (0.299, 0.813) |
| **Operating − NPE** (pre-stated test) | **−0.548 (−0.818, −0.279)** |
| … controls also interacted with NPE | −0.270 (−0.444, −0.097) |
| … without defendant × year effects | −0.547 (−0.818, −0.276) |

- **Verdict: support.** The difference is negative with an interval below zero. Exposure
  marks a defendant that works in the holder's art. For an NPE that proximity raises the
  suit rate about tenfold per log unit. For an operating company the same proximity
  leaves the rate flat, which is what a countersuit threat would do if it offset the
  proximity effect.
- **The other side of the dyad behaves as expected.** Offense O, the holder's patents
  cited against the defendant, raises suits for both types (0.09 pp per log unit for
  operating companies).
- **Falsification caveat.** The design assumes proximity raises suits equally for both
  types. If an NPE's bought portfolio pins down a defendant's art more tightly than an
  operating company's broad originated portfolio does, the gap would appear without any
  deterrence. A test of that assumption would compare operating companies' exposure
  slopes on bought versus originated patents.
- **The mechanism check is uninformative.** Defendants sued the plaintiff within two
  years after 4.0% of NPE suits and 4.2% of operating-company suits. Against an NPE,
  such a "countersuit" can only be a declaratory action, and the docket data do not tell
  the two apart.
- **Coverage.** The risk set holds 24% of suits between sample holders and other firms.
  The other suits target firms with fewer than 3 filings in the holder's groups.
- Defendant size is absorbed by the defendant × year effects (its coefficient is not
  identified).

## H6: financing constraints

`src/h6.py`. 2.25M patent-years at risk while the original holder still holds the patent.
The sale rate is 2.6% a year; 577 first transfers went to the holder's own lender and
were not counted as sales.

| Sale per patent-year (pp) | Small entity (pre-stated: + Q, log size, cells) | Small entity, no size control † | Pledged, cells | Pledged, holder effects |
| --- | --- | --- | --- | --- |
| Any sale | −2.47 (−4.38, −0.57) | +0.14 (−0.54, 0.83) | **+1.25 (0.10, 2.41)** | +0.49 (−4.86, 5.84) |
| … × 2008–09 | −0.21 (−1.27, 0.84) | −0.20 (−1.29, 0.88) | −0.80 (−2.49, 0.89) | −1.91 (−4.11, 0.30) |
| To an acquirer | −1.77 (−2.54, −1.01) | −0.15 | +0.40 | +1.56 |
| To an operating-company purchaser | −0.38 | −0.67 (−1.10, −0.23) | +0.71 (0.08, 1.35) | −0.15 |
| To a non-practicing buyer | −0.32 | **+0.96 (0.56, 1.36)** | +0.14 | −0.92 (−1.67, −0.17) |
| Holder's own suit | +0.02 | +0.25 (0.18, 0.32) | +0.04 | −0.03 |

† Added after the first run. Small entities are small holders (mean log size 2.0
against 7.8), so a size control takes up most of what the status measures.

- **Pre-stated verdict: mixed.** One measure (pledged, across holders) sells more. But
  the gap does not widen in 2008–09, and constrained sellers' sales go to operating-company
  purchasers (45%), not NPEs (27% against 36% for other sellers).
- **Pledges are a weak constraint marker.** Holders with an unreleased security interest
  account for 41% of patent-years: credit facilities secured on patents are routine for
  large firms. Within a holder, the onset of a pledge does not move sales.
- **Small entities, read without the size control,** sell to NPEs about twice as often
  as others (+0.96 pp) and sue more themselves (+0.25 pp). They enforce, and they sell to
  enforcers. The plan's φ term predicts the first and not the second.
- **After a sale,** suits rise less when the seller was constrained (−0.13 pp per year
  relative, CI −0.26 to −0.01). The gap is largest when the buyer is non-practicing
  (−0.48). This conditions on sale and is description only.

## H7: portfolio overlap within bulk lots

`src/h7.py`. 87,702 core patents in 3,581 recorded conveyances of at least 20 patents.
Overlap is the log of 1 + the buyer's live patents in the patent's CPC main group the day
before. Lot fixed effects, CPC subclass, grant year and Q, clustered by lot.

| Buyer | Keep (next fee paid, pp per log unit) | Assert within 5 years | Resale within 3 years |
| --- | --- | --- | --- |
| All (keep 82.6%, assert 0.57%) | +0.08 (−0.31, 0.47) | −0.057 (−0.117, 0.003) | −0.07 (−0.24, 0.10) |
| Acquisition | −0.04 (−0.67, 0.60) | +0.02 (−0.02, 0.07) | −0.13 |
| Operating-company purchase | +0.29 (−0.15, 0.73) | −0.05 (−0.12, 0.02) | −0.01 |
| Non-practicing | +0.52 (−0.58, 1.62) | −0.16 (−0.37, 0.06) | −0.03 |

- **Verdict: refuted.** Neither interval excludes zero. The keep estimate is tight: one
  within-lot SD of overlap (0.8 log units) moves the fee rate by at most ±0.4 pp on 82.6%.
- The assert estimate leans toward the predicted sign. One within-lot SD of overlap lowers
  assertion by about 0.05 pp, a tenth of the base, with an upper bound just above zero.
  NPE buyers show the largest point estimate.
- 29% of NPE-bought patents land in groups where the NPE already holds patents, against
  82% for acquisitions, so NPE lots carry little within-lot variation.

## PTAB survival as a validity outcome

`src/ptab.py`, `src/ptab_models.py`. The PTAB API lists 19,404 AIA trials. Of these, 2,727
challenge 1,573 core patents. Its decisions feed holds only about two-thirds of final
written decisions (FWDs) issued before 2021, so trials marked as ending in an FWD without
one in the feed were looked up document by document (141 found; the rest were joined or
denied trials). The order of each FWD on a sample patent was parsed from its text: 96% parse,
and 18 of 18 hand-read orders matched the parser. On core patents, 553 FWDs held all
challenged claims unpatentable, 88 held some and 126 held none.

Per SD of each pre-grant measure (pp), CPC subclass × grant year and original holder type
fixed. Base rates: 0.11% of core patents granted 2002–2017 lost all challenged claims;
0.43% were petitioned.

| Measure | Lost (unconditional) | Petitioned | Survived, given an FWD (description only) |
| --- | --- | --- | --- |
| Q index | **+0.025 (0.009, 0.042)** | +0.105 (0.071, 0.138) | **+6.9 (1.4, 12.5)**, n = 246 |
| Examiner leniency | **+0.040 (0.025, 0.056)** | +0.086 (0.059, 0.114) | **−8.3 (−13.3, −3.3)**, n = 285 |
| First claim, log words (narrower) | −0.034 (−0.046, −0.022) | −0.128 (−0.151, −0.105) | −1.8 (−5.6, 2.0) |
| Independent claims | +0.030 (0.012, 0.048) | +0.088 (0.058, 0.119) | −1.5 (−3.8, 0.8) |
| Narrowing in examination | +0.003 (−0.011, 0.017) | +0.045 (0.014, 0.076) | +0.5 (−3.1, 4.1) |

- **Rule outcome: usable only conditionally.** The rule's first arm fails: higher Q *raises*
  unconditional loss, because higher-Q patents are worth challenging (petitions +0.10 pp
  per SD, on a base of 0.06 pp per patent-year). The second arm passes: among patents that
  reach an FWD, higher Q survives more often. Petition is a collider, so that conditional
  estimate is only description. PTAB survival can serve as a validity outcome once
  selection into petition is modeled. A Heckman-style correction would need an
  instrument for petition that does not touch validity, and the panel does not yet have one.
- **H2's PTAB arm: leniency lowers validity.** Lenient examiners' patents lose more often
  unconditionally (+0.040 pp per SD, about a third of the base) and survive less often
  once decided (−8.3 pp). The second result is conditional and descriptive, but the two
  agree. With Phase 3's renewal result, H2's refutation clause ("leniency moves neither
  renewal nor PTAB survival") now fails on both arms.
- **Holder terms.** Per patent-year in force (2013–2020), NPE-held patents draw +0.12 pp
  more petitions (−0.00, 0.24) on a 0.06 pp base. Patents bought by non-practicing buyers
  draw +0.28 pp (0.16, 0.39), about six times the base rate. Purchases (+0.06) and
  acquisitions (+0.07) draw about twice the base. Once decided, NPE-held and
  operating-held patents lose all challenged claims at similar rates (74% and 72% of
  parsed FWDs).

## What Phase 4 changes in the model

- **Holder type stays in W; financing and redundancy can be folded into controls.** H4
  (renewal) and H5 show NPE and operating holders responding differently to law and to
  countersuit exposure. H6 and H7 find little behavior that φ or ω would explain. φ
  survives only through firm size, which the plan cannot separate from a firm's other
  traits.
- **PTAB is a selected outcome.** It carries validity information only within the set of
  challenged patents. Models that use it need a selection equation, and petitions are a
  value signal in their own right.
- **Owed checks:** a hand check of holder labels (H4's small NPE groups depend on them);
  an event study for NPE renewal around *Octane* and *TC Heartland*; H5's proximity
  assumption (exposure slopes on operating companies' bought versus originated patents).

## Reproduce
```
uv run python src/download.py RAW                # now also office-action citations, docket entries
uv run python src/sample.py RAW WORK             # adds the 1995-2000 early cohort (core_early)
uv run python src/panel.py RAW WORK              # also writes suits_h and lapse
uv run python src/live.py RAW WORK               # every 1990-2014 patent's live window and CPC group
uv run python src/q_index.py WORK output/core    # also writes WORK/q_index.parquet
uv run python src/ptab.py WORK pdfs              # PTAB trials, decisions, FWD texts and parsed orders
uv run python src/h4.py WORK output/core
uv run python src/h5.py RAW WORK output/core
uv run python src/h6.py WORK output/core
uv run python src/h7.py WORK output/core
uv run python src/ptab_models.py WORK output/core
```
