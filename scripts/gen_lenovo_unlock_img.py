#!/usr/bin/env python3
"""Generate Lenovo ZUI / ZUX bootloader unlock image (`sn.img`) locally."""

import argparse
import base64
import pathlib
import re
import sys

# Constants mirrored from MlgmXyysd/lenovoubl (static client-side logic).
ZUI_OFFSETS = (16, 576, 2048, 4096)
ZUI_HEADERS_B64 = "QU5EUk9JRCEKAAAAAIAAEAAAAAAAAAARAAAAAAAA8BAAAQAQAAgAAA=="
ZUI_CONTENT_B64 = "6r3GZB6a41IwAADzLHLILPET1TE="
ZUI_SIGDATA_B64 = (
    "MIIFBgIBATCCA+EwggLJoAMCAQICCQCiAISzMuYMgDANBgkqhkiG9w0BAQsFADCBhjELMAkG"
    "A1UEBhMCQ04xCzAJBgNVBAgMAkJKMRUwEwYDVQQHDAxCZWlqaW5nIFZpZXcxDzANBgNVBAoM"
    "BkxFTk9WTzEPMA0GA1UECwwGTW9iaWxlMQ8wDQYDVQQDDAZMRU5PVk8xIDAeBgkqhkiG9w0B"
    "CQEWEWxlbm92b0BsZW5vdm8uY29tMB4XDTE4MDEwNTA3MjEzM1oXDTQ1MDUyMzA3MjEzM1ow"
    "gYYxCzAJBgNVBAYTAkNOMQswCQYDVQQIDAJCSjEVMBMGA1UEBwwMQmVpamluZyBWaWV3MQ8w"
    "DQYDVQQKDAZMRU5PVk8xDzANBgNVBAsMBk1vYmlsZTEPMA0GA1UEAwwGTEVOT1ZPMSAwHgYJ"
    "KoZIhvcNAQkBFhFsZW5vdm9AbGVub3ZvLmNvbTCCASIwDQYJKoZIhvcNAQEBBQADggEPADCC"
    "AQoCggEBAOFGyTPBefCQCBb5hrU3r8O9XofI6XoP7Rj5rJeD9eVikRjShvSAVIaKZWsxZXEf"
    "RgNndL70pM9L24qdpbWvOKfN4lUSbkpHdOw7ldaRjznB5I32zgRnzMrgKsM6MR9ePC+tx8lr"
    "C5BbJnMtr2ocuMY+xO5A2QlhUg2gujhksdFvX8mUf0yUS2SScEfO32tN8YU27oJUi9RQ6/eV"
    "CVMJ3HvEo9T/CV51Nqzdo7Ehd9bWndbE6A+TSicN4/QxNi7DjwC2qjPgp6m4+peNTqxwBMqk"
    "b8Q5ll2TgeglrmYA4M+kRlWsPhchR/BFTnUEOf/naM+xs90TzjN/RGs92YvuutkCAwEAAaNQ"
    "ME4wHQYDVR0OBBYEFHjfVJF3GxRNUk/7NLyabPMhwVrfMB8GA1UdIwQYMBaAFHjfVJF3GxRN"
    "Uk/7NLyabPMhwVrfMAwGA1UdEwQFMAMBAf8wDQYJKoZIhvcNAQELBQADggEBANpz4bY3CQ3w"
    "9tIFl+/1VenrgLVD++sRAQxz2wIXRGAjmmOQzvTgJYXHNwywHHwC/QOqXp08ZFbrAhi6dbL0"
    "xyIVkvAeE/+Ji78IZrupfYccw6xNuUI1flJVfxDWDofp0YluQ45rme6VZRlRYxvqEvozAvNa"
    "pfiLleFMEW68orWDxW3ahAK6aop9Y5DarmeZeNHBvN1l2kecdfGjrZIrcA7dFYFS4pfKUjRW"
    "p7QIdju55C0fFIhg2gBZU6cWUSjy12pHyor6E6QcrH8W49fBLI/IgvUGqvNk77xqrStw9n2j"
    "byKBLu3Q7l7aOwlxTTrCfZfYioToRiAfry+w7X1fXIUwCwYJKoZIhvcNAQELMAsTBS9ib290"
    "AgIQAASCAQCB1hNRsL2Ocko2KTvJd0/IhdPXTqYf1mErWUwIcl2uvkKxi42xcxUUgH/67yIw"
    "77l4hmrxAFqdQD9sKtC7VmY8yvl2l0rU4hSwa0rbYT/ij39Ww+cANh19Qohpx16QQbc2OsvA"
    "oz+/IBL/ftqt+9C3wZJHM5tr/BN5AMS1ebPf5Xtg8RgAcMU1iBVR5psGWsaaBKDmkGHqtiRB"
    "TGeWqJzSp6NV85CB9aH/EJR9CPzVMOApCHc3Ek3Gj+n+X+j64bxSphdob1R0Rnn2q2Dud1A6"
    "JlG5t6tX0iP5exHdJMLfLC8mDkKfCkVkZjeVFnX/75i3LdkR0dLuHAHYXzDD+8Uo"
)

