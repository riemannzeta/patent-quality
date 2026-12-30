"""Phase 6 inputs: continuation families (H10, H13), examiner pendency (H13) and inventors
(H11). Design in README.md, "Phase 6", written before this ran.

  families.parquet   every application linked to another by a continuation (CON) or
                     divisional (DIV) link: family id (the root, its earliest-filed
                     application), filing rank, filing date, patent id, issue date, the
                     link type to its parent
  pendency.parquet   every regular utility application filed 1995-2020 with a disposal
                     (issue, or abandonment status 160-169): pendency in years, examiner,
                     art unit, and the examiner's leave-one-out mean pendency within art
                     unit x filing year (examiners with at least 10 other applications)
  inventors.parquet  disambiguated inventor ids on core patents

Usage: python src/families.py RAW_DIR WORK_DIR
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from common import CSV, TSV, connect, stream  # noqa: E402


def components(edges: pd.DataFrame) -> dict:
    """Union-find over application ids."""
    parent: dict = {}

    def find(x):
        r = x
        while parent.get(r, r) != r:
            r = parent[r]
        while parent.get(x, x) != r:
            parent[x], x = r, parent[x]
        return r

    for a, b in zip(edges.a, edges.b):
        ra, rb = find(a), find(b)
        if ra != rb:
            parent[ra] = rb
    return {x: find(x) for x in set(edges.a) | set(edges.b)}


def main(raw: Path, work: Path) -> None:
    con = connect(work, "phase6.duckdb")
    w = lambda f: work / f
    d = "strptime(nullif({}, ''), '%d%b%Y')::DATE"
    ad = stream(con, raw / "ECOPAIR__2025__application_data_25.csv.zip",
                f"application_number AS application_id, {d.format('filing_date')} AS filing_date, "
                "examiner_full_name AS examiner, examiner_art_unit AS art_unit, "
                f"try_cast(appl_status_code AS INT) AS status, {d.format('appl_status_date')} AS status_date, "
                f"ltrim(patent_number, '0') AS patent_id, {d.format('patent_issue_date')} AS issue_date, "
                "application_type",
                f"application_type IN ('REGULAR', 'CONT', 'DIV', 'CIP') OR application_type = ''",
                w("patex_all.parquet"), CSV)
    cp = stream(con, raw / "ECOPAIR__2025__continuity_parents_25.csv.zip",
                "application_number AS child, parent_application_number AS parent, continuation_type AS ctype",
                "continuation_type IN ('CON', 'DIV', 'CIP')", w("continuity.parquet"), CSV)
    print(con.execute(f"SELECT application_type, count(*) FROM {ad} GROUP BY 1 ORDER BY 2 DESC").df().to_string())

    e = con.execute(f"SELECT child AS a, parent AS b FROM {cp} WHERE ctype IN ('CON', 'DIV')").df()
    comp = components(e)
    fam = pd.DataFrame({"application_id": list(comp), "fam_key": list(comp.values())})
    con.register("fam_df", fam)
    con.execute(f"""
        COPY (
          WITH f AS (SELECT f.application_id, f.fam_key, a.filing_date, a.patent_id, a.issue_date,
                            a.status, a.status_date
                     FROM fam_df f LEFT JOIN {ad} a USING (application_id)),
          lt AS (SELECT child AS application_id, string_agg(DISTINCT ctype, '+') AS link
                 FROM {cp} GROUP BY 1)
          SELECT f.*, arg_min(application_id, coalesce(filing_date, DATE '2100-01-01'))
                        OVER (PARTITION BY fam_key) AS family,
                 row_number() OVER (PARTITION BY fam_key ORDER BY filing_date NULLS LAST, application_id) AS rank,
                 count(*) OVER (PARTITION BY fam_key) AS fam_n, lt.link
          FROM f LEFT JOIN lt USING (application_id)
        ) TO '{w("families.parquet")}' (FORMAT parquet)
    """)

    con.execute(f"""
        COPY (
          WITH a AS (
            SELECT application_id, examiner, art_unit, year(filing_date) AS fy,
                   (coalesce(issue_date, status_date) - filing_date) / 365.25 AS pend
            FROM {ad}
            WHERE filing_date BETWEEN DATE '1995-01-01' AND DATE '2020-12-31'
              AND (coalesce(patent_id, '') <> '' AND issue_date IS NOT NULL OR status BETWEEN 160 AND 169)
              AND examiner <> '' AND art_unit <> ''),
          g AS (SELECT *, sum(pend) OVER e AS ex_s, count(*) OVER e AS ex_n,
                       avg(pend) OVER u AS au_mean
                FROM a WINDOW e AS (PARTITION BY examiner, art_unit, fy), u AS (PARTITION BY art_unit, fy))
          SELECT application_id, examiner, art_unit, fy, pend,
                 CASE WHEN ex_n >= 11 THEN (ex_s - pend) / (ex_n - 1) - au_mean END AS ex_pend
          FROM g
        ) TO '{w("pendency.parquet")}' (FORMAT parquet)
    """)

    con.execute(f"CREATE OR REPLACE TABLE core AS SELECT patent_id FROM '{w('sample.parquet')}' WHERE core")
    stream(con, raw / "PVGPATDIS__g_inventor_disambiguated.tsv.zip",
           "patent_id, inventor_id, try_cast(inventor_sequence AS INT) AS seq",
           "patent_id IN (SELECT patent_id FROM core)", w("inventors.parquet"), TSV)

    print(con.execute(f"""SELECT count(*) apps, count(DISTINCT family) fams,
                                 avg((patent_id <> '')::INT) granted, max(fam_n) max_n
                          FROM '{w("families.parquet")}'""").df().to_string())
    print(con.execute(f"""SELECT count(*) n, avg(pend) pend, count(ex_pend) with_ex, stddev(ex_pend) sd_ex
                          FROM '{w("pendency.parquet")}'""").df().to_string())
    print(con.execute(f"""SELECT count(DISTINCT patent_id) pats, count(DISTINCT inventor_id) invs
                          FROM '{w("inventors.parquet")}'""").df().to_string())


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
