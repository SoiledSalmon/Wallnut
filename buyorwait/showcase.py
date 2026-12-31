"""Visitor-scoped catalog and fixed read-only demonstrations."""
import psycopg


def catalog(conn):
    return conn.execute("""
        SELECT t.relname AS entity,
          (SELECT jsonb_agg(jsonb_build_object('name',a.attname,'type',format_type(a.atttypid,a.atttypmod),
                   'required',a.attnotnull) ORDER BY a.attnum)
           FROM pg_attribute a WHERE a.attrelid=t.oid AND a.attnum>0 AND NOT a.attisdropped) AS fields,
          (SELECT jsonb_agg(jsonb_build_object('kind',c.contype,'rule',pg_get_constraintdef(c.oid),
                   'parent',p.relname,'field',a.attname,'required',a.attnotnull,
                   'unique',EXISTS(SELECT 1 FROM pg_constraint u WHERE u.conrelid=t.oid
                              AND u.contype IN ('p','u') AND u.conkey=c.conkey)) ORDER BY c.conname)
           FROM pg_constraint c LEFT JOIN pg_class p ON p.oid=c.confrelid
           LEFT JOIN pg_attribute a ON a.attrelid=t.oid AND a.attnum=c.conkey[1]
           WHERE c.conrelid=t.oid AND c.contype IN ('p','u','c','f')) AS constraints
        FROM pg_class t WHERE t.relnamespace=current_schema()::regnamespace
        AND t.relkind='r' ORDER BY t.relname
    """).fetchall()


QUERIES = {
    'events': ('Find source records by user and date, including excluded records.',
        """SELECT event_id, event_date, status, amount, currency, source_doc_id
FROM financial_events WHERE user_id = %(user)s
AND event_date BETWEEN %(start)s AND %(end)s AND removed_at IS NULL
ORDER BY event_date, event_id"""),
    'winners': ('Compare each record with the winner in its family and see which records count.',
        """SELECT t.event_id, t.root_id, t.winner_id, t.status, t.source_type,
       t.status_rank, t.source_rank, e.event_id IS NOT NULL AS counted
FROM v_transaction_state t LEFT JOIN v_effective_events e USING(event_id)
WHERE t.user_id = %(user)s ORDER BY t.root_id, t.event_id"""),
    'versions': ('Follow the purchase event through its options, decision versions, forecast and audit.',
        """SELECT r.request_id, r.event_id, d.decision_id, d.chosen_option_id,
       d.affordability_status, a.audit_id,
       ARRAY(SELECT option_id FROM payment_options o WHERE o.event_id=r.event_id ORDER BY option_id) AS options,
       (SELECT count(*) FROM forecast_snapshots f WHERE f.decision_id=d.decision_id) AS days
FROM requests r LEFT JOIN decisions d USING(request_id)
LEFT JOIN audit_records a USING(decision_id)
WHERE r.request_id = %(request)s ORDER BY d.decision_id"""),
    'daily': ('Inspect the saved comparison at its lowest reserve margins. Wait shows the impact of paying in full.',
        """SELECT day->>'forecast_date' AS day, day->>'payment' AS payment,
       day->>'projected_balance' AS balance,
       (day->>'headroom_above_min')::numeric AS margin
FROM decisions d CROSS JOIN LATERAL jsonb_array_elements(d.analysis->'forecast') day
WHERE d.decision_id = %(decision)s ORDER BY margin, day->>'forecast_date'""")
}


def query(conn, name, today, request_id, decision_id):
    if name not in QUERIES:
        raise ValueError('Choose a listed query')
    purpose, sql = QUERIES[name]
    values = dict(user=1, start=today.replace(day=1), end=today, request=request_id, decision=decision_id)
    params = {k:v for k,v in values.items() if f'%({k})s' in sql}
    if None in params.values():
        raise ValueError('Select a saved version first')
    with conn.transaction():
        conn.execute('SET TRANSACTION READ ONLY')
        cur = psycopg.ClientCursor(conn)
        cur.execute('EXPLAIN (ANALYZE, FORMAT JSON) '+sql, params)
        report = cur.fetchone()['QUERY PLAN'][0]
        rows = conn.execute(sql,params).fetchall()
    return dict(purpose=purpose, sql=sql, params=params, rows=rows,
                execution_ms=str(report['Execution Time']), planning_ms=str(report['Planning Time']),
                plan=plan_node(report['Plan']))


def plan_node(node):
    return dict(operation=node['Node Type'], relation=node.get('Relation Name'), index=node.get('Index Name'),
                estimated=node['Plan Rows'], measured=node['Actual Rows'], loops=node['Actual Loops'],
                ms=str(node['Actual Total Time']), children=[plan_node(n) for n in node.get('Plans',[])])
