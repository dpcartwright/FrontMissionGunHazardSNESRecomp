#!/usr/bin/env python3
"""ROM intake: verify the owner's Front Mission: Gun Hazard (J) dump, apply the Aeon Genesis
English patch (v1.01, 2004-08-13), and write the bare (headerless) images the port builds from.

  rom_intake.py <gunhazard.smc|.sfc> <ghazard.ips> [--out vanilla]

Writes:
  <out>/gh-j.sfc       bare JP image (the [!] dump, 3 MiB, 24 Mbit HiROM)
  <out>/gh-agtp.sfc    bare JP image + AGTP v1.01 patch  <- the proposed target (ADR 0001)
The IPS was authored against a HEADERED image (its readme: "make sure your ROM HAS A HEADER",
3,146,240 bytes), so it is applied to header + bare image and the header is stripped after.
Inputs are untrusted data: parsed with plain byte operations only. Every pinned digest is
checked; any mismatch is a hard stop. The JP SHA-256 and the patched image's digests are not
pinned yet: the first intake prints them for external.pins.
"""
import hashlib
import os
import sys

# Bare-image identity. SHA-1 and MD5 are TASVideos' game-version hashes for
# "Front Mission - Gun Hazard (J) [!].smc" (https://tasvideos.org/1788G); BizHawk hashes the
# headerless image, and the TAS 3180M header carries the same SHA-1.
BARE_JP = dict(size=3145728, sha1="65da5aea2b08ef8a540a86710d9f97a590184848",
               md5="2fe3c9af984bd684e1fe681d2901587e")
# ghazard.ips from fmgh-englishpatch.zip (aeongenesis.net/download/fmgh, fetched 2026-12-23).
IPS_SHA256 = "5ac1c3885e9d7344e35e5fc85e0527157fe25c6859728be794f5e89195b60bd2"
BARE_JP["sha256"] = "62f092a58750856189e05f1ae78a1796b8944acbf5f23fba61e87f73586795d2"
# The patch leaves the internal checksum at the JP value. Intake recomputes it (as the owner's
# pre-patched ROM-set copy "(Japan) [T-En by Aeon Genesis v1.01]" does): the result is
# byte-identical to that copy. Recorded at first intake 2026-12-23.
BARE_AGTP_SHA256 = "629ceb8b61902098d438482aedbc850194f8eff474cc4a34930821e486b4070a"
BARE_AGTP_SHA1 = "765e5367f081ca24bcdc6884f8ca39e3880e2b75"


def fix_checksum(img: bytearray) -> int:
    """SNES internal checksum: the header declares 4 MiB, so the 3 MiB image is summed as
    2 MiB + the last 1 MiB twice, with $FFDC-$FFDF taken as FFFF 0000."""
    img[0xFFDC:0xFFE0] = b"\xff\xff\x00\x00"
    s = (sum(img[:0x200000]) + 2 * sum(img[0x200000:0x300000])) & 0xFFFF
    img[0xFFDC:0xFFE0] = (s ^ 0xFFFF).to_bytes(2, "little") + s.to_bytes(2, "little")
    return s


def apply_ips(img: bytearray, ips: bytes) -> int:
    if ips[:5] != b"PATCH":
        raise ValueError("not an IPS patch")
    p, n = 5, 0
    while True:
        if ips[p:p + 3] == b"EOF":
            p += 3
            break
        off = int.from_bytes(ips[p:p + 3], "big")
        size = int.from_bytes(ips[p + 3:p + 5], "big")
        p += 5
        if size:
            data = ips[p:p + size]
            p += size
        else:  # RLE record
            run = int.from_bytes(ips[p:p + 2], "big")
            data = ips[p + 2:p + 3] * run
            p += 3
        if off + len(data) > len(img):
            raise ValueError(f"IPS record at {off:#x} writes past the image (would expand it)")
        img[off:off + len(data)] = data
        n += 1
    if p != len(ips) and len(ips) - p != 3:  # optional 3-byte truncate extension
        raise ValueError(f"trailing bytes after EOF: {len(ips) - p}")
    if len(ips) - p == 3:
        raise ValueError("IPS truncate extension present; not expected for this patch")
    return n


def main():
    a = sys.argv[1:]
    if len(a) < 2:
        sys.exit(__doc__)
    out = a[a.index("--out") + 1] if "--out" in a else "vanilla"
    rom, ips = open(a[0], "rb").read(), open(a[1], "rb").read()
    if len(rom) == BARE_JP["size"] + 512:
        header, bare = rom[:512], rom[512:]
    elif len(rom) == BARE_JP["size"]:
        header, bare = bytes(512), rom
    else:
        sys.exit(f"unexpected ROM size {len(rom)}")
    for k in ("sha1", "md5", "sha256"):
        got = hashlib.new(k, bare).hexdigest()
        if got != BARE_JP[k]:
            sys.exit(f"JP image {k} mismatch: {got} (want {BARE_JP[k]}) - not the [!] dump")
    jp_sha256 = hashlib.sha256(bare).hexdigest()
    if hashlib.sha256(ips).hexdigest() != IPS_SHA256:
        sys.exit("IPS sha256 mismatch - not Aeon Genesis ghazard.ips v1.01")
    img = bytearray(header + bare)
    n = apply_ips(img, ips)
    hdr_touched = img[:512] != header
    body = bytearray(img[512:])
    fix_checksum(body)
    patched = bytes(body)
    os.makedirs(out, exist_ok=True)
    open(os.path.join(out, "gh-j.sfc"), "wb").write(bare)
    open(os.path.join(out, "gh-agtp.sfc"), "wb").write(patched)
    d = hashlib.sha256(patched).hexdigest()
    if d != BARE_AGTP_SHA256 or hashlib.sha1(patched).hexdigest() != BARE_AGTP_SHA1:
        sys.exit(f"patched image sha256 {d} != recorded {BARE_AGTP_SHA256}")
    changed = sum(1 for x, y in zip(bare, patched) if x != y)
    print(f"ips records={n} header_touched={hdr_touched} bytes_changed={changed}")
    print(f"gh-j.sfc    sha256={jp_sha256}")
    print(f"gh-agtp.sfc sha256={d} sha1={hashlib.sha1(patched).hexdigest()}")


if __name__ == "__main__":
    main()
