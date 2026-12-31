"""Service layer: parameterised SQL around the in-database decision engine.

No affordability arithmetic lives here; sp_decide does all of it.
"""
from __future__ import annotations

import json
import time
from datetime import date, datetime, timezone
from decimal import Decimal

import psycopg
from bson import ObjectId

from .evidence import add_evidence
from .extract import RuleExtractor
from .gate import process_evidence, validate


def _rows(conn, sql, params=()):
    return conn.execute(sql, params).fetchall()


def _one(conn, sql, params=()):
    return conn.execute(sql, params).fetchone()


# ---------- users and profiles (DFD 1.0) ----------

def register_user(conn, name, email, currency, min_balance_threshold, target_monthly_savings) -> int:
    with conn.transaction():
        uid = _one(conn, 'INSERT INTO USERS (name, email) VALUES (%s, %s) RETURNING user_id', (name, email))['user_id']
        conn.execute('INSERT INTO FINANCIAL_PROFILES (user_id, currency, min_balance_threshold, target_monthly_savings) '
                     'VALUES (%s, %s, %s, %s)', (uid, currency, min_balance_threshold, target_monthly_savings))
    return uid


def list_users(conn) -> list[dict]:
    rows = _rows(conn, 'SELECT user_id, name, email FROM USERS ORDER BY user_id')
    conn.rollback()
    return rows


def get_profile(conn, user_id) -> dict | None:
    row = _one(conn, 'SELECT u.user_id, u.name, u.email, p.currency, p.min_balance_threshold, p.target_monthly_savings '
                     'FROM USERS u JOIN FINANCIAL_PROFILES p USING (user_id) WHERE u.user_id=%s', (user_id,))
    conn.rollback()
    return row


def update_goals(conn, uid, minimum, savings):
    if not conn.execute('UPDATE financial_profiles SET min_balance_threshold=%s, target_monthly_savings=%s '
                        'WHERE user_id=%s', (minimum, savings, uid)).rowcount:
        raise ValueError('profile not found')
    return get_profile(conn, uid)


def history(conn, uid):
    return _rows(conn, """
        SELECT d.decision_id, d.request_id, d.created_at, d.affordability_status, r.description,
               r.requested_amount, d.analysis#>>'{winner,plan_type}' AS plan_type,
               d.analysis->>'proposed_date' AS purchase_date,
               d.analysis#>>'{winner,lowest_balance}' AS low,
               d.analysis#>>'{winner,upfront}' AS upfront,
               d.analysis#>>'{winner,tenure_months}' AS months,
               d.analysis#>>'{options,0,floor_shortfall}' AS gap,
               row_number() OVER (PARTITION BY d.request_id ORDER BY d.decision_id) AS version
        FROM decisions d JOIN requests r USING(request_id)
        WHERE r.user_id=%s ORDER BY d.decision_id DESC""", (uid,))


def meta(conn, settings) -> dict:
    out = {'as_of': settings.as_of(), 'extractor': settings.extractor if settings.gemini_api_key else 'rules',
           'ai_limit': settings.ai_session_limit, 'daily_limit': settings.ai_daily_limit,
           'mongo_mode': 'server' if settings.mongo_url else 'in-memory',
           'categories': _rows(conn, 'SELECT * FROM CATEGORIES ORDER BY category_id'),
           'currencies': _rows(conn, 'SELECT * FROM CURRENCIES ORDER BY currency_code')}
    conn.rollback()
    return out


# ---------- events ----------

def add_manual_event(conn, mongo, user_id, fields: dict, as_of: date, operation=None) -> dict:
    if fields['event_type'] in ('EXPENSE', 'BILL'):
        fields = fields | {'amount': str(-abs(Decimal(fields['amount'])))}
    raw = json.dumps(fields, default=str)
    # The visitor lock serializes retries, even across web workers.
    prior = mongo.raw_evidence.find_one({'user_id':user_id,'operation':operation}) if operation else None
    if prior and prior['raw_text'] != raw:
        raise ValueError('This submission already has different details.')
    eid = prior['_id'] if prior else add_evidence(
        mongo,user_id,'FORM',raw,datetime.now(timezone.utc),operation=operation)
    return process_evidence(conn, mongo, RuleExtractor(), eid, as_of, review=True)


