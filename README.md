# patent-quality

Code and results for a study of whether early forward citations, cleaned of self-citation
and strategic applicant citation, signal the quality of a patent and of its inventors. A
second stage builds a causal model of software patent value that separates a patent's
intrinsic quality from the value it has to a particular holder, and tests thirteen
hypotheses against it.

## Layout

- [`pilot/`](pilot/README.md): Phase 1 pilot on computing patents (CPC G06F) filed
  2001–2010, its robustness checks, and the Study 2 inventor value-added pilot.
- [`software/`](software/README.md): the software-patent study. `README.md` states each
  phase's design and decision rule as written before the models ran; the `RESULTS*.md`
  files hold the results; `output/` holds the tables behind them; `labels/` holds hand
  and model labels.

Each folder is its own [uv](https://docs.astral.sh/uv/) project: `cd pilot && uv sync`.

## Data

No raw data is in the repository. The download scripts (`pilot/src/odp_download.py`,
`software/src/download.py`) fetch the tables from the USPTO Open Data Portal and need an
API key in the environment variable `USPTO_ODP_API_KEY` (and `COURTLISTENER_API_KEY` for
`software/src/markman_recap.py`); keep keys out of the repository.
The work uses these public sources:

- USPTO Open Data Portal: PatentsView granted and pre-grant tables, Patent Examination
  Research Dataset (PatEx), Office Action Research Dataset, Patent Litigation Docket
  Reports, maintenance fee events, Patent Assignment Dataset, and PTAB proceedings.
  PatentsView data are released under CC BY 4.0.
- KPSS patent values: Kogan, Papanikolaou, Seru and Stoffman (2017), "Technological
  Innovation, Resource Allocation, and Growth," *Quarterly Journal of Economics*, extended
  data from the authors' public GitHub repository.
- CourtListener RECAP, for the availability of claim-construction filings.

Docket text quoted in `pilot/handcheck/` comes from public federal court records.
Labels in `software/labels/claims_llm.csv` were produced by a language model
(`software/src/classify_llm.py`) and agree with hand labels at Cohen's κ 0.51; treat them
as provisional.

## Status

The project paused on 1 November 2026. Results are research notes, not peer reviewed.
Four side studies (filings and revenue, continuation timing, PageRank-style prior-art ranking, real-time inventor scouting) are not included in this snapshot.

## License

Code is released under the MIT License (see [LICENSE](LICENSE)). Data obtained from the
sources above remain under their own terms.
