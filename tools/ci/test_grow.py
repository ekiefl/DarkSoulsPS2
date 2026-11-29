#!/usr/bin/env python3
"""tools/mapchunks.py grow_batches (MAP_MESHLET=1) on synthetic meshes (tools/ci/offline.sh step 14).

  1 a grid strip: batches <= CHUNK_TRIS triangles and <= MESHLET_MAXV corners, every triangle once, fewer corners per
    triangle than split_batch's median cuts
  2 two disjoint quads: one batch, in triangle number order, whatever order the group lists them in (a batch whose
    frontier runs dry goes on at the lowest unused triangle)
  3 a fan above 90 vertices: a closed fan fills CHUNK_TRIS batches; spokes sharing only the centre stop at 44
    triangles (1 + 2 x 44 = 89 corners, one more would make 91 > MESHLET_MAXV)
Exit code = number of failed checks."""
import os
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, "tools"))
import mapcfg  # noqa: E402
import mapchunks  # noqa: E402

FAILS = []


def check(ok, what):
    print(("ok   " if ok else "FAIL ") + what)
    if not ok:
        FAILS.append(what)


def grid(w, h):
    """w x h quads, two triangles each -> (triangles (n, 3) vertex numbers, centroids (n, 3))"""
    v = lambda x, y: y * (w + 1) + x
    T = [t for y in range(h) for x in range(w)
         for t in ((v(x, y), v(x + 1, y), v(x + 1, y + 1)), (v(x, y), v(x + 1, y + 1), v(x, y + 1)))]
    T = np.array(T, np.int64)
    P = np.array([(x, 0, y) for y in range(h + 1) for x in range(w + 1)], np.float64)
    return T, P[T].mean(1)


def sound(batches, ks, keys):
    """(every batch within the limits, every triangle exactly once, corners summed over batches)"""
    k = {int(t): tuple(r) for t, r in zip(ks.tolist(), keys.tolist())}
    corners = [len({c for t in b.tolist() for c in k[t]}) for b in batches]
    ok = all(len(b) <= mapcfg.CHUNK_TRIS for b in batches) and max(corners) <= mapcfg.MESHLET_MAXV
    flat = sorted(t for b in batches for t in b.tolist())
    return ok, flat == sorted(ks.tolist()), sum(corners)


def round_trip():
    """mapchunks.chunk_streams -> mapstreams.decode_streams (the viewers' and horizon.py's reader) for each stream form:
    V3-16 / V3-8 positions, V4-8 / V4-5 colour, V4-8 / V3-8 triangles; exact, V4-5 as the VIF expansion of the rounded
    5-bit value"""
    import struct
    import mapstreams
    rng = np.random.default_rng(7)
    ntri, nv = 4, 6
    old = mapchunks.NARROW, mapchunks.COL5
    try:
        for narrow in (False, True):
            for col5 in (False, True):
                mapchunks.NARROW, mapchunks.COL5 = narrow, col5
                for lim in (3000, 100):  # 100: every component fits V3-8
                    for indexed in (False, True):
                        n = nv if indexed else 3 * ntri
                        P = rng.integers(-lim, lim + 1, (n, 3)).astype("<i2")
                        S = rng.integers(0, 4096, (n, 2)).astype("<u2")
                        C = rng.integers(0, 256, (n, 4)).astype(np.uint8)
                        idx = np.zeros((ntri, 4), np.uint8)
                        idx[:, :3] = rng.integers(0, nv, (ntri, 3))
                        b, offs = mapchunks.chunk_streams(ntri, P.tobytes(), S.tobytes(), C.tobytes(),
                                                          nv if indexed else 0, idx.tobytes() if indexed else None,
                                                          opaque=True)
                        rec = (0, 0, ntri | (nv << 16 if indexed else 0), *offs, 0, 0, 0, 0, 0, 0, 0, 0, 0, 1.0)
                        rec = struct.unpack(mapstreams.REC_FMT, struct.pack(mapstreams.REC_FMT, *rec))
                        p, s, c, i = mapstreams.decode_streams(bytes(b), rec)
                        wc = C.copy()
                        if col5:
                            v = np.minimum(31, (C[:, :3].astype(np.int32) + 4) >> 3) << 3
                            wc = np.concatenate([v, np.full((n, 1), 0x80)], 1).astype(np.uint8)
                        what = f"round trip narrow={int(narrow)} col5={int(col5)} lim={lim} indexed={int(indexed)}"
                        ok = np.array_equal(p, P) and np.array_equal(s, S) and np.array_equal(c, wc)
                        ok = ok and (np.array_equal(i, idx[:, :3]) if indexed else i is None)
                        check(ok, what)
    finally:
        mapchunks.NARROW, mapchunks.COL5 = old


def main():
    T, C = grid(6, 40)  # 480 triangles
    ks = np.arange(len(T), dtype=np.int64)
    g = mapchunks.grow_batches(ks, T[ks])
    lim, once, cg = sound(g, ks, T)
    check(lim, "grid strip: <= CHUNK_TRIS triangles and <= MESHLET_MAXV corners per batch")
    check(once, "grid strip: every triangle in exactly one batch")
    s = mapchunks.split_batch(ks, C)
    _, _, cs = sound(s, ks, T)
    print(f"     grid strip corners / triangle: grow {cg / len(T):.3f} ({len(g)} batches), "
          f"split_batch {cs / len(T):.3f} ({len(s)} batches)")
    check(cg < cs, "grid strip: fewer corners per triangle than split_batch")
    r = mapchunks.grow_batches(ks[::-1].copy(), T[ks[::-1]])
    check([b.tolist() for b in r] == [b.tolist() for b in g], "grid strip: the group's listing order does not change the batches")

    Q = np.array([(0, 1, 2), (0, 2, 3), (10, 11, 12), (10, 12, 13)], np.int64)
    ks = np.array([21, 20, 11, 10], np.int64)  # triangle numbers, listed out of order
    keys = Q[[3, 2, 1, 0]]
    q = mapchunks.grow_batches(ks, keys)
    check([b.tolist() for b in q] == [[10, 11, 20, 21]], "two disjoint quads: one batch, lowest seed first")

    n = 120
    F = np.array([(0, 1 + i, 1 + (i + 1) % n) for i in range(n)], np.int64)  # closed fan, 121 vertices
    ks = np.arange(n, dtype=np.int64)
    f = mapchunks.grow_batches(ks, F)
    lim, once, _ = sound(f, ks, F)
    check(lim and once and [len(b) for b in f] == [54, 54, 12], "closed fan: batches of 54, 54, 12")
    S = np.array([(0, 1 + 2 * i, 2 + 2 * i) for i in range(n)], np.int64)  # spokes: only the centre shared
    f = mapchunks.grow_batches(ks, S)
    lim, once, _ = sound(f, ks, S)
    check(lim and once and [len(b) for b in f] == [44, 44, 32], "spoke fan: cut at 89 corners (44, 44, 32)")
    round_trip()
    print(f"test_grow: {len(FAILS)} failed")
    return len(FAILS)


if __name__ == "__main__":
    sys.exit(main())
