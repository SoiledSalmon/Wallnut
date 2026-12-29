"""Phase 2 contracts on the original relational fixture."""
from datetime import date
from decimal import Decimal
import json

import psycopg
import pytest

from buyorwait.db import ROOT, run_sql_file


@pytest.fixture
def db(pg):
    run_sql_file(pg, ROOT / 'db/test_data.sql')
    return pg


def plan(db, request=2, price=None, day=None, months=None):
    return json.loads(db.execute(
        "SELECT fn_plan(%s,'2026-11-20',%s,%s,%s)::text AS result",
        (request, price, day, months)).fetchone()['result'], parse_float=Decimal)


def test_reference_contract(db):
    row = db.execute("SELECT * FROM fn_outlook(1,'2026-11-20','2026-11-20')").fetchone()
    assert row['projected_balance'] == 33510
    assert row['month_to_date'] == -26490
    assert row['month_total'] == 30010
    assert row['month_margin'] == 25010
    assert row['projected_savings'] == 0


def test_capacity_and_rates(db):
    def capacity():
        return db.execute("SELECT fn_capacity(1,'2026-11-20') AS n").fetchone()['n']
    assert capacity() == 20010
    db.execute('UPDATE financial_profiles SET target_monthly_savings=20000')
    assert capacity() == 10010
    db.execute('UPDATE financial_profiles SET target_monthly_savings=31000')
    assert capacity() == 0
    db.execute('DELETE FROM exchange_rates')
    with pytest.raises(psycopg.errors.RaiseException, match='exchange rate'):
        capacity()


def test_calendar_and_cumulative_savings(db):
    db.execute("UPDATE financial_events SET event_date='2026-10-31' WHERE event_id=11")
    rows = db.execute("SELECT * FROM fn_outlook(1,'2026-11-20','2027-03-31')").fetchall()
    assert rows[0]['projected_balance'] == 93510
    assert [r['forecast_date'].day for r in rows if r['net_flow'] == 60000] == [30, 31, 31, 28, 31]
    assert rows[-1]['projected_savings'] == sum(r['net_flow'] for r in rows)
    assert rows[-1]['month_to_date'] == 40000


def test_goals_deadlines_and_floor(db):
    a = plan(db)
    assert a['earliest_safe_date'] is None
    assert a['capacity'] == 20010
    assert a['options'][0]['floor_date'] == '2026-11-28'
    assert a['options'][0]['floor_shortfall'] == 24990
    assert a['options'][0]['goal_shortfall'] == 19990
    assert a['options'][0]['goal_month'] == '2026-11-01'
    db.execute("UPDATE requests SET target_deadline='2026-11-30'")
    b = plan(db, price=30000)
    assert b['earliest_safe_date'] == '2026-12-01' and b['outside_deadline']
    assert b['status'] == 'SPLIT_PLAN'
    assert plan(db, price=30000, day='2026-12-01')['status'] == 'WAIT'
    db.execute('UPDATE financial_profiles SET min_balance_threshold=31000')
    c = plan(db, price=500)
    assert c['status'] == 'WAIT' and c['capacity'] == 0
    assert c['options'][0]['existing_floor_gap'] == 990
    assert c['options'][0]['floor_shortfall'] == 1490
    assert c['earliest_safe_date'] is None


def test_goal_only_failure(db):
    db.execute('UPDATE financial_profiles SET target_monthly_savings=28000')
    a = plan(db, price=5000)
    assert a['capacity'] == 2010
    assert a['options'][0]['floor_shortfall'] == 0
    assert a['options'][0]['goal_shortfall'] == 2990
    assert not a['options'][0]['eligible']
    db.execute('UPDATE financial_profiles SET target_monthly_savings=31000')
    assert plan(db, price=100)['status'] == 'WAIT'

