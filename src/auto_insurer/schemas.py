from datetime import date, datetime
from decimal import Decimal
from re import fullmatch, sub
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, model_validator

PHONE_PATTERN = r"\+7\d{10}"
EMAIL_PATTERN = r"[A-Za-z0-9.!#$%&'*+/=?^_`{|}~-]+@[A-Za-z0-9-]+(?:\.[A-Za-z0-9-]+)*\.[A-Za-z0-9]{2,}"
VEHICLE_PLATE_LETTERS = "ABEKMHOPCTYXАВЕКМНОРСТУХ"


def _inn_digits(value: str | None, length: int, label: str) -> str:
    digits = "".join(ch for ch in (value or "") if ch.isdigit())
    if len(digits) != length:
        raise ValueError(f"{label} — {length} цифр.")
    return digits


def _normalize_snils(value: str | None) -> str | None:
    digits = "".join(ch for ch in (value or "") if ch.isdigit())
    if not digits:
        return None
    if len(digits) != 11:
        raise ValueError("СНИЛС — 11 цифр.")
    return f"{digits[:3]}-{digits[3:6]}-{digits[6:9]} {digits[9:]}"


class ClientAddressCreate(BaseModel):
    full_address: str = Field(min_length=1, max_length=500)
    fias_id: str | None = Field(default=None, max_length=100)
    kladr_id: str | None = Field(default=None, max_length=100)
    postal_code: str | None = Field(default=None, max_length=20)
    region: str | None = Field(default=None, max_length=150)
    region_fias_id: str | None = Field(default=None, max_length=100)
    city: str | None = Field(default=None, max_length=150)
    city_fias_id: str | None = Field(default=None, max_length=100)
    settlement: str | None = Field(default=None, max_length=150)
    street: str | None = Field(default=None, max_length=200)
    house: str | None = Field(default=None, max_length=100)
    flat: str | None = Field(default=None, max_length=50)
    geo_lat: str | None = Field(default=None, max_length=30)
    geo_lon: str | None = Field(default=None, max_length=30)
    source: str = Field(default="manual", pattern=r"^(manual|dadata)$")
    is_current: bool = True

    @model_validator(mode="after")
    def normalize_address(self) -> ClientAddressCreate:
        self.full_address = self.full_address.strip()
        if not self.full_address:
            raise ValueError("Укажите адрес.")
        for name in (
            "fias_id", "kladr_id", "postal_code", "region", "region_fias_id",
            "city", "city_fias_id", "settlement", "street", "house", "flat",
            "geo_lat", "geo_lon",
        ):
            value = getattr(self, name)
            setattr(self, name, value.strip() if value and value.strip() else None)
        return self


class ClientAddressRead(ClientAddressCreate):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    client_id: UUID
    created_at: datetime
    updated_at: datetime
    file: ClientDocumentFileRead | None = None




DOCUMENT_TYPES = (
    "vehicle_registration_certificate",
    "vehicle_passport",
    "electronic_vehicle_passport",
    "insurance_policy",
    "mortgage_document",
    "credit_agreement",
    "egrn_extract",
    "other",
)


class ClientDocumentCreate(BaseModel):
    document_type: str = Field(pattern=r"^(vehicle_registration_certificate|vehicle_passport|electronic_vehicle_passport|insurance_policy|mortgage_document|credit_agreement|egrn_extract|other)$")
    title: str = Field(min_length=1, max_length=255)
    vehicle_id: UUID | None = None
    series: str | None = Field(default=None, max_length=50)
    number: str | None = Field(default=None, max_length=100)
    department_code: str | None = Field(default=None, max_length=20)
    issued_by: str | None = Field(default=None, max_length=500)
    issue_date: date | None = None
    expiry_date: date | None = None
    notes: str | None = None
    is_current: bool = True

    @model_validator(mode="after")
    def normalize_document(self) -> ClientDocumentCreate:
        self.title = self.title.strip()
        if not self.title:
            raise ValueError("Укажите название документа.")
        for name in ("series", "number", "department_code", "issued_by", "notes"):
            value = getattr(self, name)
            setattr(self, name, value.strip() if value and value.strip() else None)
        if self.document_type in {"vehicle_registration_certificate", "vehicle_passport", "electronic_vehicle_passport"} and self.vehicle_id is None:
            raise ValueError("Документ транспортного средства необходимо связать с автомобилем клиента.")
        return self




class ClientDocumentFileRead(BaseModel):
    """Metadata of the scanned copy; the bytes are served by a separate endpoint."""

    model_config = ConfigDict(from_attributes=True)

    id: UUID
    file_name: str
    content_type: str
    size_bytes: int
    created_at: datetime


class ClientDocumentRead(ClientDocumentCreate):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    client_id: UUID
    created_at: datetime
    updated_at: datetime
    file: ClientDocumentFileRead | None = None


class ClientContactCreate(BaseModel):
    contact_type: str = Field(min_length=1, max_length=20)
    value: str = Field(min_length=1, max_length=255)
    purpose: str = Field(default="communication", min_length=1, max_length=20)
    is_primary: bool = False
    comment: str | None = None

    @model_validator(mode="after")
    def validate_contact_value(self) -> ClientContactCreate:
        value = self.value.strip()
        if self.contact_type == "phone":
            if not fullmatch(PHONE_PATTERN, value):
                raise ValueError("Телефон должен быть в формате +7 и 10 цифр.")
        elif self.contact_type == "email" and (".." in value or not fullmatch(EMAIL_PATTERN, value)):
            raise ValueError(
                "Email должен быть латиницей, содержать один @ и домен с точкой и минимум двумя символами после неё."
            )
        self.value = value
        return self


