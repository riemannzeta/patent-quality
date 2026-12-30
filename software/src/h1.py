"""H1: is holder-specific value a large share of what outcomes measure?

Two outcomes, each a decision by the holder of record:
  renewal  paid the 4th-, 8th- or 12th-year fee (fee-stage decisions, decisions.parquet)
  suit     the holder sued on the patent that year (patent_years.parquet, 2002-2020)

Every outcome is first residualized on its cell (primary CPC subclass x grant year x stage,
or x calendar year for suits), in percentage points.

1. Holder effects. A holder's effect is its mean residual on patents it originated and
   still holds (spell 0), so it never uses a later sale. Split-half covariance across
   patents gives the signal variance; effects are shrunk toward zero (empirical Bayes) so
   that they can enter regressions without attenuation.
2. Pass-through. For decisions taken after a sale or merger, regress the residual on the
   buyer's effect and the seller's (leave-patent-out) effect. If holders cause the
   differences, the buyer's coefficient is 1 and the seller's 0. If holder effects only
   reflect the patents they hold, the patent carries its seller's effect and the buyer's
   coefficient is 0. Reported by lot: single-patent sales, lots of 2-99, lots of 100 or
   more and mergers (where the buyer picked a portfolio, not this patent).
3. Within-patent change (suits only; patent fixed effects): for patents observed under both
   their original holder and their first buyer, the change in mean residual against the
   two holders' effects.
4. Event study: suit rate by year relative to the first sale, against never-sold
   patents in the same cell, for NPE and operating-company buyers.

Usage: python src/h1.py WORK_DIR OUT_DIR [core|union|class_rule|text_rule]
"""

import sys
from pathlib import Path

import duckdb
import matplotlib
import numpy as np
import pandas as pd
import pyfixest as pf

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

MIN_N = 20  # stayer decisions (or patent-years) a holder needs to get an effect
LOTS = ["single", "lot 2-99", "lot 100-999", "lot 1000+", "merger"]


def load(work: Path):
    con = duckdb.connect()
    s = con.execute(f"""SELECT patent_id, core, class_rule, text_rule, true AS union, cpc_subclass, year(grant_date) AS gy,
                               year(filing_date) AS fy FROM '{work}/sample.parquet'
                               WHERE NOT coalesce(early, false)""").df()
    d = con.execute(f"SELECT * FROM '{work}/decisions.parquet'").df()
    py = con.execute(f"SELECT * FROM '{work}/patent_years.parquet'").df()
    tr = con.execute(f"SELECT * FROM '{work}/transfers.parquet'").df()
    sp = con.execute(f"SELECT patent_id, holder AS holder0 FROM '{work}/spells.parquet' WHERE spell = 0").df()
    return s, d, py, tr, sp


def residualize(df: pd.DataFrame, y: str, cell: list[str]) -> pd.Series:
    return df[y] - df.groupby(cell)[y].transform("mean")


