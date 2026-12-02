"""Which document is on the photo: keyword scoring over the recognised blocks."""
from __future__ import annotations

from ..ocr_engine import OcrBlock

PASSPORT = "passport"
DRIVER_LICENSE = "driver_license"
STS = "sts"
PTS = "pts"
UNKNOWN = "unknown"

TITLES = {
    PASSPORT: "Паспорт РФ",
    DRIVER_LICENSE: "Водительское удостоверение",
    STS: "СТС",
    PTS: "ПТС",
}

# Weighted phrases: a header counts more than a single common word. A document is recognised by its
# header; the field captions are shared between СТС and ПТС, so they only break a close call.
WEIGHTS: dict[str, tuple[tuple[str, int], ...]] = {
    PASSPORT: (
        ("ПАСПОРТ РОССИЙСКОЙ", 5), ("РОССИЙСКОЙ ФЕДЕРАЦИИ", 3), ("КЕМ ВЫДАН", 3),
        ("КОД ПОДРАЗДЕЛЕНИЯ", 3), ("МЕСТО ЖИТЕЛЬСТВА", 2), ("ДАТА ВЫДАЧИ", 1),
    ),
    DRIVER_LICENSE: (
        ("ВОДИТЕЛЬСКОЕ УДОСТОВЕРЕНИЕ", 5), ("КАКИЕ КАТЕГОРИИ", 3), ("4A", 3), ("4B", 3),
        ("ВОДИТЕЛЬСКОГО УДОСТОВЕРЕНИЯ", 3), ("СТАЖ", 1), ("ГИБДД", 1),
        # the back page has no title, only the table header «10. 11. 12.»
        ("10. 11. 12", 5),
    ),
    STS: (
        ("СВИДЕТЕЛЬСТВО О РЕГИСТРАЦИИ", 8), ("РЕГИСТРАЦИИ ТС", 4),
        ("CERTIFICAT D'IMMATRICULATION", 6), ("РЕГИСТРАЦИОННЫЙ ЗНАК", 3),
        ("СОБСТВЕННИК (ВЛАДЕЛЕЦ)", 5), ("СОБСТВЕННИК", 2), ("СТС", 2),
    ),
    PTS: (
        ("ПАСПОРТ ТРАНСПОРТНОГО СРЕДСТВА", 6), ("ПАСПОРТ ТРАНС", 6), ("ОСОБЫЕ ОТМЕТКИ", 2),
        ("ЭПТС", 3), ("ПТС", 2), ("МОЩНОСТЬ ДВИГАТЕЛЯ", 1), ("ЭКОЛОГИЧЕСКИЙ КЛАСС", 1),
        ("ШАССИ", 1), ("КУЗОВ", 1),
    ),
}

MIN_SCORE = 4


def scores(blocks: list[OcrBlock]) -> dict[str, int]:
    text = " ".join(block.text.upper() for block in blocks)
    result: dict[str, int] = {}
    for name, phrases in WEIGHTS.items():
        result[name] = sum(weight for phrase, weight in phrases if phrase in text)
    return result


def detect(blocks: list[OcrBlock]) -> tuple[str, dict[str, int]]:
    """(document type, scores); a tie or a low score gives «unknown»."""
    values = scores(blocks)
    best = max(values, key=values.get) if values else UNKNOWN
    ordered = sorted(values.values(), reverse=True)
    if not ordered or values.get(best, 0) < MIN_SCORE:
        return UNKNOWN, values
    if len(ordered) > 1 and ordered[0] == ordered[1]:
        return UNKNOWN, values
    return best, values
