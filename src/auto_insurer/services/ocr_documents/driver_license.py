"""Russian driving licence (plastic card): front fields and the back-page category table."""
from __future__ import annotations

import re
from datetime import date
from itertools import pairwise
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
CATEGORY_CODES = {
    "A", "A1", "B", "B1", "C", "C1", "D", "D1", "BE", "CE", "C1E", "DE", "D1E", "M", "TM", "TB",
}
TABLE_CODES = CATEGORY_CODES | {"TH"}
NAME_RE = re.compile(r"[А-ЯЁ][А-ЯЁа-яё\-]{1,}(?: [А-ЯЁ][А-ЯЁа-яё\-]{1,})*")
NUMBER_RE = re.compile(r"\b\d{10}\b")
ISSUER_RE = re.compile(r"(?:ГИБДД|МВД|ГУ МВД|ОТДЕЛ|ГРУППА|РОЭР|МРЭО)[^\n]{0,80}", re.IGNORECASE)
DATE_BLOCK_RE = re.compile(r"\b(\d{2})[.\-/](\d{2})[.\-/](\d{4})\b")
ITEM14_RE = re.compile(r"\b14[.)]?\s*(\d{4})\b")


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
    """The date after «4a»/«4b»: on one line, or on the next line when the caption stands alone."""
    lines = group_lines(blocks)
    wanted = label.upper()
    for index, line in enumerate(lines):
        upper = line.text.upper()
        position = upper.find(wanted)
        if position < 0:
            continue
        parsed = parse_date(line.text[position + len(label):])
        if parsed:
            return format_date(parsed), line.block.score
        if index + 1 < len(lines):
            parsed = parse_date(lines[index + 1].text)
            if parsed:
                return format_date(parsed), line.block.score
    return None, 0.0


def _birth_date(lines) -> tuple[str | None, float]:
    """Field «3.» holds the birth date; the caption and the value may share a line or not."""
    for index, line in enumerate(lines):
        stripped = line.text.strip()
        if re.fullmatch(r"3[.)]?", stripped):
            if index + 1 < len(lines):
                parsed = parse_date(lines[index + 1].text)
                if parsed:
                    return format_date(parsed), line.block.score
            continue
        match = re.match(r"^3[.)]\s+(\S.*)$", stripped)
        if match:
            parsed = parse_date(match.group(1))
            if parsed:
                return format_date(parsed), line.block.score
    return None, 0.0


def _date_of(text: str) -> date | None:
    match = DATE_BLOCK_RE.search(text)
    if not match:
        return None
    try:
        return date(int(match.group(3)), int(match.group(2)), int(match.group(1)))
    except ValueError:
        return None


