"""Validation gate and promotion (DFD 3.0, master document section 4.3).

Candidates are untrusted. Only values that pass every check reach PostgreSQL, and
only through parameterised statements.
"""
from __future__ import annotations

import re
from datetime import date, datetime, timedelta, timezone
from decimal import Decimal, InvalidOperation

import psycopg
from bson import ObjectId

from .evidence import SOURCE_TYPE, image_bytes, latest_candidate
from .extract import payment_issue, safe_error

MIN_CONFIDENCE = 0.80
WINDOW_DAYS = 365
EVENT_TYPES = {'INCOME', 'EXPENSE', 'BILL', 'TRANSFER', 'INVESTMENT'}
INTERVALS = {None, 'DAILY', 'WEEKLY', 'MONTHLY', 'QUARTERLY', 'YEARLY'}
SYSTEM_STATUSES = {'PROPOSED', 'DUPLICATE'}  # set by the system, never accepted from evidence
ACTION_STATUS = {'CANCEL': 'CANCELLED', 'DELAY': 'AMENDED', 'AMEND': 'AMENDED', 'FILL_AMOUNT': 'AMENDED', 'CONFIRM': 'CLEARED'}


def _now():
    return datetime.now(timezone.utc)


def _same(a, b) -> bool:
    return bool(a) and bool(b) and a.strip().lower() == b.strip().lower()


def _root(conn, event_id: int) -> int:
    while True:
        parent = conn.execute('SELECT parent_event_id FROM FINANCIAL_EVENTS WHERE event_id=%s', (event_id,)).fetchone()['parent_event_id']
        if parent is None:
            return event_id
        event_id = parent


def resolve_target(conn, user_id, currency, hint):
    if not hint or not hint.get('event_date'):
        return []
    day = date.fromisoformat(hint['event_date'])
    sql = ('SELECT event_id, merchant FROM v_transaction_state WHERE user_id=%s AND winner_id=event_id AND forecast_rule<>%s '
           'AND currency=%s AND event_date BETWEEN %s AND %s')
    params = [user_id, 'EXCLUDE', currency, day - timedelta(days=1), day + timedelta(days=1)]
    if hint.get('amount'):
        sql += ' AND amount=%s'
        params.append(Decimal(hint['amount']))
    return [row['event_id'] for row in conn.execute(sql, params)
            if _same(row['merchant'], hint.get('merchant'))]


def _duplicate(conn, mongo, user_id, amount, currency, day, merchant, source_type):
    rows = conn.execute("""
        SELECT e.event_id, e.source_type, e.merchant FROM v_transaction_state e
        JOIN v_transaction_state w ON w.event_id=e.winner_id
        WHERE e.user_id=%s AND w.forecast_rule<>'EXCLUDE' AND w.amount=%s AND w.currency=%s
          AND w.event_date BETWEEN %s AND %s AND e.merchant=w.merchant
        ORDER BY e.event_id""", (user_id, amount, currency, day - timedelta(days=1), day + timedelta(days=1)))
    matches = [r for r in rows if _same(r['merchant'], merchant)]
    if not matches:
        return None, None
    same = [r for r in matches if r['source_type'] == source_type]
    if same:
        return 'DUPLICATE', _root(conn, same[0]['event_id'])
    return 'RELATED', _root(conn, matches[0]['event_id'])