def test_cash_search(db):
    def dates():
        return db.execute("SELECT * FROM fn_cash(1,'2026-11-20',30000,'2026-11-30')").fetchone()
    assert dates() == dict(capacity=20010, earliest_safe_date=date(2026, 12, 1), outside_deadline=True)
    db.execute('UPDATE financial_profiles SET min_balance_threshold=31000')
    assert dates()['earliest_safe_date'] is None


def test_advance_emi_and_rounding(db):
    def payments(amount, months, rate, fee):
        return db.execute("SELECT * FROM fn_payments(%s,'2027-01-31',%s,%s,%s)",
                          (amount, months, rate, fee)).fetchall()
    rows = payments(1000, 3, 0, 10)
    assert [r['installment_amount'] for r in rows] == list(map(Decimal, ['343.33','333.33','333.34']))
    assert [r['due_date'].day for r in rows] == [31, 28, 31]
    rows = payments(2010, 2, 1200, 5)
    assert [r['installment_amount'] for r in rows] == [1015, 1010]
    assert [r['interest'] for r in rows] == [0, 10]
    for amount, months, rate in [(45000, 3, 1200), (12345, 120, 1450), (10, 120, 0), (1000, 1, 10000)]:
        rows = payments(amount, months, rate, 199)
        assert len(rows) == months
        assert min(r['installment_amount'] for r in rows) > 0
        assert sum(r['installment_amount'] - r['interest'] for r in rows) == amount + 199


def test_complete_commitment(db):
    # Four payments vs three. Only March has insufficient savings.
    db.execute("INSERT INTO payment_options(event_id,plan_type,tenure_months) VALUES(19,'BNPL',4)")
    db.execute("""INSERT INTO financial_events(user_id,event_type,amount,currency,event_date,source_doc_id,status)
                  SELECT 1,'BILL',-30000,'INR','2027-03-15',source_doc_id,'SCHEDULED' FROM financial_events LIMIT 1""")
    p = plan(db, price=40000, day='2026-12-20')
    long = next(o for o in p['options'] if o['tenure_months'] == 4)
    assert long['final_date'] == '2027-03-20' and not long['eligible']
    assert long['goal_shortfall'] == 5000 and long['goal_month'] == '2027-03-01'
    assert long['floor_shortfall'] == 0
    assert p['winner']['tenure_months'] == 3
    assert len(p['forecast']) == 90


def test_fees_and_unsafe_alternative(db):
    a = plan(db)
    assert a['winner']['plan_type'] == 'BNPL' and a['winner']['illustrative']
    assert a['winner']['total'] == 45000
    assert a['winner']['final_date'] == '2027-01-20'
    db.execute("UPDATE payment_options SET processing_fee=2000 WHERE plan_type='BNPL'")
    db.execute("INSERT INTO payment_options(event_id,plan_type,tenure_months) VALUES (19,'BNPL',2)")
    b = plan(db)
    assert b['winner']['plan_type'] == 'EMI'
    assert b['winner']['tenure_months'] == 3
    for o in b['options']:
        assert sum(s['installment_amount'] for s in o['schedule']) == o['total']
        assert o['extra_cost'] == o['interest'] + o['processing_fee']
        assert o['total'] == o['principal'] + o['extra_cost']
    assert any(not o['eligible'] and o['total'] < b['winner']['total'] for o in b['options'])


def test_preview_is_read_only(db):
    before = plan(db)
    db.execute('BEGIN READ ONLY')
    try:
        p = plan(db, price=42000, day='2026-12-20', months=5)
    finally:
        db.execute('ROLLBACK')
    assert p['hypothetical'] and p['winner']['tenure_months'] == 5
    assert p['forecast'][29]['payment'] == 0
    assert p['forecast'][30]['payment'] == 8400
    assert p['forecast'][30]['before_balance'] - p['forecast'][30]['projected_balance'] == 8400
    assert p['forecast'][30]['before_savings'] - p['forecast'][30]['projected_savings'] == 8400
    assert plan(db) == before
    assert db.execute("SELECT count(*) AS n FROM decisions").fetchone()['n'] == 0


