"""Live-patent table for every US utility patent filed 1990-2014 (all fields), for the
Phase 4 dyad (H5) and lot (H7) tests, which need each firm's whole portfolio in force.

  lapse_dt   close of the first maintenance-fee window left unpaid (as in panel.py)
  expiry_dt  filing date + 20 years (term adjustments and disclaimers ignored)
  end_dt     the earlier of the two: the patent is live on day x if grant <= x < end_dt
  cpc_group  primary current CPC main group ('G06F 16')

Writes WORK/live.parquet.

Usage: python src/live.py RAW_DIR WORK_DIR
"""

import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from common import connect  # noqa: E402
from panel import FEE_FILE_DATE, STAGE_CODES  # noqa: E402


def main(raw: Path, work: Path) -> None:
    con = connect(work, "phase4.duckdb")
    mf = work / "maint_all.parquet"
    if not mf.exists():
        txt = work / "maintfee_all.txt"
        with open(txt, "wb") as f:
            subprocess.run(["unzip", "-p", str(raw / "PTMNFEE2__MaintFeeEvents_20261020.zip"),
                            "MaintFeeEvents_20261019.txt"], stdout=f, check=True)
        case = " ".join(f"WHEN code IN ({', '.join(repr(c) for c in cs)}) THEN {k}"
                        for k, cs in STAGE_CODES.items())
        con.execute(f"""
            COPY (
              SELECT patent_id, stage, min(event_dt) AS pay_dt FROM (
                SELECT ltrim(substr(line, 1, 13), '0') AS patent_id,
                       try_strptime(split_part(line, ' ', 6), '%Y%m%d')::DATE AS event_dt,
                       CASE {case.replace('code', "trim(split_part(line, ' ', 7))")} END AS stage
                FROM read_csv('{txt}', header=false, columns={{'line': 'VARCHAR'}}, delim='\\x01', quote=''))
              WHERE stage IS NOT NULL GROUP BY 1, 2
            ) TO '{mf}' (FORMAT parquet)
        """)
        txt.unlink()
    con.execute(f"""
        COPY (
          WITH p AS (
            SELECT g.patent_id, a.filing_date, g.grant_date, c.cpc_subclass, c.cpc_group
            FROM '{work}/g_patent.parquet' g JOIN '{work}/g_application.parquet' a USING (patent_id)
            LEFT JOIN '{work}/g_cpc0.parquet' c USING (patent_id)
            WHERE a.filing_date BETWEEN DATE '1990-01-01' AND DATE '2014-12-31' AND g.grant_date IS NOT NULL
          ), st AS (SELECT unnest([1, 2, 3]) AS stage),
          due AS (
            SELECT p.patent_id, st.stage,
                   p.grant_date + to_months(CAST(48 * st.stage AS INT)) AS close_dt,
                   m.pay_dt IS NOT NULL AS paid
            FROM p CROSS JOIN st
            LEFT JOIN '{mf}' m ON m.patent_id = p.patent_id AND m.stage = st.stage
            WHERE p.grant_date + to_months(CAST(48 * st.stage AS INT)) <= DATE '{FEE_FILE_DATE}'
          ), lapse AS (
            SELECT patent_id, min(close_dt) FILTER (WHERE NOT paid) AS lapse_dt FROM due GROUP BY 1
          )
          SELECT p.*, l.lapse_dt, p.filing_date + INTERVAL 20 YEAR AS expiry_dt,
                 least(coalesce(l.lapse_dt, DATE '2100-01-01'), p.filing_date + INTERVAL 20 YEAR)::DATE AS end_dt
          FROM p LEFT JOIN lapse l USING (patent_id)
        ) TO '{work}/live.parquet' (FORMAT parquet)
    """)
    print(con.execute(f"""SELECT count(*) n, avg((lapse_dt IS NOT NULL)::INT) lapsed
                          FROM '{work}/live.parquet'""").df().to_string())


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
