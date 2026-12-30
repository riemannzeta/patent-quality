"""H9: do buyers screen on the citations they can see? (Design and decision rule in
README.md, "Phase 5", written before this ran.)

At-risk set (as h6.py): core patent-years while the original holder still holds the patent,
from the year after grant until the first change of holder, lapse, 20 years from filing or
2020. A first transfer to the holder's own secured lender ends the spell without counting.

  V      log(1 + non-self citations from patents granted in t-3 .. t-1)
  L      log(1 + non-self citations from patents granted in t .. t+2), excluding citing
         patents whose holder at grant ever held the patent or was a defendant in a suit on it
  V_ex, L_ex   examiner-only versions
  Vcum   log(1 + non-self citations granted before t-3)

Model: 100 x sold_k ~ V + L + Vcum + q_claim + novelty | holder x year + subclass x grant
year x year, clustered by holder; k = any, patent-only (purchase + non-practicing),
purchase, non-practicing, acquisition, defensive.

Writes OUT/h9.csv, OUT/h9_diff.csv, OUT/h9_counts.csv.

Usage: python src/h9.py WORK_DIR OUT_DIR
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
    con.execute("SET memory_limit='10GB'; SET threads=3")
    w = lambda f: f"'{work / f}'"
    con.execute(f"""
        CREATE TABLE lenders AS
        SELECT DISTINCT or_holder AS holder, ee_holder AS lender FROM {w('events.parquet')}
        WHERE kind = 'security' AND or_holder IS NOT NULL AND ee_holder IS NOT NULL
    """)
    con.execute(f"""
        CREATE TABLE cy AS
        SELECT cited AS patent_id, year(citing_grant) AS cyr,
               count(*) FILTER (WHERE NOT self) AS ns,
               count(*) FILTER (WHERE NOT self AND examiner) AS ns_ex,
               count(*) FILTER (WHERE NOT self AND NOT later_holder AND NOT defendant) AS cl,
               count(*) FILTER (WHERE NOT self AND NOT later_holder AND NOT defendant AND examiner) AS cl_ex
        FROM {w('cit_core.parquet')} GROUP BY 1, 2
    """)
    return con.execute(f"""
        WITH s AS (SELECT patent_id, cpc_subclass, year(grant_date) AS gy, year(filing_date) AS fy
                   FROM {w('sample.parquet')} WHERE core),
        h0 AS (SELECT patent_id, holder FROM {w('spells.parquet')} WHERE spell = 0),
        t1 AS (SELECT t.patent_id, year(t.transfer_dt) AS t_yr, t.kind, t.buyer_kind,
                      l.lender IS NOT NULL AS to_lender
               FROM {w('transfers.parquet')} t JOIN h0 USING (patent_id)
               LEFT JOIN lenders l ON l.holder = h0.holder AND l.lender = t.buyer
               WHERE t.spell = 1),
        lp AS (SELECT patent_id, year(lapse_dt) AS l_yr FROM {w('lapse.parquet')}),
        y AS (SELECT range::INT AS yr FROM range(2002, 2021)),
        sy AS (SELECT patent_id, year(date_filed) AS yr FROM {w('suits_h.parquet')} GROUP BY 1, 2),
        base AS (
          SELECT s.patent_id, y.yr, s.cpc_subclass, s.gy, h0.holder, t1.buyer_kind,
                 (t1.t_yr = y.yr AND t1.kind IN ('sale', 'merger') AND NOT t1.to_lender) AS sold
          FROM s JOIN h0 USING (patent_id) CROSS JOIN y
          LEFT JOIN t1 USING (patent_id) LEFT JOIN lp USING (patent_id)
          WHERE y.yr > s.gy AND y.yr < s.fy + 20
            AND (t1.t_yr IS NULL OR y.yr <= t1.t_yr)
            AND (lp.l_yr IS NULL OR y.yr <= lp.l_yr))
        SELECT b.*,
               coalesce(sum(c.ns) FILTER (WHERE c.cyr BETWEEN b.yr - 3 AND b.yr - 1), 0) AS v,
               coalesce(sum(c.ns_ex) FILTER (WHERE c.cyr BETWEEN b.yr - 3 AND b.yr - 1), 0) AS v_ex,
               coalesce(sum(c.ns) FILTER (WHERE c.cyr < b.yr - 3), 0) AS vcum,
               coalesce(sum(c.cl) FILTER (WHERE c.cyr BETWEEN b.yr AND b.yr + 2), 0) AS l,
               coalesce(sum(c.cl_ex) FILTER (WHERE c.cyr BETWEEN b.yr AND b.yr + 2), 0) AS l_ex,
               EXISTS (SELECT 1 FROM sy WHERE sy.patent_id = b.patent_id AND sy.yr BETWEEN b.yr AND b.yr + 2)
                 AS suit_next3
        FROM base b LEFT JOIN cy c ON c.patent_id = b.patent_id AND c.cyr < b.yr + 3
        GROUP BY ALL
    """).df()


def main(work: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    d = load(work)
    q = pd.read_parquet(work / "q_claim.parquet", columns=["patent_id", "q_claim"])
    nov = pd.read_parquet(work / "novelty.parquet", columns=["patent_id", "new_words"])
    d = d.merge(q, on="patent_id").merge(nov, on="patent_id")
    d["novelty"] = np.log1p(d.new_words)
    raw_means = d[["v", "l", "v_ex", "l_ex"]].mean()
    for c in ["v", "l", "v_ex", "l_ex", "vcum"]:
        d[c] = np.log1p(d[c])
    d["sold"] = 100 * d.sold.fillna(False).astype(float)
    kinds = {"any": None, "patent_only": ["purchase", "non-practicing"], "purchase": ["purchase"],
             "non_practicing": ["non-practicing"], "acquisition": ["acquisition"], "defensive": ["defensive"]}
    for k, v in kinds.items():
        if v is not None:
            d[f"sold_{k}"] = d.sold * d.buyer_kind.isin(v)
    d["sold_any"] = d.sold
    d["hy"] = (d.holder + "_" + d.yr.astype(str)).astype("category").cat.codes
    d["cell"] = (d.cpc_subclass + "_" + d.gy.astype(str) + "_" + d.yr.astype(str)).astype("category").cat.codes
    d["cl"] = d.holder.astype("category").cat.codes
    d = d.drop(columns=["holder", "cpc_subclass", "buyer_kind"])
    gc.collect()
    res, diffs = [], []
    specs = [("all citations", "v + l", "v", "l"), ("examiner only", "v_ex + l_ex", "v_ex", "l_ex")]
    samples = [("main", d), ("drop patent-years with a suit in t..t+2 (descriptive)", d[~d.suit_next3])]
    for samp, x in samples:
        for k in kinds:
            if samp != "main" and k not in ("any", "patent_only"):
                continue
            for spec, rhs, vt, lt in specs:
                m = pf.feols(f"sold_{k} ~ {rhs} + vcum + q_claim + novelty | hy + cell", x,
                             vcov={"CRV1": "cl"}, lean=False)
                t = m.tidy()
                res += [{"sample": samp, "outcome": k, "spec": spec, "term": i, "coef": r.Estimate,
                         "se": r["Std. Error"], "lo": r["2.5%"], "hi": r["97.5%"], "n": m._N,
                         "mean_outcome": x[f"sold_{k}"].mean()} for i, r in t.iterrows()]
                names = list(m._coefnames)
                a = np.zeros(len(names))
                a[names.index(vt)], a[names.index(lt)] = 1, -1
                est = float(a @ m.coef().values)
                se = float(np.sqrt(a @ m._vcov @ a))
                diffs.append({"sample": samp, "outcome": k, "spec": spec, "diff_V_minus_L": est, "se": se,
                              "lo": est - 1.96 * se, "hi": est + 1.96 * se})
                print(res[-5:], diffs[-1], flush=True)
                del m
                gc.collect()
    pd.DataFrame(res).to_csv(out / "h9.csv", index=False)
    pd.DataFrame(diffs).to_csv(out / "h9_diff.csv", index=False)
    c = pd.Series({"patent_years": len(d), "patents": d.patent_id.nunique(), "sale_rate_pp": d.sold.mean(),
                   **{f"sale_rate_{k}": d[f"sold_{k}"].mean() for k in kinds if k != "any"},
                   **{f"mean_raw_{k}": v for k, v in raw_means.items()},
                   "corr_logV_logL": np.corrcoef(d.v, d.l)[0, 1],
                   "share_suit_next3": d.suit_next3.mean()})
    c.to_csv(out / "h9_counts.csv", header=["value"])
    with pd.option_context("display.width", 220, "display.max_rows", 500):
        print(c.round(4).to_string())
        print(pd.DataFrame(diffs).round(3).to_string())


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
