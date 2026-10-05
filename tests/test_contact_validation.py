import pytest
from pydantic import ValidationError

from auto_insurer.schemas import ClientContactCreate


def test_phone_must_use_plus_seven_and_ten_digits() -> None:
    contact = ClientContactCreate(contact_type="phone", value="+79991234567", purpose="insurance")
    assert contact.value == "+79991234567"


@pytest.mark.parametrize(
    "value",
    [
        "+7 999 123-45-67",
        "89991234567",
        "+7999123456",
        "+799912345678",
    ],
)
def test_phone_rejects_non_canonical_values(value: str) -> None:
    with pytest.raises(ValidationError):
        ClientContactCreate(contact_type="phone", value=value, purpose="insurance")


def test_email_accepts_common_latin_format() -> None:
    contact = ClientContactCreate(contact_type="email", value="ivan.petrov@example.ru", purpose="insurance")
    assert contact.value == "ivan.petrov@example.ru"


@pytest.mark.parametrize(
    "value",
    [
        "иван@example.ru",
        "ivan@example",
        "ivan@example.r",
        "ivan@example.ru.",
        "ivan..petrov@example.ru",
        "ivan@example..ru",
        "ivan@example.рф",
    ],
)
def test_email_rejects_invalid_formats(value: str) -> None:
    with pytest.raises(ValidationError):
        ClientContactCreate(contact_type="email", value=value, purpose="insurance")
