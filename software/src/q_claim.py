"""Q from claim text alone (rule in README.md, "PTAB follow-up 2", written before this ran).

The q_index.py method with two indicators: log words in the first independent claim and
the number of independent claims at grant. Weights come from first-fee decisions by the
fit half of holders (q_index.py's split), within holder x grant year x stage and subclass
x grant year x stage. Every software-sample patent with grant claims is scored; the score
is standardized over core patents. Validity: 12th-year fee on held-out holders.

Writes OUT/q_claim_weights.csv, OUT/q_claim_validity.csv and WORK/q_claim.parquet.

Usage: python src/q_claim.py WORK_DIR OUT_DIR
"""

import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import pyfixest as pf

IND = ["log_first_words", "n_indep"]


def main(work: Path, out: Path) -> None:
    con = duckdb.connect()
    f = con.execute(f"""
        SELECT s.patent_id, s.core, s.cpc_subclass, year(s.grant_date) AS gy,
               ln(g.first_indep_words) AS log_first_words, g.n_indep::DOUBLE AS n_indep, sp.holder AS holder0
        FROM '{work}/sample.parquet' s
        JOIN '{work}/claims_grant_*.parquet' g ON g.id = s.patent_id
        LEFT JOIN (SELECT patent_id, holder FROM '{work}/spells.parquet' WHERE spell = 0) sp USING (patent_id)
        WHERE g.first_indep_words > 0
    """).df()
    fold = pd.read_parquet(work / "q_index.parquet", columns=["patent_id", "fold"])
    # q_index.py split holders in half; reuse its split, and put holders it never saw in "test"
    hf = f.merge(fold, on="patent_id").groupby("holder0").fold.first()
    f["fold"] = f.holder0.map(hf).fillna("test")
    c = f[f.core.fillna(False)]
    for x in IND:
        f[x + "_z"] = (f[x] - c[x].mean()) / c[x].std()
    zs = [x + "_z" for x in IND]
    d = con.execute(f"""SELECT patent_id, stage, paid, holder, spell FROM '{work}/decisions.parquet'
                        WHERE due_dt <= TIMESTAMP '2026-04-19'""").df()
    d["paid"] = 100 * d.paid.astype(float)
    d = d.merge(f[f.core.fillna(False)][["patent_id", "fold", "cpc_subclass", "gy"] + zs], on="patent_id")
    d["hgs"] = d.holder + "_" + d.gy.astype(str) + "_" + d.stage.astype(str)
    d["sgs"] = d.cpc_subclass + "_" + d.gy.astype(str) + "_" + d.stage.astype(str)
    fit = d[(d.fold == "fit") & (d.stage == 1) & (d.spell == 0)]
    m = pf.feols(f"paid ~ {' + '.join(zs)} | hgs + sgs", fit, vcov={"CRV1": "holder"})
    w = m.coef()
    w.to_frame("pp_paid_per_sd").assign(se=m.se()).to_csv(out / "q_claim_weights.csv")
    f["q_claim"] = sum(f[z] * w[z] for z in zs)
    c = f[f.core.fillna(False)]
    f["q_claim"] = (f.q_claim - c.q_claim.mean()) / c.q_claim.std()
    f[["patent_id", "q_claim", "fold"]].to_parquet(work / "q_claim.parquet")
    d = d.merge(f[["patent_id", "q_claim"]], on="patent_id")
    rows = []
    for st, lab in [(1, "4th-year fee"), (2, "8th-year fee"), (3, "12th-year fee")]:
        s = d[(d.fold == "test") & (d.stage == st) & (d.spell == 0)]
        t = pf.feols("paid ~ q_claim | hgs + sgs", s, vcov={"CRV1": "holder"}).tidy().loc["q_claim"]
        rows.append({"outcome": lab, "sample": "held-out holders, original holder", "pp_per_sd": t.Estimate,
                     "se": t["Std. Error"], "lo": t["2.5%"], "hi": t["97.5%"], "n": len(s)})
    r = pd.DataFrame(rows)
    r.to_csv(out / "q_claim_validity.csv", index=False)
    q = pd.read_parquet(work / "q_index.parquet", columns=["patent_id", "q"]).merge(f[["patent_id", "q_claim"]])
    print(m.tidy().round(3).to_string())
    print(r.round(3).to_string())
    print("corr with Q index", round(np.corrcoef(q.q, q.q_claim)[0, 1], 3), "scored", len(f))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
