"""Saved driver licences: the request pre-fills them and writes edited data back to the client card."""
from datetime import date
from pathlib import Path
from types import SimpleNamespace

from auto_insurer.services import driver_licenses

ROOT = Path(__file__).resolve().parents[1]
STATIC = ROOT / "src/auto_insurer/web/static"


class _Scalars:
    def __init__(self, rows):
        self._rows = list(rows)

    def unique(self):
        return self

    def all(self):
        return self._rows


class FakeSession:
    def __init__(self, client, licenses=()):
        self.client = client
        self.licenses = list(licenses)
        self.commits = 0
        self.added = []

    def scalar(self, statement):
        return self.client

    def scalars(self, statement):
        return _Scalars(self.licenses)

    def add(self, entity):
        self.added.append(entity)

    def commit(self):
        self.commits += 1


def _role_data(**overrides):
    values = {
        "is_foreign": False, "license_country": None,
        "license_series": "9909", "license_number": "123456",
        "license_issue_date": "2018-01-10",
        "category_experience_start_dates": {"B": "2012-03-04"},
    }
    values.update(overrides)
    return values


def _client():
    return SimpleNamespace(
        id="c1", last_name="Иванов", first_name="Иван", middle_name="Петрович",
        archived_at=None,
    )


def _licence(**overrides):
    values = {
        "is_current": True, "is_foreign": False, "license_country": None,
        "series": "9909", "number": "123456", "issue_date": date(2018, 1, 10),
        "categories": [SimpleNamespace(category="B", experience_start_date=date(2012, 3, 4))],
    }
    values.update(overrides)
    return SimpleNamespace(**values)


def test_request_licence_payload_maps_current_fields_and_categories():
    payload = driver_licenses._request_license_payload(_role_data())
    assert payload is not None
    assert payload.is_current is True and payload.is_foreign is False
    assert payload.series == "9909" and payload.number == "123456"
    assert payload.issue_date == date(2018, 1, 10)
    assert [(item.category, item.experience_start_date) for item in payload.categories] == [
        ("B", date(2012, 3, 4))
    ]


def test_request_licence_payload_is_skipped_without_number():
    assert driver_licenses._request_license_payload({}) is None
    assert driver_licenses._request_license_payload(_role_data(license_number="")) is None
    assert driver_licenses._request_license_payload(None) is None
    assert driver_licenses._request_license_payload(_role_data(license_issue_date=None)) is not None


def test_same_current_licence_is_compared_by_number_date_and_categories():
    current = _licence()
    payload = driver_licenses._request_license_payload(_role_data())
    assert driver_licenses._same_current_license(current, payload) is True
    changed = driver_licenses._request_license_payload(_role_data(license_number="654321"))
    assert driver_licenses._same_current_license(current, changed) is False
    changed_date = driver_licenses._request_license_payload(_role_data(license_issue_date="2019-01-10"))
    assert driver_licenses._same_current_license(current, changed_date) is False


def test_unchanged_request_licence_does_not_create_a_new_record(monkeypatch):
    called = []
    monkeypatch.setattr(driver_licenses, "create_driver_license", lambda *args: called.append(args))
    current = _licence()
    session = FakeSession(_client(), [current])
    result = driver_licenses.save_current_driver_license_from_request(session, "c1", _role_data())
    assert result is current and called == []


def test_changed_request_licence_becomes_the_new_current_one(monkeypatch):
    captured = {}

    def fake_create(session, client_id, payload, **kwargs):
        captured["client_id"] = client_id
        captured["payload"] = payload
        return "created"

    monkeypatch.setattr(driver_licenses, "create_driver_license", fake_create)
    session = FakeSession(_client(), [_licence()])
    result = driver_licenses.save_current_driver_license_from_request(
        session, "c1", _role_data(license_number="654321")
    )
    assert result == "created" and captured["client_id"] == "c1"
    payload = captured["payload"]
    assert payload.number == "654321" and payload.is_current is True
    assert payload.holder_last_name == "Иванов" and payload.holder_first_name == "Иван"


def test_stale_request_licence_does_not_overwrite_a_newer_current_one(monkeypatch):
    called = []
    monkeypatch.setattr(driver_licenses, "create_driver_license", lambda *args: called.append(args))
    current = _licence(issue_date=date(2024, 5, 1), number="999999")
    session = FakeSession(_client(), [current])
    result = driver_licenses.save_current_driver_license_from_request(
        session, "c1", _role_data(license_number="123456", license_issue_date="2018-01-10")
    )
    assert result is current and called == []


def test_request_service_saves_the_licence_only_for_drivers():
    source = (ROOT / "src/auto_insurer/services/requests.py").read_text(encoding="utf-8")
    assert 'if data.role == "driver":' in source
    assert "save_current_driver_license_from_request(session, data.client_id, participant.role_data_json)" in source


def test_request_form_offers_saved_current_and_previous_licences():
    script = (STATIC / "request-ui.js").read_text(encoding="utf-8")
    assert "ВУ из карточки клиента" in script
    assert "Прежнее ВУ из карточки" in script
    assert "driver-saved-license" in script
    assert "previous-saved-license" in script
    assert "/driver-licenses" in script


def test_only_the_first_driver_is_marked_primary_when_saving():
    script = (STATIC / "request-ui.js").read_text(encoding="utf-8")
    assert "is_primary: index === 0" in script
    assert "{...participant, is_primary:true}" not in script
    assert "fillCurrentLicense" in script and "fillPreviousLicense" in script
    assert "renderDriverData(row, {})" in script  # changing the driver clears the old client's licence
    assert "licenseAutoFilled" in script  # unchecking «Указать предыдущее ВУ» must stick
    assert "delete row.dataset.licenseAutoFilled" in script


def test_issue_date_is_optional_for_a_driver_licence():
    from auto_insurer.schemas import DriverLicenseCreate, DriverLicenseData

    data = DriverLicenseCreate(series="9909", number="123456")
    assert data.issue_date is None
    request_data = DriverLicenseData(
        license_series="9909", license_number="123456",
        category_experience_start_dates={"B": "2012-03-04"},
    )
    assert "license_issue_date" not in request_data.model_dump(mode="json", exclude_none=True)


def test_request_ui_can_add_a_new_driver_as_a_client():
    script = (STATIC / "request-ui.js").read_text(encoding="utf-8")
    for needle in (
        "__new__", "data-create-driver-client", "Создать водителя", "/api/clients",
        "driverClientOptions", "Новый водитель",
    ):
        assert needle in script, needle
    assert "!data?.license_issue_date" not in script
    assert "if (!data?.license_number)" in script
