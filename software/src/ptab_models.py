"""PTAB survival as a validity outcome, and petitions by holder type (design and rule in
README.md, written before this ran).

  petition    an AIA trial (IPR, CBM, PGR) filed against the patent in year t, per core
              patent-year in force 2013-2020 (holder of record and type on July 1)
  lost        the patent has a final written decision holding every challenged claim
              unpatentable (any petition through October 2026), per core patent granted
              2002-2017; unconditional, so it does not condition on petition
  survived    among patents with a final written decision, at least one challenged claim
              survived (conditions on petition and institution: description only)

Q measures: the Q index (q_index.py), examiner leniency and the claim indicators
(features.py), each standardized. Controls: CPC subclass x grant year; the original
holder's type at grant.

Writes OUT/ptab.csv, OUT/ptab_counts.csv, OUT/ptab_fwd_results.csv.

Usage: python src/ptab_models.py WORK_DIR OUT_DIR
"""

import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import pyfixest as pf

AIA = ("IPR", "CBM", "PGR")


def main(work: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    w = lambda f: f"'{work / f}'"
    pr = con.execute(f"SELECT * FROM {w('ptab_proceedings.parquet')} WHERE type IN {AIA}").df()
    fwd = con.execute(f"SELECT * FROM {w('ptab_fwd.parquet')}").df()
    core = con.execute(f"""
        SELECT s.patent_id, s.cpc_subclass, year(s.grant_date) AS gy, ht.htype AS type0,
               q.q, f.leniency, ln(f.first_words) AS log_first_words, f.n_indep::DOUBLE AS n_indep,
               f.narrowing
        FROM {w('sample.parquet')} s
        LEFT JOIN {w('spells.parquet')} sp ON sp.patent_id = s.patent_id AND sp.spell = 0
        LEFT JOIN {w('holder_types.parquet')} ht ON ht.holder = sp.holder AND ht.yr = year(s.grant_date)
        LEFT JOIN {w('q_index.parquet')} q ON q.patent_id = s.patent_id
        LEFT JOIN {w('features.parquet')} f ON f.patent_id = s.patent_id
        WHERE s.core
    """).df()
    core["type0"] = core.type0.fillna("individual")
    pc = pr[pr.patent_id.isin(core.patent_id)]
    # one result per patent: the worst for the patent across its FWDs
    fwd = fwd[fwd.patent_id.isin(core.patent_id)]
    rank = {"all_unpatentable": 3, "mixed": 2, "none_unpatentable": 1}
    fwd["r"] = fwd.result.map(rank)
    fr = fwd.dropna(subset=["r"]).groupby("patent_id").r.max()
    core["fwd"] = core.patent_id.isin(fr.index)
    core["lost"] = 100 * core.patent_id.map(fr).eq(3).astype(float)
    core["petitioned"] = 100 * core.patent_id.isin(pc.patent_id).astype(float)
    for c in ["q", "leniency", "log_first_words", "n_indep", "narrowing"]:
        core[c + "_z"] = (core[c] - core[c].mean()) / core[c].std()
    core["sg"] = core.cpc_subclass + "_" + core.gy.astype(str)
    res = []

    def add(m, outcome, sample, term):
        t = m.tidy().loc[term]
        res.append({"outcome": outcome, "sample": sample, "term": term, "coef": t.Estimate, "se": t["Std. Error"],
                    "lo": t["2.5%"], "hi": t["97.5%"], "n": m._N})

    u = core[(core.gy >= 2002) & (core.gy <= 2017)]
    for x in ["q_z", "leniency_z", "log_first_words_z", "n_indep_z", "narrowing_z"]:
        s = u.dropna(subset=[x])
        for o in ["lost", "petitioned"]:
            add(pf.feols(f"{o} ~ {x} | sg + type0", s, vcov="hetero"), o, "core granted 2002-2017", x)
        f = s[s.fwd].copy()
        f["survived"] = 100 - f.lost
        if len(f) > 50:
            add(pf.feols(f"survived ~ {x} | gy", f, vcov="hetero"), "survived | FWD (descriptive)",
                "patents with an FWD", x)
    # petitions per patent-year by holder type and kind of buyer
    py = con.execute(f"""
        SELECT p.patent_id, p.yr, p.holder, p.htype, p.buyer_kind, s.cpc_subclass, year(s.grant_date) AS gy
        FROM {w('patent_years.parquet')} p JOIN {w('sample.parquet')} s USING (patent_id)
        WHERE s.core AND p.yr BETWEEN 2013 AND 2020
    """).df()
    pet = pc.assign(yr=pc.petition_dt.dt.year)[["patent_id", "yr"]].drop_duplicates().assign(pet=1.0)
    py = py.merge(pet, on=["patent_id", "yr"], how="left").merge(core[["patent_id", "q"]], on="patent_id", how="left")
    py["pet"] = 100 * py.pet.fillna(0)
    py["npe"] = (py.htype == "npe").astype(float)
    py["public"] = (py.htype == "public").astype(float)
    py["indiv"] = py.holder.str.startswith("indiv:").astype(float)
    py["qm"] = py.q.isna().astype(float)
    py["q0"] = py.q.fillna(0)
    py["cell"] = py.cpc_subclass + "_" + py.gy.astype(str) + "_" + py.yr.astype(str)
    for bk in ["acquisition", "purchase", "non-practicing"]:
        py["bk_" + bk.replace("-", "_")] = (py.buyer_kind == bk).astype(float)
    m = pf.feols("pet ~ npe + public + indiv + q0 + qm | cell", py, vcov={"CRV1": "holder"})
    for t in ["npe", "public", "indiv", "q0"]:
        add(m, "petition per patent-year", "core in force 2013-2020, by holder type", t)
    m = pf.feols("pet ~ bk_acquisition + bk_purchase + bk_non_practicing + q0 + qm | cell", py,
                 vcov={"CRV1": "holder"})
    for t in ["bk_acquisition", "bk_purchase", "bk_non_practicing"]:
        add(m, "petition per patent-year", "core in force 2013-2020, by kind of buyer (vs original holder)", t)
    r = pd.DataFrame(res)
    r.to_csv(out / "ptab.csv", index=False)
    # holder type at petition, and survival given FWD by type
    pcs = con.execute(f"""
        WITH p AS (SELECT * FROM pc)
        SELECT p.patent_id, p.trial, ht.htype
        FROM p ASOF LEFT JOIN {w('spells.parquet')} sp ON sp.patent_id = p.patent_id AND sp.start_dt <= p.petition_dt
        LEFT JOIN {w('holder_types.parquet')} ht ON ht.holder = sp.holder AND ht.yr = year(p.petition_dt)
    """).df()
    fwd2 = fwd.merge(pcs, on=["patent_id", "trial"], how="left")
    tab = fwd2.groupby(fwd2.htype.fillna("individual")).result.value_counts().unstack(fill_value=0)
    tab.to_csv(out / "ptab_fwd_results.csv")
    c = pd.Series({"aia_trials": len(pr), "trials_on_core": len(pc), "core_patents_petitioned": pc.patent_id.nunique(),
                   "core_patents": len(core), "fwds_on_core": len(fwd),
                   "fwd_parsed_share": fwd.result.isin(rank.keys()).mean() if len(fwd) else np.nan,
                   "patents_with_fwd": int(core.fwd.sum()), "patents_lost": int((core.lost > 0).sum()),
                   "lost_rate_pp": u.lost.mean(), "petition_rate_pp_patent_year": py.pet.mean(),
                   "petition_npe_held_share": (pcs.htype == "npe").mean()})
    c.to_csv(out / "ptab_counts.csv", header=["value"])
    with pd.option_context("display.width", 200):
        print(c.round(4).to_string())
        print(fwd.result.value_counts().to_string())
        print(tab.to_string())
        print(r.round(4).to_string())


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
