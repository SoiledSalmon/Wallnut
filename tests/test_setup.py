from hashlib import sha256
from datetime import date
from pathlib import Path

import pytest

from buyorwait.config import load_settings

ROOT = Path(__file__).resolve().parents[1]


def test_launcher_rechecks_installed_versions(tmp_path, monkeypatch):
    import json
    import dev

    monkeypatch.setattr(dev, 'LOCAL', tmp_path)
    monkeypatch.setattr(dev, 'PG', tmp_path)
    (tmp_path / 'pg_ctl.exe').touch()
    assert not dev.dependencies_ready()
    for name, version in dev.PACKAGES.items():
        manifest = tmp_path / 'node_modules' / name / 'package.json'
        manifest.parent.mkdir(parents=True)
        manifest.write_text(json.dumps({'version':version}))
    assert dev.dependencies_ready()
    manifest.write_text('{"version":"old"}')
    assert not dev.dependencies_ready()


def test_seed_cli_requires_persistent_evidence_before_reset(monkeypatch, capsys):
    from buyorwait import seed

    monkeypatch.setenv('MONGO_URL', '')
    monkeypatch.setattr('sys.argv', ['seed', '--reset'])
    monkeypatch.setattr(seed, 'pg_connect', lambda url: pytest.fail('unexpected PostgreSQL access'))
    with pytest.raises(SystemExit) as error:
        seed.main()
    assert error.value.code == 2
    assert 'MONGO_URL' in capsys.readouterr().err


def test_schema_loads_sixteen_tables(pg):
    n = pg.execute("SELECT count(*) AS n FROM information_schema.tables "
                   "WHERE table_schema='public' AND table_type='BASE TABLE'").fetchone()['n']
    assert n == 16


def test_mongo_in_memory_ping(mongo):
    assert mongo.command('ping')['ok'] == 1


def test_settings_defaults(monkeypatch):
    for k in ('MONGO_URL', 'EXTRACTOR', 'AS_OF_DATE'):
        monkeypatch.delenv(k, raising=False)
    monkeypatch.setenv('MONGO_URL', '')
    monkeypatch.setenv('AS_OF_DATE', '2026-11-20')
    s = load_settings()
    assert s.extractor == 'rules' and s.mongo_url == '' and s.as_of() == date(2026, 11, 20)


def test_settings_blank_as_of_is_today(monkeypatch):
    monkeypatch.setenv('AS_OF_DATE', '')
    assert load_settings().as_of() == date.today()


def test_original_sql_files_are_verbatim():
    # Byte fingerprints of the academic scripts at b45c761.
    expected = {
        'schema.sql': '4507a3433e630d81ea0aac4ce6eb4cf24838d8217dffae12825518fb18c7c00e',
        'test_data.sql': '8dc2a5744633ee974177711d7b0abaa41cdfedb891309f755f87eed031a312dc',
        'run_tests.sql': '46bcdedca8fc20c7684cb61b8f47a872b1e80e98069000da8e0ca65384f59062',
    }
    for name, digest in expected.items():
        assert sha256((ROOT / 'db' / name).read_bytes()).hexdigest() == digest, name
