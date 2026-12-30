"""Claim-construction merits pilot: do pre-grant claim measures predict Markman rulings?
Rules: README.md, "Claim-construction merits" (written before any ruling was joined to a
measure).

  M1  disputed terms the court resolved for one side: 100 x (court adopted the patentee's
      proposal), on one measure at a time, judge fixed effects, clustered by case.
  M2  disputed terms the court decided: 100 x indefinite (M2a), 100 x (indefinite or
      means-plus-function) (M2b); governing version keeps terms the challenger's own
      proposal attacked as indefinite or under 112(f).

Measures are z-scored over all core patents (features.parquet); q applies the Phase 3
weights (output/core/q_weights.csv) and is re-standardized over core.

Writes OUT/markman_m1.csv, markman_m2.csv, markman_checks.csv, markman_counts.csv,
markman_selection.csv.

Usage: python src/markman.py WORK_DIR EXPORT_DIR PRICE_DIR OUT_DIR
"""

import re
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyfixest as pf

MEAS = ["log_first_words", "narrowing", "n_indep", "leniency", "q"]
SIGN_M1 = {"narrowing": -1, "leniency": -1, "q": 1}           # predicted signs; others none
SIGN_M2 = {"log_first_words": -1, "leniency": 1, "q": -1}
BAND = {"M1": 5.0, "M2": 3.0}

# Cases whose patentee is the named defendant (declaratory judgment), flagged from the
# caption before outcomes were joined. Cases where both sides assert patents are resolved
# patent by patent from the assignee printed on the patent.
PATENTEE_DEFENDANT = {"cand-4:11-cv-06591",   # Netflix v. Rovi: Netflix sued for a DJ on Rovi's patents
                      "cand-3:20-cv-01858"}   # Cisco v. Capella Photonics: DJ on Capella's patents
BOTH_SIDES = {"cand-5:11-cv-01846": ("apple", "samsung"),   # Apple v. Samsung
              "cand-5:12-cv-00630": ("apple", "samsung"),
              "cand-3:07-cv-05488": ("sun micro", "network appliance|netapp")}   # Sun v. NetApp
CHALLENGE = re.compile(r"indefinite|\b112\b|means[- ]plus[- ]function|112\s*\(?f|112\s*¶\s*6", re.I)


def holm(p: pd.Series) -> pd.Series:
    order = p.sort_values().index
    m = len(p)
    adj, run = {}, 0.0
    for i, k in enumerate(order):
        run = max(run, min(1.0, (m - i) * p[k]))
        adj[k] = run
    return pd.Series(adj)[p.index]


def load_measures(work: Path, wpath: Path) -> pd.DataFrame:
    f = pd.read_parquet(work / "features.parquet")
    f["log_first_words"] = np.log(f.first_words)
    f["n_indep"] = f.n_indep.astype(float)
    w = pd.read_csv(wpath, index_col=0).iloc[:, 0]
    for c in MEAS[:4]:
        f[c + "_raw"] = f[c]
        f[c] = (f[c] - f[c].mean()) / f[c].std()
    f["q"] = sum(f[c] * w[c + "_z"] for c in MEAS[:4])
    f["q"] = (f.q - f.q.mean()) / f.q.std()
    return f


def patentee_side(r: pd.Series, assignee: dict) -> str:
    if r.case_id in PATENTEE_DEFENDANT:
        return "defendant"
    if r.case_id in BOTH_SIDES:
        p_pat, d_pat = BOTH_SIDES[r.case_id]
        a = assignee.get(r.patent_no, "")
        if re.search(p_pat, a):
            return "plaintiff"
        if re.search(d_pat, a):
            return "defendant"
        return "unknown"
    return "plaintiff"


def fit(df: pd.DataFrame, y: str, x: str, fe: str = "judge", cl: str = "case_id") -> dict:
    d = df.dropna(subset=[x, y])
    if d[y].nunique() < 2 or len(d) < 10:
        return {"n": len(d)}
    m = pf.feols(f"{y} ~ {x} | {fe}", d, vcov={"CRV1": cl})
    t = m.tidy().loc[x]
    return {"est": t.Estimate, "se": t["Std. Error"], "lo": t["2.5%"], "hi": t["97.5%"], "p": t["Pr(>|t|)"],
            "n": m._N, "cases": d.case_id.nunique(), "patents": d.patent_no.nunique(),
            "mde": 2.8 * t["Std. Error"], "mean_y": d[y].mean()}


