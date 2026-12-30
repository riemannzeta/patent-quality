"""Application-level panel for H2 (examiner leniency): every regular utility application
filed 2001-2014 in a software art unit, granted or abandoned, so that nothing downstream
conditions on grant.

  software art unit  an art unit where at least half of the granted applications filed
                     2001-2014 are core software patents (sample.py)
  leniency           the examiner's grant rate on the other applications they disposed of
                     in the same art unit and filing year, minus that art unit-year's rate
                     (leave-one-out; examiners with at least 10 such applications)
  firm               earliest employer assignment recorded within two years of filing
                     (Patent Assignment Dataset), else the face assignee if granted
  outcomes           granted; alive at each fee stage (granted and fee paid, 0 otherwise);
                     first independent claim words at publication and at grant

Writes WORK/apps.parquet.

Usage: python src/apps.py RAW_DIR WORK_DIR
"""

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import CSV, TSV, connect, firm_key, stream  # noqa: E402
from panel import STAGE_CODES  # noqa: E402


def main(raw: Path, work: Path) -> None:
    con = connect(work)
    w = lambda f: work / f
    ad = stream(con, raw / "ECOPAIR__2025__application_data_25.csv.zip",
                "application_number AS application_id, strptime(nullif(filing_date, ''), '%d%b%Y')::DATE AS filing_date, "
                "examiner_full_name AS examiner, examiner_art_unit AS art_unit, "
                "try_cast(appl_status_code AS INT) AS status, earliest_pgpub_number AS pgpub, "
                "ltrim(patent_number, '0') AS patent_id, entity_type",
                "application_type = 'REGULAR' AND invention_type = 'UTL' AND "
                "strptime(nullif(filing_date, ''), '%d%b%Y')::DATE BETWEEN DATE '2001-01-01' AND DATE '2014-12-31'",
                w("patex_apps.parquet"), CSV)
    con.execute(f"""
        CREATE OR REPLACE TABLE swau AS
        SELECT a.art_unit, count(*) AS n_granted, avg(coalesce(s.core, false)::INT) AS core_share
        FROM {ad} a LEFT JOIN read_parquet('{w("sample.parquet")}') s USING (patent_id)
        WHERE a.patent_id <> '' GROUP BY 1
        HAVING count(*) >= 200 AND avg(coalesce(s.core, false)::INT) >= 0.5
    """)
    ex = f"read_parquet('{w('expedited.parquet')}')"
    con.execute(f"""
        CREATE OR REPLACE TABLE apps AS
        SELECT a.* REPLACE (coalesce(a.patent_id, '') AS patent_id), year(a.filing_date) AS fy,
               coalesce(a.patent_id, '') <> '' AS granted
        FROM {ad} a
        WHERE a.art_unit IN (SELECT art_unit FROM swau)
          AND (coalesce(a.patent_id, '') <> '' OR a.status BETWEEN 160 AND 169)
          AND a.application_id NOT IN (SELECT application_id FROM {ex})
          AND a.examiner <> ''
    """)
    con.execute("""
        CREATE OR REPLACE TABLE apps AS
        WITH g AS (
          SELECT *, sum(granted::INT) OVER e AS ex_g, count(*) OVER e AS ex_n,
                 avg(granted::INT) OVER au AS au_rate
          FROM apps
          WINDOW e AS (PARTITION BY examiner, art_unit, fy), au AS (PARTITION BY art_unit, fy)
        )
        SELECT * EXCLUDE (ex_g, ex_n),
               CASE WHEN ex_n >= 11 THEN (ex_g - granted::INT) / (ex_n - 1) - au_rate END AS leniency,
               ex_n - 1 AS examiner_n
        FROM g
    """)

    # firm at filing from employer assignments
    con.execute("CREATE OR REPLACE TABLE app_ids AS SELECT application_id, filing_date FROM apps")
    doc = f"read_parquet('{w('pad_doc.parquet')}')"
    con.execute(f"CREATE OR REPLACE TABLE a_rf AS SELECT DISTINCT d.rf_id, d.application_id FROM {doc} d JOIN app_ids USING (application_id)")
    rs = lambda n: raw / f"ECORSEXC__2025__2025_{n}.csv.zip"
    rec = stream(con, rs("assignment"), "rf_id, strptime(nullif(record_dt, ''), '%d%b%Y')::DATE AS record_dt",
                 "rf_id IN (SELECT rf_id FROM a_rf)", w("apps_rec.parquet"), CSV)
    cv = stream(con, rs("assignment_conveyance"), "rf_id, convey_ty, employer_assign",
                "rf_id IN (SELECT rf_id FROM a_rf)", w("apps_conv.parquet"), CSV)
    ee = stream(con, rs("assignee"), "rf_id, ee_name", "rf_id IN (SELECT rf_id FROM a_rf)",
                w("apps_ee.parquet"), CSV)
    con.execute(f"""
        CREATE OR REPLACE TABLE afirm AS
        SELECT r.application_id, arg_min({firm_key('e.ee_name')}, rc.record_dt) AS firm
        FROM a_rf r JOIN {rec} rc USING (rf_id) JOIN {cv} c USING (rf_id) JOIN {ee} e USING (rf_id)
        JOIN app_ids a USING (application_id)
        WHERE (c.employer_assign = '1' OR c.convey_ty IN ('assignment', 'employee'))
          AND rc.record_dt <= a.filing_date + INTERVAL 2 YEAR AND e.ee_name <> ''
        GROUP BY 1
    """)

    # maintenance fees for every granted application in the panel
    mf = w("maint_apps.parquet")
    if not mf.exists():
        txt = w("maintfee.txt")
        with open(txt, "wb") as f:
            subprocess.run(["unzip", "-p", str(raw / "PTMNFEE2__MaintFeeEvents_20261020.zip"),
                            "MaintFeeEvents_20261019.txt"], stdout=f, check=True)
        con.execute(f"""
            COPY (SELECT ltrim(substr(line, 1, 13), '0') AS patent_id, trim(split_part(line, ' ', 7)) AS code
                  FROM read_csv('{txt}', header=false, columns={{'line': 'VARCHAR'}}, delim='\\x01', quote='')
                  WHERE ltrim(substr(line, 1, 13), '0') IN (SELECT patent_id FROM apps WHERE granted))
            TO '{mf}' (FORMAT parquet)
        """)
        txt.unlink()
    case = " ".join(f"WHEN code IN ({', '.join(repr(c) for c in cs)}) THEN {k}" for k, cs in STAGE_CODES.items())
    con.execute(f"""
        CREATE OR REPLACE TABLE apay AS
        SELECT patent_id, bool_or(CASE {case} END = 1) AS paid4, bool_or(CASE {case} END = 2) AS paid8,
               bool_or(CASE {case} END = 3) AS paid12
        FROM read_parquet('{mf}') GROUP BY 1
    """)
    pat = f"read_parquet('{w('g_patent.parquet')}')"
    cg = f"read_parquet('{w('claims_grant_*.parquet')}')"
    cp = f"read_parquet('{w('claims_pub_*.parquet')}')"
    face = f"read_parquet('{w('g_assignee0_raw.parquet')}')"
    con.execute(f"""
        CREATE OR REPLACE TABLE apps_out AS
        SELECT a.*, coalesce(f.firm, CASE WHEN a.granted THEN {firm_key('fa.org')} END) AS firm,
               p.grant_date, s.core, s.cpc_subclass,
               a.granted AND coalesce(m.paid4, false) AS alive4,
               a.granted AND coalesce(m.paid8, false) AS alive8,
               a.granted AND coalesce(m.paid12, false) AS alive12,
               p.grant_date + INTERVAL 4 YEAR <= DATE '2026-10-19' OR NOT a.granted AS due4,
               p.grant_date + INTERVAL 8 YEAR <= DATE '2026-10-19' OR NOT a.granted AS due8,
               p.grant_date + INTERVAL 12 YEAR <= DATE '2026-10-19' OR NOT a.granted AS due12,
               g.n_indep AS g_n_indep, g.min_indep_words AS g_min_words, g.first_indep_words AS g_first_words,
               c.n_indep AS p_n_indep, c.min_indep_words AS p_min_words, c.first_indep_words AS p_first_words
        FROM apps a
        LEFT JOIN afirm f USING (application_id)
        LEFT JOIN {face} fa ON fa.patent_id = a.patent_id AND a.granted
        LEFT JOIN {pat} p ON p.patent_id = a.patent_id
        LEFT JOIN read_parquet('{w("sample.parquet")}') s ON s.patent_id = a.patent_id
        LEFT JOIN apay m ON m.patent_id = a.patent_id
        LEFT JOIN (SELECT id, n_indep, min_indep_words, first_indep_words FROM {cg}) g ON g.id = a.patent_id
        LEFT JOIN (SELECT id, any_value(n_indep) AS n_indep, any_value(min_indep_words) AS min_indep_words,
                          any_value(first_indep_words) AS first_indep_words FROM {cp} GROUP BY 1) c
               ON c.id = regexp_replace(a.pgpub, '^US|A1$|A2$|A9$', '', 'g')
    """)
    con.execute(f"COPY apps_out TO '{w('apps.parquet')}' (FORMAT parquet)")
    print(con.execute("""SELECT count(*) n, avg(granted::INT) granted, count(DISTINCT art_unit) aus,
                                count(leniency) with_len, avg((firm IS NOT NULL)::INT) firm_share,
                                count(p_first_words) pub_claims, count(g_first_words) grant_claims
                         FROM apps_out""").df().to_string())


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
