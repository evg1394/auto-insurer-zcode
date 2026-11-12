"""Registry of calculation connectors. Add a new insurer by implementing `Connector` and registering it."""
from .base import Connector, ConnectorError, ConnectorInfo
from .demo import DemoConnector

CONNECTORS: dict[str, Connector] = {connector.info.code: connector for connector in (DemoConnector(),)}


def get_connector(code: str) -> Connector | None:
    return CONNECTORS.get(code)


__all__ = ["CONNECTORS", "Connector", "ConnectorError", "ConnectorInfo", "get_connector"]
