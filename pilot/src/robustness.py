"""Robustness checks on the pilot (plan doc, Phasing step 2).

1. Matched cohorts instead of placebo cut dates: each litigated patent is compared with up to
   ten patents in the same CPC group and grant quarter that had not been sued by its suit date,
   all censored at that same date.
2. Examiner effects: focal-examiner fixed effects; examiner citations reweighted by citing-
   examiner fixed effects; distinct citing examiners; citations by the focal patent's own
   examiner dropped.
3. Fuzzy firm matching (a firm key built from the normalized name) for self citations,
   defendant overlap and original-assignee plaintiffs.

Needs WORK/pilot.duckdb from build.py and the WORK parquet files followups.py uses.

Usage: python src/robustness.py WORK_DIR OUT_DIR PILOT_PARQUET
"""

import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import pyfixest as pf
from sklearn.metrics import roc_auc_score

sys.path.insert(0, str(Path(__file__).parent))
import models  # noqa: E402
from followups import norm  # noqa: E402

CONTROLS = models.CONTROLS
TYPES = ["exam", "appl", "self"]

# First words too generic to identify a firm on their own (places, sectors, common adjectives);
# a name starting with one of these keys on its first two words instead.
GENERIC = """university universite universit universitat universidad institute institut state
national international american united global general first new next one high open universal
advanced applied integrated intelligent innovative interactive digital data information
electronic electronics silicon micro mobile network wireless internet cloud cyber software
media secure smart virtual power quantum research intellectual business medical health board
blue red green alpha delta king west western east eastern north northern south southern
shenzhen beijing shanghai hangzhou dongguan guangzhou guangdong zhejiang suzhou china hong
korea japan nippon kabushiki cambridge texas california st ip at johnson thomson""".split()


def firm_key(col: str) -> str:
    """SQL for a firm key: the first word of the normalized name when it is distinctive,
    otherwise the first two words. 'amazon technologies' and 'amazon com' both key to 'amazon'."""
    n = norm(col)
    stop = ", ".join(f"'{w}'" for w in GENERIC)
    return (f"(CASE WHEN length(split_part({n}, ' ', 1)) >= 2 "
            f"AND split_part({n}, ' ', 1) NOT IN ({stop}) THEN split_part({n}, ' ', 1) "
            f"ELSE split_part({n}, ' ', 1) || ' ' || split_part({n}, ' ', 2) END)")


def connect(work: Path) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect(str(work / "pilot.duckdb"), read_only=True)
    con.execute("SET memory_limit='12GB'; SET preserve_insertion_order=false")
    return con


def fe_fit(d, y, rhs, regs, label, fe="grp_fy"):
    m = pf.feols(f"{y} ~ {rhs} | {fe}", data=d, vcov={"CRV1": "cluster"})
    t = m.tidy()
    return [{"check": label, "outcome": y, "term": r, "beta_pp": t.loc[r, "Estimate"],
             "ci_low": t.loc[r, "2.5%"], "ci_high": t.loc[r, "97.5%"], "n": m._N,
             "mean_y_pct": d[y].mean()} for r in regs]


