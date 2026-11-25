"""Design T ("trung"): rigid core + curved bearing walls + regular radial beams. Writes data/geometry_T.json
(same schema as geometry.json, plus "curved") and figures/T_geometry.png for checking.

The three lobes of the plan are circles (fitted to the slab outline, residual < 1 mm):
left C(-8.309, -0.430) R 8.92, right C(20.556, -0.430) R 9.06, top C(6.176, 15.020) R 9.12. The facade columns
sit on these circles at ~53 deg spacing, so the regular scheme is a wheel per lobe:
- one column at each lobe centre, a radial beam (spoke) to every facade column, flush chord beams between
  neighbouring facade columns (inside the slab), all 70x40 flush with the waffle slab;
- left and right lobes: a curved RC wall on the facade-column circle, on the side facing the core, split into arms
  where it would run within ~1.2 m of the core (there the corridor ends and the apartment door is); each arm has
  one door (1.2 m) at mid-length, closed above by a deep spandrel; the arm ends are tied to the nearest core corner
  by deep link beams (the "trunk": core + curved walls act together);
- top lobe: the circle R 4.3 of the sketch is a curved wall too (a round room with two doors): without it the top
  lobe has no stiffness and the first analysis (2026-11-08) was torsionally flexible (r/ls 0.69); the ring carries
  the slab inside it, so the top lobe needs no centre column; its spokes run from the ring to the facade columns;
- interior columns of the DWG layout (K2, K3, K5, K6, K13, K15, K16, K18, K21, K23-K25, K27, K28) are removed.
Run: uv run python t01_geometry_T.py   (self-check runs every time: no beam may cross a wall or another beam)
"""
import json
import math
import os
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
G = json.loads((ROOT / "data" / "geometry.json").read_text())
COLS = {c["id"]: (c["x"], c["y"]) for c in G["columns"]}

CL, CR, CT = (-8.309, -0.430), (20.556, -0.430), (6.176, 15.020)
RL = math.dist(CL, COLS["K8"])        # 9.13: circle through the left facade columns
RR = math.dist(CR, COLS["K19"])       # 9.29 (K11 9.26); the right arm runs on 9.26
RR = 9.26
DOOR = 1.20                           # structural opening width of a door in a curved wall (m)
SEG = 1.2                             # wall panel chord (m): sagitta 2 cm on R 9
REMOVED = ["K2", "K3", "K5", "K6", "K13", "K15", "K16", "K18", "K21", "K23", "K24", "K25", "K27", "K28"]
BIG = ["CL", "CR"]                    # side-lobe centre columns: larger tributary areas


def pol(c, r, deg):
    return (c[0] + r * math.cos(math.radians(deg)), c[1] + r * math.sin(math.radians(deg)))


def ang(c, p):
    return math.degrees(math.atan2(p[1] - c[1], p[0] - c[0]))


# ---------------------------------------------------------------- columns
# T_USER (the user's markup of 2026-11-08 on the ETABS plan): K30 and K20 are replaced by facade columns KW / KE where
# the top lobe meets the concave edges (top-lobe circle at 178 / 2 deg); beams KW -> ring and KW -> core corner (and
# the mirror on the right); the ring is four wall pieces (NE, NW, SW, SE) with openings N, W, E (beams over them) and
# a wide opening to the south crossed by a beam, linked to the core.
USER = os.environ.get("T_USER", "0") == "1"
# T_SIDE_RINGS: a closed ring wall (R_RING, two doors) also around the side-lobe centres instead of CL / CR: three
# equal round rooms; spokes start on the rings. Closed cells are what resists torsion (probe b, 2026-11-08).
SIDE_RINGS = os.environ.get("T_SIDE_RINGS", "0") == "1"
if USER:
    REMOVED = REMOVED + ["K30", "K20"]
