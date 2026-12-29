"""Single-worker public entry point. Never use the local launcher or seed reset."""
import os
from dataclasses import replace
from urllib.parse import urlsplit, parse_qs

import uvicorn
from psycopg.conninfo import conninfo_to_dict, make_conninfo

from buyorwait.api import create_app
from buyorwait.config import load_settings


def public_settings(settings):
    pg = conninfo_to_dict(settings.postgres_url)
    mongo = urlsplit(settings.mongo_url)
    options = parse_qs(mongo.query.lower())
    if not pg.get('host') or '-pooler.' in pg['host'] or not mongo.hostname:
        raise RuntimeError('Configure dedicated PostgreSQL (direct) and MongoDB connections.')
    if pg['host'] not in ('localhost','127.0.0.1') and pg.get('sslmode') not in ('verify-full','verify-ca','require'):
        raise RuntimeError('PostgreSQL requires TLS.')
    if mongo.hostname not in ('localhost','127.0.0.1') and (
        (mongo.scheme!='mongodb+srv' and options.get('tls')!=['true']) or
        any(options.get(k)==['false'] for k in ('tls','ssl')) or
        any(options.get(k)==['true'] for k in ('tlsinsecure','tlsallowinvalidcertificates','tlsallowinvalidhostnames'))):
        raise RuntimeError('MongoDB requires verified TLS.')
    settings = replace(settings, public=True, postgres_url=make_conninfo(settings.postgres_url, connect_timeout=10))
    if os.getenv('WALLNUT_FREE_GEMINI') == '1' and settings.extractor == 'gemini':
        if not settings.gemini_api_key or not (0 < settings.ai_session_limit <= 5 and 0 < settings.ai_daily_limit <= 25):
            raise RuntimeError('Free Gemini requires a key and limits of 1–5 per session and 1–25 per day.')
        return settings
    return replace(settings, extractor='rules',gemini_api_key='',ai_session_limit=0,ai_daily_limit=0)


if __name__=='__main__':
    app=create_app(public_settings(load_settings()))
    uvicorn.run(app,host='0.0.0.0',port=int(os.getenv('PORT','8000')),access_log=False,
                proxy_headers=False,server_header=False,limit_concurrency=32,timeout_keep_alive=5)
