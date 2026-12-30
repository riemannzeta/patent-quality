"""H2: examiner leniency as an instrument for grant and claim scope.

Applications are assigned to examiners within an art unit roughly at random, so an
examiner's leave-one-out grant rate (apps.py) shifts the chance of grant and the claims
that issue without reflecting the application's own merit. Every regression compares
applications in the same art unit and filing year (art unit x filing year cells) and,
in a second version, from the same firm.

  balance        leniency against what the applicant filed (claim words and count at
                 publication, small entity). Under random assignment these are zero.
  first stage    leniency -> granted
  reduced form   leniency -> alive at the 4th-, 8th- and 12th-year fee (0 if never
                 granted), over applications whose fee would have fallen due
  marginal       IV of alive_k on granted: the renewal rate of the patents a lenient
                 examiner grants and a strict one refuses. Below the average renewal
                 rate of granted patents, the marginal grants carry lower Q.
  among granted  leniency -> narrowing and claim words at grant. These condition on
                 grant, a collider of leniency and merit, so they are descriptive.

Writes OUT/h2.csv.

Usage: python src/h2.py WORK_DIR OUT_DIR
"""

import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import pyfixest as pf
import matplotlib.pyplot as plt


def load(work: Path) -> pd.DataFrame:
    a = duckdb.connect().execute(f"SELECT * FROM '{work}/apps.parquet' WHERE leniency IS NOT NULL").df()
    a["granted"] = a.granted.astype(float)
    for k in (4, 8, 12):
        a[f"alive{k}"] = a[f"alive{k}"].astype(float)
    a["auy"] = a.art_unit.astype(str) + "_" + a.fy.astype(str)
    a["firm"] = a.firm.fillna("none")
    a["small"] = a.entity_type.isin(["Small", "Micro"]).astype(float)
    a["log_p_words"] = np.log(a.p_first_words)
    a["log_g_words"] = np.log(a.g_first_words)
    a["narrowing"] = a.log_g_words - a.log_p_words
    a["published"] = a.p_first_words.notna().astype(float)
    a["len10"] = a.leniency * 10  # coefficient = effect of 10 pp of leniency
    return a


def est(m, outcome, design, fe, n_mean=None):
    t = m.tidy().iloc[0]
    return {"outcome": outcome, "design": design, "fe": fe, "coef": t.Estimate, "se": t["Std. Error"],
            "lo": t["2.5%"], "hi": t["97.5%"], "n": m._N, "mean": n_mean}


def main(work: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    a = load(work)
    print(f"applications {len(a):,}; granted {a.granted.mean():.3f}; leniency SD {a.leniency.std():.3f}; "
          f"art units {a.art_unit.nunique()}; examiners {a.examiner.nunique()}")
    res = []
    for fe, fes in [("art unit x year", "auy"), ("+ firm", "auy + firm")]:
        v = {"CRV1": "examiner"}
        for y in ["log_p_words", "p_n_indep", "small", "published"]:
            s = a.dropna(subset=[y])
            res.append(est(pf.feols(f"{y} ~ len10 | {fes}", s, vcov=v), y, "balance", fe, s[y].mean()))
        res.append(est(pf.feols(f"granted ~ len10 | {fes}", a, vcov=v), "granted", "first stage", fe, a.granted.mean()))
        for k in (4, 8, 12):
            s = a[a[f"due{k}"]]
            y = f"alive{k}"
            res.append(est(pf.feols(f"{y} ~ len10 | {fes}", s, vcov=v), y, "reduced form", fe, s[y].mean()))
            iv = pf.feols(f"{y} ~ 1 | {fes} | granted ~ len10", s, vcov=v)
            g = s[s.granted == 1]
            res.append(est(iv, y, "marginal grant renewal rate (IV)", fe, g[y].mean()))
        g = a[a.granted == 1]
        for y in ["narrowing", "log_g_words", "g_n_indep"]:
            s = g.dropna(subset=[y])
            res.append(est(pf.feols(f"{y} ~ len10 | {fes}", s, vcov=v), y, "among granted (collider)", fe, s[y].mean()))
    r = pd.DataFrame(res)
    r.to_csv(out / "h2.csv", index=False)
    with pd.option_context("display.width", 200):
        print(r.round(4).to_string())
    figure(r, out)


def figure(r: pd.DataFrame, out: Path) -> None:
    """Renewal of the marginal grant (IV) against the average grant, by fee stage."""
    s = r[(r.design == "marginal grant renewal rate (IV)") & (r.fe == "+ firm")].reset_index(drop=True)
    fig, ax = plt.subplots(figsize=(4.2, 3))
    x = range(len(s))
    ax.plot(x, 100 * s["mean"], "o", mfc="white", mec="0.4", ms=6, label="average granted patent")
    ax.vlines(x, 100 * s.lo, 100 * s.hi, color="k", lw=1)
    ax.plot(x, 100 * s.coef, "o", color="k", ms=4, label="marginal grant (lenient examiner)")
    ax.set_xticks(list(x), ["4th-year fee", "8th-year fee", "12th-year fee"], fontsize=8)
    ax.set_xlim(-0.5, len(s) - 0.5)
    ax.set_ylabel("% alive after the fee", fontsize=8)
    ax.tick_params(labelsize=8)
    for sp in ("top", "right"):
        ax.spines[sp].set_visible(False)
    ax.legend(frameon=False, fontsize=7)
    fig.tight_layout()
    fig.savefig(out / "h2_marginal.png", dpi=150)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