class ClientCreate(BaseModel):
    client_type: str = Field(default="person", min_length=1, max_length=20)
    last_name: str | None = Field(default=None, max_length=100)
    first_name: str | None = Field(default=None, max_length=100)
    middle_name: str | None = Field(default=None, max_length=100)
    birth_date: date | None = None
    gender: str | None = Field(default=None, max_length=20)
    passport_series: str | None = Field(default=None, max_length=20)
    passport_number: str | None = Field(default=None, max_length=50)
    passport_issue_date: date | None = None
    passport_issued_by: str | None = Field(default=None, max_length=255)
    passport_department_code: str | None = Field(default=None, max_length=20)
    is_nonresident: bool = False
    organization_name: str | None = Field(default=None, max_length=255)
    legal_form: str | None = Field(default=None, max_length=50)
    tax_id: str | None = Field(default=None, max_length=32)
    is_sole_proprietor: bool = False
    snils: str | None = Field(default=None, max_length=20)
    comment: str | None = None
    contacts: list[ClientContactCreate] = Field(default_factory=list)

    @model_validator(mode="after")
    def validate_client_type(self) -> ClientCreate:
        kind = (self.client_type or "").strip().lower()
        kind = {"individual": "person", "company": "organization"}.get(kind, kind)
        if kind not in {"person", "organization"}:
            raise ValueError("Тип клиента: физическое или юридическое лицо.")
        self.client_type = kind
        if kind == "organization":
            self.organization_name = (self.organization_name or "").strip() or None
            if not self.organization_name:
                raise ValueError("Укажите наименование организации.")
            self.legal_form = (self.legal_form or "").strip() or None
            if not self.legal_form:
                raise ValueError("Выберите организационную форму.")
            self.tax_id = _inn_digits(self.tax_id, 10, "ИНН юридического лица")
            self.is_sole_proprietor = False
            self.snils = None
            self.is_nonresident = False
        else:
            self.legal_form = None
            self.organization_name = (self.organization_name or "").strip() or None
            if self.is_sole_proprietor:
                self.tax_id = _inn_digits(self.tax_id, 12, "ИНН индивидуального предпринимателя")
            else:
                self.tax_id = (self.tax_id or "").strip() or None
            self.snils = _normalize_snils(self.snils)
        return self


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
    passport_series: str | None
    passport_number: str | None
    passport_issue_date: date | None
    passport_issued_by: str | None
    passport_department_code: str | None
    is_nonresident: bool
    organization_name: str | None
    legal_form: str | None
    tax_id: str | None
    is_sole_proprietor: bool
    snils: str | None
    comment: str | None
    created_at: datetime
    updated_at: datetime
    contacts: list[ClientContactRead]


class ClientPhoneMatch(BaseModel):
    id: UUID
    name: str
    phone: str


class ClientObjectCreate(BaseModel):
    object_type: str = Field(
        default="other",
        pattern=r"^(apartment|house|room|other_building|apartments|land|other)$",
    )
    title: str | None = Field(default=None, max_length=255)
    area: Decimal | None = Field(default=None, ge=0, max_digits=10, decimal_places=2)
    address: str | None = Field(default=None, max_length=500)
    cadastral_number: str | None = Field(default=None, max_length=50)
    market_value: Decimal | None = Field(default=None, ge=0, max_digits=14, decimal_places=2)


class ClientObjectRead(ClientObjectCreate):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    client_id: UUID
    created_at: datetime
    updated_at: datetime


class ClientSearchResult(BaseModel):
    id: UUID
    name: str
    match_type: str
    match_value: str


class ClientRelationshipCreate(BaseModel):
    related_client_id: UUID
    relationship_type: str = Field(default="family", pattern=r"^(family|related|driver)$")


class ClientRelationshipRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    related_client_id: UUID
    related_client_name: str
    relationship_type: str
    created_at: datetime


NOTE_MAX_LENGTH = 2000


class ClientNoteCreate(BaseModel):
    body: str = Field(min_length=1, max_length=NOTE_MAX_LENGTH)
    pinned: bool = False

    @model_validator(mode="after")
    def validate_body(self) -> ClientNoteCreate:
        self.body = self.body.strip()
        if not self.body:
            raise ValueError("Заметка не может быть пустой.")
        return self


class ClientNoteUpdate(BaseModel):
    body: str | None = Field(default=None, min_length=1, max_length=NOTE_MAX_LENGTH)
    pinned: bool | None = None

    @model_validator(mode="after")
    def validate_body(self) -> ClientNoteUpdate:
        if self.body is not None:
            self.body = self.body.strip()
            if not self.body:
                raise ValueError("Заметка не может быть пустой.")
        if self.body is None and self.pinned is None:
            raise ValueError("Нечего изменять.")
        return self


class ClientNoteRead(ClientNoteCreate):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    client_id: UUID
    created_at: datetime
    updated_at: datetime


MESSAGE_CHANNELS = ("whatsapp", "telegram", "copy", "sms")
MESSAGE_CHANNEL_PATTERN = r"^(whatsapp|telegram|copy|sms)$"


class MessageTemplateCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    body: str = Field(min_length=1, max_length=4000)

    @model_validator(mode="after")
    def validate_template(self) -> MessageTemplateCreate:
        self.name = self.name.strip()
        self.body = self.body.strip()
        if not self.name:
            raise ValueError("Укажите название шаблона.")
        if not self.body:
            raise ValueError("Текст шаблона не может быть пустым.")
        return self


class MessageTemplateUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    body: str | None = Field(default=None, min_length=1, max_length=4000)

    @model_validator(mode="after")
    def validate_template(self) -> MessageTemplateUpdate:
        if self.name is not None:
            self.name = self.name.strip()
            if not self.name:
                raise ValueError("Укажите название шаблона.")
        if self.body is not None:
            self.body = self.body.strip()
            if not self.body:
                raise ValueError("Текст шаблона не может быть пустым.")
        if self.name is None and self.body is None:
            raise ValueError("Нечего изменять.")
        return self


class MessageTemplateRead(MessageTemplateCreate):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime
    updated_at: datetime


class SentMessageCreate(BaseModel):
    template_id: UUID | None = None
    channel: str = Field(default="copy", pattern=MESSAGE_CHANNEL_PATTERN)
    body: str = Field(min_length=1, max_length=4000)

    @model_validator(mode="after")
    def validate_body(self) -> SentMessageCreate:
        self.body = self.body.strip()
        if not self.body:
            raise ValueError("Текст сообщения не может быть пустым.")
        return self


