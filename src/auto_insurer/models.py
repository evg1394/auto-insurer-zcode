from __future__ import annotations

from datetime import date, datetime
from decimal import Decimal
from uuid import UUID, uuid4

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.dialects.postgresql import UUID as PGUUID
from sqlalchemy.orm import Mapped, mapped_column, relationship

from .db import Base


class Client(Base):
    __tablename__ = "clients"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    client_type: Mapped[str] = mapped_column(String(20), nullable=False, default="person")
    last_name: Mapped[str | None] = mapped_column(String(100))
    first_name: Mapped[str | None] = mapped_column(String(100))
    middle_name: Mapped[str | None] = mapped_column(String(100))
    birth_date: Mapped[date | None] = mapped_column(Date)
    gender: Mapped[str | None] = mapped_column(String(20))
    passport_series: Mapped[str | None] = mapped_column(String(20))
    passport_number: Mapped[str | None] = mapped_column(String(50))
    passport_issue_date: Mapped[date | None] = mapped_column(Date)
    passport_issued_by: Mapped[str | None] = mapped_column(String(255))
    passport_department_code: Mapped[str | None] = mapped_column(String(20))
    is_nonresident: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    organization_name: Mapped[str | None] = mapped_column(String(255))
    legal_form: Mapped[str | None] = mapped_column(String(50))
    tax_id: Mapped[str | None] = mapped_column(String(32))
    is_sole_proprietor: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    snils: Mapped[str | None] = mapped_column(String(20))
    comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    contacts: Mapped[list[ClientContact]] = relationship(
        back_populates="client", cascade="all, delete-orphan"
    )
    requests: Mapped[list[InsuranceRequest]] = relationship(back_populates="client")
    vehicle_links: Mapped[list[ClientVehicleLink]] = relationship(
        back_populates="client", cascade="all, delete-orphan"
    )
    addresses: Mapped[list[ClientAddress]] = relationship(
        back_populates="client", cascade="all, delete-orphan",
        order_by="ClientAddress.created_at.desc()"
    )
    driver_licenses: Mapped[list[DriverLicense]] = relationship(
        back_populates="client", cascade="all, delete-orphan"
    )
    documents: Mapped[list[ClientDocument]] = relationship(
        back_populates="client", cascade="all, delete-orphan"
    )
    objects: Mapped[list[ClientObject]] = relationship(
        back_populates="client", cascade="all, delete-orphan",
        order_by="ClientObject.created_at.desc()"
    )
    notes: Mapped[list[ClientNote]] = relationship(
        back_populates="client", cascade="all, delete-orphan",
        order_by="ClientNote.created_at.desc()"
    )


class ClientObject(Base):
    """A non-vehicle insured object: flat, house, land, room, apartments or other property."""
    __tablename__ = "client_objects"
    __table_args__ = (Index("ix_client_objects_client_id", "client_id"),)

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    client_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("clients.id", ondelete="CASCADE"), nullable=False
    )
    object_type: Mapped[str] = mapped_column(String(30), nullable=False, default="other")
    title: Mapped[str | None] = mapped_column(String(255))
    area: Mapped[Decimal | None] = mapped_column(Numeric(10, 2))
    address: Mapped[str | None] = mapped_column(String(500))
    cadastral_number: Mapped[str | None] = mapped_column(String(50))
    market_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    client: Mapped[Client] = relationship(back_populates="objects")


