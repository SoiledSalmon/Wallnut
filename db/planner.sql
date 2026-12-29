-- Apply after schema.sql and outlook.sql, in the visitor's search_path.
ALTER TABLE requests ADD COLUMN IF NOT EXISTS description text NOT NULL DEFAULT '';
ALTER TABLE decisions ADD COLUMN IF NOT EXISTS analysis jsonb;
ALTER TABLE payment_options ADD COLUMN IF NOT EXISTS illustrative boolean NOT NULL DEFAULT false;

CREATE OR REPLACE FUNCTION fn_forecast_90(p_user int,p_as_of date)
RETURNS TABLE(forecast_date date,net_flow numeric,projected_balance numeric,
              projected_savings numeric,headroom_above_min numeric)
LANGUAGE sql STABLE AS $$
  SELECT forecast_date,net_flow,projected_balance,projected_savings,headroom_above_min
  FROM fn_outlook(p_user,p_as_of,p_as_of+89)
$$;

-- All months and the pre-purchase period must already be solvent.
CREATE OR REPLACE FUNCTION fn_cash(uid int,today date,price numeric,deadline date)
RETURNS TABLE(capacity numeric,earliest_safe_date date,outside_deadline boolean)
LANGUAGE sql STABLE AS $$
 WITH limits AS (
   SELECT forecast_date,least(month_margin,
     min(headroom_above_min) OVER (ORDER BY forecast_date ROWS BETWEEN CURRENT ROW AND UNBOUNDED FOLLOWING),
     CASE WHEN forecast_date=today THEN current_balance-min_balance_threshold END) AS room,
     min(least(month_margin,headroom_above_min,current_balance-min_balance_threshold)) OVER () AS baseline
   FROM fn_outlook(uid,today,today+89) JOIN financial_profiles ON user_id=uid
 ), result AS (
   SELECT greatest(0,max(room) FILTER (WHERE forecast_date=today AND baseline>=0)) AS available,
          min(forecast_date) FILTER (WHERE baseline>=0 AND room>=price) AS first_day
   FROM limits
 )
 SELECT available,first_day,coalesce(first_day>deadline,false) FROM result
$$;

CREATE OR REPLACE FUNCTION fn_payments(price numeric,start_day date,months int,bps int,fee numeric)
RETURNS TABLE(installment_number int,due_date date,installment_amount numeric,interest numeric)
LANGUAGE plpgsql IMMUTABLE AS $$
DECLARE
  n int := greatest(months,1);
  rate numeric := bps/120000.0;
  balance numeric := price;
  regular numeric;
  principal numeric;
BEGIN
  IF months NOT BETWEEN 0 AND 120 OR bps NOT BETWEEN 0 AND 10000 OR fee<0 OR price<=0
     OR price<>round(price,2) OR fee<>round(fee,2) THEN RAISE EXCEPTION 'Invalid repayment terms'; END IF;
  IF price<n*0.01 THEN RETURN; END IF;
  -- Annuity due: first payment now, then monthly interest on the outstanding principal.
  regular := round(CASE WHEN rate=0 THEN price/n
    ELSE price*rate/((1+rate)*(1-power(1+rate,-n))) END,2);
  FOR i IN 1..n LOOP
    installment_number := i;
    due_date := (start_day+(i-1)*interval '1 month')::date;
    interest := CASE WHEN i=1 THEN 0 ELSE round(balance*rate,2) END;
    principal := CASE WHEN i=n THEN balance ELSE
      least(balance-(n-i)*0.01,greatest(0.01,regular-interest)) END;
    installment_amount := round(principal+interest+CASE WHEN i=1 THEN fee ELSE 0 END,2);
    balance := balance-principal;
    RETURN NEXT;
  END LOOP;
END $$;

CREATE OR REPLACE FUNCTION fn_schedule(p_option int,p_amount numeric,p_start date)
RETURNS TABLE(installment_number int,due_date date,installment_amount numeric)
LANGUAGE sql STABLE AS $$
 SELECT s.installment_number,s.due_date,s.installment_amount
 FROM payment_options o CROSS JOIN LATERAL
 fn_payments(p_amount,p_start,o.tenure_months,o.interest_rate_bps,o.processing_fee) s
 WHERE option_id=p_option
$$;

CREATE OR REPLACE FUNCTION fn_capacity(uid int,today date) RETURNS numeric LANGUAGE sql STABLE AS $$
  SELECT capacity FROM fn_cash(uid,today,0,NULL)
$$;

-- Keep real foreign keys for generated options. A supplied equivalent wins a tie.
CREATE OR REPLACE FUNCTION fn_suggest_options(eid int) RETURNS void LANGUAGE sql AS $$
  INSERT INTO payment_options(event_id,plan_type,tenure_months,interest_rate_bps,processing_fee,illustrative)
  VALUES(eid,'EMI',3,1200,199,true),(eid,'BNPL',3,0,0,true)