class SentMessageRead(SentMessageCreate):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    client_id: UUID
    channel_label: str
    template_name: str | None
    created_at: datetime


class ComposeMessageRequest(BaseModel):
    template_id: UUID
    policy_id: UUID | None = None
    request_id: UUID | None = None


class ComposeMessageRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    template_name: str
    text: str
    client_name: str
    phone: str | None = None
    telegram_contact: str | None = None
    whatsapp_url: str | None = None
    telegram_url: str | None = None


IMPORT_KIND_PATTERN = r"^(clients|tasks)$"
IMPORT_PROFILE_FIELDS_LIMIT = 60


def _clean_import_mapping(mapping: dict[str, str]) -> dict[str, str]:
    if len(mapping) > IMPORT_PROFILE_FIELDS_LIMIT:
        raise ValueError("В профиле слишком много полей.")
    cleaned: dict[str, str] = {}
    for field, header in mapping.items():
        key = str(field).strip()
        value = str(header).strip()
        if key and value:
            cleaned[key] = value
    return cleaned


class ImportProfileCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    kind: str = Field(pattern=IMPORT_KIND_PATTERN)
    mapping: dict[str, str] = Field(default_factory=dict)
    options: dict[str, object] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_profile(self) -> ImportProfileCreate:
        self.name = self.name.strip()
        if not self.name:
            raise ValueError("Укажите название профиля.")
        self.mapping = _clean_import_mapping(self.mapping)
        if not self.mapping:
            raise ValueError("В профиле нет ни одной сопоставленной колонки.")
        return self


class ImportProfileUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    kind: str | None = Field(default=None, pattern=IMPORT_KIND_PATTERN)
    mapping: dict[str, str] | None = None
    options: dict[str, object] | None = None

    @model_validator(mode="after")
    def validate_profile(self) -> ImportProfileUpdate:
        if self.name is not None:
            self.name = self.name.strip()
            if not self.name:
                raise ValueError("Укажите название профиля.")
        if self.mapping is not None:
            self.mapping = _clean_import_mapping(self.mapping)
            if not self.mapping:
                raise ValueError("В профиле нет ни одной сопоставленной колонки.")
        if all(value is None for value in (self.name, self.kind, self.mapping, self.options)):
            raise ValueError("Нечего изменять.")
        return self


class ImportProfileRead(ImportProfileCreate):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime
    updated_at: datetime


class MaintenanceConfirm(BaseModel):
    confirm: bool = False


class ClientsDeleteRequest(BaseModel):
    confirm: bool = False
    client_ids: list[UUID] | None = None


class ResetEverythingRequest(BaseModel):
    confirm: str = ""


VEHICLE_CATEGORY_PATTERN = r"^(A|B|C|D)$"


class DriverLicenseCategoryCreate(BaseModel):
    category: str = Field(pattern=r"^(A|B|C|D)$")
    experience_start_date: date
    expiry_date: date | None = None
    restrictions: str | None = Field(default=None, max_length=255)


class DriverLicenseCategoryRead(DriverLicenseCategoryCreate):
    model_config = ConfigDict(from_attributes=True)

    id: UUID


class DriverLicenseCreate(BaseModel):
    is_current: bool = True
    is_foreign: bool = False
    license_country: str | None = Field(default=None, max_length=100)
    series: str | None = Field(default=None, max_length=20)
    number: str = Field(min_length=1, max_length=20)
    issue_date: date
    expiry_date: date | None = None
    issued_by: str | None = Field(default=None, max_length=255)
    holder_last_name: str | None = Field(default=None, max_length=100)
    holder_first_name: str | None = Field(default=None, max_length=100)
    holder_middle_name: str | None = Field(default=None, max_length=100)
    notes: str | None = None
    categories: list[DriverLicenseCategoryCreate] = Field(default_factory=list)

    @model_validator(mode="after")
    def normalize_and_validate(self) -> DriverLicenseCreate:
        self.license_country = self.license_country.strip() if self.license_country else None
        self.series = sub(r"\s+", "", self.series.strip()) if self.series else None
        self.number = sub(r"\s+", "", self.number.strip())
        if self.is_foreign:
            if not self.license_country:
                raise ValueError("Для иностранного ВУ укажите страну выдачи.")
            if self.series and len(self.series) > 20:
                raise ValueError("Серия иностранного ВУ должна содержать не более 20 символов.")
        else:
            if not self.series or not fullmatch(DRIVER_LICENSE_SERIES_PATTERN, self.series):
                raise ValueError("Серия российского ВУ должна содержать 4 цифры.")
            if not fullmatch(DRIVER_LICENSE_NUMBER_PATTERN, self.number):
                raise ValueError("Номер российского ВУ должен содержать 6 цифр.")
        if not self.number:
            raise ValueError("Укажите номер ВУ.")
        categories = {item.category: item for item in self.categories}
        if len(categories) != len(self.categories):
            raise ValueError("Категория ВУ не может повторяться.")
        self.categories = list(categories.values())
        return self


class DriverLicenseRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    client_id: UUID
    is_current: bool
    is_foreign: bool
    license_country: str | None
    series: str | None
    number: str
    issue_date: date
    expiry_date: date | None
    issued_by: str | None
    holder_last_name: str | None
    holder_first_name: str | None
    holder_middle_name: str | None
    notes: str | None
    created_at: datetime
    updated_at: datetime
    categories: list[DriverLicenseCategoryRead]


class VehicleBase(BaseModel):
    make: str | None = Field(default=None, max_length=100)
    model: str | None = Field(default=None, max_length=100)
    year: int | None = Field(default=None, ge=1900, le=2100)
    vehicle_category: str | None = Field(default=None, max_length=1, pattern=VEHICLE_CATEGORY_PATTERN)
    is_foreign_registered: bool = False
    registration_number: str | None = Field(default=None, max_length=20)
    vin: str | None = Field(default=None, min_length=1, max_length=32)
    body_number: str | None = Field(default=None, max_length=50)
    chassis_number: str | None = Field(default=None, max_length=50)
    pts_type: str | None = Field(default=None, min_length=1, max_length=10)
    special_document_mode: bool = False
    special_document_type: str | None = Field(default=None, max_length=20)
    pts_series: str | None = Field(default=None, max_length=20)
    pts_number: str | None = Field(default=None, max_length=50)
    pts_issue_date: date | None = None
    sts_series: str | None = Field(default=None, max_length=20)
    sts_number: str | None = Field(default=None, max_length=50)
    sts_issue_date: date | None = None
    comment: str | None = None


