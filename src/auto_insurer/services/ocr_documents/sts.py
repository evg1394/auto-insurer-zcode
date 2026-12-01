"""Vehicle registration certificate (СТС): plate, VIN, make and model, year, owner."""
from __future__ import annotations

import re
from typing import Any

from ..ocr_engine import OcrBlock
from .common import (
    confidence_of,
    digits_only,
    field,
    find_blocks,
    format_date,
    group_lines,
    looks_like_vin,
    normalize_plate,
    normalize_vin,
    parse_date,
    strip_label_echo,
    text_right_of,
)

KEYWORDS = ("СВИДЕТЕЛЬСТВО О РЕГИСТРАЦИИ", "ТРАНСПОРТНОГО СРЕДСТВА", "СТС")
VIN_RE = re.compile(r"[A-HJ-NPR-Z0-9]{17}")
PLATE_RE = re.compile(r"[А-ЯA-Z]\s?\d{3}\s?[А-ЯA-Z]{2}\s?\d{2,3}")
YEAR_RE = re.compile(r"\b(19[89]\d|20[0-4]\d)\b")
SERIES_RE = re.compile(r"\b(\d{2})\s?([А-ЯA-Z]{2})\s?(\d{6})\b")
DIGIT_SERIES_RE = re.compile(r"\b(\d{2})\s?(\d{2})\s?(\d{6})\b")  # СТС prints «99 12 123456»


def _first_vin(blocks: list[OcrBlock]) -> tuple[str | None, float]:
    """Prefer the block that follows «ИДЕНТИФИКАЦИОННЫЙ НОМЕР»; skip captions that happen to be 17 letters."""
    for block in blocks:
        upper = block.text.upper()
        if "ИДЕНТИФИКАЦИОНН" in upper:
            tail = upper.split("НОМЕР", 1)[-1] if "НОМЕР" in upper else upper
            candidate = normalize_vin(tail)
            if looks_like_vin(candidate, tail):
                return candidate, block.score
    for block in blocks:
        for match in VIN_RE.finditer(normalize_vin(block.text)):
            if looks_like_vin(match.group(0), block.text):
                return match.group(0), block.score
    return None, 0.0


def _plate(blocks: list[OcrBlock]) -> tuple[str | None, float]:
    for block in blocks:
        match = PLATE_RE.search(block.text.upper())
        if match:
            value = normalize_plate(match.group(0))
            if 8 <= len(value) <= 9:
                return value, block.score
    return None, 0.0


def _series_number(blocks: list[OcrBlock]) -> tuple[str | None, str | None, float]:
    for block in blocks:
        upper = block.text.upper()
        match = SERIES_RE.search(upper) or DIGIT_SERIES_RE.search(upper)
        if match:
            return match.group(1) + match.group(2), match.group(3), block.score
    return None, None, 0.0


def _year(blocks: list[OcrBlock]) -> tuple[str | None, float]:
    for block in blocks:
        if "ВЫПУСК" in block.text.upper() or "ГОД" in block.text.upper():
            match = YEAR_RE.search(block.text)
            if match:
                return match.group(1), block.score
    for block in blocks:
        match = YEAR_RE.search(block.text)
        if match and not re.search(r"\d{2}[.\-]\d{2}[.\-]\d{4}", block.text):
            return match.group(1), block.score * 0.8
    return None, 0.0


def _make_model(lines, blocks: list[OcrBlock]) -> tuple[str | None, float]:
    for label in ("МАРКА", "МОДЕЛЬ"):
        value = text_right_of(label, blocks, lines)
        if value:
            value = strip_label_echo(value, ("МАРКА", "МОДЕЛЬ", "МАРКА,", "МОДЕЛЬ,"))
            if value:
                return value, 0.6
    return None, 0.0


def parse(blocks: list[OcrBlock], width: int = 0, height: int = 0) -> dict[str, Any]:
    notes: list[str] = []
    lines = group_lines(blocks)
    fields: dict[str, Any] = {}

    vin, vin_score = _first_vin(blocks)
    fields["vin"] = {**field(vin_score), "value": vin}
    plate, plate_score = _plate(blocks)
    fields["plate"] = {**field(plate_score), "value": plate}
    series, number, series_score = _series_number(blocks)
    fields["series"] = {**field(series_score), "value": series}
    fields["number"] = {**field(series_score), "value": number}
    make_model, make_score = _make_model(lines, blocks)
    fields["make_model"] = {**field(make_score), "value": make_model}
    year, year_score = _year(blocks)
    fields["year"] = {**field(year_score), "value": year}

    owner = text_right_of("СОБСТВЕННИК", blocks, lines)
    if owner is None:
        candidates = [
            line.text for line in lines
            if re.fullmatch(r"[А-ЯЁ][А-ЯЁ\s\-]+", line.text) and 5 < len(line.text) < 60
            and "СВИДЕТЕЛЬСТВО" not in line.text and "РЕГИСТРАЦИИ" not in line.text
        ]
        owner = candidates[0] if candidates else None
    fields["owner"] = {**field(0.5 if owner else 0.0), "value": owner}

    issue_date = None
    for line in lines:
        if "РЕГИСТРАЦИИ" in line.text.upper() or "ВЫДАЧИ" in line.text.upper():
            issue_date = format_date(parse_date(line.text))
            if issue_date:
                break
    if issue_date is None:
        dated = [parse_date(line.text) for line in lines]
        dated = [value for value in dated if value]
        issue_date = format_date(dated[0]) if dated else None
    fields["issue_date"] = {**field(0.5 if issue_date else 0.0), "value": issue_date}

    if find_blocks(["СТС"], blocks):
        notes.append("Найден СТС: проверьте серию и номер по документу.")
    if digits_only(vin or "") and (vin or "").isdigit():
        notes.append("VIN состоит только из цифр — проверьте распознавание.")
    return {"fields": fields, "notes": notes, "confidence": confidence_of(blocks)}
