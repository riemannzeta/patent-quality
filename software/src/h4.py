"""H4: do eBay, IPR, Octane and TC Heartland move NPE-held patents more than patents held
by operating companies? Difference-in-differences by ruling (design and decision rule in
README.md, written before this ran).

Treatment: the holder of record one year before the ruling was an NPE (control: an
operating company). Fixing type before the ruling keeps ruling-induced sales out of the
treatment. Patents granted after that reference date are dropped.

  suits    patent x calendar year, four years either side, from the year after grant to
           20 years from filing, whether or not the patent lapsed (intent to treat).
           suit = any complaint names the patent; suit_holder = the holder of record is
           a plaintiff. Patent effects + CPC subclass x grant year x year cells.
  renewal  fee decisions due in the window (previous fee paid), holder-at-reference
           effects + subclass x grant year x stage cells + stage x due year.
  Octane   adds NPE x post x low Q (bottom tercile of the Q index), low Q x post and
           Alice vulnerability x post.
  TC Heartland  also the share of suits filed in E.D. Texas by holder type.

Event studies interact NPE with each year (base: the year before post). Leads are tested
jointly (Wald, clustered by holder at reference).

Writes OUT/h4.csv, OUT/h4_event.csv, OUT/h4_pretrend.csv, OUT/h4_edtx.csv, OUT/h4_counts.csv,
OUT/h4_event.png.

Usage: python src/h4.py WORK_DIR OUT_DIR
"""

import sys
from pathlib import Path

import duckdb
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd
import pyfixest as pf
from scipy import stats

RULINGS = {  # name: (date, first post year)
    "eBay": ("2006-05-15", 2006),
    "IPR": ("2012-09-16", 2013),
    "Octane": ("2014-04-29", 2014),
    "TC Heartland": ("2017-05-22", 2017),
}


def tidy(m, outcome, ruling, prefix):
    t = m.tidy()
    t = t[t.index.str.startswith(prefix)]
    return [{"ruling": ruling, "outcome": outcome, "term": k, "coef": r.Estimate, "se": r["Std. Error"],
             "lo": r["2.5%"], "hi": r["97.5%"], "p": r["Pr(>|t|)"], "n": m._N} for k, r in t.iterrows()]


def wald(m, terms):
    b = m.coef()[terms].to_numpy()
    v = pd.DataFrame(m._vcov, index=m.coef().index, columns=m.coef().index).loc[terms, terms].to_numpy()
    w = float(b @ np.linalg.solve(v, b))
    return w, len(terms), 1 - stats.chi2.cdf(w, len(terms))


def ref_types(con, work, ref):
    """Holder of record and its type on the reference date, per sample patent."""
    return con.execute(f"""
        WITH p AS (SELECT patent_id, DATE '{ref}' AS ref_dt FROM '{work}/sample.parquet'
                   WHERE (core OR core_early) AND grant_date <= DATE '{ref}')
        SELECT p.patent_id, sp.holder AS ref_holder, ht.htype AS ref_type
        FROM p ASOF LEFT JOIN '{work}/spells.parquet' sp
          ON sp.patent_id = p.patent_id AND sp.start_dt <= p.ref_dt
        LEFT JOIN '{work}/holder_types.parquet' ht ON ht.holder = sp.holder AND ht.yr = year(p.ref_dt)
    """).df()