def list_events(conn, mongo, user_id) -> list[dict]:
    rows = _rows(conn, """
        SELECT v.*, (ee.event_id IS NOT NULL) AS is_effective,
               (v.winner_id=v.event_id AND v.forecast_rule<>'EXCLUDE') AS editable
        FROM v_transaction_state v LEFT JOIN v_effective_events ee USING(event_id)
        WHERE v.user_id=%s ORDER BY v.root_id, v.event_id""", (user_id,))
    conn.rollback()
    docs = {str(d['_id']): d for d in mongo.raw_evidence.find(
        {'_id': {'$in': [ObjectId(r['source_doc_id']) for r in rows]}}, {'kind': 1, 'raw_text': 1, 'status': 1, 'ocr': 1})}
    for r in rows:
        d = docs.get(r['source_doc_id'], {})
        r['evidence'] = {'kind': d.get('kind'), 'raw_text': d.get('raw_text') or (d.get('ocr') or {}).get('text'),
                         'status': d.get('status')}
    return rows


def change_event(conn, mongo, uid, event_id, fields, today, series, separate=False):
    with conn.transaction():
        event = _one(conn, """SELECT * FROM v_transaction_state
                         WHERE user_id=%s AND event_id=%s AND winner_id=event_id AND forecast_rule<>'EXCLUDE'""",
                     (uid,event_id))
        if not event:
            raise ValueError('Active transaction not found')
        if (event['recurrence_interval'] or (fields or {}).get('recurrence_interval')) and not series:
            raise ValueError('Review and confirm the entire series first.')
        if not fields:
            conn.execute("""UPDATE financial_events SET removed_at=now() WHERE event_id IN
              (SELECT event_id FROM v_transaction_state WHERE user_id=%s AND root_id=%s)""",
                         (uid,event['root_id']))
            return
        result, errors, r = validate(conn,mongo,{'extracted':fields,'confidence':1},uid,today,event['source_type'])
        if result != 'PASSED':
            raise ValueError(' '.join(errors))
        if r['parent_event_id'] not in (None,event['root_id']) and not separate:
            raise ValueError(f"Possible match with record #{r['parent_event_id']}. Confirm a separate purchase.")
        conn.execute("""UPDATE financial_events SET event_type=%(event_type)s, category_id=%(category_id)s,
            amount=%(amount)s, currency=%(currency)s, event_date=%(event_date)s, status=%(status)s,
            recurrence_interval=%(recurrence_interval)s, merchant=%(merchant)s, edited_at=now()
            WHERE event_id=%(event_id)s""",r | {'status':fields['status'],'merchant':fields['merchant'],'event_id':event_id})


# ---------- requests and payment options (DFD 5.0, 6.0) ----------

def create_request(conn, mongo, user_id, requested_amount, category_id, target_deadline, description, as_of) -> int:
    form = {'request': description, 'requested_amount': str(requested_amount), 'category_id': category_id,
            'target_deadline': str(target_deadline) if target_deadline else None}
    eid = add_evidence(mongo, user_id, 'FORM', json.dumps(form), datetime.now(timezone.utc), status='EXTRACTED')
    try:
        with conn.transaction():
            conn.execute("INSERT INTO SOURCE_DOCUMENTS (source_doc_id, source_type) VALUES (%s, 'MANUAL')", (str(eid),))
            event_id = _one(conn, "INSERT INTO FINANCIAL_EVENTS (user_id, event_type, category_id, amount, currency, event_date, "
                                  "source_doc_id, status) SELECT %s, 'EXPENSE', %s, %s, currency, %s, %s, 'PROPOSED' "
                                  "FROM FINANCIAL_PROFILES WHERE user_id=%s RETURNING event_id",
                            (user_id, category_id, -Decimal(requested_amount), as_of, str(eid), user_id))
            if event_id is None:
                raise ValueError('user has no financial profile')
            event_id = event_id['event_id']
            conn.execute("INSERT INTO PAYMENT_OPTIONS (event_id, plan_type) VALUES (%s, 'FULL')", (event_id,))
            rid = _one(conn, 'INSERT INTO REQUESTS (user_id, event_id, requested_amount, category_id, target_deadline, description) '
                             'VALUES (%s, %s, %s, %s, %s, %s) RETURNING request_id',
                       (user_id, event_id, requested_amount, category_id, target_deadline, description))['request_id']
    except Exception:
        mongo.raw_evidence.update_one({'_id': eid}, {'$set': {'status': 'REJECTED'}})
        raise
    mongo.raw_evidence.update_one({'_id': eid}, {'$set': {'status': 'PROMOTED'}})
    return rid


