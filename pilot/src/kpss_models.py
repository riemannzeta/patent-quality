"""Value-outcome version of pilot Model 1: does a G06F patent's forward-citation count
track its KPSS market value?

KPSS value (xi) is the firm's excess stock return on the grant day, split equally across
the firm's patents granted that day. So xi varies only across firm-grant-days, and the
market sets it before almost any forward citation exists. KPSS `cites` counts lifetime
citations through 2025, not a five-year window, and does not separate examiner, applicant
or self citations.

Usage: python src/kpss_models.py DATA_PARQUET OUT_DIR
"""

import sys
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pyfixest as pf
from sklearn.metrics import roc_auc_score

MODELS = [
    ("1 group×filing-year FE", "log_xi ~ log_cites | grp_fy"),
    ("2 + grant-year FE", "log_xi ~ log_cites | grp_fy + issue_year"),
    ("3 + log patents per firm-day", "log_xi ~ log_cites + log_n_day | grp_fy + issue_year"),
    ("4 + firm FE", "log_xi ~ log_cites + log_n_day | grp_fy + issue_year + permno"),
    ("5 + firm×grant-year FE", "log_xi ~ log_cites + log_n_day | grp_fy + firm_year"),
]


def load(path: Path) -> pd.DataFrame:
    d = pd.read_parquet(path)
    d["filing_year"] = pd.to_datetime(d.filing_date).dt.year
    d["issue_year"] = pd.to_datetime(d.issue_date).dt.year
    d["log_xi"] = np.log(d.xi_real)
    d["log_cites"] = np.log1p(d.cites)
    d["log_n_day"] = np.log(d.n_firm_day)
    d["grp_fy"] = d.cpc_group + "_" + d.filing_year.astype(str)
    d["firm_year"] = d.permno.astype(str) + "_" + d.issue_year.astype(str)
    # top decile of value within filing year, the "significant patent" label
    d["top_xi"] = d.groupby("filing_year").xi_real.transform(lambda s: s >= s.quantile(0.9))
    return d


def fit(d: pd.DataFrame) -> pd.DataFrame:
    rows = []
    for name, fml in MODELS:
        m = pf.feols(fml, data=d, vcov={"CRV1": "permno"})
        t = m.tidy().loc["log_cites"]
        rows.append({
            "model": name,
            "beta_log_cites": t["Estimate"],
            "se_firm_cluster": t["Std. Error"],
            "ci_low": t["2.5%"],
            "ci_high": t["97.5%"],
            "n": m._N,
            "r2_within": m._r2_within,
        })
    return pd.DataFrame(rows)


def auc(d: pd.DataFrame) -> pd.DataFrame:
    """How well raw citation counts rank patents into the top value decile."""
    rows = [{"comparison": "all patents", "auc": roc_auc_score(d.top_xi, d.cites), "n": len(d)}]
    # within firm-grant-year: rank cites against value among a firm's own patents
    within = []
    for _, g in d.groupby("firm_year"):
        y = g.xi_real >= g.xi_real.quantile(0.9)
        if 0 < y.sum() < len(g) and len(g) >= 20:
            within.append((roc_auc_score(y, g.cites), len(g)))
    if within:
        a, w = np.array(within).T
        rows.append({"comparison": "within firm×grant-year (weighted mean)",
                     "auc": float(np.average(a, weights=w)), "n": int(w.sum())})
    return pd.DataFrame(rows)


def plot(d: pd.DataFrame, out: Path) -> None:
    # binned means: raw, and net of firm×grant-year means
    d = d.copy()
    d["xi_net"] = d.log_xi - d.groupby("firm_year").log_xi.transform("mean")
    bins = [-1, 0, 2, 5, 10, 20, 50, 100, np.inf]
    labels = ["0", "1–2", "3–5", "6–10", "11–20", "21–50", "51–100", ">100"]
    d["bin"] = pd.cut(d.cites, bins, labels=labels)
    g = d.groupby("bin", observed=True).agg(raw=("log_xi", "mean"), net=("xi_net", "mean"),
                                             n=("log_xi", "size"))
    g["raw"] -= g.raw.iloc[0]
    g["net"] -= g.net.iloc[0]
    fig, ax = plt.subplots(figsize=(6.5, 3.6))
    x = np.arange(len(g))
    ax.plot(x, g.raw, "o-", color="#444", lw=1.2, ms=4)
    ax.plot(x, g.net, "o-", color="#b5532a", lw=1.2, ms=4)
    ax.text(x[-1] + 0.15, g.raw.iloc[-1], "raw", va="center", fontsize=9, color="#444")
    ax.text(x[-1] + 0.15, g.net.iloc[-1], "within firm×grant-year", va="center",
            fontsize=9, color="#b5532a")
    ax.axhline(0, color="#ccc", lw=0.6)
    ax.set_xticks(x, labels, fontsize=9)
    ax.set_xlabel("lifetime forward citations", fontsize=9)
    ax.set_ylabel("log KPSS value vs. uncited", fontsize=9)
    ax.set_xlim(-0.3, len(g) + 1.8)
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.tick_params(labelsize=9)
    fig.tight_layout()
    fig.savefig(out, dpi=160)


def main(data: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    d = load(data)
    coefs = fit(d)
    aucs = auc(d)
    coefs.to_csv(out / "kpss_coefficients.csv", index=False)
    aucs.to_csv(out / "kpss_auc.csv", index=False)
    plot(d, out / "kpss_value_by_cites.png")
    pd.set_option("display.width", 160)
    print(f"{len(d):,} patents, {d.permno.nunique():,} firms")
    print(coefs.round(4).to_string(index=False))
    print(aucs.round(3).to_string(index=False))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
