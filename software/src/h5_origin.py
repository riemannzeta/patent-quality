"""H5 follow-up: split counterclaim exposure by the origin of the holder's citing patent.

If the H5 gap (NPE exposure slope >> operating slope) comes from bought portfolios
pinning down a defendant's art more tightly, operating companies' exposure through
patents they *bought* should raise suits about as much as NPE exposure does. Rule in
README.md ("H5 follow-up"), written before this ran.

  E_orig    log(1 + defendant's live patents cited in rejections of applications behind
            patents the holder originated and still holds)
  E_bought  the same through patents the holder acquired

Model: 100 x suit ~ E_orig x op + E_bought x op + E x NPE + O + overlap | holder-year +
firm-year, same risk set as h5.py, fit with h5.fe_ols.

Writes OUT/h5_origin.csv.

Usage: python src/h5_origin.py WORK_DIR OUT_DIR
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
import h5  # noqa: E402
from common import connect  # noqa: E402


def main(work: Path, out: Path) -> None:
    con = connect(work, "phase4.duckdb")
    con.execute(f"SET memory_limit='6GB'; SET temp_directory='{work / 'duck_tmp'}'")
    if not (work / "exposure_origin.parquet").exists():
        con.execute(f"""
            COPY (
              SELECT hc.holder AS h, hd.holder AS d, hc.yr,
                     count(DISTINCT r.cited) FILTER (WHERE s0.holder = hc.holder) AS n_orig,
                     count(DISTINCT r.cited) FILTER (WHERE s0.holder IS DISTINCT FROM hc.holder) AS n_bought
              FROM '{work}/rejcit.parquet' r
              JOIN '{work}/holdings.parquet' hc ON hc.patent_id = r.citing
              JOIN '{work}/holdings.parquet' hd ON hd.patent_id = r.cited AND hd.yr = hc.yr
              LEFT JOIN '{work}/spells.parquet' s0 ON s0.patent_id = r.citing AND s0.spell = 0
              WHERE r.mail_dt < make_date(hc.yr, 1, 1) AND hc.holder <> hd.holder
              GROUP BY 1, 2, 3
            ) TO '{work}/exposure_origin.parquet' (FORMAT parquet)
        """)
    con.close()
    df, n, rate, _ = h5.risk_set(work, None)
    # attach the split (risk_set returns integer ids, so rebuild keys from its pairs table)
    con = connect(work, "phase4.duckdb")
    sp = con.execute(f"""
        SELECT dense_rank() OVER (ORDER BY p.h)::INT AS h, (dense_rank() OVER (ORDER BY p.h, p.yr))::INT AS ht,
               (dense_rank() OVER (ORDER BY p.d, p.yr))::INT AS dt,
               ln(1 + coalesce(x.n_orig, 0))::FLOAT AS e_orig, ln(1 + coalesce(x.n_bought, 0))::FLOAT AS e_bought
        FROM pairs p JOIN hy ON hy.h = p.h AND hy.yr = p.yr
        LEFT JOIN '{work}/exposure_origin.parquet' x ON x.h = p.h AND x.d = p.d AND x.yr = p.yr
    """).df()
    df = df.merge(sp, on=["h", "ht", "dt"], how="left", validate="one_to_one")
    df["y"] = 100 * df.suit.astype(float)
    op = 1 - df.npe
    df["e_orig_op"] = df.e_orig * op
    df["e_bought_op"] = df.e_bought * op
    df["e_npe"] = df.e * df.npe
    df["e_op"] = df.e * op
    rows = []
    for spec, x in [("split", ["e_orig_op", "e_bought_op", "e_npe", "o", "overlap"]),
                    ("pooled (H5 main, reparametrized)", ["e_op", "e_npe", "o", "overlap"])]:
        b, V = h5.fe_ols(df, "y", x, ["ht", "dt"], "h")
        for k in x:
            se = np.sqrt(V.loc[k, k])
            rows.append({"spec": spec, "term": k, "coef": b[k], "se": se, "lo": b[k] - 1.96 * se,
                         "hi": b[k] + 1.96 * se})
        if spec == "split":
            for a in ("e_bought_op", "e_orig_op"):
                d = b[a] - b.e_npe
                se = np.sqrt(V.loc[a, a] + V.loc["e_npe", "e_npe"] - 2 * V.loc[a, "e_npe"])
                rows.append({"spec": spec, "term": f"{a} - e_npe", "coef": d, "se": se,
                             "lo": d - 1.96 * se, "hi": d + 1.96 * se})
    r = pd.DataFrame(rows)
    opd = df[df.npe == 0]
    cnt = pd.DataFrame([{"spec": "counts", "term": t, "coef": v} for t, v in {
        "operating dyad-years": len(opd), "with E_orig > 0": int((opd.e_orig > 0).sum()),
        "with E_bought > 0": int((opd.e_bought > 0).sum()),
        "suits with E_bought > 0": int(opd[opd.e_bought > 0].suit.sum()),
        "suits with E_orig > 0": int(opd[opd.e_orig > 0].suit.sum()),
        "operating holders with any E_bought > 0": int(opd[opd.e_bought > 0].h.nunique())}.items()])
    r = pd.concat([r, cnt])
    r.to_csv(out / "h5_origin.csv", index=False)
    with pd.option_context("display.width", 200):
        print(r.round(4).to_string())


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