cols = {k: v for k, v in COLS.items() if k not in REMOVED}
# options (env, for the torsion probes): ring radius, ring open to the south (horseshoe), doors per upper arm, output
R_RING = float(os.environ.get("T_RING_R", "4.30"))
RING_OPEN = os.environ.get("T_RING_OPEN", "0") == "1"
UP_DOORS = int(os.environ.get("T_UP_DOORS", "1"))
OUT_NAME = os.environ.get("T_GEO", "geometry_T.json")
DOWN = (5.97, 7.50)                                      # core corner W2/W3 below the top lobe centre
cols.update({} if SIDE_RINGS else {"CL": CL, "CR": CR})
FACADE = {"L": ["K31", "K1", "K4", "K7", "K8"], "R": ["K19", "K17", "K14", "K12", "K11"],
          "T": ["K30", "K29", "K26", "K22", "K20"]}
if USER:
    cols.update({"KW": pol(CT, 9.30, 178.0), "KE": pol(CT, 9.30, 2.0)})
    FACADE["T"] = ["KW", "K29", "K26", "K22", "KE"]

# ---------------------------------------------------------------- curved walls
# arms: (lobe centre, R, angle from, angle to, end column at "from", end column at "to", door?)
# Left: K8 (-37.4) .. 22 deg and 41 .. K31 (106.6); 22-41 is in front of box A's corner (0.35 m away) = entry.
# Right: K19 (83.9) .. 142 and 187 .. 212 (junction with the bottom re-entrant edge; K11 is 3 m further along the
# facade, so this arm ends free); 142-187 runs along the core face x = 11.72 (W7/W16 close the apartment there).
a_k8, a_k31, a_k19 = ang(CL, COLS["K8"]), ang(CL, COLS["K31"]), ang(CR, COLS["K19"])
# arms: (name, centre, R, from, to, end column at "from", at "to", door centres (deg), closed ring)
# top ring: doors at 232 and 310 deg (towards the lobby, between the spokes); one arm 240 -> 584 deg with a door at
# 310 inside it, and the door at 232 (= 592) closes it
HALF_RING = math.degrees(DOOR / R_RING) / 2
def doors_in(a0, a1, n):
    return [a0 + (a1 - a0) * (i + 1) / (n + 1) for i in range(n)]


ARMS = [("L-low", CL, RL, a_k8, 22.0, "K8", None, [(a_k8 + 22.0) / 2], False),
        ("L-up", CL, RL, 41.0, a_k31, None, "K31", doors_in(41.0, a_k31, UP_DOORS), False),
        ("R-up", CR, RR, a_k19, 142.0, "K19", None, doors_in(a_k19, 142.0, UP_DOORS), False),
        ("R-low", CR, RR, 187.0, 212.0, None, None, [], False),
        ("T-ring", CT, R_RING, 232.0 + HALF_RING, 592.0 - HALF_RING, None, None, [310.0], True)]
if RING_OPEN:   # horseshoe: the south part (close to the core's line, little lever for torsion) is left open
    ARMS[-1] = ("T-ring", CT, R_RING, 310.0 + HALF_RING, 592.0 - HALF_RING, None, None, [], False)
USER_RING = [("T-NE", 33.0, 67.0), ("T-NW", 109.0, 141.0), ("T-SW", 189.0, 220.0), ("T-SE", 320.0, 351.0)]
SIDE_DOORS = {"L-ring": (75.0, 342.0), "R-ring": (110.0, 205.0)}   # between the spokes
if SIDE_RINGS:
    for nm_, c_ in (("L-ring", CL), ("R-ring", CR)):
        d1, d2 = SIDE_DOORS[nm_]
        ARMS.append((nm_, c_, R_RING, d2 + HALF_RING, d2 - HALF_RING + 360.0, None, None,
                     [d1 if d1 > d2 else d1 + 360.0], True))
if USER:
    ARMS[-1:] = [(nm, CT, R_RING, a0_, a1_, None, None, [], False) for nm, a0_, a1_ in USER_RING]
# spokes that land on an arm (panel joints are forced there) and continue to the core as deep links
SPOKE_LINKS = [("L-low", CL, (2.95, 0.0)), ("L-up", CL, (0.0, 7.5)), ("R-up", CR, (11.72, 7.5))] + (
    [] if (RING_OPEN or USER) else [("T-ring", CT, DOWN)])
RING_JOINTS = [ang(CT, cols[f]) % 360 for f in FACADE["T"]]   # top spokes start on the ring


