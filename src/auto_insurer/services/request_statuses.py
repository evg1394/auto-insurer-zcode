"""The request status vocabulary, in one place.

The agent works one policy request through these stages; only `issued`, `refused` and `cancelled` are final.
"""

STATUS_LABELS = {
    "draft": "Черновик",
    "calculating": "На расчёте",
    "awaiting_documents": "Ожидает документы",
    "underwriting": "Андеррайтинг",
    "awaiting_payment": "Ожидает оплаты",
    "issued": "Полис выпущен",
    "refused": "Отклонена агентом",
    "cancelled": "Отменена клиентом",
}
ACTIVE_STATUSES = (
    "draft",
    "calculating",
    "awaiting_documents",
    "underwriting",
    "awaiting_payment",
)
TERMINAL_STATUSES = {"issued", "refused", "cancelled"}

STATUS_TONES = {
    "draft": "neutral",
    "calculating": "blue",
    "awaiting_documents": "gold",
    "underwriting": "violet",
    "awaiting_payment": "gold",
    "issued": "mint",
    "refused": "burgundy",
    "cancelled": "burgundy",
}
