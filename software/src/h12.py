"""H12: are detectable claims worth more? (Design and decision rule in README.md, "Phase 6",
written before this ran.)

Labels from detect.py (keyword rule on the first independent claim at grant). Visible versus
hidden; unclear dropped.

  renewal    100 x paid ~ visible + log first-claim words + n_indep + claim type
             | holder x grant year x stage + CPC main group x grant year x stage
  assertion  100 x suit with the holder as plaintiff within 10 years of grant (grants
             2002-2010) ~ the same | holder at grant x grant year + main group x grant year

Writes OUT/h12.csv, OUT/h12_counts.csv, OUT/h12_kappa.csv (when labels exist).

Usage: python src/h12.py WORK_DIR OUT_DIR
"""

import sys
from pathlib import Path

import duckdb
import pandas as pd
import pyfixest as pf

LABELS = Path(__file__).parent.parent / "labels" / "detect_sample.csv"


def kappa(a: pd.Series, b: pd.Series) -> float:
    cats = sorted(set(a) | set(b))
    po = (a == b).mean()
    pe = sum((a == c).mean() * (b == c).mean() for c in cats)
    return (po - pe) / (1 - pe)


def main(work: Path, out: Path, source: str = "rule") -> None:
    """source "llm": labels from classify_llm.py (WORK/llm_labels.csv; patents it has
    classified so far), written to OUT/h12_llm/."""
    if source == "llm":
        out = out / "h12_llm"
    out.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    w = lambda f: f"'{work / f}'"
    lab, llm_join = "t.detect", ""
    if source == "llm":
        lab = "l.llm"
        llm_join = (f"JOIN (SELECT DISTINCT ON (patent_id) patent_id::VARCHAR AS patent_id, llm FROM read_csv("
                    f"{w('llm_labels.csv')}, all_varchar = true)) l ON l.patent_id = s.patent_id::VARCHAR")
    base = f"""
        SELECT s.patent_id, s.cpc_group, s.grant_date, year(s.grant_date) AS gy, {lab} AS detect, t.ctype, t.performer,
               ln(g.first_indep_words) AS log_words, g.n_indep::DOUBLE AS n_indep
        FROM {w('sample.parquet')} s JOIN {w('detect.parquet')} t USING (patent_id) {llm_join}
        JOIN {w('claims_grant_*.parquet')} g ON g.id = s.patent_id
        WHERE s.core AND g.first_indep_words > 0"""
    dec = con.execute(f"""
        SELECT b.*, d.stage, 100 * d.paid::DOUBLE AS paid, d.holder
        FROM ({base}) b JOIN {w('decisions.parquet')} d USING (patent_id)
        WHERE d.due_dt <= TIMESTAMP '2026-04-19'""").df()
    sui = con.execute(f"""
        SELECT b.*, h.holder,
               100 * (EXISTS (SELECT 1 FROM {w('suits_h.parquet')} x
                              WHERE x.patent_id = b.patent_id AND x.holder_plaintiff
                                AND x.date_filed <= b.grant_date + INTERVAL 10 YEAR))::DOUBLE AS suit10
        FROM ({base}) b JOIN (SELECT patent_id, holder FROM {w('spells.parquet')} WHERE spell = 0) h USING (patent_id)
        WHERE b.gy BETWEEN 2002 AND 2010""").df()
    rows, counts = [], []
    for name, d in [("visible vs hidden", None), ("visible vs rest", "rest")]:
        for st, lab in [(2, "8th-year fee"), (3, "12th-year fee")]:
            x = dec[dec.stage == st].copy()
            if d is None:
                x = x[x.detect != "unclear"]
            x["visible"] = (x.detect == "visible").astype(float)
            x["hgs"] = x.holder + "_" + x.gy.astype(str)
            x["ggs"] = x.cpc_group.fillna("?") + "_" + x.gy.astype(str)
            m = pf.feols("paid ~ visible + log_words + n_indep + C(ctype) | hgs + ggs", x, vcov={"CRV1": "holder"})
            t = m.tidy().loc["visible"]
            rows.append({"contrast": name, "outcome": lab, "coef": t.Estimate, "se": t["Std. Error"],
                         "lo": t["2.5%"], "hi": t["97.5%"], "n": m._N, "mean_y": x.paid.mean()})
        x = sui.copy()
        if d is None:
            x = x[x.detect != "unclear"]
        x["visible"] = (x.detect == "visible").astype(float)
        x["hg"] = x.holder + "_" + x.gy.astype(str)
        x["gg"] = x.cpc_group.fillna("?") + "_" + x.gy.astype(str)
        m = pf.feols("suit10 ~ visible + log_words + n_indep + C(ctype) | hg + gg", x, vcov={"CRV1": "holder"})
        t = m.tidy().loc["visible"]
        rows.append({"contrast": name, "outcome": "suit by holder within 10 years", "coef": t.Estimate,
                     "se": t["Std. Error"], "lo": t["2.5%"], "hi": t["97.5%"], "n": m._N, "mean_y": x.suit10.mean()})
    # performer and claim type, for description
    pat = dec.drop_duplicates("patent_id")
    counts = pd.concat([pat.detect.value_counts(normalize=True).rename("share").to_frame().assign(var="detect"),
                        pat.performer.value_counts(normalize=True).rename("share").to_frame().assign(var="performer"),
                        pat.ctype.value_counts(normalize=True).rename("share").to_frame().assign(var="ctype")])
    counts.to_csv(out / "h12_counts.csv")
    r = pd.DataFrame(rows)
    r.to_csv(out / "h12.csv", index=False)
    if LABELS.exists() and source == "rule":
        lab = pd.read_csv(LABELS)
        # reference labels: the project lead's hand labels (50), Claude's first labels (300), and the
        # final set (the project lead's 50 + Claude's other 250 relabeled under the project lead's convention)
        refs = [("hand", "hand"), ("claude_first", "claude"), ("final_300", "claude_mc"),
                ("claude_mc_250", "claude_mc")]
        ks = []
        for name, col in refs:
            if col not in lab:
                continue
            x = lab.dropna(subset=[col])
            if name == "claude_mc_250":
                x = x[x.hand.isna()]
            ks.append({"reference": name, "n": len(x), "agree": (x.rule == x[col]).mean(),
                       "kappa_3class": kappa(x.rule, x[col]),
                       "kappa_visible": kappa(x.rule == "visible", x[col] == "visible")})
        if ks:
            k = pd.DataFrame(ks)
            k.to_csv(out / "h12_kappa.csv", index=False)
            print(k.round(3).to_string())
    with pd.option_context("display.width", 220):
        print(counts.round(3).to_string())
        print(r.round(3).to_string())


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3] if len(sys.argv) > 3 else "rule")
