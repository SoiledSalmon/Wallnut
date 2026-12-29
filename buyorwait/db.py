"""PostgreSQL and MongoDB connections."""
from __future__ import annotations

import atexit
from decimal import Decimal
import json
import threading
from pathlib import Path

import psycopg
import pymongo
from psycopg.rows import dict_row
from psycopg.types.json import set_json_loads

from .config import ROOT

SCHEMA = ROOT / 'db' / 'schema.sql'
OUTLOOK = ROOT / 'db' / 'outlook.sql'
PLANNER = ROOT / 'db' / 'planner.sql'
SHOWCASE = ROOT / 'db' / 'showcase.sql'
TRANSACTIONS = ROOT / 'db' / 'transactions.sql'
_inmemory = None
_lock = threading.Lock()


def pg_connect(url: str) -> psycopg.Connection:
    # autocommit: reads never hold a transaction open, so every `with conn.transaction()` is a real BEGIN/COMMIT
    conn = psycopg.connect(url, row_factory=dict_row, autocommit=True)
    set_json_loads(lambda raw: json.loads(raw, parse_float=Decimal), conn)
    return conn


def run_sql_file(conn: psycopg.Connection, path: Path) -> None:
    conn.execute(path.read_text(encoding='utf-8'))
    conn.commit()


def reset_postgres(conn: psycopg.Connection) -> None:
    conn.execute('DROP SCHEMA public CASCADE')
    conn.execute('CREATE SCHEMA public')
    conn.commit()
    run_sql_file(conn, SCHEMA)
    run_sql_file(conn, OUTLOOK)
    run_sql_file(conn, PLANNER)
    run_sql_file(conn, TRANSACTIONS)
    run_sql_file(conn, SHOWCASE)


def mongo_client(url: str) -> pymongo.MongoClient:
    if url:
        return pymongo.MongoClient(url)
    global _inmemory
    with _lock:
        if _inmemory is None:
            # shortcut: in-memory mongod (data lost on exit); set MONGO_URL for a real server.
            import pymongo_inmemory
            _inmemory = pymongo_inmemory.MongoClient()
            atexit.register(_inmemory.close)  # stop mongod before its temp dir is removed (Windows file lock)
        return _inmemory


def mongo_db(client: pymongo.MongoClient):
    return client['buyorwait']
