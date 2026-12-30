"""H5: does counterclaim exposure deter operating companies, but not NPEs, from suing?
Holder x potential defendant x year dyads, 2009-2020 (design and decision rule in
README.md, written before this ran).

  holders    any holder with >= 5 core patents in force in year t, typed NPE or
             operating in t
  risk set   firms (face assignee of the filing) with >= 3 granted filings in the five
             years before t in a CPC main group where the holder has a core patent in force
  suit       a complaint filed in t with the holder as a plaintiff and the firm as a
             defendant, on any patent (docket party names, keyed with firm_key and the
             initials aliases of holders.py)
  E          log(1 + the firm's live patents cited in 102/103 rejections, mailed before
             t, of the applications behind the patents the holder holds in t)
  O          the same with roles reversed (the holder's live patents cited against the
             firm's applications)
  overlap    log(1 + the firm's filings in the holder's groups, five years before t)
  size       log(1 + the firm's live patents in t)

Model: 100 x suit ~ E + E x NPE + O + overlap + size | holder-year + firm-year, fit by
alternating projections (fe_ols). If the
risk set exceeds 30M dyad-years, non-suit dyads are sampled at a fixed rate and weighted.

Mechanism check: for each holder-plaintiff suit, does the defendant sue the plaintiff
within two years (any patent)?

Writes OUT/h5.csv, OUT/h5_countersuits.csv, OUT/h5_counts.csv.

Usage: python src/h5.py RAW_DIR WORK_DIR OUT_DIR
"""

import subprocess
import sys
from pathlib import Path

import numpy as np
import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from common import CSV, connect, firm_key  # noqa: E402

YEARS = range(2009, 2021)
MAX_ROWS = 30_000_000
SEED = 11


def build(raw: Path, work: Path) -> None:
    con = connect(work, "phase4.duckdb")
    w = lambda f: f"'{work / f}'"
    if not (work / "rejcit.parquet").exists():
        oa = work / "oa_mail.parquet"
        for name, sel, where, out in [
            ("office_actions", "app_id, ifw_number, try_cast(mail_dt AS DATE) AS mail_dt", "true", oa),
            ("citations", "app_id, parsed AS cited, ifw_number",
             "citation_in_oa = '1' AND action_type IN ('102', '103') AND regexp_matches(parsed, '^[0-9]{6,8}$')",
             work / "oa_cit.parquet"),
        ]:
            if not out.exists():
                p = subprocess.Popen(["unzip", "-p", str(raw / f"PTOFFACT__2017__{name}.csv.zip")],
                                     stdout=subprocess.PIPE)
                con.execute(f"""COPY (SELECT {sel} FROM read_csv('/dev/fd/{p.stdout.fileno()}', {CSV})
                                      WHERE {where}) TO '{out}' (FORMAT parquet)""")
                p.wait()
        con.execute(f"""
            COPY (
              SELECT DISTINCT a.patent_id AS citing, ltrim(c.cited, '0') AS cited, o.mail_dt
              FROM '{work}/oa_cit.parquet' c
              JOIN '{oa}' o USING (app_id, ifw_number)
              JOIN {w('g_application.parquet')} a ON a.application_id = c.app_id
              WHERE o.mail_dt IS NOT NULL
            ) TO '{work}/rejcit.parquet' (FORMAT parquet)
        """)
    # holder of every live patent at mid-year t
    if not (work / "holdings.parquet").exists():
        con.execute(f"""
            COPY (
              WITH y AS (SELECT range::INT AS yr FROM range({YEARS[0]}, {YEARS[-1] + 1})),
              lp AS (SELECT l.patent_id, y.yr, make_date(y.yr, 7, 1) AS mid
                     FROM {w('live.parquet')} l, y
                     WHERE l.grant_date <= make_date(y.yr, 7, 1) AND l.end_dt > make_date(y.yr, 7, 1))
              SELECT lp.patent_id, lp.yr, sp.holder
              FROM lp ASOF JOIN {w('spells.parquet')} sp ON sp.patent_id = lp.patent_id AND sp.start_dt <= lp.mid
              WHERE NOT starts_with(sp.holder, 'indiv:')
            ) TO '{work}/holdings.parquet' (FORMAT parquet)
        """)
    # E(h, d, t): d's live patents cited against applications behind h's live patents
    if not (work / "exposure.parquet").exists():
        con.execute(f"""
            COPY (
              SELECT hc.holder AS h, hd.holder AS d, hc.yr, count(DISTINCT r.cited) AS n_cited
              FROM '{work}/rejcit.parquet' r
              JOIN {w('holdings.parquet')} hc ON hc.patent_id = r.citing
              JOIN {w('holdings.parquet')} hd ON hd.patent_id = r.cited AND hd.yr = hc.yr
              WHERE r.mail_dt < make_date(hc.yr, 1, 1) AND hc.holder <> hd.holder
              GROUP BY 1, 2, 3
            ) TO '{work}/exposure.parquet' (FORMAT parquet)
        """)
    # suits between firms, by year, from docket party names
    if not (work / "dyad_suits.parquet").exists():
        for n in ("cases", "names"):
            f = work / f"PTLITIG__2020__{n}.csv"
            if not f.exists():
                with open(f, "wb") as o:
                    subprocess.run(["unzip", "-p", str(raw / f"PTLITIG__2020__{n}.csv.zip")], stdout=o, check=True)
        # the initials aliases of holders.py ('ge' -> 'general electric')
        con.execute(f"ATTACH '{work / 'phase1.duckdb'}' AS p1 (READ_ONLY)")
        con.execute("CREATE OR REPLACE TABLE al AS SELECT * FROM p1.alias")
        con.execute("DETACH p1")
        con.execute(f"""
            COPY (
              WITH c AS (SELECT case_number, district_id, try_cast(date_filed AS DATE) AS date_filed
                         FROM read_csv('{work}/PTLITIG__2020__cases.csv', {CSV})),
              n AS (SELECT case_number, district_id,
                           CASE WHEN party_type IN ('Plaintiff', 'Consol Plaintiff') THEN 'p'
                                WHEN party_type IN ('Defendant', 'Consol Defendant') THEN 'd' END AS role,
                           {firm_key('name')} AS k
                    FROM read_csv('{work}/PTLITIG__2020__names.csv', {CSV})),
              n2 AS (SELECT n.case_number, n.district_id, n.role, coalesce(al.alias, n.k) AS k
                     FROM n LEFT JOIN al ON al.key = n.k WHERE n.role IS NOT NULL AND n.k <> '')
              SELECT DISTINCT p.k AS plaintiff, d.k AS defendant, c.date_filed
              FROM n2 p JOIN n2 d USING (case_number, district_id)
              JOIN c USING (case_number, district_id)
              WHERE p.role = 'p' AND d.role = 'd' AND p.k <> d.k AND c.date_filed IS NOT NULL
            ) TO '{work}/dyad_suits.parquet' (FORMAT parquet)
        """)


