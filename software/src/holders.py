"""Chain of title for US utility patents filed 1990-2014, from the Patent Assignment Dataset.

Every recorded conveyance on a patent's application number becomes an event dated by the
earliest assignor execution date (if it falls within three years before recording) or else
the recording date. Events are typed by the dataset's conveyance field:

  employer   employee-to-employer assignment (convey_ty 'employee' or employer_assign=1)
  transfer   any other 'assignment' of the owner's interest
  merger     'merger'
  namechg    'namechg'  (same owner, new name)
  security   'security' (a pledge), release ('release') ends it
  corrections, government interest and other conveyances are dropped.

Holders are firm keys (common.firm_key) on the assignee name. A name change keeps the
patent with its holder: the holder id does not change, so a renamed firm's later
originations get a new id. (Linking names across patents through name-change records
merged unrelated firms, because a record lists several assignors.) The holder at grant is the first assignee on the face of the
patent (PatentsView). After grant the holder is the assignee of the latest transfer,
merger or employer event. A change of holder id is

  sale     a transfer to a different holder id
  merger   a merger to a different holder id
  employer an employer assignment that gives an unassigned patent its first firm
Transfers whose assignee keys to the same holder id as the owner are internal and do not
change the holder.

Writes WORK/events.parquet (one row per patent x conveyance), WORK/spells.parquet (one
row per patent x holder spell, from grant), WORK/holder_types.parquet (holder x year).

Usage: python src/holders.py RAW_DIR WORK_DIR
"""

import sys
from pathlib import Path

import pandas as pd

sys.path.insert(0, str(Path(__file__).parent))
from common import CSV, LIEN, LIEN_NOT, TSV, connect, firm_key, norm, stream  # noqa: E402

PUBLIC = r"\b(universit|college|institut of technology|school|hospital|foundation|government|secretary|navy|army|national laborator|research council)"


