"""Side check: does renewal respond to maintenance-fee prices, and do high-renewal holders
keep their weakest patents when the price rises?

High-renewal holders could follow a renew-everything policy or could simply own better
patents. Both predict a weaker average fee response, so the test looks at low-Q patents,
where the two part ways (README "Side check: does renewal respond to fee prices, and
whose?").

Decisions due within 24 months of a fee change, minus the 6 months either side when an
owner could pick the price, get T = post × Δln(fee) for their stage and event. Event ×
post fixed effects absorb whatever else changed at that date, so the price effect comes
from stages whose fees rose by different amounts at the same change.

Writes OUT/fees.csv, fees_counts.csv.

Usage: python src/fees.py WORK_DIR OUT_DIR
"""

import sys
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd
import pyfixest as pf

# large-entity fees by effective date (README table); stage 1 = 3.5 years
FEES = [("1900-01-01", (980, 2480, 4110)), ("2011-09-26", (1130, 2850, 4730)),
        ("2013-03-19", (1600, 3600, 7400)), ("2020-10-02", (2000, 3760, 7700)),
        ("2025-01-19", (2150, 4040, 8280))]
W = 24  # months either side
GAP = 6
QW = {"lw_z": -4.91, "n_indep_z": 0.80, "narrowing_z": -0.58, "leniency_z": -0.88}


def load(work: Path) -> pd.DataFrame:
    d = duckdb.connect().execute(f"""
        SELECT d.patent_id, d.stage, d.paid, d.holder, d.due_dt,
               f.cpc_subclass, f.gy, f.first_words, f.n_indep, f.narrowing, f.leniency, f.entity_type
        FROM '{work}/decisions.parquet' d JOIN '{work}/features.parquet' f USING (patent_id)
        WHERE d.due_dt <= TIMESTAMP '2026-04-19'
    """).df()
    d["paid"] = 100 * d.paid.astype(float)
    d["due_dt"] = pd.to_datetime(d.due_dt)
    d["lw"] = np.log(d.first_words.where(d.first_words > 0))
    p = d.drop_duplicates("patent_id")
    for c, src in [("lw_z", "lw"), ("n_indep_z", "n_indep"), ("narrowing_z", "narrowing"), ("leniency_z", "leniency")]:
        d[c] = (d[src] - p[src].mean()) / p[src].std()
    d["q"] = sum(w * d[c] for c, w in QW.items())
    return d


def stack(d: pd.DataFrame) -> pd.DataFrame:
    out = []
    for k in range(1, len(FEES)):
        eff = pd.Timestamp(FEES[k][0])
        m = (d.due_dt - eff).dt.days / 30.44
        s = d[(m.abs() <= W) & (m.abs() >= GAP)].copy()
        s["event"] = eff.year
        s["post"] = (s.due_dt >= eff).astype(float)
        s["months"] = (s.due_dt - eff).dt.days / 30.44
        jump = {st: np.log(FEES[k][1][st - 1] / FEES[k - 1][1][st - 1]) for st in (1, 2, 3)}
        s["dlnp"] = s.stage.map(jump)
        s["T"] = s.post * s.dlnp
        # holder habit from decisions due more than W months before the change
        hist = d[d.due_dt < eff - pd.DateOffset(months=W)].groupby("holder").paid.agg(["mean", "size"])
        hist = hist[hist["size"] >= 20]["mean"]
        s["H"] = s.holder.map(hist)
        out.append(s)
    s = pd.concat(out, ignore_index=True)
    s = s.dropna(subset=["H", "q", "cpc_subclass"])
    # terciles among holders in each event's sample; low Q within event x stage
    hh = s.drop_duplicates(["event", "holder"])
    cut = hh.groupby("event").H.quantile(2 / 3)
    s["highH"] = (s.H > s.event.map(cut)).astype(float)
    s["lowQ"] = s.q < s.groupby(["event", "stage"]).q.transform("median")
    s["hse"] = s.holder + "_" + s.stage.astype(str) + "_" + s.event.astype(str)
    s["ep"] = s.event.astype(str) + "_" + s.post.astype(int).astype(str)
    s["es"] = s.event.astype(str) + "_" + s.stage.astype(str)
    s["sg"] = s.cpc_subclass + "_" + s.gy.astype(str)
    s["T_high"] = s["T"] * s.highH
    s["large"] = ~s.entity_type.isin(["Small", "Micro", "SMALL", "MICRO"])
    return s


def fit(s: pd.DataFrame, label: str, ep: bool = True) -> list[dict]:
    fe = "hse + sg" + (" + ep" if ep else "")
    m = pf.feols(f"paid ~ T + T_high + i(es, months) | {fe}", data=s, vcov={"CRV1": "holder"})
    b = m.coef()
    V = pd.DataFrame(m._vcov, index=b.index, columns=b.index)
    rest, diff = b["T"], b["T_high"]
    high = rest + diff
    se = {"rest": np.sqrt(V.loc["T", "T"]), "diff": np.sqrt(V.loc["T_high", "T_high"]),
          "high": np.sqrt(V.loc["T", "T"] + V.loc["T_high", "T_high"] + 2 * V.loc["T", "T_high"])}
    rows = []
    for k, v in [("beta_rest", rest), ("beta_high", high), ("high_minus_rest", diff)]:
        e = se[k.split("_")[1] if k != "high_minus_rest" else "diff"]
        rows.append({"sample": label, "event_x_post_fe": ep, "term": k, "pp_per_log_price": v,
                     "lo": v - 1.96 * e, "hi": v + 1.96 * e, "n": m._N, "base": s.paid.mean()})
    return rows


def main(work: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    s = stack(load(work))
    counts = s.groupby(["event", "stage", "post"]).agg(n=("paid", "size"), paid=("paid", "mean"),
                                                         dlnp=("dlnp", "first")).reset_index()
    counts.to_csv(out / "fees_counts.csv", index=False)
    print(counts.round(3).to_string())
    res = []
    res += fit(s[s.lowQ], "low Q (governs)")
    res += fit(s[~s.lowQ], "high Q")
    res += fit(s, "all")
    res += fit(s[s.lowQ & s.large], "low Q, large entity")
    res += fit(s[s.lowQ], "low Q, no event x post FE", ep=False)
    r = pd.DataFrame(res)
    g = r[r["sample"] == "low Q (governs)"].set_index("term")
    rest, high, diff = g.loc["beta_rest"], g.loc["beta_high"], g.loc["high_minus_rest"]
    if not rest.hi < 0:
        v = "INCONCLUSIVE"
    elif diff.lo > 0 and abs(high.pp_per_log_price) < 0.5 * abs(rest.pp_per_log_price):
        v = "POLICY"
    elif diff.lo <= 0 <= diff.hi and abs(high.pp_per_log_price) >= 0.5 * abs(rest.pp_per_log_price):
        v = "SORTING"
    else:
        v = "UNCLEAR"
    r["verdict"] = v
    r.to_csv(out / "fees.csv", index=False)
    with pd.option_context("display.width", 200):
        print(r.round(3).to_string())
    print("VERDICT", v)


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
