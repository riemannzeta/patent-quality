"""Prior-art crowding as a validity predictor (rule in README.md, "PTAB follow-up 3",
written before this ran).

Survival given an FWD, corrected for petition selection as in ptab_iv.py (same instrument,
third-party credit, Heckit, 500 bootstraps), on crowding D (crowding.py) with Q_claim
(q_claim.py) as the scope control. Lee bounds: high-D vs low-D. Also D and R on the
12th-year fee within holder.

Writes OUT/ptab_validity[_SAMPLE].csv and OUT/crowding_renewal.csv.

Usage: python src/ptab_validity.py WORK_DIR OUT_DIR [all|core]
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyfixest as pf
import statsmodels.api as sm
from scipy.stats import norm as N

sys.path.insert(0, str(Path(__file__).parent))
import ptab_iv  # noqa: E402


def heckit(d: pd.DataFrame, ctrl: list[str], xs: list[str]) -> dict:
    Xs = sm.add_constant(d[["z", "z_miss"] + xs + ctrl].astype(float))
    pr = sm.Probit(d.fwd.astype(float), Xs).fit(disp=0)
    xb = Xs @ pr.params
    d = d.assign(imr=N.pdf(xb) / N.cdf(xb))
    f = d[d.fwd]
    o = sm.OLS(f.survived.astype(float) * 100, sm.add_constant(f[xs + ["imr"] + ctrl].astype(float))).fit()
    return {x: o.params[x] for x in xs} | {"imr": o.params["imr"], "n_fwd": len(f)}


def survival(work: Path, out: Path, sample: str) -> None:
    pp, wave, pat = ptab_iv.build(work, "q_claim", sample)
    cr = pd.read_parquet(work / "crowding.parquet")
    pat = pat.merge(cr, on="patent_id", how="left")
    # outcomes exactly as ptab_iv.main: FWDs on petitions inside the 15-month window
    fwd = pd.read_parquet(work / "ptab_fwd.parquet")
    pr = pd.read_parquet(work / "ptab_proceedings.parquet", columns=["trial", "patent_id", "petition_dt", "type"])
    d0 = pat.set_index("patent_id").d0
    pr = pr[pr.type.isin(ptab_iv.AIA) & pr.patent_id.isin(d0.index)].copy()
    pr["d0"] = pr.patent_id.map(d0)
    pdt = pd.to_datetime(pr.petition_dt)
    pr = pr[(pdt >= pr.d0) & (pdt <= pr.d0 + pd.DateOffset(months=15))]
    fw = fwd[fwd.trial.isin(pr.trial)].copy()
    fw["r_"] = fw.result.map({"all_unpatentable": 3, "mixed": 2, "none_unpatentable": 1})
    worst = fw.dropna(subset=["r_"]).groupby("patent_id").r_.max()
    pat["fwd"] = pat.patent_id.isin(worst.index)
    pat["survived"] = pat.patent_id.map(worst).lt(3)
    pat = pat.dropna(subset=["q", "d_z"]).reset_index(drop=True)
    pat["q_z"] = (pat.q - pat.q.mean()) / pat.q.std()
    pat["dd"] = (pat.d_z - pat.d_z.mean()) / pat.d_z.std()
    pat["high"] = pat.dd > pat.dd.median()
    cd = pd.get_dummies(pat[["htype"]].assign(sy=pat.sy.astype(str)), drop_first=True, dtype=float)
    ctrl = list(cd.columns)
    pat = pd.concat([pat, cd], axis=1)
    z = pat.patent_id.map(ptab_iv.z_scores(pp, wave, True))
    d = pat.assign(z_miss=z.isna().astype(float), z=z.fillna(z.mean()))
    xs = ["dd", "q_z"]
    est = heckit(d, ctrl, xs)
    rng = np.random.default_rng(7)
    boot = []
    for _ in range(500):
        b = d.iloc[rng.integers(0, len(d), len(d))].reset_index(drop=True)
        try:
            boot.append(heckit(b, ctrl, xs))
        except Exception:
            pass
    bt = pd.DataFrame(boot)
    f = d[d.fwd]
    naive = sm.OLS(f.survived.astype(float) * 100, sm.add_constant(f[xs + ctrl].astype(float))).fit(cov_type="HC1")
    lb, ub, s_hi, s_lo = ptab_iv.lee(d)
    # petition and FWD rates on D (does crowding draw challenges?)
    X = sm.add_constant(d[["z", "z_miss"] + xs + ctrl].astype(float))
    pet = sm.OLS(d.petitioned.astype(float) * 100, X).fit(cov_type="HC1")
    rows = []
    for x, lab in (("dd", "crowding D"), ("q_z", "Q_claim")):
        rows += [
            {"term": f"survived | FWD, naive (pp per SD {lab})", "coef": naive.params[x],
             "lo": naive.conf_int().loc[x, 0], "hi": naive.conf_int().loc[x, 1], "n": len(f)},
            {"term": f"survived | FWD, Heckit (pp per SD {lab})", "coef": est[x],
             "lo": bt[x].quantile(0.025), "hi": bt[x].quantile(0.975), "n": len(f), "boot_ok": len(bt)},
            {"term": f"petitioned within 15 months (pp per SD {lab})", "coef": pet.params[x],
             "lo": pet.conf_int().loc[x, 0], "hi": pet.conf_int().loc[x, 1], "n": len(d)},
        ]
    rows.append({"term": "Lee bounds: high- minus low-D survival (pp)", "lo": lb, "hi": ub, "n": len(f),
                 "fwd_rate_high": s_hi, "fwd_rate_low": s_lo})
    rows.append({"term": "base survival given FWD (%)", "coef": 100 * f.survived.mean(), "n": len(f)})
    res = pd.DataFrame(rows).assign(sample=sample)
    res.to_csv(out / f"ptab_validity_{sample}.csv", index=False)
    with pd.option_context("display.width", 220):
        print(res.round(3).to_string())


def renewal(work: Path, out: Path) -> None:
    cr = pd.read_parquet(work / "crowding.parquet")
    q = pd.read_parquet(work / "q_claim.parquet", columns=["patent_id", "q_claim"])
    s = pd.read_parquet(work / "sample.parquet", columns=["patent_id", "core", "cpc_subclass", "filing_date", "grant_date"])
    s = s[s.core.fillna(False)].merge(cr, on="patent_id").merge(q, on="patent_id")
    s["dd"] = (s.d_z - s.d_z.mean()) / s.d_z.std()
    s["r_z"] = (s.r - s.r.mean()) / s.r.std()
    dec = pd.read_parquet(work / "decisions.parquet", columns=["patent_id", "stage", "paid", "holder", "spell", "due_dt"])
    dec = dec[(dec.due_dt <= "2026-04-19") & (dec.spell == 0)]
    d = dec.merge(s, on="patent_id")
    d["paid"] = 100 * d.paid.astype(float)
    for c in ("grant_date", "filing_date"):
        d[c] = pd.to_datetime(d[c])
    d["hgs"] = d.holder + "_" + d.grant_date.dt.year.astype(str) + "_" + d.stage.astype(str)
    d["sfs"] = d.cpc_subclass + "_" + d.filing_date.dt.year.astype(str) + "_" + d.stage.astype(str)
    rows = []
    for st, lab in [(1, "4th-year fee"), (2, "8th-year fee"), (3, "12th-year fee")]:
        x = d[d.stage == st]
        for spec, xs, data in (("D + Q_claim", "dd + q_claim", x), ("R + D + Q_claim", "r_z + dd + q_claim", x.dropna(subset=["r_z"]))):
            t = pf.feols(f"paid ~ {xs} | hgs + sfs", data, vcov={"CRV1": "holder"}).tidy()
            for term in t.index:
                rows.append({"outcome": lab, "spec": spec, "term": term, "coef": t.loc[term, "Estimate"],
                             "lo": t.loc[term, "2.5%"], "hi": t.loc[term, "97.5%"], "n": len(data)})
    r = pd.DataFrame(rows)
    r.to_csv(out / "crowding_renewal.csv", index=False)
    print(r.round(3).to_string())


def main(work: Path, out: Path, sample: str = "all") -> None:
    survival(work, out, sample)
    if sample == "all":
        renewal(work, out)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), *sys.argv[3:4])
