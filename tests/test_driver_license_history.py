from datetime import date

import pytest

from auto_insurer.models import Client, DriverLicense, DriverLicenseCategory
from auto_insurer.schemas import DriverLicenseCreate


def test_driver_license_history_model_supports_current_and_historical_documents():
    client = Client(last_name="Иванов", first_name="Иван")
    license_record = DriverLicense(
        client=client,
        is_current=True,
        is_foreign=False,
        series="7712",
        number="123456",
        issue_date=date(2026, 5, 20),
        holder_last_name="Иванов",
        holder_first_name="Иван",
    )
    license_record.categories.append(
        DriverLicenseCategory(
            category="B",
            experience_start_date=date(2016, 6, 15),
        )
    )

    assert license_record.client is client
    assert license_record.is_current is True
    assert license_record.categories[0].category == "B"
    assert license_record.categories[0].experience_start_date == date(2016, 6, 15)


def test_driver_license_schema_preserves_foreign_document_and_categories():
    license_data = DriverLicenseCreate(
        is_current=False,
        is_foreign=True,
        license_country="Казахстан",
        series="AB",
        number="1234567",
        issue_date=date(2018, 4, 10),
        holder_last_name="Петров",
        holder_first_name="Пётр",
        categories=[
            {
                "category": "B",
                "experience_start_date": date(2018, 4, 10),
            }
        ],
    )

    assert license_data.is_current is False
    assert license_data.is_foreign is True
    assert license_data.license_country == "Казахстан"
    assert license_data.series == "AB"
    assert license_data.number == "1234567"
    assert license_data.categories[0].category == "B"


def test_russian_driver_license_requires_series_and_six_digit_number():
    with pytest.raises(ValueError):
        DriverLicenseCreate(
            series="12",
            number="123456",
            issue_date=date(2026, 5, 20),
        )

    with pytest.raises(ValueError):
        DriverLicenseCreate(
            series="7712",
            number="12345",
            issue_date=date(2026, 5, 20),
        )
