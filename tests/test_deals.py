"""Imported deals: amount parsing and the analytics summary."""
from datetime import date
from decimal import Decimal
from types import SimpleNamespace

from auto_insurer.services import deals


class _Session:
    def __init__(self, rows):
        self.rows = rows

    def scalars(self, statement):
        return SimpleNamespace(all=lambda: self.rows)

    def scalar(self, statement):
        return len(self.rows)


def test_deal_amount_is_parsed_from_the_comment():
    assert deals.parse_deal_amount("Стоимость: 7 302,09\nЭтап: Успешно закрыто") == Decimal("7302.09")
    assert deals.parse_deal_amount("") is None
    assert deals.parse_deal_amount("Стоимость: nope") is None


def test_deals_summary_counts_and_sums_the_period():
    rows = [
        SimpleNamespace(comment="Стоимость: 7 302,09", start_date=date(2025, 6, 8)),
        SimpleNamespace(comment="Стоимость: 5 000", start_date=date(2025, 7, 1)),
    ]
    summary = deals.deals_summary(_Session(rows), start=date(2025, 1, 1), end=date(2025, 12, 31))
    assert summary == {
        "count": 2, "ever_count": 2, "priced": 2, "premium": "12 302,09", "average": "6 151,04",
    }


def test_deal_insurance_type_classifies_products():
    from auto_insurer.services.imports import _deal_insurance_type

    assert _deal_insurance_type({"title": "ИФЛ квартира", "description": ""}) == "property"
    assert _deal_insurance_type({"title": "Ипотека Сбербанк", "description": ""}) == "mortgage"
    assert _deal_insurance_type({"title": "ОСАГО Toyota", "description": ""}) == "osago"
    assert _deal_insurance_type({"title": "КАСКО", "description": ""}) == "kasko"


def test_request_deal_amount_prefers_the_field_over_the_comment():
    row = SimpleNamespace(deal_amount=Decimal("7302.09"), comment="Стоимость: 100")
    assert deals.request_deal_amount(row) == Decimal("7302.09")
    legacy = SimpleNamespace(comment="Стоимость: 5 000")
    assert deals.request_deal_amount(legacy) == Decimal(5000)
