"""Prior-art crowding at examination (rule in README.md, "PTAB follow-up 3", written before
this ran).

  d   log(1 + utility patents, all fields, filed in the patent's CPC main group in the five
      years before its filing date), from WORK/live.parquet
  r   number of section 102/103 rejection actions in prosecution (Office Action Research
      Dataset, actions mailed 2008-2017; missing outside it)

Writes WORK/crowding.parquet (patent_id, d, d_z, r).

Usage: python src/crowding.py WORK_DIR
"""

import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd


def main(work: Path) -> None:
    con = duckdb.connect()
    live = con.execute(f"""SELECT cpc_group, filing_date FROM '{work}/live.parquet'
                           WHERE cpc_group IS NOT NULL AND filing_date IS NOT NULL""").df()
    s = con.execute(f"""SELECT s.patent_id, s.application_id, s.core, s.filing_date, l.cpc_group
                        FROM '{work}/sample.parquet' s JOIN '{work}/live.parquet' l USING (patent_id)""").df()
    s["n_prior"] = np.nan
    lv = {g: np.sort(x.filing_date.values) for g, x in live.groupby("cpc_group")}
    for g, idx in s.groupby("cpc_group").groups.items():
        dates = lv.get(g)
        if dates is None:
            continue
        fd = s.loc[idx, "filing_date"].values
        lo = np.searchsorted(dates, fd - np.timedelta64(5 * 365, "D"), side="left")
        hi = np.searchsorted(dates, fd, side="left")
        s.loc[idx, "n_prior"] = hi - lo
    s["d"] = np.log1p(s.n_prior)
    c = s[s.core.fillna(False)]
    s["d_z"] = (s.d - c.d.mean()) / c.d.std()
    r = con.execute(f"""SELECT application_id, count(*) FILTER (WHERE action_type IN ('102', '103')) AS r
                        FROM '{work}/rej_sw.parquet' GROUP BY 1""").df()
    s = s.merge(r, on="application_id", how="left")
    s[["patent_id", "d", "d_z", "r"]].to_parquet(work / "crowding.parquet")
    print(s[["n_prior", "d", "d_z", "r"]].describe().round(2).to_string())
    print("r coverage, core:", round(s[s.core.fillna(False)].r.notna().mean(), 3))


if __name__ == "__main__":
    main(Path(sys.argv[1]))
