# Call-Center-Analytics

Problem statement 1.
A call center performing service and sales calls for a large holiday provider, has incentives to increase conversion rates and reduce call costs.

Problem statement 2.
The call center, looking to optimise against fees, queue hold periods and for maximising conversion rates. Is looking to optimise their agent roster.

This is a real example I have worked directly with, but data and mechanisms are simulated. 

Our idea should be like this.
1. We produce a log of the customers calling in, we expect approximately 100 calls per hour, from monday till friday, 9 to 17.
2. Callers can either be existing customers, family members of customers or random callers seeking assistance or a booking.
3. Customers show up with booking numbers, first name, arrival date, departure date, value of stay, and a query for the phone agent to help with
4. random callers and family members show up without bookings and they may be looking to book a stay or ask for assistance on a range of queries.
5. agents are judged on how many of the random callers or family members they get into a booking. 
6. We want to also simulate the agents and the customer calls may not be as important as simulating the agents conversion rates, their number of calls, their hold periods, their number of welcome calls performed and so on.

We know from empirical setups what the genuine setup looks like and so we'd simply want to illustrate a similar setup with random data.

The call center company should be called Bestcallers Aps, the travel company should be called AllFun Travels

For the managers we want 5 small dashboards.
1. Agent distribution, what agents on what teams, Denmark, Germany, France, Belgium, Netherlands, a quick overview of their KPIs
2. Customer complaints, first call resolutions, on-going cases, booking delays and errors(the number of internally registered bookings and the number of externally registered bookings with AllFun Travels), conversion rates
3. Agent conversion overview with history, such that managers can keep track of whether agents are performing better and better or the same as before.
4. Profitability and target dashboard for managers being able to view whether the teams have reached their bookings and conversion rate goals for the month and the total fees paid for calls.
