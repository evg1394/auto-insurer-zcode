"""SQLite compatibility: the schema builds from the models and core queries run without PostgreSQL."""
import os
import subprocess
import sys
from datetime import date
from decimal import Decimal
from pathlib import Path
from uuid import uuid4

from sqlalchemy import create_engine, inspect, select, text
from sqlalchemy.orm import Session

from auto_insurer.db import Base, _make_engine
from auto_insurer.models import Client, IssuedPolicy
from auto_insurer.services.analytics import analytics_overview
from auto_insurer.services.storage import storage_overview

ROOT = Path(__file__).resolve().parents[1]


def _sqlite_engine(tmp_path):
    engine = create_engine(f"sqlite:///{tmp_path / 'test.db'}")
    Base.metadata.create_all(engine)
    return engine


def test_client_and_policy_roundtrip_on_sqlite(tmp_path):
    engine = _sqlite_engine(tmp_path)
    client_id = uuid4()
    with Session(engine) as session:
        client = Client(
            id=client_id, client_type="person", last_name="Иванов", first_name="Иван",
            is_nonresident=False,
        )
        session.add(client)
        session.add(IssuedPolicy(
            id=uuid4(), client_id=client_id, insurer_name="Демо", product_name="ОСАГО",
            status="active", payment_status="paid", premium_amount=Decimal(8500),
            issued_at=date(2026, 10, 5), start_date=date(2026, 10, 6),
            end_date=date(2027, 10, 5),
        ))
        session.commit()
        assert session.get(Client, client_id).last_name == "Иванов"


def test_analytics_and_storage_run_on_sqlite(tmp_path):
    engine = _sqlite_engine(tmp_path)
    with Session(engine) as session:
        client = Client(
            id=uuid4(), client_type="person", last_name="Иванов", first_name="Иван",
            is_nonresident=False,
        )
        session.add(client)
        session.add(IssuedPolicy(
            id=uuid4(), client_id=client.id, insurer_name="Демо", product_name="ОСАГО",
            status="active", payment_status="paid", premium_amount=Decimal(8500),
            issued_at=date(2026, 10, 5), start_date=date(2026, 10, 6),
            end_date=date(2027, 10, 5),
        ))
        session.commit()
        data = analytics_overview(session, today=date(2026, 11, 17))
        assert data["totals"]["active_policies"] == 1
        assert data["monthly"][-2]["policies"] == 1
        storage = storage_overview(
            session,
            documents_dir=tmp_path / "documents",
            backups_dir=tmp_path / "backups",
            imports_dir=tmp_path / "imports",
        )
        assert storage["database_bytes"] >= 0


def test_sqlite_engine_enables_wal(tmp_path):
    engine = _make_engine(f"sqlite:///{tmp_path / 'wal.db'}")
    with engine.connect() as connection:
        mode = connection.execute(text("PRAGMA journal_mode")).scalar()
    assert str(mode).lower() == "wal"


def test_backup_restore_roundtrip_on_sqlite(tmp_path):
    from auto_insurer.services.backup import build_backup, restore_backup

    engine = _sqlite_engine(tmp_path)
    client_id = uuid4()
    with Session(engine) as session:
        session.add(Client(
            id=client_id, client_type="person", last_name="Иванов", first_name="Иван",
            is_nonresident=False,
        ))
        session.add(IssuedPolicy(
            id=uuid4(), client_id=client_id, insurer_name="Демо", product_name="ОСАГО",
            status="active", payment_status="paid", premium_amount=Decimal(8500),
            issued_at=date(2026, 10, 5), start_date=date(2026, 10, 6),
            end_date=date(2027, 10, 5),
        ))
        session.commit()
        payload = build_backup(session)
        restore_backup(session, payload, safety_dir=None)
        assert session.get(Client, client_id).last_name == "Иванов"
        policy = session.scalars(select(IssuedPolicy)).one()
        assert policy.premium_amount == Decimal(8500)


def test_alembic_bootstraps_a_sqlite_database(tmp_path):
    db_path = tmp_path / "alembic.db"
    env = {
        **os.environ,
        "AUTO_INSURER_DATABASE_URL": f"sqlite:///{db_path}",
        "PYTHONIOENCODING": "utf-8",
    }
    result = subprocess.run(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=ROOT, capture_output=True, text=True, env=env, timeout=180, check=False,
    )
    assert result.returncode == 0, result.stderr[-800:]
    engine = create_engine(f"sqlite:///{db_path}")
    assert "clients" in inspect(engine).get_table_names()
    with engine.connect() as connection:
        version = connection.execute(text("SELECT version_num FROM alembic_version")).scalar()
    assert version