def test_persisted_comparisons_and_suggestions(db):
    db.execute("SELECT sp_decide(3,'2026-11-20')")
    row = db.execute("SELECT analysis::text AS data FROM decisions").fetchone()
    saved = json.loads(row['data'])
    assert saved['remaining_shortfall'] == 54390
    assert saved['options'][0]['floor_events'][0]['event_id'] == 16
    assert saved['winner'] is None
    assert len(saved['forecast']) == 90
    db.execute("UPDATE financial_events SET amount=-9000 WHERE event_id=16")
    db.execute("SELECT sp_decide(3,'2026-11-20')")
    assert db.execute("SELECT analysis::text AS data FROM decisions WHERE decision_id=1").fetchone() == row
    assert db.execute("SELECT count(*) AS n FROM decisions").fetchone()['n'] == 2
    assert db.execute("SELECT sp_verify_audit_chain() AS n").fetchone()['n'] == 0


def test_deadline_never_moves_a_payment(db):
    db.execute("UPDATE requests SET target_deadline='2026-11-19'")
    p = plan(db, 1)
    assert p['outside_deadline'] and p['status'] == 'WAIT'
    assert p['earliest_safe_date'] == '2026-11-20'
    assert p['suggestions'] == []
    assert 'deadline' in p['summary'].lower()
    with pytest.raises(psycopg.errors.RaiseException):
        plan(db, day='2027-02-18')


def test_same_visible_payments_different_final_commitments(db):
    # Starting Feb 2, both options have the same upfront amount. Only one
    # includes a May payment and the obligation on May 2.
    db.execute("UPDATE requests SET target_deadline=NULL")
    db.execute("INSERT INTO payment_options(event_id,plan_type,tenure_months) VALUES(19,'BNPL',2)")
    db.execute("""INSERT INTO financial_events(user_id,event_type,amount,currency,event_date,source_doc_id,status)
                  SELECT 1,'BILL',-34000,'INR','2027-05-02',source_doc_id,'SCHEDULED' FROM financial_events LIMIT 1""")
    db.execute("INSERT INTO payment_options(event_id,plan_type,tenure_months,processing_fee) VALUES(19,'BNPL',4,2500)")
    p = plan(db, price=10000, day='2027-02-02')
    two, four = [next(o for o in p['options'] if o['plan_type']=='BNPL' and o['tenure_months']==n)
                 for n in (2,4)]
    assert two['upfront'] == four['upfront'] == 5000
    assert two['eligible'] and not four['eligible']
    assert four['goal_shortfall'] == 1500 and four['goal_month'] == '2027-05-01'
    assert four['final_date'] == '2027-05-02'
    assert any(e['date'] == '2027-05-02' for e in p['later_events'])


def test_current_balance_is_not_scheduled_cash(db):
    db.execute("UPDATE financial_events SET event_date='2026-11-20' WHERE event_id=11")
    db.execute("UPDATE financial_profiles SET min_balance_threshold=35000")
    p = plan(db, price=10)
    assert p['current_balance'] == 33510 and p['forecast'][0]['before_balance'] == 93510
    assert p['capacity'] == 0 and p['earliest_safe_date'] is None
    assert p['options'][0]['existing_floor_gap'] == 1490


def test_exact_deadline_and_cash_priority(db):
    db.execute("UPDATE requests SET target_deadline='2026-11-20'")
    p = plan(db, price=20010)
    assert p['status'] == 'SAFE_NOW' and p['winner']['plan_type'] == 'FULL'
    assert p['earliest_safe_date'] == '2026-11-20' and not p['outside_deadline']
    assert p['winner']['lowest_margin'] == 0
    p = plan(db, price='20010.01')
    assert p['status'] == 'SPLIT_PLAN' and p['outside_deadline']
    assert p['winner']['final_date'] > p['deadline']


