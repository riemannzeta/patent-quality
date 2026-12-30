# Phase 6: families, inventors, detectability and continuation timing (H10–H13)

Core software sample (class AND text rule, filed 2001–2014, expedited applications excluded;
384,457 patents, the same count as the Phase 5 build). Design and decision rules were written
into `README.md` ("Phase 6") and pushed before any Phase 6 data was built or model run.
Intervals are 95%. Clustering is stated per test.

## Verdicts

| Hypothesis | Verdict | Governing number |
|---|---|---|
| H10: citations track the shared teaching of a continuation family, not the member | **MIXED** (positive control failed) | rejection-grounded citations, 12th-year fee: between families +7.15 pp per log unit (3.99 to 10.30), within +1.09 (−1.50 to 3.68); claim words within family −3.64 (−7.38 to 0.10) missed the control |
| H11: inventors carry Q into later patents | **SUPPORT** | leave-coinventor renewal score on later patents the inventor's firm still owned at the 8th-year fee (R_orig): +2.09 pp per SD (1.36 to 2.82), above R_all's +1.73; scope habits persist too |
| H12: hidden infringement lowers value | **MIXED, provisional** (Claude labels under the project lead's convention, κ 0.51 vs 90 hand labels) | visible vs hidden: 12th-year fee +0.79 pp (−0.27 to 1.86); 8th-year +0.98 (0.39 to 1.57); holder suits within 10 years +0.24 pp (0.09 to 0.39) on a 1.2% base. The first keyword rule failed validation (κ 0.24) |
| H13: continuations filed when the art crowds faster than forecast capture value | **REFUTED by the rule; the test lacks power on the mechanism** | crowding surprise × examiner pendency: later-member renewals −0.003 (−0.005 to −0.001), sale −0.04 pp (−0.20 to 0.12), assertion +0.01 pp (−0.03 to 0.06) |
| Side check: suit-based NPE rule for eBay | **done**; the wrong sign is not a relabeling artifact | holder suits after eBay +2.05 pp (0.24 to 3.85) under the suit rule vs +2.55 (0.42 to 4.68) under Phase 4 labels |

Two findings carry the phase. Inventors carry a renewal trait and separate scope habits from
earlier patents into later ones, and the renewal trait survives a rule that rules out
buyer selection. Owners already file continuations when their art crowds faster than its
own past predicts (+4.4 pp per SD on a 22.5% base), and the families that do so sell more
often; examiner speed does not move continuation filing, so the design cannot say whether
the timing itself captures value.

## H10: citations within and between continuation families

Families come from PatEx continuity data: CON and DIV links join applications that share one
specification; CIP links are excluded because they add matter. Union-find over 4.37M
applications gives 1.66M families. Of core patents, 47% sit in a family with another member.

Unit: 8th- and 12th-year fee decisions by the holder of record at the due date, on core
patents in multi-member families. Sample A (grants 2008–2012) governs because rejection-
grounded citations need office-action data; sample B (grants 2002–2013) uses all other
measures. Mundlak decomposition: each citation measure and claim control splits into a family
mean (between, β_b) and the member's deviation from it (within, β_w), with holder × grant
year × stage and CPC subgroup × grant year × stage effects, clustered by holder. A family
fixed-effects version checks the within estimate.

Governing cell (A, 12th-year fee, 20,179 decisions in 8,579 families, 63.9% paid):

| Measure | Between | Within (Mundlak) | Within (family FE) |
|---|---|---|---|
| rejection-grounded citations | +7.15 (3.99 to 10.30) | +1.09 (−1.50 to 3.68) | +0.28 (−2.89 to 3.45) |
| all non-self citations | | +2.51 (1.27 to 3.75) | +1.44 (0.20 to 2.68) |
| examiner citations | | +3.49 (2.01 to 4.98) | +2.41 (0.53 to 4.30) |
| log claim words (positive control) | | −3.64 (−7.38 to 0.10) | −2.35 (−6.47 to 1.77) |

The rejection-grounded pattern matches H10's support pattern (between positive, within
indistinguishable from zero and below half of between), but the pre-stated positive
control (claim words predict renewal within families, CI excluding 0) missed narrowly, so the
rule returns MIXED. Independent-claim count, not the pre-stated control, does predict within
families (+0.60, 0.20 to 1.00, Mundlak), which shows the within design can detect a member-
level difference.

The broader citation measures cut the other way. All non-self and examiner citations predict
renewal within families, in sample B as well (+3.09 and +5.03 within). Within-family
variation is not small: 36–38% of the variance in these measures, 50% for rejection-grounded
citations, lies within families. The 8th-year fee shows within estimates near zero for every
measure.

