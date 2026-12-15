from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from ..models import Client, DriverLicense, DriverLicenseCategory
from ..schemas import DriverLicenseCategoryCreate, DriverLicenseCreate


def list_driver_licenses(session: Session, client_id: UUID) -> list[DriverLicense]:
    statement = (
        select(DriverLicense)
        .where(DriverLicense.client_id == client_id)
        .options(selectinload(DriverLicense.categories))
        .order_by(DriverLicense.is_current.desc(), DriverLicense.issue_date.desc())
    )
    return list(session.scalars(statement).unique().all())


def get_driver_license(session: Session, license_id: UUID) -> DriverLicense | None:
    statement = (
        select(DriverLicense)
        .where(DriverLicense.id == license_id)
        .options(selectinload(DriverLicense.categories))
    )
    return session.scalar(statement)


def _replace_categories(
    license_record: DriverLicense, data: DriverLicenseCreate
) -> None:
    # Reuse the rows of categories that stay: inserting a new row with the same category before the old
    # one is deleted violates uq_driver_license_category.
    existing = {item.category: item for item in license_record.categories}
    for category in data.categories:
        record = existing.pop(category.category, None)
        if record is None:
            license_record.categories.append(
                DriverLicenseCategory(
                    category=category.category,
                    experience_start_date=category.experience_start_date,
                    expiry_date=category.expiry_date,
                    restrictions=category.restrictions,
                )
            )
            continue
        record.experience_start_date = category.experience_start_date
        record.expiry_date = category.expiry_date
        record.restrictions = category.restrictions
    for leftover in existing.values():
        license_record.categories.remove(leftover)


def _apply_license_data(
    license_record: DriverLicense, data: DriverLicenseCreate
) -> None:
    license_record.is_foreign = data.is_foreign
    license_record.license_country = data.license_country
    license_record.series = data.series
    license_record.number = data.number
    license_record.issue_date = data.issue_date
    license_record.expiry_date = data.expiry_date
    license_record.issued_by = data.issued_by
    license_record.holder_last_name = data.holder_last_name
    license_record.holder_first_name = data.holder_first_name
    license_record.holder_middle_name = data.holder_middle_name
    license_record.notes = data.notes
    _replace_categories(license_record, data)


def create_driver_license(
    session: Session, client_id: UUID, data: DriverLicenseCreate, *, commit: bool = True
) -> DriverLicense | None:
    client = session.scalar(select(Client).where(Client.id == client_id, Client.archived_at.is_(None)))
    if client is None:
        return None

    if data.is_current:
        session.execute(
            update(DriverLicense)
            .where(DriverLicense.client_id == client_id, DriverLicense.is_current.is_(True))
            .values(is_current=False)
        )

    license_record = DriverLicense(client_id=client_id, is_current=data.is_current)
    _apply_license_data(license_record, data)
    session.add(license_record)
    if commit:
        session.commit()
    else:
        session.flush()
    return get_driver_license(session, license_record.id)


def update_driver_license(
    session: Session, license_id: UUID, data: DriverLicenseCreate
) -> DriverLicense | None:
    license_record = get_driver_license(session, license_id)
    if license_record is None:
        return None

    if data.is_current:
        session.execute(
            update(DriverLicense)
            .where(
                DriverLicense.client_id == license_record.client_id,
                DriverLicense.id != license_id,
                DriverLicense.is_current.is_(True),
            )
            .values(is_current=False)
        )

    license_record.is_current = data.is_current
    _apply_license_data(license_record, data)
    session.commit()
    return get_driver_license(session, license_id)




def delete_driver_license(session: Session, license_id: UUID) -> bool:
    license_record = get_driver_license(session, license_id)
    if license_record is None:
        return False
    session.delete(license_record)
    session.commit()
    return True


def _request_license_payload(role_data: dict | None) -> DriverLicenseCreate | None:
    """Build a current-licence payload from a request driver's saved role data."""
    if not isinstance(role_data, dict):
        return None
    number = (role_data.get("license_number") or "").strip()
    issue_date = role_data.get("license_issue_date")
    if not number or not issue_date:
        return None
    dates = role_data.get("category_experience_start_dates") or {}
    categories = [
        DriverLicenseCategoryCreate(category=category, experience_start_date=value)
        for category, value in dates.items()
        if category in {"A", "B", "C", "D"} and value
    ]
    return DriverLicenseCreate(
        is_current=True,
        is_foreign=bool(role_data.get("is_foreign")),
        license_country=role_data.get("license_country"),
        series=role_data.get("license_series"),
        number=number,
        issue_date=issue_date,
        categories=categories,
    )


def _same_current_license(current: DriverLicense, payload: DriverLicenseCreate) -> bool:
    same = (
        current.is_foreign, current.license_country, current.series, current.number, current.issue_date,
    ) == (
        payload.is_foreign, payload.license_country, payload.series, payload.number, payload.issue_date,
    )
    if not same:
        return False
    current_categories = {
        (item.category, item.experience_start_date) for item in current.categories
    }
    payload_categories = {
        (item.category, item.experience_start_date) for item in payload.categories
    }
    return current_categories == payload_categories


def save_current_driver_license_from_request(
    session: Session, client_id: UUID, role_data: dict | None, *, commit: bool = True
) -> DriverLicense | None:
    """Keep the client card's current licence in sync with what the agent entered in a request.

    Identical data is left alone; changed data becomes a new current licence and the previous one stays in
    history. Returns the current licence (existing or created), or None when the request has no licence data.
    """
    payload = _request_license_payload(role_data)
    if payload is None:
        return None
    client = session.scalar(
        select(Client).where(Client.id == client_id, Client.archived_at.is_(None))
    )
    if client is None:
        return None
    current = next((item for item in list_driver_licenses(session, client_id) if item.is_current), None)
    if current is not None and _same_current_license(current, payload):
        return current
    if (
        current is not None
        and current.issue_date is not None
        and payload.issue_date is not None
        and payload.issue_date < current.issue_date
    ):
        # The request was built from an older licence: keep the fresher one already on the card.
        return current
    payload.holder_last_name = client.last_name
    payload.holder_first_name = client.first_name
    payload.holder_middle_name = client.middle_name
    return create_driver_license(session, client_id, payload, commit=commit)
