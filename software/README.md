# Software patent value: Phase 1 holder panel and the H1 gate

Phases 1–6 of the plan "Software Patent Value: Causal Model and Study Plan".
Results are in `RESULTS.md` (Phases 1–2), `RESULTS_PHASE3.md`, `RESULTS_PHASE4.md`, `RESULTS_PHASE5.md`, `RESULTS_PHASE6.md` and `RESULTS_CHECKS.md` (claim breadth, fee prices). Phase 4's pipeline is listed at the end of
`RESULTS_PHASE4.md`.

## Sample
US utility patents filed 2001–2014, expedited applications excluded.
- class rule: primary current CPC subclass G06F, G06Q, G06N or H04L
- text rule: Bessen & Hunt (2007) on the description and summary text, title words from
  the patent title (wording from memory; see `src/text_rule.py`)
- core = class AND text (the study sample); union = class OR text (robustness)

## Pipeline (raw data stays outside git)
```
uv run python src/download.py RAW                 # tables from api.uspto.gov (needs USPTO_ODP_API_KEY)
uv run python src/text_rule.py RAWTXT WORK 2002 … 2023   # full-text flags, one grant year at a time
uv run python src/holders.py RAW WORK             # chain of title, spells, holder types
uv run python src/sample.py RAW WORK              # software sample
uv run python src/panel.py RAW WORK               # fee decisions, patent-years, transfers
uv run python src/h1.py WORK output [core|union|class_rule|text_rule]
uv run python src/h1_buyers.py WORK output/core   # H1 split by kind of buyer
# Phase 3 (results in RESULTS_PHASE3.md)
uv run python src/claims.py RAWC WORK grant 2002 … 2023   # claim scope at grant
uv run python src/claims.py RAWC WORK pub 2001 … 2020     # claim scope at publication
uv run python src/apps.py RAW WORK                # application panel, examiner leniency
uv run python src/alice.py RAW WORK output/core   # Alice vulnerability classifier
uv run python src/features.py RAW WORK            # pre-grant indicators per core patent
uv run python src/lapse.py WORK output/core       # first-fee lapses within holder
uv run python src/h2.py WORK output/core          # examiner leniency
uv run python src/h3.py WORK output/core          # Alice difference-in-differences
uv run python src/q_index.py WORK output/core     # Q index and reliability
uv run python src/ptab_iv.py WORK output/core     # PTAB survival corrected for petition selection
uv run python src/q_claim.py WORK output/core     # Q from claim text alone
uv run python src/ptab_iv.py WORK output/core q_claim core   # and q_claim all
uv run python src/crowding.py WORK                # prior-art crowding D and rejection count R
uv run python src/ptab_validity.py WORK output/core all      # and core
# Phase 5 (results in RESULTS_PHASE5.md)
uv run python src/cites.py RAW WORK              # citations, rejection citations, N, novelty
uv run python src/h8.py WORK output/core          # citations vs nearby filing; Study 3 rerun
uv run python src/h9.py WORK output/core          # visible vs later citations and sale
# Phase 6 (results in RESULTS_PHASE6.md)
uv run python src/families.py RAW WORK            # CON/DIV families, examiner pendency, inventors
uv run python src/detect.py WORK sample           # visible/hidden claim rule; labels/detect_sample.csv
uv run python src/h10.py WORK output/core         # citations within vs between continuation families
uv run python src/h11.py WORK output/core         # inventor scores on Q outcomes
uv run python src/h12.py WORK output/core         # detectability and renewal, suits
uv run python src/h13.py WORK output/core         # crowding surprise x examiner pendency
uv run python src/ebay_suits.py WORK output/core  # side check: suit-based NPE rule for eBay
uv run python src/optimum.py WORK output/core     # side check: optimal claim breadth
uv run python src/fees.py WORK output/core        # side check: fee prices, policy vs sorting
# Claim-construction merits (results in RESULTS_MARKMAN.md); needs sample, claims, features
uv run python src/markman_features.py RAW WORK    # lean apps.parquet (leniency) without holders/panel
uv run python src/features.py RAW WORK
uv run python src/markman_price.py RAW WORK PRICE # litigated core cases, tagged CC documents, PACER cost
uv run python src/markman.py WORK EXPORT PRICE output/core   # EXPORT = Markmanator cases.csv, rulings.csv
uv run python src/markman_recap.py avail PRICE 50 # RECAP free share (COURTLISTENER_API_KEY, 150 req/h)
uv run python src/markman_recap.py late PRICE 100 # 2021+ caseload ratio
```
Disk: the long-text files total about 60 GB zipped, so `text_rule.py` downloads, scans
and deletes one year at a time.

## Holder panel
- Holder of record = firm key of the assignee name (`src/common.py`). The holder at grant is
  the name printed on the patent (PatentsView raw assignee); later holders come from the
  Patent Assignment Dataset's transfers and mergers, dated by execution date.
- Name changes keep the holder id. Keys that are another key's initials ('ge' for
  'general electric') are merged when at least 20 patents link them.
- Holder type, dated from holdings before each year: NPE if it acquired at least 10
  patents from at least 3 sellers and originated under 10% of its holdings; public if
  the name marks a university, hospital, foundation or government; else operating.
  `labels/holder_labels.csv` overrides the rule for 336 holders (spin-offs the rule calls
  NPEs, Intellectual Ventures shells it calls operating, the 62 holders that drive H4
  and H5, and 200 more in batch 2). The project lead hand-checked the 28 holders in H4's NPE group
  on 2026-10-26 and all 200 batch-2 holders on 2026-10-27. The other labels were written by
  Claude from public knowledge. A `defensive` type (RPX, Rockstar,
  CPTN) sits out of NPE-versus-operating contrasts.
- Names whose first word is shared by unrelated firms (`common.COLLIDE`: Phoenix, Marathon,
  Rothschild, Realtime, Polaris, IPG and others) are keyed on their first three words.
- An assignment to a lender, a collateral agent or a trustee (`common.LIEN`) is a pledge,
  not a sale, and the assignment back is a release.

## H1 design and the decision rule
Outcomes: payment of each maintenance fee (renewal), and a suit on the patent in which the
holder of record is a plaintiff (suit, per patent-year, 2002–2020). Each is residualized
on primary CPC subclass × grant year × stage (or × calendar year).

