from abc import ABC, abstractmethod
from dataclasses import dataclass, field


class SupplierAuthError(Exception):
    """A callback failed signature/authenticity verification."""


class SupplierTemporaryError(Exception):
    """Timeouts, 5xx, 429: safe to retry."""


class SupplierNotSent(SupplierTemporaryError):
    """Raised by submit() only when the request provably never reached the supplier (or was rejected before any
    purchase). A later retry may submit afresh; every other failure keeps the 'maybe submitted' state."""


class SupplierNoFunds(SupplierNotSent):
    """Our prepaid supplier wallet cannot cover the order. Nothing was bought, so the order is refunded at once
    and the customer is told to contact the admin, instead of being left waiting."""


class SupplierPermanentError(Exception):
    """Definitive rejection: the order can be failed and refunded."""


@dataclass
class SupplierRequest:
    request_id: str
    kind: str
    recipient_username: str
    quantity: int | None = None
    gift_ref: str = ""
    months: int | None = None
    external_id: str = ""  # the supplier's own order id, once known
    star_count: int | None = None  # Telegram gifts only


@dataclass
class SupplierResult:
    state: str  # delivered | pending | failed | manual | not_found
    external_id: str = ""
    message: str = ""
    raw: dict = field(default_factory=dict)


class SupplierService(ABC):
    @abstractmethod
    def submit(self, req: SupplierRequest) -> SupplierResult:
        """Must be idempotent on req.request_id."""

    @abstractmethod
    def check(self, req: SupplierRequest) -> SupplierResult:
        """Look up by request_id; 'not_found' if the supplier never received it."""

    # ---- optional capabilities: adapters override what their supplier's documented API supports ----
    def parse_callback(self, headers: dict, body: bytes) -> tuple[str, "SupplierResult"]:
        """Verify an inbound webhook and return (request_id, result). MUST raise SupplierAuthError when the
        signature is missing/invalid, and must never trust the payload before verifying it."""
        raise NotImplementedError

    def get_balance(self) -> int | None:
        """Prepaid balance in integer UZS-equivalent units, or None when the supplier exposes none."""
        return None
