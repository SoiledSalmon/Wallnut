-- Keep the original evidence links and suppress the entire family on removal.
ALTER TABLE financial_events ADD COLUMN removed_at timestamptz, ADD COLUMN edited_at timestamptz;

CREATE VIEW v_transaction_state AS
WITH RECURSIVE family AS (
  SELECT event_id, event_id AS root_id FROM financial_events
  WHERE parent_event_id IS NULL AND removed_at IS NULL
  UNION ALL
  SELECT e.event_id, f.root_id FROM financial_events e JOIN family f ON e.parent_event_id=f.event_id
  WHERE e.removed_at IS NULL
)
SELECT v.*, e.merchant, e.edited_at, f.root_id, c.category_name,
       first_value(v.event_id) OVER (
         PARTITION BY f.root_id ORDER BY
           CASE WHEN v.status_rank<=3 THEN v.status_rank
                WHEN e.edited_at IS NOT NULL THEN 4 ELSE v.status_rank END,
           v.source_rank, v.event_id DESC) AS winner_id
FROM family f JOIN v_events_full v USING(event_id)
JOIN financial_events e USING(event_id)
LEFT JOIN categories c ON c.category_id=v.category_id;

CREATE OR REPLACE VIEW v_effective_events AS
SELECT event_id,root_id,user_id,event_type,category_id,amount,currency,event_date,
       status,source_type,recurrence_interval
FROM v_transaction_state
WHERE winner_id=event_id AND forecast_rule<>'EXCLUDE'
  AND NOT (forecast_rule='OUTFLOW_ONLY' AND amount>0)
  AND NOT (event_type='INVESTMENT' AND amount>0 AND status<>'CLEARED');

CREATE FUNCTION fn_occurrences(anchor date, frequency varchar, today date)
RETURNS SETOF date LANGUAGE sql STABLE AS $$
  SELECT d FROM (
    SELECT (anchor+n*coalesce(fn_interval(frequency),interval '0'))::date AS d
    FROM generate_series(0,CASE WHEN frequency IS NULL THEN 0 ELSE today+89-anchor END) n
  ) dates WHERE d BETWEEN today AND today+89 ORDER BY d
$$;
