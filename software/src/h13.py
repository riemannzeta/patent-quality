"""H13: do continuations filed when the art crowds faster than expected capture value?
(the continuation-timing rule; design and decision rule in README.md, "Phase 6", written before this ran.)

Unit: families rooted in a granted core patent filed 2001-2010 that is not itself a CON/DIV
child (a root with no CON/DIV links is a one-member family). Art = the root's primary CPC
subgroup.

  forecast  log-linear trend in the subgroup's filings (other holders) over t0-5..t0-1, slope
            shrunk toward the CPC main group's slope with weight n / (n + 50), summed over
            t0+1..t0+5
  S         log(1 + actual) - log(1 + forecast), actual excluding the root holder's filings
            and filings that cite a core family member; standardized
  Z         the root examiner's leave-one-out mean pendency (art unit x filing year),
            standardized

  Y ~ S + Z + S x Z + log(1 + pre filings) + forecast slope | art unit x filing year + holder,
  clustered by art unit. Y: Cont, Renew (governs), Sale, Assert.

Writes OUT/h13.csv, OUT/h13_counts.csv.

Usage: python src/h13.py WORK_DIR OUT_DIR
"""

import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import pyfixest as pf

SHRINK_N = 50


def main(work: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    con.execute("SET memory_limit='11GB'; SET threads=3")
    w = lambda f: f"'{work / f}'"
    con.execute(f"""
        CREATE TABLE fam AS SELECT * FROM {w('families.parquet')};
        CREATE TABLE h0 AS SELECT patent_id, holder FROM {w('spells.parquet')} WHERE spell = 0;
        CREATE TABLE roots AS
        SELECT s.patent_id, s.application_id, s.filing_date, year(s.filing_date) AS t0,
               coalesce(f.family, s.application_id) AS family, h0.holder, c.subgroup,
               split_part(c.subgroup, '/', 1) AS maingroup
        FROM {w('sample.parquet')} s
        LEFT JOIN fam f ON f.application_id = s.application_id
        JOIN h0 ON h0.patent_id = s.patent_id
        JOIN {w('g_cpc0_sub.parquet')} c ON c.patent_id = s.patent_id
        WHERE s.core AND year(s.filing_date) BETWEEN 2001 AND 2010 AND coalesce(f.rank, 1) = 1;
        CREATE TABLE fil AS
        SELECT c.subgroup, split_part(c.subgroup, '/', 1) AS maingroup, year(a.filing_date) AS fy,
               h.holder, c.patent_id
        FROM {w('g_cpc0_sub.parquet')} c JOIN {w('g_application.parquet')} a USING (patent_id)
        LEFT JOIN h0 h USING (patent_id)
        WHERE a.filing_date IS NOT NULL;
    """)
    # filings citing a core member of the family, to drop from the actual count
    con.execute(f"""
        CREATE TABLE fam_cited AS
        SELECT DISTINCT r.patent_id AS root, c.citing
        FROM roots r
        JOIN (SELECT s.patent_id, coalesce(f.family, s.application_id) AS family
              FROM {w('sample.parquet')} s LEFT JOIN fam f ON f.application_id = s.application_id WHERE s.core) m
          ON m.family = r.family
        JOIN {w('cit_core.parquet')} c ON c.cited = m.patent_id
    """)
    yrs = con.execute("""
        WITH sg AS (
          SELECT r.patent_id, f.fy - r.t0 AS k, count(*) AS n
          FROM roots r JOIN fil f ON f.subgroup = r.subgroup AND f.fy BETWEEN r.t0 - 5 AND r.t0 + 5
           AND f.fy <> r.t0 AND f.holder IS DISTINCT FROM r.holder
          WHERE NOT EXISTS (SELECT 1 FROM fam_cited x WHERE x.root = r.patent_id AND x.citing = f.patent_id)
             OR f.fy < r.t0
          GROUP BY 1, 2),
        mg AS (
          SELECT r.patent_id, f.fy - r.t0 AS k, count(*) AS n
          FROM roots r JOIN fil f ON f.maingroup = r.maingroup AND f.fy BETWEEN r.t0 - 5 AND r.t0 - 1
           AND f.holder IS DISTINCT FROM r.holder
          GROUP BY 1, 2)
        SELECT 'sg' AS lvl, * FROM sg UNION ALL SELECT 'mg', * FROM mg
    """).df()
    r = con.execute("SELECT * FROM roots").df()
    grid = pd.MultiIndex.from_product([r.patent_id, range(-5, 6)], names=["patent_id", "k"])
    sg = yrs[yrs.lvl == "sg"].set_index(["patent_id", "k"]).n.reindex(grid, fill_value=0).unstack()
    mg = yrs[yrs.lvl == "mg"].set_index(["patent_id", "k"]).n.reindex(
        pd.MultiIndex.from_product([r.patent_id, range(-5, 0)], names=["patent_id", "k"]), fill_value=0).unstack()
    ks = np.arange(-5, 0)
    kc = ks - ks.mean()

    def slope(m):
        y = np.log1p(m[list(ks)].to_numpy(float))
        return (y - y.mean(1, keepdims=True)) @ kc / (kc @ kc), y.mean(1)

    b_s, a_s = slope(sg)
    b_g, _ = slope(mg)
    pre = sg[list(ks)].sum(1).to_numpy(float)
    wt = pre / (pre + SHRINK_N)
    b = wt * b_s + (1 - wt) * b_g
    # level anchored at the pre-period mean (centre k = -3), projected to k = 1..5
    fc = sum(np.maximum(np.exp(a_s + b * (k - ks.mean())) - 1, 0) for k in range(1, 6))
    act = sg[list(range(1, 6))].sum(1).to_numpy(float)
    f = pd.DataFrame({"patent_id": sg.index, "pre": pre, "slope": b, "forecast": fc, "actual": act})
    f["surprise_raw"] = np.log1p(f.actual) - np.log1p(f.forecast)
    r = r.merge(f, on="patent_id")

    # window: root pendency and its examiner instrument
    pend = pd.read_parquet(work / "pendency.parquet", columns=["application_id", "art_unit", "fy", "pend", "ex_pend"])
    r = r.merge(pend, on="application_id", how="left")

    # outcomes over family members
    fam = pd.read_parquet(work / "families.parquet", columns=["application_id", "family", "rank", "filing_date",
                                                              "patent_id", "link"])
    fam = fam[fam.family.isin(r.family)]
    fam = fam.merge(r[["family", "filing_date"]].rename(columns={"filing_date": "root_dt"}), on="family")
    later = fam[fam["rank"] > 1]
    cont = later[later.filing_date > later.root_dt + pd.Timedelta(days=730)].groupby("family").size()
    n_later = later.groupby("family").size()
    dec = con.execute(f"SELECT patent_id, paid FROM {w('decisions.parquet')} WHERE stage = 1").df()
    ren = later.merge(dec[dec.paid.astype(bool)], on="patent_id").groupby("family").size()
    members = pd.concat([fam[["family", "patent_id"]], r[["family", "patent_id"]]]).dropna().drop_duplicates()
    tr = con.execute(f"""SELECT DISTINCT patent_id FROM {w('transfers.parquet')}
                         WHERE kind = 'sale' AND buyer_kind IN ('purchase', 'non-practicing')""").df()
    su = con.execute(f"SELECT DISTINCT patent_id FROM {w('suits_h.parquet')} WHERE holder_plaintiff").df()
    sold = members[members.patent_id.isin(tr.patent_id)].family.unique()
    sued = members[members.patent_id.isin(su.patent_id)].family.unique()
    r["n_later"] = r.family.map(n_later).fillna(0)
    r["cont"] = 100 * r.family.map(cont).notna()
    r["renew"] = np.log1p(r.family.map(ren).fillna(0))
    r["sale"] = 100 * r.family.isin(sold)
    r["assert_"] = 100 * r.family.isin(sued)

    d = r.dropna(subset=["ex_pend", "surprise_raw", "art_unit"]).copy()
    d["S"] = (d.surprise_raw - d.surprise_raw.mean()) / d.surprise_raw.std()
    d["Z"] = (d.ex_pend - d.ex_pend.mean()) / d.ex_pend.std()
    d["SZ"] = d.S * d.Z
    d["log_pre"] = np.log1p(d.pre)
    d["auy"] = d.art_unit.astype(str) + "_" + d.t0.astype(str)
    rows = []

    def fit(y, rhs, fe, tag):
        m = pf.feols(f"{y} ~ {rhs} | {fe}", d, vcov={"CRV1": "art_unit"})
        t = m.tidy()
        for k in t.index:
            rows.append({"spec": tag, "outcome": y, "term": k, "coef": t.loc[k, "Estimate"],
                         "se": t.loc[k, "Std. Error"], "lo": t.loc[k, "2.5%"], "hi": t.loc[k, "97.5%"],
                         "n": m._N, "mean_y": d[y].mean()})

    for y in ["renew", "sale", "assert_", "cont"]:
        fit(y, "S + Z + SZ + log_pre + slope", "auy + holder", "main")
        fit(y, "S + log_pre + slope", "auy + holder", "S alone")
    fit("S", "Z", "auy + holder", "balance")
    fit("pend", "Z", "auy + holder", "first stage")
    fit("n_later", "Z + S + SZ + log_pre + slope", "auy + holder", "first stage")
    res = pd.DataFrame(rows)
    res.to_csv(out / "h13.csv", index=False)
    c = pd.Series({"families": len(d), "roots_all": len(r), "share_with_later_member": (d.n_later > 0).mean(),
                   "cont_rate": d.cont.mean(), "sale_rate": d.sale.mean(), "assert_rate": d.assert_.mean(),
                   "mean_renew_count": np.expm1(d.renew).mean(), "mean_pend_yrs": d.pend.mean(),
                   "sd_ex_pend_yrs": d.ex_pend.std(), "corr_forecast_actual_log": np.corrcoef(
                       np.log1p(d.forecast), np.log1p(d.actual))[0, 1],
                   "sd_surprise_log": d.surprise_raw.std(), "mean_surprise_log": d.surprise_raw.mean()})
    c.to_csv(out / "h13_counts.csv", header=["value"])
    with pd.option_context("display.width", 220, "display.max_rows", 500):
        print(c.round(4).to_string())
        print(res[res.term.isin(["S", "Z", "SZ"])].round(4).to_string())


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
