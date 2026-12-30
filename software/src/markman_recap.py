"""Check, on samples, what the PACER price in markman_price.py leaves out. Buys nothing.

  avail  For a random sample of cases with a tagged joint statement or construction order
         (price_docs.csv), find the docket on CourtListener and list its RECAP documents
         about claim construction: is each tagged document already free on RECAP, and how
         many pages does it have (RECAP knows page counts for many documents it lacks)?
  late   PTLITIG stops at complaints filed in 2020. For a random sample of litigated core
         patents, count RECAP dockets whose filings cite the patent number, by filing
         year, to scale the 2021+ caseload from the 2016-2020 one.

Uses COURTLISTENER_API_KEY (about 2 requests per sampled case, 1 per sampled patent).

Usage: python src/markman_recap.py avail PRICE_DIR N
       python src/markman_recap.py late PRICE_DIR N
"""

import os
import sys
import time
from pathlib import Path

import pandas as pd
import requests

sys.path.insert(0, str(Path(__file__).parent))
from markman_price import classify  # noqa: E402

API = "https://www.courtlistener.com/api/rest/v4"
H = {"Authorization": f"Token {os.environ.get('COURTLISTENER_API_KEY', '')}"}


def get(path: str, **params) -> dict:
    for attempt in range(4):
        try:
            r = requests.get(f"{API}/{path}", params=params, headers=H, timeout=60)
        except requests.RequestException as e:
            print("request failed", path, type(e).__name__, flush=True)
            time.sleep(10)
            continue
        print(r.status_code, path, flush=True)
        if r.status_code == 429:
            time.sleep(900 * (attempt + 1))
            continue
        r.raise_for_status()
        time.sleep(25)  # Tier 2: 150 an hour
        return r.json()
    raise RuntimeError("rate limited")


def avail(pdir: Path, n: int) -> None:
    docs = pd.read_csv(pdir / "price_docs.csv", dtype={"case_row_id": str})
    cases = pd.read_csv(pdir / "price_cases.csv", dtype={"case_row_id": str})
    cases = cases[cases.case_row_id.isin(docs.case_row_id)].sample(n=n, random_state=11)
    done_path = pdir / "recap_avail.csv"
    rows = pd.read_csv(done_path, dtype={"case_row_id": str}).to_dict("records") if done_path.exists() else []
    done = {r["case_row_id"] for r in rows}
    for _, c in cases.iterrows():
        if c.case_row_id in done:
            continue
        pd.DataFrame(rows).to_csv(done_path, index=False)
        dk = get("dockets/", court=c.district_id, docket_number=c.case_number, fields="id")["results"]
        tagged = docs[docs.case_row_id == c.case_row_id]
        if not dk:
            for _, d in tagged.iterrows():
                rows.append({"case_row_id": c.case_row_id, "role": d.role, "doc_number": d.doc_number,
                             "on_courtlistener": False, "is_available": False, "page_count": None})
            continue
        found = {}
        url_q = f'docket_id:{dk[0]["id"]} AND description:(construction OR construing OR markman)'
        res = get("search/", type="rd", q=url_q)
        for x in res.get("results", []):
            num = str(x.get("document_number") or "")
            if not num or x.get("attachment_number"):
                continue
            prev = found.get(num, {})
            found[num] = {"is_available": prev.get("is_available", False) or bool(x.get("is_available")),
                          "page_count": x.get("page_count") or prev.get("page_count"),
                          "role": classify(x.get("description") or "", x.get("short_description") or "")}
        for _, d in tagged.iterrows():
            key = str(int(float(d.doc_number))) if pd.notna(d.doc_number) and str(d.doc_number).replace(".0", "").isdigit() else ""
            f = found.get(key, {})
            rows.append({"case_row_id": c.case_row_id, "role": d.role, "doc_number": key, "on_courtlistener": True,
                         "is_available": f.get("is_available", False), "page_count": f.get("page_count")})
    out = pd.DataFrame(rows)
    out.to_csv(pdir / "recap_avail.csv", index=False)
    print(out.groupby("role").agg(n=("role", "size"), on_cl=("on_courtlistener", "mean"),
                                  free=("is_available", "mean"), pages_known=("page_count", "count"),
                                  pages_median=("page_count", "median")).to_string())


def fmt(p: str) -> str:
    return f'"{int(p):,}"'


def late(pdir: Path, n: int) -> None:
    lp = pd.read_csv(pdir / "price_patents.csv", dtype=str)
    pats = lp.patent_id.drop_duplicates().sample(n=n, random_state=12)
    rows = []
    for p in pats:
        res = get("search/", type="r", q=fmt(p), available_only="off")
        dockets = {}
        for x in res.get("results", []):
            if x.get("court_id") in ("cafc", "uspto", "jpml", "scotus"):
                continue
            dockets[x.get("docket_id")] = (x.get("dateFiled") or "")[:4]
        for d, y in dockets.items():
            rows.append({"patent_id": p, "docket_id": d, "year": y})
        if not dockets:
            rows.append({"patent_id": p, "docket_id": None, "year": None})
    out = pd.DataFrame(rows)
    out.to_csv(pdir / "recap_late.csv", index=False)
    y = pd.to_numeric(out.year, errors="coerce")
    print("dockets 2016-2020:", int(((y >= 2016) & (y <= 2020)).sum()), " 2021+:", int((y >= 2021).sum()),
          " patents:", out.patent_id.nunique())


if __name__ == "__main__":
    {"avail": avail, "late": late}[sys.argv[1]](Path(sys.argv[2]), int(sys.argv[3]))