SIDE_JOINTS = {"L-ring": [ang(CL, COLS[f]) % 360 for f in FACADE["L"]] + [ang(CL, t) % 360 for t in ((2.95, 0.0), (0.0, 7.5))],
               "R-ring": [ang(CR, COLS[f]) % 360 for f in FACADE["R"]] + [ang(CR, t) % 360 for t in ((11.72, 7.5), (11.72, 0.0))]}


def ray_circle(c, r, target):
    """Angle where the segment c -> target crosses the circle (c, r)."""
    d = np.subtract(target, c)
    return math.degrees(math.atan2(d[1], d[0]))


def arm_pieces(arm):
    """Piers of an arm (list of angle lists) between its doors."""
    name, c, r, a0, a1, _, _, doors, _ = arm
    forced = [ray_circle(c, r, t) % 360 for nm, cc, t in SPOKE_LINKS if nm == name]
    if name.startswith("T-"):
        forced += RING_JOINTS
    if name in ("L-ring", "R-ring"):
        forced += SIDE_JOINTS[name]
    half = math.degrees(DOOR / r) / 2
    cuts = [a0] + [x for d in sorted(doors) for x in (d - half, d + half)] + [a1]
    spans = list(zip(cuts[::2], cuts[1::2]))
    piers = []
    for s0, s1 in spans:
        n = max(2, math.ceil(abs(s1 - s0) * math.pi / 180 * r / SEG))
        angs = list(np.linspace(s0, s1, n + 1))
        for f in forced:                                # snap the nearest joint onto the spoke (any turn)
            for f_ in (f, f + 360, f - 360):
                if min(s0, s1) + 1 < f_ < max(s0, s1) - 1:
                    i = int(np.argmin([abs(a - f_) for a in angs[1:-1]])) + 1
                    angs[i] = f_
        piers.append(angs)
    return piers


curved = {"piers": {}, "doors": [], "links": [], "arms": {}}
k = 0
arm_ends = {}
for arm in ARMS:
    name, c, r, a0, a1, col0, col1, doors, closed = arm
    piers = arm_pieces(arm)
    curved["arms"][name] = {"c": c, "R": r, "from": a0, "to": a1}
    for j, angs in enumerate(piers):
        k += 1
        pts = [pol(c, r, a) for a in angs]
        if j == 0 and col0:
            pts[0] = cols[col0]
        if j == len(piers) - 1 and col1:
            pts[-1] = cols[col1]
        end_cols = [x for x, at in ((col0, j == 0), (col1, j == len(piers) - 1)) if x and at]
        curved["piers"][f"M{k}"] = {"arm": name, "pts": [list(map(float, p)) for p in pts], "cols": end_cols}
    for i in range(len(piers) - 1):                     # door spandrel: last joint of pier i -> first of i+1
        pa = curved["piers"][f"M{k - len(piers) + 1 + i}"]["pts"][-1]
        pb = curved["piers"][f"M{k - len(piers) + 2 + i}"]["pts"][0]
        curved["doors"].append([*pa, *pb])
    if closed:                                          # ring: the door between the arm's end and its start
        first = curved["piers"][f"M{k - len(piers) + 1}"]["pts"][0]
        curved["doors"].append([*curved["piers"][f"M{k}"]["pts"][-1], *first])
    arm_ends[name] = (pol(c, r, a0), pol(c, r, a1))
if USER:   # beams over the ring's openings N, W, E (deep, as door lintels) and across the south opening (two halves)
    ends = {nm: (curved["piers"][k_]["pts"][0], curved["piers"][k_]["pts"][-1])
            for k_, nm in ((k_, pr["arm"]) for k_, pr in curved["piers"].items()) if nm.startswith("T-")}
    for a_, b_ in (("T-NE", "T-NW"), ("T-NW", "T-SW"), ("T-SE", "T-NE")):
        curved["doors"].append([*ends[a_][1], *ends[b_][0]])
    s0, s1 = ends["T-SW"][1], ends["T-SE"][0]
    S_MID = ((s0[0] + s1[0]) / 2, (s0[1] + s1[1]) / 2)
    curved["doors"] += [[*s0, *S_MID], [*S_MID, *s1]]

