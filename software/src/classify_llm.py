"""H12 round 3 at scale: classify first independent claims as visible / hidden / unclear by
running the Claude CLI headless (`claude -p`), which bills the session's subscription rather
than an API key. Convention: README.md, "H12 round 3". Claims go in batches; each batch asks
for one JSON object mapping patent id to label.

Usage: python src/classify_llm.py IN_CSV OUT_CSV [--model haiku] [--batch 25] [--jobs 4]
IN_CSV needs patent_id and text. OUT_CSV is appended to, so an interrupted run resumes.
"""

import argparse
import json
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import pandas as pd

CONVENTION = """You label software patent claims by whether infringement of the claim is visible to an outsider.
Apply these tests in order and stop at the first that fits:
1. visible: hardware or a physical device (chips, circuits, controllers, storage devices, printers, phones, headsets, peripherals) whose claimed features a buyer could find by teardown.
2. visible: air-interface or wire-protocol behavior between devices that a third party can capture (cellular, Wi-Fi, Bluetooth, USB, standard network messages to user devices).
3. visible: what a user or customer meets: interfaces, web pages, app behavior.
4. visible: a service the infringer offers to customers or third parties, when the claimed steps make up that service (an insurance vendor audit, plan enrollment, call-center monitoring, gift cards, coupons, bill payment), even if the claim recites databases.
5. hidden: back-end algorithms and internals that leave no outside trace: data structures, databases, query processing, compilers, operating-system and storage internals, virtual-machine and cluster management, analytics and scoring, even if the claim mentions a user or a display in passing.
6. unclear: infrastructure behavior between the infringer's own nodes (routing, server-to-server coordination, key exchange, enterprise IT tools), where detection depends on access or discovery.
Reply with only a JSON object mapping each claim id to "visible", "hidden" or "unclear"."""


def run_batch(rows, model):
    body = "\n\n".join(f"[{pid}]\n{text[:2500]}" for pid, text in rows)
    prompt = CONVENTION + "\n\nClaims:\n\n" + body
    for _ in range(3):
        r = subprocess.run(["claude", "-p", "--model", model], input=prompt, capture_output=True,
                           text=True, timeout=600, cwd="/tmp")
        m = re.search(r"\{.*\}", r.stdout, re.S)
        if r.returncode == 0 and m:
            try:
                out = json.loads(m.group(0))
                return {str(k).strip("[]"): v for k, v in out.items() if v in ("visible", "hidden", "unclear")}
            except json.JSONDecodeError:
                pass
    print("batch failed:", r.returncode, r.stderr[-300:], flush=True)
    return {}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("inp"), ap.add_argument("out")
    ap.add_argument("--model", default="haiku")
    ap.add_argument("--batch", type=int, default=25)
    ap.add_argument("--jobs", type=int, default=4)
    a = ap.parse_args()
    d = pd.read_csv(a.inp, dtype=str)
    out = Path(a.out)
    done = set(pd.read_csv(out, dtype=str).patent_id) if out.exists() else set()
    d = d[~d.patent_id.isin(done)]
    rows = list(zip(d.patent_id, d.text.fillna("")))
    batches = [rows[i:i + a.batch] for i in range(0, len(rows), a.batch)]
    if not out.exists():
        out.write_text("patent_id,llm\n")
    with ThreadPoolExecutor(a.jobs) as ex:
        for i, res in enumerate(ex.map(lambda b: run_batch(b, a.model), batches)):
            with out.open("a") as f:
                for pid, lab in res.items():
                    f.write(f"{pid},{lab}\n")
            if i % 20 == 0:
                print(f"batch {i + 1}/{len(batches)}", flush=True)


if __name__ == "__main__":
    main()
