"""H6: do financing constraints move patents to better-funded enforcers? (Design and
decision rule in README.md, written before this ran.)

At-risk set: core patent-years while the original holder still holds the patent, from
the year after grant until the first change of holder, lapse, 20 years from filing or
2020. A first transfer to one of the holder's own secured lenders ends the spell without
counting as a sale (foreclosure is not a market sale).

  sold         first sale or merger out of the original holder in t (100 = yes)
  sold_<kind>  the same, by kind of buyer (acquisition, purchase, non-practicing)
  suit         the original holder sues on the patent in t
  small        entity status at filing (PatEx) small or micro; fixed before any outcome
  pledged      the holder had an unreleased security interest on any of its patents at
               the end of t - 1
  crisis       t in 2008-2009

Controls: Q index (and a missing flag), log holder size (patents originated
before t), CPC subclass x grant year x year cells (which fix patent age). Pledge models add holder effects.

After the sale: suit rate on patents first sold 2004-2016, four years either side of the
sale, by whether the seller was constrained (small, or pledged at the end of the year
before the sale). This conditions on sale, so it is descriptive.

Writes OUT/h6.csv, OUT/h6_buyers.csv, OUT/h6_postsale.csv, OUT/h6_counts.csv.

Usage: python src/h6.py WORK_DIR OUT_DIR
"""

import gc
import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import pyfixest as pf


def load(work: Path) -> pd.DataFrame:
    con = duckdb.connect()
    w = lambda f: f"'{work / f}'"
    con.execute(f"""
        CREATE TABLE lenders AS
        SELECT DISTINCT or_holder AS holder, ee_holder AS lender FROM {w('events.parquet')}
        WHERE kind = 'security' AND or_holder IS NOT NULL AND ee_holder IS NOT NULL
    """)
    # holder-level pledge status at each year end
    con.execute(f"""
        CREATE TABLE hp AS
        WITH y AS (SELECT range::INT AS yr FROM range(2001, 2021))
        SELECT DISTINCT p.pledgor AS holder, y.yr + 1 AS yr
        FROM {w('pledges.parquet')} p, y
        WHERE p.pledge_dt <= make_date(y.yr, 12, 31)
          AND coalesce(p.release_dt, DATE '2100-01-01') > make_date(y.yr, 12, 31)
    """)
    return con.execute(f"""
        WITH s AS (SELECT patent_id, application_id, cpc_subclass, year(grant_date) AS gy, year(filing_date) AS fy
                   FROM {w('sample.parquet')} WHERE core),
        h0 AS (SELECT patent_id, holder FROM {w('spells.parquet')} WHERE spell = 0),
        t1 AS (SELECT t.patent_id, year(t.transfer_dt) AS t_yr, t.kind, t.buyer_kind, t.buyer,
                      l.lender IS NOT NULL AS to_lender
               FROM {w('transfers.parquet')} t
               JOIN h0 USING (patent_id)
               LEFT JOIN lenders l ON l.holder = h0.holder AND l.lender = t.buyer
               WHERE t.spell = 1),
        lp AS (SELECT patent_id, year(lapse_dt) AS l_yr FROM {w('lapse.parquet')}),
        ent AS (SELECT patent_id, any_value(entity_type) AS entity FROM {w('apps.parquet')}
                WHERE granted GROUP BY 1),
        y AS (SELECT range::INT AS yr FROM range(2002, 2021)),
        sy AS (SELECT patent_id, year(date_filed) AS yr, true AS suit FROM {w('suits_h.parquet')}
               WHERE holder_plaintiff GROUP BY 1, 2)
        SELECT s.patent_id, y.yr, s.cpc_subclass, s.gy, s.fy, h0.holder,
               ent.entity, t1.t_yr, t1.kind, t1.buyer_kind, t1.to_lender,
               (t1.t_yr = y.yr AND t1.kind IN ('sale', 'merger') AND NOT t1.to_lender) AS sold,
               hp.holder IS NOT NULL AS pledged,
               coalesce(sy.suit, false) AS suit,
               coalesce(ht.orig_n, 0) AS orig_n, ht.htype, q.q
        FROM s JOIN h0 USING (patent_id) CROSS JOIN y
        LEFT JOIN t1 USING (patent_id)
        LEFT JOIN lp USING (patent_id)
        LEFT JOIN ent USING (patent_id)
        LEFT JOIN hp ON hp.holder = h0.holder AND hp.yr = y.yr
        LEFT JOIN sy ON sy.patent_id = s.patent_id AND sy.yr = y.yr
        LEFT JOIN {w('holder_types.parquet')} ht ON ht.holder = h0.holder AND ht.yr = y.yr
        LEFT JOIN {w('q_index.parquet')} q ON q.patent_id = s.patent_id
        WHERE y.yr > s.gy AND y.yr < s.fy + 20
          AND (t1.t_yr IS NULL OR y.yr <= t1.t_yr)
          AND (lp.l_yr IS NULL OR y.yr <= lp.l_yr)
    """).df()


def tidy(m, outcome, spec, terms):
    t = m.tidy()
    return [{"outcome": outcome, "spec": spec, "term": k, "coef": r.Estimate, "se": r["Std. Error"],
             "lo": r["2.5%"], "hi": r["97.5%"], "n": m._N} for k, r in t.iterrows() if k in terms]


