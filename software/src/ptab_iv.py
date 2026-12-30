"""PTAB survival corrected for petition selection (design and rule in README.md, written
before this ran).

  wave        every case on a patent filed within 180 days of its first suit, first suit
              2012-09-16 .. 2019-06-30; its defendants are the cases' docket defendants
  petition    an AIA trial on the patent filed within 15 months of the wave's first suit;
              it is a defendant's own when the petitioner key equals the defendant key
  third party Unified Patents, RPX, Askeladden / The Clearing House, Patent Quality
              Assurance, Coalition for Affordable Drugs: credited to every defendant sued
              on the patent in the 24 months before the petition (main spec)
  Z           defendant's leave-one-out petition share over its other (defendant, patent)
              pairs, max over the wave's defendants; all patents, not only core, score Z

Selection: probit FWD ~ Z + q_z + controls; outcome: survived ~ q_z + controls + IMR among
FWDs (Heckit, 500 patent bootstraps). Lee bounds: high- vs low-Q survival among FWDs.

Q is the Q index (default) or q_claim, the claim-text score from q_claim.py; the sample is
core patents (default) or every software-sample patent ("all").

Writes OUT/ptab_iv[_QSRC_SAMPLE].csv and OUT/ptab_iv[_QSRC_SAMPLE]_counts.csv.

Usage: python src/ptab_iv.py WORK_DIR OUT_DIR [q|q_claim] [core|all]
"""

import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import statsmodels.api as sm
from scipy.stats import norm as N

sys.path.insert(0, str(Path(__file__).parent))
from common import CSV, firm_key  # noqa: E402

AIA = ("IPR", "CBM", "PGR")
START, END = "2012-09-16", "2019-06-30"
THIRD = "unified patents|\\brpx\\b|askeladden|clearing house|patent quality assurance|coalition for affordable"
MIN_PAIRS = 3


def build(work: Path, qsrc: str, sample: str) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    con = duckdb.connect()
    con.execute("SET memory_limit='6GB'; SET threads=3")
    w = lambda f: f"'{work / f}'"
    con.execute(f"""
        CREATE TABLE cases AS
        SELECT DISTINCT ltrim(patent, '0') AS patent_id, case_number, district_id,
               try_cast(date_filed AS DATE) AS dt
        FROM read_csv({w('PTLITIG__2020__patents.csv')}, {CSV})
        WHERE patent_doc_type = 'Patent' AND try_cast(date_filed AS DATE) IS NOT NULL
    """)
    con.execute(f"""
        CREATE TABLE defs AS
        SELECT DISTINCT case_number, district_id, {firm_key('name')} AS d
        FROM read_csv({w('PTLITIG__2020__names.csv')}, {CSV})
        WHERE party_type IN ('Defendant', 'Consol Defendant')
    """)
    con.execute("DELETE FROM defs WHERE d IS NULL OR d = ''")
    # waves: first suit per patent, and cases within 180 days of it
    con.execute(f"""
        CREATE TABLE first AS SELECT patent_id, min(dt) AS d0 FROM cases GROUP BY 1
        HAVING min(dt) BETWEEN DATE '{START}' AND DATE '{END}'
    """)
    con.execute("""
        CREATE TABLE wave AS
        SELECT DISTINCT c.patent_id, f.d0, x.d FROM cases c JOIN first f USING (patent_id)
        JOIN defs x USING (case_number, district_id)
        WHERE c.dt < f.d0 + INTERVAL 180 DAY
    """)
    # every (defendant, patent) pair sued in the window, dated by its first suit
    con.execute(f"""
        CREATE TABLE pairs AS
        SELECT c.patent_id, x.d, min(c.dt) AS dt FROM cases c JOIN defs x USING (case_number, district_id)
        WHERE c.dt BETWEEN DATE '{START}' AND DATE '{END}' GROUP BY 1, 2
    """)
    con.execute(f"""
        CREATE TABLE pet AS
        SELECT trial, patent_id, petition_dt::DATE AS pdt,
               {firm_key("regexp_replace(petitioner, ',? et al\\.?', '', 'i')")} AS pk,
               regexp_matches(lower(petitioner), '{THIRD}') AS third
        FROM {w('ptab_proceedings.parquet')} WHERE type IN {AIA} AND petition_dt IS NOT NULL
    """)
    # own petition: petitioner is the defendant, within 15 months of the pair's first suit
    # credited: a third-party petition within 24 months after the defendant's suit
    con.execute("""
        CREATE TABLE pair_pet AS
        SELECT p.patent_id, p.d, p.dt,
               EXISTS (SELECT 1 FROM pet t WHERE t.patent_id = p.patent_id AND t.pk = p.d
                       AND t.pdt BETWEEN p.dt AND p.dt + INTERVAL 15 MONTH) AS own,
               EXISTS (SELECT 1 FROM pet t WHERE t.patent_id = p.patent_id AND t.third
                       AND t.pdt BETWEEN p.dt AND p.dt + INTERVAL 24 MONTH) AS cred
        FROM pairs p
    """)
    pp = con.execute("SELECT * FROM pair_pet").df()
    wave = con.execute("SELECT * FROM wave").df()
    pat = con.execute(f"""
        SELECT f.patent_id, f.d0, year(f.d0) AS sy,
               EXISTS (SELECT 1 FROM pet t WHERE t.patent_id = f.patent_id
                       AND t.pdt BETWEEN f.d0 AND f.d0 + INTERVAL 15 MONTH) AS petitioned,
               EXISTS (SELECT 1 FROM pet t WHERE t.patent_id = f.patent_id AND t.third
                       AND t.pdt BETWEEN f.d0 AND f.d0 + INTERVAL 15 MONTH) AS petitioned_third,
               s.cpc_subclass, q.{qsrc} AS q
        FROM first f JOIN {w('sample.parquet')} s ON s.patent_id = f.patent_id
         AND {'s.core' if sample == 'core' else 'true'}
        LEFT JOIN {w(('q_claim' if qsrc == 'q_claim' else 'q_index') + '.parquet')} q ON q.patent_id = f.patent_id
    """).df()
    ht = con.execute(f"""
        SELECT f.patent_id, ht.htype FROM first f
        ASOF LEFT JOIN {w('spells.parquet')} sp ON sp.patent_id = f.patent_id AND sp.start_dt <= f.d0
        LEFT JOIN {w('holder_types.parquet')} ht ON ht.holder = sp.holder AND ht.yr = year(f.d0)
    """).df()
    pat = pat.merge(ht, on="patent_id", how="left")
    pat["htype"] = pat.htype.fillna("individual")
    return pp, wave, pat


