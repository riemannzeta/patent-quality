"""H8: do citations track teaching once nearby filing is held fixed? (Design and decision
rule in README.md, "Phase 5", written before this ran.)

Unit: 8th- and 12th-year fee decisions on core patents, by the holder of record at the due
date. Citation counts use citing patents granted within 5 years after the cited patent's
grant. Sample A: grants 2008-2012 (rejection-grounded count complete); sample B: grants
2002-2013.

  M0  100 x paid ~ C + q_claim | holder x grant year x stage + subclass x grant year x stage
  M1  M0 + N_post + N_pre + novelty
  S   1 - beta_C(M1) / beta_C(M0), with a 200-draw holder bootstrap interval

Study 3 rerun: fit on grants 2002-2007, score 2008-2013 on the 12th-year fee; AUC within
grant year, averaged, for baseline / + citations / + N and novelty.

Writes OUT/h8.csv, OUT/h8_shrink.csv, OUT/h8_study3.csv, OUT/h8_counts.csv.

Usage: python src/h8.py WORK_DIR OUT_DIR
"""

import gc
import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import pyfixest as pf
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score

B = 200
SEED = 5
CITES = ["c_all", "c_exam", "c_app", "c_self", "c_rej"]
NVARS = ["n_post", "n_pre", "novelty"]


def load(work: Path) -> pd.DataFrame:
    con = duckdb.connect()
    w = lambda f: f"'{work / f}'"
    return con.execute(f"""
        WITH s AS (SELECT patent_id, cpc_subclass, grant_date, year(grant_date) AS gy
                   FROM {w('sample.parquet')} WHERE core AND year(grant_date) BETWEEN 2002 AND 2013),
        c AS (SELECT c.cited AS patent_id,
                     count(*) FILTER (WHERE NOT c.self) AS c_all,
                     count(*) FILTER (WHERE NOT c.self AND c.examiner) AS c_exam,
                     count(*) FILTER (WHERE NOT c.self AND NOT c.examiner) AS c_app,
                     count(*) FILTER (WHERE c.self) AS c_self
              FROM {w('cit_core.parquet')} c JOIN s ON s.patent_id = c.cited
              WHERE c.citing_grant <= s.grant_date + INTERVAL 5 YEAR GROUP BY 1),
        r AS (SELECT r.cited AS patent_id, count(*) FILTER (WHERE NOT coalesce(r.own, false)) AS c_rej
              FROM {w('rej_core.parquet')} r JOIN s ON s.patent_id = r.cited
              WHERE r.mail_dt BETWEEN s.grant_date AND s.grant_date + INTERVAL 5 YEAR GROUP BY 1)
        SELECT d.patent_id, d.stage, 100 * d.paid::DOUBLE AS paid, d.holder, d.spell, s.cpc_subclass, s.gy,
               coalesce(c.c_all, 0) AS c_all, coalesce(c.c_exam, 0) AS c_exam,
               coalesce(c.c_app, 0) AS c_app, coalesce(c.c_self, 0) AS c_self,
               coalesce(r.c_rej, 0) AS c_rej,
               n.n_post, n.n_post_keep, n.n_pre, v.new_words, q.q_claim
        FROM {w('decisions.parquet')} d JOIN s USING (patent_id)
        LEFT JOIN c USING (patent_id) LEFT JOIN r USING (patent_id)
        LEFT JOIN {w('n_core.parquet')} n USING (patent_id)
        LEFT JOIN {w('novelty.parquet')} v USING (patent_id)
        LEFT JOIN {w('q_claim.parquet')} q USING (patent_id)
        WHERE d.stage IN (2, 3) AND d.due_dt <= TIMESTAMP '2026-04-19'
    """).df()


