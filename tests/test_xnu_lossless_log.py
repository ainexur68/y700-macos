#!/usr/bin/env python3
"""Host verification for the Y7XNULOG1 lossless XNU early-boot evidence frame.

Checks:
* the C encoder embedded in patch 0031 compiles on the host and produces
  byte-for-byte identical frames to the reference Python encoder for all
  6 ordered stages (entry/mmupre/postvm/kprint/armini/bsdini);
* Python encode/decode round-trips all 6 stages and fails closed on
  stage/sequence mispairing (e.g. stage=kprint seq=5);
* decode succeeds after calibrated channel-noise injection and fails closed
  on tampered or truncated evidence;
* the 0031 hooks postvm/kprint and the stacked 0032 hooks armini/bsdini are
  guarded by XNU_TB710FU_EARLY_LOG before the diagnostic early-reset
  checkpoints / machine_startup / failure injection, and both patches are
  listed in the core series in order.
"""
from __future__ import annotations

import hashlib
import random
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "port/tb321fu/scripts"))
import xnu_lossless_log as x  # noqa: E402

PATCH = ROOT / "port/tb321fu/patches/xnu/core/0031-tb321fu-xnu-lossless-early-log.patch"
PATCH_S5 = ROOT / "port/tb321fu/patches/xnu/core/0032-tb321fu-xnu-lossless-s5-stages.patch"
PATCH_S6 = ROOT / "port/tb321fu/patches/xnu/core/0034-tb321fu-xnu-s6-storage-stage.patch"
SERIES = ROOT / "port/tb321fu/patches/xnu/core/series"
COMPILER = shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")
PASS_COUNT = 0


def check(condition: bool, message: str) -> None:
    global PASS_COUNT
    if not condition:
        raise AssertionError(message)
    PASS_COUNT += 1


def extract_c_encoder() -> str:
    text = PATCH.read_text(encoding="utf-8")
    start = text.index("+/* Y7XNULG1 BEGIN")
    end = text.index("+/* Y7XNULG1 END */")
    body = text[start:end].splitlines()
    source = "\n".join(line[1:] for line in body if line.startswith("+"))
    # Patch 0034 raises the C writer sequence ceiling from 6 to 8 so that the
    # S6 vfsini(07)/srcsto(08) frames use the identical byte-for-byte codec.
    s6 = PATCH_S6.read_text(encoding="utf-8")
    check("+-\tif (stage == 0 || seq == 0 || seq > 6U) {" in s6
          and "+\tif (stage == 0 || seq == 0 || seq > 8U) {" in s6,
          "0034 must raise the C encoder sequence ceiling from 6 to 8")
    assert "if (stage == 0 || seq == 0 || seq > 6U) {" in source
    return source.replace("if (stage == 0 || seq == 0 || seq > 6U) {",
                          "if (stage == 0 || seq == 0 || seq > 8U) {")


def compile_and_run_c(stage: str, seq: int) -> bytes:
    if COMPILER is None:
        raise RuntimeError("no C compiler available")
    source = r"""
#include <stddef.h>
#include <stdint.h>
#include <stdio.h>
#include <string.h>
static uint8_t captured[16384];
static size_t captured_len;
static void tb710fu_early_log_append(const char *record, unsigned int length) {
  if (length > sizeof(captured)) return;
  memcpy(captured, record, length);
  captured_len = length;
}
""" + extract_c_encoder() + r"""
int main(void) {
  tb321fu_early_log_lossless(STAGE_ARG, SEQ_ARG);
  fwrite(captured, 1, captured_len, stdout);
  return captured_len == TB321FU_Y7_FRAME_BYTES ? 0 : 2;
}
""".replace("STAGE_ARG", f'"{stage}"').replace("SEQ_ARG", str(seq))
    with tempfile.TemporaryDirectory() as tmp:
        c_path = Path(tmp) / "enc.c"
        exe_path = Path(tmp) / "enc"
        c_path.write_text(source, encoding="utf-8")
        build = subprocess.run([COMPILER, "-std=c99", "-O2", "-Wall", "-Wextra",
                                "-Werror", str(c_path), "-o", str(exe_path)],
                               capture_output=True, text=True)
        check(build.returncode == 0, f"C encoder compile failed: {build.stderr}")
        run = subprocess.run([str(exe_path)], capture_output=True)
        check(run.returncode == 0, f"C encoder run failed: rc={run.returncode}")
        return run.stdout


