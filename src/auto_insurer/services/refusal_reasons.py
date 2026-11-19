"""Configurable refusal reasons: list, add, rename, switch off and delete."""
from __future__ import annotations

from uuid import UUID

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from ..models import RefusalReason
from ..schemas import RefusalReasonCreate, RefusalReasonUpdate


def list_refusal_reasons(session: Session, *, active_only: bool = False) -> list[RefusalReason]:
    statement = select(RefusalReason).order_by(RefusalReason.sort_order, RefusalReason.label)
    if active_only:
        statement = statement.where(RefusalReason.is_active.is_(True))
    return list(session.scalars(statement).all())


def get_refusal_reason(session: Session, reason_id: UUID) -> RefusalReason | None:
    return session.get(RefusalReason, reason_id)


def _commit(session: Session) -> None:
    try:
        session.commit()
    except IntegrityError as error:
        session.rollback()
        raise ValueError("Такая причина уже есть.") from error


def create_refusal_reason(session: Session, data: RefusalReasonCreate) -> RefusalReason:
    reason = RefusalReason(label=data.label, is_active=data.is_active, sort_order=data.sort_order)
    session.add(reason)
    _commit(session)
    session.refresh(reason)
    return reason


def update_refusal_reason(
    session: Session, reason_id: UUID, data: RefusalReasonUpdate
) -> RefusalReason | None:
    reason = get_refusal_reason(session, reason_id)
    if reason is None:
        return None
    if data.label is not None:
        reason.label = data.label
    if data.is_active is not None:
        reason.is_active = data.is_active
    if data.sort_order is not None:
        reason.sort_order = data.sort_order
    _commit(session)
    session.refresh(reason)
    return reason


def delete_refusal_reason(session: Session, reason_id: UUID) -> bool:
    reason = get_refusal_reason(session, reason_id)
    if reason is None:
        return False
    session.delete(reason)
    session.commit()
    return True