class VehicleCreate(VehicleBase):
    @model_validator(mode="after")
    def normalize_and_validate(self) -> VehicleCreate:
        if self.make:
            self.make = self.make.strip() or None
        if self.model:
            self.model = self.model.strip() or None
        if self.registration_number:
            self.registration_number = (
                sub(r"\s+", "", self.registration_number.strip().upper()) or None
            )
            if self.registration_number and not fullmatch(
                rf"[0-9{VEHICLE_PLATE_LETTERS}]+", self.registration_number
            ):
                raise ValueError(
                    "Госномер может содержать только цифры и буквы А, В, Е, К, М, Н, О, Р, С, Т, У, Х "
                    "(в кириллице или латинице)."
                )

        if self.vin:
            self.vin = self.vin.strip().upper() or None
            if self.vin and not fullmatch(r"[A-HJ-NPR-Z0-9]{17}", self.vin):
                raise ValueError("VIN должен содержать 17 символов без I, O и Q.")

        if self.body_number:
            self.body_number = self.body_number.strip().upper() or None
        if self.chassis_number:
            self.chassis_number = self.chassis_number.strip().upper() or None

        self.special_document_type = (
            self.special_document_type.strip().lower() if self.special_document_type else None
        )
        if self.special_document_mode:
            if self.special_document_type not in {"psm", "foreign"}:
                raise ValueError("Для ПСМ / иностранного ТС укажите тип документа.")
            self.pts_type = None
        else:
            self.special_document_type = None
            if self.pts_type:
                self.pts_type = self.pts_type.strip().lower() or None
                self.pts_type = {"птс": "pts", "эптс": "epts"}.get(self.pts_type, self.pts_type)
                if self.pts_type not in {"pts", "epts"}:
                    raise ValueError("Тип документа должен быть ПТС или ЭПТС.")

        self.pts_series = (
            self.pts_series.replace(" ", "").strip().upper() if self.pts_series else None
        )
        self.pts_number = self.pts_number.replace(" ", "").strip() if self.pts_number else None
        self.sts_series = (
            self.sts_series.replace(" ", "").strip().upper() if self.sts_series else None
        )
        self.sts_number = self.sts_number.replace(" ", "").strip() if self.sts_number else None

        if self.special_document_mode:
            if any((self.pts_series, self.pts_number)) and self.pts_issue_date is None:
                raise ValueError("Для документа ПСМ / иностранного ТС укажите дату выдачи.")
        elif self.pts_type == "pts":
            if not self.pts_series or not fullmatch(r"\d{2}[А-ЯЁ]{2}", self.pts_series):
                raise ValueError("Серия ПТС: 2 цифры и 2 русские буквы, например 11АА.")
            if not self.pts_number or not fullmatch(r"\d{6}", self.pts_number):
                raise ValueError("Номер ПТС должен содержать 6 цифр.")
            if self.pts_issue_date is None:
                raise ValueError("Для ПТС укажите дату выдачи.")
        elif self.pts_type == "epts":
            if self.pts_series:
                raise ValueError("У ЭПТС серии нет.")
            if not self.pts_number or not fullmatch(r"\d{15}", self.pts_number):
                raise ValueError("Номер ЭПТС должен содержать 15 цифр.")
            if self.pts_issue_date is None:
                raise ValueError("Для ЭПТС укажите дату выдачи.")
        elif any((self.pts_series, self.pts_number, self.pts_issue_date)):
            raise ValueError("Для ПТС / ЭПТС укажите тип документа.")

        if any((self.sts_series, self.sts_number, self.sts_issue_date)):
            if not self.sts_series or not self.sts_number or self.sts_issue_date is None:
                raise ValueError("Для СТС укажите серию, номер и дату выдачи.")
            if not self.special_document_mode:
                if not fullmatch(r"(?:\d{4}|\d{2}[А-ЯЁ]{2})", self.sts_series):
                    raise ValueError("Серия СТС: 4 цифры или 2 цифры и 2 русские буквы.")
                if not fullmatch(r"\d{6}", self.sts_number):
                    raise ValueError("Номер СТС должен содержать 6 цифр.")

        if not any((self.make, self.model, self.registration_number, self.vin, self.body_number, self.chassis_number)):
            raise ValueError("Укажите хотя бы марку/модель, госномер, VIN, номер кузова или номер шасси.")
        return self


class VehicleRead(VehicleBase):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    association_type: str = "direct"
    association_client_id: UUID | None = None
    association_client_name: str | None = None
    created_at: datetime
    updated_at: datetime


class VehicleSearchResult(BaseModel):
    id: UUID
    title: str
    details: str
    associated_client_names: list[str]


INSURANCE_TYPES_PATTERN = r"^(osago|kasko|mortgage|accident|travel|property|dms|ifl|vzr|other)$"
REQUEST_STATUS_PATTERN = r"^(draft|awaiting_documents|calculating|quote_sent|underwriting|awaiting_payment|issued|refused|cancelled|won)$"
REQUEST_SOURCE_PATTERN = r"^(telegram|max|whatsapp|phone|email|manual|renewal|other|deal)$"
PARTICIPANT_ROLE_PATTERN = r"^(owner|policyholder|driver|insured|beneficiary|borrower|co_borrower|other)$"


DRIVER_LICENSE_SERIES_PATTERN = r"\d{4}"
DRIVER_LICENSE_NUMBER_PATTERN = r"\d{6}"
DRIVER_LICENSE_CATEGORIES = ("A", "B", "C", "D")

