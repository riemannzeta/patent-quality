"""Follow-up tests of the applicant-citation signal (see applicant_citation_followups.md).

Needs WORK/pilot.duckdb from build.py plus, in WORK:
  ids_noa.parquet         PatEx IDS-filed and notice-of-allowance events
  asg_names.parquet       PatentsView assignee_id -> organization name
  lit_case_events.parquet cases flagged for claim construction / trial / invalidity rulings
and RAW/PTLITIG__2020__names.csv.zip (litigation parties).

Writes WORK/followup.parquet (one row per focal patent) and prints the tests.

Usage: python src/followups.py RAW_DIR WORK_DIR OUT_DIR PILOT_PARQUET
"""

import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import pyfixest as pf
from sklearn.metrics import roc_auc_score

# legal-form words dropped before comparing firm names
SUFFIXES = ("inc|incorporated|corp|corporation|co|company|ltd|limited|llc|l l c|lp|l p|llp|"
            "plc|gmbh|ag|sa|nv|bv|kk|the|holdings|group")


def norm(col: str) -> str:
    return (f"trim(regexp_replace(regexp_replace(regexp_replace(lower({col}), '[^a-z0-9 ]', ' ', 'g'),"
            f" '\\b({SUFFIXES})\\b', ' ', 'g'), ' +', ' ', 'g'))")