A holder's effect is its mean residual on patents it originated and still holds, so it
never uses a sale. Pass-through regresses the outcome after a transfer on the buyer's and
the seller's effects. A buyer coefficient of 1 means the holder decides; 0 means the
patent carries its outcome with it. Bulk transfers (lots of 100+ patents and mergers),
where the buyer did not pick the individual patent, carry the least selection.

Decision rule, written after a debug run on the class-rule sample and before the core run:
- GO (keep holder terms in the model) if, for either outcome, the buyer coefficient is at
  least 0.3 with a 95% interval above zero in the bulk-transfer samples.
- NO-GO (W ≈ Q; fold holder terms into controls) if the buyer coefficient's upper bound
  is below 0.2 for both outcomes and outcomes do not move after a sale beyond the pre-trend.
- Anything else is ambiguous and goes to the project lead with the numbers.

## Phase 4 design and decision rules (H4–H7, PTAB survival)

Written on 2026-10-26, before any Phase 4 model was run. Results go to `RESULTS_PHASE4.md`.

Common rules. Sale, suit and petition are colliders: no test samples on them or uses them
as controls. Every treatment is measured before its outcome window. Holder type (NPE,
operating, public) comes from `holder_types.parquet` in the year named; the kind of buyer
keeps the project lead's three-way split (business acquisition, operating-company patent purchase,
non-practicing). Renewal models carry holder effects wherever the treatment varies within
holder. "Q measures" are the pre-grant indicators of `features.py` and the Q index of
`q_index.py`. Intervals are 95%, clustered by holder unless stated.

### H4: eBay, IPR, Octane and TC Heartland act through holder terms
Rulings: *eBay* (May 15, 2006), first IPR petitions (Sept 16, 2012), *Octane Fitness*
(Apr 29, 2014), *TC Heartland* (May 22, 2017). For each ruling, the treated group is
patents whose holder of record one year before the ruling was an NPE; the control group
is patents held then by operating companies. Fixing type before the ruling keeps sales
the ruling caused out of the treatment (intent to treat). Patents granted later than
that reference date are dropped. The *eBay* test adds an early cohort (class AND text
rule, filed 1995–2000) because few 2001+ filings had issued by 2005.

Outcomes: a suit naming the patent in a calendar year (any plaintiff; binary, so the
2011 joinder rule, which split one campaign into many cases, does not inflate it), a suit
with the holder of record as plaintiff, and payment of each fee due in the window
(holder at the reference date). Window: four calendar years either side; years count as
post from the ruling's year if it fell before July, else from the next year.
Model: outcome on NPE × post with patent effects and CPC subclass × grant year × calendar
year effects. Event-study leads test pre-trends. *Octane* adds NPE × post × low Q
(bottom tercile of the Q index) and an *Alice* vulnerability × post control, since *Alice*
followed seven weeks later. *TC Heartland* also reports the share of NPE suits filed in
E.D. Texas.

Predicted sign of NPE × post: negative for suits and renewal for all four (each ruling
lowers W for NPE holders more than for operating ones; for *Octane* the drop sits in
low-Q patents).

- SUPPORT: at least two rulings give NPE × post on suits with the predicted sign, a 95%
  interval excluding zero, and event-study leads jointly insignificant (p > 0.05).
