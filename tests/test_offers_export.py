"""Offers → CSV for Excel."""
from datetime import date
from decimal import Decimal
from pathlib import Path

from auto_insurer.services.offers_export import build_offers_csv

SRC = Path(__file__).resolve().parents[1] / "src/auto_insurer"


def test_csv_has_bom_semicolons_and_russian_numbers():
    text = build_offers_csv([{"insurer_name": "Альфа", "product_name": "ОСАГО", "premium_amount": Decimal("8450.5"),
                              "valid_until": date(2026, 12, 1), "status": "offered"}])
    assert text.startswith("﻿")
    lines = text.lstrip("﻿").split("\r\n")
    assert lines[0] == "Страховая;Продукт;Премия, ₽;Действует до;Статус"
    assert lines[1] == "Альфа;ОСАГО;8450,50;01.12.2026;Предложено"


def test_formula_like_cells_are_neutralised():
    text = build_offers_csv([{"insurer_name": "=HYPERLINK(\"x\")", "premium_amount": 1, "status": "offered"}])
    assert "'=HYPERLINK" in text and ";=HYPERLINK" not in text and "\r\n=HYPERLINK" not in text


def test_empty_list_gives_only_header():
    assert build_offers_csv([]).count("\r\n") == 1


def test_route_and_button_exist():
    assert "/api/requests/{request_id}/offers.csv" in (SRC / "api.py").read_text(encoding="utf-8")
    assert "offers.csv" in (SRC / "web/static/request-ui.js").read_text(encoding="utf-8")
