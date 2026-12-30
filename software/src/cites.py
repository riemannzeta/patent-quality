"""Phase 5 inputs: forward citations, rejection-grounded citations, nearby filing volume N
and textual novelty for core patents (design in README.md, "Phase 5", written before this
ran).

  cit_core.parquet   one row per (cited core patent, citing patent): citing grant date,
                     examiner (PatentsView category 'cited by examiner'), self (the citing
                     patent's holder at grant held the cited patent on or before the citing
                     grant), later_holder (it held the cited patent at any time),
                     defendant (it was a defendant in a suit on the cited patent)
  rej_core.parquet   one row per (cited core patent, citing granted application) whose
                     102/103 rejection cites it: first mail date, own (same holder at grant)
  n_core.parquet     per core patent: primary CPC subgroup, N_post / N_pre (filings in
                     the subgroup in the five years after / before the filing year, other
                     holders only) with and without filings that cite the patent
  novelty.parquet    per core patent: words in title + abstract that appear in no title or
                     abstract of a US patent filed earlier

Usage: python src/cites.py RAW_DIR WORK_DIR
"""

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import CSV, TSV, connect, firm_key, stream  # noqa: E402

TOKEN = "regexp_extract_all(lower(coalesce(title, '') || ' ' || coalesce(abstract, '')), '[a-z]{3,}')"


