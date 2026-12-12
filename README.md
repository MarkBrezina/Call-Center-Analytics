# Call-Center-Analytics

**Live dashboards: [markbrezina.github.io/Call-Center-Analytics](https://markbrezina.github.io/Call-Center-Analytics/)**

Management information for a multi-market holiday contact centre: **Bestcallers ApS** answers the service and sales lines
of **AllFun Travels** for Denmark, Germany, France, Belgium and the Netherlands. I have worked in this kind of operation
directly. The companies, people and data here are simulated, but the mechanics follow the real setup: the call mix, queues,
agent KPIs, booking registration lag, welcome calls, monthly targets and contract economics.

![Overview](docs/screenshots/index.png)

## Problem statements

1. The call centre is paid to answer service and sales calls for a large holiday provider. It has an incentive to raise
   conversion rates and cut call costs.
2. It wants to set its agent roster to balance call fees and queue waiting time against conversion.

## The five manager dashboards

| # | Dashboard | What a manager sees |
| --- | --- | --- |
| 1 | [Agent distribution](https://markbrezina.github.io/Call-Center-Analytics/agents.html) | Agents per team (DK, DE, FR, BE, NL), starters and leavers, and per-agent KPIs: calls, handling time, hold rate, conversion, welcome calls, upsells, first-call resolution and complaints |
| 2 | [Service quality](https://markbrezina.github.io/Call-Center-Analytics/quality.html) | Complaints by category, first-call resolution, open cases by age, conversion, and bookings logged internally vs registered by AllFun Travels (delays, missing and mismatched bookings) |
| 3 | [Conversion history](https://markbrezina.github.io/Call-Center-Analytics/conversion.html) | Each agent's monthly conversion against the team average, with a weighted trend test labelling them improving, stable or declining |
| 4 | [Targets & profitability](https://markbrezina.github.io/Call-Center-Analytics/targets.html) | Monthly booking and conversion goals by team, contract revenue (call fees, welcome-call fees, commission), agent cost, telephony fees and margin |
| 5 | [Roster & queue](https://markbrezina.github.io/Call-Center-Analytics/roster.html) | Calls by weekday and hour against agents on shift, and an Erlang C model of the agents needed for a service-level target and what that target costs |

![Roster and queue](docs/screenshots/roster.png)

## How the data is simulated

`sim/simulate.py` generates eleven months of operations with a fixed random seed:

- **Calls:** about 100 inbound calls an hour, Monday to Friday 09:00–17:00, split across five markets. Volume has
  intraday peaks, a Monday peak and a January booking season.
- **Callers:** existing customers (booking number, first name, arrival and departure dates, stay value and a query),
  family members, and new callers. Family members and new callers asking to book or about prices are the sales
  opportunity, and agents are judged on how many of them they convert.
- **Queue:** waiting probability from Erlang C for the agents actually available each hour (absence, part-time shifts,
  staggered lunch), exponential caller patience, and abandonment.
- **Agents:** each has a latent conversion skill, a monthly trend (improving, stable or declining), a learning curve
  after joining, and their own handling time, hold habit, first-call resolution and complaint tendency. Some leave
  mid-year and replacements start.
- **Back office:** outbound welcome calls with upsells; every sale is logged internally and registered by AllFun
  after a lag, with a few bookings never registered, some missing from the internal log and some with mismatched values.
  Complaint cases open and close over days and weeks.

`sql/` holds the DuckDB models (agent × month KPIs, team × month service and economics, and the booking
reconciliation as a full outer join). `sim/build.py` runs them and writes the JSON the dashboards read.

![Conversion history](docs/screenshots/conversion.png)

## Run locally

```bash
pip install -r requirements.txt
python sim/simulate.py   # writes data/*.csv
python sim/build.py      # writes site/data/*.json
pytest -q
python -m http.server -d site 8000
```

The last two weeks of the simulated call log can be downloaded from the overview page as a CSV.

## Notes

- Contract terms (fees per call, commission, agent cost per hour, telephony rates) are illustrative.
- Erlang C ignores abandonment, so it is a slightly cautious staffing model when queues are long.
- Built with Python, DuckDB SQL and Plotly. Deployed to GitHub Pages by GitHub Actions on every push.

*Portfolio project by [Mark Brezina](https://github.com/MarkBrezina). Bestcallers ApS and AllFun Travels are fictional.*
