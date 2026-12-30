"""PTAB trials from the USPTO Open Data Portal: every AIA proceeding (IPR, CBM, PGR) and
every Board decision, then the claim-level result of each final written decision on a
sample patent.

  proceedings  one row per trial: patent, petition date, petitioner, status
  decisions    one row per Board decision document: institution, final written
               decision (FWD), settlement or termination, with its date
  fwd_claims   for FWDs on union-sample patents, the decision's order parsed from the
               PDF: whether every challenged claim was held unpatentable, some were,
               or none were

Needs USPTO_ODP_API_KEY. Pages are 100 records (the API's limit).

Writes WORK/ptab_proceedings.parquet, WORK/ptab_decisions.parquet, WORK/ptab_fwd.parquet.

Usage: python src/ptab.py WORK_DIR [pdfs]
"""

import json
import os
import re
import subprocess
import sys
import time
from pathlib import Path

import pandas as pd
import requests

API = "https://api.uspto.gov/api/v1/patent/trials"


def get(url: str, key: str, **params) -> dict:
    for i in range(6):
        r = requests.get(url, headers={"X-API-KEY": key}, params=params, timeout=120)
        if r.status_code == 200:
            return r.json()
        time.sleep(2 ** i)
    r.raise_for_status()


def page_all(kind: str, bag: str, key: str, out: Path) -> None:
    if out.exists():
        return
    rows, off = [], 0
    while True:
        d = get(f"{API}/{kind}/search", key, limit=100, offset=off)
        b = d.get(bag, [])
        if not b:
            break
        for x in b:
            x.get("documentData", {}).pop("documentOCRText", None)
        rows += b
        off += 100
        if off % 2000 == 0:
            print(kind, off, d["count"], flush=True)
        if off >= d["count"]:
            break
        time.sleep(0.2)
    with open(out, "w") as f:
        for x in rows:
            f.write(json.dumps(x) + "\n")


def flat_proceedings(path: Path) -> pd.DataFrame:
    rows = []
    for line in open(path):
        x = json.loads(line)
        po, tm, pe = x.get("patentOwnerData", {}), x.get("trialMetaData", {}), x.get("regularPetitionerData", {})
        rows.append({"trial": x["trialNumber"], "type": tm.get("trialTypeCode"),
                     "patent_id": (po.get("patentNumber") or "").lstrip("0"),
                     "petition_dt": tm.get("petitionFilingDate"),
                     "institution_dt": tm.get("institutionDecisionDate"),
                     "termination_dt": tm.get("terminationDate"),
                     "status": tm.get("trialStatusCategory"),
                     "owner": po.get("realPartyInInterestName"),
                     "petitioner": pe.get("realPartyInInterestName")})
    df = pd.DataFrame(rows)
    for c in ("petition_dt", "institution_dt", "termination_dt"):
        df[c] = pd.to_datetime(df[c], errors="coerce")
    return df


def flat_decisions(path: Path) -> pd.DataFrame:
    rows = []
    for line in open(path):
        x = json.loads(line)
        dd, doc, po = x.get("decisionData", {}), x.get("documentData", {}), x.get("patentOwnerData", {})
        rows.append({"trial": x["trialNumber"], "patent_id": (po.get("patentNumber") or "").lstrip("0"),
                     "outcome": dd.get("trialOutcomeCategory"), "decision_dt": dd.get("decisionIssueDate"),
                     "issues": ",".join(dd.get("issueTypeBag") or []),
                     "title": doc.get("documentTitleText"), "doc_type": doc.get("documentTypeDescriptionText"),
                     "url": doc.get("fileDownloadURI")})
    df = pd.DataFrame(rows)
    df["decision_dt"] = pd.to_datetime(df.decision_dt, errors="coerce")
    return df


# Final written decisions end with an order: "ORDERED that claims 1-5 ... are unpatentable;
# FURTHER ORDERED that claims 6-8 have not been shown to be unpatentable". Each ORDERED
# clause (split also at semicolons) that names unpatentability counts as a holding against
# the claims unless it negates it (not, failed). Clauses about substitute claims from a
# motion to amend are skipped; original claims cancelled during the trial count as lost.
NEG = re.compile(r"\bnot\b|\bfail(ed|s)?\b|\bnone\b", re.I)


def order_text(txt: str) -> str:
    t = re.sub(r"\s+", " ", txt)
    starts = [m.start() for m in re.finditer(r"\bORDERED\b", t)]
    late = [i for i in starts if i > len(t) * 0.5] or starts[-1:]
    if not late:
        return ""
    ends = [e for e in (t.find("judicial review", late[0]), t.find("Should Patent Owner wish", late[0])) if e > 0]
    return t[late[0]: min(ends) if ends else late[0] + 4000]


