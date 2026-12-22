# OrbitSplit — Stellar payment-link invoices with exact splits

**Get paid on Stellar without sharing keys or trusting a screenshot.**
OrbitSplit lets a freelancer, creator, or small seller create a standard
[SEP-7](https://developers.stellar.org) payment-link invoice
(`web+stellar:pay?...`), plan how the incoming amount splits between
people or reserves (creator / tax / savings) exact to the stroop, and
then **verify from Horizon** whether the invoice was actually paid —
paid, partial, overpaid, or unpaid — by matching destination, asset,
amount, and the invoice memo.

Built for **Stellar Hacks: Full Orbit** (DoraHacks, submissions close
2026-12-29 20:00 UTC). Testnet-first; no mainnet funds, no custody.

## Who it is for

- Freelancers/creators invoicing clients in XLM or a Stellar stablecoin,
  who need a shareable payment link instead of a raw address + "please
  add this memo" message that payers forget.
- Small teams/sellers who split every incoming payment by fixed
  percentages and need the parts to sum *exactly* to the whole.
- Anyone who wants proof of payment from the ledger (Horizon), not from
  a payer's screenshot.

## How to run

Requirements: Python 3.10+. **Zero dependencies** — nothing to install.

```sh
./run_demo.sh
```

That one command runs the full offline demo: creates an invoice, prints
its SEP-7 link, splits 25 XLM 70/10/20, and verifies payment against a
mock Horizon response. No network, no keys.

Equivalent explicit commands:

```sh
PYTHONPATH=src python3 -m orbitsplit demo
PYTHONPATH=src python3 -m orbitsplit demo --json
PYTHONPATH=src python3 -m unittest discover -s tests -v   # 20 tests, offline
```

A zero-dependency browser version of the link/split builder is in
[`web/index.html`](web/index.html) — just open the file.

### CLI

```sh
# 1. Create an invoice / payment link for YOUR address
PYTHONPATH=src python3 -m orbitsplit create \
  --to G...your-address... --amount 25 --invoice-id JOB-7 \
  --description "Design work" --due 2026-12-29

# Non-native asset (issuer must be the asset's real issuer — verify it
# from an official source; anyone can issue a token called "USDC"):
PYTHONPATH=src python3 -m orbitsplit create \
  --to G... --amount 10 --invoice-id JOB-8 \
  --asset-code USDC --asset-issuer G...issuer...

# 2. Split an incoming amount, exact to the stroop (percents sum to 100)
PYTHONPATH=src python3 -m orbitsplit split --total 25 \
  --share creator:70 --share tax-reserve:10 --share savings:20

# 3a. Verify offline against a recorded Horizon response
PYTHONPATH=src python3 -m orbitsplit verify \
  --to GBQNTSCPUC7DZRMLMBU6ODLX4T2LPSF7UIG2YOALM6AVJK7KDUWUVHHV \
  --amount 25 --invoice-id DEMO-001 \
  --mock-file examples/mock_horizon_payments.json

# 3b. Verify live on testnet (read-only GETs to Horizon; no signing)
PYTHONPATH=src python3 -m orbitsplit verify \
  --to G...your-address... --amount 25 --invoice-id JOB-7 --live

# Parse/validate any SEP-7 payment URI
PYTHONPATH=src python3 -m orbitsplit parse-uri 'web+stellar:pay?destination=G...&amount=25&memo=INV%3AJOB-7&memo_type=MEMO_TEXT'
```

Environment variables: none required, and **no secrets ever** — see
[`.env.example`](.env.example) for optional public values only.

## How it works

| Piece | What it does |
|---|---|
| `src/orbitsplit/address.py` | Full StrKey validation: base32 decode, version byte, CRC16-XModem checksum — catches address typos before a link is shared. |
| `src/orbitsplit/money.py` | Integer-stroop arithmetic (1 XLM = 10⁷ stroops). Splits floor each share and distribute leftover stroops by largest fractional remainder, so parts always sum to the total. No floats touch money. |
| `src/orbitsplit/invoice.py` | Invoice model + SEP-7 URI build/parse. Memo is `INV:<invoice-id>` (≤28-byte `MEMO_TEXT` limit enforced); native XLM vs issued-asset rules enforced. |
| `src/orbitsplit/horizon.py` | Read-only Horizon client with injectable transport. Matches successful payments by destination + asset + memo (fetching the memo from `/transactions/{hash}`, since payment records don't embed it), sums installments, classifies paid/partial/overpaid/unpaid. Tests inject mock responses — fully offline. |
| `web/index.html` | Single-file browser link/split builder (shape checks only; checksum + verification are in the CLI). |

**Security model:** OrbitSplit never generates, accepts, or stores a
secret seed. Creating a link needs only a public address; paying happens
in the payer's own wallet; verification is read-only. Demo addresses in
this repo are derived from public bytes and have **no known secret** —
never send real funds to them.

## Run it on Stellar testnet (owner steps, ~10 minutes)

These steps need a human with their own testnet keys, so they are
documented rather than automated:

1. Create a **testnet** keypair you control (e.g. in
   [Stellar Lab](https://lab.stellar.org) or a wallet set to testnet).
   Keep the secret seed (`S...`) private — never commit or share it.
2. Fund the public address with test XLM via
   [Friendbot](https://friendbot.stellar.org): `https://friendbot.stellar.org/?addr=G...`
3. Create an invoice to that address (command above), then pay it from a
   second funded testnet account (wallet or Stellar Lab "build
   transaction": Payment operation, exact amount, memo type Text,
   memo `INV:<your-invoice-id>`), signing only in your own wallet/Lab.
4. Copy the transaction hash, then verify:
   `python3 -m orbitsplit verify --to G... --amount <amt> --invoice-id <id> --live`
   → expect `status: paid` with your tx hash listed.
5. Paste the tx hash (and a public repo URL) into `SUBMISSION.md` /
   the DoraHacks form. Judges can check the hash on testnet Horizon:
   `https://horizon-testnet.stellar.org/transactions/<hash>`

**Testnet transaction proof:** tx `a61c1dd4ab4bce85f7f4c126f36fe5cfbc791ace2652348aeec606cc144052ad` (ledger 6375258), 25 test XLM to `GBWNBKRPAYXOD3I4JU7V46JJGT65PMZUDN6MQ5ZBYMLM5THSFZ3X5B2R` with memo `INV:JOB-7`, verifiable at https://horizon-testnet.stellar.org/transactions/a61c1dd4ab4bce85f7f4c126f36fe5cfbc791ace2652348aeec606cc144052ad — see testnet-proof.json. Ephemeral testnet-only accounts; no mainnet funds.

## Honest limitations

- Verification scans the most recent 50 payments to the destination
  (configurable `limit`); very old invoices may need paging.
- Splits are *planned* amounts + per-share SEP-7-able addresses, not an
  on-chain multi-payment transaction; sending each share is a separate
  wallet action. (A natural next step: one transaction with multiple
  payment operations, or a Soroban split contract.)
- No QR-code rendering yet (the SEP-7 URI string is the QR payload).
- The web page does shape checks only; use the CLI for checksum
  validation and Horizon verification.
- Amounts are XLM/issued-asset units; no fiat conversion or price oracle.

## Tests

```sh
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

20 offline tests: address checksum/typo detection, stroop parsing,
exact split remainders (including 1-stroop splits), SEP-7 round-trips,
asset-issuer rules, memo limits, overdue checks, Horizon verification
(paid/partial/overpaid/unpaid, installments, wrong memo/asset/destination,
failed transactions, live-shape memo resolution), and CLI end-to-end.

## License

MIT — see [`LICENSE`](LICENSE).