def validate(conn, mongo, candidate: dict, user_id: int, as_of: date, source_type: str) -> tuple[str, list[str], dict]:
    x, errors = candidate.get('extracted') or {}, []
    profile = conn.execute('SELECT currency, min_balance_threshold FROM FINANCIAL_PROFILES WHERE user_id=%s', (user_id,)).fetchone()
    if not profile:
        return 'REJECTED', ['user has no financial profile'], {}
    # type and format
    try:
        amount = Decimal(str(x.get('amount')))
        if not amount.is_finite() or amount == 0 or amount != amount.quantize(Decimal('0.01')):
            raise InvalidOperation
    except (InvalidOperation, ValueError):
        amount = None
        errors.append('amount must be a non-zero number with at most two decimal places')
    try:
        day = date.fromisoformat(str(x.get('event_date')))
    except ValueError:
        day = None
        errors.append('event_date must be an ISO date (YYYY-MM-DD)')
    currency = x.get('currency')
    base_amount = amount
    if not conn.execute('SELECT 1 FROM CURRENCIES WHERE currency_code=%s', (currency,)).fetchone():
        errors.append(f'unknown currency {currency!r}')
    elif day and currency != profile['currency']:
        on = min(day, as_of)
        rate = conn.execute(
            'SELECT rate FROM EXCHANGE_RATES WHERE from_currency=%s AND to_currency=%s '
            'AND rate_date<=%s ORDER BY rate_date DESC LIMIT 1',
            (currency, profile['currency'], on)).fetchone()
        if not rate:
            errors.append(f'no exchange rate {currency}->{profile["currency"]} on or before {on}')
        elif amount is not None:
            base_amount = amount * rate['rate']
    if x.get('event_type') not in EVENT_TYPES:
        errors.append(f'unknown event_type {x.get("event_type")!r}')
    if x.get('recurrence_interval') not in INTERVALS:
        errors.append(f'unknown recurrence_interval {x.get("recurrence_interval")!r}')
    if amount is not None and x.get('event_type') in ('EXPENSE','BILL'):
        amount = -abs(amount)
    if amount is not None and x.get('event_type') == 'INCOME':
        amount = abs(amount)
    status = x.get('status')
    if candidate.get('action', 'CREATE') == 'CREATE' and (status in SYSTEM_STATUSES or not conn.execute(
            'SELECT 1 FROM EVENT_STATUSES WHERE status=%s', (status,)).fetchone()):
        errors.append(f'status {status!r} not allowed')
    category_id = None
    if x.get('category'):
        row = conn.execute('SELECT category_id FROM CATEGORIES WHERE category_name=%s', (x['category'],)).fetchone()
        if row:
            category_id = row['category_id']
        else:
            errors.append(f'unknown category {x["category"]!r}')
    limit = max(100 * profile['min_balance_threshold'], Decimal('100000'))
    if base_amount is not None and abs(base_amount) > limit:
        errors.append(f'amount out of plausible range (|amount| > {limit} {profile["currency"]})')
    if day and abs((day - as_of).days) > WINDOW_DAYS:
        errors.append(f'event_date out of range (more than {WINDOW_DAYS} days from {as_of})')
    if errors:
        return 'REJECTED', errors, {}
    # ownership, action mapping, duplicates
    action, parent = candidate.get('action', 'CREATE'), None
    if action not in ('CREATE', *ACTION_STATUS):
        return 'REJECTED', [f'unknown action {action!r}'], {}
    if candidate.get('target_event_id') is not None:
        owner = conn.execute('SELECT user_id, currency FROM v_transaction_state WHERE event_id=%s AND winner_id=event_id AND forecast_rule<>%s', (candidate['target_event_id'], 'EXCLUDE')).fetchone()
        if not owner:
            return 'REJECTED', ['target event not found'], {}
        if owner['user_id'] != user_id:
            return 'REJECTED', ['target event belongs to another user'], {}
        if owner['currency'] != currency:
            return 'REJECTED', ['target currency differs'], {}
        parent = candidate['target_event_id']
    elif action != 'CREATE':
        matches = resolve_target(conn, user_id, currency, candidate.get('target_hint'))
        if len(matches) > 1:
            return 'REJECTED', ['multiple matching transactions. Edit the intended record directly.'], {}
        if not matches:
            return 'REJECTED', ['target event not found'], {}
        parent = matches[0]
    if action != 'CREATE':
        status = ACTION_STATUS[action]
    else:
        kind, root = _duplicate(conn, mongo, user_id, amount, currency, day, x.get('merchant'), source_type)
        if kind == 'DUPLICATE':
            status, parent = 'DUPLICATE', root
        elif kind == 'RELATED':
            parent = root
    resolved = {'event_type': x['event_type'], 'category_id': category_id, 'amount': str(amount), 'currency': currency,
                'event_date': day.isoformat(), 'status': status, 'parent_event_id': parent,
                'recurrence_interval': x.get('recurrence_interval')}
    if not 0 <= float(candidate.get('confidence', 0)) <= 1:
        return 'REJECTED', ['Invalid confidence'], {}
    if float(candidate.get('confidence', 0)) < MIN_CONFIDENCE:
        return 'HELD', [f'confidence {candidate.get("confidence")} below {MIN_CONFIDENCE}; needs user confirmation'], resolved
    return 'PASSED', [], resolved


