"""A pre-grant Q index and its reliability.

Q is latent. Each pre-grant indicator (features.py) loads on Q plus its own noise, and
holder habits contaminate every outcome, so the index is built and checked within
holder:

1. Covariance. Residualize each indicator on holder x grant-year and subclass x
   grant-year cells. If the indicators share a common Q, their residuals correlate;
   the share of variance they share bounds the reliability of their composite.
2. Index. On a random half of holders, regress first-fee lapse on the indicators with
   holder x grant-year effects. The fitted combination (sign: higher = less lapse) is
   the Q index.
3. Validity. On the other half, ask whether the index predicts outcomes it was not fit
   to: the 8th- and 12th-year fees (given the 4th was paid), holder suits, and the 4th-
   year fee after a transfer, under the buyer (a different holder, so holder habits
   cannot carry the signal).

Writes OUT/q_corr.csv, OUT/q_weights.csv, OUT/q_validity.csv and WORK/q_index.parquet
(the index per patent, for Phase 4).

Usage: python src/q_index.py WORK_DIR OUT_DIR
"""

import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import pyfixest as pf

IND = ["log_first_words", "n_indep", "narrowing", "leniency"]


def demean(df: pd.DataFrame, cols: list[str], groups: list[str], iters: int = 20) -> pd.DataFrame:
    r = df[cols].copy()
    for _ in range(iters):
        for g in groups:
            r = r - r.groupby(df[g]).transform("mean")
    return r


def main(work: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    f = con.execute(f"SELECT * FROM '{work}/features.parquet'").df()
    f["log_first_words"] = np.log(f.first_words)
    f["n_indep"] = f.n_indep.astype(float)
    sp0 = con.execute(f"SELECT patent_id, holder AS holder0 FROM '{work}/spells.parquet' WHERE spell = 0").df()
    f = f.merge(sp0, on="patent_id", how="left").dropna(subset=IND + ["holder0"])
    f["hg"] = f.holder0 + "_" + f.gy.astype(str)
    f["sg"] = f.cpc_subclass + "_" + f.gy.astype(str)

    # 1. covariance within holder-year
    r = demean(f, IND, ["hg", "sg"])
    corr = r.corr()
    corr.to_csv(out / "q_corr.csv")
    print("within holder x grant-year correlations\n", corr.round(3).to_string())

    # 2. index on half the holders
    rng = np.random.default_rng(7)
    hs = f.holder0.drop_duplicates()
    half = set(hs.sample(frac=0.5, random_state=7))
    f["fold"] = np.where(f.holder0.isin(half), "fit", "test")
    for c in IND:
        f[c + "_z"] = (f[c] - f[c].mean()) / f[c].std()
    d = con.execute(f"""SELECT patent_id, stage, paid, holder, spell, year(due_dt) AS due_y
                        FROM '{work}/decisions.parquet' WHERE due_dt <= TIMESTAMP '2026-04-19'""").df()
    d["paid"] = 100 * d.paid.astype(float)
    d = d.merge(f[["patent_id", "fold", "hg", "sg", "gy"] + [c + "_z" for c in IND]], on="patent_id")
    d["hgs"] = d.holder + "_" + d.gy.astype(str) + "_" + d.stage.astype(str)
    d["sgs"] = d.sg + "_" + d.stage.astype(str)
    zs = [c + "_z" for c in IND]
    fit = d[(d.fold == "fit") & (d.stage == 1) & (d.spell == 0)]
    m = pf.feols(f"paid ~ {' + '.join(zs)} | hgs + sgs", fit, vcov={"CRV1": "holder"})
    w = m.coef()
    w.to_frame("pp_paid_per_sd").assign(se=m.se()).to_csv(out / "q_weights.csv")
    print(m.tidy().round(3).to_string())
    f["q"] = sum(f[c] * w[c] for c in zs)
    f["q"] = (f.q - f.q.mean()) / f.q.std()
    f[["patent_id", "q", "fold"]].to_parquet(work / "q_index.parquet")
    d = d.merge(f[["patent_id", "q"]], on="patent_id")

    # 3. validity on the held-out holders
    t = d[d.fold == "test"]
    res = []
    def add(m, outcome, sample):
        tt = m.tidy().loc["q"]
        res.append({"outcome": outcome, "sample": sample, "pp_per_sd_q": tt.Estimate, "se": tt["Std. Error"],
                    "lo": tt["2.5%"], "hi": tt["97.5%"], "n": m._N})
    v = {"CRV1": "holder"}
    for st, lab in [(1, "4th-year fee"), (2, "8th-year fee"), (3, "12th-year fee")]:
        s = t[(t.stage == st) & (t.spell == 0)]
        add(pf.feols("paid ~ q | hgs + sgs", s, vcov=v), lab, "held-out holders, original holder")
    s = d[(d.spell > 0)]
    add(pf.feols("paid ~ q | hgs + sgs", s, vcov=v), "any fee", "after a transfer, buyer's decision (both halves)")
    s = t[t.spell > 0]
    add(pf.feols("paid ~ q | hgs + sgs", s, vcov=v), "any fee", "after a transfer, held-out sellers")
    py = con.execute(f"SELECT patent_id, yr, holder, suit_holder FROM '{work}/patent_years.parquet'").df()
    py = py.merge(f[["patent_id", "q", "fold", "sg", "gy", "cpc_subclass"]], on="patent_id")
    py["suit"] = 100 * py.suit_holder.astype(float)
    py["hy"] = py.holder + "_" + py.yr.astype(str)
    py["sy"] = py.cpc_subclass + "_" + py.yr.astype(str) + "_" + py.gy.astype(str)
    add(pf.feols("suit ~ q | hy + sy", py[py.fold == "test"], vcov=v), "holder suit per patent-year",
        "held-out holders, holder x year")
    vr = pd.DataFrame(res)
    vr.to_csv(out / "q_validity.csv", index=False)
    print(vr.round(3).to_string())
    # reliability bound: share of the index's variance that is common across indicators
    ev = np.linalg.eigvalsh(corr.to_numpy())[::-1]
    pd.Series({"first_eigen_share": ev[0] / ev.sum(), "n_patents": len(f)}).to_csv(out / "q_summary.csv", header=["value"])
    print("first eigenvalue share", ev[0] / ev.sum())


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