def main(raw: Path, work: Path) -> None:
    con = connect(work, "phase5.duckdb")
    w = lambda f: f"read_parquet('{work / f}')"
    pv = lambda n: raw / f"PVGPATDIS__{n}.tsv.zip"
    con.execute(f"""CREATE OR REPLACE TABLE core AS
                    SELECT patent_id, application_id, filing_date, grant_date FROM {w('sample.parquet')} WHERE core""")
    # holder at grant of every patent (spell 0), and every holder a core patent has had
    con.execute(f"""CREATE OR REPLACE TABLE h0 AS
                    SELECT patent_id, holder FROM {w('spells.parquet')} WHERE spell = 0""")
    con.execute(f"""CREATE OR REPLACE TABLE hist AS
                    SELECT patent_id, holder, min(start_dt) AS first_dt FROM {w('spells.parquet')}
                    WHERE patent_id IN (SELECT patent_id FROM core) GROUP BY 1, 2""")

    # ---- defendants in any suit on a core patent (docket names, firm keys)
    lit, nm = work / "PTLITIG__2020__patents.csv", work / "PTLITIG__2020__names.csv"
    con.execute(f"""
        CREATE OR REPLACE TABLE defs AS
        SELECT DISTINCT ltrim(p.patent, '0') AS patent_id, {firm_key('n.name')} AS holder
        FROM read_csv('{lit}', {CSV}) p
        JOIN read_csv('{nm}', {CSV}) n USING (case_number, district_id)
        WHERE p.patent_doc_type = 'Patent' AND n.party_type = 'Defendant'
          AND ltrim(p.patent, '0') IN (SELECT patent_id FROM core)
    """)

    # ---- forward citations of core patents
    cit = stream(con, pv("g_us_patent_citation"),
                 "patent_id AS citing, citation_patent_id AS cited, citation_category AS category",
                 "citation_patent_id IN (SELECT patent_id FROM core)", work / "cit_raw.parquet", TSV)
    gp = w("g_patent.parquet")
    con.execute(f"""
        COPY (
          WITH c AS (SELECT cited, citing, bool_or(category = 'cited by examiner') AS examiner
                     FROM {cit} GROUP BY 1, 2)
          SELECT c.cited, c.citing, g.grant_date AS citing_grant, c.examiner, h.holder AS citing_holder,
                 EXISTS (SELECT 1 FROM hist x WHERE x.patent_id = c.cited AND x.holder = h.holder
                           AND x.first_dt <= g.grant_date) AS self,
                 EXISTS (SELECT 1 FROM hist x WHERE x.patent_id = c.cited AND x.holder = h.holder) AS later_holder,
                 EXISTS (SELECT 1 FROM defs d WHERE d.patent_id = c.cited AND d.holder = h.holder) AS defendant
          FROM c JOIN {gp} g ON g.patent_id = c.citing
          LEFT JOIN h0 h ON h.patent_id = c.citing
        ) TO '{work / "cit_core.parquet"}' (FORMAT parquet)
    """)

    # ---- citations in 102/103 rejections (Office Action Research Dataset, 2008-2017)
    oa, oc = work / "oa_mail.parquet", work / "oa_cit.parquet"
    for name, sel, where, out in [
        ("office_actions", "app_id, ifw_number, try_cast(mail_dt AS DATE) AS mail_dt", "true", oa),
        ("citations", "app_id, parsed AS cited, ifw_number",
         "citation_in_oa = '1' AND action_type IN ('102', '103') AND regexp_matches(parsed, '^[0-9]{6,8}$')", oc),
    ]:
        if not out.exists():
            p = subprocess.Popen(["unzip", "-p", str(raw / f"PTOFFACT__2017__{name}.csv.zip")], stdout=subprocess.PIPE)
            con.execute(f"""COPY (SELECT {sel} FROM read_csv('/dev/fd/{p.stdout.fileno()}', {CSV})
                                  WHERE {where}) TO '{out}' (FORMAT parquet)""")
            p.wait()
    con.execute(f"""
        COPY (
          SELECT ltrim(c.cited, '0') AS cited, a.patent_id AS citing, min(o.mail_dt) AS mail_dt,
                 any_value(h.holder) AS citing_holder,
                 bool_or(EXISTS (SELECT 1 FROM hist x WHERE x.patent_id = ltrim(c.cited, '0')
                                   AND x.holder = h.holder)) AS own
          FROM '{oc}' c JOIN '{oa}' o USING (app_id, ifw_number)
          JOIN {w('g_application.parquet')} a ON a.application_id = c.app_id
          LEFT JOIN h0 h ON h.patent_id = a.patent_id
          WHERE o.mail_dt IS NOT NULL AND ltrim(c.cited, '0') IN (SELECT patent_id FROM core)
          GROUP BY 1, 2
        ) TO '{work / "rej_core.parquet"}' (FORMAT parquet)
    """)

    # ---- nearby filing volume: primary CPC subgroup, filing year, holder at grant
    sg = stream(con, pv("g_cpc_current"), "patent_id, cpc_group AS subgroup",
                "cpc_sequence = '0'", work / "g_cpc0_sub.parquet", TSV)
    con.execute(f"""
        CREATE OR REPLACE TABLE fil AS
        SELECT s.patent_id, s.subgroup, year(a.filing_date) AS fy, h.holder
        FROM {sg} s JOIN {w('g_application.parquet')} a USING (patent_id)
        LEFT JOIN h0 h USING (patent_id)
        WHERE a.filing_date IS NOT NULL
    """)
    con.execute("CREATE OR REPLACE TABLE gy AS SELECT subgroup, fy, count(*) AS n FROM fil GROUP BY 1, 2")
    con.execute("CREATE OR REPLACE TABLE ghy AS SELECT subgroup, holder, fy, count(*) AS n FROM fil GROUP BY 1, 2, 3")
    con.execute(f"""
        COPY (
          WITH p AS (SELECT c.patent_id, f.subgroup, year(c.filing_date) AS fy, f.holder
                     FROM core c JOIN fil f USING (patent_id)),
          tot AS (SELECT p.patent_id,
                         sum(g.n) FILTER (WHERE g.fy BETWEEN p.fy + 1 AND p.fy + 5) AS post_all,
                         sum(g.n) FILTER (WHERE g.fy BETWEEN p.fy - 5 AND p.fy - 1) AS pre_all
                  FROM p JOIN gy g ON g.subgroup = p.subgroup AND g.fy BETWEEN p.fy - 5 AND p.fy + 5
                  GROUP BY 1),
          own AS (SELECT p.patent_id,
                         sum(g.n) FILTER (WHERE g.fy BETWEEN p.fy + 1 AND p.fy + 5) AS post_own,
                         sum(g.n) FILTER (WHERE g.fy BETWEEN p.fy - 5 AND p.fy - 1) AS pre_own
                  FROM p JOIN ghy g ON g.subgroup = p.subgroup AND g.holder = p.holder
                   AND g.fy BETWEEN p.fy - 5 AND p.fy + 5
                  GROUP BY 1),
          citing AS (SELECT p.patent_id, count(*) AS post_citing
                     FROM p JOIN read_parquet('{work / "cit_core.parquet"}') c ON c.cited = p.patent_id
                     JOIN fil f ON f.patent_id = c.citing
                     WHERE f.subgroup = p.subgroup AND f.fy BETWEEN p.fy + 1 AND p.fy + 5
                       AND f.holder IS DISTINCT FROM p.holder
                     GROUP BY 1)
          SELECT p.patent_id, p.subgroup,
                 coalesce(post_all, 0) - coalesce(post_own, 0) AS n_post_keep,
                 coalesce(post_all, 0) - coalesce(post_own, 0) - coalesce(post_citing, 0) AS n_post,
                 coalesce(pre_all, 0) - coalesce(pre_own, 0) AS n_pre
          FROM p LEFT JOIN tot USING (patent_id) LEFT JOIN own USING (patent_id)
          LEFT JOIN citing USING (patent_id)
        ) TO '{work / "n_core.parquet"}' (FORMAT parquet)
    """)

    # ---- novelty: words first seen in this patent's title or abstract (holder-free, so
    # a rerun after relabeling keeps the existing file)
    if (work / "novelty.parquet").exists():
        return report(con, w)
    ab = stream(con, pv("g_patent_abstract"), "patent_id, patent_abstract AS abstract", "true",
                work / "g_abstract.parquet", TSV)
    con.execute(f"""
        CREATE OR REPLACE TABLE txt AS
        SELECT g.patent_id, a.filing_date, g.title, b.abstract
        FROM {gp} g JOIN {w('g_application.parquet')} a USING (patent_id)
        LEFT JOIN {ab} b USING (patent_id)
        WHERE a.filing_date IS NOT NULL
    """)
    con.execute(f"""
        CREATE OR REPLACE TABLE first_seen AS
        SELECT word, min(filing_date) AS first_dt
        FROM (SELECT filing_date, unnest(list_distinct({TOKEN})) AS word FROM txt)
        GROUP BY 1
    """)
    con.execute(f"""
        COPY (
          WITH t AS (SELECT patent_id, filing_date, unnest(list_distinct({TOKEN})) AS word
                     FROM txt WHERE patent_id IN (SELECT patent_id FROM core))
          SELECT c.patent_id, count(t.word) FILTER (WHERE f.first_dt >= t.filing_date) AS new_words,
                 count(t.word) AS words
          FROM core c LEFT JOIN t USING (patent_id) LEFT JOIN first_seen f USING (word)
          GROUP BY 1
        ) TO '{work / "novelty.parquet"}' (FORMAT parquet)
    """)
    report(con, w)


def report(con, w) -> None:
    for f in ("cit_core", "rej_core", "n_core", "novelty"):
        print(f, con.execute(f"SELECT count(*) FROM {w(f + '.parquet')}").fetchone()[0], flush=True)
    print(con.execute(f"""SELECT avg(new_words), median(new_words), avg((new_words > 0)::INT) AS any_new,
                                 avg(words) FROM {w('novelty.parquet')}""").df().to_string())
    print(con.execute(f"""SELECT avg(n_post), median(n_post), avg(n_post_keep), avg(n_pre),
                                 avg((subgroup IS NULL)::INT) FROM {w('n_core.parquet')}""").df().to_string())


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
