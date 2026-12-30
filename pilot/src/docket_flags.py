"""Docket milestones from PTLITIG docket text, in two versions.

loose:  the keyword flags used in FOLLOWUP_RESULTS.md section 5 (any entry mentioning the
        milestone; a hand check found most such entries are motions, scheduling or briefs)
strict: court-authored entries that record the milestone itself (an order construing claims,
        a verdict or trial day, a ruling on validity), excluding party filings and scheduling

Writes WORK/lit_case_events_strict.parquet (case_number, district_id, three loose and three
strict flags) and, for validation, a sample of strict-flagged entries not in the first check.

Usage: python src/docket_flags.py RAW_DIR WORK_DIR HANDCHECK_DIR
"""

import csv
import io
import re
import subprocess
import sys
from pathlib import Path

import pandas as pd

LOOSE = {
    "claim_constr": r"(order|opinion|memorandum)[^.]{0,80}(claim construction|markman)|claim construction order|markman order|construing",
    "trial": r"jury verdict|verdict form|special verdict|bench trial|findings of fact",
    "invalid_ruling": r"(order|opinion|memorandum|judgment)[^.]{0,120}invalid",
}

COURT = r"^\s*(\[sealed\]\s*)?(sealed\s+)?(order|memorandum opinion|opinion|memorandum and order|memorandum order|report and recommendation)"
PARTY = (r"proposed|filed by|stipulat|set for|schedul|deadline|reschedul|continued|cancel|"
         r"briefing|brief\b|declaration|exhibit|notice of|response|reply|leave to|extension|"
         r"contentions|memorandum of law|in support|meet and confer")

CC_EXTRA = PARTY + (r"|reset|time limit|referr|directive|incorporat|docket control|statement|"
                    r"motion to supplement|hearing (set|for|on|is|will)")

STRICT = {
    "claim_constr": [
        (COURT + r".{0,200}(claim construction|markman|construing|construction of (the )?(disputed )?(claim )?terms)", CC_EXTRA),
        (r"(claim construction|markman) (memorandum opinion|memorandum and order|opinion and order|order|ruling)\b", CC_EXTRA),
        (r"reconsideration of (the )?(court.s )?(markman|claim construction) (order|ruling|opinion)", None),
    ],
    "trial": [
        (r"^\s*(\[sealed\]\s*)?(sealed\s+)?(amended\s+)?(final\s+)?(jury\s+)?verdict\b", r"tentative|proposed"),
        (r"^\s*(final\s+)?judgment\b[^.]{0,300}verdict", r"proposed"),
        (r"jury trial (day|held|completed|concluded|begun|began)|bench trial (held|completed|concluded)|"
         r"jury (verdict )?(returned|deliberations)|judgment on (the )?(jury )?verdict|"
         r"rule 50\(b\)|renewed motion for judgment as a matter of law|motion for (a )?new trial", r"proposed|from texas"),
    ],
    "invalid_ruling": [
        (COURT + r"[^.]{0,200}(grant|deny|denying|granting|granted|denied|adopt)[^.]{0,200}(invalid|ineligib|indefinite|patent.eligib|35 u\.?s\.?c\.? .{0,3}101)", PARTY),
        (r"jury.s [^.]{0,40}invalidity finding|jury found [^.]{0,80}invalid", None),
    ],
}


def flags(text: str) -> dict:
    t = text.lower()
    out = {f"{k}": bool(re.search(p, t)) for k, p in LOOSE.items()}
    for k, rules in STRICT.items():
        out[f"{k}_strict"] = any(re.search(p, t) and not (x and re.search(x, t)) for p, x in rules)
    return out


def main(raw: Path, work: Path, handcheck: Path) -> None:
    proc = subprocess.Popen(["unzip", "-p", str(raw / "PTLITIG__2020__documents.csv.zip")],
                            stdout=subprocess.PIPE)
    rows = []
    kw = re.compile(r"claim construction|markman|construing|verdict|trial|invalid|ineligib|indefinite|101", re.I)
    for r in csv.DictReader(io.TextIOWrapper(proc.stdout, encoding="utf-8", errors="replace")):
        text = r.get("long_description") or ""
        if not kw.search(text):
            continue
        f = flags(text)
        if any(f.values()):
            rows.append({"case_number": r["case_number"], "district_id": r["district_id"],
                         "text": text[:600], **f})
    proc.wait()
    e = pd.DataFrame(rows)
    e.to_parquet(work / "lit_docket_flagged.parquet")
    cols = [c for c in e.columns if c not in ("case_number", "district_id", "text")]
    g = e.groupby(["case_number", "district_id"])[cols].any().reset_index()
    g.to_parquet(work / "lit_case_events_strict.parquet")
    print(f"{len(e):,} flagged entries, {len(g):,} cases")
    print(e[cols].sum().to_string())

    # fresh validation sample: strict-flagged entries on pilot cases not in the first sample
    first = pd.read_csv(handcheck / "docket_sample.csv")
    lit = pd.read_csv(work / "PTLITIG__2020__patents.csv", dtype=str)
    pilot = pd.read_parquet(work / "pilot.parquet", columns=["patent_id"])
    lit["patent_id"] = lit.patent.str.lstrip("0")
    keys = set(zip(*lit[lit.patent_id.isin(pilot.patent_id)][["case_number", "district_id"]].T.values))
    on_pilot = pd.Series([k in keys for k in zip(e.case_number, e.district_id)], index=e.index)
    e = e[on_pilot & ~e.text.str[:300].isin(first.text.str[:300])]
    s = pd.concat([e[e[f"{k}_strict"]].sample(20, random_state=11).assign(flag=f"{k}_strict")
                   for k in STRICT]).reset_index(drop=True)
    s.insert(0, "id", range(101, 101 + len(s)))
    s[["id", "case_number", "district_id", "flag", "text"]].to_csv(handcheck / "docket_sample_strict.csv", index=False)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
