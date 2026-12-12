"""Simulate a year of Bestcallers ApS operations for AllFun Travels.

All people, bookings and numbers are synthetic. The structure (call mix, queue behaviour,
agent KPIs, booking registration lag, welcome calls, targets) mirrors a real multi-market
holiday-provider contact centre.

Outputs (data/): agents.csv, calls.csv, welcome_calls.csv, bookings_internal.csv,
bookings_external.csv, cases.csv, targets.csv, roster.csv
"""
from __future__ import annotations

import math
from pathlib import Path

import numpy as np
import pandas as pd

RNG = np.random.default_rng(2026)
ROOT = Path(__file__).resolve().parents[1]

START, END = pd.Timestamp("2026-01-05"), pd.Timestamp("2026-11-27")
OPEN_HOURS = list(range(9, 17))                     # 09:00-17:00, Monday-Friday
CALLS_PER_HOUR = 100                                 # average across all markets

TEAMS = {  # market: (share of calls, agents, avg stay value EUR, market conversion effect)
    "Germany": (0.30, 9, 1350, 0.05),
    "Netherlands": (0.24, 7, 1150, 0.00),
    "Belgium": (0.16, 6, 1100, -0.05),
    "France": (0.15, 6, 1250, -0.10),
    "Denmark": (0.15, 6, 1450, 0.10),
}
FIRST = {
    "Germany": ["Lena", "Jonas", "Anna", "Lukas", "Sophie", "Felix", "Marie", "Paul", "Hannah", "Leon", "Mia", "Tim"],
    "Netherlands": ["Sanne", "Daan", "Lotte", "Bram", "Eva", "Thijs", "Femke", "Jesse", "Noor", "Ruben"],
    "Belgium": ["Lien", "Wout", "Charlotte", "Arne", "Elise", "Jules", "Fien", "Lars"],
    "France": ["Camille", "Hugo", "Léa", "Louis", "Chloé", "Théo", "Manon", "Nathan"],
    "Denmark": ["Mette", "Søren", "Freja", "Mads", "Ida", "Kasper", "Sofie", "Emil"],
}
SURN = list("ABCDEFGHJKLMNOPRSTVW")
HOUR_W = np.array([0.85, 1.25, 1.2, 1.0, 0.85, 1.1, 1.0, 0.75])
DOW_W = np.array([1.2, 1.05, 1.0, 0.95, 0.8])
MONTH_W = {1: 1.35, 2: 1.2, 3: 1.05, 4: 1.0, 5: 1.0, 6: 0.95, 7: 0.9, 8: 0.85, 9: 0.9, 10: 0.95, 11: 0.85, 12: 0.8}

CUSTOMER_QUERIES = {"Change of booking": .22, "Payment & invoice": .18, "Check-in & arrival info": .2,
                    "Add extras": .1, "Cancellation": .1, "Complaint": .08, "Park facilities": .12}
OTHER_QUERIES = {"New booking enquiry": .55, "Availability & prices": .2, "Park facilities": .1,
                 "General information": .15}
CASE_CATS = ["Cleanliness", "Billing", "Booking error", "Facilities", "Staff conduct", "Refund"]

ECON = {  # illustrative contract terms, EUR
    "fee_per_inbound_call": 2.40, "fee_per_welcome_call": 1.10, "commission": 0.04,
    "agent_cost_per_hour": 26.0, "tel_in_per_min": 0.021, "tel_out_per_min": 0.035,
}