class ClientDocument(Base):
    __tablename__ = "client_documents"
    __table_args__ = (
        Index(
            "uq_client_documents_current_personal", "client_id", "document_type",
            unique=True,
            postgresql_where=text("is_current = true AND vehicle_id IS NULL"),
        ),
        Index(
            "uq_client_documents_current_vehicle", "client_id", "vehicle_id", "document_type",
            unique=True,
            postgresql_where=text("is_current = true AND vehicle_id IS NOT NULL"),
        ),
        Index("ix_client_documents_client_id", "client_id"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    client_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("clients.id", ondelete="CASCADE"), nullable=False
    )
    vehicle_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("vehicles.id", ondelete="CASCADE")
    )
    document_type: Mapped[str] = mapped_column(String(40), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    series: Mapped[str | None] = mapped_column(String(50))
    number: Mapped[str | None] = mapped_column(String(100))
    department_code: Mapped[str | None] = mapped_column(String(20))
    issued_by: Mapped[str | None] = mapped_column(String(500))
    issue_date: Mapped[date | None] = mapped_column(Date)
    expiry_date: Mapped[date | None] = mapped_column(Date)
    notes: Mapped[str | None] = mapped_column(Text)
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    client: Mapped[Client] = relationship(back_populates="documents")
    vehicle: Mapped[Vehicle | None] = relationship()
    file: Mapped[ClientDocumentFile | None] = relationship(
        back_populates="document", uselist=False, cascade="all, delete-orphan"
    )


class ClientDocumentFile(Base):
    """The scanned copy of a client document: metadata here, bytes in data/documents."""

    __tablename__ = "client_document_files"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    document_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True),
        ForeignKey("client_documents.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    file_name: Mapped[str] = mapped_column(String(255), nullable=False)
    stored_name: Mapped[str] = mapped_column(String(120), nullable=False)
    content_type: Mapped[str] = mapped_column(String(120), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    document: Mapped[ClientDocument] = relationship(back_populates="file")


class ClientAddress(Base):
    __tablename__ = "client_addresses"
    __table_args__ = (
        Index(
            "uq_client_addresses_current_client",
            "client_id",
            unique=True,
            postgresql_where=text("is_current = true"),
        ),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    client_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("clients.id", ondelete="CASCADE"), nullable=False
    )
    full_address: Mapped[str] = mapped_column(String(500), nullable=False)
    fias_id: Mapped[str | None] = mapped_column(String(100))
    kladr_id: Mapped[str | None] = mapped_column(String(100))
    postal_code: Mapped[str | None] = mapped_column(String(20))
    region: Mapped[str | None] = mapped_column(String(150))
    region_fias_id: Mapped[str | None] = mapped_column(String(100))
    city: Mapped[str | None] = mapped_column(String(150))
    city_fias_id: Mapped[str | None] = mapped_column(String(100))
    settlement: Mapped[str | None] = mapped_column(String(150))
    street: Mapped[str | None] = mapped_column(String(200))
    house: Mapped[str | None] = mapped_column(String(100))
    flat: Mapped[str | None] = mapped_column(String(50))
    geo_lat: Mapped[str | None] = mapped_column(String(30))
    geo_lon: Mapped[str | None] = mapped_column(String(30))
    source: Mapped[str] = mapped_column(String(30), nullable=False, default="manual")
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    client: Mapped[Client] = relationship(back_populates="addresses")


class DriverLicense(Base):
    __tablename__ = "driver_licenses"
    __table_args__ = (
        Index(
            "uq_driver_licenses_current_client",
            "client_id",
            unique=True,
            postgresql_where=text("is_current = true"),
        ),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    client_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("clients.id", ondelete="CASCADE"), nullable=False
    )
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_foreign: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    license_country: Mapped[str | None] = mapped_column(String(100))
    series: Mapped[str | None] = mapped_column(String(20))
    number: Mapped[str] = mapped_column(String(20), nullable=False)
    issue_date: Mapped[date | None] = mapped_column(Date)
    expiry_date: Mapped[date | None] = mapped_column(Date)
    issued_by: Mapped[str | None] = mapped_column(String(255))
    holder_last_name: Mapped[str | None] = mapped_column(String(100))
    holder_first_name: Mapped[str | None] = mapped_column(String(100))
    holder_middle_name: Mapped[str | None] = mapped_column(String(100))
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    client: Mapped[Client] = relationship(back_populates="driver_licenses")
    categories: Mapped[list[DriverLicenseCategory]] = relationship(
        back_populates="license", cascade="all, delete-orphan", order_by="DriverLicenseCategory.category"
    )


class DriverLicenseCategory(Base):
    __tablename__ = "driver_license_categories"
    __table_args__ = (
        UniqueConstraint("driver_license_id", "category", name="uq_driver_license_category"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    driver_license_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("driver_licenses.id", ondelete="CASCADE"), nullable=False
    )
    category: Mapped[str] = mapped_column(String(1), nullable=False)
    experience_start_date: Mapped[date] = mapped_column(Date, nullable=False)
    expiry_date: Mapped[date | None] = mapped_column(Date)
    restrictions: Mapped[str | None] = mapped_column(String(255))

    license: Mapped[DriverLicense] = relationship(back_populates="categories")


class ClientContact(Base):
    __tablename__ = "client_contacts"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    client_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("clients.id", ondelete="RESTRICT"), nullable=False
    )
    contact_type: Mapped[str] = mapped_column(String(20), nullable=False)
    value: Mapped[str] = mapped_column(String(255), nullable=False)
    purpose: Mapped[str] = mapped_column(String(20), nullable=False, default="communication")
    is_primary: Mapped[bool] = mapped_column(default=False, nullable=False)
    comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    client: Mapped[Client] = relationship(back_populates="contacts")


class ClientRelationship(Base):
    __tablename__ = "client_relationships"
    __table_args__ = (
        UniqueConstraint(
            "client_id",
            "related_client_id",
            "relationship_type",
            name="uq_client_relationship_pair_type",
        ),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    client_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("clients.id", ondelete="CASCADE"), nullable=False
    )
    related_client_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("clients.id", ondelete="CASCADE"), nullable=False
    )
    relationship_type: Mapped[str] = mapped_column(String(20), nullable=False, default="family")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Vehicle(Base):
    __tablename__ = "vehicles"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    make: Mapped[str | None] = mapped_column(String(100))
    model: Mapped[str | None] = mapped_column(String(100))
    year: Mapped[int | None] = mapped_column(Integer)
    vehicle_category: Mapped[str | None] = mapped_column(String(1))
    is_foreign_registered: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    registration_number: Mapped[str | None] = mapped_column(String(20))
    vin: Mapped[str | None] = mapped_column(String(32))
    body_number: Mapped[str | None] = mapped_column(String(50))
    chassis_number: Mapped[str | None] = mapped_column(String(50))
    pts_type: Mapped[str | None] = mapped_column(String(10))
    special_document_mode: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    special_document_type: Mapped[str | None] = mapped_column(String(20))
    pts_series: Mapped[str | None] = mapped_column(String(20))
    pts_number: Mapped[str | None] = mapped_column(String(50))
    pts_issue_date: Mapped[date | None] = mapped_column(Date)
    sts_series: Mapped[str | None] = mapped_column(String(20))
    sts_number: Mapped[str | None] = mapped_column(String(50))
    sts_issue_date: Mapped[date | None] = mapped_column(Date)
    comment: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    client_links: Mapped[list[ClientVehicleLink]] = relationship(
        back_populates="vehicle", cascade="all, delete-orphan"
    )


class ClientVehicleLink(Base):
    __tablename__ = "client_vehicle_links"
    __table_args__ = (
        UniqueConstraint("client_id", "vehicle_id", name="uq_client_vehicle_links_pair"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    client_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("clients.id", ondelete="CASCADE"), nullable=False
    )
    vehicle_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("vehicles.id", ondelete="CASCADE"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now()
    )

    client: Mapped[Client] = relationship(back_populates="vehicle_links")
    vehicle: Mapped[Vehicle] = relationship(back_populates="client_links")


class InsuranceRequest(Base):
    __tablename__ = "requests"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    client_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("clients.id", ondelete="RESTRICT"), nullable=False
    )
    insurance_type: Mapped[str] = mapped_column(String(30), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="draft")
    source: Mapped[str] = mapped_column(String(30), nullable=False, default="manual")
    parent_policy_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("issued_policies.id", ondelete="SET NULL")
    )
    deal_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    start_date: Mapped[date | None] = mapped_column(Date)
    end_date: Mapped[date | None] = mapped_column(Date)
    comment: Mapped[str | None] = mapped_column(Text)
    product_data_json: Mapped[dict | None] = mapped_column(JSONB)
    refusal_reason_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("refusal_reasons.id", ondelete="SET NULL")
    )
    refusal_comment: Mapped[str | None] = mapped_column(Text)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    needs_fresh_calculation: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False, server_default=text("false"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    client: Mapped[Client] = relationship(back_populates="requests")
    participants: Mapped[list[RequestParticipant]] = relationship(
        back_populates="request", cascade="all, delete-orphan", order_by="RequestParticipant.created_at"
    )
    objects: Mapped[list[RequestObject]] = relationship(
        back_populates="request", cascade="all, delete-orphan", order_by="RequestObject.created_at"
    )
    tasks: Mapped[list[Task]] = relationship(back_populates="request")


class IdempotencyKey(Base):
    """A completed write request, so a retry with the same key returns the first answer."""

    __tablename__ = "idempotency_keys"

    key: Mapped[str] = mapped_column(String(200), primary_key=True)
    method: Mapped[str] = mapped_column(String(10), nullable=False)
    path: Mapped[str] = mapped_column(String(500), nullable=False)
    status_code: Mapped[int] = mapped_column(Integer, nullable=False)
    content_type: Mapped[str] = mapped_column(String(120), nullable=False)
    response_body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class RefusalReason(Base):
    """A configurable reason for «Отклонена агентом» / «Отменена клиентом»."""

    __tablename__ = "refusal_reasons"
    __table_args__ = (UniqueConstraint("label", name="uq_refusal_reasons_label"),)

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    label: Mapped[str] = mapped_column(String(120), nullable=False)
    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=text("true")
    )
    sort_order: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class RequestStatusHistory(Base):
    """Append-only log of request status changes (who/what moved the request and when)."""

    __tablename__ = "request_status_history"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    request_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("requests.id", ondelete="CASCADE"), nullable=False, index=True
    )
    from_status: Mapped[str | None] = mapped_column(String(30))
    to_status: Mapped[str] = mapped_column(String(30), nullable=False)
    source: Mapped[str] = mapped_column(String(30), nullable=False, default="manual")
    changed_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class RequestParticipant(Base):
    __tablename__ = "request_participants"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    request_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("requests.id", ondelete="CASCADE"), nullable=False
    )
    client_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("clients.id", ondelete="RESTRICT"), nullable=False
    )
    role: Mapped[str] = mapped_column(String(30), nullable=False)
    role_data_json: Mapped[dict | None] = mapped_column(JSONB)
    is_primary: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    ended_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    request: Mapped[InsuranceRequest] = relationship(back_populates="participants")
    client: Mapped[Client] = relationship()


