"""Stage 1: extract structural geometry from the DWG (exported to data/tower21.dxf) into data/geometry.json.

Model axes (metres): origin = intersection of grid axes 1 and 7 (core corner), X along axis 7, Y along axis 1.
Each DWG plan sheet sits at a different place in model space; all share the same 31 columns,
so each sheet is aligned by the centroid of its column circles (translation only, checked below).
"""
import json
import math
from pathlib import Path

import ezdxf
from ezdxf import bbox, path as ezpath

ROOT = Path(__file__).resolve().parents[1]
DXF = ROOT / "data" / "tower21.dxf"
OUT = ROOT / "data" / "geometry.json"

# plan sheet windows in DWG units (cm): x-range; all sheets share the y-range
PLANS = {"basement": (197000, 207600), "pm000": (211400, 222000), "p647": (226000, 236600), "typ": (240100, 250600)}
Y_RANGE = (-92300, -84300)
COL_LAYER, BEAM_LAYER = "02 Kolonat", "Trare Podrumi"
TYP_CORE_HANDLE, TYP_CORE_LOW_HANDLE = "99CC7", "99D0C"  # upper-left stair box, lower boxes (typical sheet)

# Core walls, read off the DWG core outlines (see docs): centrelines on grid axes, metres, thickness.
# Axes: 1 x=0, 2 x=2.95, 3 x=5.75, 4 x=5.97, 5 x=7.87, 6 x=11.72 ; 7 y=0, 8 y=2.80, 9 y=4.70, 10 y=7.50
CORE_WALLS = [
    ("W1", (0.00, 4.70), (0.00, 7.50), 0.40), ("W2", (0.00, 7.50), (5.97, 7.50), 0.40),
    ("W3", (5.97, 4.70), (5.97, 7.50), 0.40), ("W4", (1.40, 4.70), (5.97, 4.70), 0.40),
    ("W5", (7.87, 4.70), (7.87, 6.70), 0.40), ("W6", (7.87, 7.50), (11.72, 7.50), 0.40),
    ("W7", (11.72, 4.70), (11.72, 7.50), 0.40), ("W10", (9.795, 4.70), (9.795, 6.60), 0.25),
    ("W11", (7.87, 6.60), (11.72, 6.60), 0.20),
    ("W12", (2.95, 0.00), (10.32, 0.00), 0.40), ("W13", (2.95, 0.00), (2.95, 2.80), 0.40),
    ("W14", (5.75, 0.00), (5.75, 2.80), 0.40), ("W15", (5.75, 2.80), (10.32, 2.80), 0.40),
    ("W16", (11.72, 0.00), (11.72, 2.80), 0.40),
]
# Lintels / coupling beams of the core (DWG labels T-sh*, T-ash*, T-2sh): (id, p1, p2, width, depth)
CORE_BEAMS = [
    ("T-sh1", (0.00, 4.70), (1.40, 4.70), 0.40, 0.40), ("T-2sh", (5.97, 7.50), (7.87, 7.50), 0.40, 0.40),
    ("T-ash1a", (7.87, 4.70), (9.795, 4.70), 0.40, 0.40), ("T-ash1b", (9.795, 4.70), (11.72, 4.70), 0.40, 0.40),
    ("T-ash-low", (2.95, 2.80), (5.75, 2.80), 0.30, 0.40),
    ("T-sh2a", (10.32, 0.00), (11.72, 0.00), 0.40, 0.40), ("T-sh2b", (10.32, 2.80), (11.72, 2.80), 0.40, 0.40),
    ("T-ash3a", (2.95, 2.80), (2.95, 4.70), 0.30, 0.40), ("T-ash3b", (5.86, 2.80), (5.86, 4.70), 0.60, 0.40),
    ("T-sh2c", (7.87, 2.80), (7.87, 4.70), 0.40, 0.40), ("T-sh2d", (11.72, 2.80), (11.72, 4.70), 0.40, 0.40),
]
# Shaft openings in the floor slab (stair and lift boxes, inner faces), metres
CORE_OPENINGS = [
    [(0.20, 4.90), (5.77, 4.90), (5.77, 7.30), (0.20, 7.30)],      # stair N
    [(8.07, 4.90), (11.52, 4.90), (11.52, 7.30), (8.07, 7.30)],    # lifts + MEP N
    [(3.15, 0.20), (5.55, 0.20), (5.55, 2.60), (3.15, 2.60)],      # lift S
    [(5.95, 0.20), (11.52, 0.20), (11.52, 2.60), (5.95, 2.60)],    # stair S
]


