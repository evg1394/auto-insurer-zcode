"""Passport of a Russian citizen: MRZ first, the printed page second."""
from __future__ import annotations

import re
from datetime import date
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


ISSUER_WORDS = ("МВД", "ОВД", "УВД", "ГУВД", "УМВД", "ФМС", "ПАСПОРТНЫЙ")
NAME_LABELS = ("ФАМИЛИЯ", "ИМЯ", "ОТЧЕСТВО")


def _is_name_line(text: str) -> bool:
    return bool(re.fullmatch(r"[А-ЯЁ][А-ЯЁа-яё\-]{2,}(?:\s+[А-ЯЁ][А-ЯЁа-яё\-]{2,}){0,2}", text))


def _names_from_page(blocks: list[OcrBlock], lines: list[Line]) -> tuple[str | None, str | None, str | None, float]:
    """Labels («Фамилия», «Имя», «Отчество») first, then three name lines in a row.

    A label and its value often land on one line («Отчество ЕВГЕНЬЕВИЧ»), so the value after the
    label is taken; lines of the issuing department are skipped.
    """
    issuer = {
        index for index, line in enumerate(lines)
        if any(word in line.text.upper() for word in ISSUER_WORDS)
    }
    skip = issuer | {index + 1 for index in issuer if index + 1 < len(lines)} | {
        index for index, line in enumerate(lines)
        if "ФЕДЕРАЦИ" in line.text.upper() or "РОССИЙСК" == line.text.strip().upper()
    }
    candidates: list[tuple[int, str, float]] = []
    for index, line in enumerate(lines):
        if index in skip:
            continue
        upper = line.text.upper()
        label = next((label for label in NAME_LABELS if label in upper), None)
        if label:
            rest = line.text[upper.index(label) + len(label):].strip(" :.-")
            if _is_name_line(rest):
                candidates.append((index, rest.upper(), line.block.score))
        elif _is_name_line(line.text):
            candidates.append((index, line.text.upper(), line.block.score))

    for position in range(len(candidates) - 2):
        group = candidates[position:position + 3]
        if group[2][0] - group[0][0] > 4:  # a name block is not far below the first one
            continue
        values = [item[1] for item in group]
        if len(set(values)) == 3:
            score = round(sum(item[2] for item in group) / 3, 3)
            return values[0], values[1], values[2], score
    return None, None, None, 0.0


def _page_birth_date(lines: list[Line]) -> date | None:
    """A date near «рождения», or the only plausible birth year on the page."""
    for line in lines:
        if "РОЖДЕНИ" in line.text.upper():
            parsed = parse_date(line.text)
            if parsed:
                return parsed
    for line in lines:
        parsed = parse_date(line.text)
        if parsed and 1920 <= parsed.year <= 2015:
            return parsed
    return None


def _page_sex(lines: list[Line]) -> str | None:
    for line in lines:
        upper = line.text.upper()
        if "МУЖ" in upper:
            return "М"
        if "ЖЕН" in upper:
            return "Ж"
    return None


ISSUER_STOP_WORDS = (
    "КОД", "ПОДРАЗДЕЛЕНИ", "МУЖ", "ЖЕН", "ДАТА", "ВЫДАЧИ",
    "ФАМИЛИЯ", "ИМЯ", "ОТЧЕСТВО", "МЕСТО", "РОЖДЕНИ",
)


def _clean_issuer(value: str) -> str:
    """Cut the department name where the next caption or a Latin word starts."""
    text = value.strip(" ,;.")
    positions = [text.upper().find(word) for word in ISSUER_STOP_WORDS]
    positions = [position for position in positions if position > 0]
    if positions:
        text = text[:min(positions)]
    latin = re.search("[A-Za-z]", text)
    if latin:
        text = text[:latin.start()]
    return " ".join(text.split()).strip(" ,;.")