def make_agents() -> pd.DataFrame:
    rows, i = [], 1
    for team, (_, n, _, _) in TEAMS.items():
        names = RNG.permutation(FIRST[team])
        extra = 2 if team in ("Germany", "Netherlands") else 1          # leavers and replacements
        for k in range(n + extra):
            start = pd.Timestamp("2024-03-01") + pd.Timedelta(days=int(RNG.integers(0, 600)))
            end = pd.NaT
            if k >= n:                                                  # replacement starts mid-year
                start = pd.Timestamp("2026-03-02") + pd.Timedelta(weeks=int(RNG.integers(0, 22)))
            elif k < extra:                                             # someone leaves
                end = pd.Timestamp("2026-02-27") + pd.Timedelta(weeks=int(RNG.integers(0, 22)))
            trend = RNG.choice([0.04, 0.0, -0.035], p=[0.30, 0.50, 0.20])    # logit change per month
            rows.append({
                "agent_id": f"BC{i:03d}", "name": f"{names[k % len(names)]} {RNG.choice(SURN)}.", "team": team,
                "start_date": start.date(), "end_date": None if pd.isna(end) else end.date(),
                "contract": "Part-time" if RNG.random() < 0.15 else "Full-time",
                "skill": RNG.normal(0, 0.22), "trend": trend, "aht_mult": RNG.lognormal(0, 0.15),
                "hold_prop": float(np.clip(RNG.normal(0.22, 0.08), 0.05, 0.5)),
                "fcr_skill": RNG.normal(0, 0.3), "complaint_mult": RNG.lognormal(0, 0.3),
                "log_err": float(np.clip(RNG.normal(0.02, 0.012), 0.002, 0.07)),
            })
            i += 1
    return pd.DataFrame(rows)


def erlang_c(a: float, n: int) -> float:
    """Probability an arriving call waits (Erlang C), a = offered load in Erlangs."""
    if n <= a:
        return 1.0
    s, term = 1.0, 1.0
    for k in range(1, n):
        term *= a / k
        s += term
    term *= a / n
    top = term * n / (n - a)
    return top / (s + top)


