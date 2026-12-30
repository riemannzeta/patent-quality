"""Download the pilot's tables from the USPTO Open Data Portal (api.uspto.gov).

Needs USPTO_ODP_API_KEY in the environment. Skips files already downloaded at full size.

Usage: python src/odp_download.py RAW_DIR
"""

import os
import sys
from pathlib import Path

import requests

API = "https://api.uspto.gov/api/v1/datasets/products/files"

FILES = [
    # PatentsView granted patents, disambiguated
    "PVGPATDIS/g_patent.tsv.zip",
    "PVGPATDIS/g_application.tsv.zip",
    "PVGPATDIS/g_cpc_current.tsv.zip",
    "PVGPATDIS/g_us_patent_citation.tsv.zip",
    "PVGPATDIS/g_inventor_disambiguated.tsv.zip",
    "PVGPATDIS/g_assignee_disambiguated.tsv.zip",
    "PVGPATDIS/g_us_rel_doc.tsv.zip",
    "PVGPATDIS/g_examiner_not_disambiguated.tsv.zip",
    # Patent litigation docket reports, 2020 release
    "PTLITIG/2020/cases.csv.zip",
    "PTLITIG/2020/patents.csv.zip",
    # Office Action Research Dataset (2008-2017 actions)
    "PTOFFACT/2017/office_actions.csv.zip",
    "PTOFFACT/2017/rejections.csv.zip",
    "PTOFFACT/2017/citations.csv.zip",
    # Maintenance fee events, latest weekly full file
    "PTMNFEE2/MaintFeeEvents_20261013.zip",
    # PatEx 2025 release: prosecution events (Track One, accelerated exam, PPH, make-special)
    "ECOPAIR/2025/transactions_25.csv.zip",
    "ECOPAIR/2025/event_codes_25.csv.zip",
    "ECOPAIR/2025/continuity_parents_25.csv.zip",
    # Robustness checks: litigation parties and docket entries
    "PTLITIG/2020/names.csv.zip",
    "PTLITIG/2020/documents.csv.zip",
    # Study 2: published applications, their inventors, assignees and CPC; PatEx
    # application data; citations to published applications; recorded assignments
    "PVPGPUBDIS/pg_published_application.tsv.zip",
    "PVPGPUBDIS/pg_inventor_disambiguated.tsv.zip",
    "PVPGPUBDIS/pg_assignee_disambiguated.tsv.zip",
    "PVPGPUBDIS/pg_cpc_current.tsv.zip",
    "PVPGPUBDIS/pg_granted_pgpubs_crosswalk.tsv.zip",
    "PVGPATDIS/g_us_application_citation.tsv.zip",
    "ECOPAIR/2025/application_data_25.csv.zip",
    "ECORSEXC/2025/2025_documentid.csv.zip",
    "ECORSEXC/2025/2025_assignment.csv.zip",
    "ECORSEXC/2025/2025_assignment_conveyance.csv.zip",
    "ECORSEXC/2025/2025_assignee.csv.zip",
]


def fetch(rel: str, raw: Path, key: str) -> None:
    out = raw / rel.replace("/", "__")
    with requests.get(f"{API}/{rel}", headers={"X-API-KEY": key}, stream=True,
                      timeout=120, allow_redirects=True) as r:
        r.raise_for_status()
        size = int(r.headers.get("content-length", 0))
        if out.exists() and size and out.stat().st_size == size:
            print(f"have {out.name}", flush=True)
            return
        tmp = out.with_suffix(".part")
        with open(tmp, "wb") as f:
            for chunk in r.iter_content(1 << 20):
                f.write(chunk)
        tmp.rename(out)
    print(f"got  {out.name} {out.stat().st_size / 1e6:,.0f} MB", flush=True)


def main(raw: Path) -> None:
    raw.mkdir(parents=True, exist_ok=True)
    key = os.environ["USPTO_ODP_API_KEY"]
    for rel in FILES:
        fetch(rel, raw, key)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
