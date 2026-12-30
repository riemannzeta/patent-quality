"""Study 2 pilot: application-level panel of G06F applications filed 2001-2010, granted or
not, with their disambiguated inventors, firm, examiner and outcomes.

The sample is every published utility application whose primary current CPC subclass is
G06F, so it does not condition on grant. Outcomes:
  granted            the application issued as a patent (PatEx)
  first_action_allow the first merits action was a notice of allowance
  n_rejections       non-final plus final rejections mailed
  renew12            granted and the 12th-year maintenance fee paid (NA if granted after 2014,
                     when the fee is not yet due)
  rej_cites          distinct later applications whose 102/103 rejections cite this
                     application's publication or its patent, mailed 2008-01..2017-06
                     (the Office Action Research Dataset window)
  fwd5_*             citations by later granted patents to the publication or its patent,
                     within 5 years of publication, split examiner / applicant / self

Usage: python src/study2_build.py RAW_DIR WORK_DIR OUT_PARQUET
"""

import subprocess
import sys
from pathlib import Path

import duckdb

PG = "PVPGPUBDIS__{}.tsv.zip"


def stream(con, raw: Path, zipname: str, select: str, where: str, out: Path, csv_opts: str):
    """Filter a zipped table through unzip into parquet without unpacking it on disk."""
    if out.exists():
        return
    p = subprocess.Popen(["unzip", "-p", str(raw / zipname)], stdout=subprocess.PIPE)
    con.execute(f"""
        COPY (SELECT {select} FROM read_csv('/dev/fd/{p.stdout.fileno()}', {csv_opts})
              WHERE {where}) TO '{out}' (FORMAT parquet)
    """)
    p.wait()


TSV = "delim='\t', header=true, quote='\"', all_varchar=true, ignore_errors=true"
CSV = "header=true, all_varchar=true, ignore_errors=true"