def prep(d: pd.DataFrame) -> pd.DataFrame:
    d = d.dropna(subset=["q_claim", "n_post", "new_words"]).copy()
    for c in CITES + ["n_post", "n_post_keep", "n_pre"]:
        d[c] = np.log1p(d[c])
    d["novelty"] = np.log1p(d.new_words)
    d["hgs"] = (d.holder + "_" + d.gy.astype(str) + "_" + d.stage.astype(str)).astype("category").cat.codes
    d["sgs"] = (d.cpc_subclass + "_" + d.gy.astype(str) + "_" + d.stage.astype(str)).astype("category").cat.codes
    d["cl"] = d.holder.astype("category").cat.codes
    return d.drop(columns=["holder", "cpc_subclass"])


def fit(d, rhs, terms):
    m = pf.feols(f"paid ~ {rhs} | hgs + sgs", d, vcov={"CRV1": "cl"}, lean=True)
    t = m.tidy()
    return {k: t.loc[k] for k in terms if k in t.index}, m._N


def shrink(d, c, nv, rng):
    """S for measure c and its holder-bootstrap interval."""
    def s_of(x):
        b0 = pf.feols(f"paid ~ {c} + q_claim | hgs + sgs", x, vcov="iid", lean=True).coef()[c]
        b1 = pf.feols(f"paid ~ {c} + q_claim + {nv} | hgs + sgs", x, vcov="iid", lean=True).coef()[c]
        return 1 - b1 / b0, b0, b1
    s, b0, b1 = s_of(d)
    groups = d.groupby("cl").indices
    keys = np.array(list(groups))
    draws = []
    for b in range(B):
        pick = rng.choice(keys, len(keys))
        idx = np.concatenate([groups[k] for k in pick])
        rep = np.concatenate([np.full(len(groups[k]), i) for i, k in enumerate(pick)])
        x = d.iloc[idx].copy()
        # a holder drawn twice gets separate holder x year x stage cells
        x["hgs"] = x.hgs.values.astype(np.int64) * (len(keys) + 1) + rep
        draws.append(s_of(x)[0])
        del x
    draws = np.array(draws)
    return {"S": s, "beta_M0": b0, "beta_M1": b1, "lo": np.nanpercentile(draws, 2.5),
            "hi": np.nanpercentile(draws, 97.5), "boot_sd": np.nanstd(draws)}


def study3(d: pd.DataFrame, rng) -> pd.DataFrame:
    x = d[d.stage == 3].copy()
    fitp, test = x[x.gy <= 2007], x[x.gy >= 2008].copy()
    k, m = 10, fitp.paid.mean()
    hm = fitp.groupby("cl").paid.agg(["sum", "count"])
    hmean = (hm["sum"] + k * m) / (hm["count"] + k)
    sub = pd.get_dummies(x.cpc_subclass_code, prefix="sub", dtype=float)
    x = x.join(sub)
    x["hmean"] = x.cl.map(hmean).fillna(m)
    x["hnew"] = (~x.cl.isin(hmean.index)).astype(float)
    # fit-period holder means are leave-one-out on the fit patents themselves
    f = x.gy <= 2007
    s_, c_ = x.loc[f, "cl"].map(hm["sum"]), x.loc[f, "cl"].map(hm["count"])
    x.loc[f, "hmean"] = (s_ - x.loc[f, "paid"] + k * m) / (c_ - 1 + k)
    base = ["q_claim", "hmean", "hnew"] + list(sub.columns)
    sets = {"baseline": base, "+ citations": base + ["c_all", "c_exam", "c_self"],
            "+ citations, N, novelty": base + ["c_all", "c_exam", "c_self"] + NVARS}
    y = (x.paid > 0).astype(int)
    preds = {}
    for name, cols in sets.items():
        lr = LogisticRegression(max_iter=2000).fit(x.loc[f, cols], y[f])
        preds[name] = lr.predict_proba(x.loc[~f, cols])[:, 1]
    t = x.loc[~f, ["gy", "cl"]].assign(y=y[~f].values, **preds)

    def auc(tt, name):
        return np.mean([roc_auc_score(g.y, g[name]) for _, g in tt.groupby("gy") if g.y.nunique() == 2])
    rows = [{"model": n, "auc": auc(t, n)} for n in sets]
    groups = t.groupby("cl").indices
    keys = np.array(list(groups))
    boots = {n: [] for n in sets}
    for _ in range(B):
        tt = t.iloc[np.concatenate([groups[k_] for k_ in rng.choice(keys, len(keys))])]
        a = {n: auc(tt, n) for n in sets}
        for n in sets:
            boots[n].append(a[n] - a["baseline"])
    for r in rows:
        g = np.array(boots[r["model"]])
        r.update({"gain_vs_baseline": r["auc"] - rows[0]["auc"], "gain_lo": np.percentile(g, 2.5),
                  "gain_hi": np.percentile(g, 97.5), "n_fit": int(f.sum()), "n_test": int((~f).sum())})
    return pd.DataFrame(rows)


