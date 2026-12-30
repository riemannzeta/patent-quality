"""Price the PACER purchases needed to run Markmanator's pipeline on every litigated core
software patent. Buys nothing.

1. Litigated core patents: PTLITIG 2020 (patents.csv) joined to the core sample; their
   district cases (cases.csv, complaints filed through 2020).
2. Claim-construction documents: every docket entry of those cases (documents.csv) is
   tagged with Markmanator's finder regexes (markmanator.ingest.pilot.classify, copied
   here): joint statements and construction orders.
3. Cost at PACER's rate, $0.10 a page capped at $3.00 a document (docket reports too).
   Docket text does not carry page counts, so every document is priced at the cap
   (orders and statements usually exceed 30 pages; a short one costs less, so the
   prices are upper bounds per document).

Writes OUT/price_cases.csv (one row per case) and OUT/price_summary.csv.

Usage: python src/markman_price.py RAW_DIR WORK_DIR OUT_DIR [ids.parquet]
"""

import re
import subprocess
import sys
from pathlib import Path

import duckdb
import pandas as pd

CAP = 3.00

# markmanator.ingest.pilot, 2026-10-31
_STATEMENT = re.compile(r"joint claim construction (?:and prehearing )?(?:statement|chart|brief)", re.I)
_STATEMENT_REJECT = re.compile(r"\b(?:motion|stipulat\w*|proposed order|notice of|order (?:granting|denying|re))\b", re.I)
_ORDER_TOPIC = re.compile(r"claim[- ]construction|construing|markman", re.I)
_ORDER_REJECT = re.compile(
    r"\b(?:motion|stipulat\w*|proposed|reconsider\w*|schedul\w*|transcript|tutorial|"
    r"hearing|extend\w*|deadline|brief|statement|filed by|referr\w*|docket control)\b", re.I)


def classify(label: str, short: str) -> str | None:
    head = re.split(r"signed by", label, maxsplit=1, flags=re.I)[0][:200]
    m = _STATEMENT.search(head[:150])
    if m and not _STATEMENT_REJECT.search(head[: m.start()]):
        return "statement"
    signed = "signed by" in label.lower() or short.lower().startswith(("order", "memorandum", "opinion"))
    if signed and _ORDER_TOPIC.search(head) and not _ORDER_REJECT.search(head):
        return "order"
    return None


def main(raw: Path, work: Path, out: Path, ids: Path | None) -> None:
    out.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    tmp = work / "ptlitig"
    tmp.mkdir(exist_ok=True)
    for n in ("cases", "patents", "documents"):
        p = tmp / f"{n}.csv"
        if not p.exists():
            with open(p, "wb") as f:
                subprocess.run(["unzip", "-p", str(raw / f"PTLITIG__2020__{n}.csv.zip")], stdout=f, check=True)
    keep = (f"SELECT patent_id FROM '{ids}'" if ids else
            f"SELECT patent_id FROM '{work}/sample.parquet' WHERE core")
    opts = "header=true, all_varchar=true, ignore_errors=true, null_padding=true, parallel=false"
    con.execute(f"""CREATE TABLE lp AS SELECT DISTINCT case_row_id, ltrim(patent, '0') AS patent_id
                    FROM read_csv('{tmp}/patents.csv', {opts}) WHERE ltrim(patent, '0') IN ({keep})""")
    con.execute(f"""CREATE TABLE cs AS SELECT case_row_id, case_number, district_id, case_name, date_filed, date_closed
                    FROM read_csv('{tmp}/cases.csv', {opts}) WHERE case_row_id IN (SELECT case_row_id FROM lp)""")
    docs = con.execute(f"""SELECT case_row_id, doc_number, attachment, coalesce(short_description, '') AS short,
                                  coalesce(long_description, '') AS label, doc_date_filed
                           FROM read_csv('{tmp}/documents.csv', {opts})
                           WHERE case_row_id IN (SELECT case_row_id FROM lp)""").df()
    docs["role"] = [classify(l, s) for l, s in zip(docs.label, docs.short)]
    tagged = docs[docs.role.notna()]
    per = tagged.groupby(["case_row_id", "role"]).size().unstack(fill_value=0)
    for r in ("statement", "order"):
        if r not in per:
            per[r] = 0
    cs = con.execute("SELECT * FROM cs").df().set_index("case_row_id")
    cs["n_entries"] = docs.groupby("case_row_id").size()
    cs = cs.join(per[["statement", "order"]]).fillna({"statement": 0, "order": 0, "n_entries": 0})
    pats = con.execute("SELECT case_row_id, count(*) n_pat FROM lp GROUP BY 1").df().set_index("case_row_id")
    cs = cs.join(pats)
    cs.to_csv(out / "price_cases.csv")
    tagged.to_csv(out / "price_docs.csv", index=False)
    con.execute("SELECT * FROM lp").df().to_csv(out / "price_patents.csv", index=False)

    n_pat = con.execute("SELECT count(DISTINCT patent_id) FROM lp").fetchone()[0]
    has_o = cs.order > 0
    has_s = cs.statement > 0
    pat_o = con.execute("SELECT count(DISTINCT patent_id) FROM lp WHERE case_row_id IN (SELECT unnest(?))",
                        [list(cs.index[has_o])]).fetchone()[0]
    pat_cc = con.execute("SELECT count(DISTINCT patent_id) FROM lp WHERE case_row_id IN (SELECT unnest(?))",
                         [list(cs.index[has_o | has_s])]).fetchone()[0]
    rows = {
        "litigated_patents": n_pat,
        "cases": len(cs),
        "cases_with_entries": int((cs.n_entries > 0).sum()),
        "cases_with_statement": int(has_s.sum()),
        "cases_with_order": int(has_o.sum()),
        "cases_with_either": int((has_o | has_s).sum()),
        "patents_in_case_with_order": pat_o,
        "patents_in_case_with_either": pat_cc,
        "statements_tagged": int(cs.statement.sum()),
        "orders_tagged": int(cs.order.sum()),
        # low: one order per case that has one, plus one statement per case that has one
        "cost_low_orders_plus_one_statement": CAP * (cs.order.sum() + has_s.sum()),
        # high: every tagged document, a docket sheet for every case, plus one exhibit
        # (the chart is often an attachment billed separately) per statement
        "cost_high_all_docs_dockets_exhibits": CAP * (cs.order.sum() + 2 * cs.statement.sum() + len(cs)),
        "cost_docket_sheets_all_cases": CAP * len(cs),
    }
    s = pd.Series(rows)
    s.to_csv(out / "price_summary.csv", header=["value"])
    print(s.to_string())


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]), Path(sys.argv[4]) if len(sys.argv) > 4 else None)
