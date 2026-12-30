"""Bessen-Hunt (2007) text flags for every patent granted in the given years.

For each grant year, downloads the PatentsView long-text files (detailed description and
brief summary), streams them through unzip, records which of the rule's words appear as
whole words (case-insensitive), and deletes the zip. Titles are checked later in
sample.py, from g_patent.

Bessen & Hunt's rule, as used here (wording from memory; check against the paper):
  software patent = (spec has "software" OR (spec has "computer" AND "program"))
                    AND NOT title has chip | semiconductor | bus | circuit | circuitry
                    AND NOT spec has antigen | antigenic | chromatography
Each word is stored as its own flag so variants can be rebuilt without rescanning.

Writes WORK/text_flags_{year}.parquet: patent_id, software, computer, program, antigen,
antigenic, chromatography (booleans over description + summary).

Usage: python src/text_rule.py RAW_DIR WORK_DIR YEAR [YEAR ...]
"""

import csv
import io
import os
import re
import subprocess
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from download import fetch  # noqa: E402

WORDS = ["software", "computer", "program", "antigen", "antigenic", "chromatography"]
PAT = re.compile(r"\b(" + "|".join(WORDS) + r")\b")
csv.field_size_limit(1 << 31)


def scan(zip_path: Path, flags: dict) -> None:
    p = subprocess.Popen(["unzip", "-p", str(zip_path)], stdout=subprocess.PIPE)
    rdr = csv.reader(io.TextIOWrapper(p.stdout, encoding="utf-8", errors="replace"),
                     delimiter="\t", quotechar='"')
    header = next(rdr)
    txt = max(range(len(header)), key=lambda i: "text" in header[i])
    for row in rdr:
        if len(row) <= txt:
            continue
        found = set(PAT.findall(row[txt].lower()))
        flags.setdefault(row[0], set()).update(found)
    p.wait()


def main(raw: Path, work: Path, years: list[int]) -> None:
    key = os.environ["USPTO_ODP_API_KEY"]
    for y in years:
        out = work / f"text_flags_{y}.parquet"
        if out.exists():
            continue
        flags: dict[str, set] = {}
        for part in ("detail_desc_text", "brf_sum_text"):
            z = fetch(f"PVGPATTXT/g_{part}_{y}.tsv.zip", raw, key)
            scan(z, flags)
            z.unlink()
        df = pd.DataFrame({"patent_id": list(flags)})
        for w in WORDS:
            df[w] = [w in flags[p] for p in df.patent_id]
        df.to_parquet(out)
        print(f"{y}: {len(df):,} patents, software={df.software.mean():.3f}", flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), [int(a) for a in sys.argv[3:]])
