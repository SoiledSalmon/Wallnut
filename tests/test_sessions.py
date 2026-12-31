import os
import time
from concurrent.futures import ThreadPoolExecutor
from datetime import date

from fastapi.testclient import TestClient

from buyorwait import sessions
from buyorwait.api import create_app
from buyorwait.config import Settings


def start(client):
    response = client.post('/api/session')
    assert response.status_code == 200
    assert 'expires_at' in response.json()
    return response.json()


def add_message(client, text):
    path = '/api/users/1/evidence'
    return client.post(path, json={'kind': 'SMS', 'raw_text': text}).json()['_id']


def purchases(client):
    return [{k: v for k, v in row.items() if k != 'created_at'}
            for row in client.get('/api/users/1/requests').json()]


def test_parallel_visitors_and_reset(pg, mongo):
    settings = Settings(os.environ['TEST_POSTGRES_URL'], '', 'rules', '', date(2026, 11, 20))
    app = create_app(settings, mongo=mongo)
    mongo.unrelated.insert_one({'keep': True})
    pg.execute('CREATE TABLE public.unrelated (id int)')
    with TestClient(app) as a, TestClient(create_app(settings, mongo=mongo)) as b, ThreadPoolExecutor(2) as pool:
        session_a, _ = pool.map(start, [a, b])
        old = a.cookies.get('wallnut')
        assert old and old != b.cookies.get('wallnut')
        initial = purchases(a)
        assert len(initial) == 3 and initial == purchases(b)
        events = a.get('/api/users/1/events').json()
        assert len(events) > 10
        assert a.get('/api/users/2/profile').status_code == 404
        assert a.post('/api/session/reset', json={'confirm': False}).status_code == 422
        assert a.cookies['wallnut'] == old
        assert a.get('/api/users/1/explain').is_success
        receipt = next(d['_id'] for d in a.get('/api/users/1/evidence').json() if d.get('file_ref'))
        assert a.get(f'/api/evidence/{receipt}/image').headers['content-type'] == 'image/png'
        assert b.get(f'/api/evidence/{receipt}/image').status_code == 404
        eid = add_message(a, 'Paid 450 to Ravi')
        assert b.post(f'/api/evidence/{eid}/process').status_code == 404
        candidate = a.post(f'/api/evidence/{eid}/process').json()['candidate']['_id']
        assert b.post(f'/api/candidates/{candidate}/confirm').status_code == 422
        assert a.post(f'/api/candidates/{candidate}/confirm').status_code == 200
        option = dict(plan_type='EMI', tenure_months=9, interest_rate_bps=1200, processing_fee='199')
        assert a.post('/api/requests/2/options', json=option).is_success
        assert len(b.get('/api/requests/2/options').json()) == 4
        decisions = list(pool.map(lambda c: c.post('/api/requests/2/decide').json(), [a, b]))
        assert decisions[0]['forecast'] != decisions[1]['forecast']
        baseline_b = b.get('/api/users/1/forecast').json()
        query_b = b.get('/api/queries/daily?decision_id=4').json()['rows']
        assert query_b != a.get('/api/queries/daily?decision_id=4').json()['rows']
        assert eid not in b.get('/api/queries/events').text
        assert eid in a.get('/api/queries/events').text
        assert a.post('/api/decisions/4/tamper').is_success
        assert a.post('/api/audit/verify').json()['tampered'] == 1
        assert b.post('/api/audit/verify').json()['tampered'] == 0
        assert not b.post('/api/decisions/4/restore').is_success
        assert b.get('/api/users/1/forecast').json()==baseline_b
        assert b.get('/api/queries/daily?decision_id=4').json()['rows']==query_b
        assert a.post('/api/decisions/4/restore').json()['tampered']==0
        before = b.get('/api/audit').json()
        assert before
        assert a.post('/api/session/reset').status_code == 422
        assert a.post('/api/session/reset', json={'confirm': True}).is_success
        assert a.cookies.get('wallnut') != old
        previous = sessions.namespace(old)
        assert previous not in mongo.client.list_database_names()
        assert not pg.execute('SELECT 1 FROM pg_namespace WHERE nspname=%s', (previous,)).fetchone()
        stale = {'X-Demo-Expires': session_a['expires_at']}
        assert a.post('/api/requests/2/decide', headers=stale).status_code == 410
        assert purchases(a) == initial
        restored = a.get('/api/users/1/events').json()
        assert [(e['amount'], e['status']) for e in restored] == [(e['amount'], e['status']) for e in events]
        assert len(a.get('/api/audit').json()) == 3
        assert len(a.get('/api/requests/2/options').json()) == 4
        assert a.post(f'/api/evidence/{eid}/process').status_code == 404
        assert b.get('/api/audit').json() == before
        assert b.get('/api/decisions/4').json()['forecast'] == decisions[1]['forecast']
        a.cookies.set('wallnut', old, domain='testserver.local', path='/')
        assert a.get('/api/audit').status_code == 410
        assert mongo.unrelated.count_documents({}) == 1
        pg.execute('SELECT * FROM public.unrelated')


