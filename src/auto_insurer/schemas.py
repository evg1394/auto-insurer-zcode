from datetime import date, datetime
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field


class ClientContactCreate(BaseModel):
    contact_type: str = Field(min_length=1, max_length=20)
    value: str = Field(min_length=1, max_length=255)
    purpose: str = Field(default="communication", min_length=1, max_length=20)
    is_primary: bool = False
    comment: str | None = None


class ClientCreate(BaseModel):
    client_type: str = Field(default="person", min_length=1, max_length=20)
    last_name: str | None = Field(default=None, max_length=100)
    first_name: str | None = Field(default=None, max_length=100)
    middle_name: str | None = Field(default=None, max_length=100)
    birth_date: date | None = None
    gender: str | None = Field(default=None, max_length=20)
    organization_name: str | None = Field(default=None, max_length=255)
    tax_id: str | None = Field(default=None, max_length=32)
    comment: str | None = None
    contacts: list[ClientContactCreate] = Field(default_factory=list)


class ClientUpdate(ClientCreate):
    pass


class ClientContactRead(ClientContactCreate):
    model_config = ConfigDict(from_attributes=True)

    id: UUID


class ClientRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    client_type: str
    last_name: str | None
    first_name: str | None
    middle_name: str | None
    birth_date: date | None
    gender: str | None
    organization_name: str | None
    tax_id: str | None
    comment: str | None
    created_at: datetime
    updated_at: datetime
    contacts: list[ClientContactRead]
