"""Connector layer: registry, demo connector labelling, integration spec for no-secret providers."""
import pytest

from auto_insurer.services import integrations
from auto_insurer.services.connectors import CONNECTORS, ConnectorError, get_connector
from auto_insurer.services.integrations import Credentials


class FakeSession:
    def __init__(self):
        self.rows = {}

    def get(self, model, key):
        return self.rows.get(key)

    def add(self, row):
        self.rows[row.provider] = row

    def commit(self):
        pass


def test_every_connector_is_a_registered_integration():
    for code in CONNECTORS:
        assert code in integrations.SPECS


def test_demo_is_off_by_default_and_needs_no_key():
    session = FakeSession()
    creds = integrations.resolve_credentials(session, "demo_insurer")
    assert creds.enabled is False and creds.available is False
    view = integrations.update_integration(session, "demo_insurer", enabled=True)
    assert view["available"] is True and view["configured"] is True and view["needs_secret"] is False


def test_demo_refuses_when_disabled():
    with pytest.raises(ConnectorError) as error:
        get_connector("demo_insurer").calculate({}, Credentials(False, None, needs_secret=False))
    assert error.value.code == "disabled"


def test_demo_quotes_are_labelled_stable_and_valid():
    creds = Credentials(True, None, needs_secret=False)
    connector = get_connector("demo_insurer")
    first = connector.calculate({"a": 1}, creds)
    assert first == connector.calculate({"a": 1}, creds)
    assert len(first) == 2 and all(q.premium_amount > 0 for q in first)
    assert all("демо" in q.insurer_name.lower() and q.details_json["demo"] is True for q in first)


def test_dadata_still_requires_a_key():
    assert Credentials(True, None).available is False
    assert Credentials(True, "k").available is True


def test_unknown_connector_is_none():
    assert get_connector("nope") is None
