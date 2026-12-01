"""Vehicle passport (ПТС / ЭПТС): numbered fields, VIN, make and model, engine data, owner."""
from __future__ import annotations

import re
from typing import Any

from ..ocr_engine import OcrBlock
from .common import (
    confidence_of,
    field,
    format_date,
    group_lines,
    looks_like_vin,
    normalize_series,
    normalize_vin,
    parse_date,
    strip_label_echo,
    text_right_of,
)

KEYWORDS = ("ПАСПОРТ ТРАНСПОРТНОГО СРЕДСТВА", "ПТС", "ЭПТС", "ОСОБЫЕ ОТМЕТКИ")
VIN_RE = re.compile(r"[A-HJ-NPR-Z0-9]{17}")
SERIES_RE = re.compile(r"\b(\d{2})\s?([А-ЯЁA-Z]{2})\s?(\d{6})\b")
YEAR_RE = re.compile(r"\b(19[89]\d|20[0-4]\d)\b")
POWER_RE = re.compile(r"(\d{2,4}(?:[.,]\d)?)\s*(?:л\.?\s*с\.?|кВт|квт|kW)", re.IGNORECASE)

# Numbered captions printed on the ПТС form.
LABELS = {
    "make": ("МАРКА",),
    "model": ("МОДЕЛЬ", "МАРКА, МОДЕЛЬ"),
    "engine_number": ("НОМЕР ДВИГАТЕЛЯ", "ДВИГАТЕЛЬ"),
    "chassis": ("ШАССИ", "РАМА"),
    "body": ("КУЗОВ",),
    "color": ("ЦВЕТ",),
    "power": ("МОЩНОСТЬ",),
    "owner": ("СОБСТВЕННИК",),
}


def _vin(blocks: list[OcrBlock]) -> tuple[str | None, float]:
    """Prefer the block under «ИДЕНТИФИКАЦИОННЫЙ НОМЕР»; a 17-letter caption is not a VIN."""
    for block in blocks:
        if "ИДЕНТИФИКАЦИОНН" in block.text.upper():
            tail = block.text.upper().split("НОМЕР", 1)[-1]
            candidate = normalize_vin(tail)
            if looks_like_vin(candidate, tail):
                return candidate, block.score
    for block in blocks:
        for match in VIN_RE.finditer(normalize_vin(block.text)):
            if looks_like_vin(match.group(0), block.text):
                return match.group(0), block.score
    return None, 0.0


def _labeled(blocks: list[OcrBlock], lines, labels: tuple[str, ...]) -> tuple[str | None, float]:
    for label in labels:
        value = text_right_of(label, blocks, lines)
        if value:
            value = strip_label_echo(value, labels + ("МОДЕЛЬ", "МАРКА"))
            if len(value) > 1:
                return value, 0.6
    return None, 0.0


def parse(blocks: list[OcrBlock], width: int = 0, height: int = 0) -> dict[str, Any]:
    notes: list[str] = []
    lines = group_lines(blocks)
    fields: dict[str, Any] = {}

    vin, vin_score = _vin(blocks)
    fields["vin"] = {**field(vin_score), "value": vin}

    series = number = None
    series_score = 0.0
    for block in blocks:
        match = SERIES_RE.search(block.text.upper())
        if match:
            series = match.group(1) + normalize_series(match.group(2))
            number, series_score = match.group(3), block.score
            break
    fields["series"] = {**field(series_score), "value": series}
    fields["number"] = {**field(series_score), "value": number}

    for key in ("make", "model", "engine_number", "chassis", "body", "color", "owner"):
        value, score = _labeled(blocks, lines, LABELS[key])
        fields[key] = {**field(score), "value": value}

    year = year_score = None
    for block in blocks:
        if "ГОД" in block.text.upper():
            match = YEAR_RE.search(block.text)
            if match:
                year, year_score = match.group(1), block.score
                break
    if year is None:
        for block in blocks:
            match = YEAR_RE.search(block.text)
            if match:
                year, year_score = match.group(1), block.score * 0.8
                break
    fields["year"] = {**field(year_score or 0.0), "value": year}

    power = power_score = None
    for block in blocks:
        match = POWER_RE.search(block.text)
        if match:
            power, power_score = match.group(1).replace(",", "."), block.score
            break
    fields["power"] = {**field(power_score or 0.0), "value": power}

    issue_date = None
    for line in lines:
        if "ВЫДАЧИ" in line.text.upper() or "ДАТА ВЫДАЧИ" in line.text.upper():
            issue_date = format_date(parse_date(line.text))
            if issue_date:
                break
    fields["issue_date"] = {**field(0.5 if issue_date else 0.0), "value": issue_date}

    if vin is None:
        notes.append("VIN не найден — проверьте качество фото.")
    return {"fields": fields, "notes": notes, "confidence": confidence_of(blocks)}
