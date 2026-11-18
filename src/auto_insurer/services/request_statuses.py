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
    "refused": "Отклонена",
    "cancelled": "Отменена",
}
ACTIVE_STATUSES = (
    "draft",
    "calculating",
    "awaiting_documents",
    "underwriting",
    "awaiting_payment",
)
TERMINAL_STATUSES = {"issued", "refused", "cancelled"}
