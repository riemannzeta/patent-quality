"""Side check: does renewal peak at an interior claim breadth, or is broader always better?

Phase 3 entered first-claim length linearly in log words. The model value ≈ P(valid) ×
scope predicts a turn at the broad end, at least where breadth escaped examination. This
script fits renewal on deciles of first-claim length and on a quadratic in it, within
holder × grant year, at each fee stage. README "Side check: is there an optimal claim
breadth?" states the decision rule.

  A  breadth alone
  B  + leniency, narrowing, independent claims (governs)
  C  B + examiner fixed effects

Coefficients are pp of fee paid relative to decile 10 (the longest, narrowest claims), or
per SD of log words for the quadratic. 95% intervals clustered by holder.

Writes OUT/optimum_deciles.csv, optimum_quadratic.csv, optimum_verdict.csv, optimum.png.

Usage: python src/optimum.py WORK_DIR OUT_DIR
"""

import sys
from pathlib import Path

import duckdb
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pyfixest as pf
from scipy.stats import spearmanr

STAGES = {1: "4th-year fee", 2: "8th-year fee", 3: "12th-year fee"}
CTRL = ["leniency_z", "narrowing_z", "n_indep_z"]
DEC = [f"d{k}" for k in range(1, 10)]


def load(work: Path) -> pd.DataFrame:
    d = duckdb.connect().execute(f"""
        SELECT d.patent_id, d.stage, d.paid, d.holder, d.due_dt, f.* EXCLUDE (patent_id)
        FROM '{work}/decisions.parquet' d JOIN '{work}/features.parquet' f USING (patent_id)
        WHERE d.due_dt <= TIMESTAMP '2026-04-19' AND f.first_words > 0
    """).df()
    d["paid"] = 100 * d.paid.astype(float)
    d["lw"] = np.log(d.first_words)
    # deciles over patents, not decisions, so the cut points do not depend on survival
    p = d.drop_duplicates("patent_id")
    cuts = np.quantile(p.lw, np.linspace(0, 1, 11)[1:-1])
    d["dec"] = 1 + np.searchsorted(cuts, d.lw, side="right")
    for k in range(1, 10):
        d[f"d{k}"] = (d.dec == k).astype(float)
    d["entity"] = d.entity_type.fillna("?")
    d["hg"] = d.holder + "_" + d.gy.astype(str)
    d["sg"] = d.cpc_subclass + "_" + d.gy.astype(str)
    d["examiner"] = d.examiner.fillna("none").astype(str)
    for c in ["lw", "leniency", "narrowing", "n_indep"]:
        d[c + "_z"] = (d[c] - p[c].mean()) / p[c].std()
    p = d.drop_duplicates("patent_id")
    d["lw_z2"] = d.lw_z ** 2
    d["lw_x_len"] = d.lw_z * d.leniency_z
    return d, p


def fit(d, rhs, spec):
    fe = "hg + sg + entity" + (" + examiner" if spec == "C" else "")
    x = rhs + (CTRL if spec in "BC" else [])
    cols = ["paid", "hg", "sg", "entity", "examiner", "holder"] + x
    s = d.dropna(subset=cols)
    return pf.feols(f"paid ~ {' + '.join(x)} | {fe}", data=s[cols], vcov={"CRV1": "holder"})


def lin(m, w: dict) -> tuple[float, float]:
    """Estimate and SE of a linear combination of coefficients."""
    b, V = m.coef(), pd.DataFrame(m._vcov, index=m.coef().index, columns=m.coef().index)
    k = list(w)
    a = np.array([w[i] for i in k])
    return float(a @ b[k].values), float(np.sqrt(a @ V.loc[k, k].values @ a))