def risk_set(work: Path, rate: float | None):
    con = connect(work, "phase4.duckdb")
    con.execute(f"SET memory_limit='6GB'; SET temp_directory='{work / 'duck_tmp'}'")
    w = lambda f: f"'{work / f}'"
    con.execute(f"""
        CREATE OR REPLACE TABLE hy AS
        SELECT p.holder AS h, p.yr, p.htype, count(*) AS n_core
        FROM {w('patent_years.parquet')} p JOIN {w('sample.parquet')} s USING (patent_id)
        WHERE s.core AND p.yr BETWEEN {YEARS[0]} AND {YEARS[-1]} AND p.htype IN ('npe', 'operating')
          AND NOT starts_with(p.holder, 'indiv:')
        GROUP BY 1, 2, 3 HAVING count(*) >= 5
    """)
    con.execute(f"""
        CREATE OR REPLACE TABLE hg AS
        SELECT DISTINCT p.holder AS h, p.yr, l.cpc_group
        FROM {w('patent_years.parquet')} p JOIN {w('sample.parquet')} s USING (patent_id)
        JOIN {w('live.parquet')} l USING (patent_id)
        WHERE s.core AND (p.holder, p.yr) IN (SELECT h, yr FROM hy) AND l.cpc_group IS NOT NULL
    """)
    con.execute(f"""
        CREATE OR REPLACE TABLE fg AS
        SELECT sp.holder AS d, l.cpc_group, year(l.filing_date) AS fy, count(*) AS n
        FROM {w('live.parquet')} l JOIN {w('spells.parquet')} sp ON sp.patent_id = l.patent_id AND sp.spell = 0
        WHERE NOT starts_with(sp.holder, 'indiv:') AND l.cpc_group IS NOT NULL
        GROUP BY 1, 2, 3
    """)
    con.execute(f"""
        CREATE OR REPLACE TABLE fg5 AS
        SELECT fg.d, fg.cpc_group, y.yr, sum(fg.n) AS n5
        FROM fg, (SELECT DISTINCT yr FROM hg) y
        WHERE fg.fy BETWEEN y.yr - 5 AND y.yr - 1
        GROUP BY 1, 2, 3 HAVING sum(fg.n) >= 3
    """)
    con.execute("""
        CREATE OR REPLACE TABLE pairs AS
        SELECT hg.h, hg.yr, f.d, sum(f.n5) AS n_overlap
        FROM hg JOIN fg5 f ON f.cpc_group = hg.cpc_group AND f.yr = hg.yr
        WHERE f.d <> hg.h
        GROUP BY 1, 2, 3
    """)
    n = con.execute("SELECT count(*) FROM pairs").fetchone()[0]
    con.execute(f"""
        CREATE OR REPLACE TABLE sy AS
        SELECT DISTINCT plaintiff AS h, defendant AS d, year(date_filed) AS yr
        FROM {w('dyad_suits.parquet')} WHERE year(date_filed) BETWEEN {YEARS[0]} AND {YEARS[-1]}
    """)
    rate = rate if rate is not None else (1.0 if n <= MAX_ROWS else MAX_ROWS / n)
    df = con.execute(f"""
        WITH ds AS (SELECT holder AS d, yr, count(*) AS n_live FROM {w('holdings.parquet')} GROUP BY 1, 2)
        SELECT dense_rank() OVER (ORDER BY p.h)::INT AS h, (dense_rank() OVER (ORDER BY p.h, p.yr))::INT AS ht,
               (dense_rank() OVER (ORDER BY p.d, p.yr))::INT AS dt, p.yr::SMALLINT AS yr,
               (hy.htype = 'npe')::FLOAT AS npe, (sy.h IS NOT NULL) AS suit,
               ln(1 + coalesce(e.n_cited, 0))::FLOAT AS e, ln(1 + coalesce(o.n_cited, 0))::FLOAT AS o,
               ln(1 + p.n_overlap)::FLOAT AS overlap, ln(1 + coalesce(ds.n_live, 0))::FLOAT AS size
        FROM pairs p JOIN hy ON hy.h = p.h AND hy.yr = p.yr
        LEFT JOIN sy ON sy.h = p.h AND sy.d = p.d AND sy.yr = p.yr
        LEFT JOIN {w('exposure.parquet')} e ON e.h = p.h AND e.d = p.d AND e.yr = p.yr
        LEFT JOIN {w('exposure.parquet')} o ON o.h = p.d AND o.d = p.h AND o.yr = p.yr
        LEFT JOIN ds ON ds.d = p.d AND ds.yr = p.yr
        WHERE sy.h IS NOT NULL OR hash(p.h || '|' || p.d || '|' || p.yr::VARCHAR || '{SEED}') % 1000000 < {rate} * 1000000
    """).df()
    df["wt"] = np.where(df.suit, 1.0, 1.0 / rate)
    # suits whose plaintiff and defendant are both in the risk set, and all holder suits
    cov = con.execute("""SELECT count(*) AS holder_dyad_suits,
                                count(*) FILTER (WHERE (h, d, yr) IN (SELECT h, d, yr FROM pairs)) AS in_risk_set
                         FROM sy WHERE (h, yr) IN (SELECT h, yr FROM hy)""").df()
    return df, n, rate, cov