Reading: forward citations to one sibling carry information specific to that member, its
claims and the products that read on them, rather than only the teaching the siblings share.
Rejection-grounded citations alone behave like shared teaching, and that cell is underpowered.

## H11: inventors and Q

Inventors come from PatentsView disambiguated inventor IDs. Score period: filings 2001–2006.
Test period: filings 2007–2014. For each outcome, an inventor's score is the empirical-Bayes-
shrunk mean of residualized outcomes (residuals from firm × filing year × subclass effects)
over their score-period patents; a test patent's score is the mean over its inventors. The
leave-coinventor version (governing) drops score-period patents shared with any coinventor on
the test patent, so a team does not predict itself. Test models: `Y ~ score_z | firm × filing
year × subclass`, clustered by firm; coefficients are per SD of the score.

| Score → outcome | Leave-coinventor | All score patents |
|---|---|---|
| R_all → R_all (8th-year fee, any holder) | +1.73 pp (1.20 to 2.26) | +2.49 (1.81 to 3.17) |
| R_orig → R_orig (8th-year fee, original firm still holds) | **+2.09 pp (1.36 to 2.82)** | +2.86 (2.06 to 3.66) |
| R_all → sold before the 8th-year fee | +0.02 pp (−0.27 to 0.32) | +0.18 (−0.35 to 0.71) |
| narrowing → narrowing in prosecution | +0.030 (0.020 to 0.040) | +0.042 |
| breadth → claim breadth | +0.032 (0.028 to 0.036) | +0.046 |
| Alice → Alice vulnerability | +1.38 pp (1.06 to 1.69) | +2.31 |
| R_all → narrowing / breadth / Alice | 0.002 n.s. / 0.000 n.s. / −0.13 (−0.25 to −0.01) | |

The rule's support condition holds: R_orig is positive, its CI excludes zero, and it exceeds
half of R_all; narrowing, breadth and Alice each persist with CIs excluding zero. The R_all
score does not predict sale before the fee comes due, so R_orig is not a product of buyers
selecting on the inventor. With score SDs near 2.25–2.5 pp, the forecast slope is roughly
0.8–1.0: an inventor's past renewal edge carries over almost one for one.

The renewal score barely predicts scope outcomes, and the scope scores do not depend on
renewal. Renewal ability and scope habits look like separate traits.

## H12: detectability

A keyword rule (`src/detect.py`) reads each patent's first independent claim and labels it
visible (the infringing act shows in a product's interface, output or protocol), hidden (it
runs inside a server, back end or internal process) or unclear. Population: unclear 51.7%,
visible 25.5%, hidden 22.8%. Against 300 Claude-labeled claims (100 per rule class,
`labels/detect_sample.csv`), agreement is 58%, κ 0.37 over three classes and κ 0.61 for
visible vs not.

The project lead then hand-labeled 50 of the 300 claims, blind to the rule and to Claude's labels.
His convention differs from the rule's: detailed back-end algorithms are hidden even when
the claim mentions a user or a display, while web, network and hardware systems (chips,
controllers, switches, routers, devices on a wire or air interface) are visible or unclear.
Claude relabeled the other 250 claims under that convention (column `claude_mc`; source in
`label_source`).

| Reference labels | n | Agreement | κ, 3 classes | κ, visible vs not |
|---|---|---|---|---|
| Hand labels | 50 | 50% | 0.23 | **0.24** |
| Claude, first pass | 300 | 58% | 0.37 | 0.61 |
| Claude under the hand-labeling convention | 250 | 48% | 0.22 | 0.37 |
| Final set (hand 50 + Claude 250) | 300 | 48% | 0.23 | 0.35 |

Against the project lead's labels the rule falls below the pre-stated 0.4 floor, so by the rule
written before the run, the H12 verdict is **unreliable**. The rule's construct (does the
claim mention an interface?) is not the construct the project lead reads as detectable (could an
outsider observe the infringing act, which a teardown or a packet capture can do for
hardware and network claims). Claude's first-pass labels shared the rule's construct, which
is why they agreed with it.

Renewal: holder × grant year × stage and CPC group × grant year × stage effects. Suits: the
holder sues as plaintiff within 10 years of grant, grants 2002–2010.

| Contrast | 8th-year fee | 12th-year fee | Holder suit within 10 yrs |
|---|---|---|---|
| visible vs hidden | −0.46 (−1.11 to 0.19) | −0.53 (−1.53 to 0.46), n 65,985 | +0.32 pp (0.13 to 0.52) on 1.34%, n 36,237 |
| visible vs rest | −0.18 (−0.72 to 0.37) | −0.50 (−1.43 to 0.43) | +0.23 pp (0.06 to 0.40) on 1.17% |

