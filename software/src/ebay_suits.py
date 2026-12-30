"""Side check: does a suit-based NPE rule change H4's eBay result? (Rule in README.md,
"Phase 6", written before this ran.)

A holder is an NPE at the eBay reference date (2005-05-15) if it was a plaintiff in at least
3 patent suits filed 2000-01-01 to the reference date and did not originate at least half of
the distinct patents asserted in them (the name on the patent keys to someone else).
Otherwise it keeps its Phase 4 type. H4's eBay models are rerun with that type.

The rule as first written counted any plaintiff and called a patent originated when the name
on it keyed to the plaintiff. Its first run labelled Microsoft, HP, Sun and Hitachi NPEs:
in declaratory-judgment suits the plaintiff is the accused infringer. The amended rule counts
only suits in which the plaintiff is the patent's holder of record (software-sample patents)
and calls a patent not originated when the holder bought it.

Writes OUT/ebay_suits/h4*.csv, OUT/ebay_suits/suit_npes.csv (amended rule) and
OUT/ebay_suits/suit_npes_first_rule.csv.

Usage: python src/ebay_suits.py WORK_DIR OUT_DIR
"""

import sys
from pathlib import Path

import duckdb

sys.path.insert(0, str(Path(__file__).parent))
import h4  # noqa: E402
from common import CSV, firm_key  # noqa: E402

REF = "2005-05-15"


def suit_npes(work: Path):
    """Amended after the first run (see module docstring): plaintiffs come from suits on
    software-sample patents in which the plaintiff is the holder of record, so declaratory
    judgment plaintiffs (accused infringers suing first) drop out; "did not originate" means
    the holder bought the patent (its spell began with a sale)."""
    con = duckdb.connect()
    return con.execute(f"""
        SELECT holder, count(DISTINCT (case_number, district_id)) AS cases,
               count(DISTINCT patent_id) AS patents,
               count(DISTINCT patent_id) FILTER (WHERE spell > 0 AND spell_kind = 'sale') AS not_originated
        FROM '{work}/suits_h.parquet'
        WHERE holder_plaintiff AND date_filed BETWEEN DATE '2000-01-01' AND DATE '{REF}'
        GROUP BY 1
        HAVING count(DISTINCT (case_number, district_id)) >= 3
           AND count(DISTINCT patent_id) FILTER (WHERE spell > 0 AND spell_kind = 'sale')
               >= 0.5 * count(DISTINCT patent_id)
    """).df()


def suit_npes_any_plaintiff(work: Path):
    """The rule as first written: any plaintiff, originated = name on the patent. Kept for the
    record; it calls Microsoft, HP and Sun NPEs because declaratory-judgment plaintiffs are
    accused infringers suing over someone else's patents."""
    con = duckdb.connect()
    lit, nm = work / "PTLITIG__2020__patents.csv", work / "PTLITIG__2020__names.csv"
    return con.execute(f"""
        WITH s AS (SELECT DISTINCT case_number, district_id, ltrim(patent, '0') AS patent_id
                   FROM read_csv('{lit}', {CSV})
                   WHERE patent_doc_type = 'Patent'
                     AND try_cast(date_filed AS DATE) BETWEEN DATE '2000-01-01' AND DATE '{REF}'),
        pl AS (SELECT DISTINCT case_number, district_id, {firm_key('name')} AS pkey
               FROM read_csv('{nm}', {CSV}) WHERE party_type = 'Plaintiff'),
        face AS (SELECT patent_id, any_value({firm_key('org')}) AS okey
                 FROM '{work}/g_assignee0_raw.parquet' GROUP BY 1),
        x AS (SELECT pl.pkey, s.case_number, s.district_id, s.patent_id, face.okey
              FROM s JOIN pl USING (case_number, district_id) LEFT JOIN face USING (patent_id))
        SELECT pkey AS holder, count(DISTINCT (case_number, district_id)) AS cases,
               count(DISTINCT patent_id) AS patents,
               count(DISTINCT patent_id) FILTER (WHERE okey IS DISTINCT FROM pkey) AS not_originated
        FROM x GROUP BY 1
        HAVING count(DISTINCT (case_number, district_id)) >= 3
           AND count(DISTINCT patent_id) FILTER (WHERE okey IS DISTINCT FROM pkey) >= 0.5 * count(DISTINCT patent_id)
    """).df()


def main(work: Path, out: Path) -> None:
    out = out / "ebay_suits"
    out.mkdir(parents=True, exist_ok=True)
    suit_npes_any_plaintiff(work).to_csv(out / "suit_npes_first_rule.csv", index=False)
    npes = suit_npes(work)
    npes.to_csv(out / "suit_npes.csv", index=False)
    keys = set(npes.holder)
    base = h4.ref_types

    def ref_types(con, work_, ref):
        rt = base(con, work_, ref)
        rt["phase4_type"] = rt.ref_type
        rt.loc[rt.ref_holder.isin(keys), "ref_type"] = "npe"
        moved = rt[(rt.phase4_type != "npe") & (rt.ref_type == "npe")]
        print(f"suit rule moves {len(moved):,} patents of {moved.ref_holder.nunique()} holders to NPE; "
              f"NPE patents now {(rt.ref_type == 'npe').sum():,} (Phase 4: {(rt.phase4_type == 'npe').sum():,})",
              flush=True)
        print(moved.ref_holder.value_counts().head(25).to_string(), flush=True)
        return rt

    wald0 = h4.wald

    def wald(m, terms):  # a lead the model drops for collinearity leaves the test
        return wald0(m, [t for t in terms if t in m.coef().index])

    h4.ref_types, h4.wald = ref_types, wald
    h4.RULINGS = {"eBay": h4.RULINGS["eBay"]}
    h4.main(work, out)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
