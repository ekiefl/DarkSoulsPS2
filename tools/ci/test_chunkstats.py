#!/usr/bin/env python3
"""tools/chunkstats.py on synthetic CHUNK_STATS lines (tools/ci/offline.sh step 13).

  1 the summary of three chunks: exact sums, triangle-weighted pos8 / st8span / opaque / idx shares
  2 --json writes the same numbers
  3 a line with the wrong field count exits 2 naming the line
Exit code = number of failed checks."""
import json
import os
import subprocess
import sys
import tempfile

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import chunkstats  # noqa: E402

FAILS = []

# texture flags tris P PS PC PSC nv bytes pmax stmin stmax
LINES = [
    "1 0 10 30 30 30 30 0 500 100 0 255",     # opaque, pos8, st8span
    "2 2 30 90 90 90 90 12 1500 127 10 400",  # blend, pos8, st span 390, indexed
    "3 1 60 180 180 180 180 0 3000 128 5 5",  # opaque, pos too wide, st8span
]


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        FAILS.append(what)


def main():
    with tempfile.TemporaryDirectory() as t:
        p = os.path.join(t, "stats.txt")
        with open(p, "w") as f:
            f.write("\n".join(LINES) + "\n")
        s = chunkstats.summarize(chunkstats.read(p))
        check((s["chunks"], s["tris"], s["bytes"], s["psc"]) == (3, 100, 5000, 300), "exact sums")
        check(s["bytes_per_tri"] == 50.0 and s["psc_per_tri"] == 3.0, "per-triangle ratios")
        check(s["pos8_pct"] == 40.0, "pos8 share by triangles (10 + 30 of 100)")
        check(s["st8span_pct"] == 70.0, "st8span share by triangles (10 + 60 of 100)")
        check(s["opaque_pct"] == 70.0, "opaque share by triangles (10 + 60 of 100)")
        check(s["idx_pct"] == 30.0, "idx share by triangles (30 of 100)")
        j = os.path.join(t, "o.json")
        r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "chunkstats.py"), p, "--json", j],
                           capture_output=True, text=True)
        check(r.returncode == 0 and r.stdout.startswith(chunkstats.HEAD) and json.load(open(j)) == s,
              "CLI prints the table and --json matches")
        bad = os.path.join(t, "bad.txt")
        with open(bad, "w") as f:
            f.write(LINES[0] + "\n1 2 3\n")
        r = subprocess.run([sys.executable, os.path.join(ROOT, "tools", "chunkstats.py"), bad],
                           capture_output=True, text=True)
        check(r.returncode == 2 and "chunkstats: line 2: expected 12 fields" in r.stderr, "malformed line exits 2")
    print(f"test_chunkstats: {len(FAILS)} failed")
    return len(FAILS)


if __name__ == "__main__":
    sys.exit(main())