def main(work: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    d = load(work)
    d = d[d.htype.isin(["operating", "npe"]) | d.holder.str.startswith("indiv:")]
    d["small"] = d.entity.isin(["Small", "Micro"]).astype(float)
    d.loc[d.entity.isna(), "small"] = np.nan
    d["pledged"] = d.pledged.astype(float)
    d["crisis"] = d.yr.isin([2008, 2009]).astype(float)
    d["small_crisis"] = d.small * d.crisis
    d["pledged_crisis"] = d.pledged * d.crisis
    d["qm"] = d.q.isna().astype(float)
    d["q0"] = d.q.fillna(0)
    d["age"] = d.yr - d.gy
    d["lsize"] = np.log1p(d.orig_n)
    d["cell"] = (d.cpc_subclass + "_" + d.gy.astype(str) + "_" + d.yr.astype(str)).astype("category").cat.codes
    d["holder"] = d.holder.astype("category").cat.codes
    d = d.drop(columns=["entity", "kind", "htype"])
    d["cpc_subclass"] = d.cpc_subclass.astype("category")
    for o in ["sold", "suit"]:
        d[o] = 100 * d[o].fillna(False).astype(float)
    for k in ["acquisition", "purchase", "non-practicing"]:
        d[f"sold_{k.replace('-', '_')}"] = d.sold * (d.buyer_kind == k)
    ctl = "q0 + qm + lsize"  # patent age is fixed within grant year x year cells
    v = {"CRV1": "holder"}
    res = []
    ds = d.dropna(subset=["small"])
    for o in ["sold", "sold_acquisition", "sold_purchase", "sold_non_practicing", "suit"]:
        for spec, f, data, terms in [
                ("small entity, cells", f"{o} ~ small + small_crisis + {ctl} | cell", ds, ["small", "small_crisis"]),
                # added after the first run: holder size absorbs much of what small-entity
                # status measures, so also without it
                ("small entity, no size control", f"{o} ~ small + small_crisis + q0 + qm | cell", ds,
                 ["small", "small_crisis"]),
                ("pledged, holder effects", f"{o} ~ pledged + pledged_crisis + {ctl} | holder + cell", d,
                 ["pledged", "pledged_crisis"]),
                ("pledged, cells only", f"{o} ~ pledged + pledged_crisis + {ctl} | cell", d,
                 ["pledged", "pledged_crisis"])]:
            m = pf.feols(f, data, vcov=v, lean=True)
            res += tidy(m, o, spec, terms)
            del m
            gc.collect()
    r = pd.DataFrame(res)
    r.to_csv(out / "h6.csv", index=False)

    # where sales go, by seller constraint (sold patent-years only)
    sold = d[d.sold > 0].copy()
    sold["constrained"] = np.where((sold.small == 1) | (sold.pledged == 1), "constrained", "other")
    b = (sold.groupby("constrained").buyer_kind.value_counts(normalize=True).unstack().assign(
        sales=sold.groupby("constrained").size()))
    b.to_csv(out / "h6_buyers.csv")

    # suits around the first sale, by whether the seller was constrained the year before
    con = duckdb.connect()
    first = sold[(sold.yr >= 2004) & (sold.yr <= 2016)][["patent_id", "yr", "constrained", "buyer_kind",
                                                        "cpc_subclass", "gy"]]
    first = first.rename(columns={"yr": "sale_yr"})
    sy = con.execute(f"""SELECT patent_id, year(date_filed) AS yr, true AS suit_any
                         FROM '{work}/suits_h.parquet' GROUP BY 1, 2""").df()
    ev = first.merge(pd.DataFrame({"k": range(-4, 5)}), how="cross")
    ev["yr"] = ev.sale_yr + ev.k
    ev = ev[(ev.yr > ev.gy) & (ev.yr <= 2020)].merge(sy, on=["patent_id", "yr"], how="left")
    ev["suit_any"] = 100 * ev.suit_any.fillna(False).astype(float)
    ev["post"] = (ev.k > 0).astype(float)
    ev["c"] = (ev.constrained == "constrained").astype(float)
    ev["post_c"] = ev.post * ev.c
    ev["cell"] = ev.cpc_subclass.astype(str) + "_" + ev.gy.astype(str) + "_" + ev.yr.astype(str)
    ps = []
    for bk in ["all", "acquisition", "purchase", "non-practicing"]:
        e = ev if bk == "all" else ev[ev.buyer_kind == bk]
        m = pf.feols("suit_any ~ post + post_c | patent_id + cell", e, vcov={"CRV1": "patent_id"})
        ps += [{**x, "buyer_kind": bk} for x in tidy(m, "suit (any plaintiff)", "around first sale", ["post", "post_c"])]
        means = e.groupby(["constrained", "post"]).suit_any.mean()
        ps.append({"buyer_kind": bk, "term": "means", "outcome": means.round(3).to_dict()})
    p = pd.DataFrame(ps)
    p.to_csv(out / "h6_postsale.csv", index=False)
    c = pd.Series({"patent_years": len(d), "patents": d.patent_id.nunique(), "small_known_share": d.small.notna().mean(),
                   "small_share": ds.small.mean(), "pledged_share": d.pledged.mean(),
                   "sale_rate_pp": d.sold.mean(), "sale_rate_small": ds[ds.small == 1].sold.mean(),
                   "sale_rate_large": ds[ds.small == 0].sold.mean(),
                   "sale_rate_pledged": d[d.pledged == 1].sold.mean(),
                   "sale_rate_unpledged": d[d.pledged == 0].sold.mean(),
                   "first_sales_to_lender": int(((d.t_yr == d.yr) & d.to_lender.fillna(False).astype(bool)).sum()),
                   "postsale_patents": first.patent_id.nunique()})
    c.to_csv(out / "h6_counts.csv", header=["value"])
    with pd.option_context("display.width", 200):
        print(c.round(4).to_string())
        print(r.round(4).to_string())
        print(b.round(3).to_string())
        print(p.to_string())


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
