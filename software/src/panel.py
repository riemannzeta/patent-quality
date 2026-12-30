"""Holder panel for the core software sample (and the union, flagged).

Builds three tables from sample.py and holders.py output plus maintenance fees and dockets:

  decisions.parquet   patent x fee stage (4th, 8th, 12th year). At risk if the previous
                      fee was paid and the stage's payment window had closed by the fee
                      file date. paid = the stage's fee was paid (late payments count).
                      The decision belongs to the holder of record on the due date
                      (grant + 3.5, 7.5, 11.5 years).
  patent_years.parquet patent x calendar year from the year after grant while the patent is
                      in force, through 2020 (docket coverage). Holder of record on July 1.
                      suit = a complaint naming the patent was filed that year;
                      suit_holder = one of its plaintiffs keys to the holder of record.
  transfers.parquet   every change of holder after grant, with buyer and seller types and
                      the kind of buyer (acquisition, purchase, non-practicing); decisions
                      and patent-years carry the kind behind their current spell.

Usage: python src/panel.py RAW_DIR WORK_DIR
"""

import subprocess
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from common import CSV, connect, firm_key, norm  # noqa: E402

FEE_FILE_DATE = "2026-10-19"
# maintenance-fee payment codes by stage (1 = 4th year, 2 = 8th, 3 = 12th)
STAGE_CODES = {
    1: ["M1551", "M2551", "M3551", "M170", "M173", "M183", "M273", "M283", "F170", "F173", "F273"],
    2: ["M1552", "M2552", "M3552", "M171", "M174", "M184", "M274", "M284", "F171", "F174", "F274"],
    3: ["M1553", "M2553", "M3553", "M172", "M175", "M185", "M275", "M285", "F172", "F175", "F275"],
}


