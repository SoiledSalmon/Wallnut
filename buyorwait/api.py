"""FastAPI service layer (three-tier: web page -> this API -> PostgreSQL + MongoDB)."""
from __future__ import annotations

import asyncio
import calendar
import logging
import time
from collections import Counter
from contextlib import asynccontextmanager
from dataclasses import replace
from datetime import date, datetime, timezone
from decimal import Decimal
from typing import Literal
from uuid import UUID

import psycopg
from bson import ObjectId
from bson.errors import InvalidId
from fastapi import Body, Depends, FastAPI, Header, HTTPException, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field, field_validator
from pymongo.errors import PyMongoError
from starlette.concurrency import run_in_threadpool
from starlette.middleware.gzip import GZipMiddleware

from . import services, sessions, receipts, insights, showcase
from .config import ROOT, Settings, load_settings
from .db import mongo_client, mongo_db, pg_connect
from .evidence import add_evidence, list_evidence, image_bytes
from .extract import get_extractor, safe_error, RuleExtractor
from .gate import confirm_held, process_evidence, discard


class GoalsIn(BaseModel):
    min_balance_threshold: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    target_monthly_savings: Decimal = Field(ge=0, max_digits=12, decimal_places=2)


class EvidenceIn(BaseModel):
    kind: Literal['SMS', 'EMAIL']
    raw_text: str = Field(min_length=1, max_length=2000)


class EventIn(BaseModel):
    event_type: Literal['INCOME', 'EXPENSE', 'BILL', 'TRANSFER', 'INVESTMENT']
    category: str | None = None
    amount: Decimal = Field(max_digits=12, decimal_places=2)
    currency: str = Field(min_length=3, max_length=3)
    event_date: date
    status: Literal['CLEARED', 'PENDING', 'SCHEDULED']
    recurrence_interval: Literal['DAILY', 'WEEKLY', 'MONTHLY', 'QUARTERLY', 'YEARLY'] | None = None
    description: str = Field(default='', max_length=200)

    @field_validator('amount')
    @classmethod
    def non_zero(cls, v):
        if v == 0 or not v.is_finite():
            raise ValueError('amount must be non-zero')
        return v


    def fields(self):
        return self.model_dump(mode='json', exclude={'description'}) | {
            'amount': f'{self.amount:.2f}', 'merchant': self.description.strip() or None}


class RequestIn(BaseModel):
    requested_amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    category_id: int
    target_deadline: date | None = None
    description: str = Field(default='', max_length=200)


class ScenarioIn(BaseModel):
    price: Decimal | None = Field(default=None, gt=0, max_digits=12, decimal_places=2)
    proposed_date: date | None = None
    tenure_months: int | None = Field(default=None, ge=1, le=120)


class InsightIn(ScenarioIn):
    decision_id: int | None = Field(default=None, gt=0)
    request_id: int | None = Field(default=None, gt=0)
    external: bool = False


class OptionIn(BaseModel):
    plan_type: Literal['FULL', 'EMI', 'BNPL']
    tenure_months: int = Field(ge=0, le=120)
    interest_rate_bps: int = Field(ge=0, le=10000)
    processing_fee: Decimal = Field(ge=0, max_digits=12, decimal_places=2)