class InsuredObject(Base):
    __tablename__ = "insured_objects"
    __table_args__ = (UniqueConstraint("vehicle_id", name="uq_insured_objects_vehicle_id"),)

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    object_type: Mapped[str] = mapped_column(String(30), nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    vehicle_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("vehicles.id", ondelete="RESTRICT")
    )
    data_json: Mapped[dict | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    vehicle: Mapped[Vehicle | None] = relationship()
    request_links: Mapped[list[RequestObject]] = relationship(
        back_populates="insured_object", cascade="all, delete-orphan"
    )


class RequestObject(Base):
    __tablename__ = "request_objects"

    request_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("requests.id", ondelete="CASCADE"), primary_key=True
    )
    insured_object_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("insured_objects.id", ondelete="RESTRICT"), primary_key=True
    )
    role: Mapped[str | None] = mapped_column(String(30))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    request: Mapped[InsuranceRequest] = relationship(back_populates="objects")
    insured_object: Mapped[InsuredObject] = relationship(back_populates="request_links")


class Task(Base):
    __tablename__ = "tasks"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    client_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("clients.id", ondelete="SET NULL")
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="open")
    task_type: Mapped[str] = mapped_column(String(30), nullable=False, default="general")
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    due_date: Mapped[date] = mapped_column(Date, nullable=False)
    base_start_date: Mapped[date] = mapped_column(Date, nullable=False)
    base_due_date: Mapped[date] = mapped_column(Date, nullable=False)
    recurrence: Mapped[str] = mapped_column(String(30), nullable=False, default="none")
    recurrence_years: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    schedule_manually_edited: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    client: Mapped[Client | None] = relationship()
    request_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("requests.id", ondelete="SET NULL")
    )
    request: Mapped[InsuranceRequest | None] = relationship(back_populates="tasks")
    policy_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("issued_policies.id", ondelete="SET NULL"), index=True
    )