def in_sheet(b, sheet):
    a, z = PLANS[sheet]
    return a < b.extmin.x < z and Y_RANGE[0] < b.extmin.y < Y_RANGE[1]


def column_centres(msp, sheet):
    a, z = PLANS[sheet]
    pts = {(round(e.dxf.center.x, 1), round(e.dxf.center.y, 1))
           for e in msp.query(f'CIRCLE[layer=="{COL_LAYER}"]')
           if a < e.dxf.center.x < z and Y_RANGE[0] < e.dxf.center.y < Y_RANGE[1] and abs(e.dxf.radius - 40) < 1}
    return sorted(pts)


def centroid(pts):
    return sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)


def segments(msp, sheet, layer):
    """All straight segments (LINE + straight LWPOLYLINE pieces) of a layer inside a sheet, DWG units."""
    segs = []
    for e in msp.query(f'LINE[layer=="{layer}"]'):
        if in_sheet(bbox.extents([e]), sheet):
            segs.append((e.dxf.start.x, e.dxf.start.y, e.dxf.end.x, e.dxf.end.y))
    for e in msp.query(f'LWPOLYLINE[layer=="{layer}"]'):
        if not in_sheet(bbox.extents([e]), sheet):
            continue
        pts = list(e.get_points("xyb"))
        if e.closed:
            pts.append(pts[0])
        for (x1, y1, b), (x2, y2, _) in zip(pts, pts[1:]):
            if abs(b) < 1e-9:
                segs.append((x1, y1, x2, y2))
    return [s for s in segs if math.hypot(s[2] - s[0], s[3] - s[1]) > 20]


def beam_centrelines(segs, width=70.0, tol=8.0, min_overlap=40.0):
    """Pair parallel edge lines `width` apart; return centreline pieces over their overlap (DWG units)."""
    out = []
    for i, (ax1, ay1, ax2, ay2) in enumerate(segs):
        la = math.hypot(ax2 - ax1, ay2 - ay1)
        ux, uy = (ax2 - ax1) / la, (ay2 - ay1) / la
        for bx1, by1, bx2, by2 in segs[i + 1:]:
            lb = math.hypot(bx2 - bx1, by2 - by1)
            vx, vy = (bx2 - bx1) / lb, (by2 - by1) / lb
            if abs(ux * vy - uy * vx) > 0.01:  # not parallel (> ~0.6 deg)
                continue
            d = (bx1 - ax1) * -uy + (by1 - ay1) * ux  # signed offset of b from line a
            if abs(abs(d) - width) > tol:
                continue
            t = sorted([0.0, la])
            s = sorted([(bx1 - ax1) * ux + (by1 - ay1) * uy, (bx2 - ax1) * ux + (by2 - ay1) * uy])
            lo, hi = max(t[0], s[0]), min(t[1], s[1])
            if hi - lo < min_overlap:
                continue
            cx, cy = ax1 - uy * d / 2, ay1 + ux * d / 2
            out.append((cx + ux * lo, cy + uy * lo, cx + ux * hi, cy + uy * hi))
    return out


