"""Download Phase 1 tables from the USPTO Open Data Portal (api.uspto.gov).

Needs USPTO_ODP_API_KEY in the environment. Skips files already downloaded at full size.
Long-text files (one per grant year, several GB each) are fetched by text_rule.py one at a
time and deleted after scanning, so they are not listed here.

Usage: python src/download.py RAW_DIR
"""

import os
import sys
from pathlib import Path

import requests

API = "https://api.uspto.gov/api/v1/datasets/products/files"

FILES = [
    # PatentsView granted patents
    "PVGPATDIS/g_patent.tsv.zip",
    "PVGPATDIS/g_application.tsv.zip",
    "PVGPATDIS/g_cpc_current.tsv.zip",
    "PVGPATDIS/g_assignee_not_disambiguated.tsv.zip",
    # Patent Assignment Dataset, 2025 release (recordings through 2025)
    "ECORSEXC/2025/2025_documentid.csv.zip",
    "ECORSEXC/2025/2025_assignment.csv.zip",
    "ECORSEXC/2025/2025_assignment_conveyance.csv.zip",
    "ECORSEXC/2025/2025_assignee.csv.zip",
    "ECORSEXC/2025/2025_assignor.csv.zip",
    # Maintenance fee events, latest weekly full file
    "PTMNFEE2/MaintFeeEvents_20261020.zip",
    # Patent litigation docket reports, 2020 release (complaints filed through 2020)
    "PTLITIG/2020/cases.csv.zip",
    "PTLITIG/2020/patents.csv.zip",
    "PTLITIG/2020/names.csv.zip",
    # PatEx prosecution events, for the expedited-examination exclusion
    "ECOPAIR/2025/transactions_25.csv.zip",
    # Phase 3: examiners and outcomes for every application; office-action rejections
    # (Office Action Research Dataset, actions mailed 2008-2017); publication ids
    "ECOPAIR/2025/application_data_25.csv.zip",
    "PTOFFACT/2017/office_actions.csv.zip",
    "PTOFFACT/2017/rejections.csv.zip",
    "PVPGPUBDIS/pg_published_application.tsv.zip",
    # Phase 4: prior art cited in office-action rejections (H5), docket entries
    # (counterclaims, H5)
    "PTOFFACT/2017/citations.csv.zip",
    "PTLITIG/2020/documents.csv.zip",
    # Phase 5: patent-to-patent citations with who cited (examiner or applicant), H8-H9
    "PVGPATDIS/g_us_patent_citation.tsv.zip",
    "PVGPATDIS/g_patent_abstract.tsv.zip",  # novelty (H8)
    # Phase 6: continuation families (H10, H13), disambiguated inventors (H11)
    "ECOPAIR/2025/continuity_parents_25.csv.zip",
    "PVGPATDIS/g_inventor_disambiguated.tsv.zip",
]


def fetch(rel: str, raw: Path, key: str) -> Path:
    out = raw / rel.replace("/", "__")
    with requests.get(f"{API}/{rel}", headers={"X-API-KEY": key}, stream=True,
                      timeout=120, allow_redirects=True) as r:
        r.raise_for_status()
        size = int(r.headers.get("content-length", 0))
        if out.exists() and size and out.stat().st_size == size:
            print(f"have {out.name}", flush=True)
            return out
        tmp = out.with_suffix(".part")
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
        tmp.rename(out)
    print(f"got  {out.name} {out.stat().st_size / 1e6:,.0f} MB", flush=True)
    return out


def main(raw: Path) -> None:
    raw.mkdir(parents=True, exist_ok=True)
    key = os.environ["USPTO_ODP_API_KEY"]
    for rel in FILES:
        fetch(rel, raw, key)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