def main(work: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    rng = np.random.default_rng(SEED)
    raw = load(work)
    raw["cpc_subclass_code"] = raw.cpc_subclass
    d = prep(raw)
    nv = " + ".join(NVARS)
    nv_keep = "n_post_keep + n_pre + novelty"
    res, sh = [], []
    for samp, sd in [("A: grants 2008-2012", d[d.gy.between(2008, 2012)]), ("B: grants 2002-2013", d)]:
        cites = CITES if samp.startswith("A") else CITES[:-1]
        for st, lab in [(2, "8th-year fee"), (3, "12th-year fee")]:
            x = sd[sd.stage == st]
            for c in cites + ["joint"]:
                rhs_c = " + ".join(cites[1:]) if c == "joint" else c
                terms = cites[1:] if c == "joint" else [c]
                for spec, extra in [("M0", ""), ("M1", " + " + nv), ("M1, N keeps citing filings", " + " + nv_keep)]:
                    t, n = fit(x, f"{rhs_c} + q_claim{extra}", terms + NVARS + ["n_post_keep"])
                    res += [{"sample": samp, "outcome": lab, "measure": c, "spec": spec, "term": k,
                             "coef": r.Estimate, "se": r["Std. Error"], "lo": r["2.5%"], "hi": r["97.5%"], "n": n}
                            for k, r in t.items()]
                gc.collect()
            # shrink with bootstrap: governing cell (A, 12th) for every measure; elsewhere c_all
            for c in (cites if (samp.startswith("A") and st == 3) else ["c_all"]):
                sh.append({"sample": samp, "outcome": lab, "measure": c, "N spec": "main",
                           **shrink(x, c, nv, rng)})
                print(sh[-1], flush=True)
            if samp.startswith("A") and st == 3:
                sh.append({"sample": samp, "outcome": lab, "measure": "c_all", "N spec": "keeps citing filings",
                           **shrink(x, "c_all", nv_keep, rng)})
    pd.DataFrame(res).to_csv(out / "h8.csv", index=False)
    pd.DataFrame(sh).to_csv(out / "h8_shrink.csv", index=False)
    s3 = study3(d.assign(cpc_subclass_code=raw.loc[d.index, "cpc_subclass_code"]), rng)
    s3.to_csv(out / "h8_study3.csv", index=False)
    a = d[d.gy.between(2008, 2012) & (d.stage == 3)]
    raw_a = raw.loc[a.index]
    c = pd.Series({"decisions_A_12th": len(a), "decisions_B": len(d), "patents_B": d.patent_id.nunique(),
                   "mean_c_all_A": raw_a.c_all.mean(), "share_cited_A": (raw_a.c_all > 0).mean(),
                   "mean_c_exam_A": raw_a.c_exam.mean(), "mean_c_rej_A": raw_a.c_rej.mean(),
                   "share_rej_A": (raw_a.c_rej > 0).mean(), "mean_n_post_A": raw_a.n_post.mean(),
                   "corr_logc_logn_A": np.corrcoef(a.c_all, a.n_post)[0, 1],
                   "corr_logc_novelty_A": np.corrcoef(a.c_all, a.novelty)[0, 1],
                   "paid_12th_A": a.paid.mean()})
    c.to_csv(out / "h8_counts.csv", header=["value"])
    with pd.option_context("display.width", 220, "display.max_rows", 500):
        print(c.round(4).to_string())
        print(pd.DataFrame(sh).round(3).to_string())
        print(s3.round(4).to_string())


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