# deep links: free arm ends -> nearest core wall end; spokes continue from the arm to a core corner
LINKS = [(arm_ends["L-low"][1], (0.0, 4.7)), (arm_ends["L-up"][0], (0.0, 4.7)),
         (arm_ends["R-up"][1], (11.72, 4.7)), (arm_ends["R-low"][0], (11.72, 0.0))]
LINK_ARM = ["L-low", "L-up", "R-up", "R-low"]
for name, c, target in SPOKE_LINKS:
    a = ray_circle(c, ARMS[[x[0] for x in ARMS].index(name)][2], target)
    LINKS.append((pol(c, ARMS[[x[0] for x in ARMS].index(name)][2], a), target))
    LINK_ARM.append(name)
# T_UP_LINKS (probe): links of the upper arms "deep" (default), "flush" (70x40 in the slab) or "none"
UP_LINKS = os.environ.get("T_UP_LINKS", "deep")
FLUSH_LINKS = [lk for lk, arm in zip(LINKS, LINK_ARM) if arm in ("L-up", "R-up") and UP_LINKS == "flush"]
LINKS = [lk for lk, arm in zip(LINKS, LINK_ARM) if arm not in ("L-up", "R-up") or UP_LINKS == "deep"]
if USER:
    LINKS.append((S_MID, DOWN))                                     # ring -> core (the user's purple line)
curved["links"] = [[*map(float, a), *map(float, b)] for a, b in LINKS]

# ---------------------------------------------------------------- flush beams (70x40) of the tower floors
def ring_start(f):
    """Ring joint where the spoke to facade column f starts: on its radial line, or (opening there) the nearest
    wall-piece end."""
    q = pol(CT, R_RING, ang(CT, cols[f]))
    joints = [pt for pr in curved["piers"].values() if pr["arm"].startswith("T-") for pt in pr["pts"]]
    best = min(joints, key=lambda j: math.dist(j, q))
    return tuple(best) if math.dist(best, q) > 0.05 else q


beams = []
for lobe, centre in (("L", "CL"), ("R", "CR"), ("T", None)):
    for f in FACADE[lobe]:
        if centre and SIDE_RINGS:                                   # side rings: spokes from the ring
            c_ = CL if lobe == "L" else CR
            start = pol(c_, R_RING, ang(c_, cols[f]))
        else:
            start = cols[centre] if centre else ring_start(f)      # top: from the ring wall
        beams.append((start, cols[f]))                              # spokes
    for a, b in zip(FACADE[lobe], FACADE[lobe][1:]):
        beams.append((cols[a], cols[b]))                            # facade chords (dropped below if outside)
for name, c, target in SPOKE_LINKS:                                 # spoke: centre -> arm joint
    if name == "T-ring":
        continue                                                    # no column inside the ring
    r = ARMS[[x[0] for x in ARMS].index(name)][2]
    a_ = ray_circle(c, r, target)
    beams.append((pol(c, R_RING, a_) if SIDE_RINGS else c, pol(c, r, a_)))
if RING_OPEN:                                                       # flush beam across the horseshoe's opening
    beams.append((arm_ends["T-ring"][0], arm_ends["T-ring"][1]))
beams += FLUSH_LINKS
beams += [(pol(CR, R_RING, ang(CR, (11.72, 0.0))) if SIDE_RINGS else CR, (11.72, 0.0)),   # right spoke to the core
          (cols["KW" if USER else "K30"], (0.0, 7.5)),               # sketch diagonals to the core corners
          (cols["KE" if USER else "K20"], (11.72, 7.5)),
          (cols["K9"], (5.18, 0.0)), (cols["K10"], (8.97, 0.0))]    # south columns to the core (DWG)


def inside_slab(p):
    from matplotlib.path import Path as MPath
    return MPath(np.array(G["plans"]["typ"]["slab_outline"])).contains_point(p, radius=-0.05)


