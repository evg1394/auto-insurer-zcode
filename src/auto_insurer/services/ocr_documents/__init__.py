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


def parse_blocks(blocks, width: int = 0, height: int = 0) -> dict[str, Any]:
    from .common import confidence_of

    document_type, type_scores = detect.detect(blocks)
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
    return {
        "document_type": document_type,
        "document_title": detect.TITLES[document_type],
        "confidence": parsed["confidence"],
        "fields": {key: value for key, value in fields.items() if value.get("value") is not None},
        "field_order": [key for key in FIELD_TITLES if key in fields and fields[key].get("value") is not None],
        "notes": parsed["notes"],
        "type_scores": type_scores,
    }


def parse_result(result: OcrResult) -> dict[str, Any]:
    parsed = parse_blocks(result.blocks, result.width, result.height)
    parsed["text"] = result.text
    parsed["blocks"] = [
        {"text": block.text, "box": list(block.box), "score": round(block.score, 3)}
        for block in result.blocks
    ]
    parsed["field_titles"] = FIELD_TITLES
    parsed["image"] = {"width": result.width, "height": result.height}
    return parsed
