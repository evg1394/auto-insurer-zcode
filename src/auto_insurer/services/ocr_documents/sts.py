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
    normalize_vin_exact,
    parse_date,
    strip_label_echo,
    text_right_of,
)

KEYWORDS = ("СВИДЕТЕЛЬСТВО О РЕГИСТРАЦИИ", "ТРАНСПОРТНОГО СРЕДСТВА", "СТС")
PLATE_RE = re.compile(r"[А-ЯA-Z]\s?\d{3}\s?[А-ЯA-Z]{2}\s?\d{2,3}")
YEAR_RE = re.compile(r"\b(19[89]\d|20[0-4]\d)\b")
SERIES_RE = re.compile(r"\b(\d{2})\s?([А-ЯA-Z]{2})\s?№?\s?(\d{6})\b")
DIGIT_SERIES_RE = re.compile(r"\b(\d{2})\s?(\d{2})\s?№?\s?(\d{6})\b")  # СТС prints «99 12 № 123456»
CAPS_NAME_RE = re.compile(r"[А-ЯЁ][А-ЯЁ\s\-]{1,}")
LATIN_NAME_RE = re.compile(r"[A-Z][A-Z\s\-]{1,}")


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
        candidate = normalize_vin_exact(block.text)
        if candidate and looks_like_vin(candidate, block.text):
            return candidate, block.score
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
        # «Паспорт ТС серия 40 ОХ 243511» is the ПТС reference, not this certificate's number.
        if "ПАСПОРТ" in upper or "ПТС" in upper:
            continue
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


def _owner(lines) -> tuple[str | None, float]:
    """«Собственник (владелец)» on the back page: the value is printed as capitalised lines below."""
    for index, line in enumerate(lines):
        if "СОБСТВЕННИК" not in line.text.upper():
            continue
        rest = line.text.upper().split("СОБСТВЕННИК", 1)[1]
        rest = rest.replace("(ВЛАДЕЛЕЦ)", "").strip(" :.-—,")
        if CAPS_NAME_RE.fullmatch(rest):
            return rest, line.block.score
        parts = []
        for following in lines[index + 1:index + 12]:
            text = following.text.strip()
            if CAPS_NAME_RE.fullmatch(text):
                parts.append(text)
            elif LATIN_NAME_RE.fullmatch(text):
                continue  # the transliteration between the owner's name lines
            elif parts:
                break
        if parts:
            return " ".join(parts), line.block.score * 0.9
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

    owner, owner_score = _owner(lines)
    fields["owner"] = {**field(owner_score), "value": owner}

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
