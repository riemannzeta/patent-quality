"""H12 labels: is a first independent claim's use visible from outside the infringer's
product? (Rule in README.md, "Phase 6", written before any labeling.)

  visible   the claim recites something a user or outside observer meets: a display, a
            user interface, a web page, user input, a message to or from a client device
  hidden    none of those, and it recites back-end machinery: a server, a database, an
            index, a cache, a compiler, a kernel, memory management
  unclear   neither
  performer client, server, both or unstated (who the claim says performs the steps)
  ctype     method, medium (computer-readable medium) or system (apparatus, device, system)

Writes WORK/detect.parquet (every core patent with grant claims) and, with `sample`, draws
300 claims stratified by rule class to labels/detect_sample.csv for labeling.

Usage: python src/detect.py WORK_DIR [sample|fresh]
"""

import re
import sys
from pathlib import Path

import duckdb
import pandas as pd

VISIBLE = re.compile(
    r"\b(display\w*|screen\w*|user interface\w*|graphical|gui|icons?|windows?|menus?|buttons?|touch\w*"
    r"|click\w*|web ?pages?|browser\w*|render\w*|present\w* (\w+ ){0,4}to (a|the) user|user (input|selection)\w*"
    r"|input (from|by) (a|the) user|selected by (a|the) user|notifications?"
    r"|(sent|send\w*|transmit\w*|receiv\w*) (\w+ ){0,5}(from|to) (a|the) (client|user|mobile|handheld)( \w+)? (device|terminal|computer))\b")
HIDDEN = re.compile(
    r"\b(servers?|databases?|back[- ]?end|data ?stores?|index\w*|cach\w*|queues?|compil\w*|kernel"
    r"|virtual machines?|memory allocation|allocat\w* (\w+ ){0,2}memory|threads?|log files?)\b")
CLIENT = re.compile(r"\b(client|user|mobile|handheld|portable) (\w+ )?(device|terminal|computer|station)s?\b")
SERVER = re.compile(r"\bservers?\b")

# Rule v2 (detect2), written after the project lead hand-labeled 50 claims: back-end algorithms are
# hidden even when a claim mentions a user; web, network and hardware systems are visible or
# unclear (README.md, "H12 rule v2"). Tuned on the 300-claim sample; validated on fresh claims.
HW = re.compile(r"\b(integrated circuit|semiconductor|chip|asic|microcontroller|microprocessor|transceiver|antenna|phy|"
    r"pci\w*|usb|ethernet|cabl\w*|hardware (circuit\w*|register\w*|module|logic)|registers?|bus|circuit\w*|printer|printing apparatus|"
    r"image sensor|camera|photographing|keypad|keyboard|remote control|housing|disk drive|head|flash memory|sensors?|valve|rfid|"
    r"docking station|expander|multiplexer|router device|switch system|backplane|power state|power mode)\b")
AIR = re.compile(r"\b(user equipment|base station|ofdm|subframe|rrc|harq|mimo|uplink|downlink|reference signal|"
    r"radio|cellular|air interface|wireless (communication )?(device|terminal|network|section|link))\b")
NET = re.compile(r"\b(packets?|protocol\w*|frames?|ip address\w*|tcp|udp|http\w*|sip|dns|vlan\w*|routers?|network (device|node|address)\w*|"
    r"signaling|tunnel\w*|wireless|network interface|mac address\w*|ports?)\b")
UI = re.compile(r"\b(display\w*|screen\w*|user interface\w*|graphical|gui|icons?|windows?|menus?|buttons?|touch\w*|click\w*|"
    r"web ?pages?|web ?sites?|webpages?|browser\w*)\b")
WEB = re.compile(r"\b(web ?pages?|webpages?|web ?sites?|browser\w*)\b")
ALGO = re.compile(r"\b(databases?|tables?|quer\w*|compil\w*|source code|algorithm\w*|models?|scor\w*|statistic\w*|probabilit\w*|"
    r"optimiz\w*|cluster analysis|machine learning|weight\w*|rank\w*|payments?|insurance|account\w*|financial|transactions?|"
    r"virtual machines?|hypervisor|file system|locks?|threads?|garbage|heap|cach\w*|index\w*|metadata|rules?|schema|"
    r"data abstraction|analy\w*|predict\w*|estimat\w*|calculat\w*|comput\w* (a|an|the) \w+ (value|score|cost))\b")

def label2(text):
    t = (text or "").lower()
    n = lambda r: len(r.findall(t))
    hw, air, net, ui, algo = n(HW), n(AIR), n(NET), n(UI), n(ALGO)
    if hw >= 2 or air >= 1 or n(WEB) >= 1:
        return "visible"
    if ui >= 2 and ui >= algo:
        return "visible"
    if algo >= 2 and algo > ui + net:
        return "hidden"
    if net >= 2 or hw == 1:
        return "unclear"
    if ui >= 1:
        return "visible"
    if algo >= 1:
        return "hidden"
    return "unclear"


def label(text: str) -> dict:
    t = (text or "").lower()
    vis, hid = bool(VISIBLE.search(t)), bool(HIDDEN.search(t))
    cls = "visible" if vis else ("hidden" if hid else "unclear")
    c, s = bool(CLIENT.search(t)), bool(SERVER.search(t))
    perf = "both" if c and s else "client" if c else "server" if s else "unstated"
    head = t[:200]
    ctype = ("medium" if re.search(r"(readable|storage) (storage )?medi|program product", head)
             else "method" if re.search(r"\b(method|process)\b", head[:80]) else "system")
    return {"detect": cls, "detect2": label2(text), "performer": perf, "ctype": ctype}


def main(work: Path, draw: str) -> None:
    con = duckdb.connect()
    d = con.execute(f"""
        SELECT s.patent_id, g.first_indep_text AS text
        FROM '{work}/sample.parquet' s JOIN '{work}/claims_grant_*.parquet' g ON g.id = s.patent_id
        WHERE s.core""").df()
    lab = pd.DataFrame([label(t) for t in d.text])
    d = pd.concat([d, lab], axis=1)
    d.drop(columns="text").to_parquet(work / "detect.parquet")
    print(d.detect.value_counts(normalize=True).round(3).to_string())
    print(pd.crosstab(d.detect, d.performer, normalize=True).round(3).to_string())
    print(d.ctype.value_counts(normalize=True).round(3).to_string())
    print(d.detect2.value_counts(normalize=True).round(3).to_string())
    labels = Path(__file__).parent.parent / "labels"
    if draw == "sample":
        s = pd.concat([g.sample(100, random_state=12) for _, g in d.groupby("detect")])
        s = s.sample(frac=1, random_state=13)[["patent_id", "text", "detect"]].rename(columns={"detect": "rule"})
        s.to_csv(labels / "detect_sample.csv", index=False)
    if draw == "fresh":  # 20 claims outside the 300, by v2 class: 7 visible, 7 hidden, 6 unclear
        seen = set(pd.read_csv(labels / "detect_sample.csv", dtype=str).patent_id)
        f = d[~d.patent_id.isin(seen)]
        f = pd.concat([f[f.detect2 == k].sample(n, random_state=21)
                       for k, n in [("visible", 7), ("hidden", 7), ("unclear", 6)]])
        f = f.sample(frac=1, random_state=22)[["patent_id", "text", "detect2"]].rename(columns={"detect2": "rule2"})
        f.to_csv(labels / "detect_fresh.csv", index=False)


if __name__ == "__main__":
    main(Path(sys.argv[1]), sys.argv[2] if len(sys.argv) > 2 else "")