def z_scores(pp: pd.DataFrame, wave: pd.DataFrame, credit: bool) -> pd.Series:
    pp = pp.copy()
    pp["y"] = (pp.own | (pp.cred if credit else False)).astype(float)
    g = pp.groupby("d").agg(n=("y", "size"), k=("y", "sum")).reset_index()
    w = wave.merge(pp[["patent_id", "d", "y"]], on=["patent_id", "d"], how="left").merge(g, on="d", how="left")
    w["y"] = w.y.fillna(0)
    w["n_o"] = w.n - 1
    w["z"] = np.where(w.n_o >= MIN_PAIRS, (w.k - w.y) / w.n_o, np.nan)
    return w.groupby("patent_id").z.max()


def heckit(d: pd.DataFrame, ctrl: list[str]) -> dict:
    Xs = sm.add_constant(d[["z", "z_miss", "q_z"] + ctrl].astype(float))
    pr = sm.Probit(d.fwd.astype(float), Xs).fit(disp=0)
    xb = Xs @ pr.params
    d = d.assign(imr=N.pdf(xb) / N.cdf(xb))
    f = d[d.fwd]
    Xo = sm.add_constant(f[["q_z", "imr"] + ctrl].astype(float))
    o = sm.OLS(f.survived.astype(float) * 100, Xo).fit()
    return {"q": o.params["q_z"], "imr": o.params["imr"], "z_probit": pr.params["z"], "n_fwd": len(f)}


def lee(d: pd.DataFrame) -> tuple[float, float, float, float]:
    f = d[d.fwd]
    hi, lo = d[d.high], d[~d.high]
    s_hi, s_lo = hi.fwd.mean(), lo.fwd.mean()
    yh, yl = f[f.high].survived.astype(float) * 100, f[~f.high].survived.astype(float) * 100
    # trim the group selected more often down to the other group's selection rate
    if s_hi >= s_lo:
        p = (s_hi - s_lo) / s_hi
        ys = np.sort(yh.to_numpy())
        k = int(round(p * len(ys)))
        lb = ys[: len(ys) - k].mean() - yl.mean()
        ub = ys[k:].mean() - yl.mean()
    else:
        p = (s_lo - s_hi) / s_lo
        ys = np.sort(yl.to_numpy())
        k = int(round(p * len(ys)))
        lb = yh.mean() - ys[k:].mean()
        ub = yh.mean() - ys[: len(ys) - k].mean()
    return lb, ub, s_hi, s_lo


