import pytest

from auto_insurer.services.request_statuses import ACTIVE_STATUSES, STATUS_LABELS
from auto_insurer.services.requests import RequestStatusError, validate_status_change

ALL = list(STATUS_LABELS)


def test_same_status_is_always_allowed():
    for status in ALL:
        validate_status_change(status, status, has_issued_policy=False, has_sent_quote=True)


def test_issued_requires_a_recorded_policy():
    for current in ACTIVE_STATUSES + ("refused",):
        with pytest.raises(RequestStatusError):
            validate_status_change(current, "issued", has_issued_policy=False, has_sent_quote=True)
        validate_status_change(current, "issued", has_issued_policy=True, has_sent_quote=True)


def test_issued_request_can_only_be_cancelled():
    validate_status_change("issued", "cancelled", has_issued_policy=True, has_sent_quote=True)
    for new in ALL:
        if new in ("issued", "cancelled"):
            continue
        with pytest.raises(RequestStatusError):
            validate_status_change("issued", new, has_issued_policy=True, has_sent_quote=True)


def test_refused_and_cancelled_requests_can_be_reopened_and_stages_reordered():
    for current in ("refused", "cancelled"):
        validate_status_change(current, "awaiting_documents", has_issued_policy=False, has_sent_quote=True)
    validate_status_change("awaiting_payment", "calculating", has_issued_policy=False, has_sent_quote=True)
    validate_status_change("underwriting", "refused", has_issued_policy=False, has_sent_quote=True)


def test_update_endpoint_maps_rule_violation_to_conflict():
    import inspect

    from auto_insurer import api

    assert "RequestStatusError" in inspect.getsource(api.update_request_endpoint)
    assert "409" in inspect.getsource(api.update_request_endpoint)


def test_awaiting_payment_requires_an_offer_handed_to_the_client():
    for current in ("draft", "calculating", "awaiting_documents", "underwriting"):
        with pytest.raises(RequestStatusError):
            validate_status_change(
                current, "awaiting_payment", has_issued_policy=False, has_sent_quote=False
            )
        validate_status_change(
            current, "awaiting_payment", has_issued_policy=False, has_sent_quote=True
        )


def test_quote_sent_requires_an_offer_handed_to_the_client():
    for current in ("draft", "awaiting_documents", "calculating", "underwriting"):
        with pytest.raises(RequestStatusError):
            validate_status_change(
                current, "quote_sent", has_issued_policy=False, has_sent_quote=False
            )
        validate_status_change(
            current, "quote_sent", has_issued_policy=False, has_sent_quote=True
        )


def test_status_labels_are_the_agent_stage_list():
    assert ALL == [
        "draft", "awaiting_documents", "calculating", "quote_sent", "underwriting",
        "awaiting_payment", "issued", "refused", "cancelled", "won",
    ]
    assert STATUS_LABELS["awaiting_payment"] == "Оформление"
    assert STATUS_LABELS["issued"] == "Полис оформлен"