def merge_collinear(lines, tol=6.0):
    """Join centreline pieces lying on the same line (gaps up to 2 m bridged: edges break at columns/crossings)."""
    lines = [list(l) for l in lines]
    merged = True
    while merged:
        merged = False
        for i in range(len(lines)):
            for j in range(i + 1, len(lines)):
                a, b = lines[i], lines[j]
                la = math.hypot(a[2] - a[0], a[3] - a[1])
                ux, uy = (a[2] - a[0]) / la, (a[3] - a[1]) / la
                lb = math.hypot(b[2] - b[0], b[3] - b[1])
                if abs(ux * (b[3] - b[1]) / lb - uy * (b[2] - b[0]) / lb) > 0.01:
                    continue
                if any(abs((px - a[0]) * -uy + (py - a[1]) * ux) > tol for px, py in ((b[0], b[1]), (b[2], b[3]))):
                    continue
                ta = [0.0, la]
                tb = sorted([(b[0] - a[0]) * ux + (b[1] - a[1]) * uy, (b[2] - a[0]) * ux + (b[3] - a[1]) * uy])
                if tb[0] > ta[1] + 200 or tb[1] < ta[0] - 200:
                    continue
                lo, hi = min(ta[0], tb[0]), max(ta[1], tb[1])
                lines[i] = [a[0] + ux * lo, a[1] + uy * lo, a[0] + ux * hi, a[1] + uy * hi]
                lines.pop(j)
                merged = True
                break
            if merged:
                break
    return [tuple(l) for l in lines]


def flatten(e, step=50.0):
    """Polyline with arcs -> list of points (DWG units), arcs split every ~step."""
    pts = [(v.x, v.y) for v in ezpath.make_path(e).flattening(distance=1.0, segments=8)]
    pts = [p for i, p in enumerate(pts) if i == 0 or math.dist(p, pts[i - 1]) > 1.0]
    return pts[:-1] if math.dist(pts[0], pts[-1]) < 1.0 else pts  # ETABS rejects a repeated closing point


def offset_polygon(pts, d):
    """Offset a simple closed polygon by d (positive = inward for counter-clockwise order)."""
    pts = [p for i, p in enumerate(pts) if math.dist(p, pts[i - 1]) > 1e-6]  # drop repeated closing vertex
    n = len(pts)
    area = sum(pts[i][0] * pts[(i + 1) % n][1] - pts[(i + 1) % n][0] * pts[i][1] for i in range(n)) / 2
    if area < 0:
        pts = pts[::-1]
    lines = []
    for i in range(n):
        (x1, y1), (x2, y2) = pts[i], pts[(i + 1) % n]
        L = math.hypot(x2 - x1, y2 - y1)
        nx, ny = -(y2 - y1) / L, (x2 - x1) / L  # left normal = inward for CCW
        lines.append((x1 + nx * d, y1 + ny * d, x2 + nx * d, y2 + ny * d))
    out = []
    for i in range(n):
        (a1, b1, a2, b2), (c1, d1, c2, d2) = lines[i - 1], lines[i]
        den = (a2 - a1) * (d2 - d1) - (b2 - b1) * (c2 - c1)
        if abs(den) < 1e-9:
            out.append((c1, d1))
            continue
        t = ((c1 - a1) * (d2 - d1) - (d1 - b1) * (c2 - c1)) / den
        out.append((a1 + t * (a2 - a1), b1 + t * (b2 - b1)))
    return out


def project(p, a, b):
    """Closest point to p on segment ab, and its distance."""
    ax, ay = a
    dx, dy = b[0] - ax, b[1] - ay
    t = max(0.0, min(1.0, ((p[0] - ax) * dx + (p[1] - ay) * dy) / (dx * dx + dy * dy)))
    q = (ax + t * dx, ay + t * dy)
    return q, math.dist(p, q)


