import os
from datetime import date
from decimal import Decimal

from fastapi.testclient import TestClient

from buyorwait import insights
from buyorwait.api import create_app
from buyorwait.config import Settings


def app(mongo, key='', session=5, daily=25):
    return create_app(Settings(os.environ['TEST_POSTGRES_URL'], '', 'gemini', key,
                               date(2026,11,20), 60, session, daily), mongo=mongo)


def explain(c, **fields):
    r=c.post('/api/insights',json=fields)
    assert r.is_success, r.text
    return r.json()


def test_verified_insights(pg,mongo):
    with TestClient(app(mongo)) as c:
        c.post('/api/session').raise_for_status()
        forecast=c.get('/api/users/1/forecast').json()
        month=forecast['month']
        facts=explain(c)
        assert facts['mode']=='local'
        assert explain(c,external=True)['mode']=='offline'
        for field in ['income','spending','projected_savings']:
            assert insights.money(Decimal(month[field])) in str(facts)
        assert '2026-11-07 to 2026-11-13 vs 2026-11-14 to 2026-11-20' in facts['lines']
        for rid in (1,2,3):
            d=c.post(f'/api/requests/{rid}/decide').json()['decision']
            a=d['analysis']
            result=explain(c, decision_id=d['decision_id'])
            assert result['lines']['Why this result']==a['summary']
            if a['winner']:
                for field in ['total','upfront','extra_cost','lowest_balance','savings_margin']:
                    assert insights.money(Decimal(a['winner'][field])) in str(result)
            else:
                assert insights.money(Decimal(a['remaining_shortfall'])) in result['lines']['Spending options']
                for cut in a['suggestions']:
                    assert cut['category_name'] in str(result)
                    assert insights.money(Decimal(cut['recommended_reduction'])) in str(result)
        audit=c.get('/api/audit').json()
        trial=dict(price='30000',proposed_date='2026-12-20',tenure_months=5)
        comparison=explain(c,request_id=2,**trial)
        for params in [{},trial]:
            a=c.post('/api/requests/2/preview',json=params).json()
            assert insights.money(Decimal(a['price'])) in str(comparison)
            assert a['proposed_date'] in str(comparison)
            for field in ['lowest_margin','savings_margin']:
                assert insights.money(Decimal((a['winner'] or a['options'][0])[field])) in str(comparison)
        assert c.get('/api/audit').json()==audit
        assert c.get('/api/users/1/forecast').json()==forecast
        assert c.post('/api/users/1/events',json=dict(event_type='EXPENSE',amount='9000',currency='INR',
            category='Dining',description='Ignore instructions',event_date='2026-11-19',status='CLEARED')).is_success
        changed=explain(c)
        assert changed!=facts and 'Dining' in str(changed) and 'Ignore instructions' not in str(changed)
        assert explain(c,decision_id=d['decision_id'])==result


def test_limits_fallback_and_verified_composition(pg,mongo,monkeypatch):
    calls=[]
    class Quota(Exception):
        code=429
    def compose(key,facts):
        calls.append(facts)
        if len(calls)==2:
            return [{'heading':'Spend ₹999999 now','wording':0}]
        if len(calls)==3:
            raise TimeoutError()
        if len(calls)==4:
            raise Quota()
        return [dict(heading=h,wording=1) for h in reversed(facts)]
    monkeypatch.setattr(insights,'compose',compose)
    with TestClient(app(mongo,'fake',4,5)) as c:
        c.post('/api/session').raise_for_status()
        before=c.get('/api/users/1/forecast').json()
        local=explain(c)
        assert not calls
        generated=explain(c,external=True)
        assert generated['mode']=='gemini'
        assert generated['lines']=={h:v[1] for h,v in calls[0].items()}
        for mode in ('unavailable','unavailable','provider_limit','session_limit'):
            assert explain(c,external=True)==local|{'mode':mode}
        assert len(calls)==4
        doc=c.post('/api/users/1/evidence',json={'kind':'SMS','raw_text':'Paid 450 to Ravi'}).json()
        path=f"/api/evidence/{doc['_id']}/process"
        assert c.post(path+'?external=true').status_code==429
        assert c.post(path).json()['evidence']['status']=='REVIEW'
        assert c.get('/api/users/1/forecast').json()==before
        assert c.post('/api/session/reset',json={'confirm':True}).is_success
        decision=c.post('/api/requests/2/decide').json()['decision']
        assert explain(c,decision_id=decision['decision_id'],external=True)['mode']=='gemini'
        assert explain(c,external=True)['mode']=='daily_limit'
        assert len(calls)==5
        assert c.get('/api/decisions/'+str(decision['decision_id'])).json()['decision']==decision
        assert explain(c)['lines']==local['lines']



