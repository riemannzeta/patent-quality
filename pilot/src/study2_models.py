"""Study 2 pilot: inventor value-added within firm x year, with empirical-Bayes shrinkage,
equal team credit and a pre/post persistence test.

For each outcome y:
  1. Residualize y on firm x filing-year and CPC group x filing-year fixed effects (plus
     examiner fixed effects for prosecution outcomes, since examiners differ in leniency).
  2. Give each application's residual to each of its n inventors with weight 1/n (equal team
     credit). An inventor's raw value-added is the weighted mean residual of their applications.
  3. Shrink toward zero: lambda = tau^2 / (tau^2 + sigma^2 * sum(w^2) / sum(w)^2). tau^2, the
     variance of true inventor effects, comes from the covariance of each inventor's raw
     value-added on odd- and even-numbered applications (split by filing date), so noise
     that is independent across applications drops out.
Persistence: value-added estimated on applications filed 2001-2005 predicts the outcomes of
the same inventors' applications filed 2006-2010 (team mean of members' earlier value-added).
A coefficient near 1 means the earlier estimate forecasts without bias; near 0, no persistence.

Usage: python src/study2_models.py PANEL_PARQUET OUT_DIR
"""

import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pyfixest as pf

PROSECUTION = ["granted", "first_action_allow", "n_rejections"]
OUTCOMES = ["granted", "first_action_allow", "n_rejections", "renew8", "renew12",
            "l_rej_cites", "l_fwd5_exam", "l_fwd5_appl", "l_fwd5_self"]
LABELS = {
    "granted": "granted (pp)", "first_action_allow": "allowed on first action (pp)",
    "n_rejections": "rejections mailed", "renew8": "granted and 8th-year fee paid (pp)",
    "renew12": "granted and 12th-year fee paid (pp)",
    "l_rej_cites": "log(1+ 102/103 rejection citations)",
    "l_fwd5_exam": "log(1+ examiner cites, 5 yr)", "l_fwd5_appl": "log(1+ applicant cites, 5 yr)",
    "l_fwd5_self": "log(1+ self cites, 5 yr)",
}


def load(panel: Path) -> tuple[pd.DataFrame, pd.DataFrame]:
    d = pd.read_parquet(panel)
    team = pd.read_parquet(panel.with_name(panel.stem + "_team.parquet"))
    d = d[~d.expedited & (d.n_inventors > 0)].copy()
    for c in ["granted", "first_action_allow", "renew8", "renew12"]:
        d[c] = d[c].astype("float") * 100
    d.loc[~d.has_action, "first_action_allow"] = np.nan
    for c in ["rej_cites", "fwd5_exam", "fwd5_appl", "fwd5_self"]:
        d[f"l_{c}"] = np.log1p(d[c])
    # firm from recorded assignments (study2_firms.py); unassigned applications treat the
    # lead inventor as their own firm
    firm = pd.read_parquet(panel.parent / "study2_firm.parquet")
    d = d.merge(firm, on="application_id", how="left")
    lead = team.groupby("application_id").inventor_id.min()
    d["firm"] = np.where(d.firm_key.isna(), "none_" + d.application_id.map(lead), d.firm_key)
    d["fy"] = d.firm + "_" + d.filing_year.astype(str)
    d["gy"] = d.cpc_group + "_" + d.filing_year.astype(str)
    d["examiner"] = d.examiner.fillna("unknown")
    d["period"] = np.where(d.filing_year <= 2005, "pre", "post")
    team = team[team.application_id.isin(d.application_id)]
    return d.reset_index(drop=True), team


def residualize(d: pd.DataFrame, y: str) -> pd.Series:
    fe = "fy + gy + examiner" if y in PROSECUTION else "fy + gy"
    s = d[d[y].notna()]
    # keep singletons (their residual is 0, so they add nothing) so rows line up
    m = pf.feols(f"{y} ~ 1 | {fe}", data=s, fixef_rm="none")
    assert len(m.resid()) == len(s)
    r = pd.Series(np.nan, index=d.index)
    r.loc[s.index] = m.resid()
    return r


