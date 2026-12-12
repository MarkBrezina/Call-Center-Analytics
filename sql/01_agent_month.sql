-- Agent x month KPIs. "Eligible" = new callers and family members asking to book or about prices.
CREATE OR REPLACE TABLE agent_month AS
WITH c AS (
  SELECT *, strftime(ts, '%Y-%m') AS month,
         caller_type <> 'Customer' AND query IN ('New booking enquiry', 'Availability & prices') AS eligible
  FROM calls WHERE NOT abandoned
), w AS (
  SELECT agent_id, strftime(CAST(date AS DATE), '%Y-%m') AS month,
         sum(attempted) AS wc_attempted, sum(reached) AS wc_reached, sum(upsells) AS wc_upsells,
         sum(upsell_value) AS wc_upsell_value, sum(minutes) AS wc_minutes
  FROM welcome GROUP BY ALL
)
SELECT c.agent_id, c.month, any_value(c.team) AS team,
       count(*)                                         AS calls,
       avg(talk_s + hold_s + acw_s)                     AS aht_s,
       avg(CASE WHEN hold_s > 0 THEN 1 ELSE 0 END)      AS hold_rate,
       avg(hold_s)                                      AS avg_hold_s,
       sum(CASE WHEN eligible THEN 1 ELSE 0 END)        AS eligible,
       sum(CASE WHEN sale THEN 1 ELSE 0 END)            AS sales,
       sum(booking_value)                               AS sales_value,
       sum(CASE WHEN complaint THEN 1 ELSE 0 END)       AS complaints,
       sum(CASE WHEN caller_type = 'Customer' THEN 1 ELSE 0 END)              AS customer_calls,
       sum(CASE WHEN caller_type = 'Customer' AND repeat_7d THEN 1 ELSE 0 END) AS repeats,
       any_value(w.wc_attempted) AS wc_attempted, any_value(w.wc_reached) AS wc_reached,
       any_value(w.wc_upsells) AS wc_upsells, any_value(w.wc_upsell_value) AS wc_upsell_value,
       any_value(w.wc_minutes) AS wc_minutes,
       sum(talk_s + hold_s) / 60.0 AS inbound_minutes
FROM c LEFT JOIN w USING (agent_id, month)
GROUP BY c.agent_id, c.month;
