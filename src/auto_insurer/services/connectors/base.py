"""Provider-neutral contract for insurer / aggregator calculation connectors."""
from dataclasses import dataclass
from typing import Protocol

from ...schemas import InsuranceQuoteCreate
from ..integrations import Credentials


class ConnectorError(RuntimeError):
    """A connector failed in a way the user can read. `code` is machine-friendly; never put keys
    or personal data into `message`."""

    def __init__(self, code: str, message: str) -> None:
        super().__init__(message)
        self.code = code
        self.message = message


@dataclass(frozen=True)
class ConnectorInfo:
    code: str
    title: str
    provider_type: str  # "insurer" | "aggregator"


class Connector(Protocol):
    info: ConnectorInfo

    def calculate(self, snapshot: dict, credentials: Credentials) -> list[InsuranceQuoteCreate]:
        """Return offers for the saved request snapshot, or raise ConnectorError."""
        ...