class TaskDependency(Base):
    """Finish-to-start link: `task_id` cannot start before `depends_on_id` is due."""

    __tablename__ = "task_dependencies"
    __table_args__ = (
        UniqueConstraint("task_id", "depends_on_id", name="uq_task_dependencies_pair"),
        CheckConstraint("task_id <> depends_on_id", name="ck_task_dependencies_not_self"),
        Index("ix_task_dependencies_task_id", "task_id"),
        Index("ix_task_dependencies_depends_on_id", "depends_on_id"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    task_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False
    )
    depends_on_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("tasks.id", ondelete="CASCADE"), nullable=False
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class RequestDataSnapshot(Base):
    """Immutable, versioned snapshot of data selected for an insurance request."""
    __tablename__ = "request_data_snapshots"
    __table_args__ = (UniqueConstraint("request_id", "version", name="uq_request_data_snapshots_request_version"),)

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    request_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("requests.id", ondelete="CASCADE"), nullable=False
    )
    version: Mapped[int] = mapped_column(Integer, nullable=False)
    snapshot_type: Mapped[str] = mapped_column(String(40), nullable=False, default="application")
    data_json: Mapped[dict] = mapped_column(JSONB, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class CalculationAttempt(Base):
    """A provider-neutral attempt to calculate insurance for a request snapshot."""
    __tablename__ = "calculation_attempts"
    __table_args__ = (
        UniqueConstraint("request_id", "sequence", name="uq_calculation_attempts_request_sequence"),
        Index("ix_calculation_attempts_request_id", "request_id"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    request_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("requests.id", ondelete="CASCADE"), nullable=False
    )
    snapshot_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("request_data_snapshots.id", ondelete="SET NULL")
    )
    sequence: Mapped[int] = mapped_column(Integer, nullable=False)
    provider_code: Mapped[str] = mapped_column(String(100), nullable=False, default="manual")
    provider_type: Mapped[str] = mapped_column(String(30), nullable=False, default="manual")
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="pending")
    request_snapshot_json: Mapped[dict] = mapped_column(JSONB, nullable=False)
    result_metadata_json: Mapped[dict | None] = mapped_column(JSONB)
    error_code: Mapped[str | None] = mapped_column(String(100))
    error_message: Mapped[str | None] = mapped_column(Text)
    started_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))

    quotes: Mapped[list[InsuranceQuote]] = relationship(
        back_populates="attempt", cascade="all, delete-orphan", order_by="InsuranceQuote.created_at"
    )