def clean(value):
    """Make DB/Mongo values JSON-safe; money stays exact as strings."""
    if isinstance(value, dict):
        return {k: clean(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [clean(v) for v in value]
    if isinstance(value, Decimal):
        return f'{value:.2f}'
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    return value


def _oid(value: str) -> ObjectId:
    try:
        return ObjectId(value)
    except (InvalidId, TypeError):
        raise ValueError('invalid id') from None


def create_app(settings: Settings | None = None, conn_factory=None, mongo=None) -> FastAPI:
    # The prepared records and their validation window belong to this simulation date.
    settings = replace(settings or load_settings(), as_of_date=date(2026, 11, 20))
    conn_factory = conn_factory or (lambda: pg_connect(settings.postgres_url))
    state = {'mongo': mongo}

    def sweep():
        with conn_factory() as conn:
            sessions.cleanup(conn, state['mongo'].client)

    async def janitor():
        while True:
            await asyncio.sleep(sessions.CLEANUP_SECONDS)
            try:
                await run_in_threadpool(sweep)
            except (psycopg.Error, PyMongoError):
                logging.warning('Demo cleanup failed. Retrying next minute.')

    @asynccontextmanager
    async def lifespan(app):
        if state['mongo'] is None:
            state['mongo'] = mongo_db(mongo_client(settings.mongo_url))
        with conn_factory() as conn:
            sessions.initialize(conn)
        if settings.public:
            await run_in_threadpool(sweep)
        task = asyncio.create_task(janitor())
        try:
            yield
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    app = FastAPI(title='Wallnut', lifespan=lifespan, openapi_url=None if settings.public else '/openapi.json')
    app.add_middleware(GZipMiddleware,minimum_size=1200,compresslevel=4)
    image_slot = asyncio.Lock()
    calls = Counter()
    minute = 0

    @app.get('/healthz')
    def health():
        return {'status':'up'}

    @app.get('/readyz')
    def readiness():
        with conn_factory() as conn:
            conn.execute('SELECT 1')
        state['mongo'].client.admin.command('ping')
        return {'status':'ready'}

    @app.exception_handler(sessions.CapacityError)
    async def full(_: Request, error):
        return JSONResponse({'detail':str(error)}, status_code=429, headers={'Retry-After':'60'})

    def db(request: Request):
        token = request.cookies.get('wallnut')
        with conn_factory() as conn:
            client = state['mongo'].client
            expires = sessions.resume(conn, client, token)
            expected = request.headers.get('X-Demo-Expires')
            if not expires or (expected and expected != expires.isoformat()):
                raise HTTPException(410, 'This demo has ended. Start a fresh demo.')
            if settings.public and request.method=='POST' and request.url.path not in ('/api/session/reset','/api/session/end'):
                if not conn.execute("""UPDATE wallnut.sessions SET writes=writes+1
                                       WHERE name=current_schema() AND writes<100""").rowcount:
                    raise sessions.CapacityError('Demo action limit reached. Start Over to continue.')
            request.state.mongo = client[sessions.namespace(token)]
            yield conn

    def evidence_store(request: Request, conn=Depends(db)):
        return request.state.mongo

    def set_session(response, request, token):
        response.set_cookie('wallnut', token, httponly=True, samesite='strict',
                            secure=settings.public or request.url.scheme == 'https')

    @app.post('/api/session')
    def start(request: Request, response: Response):
        token = request.cookies.get('wallnut')
        with conn_factory() as conn:
            client = state['mongo'].client
            expires = sessions.resume(conn, client, token)
            if expires:
                return {'expires_at': expires.isoformat(), 'replaced': False}
            token_new, expires = sessions.create(conn, client, settings)
            set_session(response, request, token_new)
            return {'expires_at': expires.isoformat(), 'replaced': bool(token)}

    @app.post('/api/session/reset')
    def reset(request: Request, response: Response, confirm: Literal[True] = Body(embed=True), conn=Depends(db)):
        previous = sessions.namespace(request.cookies['wallnut'])
        client = state['mongo'].client
        token, expires = sessions.create(conn, client, settings, previous)
        set_session(response, request, token)
        try:
            sessions.discard(conn, client, previous)
        except (psycopg.Error, PyMongoError):
            logging.warning('Retired demo queued for cleanup.')
        return {'expires_at': expires.isoformat()}

    @app.post('/api/session/end')
    def end(request: Request, confirm: Literal[True]=Body(embed=True),conn=Depends(db)):
        name = sessions.namespace(request.cookies['wallnut'])
        conn.execute('UPDATE wallnut.sessions SET expires_at=now() WHERE name=%s',(name,))
        sessions.discard(conn,state['mongo'].client,name)
        response = JSONResponse({'ended':True})
        response.delete_cookie('wallnut',secure=settings.public or request.url.scheme=='https',samesite='strict')
        return response

    @app.exception_handler(psycopg.OperationalError)
    @app.exception_handler(PyMongoError)
    async def unavailable(_: Request, error):
        return JSONResponse({'detail': 'Demo storage unavailable. Please retry.'}, status_code=503)

    @app.exception_handler(ValueError)
    async def value_error(_: Request, error: ValueError):
        text = safe_error(error)
        return JSONResponse({'detail': text}, status_code=404 if 'not found' in text else 422)

    @app.exception_handler(psycopg.errors.DataError)  # e.g. a number too large for NUMERIC(12,2)
    @app.exception_handler(psycopg.errors.IntegrityError)
    @app.exception_handler(psycopg.errors.RaiseException)
    async def db_error(_: Request, error: psycopg.Error):
        return JSONResponse({'detail': safe_error(error).splitlines()[0]}, status_code=422)

    @app.middleware('http')
    async def release_controls(request: Request, call_next):
        nonlocal minute
        path = request.url.path
        if settings.public and path.startswith('/api/'):
            current = int(time.monotonic() // 60)
            if current != minute:
                calls.clear()
                minute = current
            kind = 'start' if path in ('/api/session','/api/session/reset') else 'other'
            calls[kind] += 1
            if calls[kind] > (24 if kind=='start' else 1200):
                logging.warning('Demo traffic limit reached')
                return JSONResponse({'detail':'Demo traffic limit reached. Retry in one minute.'},
                                    status_code=429, headers={'Retry-After':'60'})
            if request.method=='POST':
                length = request.headers.get('content-length','')
                limit = receipts.MAX_BYTES if path.endswith('/receipts') else 16384
                if not length.isdigit() or int(length)>limit:
                    return JSONResponse({'detail':'Request exceeds the supported size.'},status_code=413)
        if request.method == 'POST' and request.headers.get('sec-fetch-site') in ('cross-site', 'same-site'):
            return JSONResponse({'detail': 'Use the demo directly.'}, status_code=403)
        started = time.monotonic()
        response = await call_next(request)
        if settings.public and (response.status_code>=429 or time.monotonic()-started>5):
            logging.warning('Demo response status=%d duration_ms=%d', response.status_code,
                            (time.monotonic()-started)*1000)
        response.headers['Content-Security-Policy'] = ("default-src 'self'; object-src 'none'; "
                                                       "base-uri 'none'; frame-ancestors 'none'; form-action 'self'")
        response.headers['X-Content-Type-Options'] = 'nosniff'
        response.headers['Referrer-Policy'] = 'no-referrer'
        response.headers['Permissions-Policy'] = 'camera=(), microphone=(), geolocation=()'
        if settings.public:
            response.headers['Strict-Transport-Security'] = 'max-age=31536000'
        if not request.url.path.startswith('/api'):
            response.headers['Cache-Control'] = 'no-cache'  # revalidate via ETag so code updates show on reload
        else:
            response.headers['Cache-Control'] = 'no-store'
        return response

    api = '/api'

    @app.get(api + '/meta')
    def get_meta(conn=Depends(db)):
        return clean(services.meta(conn, settings))

    @app.get(api + '/users')
    def get_users(conn=Depends(db)):
        return clean(services.list_users(conn))

    @app.get(api + '/users/{uid}/profile')
    def get_profile(uid: int, conn=Depends(db)):
        p = services.get_profile(conn, uid)
        if p is None:
            raise ValueError('user not found')
        return clean(p)

    @app.post(api + '/users/{uid}/profile')
    def post_profile(uid: int, body: GoalsIn, conn=Depends(db)):
        return clean(services.update_goals(conn, uid, body.min_balance_threshold, body.target_monthly_savings))

    @app.get(api + '/users/{uid}/history')
    def get_history(uid: int, conn=Depends(db)):
        return clean(services.history(conn, uid))

    @app.get(api + '/users/{uid}/evidence')
    def get_evidence(uid: int, evidence=Depends(evidence_store)):
        return clean(list_evidence(evidence, uid))

    @app.post(api + '/users/{uid}/evidence')
    def post_evidence(uid: int, body: EvidenceIn, conn=Depends(db), evidence=Depends(evidence_store)):
        if services.get_profile(conn, uid) is None:
            raise ValueError('user not found')
        eid = add_evidence(evidence, uid, body.kind, body.raw_text, datetime.combine(settings.as_of(),datetime.now().time()))
        return clean(evidence.raw_evidence.find_one({'_id': eid}))

    @app.post(api + '/users/{uid}/receipts')
    async def receipt(uid: int, request: Request, conn=Depends(db), evidence=Depends(evidence_store)):
        if not await run_in_threadpool(services.get_profile, conn, uid):
            raise ValueError('User not found')
        data = bytearray()
        async for chunk in request.stream():
            if len(data)+len(chunk)>receipts.MAX_BYTES:
                raise HTTPException(413, 'Receipt exceeds 5 MB. Choose a smaller image.')
            data.extend(chunk)
        mime = request.headers.get('content-type','').lower()
        if mime not in ('image/jpeg','image/png'):
            raise HTTPException(415, 'Choose a PNG or JPEG receipt.')
        if settings.public and image_slot.locked():
            raise sessions.CapacityError('Another image is processing. Try again shortly or enter details manually.')
        async with image_slot:
            png = await run_in_threadpool(receipts.decode_receipt, bytes(data), mime)
            try:
                text = await asyncio.wait_for(receipts.read_receipt(png), timeout=15)
                status = 'Local OCR' if text.strip() else 'No readable text. Enter the details manually.'
            except (ImportError, RuntimeError, OSError, TimeoutError, ValueError):
                text, status = '', 'Local OCR unavailable. Enter the details manually.'
        if settings.public:
            reserved = await run_in_threadpool(conn.execute, """UPDATE wallnut.sessions SET upload_bytes=upload_bytes+%s
                WHERE name=current_schema() AND upload_bytes+%s<=8388608""",(len(png),len(png)))
            if not reserved.rowcount:
                raise sessions.CapacityError('Demo image storage full. Enter details manually or Start Over.')
        eid = await run_in_threadpool(add_evidence, evidence, uid, 'RECEIPT_IMAGE', 'Uploaded receipt',
                                      datetime.combine(settings.as_of(),datetime.min.time()),
                                      ocr={'text':text,'origin':status}, image=png)
        return {'_id':str(eid)}

    @app.get(api + '/evidence/{eid}/image')
    def receipt_image(eid: str, evidence=Depends(evidence_store)):
        doc = evidence.raw_evidence.find_one({'_id':_oid(eid),'kind':'RECEIPT_IMAGE'})
        if not doc or not doc.get('file_ref'):
            raise ValueError('Receipt not found')
        return Response(image_bytes(evidence,doc), media_type='image/png',headers={'X-Content-Type-Options':'nosniff'})

    @app.post(api + '/evidence/{eid}/process')
    def post_process(eid: str, external: bool=False, conn=Depends(db), evidence=Depends(evidence_store)):
        if external and evidence.raw_evidence.find_one({'_id':_oid(eid),'status':'RECEIVED'}, {'_id':1}):
            reason = insights.reserve(conn, settings)
            if reason == 'offline':
                raise HTTPException(503, 'External extraction unavailable. Use local processing.')
            if reason:
                raise HTTPException(429, 'AI request limit reached. Use Extract locally in the inbox.')
        try:
            extractor = get_extractor(settings) if external else RuleExtractor()
            return clean(process_evidence(conn, evidence, extractor, _oid(eid), settings.as_of(), review=True))
        except (ValueError, psycopg.Error, PyMongoError):
            raise
        except Exception:
            raise HTTPException(503, 'Extraction unavailable. Retry locally or enter details manually.') from None

    @app.post(api + '/candidates/{cid}/confirm')
    def post_confirm(cid: str, body: EventIn | None=None, match: Literal['same','separate'] | None=None,
                     conn=Depends(db), evidence=Depends(evidence_store)):
        event_id = confirm_held(conn, evidence, _oid(cid), body.fields() if body else None, match, settings.as_of())
        return {'event_id': event_id}

    @app.post(api + '/candidates/{cid}/discard')
    def post_discard(cid: str, conn=Depends(db), evidence=Depends(evidence_store)):
        discard(conn,evidence,_oid(cid))
        return {'discarded':True}

    @app.get(api + '/users/{uid}/events')
    def get_events(uid: int, conn=Depends(db), evidence=Depends(evidence_store)):
        return clean(services.list_events(conn, evidence, uid))

    @app.post(api + '/users/{uid}/events')
    def post_event(uid: int, body: EventIn, idempotency_key: UUID | None=Header(None), conn=Depends(db), evidence=Depends(evidence_store)):
        if services.get_profile(conn, uid) is None:
            raise ValueError('user not found')
        return clean(services.add_manual_event(conn, evidence, uid, body.fields(), settings.as_of(),
                                               str(idempotency_key) if idempotency_key else None))

    @app.post(api + '/users/{uid}/events/occurrences')
    def occurrences(uid: int, body: EventIn, conn=Depends(db)):
        if abs((body.event_date-settings.as_of()).days)>365:
            raise ValueError('Date must be within 365 days of the simulation.')
        return [row['day'] for row in conn.execute('SELECT fn_occurrences(%s,%s,%s) AS day',
                                                  (body.event_date,body.recurrence_interval,settings.as_of()))]

    @app.post(api + '/users/{uid}/events/{event_id}')
    def edit(uid: int, event_id: int, body: EventIn, series: bool=False, separate: bool=False,
             conn=Depends(db), evidence=Depends(evidence_store)):
        services.change_event(conn,evidence,uid,event_id,body.fields(),settings.as_of(),series,separate)
        return {'event_id':event_id}

    @app.post(api + '/users/{uid}/events/{event_id}/remove')
    def remove(uid: int, event_id: int, confirm: Literal[True]=Body(embed=True), series: bool=False,
               conn=Depends(db), evidence=Depends(evidence_store)):
        services.change_event(conn,evidence,uid,event_id,None,settings.as_of(),series)
        return {'removed':event_id}

    @app.get(api + '/users/{uid}/requests')
    def get_requests(uid: int, conn=Depends(db)):
        return clean(services.list_requests(conn, uid))

    @app.post(api + '/users/{uid}/requests')
    def post_request(uid: int, body: RequestIn, conn=Depends(db), evidence=Depends(evidence_store)):
        return {'request_id': services.create_request(conn, evidence, uid, body.requested_amount, body.category_id,
                                                      body.target_deadline, body.description, settings.as_of())}

    @app.get(api + '/requests/{rid}/options')
    def get_options(rid: int, conn=Depends(db)):
        return clean(services.list_options(conn, rid))

    @app.post(api + '/requests/{rid}/options')
    def post_option(rid: int, body: OptionIn, conn=Depends(db)):
        return {'option_id': services.add_payment_option(conn, rid, body.plan_type, body.tenure_months,
                                                         body.interest_rate_bps, body.processing_fee)}

    @app.post(api + '/insights')
    def explain_finances(body: InsightIn, conn=Depends(db)):
        if body.request_id is not None and body.decision_id is not None:
            raise ValueError('Choose either a scenario or a saved decision.')
        return insights.explain(conn, settings, body)

    @app.get(api + '/users/{uid}/forecast')
    def get_forecast(uid: int, conn=Depends(db)):
        return clean(services.outlook(conn, uid, settings.as_of()))

    @app.post(api + '/requests/{rid}/preview')
    def preview(rid: int, body: ScenarioIn, conn=Depends(db)):
        analysis = services.preview(conn, rid, settings.as_of(), body.price, body.proposed_date, body.tenure_months)
        ledger = conn.execute("""SELECT fn_ledger_snapshot(user_id,%s) AS snapshot FROM requests
                                 WHERE request_id=%s""",(settings.as_of(),rid)).fetchone()
        return clean(analysis | {'ledger':ledger['snapshot']})

    @app.post(api + '/requests/{rid}/decide')
    def post_decide(rid: int, conn=Depends(db)):
        return clean(services.decide(conn, rid, settings.as_of()))

    @app.get(api + '/requests/{rid}/decisions')
    def get_versions(rid: int, conn=Depends(db)):
        return clean(services.list_versions(conn, rid))

    @app.get(api + '/decisions/{did}')
    def get_decision(did: int, conn=Depends(db)):
        return clean(services.get_decision(conn, did))

    @app.post(api + '/decisions/{did}/tamper')
    def post_tamper(did: int, conn=Depends(db)):
        services.tamper_decision(conn, did)
        return {'tampered_decision_id': did}

    @app.post(api + '/decisions/{did}/restore')
    def restore(did: int, conn=Depends(db)):
        return clean(services.restore_decision(conn, did))

    @app.get(api + '/catalog')
    def catalog(conn=Depends(db)):
        return clean(showcase.catalog(conn))

    @app.get(api + '/queries/{name}')
    def explore(name: str, request_id: int | None=None, decision_id: int | None=None, conn=Depends(db)):
        return clean(showcase.query(conn,name,settings.as_of(),request_id,decision_id))

    @app.get(api + '/audit')
    def get_audit(conn=Depends(db)):
        return clean(services.audit_chain(conn))

    @app.post(api + '/audit/verify')
    def post_verify(conn=Depends(db)):
        return clean(services.verify_chain(conn))

    @app.get(api + '/users/{uid}/explain')
    def get_explain(uid: int, start: date | None = None, end: date | None = None, conn=Depends(db)):
        d = settings.as_of()
        start = start or d.replace(day=1)
        end = end or d.replace(day=calendar.monthrange(d.year, d.month)[1])
        return {'strategy':'Index illustration only · sequential scans discouraged',
                'start': start.isoformat(), 'end': end.isoformat(), 'plan': services.explain_events(conn, uid, start, end)}

    app.mount('/', StaticFiles(directory=ROOT / 'frontend', html=True), name='frontend')
    return app


def __getattr__(name):
    # `uvicorn buyorwait.api:app` builds the app lazily so importing this module needs no .env.
    if name == 'app':
        return create_app()
    raise AttributeError(name)
