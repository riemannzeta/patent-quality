# Applicant forward citations: what they might measure, and how to test it

Status: tested 2026-10-18; results in FOLLOWUP_RESULTS.md.

## Why a patent other applicants cite might be sued more
1. **Knowledge and notice.** Applicants owe the USPTO a duty of candor, so they cite prior art
   they know about. A firm that cites a patent is a firm working close to it, which makes it a
   possible infringer. Its knowledge of the patent also matters legally: enhanced damages for
   willful infringement need knowledge (Seagate 2007, then Halo 2016). A plaintiff can point to
   the defendant's own citation to show that knowledge.
2. **Crowded commercial space.** Many unrelated firms citing a patent means many firms building
   near it. More potential defendants and more revenue at stake raise the expected payoff of
   enforcing the patent.
3. **Pre-suit assertion leaking into citations (reverse causation that survives the
   grant-date rule).** A patentee often sends demand letters months or years before filing
   suit. A firm that receives one may cite the patent in its own pending applications. Those
   citations are dated before the complaint, but they record the dispute, not the patent's
   quality.
4. **Acquirers screen on citations.** Software litigation is dominated by patent assertion
   entities. If they buy patents with many citations, citations predict litigation partly
   through acquisition.

Readings 1–2 make applicant citations a signal of commercial relevance. Readings 3–4 make
them a signal of the enforcement process. Neither equals technical contribution.

## Candidate stronger signals built from applicant citations (untested)
- Count distinct unrelated citing assignees instead of citations: one prolific filer can
  cite a patent dozens of times.
- Weight citing firms by commercial activity, for example market value (KPSS link) or
  product revenue.
- Count citations from firms that later become defendants. This would predict suits well,
  but it would capture reading 3, so it fails as an early indicator.

## Follow-up studies
| Study | Data | What it separates |
| --- | --- | --- |
| Defendant overlap: share of pre-suit applicant citations that come from eventual defendants | PTLITIG party names matched to PatentsView assignees | Reading 3 (notice letters) from reading 1 (independent awareness) |
| Breadth vs count: distinct citing assignees and citation concentration (HHI) as regressors | Existing pilot data | Crowding (reading 2) from one firm's habits |
| Plaintiff type: practicing entity vs assertion entity, and suits filed after reassignment | USPTO Patent Assignment Dataset, PTLITIG parties | Reading 4 |
| Exact citation dates: IDS filing dates and examiner-action dates instead of citing grant dates | PatEx transactions (IDS events), ODP file wrapper | Removes the downward bias of the grant-date rule |
| Better litigation outcomes: suits that reach claim construction, a validity ruling or a judgment | PTLITIG documents | Filing a suit (cheap; nuisance suits) from enforcing a strong patent |
| Out-of-sample test: fit on 2001–2006 filings, predict 2007–2010 | Existing pilot data | Real predictive power vs in-sample fit |
| Same models outside software (one pharma and one mechanical CPC class) | PatentsView | Whether the applicant signal is specific to G06F |

What would falsify the commercial-relevance reading: if pre-suit applicant citations from
non-defendants, counted as distinct firms, do not predict litigation, while citations from
eventual defendants do, then the applicant signal is mostly leakage from demand letters.
