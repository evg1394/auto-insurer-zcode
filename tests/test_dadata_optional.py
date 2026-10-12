from types import SimpleNamespace

from auto_insurer.services import dadata


def test_suggestions_return_empty_without_key(monkeypatch):
    monkeypatch.setattr(
        dadata,
        "get_settings",
        lambda: SimpleNamespace(dadata_enabled=True, dadata_api_key=None),
    )
    monkeypatch.setattr(
        dadata,
        "urlopen",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("network must not be called")),
    )
    assert dadata.suggest_addresses("Москва, Тверская") == []
    assert dadata.suggest_fms_units("770-001") == []


def test_suggestions_return_empty_when_integration_disabled(monkeypatch):
    monkeypatch.setattr(
        dadata,
        "get_settings",
        lambda: SimpleNamespace(dadata_enabled=False, dadata_api_key="test-key"),
    )
    monkeypatch.setattr(
        dadata,
        "urlopen",
        lambda *args, **kwargs: (_ for _ in ()).throw(AssertionError("network must not be called")),
    )
    assert dadata.suggest_addresses("Москва, Тверская") == []
