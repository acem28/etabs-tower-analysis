"""Concept D ("korniza + mure të shpërndara", from the four-concept sheet of 2026-11-08) on the real plan:
- every lobe has an inner ring R 4.5 m around its centre; a column at each lobe centre (CL, CR, CT, larger);
- spokes from each centre to every facade column, split at the ring; ring beams between the spoke nodes;
- curved RC walls on the outer third of each ring (towards the facade, 120 deg), with one door in the middle:
  left lobe 120-240 deg, right lobe -60..60 deg, top lobe 30-150 deg (door at 70 deg, clear of the K26 spoke);
- a column at every other ring node; the core is tied to the rings by flush 70x40 beams; no walls near the core.
Facade columns kept as in T (17); DWG interior columns removed. Same schema as geometry_T.json.
Run: uv run python t05_geometry_D.py   -> data/geometry_D.json, figures/D_geometry.png"""
import json
import math
from pathlib import Path

import numpy as np

import t01_geometry_T as T   # helpers (pol, ang, planarize, seg_cross, inside_slab, keep_dwg, dedupe), lobe data

ROOT = Path(__file__).resolve().parents[1]
G = T.G
R_IN = 4.50
DOOR = T.DOOR
LOBES = {"L": (T.CL, "CL", ["K31", "K1", "K4", "K7", "K8"], [(0.0, 7.5), (2.95, 0.0)], (120.0, 240.0), 180.0),
         "R": (T.CR, "CR", ["K19", "K17", "K14", "K12", "K11"], [(11.72, 7.5), (11.72, 0.0)], (-60.0, 60.0), 0.0),
         "T": (T.CT, "CT", ["K30", "K29", "K26", "K22", "K20"], [T.DOWN], (30.0, 150.0), 70.0)}
FACADE_KEEP = ["K1", "K4", "K7", "K8", "K31", "K11", "K12", "K14", "K17", "K19", "K22", "K26", "K29", "K20", "K30",
               "K9", "K10"]
pol, ang = T.pol, T.ang


def within(a, lo, hi):
    a = (a - lo) % 360
    return a <= (hi - lo) % 360 or abs(hi - lo) >= 360


cols = {k: T.COLS[k] for k in FACADE_KEEP}
beams, piers, doors = [], {}, []
k = 0
for lobe, (c, cname, facade, core_pts, (w0, w1), door) in LOBES.items():
    cols[cname] = c
    targets = [(T.COLS[f], f) for f in facade] + [(q, None) for q in core_pts]
    nodes = {}
    for q, f in targets:
        a = ang(c, q) % 360
        nodes[a] = pol(c, R_IN, a)
        beams.append((c, nodes[a]))                                  # centre -> ring
        beams.append((nodes[a], q))                                  # ring -> facade column / core corner
    half = math.degrees(DOOR / R_IN) / 2
    spans = [(w0, door - half), (door + half, w1)]
    wall_nodes = []
    for s0, s1 in spans:                                             # two wall pieces, joints at spoke nodes
        n = max(2, math.ceil((s1 - s0) * math.pi / 180 * R_IN / T.SEG))
        angs = list(np.linspace(s0, s1, n + 1))
        for a in nodes:
            for a_ in (a, a - 360, a + 360):
                if s0 + 1 < a_ < s1 - 1:
                    i = int(np.argmin([abs(x - a_) for x in angs[1:-1]])) + 1
                    angs[i] = a_
        k += 1
        piers[f"M{k}"] = {"arm": f"D-{lobe}", "pts": [list(map(float, pol(c, R_IN, a))) for a in angs], "cols": []}
        wall_nodes += [a % 360 for a in angs]
    doors.append([*piers[f"M{k - 1}"]["pts"][-1], *piers[f"M{k}"]["pts"][0]])
    # ring beams between consecutive nodes outside the walls (nodes = spoke nodes + the two wall ends)
    ring = sorted(set([round(a % 360, 4) for a in nodes] + [w0 % 360, w1 % 360]))
    for a, b in zip(ring, ring[1:] + [ring[0] + 360]):
        mid = (a + b) / 2
        if not within(mid % 360, w0 % 360, w1 % 360):
            m = max(1, round((b - a) * math.pi / 180 * R_IN / 2.5))      # chords of <= ~2.5 m
            angs = np.linspace(a, b, m + 1)
            pts = [pol(c, R_IN, x) for x in angs]
            beams += list(zip(pts, pts[1:]))
    # a column on every ring node outside the walls, every other one
    free = [a for a in sorted(nodes) if not within(a, w0 % 360, w1 % 360)]
    for i, a in enumerate(free):
        if i % 2 == 0:
            cols[f"R{lobe}{i + 1}"] = pol(c, R_IN, a)
    for fa, fb in zip(facade, facade[1:]):
        beams.append((T.COLS[fa], T.COLS[fb]))                       # facade chords (dropped if outside the slab)