def add_payment_option(conn, request_id, plan_type, tenure_months, interest_rate_bps, processing_fee) -> int:
    with conn.transaction():
        row = _one(conn, 'INSERT INTO PAYMENT_OPTIONS (event_id, plan_type, tenure_months, interest_rate_bps, processing_fee) '
                         'SELECT event_id, %s, %s, %s, %s FROM REQUESTS WHERE request_id=%s RETURNING option_id',
                   (plan_type, tenure_months, interest_rate_bps, processing_fee, request_id))
        if row is None:
            raise ValueError('request not found')
    return row['option_id']


def list_requests(conn, user_id) -> list[dict]:
    rows = _rows(conn, """
        SELECT r.*, c.category_name, d.decision_id AS current_decision_id, d.affordability_status,
            (SELECT coalesce(jsonb_agg(to_jsonb(terms) ORDER BY option_id),'[]') FROM (
              SELECT DISTINCT ON (plan_type, tenure_months, interest_rate_bps, processing_fee) o.*
              FROM payment_options o WHERE o.event_id=r.event_id AND is_active
              ORDER BY plan_type, tenure_months, interest_rate_bps, processing_fee, illustrative, option_id
            ) terms) AS options
        FROM REQUESTS r JOIN CATEGORIES c USING (category_id)
        LEFT JOIN DECISIONS d ON d.request_id = r.request_id AND d.valid_time_end IS NULL
        WHERE r.user_id=%s ORDER BY r.request_id""", (user_id,))
    conn.rollback()
    return rows


def list_options(conn, request_id) -> list[dict]:
    rows = _rows(conn, """
        SELECT * FROM (
          SELECT DISTINCT ON (plan_type, tenure_months, interest_rate_bps, processing_fee) o.*
          FROM payment_options o JOIN requests r USING(event_id) WHERE r.request_id=%s AND is_active
          ORDER BY plan_type, tenure_months, interest_rate_bps, processing_fee, illustrative, option_id
        ) terms ORDER BY option_id""", (request_id,))
    conn.rollback()
    return rows


# ---------- decisions (DFD 7.0) ----------

def outlook(conn, uid, as_of):
    days = _rows(conn, 'SELECT * FROM fn_outlook(%s,%s,%s+89)', (uid, as_of, as_of))
    if not days:
        raise ValueError('profile not found')
    capacity = _one(conn, 'SELECT fn_capacity(%s,%s) AS amount', (uid, as_of))['amount']
    month = _one(conn, 'SELECT * FROM fn_month(%s,%s)', (uid, as_of))
    return {'month': month, 'capacity': capacity, 'current_balance': days[0]['current_balance'], 'days': days}


def preview(conn, request_id, as_of, price, proposed_date, tenure_months):
    row = _one(conn, 'SELECT fn_plan(%s,%s,%s,%s,%s) AS analysis',
               (request_id, as_of, price, proposed_date, tenure_months))
    return row['analysis']


def decide(conn, request_id, as_of: date) -> dict:
    start = time.perf_counter()
    # Check inside the transaction: a read before it would make conn.transaction() a savepoint that never commits.
    with conn.transaction():
        if not _one(conn, 'SELECT 1 FROM REQUESTS WHERE request_id=%s', (request_id,)):
            raise ValueError('request not found')
        decision_id = _one(conn, 'SELECT sp_decide(%s, %s) AS d', (request_id, as_of))['d']
        conn.execute("""UPDATE decisions d SET analysis=d.analysis ||
                     jsonb_build_object('ledger',fn_ledger_snapshot(r.user_id,%s))
                     FROM requests r WHERE r.request_id=d.request_id AND d.decision_id=%s""",
                     (as_of,decision_id))
    elapsed = (time.perf_counter() - start) * 1000
    return get_decision(conn, decision_id) | {'elapsed_ms': round(elapsed, 2)}


