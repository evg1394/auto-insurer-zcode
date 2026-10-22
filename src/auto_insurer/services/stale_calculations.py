from __future__ import annotations

from datetime import UTC, date, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from ..models import CalculationAttempt, InsuranceRequest, IssuedPolicy


def cleanup_stale_calculations(session: Session, today: date | None = None) -> dict[str, int]:
    """Remove calculation attempts that predate a request/policy effective date.

    Future-start policies deliberately preserve quote history. When no policy exists,
    an elapsed request start date triggers cleanup and marks the request for recalculation.
    Fresh attempts created after the cutoff are retained, so this can run repeatedly.
    """
    today = today or datetime.now(UTC).date()
    requests = session.scalars(select(InsuranceRequest)).all()
    deleted_attempts = 0
    marked_for_recalculation = 0

    for request in requests:
        policies = session.scalars(
            select(IssuedPolicy).where(IssuedPolicy.request_id == request.id)
        ).all()
        if policies:
            # Preserve history while any linked policy has not reached its effective date.
            # A request may have multiple policies; an older policy must not invalidate
            # calculations that are still relevant to a future-dated policy.
            if any(policy.start_date > today for policy in policies):
                continue
            cutoff = min(policy.start_date for policy in policies)
            needs_recalculation = False
        else:
            if request.start_date is None or request.start_date > today:
                continue
            cutoff = request.start_date
            needs_recalculation = True

        attempts = session.scalars(
            select(CalculationAttempt).where(
                CalculationAttempt.request_id == request.id,
                func.date(CalculationAttempt.started_at) <= cutoff,
            )
        ).all()
        if not attempts:
            continue
        for attempt in attempts:
            session.delete(attempt)
        deleted_attempts += len(attempts)
        if needs_recalculation and not request.needs_fresh_calculation:
            request.needs_fresh_calculation = True
            marked_for_recalculation += 1

    if deleted_attempts or marked_for_recalculation:
        session.commit()
    return {"deleted_attempts": deleted_attempts, "marked_for_recalculation": marked_for_recalculation}