def value_added(rows: pd.DataFrame) -> pd.DataFrame:
    """rows: inventor_id, r (residual), w (1/n team), order (filing order within inventor)."""
    rows = rows.dropna(subset=["r"])
    g = rows.assign(wr=rows.w * rows.r, w2=rows.w ** 2).groupby("inventor_id")
    va = pd.DataFrame({"raw": g.wr.sum() / g.w.sum(), "sw": g.w.sum(), "sw2": g.w2.sum(),
                       "n_apps": g.size()})
    rows = rows.join(va.raw, on="inventor_id")
    sigma2 = np.average((rows.r - rows.raw) ** 2, weights=rows.w) * len(rows) / max(
        len(rows) - len(va), 1)
    # split-sample signal variance
    half = rows.assign(h=rows.order % 2).groupby(["inventor_id", "h"]).apply(
        lambda x: np.average(x.r, weights=x.w), include_groups=False).unstack()
    half = half.dropna()
    tau2 = max(np.cov(half[0], half[1])[0, 1], 0.0) if len(half) > 50 else np.nan
    noise = sigma2 * va.sw2 / va.sw ** 2
    va["lam"] = tau2 / (tau2 + noise)
    va["eb"] = va.lam * va.raw
    va.attrs.update(tau=np.sqrt(tau2), sigma=np.sqrt(sigma2), n_split=len(half))
    return va


def inventor_rows(d: pd.DataFrame, team: pd.DataFrame, r: pd.Series, mask) -> pd.DataFrame:
    a = d.loc[mask, ["application_id", "filing_date", "n_inventors"]].assign(r=r[mask])
    x = team.merge(a, on="application_id")
    x["w"] = 1.0 / x.n_inventors
    x["order"] = x.groupby("inventor_id").filing_date.rank(method="first").astype(int)
    return x


def main(panel: Path, out: Path) -> None:
    out.mkdir(parents=True, exist_ok=True)
    d, team = load(panel)
    print(f"{len(d):,} applications, {team.inventor_id.nunique():,} inventors, "
          f"granted {d.granted.mean():.1f}%")
    va_rows, pre_va, resid = [], {}, {}
    for y in OUTCOMES:
        r = resid[y] = residualize(d, y)
        full = value_added(inventor_rows(d, team, r, d.index == d.index))
        multi = full[full.n_apps >= 3]
        va_rows.append({"outcome": LABELS[y], "y": y, "mean": d[y].mean(), "sd_y": d[y].std(),
                        "sd_resid": r.std(), "tau_inventor": full.attrs["tau"],
                        "tau_over_sd_resid": full.attrs["tau"] / r.std(),
                        "mean_reliability_3plus": multi.lam.mean(),
                        "sd_eb_3plus": multi.eb.std(), "n_inventors": len(full),
                        "n_inventors_3plus": len(multi), "n_split": full.attrs["n_split"]})
        pre = value_added(inventor_rows(d, team, r, (d.period == "pre").to_numpy()))
        pre_va[y] = pre.eb
    vas = pd.DataFrame(va_rows)
    vas.to_csv(out / "study2_value_added.csv", index=False)

    # persistence: team mean of members' pre-period EB value-added -> post-period outcomes
    post = d[d.period == "post"]
    t = team[team.application_id.isin(post.application_id)]
    pers = []
    for k, eb in pre_va.items():
        z = (eb - eb.mean()) / eb.std()  # one SD of the pre-period inventor estimate
        tm = t.assign(z=t.inventor_id.map(z), raw=t.inventor_id.map(eb)).groupby("application_id")
        team_z = tm.z.mean().rename(f"z_{k}")
        team_raw = tm.raw.mean().rename(f"va_{k}")
        p = post.join(team_z, on="application_id").join(team_raw, on="application_id")
        p = p[p[f"z_{k}"].notna()]
        for y in OUTCOMES:
            fe = "fy + gy + examiner" if y in PROSECUTION else "fy + gy"
            s = p[p[y].notna()]
            m = pf.feols(f"{y} ~ z_{k} | {fe}", data=s, vcov={"CRV1": "firm"})
            tt = m.tidy().loc[f"z_{k}"]
            row = {"pre_measure": k, "post_outcome": y, "beta_per_sd": tt["Estimate"],
                   "ci_low": tt["2.5%"], "ci_high": tt["97.5%"], "n_post_apps": m._N,
                   "post_mean": s[y].mean()}
            if y == k:  # forecast coefficient on the value-added itself (1 = unbiased)
                m2 = pf.feols(f"{y} ~ va_{k} | {fe}", data=s, vcov={"CRV1": "firm"})
                t2 = m2.tidy().loc[f"va_{k}"]
                row.update(forecast_coef=t2["Estimate"], fc_low=t2["2.5%"], fc_high=t2["97.5%"])
            pers.append(row)
    pers = pd.DataFrame(pers)
    pers.to_csv(out / "study2_persistence.csv", index=False)
    pd.set_option("display.width", 220)
    pd.set_option("display.max_rows", 200)
    print(vas.round(3).to_string(index=False))
    print(pers.round(3).to_string(index=False))


if __name__ == "__main__":
    main(Path(sys.argv[1]), Path(sys.argv[2]))