def classify(txt: str) -> str:
    o = order_text(txt)
    pos = neg = False
    for c in re.split(r"ORDERED|;", o):
        if re.search(r"\bcancel", c, re.I) and re.search(r"original claims|claims? [0-9][^;]* (are|is) cancel", c, re.I):
            pos = True  # original claims cancelled (lost) in the trial
            continue
        if "unpatentable" not in c.lower() or re.search(r"substitute|proposed|motion to amend", c, re.I):
            continue
        if NEG.search(c):
            neg = True
        else:
            pos = True
    return "mixed" if pos and neg else "all_unpatentable" if pos else "none_unpatentable" if neg else "unparsed"


FWD = r"final written decision|^final decision"


def fwd_docs(work: Path, key: str, keep: set) -> pd.DataFrame:
    """FWD documents for trials on sample patents. The decisions endpoint lists most FWDs
    since 2021 but only about two-thirds of earlier ones, so trials whose status is a
    final written decision and that lack one there are looked up document by document."""
    dec = pd.read_parquet(work / "ptab_decisions.parquet")
    pr = pd.read_parquet(work / "ptab_proceedings.parquet")
    lab = dec.title.fillna("") + " " + dec.doc_type.fillna("")
    a = dec[dec.patent_id.isin(keep) & dec.url.notna() & lab.str.contains(FWD, case=False)
            & ~dec.title.fillna("").str.contains("remand|rehearing", case=False)]
    miss = pr[pr.patent_id.isin(keep) & pr.status.fillna("").str.startswith("Final Written Decision")
              & ~pr.trial.isin(a.trial)]
    cache = work / "ptab_fwd_lookup.parquet"
    got = pd.read_parquet(cache) if cache.exists() else pd.DataFrame(columns=["trial"])
    rows = got.to_dict("records")
    for r in miss[~miss.trial.isin(got.trial)].itertuples():
        d = get(f"{API}/documents/search", key, q=f"trialNumber:{r.trial}", limit=100)
        hit = None
        for x in d.get("patentTrialDocumentDataBag", []):
            dd = x.get("documentData", {})
            t = f"{dd.get('documentTitleText') or ''} {dd.get('documentTypeDescriptionText') or ''}"
            if dd.get("filingPartyCategory") == "BOARD" and re.search(FWD, t, re.I) \
                    and not re.search("remand|rehearing", t, re.I):
                hit = {"trial": r.trial, "patent_id": r.patent_id, "url": dd.get("fileDownloadURI"),
                       "decision_dt": pd.to_datetime(dd.get("documentFilingDate"), errors="coerce")}
                break
        rows.append(hit or {"trial": r.trial, "patent_id": r.patent_id, "url": None, "decision_dt": pd.NaT})
        if len(rows) % 100 == 0:
            pd.DataFrame(rows).to_parquet(cache)
        time.sleep(0.2)
    pd.DataFrame(rows).to_parquet(cache)
    look = pd.DataFrame(rows)
    f = pd.concat([a[["trial", "patent_id", "url", "decision_dt"]], look.dropna(subset=["url"])])
    print(f"FWD docs: {len(a)} from decisions, {look.url.notna().sum()} of {len(look)} looked up", flush=True)
    return f.drop_duplicates("trial")


def fwds(work: Path, key: str) -> None:
    keep = set(pd.read_parquet(work / "sample.parquet", columns=["patent_id"]).patent_id)
    f = fwd_docs(work, key, keep)
    txt_dir = work / "ptab_txt"
    txt_dir.mkdir(exist_ok=True)
    rows = []
    for i, r in enumerate(f.itertuples()):
        tf = txt_dir / f"{r.trial}.txt"
        if not tf.exists():
            try:
                b = requests.get(r.url, headers={"X-API-KEY": key}, timeout=120)
                b.raise_for_status()
                p = txt_dir / "x.pdf"
                p.write_bytes(b.content)
                tf.write_text(subprocess.run(["pdftotext", str(p), "-"], capture_output=True, text=True).stdout)
            except Exception as e:  # noqa: BLE001
                print("error", r.trial, type(e).__name__, flush=True)
                continue
            time.sleep(0.2)
        txt = tf.read_text()
        rows.append({"trial": r.trial, "patent_id": r.patent_id, "url": r.url, "decision_dt": r.decision_dt,
                     "result": classify(txt), "order": order_text(txt)[:1500]})
        if i % 200 == 0:
            print("fwd", i, len(f), flush=True)
    df = pd.DataFrame(rows)
    df.to_parquet(work / "ptab_fwd.parquet")
    print(df.result.value_counts())


def main(work: Path, pdfs: bool) -> None:
    key = os.environ["USPTO_ODP_API_KEY"]
    page_all("proceedings", "patentTrialProceedingDataBag", key, work / "ptab_proceedings.jsonl")
    page_all("decisions", "patentTrialDocumentDataBag", key, work / "ptab_decisions.jsonl")
    flat_proceedings(work / "ptab_proceedings.jsonl").to_parquet(work / "ptab_proceedings.parquet")
    flat_decisions(work / "ptab_decisions.jsonl").to_parquet(work / "ptab_decisions.parquet")
    if pdfs:
        fwds(work, key)


if __name__ == "__main__":
    main(Path(sys.argv[1]), len(sys.argv) > 2 and sys.argv[2] == "pdfs")
