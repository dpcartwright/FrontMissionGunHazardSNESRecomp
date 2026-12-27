#!/usr/bin/env python3
"""Why variants are LLE-only: regenerate (dry) and print the analyzer's reasons.

  tools/oracle/lle_reasons.py CFG_DIR ROM [PC24_PREFIX]   (run from port/)

Runs the project's regen with v2_emit's build_manifest_native wrapped so the manifest is kept
(/tmp/gh-manifest.json), then prints a count of LLE-only reasons and the variants whose pc24
starts with PC24_PREFIX (hex, e.g. C1) with their reasons. It regenerates gen/ like regen.sh does.
"""
import collections
import json
import os
import runpy
import sys

port = os.getcwd()
engine = os.path.join(port, "snesrecomp")
sys.path.insert(0, engine)
sys.setrecursionlimit(100000)
import tools.v2_emit as v2_emit  # noqa: E402

orig = v2_emit.build_manifest_native


def keep(**kw):
    r = orig(**kw)
    open("/tmp/gh-manifest.json", "w").write(r[0].to_json())
    return r


v2_emit.build_manifest_native = keep
cfg, rom = sys.argv[1], sys.argv[2]
prefix = sys.argv[3].upper() if len(sys.argv) > 3 else None
sys.argv = ["regen_project.py", "--project-root", port, "--cfg-dir", cfg, "--rom", rom]
try:
    runpy.run_path(os.path.join(engine, "tools", "regen_project.py"), run_name="__main__")
except SystemExit:
    pass
m = json.load(open("/tmp/gh-manifest.json"))
nodes = m.get("nodes", m)
items = nodes.values() if isinstance(nodes, dict) else nodes
c = collections.Counter()
for n in items:
    if n.get("disposition") == "lle_only":
        for r in n.get("reasons", []) or ["(none)"]:
            c[r.split(":")[0]] += 1
        if prefix and str(n.get("pc24", n.get("key", ""))).upper().replace("0X", "").startswith(prefix):
            print(n.get("pc24", n.get("key")), n.get("m"), n.get("x"), n.get("reasons"))
print(c.most_common(20))