def get_decision(conn, decision_id) -> dict:
    d = _one(conn, 'SELECT d.*, r.requested_amount, r.user_id FROM DECISIONS d JOIN REQUESTS r USING (request_id) '
                   'WHERE decision_id=%s', (decision_id,))
    if d is None:
        conn.rollback()
        raise ValueError('decision not found')
    out = {'decision': d,
           'option': _one(conn, 'SELECT * FROM PAYMENT_OPTIONS WHERE option_id=%s', (d['chosen_option_id'],)),
           'plan_items': _rows(conn, 'SELECT * FROM PLAN_ITEMS WHERE decision_id=%s ORDER BY installment_number', (decision_id,)),
           'forecast': _rows(conn, 'SELECT forecast_date, projected_balance, projected_savings, headroom_above_min '
                                   'FROM V_FORECAST_HEADROOM WHERE decision_id=%s ORDER BY forecast_date', (decision_id,)),
           'spending_changes': _rows(conn, 'SELECT s.*, c.category_name FROM SPENDING_CHANGES s JOIN CATEGORIES c '
                                           'USING (category_id) WHERE decision_id=%s ORDER BY category_id', (decision_id,)),
           'audit': _one(conn, 'SELECT * FROM AUDIT_RECORDS WHERE decision_id=%s', (decision_id,))}
    conn.rollback()
    return out


def list_versions(conn, request_id) -> list[dict]:
    rows = _rows(conn, 'SELECT decision_id, affordability_status, valid_time_start, valid_time_end, created_at, '
                       '(valid_time_end IS NULL) AS is_current FROM DECISIONS WHERE request_id=%s ORDER BY decision_id',
                 (request_id,))
    conn.rollback()
    return rows


# ---------- audit (DFD 7.8, 8.0) ----------

def audit_chain(conn) -> list[dict]:
    rows = _rows(conn, """SELECT a.*,d.request_id,d.amount_safe_to_pay,d.valid_time_start,d.valid_time_end,
                 row_number() OVER (PARTITION BY d.request_id ORDER BY a.audit_id) AS version
                 FROM audit_records a JOIN decisions d USING(decision_id) ORDER BY audit_id""")
    return rows


def verify_chain(conn) -> dict:
    with conn.transaction():
        n = _one(conn, 'SELECT sp_verify_audit_chain() AS n')['n']
    return {'tampered': n, 'records': audit_chain(conn)}


def tamper_decision(conn, decision_id) -> None:
    """Demo only: edit a sealed decision directly, as run_tests.sql does, so verify can catch it."""
    with conn.transaction():
        row = _one(conn, """UPDATE audit_records a SET demo_original=d.amount_safe_to_pay
                          FROM decisions d WHERE a.decision_id=d.decision_id AND a.decision_id=%s
                          AND a.demo_original IS NULL RETURNING a.decision_id""", (decision_id,))
        if not row:
            raise ValueError('Decision not found or already edited')
        conn.execute("""UPDATE decisions SET amount_safe_to_pay=CASE WHEN amount_safe_to_pay=1 THEN 0 ELSE 1 END
                        WHERE decision_id=%s""", (decision_id,))


def restore_decision(conn, decision_id):
    with conn.transaction():
        row = conn.execute("""UPDATE decisions d SET amount_safe_to_pay=a.demo_original FROM audit_records a
                           WHERE d.decision_id=a.decision_id AND a.demo_original IS NOT NULL
                           AND d.decision_id=%s""", (decision_id,))
        if not row.rowcount:
            raise ValueError('No integrity test change to restore')
        conn.execute('UPDATE audit_records SET demo_original=NULL,tamper_flag=false WHERE decision_id=%s',
                     (decision_id,))
        return verify_chain(conn)


# ---------- NFR1: index use ----------

def explain_events(conn, user_id, start: date, end: date) -> list[str]:
    # EXPLAIN cannot take server-side parameters; ClientCursor binds them safely on the client.
    with conn.transaction():
        cur = psycopg.ClientCursor(conn)
        cur.execute('SET LOCAL enable_seqscan = off')
        cur.execute('EXPLAIN SELECT * FROM FINANCIAL_EVENTS WHERE user_id = %s AND event_date BETWEEN %s AND %s',
                    (user_id, start, end))
        return [r['QUERY PLAN'] for r in cur.fetchall()]
