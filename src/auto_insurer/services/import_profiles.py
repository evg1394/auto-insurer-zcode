"""Saved column mappings for a recurring import source.

A profile keeps the agent from mapping the same Excel/CSV columns again: it stores field → header names and the
import options, and applies them to a new file when the headers match (case and punctuation do not matter).
"""
from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..models import ImportProfile
from ..schemas import ImportProfileCreate, ImportProfileUpdate
from .imports import FIELDS, _norm_header


def list_import_profiles(session: Session, kind: str | None = None) -> list[ImportProfile]:
    statement = select(ImportProfile).order_by(ImportProfile.name)
    if kind:
        statement = statement.where(ImportProfile.kind == kind)
    return list(session.scalars(statement).all())


def get_import_profile(session: Session, profile_id: UUID) -> ImportProfile | None:
    return session.get(ImportProfile, profile_id)


def _commit(session: Session) -> None:
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise ValueError("Профиль с таким названием уже есть.") from error


def create_import_profile(session: Session, data: ImportProfileCreate) -> ImportProfile:
    profile = ImportProfile(
        name=data.name, kind=data.kind, mapping=data.mapping, options=data.options
    )
    session.add(profile)
    _commit(session)
    session.refresh(profile)
    return profile


def update_import_profile(
    session: Session, profile_id: UUID, data: ImportProfileUpdate
) -> ImportProfile | None:
    profile = get_import_profile(session, profile_id)
    if profile is None:
        return None
    if data.name is not None:
        profile.name = data.name
    if data.kind is not None:
        profile.kind = data.kind
    if data.mapping is not None:
        profile.mapping = data.mapping
    if data.options is not None:
        profile.options = data.options
    _commit(session)
    session.refresh(profile)
    return profile


def delete_import_profile(session: Session, profile_id: UUID) -> bool:
    profile = get_import_profile(session, profile_id)
    if profile is None:
        return False
    session.delete(profile)
    session.commit()
    return True


def apply_profile_mapping(
    mapping: dict[str, str], headers: list[str]
) -> tuple[dict[str, str], list[str]]:
    """Map the saved header names onto this file; return the mapping and the headers that are missing."""
    available = {_norm_header(header): header for header in headers}
    applied: dict[str, str] = {}
    missing: list[str] = []
    for field, header in mapping.items():
        actual = available.get(_norm_header(header))
        if actual is None:
            missing.append(header)
        else:
            applied[field] = actual
    return applied, missing


def profile_field_keys(kind: str) -> set[str]:
    return {item.key for item in FIELDS.get(kind, ())}