def verdict(r: dict, sign: int | None, band: float) -> str:
    if "est" not in r:
        return "NO DATA"
    if r["p_holm"] < 0.05 and r["lo"] * r["hi"] > 0:
        if sign is None:
            return "EFFECT"
        return "SUPPORT" if np.sign(r["est"]) == sign else "WRONG SIGN"
    if r["lo"] > -band and r["hi"] < band:
        return "NO EFFECT OF PRACTICAL SIZE"
    return "UNDERPOWERED"


def main(work: Path, exp: Path, pdir: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    f = load_measures(work, out / "q_weights.csv" if (out / "q_weights.csv").exists()
                      else Path(__file__).parents[1] / "output/core/q_weights.csv")
    core = set(f.patent_id)
    cases = pd.read_csv(exp / "cases.csv", dtype=str)
    rul = pd.read_csv(exp / "rulings.csv", dtype=str)
    norm = lambda s: re.sub(r"[^0-9RE]", "", str(s).upper()) if pd.notna(s) else ""  # noqa: E731
    # a term may name several patents ("7802310;8099420"): keep the core ones, and give the
    # term the mean of their measures
    rul["core_list"] = rul.patent_no.fillna("").map(lambda s: [norm(p) for p in s.split(";") if norm(p) in core])
    rul["patent_no"] = rul.core_list.map(lambda l: l[0] if l else "")
    cases["core_pats"] = cases.patent_no.fillna("").map(lambda s: [norm(p) for p in s.split(";") if norm(p) in core])
    single = {r.case_id: r.core_pats[0] for r in cases.itertuples() if len(r.core_pats) == 1}
    blank = rul.patent_no == ""
    rul.loc[blank, "patent_no"] = rul.loc[blank, "case_id"].map(single).fillna("")
    rul.loc[blank, "core_list"] = rul.loc[blank, "patent_no"].map(lambda p: [p] if p else [])
    order_cases = set(cases.case_id[cases.construction_order_on_recap == "True"])

    asg = pd.read_parquet(work / "g_assignee0_raw.parquet") if (work / "g_assignee0_raw.parquet").exists() else None
    assignee = {} if asg is None else dict(zip(asg.patent_id, asg.org.fillna("").str.lower()))

    r = rul[rul.case_id.isin(order_cases) & (rul.status == "disputed") & rul.patent_no.isin(core)].copy()
    r["patentee"] = r.apply(patentee_side, axis=1, assignee=assignee)
    r = r[r.patentee != "unknown"]
    fm = f.set_index("patent_id")[MEAS]
    mm = pd.DataFrame([fm.loc[l].mean() for l in r.core_list], index=r.index)
    r = pd.concat([r, mm], axis=1)
    r["n_core_patents"] = r.core_list.map(len)
    r["judge"] = r.judge.fillna(r.court)

    # M1
    m1 = r[r.side_adopted.isin(["plaintiff", "defendant"])].copy()
    m1["y"] = 100.0 * (m1.side_adopted == m1.patentee)
    # M2
    dec = r[~r.ruling.isin(["agreed", "not_reached"]) & r.ruling.notna()].copy()
    dec["y2a"] = 100.0 * (dec.ruling == "indefinite")
    dec["y2b"] = 100.0 * dec.ruling.isin(["indefinite", "means_plus_function"])
    chal = np.where(dec.patentee == "plaintiff", dec.defendant_proposal, dec.plaintiff_proposal)
    dec["challenged"] = [bool(CHALLENGE.search(str(c))) for c in chal]
    m2c = dec[dec.challenged]

    counts = pd.Series({
        "core patents named in export rulings": rul.patent_no.isin(core).sum() and rul.loc[rul.patent_no.isin(core), "patent_no"].nunique(),
        "core patents named in export cases": len({p for ps in cases.core_pats for p in ps}),
        "M1 rulings": len(m1), "M1 cases": m1.case_id.nunique(), "M1 patents": m1.patent_no.nunique(),
        "M1 judges": m1.judge.nunique(), "M1 courts": m1.court.nunique(),
        "M1 coverage-judge labels": (m1.side_source == "judges").sum(),
        "M1 patentee share (%)": m1.y.mean(),
        "M1 rulings with all measures": m1.dropna(subset=MEAS).shape[0],
        "M2 decided terms": len(dec), "M2 indefinite": int(dec.y2a.sum() / 100),
        "M2 means-plus-function": int((dec.ruling == "means_plus_function").sum()),
        "M2 challenged terms": len(m2c), "M2 challenged held indefinite or MPF": int(m2c.y2b.sum() / 100),
        "M1 terms naming 2+ core patents": (m1.n_core_patents > 1).sum(),
        "DJ/both-sides rulings in M1": m1.case_id.isin(PATENTEE_DEFENDANT | set(BOTH_SIDES)).sum(),
    })
    counts.to_csv(out / "markman_counts.csv", header=["value"])
    print(counts.to_string())

    def table(df, y, signs, band, label):
        res = {x: fit(df, y, x) for x in MEAS}
        tab = pd.DataFrame(res).T
        if "p" in tab:
            ok = tab.p.notna()
            tab.loc[ok, "p_holm"] = holm(tab.loc[ok, "p"].astype(float))
        tab["predicted"] = [signs.get(x, 0) for x in tab.index]
        tab["verdict"] = [verdict(tab.loc[x].to_dict(), signs.get(x), band) for x in tab.index]
        tab.insert(0, "outcome", label)
        return tab

    t1 = table(m1, "y", SIGN_M1, BAND["M1"], "M1: patentee side adopted")
    t2 = pd.concat([table(m2c, "y2b", SIGN_M2, BAND["M2"], "M2b challenged (governs)"),
                    table(m2c, "y2a", SIGN_M2, BAND["M2"], "M2a challenged"),
                    table(dec, "y2b", SIGN_M2, BAND["M2"], "M2b all decided"),
                    table(dec, "y2a", SIGN_M2, BAND["M2"], "M2a all decided")])
    t1.to_csv(out / "markman_m1.csv")
    t2.to_csv(out / "markman_m2.csv")
    print(t1.round(3).to_string())
    print(t2.round(3).to_string())

    # checks, no verdict
    chk = []
    m1n = r[r.side_adopted.isin(["plaintiff", "defendant", "neither"])].copy()
    m1n["y"] = 100.0 * (m1n.side_adopted == m1n.patentee)
    for x in MEAS:
        chk.append({"check": "court effects", "x": x, **fit(m1, "y", x, fe="court")})
        chk.append({"check": "cluster by patent", "x": x, **fit(m1, "y", x, cl="patent_no")})
        chk.append({"check": "coverage-judge labels only", "x": x, **fit(m1[m1.side_source == "judges"], "y", x)})
        chk.append({"check": "neither = patentee loss", "x": x, **fit(m1n, "y", x)})
    d = m1.dropna(subset=MEAS[:4])
    mj = pf.feols(f"y ~ {' + '.join(MEAS[:4])} | judge", d, vcov={"CRV1": "case_id"})
    for x, t in mj.tidy().iterrows():
        chk.append({"check": "four indicators jointly", "x": x, "est": t.Estimate, "se": t["Std. Error"],
                    "lo": t["2.5%"], "hi": t["97.5%"], "p": t["Pr(>|t|)"], "n": mj._N})
    ck = pd.DataFrame(chk)
    ck.to_csv(out / "markman_checks.csv", index=False)
    print(ck.round(3).to_string())

    # selection: raw means and z means
    lit = set(pd.read_csv(pdir / "price_patents.csv", dtype=str).patent_id) if (pdir / "price_patents.csv").exists() else set()
    named = {p for ps in cases.core_pats for p in ps} | set(rul.patent_no[rul.patent_no.isin(core)])
    groups = {"all core": f, "litigated core (PTLITIG to 2020)": f[f.patent_id.isin(lit)],
              "core named in Markmanator export": f[f.patent_id.isin(named)],
              "M1 patents": f[f.patent_id.isin(set(m1.patent_no))]}
    sel = pd.DataFrame({g: {**{x: d[x].mean() for x in MEAS}, **{x + "_raw": d[x + "_raw"].mean() for x in MEAS[:4]},
                            "gy": d.gy.mean(), "n": len(d)} for g, d in groups.items()}).T
    sel.to_csv(out / "markman_selection.csv")
    print(sel.round(3).to_string())


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]))
