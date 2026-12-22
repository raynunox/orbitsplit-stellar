"""OrbitSplit CLI. One-command offline demo: ``python3 -m orbitsplit demo``.

Subcommands: demo | create | split | verify | parse-uri
No subcommand signs or submits anything; ``verify --live`` is a read-only
GET against Horizon testnet.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
from pathlib import Path

from .address import encode_public_address
from .horizon import TESTNET_HORIZON, HorizonClient, MockTransport, verify_against_records
from .invoice import Invoice, parse_sep7_uri
from .money import format_amount, parse_amount, parse_share, split_amount


def demo_address(label: str) -> str:
    """Deterministic demo-only address from public bytes (no known secret).

    WARNING: nobody controls this address. Never send real funds to it.
    It exists so the offline demo and tests need no wallet or keys.
    """
    return encode_public_address(hashlib.sha256(f"orbitsplit-demo-{label}-v1".encode()).digest())


def _print_json(obj: dict) -> None:
    print(json.dumps(obj, indent=2))


def cmd_demo(args: argparse.Namespace) -> int:
    recipient = demo_address("recipient")
    invoice = Invoice.create(
        invoice_id="DEMO-001",
        destination=recipient,
        amount="25",
        description="OrbitSplit demo invoice (testnet, do not pay)",
    )
    shares = [parse_share("creator:70"), parse_share("tax-reserve:10"), parse_share("savings:20")]
    parts = split_amount(invoice.amount_stroops, shares)

    # Mock Horizon response: one exact payment + one unrelated payment.
    mock_records = [
        {
            "type": "payment",
            "to": recipient,
            "from": demo_address("payer"),
            "amount": "25.0000000",
            "asset_type": "native",
            "memo": invoice.memo,
            "transaction_hash": "demo-tx-hash-0001",
            "transaction_successful": True,
        },
        {
            "type": "payment",
            "to": recipient,
            "from": demo_address("payer"),
            "amount": "3.0000000",
            "asset_type": "native",
            "memo": "INV:OTHER",
            "transaction_hash": "demo-tx-hash-0002",
            "transaction_successful": True,
        },
    ]
    client = HorizonClient(
        transport=MockTransport({"/payments": {"_embedded": {"records": mock_records}}})
    )
    result = client.verify(invoice)

    if args.json:
        _print_json(
            {
                "invoice": invoice.to_dict(),
                "split": [p.to_dict() for p in parts],
                "verification": result.to_dict(),
                "note": "Offline demo with mock Horizon data. Demo address has no known secret; never send real funds to it.",
            }
        )
        return 0

    print("OrbitSplit offline demo (mock Horizon, no keys, no network)")
    print(f"Invoice     : {invoice.invoice_id}  {invoice.amount} {invoice.asset_code}")
    print(f"Destination : {invoice.destination}  (demo-only, do not pay)")
    print(f"Memo        : {invoice.memo}")
    print(f"SEP-7 link  : {invoice.sep7_uri()}")
    print("Split of 25 XLM:")
    for part in parts:
        print(f"  {part.label:<12} {part.percent}%  ->  {part.amount} XLM")
    print(f"Verification: {result.status.upper()} "
          f"(matched {format_amount(result.matched_stroops)} / {invoice.amount} XLM, "
          f"tx {', '.join(result.matched_tx_hashes)})")
    return 0 if result.status == "paid" else 1


def cmd_create(args: argparse.Namespace) -> int:
    invoice = Invoice.create(
        invoice_id=args.invoice_id,
        destination=args.to,
        amount=args.amount,
        asset_code=args.asset_code,
        asset_issuer=args.asset_issuer,
        description=args.description or "",
        due_date=args.due,
    )
    _print_json(invoice.to_dict())
    return 0


def cmd_split(args: argparse.Namespace) -> int:
    total = parse_amount(args.total)
    parts = split_amount(total, [parse_share(s) for s in args.share])
    _print_json(
        {
            "total": format_amount(total),
            "parts": [p.to_dict() for p in parts],
            "sum_check_stroops": sum(p.stroops for p in parts),
            "total_stroops": total,
        }
    )
    return 0


def cmd_verify(args: argparse.Namespace) -> int:
    invoice = Invoice.create(
        invoice_id=args.invoice_id,
        destination=args.to,
        amount=args.amount,
        asset_code=args.asset_code,
        asset_issuer=args.asset_issuer,
    )
    if args.live:
        result = HorizonClient(base_url=args.horizon).verify(invoice)
    elif args.mock_file:
        payload = json.loads(Path(args.mock_file).read_text(encoding="utf-8"))
        records = payload.get("_embedded", {}).get("records", payload.get("records", []))
        result = verify_against_records(invoice, records)
    else:
        print("error: pass --live (read-only Horizon testnet) or --mock-file PATH", file=sys.stderr)
        return 2
    _print_json({"invoice": invoice.to_dict(), "verification": result.to_dict()})
    return 0 if result.status in ("paid", "overpaid") else 1


def cmd_parse_uri(args: argparse.Namespace) -> int:
    parsed = parse_sep7_uri(args.uri)
    _print_json(
        {
            "destination": parsed.destination,
            "amount": format_amount(parsed.amount_stroops) if parsed.amount_stroops else None,
            "asset_code": parsed.asset_code,
            "asset_issuer": parsed.asset_issuer,
            "memo": parsed.memo,
            "invoice_id": parsed.invoice_id,
            "msg": parsed.msg,
        }
    )
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="orbitsplit", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("demo", help="offline end-to-end demo with mock Horizon data")
    p.add_argument("--json", action="store_true")
    p.set_defaults(func=cmd_demo)

    p = sub.add_parser("create", help="create a SEP-7 payment-link invoice")
    p.add_argument("--to", required=True, help="recipient Stellar address (G...)")
    p.add_argument("--amount", required=True, help="amount, e.g. 25 or 12.5")
    p.add_argument("--invoice-id", required=True)
    p.add_argument("--asset-code", default="XLM")
    p.add_argument("--asset-issuer", default=None)
    p.add_argument("--description", default="")
    p.add_argument("--due", default=None, help="ISO date YYYY-MM-DD")
    p.set_defaults(func=cmd_create)

    p = sub.add_parser("split", help="split a total by percentages, exact to the stroop")
    p.add_argument("--total", required=True)
    p.add_argument("--share", action="append", required=True,
                   help="label:percent[:G...address], repeatable; percents sum to 100")
    p.set_defaults(func=cmd_split)

    p = sub.add_parser("verify", help="verify an invoice against Horizon payments")
    p.add_argument("--to", required=True)
    p.add_argument("--amount", required=True)
    p.add_argument("--invoice-id", required=True)
    p.add_argument("--asset-code", default="XLM")
    p.add_argument("--asset-issuer", default=None)
    p.add_argument("--mock-file", default=None, help="recorded Horizon payments JSON (offline)")
    p.add_argument("--live", action="store_true", help="read-only GET from Horizon")
    p.add_argument("--horizon", default=TESTNET_HORIZON)
    p.set_defaults(func=cmd_verify)

    p = sub.add_parser("parse-uri", help="parse/validate a web+stellar:pay URI")
    p.add_argument("uri")
    p.set_defaults(func=cmd_parse_uri)
    return parser


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        return args.func(args)
    except (ValueError, LookupError, OSError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
