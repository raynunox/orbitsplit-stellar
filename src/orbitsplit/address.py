"""Stellar StrKey public-address validation (no secrets, ever).

A Stellar account id is a StrKey: 1 version byte (48 for account ids,
``G...``) + 32 payload bytes + 2-byte CRC16-XModem checksum (little
endian), base32-encoded (RFC 4648, no padding) into 56 characters.

This module only *validates / encodes public addresses*. It never
generates, accepts, or stores secret seeds or private keys.
"""
from __future__ import annotations

import base64
import binascii

ACCOUNT_VERSION_BYTE = 48  # 6 << 3 -> 'G' prefix
_ADDRESS_LEN = 56
_DECODED_LEN = 35  # 1 version + 32 payload + 2 checksum


def _crc16_xmodem(data: bytes) -> int:
    crc = 0
    for byte in data:
        crc ^= byte << 8
        for _ in range(8):
            crc = ((crc << 1) ^ 0x1021) & 0xFFFF if crc & 0x8000 else (crc << 1) & 0xFFFF
    return crc


def encode_public_address(payload: bytes) -> str:
    """Encode 32 public payload bytes as a ``G...`` address.

    Intended for tests/fixtures with known public bytes only. Encoding an
    address does not create a keypair: an address built from arbitrary
    bytes has no known secret, so never send real funds to one.
    """
    if len(payload) != 32:
        raise ValueError("payload must be exactly 32 bytes")
    body = bytes([ACCOUNT_VERSION_BYTE]) + payload
    checksum = _crc16_xmodem(body).to_bytes(2, "little")
    return base64.b32encode(body + checksum).decode("ascii").rstrip("=")


def validate_address(address: str) -> str:
    """Return ``address`` if it is a checksummed Stellar account id.

    Raises ValueError with a human-readable reason otherwise. This catches
    typos before a payment link is shared -- a payment to a mistyped but
    well-formed address on Stellar is irreversible.
    """
    if not isinstance(address, str):
        raise ValueError("address must be a string")
    address = address.strip()
    if len(address) != _ADDRESS_LEN:
        raise ValueError(f"address must be {_ADDRESS_LEN} characters, got {len(address)}")
    if not address.startswith("G"):
        raise ValueError("account address must start with 'G'")
    try:
        # 56 base32 chars need no padding to decode to 35 bytes.
        decoded = base64.b32decode(address)
    except (binascii.Error, ValueError) as exc:
        raise ValueError("address is not valid base32 (A-Z, 2-7)") from exc
    if len(decoded) != _DECODED_LEN:
        raise ValueError("decoded address has wrong length")
    if decoded[0] != ACCOUNT_VERSION_BYTE:
        raise ValueError("address version byte is not an account id")
    expected = _crc16_xmodem(decoded[:-2]).to_bytes(2, "little")
    if decoded[-2:] != expected:
        raise ValueError("address checksum mismatch (possible typo)")
    return address


def is_valid_address(address: object) -> bool:
    try:
        validate_address(address)  # type: ignore[arg-type]
    except (ValueError, TypeError):
        return False
    return True
