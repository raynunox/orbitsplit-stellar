"""Payment-link invoices built on SEP-7 (``web+stellar:pay`` URIs).

SEP-7 is Stellar's standard URI scheme: a payer opens the link in a
compatible wallet, reviews destination/amount/memo, and signs there.
OrbitSplit never sees a secret key -- it only *creates* the request and
later *verifies* that a matching payment landed on Horizon.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import date
from urllib.parse import parse_qs, quote, urlparse

from .address import validate_address
from .money import format_amount, parse_amount

MEMO_MAX_BYTES = 28  # Stellar MEMO_TEXT limit
_INVOICE_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,20}$")
_ASSET_CODE_RE = re.compile(r"^[A-Za-z0-9]{1,12}$")


@dataclass(frozen=True)
class Invoice:
    invoice_id: str
    destination: str
    amount_stroops: int
    asset_code: str = "XLM"
    asset_issuer: str | None = None
    description: str = ""
    due_date: str | None = None  # ISO YYYY-MM-DD

    def __post_init__(self) -> None:
        if not _INVOICE_ID_RE.match(self.invoice_id):
            raise ValueError("invoice_id must be 1-20 chars of A-Z, a-z, 0-9, '_' or '-'")
        validate_address(self.destination)
        if self.amount_stroops <= 0:
            raise ValueError("amount must be greater than zero")
        if not _ASSET_CODE_RE.match(self.asset_code):
            raise ValueError("asset_code must be 1-12 alphanumeric characters")
        if self.asset_code == "XLM":
            if self.asset_issuer is not None:
                raise ValueError("native XLM must not have an issuer")
        else:
            if self.asset_issuer is None:
                raise ValueError(f"asset {self.asset_code} requires an issuer address")
            validate_address(self.asset_issuer)
        if len(self.memo.encode("utf-8")) > MEMO_MAX_BYTES:
            raise ValueError("memo exceeds 28 bytes")
        if self.due_date is not None:
            date.fromisoformat(self.due_date)  # raises ValueError if malformed

    @property
    def memo(self) -> str:
        """Memo that ties the on-chain payment back to this invoice."""
        return f"INV:{self.invoice_id}"

    @property
    def amount(self) -> str:
        return format_amount(self.amount_stroops)

    @property
    def is_native(self) -> bool:
        return self.asset_code == "XLM" and self.asset_issuer is None

    def is_overdue(self, today: date | None = None) -> bool:
        if self.due_date is None:
            return False
        return (today or date.today()) > date.fromisoformat(self.due_date)

    def sep7_uri(self, msg: str | None = None) -> str:
        params: list[tuple[str, str]] = [
            ("destination", self.destination),
            ("amount", self.amount),
        ]
        if not self.is_native:
            params += [("asset_code", self.asset_code), ("asset_issuer", self.asset_issuer or "")]
        params += [("memo", self.memo), ("memo_type", "MEMO_TEXT")]
        message = msg if msg is not None else self.description
        if message:
            params.append(("msg", message[:300]))
        query = "&".join(f"{k}={quote(v, safe='')}" for k, v in params)
        return f"web+stellar:pay?{query}"

    def to_dict(self) -> dict:
        return {
            "invoice_id": self.invoice_id,
            "destination": self.destination,
            "amount": self.amount,
            "amount_stroops": self.amount_stroops,
            "asset_code": self.asset_code,
            "asset_issuer": self.asset_issuer,
            "description": self.description,
            "due_date": self.due_date,
            "memo": self.memo,
            "sep7_uri": self.sep7_uri(),
        }

    @classmethod
    def create(cls, invoice_id: str, destination: str, amount: str, **kwargs) -> "Invoice":
        return cls(
            invoice_id=invoice_id,
            destination=destination,
            amount_stroops=parse_amount(amount),
            **kwargs,
        )


@dataclass(frozen=True)
class ParsedPaymentRequest:
    destination: str
    amount_stroops: int | None
    asset_code: str
    asset_issuer: str | None
    memo: str | None
    memo_type: str | None
    msg: str | None

    @property
    def invoice_id(self) -> str | None:
        if self.memo and self.memo.startswith("INV:"):
            return self.memo[4:]
        return None


def parse_sep7_uri(uri: str) -> ParsedPaymentRequest:
    """Parse and validate a ``web+stellar:pay?...`` URI."""
    parsed = urlparse(uri)
    if parsed.scheme != "web+stellar" or parsed.path != "pay":
        raise ValueError("URI must start with web+stellar:pay?")
    qs = {k: v[0] for k, v in parse_qs(parsed.query).items()}
    destination = qs.get("destination")
    if not destination:
        raise ValueError("SEP-7 URI is missing destination")
    validate_address(destination)
    amount = parse_amount(qs["amount"]) if "amount" in qs else None
    asset_code = qs.get("asset_code", "XLM")
    asset_issuer = qs.get("asset_issuer")
    if asset_code != "XLM":
        if not asset_issuer:
            raise ValueError("non-native asset requires asset_issuer")
        validate_address(asset_issuer)
    memo = qs.get("memo")
    if memo is not None and len(memo.encode("utf-8")) > MEMO_MAX_BYTES:
        raise ValueError("memo exceeds 28 bytes")
    return ParsedPaymentRequest(
        destination=destination,
        amount_stroops=amount,
        asset_code=asset_code,
        asset_issuer=asset_issuer,
        memo=memo,
        memo_type=qs.get("memo_type"),
        msg=qs.get("msg"),
    )
