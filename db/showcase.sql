ALTER TABLE audit_records ADD COLUMN demo_original numeric(12,2);

-- Snapshot inputs while the visitor lock still protects the calculation.
CREATE FUNCTION fn_ledger_snapshot(uid int, today date)
RETURNS jsonb LANGUAGE sql STABLE AS $$
WITH opening AS (
  SELECT event_id, sum(value) AS contribution FROM fn_movements(uid,today,today)
  WHERE d<today GROUP BY event_id
), inputs AS (
  SELECT t.event_id,t.source_doc_id,t.merchant,t.event_type,t.amount,t.currency,t.event_date,
         t.category_name,t.status,t.source_type,t.winner_id,t.root_id,t.recurrence_interval,
         t.forecast_rule,t.edited_at,e.event_id IS NOT NULL AS is_effective,
         coalesce(o.contribution,0) AS opening_contribution
  FROM v_transaction_state t LEFT JOIN v_effective_events e USING(event_id)
  LEFT JOIN opening o USING(event_id) WHERE t.user_id=uid
)
SELECT jsonb_build_object('opening',coalesce(sum(opening_contribution),0),
  'events',coalesce(jsonb_agg(to_jsonb(i) ORDER BY event_id),'[]')) FROM inputs i
$$;
