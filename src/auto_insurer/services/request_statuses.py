"""The request status vocabulary, in one place.

The agent moves one insurance case through these stages; only `issued`, `refused` and `cancelled` are final.
"""

STATUS_LABELS = {
    "draft": "Новая",
    "awaiting_documents": "Документы",
    "calculating": "Расчёт",
    "quote_sent": "КП отправлено",
    "underwriting": "Андеррайтинг",
    "awaiting_payment": "Оформление",
    "issued": "Полис оформлен",
    "refused": "Отказ",
    "cancelled": "Отмена",
    "won": "Выиграна",
}
ACTIVE_STATUSES = (
    "draft",
    "awaiting_documents",
    "calculating",
    "quote_sent",
    "underwriting",
    "awaiting_payment",
)
TERMINAL_STATUSES = {"issued", "refused", "cancelled", "won"}

# The order of the working board; refused/cancelled live in the archive.
STATUS_ORDER = (
    "draft",
    "awaiting_documents",
    "calculating",
    "quote_sent",
    "underwriting",
    "awaiting_payment",
    "issued",
)

STATUS_TONES = {
    "draft": "neutral",
    "awaiting_documents": "gold",
    "calculating": "blue",
    "quote_sent": "violet",
    "underwriting": "violet",
    "awaiting_payment": "gold",
    "issued": "mint",
    "refused": "burgundy",
    "cancelled": "burgundy",
    "won": "mint",
}