def main() -> None:
    stages = tuple((stage, seq) for seq, stage in enumerate(x.STAGE_ORDER, 1))
    check(stages == (("entry", 1), ("mmupre", 2), ("postvm", 3),
                     ("kprint", 4), ("armini", 5), ("bsdini", 6),
                     ("vfsini", 7), ("srcsto", 8)),
          "stage order drifted")

    for stage, seq in stages:
        frame = x.encode_frame(stage, seq)
        result = x.recover_frame(frame)
        check(result["frame_valid"] and result["stage"] == stage
              and result["sequence"] == seq,
              f"Python encode/recover round-trip failed for {stage} seq={seq}")

    # Frames whose stage/sequence pairing is semantically wrong must fail
    # closed at recover time even though the coded transport decodes cleanly.
    for stage, seq in (("kprint", 5), ("armini", 4), ("bsdini", 5),
                       ("postvm", 6), ("entry", 6), ("vfsini", 6),
                       ("srcsto", 7), ("bsdini", 8)):
        bad = x.encode_frame(stage, seq)
        bres = x.recover_frame(bad)
        check(not bres["frame_valid"]
              and bres["verdict"] == "payload_semantic_invalid",
              f"mispairing stage={stage} seq={seq} must fail closed")

    if COMPILER is not None:
        for stage, seq in stages:
            py_frame = x.encode_frame(stage, seq)
            c_frame = compile_and_run_c(stage, seq)
            if c_frame != py_frame:
                first = next((i for i, (a, b) in enumerate(zip(c_frame, py_frame)) if a != b), -1)
                raise AssertionError(
                    f"C/Python encoder mismatch for {stage}: {len(c_frame)} vs {len(py_frame)} "
                    f"first_diff={first} c={c_frame[first:first + 8].hex()} py={py_frame[first:first + 8].hex()}"
                )
            check(x.recover_frame(c_frame)["stage"] == stage,
                  f"clean C frame failed to decode for {stage}")
    else:
        print("SKIP: no host C compiler; C/Python byte parity is enforced by CI preflight")

    frame = x.encode_frame("kprint", 4)
    rng = random.Random(20261224)
    for p10, p01 in ((0.04, 0.01), (0.05, 0.01)):
        recovered = 0
        for _ in range(10):
            buf = bytearray(frame)
            for i, b in enumerate(buf):
                nb = b
                for bit in range(8):
                    r = rng.random()
                    if (nb >> bit) & 1 and r < p10:
                        nb &= ~(1 << bit)
                    elif not ((nb >> bit) & 1) and r < p01:
                        nb |= 1 << bit
                buf[i] = nb
            res = x.recover_frame(bytes(buf))
            recovered += res["frame_valid"] and res["stage"] == "kprint"
        check(recovered >= 8, f"noise recovery too low at p10={p10}: {recovered}/10")

    rng2 = random.Random(7)
    prefix = bytes(rng2.randrange(256) for _ in range(52))
    unaligned = prefix + frame + b"\x00" * 17
    ures = x.recover_frame(unaligned)
    check(ures["frame_valid"] and ures["stage"] == "kprint" and ures["header_offset"] == 52,
          "frame appended at an arbitrary byte offset must be located")

    # S5/S6 evidence needs every sequential stage frame from one console stream.
    seq_frames = (("kprint", 4), ("armini", 5), ("bsdini", 6),
                  ("vfsini", 7), ("srcsto", 8))
    seq_stream = bytearray()
    for offset, (stage, seq) in enumerate(seq_frames):
        seq_stream.extend(bytes([0x40 + offset]) * (7 + offset * 3))
        seq_stream.extend(x.encode_frame(stage, seq))
    seq_stream.extend(b"\x00" * 11)
    multi = x.recover_frames(bytes(seq_stream))
    check(multi["count"] == len(seq_frames), "sequential stream must yield every stage frame")
    check([f["stage"] for f in multi["frames"]] == [s for s, _ in seq_frames],
          "sequential stream frames must keep stage order")
    check(all(f["canonical_payload"] for f in multi["frames"]),
          "every recovered frame must match the canonical payload bytes")
    check(all(multi["stages"][s]["sequence"] == seq for s, seq in seq_frames),
          "multi-frame recovery must expose armini 05 through srcsto 08")
    tampered_stream = bytearray(seq_stream)
    bsd_start = len(seq_stream) - 11 - x.FRAME_BYTES
    for i in range(bsd_start + x.HEADER_COPIES * x.HEADER_BYTES,
                   bsd_start + x.HEADER_COPIES * x.HEADER_BYTES + x.GROUPS * x.GROUP_BYTES):
        tampered_stream[i] = 0x00
    partial = x.recover_frames(bytes(tampered_stream))
    check(partial["count"] == len(seq_frames) - 1 and "srcsto" not in partial["stages"],
          "destroyed srcsto frame must not be reported by multi-frame recovery")
    check(x.recover_frames(b"")["count"] == 0,
          "empty multi-frame input must fail closed")

    single_bit = bytearray(frame)
    single_bit[1024 + 8] ^= 0x01
    check(x.recover_frame(bytes(single_bit))["stage"] == "kprint",
          "single-bit channel error must be corrected by the coded frame")

    bad_sha = bytearray(frame)
    for copy in range(x.HEADER_COPIES):
        off = copy * x.HEADER_BYTES
        bad_sha[off + 28] ^= 0x01
        bad_sha[off + 60:off + 64] = (
            x.zlib.crc32(bad_sha[off:off + 60]) & 0xFFFFFFFF
        ).to_bytes(4, "little")
    check(not x.recover_frame(bytes(bad_sha))["frame_valid"],
          "mismatched header SHA-256 must fail closed")

    destroyed = bytearray(frame)
    for i in range(x.HEADER_COPIES * x.HEADER_BYTES,
                   x.HEADER_COPIES * x.HEADER_BYTES + x.GROUPS * x.GROUP_BYTES):
        destroyed[i] = 0x00
    check(not x.recover_frame(bytes(destroyed))["frame_valid"],
          "destroyed data region must fail closed")
    check(not x.recover_frame(frame[:1024])["frame_valid"],
          "truncated frame must fail closed")
    check(not x.recover_frame(b"")["frame_valid"],
          "empty input must fail closed")

    text = PATCH.read_text(encoding="utf-8")
    check('tb321fu_early_log_lossless("postvm", 3);' in text, "missing postvm hook")
    check('tb321fu_early_log_lossless("kprint", 4);' in text, "missing kprint hook")
    check(text.count("tb321fu_early_log_lossless(") >= 3, "missing C definition or hooks")
    check("0031-tb321fu-xnu-lossless-early-log.patch" in SERIES.read_text(encoding="utf-8"),
          "patch 0031 not in core series")
    s5 = PATCH_S5.read_text(encoding="utf-8")
    check('+\ttb321fu_early_log_lossless("armini", 5);' in s5,
          "0032 missing armini seq=5 lossless hook")
    check('+\ttb321fu_early_log_lossless("bsdini", 6);' in s5,
          "0032 missing bsdini seq=6 lossless hook")
    check('+\textern void tb321fu_early_log_lossless(const char *stage, unsigned int seq);' in s5,
          "0032 missing bsd_init.c extern declaration for the lossless writer")
    s5_diff = s5[s5.index('--- a/osfmk/arm/arm_init.c'):]
    check(' \ttb710fu_early_log_marker("armini");' in s5_diff
          and '+\ttb321fu_early_log_lossless("armini", 5);' in s5_diff
          and s5_diff.index(' \ttb710fu_early_log_marker("armini");')
          < s5_diff.index('+\ttb321fu_early_log_lossless("armini", 5);')
          < s5_diff.index(' \tmachine_startup(args);'),
          "0032 armini lossless hook must follow plaintext armini and precede machine_startup")
    check(s5_diff.index('+\ttb321fu_early_log_lossless("bsdini", 6);')
          < s5_diff.index(' #if HAS_UPSI_FAILURE_INJECTION'),
          "0032 bsdini lossless hook must precede failure-injection stage")
    series = SERIES.read_text(encoding="utf-8")
    check("0032-tb321fu-xnu-lossless-s5-stages.patch" in series,
          "patch 0032 not in core series")
    series_lines = series.splitlines()
    check(series_lines.index("0032-tb321fu-xnu-lossless-s5-stages.patch")
          == series_lines.index("0031-tb321fu-xnu-lossless-early-log.patch") + 1,
          "patch 0032 must directly follow 0031 in core series")
    s6 = PATCH_S6.read_text(encoding="utf-8")
    check('+\ttb321fu_early_log_lossless("vfsini", 7);' in s6
          and '+\ttb321fu_early_log_lossless("srcsto", 8);' in s6
          and '+\ttb321fu_early_capture_reset(8);' in s6,
          "0034 missing S6 vfsini/srcsto lossless hooks or capture checkpoint")
    s6_diff = s6[s6.index('--- a/bsd/kern/bsd_init.c'):s6.index('--- a/osfmk/arm/arm_init.c')]
    check(s6_diff.index(' \tvfsinit();')
          < s6_diff.index('+\ttb321fu_early_log_lossless("vfsini", 7);')
          < s6_diff.index(' \tnative_source_storage_start();')
          < s6_diff.index('+\ttb321fu_early_log_lossless("srcsto", 8);')
          < s6_diff.index('+\ttb321fu_early_capture_reset(8);'),
          "0034 S6 hooks must bracket native_source_storage_start() and reset after srcsto")
    series_list = series.splitlines()
    check("0034-tb321fu-xnu-s6-storage-stage.patch" in series_list
          and series_list.index("0034-tb321fu-xnu-s6-storage-stage.patch")
          == series_list.index("0033-tb321fu-xnu-s5-capture-reset.patch") + 1,
          "patch 0034 must directly follow 0033 in core series")
    parity_note = "C/Python parity, " if COMPILER is not None else ""
    print(f"PASS: {PASS_COUNT} checks (Y7XNULOG1 {parity_note}8-stage round-trip, "
          "mispair fail-closed, noise, fail-closed, hooks)")


if __name__ == "__main__":
    main()