def snap_and_split(raw, columns, walls, col_r=1.10, wall_r=0.80, beam_r=0.60):
    # ponytail: radii tuned to this DWG (edges stop at neighbouring beam edges near busy columns)
    """Snap beam ends to column centres, then wall/lintel lines, then other beams (T-junctions);
    split every beam at columns and junction points lying on it. Returns (beams, free_ends) in metres."""
    cols = [(c["x"], c["y"]) for c in columns]
    beams = [[(b[0], b[1]), (b[2], b[3])] for b in raw]
    free = []

    def snap_cols_walls(p):
        c = min(cols, key=lambda q: math.dist(p, q))
        if math.dist(p, c) < col_r:
            return c, True
        best = min((project(p, a, b) for a, b in walls), key=lambda r: r[1], default=(None, 9e9))
        if best[1] < wall_r:
            return best[0], True
        return p, False

    for b in beams:
        for k in (0, 1):
            b[k], hit = snap_cols_walls(b[k])
            b[k] = (b[k], hit)
    for i, b in enumerate(beams):  # T-junctions onto other beams
        for k in (0, 1):
            p, hit = b[k]
            if not hit:
                others = [project(p, o[0][0], o[1][0]) for j, o in enumerate(beams) if j != i]
                q, d = min(others, key=lambda r: r[1])
                if d < beam_r:
                    p, hit = q, True
                else:
                    free.append([round(p[0], 3), round(p[1], 3)])
            b[k] = (p, hit)
    # two loose ends close together are one joint (beam meeting a stub): join them at their midpoint
    for i, b in enumerate(beams):
        for k in (0, 1):
            if b[k][1]:
                continue
            for j, o in enumerate(beams):
                for m in (0, 1):
                    if (j, m) != (i, k) and not o[m][1] and math.dist(b[k][0], o[m][0]) < 1.0:
                        mid = ((b[k][0][0] + o[m][0][0]) / 2, (b[k][0][1] + o[m][0][1]) / 2)
                        b[k], o[m] = (mid, True), (mid, True)
    free = [[round(b[k][0][0], 3), round(b[k][0][1], 3)] for b in beams for k in (0, 1) if not b[k][1]]
    segs = [(b[0][0], b[1][0]) for b in beams]
    ends = [e for s in segs for e in s]
    out, seen = [], set()
    for a, b in segs:
        L = math.dist(a, b)
        if L < 0.3:
            continue
        ux, uy = (b[0] - a[0]) / L, (b[1] - a[1]) / L
        cuts = {0.0: a, L: b}
        # columns within 25 cm of the line (inside the 70 cm beam width) become nodes (moved onto the column), beam ends within 5 cm too
        for p, tol in [(c, 0.25) for c in cols] + [(e, 0.05) for e in ends]:
            t = (p[0] - a[0]) * ux + (p[1] - a[1]) * uy
            if 0.05 < t < L - 0.05 and abs((p[0] - a[0]) * -uy + (p[1] - a[1]) * ux) < tol:
                cuts.setdefault(round(t, 3), p)
        pts = [cuts[t] for t in sorted(cuts)]
        for p, q in zip(pts, pts[1:]):
            if math.dist(p, q) > 0.05:
                seg = [round(p[0], 3), round(p[1], 3), round(q[0], 3), round(q[1], 3)]
                key = tuple(sorted([tuple(seg[:2]), tuple(seg[2:])]))
                if key not in seen:
                    seen.add(key)
                    out.append(seg)
    return out, free