def main(work: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    d, p = load(work)
    d = d.dropna(subset=CTRL)  # every spec runs on the rows that have all controls
    med = p.groupby("dec").first_words.median()
    lo10, hi90 = np.quantile((p.lw - p.lw.mean()) / p.lw.std(), [0.1, 0.9])
    print(f"decisions {len(d):,}; patents {d.patent_id.nunique():,}; "
          f"median words by decile {med.round().astype(int).tolist()}")
    dec_rows, quad_rows, verdict = [], [], []
    for st, name in STAGES.items():
        s = d[d.stage == st]
        for spec in "ABC":
            m = fit(s, DEC, spec)
            t = m.tidy()
            row = {k: t.loc[k, "Estimate"] for k in DEC}
            for k in range(1, 11):
                e = t.loc[f"d{k}"] if k < 10 else None
                dec_rows.append({"stage": name, "spec": spec, "decile": k, "median_words": med[k],
                                 "pp_vs_d10": 0.0 if e is None else e.Estimate,
                                 "lo": 0.0 if e is None else e["2.5%"], "hi": 0.0 if e is None else e["97.5%"],
                                 "n": m._N, "base": s.paid.mean()})
            # decile 1 against the best decile, and the shape of the profile
            coefs = [row[f"d{k}"] for k in range(1, 10)] + [0.0]
            best = int(np.argmax(coefs)) + 1
            w = {"d1": 1.0}
            if best < 10:
                w[f"d{best}"] = -1.0
            g, gse = lin(m, w) if best != 1 else (0.0, 0.0)
            beats = [k for k in range(2, 11)
                     if (lambda e, se: e - 1.96 * se > 0)(*lin(m, {f"d{k}": 1.0, "d1": -1.0} if k < 10 else {"d1": -1.0}))]
            rho = spearmanr(range(1, 11), coefs).statistic
            mq = fit(s, ["lw_z", "lw_z2"], spec)
            tq = mq.tidy()
            b1, b2 = tq.loc["lw_z", "Estimate"], tq.loc["lw_z2", "Estimate"]
            V = pd.DataFrame(mq._vcov, index=mq.coef().index, columns=mq.coef().index).loc[["lw_z", "lw_z2"], ["lw_z", "lw_z2"]].values
            vx = -b1 / (2 * b2)
            grad = np.array([-1 / (2 * b2), b1 / (2 * b2 ** 2)])
            vse = float(np.sqrt(grad @ V @ grad))
            quad_rows.append({"stage": name, "spec": spec, "b1": b1, "b2": b2,
                              "b2_lo": tq.loc["lw_z2", "2.5%"], "b2_hi": tq.loc["lw_z2", "97.5%"],
                              "vertex_z": vx, "vertex_lo": vx - 1.96 * vse, "vertex_hi": vx + 1.96 * vse,
                              "vertex_words": float(np.exp(p.lw.mean() + vx * p.lw.std())), "n": mq._N})
            interior = (tq.loc["lw_z2", "97.5%"] < 0) and (lo10 <= vx <= hi90) and best != 1 and (g + 1.96 * gse < 0)
            broader = (not beats) and rho <= -0.8
            verdict.append({"stage": name, "spec": spec, "best_decile": best, "d1_minus_best": g,
                            "lo": g - 1.96 * gse, "hi": g + 1.96 * gse, "deciles_beating_d1": ",".join(map(str, beats)),
                            "spearman": rho, "verdict": "INTERIOR OPTIMUM" if interior else
                            "BROADER IS BETTER" if broader else "UNCLEAR"})
        print(name, "done", flush=True)
    s = d[d.stage == 3]
    mi = fit(s, ["lw_z", "lw_x_len"], "B")
    ti = mi.tidy()
    quad_rows.append({"stage": STAGES[3], "spec": "B, words x leniency", "b1": ti.loc["lw_z", "Estimate"],
                      "b2": ti.loc["lw_x_len", "Estimate"], "b2_lo": ti.loc["lw_x_len", "2.5%"],
                      "b2_hi": ti.loc["lw_x_len", "97.5%"], "n": mi._N})
    dr, qr, vr = pd.DataFrame(dec_rows), pd.DataFrame(quad_rows), pd.DataFrame(verdict)
    dr.to_csv(out / "optimum_deciles.csv", index=False)
    qr.to_csv(out / "optimum_quadratic.csv", index=False)
    vr.to_csv(out / "optimum_verdict.csv", index=False)
    with pd.option_context("display.width", 220):
        print(dr[dr.spec == "B"].round(2).to_string())
        print(qr.round(3).to_string())
        print(vr.round(3).to_string())

    fig, axes = plt.subplots(1, 3, figsize=(11, 3.4), sharey=False)
    for ax, (st, name) in zip(axes, STAGES.items()):
        for spec, c, off in [("A", "0.65", -0.012), ("B", "#1f5f55", 0.0), ("C", "#9a4a1c", 0.012)]:
            r = dr[(dr.stage == name) & (dr.spec == spec)]
            x = np.log(r.median_words) * (1 + off)
            ax.errorbar(x, r.pp_vs_d10, yerr=[r.pp_vs_d10 - r.lo, r.hi - r.pp_vs_d10], fmt="o-", ms=3,
                        lw=1, color=c, capsize=0, label={"A": "length only", "B": "+ leniency etc.",
                                                          "C": "+ examiner FE"}[spec])
        ax.axhline(0, color="0.8", lw=0.8)
        ticks = [60, 100, 150, 250, 400]
        ax.set_xticks(np.log(ticks), ticks)
        ax.set_title(f"{name} (base {d[d.stage == st].paid.mean():.0f}%)", fontsize=10)
        ax.set_xlabel("words in first independent claim (median of decile)", fontsize=8)
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
    axes[0].set_ylabel("pp paid vs longest decile")
    axes[0].legend(frameon=False, fontsize=8)
    fig.tight_layout()
    fig.savefig(out / "optimum.png", dpi=150)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