def _category_table(blocks: list[OcrBlock]) -> tuple[list[dict[str, Any]], str | None]:
    """The back page: category rows with column 10 (experience start), 11 (end) and 12 (notes).

    When column 10 is empty but column 11 has a date, the start is 31 December of the year printed in
    field 14 — that is how the card shows a category opened before the printed period.
    """
    headers: dict[str, float] = {}
    for block in blocks:
        token = block.text.strip().upper().rstrip(".")
        if token in {"10", "11", "12"}:
            headers.setdefault(token, block.center_x)
    if "10" not in headers or "11" not in headers:
        return [], None

    def column_of(block: OcrBlock) -> str | None:
        name = min(headers, key=lambda item: abs(block.center_x - headers[item]))
        return name if abs(block.center_x - headers[name]) <= 70 else None

    rows: list[dict[str, Any]] = []
    for block in blocks:
        code = block.text.strip().upper().replace(" ", "")
        if code in TABLE_CODES and block.center_x < headers["10"] - 20:
            rows.append({"category": code, "y": block.center_y, "start": None, "end": None,
                         "restrictions": None, "score": block.score})
    if not rows:
        return [], None
    rows.sort(key=lambda row: row["y"])
    gaps = [later["y"] - earlier["y"] for earlier, later in pairwise(rows) if later["y"] > earlier["y"]]
    tolerance = max(6.0, (sorted(gaps)[len(gaps) // 2] if gaps else 20.0) * 0.45)

    for block in blocks:
        if column_of(block) != "12" or not block.text.strip():
            continue
        row = min(rows, key=lambda item: abs(item["y"] - block.center_y))
        if abs(row["y"] - block.center_y) <= tolerance:
            row["restrictions"] = block.text.strip()
    for block in blocks:
        value = _date_of(block.text)
        if value is None:
            continue
        column = column_of(block)
        if column not in ("10", "11"):
            continue
        row = min(rows, key=lambda item: abs(item["y"] - block.center_y))
        if abs(row["y"] - block.center_y) > tolerance:
            continue
        key = "start" if column == "10" else "end"
        if row[key] is None:
            row[key] = value

    year = None
    for block in blocks:
        match = ITEM14_RE.search(block.text.upper())
        if match:
            year = int(match.group(1))
            break
    if year is None:
        for block in blocks:
            if block.text.strip().rstrip(".") != "14":
                continue
            candidates = [
                item for item in blocks
                if re.fullmatch(r"(?:19|20)\d{2}", item.text.strip(" ()"))
                and abs(item.center_y - block.center_y) <= max(12.0, block.height)
            ]
            if candidates:
                year = int(candidates[0].text.strip(" ()"))
                break

    fallback_start = date(year, 12, 31) if year else None
    result: list[dict[str, Any]] = []
    fallback_categories: list[str] = []
    for row in rows:
        end = row["end"]
        start = row["start"]
        if start is None and end is not None and fallback_start is not None:
            start = fallback_start
            fallback_categories.append(row["category"])
        if start is None and end is None:
            continue
        result.append({
            "category": row["category"],
            "experience_start_date": start.isoformat() if start else None,
            "expiry_date": end.isoformat() if end else None,
            "restrictions": row["restrictions"],
        })
    note = None
    if fallback_categories:
        note = (
            "Дата начала стажа не напечатана для категорий "
            + ", ".join(fallback_categories)
            + f": принято 31.12.{year} (год из пункта 14)."
        )
    return result, note


def parse(blocks: list[OcrBlock], width: int = 0, height: int = 0) -> dict[str, Any]:
    notes: list[str] = []
    names = _names(blocks)
    fields: dict[str, Any] = {}
    for key, index in (("last_name", 0), ("first_name", 1), ("middle_name", 2)):
        value = names[index] if len(names) > index else {"value": None, "confidence": 0.0}
        fields[key] = {**field(value["confidence"]), "value": value["value"]}
    if not any(fields[key]["value"] for key in ("last_name", "first_name", "middle_name")):
        notes.append("ФИО на ВУ не распознано — введите вручную.")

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

    birth_date, birth_score = _birth_date(group_lines(blocks))
    for line in group_lines(blocks):
        if "РОЖДЕНИ" in line.text.upper():
            parsed = parse_date(line.text)
            if parsed:
                birth_date, birth_score = format_date(parsed), line.block.score
                break
    if birth_date is None and issue_date:
        notes.append("Дата рождения на карточке не найдена.")
    fields["birth_date"] = {**field(birth_score), "value": birth_date}

    issued_by = text_right_of("4C", blocks)
    if issued_by and not any(character.isalnum() for character in issued_by):
        issued_by = None
    if not issued_by:
        for block in blocks:
            match = ISSUER_RE.search(block.text)
            if match and len(match.group(0)) > 8:
                issued_by = match.group(0).strip()
                break
    fields["issued_by"] = {
        **field(0.6 if issued_by else 0.0),
        "value": issued_by.strip(" :.-—)(,") if issued_by else None,
    }

    categories = []
    for block in blocks:
        latin = block.text.upper().translate(CYRILLIC_TRANSLIT)
        match = CATEGORY_RE.search(latin)
        if match:
            categories.append(re.sub(r"\s+", "", match.group(0)))
            continue
        token = latin.strip(" .,;:/()")
        if token in CATEGORY_CODES:
            categories.append(token)
    category_dates, table_note = _category_table(blocks)
    if category_dates:
        categories = [item["category"] for item in category_dates]
    categories = list(dict.fromkeys(categories))
    fields["categories"] = {**field(0.5 if categories else 0.0), "value": ", ".join(categories) or None}
    if table_note:
        notes.append(table_note)

    return {"fields": fields, "notes": notes, "confidence": confidence_of(blocks),
            "category_dates": category_dates}