# ---------------------------------------------------------------- 1 matched cohorts
def matched_cohorts(con, d: pd.DataFrame, k: int = 10) -> pd.DataFrame:
    con.register("elig", d[["patent_id", "cpc_group", "patent_date"]])
    sets = con.execute(f"""
        WITH e AS (
          SELECT e.patent_id, e.cpc_group, e.patent_date::DATE AS patent_date,
                 year(e.patent_date::DATE) * 10 + quarter(e.patent_date::DATE) AS gq, l.first_suit
          FROM elig e LEFT JOIN litig l USING (patent_id)
        ), cases AS (
          SELECT * FROM e WHERE first_suit IS NOT NULL AND first_suit >= patent_date
        ), pool AS (
          -- risk set: same group and grant quarter, not sued by the case's suit date
          SELECT c.patent_id AS set_id, c.first_suit AS cut_date, x.patent_id,
                 row_number() OVER (PARTITION BY c.patent_id
                                    ORDER BY hash(c.patent_id || x.patent_id)) AS r
          FROM cases c JOIN e x ON x.cpc_group = c.cpc_group AND x.gq = c.gq
           AND x.patent_id <> c.patent_id
           AND (x.first_suit IS NULL OR x.first_suit > c.first_suit)
        )
        SELECT patent_id AS set_id, first_suit AS cut_date, patent_id, 1 AS is_case FROM cases
        UNION ALL
        SELECT set_id, cut_date, patent_id, 0 FROM pool WHERE r <= {k}
    """).df()
    con.register("sets", sets)
    counts = con.execute("""
        SELECT s.set_id, s.patent_id,
          count(f.citing) FILTER (WHERE fs.citing IS NULL AND f.cat = 'E') AS m_exam,
          count(f.citing) FILTER (WHERE fs.citing IS NULL AND f.cat <> 'E') AS m_appl,
          count(f.citing) FILTER (WHERE fs.citing IS NOT NULL) AS m_self
        FROM sets s JOIN focal fo USING (patent_id)
        LEFT JOIN fwd f ON f.cited = s.patent_id AND f.citing_date < s.cut_date
         AND f.citing_date <= fo.patent_date + INTERVAL 5 YEAR
        LEFT JOIN fwd_self fs ON fs.citing = f.citing AND fs.cited = f.cited
        GROUP BY 1, 2
    """).df()
    m = sets.merge(counts, on=["set_id", "patent_id"], how="left").fillna(
        {f"m_{t}": 0 for t in TYPES})
    m = m.merge(d[["patent_id", "log_claims", "log_backward", "log_family", "asg_type", "cluster"]],
                on="patent_id")
    m = m[m.groupby("set_id").is_case.transform("sum").eq(1)
          & m.groupby("set_id").is_case.transform("size").gt(1)].reset_index(drop=True)
    for t in TYPES:
        m[f"l_m_{t}"] = np.log1p(m[f"m_{t}"])
    m["case"] = m.is_case * 100.0
    return m


def cohort_tests(m: pd.DataFrame) -> list[dict]:
    rows = []
    m["l_m_all"] = np.log1p(m[[f"m_{t}" for t in TYPES]].sum(axis=1))
    rows += fe_fit(m, "case", "l_m_all", ["l_m_all"], "1a matched cohort: all pre-suit cites",
                   fe="set_id")
    rows += fe_fit(m, "case", f"l_m_exam + l_m_appl + l_m_self + {CONTROLS}",
                   ["l_m_exam", "l_m_appl", "l_m_self"],
                   "1b matched cohort: by type + controls", fe="set_id")
    # within-set rank: share of sets in which the sued patent has more pre-suit cites than
    # the median control (ties count half)
    tot = m.assign(c=m.l_m_all)
    case = tot[tot.is_case == 1].set_index("set_id").c
    med = tot[tot.is_case == 0].groupby("set_id").c.median()
    j = pd.concat([case, med], axis=1, keys=["case", "med"]).dropna()
    win = ((j.case > j.med) + 0.5 * (j.case == j.med)).mean()
    rows.append({"check": "1c matched cohort: sued patent above control median", "outcome": "share",
                 "term": "share_sets", "beta_pp": win * 100, "n": len(j),
                 "mean_y_pct": float((m.is_case == 0).groupby(m.set_id).sum().mean())})
    return rows


# ---------------------------------------------------------------- 2 examiner effects
def citing_examiner_fe(con, work: Path) -> pd.DataFrame:
    """Examiner fixed effects in examiner-added citations per granted patent, net of art group
    x grant-year means, shrunk toward zero (empirical Bayes). Returns examiner, alpha, mu."""
    x = con.execute(f"""
        SELECT w.examiner, w.art_group || '_' || w.yr AS agy, coalesce(n.n_e, 0) AS n_e
        FROM exam_w w
        LEFT JOIN (SELECT patent_id, count(*) FILTER (WHERE cat = 'E') AS n_e
                   FROM read_parquet('{work / 'citation.parquet'}') GROUP BY 1) n USING (patent_id)
    """).df()
    x["mu"] = x.groupby("agy").n_e.transform("mean")
    x["res"] = x.n_e - x.mu
    g = x.groupby("examiner").res.agg(["mean", "var", "size"])
    s2 = x.res.var() - g["mean"].var()  # within-examiner noise, approx
    tau2 = max(g["mean"].var() - (s2 / g["size"]).mean(), 1e-9)
    g["alpha"] = g["mean"] * tau2 / (tau2 + s2 / g["size"])
    mu = x.groupby("examiner").mu.mean()
    return pd.DataFrame({"alpha": g.alpha, "mu": mu}).reset_index()


