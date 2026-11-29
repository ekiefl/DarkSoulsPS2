#!/usr/bin/env python3
"""Summary of a CHUNK_STATS file (tools/mapchunks.py chunk_packet, CHUNK_STATS=<file> on the map export).

Usage: chunkstats.py <stats file> [--json OUT]
A line is 12 integers: texture flags tris P PS PC PSC nv bytes pmax stmin stmax (P PS PC PSC = distinct corners by
position, + st, + colour, + both; nv = indexed vertices, 0 = unindexed; bytes = VIF packet; pmax = largest |s16|
position component; stmin / stmax = smallest / largest u16 st component). Integers only, so the sums are exact; the
shares are weighted by triangles:
  pos8%     pmax <= 127: positions fit signed V3-8
  st8span%  stmax - stmin <= 255: st fits an 8-bit offset from stmin
  opaque%   flags bit 2 (CHUNK_BLEND, export_map.py) clear
  idx%      chunks drawn indexed (nv > 0), by triangles
Exit code 2 on a malformed line."""
import json
import sys

CHUNK_BLEND = 2
HEAD = "chunks  tris  bytes  B/tri  PSC/tri  idx%  pos8%(tris)  st8span%(tris)  opaque%(tris)"


def summarize(rows):
    """rows: lists of 12 ints -> dict of the exact sums and the derived ratios."""
    tris = sum(r[2] for r in rows)
    byts = sum(r[8] for r in rows)
    psc = sum(r[6] for r in rows)
    share = lambda f: 100.0 * sum(r[2] for r in rows if f(r)) / tris if tris else 0.0
    return {
        "chunks": len(rows), "tris": tris, "bytes": byts, "psc": psc,
        "bytes_per_tri": byts / tris if tris else 0.0, "psc_per_tri": psc / tris if tris else 0.0,
        "idx_pct": share(lambda r: r[7] > 0), "pos8_pct": share(lambda r: r[9] <= 127),
        "st8span_pct": share(lambda r: r[11] - r[10] <= 255), "opaque_pct": share(lambda r: not r[1] & CHUNK_BLEND),
    }


def table(s):
    return (HEAD + "\n" + f"{s['chunks']:<7} {s['tris']:<5} {s['bytes']:<6} {s['bytes_per_tri']:<6.2f} "
            f"{s['psc_per_tri']:<8.3f} {s['idx_pct']:<5.1f} {s['pos8_pct']:<12.1f} {s['st8span_pct']:<15.1f} "
            f"{s['opaque_pct']:.1f}")


def read(path):
    rows = []
    with open(path) as f:
        for n, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                r = [int(x) for x in line.split()]
            except ValueError:
                r = []
            if len(r) != 12:
                print(f"chunkstats: line {n}: expected 12 fields", file=sys.stderr)
                sys.exit(2)
            rows.append(r)
    return rows


def main(argv):
    args = list(argv)
    out = None
    if "--json" in args:
        i = args.index("--json")
        out = args[i + 1] if i + 1 < len(args) else None
        del args[i:i + 2]
    if len(args) != 1 or (out is None and "--json" in argv):
        print(__doc__.split("\n", 1)[0] and "usage: chunkstats.py <stats file> [--json OUT]", file=sys.stderr)
        return 2
    s = summarize(read(args[0]))
    print(table(s))
    if out:
        with open(out, "w") as f:
            json.dump(s, f, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