def main():
    doc = ezdxf.readfile(DXF)
    msp = doc.modelspace()

    # --- alignment: per-sheet translation from column centroids; model origin from the typical-sheet core corner
    cols = {s: column_centres(msp, s) for s in PLANS}
    assert all(len(c) == 31 for c in cols.values()), {s: len(c) for s, c in cols.items()}
    cen = {s: centroid(c) for s, c in cols.items()}
    core_up, core_low = doc.entitydb[TYP_CORE_HANDLE], doc.entitydb[TYP_CORE_LOW_HANDLE]
    ox = min(p[0] for p in core_up.get_points("xy")) + 20.0   # axis 1 = centre of 40 cm wall
    oy = min(p[1] for p in core_low.get_points("xy")) + 20.0  # axis 7
    shift = {s: (cen["typ"][0] - cen[s][0] - ox, cen["typ"][1] - cen[s][1] - oy) for s in PLANS}

    def to_m(sheet, x, y):
        dx, dy = shift[sheet]
        return round((x + dx) / 100, 3), round((y + dy) / 100, 3)

    # same columns on every sheet after alignment (translation only)
    ref = [to_m("typ", *p) for p in cols["typ"]]
    for s in PLANS:
        for p in cols[s]:
            q = to_m(s, *p)
            assert min(math.hypot(q[0] - r[0], q[1] - r[1]) for r in ref) < 0.03, (s, q)

    columns = sorted(ref, key=lambda p: (round(math.atan2(p[1] - 3.75, p[0] - 5.86), 3)))
    geo = {"units": "m", "origin": "grid 1 x grid 7",
           "columns": [{"id": f"K{i + 1}", "x": x, "y": y, "D": 0.80} for i, (x, y) in enumerate(columns)],
           "core_walls": [{"id": w, "p1": p1, "p2": p2, "t": t} for w, p1, p2, t in CORE_WALLS],
           "core_beams": [{"id": b, "p1": p1, "p2": p2, "b": bw, "h": h} for b, p1, p2, bw, h in CORE_BEAMS],
           "core_openings": CORE_OPENINGS, "plans": {}}

    core_box = (-0.30, -0.30, 12.02, 7.80)  # beams inside the core are the lintels above, skip DWG pairs there

    def inside_core(x1, y1, x2, y2):
        mx, my = (x1 + x2) / 2, (y1 + y2) / 2
        return core_box[0] < mx < core_box[2] and core_box[1] < my < core_box[3]

    for sheet in PLANS:
        segs = segments(msp, sheet, BEAM_LAYER)
        cl = merge_collinear(beam_centrelines(segs))
        beams = []
        for x1, y1, x2, y2 in cl:
            a, b = to_m(sheet, x1, y1), to_m(sheet, x2, y2)
            if not inside_core(*a, *b) and math.dist(a, b) > 0.5:
                beams.append([*a, *b])
        geo["plans"][sheet] = {"beams_raw": beams, "beam_edges": [[*to_m(sheet, s[0], s[1]), *to_m(sheet, s[2], s[3])] for s in segs]}

    # --- slab outlines
    trefoil = next(e for e in msp.query('LWPOLYLINE[layer=="Soleta"]') if in_sheet(bbox.extents([e]), "typ") and e.closed)
    geo["plans"]["typ"]["slab_outline"] = [to_m("typ", x, y) for x, y in flatten(trefoil)]
    geo["plans"]["p647"]["slab_outline"] = geo["plans"]["typ"]["slab_outline"]

    outer = next(e for e in msp.query('LWPOLYLINE[layer=="_SAAS_MURE"]') if in_sheet(bbox.extents([e]), "basement")
                 and e.closed and len(e) == 17)
    outer_m = [to_m("basement", x, y) for x, y in outer.get_points("xy")]
    outer_m = [p for i, p in enumerate(outer_m) if math.dist(p, outer_m[i - 1]) > 0.01]  # no repeated vertices
    wall_cl = [(round(x, 3), round(y, 3)) for x, y in offset_polygon(outer_m, 0.15)]
    for s in ("basement", "pm000"):
        geo["plans"][s]["slab_outline"] = wall_cl
    geo["basement_wall"] = {"centreline": wall_cl, "t": 0.30, "outer_face": outer_m}

    # --- pilasters 80x30 in the basement wall (rotated rectangles on layer Kolona, 5-vertex)
    pil = []
    for e in msp.query('LWPOLYLINE[layer=="Kolona"]'):
        b = bbox.extents([e])
        if not in_sheet(b, "basement") or len(e) != 5:
            continue
        pts = [to_m("basement", x, y) for x, y in e.get_points("xy")][:4]
        cx, cy = centroid(pts)
        edges = [(math.dist(pts[i], pts[(i + 1) % 4]), pts[i], pts[(i + 1) % 4]) for i in range(4)]
        L, p, q = max(edges)
        pil.append({"x": round(cx, 3), "y": round(cy, 3), "b": round(L, 2),
                    "h": round(min(e[0] for e in edges), 2),
                    "angle_deg": round(math.degrees(math.atan2(q[1] - p[1], q[0] - p[0])) % 180, 1)})
    geo["pilasters"] = pil

    # --- K9 -> core beam: drawn on another layer in the tower sheets (70x40, checked on the DWG)
    k9 = next(c for c in geo["columns"] if abs(c["x"] - 5.18) < 0.1 and abs(c["y"] + 1.65) < 0.1)
    for s in ("typ", "p647"):
        geo["plans"][s]["beams_raw"].append([k9["x"], k9["y"], k9["x"], 0.0])

    for s, p in geo["plans"].items():
        walls = [(w["p1"], w["p2"]) for w in geo["core_walls"]] + [(b["p1"], b["p2"]) for b in geo["core_beams"]]
        if s in ("basement", "pm000"):
            cl = geo["basement_wall"]["centreline"]
            walls += [(cl[i - 1], cl[i]) for i in range(len(cl))]
        p["beams"], p["free_ends"] = snap_and_split(p["beams_raw"], geo["columns"], walls)

    OUT.write_text(json.dumps(geo, indent=1))
    print(f"columns {len(geo['columns'])}, core walls {len(CORE_WALLS)}, pilasters {len(pil)}")
    for s in PLANS:
        p = geo["plans"][s]
        print(s, "raw", len(p["beams_raw"]), "-> beams", len(p["beams"]), "free ends", p["free_ends"])
    plot(geo)


