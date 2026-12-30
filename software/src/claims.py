"""Claim-scope measures from PatentsView claim text, one year file at a time.

  grant  (g_claims_YYYY, by grant year): for every patent in the union sample, the
         number of independent claims, the word count of the shortest and of the first
         independent claim, and the first independent claim's text (for the Alice
         classifier in alice.py).
  pub    (pg_claims_YYYY, by publication year): the same for published applications,
         keyed by pgpub id; narrowing = grant words minus publication words of the first
         independent claim.

A claim is independent when PatentsView's `dependent` field is empty. Shorter
independent claims are broader (fewer limitations), the measure Kuhn & Thompson (2019)
and Marco et al. (2019) use.

Writes WORK/claims_grant_{year}.parquet and WORK/claims_pub_{year}.parquet.

Usage: python src/claims.py RAW_DIR WORK_DIR grant|pub YEAR [YEAR ...]
"""

import csv
import io
import os
import subprocess
import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from download import fetch  # noqa: E402

csv.field_size_limit(1 << 31)


def scan(zip_path: Path, keep: set | None) -> pd.DataFrame:
    p = subprocess.Popen(["unzip", "-p", str(zip_path)], stdout=subprocess.PIPE)
    rdr = csv.reader(io.TextIOWrapper(p.stdout, encoding="utf-8", errors="replace"),
                     delimiter="\t", quotechar='"')
    h = next(rdr)
    i_id, i_seq, i_txt, i_dep = (h.index(c) for c in (h[0], "claim_sequence", "claim_text", "dependent"))
    acc: dict[str, list] = {}
    for row in rdr:
        if len(row) <= i_dep:
            continue
        pid = row[i_id]
        if keep is not None and pid not in keep:
            continue
        if row[i_dep].strip():
            continue
        seq = int(row[i_seq]) if row[i_seq].isdigit() else 10**6
        words = len(row[i_txt].split())
        a = acc.get(pid)
        if a is None:
            acc[pid] = [1, words, seq, words, row[i_txt][:3000]]
        else:
            a[0] += 1
            a[1] = min(a[1], words)
            if seq < a[2]:
                a[2], a[3], a[4] = seq, words, row[i_txt][:3000]
    p.wait()
    return pd.DataFrame([(k, *v) for k, v in acc.items()],
                        columns=["id", "n_indep", "min_indep_words", "first_seq",
                                 "first_indep_words", "first_indep_text"]).drop(columns="first_seq")


def main(raw: Path, work: Path, kind: str, years: list[int]) -> None:
    key = os.environ["USPTO_ODP_API_KEY"]
    keep = None
    if kind == "grant":
        keep = set(pd.read_parquet(work / "sample.parquet", columns=["patent_id"]).patent_id)
    for y in years:
        out = work / f"claims_{kind}_{y}.parquet"
        if out.exists():
            continue
        rel = f"PVGPATTXT/g_claims_{y}.tsv.zip" if kind == "grant" else f"PVPGPUBTXT/pg_claims_{y}.tsv.zip"
        z = fetch(rel, raw, key)
        df = scan(z, keep)
        z.unlink()
        df.to_parquet(out)
        print(f"{kind} {y}: {len(df):,}", flush=True)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3], [int(a) for a in sys.argv[4:]])
