"""Pilot models 1-6: does early forward citation predict litigation (and 12th-year renewal)
for G06F patents filed 2001-2010?

Linear probability models with fixed effects (pyfixest), errors clustered by first assignee.
Coefficients are in percentage points per unit of log(1 + citations). AUC is computed from
each model's fitted values, so it includes what the fixed effects and controls explain;
`auc_cites_only` ranks patents by the citation regressor alone.

Usage: python src/models.py PILOT_PARQUET OUT_DIR
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyfixest as pf
from sklearn.metrics import roc_auc_score

CONTROLS = "log_claims + log_backward + log_family + C(asg_type)"


def load(path: Path) -> pd.DataFrame:
    d = pd.read_parquet(path)
    if "excluded" in d:
        d = d[~d.excluded]
    for c in ["cites5", "cites5_pre", "c5_exam", "c5_appl", "c5_self", "c5_exam_w", "rej5",
              "cites5_pref", "c5f_exam", "c5f_appl", "c5f_self",
              "c5u_exam", "c5u_appl", "c5u_self", "c5u_exam_w", "rej5u"]:
        d[f"l_{c}"] = np.log1p(d[c])
    d["log_claims"] = np.log(d.num_claims.clip(lower=1))
    d["log_backward"] = np.log1p(d.backward)
    d["log_family"] = np.log1p(d.family_links)
    d["asg_type"] = np.where(d.small_entity, "small", "large") + "_" + d.assignee_type.astype(str)
    d["grp_fy"] = d.cpc_group + "_" + d.filing_year.astype(str)
    d["lit"] = d.litigated.astype(float) * 100
    d["renew12"] = d.paid12.astype(float) * 100
    d["cluster"] = np.where(d.assignee_id == "", "none_" + d.patent_id, d.assignee_id)
    return d


def specs(y: str) -> list[tuple[str, str, list[str], str]]:
    """(label, formula, citation regressors, sample)"""
    if y == "renew12":
        # renewal is decided after the 5-year window, so no pre-suit censoring
        return [
            ("1 raw 5-yr cites", f"{y} ~ l_cites5 | grp_fy", ["l_cites5"], "all"),
            ("3 split by citer type", f"{y} ~ l_c5u_exam + l_c5u_appl + l_c5u_self | grp_fy",
             ["l_c5u_exam", "l_c5u_appl", "l_c5u_self"], "all"),
            ("4 + claims, backward, family, applicant",
             f"{y} ~ l_c5u_exam + l_c5u_appl + l_c5u_self + {CONTROLS} | grp_fy",
             ["l_c5u_exam", "l_c5u_appl", "l_c5u_self"], "all"),
            ("5 examiner cites reweighted by examiner propensity",
             f"{y} ~ l_c5u_exam_w + l_c5u_appl + l_c5u_self + {CONTROLS} | grp_fy",
             ["l_c5u_exam_w", "l_c5u_appl", "l_c5u_self"], "all"),
            ("6a model 4 on grants 2008-2012",
             f"{y} ~ l_c5u_exam + l_c5u_appl + l_c5u_self + {CONTROLS} | grp_fy",
             ["l_c5u_exam", "l_c5u_appl", "l_c5u_self"], "oa"),
            ("6b + rejection-grounded cites (102/103)",
             f"{y} ~ l_rej5u + l_c5u_exam + l_c5u_appl + l_c5u_self + {CONTROLS} | grp_fy",
             ["l_rej5u", "l_c5u_exam", "l_c5u_appl", "l_c5u_self"], "oa"),
        ]
    return [
        ("1 raw 5-yr cites", f"{y} ~ l_cites5 | grp_fy", ["l_cites5"], "all"),
        ("2 pre-suit cites only", f"{y} ~ l_cites5_pre | grp_fy", ["l_cites5_pre"], "all"),
        ("2f pre-suit, by citing filing date", f"{y} ~ l_cites5_pref | grp_fy",
         ["l_cites5_pref"], "all"),
        ("3 split by citer type",
         f"{y} ~ l_c5_exam + l_c5_appl + l_c5_self | grp_fy",
         ["l_c5_exam", "l_c5_appl", "l_c5_self"], "all"),
        ("4 + claims, backward, family, applicant",
         f"{y} ~ l_c5_exam + l_c5_appl + l_c5_self + {CONTROLS} | grp_fy",
         ["l_c5_exam", "l_c5_appl", "l_c5_self"], "all"),
        ("4f model 4, pre-suit by citing filing date",
         f"{y} ~ l_c5f_exam + l_c5f_appl + l_c5f_self + {CONTROLS} | grp_fy",
         ["l_c5f_exam", "l_c5f_appl", "l_c5f_self"], "all"),
        ("5 examiner cites reweighted by examiner propensity",
         f"{y} ~ l_c5_exam_w + l_c5_appl + l_c5_self + {CONTROLS} | grp_fy",
         ["l_c5_exam_w", "l_c5_appl", "l_c5_self"], "all"),
        ("6a model 4 on grants 2008-2012",
         f"{y} ~ l_c5_exam + l_c5_appl + l_c5_self + {CONTROLS} | grp_fy",
         ["l_c5_exam", "l_c5_appl", "l_c5_self"], "oa"),
        ("6b + rejection-grounded cites (102/103)",
         f"{y} ~ l_rej5 + l_c5_exam + l_c5_appl + l_c5_self + {CONTROLS} | grp_fy",
         ["l_rej5", "l_c5_exam", "l_c5_appl", "l_c5_self"], "oa"),
    ]


def run(d: pd.DataFrame, y: str) -> pd.DataFrame:
    rows = []
    for label, fml, regs, sample in specs(y):
        s = d if sample == "all" else d[d.grant_year.between(2008, 2012)]
        if y == "renew12":
            s = s[s.grant_year <= 2014]  # 12th-year fee due by mid-2026
        s = s.reset_index(drop=True)
        m = pf.feols(fml, data=s, vcov={"CRV1": "cluster"})
        t = m.tidy()
        fitted = m.predict()
        obs = s[y].to_numpy()[: len(fitted)] if len(fitted) == len(s) else None
        auc_fit = roc_auc_score(obs > 0, fitted) if obs is not None else np.nan
        for r in regs:
            rows.append({
                "outcome": y, "model": label, "term": r,
                "beta_pp": t.loc[r, "Estimate"], "se": t.loc[r, "Std. Error"],
                "ci_low": t.loc[r, "2.5%"], "ci_high": t.loc[r, "97.5%"],
                "n": m._N, "mean_y_pct": s[y].mean(),
                "auc_model": auc_fit,
                "auc_cites_only": roc_auc_score(s[y] > 0, s[r]),
            })
    return pd.DataFrame(rows)


def main(data: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    d = load(data)
    res = pd.concat([run(d, "lit"), run(d, "renew12")], ignore_index=True)
    res.to_csv(out / "models.csv", index=False)
    pd.set_option("display.width", 200)
    pd.set_option("display.max_rows", 200)
    print(f"{len(d):,} patents; litigated {d.litigated.mean():.2%}")
    print(res.drop(columns=["se"]).round(3).to_string(index=False))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
