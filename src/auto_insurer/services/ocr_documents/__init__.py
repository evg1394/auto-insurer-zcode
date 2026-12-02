"""Document recognition: detect the type and extract its fields from OCR blocks.

The four supported documents (passport, driving licence, СТС, ПТС) have their own modules; this package picks
the right one and returns one shape for the API and the UI:

    {"document_type": "passport", "document_title": "Паспорт РФ",
     "confidence": 0.94,
     "fields": {"last_name": {"value": "ИВАНОВ", "confidence": 1.0, "source": "mrz"}, ...},
     "notes": [...], "text": "...", "blocks": [{"text", "box", "score"}, ...]}
"""
from __future__ import annotations

from typing import Any

from ..ocr_engine import OcrResult
from . import detect, driver_license, passport, pts, sts

PARSERS = {
    detect.PASSPORT: passport.parse,
    detect.DRIVER_LICENSE: driver_license.parse,
    detect.STS: sts.parse,
    detect.PTS: pts.parse,
}

# The order the UI shows: the one the agent needs most first.
FIELD_TITLES = {
    "last_name": "Фамилия",
    "first_name": "Имя",
    "middle_name": "Отчество",
    "birth_date": "Дата рождения",
    "sex": "Пол",
    "series": "Серия",
    "number": "Номер",
    "issued_by": "Кем выдан",
    "issue_date": "Дата выдачи",
    "department_code": "Код подразделения",
    "expiry_date": "Действительно до",
    "categories": "Категории",
    "vin": "VIN",
    "plate": "Госномер",
    "make": "Марка",
    "model": "Модель",
    "make_model": "Марка и модель",
    "year": "Год выпуска",
    "engine_number": "Номер двигателя",
    "chassis": "Шасси",
    "body": "Кузов",
    "color": "Цвет",
    "power": "Мощность",
    "owner": "Собственник",
}


def parse_blocks(
    blocks, width: int = 0, height: int = 0, *, force_type: str | None = None
) -> dict[str, Any]:
    """Detect the document type (or use `force_type`) and parse its fields."""
    from .common import confidence_of

    detected_type, type_scores = detect.detect(blocks)
    document_type = force_type or detected_type
    parser = PARSERS.get(document_type)
    if parser is None:
        return {
            "document_type": detect.UNKNOWN,
            "document_title": "Документ не распознан",
            "confidence": confidence_of(blocks),
            "fields": {},
            "notes": ["Не удалось определить тип документа. Распознанный текст приведён ниже."],
            "type_scores": type_scores,
        }
    parsed = parser(blocks, width, height)
    fields = parsed["fields"]
    result = {
        "document_type": document_type,
        "document_title": detect.TITLES[document_type],
        "confidence": parsed["confidence"],
        "fields": {key: value for key, value in fields.items() if value.get("value") is not None},
        "field_order": [key for key in FIELD_TITLES if key in fields and fields[key].get("value") is not None],
        "notes": parsed["notes"],
        "type_scores": type_scores,
    }
    if parsed.get("category_dates"):
        result["category_dates"] = parsed["category_dates"]
    return result


def _merge_category_dates(first, second) -> list[dict[str, Any]]:
    merged = {item["category"]: item for item in first or []}
    for item in second or []:
        merged[item["category"]] = item
    return list(merged.values())


def _prefer_new(new: dict[str, Any], current: dict[str, Any]) -> bool:
    """Higher confidence wins; for text, a longer value that extends the other one wins nearby ties."""
    new_value, current_value = new.get("value"), current.get("value")
    if isinstance(new_value, str) and isinstance(current_value, str) and new_value != current_value:
        one, other = sorted((new_value, current_value), key=len)
        if other.startswith(one) and new.get("confidence", 0) >= current.get("confidence", 0) - 0.2:
            return new_value == other
    return new.get("confidence", 0) > current.get("confidence", 0)


def merge_parsed(first: dict[str, Any], second: dict[str, Any]) -> dict[str, Any]:
    """Field-by-field merge of two passes: the more confident value wins.

    The passes have different coordinate systems, so blocks are never combined before parsing; only the
    resulting fields are compared.
    """
    merged = dict(first)
    fields = dict(first.get("fields", {}))
    for key, value in second.get("fields", {}).items():
        current = fields.get(key)
        if current is None:
            fields[key] = value
            continue
        if _prefer_new(value, current):
            fields[key] = value
    merged["fields"] = fields
    merged["field_order"] = [key for key in FIELD_TITLES if key in fields]
    if first.get("document_type", detect.UNKNOWN) == detect.UNKNOWN and second.get("document_type"):
        merged["document_type"] = second["document_type"]
        merged["document_title"] = second.get("document_title")
    merged["confidence"] = max(first.get("confidence", 0.0), second.get("confidence", 0.0))
    notes = list(first.get("notes", []))
    for note in second.get("notes", []):
        if note not in notes:
            notes.append(note)
    merged["notes"] = notes
    if first.get("category_dates") or second.get("category_dates"):
        merged["category_dates"] = _merge_category_dates(
            first.get("category_dates"), second.get("category_dates")
        )
    return merged


def parse_result(result: OcrResult, extra: OcrResult | None = None) -> dict[str, Any]:
    """Parse the first pass; `extra` (the page rotated 90°) is parsed separately and merged by confidence."""
    parsed = parse_blocks(result.blocks, result.width, result.height)
    if extra is not None:
        known_type = parsed["document_type"] if parsed["document_type"] != detect.UNKNOWN else None
        parsed = merge_parsed(
            parsed, parse_blocks(extra.blocks, extra.width, extra.height, force_type=known_type)
        )
        series_confidence = parsed["fields"].get("series", {}).get("confidence", 0)
        if series_confidence >= 0.6:
            # The number and names were found after all: the MRZ warnings no longer apply.
            parsed["notes"] = [
                note for note in parsed["notes"]
                if not note.startswith("MRZ") and "неполно" not in note
            ]
    blocks = result.blocks + (extra.blocks if extra is not None else [])
    parsed["text"] = "\n".join(block.text for block in blocks)
    parsed["blocks"] = [
        {
            "text": block.text,
            "box": list(block.box),
            "score": round(block.score, 3),
            "pass": 1 if index < len(result.blocks) else 2,
        }
        for index, block in enumerate(blocks)
    ]
    parsed["field_titles"] = FIELD_TITLES
    parsed["image"] = {"width": result.width, "height": result.height}
    parsed["passes"] = 2 if extra is not None else 1
    return parsed