Visible claims draw about a quarter more holder suits, which fits the plan's claim that
detection costs bind enforcement. Owners do not renew visible claims more, so the
enforcement gain does not show up in the renewal decision. Because the rule does not
measure what the project lead means by detectable, these estimates describe interface-mentioning
claims, not detectable infringement. A fair test needs a rule rebuilt on the project lead's
convention (hardware, network and protocol terms as visible; algorithm-only claims as
hidden), written down first and validated on fresh hand labels rather than on these 300.

That rebuild was tried the same day. Rule v2 (`detect2`; README "H12 rule v2") scored κ 0.54
for visible against the project lead's 50 labels, in-sample. On 20 fresh claims labeled blind
(`labels/detect_fresh.csv`) it agreed on 9 of 20, with κ 0.22 for visible vs not (bootstrap
interval −0.17 to 0.60), below the 0.4 pass mark. H12 stays unreliable. Most misses were
business-service claims (insurance audits, health-plan enrollment, call-center monitoring)
that the project lead read as visible and the rule, keyed to algorithm and database terms, called
hidden. His reading seems to turn on whether the claimed act is something the infringer
offers to customers, which term counts do not capture.

Round 3 replaced the rule with Claude reading each claim under a six-point written
convention (README "H12 round 3"). On 20 fresh claims drawn at random, Claude's labels were
committed before the project lead labeled them blind. Agreement: 13 of 20; κ 0.42 over three classes
and **κ 0.50 for visible vs not** (bootstrap interval 0.08 to 0.80), above the 0.4 pass mark.
The misses lean one way on network claims: the project lead read a client-to-gateway secure channel, a
packet monitor and an RPR-to-MPLS interconnect as visible where Claude said unclear. He read
a multi-carrier receiver's reliability estimate and a refrigerator tag system as hidden,
since the claimed steps run inside the device.

To label the population, Haiku ran headless through the Claude CLI on the subscription
(`src/classify_llm.py`, batches of 25 claims under the same convention). It matched
The project lead's 90 hand labels at κ 0.51 for visible vs not (0.41 on round 3 alone) and Claude's
round-3 labels on 18 of 20 visible calls. All 384,457 core claims were classified
(`labels/claims_llm.csv`; visible 56%, hidden 35%, unclear 9%). An interim run on the first
58,411 claims (random order) gave the same signs with intervals about 2.6 times wider.

Full run (`output/core/h12_llm/`):

| Contrast | 8th-year fee | 12th-year fee | Holder suit within 10 yrs |
|---|---|---|---|
| visible vs hidden | **+0.98 (0.39 to 1.57)**, n 259,580 | +0.79 (−0.27 to 1.86), n 138,114 | **+0.24 pp (0.09 to 0.39)** on 1.20%, n 80,085 |
| visible vs rest | +0.80 (0.22 to 1.38) | +0.42 (−0.53 to 1.38) | +0.23 pp (0.08 to 0.38) on 1.17% |

Verdict under the pre-stated rule: **MIXED, provisional**. The governing 12th-year estimate
is positive but its interval includes zero, so the SUPPORT condition fails; the assertion
estimate is positive, so neither REFUTED nor AGAINST applies. Every point estimate now leans
toward H12: visible claims draw about a fifth more holder suits and renew about 1 pp more at
the 8th year. A 12th-year effect the size of the 8th-year one would need roughly twice the
present 12th-year sample to clear zero. Labels agree with the project lead at κ 0.51, so
misclassification likely biases these estimates toward zero.

## H13: continuation timing

Unit: families rooted in a granted core patent filed 2001–2010 that is not itself a CON/DIV
child (157,985 families with an examiner and art unit). Art = the root's primary CPC
subgroup.

- Forecast: a log-linear trend in the subgroup's filings by other holders over t0−5..t0−1,
  its slope shrunk toward the CPC main group's slope with weight n/(n+50), summed over
  t0+1..t0+5. Forecast and actual correlate 0.87 in logs.
- Surprise S = log(1+actual) − log(1+forecast), with the actual count excluding the root
  holder's filings and filings that cite a family member. Mean −0.24, SD 0.80; standardized.
- Window Z = the root examiner's leave-one-out mean pendency within art unit × filing year,
  standardized. Its first stage is strong: +0.63 years of root pendency per SD.
- `Y ~ S + Z + S×Z + log(1+pre filings) + slope | art unit × filing year + holder`,
  clustered by art unit.

| Outcome (base) | S | Z | S × Z |
|---|---|---|---|
| continuation filed > 2 yrs after root (22.5%) | +4.38 pp (3.95 to 4.81) | −0.24 (−0.49 to 0.01) | +0.01 (−0.19 to 0.22) |
| later-member renewals, log count (0.145) | +0.024 (0.022 to 0.027) | −0.018 | **−0.003 (−0.005 to −0.001)** |
| sale of any member (18.3%) | +0.45 pp (0.22 to 0.67) | −0.30 | −0.04 (−0.20 to 0.12) |
| holder asserts any member (0.82%) | +0.02 (−0.04 to 0.08) | −0.08 | +0.01 (−0.03 to 0.06) |