def main(work: Path, out: Path, qsrc: str = "q", sample: str = "core") -> None:
    out.mkdir(parents=True, exist_ok=True)
    tag = "" if (qsrc, sample) == ("q", "core") else f"_{qsrc}_{sample}"
    pp, wave, pat = build(work, qsrc, sample)
    fwd = pd.read_parquet(work / "ptab_fwd.parquet")
    pr = pd.read_parquet(work / "ptab_proceedings.parquet", columns=["trial", "patent_id", "petition_dt", "type"])
    # FWDs on petitions inside each patent's 15-month window
    pat_d0 = pat.set_index("patent_id").d0
    pr = pr[pr.type.isin(AIA) & pr.patent_id.isin(pat_d0.index)].copy()
    pr["d0"] = pr.patent_id.map(pat_d0)
    pr = pr[(pd.to_datetime(pr.petition_dt) >= pr.d0) & (pd.to_datetime(pr.petition_dt) <= pr.d0 + pd.DateOffset(months=15))]
    fw = fwd[fwd.trial.isin(pr.trial)].copy()
    rank = {"all_unpatentable": 3, "mixed": 2, "none_unpatentable": 1}
    fw["r"] = fw.result.map(rank)
    worst = fw.dropna(subset=["r"]).groupby("patent_id").r.max()
    pat["fwd"] = pat.patent_id.isin(worst.index)
    pat["survived"] = pat.patent_id.map(worst).lt(3)
    pat = pat.dropna(subset=["q"]).reset_index(drop=True)
    pat["q_z"] = (pat.q - pat.q.mean()) / pat.q.std()
    pat["high"] = pat.q_z > pat.q_z.median()
    ctrl_df = pd.get_dummies(pat[["htype"]].assign(sy=pat.sy.astype(str)), drop_first=True, dtype=float)
    ctrl = list(ctrl_df.columns)
    pat = pd.concat([pat, ctrl_df], axis=1)

    rows, counts = [], {"patents": len(pat), "petitioned": int(pat.petitioned.sum()),
                        "petitioned_third": int(pat.petitioned_third.sum()), "fwd": int(pat.fwd.sum()),
                        "survived": int(pat[pat.fwd].survived.sum()), "pairs": len(pp),
                        "defendants": pp.d.nunique(), "own_petition_pairs": int(pp.own.sum()),
                        "credited_pairs": int((pp.cred & ~pp.own).sum())}
    rng = np.random.default_rng(7)
    for spec, credit in (("third-party credited", True), ("own petitions only", False)):
        z = pat.patent_id.map(z_scores(pp, wave, credit))
        d = pat.assign(z_miss=z.isna().astype(float), z=z.fillna(z.mean()))
        counts[f"scored_{'cred' if credit else 'own'}"] = int((d.z_miss == 0).sum())
        # first stage (linear, robust F on z) and balance
        X = sm.add_constant(d[["z", "z_miss", "q_z"] + ctrl].astype(float))
        fs = sm.OLS(d.petitioned.astype(float) * 100, X).fit(cov_type="HC1")
        bal = sm.OLS(d.q_z, sm.add_constant(d[["z", "z_miss"] + ctrl].astype(float))).fit(cov_type="HC1")
        est = heckit(d, ctrl)
        boot = []
        for _ in range(500):
            b = d.iloc[rng.integers(0, len(d), len(d))]
            try:
                boot.append(heckit(b.reset_index(drop=True), ctrl)["q"])
            except Exception:
                pass
        lo, hi = np.percentile(boot, [2.5, 97.5])
        f = d[d.fwd]
        naive = sm.OLS(f.survived.astype(float) * 100, sm.add_constant(f[["q_z"] + ctrl].astype(float))).fit(cov_type="HC1")
        lb, ub, s_hi, s_lo = lee(d)
        rows += [
            {"spec": spec, "term": "first stage: petition (pp) per unit Z", "coef": fs.params["z"],
             "se": fs.bse["z"], "F": (fs.params["z"] / fs.bse["z"]) ** 2, "n": len(d)},
            {"spec": spec, "term": "balance: q_z per unit Z", "coef": bal.params["z"], "se": bal.bse["z"], "n": len(d)},
            {"spec": spec, "term": "probit FWD on Z", "coef": est["z_probit"], "n": len(d)},
            {"spec": spec, "term": "survived | FWD, naive (pp per SD q)", "coef": naive.params["q_z"],
             "se": naive.bse["q_z"], "lo": naive.conf_int().loc["q_z", 0], "hi": naive.conf_int().loc["q_z", 1],
             "n": est["n_fwd"]},
            {"spec": spec, "term": "survived | FWD, Heckit (pp per SD q)", "coef": est["q"], "lo": lo, "hi": hi,
             "n": est["n_fwd"], "boot_ok": len(boot)},
            {"spec": spec, "term": "IMR coefficient", "coef": est["imr"], "n": est["n_fwd"]},
            {"spec": spec, "term": "Lee bounds: high- minus low-Q survival (pp)", "lo": lb, "hi": ub,
             "n": est["n_fwd"], "fwd_rate_high": s_hi, "fwd_rate_low": s_lo},
        ]
    res = pd.DataFrame(rows)
    res.to_csv(out / f"ptab_iv{tag}.csv", index=False)
    pd.Series(counts).to_csv(out / f"ptab_iv{tag}_counts.csv", header=["value"])
    with pd.option_context("display.width", 220):
        print(pd.Series(counts).to_string())
        print(res.round(3).to_string())


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), *sys.argv[3:5])
