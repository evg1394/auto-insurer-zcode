"""Shared helpers for document parsers: line grouping, symbol normalisation, dates, confidence."""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

from ..ocr_engine import OcrBlock

CYRILLIC_TO_LATIN = {
    "А": "A", "В": "B", "С": "C", "Е": "E", "Н": "H", "К": "K", "М": "M", "О": "O",
    "Р": "P", "Т": "T", "У": "Y", "Х": "X", "І": "I", "Ѕ": "S", "Ј": "J", "Ԝ": "W",
}
# In a VIN these letters are never used: OCR reads 0/1 for O/I/Q and vice versa.
CYRILLIC_TRANSLIT = str.maketrans(CYRILLIC_TO_LATIN)  # str.translate needs codes, not a plain dict
VIN_LATIN_ONLY = str.maketrans({**CYRILLIC_TO_LATIN, "O": "0", "Q": "0", "I": "1"})
DIGIT_LOOKALIKES = str.maketrans({"О": "0", "O": "0", "o": "0", "З": "3", "В": "8",
                                  "І": "1", "I": "1", "l": "1", "Б": "6", "S": "5"})
DATE_RE = re.compile(r"\b(\d{1,2})[.\-/ ](\d{1,2})[.\-/ ](\d{4})\b")
DATE_DIGITS_RE = re.compile(r"\b(\d{2})(\d{2})(\d{4})\b")


@dataclass(frozen=True)
class Line:
    text: str
    block: OcrBlock


def group_lines(blocks: list[OcrBlock], tolerance: float | None = None) -> list[Line]:
    """Blocks joined into visual lines (top to bottom, left to right)."""
    if not blocks:
        return []
    default = max(8.0, sum(block.height for block in blocks) / len(blocks) * 0.55)
    limit = tolerance or default
    ordered = sorted(blocks, key=lambda block: (block.center_y, block.box[0]))
    lines: list[list[OcrBlock]] = []
    for block in ordered:
        if lines and abs(block.center_y - lines[-1][0].center_y) <= limit:
            lines[-1].append(block)
        else:
            lines.append([block])
    result: list[Line] = []
    for group in lines:
        group.sort(key=lambda block: block.box[0])
        text = " ".join(block.text for block in group)
        result.append(Line(text=" ".join(text.split()), block=max(group, key=lambda block: block.score)))
    return result


def digits_only(value: str) -> str:
    return re.sub(r"\D", "", value.translate(DIGIT_LOOKALIKES))


def _clean_vin(value: str) -> str:
    cleaned = re.sub(r"[^0-9A-Za-zА-Яа-яЁёІіЅѕЈјԜԝ]", "", value.upper())
    return cleaned.translate(VIN_LATIN_ONLY)


def normalize_vin(value: str) -> str:
    """VIN in Latin capitals; OCR confusion (О/0, В/B, І/1, Z) is corrected where it is safe."""
    return _clean_vin(value)[:17]


def normalize_vin_exact(value: str) -> str | None:
    """A VIN printed as a whole block: exactly 17 characters, so a longer engine number is not a VIN.

    VINs are printed in capitals, so a block with lowercase letters is a caption or a body line, not a VIN.
    """
    if any(character.islower() for character in value if character.isalpha()):
        return None
    candidate = _clean_vin(value)
    return candidate if len(candidate) == 17 else None


VIN_STOPWORDS = ("СВИДЕТЕЛЬСТВО", "ПАСПОРТ", "ТРАНСПОРТНОГО", "РЕГИСТРАЦИИ", "ТРАНСПОРТНОЕ",
                 "КУЗОВ", "ШАССИ", "ДВИГАТЕЛ", "КАБИНА", "ПРИЦЕП")


def looks_like_vin(candidate: str, source_text: str = "") -> bool:
    """A VIN has 17 characters, letters and digits; a printed caption never qualifies."""
    upper = source_text.upper()
    if any(word in upper for word in VIN_STOPWORDS):
        return False
    return (
        len(candidate) == 17
        and sum(character.isdigit() for character in candidate) >= 4
        and any(character.isalpha() for character in candidate)
    )


def strip_label_echo(value: str, labels: tuple[str, ...]) -> str:
    """«Марка, модель LADA VESTA» after the caption «МАРКА» -> «LADA VESTA»."""
    cleaned = value.strip(" :;,-")
    changed = True
    while changed:
        changed = False
        for label in labels:
            if cleaned.upper().startswith(label.upper()):
                cleaned = cleaned[len(label):].strip(" :;,-")
                changed = True
    return cleaned


