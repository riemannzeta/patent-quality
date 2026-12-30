"""A lean apps.parquet for features.py: examiner leniency for every core patent, without
the firm, fee and claim columns of apps.py (which need the assignment and maintenance-fee
tables). Leniency is computed exactly as apps.py does: regular utility applications filed
2001-2014 in software art units, granted or abandoned, expedited ones dropped; the
examiner's leave-one-out grant rate within art unit x filing year minus the art
unit-year's rate, for examiners with at least 10 other applications.

Writes WORK/apps.parquet (columns features.py reads; firm is NULL) and
WORK/g_assignee0_raw.parquet (first assignee printed on each patent, as holders.py names it).

Usage: python src/markman_features.py RAW_DIR WORK_DIR
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import CSV, TSV, connect, stream  # noqa: E402


def main(raw: Path, work: Path) -> None:
    con = connect(work)
    w = lambda f: work / f  # noqa: E731
    stream(con, raw / "PVGPATDIS__g_assignee_not_disambiguated.tsv.zip",
           "patent_id, raw_assignee_organization AS org", "assignee_sequence = '0'", w("g_assignee0_raw.parquet"), TSV)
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
        SELECT a.art_unit FROM {ad} a LEFT JOIN read_parquet('{w("sample.parquet")}') s USING (patent_id)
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
    con.execute(f"""
        COPY (
        WITH g AS (
          SELECT *, sum(granted::INT) OVER e AS ex_g, count(*) OVER e AS ex_n,
                 avg(granted::INT) OVER au AS au_rate
          FROM apps
          WINDOW e AS (PARTITION BY examiner, art_unit, fy), au AS (PARTITION BY art_unit, fy)
        )
        SELECT application_id, patent_id, granted, examiner, art_unit, entity_type, NULL::VARCHAR AS firm,
               CASE WHEN ex_n >= 11 THEN (ex_g - granted::INT) / (ex_n - 1) - au_rate END AS leniency,
               ex_n - 1 AS examiner_n
        FROM g) TO '{w("apps.parquet")}' (FORMAT parquet)
    """)
    print(con.execute(f"""SELECT count(*) n, avg(granted::INT) granted, count(DISTINCT art_unit) aus,
                                 count(leniency) with_len FROM '{w("apps.parquet")}'""").df().to_string())


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