class InsuranceQuote(Base):
    """An insurer offer returned by or manually recorded for a calculation attempt."""
    __tablename__ = "insurance_quotes"
    __table_args__ = (
        Index("ix_insurance_quotes_attempt_id", "calculation_attempt_id"),
        Index("ix_insurance_quotes_request_id", "request_id"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    request_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("requests.id", ondelete="CASCADE"), nullable=False
    )
    calculation_attempt_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("calculation_attempts.id", ondelete="CASCADE"), nullable=False
    )
    insurer_code: Mapped[str | None] = mapped_column(String(100))
    insurer_name: Mapped[str] = mapped_column(String(255), nullable=False)
    product_name: Mapped[str | None] = mapped_column(String(255))
    external_quote_id: Mapped[str | None] = mapped_column(String(255))
    premium_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="RUB")
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="offered")
    valid_until: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    details_json: Mapped[dict | None] = mapped_column(JSONB)
    refusal_reason: Mapped[str | None] = mapped_column(Text)
    # Fact that the agent actually handed this offer to the client (not merely selected it).
    sent_to_client_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    attempt: Mapped[CalculationAttempt] = relationship(back_populates="quotes")


class RequestDocumentSelection(Base):
    __tablename__ = "request_document_selections"
    __table_args__ = (
        UniqueConstraint(
            "request_id", "client_document_id",
            name="uq_request_document_selections_request_document",
        ),
        Index("ix_request_document_selections_request_id", "request_id"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    request_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("requests.id", ondelete="CASCADE"), nullable=False
    )
    client_document_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("client_documents.id", ondelete="RESTRICT"), nullable=False
    )
    selected_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    document: Mapped[ClientDocument] = relationship()

class IssuedPolicy(Base):
    """A policy actually issued for a CRM request; distinct from a selected quote."""
    __tablename__ = "issued_policies"
    __table_args__ = (
        UniqueConstraint("insurer_name", "policy_number", name="uq_issued_policies_insurer_number"),
        Index("ix_issued_policies_request_id", "request_id"),
        Index("ix_issued_policies_client_id", "client_id"),
        Index("ix_issued_policies_effective_dates", "start_date", "end_date"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    request_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("requests.id", ondelete="SET NULL")
    )
    client_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("clients.id", ondelete="RESTRICT"), nullable=False
    )
    vehicle_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("vehicles.id", ondelete="SET NULL")
    )
    quote_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("insurance_quotes.id", ondelete="SET NULL")
    )
    insurer_name: Mapped[str] = mapped_column(String(255), nullable=False)
    product_name: Mapped[str | None] = mapped_column(String(255))
    policy_number: Mapped[str | None] = mapped_column(String(100))
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="issued")
    payment_status: Mapped[str] = mapped_column(String(20), nullable=False, default="unpaid")
    # «crm» — issued through a CRM request; «external» — a client's policy from another agent/insurer.
    source: Mapped[str] = mapped_column(
        String(20), nullable=False, default="crm", server_default=text("'crm'")
    )
    premium_amount: Mapped[Decimal] = mapped_column(Numeric(12, 2), nullable=False)
    commission_amount: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    currency: Mapped[str] = mapped_column(String(3), nullable=False, default="RUB")
    issued_at: Mapped[date] = mapped_column(Date, nullable=False)
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    end_date: Mapped[date] = mapped_column(Date, nullable=False)
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class DeletedItem(Base):
    """A deleted task or policy kept in the trash: the payload is enough to recreate the row."""

    __tablename__ = "deleted_items"
    __table_args__ = (Index("ix_deleted_items_deleted_at", "deleted_at"),)

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    entity_type: Mapped[str] = mapped_column(String(20), nullable=False)
    entity_id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), nullable=False)
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    payload: Mapped[dict] = mapped_column(JSONB, nullable=False)
    deleted_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class ClientNote(Base):
    """A free-form note of the agent on a client card; pinned notes stay on top of the list."""
    __tablename__ = "client_notes"
    __table_args__ = (Index("ix_client_notes_client_id", "client_id"),)

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    client_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("clients.id", ondelete="CASCADE"), nullable=False
    )
    body: Mapped[str] = mapped_column(Text, nullable=False)
    pinned: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=text("false")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )

    client: Mapped[Client] = relationship(back_populates="notes")