def normalize_plate(value: str) -> str:
    """Russian plate «А123ВС77»: letter-digit-digit-digit-letter-letter-region."""
    text = re.sub(r"[^0-9A-Za-zА-Яа-яЁёІіЅѕЈјԜԝ]", "", value.upper()).translate(CYRILLIC_TRANSLIT)
    match = re.search(r"([ABEKMHOPCTYX])(\d{3})([ABEKMHOPCTYX]{2})(\d{2,3})", text)
    if not match:
        return text
    latin_to_cyrillic = {latin: cyrillic for cyrillic, latin in CYRILLIC_TO_LATIN.items()}
    letter, digits, region_letters, region = match.groups()
    return (
        latin_to_cyrillic.get(letter, letter) + digits
        + "".join(latin_to_cyrillic.get(char, char) for char in region_letters) + region
    )


def normalize_series(value: str) -> str:
    """Two-letter series from a ПТС are Cyrillic; OCR often returns their Latin twins and «0» for «О»."""
    latin_to_cyrillic = {latin: cyrillic for cyrillic, latin in CYRILLIC_TO_LATIN.items()}
    return "".join(
        "О" if character == "0" else latin_to_cyrillic.get(character, character)
        for character in value.upper()
    )


def normalize_document_number(value: str) -> str:
    """Series and number of a Russian document: digits only."""
    return digits_only(value)


def parse_date(value: str) -> date | None:
    match = DATE_RE.search(value)
    if match:
        day, month, year = (int(part) for part in match.groups())
    else:
        match = DATE_DIGITS_RE.search(value)
        if not match:
            return None
        day, month, year = (int(part) for part in match.groups())
    try:
        return date(year, month, day)
    except ValueError:
        return None


def format_date(value: date | None) -> str | None:
    return value.strftime("%d.%m.%Y") if value else None


def find_blocks(keywords: list[str], blocks: list[OcrBlock]) -> list[OcrBlock]:
    lowered = [word.lower() for word in keywords]
    return [block for block in blocks if any(word in block.text.lower() for word in lowered)]


def has_any(keywords: list[str], blocks: list[OcrBlock]) -> bool:
    return bool(find_blocks(keywords, blocks))


def text_right_of(label: str, blocks: list[OcrBlock], lines: list[Line] | None = None) -> str | None:
    """Text after a label on the same visual line: «Кем выдан ОВД ...» or the block to the right."""
    lines = lines if lines is not None else group_lines(blocks)
    lowered = label.lower()
    for line in lines:
        position = line.text.lower().find(lowered)
        if position >= 0:
            rest = line.text[position + len(label):].strip(" :.-—")
            if rest:
                return rest
    found = [block for block in blocks if block.text.lower().startswith(lowered)]
    for block in found:
        rest = block.text[len(label):].strip(" :.-—")
        if rest:
            return rest
        right = [
            other for other in blocks
            if abs(other.center_y - block.center_y) <= max(block.height, 6)
            and other.box[0] > block.box[1] - 1
        ]
        if right:
            nearest = min(right, key=lambda other: other.box[0])
            return nearest.text.strip(" :.-—") or None
    return None


def line_after(label_keywords: list[str], lines: list[Line]) -> str | None:
    """The next non-empty line under a label: values printed beneath their caption."""
    for index, line in enumerate(lines):
        text = line.text.lower()
        if any(word in text for word in (word.lower() for word in label_keywords)):
            for following in lines[index + 1:]:
                candidate = following.text.strip(" :.-—")
                if candidate and not any(char.isalpha() for char in candidate[:1]) is False:
                    return candidate
            return None
    return None


def names_from_lines(lines: list[Line], skip_words: tuple[str, ...] = ()) -> list[str]:
    """Capitalised Cyrillic words that look like surnames and given names."""
    result: list[str] = []
    for line in lines:
        words = [word for word in re.findall(r"[А-ЯЁ][а-яё\-]{1,}", line.text)]
        cleaned = [word for word in words if word.lower() not in skip_words]
        if cleaned and len(" ".join(cleaned)) >= 3:
            result.append(" ".join(cleaned[:2]))
    return result


def confidence_of(blocks: list[OcrBlock]) -> float:
    scores = [block.score for block in blocks if block.score > 0]
    return round(sum(scores) / len(scores), 3) if scores else 0.0


def field(confidence: float = 0.0, source: str = "ocr") -> dict:
    """A parsed field with its own confidence, so the UI can highlight doubtful values."""
    return {"value": None, "confidence": confidence, "source": source}