ZUX_OFFSETS = (64, 20, 36, 100)
ZUX_HEADERS_B64 = "MWEyYmxlbm92bzNjNGQ1ZQ=="
ZUX_CONTENT_B64 = "AQAAAAABAAAgAAAAAQAAAA=="
ZUX_SIGDATA_B64 = (
    "Sc07NLYUG9uwSNYyg/pRiVerEg9mxUKPT2DYN/8z07IlhimZE1lfzCLdG65CMNaTQVQ2up4v"
    "boBsQ/vncieUYHnu4lVZJLBpz3dtFYqUFbptJ7s5fp0XgR1m0600pcr6iMux9t9hsek1B9ksz"
    "+j2usGOELNQDoxDC1uEe2I9QqRGgrSpoVqJE+sHI06EJrN8vOrjDR7ZmqCMsZ5NbB+1Gyq7+D"
    "KsKNHeWqGWoR695eJVieCYG9OYQ2X8ySgXs/VKyAdn5Ox92BEzHRnBXY5DjxJ8vsmBsMh4Ssm"
    "LsSSPupBq/fbCsEndt9oTnenacEVcjihN6b9TZ+quJW6AMeDsPQ=="
)


def _pad(buf: bytes, byte: bytes, target_len: int) -> bytes:
    if len(buf) >= target_len:
        return buf
    return buf + byte * (target_len - len(buf))


def _assemble(
    offsets: tuple[int, int, int, int],
    headers_b64: str,
    content_b64: str,
    sigdata_b64: str,
    serial_field: bytes,
) -> bytes:
    headers = _pad(base64.b64decode(headers_b64), b"\x00", offsets[1])
    content = _pad(base64.b64decode(content_b64), b"\x00", offsets[2] - offsets[1])
    serial_padded = _pad(serial_field, b"\x00", offsets[3] - offsets[2])
    sig = base64.b64decode(sigdata_b64)
    return headers + content + serial_padded + sig


def generate_unlock_zui(serial: str) -> bytes:
    if not re.fullmatch(r"[A-Za-z0-9]+", serial) or len(serial) > ZUI_OFFSETS[0]:
        raise ValueError("ZUI serial must be 1..16 alphanumeric characters")
    serial_bytes = _pad(_pad(serial.encode("ascii"), b"0", 8), b"\x00", ZUI_OFFSETS[0])
    return _assemble(ZUI_OFFSETS, ZUI_HEADERS_B64, ZUI_CONTENT_B64, ZUI_SIGDATA_B64, serial_bytes)


def generate_unlock_zux(serial: str) -> bytes:
    if not re.fullmatch(r"[A-Za-z0-9]+", serial) or len(serial) != ZUX_OFFSETS[0]:
        raise ValueError("ZUX serial must be exactly 64 alphanumeric/hex characters")
    return _assemble(
        ZUX_OFFSETS, ZUX_HEADERS_B64, ZUX_CONTENT_B64, ZUX_SIGDATA_B64, serial.encode("ascii")
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="Generate Lenovo ZUI/ZUX unlock image")
    parser.add_argument("--mode", choices=("zui", "zux"), required=True)
    parser.add_argument("--serial", required=True, help="ro.serialno (ZUI) or Part1+Part2 (ZUX)")
    parser.add_argument("--out", required=True, type=pathlib.Path)
    args = parser.parse_args()

    payload = (
        generate_unlock_zui(args.serial)
        if args.mode == "zui"
        else generate_unlock_zux(args.serial)
    )
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_bytes(payload)
    print(f"Wrote {len(payload)} bytes ({args.mode}) to {args.out}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
