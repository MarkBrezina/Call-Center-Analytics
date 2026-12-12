-- Team x month service, sales and economics (contract terms passed in as a one-row table "econ").
CREATE OR REPLACE TABLE team_month AS
WITH q AS (
  SELECT team, strftime(ts, '%Y-%m') AS month,
         count(*)                                                    AS offered,
         sum(CASE WHEN abandoned THEN 1 ELSE 0 END)                  AS abandoned,
         avg(CASE WHEN NOT abandoned THEN wait_s END)                AS asa_s,
         avg(CASE WHEN NOT abandoned AND wait_s <= 20 THEN 1.0 WHEN NOT abandoned THEN 0.0 END) AS sl_20s,
         sum(CASE WHEN NOT abandoned THEN wait_s + talk_s + hold_s ELSE wait_s END) / 60.0 AS line_minutes
  FROM calls GROUP BY ALL
), a AS (
  SELECT team, month, sum(calls) AS handled, sum(eligible) AS eligible, sum(sales) AS sales,
         sum(sales_value) AS sales_value, sum(complaints) AS complaints, sum(customer_calls) AS customer_calls,
         sum(repeats) AS repeats, sum(wc_attempted) AS wc_attempted, sum(wc_reached) AS wc_reached,
         sum(wc_upsells) AS wc_upsells, sum(wc_upsell_value) AS wc_upsell_value, sum(wc_minutes) AS wc_minutes,
         sum(calls * aht_s) / sum(calls) AS aht_s
  FROM agent_month GROUP BY ALL
), h AS (
  SELECT team, strftime(CAST(date AS DATE), '%Y-%m') AS month, sum(agents_available) AS agent_hours
  FROM roster GROUP BY ALL
)
SELECT q.*, a.* EXCLUDE (team, month), h.agent_hours, t.bookings_target, t.conversion_target,
       a.sales / a.eligible                                            AS conversion,
       1 - a.repeats / a.customer_calls                                AS fcr,
       a.handled * e.fee_per_inbound_call + a.wc_reached * e.fee_per_welcome_call
         + (a.sales_value + a.wc_upsell_value) * e.commission          AS revenue,
       q.line_minutes * e.tel_in_per_min + a.wc_minutes * e.tel_out_per_min AS telephony_fees,
       h.agent_hours * e.agent_cost_per_hour                           AS agent_cost
FROM q JOIN a USING (team, month) JOIN h USING (team, month)
LEFT JOIN targets t USING (team, month), econ e
ORDER BY team, month;