def test_expiry_cleanup_and_restart(pg, mongo, monkeypatch):
    settings = Settings(os.environ['TEST_POSTGRES_URL'], '', 'rules', '', None, session_minutes=5)
    monkeypatch.setattr(sessions, 'CLEANUP_SECONDS', 0.1)
    with TestClient(create_app(settings, mongo=mongo), base_url='https://testserver') as a:
        assert a.get('/api/audit').status_code == 410
        assert a.post('/api/session', headers={'Sec-Fetch-Site': 'cross-site'}).status_code == 403
        response = a.post('/api/session')
        cookie = response.headers['set-cookie'].lower()
        assert 'httponly' in cookie and 'secure' in cookie and 'samesite=strict' in cookie
        token = a.cookies['wallnut']
        name = sessions.namespace(token)
        assert mongo.client[name].fs.files.count_documents({}) == 2
        assert pg.execute('SELECT expires_at BETWEEN now()+interval \'4 minutes\' AND now()+interval \'5 minutes\' AS ok '
                          'FROM wallnut.sessions WHERE name=%s', (name,)).fetchone()['ok']
        eid = add_message(a, 'Paid 700 to Mira')
    with TestClient(create_app(settings, mongo=mongo), base_url='https://testserver') as a, \
            TestClient(create_app(settings, mongo=mongo)) as b:
        a.cookies.set('wallnut', token, domain='testserver.local', path='/')
        assert start(a) == response.json()
        assert any(e['_id'] == eid for e in a.get('/api/users/1/evidence').json())
        start(b)
        before = b.get('/api/users/1/evidence').json()
        assert b.get('/api/meta').headers['cache-control'] == 'no-store'
        assert b.get('/api/meta').json()['as_of'] == '2026-11-20'
        pg.execute('UPDATE wallnut.sessions SET expires_at=now() WHERE name=%s', (name,))
        assert a.post('/api/requests/2/decide').status_code == 410
        assert a.get('/api/users/1/evidence').status_code == 410
        assert a.post('/api/session/reset', json={'confirm': True}).status_code == 410
        for _ in range(100):
            if not pg.execute('SELECT 1 FROM wallnut.sessions WHERE name=%s', (name,)).fetchone():
                break
            time.sleep(0.05)
        assert not pg.execute('SELECT 1 FROM pg_namespace WHERE nspname=%s', (name,)).fetchone()
        assert name not in mongo.client.list_database_names()
        assert start(a)['replaced']
        assert a.cookies['wallnut'] != token
        assert len(a.get('/api/audit').json()) == 3
        assert b.get('/api/users/1/evidence').json() == before


def test_failed_reset_keeps_original(pg, mongo, monkeypatch):
    from pymongo.errors import ConnectionFailure

    settings = Settings(os.environ['TEST_POSTGRES_URL'], '', 'rules', '', None)
    with TestClient(create_app(settings, mongo=mongo)) as a:
        start(a)
        original = a.cookies['wallnut']
        add_message(a, 'Paid 700 to Mira')
        before = a.get('/api/users/1/evidence').json()

        def fail(*args, **kwargs):
            raise ConnectionFailure('private diagnostic')

        monkeypatch.setattr(sessions, 'seed', fail)
        result = a.post('/api/session/reset', json={'confirm': True})
        assert result.status_code == 503 and 'private diagnostic' not in result.text
        assert a.cookies['wallnut'] == original
        assert a.get('/api/users/1/evidence').json() == before
        sessions.cleanup(pg, mongo.client)
        assert pg.execute('SELECT name FROM wallnut.sessions').fetchall() == [{'name': sessions.namespace(original)}]


def test_public_capacity(pg, mongo):
    settings = Settings(os.environ['TEST_POSTGRES_URL'], '', 'rules', '', None, public=True)
    app = create_app(settings, mongo=mongo)

    def visit(_):
        visitor = TestClient(app, base_url='https://testserver')
        start(visitor)
        assert visitor.get('/api/users/1/forecast').json()['current_balance'] == '33510.00'
        return visitor.cookies['wallnut']

    with TestClient(app, base_url='https://testserver') as overflow, ThreadPoolExecutor(16) as pool:
        tokens = set(pool.map(visit, range(16)))
        assert len(tokens) == 16
        assert overflow.post('/api/session').status_code == 429
    pg.execute('UPDATE wallnut.sessions SET expires_at=now()')
    sessions.cleanup(pg, mongo.client)
    assert not pg.execute('SELECT name FROM wallnut.sessions').fetchall()
