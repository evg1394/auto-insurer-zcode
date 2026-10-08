from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session, selectinload

from ..models import Client, DriverLicense, DriverLicenseCategory
from ..schemas import DriverLicenseCreate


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
    license_record.categories.clear()
    license_record.categories.extend(
        DriverLicenseCategory(
            category=category.category,
            experience_start_date=category.experience_start_date,
            expiry_date=category.expiry_date,
            restrictions=category.restrictions,
        )
        for category in data.categories
    )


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
    session: Session, client_id: UUID, data: DriverLicenseCreate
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
    session.commit()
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


def archive_driver_license(session: Session, license_id: UUID) -> bool:
    license_record = session.scalar(select(DriverLicense).where(DriverLicense.id == license_id))
    if license_record is None:
        return False
    session.delete(license_record)
    session.commit()
    return True