def countersuits(work: Path) -> pd.DataFrame:
    con = connect(work, "phase4.duckdb")
    return con.execute(f"""
        WITH s AS (SELECT * FROM '{work}/dyad_suits.parquet' WHERE year(date_filed) BETWEEN 2003 AND 2018),
        t AS (SELECT holder AS k, yr, htype FROM '{work}/holder_types.parquet')
        SELECT t.htype AS plaintiff_type, count(*) AS suits,
               avg(EXISTS (SELECT 1 FROM '{work}/dyad_suits.parquet' r
                           WHERE r.plaintiff = s.defendant AND r.defendant = s.plaintiff
                             AND r.date_filed BETWEEN s.date_filed AND s.date_filed + INTERVAL 2 YEAR)::INT) AS countersued_2y
        FROM s JOIN t ON t.k = s.plaintiff AND t.yr = year(s.date_filed)
        WHERE t.htype IN ('npe', 'operating')
          AND s.defendant IN (SELECT k FROM t WHERE htype = 'operating')
        GROUP BY 1
    """).df()


def fe_ols(df: pd.DataFrame, y: str, xs: list[str], fes: list[str], cluster: str,
           wt: np.ndarray | None = None, iters: int = 50, tol: float = 1e-7):
    """OLS with high-dimensional fixed effects by alternating projections (pyfixest runs
    out of memory on 18M dyad-years), clustered by `cluster` (CRV1 with small-sample
    correction)."""
    w = np.ones(len(df)) if wt is None else wt
    M = df[[y] + xs].to_numpy(dtype=np.float64)
    codes = [df[f].to_numpy() for f in fes]
    sizes = [np.bincount(c, weights=w) for c in codes]
    for _ in range(iters):
        prev = M.copy()
        for c, n in zip(codes, sizes):
            for j in range(M.shape[1]):
                M[:, j] -= (np.bincount(c, weights=w * M[:, j], minlength=len(n)) / np.maximum(n, 1e-12))[c]
        if np.abs(M - prev).max() < tol:
            break
    Y, X = M[:, 0], M[:, 1:]
    XtX = X.T @ (X * w[:, None])
    beta = np.linalg.solve(XtX, X.T @ (w * Y))
    u = (Y - X @ beta) * w
    g = df[cluster].to_numpy()
    G = int(g.max()) + 1
    S = np.vstack([np.bincount(g, weights=X[:, j] * u, minlength=G) for j in range(X.shape[1])]).T
    inv = np.linalg.inv(XtX)
    nG = len(np.unique(g))
    V = inv @ (S.T @ S) @ inv * nG / (nG - 1)
    return pd.Series(beta, index=xs), pd.DataFrame(V, index=xs, columns=xs)


