"""Flag expedited applications in the pilot table using PatEx prosecution events.

Excluded: accelerated examination requests (AERQ), granted petitions to make special
(P003/MP003, SEMIGR), Track One grants (MT1GR/MPDTG), and Patent Prosecution Highway
petition decisions (PDPH/MPDPH; PatEx does not separate grants from denials, so this
over-excludes slightly).

Usage: python src/exclusions.py RAW_DIR WORK_DIR PILOT_PARQUET
Rewrites PILOT_PARQUET with an `excluded` column.
"""

import subprocess
import sys
from pathlib import Path

import duckdb

CODES = ("AERQ", "P003", "MP003", "SEMIGR", "MT1GR", "MPDTG", "PDPH", "MPDPH")


def main(raw: Path, work: Path, pilot: Path) -> None:
    ex = work / "expedited.parquet"
    con = duckdb.connect()
    con.execute("SET memory_limit='12GB'; SET preserve_insertion_order=false")
    if not ex.exists():
        unzip = subprocess.Popen(["unzip", "-p", str(raw / "ECOPAIR__2025__transactions_25.csv.zip")],
                                 stdout=subprocess.PIPE)
        tsv = work / "transactions.csv"
        with open(tsv, "wb") as f:
            # keep the header plus only the event codes we need
            pat = "|".join(f',"{c}",' for c in CODES)
            subprocess.run(["grep", "-E", f"^application_number|{pat}"], stdin=unzip.stdout,
                           stdout=f, check=True)
        unzip.wait()
        con.execute(f"""
            COPY (SELECT DISTINCT application_number, event_code
                  FROM read_csv('{tsv}', header=true, all_varchar=true))
            TO '{ex}' (FORMAT parquet)
        """)
        tsv.unlink()
    con.execute(f"""
        COPY (
          SELECT p.* EXCLUDE (excluded), e.application_number IS NOT NULL AS excluded
          FROM (SELECT *, NULL AS excluded FROM '{pilot}') p
          LEFT JOIN (SELECT DISTINCT application_number FROM '{ex}') e
            ON e.application_number = p.application_id
        ) TO '{pilot}.tmp' (FORMAT parquet)
    """)
    Path(f"{pilot}.tmp").rename(pilot)
    n, k = con.execute(f"SELECT count(*), sum(excluded::INT) FROM '{pilot}'").fetchone()
    print(f"{k:,} of {n:,} pilot patents flagged as expedited")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
