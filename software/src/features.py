"""Pre-grant indicators of quality Q, one row per core patent.

  first_words   words in the first independent claim at grant (more words, more
                limitations, narrower claim)
  min_words     words in the shortest independent claim at grant
  n_indep       independent claims at grant
  narrowing     log words of the first independent claim at grant minus at
                publication; positive when examination added limitations
  leniency      examiner's leave-one-out grant rate within art unit x filing year,
                minus that art unit-year's rate (apps.py)
  alice_p       Alice vulnerability score (alice.py), pre-Alice grants only

Every indicator is fixed by grant, so none can respond to the holder's later choices.

Writes WORK/features.parquet.

Usage: python src/features.py RAW_DIR WORK_DIR
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import TSV, connect, stream  # noqa: E402


def main(raw: Path, work: Path) -> None:
    con = connect(work)
    con.execute(f"CREATE OR REPLACE TABLE sids AS SELECT application_id FROM '{work}/sample.parquet' WHERE core")
    pg = stream(con, raw / "PVPGPUBDIS__pg_published_application.tsv.zip", "pgpub_id, application_id",
                "application_id IN (SELECT application_id FROM sids)", work / "pg_core.parquet", TSV)
    alice = work / "alice_scores.parquet"
    al_join = f"LEFT JOIN '{alice}' al USING (patent_id)" if alice.exists() else ""
    al_col = "al.alice_p" if alice.exists() else "NULL::DOUBLE AS alice_p"
    con.execute(f"""
        COPY (
          SELECT s.patent_id, s.cpc_subclass, year(s.grant_date) AS gy, year(s.filing_date) AS fy, s.grant_date,
                 g.first_indep_words AS first_words, g.min_indep_words AS min_words, g.n_indep,
                 ln(g.first_indep_words) - ln(pc.first_indep_words) AS narrowing,
                 a.leniency, a.examiner, a.art_unit, a.firm, a.entity_type, {al_col}
          FROM '{work}/sample.parquet' s
          LEFT JOIN '{work}/claims_grant_*.parquet' g ON g.id = s.patent_id
          LEFT JOIN (SELECT p.application_id, arg_min(c.first_indep_words, p.pgpub_id) AS first_indep_words
                     FROM {pg} p JOIN '{work}/claims_pub_*.parquet' c ON c.id = p.pgpub_id GROUP BY 1) pc
                 USING (application_id)
          LEFT JOIN (SELECT * FROM '{work}/apps.parquet' WHERE granted) a USING (patent_id)
          {al_join}
          WHERE s.core
        ) TO '{work}/features.parquet' (FORMAT parquet)
    """)
    print(con.execute(f"""SELECT count(*) n, count(first_words) claims, count(narrowing) narrowing,
                                 count(leniency) leniency, count(alice_p) alice
                          FROM '{work}/features.parquet'""").df().to_string())


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