def holder_effects(df: pd.DataFrame, label: str) -> tuple[pd.DataFrame, dict]:
    """Effects from spell-0 rows of non-individual holders: raw mean, split-half signal
    variance, and the empirical-Bayes shrunk effect."""
    st = df[(df.spell == 0) & ~df.holder.str.startswith("indiv:")].copy()
    st["half"] = pd.util.hash_pandas_object(st.patent_id, index=False) % 2
    g = st.groupby("holder").r.agg(["mean", "count", "sum", "var"])
    hv = st.groupby(["holder", "half"]).r.agg(["mean", "count"]).unstack("half")
    hv.columns = [f"{a}{b}" for a, b in hv.columns]
    hv = hv.dropna()
    hv = hv[(hv.count0 >= MIN_N // 2) & (hv.count1 >= MIN_N // 2)]
    wts = hv.count0 + hv.count1
    m0, m1 = np.average(hv.mean0, weights=wts), np.average(hv.mean1, weights=wts)
    cov = np.average((hv.mean0 - m0) * (hv.mean1 - m1), weights=wts)
    sig2 = max(cov, 0.0)
    noise = st.r.var()  # within-holder variance is close to the total for binary outcomes
    g = g[g["count"] >= MIN_N].copy()
    g["shrink"] = sig2 / (sig2 + noise / g["count"])
    g["theta"] = g["mean"] * g["shrink"]
    stats = {"outcome": label, "holders": len(g), "holders_split": len(hv),
             "sd_signal_pp": np.sqrt(sig2), "split_half_corr": np.corrcoef(hv.mean0, hv.mean1)[0, 1],
             "mean_y_pct": df.y.mean(), "rows_spell0": len(st)}
    return g, stats


def leave_out(df: pd.DataFrame) -> pd.DataFrame:
    """Seller effect leaving out the patent's own spell-0 rows."""
    st = df[(df.spell == 0)]
    own = st.groupby(["patent_id", "holder"]).r.agg(["sum", "count"]).reset_index()
    own = own.rename(columns={"holder": "holder0", "sum": "own_sum", "count": "own_n"})
    return own


def passthrough(df, g, stats, sp, tr, label, fe, date_col):
    sig2 = stats["sd_signal_pp"] ** 2
    noise = df.loc[df.spell == 0, "r"].var()
    mv = df[(df.spell >= 1) & df.spell_kind.isin(["sale", "merger"])].copy()
    mv = mv.merge(sp, on="patent_id", how="left")
    # lot and kind of the transfer that started the current spell
    mv = mv.merge(tr[["patent_id", "spell", "lot_n", "kind", "buyer_type", "seller_type", "rf_id"]],
                  on=["patent_id", "spell"], how="left")
    # buyer effect from all its holdings, leaving out the lot this patent came in
    allh = df[~df.holder.str.startswith("indiv:")].merge(
        tr[["patent_id", "spell", "rf_id"]], on=["patent_id", "spell"], how="left")
    allh["lot_id"] = allh.rf_id.fillna("orig")
    hs = allh.groupby("holder").r.agg(["sum", "count"])
    hl = allh.groupby(["holder", "lot_id"]).r.agg(["sum", "count"])
    key = pd.MultiIndex.from_arrays([mv.holder, mv.rf_id.fillna("orig")])
    n_all = hs["count"].reindex(mv.holder).values - hl["count"].reindex(key).fillna(0).values
    s_all = hs["sum"].reindex(mv.holder).values - hl["sum"].reindex(key).fillna(0).values
    raw_all = s_all / np.where(n_all > 0, n_all, np.nan)
    mv["theta_buyer_all"] = np.where(n_all >= MIN_N, raw_all * sig2 / (sig2 + noise / np.maximum(n_all, 1)), np.nan)
    mv["theta_buyer"] = mv.holder.map(g.theta)
    own = leave_out(df)
    mv = mv.merge(own, on=["patent_id", "holder0"], how="left").fillna({"own_sum": 0, "own_n": 0})
    gs = g.reindex(mv.holder0)
    n_lo = gs["count"].values - mv.own_n.values
    raw_lo = (gs["sum"].values - mv.own_sum.values) / np.where(n_lo > 0, n_lo, np.nan)
    mv["theta_seller"] = np.where(n_lo >= MIN_N, raw_lo * sig2 / (sig2 + noise / np.maximum(n_lo, 1)), np.nan)
    mv_all = mv.dropna(subset=["theta_buyer_all", "theta_seller"])
    mv = mv.dropna(subset=["theta_buyer", "theta_seller"])
    mv["lot"] = np.select([mv.kind == "merger", mv.lot_n >= 1000, mv.lot_n >= 100, mv.lot_n >= 2],
                          ["merger", "lot 1000+", "lot 100-999", "lot 2-99"], "single")
    mv["since"] = (pd.to_datetime(mv[date_col]) - pd.to_datetime(mv.spell_start)).dt.days / 365.25
    up = mv.theta_buyer > mv.theta_seller
    subs = ([("all", mv)] + [(k, mv[mv.lot == k]) for k in LOTS]
            + [("buyer above seller", mv[up]), ("buyer below seller", mv[~up]),
               ("2+ years after transfer", mv[mv.since >= 2]),
               ("buyer npe", mv[mv.buyer_type == "npe"]),
               ("buyer operating", mv[mv.buyer_type == "operating"])])
    rows = []
    d = mv_all
    for sub, dd in [("buyer effect from all holdings, leave lot out", d),
                    ("same, buyer npe", d[d.buyer_type == "npe"])]:
        if len(dd) >= 200:
            m = pf.feols(f"r ~ theta_buyer_all + theta_seller | {fe}", data=dd, vcov={"CRV1": "holder"})
            t = m.tidy()
            rows.append({"outcome": label, "sample": sub, "n": m._N, "buyers": dd.holder.nunique(),
                         **{f"{k}_{c}": t.loc[k2, col] for k, k2 in [("theta_buyer", "theta_buyer_all"),
                                                                     ("theta_seller", "theta_seller")]
                            for c, col in [("b", "Estimate"), ("lo", "2.5%"), ("hi", "97.5%")]}})
    for sub, d in subs:
        if len(d) < 200 or d.holder.nunique() < 20:
            continue
        m = pf.feols(f"r ~ theta_buyer + theta_seller | {fe}", data=d, vcov={"CRV1": "holder"})
        t = m.tidy()
        rows.append({"outcome": label, "sample": sub, "n": m._N, "buyers": d.holder.nunique(),
                     **{f"{k}_{c}": t.loc[k, col] for k in ["theta_buyer", "theta_seller"]
                        for c, col in [("b", "Estimate"), ("lo", "2.5%"), ("hi", "97.5%")]}})
    return pd.DataFrame(rows), mv


def within_patent(py: pd.DataFrame, mv: pd.DataFrame) -> pd.DataFrame:
    """Suits, patent fixed effects: change in a patent's mean residual from its original
    holder's years to its first buyer's years, against the two holders' effects. Holder
    effects predict 1 and -1; patent effects alone predict 0 and 0."""
    first = mv[mv.spell == 1].groupby("patent_id").agg(
        post=("r", "mean"), post_n=("r", "size"), theta_buyer=("theta_buyer", "first"),
        theta_seller=("theta_seller", "first"), lot=("lot", "first"), holder=("holder", "first"))
    pre = py[py.spell == 0].groupby("patent_id").agg(pre=("r", "mean"), pre_n=("r", "size"))
    j = first.join(pre, how="inner")
    j["dr"] = j.post - j.pre
    rows = []
    for sub, d in [("all", j)] + [(k, j[j.lot == k]) for k in LOTS]:
        if len(d) < 200:
            continue
        m = pf.feols("dr ~ theta_buyer + theta_seller", data=d.reset_index(),
                     vcov={"CRV1": "holder"})
        t = m.tidy()
        rows.append({"outcome": "suit_within_patent", "sample": sub, "n": m._N,
                     "buyers": d.holder.nunique(),
                     **{f"{k}_{c}": t.loc[k, col] for k in ["theta_buyer", "theta_seller"]
                        for c, col in [("b", "Estimate"), ("lo", "2.5%"), ("hi", "97.5%")]}})
    return pd.DataFrame(rows)


def event_study(py, tr, label):
    first = tr[tr.kind.isin(["sale", "merger"])].sort_values("transfer_dt").groupby("patent_id").first()
    d = py.merge(first[["transfer_dt", "buyer_type", "lot_n"]], left_on="patent_id",
                 right_index=True, how="left")
    d["k"] = d.yr - pd.to_datetime(d.transfer_dt).dt.year
    sold = d[d.k.between(-5, 5)]
    out = (sold.groupby(["buyer_type", "k"])
           .agg(rate=("y", "mean"), resid=("r", "mean"), n=("y", "size")).reset_index())
    out["outcome"] = label
    return out


def patent_signal(py: pd.DataFrame) -> float:
    """SD of a patent's own suit propensity under its original holder: covariance of the
    patent's mean residual in odd and even years."""
    st = py[py.spell == 0]
    h = st.groupby(["patent_id", st.yr % 2]).r.mean().unstack()
    h = h.dropna()
    c = np.cov(h[0], h[1])[0, 1]
    return float(np.sqrt(max(c, 0)))


def figure_passthrough(mvs: dict, out: Path) -> None:
    """Outcome after a transfer against the buyer's effect, in 20 quantile bins. The
    diagonal is full pass-through (the holder decides); the flat line is none."""
    fig, axes = plt.subplots(1, 2, figsize=(9, 4))
    for ax, (label, mv), unit in zip(axes, mvs.items(), ["fee paid, pp", "holder suit per year, pp"]):
        b = pd.qcut(mv.theta_buyer.rank(method="first"), 20)
        m = mv.groupby(b, observed=True)[["theta_buyer", "r"]].mean()
        lo, hi = m.values.min() * 1.1, m.values.max() * 1.1
        ax.plot([lo, hi], [lo, hi], color="0.6", lw=0.8)
        ax.axhline(0, color="0.6", lw=0.8, ls=":")
        ax.scatter(m.theta_buyer, m.r, s=14, color="k")
        ax.set_title(label, fontsize=10, loc="left")
        ax.set_xlabel(f"buyer's effect on its own patents ({unit})", fontsize=8)
        ax.set_ylabel(f"outcome after transfer, above cell mean ({unit})", fontsize=8)
        ax.text(hi, hi, "holder decides ", ha="right", va="top", fontsize=7, color="0.4")
        ax.text(hi, 0, "patent decides ", ha="right", va="bottom", fontsize=7, color="0.4")
        for sp_ in ("top", "right"):
            ax.spines[sp_].set_visible(False)
        ax.tick_params(labelsize=7)
    fig.tight_layout()
    fig.savefig(out / "h1_passthrough.png", dpi=160)


def figure_event(es: pd.DataFrame, out: Path) -> None:
    fig, ax = plt.subplots(figsize=(5.5, 3.5))
    for bt, ls in [("npe", "-"), ("operating", "--")]:
        e = es[es.buyer_type == bt].sort_values("k")
        ax.plot(e.k, e.resid, ls, color="k", lw=1.2, marker="o", ms=3)
        ax.text(e.k.iloc[-1] + 0.2, e.resid.iloc[-1], f"{bt} buyer", fontsize=7, va="center")
    ax.axvline(-0.5, color="0.7", lw=0.8)
    ax.axhline(0, color="0.7", lw=0.8, ls=":")
    ax.set_xlabel("years since first sale or merger", fontsize=8)
    ax.set_ylabel("holder suits per patent-year,\npp above cell mean", fontsize=8)
    for sp_ in ("top", "right"):
        ax.spines[sp_].set_visible(False)
    ax.tick_params(labelsize=7)
    fig.tight_layout()
    fig.savefig(out / "h1_event_study.png", dpi=160)


def describe(s: pd.DataFrame, tr: pd.DataFrame, d: pd.DataFrame, py: pd.DataFrame, out: Path) -> None:
    """Phase 1 output: who holds software patents, when they move and to whom."""
    t = tr[tr.kind.isin(["sale", "merger"])].copy()
    t["lot"] = np.select([t.kind == "merger", t.lot_n >= 1000, t.lot_n >= 100, t.lot_n >= 2],
                         ["merger", "lot 1000+", "lot 100-999", "lot 2-99"], "single")
    ever = t.groupby("patent_id").size().reindex(s.patent_id).notna()
    rows = [{"measure": "patents", "value": len(s)},
            {"measure": "share ever sold or merged by 2025 (%)", "value": 100 * ever.mean()},
            {"measure": "transfers", "value": len(t)},
            {"measure": "patents per transfer, median lot", "value": t.lot_n.median()}]
    for c in ["lot", "buyer_type", "seller_type"]:
        for k, v in (100 * t[c].value_counts(normalize=True)).items():
            rows.append({"measure": f"transfers by {c}: {k} (%)", "value": v})
    first = t.sort_values("transfer_dt").groupby("patent_id").first()
    for k, v in first.age.clip(upper=15).value_counts(normalize=True).sort_index().items():
        rows.append({"measure": f"first transfer at age {k} (% of first transfers)", "value": 100 * v})
    for k, v in (100 * py.groupby("yr").holder.apply(lambda h: h.str.startswith("indiv:").mean())).items():
        pass
    ht = py.htype.fillna("individual")
    for k, v in (100 * ht.value_counts(normalize=True)).items():
        rows.append({"measure": f"patent-years held by {k} (%)", "value": v})
    top = (t[t.buyer_type == "npe"].groupby("buyer").size().sort_values(ascending=False).head(15))
    for k, v in top.items():
        rows.append({"measure": f"top npe buyer: {k}", "value": v})
    pd.DataFrame(rows).to_csv(out / "phase1_descriptives.csv", index=False)


def main(work: Path, out: Path, sample: str = "core") -> None:
    out.mkdir(parents=True, exist_ok=True)
    s, d, py, tr, sp = load(work)
    core = set(s.patent_id[s[sample]])
    d = d[d.patent_id.isin(core)].merge(s, on="patent_id")
    py = py[py.patent_id.isin(core)].merge(s, on="patent_id")
    tr = tr[tr.patent_id.isin(core)]

    d["y"] = d.paid.astype(float) * 100
    d["cell"] = d.cpc_subclass + "_" + d.gy.astype(str) + "_" + d.stage.astype(str)
    d["r"] = residualize(d, "y", ["cell"])
    py["y"] = py.suit_holder.astype(float) * 100
    py["cell_t"] = py.cpc_subclass + "_" + py.gy.astype(str) + "_" + py.yr.astype(str)
    py["r"] = residualize(py, "y", ["cell_t"])

    effs, stats, pts, mvs = {}, [], [], {}
    py["mid_dt"] = pd.to_datetime(py.yr.astype(str) + "-07-01")
    for label, df, fe, dc in [("renewal", d, "stage", "due_dt"), ("suit", py, "yr", "mid_dt")]:
        g, st = holder_effects(df, label)
        effs[label] = g
        stats.append(st)
        pt, mv = passthrough(df, g, st, sp, tr, label, fe, dc)
        mvs[label] = mv
        pts.append(pt)
        mv.to_parquet(work / f"h1_movers_{label}.parquet")
    stats = pd.DataFrame(stats)
    pts.append(within_patent(py, mvs["suit"]))
    stats.loc[stats.outcome == "suit", "sd_patent_signal_pp"] = patent_signal(py)
    figure_passthrough(mvs, out)
    describe(s[s[sample]], tr, d, py, out)
    stats.to_csv(out / "h1_holder_effects.csv", index=False)
    pts = pd.concat(pts)
    pts.to_csv(out / "h1_passthrough.csv", index=False)
    es = event_study(py, tr, "suit")
    es.to_csv(out / "h1_event_study.csv", index=False)
    figure_event(es, out)
    print(stats.to_string())
    print(pts.to_string())


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), *sys.argv[3:4])
