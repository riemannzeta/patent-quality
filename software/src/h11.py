"""H11: do inventors raise Q, not only W? (Design and decision rule in README.md, "Phase 6",
written before this ran.)

Score period: core patents filed 2001-2006; test period: filed 2007-2014. For each outcome Y,
an inventor's score is the empirical-Bayes-shrunk mean of Y's residual (within originating
firm x filing year x CPC subclass) over the inventor's score-period patents; a test patent's
team score is the mean over its scored inventors. The leave-coinventor version drops, for
each (test patent, inventor), the score-period patents that share any of the test patent's
other inventors.

Outcomes: R_all (8th-year fee, any holder), R_orig (8th-year fee, originating holder still
holds), narrowing, breadth (log first-claim words), Alice vulnerability (pre-Alice grants).
Model: Y ~ team score (SD units over test patents) | firm x filing year x subclass,
clustered by originating firm.

Writes OUT/h11.csv, OUT/h11_counts.csv.

Usage: python src/h11.py WORK_DIR OUT_DIR
"""

import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import pyfixest as pf

OUTCOMES = ["r_all", "r_orig", "narrowing", "breadth", "alice"]


def load(work: Path) -> pd.DataFrame:
    con = duckdb.connect()
    w = lambda f: f"'{work / f}'"
    return con.execute(f"""
        WITH s AS (SELECT patent_id, cpc_subclass, year(filing_date) AS fy
                   FROM {w('sample.parquet')} WHERE core),
        h0 AS (SELECT patent_id, holder AS firm FROM {w('spells.parquet')} WHERE spell = 0),
        d AS (SELECT patent_id, 100 * paid::DOUBLE AS r_all, spell > 0 AS sold_before,
                     CASE WHEN spell = 0 THEN 100 * paid::DOUBLE END AS r_orig
              FROM {w('decisions.parquet')} WHERE stage = 2 AND due_dt <= TIMESTAMP '2026-04-19')
        SELECT s.*, h0.firm, d.r_all, d.r_orig, 100 * d.sold_before::DOUBLE AS sold_before,
               f.narrowing, ln(f.first_words) AS breadth, 100 * a.alice_p AS alice
        FROM s JOIN h0 USING (patent_id)
        LEFT JOIN d USING (patent_id)
        LEFT JOIN {w('features.parquet')} f USING (patent_id)
        LEFT JOIN {w('alice_scores.parquet')} a USING (patent_id)
        WHERE s.fy BETWEEN 2001 AND 2014 AND h0.firm IS NOT NULL
    """).df()


def resid(p: pd.DataFrame, y: str) -> pd.Series:
    g = p.firm + "_" + p.fy.astype(str) + "_" + p.cpc_subclass
    ok = p[y].notna()
    m = p[ok].groupby(g[ok])[y].transform("mean")
    n = p[ok].groupby(g[ok])[y].transform("size")
    r = pd.Series(np.nan, index=p.index)
    r[ok] = np.where(n > 1, p.loc[ok, y] - m, np.nan)  # singletons carry no within information
    return r


def eb_k(per_inv: pd.DataFrame) -> float:
    """Shrinkage constant k = noise variance / signal variance, by method of moments."""
    s2e = per_inv.var_e.mean()
    sig = per_inv["mean"].var() - (s2e / per_inv.n).mean()
    return s2e / max(sig, 1e-9 * s2e)


def scores(p, inv, y, test_ids, leave_co):
    sc = p[p.period == "score"][["patent_id", y + "_res"]].dropna().rename(columns={y + "_res": "res"})
    li = inv.merge(sc, on="patent_id")
    g = li.groupby("inventor_id").res
    per = pd.DataFrame({"sum": g.sum(), "n": g.size(), "mean": g.mean()})
    per["var_e"] = li.res.var()
    k = eb_k(per[per.n >= 2])
    tp = inv[inv.patent_id.isin(test_ids)]
    if not leave_co:
        tp = tp.merge(per[["sum", "n"]], left_on="inventor_id", right_index=True)
    else:
        # score-period patents of inventor i that include any other inventor of the test patent
        co = tp.merge(tp, on="patent_id", suffixes=("", "_o"))
        co = co[co.inventor_id != co.inventor_id_o][["patent_id", "inventor_id", "inventor_id_o"]]
        shared = (li[["patent_id", "inventor_id", "res"]].rename(columns={"patent_id": "sp"})
                  .merge(li[["patent_id", "inventor_id"]].rename(columns={"patent_id": "sp", "inventor_id": "inventor_id_o"}),
                         on="sp"))
        drop = (co.merge(shared, on=["inventor_id", "inventor_id_o"])
                  .drop_duplicates(["patent_id", "inventor_id", "sp"])
                  .groupby(["patent_id", "inventor_id"]).res.agg(["sum", "size"])
                  .rename(columns={"sum": "dsum", "size": "dn"}))
        tp = tp.merge(per[["sum", "n"]], left_on="inventor_id", right_index=True)
        tp = tp.merge(drop, left_on=["patent_id", "inventor_id"], right_index=True, how="left").fillna({"dsum": 0, "dn": 0})
        tp["sum"], tp["n"] = tp["sum"] - tp.dsum, tp["n"] - tp.dn
        tp = tp[tp.n > 0]
    tp["score"] = tp["sum"] / (tp["n"] + k)
    return tp.groupby("patent_id").score.mean(), k


def main(work: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    p = load(work)
    p["period"] = np.where(p.fy <= 2006, "score", "test")
    for y in OUTCOMES + ["sold_before"]:
        p[y + "_res"] = resid(p, y)
    inv = pd.read_parquet(work / "inventors.parquet", columns=["patent_id", "inventor_id"]).drop_duplicates()
    inv = inv[inv.patent_id.isin(p.patent_id)]
    test = p[p.period == "test"].copy()
    test["fe"] = test.firm + "_" + test.fy.astype(str) + "_" + test.cpc_subclass
    rows, counts = [], []
    for version, leave_co in [("leave-coinventor", True), ("all score patents", False)]:
        for sy in OUTCOMES:
            s, k = scores(p, inv, sy, set(test.patent_id), leave_co)
            x = test.join(s.rename("score"), on="patent_id")
            sd = x.score.std()
            x["score_z"] = x.score / sd
            targets = [sy] if sy != "r_all" else OUTCOMES + ["sold_before"]
            for ty in targets:
                xx = x.dropna(subset=["score_z", ty])
                m = pf.feols(f"{ty} ~ score_z | fe", xx, vcov={"CRV1": "firm"})
                t = m.tidy().loc["score_z"]
                rows.append({"version": version, "score_from": sy, "outcome": ty, "coef_per_sd": t.Estimate,
                             "se": t["Std. Error"], "lo": t["2.5%"], "hi": t["97.5%"], "n": m._N,
                             "mean_y": xx[ty].mean(), "eb_k": k})
                print(rows[-1], flush=True)
            counts.append({"version": version, "outcome": sy, "test_scored": int(x.score.notna().sum()),
                           "test_with_y": int(x[sy].notna().sum()), "score_sd": sd, "eb_k": k})
    r = pd.DataFrame(rows)
    r.to_csv(out / "h11.csv", index=False)
    pd.DataFrame(counts).to_csv(out / "h11_counts.csv", index=False)
    with pd.option_context("display.width", 220, "display.max_rows", 500):
        print(pd.DataFrame(counts).round(3).to_string())
        print(r.round(3).to_string())


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