OSAGO_REGISTRATION_COUNTRIES = ("russia", "other")
OSAGO_PURPOSES = {
    "personal",
    "taxi",
    "training",
    "rental",
    "passenger_transport",
    "dangerous_goods",
    "road_special",
    "emergency_utility",
    "other",
}
OSAGO_USAGE_PERIODS_RUSSIA = {"3", "4", "5", "6", "7", "8", "9", "10_plus"}
OSAGO_USAGE_PERIODS_OTHER = {
    "5_15_days",
    "16_days_to_month",
    "2_months",
    "3",
    "4",
    "5",
    "6",
    "7",
    "8",
    "9",
    "10",
    "11",
    "12",
}


class PreviousDriverLicenseData(BaseModel):
    is_foreign: bool = False
    country: str | None = Field(default=None, max_length=100)
    series: str | None = Field(default=None, max_length=20)
    number: str | None = Field(default=None, max_length=20)
    previous_name_unchanged: bool = False
    previous_last_name: str | None = Field(default=None, max_length=100)
    previous_first_name: str | None = Field(default=None, max_length=100)
    previous_middle_name: str | None = Field(default=None, max_length=100)

    @model_validator(mode="after")
    def normalize_and_validate(self) -> PreviousDriverLicenseData:
        self.country = self.country.strip() if self.country else None
        if self.is_foreign:
            self.series = self.series.strip() if self.series else None
            self.number = self.number.strip() if self.number else None
            if not self.country:
                raise ValueError("Для иностранного предыдущего ВУ укажите страну выдачи.")
            if not self.number or len(sub(r"\s+", "", self.number)) > 10:
                raise ValueError("Номер иностранного предыдущего ВУ должен содержать не более 10 символов.")
            if self.series and len(sub(r"\s+", "", self.series)) > 4:
                raise ValueError("Серия иностранного предыдущего ВУ должна содержать не более 4 символов.")
        else:
            self.series = sub(r"\s+", "", self.series.strip()) if self.series else None
            self.number = sub(r"\s+", "", self.number.strip()) if self.number else None
            if not self.series or not fullmatch(DRIVER_LICENSE_SERIES_PATTERN, self.series):
                raise ValueError("Серия предыдущего ВУ должна содержать 4 цифры.")
            if not self.number or not fullmatch(DRIVER_LICENSE_NUMBER_PATTERN, self.number):
                raise ValueError("Номер предыдущего ВУ должен содержать 6 цифр.")
        if self.previous_name_unchanged:
            pass
        elif not any((self.previous_last_name, self.previous_first_name, self.previous_middle_name)):
            raise ValueError("Укажите ФИО из предыдущего ВУ или отметьте «ФИО не менял».")
        return self


class DriverLicenseData(BaseModel):
    is_foreign: bool = False
    license_country: str | None = Field(default=None, max_length=100)
    license_series: str | None = Field(default=None, max_length=20)
    license_number: str | None = Field(default=None, max_length=20)
    license_issue_date: date | None = None
    category_experience_start_dates: dict[str, date] | None = None
    previous_license: PreviousDriverLicenseData | None = None
    application_experience_start_date: date | None = None

    @model_validator(mode="after")
    def normalize_and_validate(self) -> DriverLicenseData:
        self.license_country = self.license_country.strip() if self.license_country else None
        if self.is_foreign:
            if self.license_series:
                self.license_series = self.license_series.strip() or None
            if self.license_number:
                self.license_number = self.license_number.strip() or None
        else:
            if self.license_series:
                self.license_series = sub(r"\s+", "", self.license_series.strip()) or None
            if self.license_number:
                self.license_number = sub(r"\s+", "", self.license_number.strip()) or None
        has_driver_data = any(
            (
                self.license_series,
                self.license_number,
                self.license_issue_date,
                self.category_experience_start_dates,
                self.previous_license,
                self.is_foreign,
                self.license_country,
            )
        )
        if has_driver_data:
            if self.is_foreign:
                if not self.license_country:
                    raise ValueError("Для иностранного ВУ укажите страну выдачи.")
                if not self.license_number or len(sub(r"\s+", "", self.license_number)) > 10:
                    raise ValueError("Номер иностранного ВУ должен содержать не более 10 символов.")
                if self.license_series and len(sub(r"\s+", "", self.license_series)) > 4:
                    raise ValueError("Серия иностранного ВУ должна содержать не более 4 символов.")
            else:
                if not self.license_series or not fullmatch(DRIVER_LICENSE_SERIES_PATTERN, self.license_series):
                    raise ValueError("Серия ВУ должна содержать 4 цифры.")
                if not self.license_number or not fullmatch(DRIVER_LICENSE_NUMBER_PATTERN, self.license_number):
                    raise ValueError("Номер ВУ должен содержать 6 цифр.")
            if self.license_issue_date is None:
                raise ValueError("Для ВУ укажите дату выдачи.")
            if self.category_experience_start_dates:
                invalid_categories = set(self.category_experience_start_dates) - set(DRIVER_LICENSE_CATEGORIES)
                if invalid_categories:
                    raise ValueError("Стаж по категории можно указать только для A, B, C или D.")
                self.category_experience_start_dates = {
                    category: start_date
                    for category, start_date in self.category_experience_start_dates.items()
                    if start_date is not None
                } or None
            if not self.category_experience_start_dates:
                raise ValueError("Для ВУ укажите стаж хотя бы по одной категории.")
        # Controlled by the request service from the selected vehicle category.
        self.application_experience_start_date = None
        return self


class RequestParticipantCreate(BaseModel):
    client_id: UUID
    role: str = Field(min_length=1, max_length=30, pattern=PARTICIPANT_ROLE_PATTERN)
    role_data_json: dict[str, object] | None = None
    is_primary: bool = False

    @model_validator(mode="after")
    def validate_driver_data(self) -> RequestParticipantCreate:
        if self.role == "driver" and self.role_data_json is not None:
            data = DriverLicenseData.model_validate(self.role_data_json)
            self.role_data_json = data.model_dump(mode="json", exclude_none=True) or None
        return self


class RequestParticipantRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    client_id: UUID
    client_name: str
    role: str
    role_data_json: dict[str, object] | None
    is_primary: bool
    created_at: datetime
    ended_at: datetime | None


