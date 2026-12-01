"""Passport of a Russian citizen: MRZ first, the printed page second."""
from __future__ import annotations

import re
from typing import Any

from ..ocr_engine import OcrBlock
from .common import (
    Line,
    confidence_of,
    digits_only,
    field,
    find_blocks,
    format_date,
    group_lines,
    line_after,
    parse_date,
    text_right_of,
)
from .mrz import mrz_lines, parse_mrz

KEYWORDS = ("ПАСПОРТ", "РОССИЙСКОЙ ФЕДЕРАЦИИ", "КЕМ ВЫДАН", "КОД ПОДРАЗДЕЛЕНИЯ", "МЕСТО ЖИТЕЛЬСТВА")
SERIES_NUMBER_RE = re.compile(r"\b(\d{2})\s?(\d{2})\s?(\d{6})\b")
DEPARTMENT_RE = re.compile(r"\b(\d{3})[-\s]?(\d{3})\b")


def _series_number(blocks: list[OcrBlock], lines: list[Line]) -> tuple[str | None, str | None, float]:
    for line in lines:
        match = SERIES_NUMBER_RE.search(line.text)
        if match:
            series, number = match.group(1) + match.group(2), match.group(3)
            return series, number, line.block.score
    for block in find_blocks(["СЕРИЯ", "НОМЕР"], blocks):
        digits = digits_only(block.text)
        if len(digits) >= 10:
            return digits[:4], digits[4:10], block.score
    return None, None, 0.0


def _names_from_page(lines: list[Line]) -> tuple[str | None, str | None, str | None, float]:
    """Three consecutive capitalised lines under the header: surname, name, patronymic."""
    for index, line in enumerate(lines):
        if "ФЕДЕРАЦИИ" in line.text.upper():
            candidates = lines[index + 1:index + 4]
            words = []
            score = 0.0
            for candidate in candidates:
                word = re.fullmatch(r"[А-ЯЁ][А-ЯЁа-яё\-]+(?:\s+[А-ЯЁ][А-ЯЁа-яё\-]+)?", candidate.text)
                if not word:
                    break
                words.append(candidate.text.upper())
                score += candidate.block.score
            if len(words) >= 2:
                words += [None] * (3 - len(words))
                return words[0], words[1], words[2], round(score / max(1, len(words)), 3)
            break
    return None, None, None, 0.0


def parse(blocks: list[OcrBlock], width: int = 0, height: int = 0) -> dict[str, Any]:
    lines = group_lines(blocks)
    texts = [block.text for block in blocks]
    mrz = parse_mrz(mrz_lines(texts))
    fields: dict[str, Any] = {}
    notes: list[str] = []

    series, number, number_score = _series_number(blocks, lines)
    page_surname, page_name, page_patronymic, name_score = _names_from_page(lines)

    if mrz and mrz.document_number and len(mrz.document_number) == 10:
        series, number, number_score = mrz.document_number[:4], mrz.document_number[4:], 1.0
    fields["series"] = field(number_score)
    fields["series"]["value"] = series
    fields["number"] = field(number_score)
    fields["number"]["value"] = number

    mrz_reliable = bool(mrz and mrz.reliable)
    if mrz_reliable:
        fields["last_name"] = {**field(1.0, "mrz"), "value": (mrz.surname or "").upper() or None}
        given = (mrz.given_names or "").split()
        fields["first_name"] = {**field(1.0, "mrz"), "value": given[0].upper() if given else None}
        fields["middle_name"] = {**field(1.0, "mrz"), "value": given[1].upper() if len(given) > 1 else None}
        fields["birth_date"] = {**field(1.0, "mrz"), "value": format_date(mrz.birth_date)}
        fields["sex"] = {**field(1.0, "mrz"), "value": mrz.sex}
        notes.append(f"Поля из MRZ проверены контрольными цифрами: {mrz.checks_ok} из {mrz.checks_total}.")
    else:
        fields["last_name"] = {**field(name_score), "value": page_surname}
        fields["first_name"] = {**field(name_score), "value": page_name}
        fields["middle_name"] = {**field(name_score), "value": page_patronymic}
        birth = line_after(["ДАТА РОЖДЕНИЯ", "РОЖДЕНИЯ"], lines)
        birth_date = parse_date(birth or "")
        if birth_date is None:
            for line in lines:
                if re.search(r"РОЖДЕНИ", line.text.upper()):
                    birth_date = parse_date(line.text)
                    break
        fields["birth_date"] = {**field(0.6 if birth_date else 0.0), "value": format_date(birth_date)}
        sex = None
        for line in lines:
            upper = line.text.upper()
            if "МУЖ" in upper:
                sex = "М"
            elif "ЖЕН" in upper:
                sex = "Ж"
        fields["sex"] = {**field(0.6 if sex else 0.0), "value": sex}
        if mrz:
            notes.append(f"MRZ найдена, но контрольные цифры не сошлись ({mrz.checks_ok} из {mrz.checks_total}).")

    issued_by = text_right_of("Кем выдан", blocks, lines) or line_after(["КЕМ ВЫДАН"], lines)
    if issued_by and len(issued_by) < 4:
        issued_by = line_after(["КЕМ ВЫДАН"], lines)
    fields["issued_by"] = {**field(0.7 if issued_by else 0.0), "value": issued_by}

    issue_raw = text_right_of("Дата выдачи", blocks, lines) or line_after(["ДАТА ВЫДАЧИ"], lines)
    issue_date = parse_date(issue_raw or "")
    if issue_date is None:
        dated = [parse_date(line.text) for line in lines if parse_date(line.text)]
        dated = [value for value in dated if value]
        if dated:
            issue_date = max(dated)
    fields["issue_date"] = {**field(0.7 if issue_date else 0.0), "value": format_date(issue_date)}

    department = None
    department_score = 0.0
    for line in lines:
        if "ПОДРАЗДЕЛЕНИ" in line.text.upper():
            match = DEPARTMENT_RE.search(line.text)
            if match:
                department, department_score = f"{match.group(1)}-{match.group(2)}", line.block.score
                break
    if department is None:
        for line in lines:
            match = DEPARTMENT_RE.search(line.text)
            if match and "ПОДРАЗДЕЛЕНИ" in " ".join(item.text.upper() for item in lines):
                department, department_score = f"{match.group(1)}-{match.group(2)}", line.block.score * 0.8
                break
    fields["department_code"] = {**field(department_score), "value": department}

    return {
        "fields": fields,
        "notes": notes,
        "confidence": confidence_of(blocks),
    }
