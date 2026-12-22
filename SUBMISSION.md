# Stellar Hacks: Full Orbit — Submission Draft

> Status: **draft, not submitted.** Registration, public-repo publishing,
> testnet transaction, and DoraHacks submission are owner actions.
> Deadline: 2026-12-29 20:00 UTC. Official page:
> https://dorahacks.io/hackathon/stellar-hacks-full-orbit/detail

## Project name

OrbitSplit

## Tagline

Payment-link invoices for Stellar freelancers and creators — with exact
split payouts and ledger-verified proof of payment. No keys, no custody.

## Description (paste-ready)

OrbitSplit helps freelancers, creators, and small sellers get paid on
Stellar without the usual failure modes: a mistyped address, a forgotten
memo, split percentages that don't add up, or a payer's screenshot as
"proof".

It does three things:

1. **Create a payment-link invoice.** Enter a public Stellar address,
   amount, asset (XLM or an issued asset such as a stablecoin), and an
   invoice ID. OrbitSplit validates the address checksum (StrKey
   CRC16 — typos are caught before the link is shared), embeds the
   invoice ID as the transaction memo (`INV:<id>`), and produces a
   standard SEP-7 `web+stellar:pay` URI the payer opens and signs in
   their own wallet.
2. **Split the incoming amount exactly.** Define shares such as
   creator 70% / tax reserve 10% / savings 20%. All math is integer
   stroops with largest-remainder distribution, so the parts always sum
   exactly to the whole — no float drift, no missing stroops.
3. **Verify payment from the ledger.** OrbitSplit queries Horizon
   (testnet by default, read-only) and matches successful payments by
   destination, asset, and invoice memo — summing installments — then
   reports paid, partial (with shortfall), overpaid (with excess), or
   unpaid, with the matching transaction hashes.

OrbitSplit never generates, accepts, or stores secret keys. Link
creation needs only a public address, payment signing stays in the
payer's wallet, and verification is read-only. The core is
dependency-free Python (stdlib only) with a CLI, a one-command offline
demo, a single-file web link builder, and 20 offline unit tests using
mock Horizon responses, so judges can clone and run everything in
seconds with no installs and no network.

## Tech

- Python 3.10+ standard library only (zero dependencies)
- Stellar SEP-7 payment URIs (`web+stellar:pay`)
- Stellar Horizon API (testnet default; read-only GETs)
- StrKey/CRC16-XModem address validation; integer-stroop money math
- Single-file HTML/JS web demo (`web/index.html`), no build step
- `unittest` suite with injectable mock Horizon transport

## How to run (for judges)

```sh
./run_demo.sh                                        # offline demo, no installs
PYTHONPATH=src python3 -m unittest discover -s tests -v
```

## Demo steps (2 minutes)

1. `./run_demo.sh` — creates invoice `DEMO-001` for 25 XLM, prints the
   SEP-7 link, splits it 70/10/20 (17.5 / 2.5 / 5 XLM), and verifies
   `PAID` against a mock Horizon response (an unrelated payment in the
   fixture is correctly ignored).
2. Create your own link:
   `PYTHONPATH=src python3 -m orbitsplit create --to G... --amount 12.5 --invoice-id JOB-7`
   then parse it back with `parse-uri`. Try a one-character typo in the
   address — checksum validation rejects it.
3. Split an awkward total (e.g. `--total 0.0000100` in thirds) and check
   the stroop sum equals the total exactly.
4. Optional live testnet: fund your own testnet address via Friendbot,
   pay an invoice memo from a second testnet account in your wallet or
   Stellar Lab, then run
   `python3 -m orbitsplit verify --to G... --amount <amt> --invoice-id <id> --live`.

## What is mocked / unfinished (honest list)

- The bundled demo and tests use mock Horizon responses; the live
  `--live` path is implemented (including fetching memos from
  `/transactions/{hash}`) but the recorded testnet transaction proof
  below is pending the owner's own testnet payment.
- Splits are planned per-share amounts, not a single on-chain
  multi-payment transaction or Soroban contract (listed as next step).
- No QR rendering yet (SEP-7 URI is the QR payload); web page does
  shape checks only, CLI does full validation/verification.

## Links / proof (fill in before submitting)

- Public repo: _TODO (owner publishes; must be public GitHub/GitLab/Bitbucket)_
- Live demo: _optional — `web/index.html` can be hosted as a static page_
- Testnet transaction hash(es): `a61c1dd4ab4bce85f7f4c126f36fe5cfbc791ace2652348aeec606cc144052ad` (25 test XLM, memo INV:JOB-7, ledger 6375258)
- Demo video: _optional per hackathon rules_

## Why it fits the judging criteria

- **Working product (30):** one-command demo, CLI + web UI, 20 passing
  offline tests, zero-install run.
- **Innovation (25):** combines SEP-7 links, checksum typo protection,
  exact stroop splits, and memo-based Horizon verification into one
  no-custody invoicing flow; honest mock/live separation.
- **Market fit (25):** freelancers/creators/sellers — including
  Indonesia's large creator economy — already split income into
  tax/savings/team shares and need proof beyond screenshots.
- **Code quality (20):** small typed modules, injectable transport,
  documented security model, MIT license.
