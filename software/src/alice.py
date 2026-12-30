"""H3 step 1: a classifier of Alice vulnerability from claim text.

  training set  applications in software art units (apps.py) with at least one office
                action mailed 2014-07-01 to 2017-06-30, the first three years after
                Alice Corp. v. CLS Bank (decided 2014-06-19)
  label         any §101 rejection in that window citing Alice (Office Action Research
                Dataset, rejections.alice_in)
  text          the first independent claim of the application as published, which is
                close to the claim the examiner first read
  model         TF-IDF of words and word pairs + L2 logistic regression; 5-fold
                cross-validated AUC, folds grouped by art unit so the score cannot learn
                an art unit's rejection habit from its own examiners

Every core patent granted before Alice is then scored on its granted first independent
claim. The score is a pre-Alice patent characteristic, so the DiD in h3.py conditions on
nothing Alice itself moved.

Writes WORK/alice_train.parquet, WORK/alice_scores.parquet and OUT/alice_cv.csv.

Usage: python src/alice.py RAW_DIR WORK_DIR OUT_DIR
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import roc_auc_score
from sklearn.model_selection import GroupKFold

sys.path.insert(0, str(Path(__file__).parent))
from common import CSV, TSV, connect, stream  # noqa: E402

START, END, ALICE = "2014-07-01", "2017-06-30", "2014-06-19"


def training(raw: Path, work: Path) -> pd.DataFrame:
    con = connect(work)
    w = lambda f: work / f
    apps = f"read_parquet('{w('apps.parquet')}')"
    con.execute(f"CREATE OR REPLACE TABLE ids AS SELECT DISTINCT application_id, art_unit FROM {apps}")
    oa = stream(con, raw / "PTOFFACT__2017__office_actions.csv.zip",
                "app_id AS application_id, ifw_number, try_cast(mail_dt AS DATE) AS mail_dt",
                f"app_id IN (SELECT application_id FROM ids) AND try_cast(mail_dt AS DATE) BETWEEN DATE '{START}' AND DATE '{END}'",
                w("oa_window.parquet"), CSV)
    rj = stream(con, raw / "PTOFFACT__2017__rejections.csv.zip",
                "app_id AS application_id, ifw_number, action_type, alice_in",
                "app_id IN (SELECT application_id FROM ids)", w("rej_sw.parquet"), CSV)
    pg = stream(con, raw / "PVPGPUBDIS__pg_published_application.tsv.zip",
                "pgpub_id, application_id", "application_id IN (SELECT application_id FROM ids)",
                w("pg_app.parquet"), TSV)
    cp = f"read_parquet('{w('claims_pub_*.parquet')}')"
    return con.execute(f"""
        WITH lab AS (
          SELECT o.application_id,
                 bool_or(r.action_type = '101' AND r.alice_in = '1') AS alice_rej,
                 bool_or(r.action_type = '101') AS any101
          FROM {oa} o LEFT JOIN {rj} r USING (application_id, ifw_number)
          GROUP BY 1
        ),
        txt AS (
          SELECT p.application_id, arg_min(c.first_indep_text, p.pgpub_id) AS text
          FROM {pg} p JOIN {cp} c ON c.id = p.pgpub_id GROUP BY 1
        )
        SELECT l.*, i.art_unit, t.text
        FROM lab l JOIN ids i USING (application_id) JOIN txt t USING (application_id)
        WHERE t.text IS NOT NULL
    """).df()


def main(raw: Path, work: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    tr = training(raw, work)
    tr.to_parquet(work / "alice_train.parquet")
    y = tr.alice_rej.astype(int).to_numpy()
    print(f"training applications {len(tr):,}; Alice rejection rate {y.mean():.3f}; any 101 {tr.any101.mean():.3f}")
    vec = lambda: TfidfVectorizer(ngram_range=(1, 2), min_df=20, max_features=200_000,
                                  sublinear_tf=True, stop_words="english")
    oof = np.zeros(len(tr))
    for k, (a, b) in enumerate(GroupKFold(5).split(tr, y, tr.art_unit)):
        v = vec()
        m = LogisticRegression(C=4.0, max_iter=2000).fit(v.fit_transform(tr.text.iloc[a]), y[a])
        oof[b] = m.predict_proba(v.transform(tr.text.iloc[b]))[:, 1]
    auc = roc_auc_score(y, oof)
    # within art unit: AUC in each art unit with both labels, weighted by applications
    tr["oof"] = oof
    tr[["application_id", "art_unit", "alice_rej", "oof"]].to_parquet(work / "alice_oof.parquet")
    per = [(len(g), roc_auc_score(g.alice_rej, g.oof)) for _, g in tr.groupby("art_unit")
           if 0 < g.alice_rej.sum() < len(g)]
    auc_w = sum(n * a for n, a in per) / sum(n for n, _ in per)
    top = pd.Series(oof).rank(pct=True) >= 0.9
    cv = pd.DataFrame([{"n": len(tr), "base_rate": y.mean(), "cv_auc": auc, "cv_auc_within_art_unit": auc_w,
                        "top_decile_rate": y[top.to_numpy()].mean(),
                        "bottom_half_rate": y[(pd.Series(oof).rank(pct=True) < 0.5).to_numpy()].mean()}])
    cv.to_csv(out / "alice_cv.csv", index=False)
    print(cv.to_string())

    v = vec()
    m = LogisticRegression(C=4.0, max_iter=2000).fit(v.fit_transform(tr.text), y)
    terms = np.array(v.get_feature_names_out())
    order = np.argsort(m.coef_[0])
    pd.DataFrame({"risky": terms[order[::-1][:40]], "safe": terms[order[:40]]}).to_csv(out / "alice_terms.csv", index=False)

    con = connect(work)
    cg = f"read_parquet('{work / 'claims_grant_*.parquet'}')"
    sc = con.execute(f"""
        SELECT s.patent_id, c.first_indep_text AS text
        FROM read_parquet('{work / 'sample.parquet'}') s JOIN {cg} c ON c.id = s.patent_id
        WHERE s.core AND s.grant_date < DATE '{ALICE}'
    """).df()
    sc["alice_p"] = m.predict_proba(v.transform(sc.text))[:, 1]
    sc[["patent_id", "alice_p"]].to_parquet(work / "alice_scores.parquet")
    print(f"scored {len(sc):,} pre-Alice core patents; mean p {sc.alice_p.mean():.3f}")


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]))
