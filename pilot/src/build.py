"""Build the patent-level pilot table: G06F patents filed 2001-2010 with typed forward
citations, litigation and maintenance outcomes, and controls.

Usage: python src/build.py RAW_DIR WORK_DIR OUT_PARQUET [CPC_PREFIX]
CPC_PREFIX (default G06F) selects patents whose primary current CPC subclass starts with it,
e.g. A61K or F16.
RAW_DIR holds the zips from odp_download.py; WORK_DIR receives intermediate parquet.
"""

import subprocess
import sys
from pathlib import Path

import duckdb

PV = "PVGPATDIS__{}.tsv.zip"


def to_parquet(con, raw: Path, work: Path, name: str, select: str = "*") -> str:
    """Stream a zipped PatentsView TSV through unzip into parquet (once)."""
    out = work / f"{name}.parquet"
    if not out.exists():
        tsv = work / f"{name}.tsv"
        with open(tsv, "wb") as f:
            subprocess.run(["unzip", "-p", str(raw / PV.format(name))], stdout=f, check=True)
        con.execute(f"""COPY (SELECT {select} FROM read_csv('{tsv}', delim='\t', header=true,
                        quote='"', all_varchar=true)) TO '{out}' (FORMAT parquet)""")
        tsv.unlink()
    return f"'{out}'"


def csv_zip(raw: Path, work: Path, zipname: str) -> str:
    out = work / zipname.replace(".csv.zip", ".csv")
    if not out.exists():
        with open(out, "wb") as f:
            subprocess.run(["unzip", "-p", str(raw / zipname)], stdout=f, check=True)
    return f"read_csv('{out}', header=true, all_varchar=true)"


