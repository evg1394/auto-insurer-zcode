"""Russian driving licence (plastic card): names, dates, number and categories."""
from __future__ import annotations

import re
from typing import Any

from ..ocr_engine import OcrBlock
from .common import (
    CYRILLIC_TRANSLIT,
    confidence_of,
    digits_only,
    field,
    format_date,
    group_lines,
    parse_date,
    text_right_of,
)

KEYWORDS = ("ВОДИТЕЛЬСКОЕ УДОСТОВЕРЕНИЕ", "УДОСТОВЕРЕНИЕ", "КАТЕГОРИИ", "4A", "4B")
CATEGORY_RE = re.compile(r"[A-DEM]\d?(?:\s*[,;/]\s*[A-DEM]\d?)+")
NAME_RE = re.compile(r"[А-ЯЁ][А-ЯЁа-яё\-]{1,}(?: [А-ЯЁ][А-ЯЁа-яё\-]{1,})*")
NUMBER_RE = re.compile(r"\b\d{10}\b")
ISSUER_RE = re.compile(r"(?:ГИБДД|МВД|ГУ МВД|ОТДЕЛ|ГРУППА|РОЭР|МРЭО)[^\n]{0,80}", re.IGNORECASE)


def _names(blocks: list[OcrBlock]) -> list[dict[str, Any]]:
    """Name lines: the three capitalised Cyrillic lines right under the header."""
    lines = group_lines(blocks)
    result: list[dict[str, Any]] = []
    for index, line in enumerate(lines):
        if "УДОСТОВЕРЕНИЕ" in line.text.upper():
            for candidate in lines[index + 1:index + 4]:
                text = candidate.text.strip()
                if NAME_RE.fullmatch(text) and not any(
                    word in text.upper()
                    for word in ("УДОСТОВЕРЕНИЕ", "РОССИЙСКОЙ", "ФЕДЕРАЦИИ", "ГИБДД", "КАТЕГОРИИ")
                ):
                    result.append({"value": text.upper(), "confidence": candidate.block.score})
            break
    return result


def _labeled_date(label: str, blocks: list[OcrBlock]) -> tuple[str | None, float]:
    lines = group_lines(blocks)
    for line in lines:
        upper = line.text.upper()
        if label in upper:
            parsed = parse_date(line.text.replace(label, " "))
            if parsed:
                return format_date(parsed), line.block.score
    return None, 0.0


def parse(blocks: list[OcrBlock], width: int = 0, height: int = 0) -> dict[str, Any]:
    notes: list[str] = []
    names = _names(blocks)
    fields: dict[str, Any] = {}
    for key, index in (("last_name", 0), ("first_name", 1), ("middle_name", 2)):
        value = names[index] if len(names) > index else {"value": None, "confidence": 0.0}
        fields[key] = {**field(value["confidence"]), "value": value["value"]}

    number = None
    number_score = 0.0
    for block in blocks:
        match = NUMBER_RE.search(digits_only(block.text) if len(digits_only(block.text)) == 10 else block.text)
        if match:
            number, number_score = match.group(0), block.score
            break
    fields["number"] = {**field(number_score), "value": number}

    issue_date, issue_score = _labeled_date("4A", blocks)
    expiry_date, expiry_score = _labeled_date("4B", blocks)
    fields["issue_date"] = {**field(issue_score), "value": issue_date}
    fields["expiry_date"] = {**field(expiry_score), "value": expiry_date}

    birth_date = None
    for line in group_lines(blocks):
        if "РОЖДЕНИ" in line.text.upper():
            parsed = parse_date(line.text)
            if parsed:
                birth_date = format_date(parsed)
                break
    if birth_date is None and issue_date:
        notes.append("Дата рождения на карточке не найдена.")
    fields["birth_date"] = {**field(0.6 if birth_date else 0.0), "value": birth_date}

    issued_by = text_right_of("4C", blocks) or text_right_of("4c", blocks)
    if not issued_by:
        for block in blocks:
            match = ISSUER_RE.search(block.text)
            if match and len(match.group(0)) > 8:
                issued_by = match.group(0).strip()
                break
    fields["issued_by"] = {**field(0.6 if issued_by else 0.0), "value": issued_by}

    categories = []
    for block in blocks:
        latin = block.text.upper().translate(CYRILLIC_TRANSLIT)
        match = CATEGORY_RE.search(latin)
        if match:
            categories.append(re.sub(r"\s+", "", match.group(0)))
    fields["categories"] = {**field(0.5 if categories else 0.0), "value": ", ".join(categories) or None}

    return {"fields": fields, "notes": notes, "confidence": confidence_of(blocks)}
