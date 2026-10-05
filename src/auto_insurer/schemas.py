from datetime import date, datetime
from re import fullmatch
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator


PHONE_PATTERN = r"\+7\d{10}"
EMAIL_PATTERN = r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z0-9]{2,}"


class ClientContactCreate(BaseModel):
    contact_type: str = Field(min_length=1, max_length=20)
    value: str = Field(min_length=1, max_length=255)
    purpose: str = Field(default="communication", min_length=1, max_length=20)
    is_primary: bool = False
    comment: str | None = None

    @model_validator(mode="after")
    def validate_contact_value(self) -> "ClientContactCreate":
        value = self.value.strip()
        if self.contact_type == "phone":
            if not fullmatch(PHONE_PATTERN, value):
                raise ValueError("Телефон должен быть в формате +7 и 10 цифр.")
        elif self.contact_type == "email":
            if ".." in value or not fullmatch(EMAIL_PATTERN, value):
                raise ValueError("Email должен быть латиницей, содержать один @ и домен с точкой и минимум двумя символами после неё.")
        self.value = value
        return self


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


class ClientPhoneMatch(BaseModel):
    id: UUID
    name: str
    phone: str


class ClientRelationshipCreate(BaseModel):
    related_client_id: UUID
    relationship_type: str = Field(default="family", pattern=r"^(family|related)$")


class ClientRelationshipRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    related_client_id: UUID
    related_client_name: str
    relationship_type: str
    created_at: datetime