def promote(conn, mongo, candidate_id: ObjectId) -> int:
    c = mongo.candidate_events.find_one({'_id': candidate_id})
    r = c['resolved']
    with conn.transaction():
        conn.execute('INSERT INTO SOURCE_DOCUMENTS (source_doc_id, source_type) VALUES (%s, %s)',
                     (str(c['evidence_id']), c['source_type']))
        event_id = conn.execute(
            'INSERT INTO FINANCIAL_EVENTS (user_id, event_type, category_id, amount, currency, event_date, source_doc_id, '
            'parent_event_id, status, recurrence_interval, merchant) VALUES (%s,%s,%s,%s,%s,%s,%s,%s,%s,%s,%s) RETURNING event_id',
            (c['user_id'], r['event_type'], r['category_id'], Decimal(r['amount']), r['currency'],
             date.fromisoformat(r['event_date']), str(c['evidence_id']), r['parent_event_id'], r['status'],
             r['recurrence_interval'], c['extracted'].get('merchant'))).fetchone()['event_id']
    return finish_confirmation(mongo, c, event_id)


def finish_confirmation(mongo, c, event_id):
    mongo.candidate_events.update_one({'_id': c['_id']}, {'$set': {
        'promoted_event_id': event_id, 'validation.result': 'PASSED'}})
    mongo.raw_evidence.update_one({'_id': c['evidence_id']}, {'$set': {'status': 'PROMOTED'}})
    return event_id


def _result(mongo, evidence_id):
    candidate = latest_candidate(mongo, evidence_id)
    return {'evidence': mongo.raw_evidence.find_one({'_id': evidence_id}), 'candidate': candidate,
            'event_id': (candidate or {}).get('promoted_event_id')}


def _reject(mongo, candidate_id, evidence_id, errors):
    mongo.candidate_events.update_one({'_id': candidate_id}, {'$set': {
        'validation': {'result': 'REJECTED', 'errors': errors, 'checked_at': _now()}}})
    mongo.raw_evidence.update_one({'_id': evidence_id}, {'$set': {'status': 'REJECTED'}})


def process_evidence(conn, mongo, extractor, evidence_id: ObjectId, as_of: date, *, review=False) -> dict:
    # Claim atomically so a double-click or a second request cannot promote twice.
    evidence = mongo.raw_evidence.find_one_and_update({'_id': evidence_id, 'status': 'RECEIVED'},
                                                      {'$set': {'status': 'EXTRACTING'}})
    if evidence is None:
        if not mongo.raw_evidence.find_one({'_id': evidence_id}):
            raise ValueError('evidence not found')
        result = _result(mongo, evidence_id)
        if result['evidence']['status'] in ('EXTRACTING','EXTRACTED'):
            saved = conn.execute('SELECT event_id FROM financial_events WHERE source_doc_id=%s',
                                 (str(evidence_id),)).fetchone()
            if saved and result['candidate']:
                finish_confirmation(mongo,result['candidate'],saved['event_id'])
                return _result(mongo,evidence_id)
            raise ValueError('Processing interrupted. No transaction recorded. Check the inbox before retrying.')
        return result
    try:
        text = (evidence.get('ocr') or {}).get('text') or evidence['raw_text']
        unsafe = review and evidence['kind'] != 'FORM' and re.search(
            r'\b(?:otp|one.time password|ignore (?:all |previous )?(?:previous )?(?:instructions|rules)|mark .*?safe|drop table)\b',
            text, re.I)
        candidate = None if unsafe else extractor.extract(evidence, image_bytes=image_bytes(mongo, evidence))
    except Exception:
        mongo.raw_evidence.update_one({'_id': evidence_id}, {'$set': {'status': 'RECEIVED', 'last_error': 'Extraction unavailable. Retry or enter details manually.'}})
        if review:
            raise RuntimeError('Extraction unavailable') from None
        raise
    if review and not unsafe and not candidate and evidence['kind']=='RECEIPT_IMAGE':
        candidate = {'action':'CREATE', 'extracted':{}, 'confidence':0}
    source_type = SOURCE_TYPE[evidence['kind']]
    doc = {'evidence_id': evidence_id, 'user_id': evidence['user_id'], 'source_type': source_type,
           'promoted_event_id': None, **(candidate or {'action': None, 'target_hint': None, 'target_event_id': None,
                                                       'extracted': {}, 'confidence': 0.0})}
    doc['as_of'] = as_of.isoformat()
    doc['_id'] = mongo.candidate_events.insert_one(doc).inserted_id
    mongo.raw_evidence.update_one({'_id': evidence_id}, {'$set': {'status': 'EXTRACTED'}})
    if candidate is None:
        _reject(mongo, doc['_id'], evidence_id, ['Unsafe instructions or verification code ignored.' if unsafe else payment_issue(text) or 'no financial event found'])
        return _result(mongo, evidence_id)
    try:
        result, errors, resolved = validate(conn, mongo, doc, evidence['user_id'], as_of, source_type)
    except Exception as error:  # malformed untrusted values must end REJECTED, never stuck half-processed
        result, errors, resolved = 'REJECTED', [f'validation failed: {safe_error(error)}'], {}
    finally:
        conn.rollback()  # validation only reads; end its transaction
    if review and candidate and evidence['kind'] != 'FORM' and result == 'REJECTED' and doc.get('action')=='CREATE' and not any(error.startswith('validation failed') for error in errors):
        result = 'HELD'
    if review and result == 'PASSED' and (evidence['kind'] != 'FORM' or resolved.get('parent_event_id')):
        result, errors = 'HELD', ['Review these details before confirming.']
    mongo.candidate_events.update_one({'_id': doc['_id']}, {'$set': {
        'resolved': resolved, 'validation': {'result': result, 'errors': errors, 'checked_at': _now()}}})
    if result == 'REJECTED':
        _reject(mongo, doc['_id'], evidence_id, errors)
    elif result == 'HELD':
        mongo.raw_evidence.update_one({'_id': evidence_id}, {'$set': {'status': 'REVIEW'}})
    elif result == 'PASSED':
        try:
            promote(conn, mongo, doc['_id'])
        except (psycopg.IntegrityError, psycopg.DataError) as error:
            _reject(mongo, doc['_id'], evidence_id, [f'database rejected the record: {safe_error(error)}'])
    return _result(mongo, evidence_id)