def seg_cross(a, b, c, d):
    """Interior intersection point of segments ab and cd (None if they only touch at ends or do not cross)."""
    a, b, c, d = map(np.asarray, (a, b, c, d))
    r, s = b - a, d - c
    den = r[0] * s[1] - r[1] * s[0]
    if abs(den) < 1e-9:
        return None
    t = ((c - a)[0] * s[1] - (c - a)[1] * s[0]) / den
    u = ((c - a)[0] * r[1] - (c - a)[1] * r[0]) / den
    if not (-1e-6 <= t <= 1 + 1e-6 and -1e-6 <= u <= 1 + 1e-6):
        return None
    p = a + t * r
    if min(math.dist(p, q) for q in (a, b, c, d)) < 0.02:   # meeting at a joint (2 cm tolerance) is not a crossing
        return None
    return tuple(p)


def planarize(segs):
    """Split every segment at its crossings with the others (beams must meet at joints in ETABS)."""
    segs = [tuple(map(tuple, s)) for s in segs]
    out = []
    for i, (a, b) in enumerate(segs):
        cuts = [a, b]
        for j, (c, d) in enumerate(segs):
            if i != j:
                p = seg_cross(a, b, c, d)
                if p is not None:
                    cuts.append(p)
        cuts = sorted(set((round(x, 4), round(y, 4)) for x, y in cuts), key=lambda p: math.dist(p, a))
        out += [(p, q) for p, q in zip(cuts, cuts[1:]) if math.dist(p, q) > 0.05]
    return out


beams = [(a, b) for a, b in beams if inside_slab(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2))]
beams = planarize(beams + [((l[0], l[1]), (l[2], l[3])) for l in curved["links"]])
link_set = {tuple(sorted(((round(l[0], 4), round(l[1], 4)), (round(l[2], 4), round(l[3], 4))))) for l in curved["links"]}
beams = [(a, b) for a, b in beams if tuple(sorted((a, b))) not in link_set]   # links stay deep lintels
TOWER_BEAMS = [[*a, *b] for a, b in beams]

# ---------------------------------------------------------------- basement and +-0.00 floors
# the same tower scheme + every DWG beam that does not touch a removed column (extensions to the basement walls)
REM_XY = [COLS[k] for k in REMOVED]


def keep_dwg(b):
    return all(min(math.dist(p, q) for q in REM_XY) > 0.3 for p in (b[:2], b[2:]))


def dedupe(bs):
    out = []
    for b in bs:
        if not any((math.dist(b[:2], o[:2]) < 0.3 and math.dist(b[2:], o[2:]) < 0.3) or
                   (math.dist(b[:2], o[2:]) < 0.3 and math.dist(b[2:], o[:2]) < 0.3) for o in out):
            out.append(b)
    return out


plans = {}
for pl, p in G["plans"].items():
    extra = [b for b in p["beams"] if keep_dwg(b)] if pl in ("pm000", "basement") else []
    plans[pl] = {"slab_outline": p["slab_outline"], "beams": dedupe(TOWER_BEAMS + extra)}

GEO_T = {**{k: v for k, v in G.items() if k not in ("columns", "plans")},
         "columns": [{"id": k, "x": round(float(x), 3), "y": round(float(y), 3), "D": 0.8,
                      "group": "big" if k in BIG else "std"} for k, (x, y) in cols.items()],
         "plans": plans, "curved": curved,
         "lobes": {"L": {"c": CL, "R": RL}, "R": {"c": CR, "R": RR}, "T": {"c": CT, "R": 9.122, "ring": R_RING}}}