def _issuer(blocks: list[OcrBlock], lines: list[Line]) -> tuple[str | None, float]:
    """«ГУ МВД РОССИИ ПО МОСКОВСКОЙ» + «ОБЛАСТИ»: the department line and its continuation."""
    labelled = text_right_of("Кем выдан", blocks, lines)
    labelled = _clean_issuer(labelled) if labelled else None
    if labelled and len(labelled) > 6:
        return labelled, 0.75
    for index, line in enumerate(lines):
        upper = line.text.upper()
        if any(word in upper for word in ISSUER_WORDS):
            parts = [_clean_issuer(line.text)]
            if index + 1 < len(lines):
                following = lines[index + 1].text.strip(" ,;.")
                if (
                    re.fullmatch(r"[А-ЯЁ]{4,}(?:\s+[А-ЯЁ]{2,}){0,2}", following)
                    and not any(word in following for word in ISSUER_WORDS)
                ):
                    parts.append(following)
            value = " ".join(part for part in parts if part)
            if len(value) > 6:
                return value, round(line.block.score * 0.85, 3)
    return None, 0.0


def parse(blocks: list[OcrBlock], width: int = 0, height: int = 0) -> dict[str, Any]:
    lines = group_lines(blocks)
    texts = [block.text for block in blocks]
    mrz = parse_mrz(mrz_lines(texts))
    fields: dict[str, Any] = {}
    notes: list[str] = []

    page_series, page_number, page_score = _series_number(blocks, lines)
    series, number, number_score = page_series, page_number, page_score
    page_surname, page_name, page_patronymic, name_score = _names_from_page(blocks, lines)
    page_birth, page_sex = _page_birth_date(lines), _page_sex(lines)
    number_note: str | None = None

    if page_series and page_number:
        # Printed on the page (often found only on the rotated pass): as good as it gets.
        number_score = max(page_score, 0.75)
    elif mrz and mrz.document_number:
        if len(mrz.document_number) == 10:
            series, number, number_score = mrz.document_number[:4], mrz.document_number[4:], 1.0
        elif not page_number:
            # A 9-digit reading means the MRZ line lost or shifted a character: show it, but doubt it.
            series, number = mrz.document_number[:4], mrz.document_number[4:]
            number_score = 0.35
            number_note = (
                "Серия и номер из MRZ распознаны неполно (получилось "
                f"{len(mrz.document_number)} цифр вместо 10) — сверьте с документом."
            )
    fields["series"] = field(number_score)
    fields["series"]["value"] = series
    fields["number"] = field(number_score)
    fields["number"]["value"] = number

    mrz_names = bool(mrz and mrz.names_valid)
    if mrz_names:
        fields["last_name"] = {**field(1.0, "mrz"), "value": (mrz.surname or "").upper() or None}
        given = (mrz.given_names or "").split()
        fields["first_name"] = {**field(1.0, "mrz"), "value": given[0].upper() if given else None}
        fields["middle_name"] = {**field(1.0, "mrz"), "value": given[1].upper() if len(given) > 1 else None}
    else:
        fields["last_name"] = {**field(name_score), "value": page_surname}
        fields["first_name"] = {**field(name_score), "value": page_name}
        fields["middle_name"] = {**field(name_score), "value": page_patronymic}

    if mrz and mrz.birth_verified:
        fields["birth_date"] = {**field(1.0, "mrz"), "value": format_date(mrz.birth_date)}
        fields["sex"] = {**field(1.0, "mrz"), "value": mrz.sex}
    else:
        fields["birth_date"] = {**field(0.6 if page_birth else 0.0), "value": format_date(page_birth)}
        fields["sex"] = {**field(0.6 if page_sex else 0.0), "value": page_sex}

    if mrz and mrz.reliable:
        notes.append(f"Поля из MRZ проверены контрольными цифрами: {mrz.checks_ok} из {mrz.checks_total}.")
    elif mrz_names:
        notes.append(
            "Имена взяты из MRZ; серия, номер или контрольные цифры не подтвердились — проверьте их."
        )
    elif mrz and mrz.checks_total:
        if mrz.checks_ok == mrz.checks_total:
            notes.append(
                "MRZ: контрольные цифры сошлись, но номер или написание ФИО не подтвердились — "
                "сверьте их с документом."
            )
        else:
            notes.append(
                f"MRZ прочитана ненадёжно: контрольных цифр сошлось {mrz.checks_ok} из "
                f"{mrz.checks_total} — проверьте серию, номер и ФИО по документу."
            )
    if number_note:
        notes.append(number_note)

    issued_by, issued_score = _issuer(blocks, lines)
    if not issued_by:
        issued_by, issued_score = line_after(["КЕМ ВЫДАН"], lines), 0.6
    fields["issued_by"] = {**field(issued_score if issued_by else 0.0), "value": issued_by}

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