def examiner_counts(con, work: Path) -> pd.DataFrame:
    fe = citing_examiner_fe(con, work)
    con.register("exfe", fe)
    return con.execute("""
        WITH fe AS (SELECT examiner, alpha, mu FROM exfe),
        cw AS (
          SELECT w.patent_id, w.examiner,
                 greatest(0.25, least(4.0, fe.mu / greatest(fe.mu + fe.alpha, 0.05))) AS wfe
          FROM exam_w w JOIN fe USING (examiner)
        ), ex AS (
          SELECT f.cited AS patent_id, f.citing, cw.examiner AS citing_examiner, cw.wfe
          FROM fwd f JOIN focal fo ON fo.patent_id = f.cited JOIN cut ct ON ct.patent_id = f.cited
          LEFT JOIN fwd_self s USING (citing, cited)
          LEFT JOIN cw ON cw.patent_id = f.citing
          WHERE f.cat = 'E' AND s.citing IS NULL AND f.citing_date < ct.cut_date
            AND f.citing_date <= fo.patent_date + INTERVAL 5 YEAR
        )
        SELECT fo.patent_id, any_value(own.examiner) AS focal_examiner,
          coalesce(sum(ex.wfe), 0) AS exam_fe_w,
          count(DISTINCT ex.citing_examiner) AS exam_distinct,
          count(ex.citing) FILTER (WHERE ex.citing_examiner IS DISTINCT FROM own.examiner) AS exam_not_own,
          count(ex.citing) FILTER (WHERE ex.citing_examiner = own.examiner) AS exam_own
        FROM focal fo
        LEFT JOIN exam_w own ON own.patent_id = fo.patent_id
        LEFT JOIN ex ON ex.patent_id = fo.patent_id
        GROUP BY 1
    """).df()


def examiner_tests(d: pd.DataFrame) -> list[dict]:
    rows = []
    d = d[d.focal_examiner.notna()].reset_index(drop=True)
    base = f"l_c5_exam + l_c5_appl + l_c5_self + {CONTROLS}"
    regs = ["l_c5_exam", "l_c5_appl", "l_c5_self"]
    ren = d[d.grant_year <= 2014].reset_index(drop=True)
    ubase = f"l_c5u_exam + l_c5u_appl + l_c5u_self + {CONTROLS}"
    uregs = ["l_c5u_exam", "l_c5u_appl", "l_c5u_self"]
    rows += fe_fit(d, "lit", base, regs, "2a model 4 (patents with examiner)")
    rows += fe_fit(d, "lit", base, regs, "2b + focal-examiner FE", fe="grp_fy + focal_examiner")
    rows += fe_fit(ren, "renew12", ubase, uregs, "2a model 4 (patents with examiner)")
    rows += fe_fit(ren, "renew12", ubase, uregs, "2b + focal-examiner FE",
                   fe="grp_fy + focal_examiner")
    for c, lab in [("exam_fe_w", "2c examiner cites weighted by citing-examiner FE"),
                   ("exam_distinct", "2d distinct citing examiners"),
                   ("exam_not_own", "2e examiner cites, focal patent's own examiner dropped")]:
        rows += fe_fit(d, "lit", f"l_{c} + l_c5_appl + l_c5_self + {CONTROLS}", [f"l_{c}"], lab)
    rows.append({"check": "2f share of examiner cites made by the focal patent's own examiner",
                 "outcome": "share", "term": "own_share",
                 "beta_pp": 100 * d.exam_own.sum() / (d.exam_own.sum() + d.exam_not_own.sum()),
                 "n": len(d)})
    return rows