def build(raw: Path, work: Path) -> pd.DataFrame:
    con = duckdb.connect(str(work / "pilot.duckdb"), read_only=True)
    con.execute("SET memory_limit='12GB'")
    w = lambda f: f"'{work / f}'"
    names = f"read_csv('{work / 'PTLITIG__2020__names.csv'}', header=true, all_varchar=true, null_padding=true, ignore_errors=true)"
    if not (work / "PTLITIG__2020__names.csv").exists():
        import subprocess
        with open(work / "PTLITIG__2020__names.csv", "wb") as f:
            subprocess.run(["unzip", "-p", str(raw / "PTLITIG__2020__names.csv.zip")],
                           stdout=f, check=True)
    lit = f"read_csv('{work / 'PTLITIG__2020__patents.csv'}', header=true, all_varchar=true)"
    if not (work / "PTLITIG__2020__patents.csv").exists():
        import subprocess
        with open(work / "PTLITIG__2020__patents.csv", "wb") as f:
            subprocess.run(["unzip", "-p", str(raw / "PTLITIG__2020__patents.csv.zip")],
                           stdout=f, check=True)

    # cases per focal patent, with parties and docket milestones
    con.execute(f"""
        CREATE TEMP TABLE pcase AS
        SELECT DISTINCT ltrim(l.patent, '0') AS patent_id, l.case_number, l.district_id,
               try_cast(l.date_filed AS DATE) AS date_filed
        FROM {lit} l WHERE l.patent_doc_type = 'Patent'
          AND ltrim(l.patent, '0') IN (SELECT patent_id FROM focal)
    """)
    con.execute(f"""
        CREATE TEMP TABLE party AS
        SELECT DISTINCT case_number, district_id, party_type, {norm('name')} AS nname
        FROM {names} WHERE party_type IN ('Plaintiff', 'Defendant')
    """)
    # firms ever named as a defendant in any suit on any focal patent
    con.execute(f"""
        CREATE TEMP TABLE ever_def AS
        SELECT DISTINCT p.nname FROM party p JOIN pcase c USING (case_number, district_id)
        WHERE p.party_type = 'Defendant' AND length(p.nname) >= 3
    """)

    # citation-level table: 5-year forward citations with citing firm and certain-date rule
    con.execute(f"""
        CREATE TEMP TABLE cl AS
        WITH a1 AS (
          SELECT a.patent_id, any_value(a.assignee_id) AS citing_firm
          FROM read_parquet({w('g_assignee_disambiguated.parquet')}) a
          WHERE a.seq = 0 GROUP BY 1
        ), ev AS (
          SELECT application_id,
                 max(d) FILTER (WHERE event_code IN ('IDS.', 'M844', 'M844-1', 'EIDS.')) AS last_ids,
                 max(d) FILTER (WHERE event_code IN ('MN/=.', 'MC/N=', 'MC/NW')) AS last_noa
          FROM read_parquet({w('ids_noa.parquet')}) GROUP BY 1
        )
        SELECT f.cited AS patent_id, f.citing, f.cat, f.citing_date,
               s.citing IS NOT NULL AS is_self,
               a1.citing_firm, {norm('n.org')} AS citing_nname,
               ct.cut_date,
               f.citing_date < ct.cut_date AS pre_grant_rule,
               -- certain pre-suit: every IDS and the allowance in the citing application predate the cut
               (ev.last_noa IS NOT NULL AND ev.last_noa < ct.cut_date
                AND coalesce(ev.last_ids, DATE '1900-01-01') < ct.cut_date) AS pre_certain
        FROM fwd f
        JOIN focal fo ON fo.patent_id = f.cited
        JOIN cut ct ON ct.patent_id = f.cited
        LEFT JOIN fwd_self s USING (citing, cited)
        LEFT JOIN a1 ON a1.patent_id = f.citing
        LEFT JOIN read_parquet({w('asg_names.parquet')}) n ON n.assignee_id = a1.citing_firm
        LEFT JOIN read_parquet({w('g_application.parquet')}) ap ON ap.patent_id = f.citing
        LEFT JOIN ev ON ev.application_id = ap.application_id
        WHERE f.citing_date <= fo.patent_date + INTERVAL 5 YEAR
    """)

    df = con.execute(f"""
        WITH own AS (
          SELECT a.patent_id, {norm('n.org')} AS owner_nname
          FROM read_parquet({w('g_assignee_disambiguated.parquet')}) a
          JOIN read_parquet({w('asg_names.parquet')}) n USING (assignee_id)
          WHERE a.seq = 0 AND a.patent_id IN (SELECT patent_id FROM focal)
        ), defs AS (
          SELECT DISTINCT c.patent_id, p.nname FROM pcase c JOIN party p USING (case_number, district_id)
          WHERE p.party_type = 'Defendant'
        ), plf AS (
          -- was any plaintiff on the patent's first suit the original assignee?
          SELECT c.patent_id, bool_or(p.nname = o.owner_nname) AS orig_plaintiff
          FROM pcase c JOIN party p USING (case_number, district_id)
          LEFT JOIN own o USING (patent_id)
          WHERE p.party_type = 'Plaintiff'
            AND c.date_filed = (SELECT min(date_filed) FROM pcase c2 WHERE c2.patent_id = c.patent_id)
          GROUP BY 1
        ), ev AS (
          SELECT c.patent_id, bool_or(e.claim_constr) AS claim_constr, bool_or(e.trial) AS trial,
                 bool_or(e.invalid_ruling) AS invalid_ruling
          FROM pcase c JOIN read_parquet({w('lit_case_events.parquet')}) e USING (case_number, district_id)
          GROUP BY 1
        ), x AS (
          SELECT cl.*, (cl.citing_nname IN (SELECT nname FROM ever_def)) AS from_ever_def,
                 EXISTS (SELECT 1 FROM defs d WHERE d.patent_id = cl.patent_id
                         AND d.nname = cl.citing_nname) AS from_own_def
          FROM cl
        ), agg AS (
          SELECT patent_id,
            count(*) FILTER (WHERE pre_grant_rule AND NOT is_self AND cat <> 'E') AS appl_pre,
            count(DISTINCT citing_firm) FILTER (WHERE pre_grant_rule AND NOT is_self AND cat <> 'E') AS appl_firms_pre,
            count(*) FILTER (WHERE pre_grant_rule AND NOT is_self AND cat = 'E') AS exam_pre,
            count(DISTINCT citing_firm) FILTER (WHERE pre_grant_rule AND NOT is_self) AS firms_pre,
            count(*) FILTER (WHERE pre_grant_rule AND NOT is_self AND cat <> 'E' AND NOT from_ever_def) AS appl_pre_nondef,
            count(*) FILTER (WHERE pre_grant_rule AND NOT is_self AND cat <> 'E' AND from_ever_def) AS appl_pre_def,
            count(*) FILTER (WHERE pre_grant_rule AND NOT is_self AND from_own_def) AS pre_from_own_def,
            count(*) FILTER (WHERE pre_grant_rule AND NOT is_self) AS nonself_pre,
            count(*) FILTER (WHERE pre_certain AND NOT is_self AND cat <> 'E') AS appl_certain,
            count(*) FILTER (WHERE pre_certain AND NOT is_self AND cat = 'E') AS exam_certain,
            count(*) FILTER (WHERE pre_certain AND is_self) AS self_certain
          FROM x GROUP BY 1
        )
        SELECT fo.patent_id, coalesce(agg.appl_pre, 0) AS appl_pre,
               coalesce(agg.appl_firms_pre, 0) AS appl_firms_pre,
               coalesce(agg.exam_pre, 0) AS exam_pre, coalesce(agg.firms_pre, 0) AS firms_pre,
               coalesce(agg.appl_pre_nondef, 0) AS appl_pre_nondef,
               coalesce(agg.appl_pre_def, 0) AS appl_pre_def,
               coalesce(agg.pre_from_own_def, 0) AS pre_from_own_def,
               coalesce(agg.nonself_pre, 0) AS nonself_pre,
               coalesce(agg.appl_certain, 0) AS appl_certain,
               coalesce(agg.exam_certain, 0) AS exam_certain,
               coalesce(agg.self_certain, 0) AS self_certain,
               plf.orig_plaintiff, coalesce(ev.claim_constr, false) AS claim_constr,
               coalesce(ev.trial, false) AS trial, coalesce(ev.invalid_ruling, false) AS invalid_ruling,
               (SELECT count(*) FROM defs d WHERE d.patent_id = fo.patent_id) AS n_defendants
        FROM focal fo LEFT JOIN agg USING (patent_id) LEFT JOIN plf USING (patent_id)
        LEFT JOIN ev USING (patent_id)
    """).df()
    return df


