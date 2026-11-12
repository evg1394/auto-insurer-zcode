"""Offline demo connector: invented offers so the whole flow can be tried without any provider.

Every offer is labelled as a demo (name and `details_json`), so it cannot be mistaken for real data.
"""
import hashlib
import json

from ...schemas import InsuranceQuoteCreate
from ..integrations import Credentials
from .base import ConnectorError, ConnectorInfo

DEMO_INSURERS = (("demo-alpha", "Демо-страховая «Альфа»", 1.00), ("demo-beta", "Демо-страховая «Бета»", 1.12))


class DemoConnector:
    info = ConnectorInfo("demo_insurer", "Демо-страховая", "insurer")

    def calculate(self, snapshot: dict, credentials: Credentials) -> list[InsuranceQuoteCreate]:
        if not credentials.available:
            raise ConnectorError("disabled", "Демо-расчёт выключен в настройках интеграций.")
        digest = hashlib.sha256(json.dumps(snapshot, sort_keys=True, default=str).encode()).digest()
        base = 6000 + digest[0] * 20  # stable per snapshot: 6000 … 11100
        return [
            InsuranceQuoteCreate(
                insurer_code=code,
                insurer_name=f"{name} (демо)",
                product_name="ОСАГО (демо-расчёт)",
                premium_amount=round(base * factor, 2),
                details_json={"demo": True, "note": "Вымышленная цена для проверки интерфейса"},
            )
            for code, name, factor in DEMO_INSURERS
        ]