def simulate():
    agents = make_agents()
    days = pd.bdate_range(START, END)
    calls, roster = [], []
    for d in days:
        mfac = MONTH_W[d.month] * DOW_W[d.dayofweek]
        on = agents[(pd.to_datetime(agents.start_date) <= d) & (agents.end_date.isna() | (pd.to_datetime(agents.end_date) >= d))]
        for team, (share, _, val, mkt) in TEAMS.items():
            ta = on[on.team == team]
            present = ta[RNG.random(len(ta)) > 0.06]                    # absence / sickness
            for hi, h in enumerate(OPEN_HOURS):
                staff = present[~((present.contract == "Part-time") & (h >= 13))]
                lunch = int(round(len(staff) * 0.35)) if h in (12, 13) else 0
                n_staff = max(1, len(staff) - lunch)
                lam = CALLS_PER_HOUR * share * mfac * HOUR_W[hi] / HOUR_W.mean()
                n = RNG.poisson(lam)
                aht = 420 * staff.aht_mult.mean() if len(staff) else 420
                load = lam * aht / 3600
                pw = erlang_c(load, n_staff)
                roster.append((d.date(), team, h, n_staff, round(lam, 2), round(load, 3)))
                if n == 0:
                    continue
                # each call: wait, abandon, agent, outcome
                mean_wait = aht / max(0.3, n_staff - load)
                waits = np.where(RNG.random(n) < pw, RNG.exponential(min(mean_wait, 1500), n), 0.0)
                patience = RNG.exponential(240, n)
                abandoned = waits > patience
                waits = np.where(abandoned, patience, waits)
                ag = staff.sample(n, replace=True, random_state=int(RNG.integers(1e9))) if len(staff) else None
                ctype = RNG.choice(["Customer", "Family member", "New caller"], n, p=[0.55, 0.15, 0.30])
                for j in range(n):
                    a = ag.iloc[j]
                    is_cust = ctype[j] == "Customer"
                    qmap = CUSTOMER_QUERIES if is_cust else OTHER_QUERIES
                    q = RNG.choice(list(qmap), p=list(qmap.values()))
                    ts = pd.Timestamp(d) + pd.Timedelta(hours=h, seconds=int(RNG.integers(0, 3600)))
                    talk = hold = acw = 0.0
                    sale = False
                    value = 0.0
                    complaint = repeat = False
                    if not abandoned[j]:
                        talk = RNG.lognormal(math.log(300), 0.45) * a.aht_mult * (1.3 if q in ("New booking enquiry", "Change of booking") else 1)
                        hold = RNG.exponential(70) if RNG.random() < a.hold_prop else 0.0
                        acw = RNG.uniform(25, 75)
                        months_in = (ts - pd.Timestamp(a.start_date)).days / 30.4
                        ramp = -1.2 * math.exp(-months_in / 2.5)            # new starters learn
                        mo = (ts - START).days / 30.4
                        if not is_cust and q in ("New booking enquiry", "Availability & prices"):
                            logit = -0.75 + a.skill + mkt + a.trend * mo + ramp - 0.002 * waits[j] - (0.25 if ctype[j] == "Family member" else 0)
                            sale = RNG.random() < 1 / (1 + math.exp(-logit))
                            value = round(val * RNG.lognormal(0, 0.35)) if sale else 0.0
                        p_c = (0.9 if q == "Complaint" else 0.012 * a.complaint_mult) * (1 + waits[j] / 400)
                        complaint = RNG.random() < min(0.95, p_c)
                        p_rep = 0.13 * math.exp(-a.fcr_skill) * (1.6 if q in ("Complaint", "Payment & invoice", "Change of booking") else 1)
                        repeat = is_cust and RNG.random() < min(0.6, p_rep)
                    arr = pd.Timestamp(d) + pd.Timedelta(days=int(RNG.integers(3, 240)))
                    nights = int(RNG.choice([2, 3, 4, 5, 7, 7, 7, 10, 14]))
                    calls.append({
                        "call_id": None, "ts": ts, "team": team, "caller_type": ctype[j], "query": q,
                        "booking_no": f"AF{RNG.integers(10_000_000, 99_999_999)}" if is_cust else None,
                        "first_name": RNG.choice(FIRST[team]),
                        "arrival": arr.date() if is_cust else None,
                        "departure": (arr + pd.Timedelta(days=nights)).date() if is_cust else None,
                        "stay_value": round(val * RNG.lognormal(0, 0.35)) if is_cust else None,
                        "agent_id": None if abandoned[j] else a.agent_id,
                        "wait_s": round(float(waits[j]), 1), "abandoned": bool(abandoned[j]),
                        "talk_s": round(talk, 1), "hold_s": round(hold, 1), "acw_s": round(acw, 1),
                        "sale": bool(sale), "booking_value": value, "complaint": bool(complaint),
                        "repeat_7d": bool(repeat),
                    })
    calls = pd.DataFrame(calls).sort_values("ts").reset_index(drop=True)
    calls["call_id"] = [f"C{i:07d}" for i in range(1, len(calls) + 1)]
    roster = pd.DataFrame(roster, columns=["date", "team", "hour", "agents_available", "expected_calls", "erlangs"])
    return agents, calls, roster


def welcome_calls(agents, roster):
    rows = []
    days = pd.bdate_range(START, END)
    for d in days:
        on = agents[(pd.to_datetime(agents.start_date) <= d) & (agents.end_date.isna() | (pd.to_datetime(agents.end_date) >= d))]
        quiet = MONTH_W[d.month] * DOW_W[d.dayofweek]
        for a in on.itertuples():
            if RNG.random() < 0.08:
                continue
            n = RNG.poisson(max(2, 16 / quiet * (1.0 if a.contract == "Full-time" else 0.55)))
            reached = RNG.binomial(n, 0.62)
            upsell = RNG.binomial(reached, 0.06)
            rows.append({"date": d.date(), "agent_id": a.agent_id, "team": a.team, "attempted": n, "reached": reached,
                         "upsells": upsell, "upsell_value": round(float(upsell * RNG.uniform(60, 140)), 2),
                         "minutes": round(float(reached * RNG.uniform(3, 5) + (n - reached) * 0.6), 1)})
    return pd.DataFrame(rows)