CONTROLS = "log_claims + log_backward + log_family + C(asg_type)"


def prep(pilot: Path, fu: pd.DataFrame) -> pd.DataFrame:
    sys.path.insert(0, str(Path(__file__).parent))
    import models
    d = models.load(pilot).merge(fu, on="patent_id")
    for c in ["appl_pre", "appl_firms_pre", "exam_pre", "appl_pre_nondef", "appl_pre_def",
              "appl_certain", "exam_certain", "self_certain"]:
        d[f"l_{c}"] = np.log1p(d[c])
    orig = d.orig_plaintiff.astype("boolean").fillna(False).astype(bool)
    d["lit_orig"] = (d.litigated & orig).astype(float) * 100
    d["lit_later"] = (d.litigated & ~orig).astype(float) * 100
    for c in ["claim_constr", "trial", "invalid_ruling"]:
        d[c] = d[c].astype(float) * 100
    return d.reset_index(drop=True)


def fit(d, y, rhs, regs, label):
    m = pf.feols(f"{y} ~ {rhs} | grp_fy", data=d, vcov={"CRV1": "cluster"})
    t = m.tidy()
    auc = roc_auc_score(d[y] > 0, m.predict())
    return [{"test": label, "outcome": y, "term": r, "beta_pp": t.loc[r, "Estimate"],
             "ci_low": t.loc[r, "2.5%"], "ci_high": t.loc[r, "97.5%"],
             "mean_y_pct": d[y].mean(), "auc_model": auc} for r in regs]


