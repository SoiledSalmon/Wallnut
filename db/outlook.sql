-- Shared expansion for actuals and projections, including previously created sessions.
ALTER TABLE financial_events ADD COLUMN IF NOT EXISTS merchant text;

CREATE OR REPLACE FUNCTION fn_to_base(p_amount numeric, p_from char(3), p_to char(3), p_on date)
RETURNS numeric LANGUAGE plpgsql STABLE AS $$
DECLARE fx numeric;
BEGIN
  IF p_from = p_to THEN RETURN p_amount; END IF;
  SELECT rate INTO fx FROM exchange_rates
  WHERE from_currency=p_from AND to_currency=p_to AND rate_date<=p_on
  ORDER BY rate_date DESC LIMIT 1;
  IF fx IS NULL THEN RAISE EXCEPTION 'Missing exchange rate for % to % on %',p_from,p_to,p_on; END IF;
  RETURN round(p_amount*fx,2);
END $$;

-- Anchor occurrences to the original day, so February cannot move a March 31 payment.
CREATE OR REPLACE FUNCTION fn_movements(uid int,today date,last_day date)
RETURNS TABLE(event_id int,d date,status varchar,recurrence_interval varchar,category_name varchar,label text,value numeric)
LANGUAGE sql STABLE AS $$
WITH RECURSIVE bounds AS (
  SELECT (date_trunc('month',last_day)+interval '1 month - 1 day')::date AS until
), profile AS (
  SELECT * FROM financial_profiles WHERE user_id=uid
), occurrences AS (
  SELECT e.event_id,e.event_date AS anchor,e.event_date AS d,0 AS n,fn_interval(e.recurrence_interval) AS step,
         e.amount,e.currency,e.status,e.recurrence_interval,c.category_name,coalesce(nullif(f.merchant,''),c.category_name,e.event_type) AS label
  FROM v_effective_events e JOIN financial_events f USING(event_id)
  LEFT JOIN categories c ON c.category_id=e.category_id
  WHERE e.user_id=uid AND e.event_date <= (SELECT until FROM bounds)
  UNION ALL
  SELECT event_id,anchor,(anchor+(n+1)*step)::date,n+1,step,amount,currency,status,recurrence_interval,category_name,label
  FROM occurrences WHERE anchor+(n+1)*step <= (SELECT until FROM bounds)
)
SELECT o.event_id,o.d,o.status,o.recurrence_interval,o.category_name,o.label,
       fn_to_base(o.amount,o.currency,p.currency,least(o.d,today))
FROM occurrences o CROSS JOIN profile p
$$;

CREATE OR REPLACE FUNCTION fn_outlook(uid int, today date, last_day date)
RETURNS TABLE(forecast_date date, net_flow numeric, projected_balance numeric,
 projected_savings numeric, headroom_above_min numeric, month_to_date numeric,
 month_total numeric, month_margin numeric, events jsonb, current_balance numeric)
LANGUAGE sql STABLE AS $$
WITH profile AS (
  SELECT * FROM financial_profiles WHERE user_id=uid
), flows AS MATERIALIZED (
  SELECT * FROM fn_movements(uid,today,last_day)
), daily AS (
  SELECT d,sum(value) AS net,
    jsonb_agg(jsonb_build_object('event_id',event_id,'label',label,'amount',value,'status',status,'recurrence',recurrence_interval,'category',category_name)
              ORDER BY event_id) AS items
  FROM flows GROUP BY d
), days AS (
  SELECT generate_series(date_trunc('month',today)::date,(date_trunc('month',last_day)+interval '1 month - 1 day')::date,interval '1 day')::date AS d
), totals AS (
  SELECT d,coalesce(net,0) AS net,coalesce(items,'[]'::jsonb) AS items,
    coalesce((SELECT sum(value) FROM flows WHERE d<date_trunc('month',today)),0)
      + sum(coalesce(net,0)) OVER (ORDER BY d) AS balance,
    sum(coalesce(net,0)) OVER (PARTITION BY date_trunc('month',d) ORDER BY d) AS progress,
    sum(coalesce(net,0)) OVER (PARTITION BY date_trunc('month',d)) AS monthly
  FROM days LEFT JOIN daily USING(d)
)
SELECT d,net,balance,sum(net) OVER (ORDER BY d),balance-min_balance_threshold,
       progress,monthly,monthly-target_monthly_savings,items,
       coalesce((SELECT sum(value) FROM flows WHERE d<=today AND NOT (status='SCHEDULED' AND value>0 AND d=today)),0)
FROM totals CROSS JOIN profile WHERE d BETWEEN today AND last_day ORDER BY d
$$;

CREATE OR REPLACE FUNCTION fn_month(uid int,today date)
RETURNS TABLE(income numeric, spending numeric, pending numeric, projected_income numeric,
              projected_spending numeric, projected_savings numeric, categories jsonb)
LANGUAGE sql STABLE AS $$
WITH movements AS MATERIALIZED (
  SELECT *,d<=today AND status NOT IN ('SCHEDULED','PENDING') AS actual
  FROM fn_movements(uid,today,today) WHERE d>=date_trunc('month',today)
), amounts AS (
  SELECT coalesce(category_name,'Other') AS category,-sum(value) AS amount
  FROM movements WHERE actual AND value<0 GROUP BY 1
)
SELECT coalesce(sum(value) FILTER (WHERE actual AND value>0),0),
       coalesce(-sum(value) FILTER (WHERE actual AND value<0),0),
       coalesce(-sum(value) FILTER (WHERE status='PENDING' AND value<0),0),
       coalesce(sum(value) FILTER (WHERE value>0),0),coalesce(-sum(value) FILTER (WHERE value<0),0),
       coalesce(sum(value),0),
       coalesce((SELECT jsonb_agg(to_jsonb(a) ORDER BY amount DESC,category) FROM amounts a),'[]')
FROM movements
$$;
