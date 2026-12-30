"""Software-patent sample: US utility patents filed 2001-2014, under two definitions,
plus an early cohort filed 1995-2000 (flag `early`) for the eBay test in Phase 4.

  class rule  primary current CPC subclass in G06F, G06Q, G06N or H04L
  text rule   Bessen & Hunt (2007): spec has "software", or both "computer" and "program";
              title has none of chip, semiconductor, bus, circuit, circuitry; spec has none
              of antigen, antigenic, chromatography (flags from text_rule.py)
  core        class AND text, filed 2001-2014 (the study sample);  union  class OR text
  core_early  class AND text, filed 1995-2000 (Phase 4 eBay test only)

Expedited applications (Track One, accelerated exam, make-special, PPH) are flagged, as in
the pilot, and dropped from core and union.

Writes WORK/sample.parquet, one row per patent in the union.

Usage: python src/sample.py RAW_DIR WORK_DIR
"""

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import CSV, TSV, connect, stream  # noqa: E402

CLASSES = ("G06F", "G06Q", "G06N", "H04L")
EXPEDITED = ("AERQ", "P003", "MP003", "SEMIGR", "MT1GR", "MPDTG", "PDPH", "MPDPH")


def expedited(raw: Path, work: Path) -> Path:
    out = work / "expedited.parquet"
    if not out.exists():
        tmp = work / "transactions_expedited.csv"
        pat = "|".join(f',"{c}",' for c in EXPEDITED)
        unzip = subprocess.Popen(["unzip", "-p", str(raw / "ECOPAIR__2025__transactions_25.csv.zip")],
                                 stdout=subprocess.PIPE)
        with open(tmp, "wb") as f:
            subprocess.run(["grep", "-E", f"^application_number|{pat}"], stdin=unzip.stdout,
                           stdout=f, check=True)
        unzip.wait()
        con = connect(work, "tmp.duckdb")
        con.execute(f"""COPY (SELECT DISTINCT application_number AS application_id
                              FROM read_csv('{tmp}', {CSV})) TO '{out}' (FORMAT parquet)""")
        tmp.unlink()
    return out


def main(raw: Path, work: Path) -> None:
    con = connect(work)
    pv = lambda n: raw / f"PVGPATDIS__{n}.tsv.zip"
    pat = stream(con, pv("g_patent"),
                 "patent_id, try_cast(patent_date AS DATE) AS grant_date, patent_title AS title, "
                 "try_cast(num_claims AS INT) AS num_claims",
                 "patent_type = 'utility'", work / "g_patent.parquet", TSV)
    app = stream(con, pv("g_application"),
                 "patent_id, application_id, try_cast(filing_date AS DATE) AS filing_date",
                 "true", work / "g_application.parquet", TSV)
    cpc = stream(con, pv("g_cpc_current"),
                 "patent_id, cpc_subclass, split_part(cpc_group, '/', 1) AS cpc_group",
                 "cpc_sequence = '0'", work / "g_cpc0.parquet", TSV)
    ex = expedited(raw, work)
    flags = f"read_parquet('{work}/text_flags_*.parquet')"
    classes = ", ".join(f"'{c}'" for c in CLASSES)
    con.execute(f"""
        CREATE OR REPLACE TABLE sample AS
        WITH base AS (
          SELECT p.patent_id, a.application_id, a.filing_date, p.grant_date, p.title,
                 p.num_claims, c.cpc_subclass, c.cpc_group,
                 c.cpc_subclass IN ({classes}) AS class_rule,
                 coalesce(t.software OR (t.computer AND t.program), false)
                   AND NOT coalesce(t.antigen OR t.antigenic OR t.chromatography, false)
                   AND NOT regexp_matches(lower(p.title), '\\b(chip|semiconductor|bus|circuit|circuitry)\\b')
                   AS text_rule,
                 t.patent_id IS NOT NULL AS has_text,
                 x.application_id IS NOT NULL AS expedited
          FROM {pat} p
          JOIN {app} a USING (patent_id)
          LEFT JOIN {cpc} c USING (patent_id)
          LEFT JOIN {flags} t USING (patent_id)
          LEFT JOIN read_parquet('{ex}') x ON x.application_id = a.application_id
          WHERE a.filing_date BETWEEN DATE '1995-01-01' AND DATE '2014-12-31'
        )
        SELECT *, year(filing_date) < 2001 AS early,
               class_rule AND text_rule AND year(filing_date) >= 2001 AS core,
               class_rule AND text_rule AND year(filing_date) < 2001 AS core_early
        FROM base
        WHERE (class_rule OR text_rule) AND NOT expedited
    """)
    con.execute(f"COPY sample TO '{work / 'sample.parquet'}' (FORMAT parquet)")
    print(con.execute("""
        SELECT count(*) FILTER (WHERE NOT early) AS union_n, sum(core::INT) AS core_n,
               sum(core_early::INT) AS core_early_n, sum(class_rule::INT) AS class_n,
               sum(text_rule::INT) AS text_n, sum((NOT has_text)::INT) AS no_text
        FROM sample""").df().to_string())


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
