"""Read-only Horizon verification: did this invoice actually get paid?

Horizon is Stellar's HTTP API. OrbitSplit only ever issues GET requests
to it -- no signing, no submission, no keys. The transport is injectable
so tests run fully offline against recorded/mock Horizon responses.
"""
from __future__ import annotations

import json
import urllib.request
from dataclasses import dataclass, field
from typing import Callable

from .invoice import Invoice
from .money import format_amount, parse_amount

TESTNET_HORIZON = "https://horizon-testnet.stellar.org"
PUBLIC_HORIZON = "https://horizon.stellar.org"

Transport = Callable[[str], dict]


def urllib_transport(url: str) -> dict:
    request = urllib.request.Request(url, headers={"Accept": "application/json"})
    with urllib.request.urlopen(request, timeout=15) as response:  # noqa: S310 - fixed Horizon hosts / user-supplied base
        return json.loads(response.read().decode("utf-8"))


class MockTransport:
    """Offline transport for tests/demo: maps URL substrings to payloads."""

    def __init__(self, routes: dict[str, dict]):
        self.routes = routes
        self.requested: list[str] = []

    def __call__(self, url: str) -> dict:
        self.requested.append(url)
        for needle, payload in self.routes.items():
            if needle in url:
                return payload
        raise LookupError(f"no mock route matches {url}")


@dataclass(frozen=True)
class VerificationResult:
    status: str  # paid | overpaid | partial | unpaid
    expected_stroops: int
    matched_stroops: int
    matched_tx_hashes: list[str] = field(default_factory=list)

    @property
    def shortfall_stroops(self) -> int:
        return max(0, self.expected_stroops - self.matched_stroops)

    @property
    def excess_stroops(self) -> int:
        return max(0, self.matched_stroops - self.expected_stroops)

    def to_dict(self) -> dict:
        return {
            "status": self.status,
            "expected": format_amount(self.expected_stroops),
            "matched": format_amount(self.matched_stroops),
            "shortfall": format_amount(self.shortfall_stroops),
            "excess": format_amount(self.excess_stroops),
            "matched_tx_hashes": list(self.matched_tx_hashes),
        }


def _asset_matches(invoice: Invoice, record: dict) -> bool:
    asset_type = record.get("asset_type")
    if invoice.is_native:
        return asset_type == "native"
    return (
        asset_type in ("credit_alphanum4", "credit_alphanum12")
        and record.get("asset_code") == invoice.asset_code
        and record.get("asset_issuer") == invoice.asset_issuer
    )


def verify_against_records(
    invoice: Invoice,
    records: list[dict],
    memo_resolver: Callable[[str], str | None] | None = None,
) -> VerificationResult:
    """Match payment-operation records against an invoice.

    A record matches when it is a successful payment to the invoice
    destination, in the invoice asset, whose transaction memo equals the
    invoice memo. Horizon payment records do not embed the memo, so live
    callers pass ``memo_resolver(tx_hash)``; mock fixtures may embed
    ``memo`` directly in each record.
    """
    matched = 0
    hashes: list[str] = []
    for record in records:
        if record.get("type") != "payment":
            continue
        if record.get("transaction_successful") is False:
            continue
        if record.get("to") != invoice.destination:
            continue
        if not _asset_matches(invoice, record):
            continue
        memo = record.get("memo")
        if memo is None and memo_resolver is not None and record.get("transaction_hash"):
            memo = memo_resolver(record["transaction_hash"])
        if memo != invoice.memo:
            continue
        matched += parse_amount(str(record["amount"]))
        if record.get("transaction_hash"):
            hashes.append(record["transaction_hash"])

    if matched == 0:
        status = "unpaid"
    elif matched < invoice.amount_stroops:
        status = "partial"
    elif matched == invoice.amount_stroops:
        status = "paid"
    else:
        status = "overpaid"
    return VerificationResult(
        status=status,
        expected_stroops=invoice.amount_stroops,
        matched_stroops=matched,
        matched_tx_hashes=hashes,
    )


class HorizonClient:
    """Minimal read-only Horizon client (testnet by default)."""

    def __init__(self, base_url: str = TESTNET_HORIZON, transport: Transport | None = None):
        self.base_url = base_url.rstrip("/")
        self.transport = transport or urllib_transport

    def fetch_payments(self, account_id: str, limit: int = 50) -> list[dict]:
        url = (
            f"{self.base_url}/accounts/{account_id}/payments"
            f"?limit={int(limit)}&order=desc"
        )
        payload = self.transport(url)
        return payload.get("_embedded", {}).get("records", [])

    def fetch_transaction_memo(self, tx_hash: str) -> str | None:
        payload = self.transport(f"{self.base_url}/transactions/{tx_hash}")
        if payload.get("memo_type") != "text":
            return None
        return payload.get("memo")

    def verify(self, invoice: Invoice, limit: int = 50) -> VerificationResult:
        records = self.fetch_payments(invoice.destination, limit=limit)
        return verify_against_records(
            invoice, records, memo_resolver=self.fetch_transaction_memo
        )