class MessageTemplate(Base):
    """A reusable client message with {{placeholders}}; rendered locally, never sent by the CRM."""

    __tablename__ = "message_templates"

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class SentMessage(Base):
    """A record that the agent handed a prepared message to the client through a chosen channel."""

    __tablename__ = "sent_messages"
    __table_args__ = (
        Index("ix_sent_messages_client_id", "client_id", "created_at"),
        Index("ix_sent_messages_template_id", "template_id"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    client_id: Mapped[UUID] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("clients.id", ondelete="CASCADE"), nullable=False
    )
    template_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("message_templates.id", ondelete="SET NULL")
    )
    channel: Mapped[str] = mapped_column(String(20), nullable=False, default="copy")
    body: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    template: Mapped[MessageTemplate | None] = relationship()


class ImportProfile(Base):
    """Saved column mapping for a recurring import source (same file layout next time)."""

    __tablename__ = "import_profiles"
    __table_args__ = (UniqueConstraint("name", name="uq_import_profiles_name"),)

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    name: Mapped[str] = mapped_column(String(120), nullable=False)
    kind: Mapped[str] = mapped_column(String(20), nullable=False, default="clients")
    mapping: Mapped[dict] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    options: Mapped[dict] = mapped_column(
        JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now()
    )


class ActivityEvent(Base):
    """Journal row for automation and audit: what happened in the CRM, when and from which source."""

    __tablename__ = "activity_events"
    __table_args__ = (
        Index("ix_activity_events_created_at", "created_at"),
        Index("ix_activity_events_kind", "kind"),
        Index("ix_activity_events_client_id", "client_id", "created_at"),
    )

    id: Mapped[UUID] = mapped_column(PGUUID(as_uuid=True), primary_key=True, default=uuid4)
    kind: Mapped[str] = mapped_column(String(60), nullable=False)
    entity_type: Mapped[str | None] = mapped_column(String(30))
    entity_id: Mapped[UUID | None] = mapped_column(PGUUID(as_uuid=True))
    client_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("clients.id", ondelete="SET NULL")
    )
    request_id: Mapped[UUID | None] = mapped_column(
        PGUUID(as_uuid=True), ForeignKey("requests.id", ondelete="SET NULL")
    )
    title: Mapped[str] = mapped_column(
        String(255), nullable=False, default="", server_default=text("''")
    )
    payload: Mapped[dict | None] = mapped_column(JSONB)
    source: Mapped[str] = mapped_column(
        String(20), nullable=False, default="crm", server_default=text("'crm'")
    )
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class IntegrationSetting(Base):
    """Per-provider integration switch, non-secret options and encrypted credential."""

    __tablename__ = "integration_settings"

    provider: Mapped[str] = mapped_column(String(50), primary_key=True)
    enabled: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True, server_default=text("true"))
    config: Mapped[dict] = mapped_column(JSONB, nullable=False, default=dict, server_default=text("'{}'::jsonb"))
    secret_encrypted: Mapped[str | None] = mapped_column(Text)
    updated_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_check_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_check_ok: Mapped[bool | None] = mapped_column(Boolean)
    last_check_message: Mapped[str | None] = mapped_column(String(300))
