"""Offline unit tests: no network, no keys, mock Horizon responses only."""
import hashlib
import io
import json
import sys
import unittest
from contextlib import redirect_stdout
from datetime import date
from decimal import Decimal
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from orbitsplit.address import encode_public_address, is_valid_address, validate_address
from orbitsplit.cli import demo_address, main
from orbitsplit.horizon import HorizonClient, MockTransport, verify_against_records
from orbitsplit.invoice import Invoice, parse_sep7_uri
from orbitsplit.money import format_amount, parse_amount, parse_share, split_amount

RECIPIENT = demo_address("recipient")
PAYER = demo_address("payer")
ISSUER = demo_address("issuer")


def payment(amount, memo="INV:DEMO-001", to=RECIPIENT, asset_type="native", **extra):
    record = {
        "type": "payment",
        "to": to,
        "from": PAYER,
        "amount": amount,
        "asset_type": asset_type,
        "memo": memo,
        "transaction_hash": extra.pop("tx", "hash-1"),
        "transaction_successful": True,
    }
    record.update(extra)
    return record


class AddressTests(unittest.TestCase):
    def test_round_trip_and_shape(self):
        payload = hashlib.sha256(b"public-test-bytes").digest()
        address = encode_public_address(payload)
        self.assertEqual(len(address), 56)
        self.assertTrue(address.startswith("G"))
        self.assertEqual(validate_address(address), address)
        self.assertTrue(is_valid_address(address))

    def test_checksum_catches_typo(self):
        address = list(RECIPIENT)
        address[10] = "A" if address[10] != "A" else "B"
        self.assertFalse(is_valid_address("".join(address)))
        with self.assertRaises(ValueError):
            validate_address("".join(address))

    def test_rejects_secret_shaped_and_garbage(self):
        for bad in ["", "G123", "S" + "A" * 55, RECIPIENT.lower(), None, 42]:
            self.assertFalse(is_valid_address(bad))


class MoneyTests(unittest.TestCase):
    def test_parse_and_format(self):
        self.assertEqual(parse_amount("25"), 250_000_000)
        self.assertEqual(parse_amount("0.0000001"), 1)
        self.assertEqual(format_amount(175_000_000), "17.5")
        self.assertEqual(format_amount(1), "0.0000001")
        self.assertEqual(format_amount(0), "0")

    def test_parse_rejects_bad_amounts(self):
        for bad in ["0", "-1", "1.00000001", "abc", "NaN", "inf", ""]:
            with self.assertRaises(ValueError, msg=bad):
                parse_amount(bad)

    def test_split_exact_with_remainder(self):
        # 100 stroops split in thirds: 34/33/33, sum preserved exactly.
        shares = [parse_share("a:33.34"), parse_share("b:33.33"), parse_share("c:33.33")]
        parts = split_amount(100, shares)
        self.assertEqual([p.stroops for p in parts], [34, 33, 33])
        self.assertEqual(sum(p.stroops for p in parts), 100)

    def test_split_one_stroop(self):
        parts = split_amount(1, [parse_share("a:50"), parse_share("b:50")])
        self.assertEqual(sum(p.stroops for p in parts), 1)
        self.assertEqual(sorted(p.stroops for p in parts), [0, 1])

    def test_split_requires_100_percent(self):
        with self.assertRaises(ValueError):
            split_amount(1000, [parse_share("a:60"), parse_share("b:30")])

    def test_share_with_address_validates(self):
        share = parse_share(f"creator:70:{RECIPIENT}")
        self.assertEqual(share.address, RECIPIENT)
        with self.assertRaises(ValueError):
            parse_share("creator:70:Ginvalid")


class InvoiceTests(unittest.TestCase):
    def setUp(self):
        self.invoice = Invoice.create(
            invoice_id="DEMO-001", destination=RECIPIENT, amount="25",
            description="Design work & revisions",
        )

    def test_memo_and_sep7_round_trip(self):
        self.assertEqual(self.invoice.memo, "INV:DEMO-001")
        uri = self.invoice.sep7_uri()
        self.assertTrue(uri.startswith("web+stellar:pay?"))
        parsed = parse_sep7_uri(uri)
        self.assertEqual(parsed.destination, RECIPIENT)
        self.assertEqual(parsed.amount_stroops, 250_000_000)
        self.assertEqual(parsed.asset_code, "XLM")
        self.assertEqual(parsed.invoice_id, "DEMO-001")
        self.assertEqual(parsed.msg, "Design work & revisions")

    def test_non_native_asset_requires_issuer(self):
        with self.assertRaises(ValueError):
            Invoice.create(invoice_id="A1", destination=RECIPIENT, amount="10", asset_code="USDC")
        invoice = Invoice.create(
            invoice_id="A1", destination=RECIPIENT, amount="10",
            asset_code="USDC", asset_issuer=ISSUER,
        )
        parsed = parse_sep7_uri(invoice.sep7_uri())
        self.assertEqual((parsed.asset_code, parsed.asset_issuer), ("USDC", ISSUER))

    def test_validation(self):
        with self.assertRaises(ValueError):  # invoice id too long for memo budget / charset
            Invoice.create(invoice_id="has spaces!", destination=RECIPIENT, amount="1")
        with self.assertRaises(ValueError):  # XLM with issuer
            Invoice.create(invoice_id="A1", destination=RECIPIENT, amount="1", asset_issuer=ISSUER)
        with self.assertRaises(ValueError):  # bad due date
            Invoice.create(invoice_id="A1", destination=RECIPIENT, amount="1", due_date="29-12-2026")

    def test_overdue(self):
        invoice = Invoice.create(
            invoice_id="A1", destination=RECIPIENT, amount="1", due_date="2026-12-29"
        )
        self.assertFalse(invoice.is_overdue(date(2026, 12, 29)))
        self.assertTrue(invoice.is_overdue(date(2026, 12, 30)))