def test_reduction_caps_and_small_purchases(db):
    p = plan(db, price=Decimal('0.01'))
    assert p['winner']['total'] == Decimal('0.01')
    assert all(not o['eligible'] for o in p['options'] if o['tenure_months'])
    p = plan(db, 3, price=62000)
    assert p['status'] == 'WAIT'
    assert p['remaining_shortfall'] == 26390
    assert [c['period_days'] for c in p['suggestions']] == [90,90]

def test_upgrade_preserves_legacy_history_and_new_120_month_plan(db):
    from buyorwait.db import OUTLOOK, PLANNER, SCHEMA

    db.execute('CREATE SCHEMA legacy')
    db.execute('SET search_path TO legacy')
    run_sql_file(db, SCHEMA)
    db.execute('DROP TABLE pg_temp.d, pg_temp.doc')
    run_sql_file(db, ROOT / 'db/test_data.sql')
    db.execute("SELECT sp_decide(2,'2026-11-20')")
    original = db.execute('SELECT * FROM forecast_snapshots ORDER BY snapshot_id').fetchall()
    run_sql_file(db, OUTLOOK)
    run_sql_file(db, PLANNER)
    run_sql_file(db, PLANNER)
    assert db.execute('SELECT * FROM forecast_snapshots ORDER BY snapshot_id').fetchall() == original
    assert db.execute('SELECT sp_verify_audit_chain() AS n').fetchone()['n'] == 0
    p = plan(db, 3, months=120)
    assert p['winner']['final_date'] == '2036-10-20'
    assert len(p['winner']['schedule']) == 120
    assert len(p['forecast']) == 90
    assert db.execute('SELECT count(*) AS n FROM decisions').fetchone()['n'] == 1


def test_late_floor_failure_despite_month_end_recovery(db):
    db.execute("""INSERT INTO financial_events(user_id,event_type,amount,currency,event_date,source_doc_id,status)
                  SELECT 1,'BILL',-100000,'INR','2027-02-20',source_doc_id,'SCHEDULED' FROM financial_events LIMIT 1""")
    db.execute("""INSERT INTO financial_events(user_id,event_type,amount,currency,event_date,source_doc_id,status)
                  SELECT 1,'INCOME',100000,'INR','2027-02-21',source_doc_id,'SCHEDULED' FROM financial_events LIMIT 1""")
    p = plan(db, price=45000, months=4)
    bnpl = next(o for o in p['options'] if o['plan_type']=='BNPL')
    assert bnpl['floor_date'] == '2027-02-20'
    assert bnpl['floor_shortfall'] == 4990 and not bnpl['eligible']
    assert bnpl['goal_shortfall'] == 0
    assert p['status'] == 'WAIT'


def test_recurring_cuts(db):
    db.execute("UPDATE financial_events SET amount=-100, event_date='2026-11-10', recurrence_interval='DAILY' WHERE event_id=4")
    p = plan(db, 3, price=62000)
    assert next(c for c in p['suggestions'] if c['category_name']=='Dining')['recommended_reduction'] == 1700
    gap = max(p['options'][0][key] for key in ('floor_shortfall', 'goal_shortfall'))
    assert p['remaining_shortfall'] == gap - 3 * (1700 + 3000)


def test_recurring_rates_and_exclusions(db):
    db.execute("UPDATE financial_events SET currency='USD', amount=-1, event_date='2026-11-06', recurrence_interval='WEEKLY' WHERE event_id=4")
    db.execute("INSERT INTO exchange_rates(from_currency,to_currency,rate,rate_date) VALUES ('USD','INR',85,'2026-11-12')")
    sql = "SELECT cap FROM fn_spending_caps(1,'2026-11-20') WHERE category_name='Dining'"
    # Nov 6 and 13 use different rates. Today's payment and duplicate reports do not count.
    assert db.execute(sql).fetchone()['cap'] == Decimal('1284.55')
    db.execute("UPDATE financial_events SET removed_at=now() WHERE event_id=4")
    assert db.execute(sql).fetchone()['cap'] == 1200
