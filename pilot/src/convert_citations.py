"""Stream g_us_patent_citation.tsv.zip (10 GB unzipped) into a slim parquet:
citing patent_id, citation_patent_id, and a one-letter category
(E examiner, A applicant, O other, T third party, U unknown).

Usage: python src/convert_citations.py RAW_DIR WORK_DIR
"""

import subprocess
import sys
from pathlib import Path

import duckdb


def main(raw: Path, work: Path) -> None:
    work.mkdir(parents=True, exist_ok=True)
    unzip = subprocess.Popen(
        ["unzip", "-p", str(raw / "PVGPATDIS__g_us_patent_citation.tsv.zip")],
        stdout=subprocess.PIPE)
    con = duckdb.connect()
    con.execute("SET memory_limit='12GB'")
    # DuckDB reads the pipe through /dev/fd of this process
    con.execute(f"""
        COPY (SELECT patent_id, citation_patent_id,
                CASE citation_category WHEN 'cited by examiner' THEN 'E'
                  WHEN 'cited by applicant' THEN 'A' WHEN 'cited by other' THEN 'O'
                  WHEN 'cited by third party' THEN 'T' ELSE 'U' END AS cat
              FROM read_csv('/dev/fd/{unzip.stdout.fileno()}', delim='\t', header=true,
                            quote='"', ignore_errors=true, all_varchar=true))
        TO '{work / "citation.parquet"}' (FORMAT parquet)
    """)
    unzip.wait()


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