# ---------------------------------------------------------------- self-check
def check():
    legs = [(p, q) for pr in curved["piers"].values() for p, q in zip(pr["pts"], pr["pts"][1:])]
    core = [(w["p1"], w["p2"]) for w in G["core_walls"]]
    for b in TOWER_BEAMS + curved["links"] + curved["doors"]:
        for (p, q) in legs + core:
            x = seg_cross(b[:2], b[2:], p, q)
            assert x is None, f"beam {b} crosses wall {p}-{q} at {x}"
    for a, b in beams:
        for c, d in beams:
            if (a, b) != (c, d):
                assert seg_cross(a, b, c, d) is None, f"beams cross: {a}-{b} / {c}-{d}"
    # every wall panel at least 0.9 m from the core faces (no slivers), except the link ends
    for pr in curved["piers"].values():
        for p in pr["pts"]:
            for (q1, q2), w in zip(core, G["core_walls"]):
                q1, q2 = np.array(q1), np.array(q2)
                t = np.clip(np.dot(np.subtract(p, q1), q2 - q1) / np.dot(q2 - q1, q2 - q1), 0, 1)
                assert math.dist(p, q1 + t * (q2 - q1)) > 0.9, (p, w["id"])
    n_cols = len(cols)
    assert n_cols == 31 - len(REMOVED) + (0 if SIDE_RINGS else 2) + (2 if USER else 0), n_cols
    joints = {(round(p[0], 3), round(p[1], 3)) for pr in curved["piers"].values() for p in pr["pts"]}
    for a, b in beams:                                  # a beam end near a wall lands on a wall joint
        for q in (a, b):
            near = min(math.dist(q, j) for j in joints)
            assert near < 1e-3 or near > 0.3, (q, near)
    return len(legs)


def plot():
    import matplotlib.pyplot as plt
    from matplotlib.patches import Polygon
    fig, ax = plt.subplots(figsize=(13, 10))
    ax.add_patch(Polygon(G["plans"]["typ"]["slab_outline"], fc="#f2f2f2", ec="0.4", lw=0.8))
    for w in G["core_walls"]:
        ax.plot(*zip(w["p1"], w["p2"]), color="k", lw=4, solid_capstyle="butt")
    for b in G["core_beams"]:
        ax.plot(*zip(b["p1"], b["p2"]), color="#ff7f0e", lw=2.5)
    for a, b in beams:
        ax.plot([a[0], b[0]], [a[1], b[1]], color="#a0763c", lw=1.6)
    for l in curved["links"]:
        ax.plot([l[0], l[2]], [l[1], l[3]], color="#ff7f0e", lw=3)
    for d in curved["doors"]:
        ax.plot([d[0], d[2]], [d[1], d[3]], color="#ff7f0e", lw=3, ls=":")
    for name, pr in curved["piers"].items():
        p = np.array(pr["pts"])
        ax.plot(p[:, 0], p[:, 1], color="#d62728", lw=4)
        m = p[len(p) // 2]
        ax.annotate(name, m, xytext=(4, 4), textcoords="offset points", color="#d62728", fontsize=9, weight="bold")
    for kk, (x, y) in cols.items():
        big = kk in BIG
        ax.add_patch(plt.Circle((x, y), 0.5 if big else 0.4, fc="#1f4e79" if big else "0.25", ec="k", zorder=5))
        ax.annotate(kk, (x, y), xytext=(5, 5), textcoords="offset points", fontsize=8)
    for c, r in ((CL, RL), (CR, RR), (CT, 9.12), (CT, R_RING)):
        ax.add_patch(plt.Circle(c, r, fill=False, ls="--", lw=0.6, ec="#d62728"))
    ax.set_aspect("equal")
    ax.set_xlim(-19, 31)
    ax.set_ylim(-11, 26)
    ax.set_title("T – bërthamë + mure harkore + trarë rrezorë (kat tip)")
    fig.savefig(ROOT / "figures" / OUT_NAME.replace("geometry_", "").replace(".json", "_geometry.png"), dpi=110,
                bbox_inches="tight")


if __name__ == "__main__":
    n_legs = check()
    (ROOT / "data" / OUT_NAME).write_text(json.dumps(GEO_T, indent=1))
    plot()
    print(f"columns {len(cols)} ({', '.join(BIG)} big); piers {len(curved['piers'])}, wall panels/storey {n_legs}, "
          f"doors {len(curved['doors'])}, links {len(curved['links'])}, tower beams {len(TOWER_BEAMS)}, "
          f"basement beams {len(plans['basement']['beams'])}")
    for kk, pr in curved["piers"].items():
        L = sum(math.dist(p, q) for p, q in zip(pr["pts"], pr["pts"][1:]))
        print(f"  {kk} {pr['arm']:6s} L={L:5.2f} m  end cols {pr['cols']}")
    for l in curved["links"]:
        print(f"  link {math.dist(l[:2], l[2:]):.2f} m  {np.round(l, 2)}")
