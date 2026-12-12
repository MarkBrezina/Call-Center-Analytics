-- Internal booking log vs AllFun's register: matched, late, missing on either side, value mismatches.
CREATE OR REPLACE TABLE recon AS
SELECT coalesce(i.booking_ref, x.booking_ref)            AS booking_ref,
       coalesce(i.team, x.team)                          AS team,
       coalesce(i.agent_id, x.agent_id)                  AS agent_id,
       CAST(i.logged_at AS TIMESTAMP)                    AS logged_at,
       CAST(x.registered_on AS DATE)                     AS registered_on,
       i.booking_value, x.value_registered, x.cancelled_in_14d,
       CASE WHEN i.booking_ref IS NULL THEN 'Missing internally'
            WHEN x.booking_ref IS NULL THEN 'Not registered by AllFun'
            WHEN abs(i.booking_value - x.value_registered) > 1 THEN 'Value mismatch'
            ELSE 'Matched' END                           AS status,
       date_diff('day', CAST(i.logged_at AS DATE), CAST(x.registered_on AS DATE)) AS lag_days,
       strftime(coalesce(CAST(i.logged_at AS DATE), CAST(x.registered_on AS DATE)), '%Y-%m') AS month
FROM internal i FULL OUTER JOIN external x ON i.booking_ref = x.booking_ref;
