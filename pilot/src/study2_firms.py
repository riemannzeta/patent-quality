"""Firm for each Study 2 application, from recorded assignments rather than the publication.

Before 2012 most published applications name no assignee, so PatentsView's pre-grant
assignee table leaves about 40% of G06F applications without a firm. The USPTO Patent
Assignment Dataset records the inventors' assignment to their employer for granted and
abandoned applications alike. To keep the firm from depending on later events (a sale after
grant, say), only assignments recorded within two years of filing count; the earliest wins.
Firms are compared by the fuzzy firm key from robustness.py.

Writes WORK/study2_firm.parquet: application_id, firm_key, firm_source.

Usage: python src/study2_firms.py RAW_DIR WORK_DIR
"""

import sys
from pathlib import Path

import duckdb

sys.path.insert(0, str(Path(__file__).parent))
from robustness import firm_key  # noqa: E402
from study2_build import CSV, stream  # noqa: E402


def main(raw: Path, work: Path) -> None:
    con = duckdb.connect(str(work / "study2.duckdb"))
    con.execute("SET memory_limit='12GB'; SET preserve_insertion_order=false")
    w = lambda f: work / f
    stream(con, raw, "ECORSEXC__2025__2025_documentid.csv.zip", "rf_id, appno_doc_num AS application_id",
           "appno_doc_num IN (SELECT application_id FROM app_ids)", w("asn_doc.parquet"), CSV)
    stream(con, raw, "ECORSEXC__2025__2025_assignment.csv.zip",
           "rf_id, strptime(nullif(record_dt, ''), '%d%b%Y')::DATE AS record_dt",
           f"rf_id IN (SELECT rf_id FROM read_parquet('{w('asn_doc.parquet')}'))", w("asn_rec.parquet"), CSV)
    stream(con, raw, "ECORSEXC__2025__2025_assignment_conveyance.csv.zip", "rf_id, convey_ty, employer_assign",
           f"rf_id IN (SELECT rf_id FROM read_parquet('{w('asn_doc.parquet')}'))", w("asn_conv.parquet"), CSV)
    stream(con, raw, "ECORSEXC__2025__2025_assignee.csv.zip", "rf_id, ee_name",
           f"rf_id IN (SELECT rf_id FROM read_parquet('{w('asn_doc.parquet')}'))", w("asn_ee.parquet"), CSV)
    con.execute(f"""
        CREATE OR REPLACE TABLE firm AS
        WITH asn AS (
          SELECT d.application_id, arg_min({firm_key('e.ee_name')}, r.record_dt) AS fk
          FROM read_parquet('{w("asn_doc.parquet")}') d
          JOIN read_parquet('{w("asn_rec.parquet")}') r USING (rf_id)
          JOIN read_parquet('{w("asn_conv.parquet")}') c USING (rf_id)
          JOIN read_parquet('{w("asn_ee.parquet")}') e USING (rf_id)
          JOIN apps a ON a.application_id = d.application_id
          WHERE (c.convey_ty = 'assignment' OR c.employer_assign = '1')
            AND r.record_dt <= a.filing_date + INTERVAL 2 YEAR AND e.ee_name <> ''
          GROUP BY 1
        ), pub AS (
          SELECT a.application_id, arg_min({firm_key('p.org')}, p.seq) AS fk
          FROM apps a JOIN read_parquet('{w("pg_asg.parquet")}') p USING (pgpub_id)
          WHERE p.org <> '' GROUP BY 1
        )
        SELECT a.application_id, coalesce(asn.fk, pub.fk) AS firm_key,
               CASE WHEN asn.fk IS NOT NULL THEN 'assignment' WHEN pub.fk IS NOT NULL THEN 'publication'
                    ELSE 'none' END AS firm_source
        FROM apps a LEFT JOIN asn USING (application_id) LEFT JOIN pub USING (application_id)
    """)
    con.execute(f"COPY firm TO '{w('study2_firm.parquet')}' (FORMAT parquet)")
    print(con.execute("SELECT firm_source, count(*) FROM firm GROUP BY 1").fetchall())


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