class RequestObjectCreate(BaseModel):
    vehicle_id: UUID
    role: str | None = Field(default="main", max_length=30)


class RequestObjectRead(BaseModel):
    request_id: UUID
    insured_object_id: UUID
    object_type: str
    name: str
    vehicle_id: UUID | None
    role: str | None
    created_at: datetime


class OsagoProductData(BaseModel):
    driver_admission: str = Field(default="limited", pattern=r"^(limited|unlimited)$")
    usage_purpose: str = Field(default="personal")
    registration_country: str = Field(default="russia", pattern=r"^(russia|other)$")
    trailer: bool = False
    registration_or_inspection: bool = False
    usage_period: str = "10_plus"
    insurance_phone: str | None = Field(default=None, max_length=255)
    insurance_email: str | None = Field(default=None, max_length=255)

    @model_validator(mode="after")
    def normalize_and_validate(self) -> OsagoProductData:
        if self.usage_purpose not in OSAGO_PURPOSES:
            raise ValueError("Укажите корректную цель использования.")
        if self.registration_country == "russia":
            if self.registration_or_inspection:
                self.usage_period = "20_days"
            elif self.usage_period not in OSAGO_USAGE_PERIODS_RUSSIA:
                raise ValueError(
                    "Для России выберите период от 3 до 9 месяцев или 10 и более месяцев."
                )
        else:
            if self.registration_or_inspection:
                raise ValueError("Для транспорта из других стран режим регистрации/ТО недоступен.")
            if self.usage_period == "10_plus":
                self.usage_period = "12"
            elif self.usage_period not in OSAGO_USAGE_PERIODS_OTHER:
                raise ValueError("Для транспорта из других стран выберите допустимый период.")
        return self


class InsuranceRequestCreate(BaseModel):
    insurance_type: str = Field(pattern=INSURANCE_TYPES_PATTERN)
    source: str = Field(default="manual", pattern=REQUEST_SOURCE_PATTERN)
    parent_policy_id: UUID | None = None
    title: str | None = Field(default=None, max_length=255)
    start_date: date | None = None
    end_date: date | None = None
    comment: str | None = None
    product_data_json: dict[str, object] | None = None

    @model_validator(mode="after")
    def validate_dates_and_product_data(self) -> InsuranceRequestCreate:
        if self.start_date is not None and self.end_date is not None and self.end_date < self.start_date:
            raise ValueError("Дата окончания заявки не может быть раньше даты начала.")
        if self.insurance_type == "osago":
            data = OsagoProductData.model_validate(self.product_data_json or {})
            self.product_data_json = data.model_dump(mode="json")
        return self


class InsuranceRequestUpdate(InsuranceRequestCreate):
    status: str = Field(default="draft", pattern=REQUEST_STATUS_PATTERN)
    refusal_reason_id: UUID | None = None
    refusal_comment: str | None = Field(default=None, max_length=1000)


class RequestFullParticipant(BaseModel):
    client_id: UUID
    role: str = Field(min_length=1, max_length=30)
    role_data_json: dict[str, object] | None = None
    is_primary: bool = False


class RequestFullObject(BaseModel):
    vehicle_id: UUID
    role: str | None = Field(default=None, max_length=30)


class RequestFullSave(InsuranceRequestUpdate):
    """Everything the request form edits, saved in a single transaction."""

    participants: list[RequestFullParticipant] = Field(default_factory=list)
    objects: list[RequestFullObject] = Field(default_factory=list)
    selected_document_ids: list[UUID] = Field(default_factory=list)
    take_snapshot: bool = True


class RefusalReasonCreate(BaseModel):
    label: str = Field(min_length=1, max_length=120)
    is_active: bool = True
    sort_order: int = Field(default=0, ge=0, le=1000)

    @model_validator(mode="after")
    def validate_label(self) -> RefusalReasonCreate:
        self.label = self.label.strip()
        if not self.label:
            raise ValueError("Укажите причину.")
        return self


class RefusalReasonUpdate(BaseModel):
    label: str | None = Field(default=None, min_length=1, max_length=120)
    is_active: bool | None = None
    sort_order: int | None = Field(default=None, ge=0, le=1000)

    @model_validator(mode="after")
    def validate_label(self) -> RefusalReasonUpdate:
        if self.label is not None:
            self.label = self.label.strip()
            if not self.label:
                raise ValueError("Укажите причину.")
        if all(value is None for value in (self.label, self.is_active, self.sort_order)):
            raise ValueError("Нечего изменять.")
        return self


class RefusalReasonRead(RefusalReasonCreate):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    created_at: datetime
    updated_at: datetime


class RequestRefusalUpdate(BaseModel):
    refusal_reason_id: UUID | None = None
    refusal_comment: str | None = Field(default=None, max_length=1000)


class RequestStatusHistoryRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    request_id: UUID
    from_status: str | None
    to_status: str
    source: str
    changed_at: datetime


class InsuranceRequestRead(BaseModel):
    id: UUID
    client_id: UUID
    client_name: str
    insurance_type: str
    status: str
    source: str
    title: str
    start_date: date | None
    end_date: date | None
    comment: str | None
    product_data_json: dict[str, object] | None
    deal_amount: Decimal | None = None
    refusal_reason_id: UUID | None = None
    refusal_comment: str | None = None
    closed_at: datetime | None
    needs_fresh_calculation: bool = False
    created_at: datetime
    updated_at: datetime
    participants: list[RequestParticipantRead]
    objects: list[RequestObjectRead]


class RequestBoardRead(BaseModel):
    total: int
    counts: dict[str, int]
    active: list[InsuranceRequestRead]
    issued: list[InsuranceRequestRead]
    archive: list[InsuranceRequestRead]


class TaskCreate(BaseModel):
    client_id: UUID | None = None
    request_id: UUID | None = None
    policy_id: UUID | None = None
    title: str = Field(min_length=1, max_length=255)
    description: str | None = None
    task_type: str = Field(default="general", max_length=30)
    start_date: date
    due_date: date
    recurrence: str = Field(default="none", pattern=r"^(none|annually)$")
    recurrence_years: int = Field(default=1, ge=1, le=10)

    @model_validator(mode="after")
    def validate_dates(self) -> TaskCreate:
        if self.due_date < self.start_date:
            raise ValueError("Срок окончания задачи не может быть раньше начала.")
        return self