def plot(geo):
    """Check drawing: grey = DWG beam edges, red = extracted beam centrelines, blue = walls, for each sheet."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    for s, p in geo["plans"].items():
        fig, ax = plt.subplots(figsize=(14, 11))
        for x1, y1, x2, y2 in p["beam_edges"]:
            ax.plot([x1, x2], [y1, y2], color="0.75", lw=0.6)
        for i, (x1, y1, x2, y2) in enumerate(p["beams"]):
            ax.plot([x1, x2], [y1, y2], color="red", lw=1.4, marker="o", ms=2.5)
        for x, y in p["free_ends"]:
            ax.plot(x, y, "x", color="magenta", ms=10, mew=2)
        for w in geo["core_walls"]:
            ax.plot([w["p1"][0], w["p2"][0]], [w["p1"][1], w["p2"][1]], color="blue", lw=w["t"] * 8)
        for b in geo["core_beams"]:
            ax.plot([b["p1"][0], b["p2"][0]], [b["p1"][1], b["p2"][1]], color="orange", lw=1.5)
        for c in geo["columns"]:
            ax.add_patch(plt.Circle((c["x"], c["y"]), 0.4, fill=False, color="k"))
            ax.text(c["x"] + 0.45, c["y"] + 0.3, c["id"], fontsize=7)
        if "slab_outline" in p:
            xs, ys = zip(*(p["slab_outline"] + p["slab_outline"][:1]))
            ax.plot(xs, ys, color="green", lw=1)
        if s in ("basement", "pm000"):
            for q in geo["pilasters"]:
                ax.plot(q["x"], q["y"], "s", color="purple", ms=4)
        ax.set_aspect("equal")
        ax.grid(True, lw=0.3)
        ax.set_title(f"{s}: grey=DWG beam edges, red=extracted beams, blue=walls, orange=lintels, green=slab edge")
        fig.savefig(ROOT / "figures" / f"geom_{s}.png", dpi=110, bbox_inches="tight")
        plt.close(fig)


if __name__ == "__main__":
    main()