$$;
SELECT fn_suggest_options(event_id) FROM requests;
CREATE OR REPLACE FUNCTION trg_options() RETURNS trigger LANGUAGE plpgsql AS $$
BEGIN
  PERFORM fn_suggest_options(NEW.event_id);
  RETURN NEW;
END $$;
CREATE OR REPLACE TRIGGER suggest_options AFTER INSERT ON requests FOR EACH ROW EXECUTE FUNCTION trg_options();

CREATE OR REPLACE FUNCTION fn_spending_caps(uid int,today date)
RETURNS TABLE(category_id int,category_name varchar,cap numeric) LANGUAGE sql STABLE AS $$
  SELECT c.category_id,c.category_name,trunc(-sum(m.value)/2,2)
  FROM fn_movements(uid,today,today-1) m JOIN categories c USING(category_name)
  WHERE c.is_discretionary AND m.value<0 AND m.d BETWEEN today-30 AND today-1
  GROUP BY c.category_id
$$;

CREATE OR REPLACE FUNCTION fn_plan(rid int,today date,trial_price numeric DEFAULT NULL,
                         trial_day date DEFAULT NULL,trial_months int DEFAULT NULL)
RETURNS jsonb LANGUAGE plpgsql STABLE AS $$
DECLARE
  r requests%ROWTYPE;
  profile financial_profiles%ROWTYPE;
  price numeric;
  proposed date := coalesce(trial_day,today);
  result jsonb;
  cash_option jsonb;
  gap numeric;
  cuts jsonb := '[]';
  summary text;
