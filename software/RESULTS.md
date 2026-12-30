# Phase 1 holder panel and the H1 gate: results

Run 2026-10-25 on the core software sample. Code and the decision rule: `README.md`.
Tables: `output/core/`, with the union sample in `output/union/`.

## Verdict: GO, with a split answer

By the rule written before the core run, H1 passes. For renewal, a patent that changes
hands takes on its buyer's renewal habits almost one for one, and it does so in mergers
and 1,000-patent lots, where the buyer never picked the patent. For suits the answer is
weaker overall, and it depends on the kind of buyer. When an operating company buys
patents without a business, the patents take on its suing habit (pass-through 0.76).
When it acquires a whole business, neither the buyer's nor the seller's suit habit carries over (buyer 0.05, seller 0.01). When a non-practicing
entity buys them, suits rise about sixfold and stay high.

The practical consequence for Phase 3: renewal measures holder value W, not quality Q,
unless the model compares patents within a holder. Holder or holder-year fixed effects
must enter every renewal model, including the first-fee lapse study. Study 2's inventor
result already compared inventors within firm-year, so it stands.

## Phase 1: who holds software patents and when they move

| | Core sample |
| --- | --- |
| Patents (class rule AND Bessen–Hunt text rule, filed 2001–2014, expedited excluded) | 384,457 |
| Union sample (class OR text) | 1,030,367 |
| Share sold or merged at least once by 2025 | 21.4% |
| Post-grant transfers (sales and mergers) | 118,274 |
| Median lot (patents conveyed in the same recorded transfer) | 120 |
| Transfers in lots of 1,000 or more / 100–999 / 2–99 / single patents / mergers | 27% / 23% / 34% / 5% / 11% |
| Transfers to NPE buyers | 16.5% |
| Patent-years held by operating companies / NPEs / individuals / public bodies | 93% / 3.7% / 2.4% / 0.7% |
| Suits on core patents naming the holder of record as a plaintiff | 73% |

