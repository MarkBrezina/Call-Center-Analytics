"""Aggregate the simulated operational data into JSON for the manager dashboards.

    python sim/simulate.py   # generate data/*.csv (deterministic seed)
    python sim/build.py      # SQL models -> site/data/*.json
"""
from __future__ import annotations

import datetime as dt
import json
from pathlib import Path

import duckdb
import numpy as np
import pandas as pd

from simulate import ECON, END, START, TEAMS

ROOT = Path(__file__).resolve().parents[1]
DATA, OUT, SQL = ROOT / "data", ROOT / "site" / "data", ROOT / "sql"


def clean(o):
    if isinstance(o, float):
        return None if (np.isnan(o) or np.isinf(o)) else round(o, 5)
    if isinstance(o, dict):
        return {k: clean(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [clean(v) for v in o]
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return clean(float(o))
    if isinstance(o, (np.bool_,)):
        return bool(o)
    if isinstance(o, (pd.Timestamp, dt.date)):
        return o.isoformat()[:10]
    return o


def dump(name, obj):
    (OUT / name).write_text(json.dumps(clean(obj), separators=(",", ":"), allow_nan=False))


def records(df):
    return [clean(r) for r in df.to_dict(orient="records")]


def trend(g: pd.DataFrame) -> dict:
    """Weighted least-squares slope of monthly conversion (pp per month) with a t-statistic."""
    g = g[g.eligible >= 15]
    if len(g) < 4:
        return {"slope_pp": None, "t": None, "trend": "Too new"}
    x = np.arange(len(g), dtype=float)
    y = (g.sales / g.eligible).values
    w = g.eligible.values.astype(float)
    xm, ym = np.average(x, weights=w), np.average(y, weights=w)
    sxx = np.sum(w * (x - xm) ** 2)
    b = np.sum(w * (x - xm) * (y - ym)) / sxx
    p = np.average(y, weights=w)
    se = np.sqrt(p * (1 - p) / sxx)          # binomial noise around the fitted line
    t = b / se
    label = "Improving" if t > 2 else ("Declining" if t < -2 else "Stable")
    return {"slope_pp": round(100 * b, 3), "t": round(float(t), 2), "trend": label}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect()
    calls = pd.read_csv(DATA / "calls.csv.gz", parse_dates=["ts"])
    agents = pd.read_csv(DATA / "agents.csv")
    for name, df in {"calls": calls, "agents": agents, "welcome": pd.read_csv(DATA / "welcome_calls.csv"),
                     "internal": pd.read_csv(DATA / "bookings_internal.csv"), "external": pd.read_csv(DATA / "bookings_external.csv"),
                     "targets": pd.read_csv(DATA / "targets.csv"), "roster": pd.read_csv(DATA / "roster.csv"),
                     "cases": pd.read_csv(DATA / "cases.csv"), "econ": pd.DataFrame([ECON])}.items():
        con.register(name, df)
    for f in sorted(SQL.glob("*.sql")):
        con.execute(f.read_text())
    am = con.execute("SELECT * FROM agent_month ORDER BY agent_id, month").df()
    tm = con.execute("SELECT * FROM team_month").df()
    recon = con.execute("SELECT * FROM recon").df()

    # ---- agents: whole-period KPIs + trend classification
    tot = am.groupby("agent_id").agg(calls=("calls", "sum"), eligible=("eligible", "sum"), sales=("sales", "sum"),
                                      sales_value=("sales_value", "sum"), complaints=("complaints", "sum"),
                                      customer_calls=("customer_calls", "sum"), repeats=("repeats", "sum"),
                                      wc_attempted=("wc_attempted", "sum"), wc_reached=("wc_reached", "sum"),
                                      wc_upsells=("wc_upsells", "sum"), months=("month", "nunique"))
    tot["aht_s"] = am.groupby("agent_id").apply(lambda g: np.average(g.aht_s, weights=g.calls), include_groups=False)
    tot["hold_rate"] = am.groupby("agent_id").apply(lambda g: np.average(g.hold_rate, weights=g.calls), include_groups=False)
    tot["conversion"] = tot.sales / tot.eligible
    tot["fcr"] = 1 - tot.repeats / tot.customer_calls
    tot["complaint_rate"] = tot.complaints / tot.calls
    tr = pd.DataFrame({a: trend(g) for a, g in am.groupby("agent_id")}).T
    last_m = am.month.max()
    lm = am[am.month == last_m].set_index("agent_id")
    ag = agents.set_index("agent_id")[["name", "team", "start_date", "end_date", "contract"]].join(tot).join(tr)
    ag["last_month_conversion"] = lm.sales / lm.eligible
    ag["last_month_calls"] = lm.calls
    ag["status"] = np.where(ag.end_date.notna(), "Left", "Active")
    ag = ag.reset_index()

    am["conversion"] = am.sales / am.eligible.replace(0, np.nan)
    am["fcr"] = 1 - am.repeats / am.customer_calls.replace(0, np.nan)

    # ---- reconciliation
    rs = recon.groupby(["team", "month", "status"]).size().unstack(fill_value=0).reset_index()
    lag = recon[recon.status.isin(["Matched", "Value mismatch"])].lag_days.clip(lower=0, upper=15).value_counts().sort_index()
    exceptions = recon[recon.status != "Matched"].sort_values("month", ascending=False).head(400)
    late = recon[recon.lag_days > 3]

    # ---- cases
    cases = pd.read_csv(DATA / "cases.csv", parse_dates=["opened", "closed"])
    asof = END + pd.Timedelta(days=1)
    open_ = cases[cases.closed.isna()].copy()
    open_["age_days"] = (asof - open_.opened).dt.days
    cases["month"] = cases.opened.dt.strftime("%Y-%m")
    closed_m = cases.dropna(subset=["closed"]).assign(cm=lambda d: d.closed.dt.strftime("%Y-%m")).groupby(["cm"]).size()
    flow = cases.groupby("month").size().to_frame("opened").join(closed_m.rename("closed")).fillna(0).reset_index()
    cases["days_to_close"] = (cases.closed - cases.opened).dt.days

    # ---- queue: weekday x hour by team (averages per day)
    calls["dow"] = calls.ts.dt.dayofweek
    calls["hour"] = calls.ts.dt.hour
    days_by_dow = calls.groupby("dow").ts.apply(lambda s: s.dt.normalize().nunique())
    qh = calls.groupby(["team", "dow", "hour"]).agg(calls=("call_id", "size"), abandoned=("abandoned", "mean"),
                                                       sl=("wait_s", lambda s: (s <= 20).mean())).reset_index()
    qh["calls_per_hour"] = qh.calls / qh.dow.map(days_by_dow)
    roster = pd.read_csv(DATA / "roster.csv", parse_dates=["date"])
    roster["dow"] = roster.date.dt.dayofweek
    ra = roster.groupby(["team", "dow", "hour"]).agents_available.mean().rename("agents").reset_index()
    qh = qh.merge(ra, on=["team", "dow", "hour"])
    handled = calls[~calls.abandoned]
    aht = (handled.talk_s + handled.hold_s + handled.acw_s).groupby(handled.team).mean()
    patience = 240

    # ---- outputs
    dump("meta.json", {"company": "Bestcallers ApS", "client": "AllFun Travels", "period_start": START, "period_end": END,
                       "built_utc": dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%d %H:%M"), "econ": ECON,
                       "teams": list(TEAMS), "last_month": last_m, "calls": len(calls), "currency": "EUR"})
    dump("agents.json", records(ag))
    dump("agent_month.json", records(am))
    dump("team_month.json", records(tm))
    dump("recon.json", {"by_team_month": records(rs), "lag_hist": {"days": [int(i) for i in lag.index], "n": [int(v) for v in lag.values]},
                        "exceptions": records(exceptions[["booking_ref", "team", "agent_id", "logged_at", "registered_on", "booking_value", "value_registered", "status", "lag_days", "month"]]),
                        "late_share": float(len(late) / max(1, len(recon))), "total": int(len(recon)),
                        "status_counts": recon.status.value_counts().to_dict(),
                        "by_agent": records(recon.groupby("agent_id").status.value_counts().unstack(fill_value=0).reset_index())})
    dump("cases.json", {"open": records(open_[["case_id", "opened", "team", "agent_id", "category", "severity", "age_days"]].sort_values("age_days", ascending=False)),
                        "flow": records(flow), "by_category": records(cases.groupby(["team", "category"]).size().rename("n").reset_index()),
                        "median_days_to_close": float(cases.days_to_close.median()), "total": int(len(cases))})
    dump("queue.json", {"cells": records(qh.drop(columns="calls")), "aht_s": {k: round(float(v), 1) for k, v in aht.items()},
                        "patience_s": patience})
    sample = calls[calls.ts >= calls.ts.max() - pd.Timedelta(days=13)].drop(columns=["dow", "hour"])
    sample.to_csv(OUT / "sample_call_log_last_2_weeks.csv", index=False)
    print(f"built: {len(ag)} agents, {len(tm)} team-months, {len(recon):,} bookings reconciled, {len(open_)} open cases")


if __name__ == "__main__":
    main()