def main(raw: Path, work: Path) -> None:
    con = connect(work)
    w = lambda f: work / f
    pv = lambda n: raw / f"PVGPATDIS__{n}.tsv.zip"
    rs = lambda n: raw / f"ECORSEXC__2025__2025_{n}.csv.zip"

    pat = stream(con, pv("g_patent"),
                 "patent_id, try_cast(patent_date AS DATE) AS grant_date, patent_title AS title, "
                 "try_cast(num_claims AS INT) AS num_claims",
                 "patent_type = 'utility'", w("g_patent.parquet"), TSV)
    app = stream(con, pv("g_application"),
                 "patent_id, application_id, try_cast(filing_date AS DATE) AS filing_date",
                 "true", w("g_application.parquet"), TSV)
    # the name printed on the patent: the disambiguated name is a firm's latest name
    # (Freescale's patents show as NXP), which would misdate holdings
    asg = stream(con, pv("g_assignee_not_disambiguated"),
                 "patent_id, assignee_id, raw_assignee_organization AS org, assignee_type",
                 "assignee_sequence = '0'", w("g_assignee0_raw.parquet"), TSV)

    con.execute(f"""
        CREATE OR REPLACE TABLE uni AS
        SELECT p.patent_id, a.application_id, a.filing_date, p.grant_date,
               nullif(trim(s.org), '') AS org, s.assignee_type, s.assignee_id
        FROM {pat} p JOIN {app} a USING (patent_id)
        LEFT JOIN {asg} s USING (patent_id)
    """)
    con.execute("""CREATE OR REPLACE TABLE u2 AS SELECT * FROM uni
                   WHERE filing_date BETWEEN DATE '1990-01-01' AND DATE '2014-12-31'""")

    doc = stream(con, rs("documentid"), "rf_id, appno_doc_num AS application_id",
                 "appno_country = 'US' OR appno_country IS NULL", w("pad_doc.parquet"), CSV)
    con.execute(f"""CREATE OR REPLACE TABLE lot AS
                    SELECT rf_id, count(DISTINCT application_id) AS lot_n FROM {doc} GROUP BY 1""")
    con.execute(f"""CREATE OR REPLACE TABLE pdoc AS
                    SELECT DISTINCT d.rf_id, u.patent_id FROM {doc} d
                    JOIN u2 u USING (application_id)""")
    con.execute("CREATE OR REPLACE TABLE rfs AS SELECT DISTINCT rf_id FROM pdoc")
    rec = stream(con, rs("assignment"),
                 "rf_id, strptime(nullif(record_dt, ''), '%d%b%Y')::DATE AS record_dt",
                 "rf_id IN (SELECT rf_id FROM rfs)", w("pad_rec.parquet"), CSV)
    conv = stream(con, rs("assignment_conveyance"), "rf_id, convey_ty, employer_assign",
                  "rf_id IN (SELECT rf_id FROM rfs)", w("pad_conv.parquet"), CSV)
    ee = stream(con, rs("assignee"), "rf_id, ee_name",
                "rf_id IN (SELECT rf_id FROM rfs)", w("pad_ee.parquet"), CSV)
    asr = stream(con, rs("assignor"),
                 "rf_id, or_name, try_strptime(nullif(exec_dt, ''), '%d%b%Y')::DATE AS exec_dt",
                 "rf_id IN (SELECT rf_id FROM rfs)", w("pad_or.parquet"), CSV)

    # one row per conveyance: type, date, first assignee and assignor keys, lot size.
    # Lenders often record a lien as an 'assignment' to themselves as collateral agent or
    # trustee, and the payoff as an assignment back; count those as pledge and release.
    con.execute(f"""
        CREATE OR REPLACE TABLE conv AS
        WITH e AS (SELECT rf_id, min(ee_name) AS ee_name, count(*) AS n_ee FROM {ee}
                   WHERE ee_name <> '' GROUP BY 1),
             o AS (SELECT rf_id, min(or_name) AS or_name, min(exec_dt) AS exec_dt FROM {asr} GROUP BY 1)
        SELECT r.rf_id, r.record_dt,
               CASE WHEN o.exec_dt BETWEEN r.record_dt - INTERVAL 3 YEAR AND r.record_dt
                    THEN o.exec_dt ELSE r.record_dt END AS event_dt,
               CASE WHEN c.employer_assign = '1' OR c.convey_ty = 'employee' THEN 'employer'
                    WHEN c.convey_ty = 'assignment' AND regexp_matches(upper(e.ee_name), '{LIEN}')
                         AND NOT regexp_matches(upper(e.ee_name), '{LIEN_NOT}') THEN 'security'
                    WHEN c.convey_ty = 'assignment' AND regexp_matches(upper(o.or_name), '{LIEN}')
                         AND NOT regexp_matches(upper(o.or_name), '{LIEN_NOT}') THEN 'release'
                    WHEN c.convey_ty = 'assignment' THEN 'transfer'
                    WHEN c.convey_ty IN ('merger', 'namechg', 'security', 'release') THEN c.convey_ty
                    ELSE NULL END AS kind,
               e.ee_name, {firm_key('e.ee_name')} AS ee_key, e.n_ee,
               o.or_name, {firm_key('o.or_name')} AS or_key, l.lot_n
        FROM {rec} r JOIN {conv} c USING (rf_id)
        LEFT JOIN e USING (rf_id) LEFT JOIN o USING (rf_id) LEFT JOIN lot l USING (rf_id)
        WHERE r.record_dt IS NOT NULL
    """)

    # holder at grant: first face assignee; unassigned or individual patents get their own id
    con.execute(f"""
        CREATE OR REPLACE TABLE face AS
        SELECT patent_id, filing_date, grant_date,
               CASE WHEN org IS NULL THEN 'indiv:' || coalesce(assignee_id, patent_id)
                    ELSE {firm_key('org')} END AS key0,
               org IS NULL AS unassigned, org
        FROM u2
    """)
    # A buyer whose key is the seller's initials, or the reverse ('general electric' -> 'ge'),
    # is the same firm under a short name: alias the short key to the long one. Pairs must
    # cover at least 20 patents, which keeps chance matches of two-letter keys out.
    pairs = con.execute(f"""
        SELECT c.or_key, c.ee_key, any_value({norm('c.or_name')}) AS orn,
               any_value({norm('c.ee_name')}) AS een
        FROM conv c JOIN pdoc p USING (rf_id)
        WHERE c.kind IN ('transfer', 'merger') AND c.or_key <> c.ee_key
        GROUP BY 1, 2 HAVING count(DISTINCT p.patent_id) >= 20
    """).df()
    ini = lambda n: "".join(t[0] for t in n.split() if t) if isinstance(n, str) else ""
    al = {}
    for o, e, orn, een in pairs.itertuples(index=False):
        if len(e) >= 2 and len(orn.split()) >= 2 and ini(orn) == e:
            al[e] = o
        elif len(o) >= 2 and len(een.split()) >= 2 and ini(een) == o:
            al[o] = e
    con.register("al_df", pd.DataFrame({"key": list(al), "alias": list(al.values())}, dtype=str))
    con.execute("CREATE OR REPLACE TABLE alias AS SELECT * FROM al_df")
    print(f"{len(al)} initials aliases, e.g. {list(al.items())[:8]}")
    con.execute("""CREATE OR REPLACE TABLE face AS
                   SELECT f.*, coalesce(a.alias, f.key0) AS holder0
                   FROM face f LEFT JOIN alias a ON a.key = f.key0""")
    con.execute("""
        CREATE OR REPLACE TABLE events AS
        SELECT p.patent_id, c.*, coalesce(a.alias, c.ee_key) AS ee_holder,
               coalesce(a2.alias, c.or_key) AS or_holder
        FROM pdoc p JOIN conv c USING (rf_id)
        LEFT JOIN alias a ON a.key = c.ee_key LEFT JOIN alias a2 ON a2.key = c.or_key
        WHERE c.kind IS NOT NULL
    """)
    con.execute(f"COPY events TO '{w('events.parquet')}' (FORMAT parquet)")

    # holder spells from grant. Ownership events after grant set the holder in date order;
    # an employer event changes the holder only while the patent is still unassigned.
    con.execute("""
        CREATE OR REPLACE TABLE own AS
        SELECT e.patent_id, e.event_dt, e.rf_id, e.kind, e.ee_holder, e.lot_n, e.or_holder
        FROM events e JOIN face f USING (patent_id)
        WHERE e.kind IN ('transfer', 'merger', 'employer') AND e.event_dt > f.grant_date
          AND e.ee_holder IS NOT NULL AND e.ee_holder <> ''
    """)
    con.execute("""
        CREATE OR REPLACE TABLE spells AS
        WITH seq AS (
          SELECT patent_id, grant_date AS start_dt, 'grant' AS kind, holder0 AS holder,
                 NULL::BIGINT AS lot_n, NULL AS rf_id, 0 AS ord FROM face
          WHERE grant_date IS NOT NULL
          UNION ALL
          SELECT o.patent_id, o.event_dt, o.kind,
                 CASE WHEN o.kind = 'employer' AND NOT f.unassigned THEN NULL ELSE o.ee_holder END,
                 o.lot_n, o.rf_id, 1
          FROM own o JOIN face f USING (patent_id)
        ), s AS (
          SELECT * FROM seq WHERE holder IS NOT NULL
        ), ch AS (
          SELECT *, lag(holder) OVER w AS prev_holder
          FROM s WINDOW w AS (PARTITION BY patent_id ORDER BY start_dt, ord, rf_id)
        )
        SELECT patent_id, start_dt, holder, prev_holder, rf_id, lot_n,
               CASE WHEN kind = 'grant' THEN 'grant' WHEN kind = 'transfer' THEN 'sale'
                    ELSE kind END AS kind,
               lead(start_dt) OVER (PARTITION BY patent_id ORDER BY start_dt, ord, rf_id) AS end_dt
        FROM ch WHERE prev_holder IS NULL OR holder <> prev_holder
    """)
    # the lead() above runs before the filter on unchanged holders, so recompute end dates
    con.execute("""
        CREATE OR REPLACE TABLE spells AS
        SELECT * EXCLUDE (end_dt),
               lead(start_dt) OVER (PARTITION BY patent_id ORDER BY start_dt, rf_id NULLS FIRST) AS end_dt,
               row_number() OVER (PARTITION BY patent_id ORDER BY start_dt, rf_id NULLS FIRST) - 1 AS spell
        FROM spells
    """)
    con.execute(f"COPY spells TO '{w('spells.parquet')}' (FORMAT parquet)")

    # pledges: security interests recorded against each patent, ended by a release to the
    # same pledgor if one follows
    con.execute(f"""
        CREATE OR REPLACE TABLE pledges AS
        SELECT patent_id, event_dt AS pledge_dt, or_holder AS pledgor,
               (SELECT min(r.event_dt) FROM events r WHERE r.patent_id = s.patent_id
                  AND r.kind = 'release' AND r.event_dt >= s.event_dt) AS release_dt
        FROM events s WHERE kind = 'security'
    """)
    con.execute(f"COPY pledges TO '{w('pledges.parquet')}' (FORMAT parquet)")

    # holder types by year, from holdings dated before that year:
    #   originated = patents (filed 1990-2014) whose face assignee is the holder, unless the
    #                holder bought the application before grant
    #   acquired   = patents the holder gained by sale or merger
    #   npe        acquired >= 10 from >= 3 sellers, and originated < 10% of originated + acquired
    #   public     university, hospital, foundation, government by name
    #   individual unassigned or individual-owned
    #   defensive  buys to keep patents from assertion (RPX, consortium vehicles); label only
    # labels/holder_labels.csv overrides the rule for the largest acquirers and plaintiffs
    # (labels written by Claude from public knowledge; htype_rule keeps the rule's call)
    con.execute("""
        CREATE OR REPLACE TABLE htype AS
        WITH yrs AS (SELECT range::INT AS yr FROM range(1990, 2027)),
        hs AS (SELECT DISTINCT holder FROM spells WHERE NOT starts_with(holder, 'indiv:')),
        bought AS (SELECT DISTINCT patent_id, ee_holder FROM events
                   WHERE kind IN ('transfer', 'merger')),
        orig AS (SELECT f.holder0 AS holder, year(f.filing_date) AS yr, count(*) AS n FROM face f
                 LEFT JOIN bought b ON b.patent_id = f.patent_id AND b.ee_holder = f.holder0
                 WHERE b.patent_id IS NULL GROUP BY 1, 2),
        acq AS (SELECT holder, year(start_dt) AS yr, count(*) AS n FROM spells
                WHERE kind IN ('sale', 'merger') GROUP BY 1, 2),
        sel AS (SELECT holder, yr, count(*) AS n FROM (
                  SELECT holder, prev_holder, min(year(start_dt)) AS yr FROM spells
                  WHERE kind IN ('sale', 'merger') GROUP BY 1, 2) GROUP BY 1, 2),
        g AS (
          SELECT hs.holder, yrs.yr, coalesce(o.n, 0) AS o_n, coalesce(a.n, 0) AS a_n,
                 coalesce(se.n, 0) AS s_n
          FROM hs CROSS JOIN yrs
          LEFT JOIN orig o ON o.holder = hs.holder AND o.yr = yrs.yr
          LEFT JOIN acq a ON a.holder = hs.holder AND a.yr = yrs.yr
          LEFT JOIN sel se ON se.holder = hs.holder AND se.yr = yrs.yr
        ),
        names AS (SELECT holder0 AS holder, any_value(org) AS name FROM face
                  WHERE org IS NOT NULL GROUP BY 1)
        SELECT g.holder, g.yr,
               coalesce(sum(o_n) OVER w, 0) AS orig_n, coalesce(sum(a_n) OVER w, 0) AS acq_n,
               coalesce(sum(s_n) OVER w, 0) AS sellers_n,
               n.name
        FROM g LEFT JOIN names n USING (holder)
        WINDOW w AS (PARTITION BY g.holder ORDER BY g.yr ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING)
    """)
    labels = pd.read_csv(Path(__file__).parent.parent / "labels" / "holder_labels.csv")
    con.register("lab_df", labels)
    con.execute(f"""
        CREATE OR REPLACE TABLE htype AS
        SELECT *, CASE
            WHEN holder IN (SELECT holder FROM lab_df WHERE label = 'npe') THEN 'npe'
            WHEN holder IN (SELECT holder FROM lab_df WHERE label = 'operating') THEN 'operating'
            WHEN holder IN (SELECT holder FROM lab_df WHERE label = 'public') THEN 'public'
            WHEN holder IN (SELECT holder FROM lab_df WHERE label = 'defensive') THEN 'defensive'
            ELSE CASE
            WHEN regexp_matches(lower(coalesce(name, holder)), '{PUBLIC}') THEN 'public'
            WHEN acq_n >= 10 AND sellers_n >= 3 AND orig_n < 0.1 * (orig_n + acq_n) THEN 'npe'
            ELSE 'operating' END END AS htype,
            CASE
            WHEN regexp_matches(lower(coalesce(name, holder)), '{PUBLIC}') THEN 'public'
            WHEN acq_n >= 10 AND sellers_n >= 3 AND orig_n < 0.1 * (orig_n + acq_n) THEN 'npe'
            ELSE 'operating' END AS htype_rule
        FROM htype WHERE yr >= 1995
    """)
    con.execute(f"COPY htype TO '{w('holder_types.parquet')}' (FORMAT parquet)")
    print(con.execute("""SELECT kind, count(*) n, count(DISTINCT patent_id) patents,
                                median(lot_n) med_lot FROM spells GROUP BY 1""").df().to_string())


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
