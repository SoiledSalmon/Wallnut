"""Windows x64 development launcher. Own only local data under .wallnut."""
import argparse
import json
from contextlib import contextmanager
import os
from pathlib import Path
import secrets
import socket
import subprocess
import sys
import threading
import time
import webbrowser

import psycopg
import pymongo
import uvicorn

from buyorwait.api import create_app
from dataclasses import replace
from buyorwait.config import ROOT, Settings, load_settings

LOCAL = ROOT / '.wallnut'
PG = LOCAL / 'node_modules/@embedded-postgres/windows-x64/native/bin'
PACKAGES = {'@embedded-postgres/windows-x64': '16.16.0-beta.19', 'playwright-core': '1.66.1', 'axe-core': '4.11.1'}
HOST = '127.0.0.1'


def dependencies_ready():
    try:
        return (PG / 'pg_ctl.exe').is_file() and all(
            json.loads((LOCAL / 'node_modules' / name / 'package.json').read_text(encoding='utf8')).get('version') == version
            for name, version in PACKAGES.items())
    except (FileNotFoundError, json.JSONDecodeError):
        return False


def password(name):
    path = LOCAL / name
    if not path.exists():
        with path.open('x') as stream:
            stream.write(secrets.token_hex(32))
    return path.read_text().strip()


@contextmanager
def postgres():
    data = LOCAL / 'pg'
    url = f'postgresql://wallnut:{password("pg.key")}@{HOST}:55927/'
    if not (data / 'PG_VERSION').exists():
        subprocess.run([PG / 'initdb.exe', '-D', data, '-U', 'wallnut', '-A', 'scram-sha-256',
                        '--pwfile', LOCAL / 'pg.key', '-E', 'UTF8', '--locale=C'], check=True)
    ctl = [PG / 'pg_ctl.exe', '-D', data]
    running = subprocess.run([*ctl, 'status'], stdout=subprocess.DEVNULL).returncode == 0
    if not running:
        subprocess.run([*ctl, '-l', LOCAL / 'pg.log', '-o', f'-p 55927 -h {HOST}', 'start'],
                       creationflags=subprocess.CREATE_NEW_PROCESS_GROUP, check=True)
    try:
        with psycopg.connect(url + 'postgres', autocommit=True) as conn:
            if not Path(conn.execute('SHOW data_directory').fetchone()[0]).samefile(data):
                raise RuntimeError('Unexpected PostgreSQL instance')
            if not conn.execute("SELECT 1 FROM pg_database WHERE datname='wallnut'").fetchone():
                conn.execute('CREATE DATABASE wallnut')
        yield url
    finally:
        if not running and (data / 'postmaster.pid').exists():
            subprocess.run([*ctl, 'stop', '-m', 'fast'], check=True)


@contextmanager
def mongo():
    from pymongo_inmemory.context import Context
    from pymongo_inmemory.downloader import download

    data = LOCAL / 'mongo'
    data.mkdir(exist_ok=True)
    key = password('mongo.key')
    address = f'{HOST}:27927'
    uri = f'mongodb://wallnut:{key}@{address}/admin'
    binary = Path(download(Context())) / 'mongod.exe'
    process = subprocess.Popen([binary, '--auth', '--dbpath', data, '--logpath', LOCAL / 'mongo.log',
                                '--bind_ip', HOST, '--port', '27927'], creationflags=subprocess.CREATE_NO_WINDOW)
    try:
        with pymongo.MongoClient('mongodb://' + address, serverSelectionTimeoutMS=15000) as bootstrap:
            bootstrap.admin.command('ping')
            if process.poll() is not None:
                raise RuntimeError('MongoDB failed to start. See .wallnut/mongo.log')
            if not (data / '.initialized').exists():
                bootstrap.admin.command('createUser', 'wallnut', pwd=key,
                                        roles=['readWriteAnyDatabase', 'dbAdminAnyDatabase', 'hostManager'])
                (data / '.initialized').touch()
        with pymongo.MongoClient(uri) as client:
            client.admin.command('ping')
            try:
                yield uri
            finally:
                try:
                    client.admin.command('shutdown', force=True)
                except pymongo.errors.AutoReconnect:
                    pass
    finally:
        try:
            process.wait(timeout=10)
        except subprocess.TimeoutExpired:
            process.terminate()
            process.wait()


def serve(url, uri, mode):
    from release import public_settings
    settings = public_settings(Settings(url,uri,'rules','',None,session_minutes=30)) if mode=='browser' else replace(
        load_settings(), postgres_url=url, mongo_url=uri)
    app = create_app(settings)
    server = uvicorn.Server(uvicorn.Config(app, host=HOST, port=8000, access_log=False))
    thread = threading.Thread(target=server.run)
    thread.start()
    try:
        while thread.is_alive() and not server.started:
            time.sleep(.1)
        if not server.started:
            raise RuntimeError('Server failed to start')
        if mode == 'browser':
            subprocess.run(['node', 'tests/browser.cjs'], check=True)
        else:
            if mode == 'open':
                webbrowser.open('http://127.0.0.1:8000/')
            while thread.is_alive():
                time.sleep(.25)
    except KeyboardInterrupt:
        print('Stopping Wallnut…')
    finally:
        server.should_exit = True
        thread.join()


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('mode', nargs='?', choices=['open', 'serve', 'test', 'browser'], default='open')
    mode = parser.parse_args().mode
    if mode != 'test':
        for port in (8000, 27927):
            with socket.socket() as probe:
                if probe.connect_ex((HOST, port)) == 0:
                    sys.exit(f'Port {port} is in use. Stop any previous Wallnut window first.')
    LOCAL.mkdir(exist_ok=True)
    if not dependencies_ready():
        subprocess.run(['npm.cmd', 'install', '--prefix', '.wallnut', '--ignore-scripts', '--no-audit', '--no-fund',
                        *(f'{name}@{version}' for name, version in PACKAGES.items())], check=True)
    with postgres() as url:
        if mode == 'test':
            os.environ.update(TEST_POSTGRES_URL=url + 'wallnut_test', EXTRACTOR='rules')
            return subprocess.call([sys.executable, '-m', 'pytest', '-q', '-rs', '--tb=short'])
        with mongo() as uri:
            database='wallnut'
            if mode=='browser':
                database='wallnut_browser'
                with psycopg.connect(url+'postgres',autocommit=True) as admin:
                    if not admin.execute("SELECT 1 FROM pg_database WHERE datname='wallnut_browser'").fetchone():
                        admin.execute('CREATE DATABASE wallnut_browser')
            serve(url+database,uri,mode)


if __name__ == '__main__':
    sys.exit(main())
