#!/usr/bin/env python3
"""Encode and recover the Y7XNULOG1 lossless XNU early-boot evidence frame.

The frame reuses the error-correcting transport that was already proven on
TB321FU hardware for live-FDT recovery from a noisy console-ramoops-0:
16 CRC32-protected 64-byte header copies, Cyclic 3-RS(255,199), and
Golay[24,12,8] interleaving with soft-decision MAP on the host.

This module is host-only: it never accesses a device and never repairs or
upgrades evidence that fails its CRC32 / SHA-256 checks.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import struct
import sys
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "scripts"))
import fdt_dump as fdt  # noqa: E402

MAGIC = b"Y7XNULG1"
END_MAGIC = b"Y7XNUEND"
HEADER_BYTES = 64
HEADER_COPIES = 16
FOOTER_COPIES = 16
RS_N = 255
RS_K = 199
RS_PARITY = RS_N - RS_K
GROUP_BYTES = RS_N * 6
GROUPS = 3
VERSION = 3
PAYLOAD_BYTES = 64
FRAME_BYTES = HEADER_COPIES * HEADER_BYTES + GROUPS * GROUP_BYTES + FOOTER_COPIES * 8
HEADER_STRUCT = struct.Struct("<8sIIHBBQ32sI")
STAGE_ORDER = ("entry", "mmupre", "postvm", "kprint", "armini", "bsdini", "vfsini", "srcsto")
BANNER = b"TB321FU-XNU-BOOT"


def _gf_tables() -> tuple[list[int], list[int], list[int]]:
    exp = [0] * 512
    log = [0] * 256
    x = 1
    for i in range(255):
        exp[i] = x
        log[x] = i
        x <<= 1
        if x & 0x100:
            x ^= 0x11D
    for i in range(255, 512):
        exp[i] = exp[i - 255]
    gen = [0] * (RS_PARITY + 1)
    gen[0] = 1
    for i in range(RS_PARITY):
        root = exp[i]
        for j in range(i + 1, 0, -1):
            if gen[j - 1] and root:
                gen[j] ^= exp[log[gen[j - 1]] + log[root]]
    return exp, log, gen


_GF_EXP, _GF_LOG, _GF_GEN = _gf_tables()
_GOLAY_ROWS = (
    0x8EB, 0x93E, 0xA97, 0xDC6, 0x367, 0x6CD,
    0xD99, 0x3DA, 0x7B4, 0xF68, 0x63B, 0xC75,
)


def golay24_encode(msg12: int) -> int:
    parity = 0
    for bit in range(12):
        if (msg12 >> bit) & 1:
            parity ^= _GOLAY_ROWS[bit]
    return (msg12 & 0xFFF) | (parity << 12)


def rs_encode_block(msg: bytes) -> bytes:
    if len(msg) != RS_K:
        raise ValueError(f"RS message must be {RS_K} bytes")
    rem = [0] * RS_PARITY
    out = bytearray(msg)
    for i in range(RS_K):
        fb = msg[i] ^ rem[0]
        for j in range(RS_PARITY - 1):
            rem[j] = rem[j + 1]
        rem[RS_PARITY - 1] = 0
        if fb:
            lfb = _GF_LOG[fb]
            for j in range(RS_PARITY):
                g = _GF_GEN[j + 1]
                if g:
                    rem[j] ^= _GF_EXP[lfb + _GF_LOG[g]]
    out.extend(rem)
    return bytes(out)


def build_payload(stage: str, sequence: int) -> bytes:
    if stage not in STAGE_ORDER:
        raise ValueError(f"unknown stage: {stage}")
    if not 1 <= sequence <= len(STAGE_ORDER):
        raise ValueError(f"invalid sequence: {sequence}")
    head = MAGIC + stage.encode("ascii").ljust(6, b" ") + f"{sequence:02d}".encode("ascii") + BANNER
    if len(head) != 32:
        raise AssertionError("payload prefix must be 32 bytes")
    return head + hashlib.sha256(head).digest()


def build_header(payload: bytes) -> bytes:
    hdr = HEADER_STRUCT.pack(
        MAGIC,
        len(payload),
        len(payload) * GROUPS,
        3 * GROUPS,
        RS_K,
        VERSION,
        0,
        hashlib.sha256(payload).digest(),
        0,
    )
    return hdr[:60] + struct.pack("<I", zlib.crc32(hdr[:60]) & 0xFFFFFFFF)


def _encode_group(payload: bytes) -> bytes:
    msg = bytearray(RS_K)
    msg[: len(payload)] = payload
    block = rs_encode_block(bytes(msg))
    out = bytearray()
    for i in range(RS_N):
        a, b, c = block[i], block[i], block[i]
        m0 = a | ((b & 0x0F) << 8)
        m1 = ((b >> 4) & 0x0F) | (c << 4)
        g0, g1 = golay24_encode(m0), golay24_encode(m1)
        out.extend((g0 & 0xFF, (g0 >> 8) & 0xFF, (g0 >> 16) & 0xFF,
                    g1 & 0xFF, (g1 >> 8) & 0xFF, (g1 >> 16) & 0xFF))
    assert len(out) == GROUP_BYTES
    return bytes(out)


def encode_frame(stage: str, sequence: int) -> bytes:
    payload = build_payload(stage, sequence)
    header = build_header(payload)
    group = _encode_group(payload)
    out = bytearray()
    out.extend(header * HEADER_COPIES)
    out.extend(group * GROUPS)
    out.extend(END_MAGIC * FOOTER_COPIES)
    assert len(out) == FRAME_BYTES
    return bytes(out)


def _majority_header_at(raw: bytes, pos: int) -> tuple[bytes, dict] | None:
    """Reconstruct a 64-byte header from 16 aligned copies by bitwise majority."""
    copies = [raw[pos + i * HEADER_BYTES: pos + (i + 1) * HEADER_BYTES]
              for i in range(HEADER_COPIES)
              if pos + (i + 1) * HEADER_BYTES <= len(raw)]
    if len(copies) < 8:
        return None
    merged = bytearray(HEADER_BYTES)
    for b in range(HEADER_BYTES):
        bits = 0
        for k in range(8):
            if sum((c[b] >> k) & 1 for c in copies) > len(copies) // 2:
                bits |= 1 << k
        merged[b] = bits
    if (zlib.crc32(merged[:60]) & 0xFFFFFFFF) != struct.unpack_from("<I", merged, 60)[0]:
        return None
    magic, raw_len, comp_len, block_count, param, version, cntfrq, digest, _ = (
        HEADER_STRUCT.unpack(merged)
    )
    if magic != MAGIC or version != VERSION or block_count != 3 * GROUPS or param != RS_K:
        return None
    if raw_len != PAYLOAD_BYTES or comp_len != PAYLOAD_BYTES * GROUPS or cntfrq != 0:
        return None
    return bytes(merged), {"sha256": digest, "copies": len(copies)}


def _approx_magic_positions(raw: bytes, magic: bytes, min_match: int = 5) -> list[int]:
    """Positions whose bytes match a magic marker in at least min_match places.

    The ramoops console stream is byte-addressed: an appended frame can begin at
    ANY offset, not on a 64-byte boundary, and channel noise can corrupt any
    single copy of the marker.  Requiring an exact or aligned match would miss
    real frames, so approximate matches seed the candidate offsets.
    """
    positions: list[int] = []
    span = len(magic)
    last = len(raw) - span
    for i in range(last + 1):
        # Cheap prefilter: a candidate must match at least one of the first two
        # bytes, otherwise the O(8) comparison is skipped.
        if raw[i] != magic[0] and (i + 1 <= last and raw[i + 1] != magic[1]):
            continue
        matched = 0
        for j in range(span):
            if raw[i + j] == magic[j]:
                matched += 1
        if matched >= min_match:
            positions.append(i)
    return positions


def _header_positions(raw: bytes) -> list[int]:
    """Candidate frame starts (arbitrary byte alignment) for a 16-copy header.

    Every observed header-marker hit may be copy k (0..15) of a frame whose
    first copy starts k*64 bytes earlier.  Footer hits anchor the frame tail in
    case every header marker copy is too damaged to match the prefilter.
    """
    data_bytes = HEADER_COPIES * HEADER_BYTES + GROUPS * GROUP_BYTES
    candidates: set[int] = set()
    for hit in _approx_magic_positions(raw, MAGIC):
        for k in range(HEADER_COPIES):
            start = hit - k * HEADER_BYTES
            if start >= 0:
                candidates.add(start)
    for hit in _approx_magic_positions(raw, END_MAGIC):
        for f in range(FOOTER_COPIES):
            start = hit - data_bytes - f * 8
            if start >= 0:
                candidates.add(start)
    return sorted(candidates)


def _decode_payload_at(raw: bytes, pos: int, meta: dict) -> tuple[bytes, int, int] | None:
    data_base = pos + HEADER_COPIES * HEADER_BYTES
    if data_base + GROUPS * GROUP_BYTES > len(raw):
        return None
    candidates: list[bytes] = []
    rs_errors = 0
    for g in range(GROUPS):
        try:
            messages, _bit_fixes, _golay_eras, rs_errs, _fallbacks = fdt._decode_v2_group(
                raw, data_base + g * GROUP_BYTES, RS_PARITY, asymmetric_map=True
            )
            rs_errors += rs_errs
            candidates.extend(messages[r][:PAYLOAD_BYTES] for r in range(3))
        except Exception:
            continue
    for candidate in candidates:
        if hashlib.sha256(candidate).digest() == meta["sha256"]:
            return candidate, len(candidates), rs_errors
    return None


def recover_frame(raw: bytes) -> dict:
    """Recover exactly one verified Y7XNULOG1 frame; never error-correct into PASS."""
    result = {
        "frame_valid": False,
        "stage": None,
        "sequence": None,
        "verdict": "frame_absent",
        "header_offset": None,
        "rs_errors": None,
        "sha256": None,
    }
    positions = _header_positions(raw)
    if not positions:
        return result
    header_ok = False
    for pos in positions:
        majority = _majority_header_at(raw, pos)
        if majority is None:
            continue
        header_ok = True
        _header, meta = majority
        decoded = _decode_payload_at(raw, pos, meta)
        if decoded is None:
            continue
        payload, views, rs_errors = decoded
        magic, stage_raw, seq_raw = struct.unpack_from(">8s6s2s", payload, 0)
        banner = payload[16:32]
        stage = stage_raw.decode("ascii", errors="replace").rstrip()
        try:
            sequence = int(seq_raw.decode("ascii"))
        except (UnicodeDecodeError, ValueError):
            sequence = 0
        if (magic != MAGIC or banner != BANNER or stage not in STAGE_ORDER
                or not 1 <= sequence <= len(STAGE_ORDER)
                or STAGE_ORDER[sequence - 1] != stage):
            result["verdict"] = "payload_semantic_invalid"
            return result
        return {
            "frame_valid": True,
            "stage": stage,
            "sequence": sequence,
            "verdict": "marker_valid",
            "header_offset": pos,
            "header_copies": meta["copies"],
            "decode_views": views,
            "rs_errors": rs_errors,
            "payload_sha256": hashlib.sha256(payload).hexdigest(),
        }
    result["verdict"] = "rs_decode_fail" if header_ok else "header_crc_fail"
    return result


def recover_frames(raw: bytes) -> dict:
    """Recover every verified Y7XNULOG1 frame from one noisy pstore dump.

    ``recover_frame`` returns the first valid frame so S4 could rely on one
    stage marker.  S5 needs to prove multiple sequential stages (armini 05 and
    bsdini 06, plus earlier ones) from the same console-ramoops-0 stream, so
    this helper repeatedly locates a frame, removes its exact byte span from a
    working copy and scans again.  Each frame is still verified only by the
    original CRC32/SHA-256/semantic checks; a damaged frame is never turned
    into a PASS, and ``canonical_payload`` additionally requires the decoded
    payload to equal ``build_payload(stage, sequence)`` byte for byte.
    """
    frames: list[dict] = []
    work = bytearray(raw)
    for _ in range(16):
        res = recover_frame(bytes(work))
        if not res.get("frame_valid") or res.get("header_offset") is None:
            break
        canonical_sha = hashlib.sha256(
            build_payload(res["stage"], res["sequence"])
        ).hexdigest()
        frame = dict(res)
        frame["canonical_payload"] = res.get("payload_sha256") == canonical_sha
        frames.append(frame)
        start = int(res["header_offset"])
        end = min(len(work), start + FRAME_BYTES)
        work[start:end] = b"\x00" * (end - start)
    stages: dict[str, dict] = {}
    for frame in frames:
        if not frame.get("canonical_payload"):
            continue
        current = stages.get(frame["stage"])
        if current is None or frame["sequence"] > current["sequence"]:
            stages[frame["stage"]] = frame
    return {
        "frame_valid": bool(frames),
        "count": len(frames),
        "frames": frames,
        "stages": stages,
        "verdict": "frames_recovered" if frames else "frame_absent",
    }


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("raw_pstore", type=Path, help="raw console-ramoops-0 capture")
    parser.add_argument("--stage", help="emit a canonical frame for this stage instead of decoding")
    parser.add_argument("--sequence", type=int, default=4)
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args(argv)
    if args.stage:
        frame = encode_frame(args.stage, args.sequence)
        sys.stdout.buffer.write(frame)
        return 0
    result = recover_frame(args.raw_pstore.read_bytes())
    print(json.dumps(result, indent=2, sort_keys=True) if args.json else
          " ".join(f"{k}={v}" for k, v in result.items()))
    return 0 if result["frame_valid"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
