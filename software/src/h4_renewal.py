"""H4 follow-up: event study of NPE renewal around each ruling (rule in README.md).

Same sample and effects as the renewal model in h4.py, with NPE x due-year terms
(base: the year before the ruling's first post year).

Writes OUT/h4_renewal_event.csv and OUT/h4_renewal_pretrend.csv.

Usage: python src/h4_renewal.py WORK_DIR OUT_DIR
"""

import sys
from pathlib import Path

import duckdb
import pandas as pd
import pyfixest as pf

sys.path.insert(0, str(Path(__file__).parent))
from h4 import RULINGS, ref_types, tidy, wald  # noqa: E402


def main(work: Path, out: Path) -> None:
    con = duckdb.connect()
    s = con.execute(f"""SELECT patent_id, cpc_subclass, year(grant_date) AS gy, core
                        FROM '{work}/sample.parquet'""").df()
    dec = con.execute(f"""SELECT patent_id, stage, due_dt, year(due_dt) AS due_y, paid
                          FROM '{work}/decisions.parquet'""").df()
    ev, pre = [], []
    for name, (date, p0) in RULINGS.items():
        d0 = pd.Timestamp(date)
        rt = ref_types(con, work, (d0 - pd.DateOffset(years=1)).date())
        rt = rt[rt.ref_type.isin(["npe", "operating"])].merge(s, on="patent_id")
        if name != "eBay":
            rt = rt[rt.core]
        rt["npe"] = (rt.ref_type == "npe").astype(float)
        dd = dec[(dec.due_y >= p0 - 4) & (dec.due_y < p0 + 4)].merge(
            rt[["patent_id", "ref_holder", "npe", "cpc_subclass", "gy"]], on="patent_id")
        dd["paid"] = 100 * dd.paid.astype(float)
        dd["sgs"] = dd.cpc_subclass + "_" + dd.gy.astype(str) + "_" + dd.stage.astype(str)
        dd["sdy"] = dd.stage.astype(str) + "_" + dd.due_y.astype(str)
        yrs = [y for y in range(p0 - 4, p0 + 4) if y != p0 - 1]
        for y in yrs:
            dd[f"ev_{y}"] = dd.npe * (dd.due_y == y)
        m = pf.feols(f"paid ~ {' + '.join(f'ev_{y}' for y in yrs)} | ref_holder + sgs + sdy", dd,
                     vcov={"CRV1": "ref_holder"})
        ev += [{**r, "year": int(r["term"][3:]), "npe_decisions_in_year": int(dd[(dd.npe == 1) & (dd.due_y == int(r["term"][3:]))].shape[0])}
               for r in tidy(m, "renewal", name, "ev_")]
        leads = [f"ev_{y}" for y in yrs if y < p0 - 1]
        w, k, p = wald(m, leads)
        post = [f"ev_{y}" for y in yrs if y >= p0]
        pre.append({"ruling": name, "wald_leads": w, "df": k, "p_leads": p,
                    "mean_lead": m.coef()[leads].mean(), "mean_post": m.coef()[post].mean()})
    e, p = pd.DataFrame(ev), pd.DataFrame(pre)
    e.to_csv(out / "h4_renewal_event.csv", index=False)
    p.to_csv(out / "h4_renewal_pretrend.csv", index=False)
    with pd.option_context("display.width", 200):
        print(e[["ruling", "year", "coef", "lo", "hi", "npe_decisions_in_year"]].round(2).to_string())
        print(p.round(3).to_string())


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
