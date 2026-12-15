"""Integration settings: encrypted secrets, DB-over-env resolution, offline migration SQL."""
import os
import subprocess
import sys
from types import SimpleNamespace

import pytest
from sqlalchemy.dialects import postgresql
from sqlalchemy.schema import CreateTable

from auto_insurer import config
from auto_insurer.models import IntegrationSetting
from auto_insurer.services import integrations, secrets


class FakeSession:
    def __init__(self):
        self.rows = {}
        self.commits = 0

    def get(self, model, key):
        return self.rows.get(key)

    def add(self, row):
        self.rows[row.provider] = row

    def commit(self):
        self.commits += 1


@pytest.fixture(autouse=True)
def isolated_settings(tmp_path, monkeypatch):
    monkeypatch.setenv("AUTO_INSURER_SECRET_KEY_FILE", str(tmp_path / "secret.key"))
    monkeypatch.delenv("AUTO_INSURER_SECRET_KEY", raising=False)
    monkeypatch.setenv("AUTO_INSURER_DADATA_API_KEY", "")
    monkeypatch.setenv("AUTO_INSURER_DADATA_ENABLED", "true")
    config.get_settings.cache_clear()
    yield
    config.get_settings.cache_clear()


def test_secret_round_trip_and_key_file_created(tmp_path):
    token = secrets.encrypt_secret("super-key")
    assert "super-key" not in token
    assert secrets.decrypt_secret(token) == "super-key"
    assert (tmp_path / "secret.key").exists()


def test_secret_with_changed_key_returns_none(tmp_path, monkeypatch):
    token = secrets.encrypt_secret("abc")
    (tmp_path / "secret.key").unlink()
    assert secrets.decrypt_secret(token) is None


def test_update_stores_encrypted_and_never_exposes_secret():
    session = FakeSession()
    view = integrations.update_integration(session, "dadata", secret="  tok123 ")
    row = session.rows["dadata"]
    assert row.secret_encrypted and "tok123" not in row.secret_encrypted
    assert "tok123" not in repr(view)
    assert view["configured"] and view["available"] and view["secret_source"] == "database"


def test_empty_secret_keeps_existing_and_clear_removes_it():
    session = FakeSession()
    integrations.update_integration(session, "dadata", secret="tok")
    integrations.update_integration(session, "dadata", enabled=False, secret="")
    assert session.rows["dadata"].secret_encrypted
    assert integrations.resolve_credentials(session, "dadata") == integrations.Credentials(False, "tok")
    view = integrations.clear_secret(session, "dadata")
    assert view["configured"] is False and view["available"] is False


def test_env_key_is_used_when_database_has_nothing(monkeypatch):
    monkeypatch.setenv("AUTO_INSURER_DADATA_API_KEY", "envkey")
    config.get_settings.cache_clear()
    session = FakeSession()
    assert integrations.resolve_credentials(session, "dadata").secret == "envkey"
    assert integrations.get_integration(session, "dadata")["secret_source"] == "env"


def test_unreadable_database_secret_falls_back_without_error():
    session = FakeSession()
    session.rows["dadata"] = SimpleNamespace(
        provider="dadata", enabled=True, secret_encrypted="not-a-token"
    )
    assert integrations.resolve_credentials(session, "dadata").secret is None


def test_unknown_provider_rejected():
    with pytest.raises(integrations.UnknownProvider):
        integrations.get_integration(FakeSession(), "nope")


def test_record_check_truncates_message():
    session = FakeSession()
    view = integrations.record_check(session, "dadata", False, "x" * 500)
    assert view["last_check_ok"] is False and len(session.rows["dadata"].last_check_message) == 300


def test_table_compiles_for_postgresql_without_secret_in_defaults():
    sql = str(CreateTable(IntegrationSetting.__table__).compile(dialect=postgresql.dialect()))
    assert "secret_encrypted TEXT" in sql and "provider VARCHAR(50)" in sql


def test_migration_0030_offline_sql():
    out = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "0029_quote_sent_to_client:head", "--sql"],
        capture_output=True, text=True, check=False,
        encoding="utf-8", errors="replace",
        env={
            "AUTO_INSURER_DATABASE_URL": "postgresql+psycopg://u:p@localhost/db",
            "PATH": os.environ.get("PATH", ""),
            "SYSTEMROOT": os.environ.get("SYSTEMROOT", ""),
            "PYTHONIOENCODING": "utf-8",
        },
    )
    assert out.returncode == 0, out.stderr
    assert "CREATE TABLE integration_settings" in out.stdout