def main(raw: Path, work: Path, out: Path) -> None:
    con = duckdb.connect(str(work / "study2.duckdb"))
    con.execute("SET memory_limit='12GB'; SET preserve_insertion_order=false")
    w = lambda f: work / f

    stream(con, raw, PG.format("pg_published_application"),
           "pgpub_id, application_id, try_cast(filing_date AS DATE) AS filing_date, "
           "try_cast(published_date AS DATE) AS published_date",
           "patent_type = 'utility' AND try_cast(filing_date AS DATE) "
           "BETWEEN DATE '2001-01-01' AND DATE '2010-12-31'", w("pg_app.parquet"), TSV)
    stream(con, raw, PG.format("pg_cpc_current"),
           "pgpub_id, cpc_subclass, split_part(cpc_group, '/', 1) AS cpc_group",
           "cpc_sequence = '0'", w("pg_cpc0.parquet"), TSV)

    # one row per application: its earliest publication, primary CPC G06F
    con.execute(f"""
        CREATE OR REPLACE TABLE apps AS
        WITH a AS (
          SELECT application_id, arg_min(pgpub_id, published_date) AS pgpub_id,
                 min(published_date) AS published_date, any_value(filing_date) AS filing_date
          FROM read_parquet('{w("pg_app.parquet")}') GROUP BY 1
        )
        SELECT a.*, c.cpc_group FROM a
        JOIN read_parquet('{w("pg_cpc0.parquet")}') c USING (pgpub_id)
        WHERE starts_with(c.cpc_subclass, 'G06F')
    """)
    con.execute("CREATE OR REPLACE TABLE app_ids AS SELECT application_id, pgpub_id FROM apps")

    stream(con, raw, PG.format("pg_inventor_disambiguated"), "pgpub_id, inventor_id",
           "pgpub_id IN (SELECT pgpub_id FROM app_ids)",
           w("pg_inv.parquet"), TSV)
    stream(con, raw, PG.format("pg_assignee_disambiguated"),
           "pgpub_id, try_cast(assignee_sequence AS INT) AS seq, assignee_id, "
           "disambig_assignee_organization AS org, assignee_type",
           "pgpub_id IN (SELECT pgpub_id FROM app_ids)",
           w("pg_asg.parquet"), TSV)
    stream(con, raw, "ECOPAIR__2025__application_data_25.csv.zip",
           "application_number AS application_id, examiner_full_name AS examiner, "
           "examiner_art_unit AS art_unit, appl_status_code AS status, "
           "nullif(ltrim(patent_number, '0'), '') AS patent_id, "
           "strptime(nullif(patent_issue_date, ''), '%d%b%Y')::DATE AS issue_date, entity_type",
           "application_number IN (SELECT application_id FROM app_ids)",
           w("patex_app.parquet"), CSV)
    stream(con, raw, "ECOPAIR__2025__transactions_25.csv.zip",
           "application_number AS application_id, event_code, "
           "strptime(recorded_date, '%d%b%Y')::DATE AS d",
           "event_code IN ('MCTNF', 'MCTFR', 'MN/=.', 'MCTRS', 'MCTEQ') AND application_number IN "
           "(SELECT application_id FROM app_ids)",
           w("patex_tx.parquet"), CSV)

    # team: disambiguated inventors on the earliest publication
    con.execute(f"""
        CREATE OR REPLACE TABLE team AS
        SELECT DISTINCT a.application_id, i.inventor_id
        FROM apps a JOIN read_parquet('{w("pg_inv.parquet")}') i USING (pgpub_id)
        WHERE i.inventor_id <> ''
    """)
    # disclosure documents: the publication and, if granted, the patent
    con.execute(f"""
        CREATE OR REPLACE TABLE docs AS
        SELECT a.application_id, a.pgpub_id AS doc FROM apps a
        UNION SELECT a.application_id, p.patent_id FROM apps a
        JOIN read_parquet('{w("patex_app.parquet")}') p USING (application_id)
        WHERE p.patent_id IS NOT NULL
    """)
    # rejection-grounded citations to either document
    con.execute(f"""
        CREATE OR REPLACE TABLE rej AS
        SELECT d.application_id,
          count(DISTINCT r.app_id) AS rej_cites,
          count(DISTINCT r.app_id) FILTER (WHERE length(r.parsed) = 11) AS rej_cites_pub
        FROM docs d JOIN read_parquet('{w("oa_rej_cites.parquet")}') r
          ON ltrim(r.parsed, '0') = d.doc
        WHERE r.mail_dt BETWEEN DATE '2008-01-01' AND DATE '2017-06-30'
          AND r.app_id <> d.application_id
        GROUP BY 1
    """)
    # forward citations from granted patents to either document, 5 years from publication
    stream(con, raw, "PVGPATDIS__g_us_application_citation.tsv.zip",
           "patent_id AS citing, regexp_replace(citation_document_number, '[^0-9]', '', 'g') AS doc, "
           "CASE citation_category WHEN 'cited by examiner' THEN 'E' ELSE 'A' END AS cat",
           "true", w("app_citation.parquet"), TSV)
    con.execute(f"""
        CREATE OR REPLACE TABLE fwd AS
        WITH c AS (
          SELECT patent_id AS citing, citation_patent_id AS doc, cat FROM read_parquet('{w("citation.parquet")}')
          WHERE citation_patent_id IN (SELECT doc FROM docs)
          UNION ALL
          SELECT citing, doc, cat FROM read_parquet('{w("app_citation.parquet")}')
          WHERE doc IN (SELECT doc FROM docs)
        )
        SELECT DISTINCT d.application_id, c.citing, c.cat, p.patent_date::DATE AS citing_date
        FROM c JOIN docs d USING (doc)
        JOIN read_parquet('{w("g_patent.parquet")}') p ON p.patent_id = c.citing
        JOIN apps a ON a.application_id = d.application_id
        WHERE p.patent_date::DATE <= a.published_date + INTERVAL 5 YEAR
    """)
    # self citation: citing patent shares an inventor with the team, or the firm
    con.execute(f"""
        CREATE OR REPLACE TABLE fwd_self AS
        SELECT DISTINCT f.application_id, f.citing FROM fwd f
        JOIN read_parquet('{w("g_inventor_disambiguated.parquet")}') gi ON gi.patent_id = f.citing
        JOIN team t ON t.application_id = f.application_id AND t.inventor_id = gi.inventor_id
        UNION
        SELECT DISTINCT f.application_id, f.citing FROM fwd f
        JOIN read_parquet('{w("g_assignee_disambiguated.parquet")}') ga ON ga.patent_id = f.citing
        JOIN read_parquet('{w("pg_asg.parquet")}') pa ON pa.assignee_id = ga.assignee_id
        JOIN apps a ON a.pgpub_id = pa.pgpub_id AND a.application_id = f.application_id
        WHERE ga.assignee_id <> ''
    """)

    con.execute(f"""
        CREATE OR REPLACE TABLE panel AS
        WITH tx AS (
          SELECT application_id,
            count(*) FILTER (WHERE event_code IN ('MCTNF', 'MCTFR')) AS n_rejections,
            arg_min(event_code, d) FILTER (WHERE event_code IN ('MCTNF', 'MCTFR', 'MN/=.', 'MCTEQ')) AS first_action
          FROM read_parquet('{w("patex_tx.parquet")}') GROUP BY 1
        ), fw AS (
          SELECT f.application_id,
            count(*) FILTER (WHERE s.citing IS NOT NULL) AS fwd5_self,
            count(*) FILTER (WHERE s.citing IS NULL AND f.cat = 'E') AS fwd5_exam,
            count(*) FILTER (WHERE s.citing IS NULL AND f.cat <> 'E') AS fwd5_appl
          FROM fwd f LEFT JOIN fwd_self s USING (application_id, citing) GROUP BY 1
        ), firm AS (
          SELECT pgpub_id, arg_min(assignee_id, seq) AS firm_id, arg_min(assignee_type, seq) AS assignee_type
          FROM read_parquet('{w("pg_asg.parquet")}') WHERE assignee_id <> '' GROUP BY 1
        ), nteam AS (SELECT application_id, count(*) AS n_inventors FROM team GROUP BY 1),
        exp AS (SELECT DISTINCT application_number AS application_id FROM read_parquet('{w("expedited.parquet")}'))
        SELECT a.application_id, a.pgpub_id, a.filing_date, year(a.filing_date) AS filing_year,
               a.published_date, a.cpc_group,
               coalesce(firm.firm_id, 'none') AS firm_id, coalesce(firm.assignee_type, 'none') AS assignee_type,
               x.examiner, x.art_unit, x.status, x.patent_id, x.issue_date, x.entity_type,
               coalesce(nt.n_inventors, 0) AS n_inventors,
               x.patent_id IS NOT NULL AS granted,
               tx.first_action = 'MN/=.' AS first_action_allow,
               tx.first_action IS NOT NULL AS has_action,
               coalesce(tx.n_rejections, 0) AS n_rejections,
               CASE WHEN x.patent_id IS NULL THEN false
                    WHEN year(x.issue_date) > 2014 THEN NULL
                    ELSE coalesce(m.paid12, false) END AS renew12,
               CASE WHEN x.patent_id IS NULL THEN false
                    WHEN year(x.issue_date) > 2018 THEN NULL
                    ELSE coalesce(m.paid8, false) END AS renew8,
               coalesce(r.rej_cites, 0) AS rej_cites, coalesce(r.rej_cites_pub, 0) AS rej_cites_pub,
               coalesce(fw.fwd5_exam, 0) AS fwd5_exam, coalesce(fw.fwd5_appl, 0) AS fwd5_appl,
               coalesce(fw.fwd5_self, 0) AS fwd5_self,
               exp.application_id IS NOT NULL AS expedited
        FROM apps a
        LEFT JOIN read_parquet('{w("patex_app.parquet")}') x USING (application_id)
        LEFT JOIN tx USING (application_id)
        LEFT JOIN read_parquet('{w("maint_all.parquet")}') m ON m.patent_id = x.patent_id
        LEFT JOIN rej r USING (application_id)
        LEFT JOIN fw USING (application_id)
        LEFT JOIN firm ON firm.pgpub_id = a.pgpub_id
        LEFT JOIN nteam nt USING (application_id)
        LEFT JOIN exp USING (application_id)
    """)
    con.execute(f"COPY panel TO '{out}' (FORMAT parquet)")
    con.execute(f"COPY team TO '{out.with_name(out.stem + '_team.parquet')}' (FORMAT parquet)")
    print(con.execute("""SELECT count(*), avg(granted::INT), avg(renew12::INT), avg(first_action_allow::INT),
                         avg(n_rejections), avg(rej_cites), avg(n_inventors), avg((firm_id = 'none')::INT),
                         avg(expedited::INT), avg((examiner IS NULL)::INT) FROM panel""").fetchone())


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
