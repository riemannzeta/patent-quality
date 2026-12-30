"""H3: did Alice (June 19, 2014) lower the value of the software patents it made
vulnerable? Difference-in-differences on core patents granted before Alice, by their
Alice vulnerability score (alice.py, standardized).

  renewal  fee decisions (all stages): paid ~ vulnerability x due after Alice, with
           holder x stage effects, CPC subclass x grant year x stage cells and
           stage x due-year effects. Event study: vulnerability x due year (2013 = 0).
  suits    patent-years 2008-2020: holder suit ~ vulnerability x (year >= 2015), with
           patent effects and subclass x year cells. Event study by year (2013 = 0).
  sales    patent-years: first-or-later sale (not merger) in the year, same design.

The renewal model compares patents of one holder at the same stage, so it asks whether
holders let vulnerable patents go faster after Alice than their other patents.
If vulnerable patents renew at the same rate after Alice, renewal does not price validity
(the refutation the plan names).

Writes OUT/h3.csv and OUT/h3_event.csv, OUT/h3_event.png.

Usage: python src/h3.py WORK_DIR OUT_DIR
"""

import sys
from pathlib import Path

import duckdb
import matplotlib.pyplot as plt
from matplotlib.ticker import MaxNLocator
import pandas as pd
import pyfixest as pf

ALICE = "2014-06-19"


def tidy(m, outcome, term_filter="vx"):
    t = m.tidy()
    t = t[t.index.str.contains(term_filter, regex=False)]
    return [{"outcome": outcome, "term": k, "coef": r.Estimate, "se": r["Std. Error"], "lo": r["2.5%"],
             "hi": r["97.5%"], "n": m._N} for k, r in t.iterrows()]


def main(work: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    sc = f"'{work}/alice_scores.parquet'"
    d = con.execute(f"""
        SELECT d.patent_id, d.stage, d.paid, d.holder, d.htype, d.due_dt, year(d.due_dt) AS due_y,
               s.cpc_subclass, year(s.grant_date) AS gy, a.alice_p
        FROM '{work}/decisions.parquet' d JOIN {sc} a USING (patent_id)
        JOIN '{work}/sample.parquet' s USING (patent_id)
        WHERE d.due_dt <= TIMESTAMP '2026-04-19'
    """).df()
    z = lambda x: (x - x.mean()) / x.std()
    d["v"] = z(d.alice_p)
    d["paid"] = 100 * d.paid.astype(float)
    d["post"] = (d.due_dt >= ALICE).astype(float)
    d["vx"] = d.v * d.post
    d["hs"] = d.holder + "_" + d.stage.astype(str)
    d["sgs"] = d.cpc_subclass + "_" + d.gy.astype(str) + "_" + d.stage.astype(str)
    d["sy"] = d.stage.astype(str) + "_" + d.due_y.astype(str)
    res = []
    v = {"CRV1": "holder"}
    res += tidy(pf.feols("paid ~ v + vx | hs + sgs + sy", d, vcov=v), "renewal (pp)")
    for st in (1, 2, 3):
        s = d[d.stage == st]
        res += tidy(pf.feols("paid ~ v + vx | hs + sgs + sy", s, vcov=v), f"renewal stage {st} (pp)")
    for ht in ("operating", "npe"):
        s = d[d.htype == ht]
        res += tidy(pf.feols("paid ~ v + vx | hs + sgs + sy", s, vcov=v), f"renewal, {ht} holders (pp)")
    ev = []
    for y in range(2008, 2027):
        if y != 2013:
            d[f"vx_{y}"] = d.v * (d.due_y == y)
    terms = [c for c in d.columns if c.startswith("vx_")]
    m = pf.feols(f"paid ~ v + {' + '.join(terms)} | hs + sgs + sy", d[d.due_y >= 2008], vcov=v)
    ev += [{**r, "year": int(r["term"][3:])} for r in tidy(m, "renewal (pp)", "vx_")]

    py = con.execute(f"""
        WITH sales AS (SELECT patent_id, year(transfer_dt) AS yr, true AS sale
                       FROM '{work}/transfers.parquet' WHERE kind <> 'merger' GROUP BY ALL)
        SELECT p.patent_id, p.yr, p.holder, p.suit_holder, coalesce(sa.sale, false) AS sale,
               s.cpc_subclass, a.alice_p
        FROM '{work}/patent_years.parquet' p JOIN {sc} a USING (patent_id)
        JOIN '{work}/sample.parquet' s USING (patent_id)
        LEFT JOIN sales sa USING (patent_id, yr)
        WHERE p.yr BETWEEN 2008 AND 2020
    """).df()
    py["v"] = z(py.alice_p)
    py["post"] = (py.yr >= 2015).astype(float)
    py["vx"] = py.v * py.post
    py["sy"] = py.cpc_subclass + "_" + py.yr.astype(str)
    for y in range(2008, 2021):
        if y != 2013:
            py[f"vx_{y}"] = py.v * (py.yr == y)
    terms = [c for c in py.columns if c.startswith("vx_")]
    vp = {"CRV1": "patent_id"}
    for o in ("suit_holder", "sale"):
        py[o] = 100 * py[o].astype(float)
        res += tidy(pf.feols(f"{o} ~ vx | patent_id + sy", py, vcov=vp), f"{o} (pp per patent-year)")
        m = pf.feols(f"{o} ~ {' + '.join(terms)} | patent_id + sy", py, vcov=vp)
        ev += [{**r, "year": int(r["term"][3:])} for r in tidy(m, f"{o} (pp per patent-year)", "vx_")]
    r = pd.DataFrame(res)
    r.to_csv(out / "h3.csv", index=False)
    e = pd.DataFrame(ev)
    e.to_csv(out / "h3_event.csv", index=False)
    desc = {"decisions": len(d), "patents": d.patent_id.nunique(), "patent_years": len(py),
            "mean_paid": d.paid.mean(), "suit_rate": py.suit_holder.mean(), "sale_rate": py.sale.mean()}
    pd.Series(desc).to_csv(out / "h3_descriptives.csv", header=["value"])
    with pd.option_context("display.width", 200):
        print(pd.Series(desc).to_string())
        print(r.round(4).to_string())

    fig, axs = plt.subplots(1, 3, figsize=(11, 3.2))
    for ax, (o, t) in zip(axs, [("renewal (pp)", "Fee paid"), ("suit_holder (pp per patent-year)", "Holder suit"),
                                ("sale (pp per patent-year)", "Sale")]):
        s = e[e.outcome == o].sort_values("year")
        s = pd.concat([s, pd.DataFrame([{"year": 2013, "coef": 0, "lo": 0, "hi": 0}])]).sort_values("year")
        ax.axhline(0, color="0.7", lw=0.6)
        ax.axvline(2014.46, color="0.5", lw=0.6, ls=":")
        ax.vlines(s.year, s.lo, s.hi, color="0.6", lw=1)
        ax.plot(s.year, s.coef, "o", color="k", ms=3)
        ax.set_title(t, fontsize=9, loc="left")
        ax.tick_params(labelsize=8)
        ax.xaxis.set_major_locator(MaxNLocator(integer=True))
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
    axs[0].set_ylabel("pp per SD of vulnerability", fontsize=8)
    fig.text(0.5, 0.01, "Year the fee falls due (left) or patent-year; dotted line: Alice", ha="center", fontsize=8)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    fig.savefig(out / "h3_event.png", dpi=150)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
