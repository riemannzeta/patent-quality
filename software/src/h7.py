"""H7: within a bulk lot, does a buyer keep and assert the patents that overlap its
existing portfolio less? (Design and decision rule in README.md, written before this ran.)

  lot       one recorded conveyance after grant that moved >= 20 applications or patents
            to one buyer, holding >= 2 core patents
  overlap   log(1 + the buyer's live patents, all fields, in the patent's primary CPC
            main group on the day before the transfer); also as a share of the buyer's
            live portfolio
  keep      the first maintenance fee due after the transfer is paid (whoever holds then)
  assert    the buyer sues on the patent as holder of record within five years
  resale    the patent changes holder again within three years

Model: outcome ~ overlap + Q index | lot + CPC subclass + grant year, clustered by lot,
for all lots and by kind of buyer.

Writes OUT/h7.csv, OUT/h7_counts.csv.

Usage: python src/h7.py WORK_DIR OUT_DIR
"""

import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import pyfixest as pf

MIN_LOT = 20


def load(work: Path) -> pd.DataFrame:
    con = duckdb.connect()
    con.execute("SET memory_limit='11GB'; SET threads=3")
    w = lambda f: f"'{work / f}'"
    con.execute(f"""
        CREATE TABLE lots AS
        SELECT t.*, s.cpc_subclass, year(s.grant_date) AS gy, l.cpc_group
        FROM {w('transfers.parquet')} t JOIN {w('sample.parquet')} s USING (patent_id)
        JOIN {w('live.parquet')} l USING (patent_id)
        WHERE s.core AND t.lot_n >= {MIN_LOT} AND t.rf_id IS NOT NULL AND l.cpc_group IS NOT NULL
          AND t.rf_id IN (SELECT rf_id FROM {w('transfers.parquet')} t2 JOIN {w('sample.parquet')} s2
                          USING (patent_id) WHERE s2.core GROUP BY 1 HAVING count(*) >= 2)
    """)
    # the buyer's live portfolio by group on the day before each lot's transfer
    con.execute(f"""
        CREATE TABLE port AS
        WITH bd AS (SELECT DISTINCT buyer, transfer_dt FROM lots),
        bs AS (SELECT sp.patent_id, sp.holder, sp.start_dt, sp.end_dt FROM {w('spells.parquet')} sp
               WHERE sp.holder IN (SELECT buyer FROM bd))
        SELECT bd.buyer, bd.transfer_dt, l.cpc_group, count(*) AS n
        FROM bd JOIN bs ON bs.holder = bd.buyer AND bs.start_dt < bd.transfer_dt
             AND (bs.end_dt IS NULL OR bs.end_dt >= bd.transfer_dt)
        JOIN {w('live.parquet')} l ON l.patent_id = bs.patent_id
             AND l.grant_date < bd.transfer_dt AND l.end_dt > bd.transfer_dt
        GROUP BY 1, 2, 3
    """)
    return con.execute(f"""
        WITH tot AS (SELECT buyer, transfer_dt, sum(n) AS n_tot FROM port GROUP BY 1, 2),
        nxt AS (SELECT d.patent_id, l.rf_id, arg_min(d.paid, d.due_dt) AS keep
                FROM lots l JOIN {w('decisions.parquet')} d
                  ON d.patent_id = l.patent_id AND d.due_dt > l.transfer_dt
                GROUP BY 1, 2),
        asrt AS (SELECT l.patent_id, l.rf_id, count(s.patent_id) > 0 AS assert5
                 FROM lots l LEFT JOIN {w('suits_h.parquet')} s
                   ON s.patent_id = l.patent_id AND s.holder_plaintiff AND s.holder = l.buyer
                  AND s.date_filed > l.transfer_dt AND s.date_filed <= l.transfer_dt + INTERVAL 5 YEAR
                 GROUP BY 1, 2),
        rs AS (SELECT l.patent_id, l.rf_id,
                      bool_or(sp.start_dt <= l.transfer_dt + INTERVAL 3 YEAR) AS resale3
               FROM lots l LEFT JOIN {w('spells.parquet')} sp
                 ON sp.patent_id = l.patent_id AND sp.spell = l.spell + 1
               GROUP BY 1, 2)
        SELECT l.patent_id, l.rf_id, l.buyer, l.buyer_kind, l.transfer_dt, l.lot_n, l.cpc_subclass, l.gy,
               l.cpc_group, coalesce(p.n, 0) AS n_same, coalesce(t.n_tot, 0) AS n_tot,
               nxt.keep, asrt.assert5, coalesce(rs.resale3, false) AS resale3,
               year(l.transfer_dt) + 5 <= 2020 AS assert_window_closed, q.q
        FROM lots l
        LEFT JOIN port p ON p.buyer = l.buyer AND p.transfer_dt = l.transfer_dt AND p.cpc_group = l.cpc_group
        LEFT JOIN tot t ON t.buyer = l.buyer AND t.transfer_dt = l.transfer_dt
        LEFT JOIN nxt USING (patent_id, rf_id)
        LEFT JOIN asrt USING (patent_id, rf_id)
        LEFT JOIN rs USING (patent_id, rf_id)
        LEFT JOIN {w('q_index.parquet')} q ON q.patent_id = l.patent_id
    """).df()


def main(work: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    d = load(work)
    d["overlap"] = np.log1p(d.n_same)
    d["overlap_share"] = np.where(d.n_tot > 0, 100 * d.n_same / d.n_tot.clip(lower=1), 0.0)
    d["qm"] = d.q.isna().astype(float)
    d["q0"] = d.q.fillna(0)
    d["keep"] = 100 * d.keep.astype(float)
    d["assert5"] = 100 * d.assert5.astype(float)
    d["resale3"] = 100 * d.resale3.astype(float)
    res = []
    for kind in ["all", "acquisition", "purchase", "non-practicing"]:
        s = d if kind == "all" else d[d.buyer_kind == kind]
        for o, ss in [("keep", s.dropna(subset=["keep"])),
                      ("assert5", s[s.assert_window_closed]), ("resale3", s[s.transfer_dt.dt.year <= 2022])]:
            for x in ["overlap", "overlap_share"]:
                if len(ss) < 100 or ss[x].std() == 0:
                    continue
                m = pf.feols(f"{o} ~ {x} + q0 + qm | rf_id + cpc_subclass + gy", ss, vcov={"CRV1": "rf_id"})
                t = m.tidy().loc[x]
                res.append({"buyer_kind": kind, "outcome": o, "term": x, "coef": t.Estimate, "se": t["Std. Error"],
                            "lo": t["2.5%"], "hi": t["97.5%"], "n": m._N, "lots": ss.rf_id.nunique(),
                            "mean": ss[o].mean(), "sd_x": ss[x].std(),
                            "within_lot_sd_x": (ss[x] - ss.groupby("rf_id")[x].transform("mean")).std()})
    r = pd.DataFrame(res)
    r.to_csv(out / "h7.csv", index=False)
    c = d.groupby("buyer_kind").agg(patents=("patent_id", "size"), lots=("rf_id", "nunique"),
                                    buyers=("buyer", "nunique"), median_lot=("lot_n", "median"),
                                    share_overlap_pos=("n_same", lambda x: (x > 0).mean()),
                                    keep=("keep", "mean"), assert5=("assert5", "mean"), resale3=("resale3", "mean"))
    c.to_csv(out / "h7_counts.csv")
    with pd.option_context("display.width", 200):
        print(c.round(3).to_string())
        print(r.round(4).to_string())


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
