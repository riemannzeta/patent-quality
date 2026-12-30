# Claim-construction merits pilot: do pre-grant claim measures predict Markman rulings?

Run 2026-10-31 under the rules in `README.md` ("Claim-construction merits"), committed
and pushed before any ruling was joined to a claim measure. Code: `src/markman.py`
(models), `src/markman_features.py` (lean leniency rebuild), `src/markman_price.py` and
`src/markman_recap.py` (PACER pricing). Outputs: `output/core/markman_*.csv`.

## Answer

Every governed cell is **UNDERPOWERED**, as the rules expected. Courts adopted the
patentee's proposal on 72% of 378 one-sided disputed rulings, and none of the five
pre-grant measures moves that share by an amount the data can resolve: the minimum
detectable effects run from 7 to 15 pp per SD, against estimates of −0.6 to −5.3 pp.
The indefiniteness and means-plus-function cells are no better (MDE 13–19 pp per SD on
challenged terms). The pilot can rule out large effects on unconditional indefiniteness
(n_indep, leniency and Q all lie within ±3 pp per SD), but those bounds sit on a 6% base
rate and 31 indefinite rulings, so they say little.

The sample cannot answer the question that motivates the study, whether the broadest
claims fail on validity more often than their renewal gain implies.

## Sample

| | Count |
|---|---|
| Core software patents named in the Markmanator export (cases) | 195 |
| Core patents with a ruled term | 123 |
| M1: disputed rulings that went to one side, case with an order on RECAP | 378 |
| Cases / patents / judges / courts | 53 / 112 / 18 / 4 |
| Rulings labeled by the coverage judges (preferred label) | 146 |
| Rulings with all four Q indicators (leniency needs a software art unit) | 175 |
| M2: disputed terms the court decided | 542 |
| Held indefinite / means-plus-function | 31 / 41 |
| Challenged terms (challenger's proposal argues indefiniteness or § 112(f)) | 163 |
| Challenged terms held indefinite or means-plus-function | 58 |

These counts exceed the earlier estimate (261 rulings, 19 indefinite) because a term that
names several patents ("7802310;8099420") now counts when any of them is core, and a
term with a blank patent number counts when its case asserts a single core patent (both
rules in `markman.py`; 18 M1 terms name two or more core patents and take the mean of
their measures). The patentee's side was set from the caption before outcomes were
joined: Netflix v. Rovi and Cisco v. Capella are declaratory-judgment suits (patentee =
defendant), and in Apple v. Samsung and Sun v. NetApp each patent's side follows the
assignee printed on it (20 M1 rulings in these four cases).

## M1: does the court adopt the patentee's construction?

Linear probability, 100 × (patentee's side adopted), judge fixed effects, clustered by case.

| Measure (z over core) | pp per SD (95% CI) | n | MDE | Predicted | Verdict |
|---|---|---|---|---|---|
| log first-claim words | −3.8 (−11.2, 3.6) | 375 | 10.3 | none | UNDERPOWERED |
| narrowing in examination | −3.8 (−14.7, 7.2) | 346 | 15.2 | − | UNDERPOWERED |
| independent claims | −0.6 (−5.7, 4.4) | 375 | 7.0 | none | UNDERPOWERED |
| examiner leniency | −3.7 (−11.6, 4.2) | 199 | 10.9 | − | UNDERPOWERED |
| Q index | −5.3 (−15.7, 5.2) | 175 | 14.4 | + | UNDERPOWERED |

Checks (no verdict; `markman_checks.csv`): court instead of judge effects, patent
clusters, coding "neither side" as a patentee loss and all four indicators jointly leave
every interval spanning zero. One check stands out: on the 64 rulings the coverage judges
labeled, leniency carries −10.4 pp per SD (−16.4, −4.5), the predicted sign. It rests on
15 cases and 20 patents, where clustered errors are unreliable, and it is one of 20
checks, so it is a lead for the full run, not a finding.

## M2: indefiniteness and means-plus-function

| Outcome | Measure | pp per SD (95% CI) | n | MDE | Verdict |
|---|---|---|---|---|---|
| **M2b, challenged terms (governs)** | log first-claim words | +6.4 (−3.7, 16.4) | 161 | 13.8 | UNDERPOWERED |
| | narrowing | +1.0 (−21.5, 23.6) | 145 | 31.0 | UNDERPOWERED |
| | independent claims | +4.8 (−4.8, 14.3) | 161 | 13.1 | UNDERPOWERED |
| | leniency | −0.6 (−13.6, 12.4) | 75 | 17.5 | UNDERPOWERED |
| | Q index | +8.0 (−6.2, 22.3) | 61 | 19.0 | UNDERPOWERED |
| M2a indefinite, challenged | log first-claim words | +8.1 (0.7, 15.6) | 161 | 10.3 | UNDERPOWERED (Holm p = 0.17) |
| M2a indefinite, all decided | n_indep / leniency / Q | within ±2.6 | 264–540 | 1.5–2.7 | NO EFFECT OF PRACTICAL SIZE |

The one nominally significant estimate has the **wrong sign** for the prediction: longer
(narrower) first claims, not shorter ones, were held indefinite more often when
challenged. It fails Holm correction. A mechanism would fit (long software claims pile up
functional limitations, each a target for "means for" or "module for" arguments), but so
would chance across 20 cells.

## Selection

Mean z-scores (0 = all core patents):

| Group | n | log first-claim words | narrowing | indep. claims | leniency | Q |
|---|---|---|---|---|---|---|
| Litigated core (PTLITIG, filed through 2020) | 3,528 | −0.30 | +0.04 | +0.36 | +0.40 | +0.26 |
| Core named in Markmanator export | 212 | −0.54 | −0.07 | +0.36 | +0.41 | +0.54 |
| M1 patents | 112 | −0.57 | −0.14 | +0.45 | +0.50 | +0.53 |

Litigated patents have broader claims, more independent claims and more lenient
examiners than the core, and the RECAP-selected Markmanator patents sit further out on
claim breadth and Q. The pilot therefore samples a narrow, high-Q slice of an already
selected group; even a well-powered estimate here would describe only that slice.

## What would disprove the reading "no detectable effect, not no effect"

- The full run (below) giving intervals within ±5 pp per SD for M1: that would make the
  null substantive, meaning claim-construction wins do not follow pre-grant scope.
- The coverage-judge leniency effect (−10 pp) holding on the full run with all rulings
  relabeled by the judges: that would say the extractor's labels add enough noise to hide
  real effects in this pilot.
- The wrong-signed claim-length effect on indefiniteness replicating: that would reverse
  the breadth-validity prior for software claims, at least for § 112 challenges.

## Pricing the full run (nothing bought)

**The litigated core is smaller than assumed.** PTLITIG (complaints filed through 2020)
names 3,528 core software patents in 9,403 district cases, not the ~12.5k patents quoted
earlier. Tagging every docket entry of those cases with Markmanator's finder regexes
finds a construction order in 721 cases (979 orders, covering 857 patents) and a joint
statement in 996 cases (1,820 statements); 1,345 cases (1,551 patents) have one or the
other. Two thirds of the cases sit in Markmanator's four courts.

**Free supply.** On a random 50 of those cases, CourtListener knew every docket. 27% of
the tagged orders (9 of 33) and 2% of the statements (1 of 54) were already free on
RECAP. RECAP knew page counts for 10 documents: median 20 pages, so many documents cost
less than the $3.00 cap used below.

**After 2020.** PTLITIG stops at 2020, yet most Markmanator orders date from 2021–2025.
For 100 sampled litigated core patents, RECAP lists 135 dockets filed 2021 or later
against 208 filed 2016–2020 (ratio 0.65; RECAP search returns at most 20 dockets per
patent, and patents first sued after 2020 are missing, so this undercounts). Scaling
PTLITIG's 3,992 cases of 2016–2020 gives roughly 2,600 later cases, with no docket text
in hand, so their docket sheets must be bought or read from RECAP.

| Purchase | Documents | Cost at $3 cap |
|---|---|---|
| A. Orders, cases filed through 2020, not free | ~715 | **~$2,100** |
| B. A + one joint statement per case with one (chart exhibits extra) | ~1,690 (+~1,000 exhibits) | ~$5,100 (~$8,000 with exhibits) |
| C. Docket sheets for ~2,600 cases filed 2021+ | ~2,600 | ~$7,800 |
| D. Orders and statements in those later cases (2016–20 rates) | ~850 | ~$2,500 |
| Everything: B with exhibits + C + D | | **~$18,000** |
| Upper bound: every tagged document, a docket sheet for all ~12,000 cases, two exhibits per statement | | ~$55,000 |

PACER bills $0.10 a page, so with a 20-page median the true cost of each row is likely
two thirds of the figure shown.

**What each buys.** Purchase A alone covers about 857 patents with a construction order,
about 8 times the pilot's 112, and Markmanator's order extractor reads both sides'
proposals from the order itself, so orders suffice for M1 and M2. If the rulings per
patent match the pilot, standard errors shrink by about √8 ≈ 2.8: the M1 MDE would fall
from 7–15 to roughly 3–5 pp per SD, enough to reach the pre-stated ±5 pp band. Statements
(B) add terms the court never reached and the parties' original wording. The later cases
(C, D) add recent law (post-*Alice*, post-*Williamson* means-plus-function) at the cost of
docket sheets.

Model calls: about 1,000 orders (A) or 3,000 documents (B) through `claude -p` on the
Max plan, one call per document, plus the coverage judges (three calls per ruling). That
draws noticeably on plan usage limits.

Recommendation was to buy A first (~$2,100). **Decision (2026-11-01): buy nothing.** The pilot
stands as UNDERPOWERED and the merits study stops here; the scripts and price stay in
the repo if it is reopened.