# ---------------------------------------------------------------- 3 fuzzy firm matching
def fuzzy(con, work: Path) -> pd.DataFrame:
    w = lambda f: f"'{work / f}'"
    names = f"read_csv('{work / 'PTLITIG__2020__names.csv'}', header=true, all_varchar=true, null_padding=true, ignore_errors=true)"
    lit = f"read_csv('{work / 'PTLITIG__2020__patents.csv'}', header=true, all_varchar=true)"
    con.execute(f"""
        CREATE TEMP TABLE akey AS
        SELECT a.patent_id, {firm_key('n.org')} AS fkey, a.seq
        FROM read_parquet({w('g_assignee_disambiguated.parquet')}) a
        JOIN read_parquet({w('asg_names.parquet')}) n USING (assignee_id)
        WHERE a.patent_id IN (SELECT pid FROM fwd_ids) AND n.org IS NOT NULL
    """)
    con.execute("""
        CREATE TEMP TABLE fself AS
        SELECT DISTINCT f.citing, f.cited FROM fwd f
        JOIN akey a ON a.patent_id = f.citing JOIN akey b ON b.patent_id = f.cited AND b.fkey = a.fkey
        UNION SELECT citing, cited FROM fwd_self
    """)
    con.execute(f"""
        CREATE TEMP TABLE pcase AS
        SELECT DISTINCT ltrim(l.patent, '0') AS patent_id, l.case_number, l.district_id,
               try_cast(l.date_filed AS DATE) AS date_filed
        FROM {lit} l WHERE l.patent_doc_type = 'Patent'
          AND ltrim(l.patent, '0') IN (SELECT patent_id FROM focal)
    """)
    con.execute(f"""
        CREATE TEMP TABLE party AS
        SELECT DISTINCT case_number, district_id, party_type, {firm_key('name')} AS fkey
        FROM {names} WHERE party_type IN ('Plaintiff', 'Defendant') AND length({norm('name')}) >= 3
    """)
    return con.execute("""
        WITH c1 AS (SELECT patent_id, any_value(fkey) AS citing_key FROM akey WHERE seq = 0 GROUP BY 1),
        own AS (SELECT patent_id, any_value(fkey) AS owner_key FROM akey WHERE seq = 0 GROUP BY 1),
        defs AS (SELECT DISTINCT c.patent_id, p.fkey FROM pcase c JOIN party p USING (case_number, district_id)
                 WHERE p.party_type = 'Defendant'),
        ever_def AS (SELECT DISTINCT fkey FROM defs),
        plf AS (
          SELECT c.patent_id, bool_or(p.fkey = o.owner_key) AS orig_plaintiff_fz
          FROM pcase c JOIN party p USING (case_number, district_id) LEFT JOIN own o USING (patent_id)
          WHERE p.party_type = 'Plaintiff'
            AND c.date_filed = (SELECT min(date_filed) FROM pcase c2 WHERE c2.patent_id = c.patent_id)
          GROUP BY 1
        ), x AS (
          SELECT f.cited AS patent_id, f.citing, f.cat, fs.citing IS NOT NULL AS is_self,
                 f.citing_date < ct.cut_date AS pre, f.citing_date <= fo.patent_date + INTERVAL 5 YEAR AS in5,
                 c1.citing_key IN (SELECT fkey FROM ever_def) AS from_ever_def,
                 EXISTS (SELECT 1 FROM defs d WHERE d.patent_id = f.cited AND d.fkey = c1.citing_key) AS from_own_def
          FROM fwd f JOIN focal fo ON fo.patent_id = f.cited JOIN cut ct ON ct.patent_id = f.cited
          LEFT JOIN fself fs USING (citing, cited) LEFT JOIN c1 ON c1.patent_id = f.citing
        )
        SELECT fo.patent_id,
          count(x.citing) FILTER (WHERE in5 AND pre AND is_self) AS fz_self,
          count(x.citing) FILTER (WHERE in5 AND pre AND NOT is_self AND cat = 'E') AS fz_exam,
          count(x.citing) FILTER (WHERE in5 AND pre AND NOT is_self AND cat <> 'E') AS fz_appl,
          count(x.citing) FILTER (WHERE in5 AND is_self) AS fzu_self,
          count(x.citing) FILTER (WHERE in5 AND NOT is_self AND cat = 'E') AS fzu_exam,
          count(x.citing) FILTER (WHERE in5 AND NOT is_self AND cat <> 'E') AS fzu_appl,
          count(x.citing) FILTER (WHERE in5 AND pre AND NOT is_self AND cat <> 'E' AND from_ever_def) AS fz_appl_def,
          count(x.citing) FILTER (WHERE in5 AND pre AND NOT is_self AND cat <> 'E' AND NOT from_ever_def) AS fz_appl_nondef,
          count(x.citing) FILTER (WHERE in5 AND pre AND NOT is_self AND from_own_def) AS fz_from_own_def,
          count(x.citing) FILTER (WHERE in5 AND pre AND NOT is_self) AS fz_nonself,
          any_value(plf.orig_plaintiff_fz) AS orig_plaintiff_fz
        FROM focal fo LEFT JOIN x USING (patent_id) LEFT JOIN plf USING (patent_id)
        GROUP BY 1
    """).df()