class HorizonVerificationTests(unittest.TestCase):
    def setUp(self):
        self.invoice = Invoice.create(
            invoice_id="DEMO-001", destination=RECIPIENT, amount="25"
        )

    def test_paid_partial_overpaid_unpaid(self):
        self.assertEqual(verify_against_records(self.invoice, [payment("25.0000000")]).status, "paid")
        partial = verify_against_records(self.invoice, [payment("10.0000000")])
        self.assertEqual((partial.status, partial.shortfall_stroops), ("partial", 150_000_000))
        over = verify_against_records(self.invoice, [payment("30.0000000")])
        self.assertEqual((over.status, over.excess_stroops), ("overpaid", 50_000_000))
        self.assertEqual(verify_against_records(self.invoice, []).status, "unpaid")

    def test_installments_sum_to_paid(self):
        records = [payment("10.0000000", tx="h1"), payment("15.0000000", tx="h2")]
        result = verify_against_records(self.invoice, records)
        self.assertEqual(result.status, "paid")
        self.assertEqual(result.matched_tx_hashes, ["h1", "h2"])

    def test_ignores_wrong_memo_destination_asset_and_failures(self):
        records = [
            payment("25.0000000", memo="INV:OTHER"),
            payment("25.0000000", to=PAYER),
            payment("25.0000000", asset_type="credit_alphanum4",
                    asset_code="USDC", asset_issuer=ISSUER),
            payment("25.0000000", transaction_successful=False),
            {"type": "create_account", "to": RECIPIENT, "amount": "25.0000000"},
        ]
        self.assertEqual(verify_against_records(self.invoice, records).status, "unpaid")

    def test_memo_resolver_for_live_shape_records(self):
        # Real Horizon payment records carry no memo; client fetches the tx.
        record = payment("25.0000000")
        del record["memo"]
        transport = MockTransport({
            "/payments": {"_embedded": {"records": [record]}},
            "/transactions/": {"memo_type": "text", "memo": "INV:DEMO-001"},
        })
        result = HorizonClient(transport=transport).verify(self.invoice)
        self.assertEqual(result.status, "paid")
        self.assertTrue(any("/transactions/hash-1" in u for u in transport.requested))


class CliTests(unittest.TestCase):
    def run_cli(self, argv):
        buffer = io.StringIO()
        with redirect_stdout(buffer):
            code = main(argv)
        return code, buffer.getvalue()

    def test_demo_json(self):
        code, out = self.run_cli(["demo", "--json"])
        self.assertEqual(code, 0)
        payload = json.loads(out)
        self.assertEqual(payload["verification"]["status"], "paid")
        self.assertEqual(sum(p["stroops"] for p in payload["split"]), 250_000_000)

    def test_create_split_parse_round_trip(self):
        code, out = self.run_cli([
            "create", "--to", RECIPIENT, "--amount", "12.5", "--invoice-id", "JOB-7",
        ])
        self.assertEqual(code, 0)
        uri = json.loads(out)["sep7_uri"]
        code, out = self.run_cli(["parse-uri", uri])
        self.assertEqual(json.loads(out)["invoice_id"], "JOB-7")

        code, out = self.run_cli([
            "split", "--total", "10",
            "--share", "creator:70", "--share", "tax:10", "--share", "savings:20",
        ])
        payload = json.loads(out)
        self.assertEqual(payload["sum_check_stroops"], payload["total_stroops"])

    def test_bad_address_is_clean_error(self):
        code, _ = self.run_cli([
            "create", "--to", "Ginvalid", "--amount", "1", "--invoice-id", "X1",
        ])
        self.assertEqual(code, 2)


if __name__ == "__main__":
    unittest.main()
