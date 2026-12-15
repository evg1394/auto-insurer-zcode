"""Atomic «save the whole request» path: schema, routes, single commit and DB behaviour.

The DB-level tests run against a disposable PostgreSQL schema and are skipped unless
TEST_DATABASE_URL is set, like the other PostgreSQL tests in this repository.
"""
import os
from datetime import date
from pathlib import Path
from uuid import uuid4

import pytest
from sqlalchemy import create_engine, func, select, text
from sqlalchemy.orm import sessionmaker

from auto_insurer.db import Base
from auto_insurer.models import Client, InsuranceRequest, RequestDataSnapshot, RequestParticipant
from auto_insurer.schemas import RequestFullParticipant, RequestFullSave

ROOT = Path(__file__).resolve().parents[1]


def test_full_save_schema_carries_the_whole_form():
    client_id = uuid4()
    data = RequestFullSave(
        insurance_type="osago", status="draft",
        participants=[RequestFullParticipant(client_id=client_id, role="policyholder", is_primary=True)],
        objects=[],
        selected_document_ids=[uuid4()],
        take_snapshot=True,
    )
    assert data.participants[0].role == "policyholder"
    assert data.take_snapshot is True


def test_full_save_routes_are_registered():
    from auto_insurer.api import app

    paths = app.openapi()["paths"]
    assert "/api/requests/{request_id}/full" in paths
    assert "/api/clients/{client_id}/requests/full" in paths


def test_full_save_service_commits_only_once():
    source = (ROOT / "src/auto_insurer/services/requests.py").read_text(encoding="utf-8")
    start = source.index("def save_request_full(")
    body = source[start:source.find("\n\ndef ", start)]
    assert body.count("session.commit()") == 1


@pytest.fixture()
def database():
    url = os.environ.get("TEST_DATABASE_URL")
    if not url:
        pytest.skip("TEST_DATABASE_URL is not set")
    schema = f"check_{uuid4().hex[:8]}"
    admin = create_engine(url)
    with admin.connect() as connection:
        connection.execute(text(f'CREATE SCHEMA "{schema}"'))
        connection.commit()
    engine = create_engine(f"{url}?options=-csearch_path%3D{schema}")
    Base.metadata.create_all(engine)
    try:
        yield sessionmaker(bind=engine)
    finally:
        engine.dispose()
        with admin.connect() as connection:
            connection.execute(text(f'DROP SCHEMA "{schema}" CASCADE'))
            connection.commit()
        admin.dispose()


def _client(session):
    client = Client(
        id=uuid4(), client_type="person", last_name="Иванов", first_name="Иван",
        middle_name=None, is_nonresident=False,
    )
    session.add(client)
    session.commit()
    return client


def _payload(client_id, **overrides):
    values = {
        "insurance_type": "osago", "source": "manual", "title": "ОСАГО",
        "start_date": date(2026, 12, 1), "end_date": date(2027, 11, 30),
        "participants": [
            RequestFullParticipant(client_id=client_id, role="policyholder", is_primary=True)
        ],
    }
    values.update(overrides)
    return RequestFullSave(**values)


def test_full_save_upserts_participants_and_appends_a_snapshot(database):
    from auto_insurer.services.requests import save_request_full

    session = database()
    client = _client(session)
    created = save_request_full(session, client_id=client.id, data=_payload(client.id))
    assert created is not None
    request_id = created.id

    save_request_full(session, request_id=request_id, data=_payload(client.id))

    participants = session.scalars(
        select(RequestParticipant).where(RequestParticipant.request_id == request_id)
    ).all()
    assert len(participants) == 1 and participants[0].ended_at is None
    snapshots = session.scalars(
        select(RequestDataSnapshot).where(RequestDataSnapshot.request_id == request_id)
    ).all()
    assert len(snapshots) == 2


def test_full_save_rolls_back_when_a_midway_validation_fails(database):
    from auto_insurer.services.requests import save_request_full

    session = database()
    client = _client(session)
    with pytest.raises(ValueError):
        save_request_full(
            session, client_id=client.id,
            data=_payload(client.id, selected_document_ids=[uuid4()]),
        )
    session.rollback()
    assert session.scalar(select(func.count()).select_from(InsuranceRequest)) == 0
