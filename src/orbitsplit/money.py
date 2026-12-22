"""Exact money handling in stroops (1 XLM = 10^7 stroops).

All amounts are integers of stroops internally. Floats never touch money,
so splits always sum back to the exact total -- important when a creator
splits one incoming payment between, say, themselves, a tax reserve, and
savings, and every stroop must be accounted for.
"""
from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal, InvalidOperation

from .address import validate_address

STROOPS_PER_UNIT = 10_000_000
MAX_DECIMALS = 7


def parse_amount(value: str | Decimal | int) -> int:
    """Parse a decimal amount string into stroops. Rejects >7 decimals."""
    try:
        amount = Decimal(str(value).strip())
    except (InvalidOperation, AttributeError) as exc:
        raise ValueError(f"invalid amount: {value!r}") from exc
    if not amount.is_finite():
        raise ValueError("amount must be finite")
    if amount <= 0:
        raise ValueError("amount must be greater than zero")
    stroops = amount * STROOPS_PER_UNIT
    if stroops != stroops.to_integral_value():
        raise ValueError(f"amount supports at most {MAX_DECIMALS} decimal places")
    return int(stroops)


def format_amount(stroops: int) -> str:
    """Format stroops as a plain decimal string (trailing zeros trimmed)."""
    if stroops < 0:
        raise ValueError("stroops must not be negative")
    whole, frac = divmod(stroops, STROOPS_PER_UNIT)
    if frac == 0:
        return str(whole)
    return f"{whole}.{frac:07d}".rstrip("0")


@dataclass(frozen=True)
class Share:
    label: str
    percent: Decimal
    address: str | None = None

    def __post_init__(self) -> None:
        if not self.label.strip():
            raise ValueError("share label must not be empty")
        if not self.percent.is_finite() or self.percent <= 0 or self.percent > 100:
            raise ValueError(f"share percent for {self.label!r} must be in (0, 100]")
        if self.address is not None:
            validate_address(self.address)


@dataclass(frozen=True)
class SplitPart:
    label: str
    percent: Decimal
    stroops: int
    address: str | None = None

    @property
    def amount(self) -> str:
        return format_amount(self.stroops)

    def to_dict(self) -> dict:
        return {
            "label": self.label,
            "percent": str(self.percent),
            "amount": self.amount,
            "stroops": self.stroops,
            "address": self.address,
        }


def parse_share(spec: str) -> Share:
    """Parse ``label:percent`` or ``label:percent:G...address``."""
    parts = spec.split(":")
    if len(parts) not in (2, 3):
        raise ValueError(f"share must be label:percent[:address], got {spec!r}")
    try:
        percent = Decimal(parts[1].strip())
    except InvalidOperation as exc:
        raise ValueError(f"invalid percent in share {spec!r}") from exc
    return Share(
        label=parts[0].strip(),
        percent=percent,
        address=parts[2].strip() if len(parts) == 3 else None,
    )


def split_amount(total_stroops: int, shares: list[Share]) -> list[SplitPart]:
    """Split ``total_stroops`` by percentage, exactly.

    Percentages must sum to 100. Each part is floored to whole stroops;
    the remaining stroops go one each to the parts with the largest
    fractional remainders (ties broken by input order), so the parts
    always sum to the total.
    """
    if total_stroops <= 0:
        raise ValueError("total must be greater than zero")
    if not shares:
        raise ValueError("at least one share is required")
    total_percent = sum((s.percent for s in shares), Decimal("0"))
    if total_percent != Decimal("100"):
        raise ValueError(f"share percents must sum to 100, got {total_percent}")

    exact = [Decimal(total_stroops) * s.percent / Decimal("100") for s in shares]
    floors = [int(e) for e in exact]  # Decimal -> int truncates toward 0; all positive
    remainder = total_stroops - sum(floors)
    order = sorted(range(len(shares)), key=lambda i: (-(exact[i] - floors[i]), i))
    for i in order[:remainder]:
        floors[i] += 1
    return [
        SplitPart(label=s.label, percent=s.percent, stroops=floors[i], address=s.address)
        for i, s in enumerate(shares)
    ]