def main(raw: Path, work: Path, out: Path, prefix: str = "G06F") -> None:
    work.mkdir(parents=True, exist_ok=True)
    db = "pilot.duckdb" if prefix == "G06F" else f"pilot_{prefix}.duckdb"
    con = duckdb.connect(str(work / db))
    con.execute("SET memory_limit='12GB'; SET preserve_insertion_order=false")

    patent = to_parquet(con, raw, work, "g_patent",
                        "patent_id, patent_type, patent_date::DATE AS patent_date, "
                        "num_claims::INT AS num_claims")
    app = to_parquet(con, raw, work, "g_application",
                     "patent_id, application_id, filing_date")
    cpc = to_parquet(con, raw, work, "g_cpc_current",
                     "patent_id, cpc_sequence::INT AS seq, cpc_subclass, cpc_group, cpc_type")
    inv = to_parquet(con, raw, work, "g_inventor_disambiguated", "patent_id, inventor_id")
    asg = to_parquet(con, raw, work, "g_assignee_disambiguated",
                     "patent_id, assignee_sequence::INT AS seq, assignee_id, assignee_type")
    rel = to_parquet(con, raw, work, "g_us_rel_doc",
                     "patent_id, related_doc_number, related_doc_type, related_doc_kind")
    exm = to_parquet(con, raw, work, "g_examiner_not_disambiguated",
                     "patent_id, raw_examiner_name_first, raw_examiner_name_last, "
                     "examiner_role, art_group")
    cit = f"'{work / 'citation.parquet'}'"  # patent_id (citing), citation_patent_id, cat

    # --- focal sample: primary current CPC subclass starting with prefix, filed 2001-2010, utility
    con.execute(f"""
        CREATE OR REPLACE TABLE focal AS
        SELECT p.patent_id, p.patent_date, p.num_claims,
               try_cast(a.filing_date AS DATE) AS filing_date, a.application_id,
               split_part(c.cpc_group, '/', 1) AS cpc_group
        FROM {patent} p
        JOIN {app} a USING (patent_id)
        JOIN {cpc} c ON c.patent_id = p.patent_id AND c.seq = 0
        WHERE p.patent_type = 'utility' AND starts_with(c.cpc_subclass, '{prefix}')
          AND try_cast(a.filing_date AS DATE) BETWEEN DATE '2001-01-01' AND DATE '2010-12-31'
    """)

    # --- litigation (USPTO docket reports, 2020 release: cases filed through 2020)
    lit = csv_zip(raw, work, "PTLITIG__2020__patents.csv.zip")
    con.execute(f"""
        CREATE OR REPLACE TABLE litig AS
        SELECT ltrim(patent, '0') AS patent_id, min(try_cast(date_filed AS DATE)) AS first_suit,
               count(DISTINCT case_number) AS n_cases
        FROM {lit} WHERE patent_doc_type = 'Patent' GROUP BY 1
    """)

    # Censoring date for "pre-suit" citations. Litigated patents use the first complaint.
    # Non-litigated patents get a placebo date: grant + a lag drawn (deterministically, by
    # patent_id hash) from the litigated patents' grant-to-suit lags, so both groups lose
    # citations to the same truncation and the comparison is not mechanical.
    con.execute("""
        CREATE OR REPLACE TABLE cut AS
        WITH lags AS (
          SELECT list(datediff('day', fo.patent_date, l.first_suit) ORDER BY 1) AS lag
          FROM focal fo JOIN litig l USING (patent_id)
          WHERE l.first_suit >= fo.patent_date
        )
        SELECT fo.patent_id,
               coalesce(l.first_suit,
                 fo.patent_date + to_days(CAST(
                   lags.lag[1 + CAST(floor((hash(fo.patent_id) % 100000) / 100000.0
                                            * len(lags.lag)) AS INT)] AS INT))) AS cut_date
        FROM focal fo CROSS JOIN lags LEFT JOIN litig l USING (patent_id)
    """)

    # --- forward citations to focal patents, with citing date and type
    con.execute(f"""
        CREATE OR REPLACE TABLE fwd AS
        SELECT c.patent_id AS citing, c.citation_patent_id AS cited, c.cat,
               cp.patent_date AS citing_date, try_cast(ca.filing_date AS DATE) AS citing_filed
        FROM {cit} c
        JOIN focal f ON f.patent_id = c.citation_patent_id
        JOIN {patent} cp ON cp.patent_id = c.patent_id
        LEFT JOIN {app} ca ON ca.patent_id = c.patent_id
    """)
    # self citation: shared disambiguated inventor or assignee, or a direct family link.
    # Restrict people/assignee tables to patents in fwd first so the joins stay small.
    con.execute(f"""
        CREATE OR REPLACE TABLE fwd_ids AS
        SELECT citing AS pid FROM fwd UNION SELECT cited FROM fwd
    """)
    con.execute(f"""
        CREATE OR REPLACE TABLE who AS
        SELECT patent_id, 'i:' || inventor_id AS who FROM {inv}
        WHERE patent_id IN (SELECT pid FROM fwd_ids)
        UNION
        SELECT patent_id, 'a:' || assignee_id FROM {asg}
        WHERE assignee_id <> '' AND patent_id IN (SELECT pid FROM fwd_ids)
    """)
    con.execute(f"""
        CREATE OR REPLACE TABLE fwd_self AS
        SELECT DISTINCT f.citing, f.cited
        FROM fwd f
        JOIN who a ON a.patent_id = f.citing
        JOIN who b ON b.patent_id = f.cited AND b.who = a.who
        UNION
        SELECT DISTINCT f.citing, f.cited FROM fwd f
        JOIN {rel} r ON r.patent_id = f.citing AND ltrim(r.related_doc_number, '0') = f.cited
    """)

    # examiner propensity: examiner-category citations per patent, by primary examiner,
    # relative to the art group x grant-year mean (all patents granted 2001-2020)
    con.execute(f"""
        CREATE OR REPLACE TABLE exam_w AS
        WITH pe AS (
          SELECT e.patent_id,
                 lower(e.raw_examiner_name_last || ',' || e.raw_examiner_name_first) AS examiner,
                 e.art_group, year(p.patent_date) AS yr
          FROM {exm} e JOIN {patent} p USING (patent_id)
          WHERE e.examiner_role = 'primary' AND p.patent_type = 'utility'
            AND year(p.patent_date) BETWEEN 2001 AND 2020
        ), n AS (
          SELECT patent_id, count(*) FILTER (WHERE cat = 'E') AS n_e FROM {cit} GROUP BY 1
        ), x AS (
          SELECT pe.*, coalesce(n.n_e, 0) AS n_e FROM pe LEFT JOIN n USING (patent_id)
        ), ex AS (
          SELECT examiner, avg(n_e) AS ex_mean, count(*) AS ex_n FROM x GROUP BY 1
        ), ag AS (
          SELECT art_group, yr, avg(n_e) AS ag_mean FROM x GROUP BY 1, 2
        )
        SELECT x.patent_id, x.examiner, x.art_group, x.yr,
               -- shrink toward 1 for examiners with few patents
               least(4.0, greatest(0.25,
                 (ag.ag_mean + 0.0) / ((ex.ex_mean * ex.ex_n + ag.ag_mean * 20) / (ex.ex_n + 20))
               )) AS w
        FROM x JOIN ex USING (examiner) JOIN ag USING (art_group, yr)
    """)

    # rejection-grounded citations: focal patent cited in a 102/103 rejection (OAs 2008-2017)
    oa_cit = csv_zip(raw, work, "PTOFFACT__2017__citations.csv.zip")
    oa = csv_zip(raw, work, "PTOFFACT__2017__office_actions.csv.zip")
    con.execute(f"""
        CREATE OR REPLACE TABLE rej AS
        SELECT DISTINCT ltrim(c.parsed, '0') AS cited, c.app_id,
               try_cast(o.mail_dt AS DATE) AS mail_dt
        FROM {oa_cit} c JOIN {oa} o ON o.ifw_number = c.ifw_number AND o.app_id = c.app_id
        WHERE c.action_type IN ('102', '103') AND c.citation_in_oa = '1'
          AND ltrim(c.parsed, '0') IN (SELECT patent_id FROM focal)
    """)

    # maintenance fees: did the owner pay the 12th-year fee (due at 11.5 years)?
    mf_txt = work / "maintfee.txt"
    if not mf_txt.exists():
        with open(mf_txt, "wb") as f:
            subprocess.run(["unzip", "-p", str(raw / "PTMNFEE2__MaintFeeEvents_20261013.zip"),
                            "MaintFeeEvents_20261012.txt"], stdout=f, check=True)
    con.execute(f"""
        CREATE OR REPLACE TABLE maint AS
        SELECT ltrim(substr(line, 1, 13), '0') AS patent_id,
               bool_or(split_part(line, ' ', 3) = 'Y') AS small_entity,
               bool_or(regexp_matches(split_part(line, ' ', 7), '^(M[123]553|M172|M175|F172|F175)$')) AS paid12,
               bool_or(regexp_matches(split_part(line, ' ', 7), '^(M[123]551|M170|M173|F170|F173)$')) AS paid4
        FROM read_csv('{mf_txt}', header=false, columns={{'line': 'VARCHAR'}}, delim='\x01', quote='')
        WHERE ltrim(substr(line, 1, 13), '0') IN (SELECT patent_id FROM focal)
        GROUP BY 1
    """)

    con.execute(f"""
        CREATE OR REPLACE TABLE pilot AS
        WITH fw AS (
          SELECT f.cited AS patent_id, f.citing, f.cat, f.citing_date, f.citing_filed,
                 s.citing IS NOT NULL AS is_self, coalesce(w.w, 1.0) AS w,
                 w.art_group AS citing_art_group
          FROM fwd f
          LEFT JOIN fwd_self s USING (citing, cited)
          LEFT JOIN exam_w w ON w.patent_id = f.citing
        ), agg AS (
          SELECT fo.patent_id,
            count(fw.citing) FILTER (WHERE fw.citing_date <= fo.patent_date + INTERVAL 5 YEAR) AS cites5,
            count(fw.citing) FILTER (WHERE fw.citing_date <= fo.patent_date + INTERVAL 5 YEAR
                                       AND fw.citing_date < ct.cut_date) AS cites5_pre,
            count(fw.citing) FILTER (WHERE fw.citing_date <= fo.patent_date + INTERVAL 5 YEAR
                                       AND fw.citing_date < ct.cut_date
                                       AND fw.is_self) AS c5_self,
            count(fw.citing) FILTER (WHERE fw.citing_date <= fo.patent_date + INTERVAL 5 YEAR
                                       AND fw.citing_date < ct.cut_date
                                       AND NOT fw.is_self AND fw.cat = 'E') AS c5_exam,
            count(fw.citing) FILTER (WHERE fw.citing_date <= fo.patent_date + INTERVAL 5 YEAR
                                       AND fw.citing_date < ct.cut_date
                                       AND NOT fw.is_self AND fw.cat <> 'E') AS c5_appl,
            coalesce(sum(fw.w) FILTER (WHERE fw.citing_date <= fo.patent_date + INTERVAL 5 YEAR
                                       AND fw.citing_date < ct.cut_date
                                       AND NOT fw.is_self AND fw.cat = 'E'), 0) AS c5_exam_w,
            -- uncensored splits, for the renewal outcome
            count(fw.citing) FILTER (WHERE fw.citing_date <= fo.patent_date + INTERVAL 5 YEAR
                                       AND fw.is_self) AS c5u_self,
            count(fw.citing) FILTER (WHERE fw.citing_date <= fo.patent_date + INTERVAL 5 YEAR
                                       AND NOT fw.is_self AND fw.cat = 'E') AS c5u_exam,
            count(fw.citing) FILTER (WHERE fw.citing_date <= fo.patent_date + INTERVAL 5 YEAR
                                       AND NOT fw.is_self AND fw.cat <> 'E') AS c5u_appl,
            coalesce(sum(fw.w) FILTER (WHERE fw.citing_date <= fo.patent_date + INTERVAL 5 YEAR
                                       AND NOT fw.is_self AND fw.cat = 'E'), 0) AS c5u_exam_w,
            -- looser pre-suit rule: citing application filed before the first suit
            -- (keeps citations decided pre-suit but granted later; admits some added post-suit)
            count(fw.citing) FILTER (WHERE fw.citing_date <= fo.patent_date + INTERVAL 5 YEAR
                                       AND fw.citing_filed < ct.cut_date) AS cites5_pref,
            count(fw.citing) FILTER (WHERE fw.citing_date <= fo.patent_date + INTERVAL 5 YEAR
                                       AND fw.citing_filed < ct.cut_date
                                       AND fw.is_self) AS c5f_self,
            count(fw.citing) FILTER (WHERE fw.citing_date <= fo.patent_date + INTERVAL 5 YEAR
                                       AND fw.citing_filed < ct.cut_date
                                       AND NOT fw.is_self AND fw.cat = 'E') AS c5f_exam,
            count(fw.citing) FILTER (WHERE fw.citing_date <= fo.patent_date + INTERVAL 5 YEAR
                                       AND fw.citing_filed < ct.cut_date
                                       AND NOT fw.is_self AND fw.cat <> 'E') AS c5f_appl
          FROM focal fo
          JOIN cut ct USING (patent_id)
          LEFT JOIN fw USING (patent_id)
          GROUP BY 1
        ), bwd AS (
          SELECT patent_id, count(*) AS backward FROM {cit}
          WHERE patent_id IN (SELECT patent_id FROM focal) GROUP BY 1
        ), fam AS (
          SELECT patent_id, count(DISTINCT related_doc_number) AS family_links FROM {rel}
          WHERE related_doc_type IN ('continuation', 'division', 'continuation-in-part')
            AND patent_id IN (SELECT patent_id FROM focal) GROUP BY 1
        ), a1 AS (
          SELECT patent_id, any_value(assignee_id) AS assignee_id,
                 any_value(assignee_type) AS assignee_type
          FROM {asg} WHERE seq = 0 GROUP BY 1
        ), r5 AS (
          SELECT r.cited AS patent_id,
                 count(DISTINCT r.app_id) FILTER (WHERE r.mail_dt <= fo.patent_date + INTERVAL 5 YEAR
                   AND r.mail_dt < ct.cut_date) AS rej5,
                 count(DISTINCT r.app_id) FILTER (WHERE r.mail_dt <= fo.patent_date + INTERVAL 5 YEAR) AS rej5u
          FROM rej r JOIN focal fo ON fo.patent_id = r.cited
          JOIN cut ct ON ct.patent_id = r.cited GROUP BY 1
        )
        SELECT fo.*, year(fo.filing_date) AS filing_year, year(fo.patent_date) AS grant_year,
               agg.* EXCLUDE (patent_id),
               coalesce(r5.rej5, 0) AS rej5, coalesce(r5.rej5u, 0) AS rej5u,
               coalesce(bwd.backward, 0) AS backward,
               coalesce(fam.family_links, 0) AS family_links,
               coalesce(a1.assignee_id, '') AS assignee_id,
               coalesce(a1.assignee_type, 'none') AS assignee_type,
               l.first_suit, ct.cut_date, coalesce(l.n_cases, 0) AS n_cases,
               l.first_suit IS NOT NULL AS litigated,
               coalesce(m.small_entity, false) AS small_entity,
               coalesce(m.paid4, false) AS paid4, coalesce(m.paid12, false) AS paid12
        FROM focal fo
        JOIN agg USING (patent_id)
        LEFT JOIN r5 USING (patent_id)
        LEFT JOIN bwd USING (patent_id)
        LEFT JOIN fam USING (patent_id)
        LEFT JOIN a1 USING (patent_id)
        LEFT JOIN litig l USING (patent_id)
        JOIN cut ct USING (patent_id)
        LEFT JOIN maint m USING (patent_id)
    """)
    con.execute(f"COPY pilot TO '{out}' (FORMAT parquet)")
    n, nl = con.execute("SELECT count(*), sum(litigated::INT) FROM pilot").fetchone()
    print(f"wrote {out}: {n:,} patents, {nl:,} litigated")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), *sys.argv[4:5])
