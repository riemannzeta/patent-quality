"""H1 by kind of buyer: does the suit and renewal pass-through differ between

  acquisition  an operating company that took over the seller's business: a recorded
               merger, or a transfer that moved at least 80% of the seller's patents
               in force (filed 1990-2014) to this buyer within a year
  purchase     an operating company that bought patents without the business
  non-practicing  an NPE by holder type, or any buyer that had originated fewer than
               5 patents before the transfer year (a new assertion vehicle's first
               purchase otherwise looks like an operating company), unless labelled
               operating in labels/holder_labels.csv

The share uses the seller's holdings on the day of its first transfer to this buyer,
so it describes the deal, not the patent's later outcomes.

Two tests: pass-through for movers whose buyer has an effect (as in h1.py), and the
holder-suit rate by year around each patent's first transfer, for every buyer.

Writes OUT/h1_by_buyer_kind.csv and OUT/h1_event_by_buyer_kind.csv.

Usage: python src/h1_buyers.py WORK_DIR OUT_DIR [core|union]
"""

import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import pyfixest as pf

sys.path.insert(0, str(Path(__file__).parent))
import h1  # noqa: E402

ACQ_SHARE = 0.8


def deal_kind(work: Path) -> pd.DataFrame:
    con = duckdb.connect(str(work / "phase1.duckdb"), read_only=True)
    return con.execute(f"""
        WITH tr AS (
          SELECT patent_id, spell, start_dt, prev_holder AS seller, holder AS buyer, kind
          FROM spells WHERE kind IN ('sale', 'merger')
        ), pair AS (
          SELECT seller, buyer, min(start_dt) AS d0 FROM tr GROUP BY 1, 2
        ), moved AS (
          SELECT p.seller, p.buyer, p.d0, count(DISTINCT t.patent_id) AS n_moved,
                 bool_or(t.kind = 'merger') AS any_merger
          FROM pair p JOIN tr t ON t.seller = p.seller AND t.buyer = p.buyer
           AND t.start_dt < p.d0 + INTERVAL 1 YEAR
          GROUP BY 1, 2, 3
        ), held AS (
          SELECT p.seller, p.buyer, count(*) AS n_held
          FROM pair p JOIN spells s ON s.holder = p.seller AND s.start_dt < p.d0
           AND (s.end_dt IS NULL OR s.end_dt >= p.d0)
          GROUP BY 1, 2
        )
        SELECT m.seller, m.buyer, m.n_moved, coalesce(h.n_held, m.n_moved) AS n_held,
               m.any_merger,
               m.n_moved / greatest(coalesce(h.n_held, m.n_moved), m.n_moved) AS share_moved
        FROM moved m LEFT JOIN held h USING (seller, buyer)
    """).df()


def classify(t: pd.DataFrame, deals: pd.DataFrame, ht: pd.DataFrame, oplab: set,
             seller: str, buyer: str, when: str) -> pd.Series:
    t = t.drop(columns=[c for c in ("orig_n", "seller", "buyer") if c in t and c not in (seller, buyer)])
    t = t.merge(deals, left_on=[seller, buyer], right_on=["seller", "buyer"], how="left",
                suffixes=("", "_d"))
    t["yr_"] = pd.to_datetime(t[when]).dt.year
    t = t.merge(ht.rename(columns={"holder": buyer, "yr": "yr_"}), on=[buyer, "yr_"], how="left")
    acq = t.any_merger.fillna(False).astype(bool) | (t.share_moved >= ACQ_SHARE)
    defn = t.buyer_type == "defensive"
    noprod = (t.buyer_type == "npe") | ((t.orig_n.fillna(0) < 5) & ~t[buyer].isin(oplab))
    return pd.Series(np.select([defn, noprod, acq], ["defensive", "non-practicing", "acquisition"], "purchase"),
                     index=t.index)


def main(work: Path, out: Path, sample: str = "core") -> None:
    deals = deal_kind(work)
    ht = pd.read_parquet(work / "holder_types.parquet", columns=["holder", "yr", "orig_n"])
    lab = pd.read_csv(Path(__file__).parent.parent / "labels" / "holder_labels.csv")
    oplab = set(lab.holder[lab.label == "operating"])
    kinds = ["acquisition", "purchase", "non-practicing"]

    rows = []
    for label in ("renewal", "suit"):
        mv = pd.read_parquet(work / f"h1_movers_{label}.parquet").reset_index(drop=True)
        mv["buyer_kind"] = classify(mv, deals, ht, oplab, "holder0", "holder", "spell_start").values
        fe = "stage" if label == "renewal" else "yr"
        for k in kinds:
            d = mv[mv.buyer_kind == k]
            if len(d) < 200 or d.holder.nunique() < 10:
                continue
            m = pf.feols(f"r ~ theta_buyer + theta_seller | {fe}", data=d, vcov={"CRV1": "holder"})
            t = m.tidy()
            rows.append({"outcome": label, "buyer_kind": k, "n": m._N, "buyers": d.holder.nunique(),
                         **{f"{v}_{c}": t.loc[v, col] for v in ["theta_buyer", "theta_seller"]
                            for c, col in [("b", "Estimate"), ("lo", "2.5%"), ("hi", "97.5%")]}})
    pd.DataFrame(rows).to_csv(out / "h1_by_buyer_kind.csv", index=False)

    # suits around the first transfer, all buyers
    s, d, py, tr, sp = h1.load(work)
    keep = set(s.patent_id[s[sample]])
    py = py[py.patent_id.isin(keep)].merge(s, on="patent_id")
    py["y"] = py.suit_holder.astype(float) * 100
    py["cell_t"] = py.cpc_subclass + "_" + py.gy.astype(str) + "_" + py.yr.astype(str)
    py["r"] = h1.residualize(py, "y", ["cell_t"])
    t = tr[tr.patent_id.isin(keep) & tr.kind.isin(["sale", "merger"])].reset_index(drop=True)
    t["buyer_kind"] = classify(t, deals, ht, oplab, "seller", "buyer", "transfer_dt").values
    f = t.sort_values("transfer_dt").groupby("patent_id").first()
    x = py.drop(columns=["buyer_kind"], errors="ignore").merge(f[["transfer_dt", "buyer_kind"]], left_on="patent_id", right_index=True)
    x["k"] = x.yr - pd.to_datetime(x.transfer_dt).dt.year
    x = x[x.k.between(-4, 5)]
    ev = x.groupby(["buyer_kind", "k"]).agg(resid_pp=("r", "mean"), n=("r", "size")).reset_index()
    pm = x.groupby(["buyer_kind", "patent_id", x.k >= 0]).r.mean().unstack().dropna()
    ch = (pm[True] - pm[False]).groupby(level=0).agg(["mean", "sem", "size"])
    ch.columns = ["post_minus_pre_pp", "se", "patents"]
    ev.to_csv(out / "h1_event_by_buyer_kind.csv", index=False)
    ch.to_csv(out / "h1_change_by_buyer_kind.csv")
    print((100 * f.buyer_kind.value_counts(normalize=True)).round(1).to_dict())
    print(pd.DataFrame(rows).round(3).to_string())
    print(ev.pivot(index="k", columns="buyer_kind", values="resid_pp").round(2))
    print(ch.round(3))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), *sys.argv[3:4])