def fuzzy_tests(d: pd.DataFrame) -> list[dict]:
    rows = []
    for c in ["fz_self", "fz_exam", "fz_appl", "fzu_self", "fzu_exam", "fzu_appl",
              "fz_appl_def", "fz_appl_nondef"]:
        d[f"l_{c}"] = np.log1p(d[c])
    regs = ["l_fz_exam", "l_fz_appl", "l_fz_self"]
    rows += fe_fit(d, "lit", f"{' + '.join(regs)} + {CONTROLS}", regs, "3a model 4, fuzzy self")
    ren = d[d.grant_year <= 2014].reset_index(drop=True)
    uregs = ["l_fzu_exam", "l_fzu_appl", "l_fzu_self"]
    rows += fe_fit(ren, "renew12", f"{' + '.join(uregs)} + {CONTROLS}", uregs,
                   "3a model 4, fuzzy self")
    rows += fe_fit(d, "lit", f"l_fz_appl_def + l_fz_appl_nondef + l_fz_exam + l_fz_self + {CONTROLS}",
                   ["l_fz_appl_def", "l_fz_appl_nondef"],
                   "3b applicant cites by ever-defendant firms vs others, fuzzy")
    orig = d.orig_plaintiff_fz.astype("boolean").fillna(False).astype(bool)
    d["lit_orig_fz"] = (d.litigated & orig).astype(float) * 100
    d["lit_later_fz"] = (d.litigated & ~orig).astype(float) * 100
    for y, lab in [("lit_orig_fz", "3c sued by original assignee, fuzzy"),
                   ("lit_later_fz", "3c sued by a later owner, fuzzy")]:
        rows += fe_fit(d, y, f"{' + '.join(regs)} + {CONTROLS}", regs, lab)
    lit = d[d.litigated]
    rows.append({"check": "3d share of pre-suit non-self cites from own defendants, fuzzy",
                 "outcome": "share", "term": "own_def_share",
                 "beta_pp": 100 * lit.fz_from_own_def.sum() / lit.fz_nonself.sum(), "n": len(lit)})
    rows.append({"check": "3d share of first suits brought by original assignee, fuzzy",
                 "outcome": "share", "term": "orig_share", "beta_pp": 100 * orig[d.litigated].mean(),
                 "n": len(lit)})
    rows.append({"check": "3e share of 5-yr cites classed self: exact vs fuzzy", "outcome": "share",
                 "term": "self_share_fuzzy",
                 "beta_pp": 100 * d.fzu_self.sum() / d[["fzu_self", "fzu_exam", "fzu_appl"]].sum().sum(),
                 "n": len(d),
                 "mean_y_pct": 100 * d.c5u_self.sum() / d[["c5u_self", "c5u_exam", "c5u_appl"]].sum().sum()})
    return rows


# ---------------------------------------------------------------- 4 stricter docket milestones
def docket_events(con, work: Path) -> pd.DataFrame:
    """Per focal patent: did any suit reach each milestone, by loose and strict docket flags
    (src/docket_flags.py). Uses the pcase table that fuzzy() creates."""
    ev = f"read_parquet('{work / 'lit_case_events_strict.parquet'}')"
    return con.execute(f"""
        SELECT c.patent_id,
          bool_or(e.claim_constr) AS cc_loose, bool_or(e.claim_constr_strict) AS cc_strict,
          bool_or(e.trial) AS trial_loose, bool_or(e.trial_strict) AS trial_strict,
          bool_or(e.invalid_ruling) AS inval_loose, bool_or(e.invalid_ruling_strict) AS inval_strict
        FROM pcase c JOIN {ev} e USING (case_number, district_id) GROUP BY 1
    """).df()


def docket_tests(d: pd.DataFrame) -> list[dict]:
    rows = []
    regs = ["l_c5_exam", "l_c5_appl", "l_c5_self"]
    for c in ["cc_loose", "cc_strict", "trial_loose", "trial_strict", "inval_loose", "inval_strict"]:
        d[c] = d[c].astype("boolean").fillna(False).astype(float) * 100
        rows += fe_fit(d, c, f"{' + '.join(regs)} + {CONTROLS}", regs, f"4 suit reached {c}")
    return rows


def main(work: Path, out: Path, pilot: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    con = connect(work)
    d = models.load(pilot).reset_index(drop=True)
    rows = []
    m = matched_cohorts(con, d)
    m.to_parquet(work / "matched_cohorts.parquet")
    rows += cohort_tests(m)
    ex = examiner_counts(con, work)
    for c in ["exam_fe_w", "exam_distinct", "exam_not_own"]:
        ex[f"l_{c}"] = np.log1p(ex[c])
    rows += examiner_tests(d.merge(ex, on="patent_id"))
    fz = fuzzy(con, work)
    fz.to_parquet(work / "fuzzy.parquet")
    rows += fuzzy_tests(d.merge(fz, on="patent_id"))
    rows += docket_tests(d.merge(docket_events(con, work), on="patent_id", how="left"))
    res = pd.DataFrame(rows)
    res.to_csv(out / "robustness.csv", index=False)
    pd.set_option("display.width", 220)
    pd.set_option("display.max_rows", 200)
    print(res.round(3).to_string(index=False))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