BEGIN
  SELECT * INTO r FROM requests WHERE request_id=rid;
  IF NOT FOUND THEN RAISE EXCEPTION 'Request not found'; END IF;
  SELECT * INTO STRICT profile FROM financial_profiles WHERE user_id=r.user_id;
  price := coalesce(trial_price,r.requested_amount);
  IF price<=0 OR price>9999999999.99 OR price<>round(price,2) OR trial_months NOT BETWEEN 1 AND 120
     OR proposed NOT BETWEEN today AND today+89 THEN
    RAISE EXCEPTION 'Use a positive price in cents, 1–120 months and a date in the forecast';
  END IF;
  price := round(price,2);
  WITH terms AS (
    SELECT option_id,plan_type,illustrative,processing_fee,interest_rate_bps,
      CASE WHEN plan_type='FULL' THEN 0 ELSE coalesce(trial_months,tenure_months) END AS tenure_months
    FROM payment_options WHERE event_id=r.event_id AND is_active
  ), options AS MATERIALIZED (
    SELECT DISTINCT ON (plan_type,tenure_months,interest_rate_bps,processing_fee) *,
      greatest(today+89,(proposed+greatest(0,tenure_months-1)*interval '1 month')::date) AS evaluated_until
    FROM terms ORDER BY plan_type,tenure_months,interest_rate_bps,processing_fee,illustrative,option_id
  ), payments AS MATERIALIZED (
    SELECT o.option_id,s.* FROM options o CROSS JOIN LATERAL
      fn_payments(price,proposed,o.tenure_months,o.interest_rate_bps,o.processing_fee) s
  ), costs AS (
    SELECT option_id,sum(installment_amount) AS total,sum(interest) AS interest,
      max(due_date) AS final_date,min(installment_amount) FILTER (WHERE installment_number=1) AS upfront,
      jsonb_agg(to_jsonb(p)-'option_id' ORDER BY installment_number) AS schedule
    FROM payments p GROUP BY option_id
  ), base AS MATERIALIZED (
    SELECT *,date_trunc('month',forecast_date)::date AS month_start
    FROM fn_outlook(r.user_id,today,(SELECT (date_trunc('month',max(evaluated_until)) + interval '1 month - 1 day')::date FROM options))
  ), daily AS (
    SELECT o.option_id,b.*,coalesce(s.installment_amount,0) AS payment
    FROM options o JOIN base b ON b.forecast_date<=o.evaluated_until
    LEFT JOIN payments s ON s.option_id=o.option_id AND s.due_date=b.forecast_date
  ), impact AS (
    SELECT *,sum(payment) OVER (PARTITION BY option_id ORDER BY forecast_date) AS paid,
      sum(payment) OVER (PARTITION BY option_id,month_start ORDER BY forecast_date) AS month_paid,
      sum(payment) OVER (PARTITION BY option_id,month_start) AS monthly_cost
    FROM daily
  ), projected AS MATERIALIZED (
    SELECT *,least(projected_balance,CASE WHEN forecast_date=today THEN current_balance END)-paid AS low,
           month_margin-monthly_cost AS goal_margin
    FROM impact
  ), limits AS (
    SELECT option_id,min(low) AS lowest_balance,min(goal_margin) AS savings_margin,
      greatest(0,-min(headroom_above_min),profile.min_balance_threshold-min(current_balance)) AS existing_floor_gap,
      greatest(0,-min(month_margin)) AS existing_goal_gap
    FROM projected GROUP BY option_id
  ), tightest AS (
    SELECT DISTINCT ON (option_id) option_id,forecast_date AS floor_date,events AS floor_events,
           payment AS floor_payment
    FROM projected ORDER BY option_id,low,forecast_date
  ), goals AS (
    SELECT DISTINCT ON (option_id) option_id,month_start AS goal_month,
      month_total AS savings_before,month_total-monthly_cost AS savings_after
    FROM projected ORDER BY option_id,goal_margin,forecast_date
  ), comparison AS MATERIALIZED (
    SELECT o.*,c.total,c.interest,c.final_date,c.upfront,coalesce(c.schedule,'[]') AS schedule,
      l.lowest_balance-profile.min_balance_threshold AS lowest_margin,
      price AS principal,c.total-price AS extra_cost,l.lowest_balance,l.savings_margin,
      l.existing_floor_gap,l.existing_goal_gap,t.floor_date,t.floor_events,t.floor_payment,
      g.goal_month,g.savings_before,g.savings_after,
      greatest(0,profile.min_balance_threshold-l.lowest_balance) AS floor_shortfall,
      greatest(0,-l.savings_margin) AS goal_shortfall,
      coalesce(proposed>r.target_deadline,false) AS late,
      c.total IS NOT NULL AND l.lowest_balance>=profile.min_balance_threshold AND l.savings_margin>=0
        AND coalesce(proposed<=r.target_deadline,true) AS eligible
    FROM options o JOIN limits l USING(option_id) JOIN tightest t USING(option_id)
      JOIN goals g USING(option_id) LEFT JOIN costs c USING(option_id)
  ), winner AS (
    SELECT * FROM comparison WHERE eligible
    ORDER BY (plan_type='FULL') DESC,total,tenure_months,option_id LIMIT 1
  ), curve AS (
    SELECT forecast_date,events,net_flow AS before_flow,projected_balance AS before_balance,
      projected_savings AS before_savings,month_to_date AS before_month,
      payment,net_flow-payment AS net_flow,projected_balance-paid AS projected_balance,
      projected_savings-paid AS projected_savings,headroom_above_min-paid AS headroom_above_min,
      month_to_date-month_paid AS month_to_date,month_total-monthly_cost AS month_total
    FROM projected WHERE option_id=coalesce((SELECT option_id FROM winner),
      (SELECT min(option_id) FROM options WHERE plan_type='FULL')) AND forecast_date<=today+89
  )
  SELECT to_jsonb(cash) || jsonb_build_object(
    'as_of',today,'proposed_date',proposed,'deadline',r.target_deadline,'price',price,
    'description',r.description,'category_id',r.category_id,'currency',profile.currency,
    'minimum',profile.min_balance_threshold,'goal',profile.target_monthly_savings,
    'current_balance',(SELECT current_balance FROM base LIMIT 1),
    'hypothetical',trial_price IS NOT NULL OR trial_day IS NOT NULL OR trial_months IS NOT NULL,
    'status',CASE WHEN w.option_id IS NULL THEN 'WAIT' WHEN w.plan_type='FULL' THEN 'SAFE_NOW' ELSE 'SPLIT_PLAN' END,
    'winner',to_jsonb(w),'options',(SELECT jsonb_agg(to_jsonb(c) ORDER BY (plan_type='FULL') DESC,total,option_id)
                                   FROM comparison c),
    'forecast',(SELECT jsonb_agg(to_jsonb(f) ORDER BY forecast_date) FROM curve f),
    'later_events',coalesce((SELECT jsonb_agg(jsonb_build_object('date',forecast_date,'events',events)
      ORDER BY forecast_date) FROM base WHERE forecast_date>today+89 AND events<>'[]'), '[]')
  ) INTO result FROM fn_cash(r.user_id,today,price,r.target_deadline) cash LEFT JOIN winner w ON true;
  cash_option := result->'options'->0;
  gap := greatest((cash_option->>'floor_shortfall')::numeric,(cash_option->>'goal_shortfall')::numeric);
  IF result->>'status'='WAIT' AND gap>0 AND NOT (cash_option->>'late')::boolean THEN
    WITH budget AS (
      SELECT *,least(3,ceil(gap/sum(cap) OVER ())) AS periods
      FROM fn_spending_caps(r.user_id,today) WHERE cap>0
    ), changes AS (
      SELECT category_id,category_name,30*periods AS period_days,
        least(cap,greatest(0,gap-coalesce(sum(cap) OVER (ORDER BY category_id
          ROWS BETWEEN UNBOUNDED PRECEDING AND 1 PRECEDING),0))) AS recommended_reduction
      FROM budget
    )
    SELECT coalesce(jsonb_agg(to_jsonb(c) ORDER BY category_id),'[]'),
           greatest(0,gap-coalesce(sum(recommended_reduction*period_days/30),0))
    INTO cuts,gap FROM changes c WHERE recommended_reduction>0;
  END IF;
  summary := CASE result->>'status'
    WHEN 'SAFE_NOW' THEN format('Full payment of %s %s on %s qualifies.',profile.currency,price,proposed)
    WHEN 'SPLIT_PLAN' THEN format('%s costs %s in total, ending %s. Lowest eligible cost, then shortest term.',
      result#>>'{winner,plan_type}',result#>>'{winner,total}',result#>>'{winner,final_date}')
    ELSE 'No option qualifies for this purchase date.' END;
  IF (cash_option->>'floor_shortfall')::numeric>0 THEN
    summary := summary || format(' Cash would fall %s below the reserve on %s.',
      cash_option->>'floor_shortfall',cash_option->>'floor_date');
  END IF;
  IF (cash_option->>'goal_shortfall')::numeric>0 THEN
    summary := summary || format(' Cash would miss the %s savings goal by %s.',
      left(cash_option->>'goal_month',7),cash_option->>'goal_shortfall');
  END IF;
  IF proposed>r.target_deadline THEN
    summary := summary || format(' Purchase date is past the %s acquisition deadline.',r.target_deadline);
  ELSIF (result->>'outside_deadline')::boolean THEN
    summary := summary || format(' Earliest full payment is after the %s acquisition deadline.',r.target_deadline);
  ELSIF r.target_deadline>today+89 AND result->>'earliest_safe_date' IS NULL THEN
    summary := summary || format(' The %s deadline is beyond the full-payment search. Later eligibility is unknown.',r.target_deadline);
  ELSIF r.target_deadline IS NOT NULL AND result->>'earliest_safe_date' IS NULL THEN
    summary := summary || format(' No full payment found by %s within the forecast.',r.target_deadline);
  END IF;
  RETURN result || jsonb_build_object('summary',summary,'suggestions',cuts,'remaining_shortfall',round(gap,2));

END $$;

CREATE OR REPLACE FUNCTION sp_decide(p_request int,p_as_of date DEFAULT current_date) RETURNS int
LANGUAGE plpgsql AS $$
DECLARE
  a jsonb;
  did int;
  previous char(64);
  stamp timestamptz;
BEGIN
  PERFORM 1 FROM requests WHERE request_id=p_request FOR UPDATE;
  a := fn_plan(p_request,p_as_of);
  stamp := clock_timestamp();
  UPDATE decisions SET valid_time_end=stamp WHERE request_id=p_request AND valid_time_end IS NULL;
  INSERT INTO decisions(request_id,chosen_option_id,affordability_status,amount_safe_to_pay,
    earliest_safe_date,min_threshold_applied,decision_summary,valid_time_start,analysis)
  VALUES(p_request,(a#>>'{winner,option_id}')::int,a->>'status',
    CASE WHEN (a->>'deadline')::date<p_as_of THEN 0 ELSE least((a->>'price')::numeric,(a->>'capacity')::numeric) END,
    (a->>'earliest_safe_date')::date,
    (a->>'minimum')::numeric,a->>'summary',stamp,a)
  RETURNING decision_id INTO did;
  INSERT INTO plan_items(decision_id,installment_number,installment_amount,due_date)
    SELECT did,installment_number,installment_amount,due_date
    FROM jsonb_to_recordset(a#>'{winner,schedule}') AS s(installment_number int,installment_amount numeric,due_date date);
  INSERT INTO forecast_snapshots(decision_id,forecast_date,projected_balance,projected_savings)
    SELECT did,forecast_date,
      CASE WHEN a->>'status'='WAIT' THEN before_balance ELSE projected_balance END,
      CASE WHEN a->>'status'='WAIT' THEN before_savings ELSE projected_savings END
    FROM jsonb_to_recordset(a->'forecast') AS f(forecast_date date,before_balance numeric,
      before_savings numeric,projected_balance numeric,projected_savings numeric);
  INSERT INTO spending_changes(decision_id,category_id,recommended_reduction,period_days)
    SELECT did,category_id,recommended_reduction,period_days FROM jsonb_to_recordset(a->'suggestions')
      AS c(category_id int,recommended_reduction numeric,period_days int);
  SELECT current_hash INTO previous FROM audit_records ORDER BY audit_id DESC LIMIT 1;
  INSERT INTO audit_records(decision_id,previous_hash,current_hash) VALUES(did,previous,fn_decision_hash(did,previous));
  UPDATE requests SET status='DECIDED' WHERE request_id=p_request;
  RETURN did;
END $$;