def review_candidate(conn, mongo, candidate_id):
    c = mongo.candidate_events.find_one({'_id': candidate_id})
    if not c or c.get('validation',{}).get('result') != 'HELD' or c.get('promoted_event_id'):
        raise ValueError('Only a pending proposal can be reviewed.')
    # Recover a committed financial row if the final evidence update was interrupted.
    existing = conn.execute('SELECT event_id FROM financial_events WHERE source_doc_id=%s',
                            (str(c['evidence_id']),)).fetchone()
    if existing:
        finish_confirmation(mongo, c, existing['event_id'])
        raise ValueError('Already recorded. Refresh to see the saved transaction.')
    return c


def discard(conn, mongo, candidate_id):
    c = review_candidate(conn, mongo, candidate_id)
    mongo.candidate_events.update_one({'_id':candidate_id}, {'$set':{'validation.result':'DISCARDED'}})
    mongo.raw_evidence.update_one({'_id':c['evidence_id']}, {'$set':{'status':'DISCARDED'}})


def confirm_held(conn, mongo, candidate_id, fields=None, match=None, as_of=None):
    c = review_candidate(conn, mongo, candidate_id)
    proposal = c | {'extracted': fields or c['extracted'], 'confidence':1}
    result, errors, resolved = validate(conn, mongo, proposal, c['user_id'],
                                        as_of or date.fromisoformat(c['as_of']), c['source_type'])
    if result != 'PASSED':
        raise ValueError(' '.join(errors))
    if c.get('action') != 'CREATE' and resolved['parent_event_id'] != c['resolved']['parent_event_id']:
        raise ValueError('The matching transaction changed. Review the original record.')
    if c.get('action') == 'CREATE' and resolved['parent_event_id']:
        if match == 'separate':
            resolved.update(status=proposal['extracted']['status'], parent_event_id=None)
        elif match == 'same':
            resolved['status'] = 'DUPLICATE'
        else:
            raise ValueError(f"Possible match with record #{resolved['parent_event_id']}. Choose same or separate.")
    elif match == 'same':
        raise ValueError('Details no longer match. Check the corrected values.')
    changes = {'original':c.get('original',c['extracted']), 'extracted':proposal['extracted'],
               'resolved':resolved, 'validation.confirmed_by_user':True, 'validation.errors':[]}
    mongo.candidate_events.update_one({'_id':candidate_id}, {'$set':changes})
    return promote(conn, mongo, candidate_id)