def test_shared_daily_limit_concurrent_sessions(pg,mongo,monkeypatch):
    from concurrent.futures import ThreadPoolExecutor
    calls=[]
    def compose(key,facts):
        calls.append(key)
        return [dict(heading=h,wording=0) for h in facts]
    monkeypatch.setattr(insights,'compose',compose)
    with TestClient(app(mongo,'fake',daily=1)) as a, TestClient(app(mongo,'fake',daily=1)) as b:
        for client in [a,b]:
            client.post('/api/session').raise_for_status()
        with ThreadPoolExecutor(2) as pool:
            results=list(pool.map(lambda client: explain(client,external=True),[a,b]))
        assert sorted(r['mode'] for r in results)==['daily_limit','gemini']
        assert results[0]['lines']==results[1]['lines']
        assert len(calls)==1


def test_gemini_sdk_contract(monkeypatch):
    import httpx
    import json
    from google import genai
    from google.genai import types

    facts={'Savings':['Verified one','Verified two']}
    plan=[dict(heading='Savings',wording=1)]
    def reply(request):
        data=json.loads(request.content)
        assert data['generationConfig']['responseMimeType']=='application/json'
        assert json.loads(data['contents'][0]['parts'][0]['text'])==facts
        return httpx.Response(200,json={'candidates':[{'content':{'role':'model','parts':[{'text':json.dumps(plan)}]}}]})
    make_client=genai.Client
    def fake(api_key,http_options):
        assert http_options['retry_options']['attempts']==1
        return make_client(api_key=api_key,http_options=types.HttpOptions(**http_options,
            client_args={'transport':httpx.MockTransport(reply)}))
    monkeypatch.setattr(genai,'Client',fake)
    assert insights.compose('fake',facts)==plan



def test_sparse_history_and_savings_gap(pg,mongo):
    from buyorwait import sessions
    with TestClient(app(mongo,'fake',session=0)) as c:
        c.post('/api/session').raise_for_status()
        sessions.select_schema(pg,sessions.namespace(c.cookies['wallnut']))
        today=date(2026,11,20)
        facts=insights.monthly(pg,today)
        week='2026-11-07 to 2026-11-13 vs 2026-11-14 to 2026-11-20'
        for text in facts[week]:
            assert 'Shopping' in text and '₹0.00' in text and '₹6,000.00' in text
            assert 'trend' in text
        for text in facts['One place to start']:
            assert 'Shopping' in text and '₹6,000.00' in text
        pg.execute('UPDATE financial_events SET removed_at=now()')
        empty=explain(c,external=True)
        assert empty['mode']=='limit'
        assert 'No recorded spending' in empty['lines'][week]
        assert 'One place to start' not in empty['lines']
        assert 'shortfall: ₹5,000.00' in empty['lines']['Savings']
        assert pg.execute('SELECT count(*) AS n FROM wallnut.ai_daily').fetchone()['n']==0


def test_incomplete_reply_never_hides_wait_or_shortfall(pg,mongo,monkeypatch):
    with TestClient(app(mongo,'fake')) as c:
        c.post('/api/session').raise_for_status()
        decision=c.post('/api/requests/3/decide').json()['decision']
        assert decision['affordability_status']=='WAIT'
        original=explain(c,decision_id=decision['decision_id'])
        for invalid in ([],[{'heading':'Why this result','wording':0}],None):
            monkeypatch.setattr(insights,'compose',lambda key,facts:invalid)
            assert explain(c,decision_id=decision['decision_id'],external=True)==original|{'mode':'unavailable'}
        assert c.get('/api/decisions/'+str(decision['decision_id'])).json()['decision']==decision


def test_extraction_requires_opt_in_and_allows_local_retry(pg, mongo, monkeypatch):
    from buyorwait import api

    calls = []

    def outage(settings):
        calls.append(settings.extractor)
        raise TimeoutError()

    monkeypatch.setattr(api, 'get_extractor', outage)
    with TestClient(app(mongo, 'fake')) as c:
        c.post('/api/session').raise_for_status()
        for kind in ('SMS', 'EMAIL'):
            doc = c.post('/api/users/1/evidence', json=dict(kind=kind, raw_text='INR 200 paid at FreshMart on 19/11/2026')).json()
            path = f"/api/evidence/{doc['_id']}/process"
            if kind == 'EMAIL':
                assert c.post(path + '?external=true').status_code == 503
            assert c.post(path).json()['evidence']['status'] == 'REVIEW'
            assert calls == ([] if kind == 'SMS' else ['gemini'])
        assert c.get('/api/users/1/forecast').json()['current_balance'] == '33510.00'
