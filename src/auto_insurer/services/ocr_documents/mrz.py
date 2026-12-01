"""Machine-readable zone of the Russian internal passport (ICAO 9303, two 44-character lines).

Only the MRZ is parsed here: its check digits make the surname, document number and birth date far more
reliable than the printed page. Fields the MRZ does not carry (who issued, subdivision code) come from the
parsers of the main page.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date

MRZ_LINE_RE = re.compile(r"^[A-Z0-9<]{30,50}$")  # OCR adds trailing noise to the 44-character line
MRZ_WIDTH = 44
WEIGHTS = (7, 3, 1)
# The Cyrillic model often returns lookalike Cyrillic letters inside an MRZ (PNРУС, GРОМOВ).
MRZ_FIXES = str.maketrans({
    "А": "A", "В": "B", "С": "C", "Е": "E", "Н": "H", "К": "K", "М": "M", "О": "O",
    "Р": "P", "Т": "T", "У": "U", "Х": "X", "І": "I", "Ѕ": "S", "Ј": "J", "Ԝ": "W",
    "а": "A", "в": "B", "с": "C", "е": "E", "н": "H", "к": "K", "м": "M", "о": "O",
    "р": "P", "т": "T", "у": "U", "х": "X", "і": "I", "ѕ": "S", "ј": "J",
})


def normalize_mrz_line(raw: str) -> str:
    """Uppercase, no spaces, Cyrillic lookalikes replaced; anything else becomes a filler."""
    compact = re.sub(r"\s+", "", raw.upper().translate(MRZ_FIXES))
    return re.sub(r"[^A-Z0-9<]", "<", compact)


def char_value(character: str) -> int:
    if character.isdigit():
        return int(character)
    if "A" <= character <= "Z":
        return ord(character) - 55
    if character == "<":
        return 0
    return -1


def check_digit(value: str) -> str:
    total = 0
    for index, character in enumerate(value):
        number = char_value(character)
        if number < 0:
            return ""
        total += number * WEIGHTS[index % 3]
    return str(total % 10)


def _mrz_date(raw: str, *, past: bool) -> date | None:
    if len(raw) != 6 or not raw.isdigit():
        return None
    year = int(raw[:2])
    century = 1900 if (past and year > 30) or (not past and year > 50) else 2000
    try:
        return date(century + year, int(raw[2:4]), int(raw[4:6]))
    except ValueError:
        return None


@dataclass(frozen=True)
class MrzResult:
    surname: str | None
    given_names: str | None
    document_number: str | None
    birth_date: date | None
    sex: str | None
    expiry_date: date | None
    checks_ok: int
    checks_total: int
    number_verified: bool = False
    birth_verified: bool = False
    names_valid: bool = False

    @property
    def reliable(self) -> bool:
        """Trust the whole MRZ only when every check digit agrees and the names read cleanly."""
        return (
            self.checks_total >= 2
            and self.checks_ok == self.checks_total
            and self.number_verified
            and self.names_valid
        )


def mrz_lines(texts: list[str]) -> list[str]:
    """MRZ-looking lines: 30-44 characters of A-Z, digits and '<' with at least two '<'."""
    result = []
    for raw in texts:
        compact = normalize_mrz_line(raw)
        if MRZ_LINE_RE.match(compact) and compact.count("<") >= 2:
            result.append(compact[:MRZ_WIDTH])
    return result


def _split_names(line: str) -> tuple[str | None, str | None]:
    body = line
    for prefix in ("PN", "P<", "P"):
        if body.startswith(prefix):
            body = body[len(prefix):]
            break
    body = re.sub(r"^<+", "", body)
    body = body.removeprefix("RUS")
    surname_part, _, given_part = body.partition("<<")
    surname = " ".join(part.title() for part in surname_part.split("<") if part) or None
    given = " ".join(part.title() for part in given_part.replace("<<", "<").split("<") if part) or None
    return surname, given


def _document_number(line: str) -> tuple[str | None, int, int]:
    """(number, checks ok, checks total).

    The 10-digit Russian number (series 4 + number 6) is preferred when its check digit matches; a
    9-digit reading is tried next, because a misplaced character produces exactly that shape.
    """
    for length in (10, 9):
        head = line[0:length]
        if head.isdigit() and line[length:length + 1].isdigit():
            return head, int(check_digit(head) == line[length]), 1
    head = line[0:10]
    if head.isdigit():
        return head, 0, 0  # digits without a check digit: reported, not verified
    return None, 0, 0


def parse_mrz(lines: list[str]) -> MrzResult | None:
    """Both MRZ lines; None when there is nothing usable."""
    if not lines:
        return None
    first = next((line for line in lines if line.startswith("P")), None)
    second = next((line for line in lines if line is not first and line[0].isdigit()), None)
    if second is None:
        return None
    surname, given = _split_names(first) if first else (None, None)
    number, ok, total = _document_number(second)
    number_verified = len(number or "") == 10 and ok == 1
    names_valid = bool(
        surname and given
        and re.fullmatch(r"[A-Z]+", surname.upper())
        and all(re.fullmatch(r"[A-Z]+", part.upper()) for part in given.split())
    )

    birth = expiry = None
    birth_verified = False
    sex = None
    state = second.find("RUS")
    if state >= 0:
        tail = second[state + 3:]
        if len(tail) >= 7 and tail[0:6].isdigit():
            birth = _mrz_date(tail[0:6], past=True)
            total += 1
            birth_ok = int(check_digit(tail[0:6]) == tail[6])
            ok += birth_ok
            birth_verified = bool(birth_ok and birth)
            sex = {"M": "М", "F": "Ж"}.get(tail[7:8], None) if len(tail) > 7 else None
        if len(tail) >= 15 and tail[8:14].isdigit():
            expiry = _mrz_date(tail[8:14], past=False)
            total += 1
            ok += int(check_digit(tail[8:14]) == tail[14])
    return MrzResult(
        surname=surname,
        given_names=given,
        document_number=number,
        birth_date=birth,
        sex=sex,
        expiry_date=expiry,
        checks_ok=ok,
        checks_total=total,
        number_verified=number_verified,
        birth_verified=birth_verified,
        names_valid=names_valid,
    )
