"""H10: does teaching create value only through scope, validity and adoption? (Design and
decision rule in README.md, "Phase 6", written before this ran.)

Unit: 8th- and 12th-year fee decisions on core patents in CON/DIV families with at least two
granted core patents deciding that fee in the sample. Teaching measures as in H8 (citing
patents granted within 5 years of the cited patent's grant; log(1 + count)).

  Mundlak  100 x paid ~ (C - C_f) + C_f + claims (each split the same way) + filing rank
           | holder x grant year x stage + CPC subclass x grant year x stage
  family FE  100 x paid ~ C + claims + rank | family x stage + grant year x stage

Writes OUT/h10.csv, OUT/h10_counts.csv.

Usage: python src/h10.py WORK_DIR OUT_DIR
"""

import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import pyfixest as pf

CITES = ["c_all", "c_exam", "c_rej"]
CLAIMS = ["log_words", "n_indep"]


def load(work: Path) -> pd.DataFrame:
    con = duckdb.connect()
    w = lambda f: f"'{work / f}'"
    return con.execute(f"""
        WITH s AS (SELECT s.patent_id, s.application_id, s.cpc_subclass, s.grant_date, year(s.grant_date) AS gy
                   FROM {w('sample.parquet')} s WHERE core AND year(grant_date) BETWEEN 2002 AND 2013),
        c AS (SELECT c.cited AS patent_id,
                     count(*) FILTER (WHERE NOT c.self) AS c_all,
                     count(*) FILTER (WHERE NOT c.self AND c.examiner) AS c_exam
              FROM {w('cit_core.parquet')} c JOIN s ON s.patent_id = c.cited
              WHERE c.citing_grant <= s.grant_date + INTERVAL 5 YEAR GROUP BY 1),
        r AS (SELECT r.cited AS patent_id, count(*) FILTER (WHERE NOT coalesce(r.own, false)) AS c_rej
              FROM {w('rej_core.parquet')} r JOIN s ON s.patent_id = r.cited
              WHERE r.mail_dt BETWEEN s.grant_date AND s.grant_date + INTERVAL 5 YEAR GROUP BY 1)
        SELECT d.patent_id, d.stage, 100 * d.paid::DOUBLE AS paid, d.holder, s.cpc_subclass, s.gy,
               f.family, f.rank,
               coalesce(c.c_all, 0) AS c_all, coalesce(c.c_exam, 0) AS c_exam, coalesce(r.c_rej, 0) AS c_rej,
               ln(g.first_indep_words) AS log_words, g.n_indep::DOUBLE AS n_indep
        FROM {w('decisions.parquet')} d JOIN s USING (patent_id)
        JOIN {w('families.parquet')} f ON f.application_id = s.application_id
        JOIN {w('claims_grant_*.parquet')} g ON g.id = s.patent_id
        LEFT JOIN c USING (patent_id) LEFT JOIN r USING (patent_id)
        WHERE d.stage IN (2, 3) AND d.due_dt <= TIMESTAMP '2026-04-19' AND g.first_indep_words > 0
    """).df()


def split(x: pd.DataFrame, cols) -> pd.DataFrame:
    x = x.copy()
    for c in cols:
        m = x.groupby("family")[c].transform("mean")
        x[c + "_w"], x[c + "_b"] = x[c] - m, m
    return x


def main(work: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    raw = load(work)
    d = raw.copy()
    for c in CITES:
        d[c] = np.log1p(d[c])
    d["rank_c"] = np.minimum(d["rank"], 3).astype(str)
    d["hgs"] = d.holder + "_" + d.gy.astype(str) + "_" + d.stage.astype(str)
    d["sgs"] = d.cpc_subclass + "_" + d.gy.astype(str) + "_" + d.stage.astype(str)
    d["fs"] = d.family + "_" + d.stage.astype(str)
    d["gs"] = d.gy.astype(str) + "_" + d.stage.astype(str)
    rows, counts = [], []
    for samp, lo_, hi_ in [("A: grants 2008-2012", 2008, 2012), ("B: grants 2002-2013", 2002, 2013)]:
        cites = CITES if samp.startswith("A") else CITES[:2]
        for st, lab in [(2, "8th-year fee"), (3, "12th-year fee")]:
            x = d[d.gy.between(lo_, hi_) & (d.stage == st)]
            # families with at least two members deciding this fee in this sample
            x = x[x.groupby("family").patent_id.transform("nunique") >= 2]
            counts.append({"sample": samp, "outcome": lab, "decisions": len(x), "families": x.family.nunique(),
                           "holders": x.holder.nunique(), "paid": x.paid.mean(),
                           **{f"within_share_{c}": (x[c] - x.groupby("family")[c].transform("mean")).var() / x[c].var()
                              for c in cites + CLAIMS}})
            for c in cites:
                xx = split(x, [c] + CLAIMS)
                rhs = f"{c}_w + {c}_b + " + " + ".join(f"{k}_w + {k}_b" for k in CLAIMS) + " + C(rank_c)"
                m = pf.feols(f"paid ~ {rhs} | hgs + sgs", xx, vcov={"CRV1": "holder"})
                t = m.tidy()
                for k in [f"{c}_w", f"{c}_b", "log_words_w", "log_words_b", "n_indep_w", "n_indep_b"]:
                    rows.append({"sample": samp, "outcome": lab, "measure": c, "spec": "Mundlak",
                                 "term": k.replace(c, "C") if k.startswith(c) else k,
                                 "coef": t.loc[k, "Estimate"], "se": t.loc[k, "Std. Error"],
                                 "lo": t.loc[k, "2.5%"], "hi": t.loc[k, "97.5%"], "n": m._N})
                m = pf.feols(f"paid ~ {c} + log_words + n_indep + C(rank_c) | fs + gs", x, vcov={"CRV1": "holder"})
                t = m.tidy()
                for k in [c, "log_words", "n_indep"]:
                    rows.append({"sample": samp, "outcome": lab, "measure": c, "spec": "family FE",
                                 "term": "C_w" if k == c else k + "_w", "coef": t.loc[k, "Estimate"],
                                 "se": t.loc[k, "Std. Error"], "lo": t.loc[k, "2.5%"], "hi": t.loc[k, "97.5%"],
                                 "n": m._N})
    r = pd.DataFrame(rows)
    r.to_csv(out / "h10.csv", index=False)
    cn = pd.DataFrame(counts)
    cn.to_csv(out / "h10_counts.csv", index=False)
    fam = pd.read_parquet(work / "families.parquet", columns=["application_id", "family", "fam_n"])
    core = pd.read_parquet(work / "sample.parquet", columns=["application_id", "core"])
    core = core[core.core.fillna(False)]
    print("core patents in a CON/DIV family:", round(core.application_id.isin(fam.application_id).mean(), 3))
    with pd.option_context("display.width", 220, "display.max_rows", 500):
        print(cn.round(3).to_string())
        print(r.round(3).to_string())


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
