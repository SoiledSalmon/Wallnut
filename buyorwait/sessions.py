"""One temporary SQL schema and Mongo database per opaque browser session."""
import hashlib
import re
import secrets

from psycopg import sql

from .db import OUTLOOK, PLANNER, SCHEMA, TRANSACTIONS, SHOWCASE
from .extract import RuleExtractor
from .gate import process_evidence
from .seed import seed
from .services import decide

CLEANUP_SECONDS = 60
MAX_SESSIONS = 16


class CapacityError(Exception):
    pass


def initialize(conn):
    with conn.transaction():
        conn.execute("SELECT pg_advisory_xact_lock(72495021)")
        conn.execute("""
            CREATE SCHEMA IF NOT EXISTS wallnut;
            CREATE TABLE IF NOT EXISTS wallnut.sessions (
                name text PRIMARY KEY CHECK (name ~ '^wn_[0-9a-f]{48}$'),
                expires_at timestamptz NOT NULL
            );
            ALTER TABLE wallnut.sessions ADD COLUMN IF NOT EXISTS ai_calls integer NOT NULL DEFAULT 0;
            ALTER TABLE wallnut.sessions ADD COLUMN IF NOT EXISTS writes integer NOT NULL DEFAULT 0;
            ALTER TABLE wallnut.sessions ADD COLUMN IF NOT EXISTS upload_bytes bigint NOT NULL DEFAULT 0;
            CREATE TABLE IF NOT EXISTS wallnut.ai_daily (
                day date PRIMARY KEY, calls integer NOT NULL
            )
        """)


def namespace(token):
    if not token or not re.fullmatch('[0-9a-f]{64}', token):
        return None
    return 'wn_' + hashlib.sha256(token.encode()).hexdigest()[:48]


def lock(conn, name, *, wait=True):
    # Session locks survive the financial services' independent commits and rollbacks.
    if wait:
        conn.execute("SET lock_timeout = '10s'")
        conn.execute("SELECT pg_advisory_lock(hashtextextended(%s, 0))", (name,))
        return True
    return conn.execute("SELECT pg_try_advisory_lock(hashtextextended(%s, 0)) AS ok", (name,)).fetchone()['ok']


def select_schema(conn, name):
    conn.execute(sql.SQL('SET search_path TO {}').format(sql.Identifier(name)))


def resume(conn, client, token):
    name = namespace(token)
    if not name:
        return None
    lock(conn, name)
    row = conn.execute('SELECT expires_at FROM wallnut.sessions WHERE name=%s AND expires_at > now()',
                       (name,)).fetchone()
    if not row:
        return None
    select_schema(conn, name)
    installed = conn.execute("""SELECT to_regprocedure('fn_month(integer,date)') AS dashboard,
                                       to_regprocedure('fn_spending_caps(integer,date)') AS planner,
                                       to_regclass('v_transaction_state') AS ledger,
                                       to_regprocedure('fn_ledger_snapshot(integer,date)') AS showcase""").fetchone()
    if not installed['dashboard']:
        conn.execute(OUTLOOK.read_text(encoding='utf-8'))
    if not installed['planner']:
        conn.execute(PLANNER.read_text(encoding='utf-8'))
    if not installed['ledger']:
        conn.execute(TRANSACTIONS.read_text(encoding='utf-8'))
    if not installed['showcase']:
        conn.execute(SHOWCASE.read_text(encoding='utf-8-sig'))
    if not client[name].raw_evidence.find_one({}, {'_id': 1}):
        # A local in-memory evidence store can disappear between server runs.
        return None
    return row['expires_at']


def create(conn, client, settings, previous=None):
    token = secrets.token_hex(32)
    name = namespace(token)
    lock(conn, name)
    # Register unfinished work as expired. A crash leaves it eligible for cleanup.
    with conn.transaction():
        if settings.public:
            conn.execute('SELECT pg_advisory_xact_lock(72495022)')
            count = conn.execute('SELECT count(*) AS n FROM wallnut.sessions WHERE name IS DISTINCT FROM %s',
                                 (previous,)).fetchone()['n']
            if count >= MAX_SESSIONS:
                raise CapacityError('Wallnut is at capacity. Please try again later.')
        conn.execute(sql.SQL('CREATE SCHEMA {}').format(sql.Identifier(name)))
        conn.execute('INSERT INTO wallnut.sessions(name,expires_at) VALUES (%s, now())', (name,))
    select_schema(conn, name)
    conn.execute(SCHEMA.read_text(encoding='utf-8'))
    conn.execute(OUTLOOK.read_text(encoding='utf-8'))
    conn.execute(PLANNER.read_text(encoding='utf-8'))
    conn.execute(TRANSACTIONS.read_text(encoding='utf-8'))
    conn.execute(SHOWCASE.read_text(encoding='utf-8-sig'))
    mongo = client[name]
    info = seed(conn, mongo, settings.as_of(), reset=False)
    mongo.raw_evidence.update_many({}, {'$set': {'prepared': True}})
    expected = ['PASSED'] * (len(info['inbox']) - 2) + ['REJECTED', 'HELD']
    for eid, status in zip(info['inbox'], expected, strict=True):
        result = process_evidence(conn, mongo, RuleExtractor(), eid, settings.as_of())
        if result['candidate']['validation']['result'] != status:
            raise RuntimeError('Incomplete sample evidence')
    # Build the opening history only after every source has been reconciled.
    for request_id in (2, 3, 1):
        decide(conn, request_id, settings.as_of())
    with conn.transaction():
        expires = conn.execute("""
            UPDATE wallnut.sessions SET expires_at = now() + make_interval(mins => %s)
            WHERE name=%s RETURNING expires_at
        """, (settings.session_minutes, name)).fetchone()['expires_at']
        if previous:
            conn.execute('UPDATE wallnut.sessions SET expires_at=now() WHERE name=%s', (previous,))
    return token, expires


def discard(conn, client, name):
    if not re.fullmatch('wn_[0-9a-f]{48}', name):
        raise ValueError('Invalid demo namespace')
    client.drop_database(name)
    with conn.transaction():
        conn.execute(sql.SQL('DROP SCHEMA IF EXISTS {} CASCADE').format(sql.Identifier(name)))
        conn.execute('DELETE FROM wallnut.sessions WHERE name=%s', (name,))


def cleanup(conn, client):
    rows = conn.execute('SELECT name FROM wallnut.sessions WHERE expires_at <= now()').fetchall()
    for row in rows:
        name = row['name']
        if not lock(conn, name, wait=False):
            continue
        try:
            if conn.execute('SELECT 1 FROM wallnut.sessions WHERE name=%s AND expires_at <= now()',
                            (name,)).fetchone():
                discard(conn, client, name)
        finally:
            conn.execute('SELECT pg_advisory_unlock(hashtextextended(%s, 0))', (name,))
