"""Reversible anonymisation of personal data in free text.

Register known values (`register`) and call `anonymize` before text goes anywhere outside the
computer; call `restore` on the answer. The mapping lives only inside the object (one call).
"""
from __future__ import annotations

import re

_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("EMAIL", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
    ("ТЕЛЕФОН", re.compile(r"(?<![\w+])(?:\+7|8)[\s(-]*\d{3}[\s)-]*\d{3}[\s-]*\d{2}[\s-]*\d{2}(?!\d)")),
    ("ПАСПОРТ", re.compile(r"(?<!\d)\d{2}\s?\d{2}\s?\d{6}(?!\d)")),
    ("VIN", re.compile(r"(?<![A-Za-z0-9])[A-HJ-NPR-Z0-9]{17}(?![A-Za-z0-9])")),
    ("ГРЗ", re.compile(r"(?<!\w)[АВЕКМНОРСТУХ]\d{3}[АВЕКМНОРСТУХ]{2}\d{2,3}(?!\w)", re.IGNORECASE)),
)


class Anonymizer:
    def __init__(self) -> None:
        self._to_label: dict[str, str] = {}
        self._to_value: dict[str, str] = {}
        self._counters: dict[str, int] = {}

    def _label(self, kind: str, value: str) -> str:
        key = value.casefold()
        existing = self._to_label.get(key)
        if existing:
            return existing
        self._counters[kind] = self._counters.get(kind, 0) + 1
        label = f"[{kind}_{self._counters[kind]}]"
        self._to_label[key] = label
        self._to_value[label] = value
        return label

    def register(self, kind: str, value: str | None) -> None:
        """Declare a known personal value. Names are also registered word by word."""
        cleaned = (value or "").strip()
        if not cleaned:
            return
        self._label(kind, cleaned)
        if kind == "ФИО":
            for part in re.findall(r"[^\W\d_]{3,}", cleaned):
                self._label(kind, part)

    def anonymize(self, text: str) -> str:
        result = text
        for value in sorted((v for v in self._to_label), key=len, reverse=True):
            label = self._to_label[value]
            pattern = re.compile(r"(?<!\w)" + re.escape(value) + r"(?!\w)", re.IGNORECASE)
            result = pattern.sub(label, result)
        for kind, pattern in _PATTERNS:
            result = pattern.sub(lambda match, k=kind: self._label(k, match.group(0)), result)
        return result

    def restore(self, text: str) -> str:
        return re.sub(r"\[[^\W\d_]+_\d+\]", lambda m: self._to_value.get(m.group(0), m.group(0)), text)