def main(raw: Path, work: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    build(raw, work)
    df, n, rate, cov = risk_set(work, None)
    df["y"] = 100 * df.suit.astype(float)
    df["e_npe"] = df.e * df.npe
    df["o_npe"] = df.o * df.npe
    df["ov_npe"] = df.overlap * df.npe
    df["size_npe"] = df["size"] * df.npe
    rows = []
    for spec, x, fes in [("main", ["e", "e_npe", "o", "overlap", "size"], ["ht", "dt"]),
                         ("controls x NPE", ["e", "e_npe", "o", "o_npe", "overlap", "ov_npe", "size", "size_npe"],
                          ["ht", "dt"]),
                         ("no firm-year effects", ["e", "e_npe", "o", "overlap", "size"], ["ht"])]:
        b, V = fe_ols(df, "y", x, fes, "h", df.wt.to_numpy() if rate < 1 else None)
        for k in x:
            se = np.sqrt(V.loc[k, k])
            rows.append({"spec": spec, "term": k, "coef": b[k], "se": se, "lo": b[k] - 1.96 * se,
                         "hi": b[k] + 1.96 * se, "n": len(df)})
        # slope for each type: operating = e, NPE = e + e_npe
        se = np.sqrt(V.loc["e", "e"] + V.loc["e_npe", "e_npe"] + 2 * V.loc["e", "e_npe"])
        rows.append({"spec": spec, "term": "e slope, NPE holders", "coef": b.e + b.e_npe, "se": se,
                     "lo": b.e + b.e_npe - 1.96 * se, "hi": b.e + b.e_npe + 1.96 * se, "n": len(df)})
    r = pd.DataFrame(rows)
    r.to_csv(out / "h5.csv", index=False)
    cs = countersuits(work)
    cs.to_csv(out / "h5_countersuits.csv", index=False)
    c = pd.Series({"risk_set_dyad_years": n, "sample_rate": rate, "rows": len(df), "suit_rows": int(df.suit.sum()),
                   "holders": df.h.nunique(), "npe_holders": df[df.npe == 1].h.nunique(),
                   "npe_dyad_years": int((df.npe == 1).sum()), "npe_suits": int(df[df.npe == 1].suit.sum()),
                   "weighted_suit_rate_pp": np.average(df.y, weights=df.wt),
                   "share_e_positive": np.average(df.e > 0, weights=df.wt),
                   **cov.iloc[0].to_dict()})
    c.to_csv(out / "h5_counts.csv", header=["value"])
    with pd.option_context("display.width", 200):
        print(c.to_string())
        print(r.round(4).to_string())
        print(cs.round(3).to_string())


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