class TaskUpdate(TaskCreate):
    status: str = Field(default="open", pattern=r"^(open|in_progress|completed|cancelled)$")
    schedule_manually_edited: bool = False


class TaskScheduleUpdate(BaseModel):
    start_date: date
    due_date: date

    @model_validator(mode="after")
    def validate_dates(self) -> TaskScheduleUpdate:
        if self.due_date < self.start_date:
            raise ValueError("Срок окончания задачи не может быть раньше начала.")
        return self


class TaskDependencyRead(BaseModel):
    id: UUID
    title: str
    status: str
    start_date: date
    due_date: date


class TaskDependenciesRead(BaseModel):
    depends_on: list[TaskDependencyRead] = Field(default_factory=list)
    dependents: list[TaskDependencyRead] = Field(default_factory=list)


class TaskDependenciesUpdate(BaseModel):
    depends_on_ids: list[UUID] = Field(default_factory=list)


class TaskRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: UUID
    client_id: UUID | None
    client_name: str | None = None
    request_id: UUID | None
    request_title: str | None = None
    policy_id: UUID | None = None
    title: str
    description: str | None
    status: str
    task_type: str
    start_date: date
    due_date: date
    recurrence: str
    recurrence_years: int
    schedule_manually_edited: bool
    completed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class TaskCompleteResult(BaseModel):
    task: TaskRead
    next_task: TaskRead | None = None
    requires_confirmation: bool = False
    message: str | None = None


class RequestDocumentSelectionUpdate(BaseModel):
    selected_document_ids: list[UUID] = Field(default_factory=list)


class RequestDocumentOptionRead(BaseModel):
    id: UUID
    client_id: UUID
    client_name: str
    vehicle_id: UUID | None
    document_type: str
    title: str
    series: str | None
    number: str | None
    department_code: str | None
    issued_by: str | None
    issue_date: date | None
    expiry_date: date | None
    notes: str | None
    is_current: bool
    selected: bool = False


class RequestDataSnapshotRead(BaseModel):
    id: UUID
    request_id: UUID
    version: int
    snapshot_type: str
    data_json: dict[str, object]
    created_at: datetime


class CalculationAttemptCreate(BaseModel):
    provider_code: str = Field(default="manual", min_length=1, max_length=100)
    provider_type: str = Field(default="manual", pattern=r"^(manual|insurer|aggregator)$")

    @model_validator(mode="after")
    def normalize_provider(self) -> CalculationAttemptCreate:
        self.provider_code = self.provider_code.strip().lower()
        if not self.provider_code:
            raise ValueError("\u0423\u043a\u0430\u0436\u0438\u0442\u0435 \u043a\u043e\u0434 \u0438\u0441\u0442\u043e\u0447\u043d\u0438\u043a\u0430 \u0440\u0430\u0441\u0447\u0451\u0442\u0430.")
        return self


class CalculationAttemptRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    request_id: UUID
    snapshot_id: UUID | None
    sequence: int
    provider_code: str
    provider_type: str
    status: str
    request_snapshot_json: dict[str, object]
    result_metadata_json: dict[str, object] | None
    error_code: str | None
    error_message: str | None
    started_at: datetime
    finished_at: datetime | None


class InsuranceQuoteCreate(BaseModel):
    insurer_code: str | None = Field(default=None, max_length=100)
    insurer_name: str = Field(min_length=1, max_length=255)
    product_name: str | None = Field(default=None, max_length=255)
    external_quote_id: str | None = Field(default=None, max_length=255)
    premium_amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    currency: str = Field(default="RUB", min_length=3, max_length=3)
    valid_until: datetime | None = None
    details_json: dict[str, object] | None = None

    @model_validator(mode="after")
    def normalize_quote(self) -> InsuranceQuoteCreate:
        self.insurer_name = self.insurer_name.strip()
        self.currency = self.currency.upper()
        if not self.insurer_name:
            raise ValueError("\u0423\u043a\u0430\u0436\u0438\u0442\u0435 \u0441\u0442\u0440\u0430\u0445\u043e\u0432\u0443\u044e \u043a\u043e\u043c\u043f\u0430\u043d\u0438\u044e.")
        if self.currency != "RUB":
            raise ValueError("\u041d\u0430 \u043f\u0435\u0440\u0432\u043e\u043c \u044d\u0442\u0430\u043f\u0435 \u043f\u043e\u0434\u0434\u0435\u0440\u0436\u0438\u0432\u0430\u044e\u0442\u0441\u044f \u043f\u0440\u0435\u0434\u043b\u043e\u0436\u0435\u043d\u0438\u044f \u0432 RUB.")
        return self


class InsuranceQuoteStatusUpdate(BaseModel):
    status: str = Field(pattern=r"^(offered|selected|rejected|expired)$")
    refusal_reason: str | None = Field(default=None, max_length=2000)

    @model_validator(mode="after")
    def validate_reason(self) -> InsuranceQuoteStatusUpdate:
        if self.status == "rejected" and not (self.refusal_reason or "").strip():
            raise ValueError("\u0414\u043b\u044f \u043e\u0442\u043a\u043b\u043e\u043d\u0451\u043d\u043d\u043e\u0433\u043e \u043f\u0440\u0435\u0434\u043b\u043e\u0436\u0435\u043d\u0438\u044f \u0443\u043a\u0430\u0436\u0438\u0442\u0435 \u043f\u0440\u0438\u0447\u0438\u043d\u0443 \u043e\u0442\u043a\u0430\u0437\u0430.")
        if self.refusal_reason:
            self.refusal_reason = self.refusal_reason.strip() or None
        return self


class InsuranceQuoteRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    request_id: UUID
    calculation_attempt_id: UUID
    insurer_code: str | None
    insurer_name: str
    product_name: str | None
    external_quote_id: str | None
    premium_amount: Decimal
    currency: str
    status: str
    valid_until: datetime | None
    details_json: dict[str, object] | None
    refusal_reason: str | None
    sent_to_client_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class InsuranceQuoteSentUpdate(BaseModel):
    sent: bool = True