def main(work: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    s = con.execute(f"""SELECT patent_id, cpc_subclass, year(grant_date) AS gy, year(filing_date) AS fy,
                               core, core_early FROM '{work}/sample.parquet'""").df()
    q = con.execute(f"SELECT patent_id, q FROM '{work}/q_index.parquet'").df()
    al = con.execute(f"SELECT patent_id, alice_p FROM '{work}/alice_scores.parquet'").df()
    sy = con.execute(f"""SELECT patent_id, year(date_filed) AS yr, true AS suit,
                                bool_or(holder_plaintiff) AS suit_holder
                         FROM '{work}/suits_h.parquet' GROUP BY 1, 2""").df()
    dec = con.execute(f"""SELECT patent_id, stage, due_dt, year(due_dt) AS due_y, paid
                          FROM '{work}/decisions.parquet'""").df()
    res, ev, pre, counts = [], [], [], []
    for name, (date, p0) in RULINGS.items():
        d0 = pd.Timestamp(date)
        ref = (d0 - pd.DateOffset(years=1)).date()
        rt = ref_types(con, work, ref)
        rt = rt[rt.ref_type.isin(["npe", "operating"])].merge(s, on="patent_id")
        if name != "eBay":
            rt = rt[rt.core]
        rt["npe"] = (rt.ref_type == "npe").astype(float)
        yrs = range(p0 - 4, p0 + 4)
        py = rt.merge(pd.DataFrame({"yr": list(yrs)}), how="cross")
        py = py[(py.yr > py.gy) & (py.yr < py.fy + 20)]
        py = py.merge(sy, on=["patent_id", "yr"], how="left")
        for o in ("suit", "suit_holder"):
            py[o] = 100 * py[o].fillna(False).astype(float)
        py["post"] = (py.yr >= p0).astype(float)
        py["tx"] = py.npe * py.post
        py["cell"] = py.cpc_subclass + "_" + py.gy.astype(str) + "_" + py.yr.astype(str)
        for y in yrs:
            if y != p0 - 1:
                py[f"ev_{y}"] = py.npe * (py.yr == y)
        evt = [f"ev_{y}" for y in yrs if y != p0 - 1]
        leads = [f"ev_{y}" for y in yrs if y < p0 - 1]
        v = {"CRV1": "ref_holder"}
        counts.append({"ruling": name, "patents": py.patent_id.nunique(),
                       "npe_patents": py[py.npe == 1].patent_id.nunique(),
                       "npe_holders": py[py.npe == 1].ref_holder.nunique(), "patent_years": len(py),
                       "suit_rate_npe_pre": py[(py.npe == 1) & (py.post == 0)].suit.mean(),
                       "suit_rate_op_pre": py[(py.npe == 0) & (py.post == 0)].suit.mean()})
        for o in ("suit", "suit_holder"):
            m = pf.feols(f"{o} ~ tx | patent_id + cell", py, vcov=v)
            res += tidy(m, o, name, "tx")
            # robustness (added after the first run): drop the year before the ruling, the
            # event-study base, in case it was a peak
            m = pf.feols(f"{o} ~ tx | patent_id + cell", py[py.yr != p0 - 1], vcov=v)
            res += [{**x, "outcome": o + " (year before dropped)"} for x in tidy(m, o, name, "tx")]
            m = pf.feols(f"{o} ~ {' + '.join(evt)} | patent_id + cell", py, vcov=v)
            ev += [{**r, "year": int(r["term"][3:])} for r in tidy(m, o, name, "ev_")]
            w, k, p = wald(m, leads)
            pre.append({"ruling": name, "outcome": o, "wald": w, "df": k, "p": p})
        if name == "Octane":
            o = py.merge(q, on="patent_id").merge(al, on="patent_id")
            o["low"] = (o.q <= o.q.quantile(1 / 3)).astype(float)
            o["tx_low"] = o.tx * o.low
            o["post_low"] = o.post * o.low
            o["post_alice"] = o.post * (o.alice_p - o.alice_p.mean()) / o.alice_p.std()
            for oc in ("suit", "suit_holder"):
                m = pf.feols(f"{oc} ~ tx + tx_low + post_low + post_alice | patent_id + cell", o, vcov=v)
                res += [{**r, "outcome": oc + " (low-Q triple)"} for r in tidy(m, oc, name, "tx")]
                res += [{**r, "outcome": oc + " (low-Q triple)"} for r in tidy(m, oc, name, "post_alice")]
        # renewal
        dd = dec[(dec.due_dt >= d0 - pd.DateOffset(years=4)) & (dec.due_dt < d0 + pd.DateOffset(years=4))]
        dd = dd.merge(rt[["patent_id", "ref_holder", "npe", "cpc_subclass", "gy"]], on="patent_id")
        dd["paid"] = 100 * dd.paid.astype(float)
        dd["tx"] = dd.npe * (dd.due_dt >= d0)
        dd["sgs"] = dd.cpc_subclass + "_" + dd.gy.astype(str) + "_" + dd.stage.astype(str)
        dd["sdy"] = dd.stage.astype(str) + "_" + dd.due_y.astype(str)
        if dd.npe.sum() > 0:
            m = pf.feols("paid ~ tx | ref_holder + sgs + sdy", dd, vcov={"CRV1": "ref_holder"})
            res += tidy(m, "renewal", name, "tx")
            counts[-1].update({"decisions": len(dd), "npe_decisions": int(dd.npe.sum()),
                               "paid_rate_npe_pre": dd[(dd.npe == 1) & (dd.tx == 0)].paid.mean()})
    # TC Heartland: where suits are filed, by the plaintiff-holder's type
    ed = con.execute(f"""
        SELECT year(s.date_filed) AS yr, ht.htype, count(*) AS suits,
               avg((lower(s.district_id) IN ('txed', 'texed', 'tx-e', 'ed tex'))::INT) AS edtx_share,
               avg((lower(s.district_id) IN ('ded'))::INT) AS ddel_share
        FROM '{work}/suits_h.parquet' s
        LEFT JOIN '{work}/holder_types.parquet' ht ON ht.holder = s.holder AND ht.yr = year(s.date_filed)
        WHERE s.holder_plaintiff AND year(s.date_filed) BETWEEN 2010 AND 2020
        GROUP BY 1, 2 ORDER BY 2, 1
    """).df()
    ed.to_csv(out / "h4_edtx.csv", index=False)
    r, e, pt, c = pd.DataFrame(res), pd.DataFrame(ev), pd.DataFrame(pre), pd.DataFrame(counts)
    r.to_csv(out / "h4.csv", index=False)
    e.to_csv(out / "h4_event.csv", index=False)
    pt.to_csv(out / "h4_pretrend.csv", index=False)
    c.to_csv(out / "h4_counts.csv", index=False)
    with pd.option_context("display.width", 220, "display.max_columns", 20):
        print(c.round(3).to_string())
        print(r.round(4).to_string())
        print(pt.round(3).to_string())
        print(ed[ed.htype.isin(["npe", "operating"])].round(3).to_string())

    fig, axs = plt.subplots(1, 4, figsize=(12, 3.0), sharey=True)
    for ax, name in zip(axs, RULINGS):
        p0 = RULINGS[name][1]
        x = e[(e.ruling == name) & (e.outcome == "suit")]
        x = pd.concat([x, pd.DataFrame([{"year": p0 - 1, "coef": 0, "lo": 0, "hi": 0}])]).sort_values("year")
        ax.axhline(0, color="0.7", lw=0.6)
        ax.axvline(p0 - 0.5, color="0.5", lw=0.6, ls=":")
        ax.vlines(x.year, x.lo, x.hi, color="0.6", lw=1)
        ax.plot(x.year, x.coef, "o", color="k", ms=3)
        ax.set_title(name, fontsize=9, loc="left")
        ax.tick_params(labelsize=8)
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
    axs[0].set_ylabel("NPE minus operating, suit pp per patent-year", fontsize=8)
    fig.tight_layout()
    fig.savefig(out / "h4_event.png", dpi=150)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
