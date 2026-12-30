"""Phase 3 opener: which software patents lapse at the first maintenance fee, comparing
patents within one holder.

The first fee falls due 3.5 years after grant. A patent its holder lets lapse there is
worth less to that holder than the fee (about $1,600 for a large entity), so lapse marks
near-zero W. H1 showed that renewal is largely the holder's habit, so every model here
compares patents held by the same holder and granted in the same year
(holder x grant-year fixed effects), plus CPC subclass x grant-year cells and entity
status at filing. The question is then whether pre-grant indicators of Q (features.py) sort
patents within a holder's own portfolio.

Effects are percentage points of lapse per standard deviation of the indicator, with
95% intervals clustered by holder. The same models without holder effects show how much
of each indicator's raw association is holder sorting.

The multiplicative check: if value is a product of scope and validity, scope should
matter less for patents Alice made vulnerable, so the scope x vulnerability
interaction on lapse should be positive for decisions due after Alice.

Writes OUT/lapse.csv.

Usage: python src/lapse.py WORK_DIR OUT_DIR
"""

import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import pyfixest as pf

IND = {
    "log_first_words": "Words in first independent claim (log; more = narrower)",
    "log_min_words": "Words in shortest independent claim (log)",
    "n_indep": "Independent claims",
    "narrowing": "Narrowing in examination (log words, grant minus publication)",
    "leniency": "Examiner leniency",
    "alice_p": "Alice vulnerability (pre-Alice grants)",
}


def load(work: Path) -> pd.DataFrame:
    con = duckdb.connect()
    d = con.execute(f"""
        SELECT d.patent_id, d.paid, d.entity, d.holder, d.htype, d.due_dt, year(d.due_dt) AS due_y,
               f.* EXCLUDE (patent_id)
        FROM '{work}/decisions.parquet' d JOIN '{work}/features.parquet' f USING (patent_id)
        WHERE d.stage = 1 AND d.due_dt <= TIMESTAMP '2026-04-19'
    """).df()
    d["lapse"] = 100 * (1 - d.paid.astype(float))
    d["log_first_words"] = np.log(d.first_words)
    d["log_min_words"] = np.log(d.min_words)
    # entity status at filing (PatEx); the status recorded with the fee event is
    # missing exactly when the fee was not paid, so it cannot be a control
    d["entity"] = d.entity_type.fillna("?")
    d["hg"] = d.holder + "_" + d.gy.astype(str)
    d["sg"] = d.cpc_subclass + "_" + d.gy.astype(str)
    for c in IND:
        d[c + "_z"] = (d[c] - d[c].mean()) / d[c].std()
    return d


def fit(d: pd.DataFrame, rhs: list[str], fe: str):
    cols = ["lapse", "holder", "hg", "sg", "entity"] + rhs
    m = pf.feols(f"lapse ~ {' + '.join(rhs)} | {fe}", data=d.dropna(subset=cols)[cols],
                 vcov={"CRV1": "holder"})
    return m


def rows(m, label: str, spec: str) -> list[dict]:
    t = m.tidy()
    return [{"spec": spec, "model": label, "term": k, "pp_per_sd": r.Estimate, "se": r["Std. Error"],
             "lo": r["2.5%"], "hi": r["97.5%"], "n": m._N} for k, r in t.iterrows()]


def main(work: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    d = load(work)
    print(f"stage-1 decisions {len(d):,}; lapse rate {d.lapse.mean():.1f}%")
    res = []
    within, raw = "hg + sg + entity", "sg + entity"
    for c in IND:
        z = c + "_z"
        res += rows(fit(d, [z], within), "alone", "within holder x grant year")
        res += rows(fit(d, [z], raw), "alone", "across holders")
    joint = [c + "_z" for c in ["log_first_words", "n_indep", "narrowing", "leniency"]]
    res += rows(fit(d, joint, within), "joint", "within holder x grant year")
    res += rows(fit(d, joint, raw), "joint", "across holders")
    # by holder type: does scope sort lapses for NPE-held patents too?
    for ht in ["operating", "npe"]:
        res += rows(fit(d[d.htype == ht], joint, within), f"joint, {ht} holders", "within holder x grant year")
    # multiplicative check, decisions due after Alice on pre-Alice grants
    a = d[(d.due_dt >= "2014-06-19") & d.alice_p.notna()].copy()
    a["scope_x_alice"] = a.log_first_words_z * a.alice_p_z
    res += rows(fit(a, ["log_first_words_z", "alice_p_z", "scope_x_alice"], within),
                "scope x Alice, due after Alice", "within holder x grant year")
    r = pd.DataFrame(res)
    r["label"] = r.term.str.replace("_z$", "", regex=True).map(IND).fillna(r.term)
    r.to_csv(out / "lapse.csv", index=False)
    with pd.option_context("display.width", 200):
        print(r[["spec", "model", "term", "pp_per_sd", "lo", "hi", "n"]].round(3).to_string())
    desc = pd.DataFrame([{"decisions": len(d), "lapse_pct": d.lapse.mean(), "holders": d.holder.nunique(),
                          **{f"sd_{c}": d[c].std() for c in IND}, **{f"n_{c}": d[c].notna().sum() for c in IND}}])
    desc.T.to_csv(out / "lapse_descriptives.csv", header=["value"])


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