By the pre-stated rule H13 is refuted: no S×Z interaction is positive with a CI above zero.
The design, though, assumed that a slow examiner keeps the window open longer and so lets
an owner file more continuations when the art crowds. Slow examiners do lengthen pendency,
but they slightly lower continuation filing and the number of later members (−0.041 per SD).
With no first stage on the act being timed, the interaction cannot test whether timing
captures value. Balance is close but not exact: S on Z gives +0.008 SD (0.002 to 0.014).

S alone is the descriptive result. Families whose art crowds faster than its own past
predicts file more late continuations, renew more later members and sell more often.
Owners already behave as the continuation rule recommends; whether doing so pays, as opposed to
reflecting a hotter market for the whole family, this design cannot separate.

## Side check: does a suit-based NPE rule change the eBay result?

Done; it was cheap. Rule (in `README.md` before the run): a holder is an NPE at the eBay
reference date (2005-05-15) if it was plaintiff in at least 3 suits filed from 2000 on and
did not originate at least half of the patents it asserted; otherwise it keeps its Phase 4
type.

The rule as first written counted any plaintiff and misfired: 116 holders qualified,
including Microsoft, HP, Sun and Hitachi, because in declaratory-judgment suits the plaintiff
is the accused infringer. The amended rule (documented in `src/ebay_suits.py`) counts only
suits where the plaintiff is the holder of record of a sample patent, and "did not originate"
means the holder's spell began with a purchase. It adds three holders: Broadcom (136
patents, an operating-company misfire), Digeo and Orion. NPE patents rise from 211 to 353.

| eBay, NPE × post | Phase 4 labels (this build) | Suit rule |
|---|---|---|
| holder suits | +2.55 pp (0.42 to 4.68) | +2.05 (0.24 to 3.85) |
| holder suits, year before dropped | +1.69 (0.41 to 2.97) | +1.97 (0.79 to 3.15) |
| any suit | +1.06 (−2.33 to 4.45) | +0.89 (−1.52 to 3.30) |
| renewal | +3.69 (0.16 to 7.23) | +3.52 (0.26 to 6.78) |

The wrong-sign holder-suit estimate survives a rule built from suit behavior, so relabeling
does not explain it. The NPE group stays tiny (43–46 holders at the reference date), and the
eBay test should be read as underpowered rather than as evidence that eBay raised NPE suits.
This build's Phase 4-label numbers match PR #9 for holder suits (+2.56 there); the any-suit
estimate (+1.06 vs +1.98) and the NPE patent count differ from the earlier build and were
not traced.

## What would overturn these readings

- H10: a larger rejection-grounded sample (grants after 2012, once their 12th-year fees fall
  due) that shows within-family rejection citations predicting renewal would make H10
  refuted; a passing positive control with the same estimates would make it support.
- H11: if inventor scores built strictly in real time (outcomes realized before each test
  filing) lose most of their slope, the persistence is partly look-ahead. The Alice
  persistence may reflect topic choice within a firm-subclass rather than drafting skill.
- H12: a rebuilt rule that reaches κ ≥ 0.4 against fresh hand labels and still shows no
  renewal gain would refute H12; a suit gain that vanishes with claim-type controls
  (method vs system) would point to claim form rather than detection.
- H13: an instrument that moves continuation filing itself (for example, a change in
  continuation fees or rules by art unit) and an S×Z effect near zero would refute the rule
  properly; a positive one would support it.

## Data notes

- Rebuild check: decisions 2,712,536; transfers 359,498; holder-suits 54,581; `q_claim`
  12th-year validity +4.50 (2.20 to 6.80), as before. Earlier phases' output files were left
  as committed.
- Disk ran down to 4.9 GB; the abstract and litigation-document zips and the raw
  transaction table were deleted after use.
- Examiner pendency uses examiners with at least 11 applications in an art unit × filing
  year; SD of the leave-one-out deviation 0.53 years overall, 0.69 in the H13 sample.

## Pipeline

```
uv run python src/families.py RAW WORK            # CON/DIV families, examiner pendency, inventors
uv run python src/detect.py WORK sample           # visible/hidden claim rule; labels/detect_sample.csv
uv run python src/h10.py WORK output/core
uv run python src/h11.py WORK output/core
uv run python src/h12.py WORK output/core
uv run python src/h13.py WORK output/core
uv run python src/ebay_suits.py WORK output/core
```
Outputs: `output/core/h10*.csv`, `h11*.csv`, `h12*.csv`, `h13*.csv`, `output/core/ebay_suits/`.