class IssuedPolicyCreate(BaseModel):
    client_id: UUID | None = None
    vehicle_id: UUID | None = None
    quote_id: UUID | None = None
    insurer_name: str = Field(min_length=1, max_length=255)
    product_name: str | None = Field(default=None, max_length=255)
    policy_number: str | None = Field(default=None, max_length=100)
    status: str = Field(default="issued", pattern=r"^(issued|active|expired|cancelled)$")
    payment_status: str = Field(default="unpaid", pattern=r"^(unpaid|partial|paid|refunded)$")
    premium_amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    commission_amount: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    currency: str = Field(default="RUB", min_length=3, max_length=3)
    issued_at: date
    start_date: date
    end_date: date
    notes: str | None = Field(default=None, max_length=10000)

    @model_validator(mode="after")
    def normalize_policy(self) -> IssuedPolicyCreate:
        self.insurer_name = self.insurer_name.strip()
        self.policy_number = (self.policy_number or "").strip() or None
        if not self.insurer_name:
            raise ValueError("Укажите страховую компанию.")
        if self.policy_number is None and self.payment_status != "unpaid":
            raise ValueError("Укажите номер полиса: без номера можно сохранить только неоплаченный полис.")
        if self.end_date < self.start_date:
            raise ValueError("Дата окончания полиса не может быть раньше даты начала.")
        if self.currency != "RUB":
            raise ValueError("Сейчас поддерживаются только полисы в рублях (RUB).")
        return self


class ExternalPolicyCreate(BaseModel):
    """A policy the client brought from another agent/insurer: no request, only the client's own data."""

    insurer_name: str = Field(min_length=1, max_length=255)
    product_name: str | None = Field(default=None, max_length=255)
    policy_number: str | None = Field(default=None, max_length=100)
    payment_status: str = Field(default="paid", pattern=r"^(unpaid|partial|paid|refunded)$")
    premium_amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    commission_amount: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    issued_at: date
    start_date: date
    end_date: date
    vehicle_id: UUID | None = None
    notes: str | None = Field(default=None, max_length=10000)

    @model_validator(mode="after")
    def normalize_policy(self) -> ExternalPolicyCreate:
        self.insurer_name = self.insurer_name.strip()
        self.product_name = (self.product_name or "").strip() or None
        self.policy_number = (self.policy_number or "").strip() or None
        if not self.insurer_name:
            raise ValueError("Укажите страховую компанию.")
        if self.end_date < self.start_date:
            raise ValueError("Дата окончания полиса не может быть раньше даты начала.")
        return self


class PolicyEdit(BaseModel):
    """Full edit of a recorded policy: corrections of number, dates, money and the car."""

    insurer_name: str = Field(min_length=1, max_length=255)
    product_name: str | None = Field(default=None, max_length=255)
    policy_number: str | None = Field(default=None, max_length=100)
    status: str = Field(default="active", pattern=r"^(issued|active|expired|cancelled)$")
    payment_status: str = Field(default="paid", pattern=r"^(unpaid|partial|paid|refunded)$")
    premium_amount: Decimal = Field(gt=0, max_digits=12, decimal_places=2)
    commission_amount: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)
    issued_at: date
    start_date: date
    end_date: date
    vehicle_id: UUID | None = None
    notes: str | None = Field(default=None, max_length=10000)

    @model_validator(mode="after")
    def normalize_policy(self) -> PolicyEdit:
        self.insurer_name = self.insurer_name.strip()
        self.product_name = (self.product_name or "").strip() or None
        self.policy_number = (self.policy_number or "").strip() or None
        if not self.insurer_name:
            raise ValueError("Укажите страховую компанию.")
        if self.end_date < self.start_date:
            raise ValueError("Дата окончания полиса не может быть раньше даты начала.")
        return self


class IssuedPolicyUpdate(BaseModel):
    """Fields that usually become known after the policy was first recorded."""

    commission_amount: Decimal | None = Field(default=None, ge=0, max_digits=12, decimal_places=2)

    policy_number: str | None = Field(default=None, max_length=100)
    payment_status: str | None = Field(default=None, pattern=r"^(unpaid|partial|paid|refunded)$")
    status: str | None = Field(default=None, pattern=r"^(issued|active|expired|cancelled)$")
    notes: str | None = Field(default=None, max_length=10000)


class IssuedPolicyRead(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: UUID
    request_id: UUID | None
    client_id: UUID
    vehicle_id: UUID | None
    quote_id: UUID | None
    insurer_name: str
    product_name: str | None
    policy_number: str | None
    status: str
    payment_status: str
    source: str = "crm"
    premium_amount: Decimal
    commission_amount: Decimal | None
    currency: str
    issued_at: date
    start_date: date
    end_date: date
    notes: str | None
    created_at: datetime
    updated_at: datetime


class ClientPolicyRead(BaseModel):
    """A policy as the client card shows it: who, what, until when."""

    id: UUID
    request_id: UUID | None
    insurer_name: str
    product_name: str | None
    policy_number: str | None
    status: str
    payment_status: str
    source: str = "crm"
    premium_amount: Decimal
    commission_amount: Decimal | None
    currency: str
    issued_at: date
    start_date: date
    end_date: date
    vehicle_name: str | None
    days_left: int


class ClientHistoryEntryRead(BaseModel):
    """One status change of one of the client's requests."""

    id: UUID
    request_id: UUID
    request_title: str
    from_status: str | None
    to_status: str
    source: str
    changed_at: datetime


class SearchResultRead(BaseModel):
    """One row of the dashboard search: a client, a request or a policy."""

    kind: str
    id: UUID
    title: str
    subtitle: str | None
    url: str
    match_type: str | None
    match_value: str | None


class ClientStatsRead(BaseModel):
    """The small numbers on a client card."""

    client_id: UUID
    policies_total: int
    next_policy_end: date | None
    open_requests: int
    open_tasks: int