def bookings(calls, agents):
    """Agents log every sale internally; AllFun's system registers it later (or never)."""
    s = calls[calls.sale].copy()
    err = s.agent_id.map(agents.set_index("agent_id").log_err)
    # unique, random-looking references (spaced by 37 with a random offset)
    s["booking_ref"] = [f"AF{20_000_000 + 37 * i + int(o)}" for i, o in enumerate(RNG.integers(0, 37, len(s)))]
    forgot = RNG.random(len(s)) < err                                    # not logged internally
    never = RNG.random(len(s)) < 0.035                                   # never registered externally
    lag = RNG.choice([0, 1, 2, 3, 5, 9, 14], len(s), p=[.52, .28, .08, .05, .04, .02, .01])
    wrong_val = RNG.random(len(s)) < 0.015
    internal = s[~forgot][["booking_ref", "ts", "team", "agent_id", "booking_value"]].rename(columns={"ts": "logged_at"})
    ext = s[~never].copy()
    ext["registered_on"] = (ext.ts.dt.normalize() + pd.to_timedelta(lag[~never], unit="D")).dt.date
    ext["value_registered"] = np.where(wrong_val[~never], (ext.booking_value * RNG.uniform(0.8, 1.2, (~never).sum())).round(), ext.booking_value)
    ext["cancelled_in_14d"] = RNG.random(len(ext)) < 0.06
    external = ext[["booking_ref", "registered_on", "team", "agent_id", "value_registered", "cancelled_in_14d"]]
    return internal, external


def cases(calls):
    c = calls[calls.complaint].copy()
    c["case_id"] = [f"K{i:06d}" for i in range(1, len(c) + 1)]
    c["category"] = RNG.choice(CASE_CATS, len(c), p=[.22, .2, .18, .2, .08, .12])
    days = RNG.lognormal(np.log(5), 0.9, len(c))
    c["opened"] = c.ts.dt.date
    closed = c.ts + pd.to_timedelta(days, unit="D")
    c["closed"] = np.where(closed <= END + pd.Timedelta(days=1), closed.dt.date, None)
    c["severity"] = RNG.choice(["Low", "Medium", "High"], len(c), p=[.5, .38, .12])
    return c[["case_id", "call_id", "opened", "closed", "team", "agent_id", "category", "severity"]]


def targets(calls):
    """Targets as a manager would set them: conversion goal = team's typical rate plus a stretch,
    bookings goal = a forecast of the month that is sometimes generous and sometimes tough."""
    rows = []
    month = calls.ts.dt.to_period("M")
    elig = calls[(calls.caller_type != "Customer") & calls["query"].isin(["New booking enquiry", "Availability & prices"]) & ~calls.abandoned]
    for team in TEAMS:
        g = elig[elig.team == team]
        conv_t = round(float(g.sale.mean()) + 0.01, 2)
        for m, gm in g.groupby(month[g.index]):
            forecast = gm.sale.sum() * RNG.uniform(0.90, 1.12)
            rows.append({"month": str(m), "team": team, "conversion_target": conv_t,
                         "bookings_target": int(round(forecast / 5) * 5)})
    return pd.DataFrame(rows)


def main():
    out = ROOT / "data"
    out.mkdir(exist_ok=True)
    agents, calls, roster = simulate()
    wc = welcome_calls(agents, roster)
    internal, external = bookings(calls, agents)
    cs = cases(calls)
    tg = targets(calls)
    agents.to_csv(out / "agents.csv", index=False)
    calls.to_csv(out / "calls.csv.gz", index=False, compression="gzip")
    wc.to_csv(out / "welcome_calls.csv", index=False)
    internal.to_csv(out / "bookings_internal.csv", index=False)
    external.to_csv(out / "bookings_external.csv", index=False)
    cs.to_csv(out / "cases.csv", index=False)
    tg.to_csv(out / "targets.csv", index=False)
    roster.to_csv(out / "roster.csv", index=False)
    print(f"calls {len(calls):,} | agents {len(agents)} | welcome rows {len(wc):,} | sales {calls.sale.sum():,} | cases {len(cs):,}")


if __name__ == "__main__":
    main()
