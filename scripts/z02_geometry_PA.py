"""Scheme A ("pa" = pa ndërhyrje, approved 2026-11-08) geometry: data/geometry.json (DWG structure) + the 14 facade
pilasters P1-P14 that the architecture already has but the DWG leaves empty (z01_board.P) as Ø80 columns from ±0.00 to
the roof, planted on transfer beams at ±0.00 (they land on parking stalls below) + a flush perimeter band beam inside
the slab edge that ties every facade column (17 DWG + 14 new) on every tower floor.
Output data/geometry_PA.json (schema of geometry.json plus):
  columns[*].from     first storey of a planted column ("K01")
  transfer            [[x1, y1, x2, y2], ...] beams at ±0.00 from each P to its two facade neighbours
  band                [[[x, y], ...], ...] polylines along the slab edge (0.6 m inside) between consecutive facade
                      columns, on the tower floors (typ / p647 plans)
The DWG plan beams that join two facade columns along the slab edge are dropped (the band replaces them); the DWG
±0.00 beams on a transfer line are dropped (the transfer beam replaces them).
Run: uv run python z02_geometry_PA.py   (self-check: every P has 2 transfer beams, the band visits every facade column
once, no band segment leaves the slab)"""
import copy
import json
import math
from pathlib import Path

import numpy as np
from matplotlib.path import Path as MPath

import sys

from z01_board import P as P_ALL, FACADE, COLS, OUTLINE, outline_index, ring_neighbours

# --drop 14: leave pilaster P14 decorative (design loop 1: its transfer beams at ±0.00 fail, V/VRd,max 3.9, and it
# loads the basement facade columns); --out <name>: output geometry file
DROP = {int(a) for a in sys.argv[sys.argv.index("--drop") + 1].split(",")} if "--drop" in sys.argv else set()
OUT_NAME = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else "geometry_PA.json"
PIDS = [i + 1 for i in range(len(P_ALL)) if i + 1 not in DROP]
P = [P_ALL[i - 1] for i in PIDS]

ROOT = Path(__file__).resolve().parents[1]
INSET, MIN_SEG = 0.6, 1.0          # band centreline inside the slab edge (m); shortest band segment (m)
G = json.loads((ROOT / "data" / "geometry.json").read_text())


def inward_offset(poly, d):
    """Polygon offset by d towards the inside (vertex normals; the outline is dense and smooth)."""
    n = len(poly)
    area = 0.5 * sum(poly[i, 0] * poly[(i + 1) % n, 1] - poly[(i + 1) % n, 0] * poly[i, 1] for i in range(n))
    sgn = 1 if area > 0 else -1                        # CCW: inside is to the left
    out = []
    for i in range(n):
        t = poly[(i + 1) % n] - poly[i - 1]
        t /= np.linalg.norm(t)
        out.append(poly[i] + sgn * d * np.array([-t[1], t[0]]))
    return np.array(out)


def band_polylines(ring_ids, xy):
    inner = inward_offset(OUTLINE, INSET)
    n = len(OUTLINE)
    order = sorted(ring_ids, key=lambda k: outline_index(xy[k]))
    out = []
    for a, b in zip(order, order[1:] + order[:1]):
        ia, ib = outline_index(xy[a]), outline_index(xy[b])
        idx = [(ia + j) % n for j in range(1, (ib - ia) % n)]
        pts = [np.asarray(xy[a])]
        for i in idx:
            if np.linalg.norm(inner[i] - pts[-1]) >= MIN_SEG and np.linalg.norm(inner[i] - xy[b]) >= MIN_SEG:
                pts.append(inner[i])
        pts.append(np.asarray(xy[b]))
        out.append([[round(float(p[0]), 3), round(float(p[1]), 3)] for p in pts])
    return out


def near_seg(p, a, b):
    p, a, b = map(np.asarray, (p, a, b))
    t = np.clip((p - a) @ (b - a) / ((b - a) @ (b - a)), 0, 1)
    return float(np.linalg.norm(p - (a + t * (b - a))))