- REFUTED (plan's wording, "NPE-held and operating-company patents respond alike to every
  ruling"): every ruling's NPE × post interval on suits includes zero, or excludes it only
  with the wrong sign.
- Anything else is mixed and is reported ruling by ruling.

### H5: counterclaim exposure deters operating companies, not NPEs
Unit: holder h × potential defendant d × year t, 2009–2020. Holders: any holder with at
least 5 core patents in force in t. Risk set for h: firms with at least 3 granted
filings, in the five years before t, in a CPC main group where h holds a core patent in
force. Outcome: a complaint filed in t with h as plaintiff and d as defendant, on any
patent (docket party names keyed with `firm_key`).

Exposure E(h,d,t) = log(1 + number of d's live patents cited in §102/§103 rejections,
mailed before t, of the applications behind the patents h holds in t). Offense
O(h,d,t) = the same with the roles reversed (h's patents cited against d's
applications). Controls: O, technology overlap (log of d's filings in h's groups),
log size of d. Effects: h × t and d × t (d × t absorbs the defendant's cash and
attractiveness, which Cohen, Gurun & Kominers 2019 show NPEs target). If the full risk
set exceeds 30 million dyad-years, non-suit dyad-years are sampled at a fixed rate and
weighted by the inverse rate.

Proximity raises the odds of suit for both holder types, so the test is the difference
in slopes: β_E(operating) − β_E(NPE), by holder type in t.
- SUPPORT: the difference is negative with a 95% interval below zero.
- REFUTED (plan's wording, "the slope is the same for both holder types"): the interval
  includes zero.
- Mechanism check, reported whatever the result: how often d sues h within two years
  after h sues d, for operating-company and NPE plaintiffs.

### H6: financing constraints move patents to better-funded enforcers
Unit: patent-year while the original holder still holds the patent (the at-risk set of
a hazard), 2002–2020. Outcomes: sale out of the holder in t (any transfer or merger,
excluding a transfer to the holder's own secured lender), sale by kind of buyer, and a
suit by the holder in t. Constraint measures, both fixed before t:
small entity (entity status at filing, PatEx; never the fee-event status, which is missing
exactly when a fee goes unpaid) and pledged (the holder had an unreleased security
interest recorded on any of its patents at the end of t − 1). Controls: Q measures,
patent age, CPC subclass × grant year × calendar year effects, log holder size. The
pledge model adds holder effects (pledges vary within holder over time). Credit shock:
each measure × 2008–09.

After a sale: suit rate by year around the first sale, split by whether the seller was
constrained, with the seller's status fixed before the sale.
- SUPPORT: constrained holders sell more (interval above zero, holding Q measures) for at
  least one measure, AND either the gap widens in 2008–09 (interaction interval above
  zero) or their sales go disproportionately to non-practicing buyers.
- REFUTED (plan's wording): sale and suit gaps all have intervals including zero,
  including in 2008–09.
- Anything else is mixed.

### H7: portfolio overlap within bulk lots
Unit: core patent in a recorded transfer of at least 20 patents after grant (one
conveyance, one buyer). Overlap = log(1 + the buyer's in-force patents, all fields, in
the patent's primary CPC main group on the day before the transfer). Outcomes under the
buyer: the next maintenance fee paid (keep), a suit with the buyer as plaintiff within
five years (assert), resale within three years. Lot fixed effects remove the buyer's
choice of seller; CPC subclass, grant year and Q measures are controls. Clustered by lot.
Split by kind of buyer.

ω predicts that overlap lowers keep and assert (a patent covering counterparties the
buyer already covers adds little).
- SUPPORT: overlap's coefficient on keep or assert is negative with an interval below
  zero.
- REFUTED (plan's wording): both intervals include zero.
- CONTRARY: a positive coefficient with an interval above zero, read as defensive or
  product fit (the Δ term) outweighing redundancy.

### PTAB survival as a validity outcome
Data: every AIA trial (IPR, CBM, PGR) and Board decision from the PTAB API; the order of
each final written decision (FWD) on a sample patent, parsed from the decision PDF into
all challenged claims unpatentable, some, or none.
Outcomes per core patent: petition per patent-year in force (2013–2025), and
unconditional loss (an FWD holding every challenged claim unpatentable). Survival given
an FWD conditions on a collider (petition and institution select on suits and on the
petitioner's odds), so it is reported only as description.
- USABLE as a validity outcome if the Q index predicts lower unconditional loss
  (interval below zero) holding petition-relevant controls (CPC subclass × grant year,
  holder type), or predicts survival among FWDs with the same sign.
- H2 PTAB arm (plan's refutation: leniency moves neither renewal nor PTAB survival):
  leniency should raise unconditional loss (Feng & Jaravel 2020).
- Holder terms: NPE-held patents should draw more petitions per patent-year.

### H5 follow-up: is the NPE gap a proximity artifact? (rule written 2026-10-26, before running)
The project lead asked to test the caveat in `RESULTS_PHASE4.md`: an NPE's bought portfolio may
pin down a defendant's art more tightly than an operating company's originated one, which
would produce the H5 gap without deterrence. Split exposure E by the citing patent's
origin: E_orig (patents the holder originated) and E_bought (patents it acquired). Fit
`suit ~ E_orig×op + E_bought×op + E×NPE + O + overlap | holder-year + firm-year` on the
same 18.5M dyad-years.
- PROXIMITY ARTIFACT: operating companies' E_bought slope is above zero (interval excludes
  zero) and the interval of (E_bought, operating − E, NPE) includes zero.
- DETERRENCE HOLDS: (E_bought, operating − E, NPE) has an interval below zero.
- Otherwise inconclusive (expected if few operating holders hold bought patents near a
  defendant's art); report how many dyads have E_bought > 0.

### H4 follow-up: renewal event study (rule written 2026-10-26, before running)
NPE × fee-due-year interactions (base: the year before the ruling), same sample and effects
as the H4 renewal model. The −12 pp renewal results for *Octane* and *TC Heartland* stand
if the leads are jointly insignificant (p > 0.05) and the post-ruling coefficients are
negative on average; they are pre-trend artifacts if the leads alone carry the decline.

### PTAB follow-up: correcting survival for petition selection (rule written 2026-10-26, before running)
The project lead chose the defendant's petition propensity as the instrument, with Lee bounds.
Sample: core patents first sued between 2012-09-16 and 2019-06-30 (dockets end in 2020).
A patent's first wave is every case on it filed within 180 days of its first suit, and the
wave's defendants are those cases' defendants (docket names keyed with `firm_key`).
- Petition: an AIA trial on the patent filed within 15 months of the wave's first suit.
  A petition is the defendant's when its petitioner key matches the defendant's key.
- Third-party channel (the project lead's point on Unified Patents): petitions by Unified Patents,
  RPX, Askeladden/The Clearing House, Patent Quality Assurance and the Coalition for
  Affordable Drugs are credited to every defendant sued on that patent in the 24 months
  before the petition. Main spec credits them; a second spec does not.
- Instrument Z: for each defendant, the leave-one-out share of its other sued
  (defendant, patent) pairs, on other patents, that it petitioned (needs at least 3 other
  pairs). Z for a patent is the maximum over its wave's defendants; patents with no scored
  defendant get Z at the sample mean and a missing-Z flag.
- Selection equation: reached an FWD ~ Z + q_z + holder type + suit year (probit).
  Outcome: survived (at least one challenged claim not unpatentable) ~ q_z + controls +
  inverse Mills ratio, among patents with an FWD. 95% intervals from 500 patent bootstraps.
- Lee bounds: high-Q (above the sample median of q_z) against low-Q, survival among FWDs,
  trimming the group whose FWD rate is higher.
- Balance check: Z should not predict q_z (report the slope).

Decision rule:
- WEAK INSTRUMENT if the first stage (petition on Z, with controls) has F < 10: report the
  Lee bounds only.
- USABLE (PTAB survival validates Q) if the corrected q_z coefficient is above zero with an
  interval excluding zero AND both Lee bounds are above zero.
- REFUTED if the corrected coefficient is below zero with an interval excluding zero, or
  the Lee upper bound is below zero.
- Otherwise INCONCLUSIVE. Report whether crediting the third-party channel changes the
  verdict.

### PTAB follow-up 2: Q from claim text alone (rule written 2026-10-26, before running)
The first correction was inconclusive with 73 FWDs, because the Q index needs examiner
leniency and prosecution narrowing, which only 831 of the sued core patents have. The project lead
approved a larger test that scores Q from claim text alone. The choice follows the first
result, so this rule fixes it before anything runs.
- Q_claim: the Q index method (`q_index.py`) with two indicators only, log words in the
  first independent claim and the number of independent claims at grant. Weights come
  from first-fee decisions by the fit half of holders, within holder × grant year × stage
  and subclass × grant year × stage. Every patent with grant claims is scored, and the
  score is standardized over core patents.
- Check before use: on held-out holders, Q_claim should predict 12th-year payment with
  a positive slope whose interval excludes zero. If it fails, stop and report.
- Samples: (A, governs) core patents first sued 2012-09-16 to 2019-06-30; (B) every
  software-sample patent (class rule OR text rule) first sued in the same window.
- Instrument, selection model, Lee bounds, balance check, bootstrap and the third-party
  credit are unchanged from the first correction, and so is the decision rule (WEAK
  INSTRUMENT / USABLE / REFUTED / INCONCLUSIVE). If A and B disagree, both are reported
  and A decides.

### PTAB follow-up 3: a validity predictor from prior-art crowding (rule written 2026-10-26, before running)
PTAB follow-up 2 found that the renewal-weighted Q, which loads on scope, does not predict
survival. The project lead asked for a predictor of the validity factor alone: how crowded the
prior art was when the patent was examined. Every measure is fixed before grant, so none
uses an outcome.
- D (primary): log(1 + utility patents, all fields, filed in the patent's CPC main group in
  the five years before its filing date), from `live.parquet`. Standardized over core
  patents. Cells of CPC subclass × filing year absorb field size and trend, so D compares
  main groups within a subclass and year.
- R (secondary): the number of §102/§103 rejection actions during prosecution. It exists only for
  applications with office actions in the 2008–2017 Office Action Research Dataset.
- Model: the PTAB follow-up 1 selection correction (same instrument, third-party credit,
  Heckit, 500 bootstraps). D enters both equations, with Q_claim beside it as the scope
  control. Lee bounds compare high-D with low-D patents (sample median split).
- Samples: whole software sample first sued 2012-09-16 to 2019-06-30 (governs, because it
  has three times the FWDs and passed the balance check in follow-up 2); core as secondary.

Decision rule:
- VALIDITY PREDICTOR if the corrected D slope on survival is below zero with an interval
  excluding zero AND both Lee bounds (high-D minus low-D survival) are below zero.
- WRONG SIGN if the corrected slope is above zero with an interval excluding zero.
- Otherwise INCONCLUSIVE.
- In every case, also report whether D predicts the 12th-year fee within holder. The project lead's
  conjecture: a crowded art is worth more despite weaker validity, so D should raise
  renewal while it lowers survival.

## Phase 5 design and decision rules (H8–H9, citations)

Written on 2026-10-26, before any Phase 5 data was built or model run. Results go to
`RESULTS_PHASE5.md`. The plan's
claims: H8, citations proxy teaching only once nearby filing N is held fixed (teaching →
citations ← N, with N also raising W through market growth); H9, buyers screen on the
citations they can see (citations → sale).

Common rules. Sale and suit are colliders: no test samples on them or uses them as
controls. Every citation count is fixed before its outcome window opens, except H9's
"later" count, which exists to be compared with the visible one and excludes the parties a
sale or suit could cause to cite (below). Q measure: `q_claim` (claim text, every patent
scored). Holder ids are those of `holders.py`, with the project lead's corrected labels and the
`defensive` type; kinds of buyer keep the project lead's split (business acquisition, operating-company
patent-only purchase, non-practicing, plus defensive). Intervals are 95%, clustered by holder.

Citation measures (PatentsView `g_us_patent_citation`; a citing patent counts once):
- non-self: the citing patent's holder at grant differs from every holder of the cited
  patent up to the citing patent's grant; self citations are counted separately
- examiner / applicant: PatentsView's citation category (cited by examiner, otherwise
  applicant), non-self only
- rejection-grounded: distinct granted applications, of other holders, whose §102/§103
  rejections cite the patent (Office Action Research Dataset, actions mailed 2008–2017)
- each enters as log(1 + count)

### H8: do citations track teaching once nearby filing is held fixed?
Unit: renewal decision (8th- and 12th-year fee) on a core patent, by the holder of record at
the due date. Citations: those from patents granted within 5 years after the cited patent's
grant (fixed 2.5 years before the 8th-year fee is due).
- Sample A (governs): core patents granted 2008–2012, whose 5-year window falls inside the
  office-action years, so the rejection-grounded count is complete.
- Sample B: core patents granted 2002–2013, without the rejection-grounded count.

N, the filing volume near the patent that no single patent drives: granted US patents whose
primary CPC subgroup (full group, e.g. G06F 16/245) matches the patent's, by filing year.
N_post = log(1 + such filings in the five years after the patent's filing year); N_pre =
log(1 + those in the five years before). Both exclude the patent's own holder's filings.
Main spec also excludes filings that cite the patent (their count is the outcome of
teaching, not the backdoor); a second spec keeps them.
Novelty, a teaching measure fixed at filing: log(1 + words in the title and abstract that
appear in no US patent title or abstract filed earlier; Arts, Hou & Gomez 2021 use the same
idea on more text). Words are lower-case, alphabetic, three letters or more.

Models: 100 × paid ~ C + q_claim | holder × grant year × stage + CPC subclass × grant year ×
stage (M0); M1 adds N_post, N_pre and novelty. Each citation measure C is fitted on its own,
then examiner, applicant, self (and rejection-grounded in A) jointly. Shrink S = 1 − β_C(M1) /
β_C(M0), with a 200-draw holder bootstrap interval.

Decision rule (12th-year fee, sample A, C = all non-self citations, main N):
- SUPPORT: S ≥ 0.25 with an interval above zero, and the rejection-grounded coefficient
  shrinks less than the total (S_rej < S_all as point estimates; its interval reported).
- REFUTED (plan's wording, "the citation coefficient does not move when N enters"): S's
  interval includes zero, or S < 0.10.
- Anything else is mixed. The 8th-year fee, sample B and the N spec that keeps citing
  filings are reported; if they disagree with the governing cell, it decides.
- Also reported, whatever the verdict: N_post's own coefficient (positive means market
  growth raises W directly, the backdoor's second arrow).

Study 3 rerun (the plan's step for Phase 5, reported, no verdict): fit on core patents
granted 2002–2007, score those granted 2008–2013 on the 12th-year fee. AUC of a logit on
q_claim, CPC subclass, grant year and the holder's mean renewal in the fit years (baseline),
then adding citations, then adding N and novelty; bootstrap intervals on the AUC gains.

### H9: do buyers screen on the citations they can see?
At-risk set (as H6): core patent-years while the original holder still holds the patent,
from the year after grant until the first change of holder, lapse, 20 years from filing or
2020. Outcome: sale in t (100 = yes), split by kind of buyer; a first transfer to the
holder's own secured lender ends the spell without counting.
- V (visible) = log(1 + non-self citations from patents granted in t − 3 … t − 1)
- L (later) = log(1 + non-self citations from patents granted in t … t + 2), excluding citing
  patents whose holder at grant is any later holder of the patent or a defendant in any suit
  on it (a sale or suit could cause those). Same window length as V.
- examiner-only versions V_ex, L_ex; control Vcum = log(1 + non-self citations granted before
  t − 3), q_claim, novelty.
Model: sold ~ V + L + Vcum + q_claim + novelty | holder × year + CPC subclass × grant year ×
year. Holder × year effects compare patents within one seller's portfolio in one year.

Decision rule (patent-only sales: operating-company purchases and non-practicing buyers pooled):
- SUPPORT: β_V > 0 with an interval above zero, and β_V − β_L > 0 with an interval above
  zero.
- REFUTED (plan's wording, "later citations predict sale as well as visible ones; citations
  proxy unobserved Q"): β_L > 0 with an interval above zero, and the interval of β_V − β_L
  includes zero or lies below it.
- NO SCREEN: both intervals include zero.
- Anything else is mixed.
- Reported with the verdict: the plan's sub-claim that examiner citations predict sales to
  NPEs (β_V_ex on non-practicing sales); business acquisitions as a placebo (a buyer of a
  whole firm does not pick patents, so β_V should be near zero); a robustness spec that
  drops patent-years with a suit on the patent in t … t + 2 (conditions on a later suit, so
  descriptive only).

## Phase 6 design and decision rules (H10–H13)

Written on 2026-10-27, before any Phase 6 data was built or model run. Results go to
`RESULTS_PHASE6.md`. Common
rules from Phase 5 carry over: sale and suit are colliders, so no test samples on them or
uses them as controls; every right-hand-side measure is fixed before its outcome window
opens; holder ids and types are `holders.py`'s with the project lead's labels; intervals are 95%,
clustered by holder unless a rule says otherwise. Renewal = the fee decision table of
`panel.py` (holder of record at the due date).

Families. PatEx continuity (`continuity_parents_25`) links each application to its
parents. A family is a connected set of applications joined by continuation (CON) or
divisional (DIV) links, which share one specification; continuation-in-part (CIP) links add
new matter and do not join families. The root is the family's earliest-filed application.

### H10: does teaching create value only through scope, validity and adoption?
Plan's claim: siblings in a CON/DIV family share one specification, so between-family
variation carries teaching and market, and within-family variation carries claims and
detectability. Teaching measures should predict value between families and add nothing
within them.

Unit: 12th-year fee decisions (8th reported) on core patents in families with at least two
granted core patents at that stage. Teaching measures, as in H8 (citing patents granted
within 5 years of the cited patent's grant, log(1 + count)): all non-self, examiner, and
rejection-grounded (Office Action dataset). Sample A (grants 2008–2012, rejection-grounded
count complete) governs; sample B (grants 2002–2013) without the rejection count.

Model (Mundlak split): 100 × paid ~ β_w (C − C̄_f) + β_b C̄_f + claims + order | holder ×
grant year × stage + CPC subclass × grant year × stage, where C̄_f is the family mean of C
over the sample's members, claims = log words of the first independent claim and number of
independent claims at grant (the inputs to `q_claim`, each with its own family-mean term),
and order = dummies for the member's filing rank in its family (1, 2, 3+), because
examiners cite the earliest publication of a shared specification as prior art. A family
fixed-effects version (family × stage effects plus grant year × stage) checks β_w.

Positive control: if claims predict renewal within families (β_w on claim words with an
interval excluding zero), the design can see patent-level differences inside a family, so a
null β_w for citations is not a power failure. Attenuation check, reported: the share of
each citation measure's variance that lies within families.

Decision rule (12th-year fee, sample A, rejection-grounded citations):
- SUPPORT: β_b > 0 with an interval above zero, β_w's interval includes zero, and
  β_w ≤ ½ β_b as point estimates, with the positive control passing.
- REFUTED (plan's wording, "rejection-grounded citations predict value within families,
  holding claims fixed"): β_w > 0 with an interval above zero.
- Anything else is mixed (including a failed positive control, which makes a null β_w
  uninformative). All non-self and examiner citations are reported beside it.

### H11: do inventors raise Q, not only W?
Plan's claim: Study 2's inventor effect (1 SD ≈ 10 pts of 12th-year renewal within
firm-year) reflects inventor ability acting on teaching, scope and validity, not only on the
holder terms of buyers who later bought the patents.

Inventors: PatentsView disambiguated inventor ids on granted core patents. Originating firm:
holder at grant (spell 0). Score period: filings 2001–2006; test period: filings 2007–2014.
An inventor's score on outcome Y is the empirical-Bayes-shrunk mean of Y's residual (within
originating firm × filing year × CPC subclass) over the inventor's score-period patents. A
test patent's team score is the mean over its inventors who have one; patents with no scored
inventor drop. A leave-coinventor version builds each inventor's score only from
score-period patents that share none of the test patent's other inventors.

Model: Y ~ team score (standardized over test patents) | originating firm × filing year ×
CPC subclass, clustered by originating firm. Outcomes in the test period:
- R_all: the 8th-year fee decision (due by 2026-04), whoever holds the patent then (the
  W-loaded outcome; Study 2's analogue).
- R_orig: the same fee decided by the originating holder, among patents the originating
  holder still held at the due date. Report the share sold before the due date and whether
  the team score predicts that sale (if it does, R_orig is selected and says so).
- Narrowing: log words of the first independent claim at grant minus at publication
  (scope surviving examination; lower = better).
- Claim breadth: log words of the first independent claim at grant (lower = broader).
- Alice vulnerability: `alice_p` on the granted first claim (lower = better), grants
  before 2014-06-19.
Scores are built outcome by outcome (an inventor's R_orig score predicts R_orig, and so on),
plus one cross-check: the R_all score predicting each other outcome.

Decision rule (governing: R_orig, real-time version):
- SUPPORT: R_orig's coefficient > 0 with an interval above zero and at least half R_all's,
  and at least one of narrowing, breadth or Alice has an interval excluding zero in the
  better-quality direction.
- REFUTED (plan's wording, "inventor effects vanish once renewal is restricted to
  originating holders"): R_orig's interval includes zero, or its point estimate is under a
  quarter of R_all's.
- Anything else is mixed. PTAB survival is not tested: Phase 4 found too few final
  decisions to bound it within ±5 pp per SD even at the patent level.

### H12: are detectable claims worth more?
Plan's claim: a claim whose infringement a holder can see from outside the infringer's
product (client behavior, a user interface, messages on the wire) is worth more than one
performed out of sight (server-side processing, internal data structures), within scope
and field.

Labels. Each core patent's first independent claim at grant is classed by a keyword rule
written before any labeling (`src/detect.py`):
- visible: the claim recites a step or element a user or an outside observer meets:
  display, screen, user interface, graphical, icon, window, menu, button, touch, click,
  web page, browser, render, present(ing) to a user, user input or selection, notification,
  message sent to or received from a client or user device;
- hidden: none of those terms, and it recites server, database, back end, data store,
  index, cache, queue, compiler, kernel, virtual machine, memory allocation, thread,
  log file, or processing performed by a server;
- unclear: neither.
Performer (reported, not tested): client (user/client/mobile device or terminal recited
as performing), server, both, or unstated. Claim type (method, system/apparatus, medium)
comes from the preamble and enters as a control.

Validation. Claude labels 300 first claims, sampled at random and stratified by rule class,
reading the claim text alone; agreement with the rule (Cohen's κ) is reported. The 300
labels and the claims go to `labels/detect_sample.csv` for the project lead's hand check. Results
are provisional until he checks them.

Models (core patents, rule labels, visible versus hidden, unclear dropped):
- renewal: 100 × paid ~ visible + log first-claim words + n_indep + claim type | holder ×
  grant year × stage + CPC main group × grant year × stage (12th-year fee governs; 8th
  reported);
- assertion: 100 × any suit with the holder as plaintiff within 10 years of grant (grants
  2002–2010) ~ the same, with holder-at-grant × grant year in place of holder × grant year
  × stage.

Decision rule:
- SUPPORT: visible raises 12th-year renewal with an interval above zero, and its assertion
  coefficient is ≥ 0 as a point estimate.
- REFUTED (plan's wording, "visible-use and hidden-use claims renew and are asserted at the
  same rates"): both intervals include zero.
- AGAINST: visible lowers renewal with an interval below zero.
- Anything else is mixed. If κ < 0.4, the verdict is reported as unreliable whatever it is.

#### H12 rule v2 (2026-10-27, written before the fresh draw)
Outcome of the first rule: against the project lead's 50 blind hand labels it scored κ 0.24 for
visible vs not, so H12 was reported unreliable. The project lead's convention: detailed back-end
algorithms are hidden even when the claim mentions a user or a display; web, network and
hardware systems are visible or unclear. Rule v2 (`label2` in `src/detect.py`, column
`detect2`) counts term families in the first independent claim: hardware, air interface,
web, other network, interface and algorithm/back-end terms. In order: two or more hardware
terms, any air-interface term or any web term → visible; two or more interface terms not
outnumbered by algorithm terms → visible; two or more algorithm terms outnumbering interface
plus network terms → hidden; two or more network terms or one hardware term → unclear; one
interface term → visible; one algorithm term → hidden; else unclear. It was tuned on the
300-claim sample (κ visible 0.54 on the project lead's 50, 0.55 on all 300), so those numbers are
in-sample.

Validation: 20 fresh core claims outside the 300, drawn by v2 class (7 visible, 7 hidden,
6 unclear; `labels/detect_fresh.csv`), labeled by the project lead blind to the rule. Pass: κ ≥ 0.4
for visible vs not. With 20 claims the κ standard error is about 0.2, so this is a feel
check: a pass justifies rerunning the H12 models on `detect2` under the decision rule
above, reported as provisional; a fail leaves H12 unreliable.

Result: rule v2 failed (κ 0.22 on the 20 fresh claims; RESULTS_PHASE6.md).

#### H12 round 3: Claude classifier under the written convention (2026-10-27)
The project lead asked for Claude to classify claims under this convention, then to check against 20
more fresh claims he labels blind. Claude labels the 20 (column `claude`,
`labels/detect_fresh3.csv`, drawn at random from core claims outside the first 320) and the
labels are committed before the project lead sees the claims. Convention, in order:
1. visible: hardware or a physical device (chips, circuits, controllers, storage devices,
   printers, phones, headsets, peripherals): a product can be bought and torn down;
2. visible: air-interface or wire-protocol behavior between devices that a third party can
   capture (cellular, Wi-Fi, Bluetooth, USB, standard network messages to user devices);
3. visible: what a user or customer meets: interfaces, web pages, app behavior;
4. visible: a service the infringer offers to customers or third parties, when the claimed
   steps make up that service (an insurance vendor audit, plan enrollment, call-center
   monitoring, gift cards, coupons, bill payment), even if the claim recites databases;
5. hidden: back-end algorithms and internals that leave no outside trace: data structures,
   databases, query processing, compilers, operating-system and storage internals,
   virtual-machine and cluster management, analytics and scoring, even if the claim
   mentions a user or a display in passing;
6. unclear: infrastructure behavior between the infringer's own nodes (routing, server-to-
   server coordination, key exchange, enterprise IT tools), where detection depends on
   access or discovery.
Pass: κ ≥ 0.4 for visible vs not against the project lead's 20 labels. A pass is a feel check (κ
standard error about 0.2 at n = 20). Classifying the full population needs model API
access, which this environment does not have; that step is a separate decision.

### H13: do continuations filed when the art crowds faster than expected capture value?
A practitioner's rule (2026-10-25): baseline how crowded an art is and how fast it fills, then
file continuations when the art crowds faster than the baseline. A continuation keeps the
parent's priority date, so later filers become infringement targets but not prior art.

Unit: families whose root is a granted core patent filed 2001–2010 (non-provisional,
regular). Art = the root's primary CPC subgroup (full group, e.g. G06F 16/245).
- Filings: granted US patents with that primary subgroup, by filing year, excluding the
  root holder's own filings.
- Baseline forecast, from data dated before the root's filing year t0: a log-linear trend
  fitted to the subgroup's filings in t0 − 5 … t0 − 1, with the slope shrunk toward its CPC
  main group's slope (weight = subgroup filings / (subgroup filings + 50)); forecast summed
  over t0 + 1 … t0 + 5.
- Surprise S = log(1 + actual filings in t0 + 1 … t0 + 5) − log(1 + forecast), standardized.
  Filings citing any family member are excluded (they respond to the family's teaching).
- Window: the root's pendency (filing to issue). A continuation can be filed only while
  some family member is pending, so the root's pendency is the window's floor. Instrument:
  the root examiner's leave-one-out mean pendency within art unit × filing year
  (examiners with at least 10 other applications), standardized (Z).

Outcomes (family level, all members filed after the root):
- Cont: any continuation filed more than two years after t0 (the surprise needs time to
  show in publications).
- Renew (governs): log(1 + the family's later members whose 4th-year fee was paid).
- Sale: any family member sold in an operating-company patent-only purchase or to a
  non-practicing buyer (H1's split), from grant through 2025.
- Assert: any suit naming a family member with its holder as plaintiff, through 2020.

Model (reduced form): Y ~ S + Z + S × Z + log(1 + pre-period filings) + forecast slope |
art unit × filing year + holder at root grant, clustered by art unit. The prediction is
β(S × Z) > 0: an open window raises value more when the art crowds faster than forecast.
Balance check, reported: S regressed on Z (should be ≈ 0). First stage, reported: Z on
root pendency and on Cont.

Decision rule:
- SUPPORT: β(S × Z) on Renew > 0 with an interval above zero, and at least one of Sale and
  Assert has β(S × Z) > 0 as a point estimate.
- REFUTED (plan's wording, "an open window raises later renewal, sale or assertion no more
  after a positive surprise than after none"): β(S × Z)'s interval includes zero or lies
  below it for all three of Renew, Sale and Assert.
- Anything else is mixed. Also reported, no verdict: β(S) alone (the project lead rejected the
  average later-crowding test as unlikely; it is shown for completeness).

### Side check: does a suit-based NPE rule flip the eBay sign back?
After batch-2 relabeling, the eBay NPE group halved and the suit effect turned wrong-sign
(+2, fragile). Rule: a holder is an NPE at the reference date (May 2005) if it was a
plaintiff in at least 3 patent suits filed 2000–2005 and at least half of the distinct
patents it asserted in them it did not originate (its holder at grant was someone else).
Otherwise the holder keeps its Phase 4 type. H4's eBay model is rerun with this rule; no
verdict changes on its own, it only says whether the sign flip comes from the relabeling.

### Side check: is there an optimal claim breadth? (rule written 2026-10-31, before running)
The project lead asked whether broader is always better for renewal, or whether the curve turns
over. The model says value ≈ P(valid) × scope. P(valid) falls as claims get broader, so
value should peak short of the broadest claims, at least where breadth escaped
examination (H2: a lenient examiner's marginal grants are broader and renew less).
Phase 3 entered claim length only linearly in log words.

`src/optimum.py`. Unit: fee decisions by the holder of record at the due date, at the
4th-, 8th- and 12th-year fee (`decisions.parquet`, due by April 2026). Outcome: paid, in
pp. Fixed effects as `lapse.py`: holder × grant year, CPC subclass × grant year, entity
status at filing; errors clustered by holder. Breadth: log words of the first independent
claim at grant, cut into deciles over core patents (decile 1 = shortest = broadest);
decile 10 is the reference.

- Spec A: breadth deciles alone.
- Spec B (governs): A plus examiner leniency, narrowing in examination and independent
  claim count (z-scores).
- Spec C: B plus examiner fixed effects, so claims are compared only with others the same
  examiner allowed.
- Quadratic: the same three specs with z and z² of log first-claim words in place of the
  deciles; vertex = −b₁ / 2b₂ with a delta-method interval.
- Interaction (no verdict): z(log words) × z(leniency) on the 12th-year fee in spec B. A
  positive sign means breadth helps less when a lenient examiner allowed it.

Governing cell: 12th-year fee, spec B. Verdict:
- **INTERIOR OPTIMUM** if b₂ < 0 with its interval excluding zero, the vertex lies between
  the 10th and 90th percentile of log words, and decile 1 pays less than the best decile
  by an amount whose interval excludes zero.
- **BROADER IS BETTER** if no decile pays more than decile 1 with an interval excluding
  zero, and the decile coefficients fall with length (Spearman ρ between decile number and
  coefficient ≤ −0.8).
- **UNCLEAR** otherwise.
If an interior optimum appears in spec A but not in B or C, read leniency or the examiner
as carrying the turn: the broadest claims are bad because of who allowed them.

### Side check: does renewal respond to fee prices, and whose? (rule written 2026-10-31, before running)
H1 found that holders differ in renewal by 15.7 pp (SD) and that a transferred patent
takes on its buyer's habit. Two readings fit: holders follow *policies* (renew nearly
everything, or prune hard), or high-renewal holders *hold better patents*. A plain
comparison of fee responses cannot separate them, since both readings predict that
high-renewal holders respond less on average: under sorting they own few marginal
patents. The two readings part ways among a holder's **low-Q** patents. A policy holder
keeps those through a price rise; a sorting holder drops them like anyone else.

Fee history used (large entity; small entity 50%, micro entity 25% from 2013). Sources:
USPTO table of 15% surcharge changes (2011), USPTO table of AIA §10 fee changes (2012
PPAC version), USPTO summary of the FY2020 fee rule, USPTO summary of 2025 fee changes.

| Effective | 3.5-year | 7.5-year | 11.5-year |
|---|---|---|---|
| before 2011-09-26 | 980 | 2,480 | 4,110 |
| 2011-09-26 (AIA 15% surcharge) | 1,130 | 2,850 | 4,730 |
| 2013-03-19 (AIA §10 fee setting) | 1,600 | 3,600 | 7,400 |
| 2020-10-02 | 2,000 | 3,760 | 7,700 |
| 2025-01-19 | 2,150 | 4,040 | 8,280 |

The 2018 fee rule left maintenance fees unchanged. A fee can be paid from 6 months before
the due date to 6 months after (with surcharge), so a decision is *pre* if its due date
falls more than 6 months before an effective date, *post* if it falls 6 months or more
after, and is dropped in between (its owner could choose which price to pay).

`src/fees.py`. Unit: fee decisions (`decisions.parquet`) due within 24 months of each
effective date, gap excluded. Treatment: post × Δln(fee) for that stage and event (e.g.
2013 at the 3.5-year stage: ln(1600/1130) = 0.35). Fixed effects: holder × stage × event,
event × post (absorbs shocks common to all stages at a change), CPC subclass × grant year;
event × stage linear trend in due month. With event × post absorbed, identification comes
from stages whose fees rose by different amounts at the same change (2013: +35, +23, +45
log points; 2020: +22, +4, +4). Errors clustered by holder. Coefficient = pp of fee paid
per log point of price.

- H (holder habit): the holder's renewal rate on decisions due more than 24 months before
  the event, at least 20 decisions; high H = top tercile among holders in the event
  sample.
- Q: the Phase 3 index weights (`output/core/q_weights.csv`, first-fee renewal per SD:
  claim length −4.91, independent claims +0.80, narrowing −0.58, leniency −0.88) applied to
  z-scored features; low Q = below the median within event × stage.

Governing estimate: among low-Q decisions, the price response of high-H holders (β_high)
against other holders (β_rest), in one model with T and T × highH.
- **INCONCLUSIVE** if β_rest is not negative with its interval excluding zero (no price
  response to compare against).
- **POLICY** if β_high − β_rest > 0 with its interval excluding zero and β_high is less
  than half of β_rest in absolute value: high-renewal holders keep marginal patents
  when the price rises.
- **SORTING** if the interval of β_high − β_rest includes zero and β_high is at least half
  of β_rest: high-renewal holders drop low-Q patents like anyone else, so their high
  renewal reflects better patents.
- **UNCLEAR** otherwise.
Reported without verdict: the same model on high-Q decisions, on all decisions, and on
large-entity filers only (small and micro entities faced the same percentage changes
except micro entities in 2013, who got a new 75% discount; micro status is not observed
at filing, so the large-entity check removes them).

## Claim-construction merits: do pre-grant claim measures predict Markman rulings? (rules written 2026-10-31, before any outcome was joined to a measure)

Data: Markmanator's export of claim-construction rulings (`cases.csv`, `rulings.csv`,
195 cases in E.D. Tex., W.D. Tex., D. Del. and N.D. Cal.; a model read each joint
statement and order, and three coverage judges relabeled the side adopted on 342
held-out rulings). Only the export's aggregate win shares had been seen when these
rules were written; no ruling had been joined to any claim measure.

Sample. A ruling enters if its `patent_no` is a core software patent (`sample.parquet`,
`core`), its case has a construction order on RECAP, and the term was disputed. Expected
size: about 195 core patents named in the export, 118 with an order, 53 cases, 17
judges, 4 courts, about 260 disputed rulings that went to one side and 19 indefiniteness
rulings.

Side. `side_adopted` (the coverage judges' label where they ran, the order extractor's
elsewhere). The outcome is the *patentee's* side, not the plaintiff's: in a declaratory
judgment action the accused infringer sues, so plaintiff and patentee part. Each case is
read from its caption and hand-flagged as DJ or not before outcomes are joined.

Measures (all fixed by grant, so none can respond to the suit; z-scored over the whole
core sample so the units match Phases 3–6):
- `log_first_words`: log words of the first independent claim at grant (higher =
  narrower).
- `narrowing`: log words of that claim at grant minus at publication (higher = more
  limitations added in examination).
- `n_indep`: independent claims at grant.
- `leniency`: the examiner's leave-one-out grant rate within art unit × filing year,
  minus the art unit-year's rate (as `apps.py`).
- `q`: the Phase 3 Q index, the fixed weights of `output/core/q_weights.csv` applied to
  the four z-scores, re-standardized over core (higher = more renewal).

Each measure is a patent trait, so a ruling inherits the measures of the patent its term
comes from. A term whose `patent_no` is blank (the export could not resolve "the '632
patent") enters only if its case asserts a single core patent.

### M1: which side does the court adopt on a disputed term?
Unit: disputed term with `side_adopted` in {plaintiff, defendant}. Outcome: 100 × (court
adopted the patentee's proposal). Terms where the court took both or neither side are
dropped (no winner); a check codes "neither" as a patentee loss.

Model: linear probability, outcome on one measure at a time, judge fixed effects
(judges nest in courts, so these absorb court), errors clustered by case. Checks without
verdict: court instead of judge effects; errors clustered by patent; all four
indicators in one model; coverage-judge labels only.

Predicted signs. Narrowing: negative (amendments create prosecution history that
defendants cite for disclaimer). Leniency: negative (lenient examiners pass vaguer
language). Q: positive. First-claim length and independent claims: no prediction.

### M2: does the court hold a term indefinite or means-plus-function?
Unit: disputed term the court decided (ruling not `agreed` or `not_reached`). Outcome
M2a: 100 × (ruling = indefinite). Outcome M2b: 100 × (ruling in {indefinite,
means_plus_function}). The conditional version, which governs because it holds the
challenge fixed, keeps only terms whose defendant proposal itself argues indefiniteness
or § 112(f) (regex on the proposal text: indefinite, 112, means plus function), since
`dispute_type` is partly coded from the ruling. Same model as M1. With 19 indefinite
rulings, M2 reports estimates and intervals only.

Predicted signs: first-claim length negative (broad, short claims lean on functional
words), leniency positive, Q negative.

### Verdicts
For each measure in M1, and in M2b conditional:
- **SUPPORT** if the 95% interval excludes zero with the predicted sign and survives Holm
  correction across the five measures; for measures without a predicted sign, **EFFECT**
  if it excludes zero after Holm.
- **NO EFFECT OF PRACTICAL SIZE** if the whole interval lies within ±5 pp per SD (M1) or
  ±3 pp per SD (M2).
- **UNDERPOWERED** otherwise, which is the expected verdict at this sample size. The
  write-up reports the minimum detectable effect (2.8 × SE, 80% power at 5%).

The sample cannot test the question that motivates the study, whether the broadest claims
fail on validity more often than their renewal gain implies. That test needs validity
losses per patent across the breadth distribution; here 19 indefiniteness rulings spread
over about 118 patents, from cases selected because an order happened to be free on
RECAP (about 1% of the roughly 12.5k litigated core patents). The write-up states the
MDE and does not read a null as evidence.

Selection, reported without verdict: the four measures' means for the pilot patents
against all core patents and against litigated core patents (PTLITIG through 2020).

### Pricing the full run
For the litigated core patents (PTLITIG 2020: patents.csv joined to cases.csv), count
district cases, and from PTLITIG's docket entries (documents.csv) the cases with a
claim-construction order or a joint statement by Markmanator's finder regexes. Cost of
each PACER document: $0.10 a page, capped at $3.00 (30 pages); a docket report is billed
the same way. Price = docket sheets for every case + statements and orders not already
free on RECAP (checked on a sample against CourtListener). Report a low and a high
estimate, and spend nothing before the project lead approves.