Single-patent sales are rare: 95% of transfers move a patent inside a bundle. First
transfers spread evenly over ages 1 to 4 years after grant, then thin out. The largest NPE
buyers in the core sample are Malikie (BlackBerry's portfolio), RPX, Intellectual
Ventures, Excalibur (Yahoo's), WSOU, Valtrus, Provenance and Tahoe.

The 73% plaintiff match checks the chain of title: if the panel named the wrong owner,
suits would rarely list it as plaintiff. The rest are probably declaratory-judgment actions,
licensee suits and name variants; they have not been checked.

## H1: how much of each outcome belongs to the holder

### Holder effects exist and are stable

A holder's effect is how far its renewal (or suit) rate on patents it originated and still
holds sits above the average for patents of the same CPC subclass, grant year and fee
stage. Splitting each holder's patents into random halves and correlating the two halves'
effects separates real differences from noise.

| | Renewal (fee paid) | Suit by holder (per patent-year) |
| --- | --- | --- |
| Base rate | 79.9% of fee decisions | 0.145% |
| SD of holder effects (signal only) | 15.7 percentage points | 0.65 pp |
| SD of patent effects, same holder | not identified | 1.21 pp |
| Split-half correlation | 0.88 (1,393 holders) | 0.67 (3,151 holders) |

For a physicist: the split-half covariance is the variance of the true holder effect,
because noise in one half is independent of noise in the other. A 15.7 pp SD means that a
holder one SD above average pays about 96% of its fees where an average holder pays 80%.
For comparison, Study 2 found an inventor SD of about 10 pp in 12th-year renewal. For
suits, holder effects carry about 22% of the combined holder-plus-patent signal variance
(0.65² against 0.65² + 1.21²).

### Do holder effects cause the outcome? Pass-through

The test asks what happens to a patent's outcome after it moves. Regress the outcome after
the transfer on the buyer's effect and the seller's effect (the seller's computed without
this patent). If the holder decides, the buyer's coefficient is 1 and the seller's 0. If
holder effects only reflect the quality of patents each holder happens to own, the patent
carries its seller's effect with it, and the buyer's coefficient is 0. Effects are shrunk
toward zero for noise, so the coefficients are not attenuated.

![Outcome after a transfer against the buyer's effect](output/core/h1_passthrough.png)

| Sample | Renewal: buyer | Renewal: seller | Suit: buyer | Suit: seller |
| --- | --- | --- | --- | --- |
| All transfers | **0.78** (0.47, 1.09) | 0.05 (−0.17, 0.27) | 0.21 (−0.18, 0.61) | 0.27 (−0.03, 0.57) |
| Mergers | **0.72** (0.46, 0.99) | 0.31 (−0.22, 0.84) | 0.03 (−0.06, 0.12) | 0.00 (−0.01, 0.02) |
| Lots of 1,000+ | **0.89** (0.48, 1.31) | 0.29 (0.14, 0.45) | 0.89 (−0.06, 1.85) | 0.09 (−0.01, 0.20) |
| Lots of 100–999 | 0.40 (−0.06, 0.86) | −0.01 (−0.42, 0.40) | 0.11 (−0.16, 0.38) | 0.56 (−0.17, 1.30) |
| Lots of 2–99 | **0.67** (0.48, 0.86) | −0.10 (−0.23, 0.03) | 0.20 (−0.21, 0.62) | 0.40 (0.04, 0.76) |
| Single-patent sales | 0.26 (−0.03, 0.56) | 0.22 (0.07, 0.36) | **1.34** (0.15, 2.53) | −0.08 (−0.31, 0.15) |
| Buyer above seller | 0.74 (0.14, 1.33) | | 0.22 (−0.19, 0.63) | |
| Buyer below seller | 0.64 (0.17, 1.12) | | 0.10 (−0.47, 0.67) | |
| 2+ years after the transfer | 0.90 (0.54, 1.26) | | 0.13 (−0.07, 0.33) | |
| Buyer effect from all its holdings, leaving out the lot | 0.92 (0.73, 1.11) | | 0.58 (0.10, 1.06) | |

95% intervals in parentheses, clustered by buyer. The renewal rows cover 68,452 fee
decisions on transferred patents by 627 buyers; the suit rows 203,568 patent-years and
1,009 buyers.

Three features of the renewal column decide the gate.
1. Pass-through is close to 1 in mergers and the largest lots, where selection of the
   individual patent is weakest.
2. Moves up and moves down pass through about equally (0.74 and 0.64), as additive holder
   effects predict (Card, Heining & Kline's symmetry test).
3. The seller's effect barely carries over, so the patent does not take its old owner's
   renewal rate with it.

Single-patent sales are the exception: there, the buyer coefficient falls to 0.26 and the
seller's rises to 0.22. A buyer of one patent chose that patent, so its quality travels
with it.

The suit column is different. The binned plot shows why: 19 of 20 buyer bins sit near zero
whatever the buyer's effect, and one bin of heavy-suing buyers carries the slope. Mergers
show no pass-through at all. The within-patent version, which compares each patent's suit
rate before and after its first sale (a patent fixed effect), gives a buyer coefficient of
0.08 (−0.11, 0.28) overall and 0.51 (0.00, 1.03) in lots of 1,000+.

### Outcomes move after a sale, with no pre-trend

![Holder suits around the first sale](output/core/h1_event_study.png)

Suits by the holder of record run at the cell average for five years before a sale, then
rise by 0.25–0.48 pp per patent-year after it, roughly tripling the base rate. The jump
is as large for operating-company buyers as for NPE buyers. This rules out the refutation
the plan named ("outcomes do not change after a sale beyond their pre-trend"), but it
cannot say whether buyers cause the suits or buy the patents they already plan to assert.
Sale is a collider of Q and holder fit, which is exactly the ambiguity.

### Suits depend on the kind of buyer (added after the project lead's review)

The project lead asked whether the suit result separates three kinds of buyer. `src/h1_buyers.py`
classifies each transfer:
- **acquisition**: an operating company takes over the seller's business. Either the
  transfer is a recorded merger, or it moves at least 80% of the seller's patents in force
  to this buyer within a year.
- **purchase**: an operating company buys patents without the business.
- **non-practicing**: an NPE by holder type, or any buyer that had originated fewer than
  5 patents before the transfer. Without that second condition, a new assertion
  vehicle's first purchase would count as an operating company's.

Of first transfers, 28% are acquisitions, 36% purchases and 36% non-practicing.

| Buyer kind | Suit pass-through: buyer | Suit: seller | Change in holder suits, after minus before (pp per patent-year) | Renewal pass-through: buyer | Renewal: seller |
| --- | --- | --- | --- | --- | --- |
| Acquisition | 0.05 (−0.06, 0.16) | 0.01 | +0.21 ± 0.03, fades by year 5 | 0.71 (0.12, 1.30) | **0.88** (0.43, 1.33) |
| Purchase by an operating company | **0.76** (0.26, 1.27) | −0.04 | +0.17 ± 0.03 | 0.70 (0.27, 1.12) | 0.01 |
| Non-practicing | 0.19 (−0.21, 0.59)* | 0.32 | **+0.79 ± 0.06**, still +0.8 in year 5 | 0.91 (0.44, 1.37) | 0.31 |

\* Measured only for the 207 non-practicing buyers that originated enough patents to
have an effect. For most NPEs the change around the sale is the evidence. The base rate
is 0.145 pp per patent-year, and every kind runs flat before the transfer.

The distinction explains the suit result. When a buyer takes over a business, neither
party's suit habit passes through (buyer 0.05, seller 0.01): the patents come with the
business, and nobody picked them to assert. Renewal loads on both the buyer's habit (0.71)
and the seller's (0.88), and the two intervals overlap, so the data cannot say whose
renewal habit wins. (An earlier version of this note said acquisitions "keep the seller's
habits". That overclaimed: it read a null suit coefficient as seller pass-through.)
An operating company that buys patents alone sues with them as often as it sues with its
own, and renews on its own habits. A non-practicing buyer raises suits about sixfold and
keeps them high. "No pass-through in mergers" was therefore the acquisition case, not a
general absence of holder effects in suits. On the purchase subset, suits clear the gate
as well.

## What would overturn this reading

The opposite answer, that renewal tracks quality and holders only sort on it, would
predict the following, and none appears so far:
- Firm-level sorting. Firms that renew everything might acquire firms whose patents also
  deserve renewal. Then mergers would pass through without causing anything. The seller
  coefficient in mergers (0.31, interval −0.22 to 0.84) is too imprecise to exclude this.
  A fee-price test would: renewal by holders with high effects should barely respond to
  the 2013 fee increase or to a change in entity status, if their effect is policy (κ near
  zero) rather than quality.
- Mechanical renewal by a buyer that just paid. Restricting to decisions two or more years
  after the transfer raises the coefficient to 0.90, so this is not the source.
- Misattributed holders. A wrong chain of title would bias pass-through toward zero, not
  toward one. The 73% plaintiff match bounds the error.

Evidence that would push suits from "ambiguous" toward "holder effect": pass-through from
buyer effects estimated on suits filed before each transfer only, which removes any
overlap in the timing of suit campaigns across lots.

## Limits
- Holder identity rests on firm-name keys. Name changes keep a patent with its holder,
  but a renamed firm's later filings start a new id.
- Holder types use a rule plus Claude labels for about 55 large acquirers. Neither has
  been hand-checked; a sample of 100 labels should be checked before H4–H6, which depend
  on them.
- The Bessen–Hunt wording is from memory and marks 944,000 patents in all classes, so the
  core sample leans on the class rule. The union sample gives the same renewal answer
  (pass-through 0.87 overall, 0.93 in mergers).
- Dockets end in 2020, and suits count only complaints in the USPTO docket data.
- The renewal design cannot estimate a patent effect, because a lapsed patent never
  renews again. Suits allow one, renewal does not.

## Files
- `output/core/phase1_descriptives.csv`: Phase 1 summary
- `output/core/h1_holder_effects.csv`: holder and patent signal SDs
- `output/core/h1_passthrough.csv`: every pass-through row
- `output/core/h1_event_study.csv`, `h1_event_study.png`, `h1_passthrough.png`
- `output/core/h1_by_buyer_kind.csv`, `h1_event_by_buyer_kind.csv`, `h1_change_by_buyer_kind.csv`: the split by kind of buyer
- `output/union/`: the same for the union sample