def tests(d: pd.DataFrame) -> pd.DataFrame:
    rows = []
    base = "l_c5_exam + l_c5_appl + l_c5_self"
    # 1 breadth: citation count vs number of distinct citing firms (applicant, non-self)
    rows += fit(d, "lit", f"l_appl_pre + l_c5_exam + l_c5_self + {CONTROLS}", ["l_appl_pre"],
                "1a applicant cites, count")
    rows += fit(d, "lit", f"l_appl_firms_pre + l_c5_exam + l_c5_self + {CONTROLS}",
                ["l_appl_firms_pre"], "1b applicant cites, distinct firms")
    rows += fit(d, "lit", f"l_appl_pre + l_appl_firms_pre + l_c5_exam + l_c5_self + {CONTROLS}",
                ["l_appl_pre", "l_appl_firms_pre"], "1c count and firms together")
    # 2 defendants: applicant cites from firms ever sued on a G06F pilot patent vs never
    rows += fit(d, "lit", f"l_appl_pre_def + l_appl_pre_nondef + l_c5_exam + l_c5_self + {CONTROLS}",
                ["l_appl_pre_def", "l_appl_pre_nondef"], "2 applicant cites by ever-defendant firms vs others")
    # 3 plaintiff type
    for y in ["lit_orig", "lit_later"]:
        rows += fit(d, y, f"{base} + {CONTROLS}", ["l_c5_exam", "l_c5_appl", "l_c5_self"],
                    f"3 plaintiff {'is' if y == 'lit_orig' else 'is not'} original assignee")
    # 4 certain-date rule
    rows += fit(d, "lit", f"l_exam_certain + l_appl_certain + l_self_certain + {CONTROLS}",
                ["l_exam_certain", "l_appl_certain", "l_self_certain"],
                "4 pre-suit by IDS and allowance dates")
    # 5 stronger outcomes
    for y in ["claim_constr", "trial", "invalid_ruling"]:
        rows += fit(d, y, f"{base} + {CONTROLS}", ["l_c5_exam", "l_c5_appl", "l_c5_self"],
                    f"5 suit reached {y}")
    return pd.DataFrame(rows)


def out_of_sample(d: pd.DataFrame) -> pd.DataFrame:
    """Fit on 2001-2006 filings, rank 2007-2010 filings. Group fixed effects only (filing-year
    effects cannot carry over to new years)."""
    train, test = d[d.filing_year <= 2006], d[d.filing_year >= 2007].copy()
    rows = []
    for y in ["lit", "claim_constr"]:
        for label, rhs in [("controls only", CONTROLS),
                           ("+ pre-suit citations by type", f"l_c5_exam + l_c5_appl + l_c5_self + {CONTROLS}"),
                           ("+ applicant firms", f"l_c5_exam + l_appl_firms_pre + l_c5_self + {CONTROLS}")]:
            m = pf.feols(f"{y} ~ {rhs} | cpc_group", data=train)
            p = m.predict(newdata=test)
            ok = ~np.isnan(p)
            rows.append({"outcome": y, "model": label, "auc_test": roc_auc_score(test[y][ok] > 0, p[ok]),
                         "n_test": int(ok.sum()), "positives_test": int((test[y][ok] > 0).sum())})
    return pd.DataFrame(rows)


def main(raw: Path, work: Path, out: Path, pilot: Path) -> None:
    fu_path = work / "followup.parquet"
    fu = pd.read_parquet(fu_path) if fu_path.exists() else build(raw, work)
    fu.to_parquet(fu_path)
    d = prep(pilot, fu)
    lit = d[d.litigated]
    share = lit.pre_from_own_def.sum() / lit.nonself_pre.sum()
    print(f"litigated patents: {share:.1%} of pre-suit non-self citations come from that patent's "
          f"own defendants; {(lit.pre_from_own_def > 0).mean():.1%} of litigated patents have any")
    print(f"first suit brought by original assignee: {lit.lit_orig.mean() / 100:.1%}")
    t, o = tests(d), out_of_sample(d)
    t.to_csv(out / "followup_tests.csv", index=False)
    o.to_csv(out / "followup_oos.csv", index=False)
    pd.set_option("display.width", 200)
    print(t.round(3).to_string(index=False))
    print(o.round(3).to_string(index=False))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]))
