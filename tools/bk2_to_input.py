#!/usr/bin/env python3
"""Convert a BizHawk .bk2 movie (SNES, two pads) to the recomp host's input script or snesref's format.

  bk2_to_input.py info    <movie.bk2>
  bk2_to_input.py convert <movie.bk2> <out.txt> [--script] [--offset K] [--max-frames N]

--script writes the host's `--input-script` format: `<frame> BUTTONS` / `<frame> 2:BUTTONS`, each line
holding that pad until the next line for it, `-` = released. Without --script: snesref events
`start:duration:hex-mask` for pad 1 only (the runner/snesref bit order, see tools/snesref/README.md).
Frames are 1-based (input log line 1 = frame 1); --offset shifts them.

The movie is untrusted data: read with zipfile and parsed as text, never executed. Reset/Power columns
are reported by `info`; the 3180M movie uses neither.
"""
import sys
import zipfile

# BizHawk LogKey order per pad: Up Down Left Right Select Start Y B X A L R
BK2_ORDER = [("UP", 0x010), ("DOWN", 0x020), ("LEFT", 0x040), ("RIGHT", 0x080), ("SELECT", 0x004),
             ("START", 0x008), ("Y", 0x002), ("B", 0x001), ("X", 0x200), ("A", 0x100), ("L", 0x400),
             ("R", 0x800)]
SCRIPT_ORDER = ["B", "Y", "SELECT", "START", "UP", "DOWN", "LEFT", "RIGHT", "A", "X", "L", "R"]
BIT = dict(BK2_ORDER)


def read(path):
    z = zipfile.ZipFile(path)
    header = dict(l.split(" ", 1) for l in z.read("Header.txt").decode().splitlines() if " " in l)
    lines = z.read("Input Log.txt").decode().splitlines()
    key = next(l for l in lines if l.startswith("LogKey:"))
    rows = [l for l in lines if l.startswith("|")]
    frames = []
    for r in rows:
        parts = r.strip("|").split("|")
        cmds, pads = parts[0], parts[1:]
        masks = []
        for p in pads:
            if len(p) != 12:
                raise ValueError(f"unexpected pad field {p!r}")
            m = 0
            for ch, (_, bit) in zip(p, BK2_ORDER):
                if ch != ".":
                    m |= bit
            masks.append(m)
        frames.append((cmds, masks))
    return header, key, frames


def names(m):
    return "+".join(n for n in SCRIPT_ORDER if m & BIT[n]) or "-"


def main():
    a = sys.argv[1:]
    if len(a) >= 2 and a[0] == "info":
        h, key, fr = read(a[1])
        print({k: h[k] for k in ("emuVersion", "Core", "SHA1", "GameName") if k in h})
        print(key)
        npads = len(fr[0][1])
        print(f"{len(fr)} frames, {npads} pads, cmd frames {sum(1 for c, _ in fr if c.strip('.'))}")
        for p in range(npads):
            used = [i + 1 for i, (_, m) in enumerate(fr) if m[p]]
            print(f"pad {p + 1}: {len(used)} frames with input, first {used[:1]}, last {used[-1:]}")
    elif len(a) >= 3 and a[0] == "convert":
        h, key, fr = read(a[1])
        offset = int(a[a.index("--offset") + 1]) if "--offset" in a else 0
        if "--max-frames" in a:
            fr = fr[: int(a[a.index("--max-frames") + 1])]
        if any(c.strip(".") for c, _ in fr):
            sys.exit("movie uses Reset/Power commands: not supported")
        out = []
        if "--script" in a:
            npads = len(fr[0][1])
            prev = [None] * npads
            for i, (_, ms) in enumerate(fr):
                for p in range(npads):
                    if ms[p] != prev[p]:
                        pre = "" if p == 0 else f"{p + 1}:"
                        out.append(f"{i + 1 + offset} {pre}{names(ms[p])}")
                        prev[p] = ms[p]
        else:
            f = 0
            while f < len(fr):
                m = fr[f][1][0]
                g = f
                while g < len(fr) and fr[g][1][0] == m:
                    g += 1
                if m:
                    out.append(f"{f + 1 + offset}:{g - f}:{m:03x}")
                f = g
        open(a[2], "w").write(f"# converted from {a[1].rsplit('/', 1)[-1]} ({len(fr)} frames)\n"
                              + "\n".join(out) + "\n")
        print(f"{len(fr)} frames, {len(out)} lines -> {a[2]}")
    else:
        sys.exit(__doc__)


if __name__ == "__main__":
    main()