def main(raw: Path, work: Path) -> None:
    con = connect(work)
    w = lambda f: work / f
    con.execute(f"CREATE OR REPLACE TABLE s AS SELECT * FROM read_parquet('{w('sample.parquet')}')")
    con.execute(f"CREATE OR REPLACE TABLE sp AS SELECT * FROM read_parquet('{w('spells.parquet')}') "
                "WHERE patent_id IN (SELECT patent_id FROM s)")
    con.execute(f"CREATE OR REPLACE TABLE ht AS SELECT * FROM read_parquet('{w('holder_types.parquet')}')")

    # ---- maintenance fees
    mf = w("maint_sample.parquet")
    if not mf.exists():
        txt = w("maintfee.txt")
        with open(txt, "wb") as f:
            subprocess.run(["unzip", "-p", str(raw / "PTMNFEE2__MaintFeeEvents_20261020.zip"),
                            "MaintFeeEvents_20261019.txt"], stdout=f, check=True)
        con.execute(f"""
            COPY (
              SELECT ltrim(substr(line, 1, 13), '0') AS patent_id,
                     strptime(split_part(line, ' ', 6), '%Y%m%d')::DATE AS event_dt,
                     trim(split_part(line, ' ', 7)) AS code
              FROM read_csv('{txt}', header=false, columns={{'line': 'VARCHAR'}}, delim='\\x01', quote='')
              WHERE ltrim(substr(line, 1, 13), '0') IN (SELECT patent_id FROM s)
            ) TO '{mf}' (FORMAT parquet)
        """)
        txt.unlink()
    case = " ".join(f"WHEN code IN ({', '.join(repr(c) for c in cs)}) THEN {k}"
                    for k, cs in STAGE_CODES.items())
    con.execute(f"""
        CREATE OR REPLACE TABLE pay AS
        SELECT patent_id, CASE {case} END AS stage, min(event_dt) AS pay_dt,
               CASE WHEN any_value(code) SIMILAR TO '(M2|M27|M28|F27).*' THEN 'small'
                    WHEN any_value(code) LIKE 'M3%' THEN 'micro' ELSE 'large' END AS entity
        FROM read_parquet('{mf}') WHERE CASE {case} END IS NOT NULL
        GROUP BY 1, 2
    """)

    # holder of record at a date
    def holder_at(tbl: str, date_col: str) -> str:
        return f"""
          SELECT t.*, sp.holder, sp.spell, sp.kind AS spell_kind, sp.start_dt AS spell_start
          FROM {tbl} t
          ASOF LEFT JOIN sp ON sp.patent_id = t.patent_id AND sp.start_dt <= t.{date_col}"""

    # ---- fee decisions
    con.execute(f"""
        CREATE OR REPLACE TABLE dec0 AS
        WITH st AS (SELECT unnest([1, 2, 3]) AS stage)
        SELECT s.patent_id, st.stage, s.grant_date,
               s.grant_date + to_months(CAST(12 * (4 * st.stage - 0.5) AS INT)) AS due_dt,
               s.grant_date + to_months(CAST(12 * (4 * st.stage) AS INT)) AS close_dt,
               p.pay_dt IS NOT NULL AS paid, p.entity
        FROM s CROSS JOIN st
        LEFT JOIN pay p ON p.patent_id = s.patent_id AND p.stage = st.stage
        WHERE s.grant_date + to_months(CAST(12 * (4 * st.stage) AS INT)) <= DATE '{FEE_FILE_DATE}'
    """)
    con.execute("""
        CREATE OR REPLACE TABLE dec1 AS
        SELECT d.* FROM dec0 d
        LEFT JOIN dec0 prev ON prev.patent_id = d.patent_id AND prev.stage = d.stage - 1
        WHERE d.stage = 1 OR prev.paid
    """)
    con.execute(f"""
        CREATE OR REPLACE TABLE decisions AS
        SELECT h.*, ht.htype, ht.orig_n, ht.acq_n
        FROM ({holder_at('dec1', 'due_dt')}) h
        LEFT JOIN ht ON ht.holder = h.holder AND ht.yr = year(h.due_dt)
    """)

    # ---- lapse date: the close of the first unpaid stage's window
    con.execute("""
        CREATE OR REPLACE TABLE lapse AS
        SELECT patent_id, min(close_dt) FILTER (WHERE NOT paid) AS lapse_dt FROM dec1 GROUP BY 1
    """)

    # ---- dockets: complaints per patent and year, and whether a plaintiff is the holder
    lit = w("PTLITIG__2020__patents.csv")
    nm = w("PTLITIG__2020__names.csv")
    for f in (lit, nm):
        if not f.exists():
            with open(f, "wb") as out:
                subprocess.run(["unzip", "-p", str(raw / f"{f.name}.zip")], stdout=out, check=True)
    con.execute(f"""
        CREATE OR REPLACE TABLE suits AS
        SELECT DISTINCT ltrim(patent, '0') AS patent_id, case_number, district_id,
               try_cast(date_filed AS DATE) AS date_filed
        FROM read_csv('{lit}', {CSV})
        WHERE patent_doc_type = 'Patent' AND ltrim(patent, '0') IN (SELECT patent_id FROM s)
    """)
    con.execute(f"""
        CREATE OR REPLACE TABLE plaintiffs AS
        SELECT DISTINCT case_number, district_id, {firm_key('name')} AS pkey
        FROM read_csv('{nm}', {CSV}) WHERE party_type = 'Plaintiff'
          AND (case_number, district_id) IN (SELECT case_number, district_id FROM suits)
    """)
    con.execute(f"""
        CREATE OR REPLACE TABLE suits_h AS
        SELECT h.*, EXISTS (
                 SELECT 1 FROM plaintiffs p
                 WHERE p.case_number = h.case_number AND p.district_id = h.district_id
                   AND p.pkey = h.holder
               ) AS holder_plaintiff
        FROM ({holder_at('suits', 'date_filed')}) h
        WHERE h.date_filed IS NOT NULL
    """)

    # ---- patent-years, in force, year after grant through 2020
    con.execute("""
        CREATE OR REPLACE TABLE py0 AS
        SELECT s.patent_id, y.yr, make_date(y.yr::INT, 7, 1) AS mid_dt
        FROM s JOIN lapse l USING (patent_id),
             (SELECT range::INT AS yr FROM range(2002, 2021)) y
        WHERE y.yr > year(s.grant_date)
          AND (l.lapse_dt IS NULL OR make_date(y.yr::INT, 7, 1) < l.lapse_dt)
          AND y.yr < year(s.filing_date) + 20
    """)
    con.execute(f"""
        CREATE OR REPLACE TABLE patent_years AS
        WITH sy AS (
          SELECT patent_id, year(date_filed) AS yr, count(*) AS n_suits,
                 count(*) FILTER (WHERE holder_plaintiff) AS n_suits_holder
          FROM suits_h GROUP BY 1, 2
        ), pl AS (
          SELECT patent_id, pledge_dt, coalesce(release_dt, DATE '2100-01-01') AS release_dt
          FROM read_parquet('{w("pledges.parquet")}')
        )
        SELECT h.patent_id, h.yr, h.holder, h.spell, h.spell_kind, h.spell_start,
               ht.htype, ht.orig_n, ht.acq_n,
               coalesce(sy.n_suits, 0) > 0 AS suit, coalesce(sy.n_suits_holder, 0) > 0 AS suit_holder,
               EXISTS (SELECT 1 FROM pl WHERE pl.patent_id = h.patent_id
                         AND pl.pledge_dt <= h.mid_dt AND pl.release_dt > h.mid_dt) AS pledged
        FROM ({holder_at('py0', 'mid_dt')}) h
        LEFT JOIN ht ON ht.holder = h.holder AND ht.yr = h.yr
        LEFT JOIN sy ON sy.patent_id = h.patent_id AND sy.yr = h.yr
    """)

    # ---- transfers after grant, with the kind of buyer (h1_buyers.py explains the rule):
    #   non-practicing  NPE, or a buyer that originated < 5 patents before the transfer year
    #                   (unless labelled operating)
    #   acquisition     a merger, or >= 80% of the seller's patents in force moved to this
    #                   buyer within a year of their first transfer
    #   defensive       a buyer labelled defensive (RPX, Rockstar, CPTN)
    #   purchase        any other transfer to an operating company
    labels = pd.read_csv(Path(__file__).parent.parent / "labels" / "holder_labels.csv")
    con.register("lab_df", labels)
    con.execute("""
        CREATE OR REPLACE TABLE deals AS
        WITH tr AS (
          SELECT patent_id, start_dt, prev_holder AS seller, holder AS buyer, kind
          FROM spells WHERE kind IN ('sale', 'merger')
        ), pair AS (SELECT seller, buyer, min(start_dt) AS d0 FROM tr GROUP BY 1, 2),
        moved AS (
          SELECT p.seller, p.buyer, p.d0, count(DISTINCT t.patent_id) AS n_moved,
                 bool_or(t.kind = 'merger') AS any_merger
          FROM pair p JOIN tr t ON t.seller = p.seller AND t.buyer = p.buyer
           AND t.start_dt < p.d0 + INTERVAL 1 YEAR
          GROUP BY 1, 2, 3
        ), held AS (
          SELECT p.seller, p.buyer, count(*) AS n_held
          FROM pair p JOIN spells s ON s.holder = p.seller AND s.start_dt < p.d0
           AND (s.end_dt IS NULL OR s.end_dt >= p.d0)
          GROUP BY 1, 2
        )
        SELECT m.seller, m.buyer, m.any_merger,
               m.n_moved / greatest(coalesce(h.n_held, m.n_moved), m.n_moved) AS share_moved
        FROM moved m LEFT JOIN held h USING (seller, buyer)
    """)
    con.execute("""
        CREATE OR REPLACE TABLE transfers AS
        SELECT t.patent_id, t.start_dt AS transfer_dt, t.kind, t.lot_n, t.rf_id, t.spell,
               t.prev_holder AS seller, t.holder AS buyer,
               hs.htype AS seller_type, hb.htype AS buyer_type,
               year(t.start_dt) - year(s.grant_date) AS age,
               d.share_moved,
               CASE WHEN hb.htype = 'defensive' THEN 'defensive'
                    WHEN hb.htype = 'npe'
                         OR (coalesce(hb.orig_n, 0) < 5
                             AND t.holder NOT IN (SELECT holder FROM lab_df WHERE label = 'operating'))
                    THEN 'non-practicing'
                    WHEN coalesce(d.any_merger, false) OR d.share_moved >= 0.8 THEN 'acquisition'
                    ELSE 'purchase' END AS buyer_kind
        FROM sp t JOIN s USING (patent_id)
        LEFT JOIN ht hs ON hs.holder = t.prev_holder AND hs.yr = year(t.start_dt)
        LEFT JOIN ht hb ON hb.holder = t.holder AND hb.yr = year(t.start_dt)
        LEFT JOIN deals d ON d.seller = t.prev_holder AND d.buyer = t.holder
        WHERE t.spell > 0
    """)
    # the kind of buyer behind each decision's and patent-year's current spell
    for tbl in ("decisions", "patent_years"):
        con.execute(f"""
            CREATE OR REPLACE TABLE {tbl} AS
            SELECT x.*, CASE WHEN x.spell = 0 THEN 'original' ELSE t.buyer_kind END AS buyer_kind
            FROM {tbl} x LEFT JOIN transfers t USING (patent_id, spell)
        """)
    for t in ("decisions", "patent_years", "transfers", "suits_h", "lapse"):
        con.execute(f"COPY {t} TO '{w(t + '.parquet')}' (FORMAT parquet)")
        print(t, con.execute(f"SELECT count(*) FROM {t}").fetchone()[0])


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
