"""Build the G06F 2001-2010 analysis table from the KPSS extended data.

Source: github.com/KPSS2017/Technological-Innovation-Resource-Allocation-and-Growth-Extended-Data
(Kogan, Papanikolaou, Seru & Stoffman 2017, updated through 2025). Covers only patents
granted to CRSP-listed firms.

Usage: python src/kpss_build.py RAW_DIR OUT_PARQUET
RAW_DIR holds KPSS_2025.zip and Match_patent_cpc_2025.zip as downloaded.
"""

import sys
import zipfile
from pathlib import Path

import duckdb


def extract(raw: Path, name: str) -> Path:
    csv = raw / f"{name}.csv"
    if not csv.exists():
        with zipfile.ZipFile(raw / f"{name}.zip") as z:
            z.extract(f"{name}.csv", raw)
    return csv


def main(raw: Path, out: Path) -> None:
    kpss = extract(raw, "KPSS_2025")
    cpc = extract(raw, "Match_patent_cpc_2025")
    con = duckdb.connect()
    con.execute(f"""
        COPY (
          WITH c AS (
            SELECT CAST(patent_num AS VARCHAR) AS patent_num, cpc
            FROM read_csv('{cpc}', header=true, all_varchar=true)
            WHERE regexp_matches(cpc, '(^|;)G06F[1-9][0-9]?/')
          )
          , fd AS (
            -- KPSS splits a firm's grant-day return equally across all patents granted that day
            SELECT permno, issue_date, count(*) AS n_firm_day
            FROM read_csv('{kpss}', header=true) GROUP BY ALL
          )
          SELECT CAST(k.patent_num AS VARCHAR) AS patent_num,
                 k.permno,
                 strptime(CAST(k.filing_date AS VARCHAR), '%Y%m%d')::DATE AS filing_date,
                 strptime(CAST(k.issue_date AS VARCHAR), '%Y%m%d')::DATE AS issue_date,
                 k.xi_real, k.cites, fd.n_firm_day,
                 c.cpc,
                 -- KPSS lists CPC codes alphabetically, so the primary code is unknown.
                 -- Use the first inventive G06F main group (G06F1-G06F40; 2xxx are indexing codes).
                 'G06F' || regexp_extract(c.cpc, '(^|;)G06F([1-9][0-9]?)/', 2) AS cpc_group,
                 len(string_split(c.cpc, ';')) AS n_cpc
          FROM read_csv('{kpss}', header=true) k
          JOIN c ON CAST(k.patent_num AS VARCHAR) = c.patent_num
          JOIN fd USING (permno, issue_date)
          WHERE k.filing_date BETWEEN 20010101 AND 20101231
        ) TO '{out}' (FORMAT parquet)
    """)
    n, nfirm = con.execute(f"SELECT count(*), count(DISTINCT permno) FROM '{out}'").fetchone()
    print(f"wrote {out}: {n:,} patents with an inventive G06F code, {nfirm:,} firms")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