beams += [(T.COLS["K9"], (5.18, 0.0)), (T.COLS["K10"], (8.97, 0.0)),
          (T.COLS["K30"], (0.0, 7.5)), (T.COLS["K20"], (11.72, 7.5))]
beams = [(a, b) for a, b in beams if T.inside_slab(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2))]
beams = T.planarize(beams)
TOWER_BEAMS = [[*a, *b] for a, b in beams]

REMOVED = [kk for kk in T.COLS if kk not in FACADE_KEEP]
REM_XY = [T.COLS[kk] for kk in REMOVED]
plans = {}
for pl, p in G["plans"].items():
    extra = ([b for b in p["beams"] if all(min(math.dist(q, r) for r in REM_XY) > 0.3 for q in (b[:2], b[2:]))]
             if pl in ("pm000", "basement") else [])
    plans[pl] = {"slab_outline": p["slab_outline"], "beams": T.dedupe(TOWER_BEAMS + extra)}
BIG = ["CL", "CR", "CT"]
GEO_D = {**{kk: v for kk, v in G.items() if kk not in ("columns", "plans")},
         "columns": [{"id": kk, "x": round(float(x), 3), "y": round(float(y), 3), "D": 0.8,
                      "group": "big" if kk in BIG else "std"} for kk, (x, y) in cols.items()],
         "plans": plans, "curved": {"piers": piers, "doors": doors, "links": [], "arms": {}},
         "lobes": {"L": {"c": T.CL, "R": T.RL}, "R": {"c": T.CR, "R": T.RR}, "T": {"c": T.CT, "R": 9.122, "ring": R_IN}}}


def check():
    legs = [(p, q) for pr in piers.values() for p, q in zip(pr["pts"], pr["pts"][1:])]
    for b in TOWER_BEAMS:
        for p, q in legs + [(w["p1"], w["p2"]) for w in G["core_walls"]]:
            assert T.seg_cross(b[:2], b[2:], p, q) is None, (b, p, q)
    joints = {(round(p[0], 3), round(p[1], 3)) for pr in piers.values() for p in pr["pts"]}
    for b in TOWER_BEAMS:
        for q in (b[:2], b[2:]):
            near = min(math.dist(q, j) for j in joints)
            assert near < 1e-3 or near > 0.3, (q, near)


if __name__ == "__main__":
    check()
    (ROOT / "data" / "geometry_D.json").write_text(json.dumps(GEO_D, indent=1))
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Polygon
    fig, ax = plt.subplots(figsize=(13, 10))
    ax.add_patch(Polygon(G["plans"]["typ"]["slab_outline"], fc="#f2f2f2", ec="0.4"))
    for w in G["core_walls"]:
        ax.plot(*zip(w["p1"], w["p2"]), color="k", lw=4)
    for a, b in beams:
        ax.plot([a[0], b[0]], [a[1], b[1]], color="#a0763c", lw=1.4)
    for nm, pr in piers.items():
        p = np.array(pr["pts"])
        ax.plot(p[:, 0], p[:, 1], color="#d62728", lw=4)
        ax.annotate(nm, p[len(p) // 2], color="#d62728", weight="bold")
    for d in doors:
        ax.plot([d[0], d[2]], [d[1], d[3]], color="#ff7f0e", lw=3, ls=":")
    for kk, (x, y) in cols.items():
        ax.add_patch(plt.Circle((x, y), 0.5 if kk in BIG else 0.4, fc="#1f4e79" if kk in BIG else "0.25", zorder=5))
        ax.annotate(kk, (x, y), xytext=(4, 4), textcoords="offset points", fontsize=7)
    ax.set_aspect("equal"), ax.set_xlim(-19, 31), ax.set_ylim(-11, 26)
    ax.set_title("D – korniza + mure harkore në anën e jashtme të krahëve (kat tip)")
    fig.savefig(ROOT / "figures" / "D_geometry.png", dpi=110, bbox_inches="tight")
    print(f"columns {len(cols)}, piers {len(piers)}, panels/storey {sum(len(p['pts']) - 1 for p in piers.values())}, "
          f"tower beams {len(TOWER_BEAMS)}")
    for nm, pr in piers.items():
        print(nm, pr["arm"], round(sum(math.dist(a, b) for a, b in zip(pr["pts"], pr["pts"][1:])), 2))
