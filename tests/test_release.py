import os
from pathlib import Path

from fastapi.testclient import TestClient

from buyorwait.api import create_app
from buyorwait.config import Settings
from buyorwait import sessions


def test_release_controls(pg,mongo,monkeypatch):
    settings = Settings(os.environ['TEST_POSTGRES_URL'],'','rules','',None,public=True)
    monkeypatch.setattr(sessions,'MAX_SESSIONS',1)
    app = create_app(settings,mongo=mongo)
    with TestClient(app,base_url='https://testserver') as c:
        assert c.get('/healthz').json()=={'status':'up'}
        assert c.get('/readyz').json()=={'status':'ready'}
        assert c.get('/openapi.json').status_code==404
        assert "frame-ancestors 'none'" in c.get('/').headers['content-security-policy']
        assert c.post('/api/session',headers={'Sec-Fetch-Site':'cross-site'}).status_code==403
        opened=c.post('/api/session')
        assert opened.is_success and 'secure' in opened.headers['set-cookie'].lower()
        forecast=c.get('/api/users/1/forecast',headers={'Accept-Encoding':'gzip'})
        assert forecast.headers['content-encoding']=='gzip'
        assert forecast.json()['current_balance']=='33510.00'
        assert c.post('/api/users/1/evidence',content=b'x'*17000).status_code==413
        with TestClient(create_app(settings,mongo=mongo),base_url='https://testserver') as visitor:
            assert visitor.post('/api/session').status_code==429
        pg.execute('UPDATE wallnut.sessions SET writes=100')
        assert c.post('/api/requests/1/decide').status_code==429
        assert len(c.get('/api/audit').json())==3
        assert c.post('/api/session/reset',json={'confirm':True}).is_success
        pg.execute('UPDATE wallnut.sessions SET upload_bytes=8388608')
        sample=Path('buyorwait/seed_assets/receipt_stylehub.png').read_bytes()
        assert c.post('/api/users/1/receipts',content=sample,headers={'content-type':'image/png'}).status_code==429
        assert c.post('/api/requests/1/decide').is_success
        for _ in range(50):
            response=c.post('/api/session')
            if response.status_code==429:
                break
        assert response.status_code==429 and response.headers['retry-after']=='60'
        assert c.post('/api/session/end',json={'confirm':False}).status_code==422
        assert c.post('/api/session/end',json={'confirm':True}).is_success
        assert c.get('/api/audit').status_code==410
        assert pg.execute('SELECT count(*) AS n FROM wallnut.sessions').fetchone()['n']==0


def test_public_settings(monkeypatch):
    from dataclasses import replace
    import pytest
    from release import public_settings

    source = Settings('postgresql://server/db?sslmode=require','mongodb+srv://cluster.example/demo',
                      'gemini','private',None)
    monkeypatch.delenv('WALLNUT_FREE_GEMINI', raising=False)
    configured = public_settings(source)
    assert configured.public and not configured.gemini_api_key and not configured.ai_daily_limit
    monkeypatch.setenv('WALLNUT_FREE_GEMINI', '1')
    assert public_settings(source).extractor == 'gemini'
    for invalid in [replace(source, ai_daily_limit=26), replace(source, ai_session_limit=0),
                    replace(source, gemini_api_key=''), replace(source,postgres_url=''),replace(source,mongo_url=''),
                    replace(source,postgres_url='postgresql://test-pooler.example/db?sslmode=require'),
                    replace(source,postgres_url='postgresql://server/db'),
                    replace(source,mongo_url='mongodb://cluster.example/demo')]:
        with pytest.raises(RuntimeError):
            public_settings(invalid)