def main():
    g = copy.deepcopy(G)
    for k, (x, y) in zip(PIDS, P):
        g["columns"].append({"id": f"P{k}", "x": x, "y": y, "D": 0.8, "from": "K01"})
    xy = {c["id"]: (c["x"], c["y"]) for c in g["columns"]}
    ring = FACADE + [f"P{k}" for k in PIDS]
    g["band"] = band_polylines(ring, xy)
    # facade columns: tangent of the slab edge (deg from X) for an oval column inside the pilaster (long side along
    # the facade): the pilaster is a half disc R ~0.6 m outside the edge, so an oval 120 x 60 centred on the edge fits
    n = len(OUTLINE)
    for c in g["columns"]:
        if c["id"] in ring:
            i = outline_index((c["x"], c["y"]))
            t = OUTLINE[(i + 1) % n] - OUTLINE[i - 1]
            c["fac"], c["ang"] = True, round(math.degrees(math.atan2(t[1], t[0])), 1)
            c["group"] = "big"     # facade columns: own size band (C["col_big"]); D100 fits pilaster + DWG footprint
    g["transfer"] = []
    for i, p in enumerate(P):
        for k in ring_neighbours(p):
            g["transfer"].append([p[0], p[1], *COLS[k]])
    # drop DWG beams replaced by the band (both ends facade columns, midpoint within 1.5 m of the slab edge)
    fac = [np.asarray(COLS[k]) for k in FACADE]
    on_col = lambda q: any(np.linalg.norm(np.asarray(q) - c) < 0.3 for c in fac)
    dist_edge = lambda q: float(np.min(np.linalg.norm(OUTLINE - np.asarray(q), axis=1)))
    dropped = {}
    for plan in ("typ", "p647"):
        keep = []
        for b in g["plans"][plan]["beams"]:
            mid = ((b[0] + b[2]) / 2, (b[1] + b[3]) / 2)
            if on_col(b[:2]) and on_col(b[2:]) and dist_edge(mid) < 1.5:
                dropped[plan] = dropped.get(plan, 0) + 1
                continue
            keep.append(b)
        g["plans"][plan]["beams"] = keep
    # ±0.00: DWG beams lying on a transfer line (between the same two facade columns) are replaced
    keep = []
    pairs = [(np.asarray(COLS[a]), np.asarray(COLS[b])) for a, b in (ring_neighbours(p) for p in P)]
    for b in g["plans"]["pm000"]["beams"]:
        if any((math.dist(b[:2], a) < 0.3 and math.dist(b[2:], c) < 0.3) or
               (math.dist(b[:2], c) < 0.3 and math.dist(b[2:], a) < 0.3) for a, c in pairs):
            dropped["pm000"] = dropped.get("pm000", 0) + 1
            continue
        keep.append(b)
    g["plans"]["pm000"]["beams"] = keep
    g["scheme"] = "A (pa nderhyrje): DWG + P1-P14 planted at +-0.00, flush perimeter band, transfer beams"
    # self-checks
    assert len(g["transfer"]) == 2 * len(P)
    ends = [tuple(pl[0]) for pl in g["band"]]
    assert len(ends) == len(set(ends)) == len(ring), "band must visit each facade column once"
    slab = MPath(OUTLINE)
    for pl in g["band"]:
        for a, b in zip(pl, pl[1:]):
            mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)
            assert slab.contains_point(mid), f"band segment outside the slab at {mid}"
    (ROOT / "data" / OUT_NAME).write_text(json.dumps(g, indent=1))
    nseg = sum(len(pl) - 1 for pl in g["band"])
    span = [sum(math.dist(a, b) for a, b in zip(pl, pl[1:])) for pl in g["band"]]
    print(f"{OUT_NAME}: {len(g['columns'])} columns ({len(P)} planted), band {len(g['band'])} spans "
          f"({nseg} segments, span {min(span):.1f}-{max(span):.1f} m), {len(g['transfer'])} transfer beams, "
          f"dropped DWG beams {dropped}")


if __name__ == "__main__":
    main()
