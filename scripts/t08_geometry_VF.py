"""Design VF (the user's final typical floor, report/Skema_Vfinal-Kati tip_TOWER21.dwg, 2026-11-08) -> data/geometry_VF.json
(same schema as geometry_T.json) and figures/VF_geometry.png.

The DWG is converted to DXF with AutoCAD's core console (headless; the user's open AutoCAD is not touched) and read by
layer, in the coordinates of the structural DWG's typical sheet (cm, origin OX, OY = grid 1 x grid 7):
  V_KOLONA / V_KOLONA_TE_REJA  columns (circle centre; name = nearest V_EMRA text)
  V_MURE_HARKORE_30            curved bearing walls (bulged polylines, width 30) -> panels <= 1.2 m, with a joint
                               wherever a beam lands on the wall
  V_DYER                       door openings (spandrels hung from the slab, as deep as the core lintels)
  V_TRARE_1m_THELLE            core coupling beams (geometry.json) + any new one drawn by the user
  V_TRARE_DREJTE_100x40 / V_TRARE_HARKORE_100x40   flush 100x40 beams (curved ones -> chords <= 1.25 m)
Core walls and the slab outline are those of geometry.json (checked against the drawing). Basement and +-0.00 floors
get the tower beams plus every DWG beam that does not touch a removed interior column (as design T).
Run: uv run python t08_geometry_VF.py   (self-check: supports, spans, doors on wall ends, no beam crossing a wall)"""
import json
import math
import os
import shutil
import subprocess
from pathlib import Path

import ezdxf
import numpy as np
from ezdxf import path as ezpath

import t01_geometry_T as T

ROOT = Path(__file__).resolve().parents[1]
DWG = ROOT / "report" / "Skema_Vfinal-Kati tip_TOWER21.dwg"
DXF = ROOT / "data" / "vfinal_input.dxf"
ACCORE = Path(r"C:\Program Files\Autodesk\AutoCAD 2026\accoreconsole.exe")
OX, OY = 245254.1831520399, -89057.35807723453
G = T.G
SEG_W, SEG_B, MAX_SPAN = 1.2, 1.25, 6.5
# VF_BB=1 (design-loop fix, 2026-11-08): a D80 column at both ends of every curved wall (barbell walls, as the lobe
# walls of L): the column face is the door jamb, so its centre sits 0.40 m inside the drawn wall end; the door
# spandrel spans between the two column centres. Output geometry_VFbb.json.
BB = os.environ.get("VF_BB", "0") == "1"
# VF_BB_IN: column centre inside the drawn wall end (= its largest radius), VF_BB_GROUP: "big" = the larger column
# bands of s02 (C["col_big"]), VF_OUT: output name (design loop 3: D100 end columns, 0.50 m, geometry_VFbb100.json)
BB_IN = float(os.environ.get("VF_BB_IN", "0.40"))
BB_GROUP = os.environ.get("VF_BB_GROUP", "std")
OUT = os.environ.get("VF_OUT", "geometry_VFbb.json" if BB else "geometry_VF.json")
CORE_SEGS = [(tuple(w["p1"]), tuple(w["p2"])) for w in G["core_walls"]]


def convert():
    """DWG -> DXF (2013) with accoreconsole on a copy (the original may be open in AutoCAD)."""
    tmp = DXF.parent / "_vf_tmp"
    tmp.mkdir(exist_ok=True)
    shutil.copy(DWG, tmp / "in.dwg")
    (tmp / "go.scr").write_text("_.FILEDIA\n0\n_.DXFOUT\nout.dxf\n_V\n2013\n16\n_.QUIT\n_Y\n")
    subprocess.run([str(ACCORE), "/i", str(tmp / "in.dwg"), "/s", str(tmp / "go.scr"), "/l", "en-US"],
                   capture_output=True, timeout=180, cwd=tmp)
    shutil.move(tmp / "out.dxf", DXF)
    shutil.rmtree(tmp)


def m(p):
    return ((p[0] - OX) / 100, (p[1] - OY) / 100)


def dense(e, tol=0.5):
    """Entity -> dense polyline in model metres (0.5 cm sagitta)."""
    return [m(v) for v in ezpath.make_path(e).flattening(tol)]


def plen(p):
    return float(sum(math.dist(a, b) for a, b in zip(p, p[1:])))


def cum(p):
    return np.concatenate([[0.0], np.cumsum([math.dist(a, b) for a, b in zip(p, p[1:])])])


def at(p, s):
    c = cum(p)
    i = int(np.clip(np.searchsorted(c, s) - 1, 0, len(p) - 2))
    t = (s - c[i]) / max(c[i + 1] - c[i], 1e-12)
    return (p[i][0] + t * (p[i + 1][0] - p[i][0]), p[i][1] + t * (p[i + 1][1] - p[i][1]))


def project(p, q):
    """(arc length along polyline p of the point nearest to q, distance)."""
    best, c = (None, 1e9), cum(p)
    for i, (a, b) in enumerate(zip(p, p[1:])):
        a_, b_, q_ = map(np.asarray, (a, b, q))
        L2 = float(np.dot(b_ - a_, b_ - a_))
        t = float(np.clip(np.dot(q_ - a_, b_ - a_) / L2, 0, 1)) if L2 > 0 else 0.0
        d = float(np.linalg.norm(q_ - (a_ + t * (b_ - a_))))
        if d < best[1]:
            best = (c[i] + t * math.sqrt(L2), d)
    return best


def resample(p, seg, forced=()):
    """Points along p: ends + forced arc lengths + equal fill so no chord exceeds seg."""
    L = plen(p)
    s = sorted({0.0, L} | {round(x, 4) for x in forced if 0.02 < x < L - 0.02})
    out = []
    for s0, s1 in zip(s, s[1:]):
        n = max(1, math.ceil((s1 - s0) / seg - 1e-9))
        out += [s0 + (s1 - s0) * i / n for i in range(n)]
    return [at(p, x) for x in out + [L]]


def dist_seg(p, a, b):
    return project([a, b], p)[1]


def read():
    d = ezdxf.readfile(DXF)
    msp = d.modelspace()
    texts = [(e.dxf.text.strip(), m(e.dxf.insert)) for e in msp.query('TEXT[layer=="V_EMRA"]') if len(e.dxf.text) < 6]
    cols = {}
    for e in msp.query('CIRCLE[layer=="V_KOLONA" | layer=="V_KOLONA_TE_REJA"]'):
        c = m(e.dxf.center)
        name = min(texts, key=lambda t: math.dist(t[1], (c[0] + 0.5, c[1] + 0.5)))[0]
        assert name not in cols, name
        cols[name] = T.COLS[name] if name in T.COLS else (round(c[0], 3), round(c[1], 3))
        assert math.dist(cols[name], c) < 0.02, (name, c)
    walls = [dense(e) for e in msp.query('LWPOLYLINE[layer=="V_MURE_HARKORE_30"]')]
    doors = [dense(e) for e in msp.query('*[layer=="V_DYER"]')]
    deep = [dense(e) for e in msp.query('LINE[layer=="V_TRARE_1m_THELLE"]')]
    straight = [dense(e) for e in msp.query('LINE[layer=="V_TRARE_DREJTE_100x40"]')]
    curved = [dense(e) for e in msp.query('*[layer=="V_TRARE_HARKORE_100x40"]')]
    core = [dense(e) for e in msp.query('LWPOLYLINE[layer=="V_BERTHAMA_MURE"]')]
    return cols, walls, doors, deep, straight, curved, core


WALL_TOL, DOOR_TOL = 0.16, (0.35 if BB else 0.15)   # a beam end within half the wall thickness lands on the wall / on a door spandrel


def snap(q, cols, wall_pts, door_pts):
    """Support of a beam end: column centre (0.45 m), wall joint (0.16 m), door spandrel joint (0.15 m) or core wall
    line (0.30 m); None if it rests on another beam (handled by the caller) or on nothing."""
    c = min(cols.values(), key=lambda c: math.dist(c, q))
    if math.dist(c, q) < (max(0.45, BB_IN + 0.05) if BB else 0.45):   # BB: a drawn wall end is now a column centre
        return tuple(c), "col"
    for pts, tol, kind in ((wall_pts, WALL_TOL, "wall"), (door_pts, DOOR_TOL, "door")):
        if pts:
            w = min(pts, key=lambda w: math.dist(w, q))
            if math.dist(w, q) < tol:
                return tuple(w), kind
    a, b = min(CORE_SEGS, key=lambda s: dist_seg(q, *s))
    if dist_seg(q, a, b) < 0.30:
        s, _ = project([a, b], q)
        return at([a, b], s), "core"
    return tuple(q), None


def build():
    cols, walls, doors, deep, straight, curved, core = read()
    assert len(core) == len(G["core_walls"]), len(core)
    for p in core:                                         # the drawn core is geometry.json's
        assert any(math.dist(p[0], w[0]) < 0.02 and math.dist(p[-1], w[1]) < 0.02 or
                   math.dist(p[0], w[1]) < 0.02 and math.dist(p[-1], w[0]) < 0.02 for w in CORE_SEGS), p
    raw = [("straight", p) for p in straight] + [("curved", p) for p in curved]
    beam_ends = [q for _, p in raw for q in (p[0], p[-1])]
    # curved walls: panels <= SEG_W, joints where beams land (within half the wall thickness)
    piers, wall_pts = {}, []
    lobes = {"L": T.CL, "R": T.CR, "T": T.CT}
    end_map = {}                                           # drawn wall end -> pier end (column centre if BB)
    for i, w in enumerate(sorted(walls, key=lambda w: (math.atan2(w[0][1] - 3.75, w[0][0] - 5.86)))):
        if BB:
            L, c_ = plen(w), cum(w)
            a_, b_ = at(w, BB_IN), at(w, L - BB_IN)
            end_map[tuple(w[0])], end_map[tuple(w[-1])] = a_, b_
            cols[f"B{i + 1}a"], cols[f"B{i + 1}b"] = (tuple(round(x, 3) for x in a_), tuple(round(x, 3) for x in b_))
            w = [a_] + [q for q, sq in zip(w, c_) if BB_IN < sq < L - BB_IN] + [b_]
            w = [cols[f"B{i + 1}a"]] + w[1:-1] + [cols[f"B{i + 1}b"]]
        forced = [s for s, d in (project(w, q) for q in beam_ends) if d < WALL_TOL and 0.45 < s < plen(w) - 0.45]
        pts = [tuple(round(x, 4) for x in p) for p in resample(w, SEG_W, forced)]
        lobe = min(lobes, key=lambda k: math.dist(lobes[k], w[len(w) // 2]))
        end_cols = [k for k, c in cols.items() if min(math.dist(c, pts[0]), math.dist(c, pts[-1])) < 0.45]
        piers[f"M{i + 1}"] = {"arm": lobe, "pts": [list(p) for p in pts], "cols": end_cols}
        wall_pts += pts
    ends = [tuple(p) for pr in piers.values() for p in (pr["pts"][0], pr["pts"][-1])]
    # doors: spandrel between two wall ends, split where a beam lands on it; a leftover door is skipped
    door_segs, door_pts, ORPHAN_DOORS[:] = [], [], []
    for dr in doors:
        if BB:                                             # drawn ends -> column centres
            ka = [k for k in end_map if math.dist(k, dr[0]) < 0.03]
            kb = [k for k in end_map if math.dist(k, dr[-1]) < 0.03]
            if ka and kb:
                dr = [tuple(round(x, 3) for x in end_map[ka[0]]), tuple(round(x, 3) for x in end_map[kb[0]])]
        a, b = (min(ends, key=lambda e: math.dist(e, q)) for q in (dr[0], dr[-1]))
        if not (math.dist(a, dr[0]) < 0.03 and math.dist(b, dr[-1]) < 0.03):
            ORPHAN_DOORS.append((tuple(round(x, 3) for x in dr[0]), tuple(round(x, 3) for x in dr[-1])))
            continue
        Ld = math.dist(a, b)
        on = sorted(sq for sq, dq in (project([a, b], q) for q in beam_ends if project(dr, q)[1] < DOOR_TOL)
                    if 0.10 < sq < Ld - 0.10 and dq < DOOR_TOL)          # interior points only
        pts = [a] + [tuple(round(x, 4) for x in at([a, b], s_)) for s_ in on] + [b]
        door_pts += pts[1:-1]
        door_segs += [[*p_, *q_] for p_, q_ in zip(pts, pts[1:])]
    # core beams: geometry.json + new ones drawn on the deep layer
    core_beams = list(G["core_beams"])
    for p in deep:
        if not any(math.dist(p[0], b["p1"]) + math.dist(p[-1], b["p2"]) < 0.03 or
                   math.dist(p[0], b["p2"]) + math.dist(p[-1], b["p1"]) < 0.03 for b in core_beams):
            core_beams.append({"id": f"T-vf{len(core_beams) - len(G['core_beams']) + 1}",
                               "p1": [round(p[0][0], 3), round(p[0][1], 3)],
                               "p2": [round(p[-1][0], 3), round(p[-1][1], 3)], "b": 0.4, "h": 0.4})
    # beams: snap the ends; an end resting on another beam gets a joint on that beam (beam-on-beam, reported)
    members, bad, on_beam = [], [], []
    snaps = []
    for j, (kind, p) in enumerate(raw):
        sj = []
        for q in (p[0], p[-1]):
            pt, k = snap(q, cols, wall_pts, door_pts)
            if k is None:
                hits = [(i, *project(r, q)) for i, (_, r) in enumerate(raw) if i != j]
                i, s_, d_ = min(hits, key=lambda h: h[2])
                if d_ < 0.05 and 0.05 < s_ < plen(raw[i][1]) - 0.05:
                    pt, k = at(raw[i][1], s_), ("beam", i, s_)
                    on_beam.append((kind, tuple(round(x, 2) for x in q), raw[i][0]))
            sj.append((pt, k))
        snaps.append(sj)
    for j, (kind, p) in enumerate(raw):
        (a, ka), (b, kb) = snaps[j]
        if None in (ka, kb):
            bad.append((kind, p[0], p[-1]))
        forced = [k[2] for sj in snaps for _, k in sj if isinstance(k, tuple) and k[1] == j]
        inner = resample(p, SEG_B if kind == "curved" else 1e9, forced)[1:-1]
        members.append({"kind": kind, "pts": [a] + inner + [b], "L": plen(p),
                        "ends": tuple(k if isinstance(k, str) else "beam" for k in (ka, kb))})
    segs = [(tuple(a), tuple(b)) for mb in members for a, b in zip(mb["pts"], mb["pts"][1:])]
    segs = split_t(segs)
    segs = T.planarize(segs)
    tower = [[round(a[0], 4), round(a[1], 4), round(b[0], 4), round(b[1], 4)] for a, b in segs]
    removed = [k for k in T.COLS if k not in cols]
    rem_xy = [T.COLS[k] for k in removed]
    plans = {}
    for pl, p in G["plans"].items():
        extra = ([b for b in p["beams"] if all(min(math.dist(q, r) for r in rem_xy) > 0.3 for q in (b[:2], b[2:]))]
                 if pl in ("pm000", "basement") else [])
        plans[pl] = {"slab_outline": p["slab_outline"], "beams": T.dedupe(tower + extra)}
    geo = {**{k: v for k, v in G.items() if k not in ("columns", "plans", "core_beams")},
           "columns": [{"id": k, "x": round(float(x), 3), "y": round(float(y), 3), "D": 0.8,
                        "group": BB_GROUP if k.startswith("B") else "std"}
                       for k, (x, y) in sorted(cols.items(), key=lambda kv: (kv[0][0], int("".join(ch for ch in kv[0] if ch.isdigit()) or 0), kv[0]))],
           "core_beams": core_beams, "plans": plans,
           "curved": {"piers": piers, "doors": door_segs, "links": [], "arms": {}},
           "lobes": {"L": {"c": T.CL, "R": T.RL}, "R": {"c": T.CR, "R": T.RR}, "T": {"c": T.CT, "R": 9.122}},
           "members": [{"kind": mb["kind"], "L": round(mb["L"], 3), "pts": [[round(x, 4) for x in q] for q in mb["pts"]]}
                       for mb in members]}
    return geo, members, bad, removed, on_beam


ORPHAN_DOORS = []   # drawn doors that are not between two wall ends (reported, not modelled)


def split_t(segs):
    """Split a segment where another segment's end lies on its interior (T-junction), so ETABS shares the joint."""
    ends = {q for s in segs for q in s}
    out = []
    for a, b in segs:
        cuts = [a, b] + [q for q in ends if 0.02 < math.dist(q, a) and 0.02 < math.dist(q, b) and dist_seg(q, a, b) < 0.01]
        cuts = sorted(set(cuts), key=lambda q: math.dist(q, a))
        out += [(p, q) for p, q in zip(cuts, cuts[1:]) if math.dist(p, q) > 0.05]
    return out


def check(geo, members, bad):
    assert not bad, bad
    over = [(mb["kind"], round(mb["L"], 2), mb["pts"][0], mb["pts"][-1]) for mb in members if mb["L"] > MAX_SPAN]
    legs = [(p, q) for pr in geo["curved"]["piers"].values() for p, q in zip(pr["pts"], pr["pts"][1:])]
    for b in geo["plans"]["typ"]["beams"]:
        for p, q in legs + CORE_SEGS:
            assert T.seg_cross(b[:2], b[2:], p, q) is None, ("beam crosses a wall", b, p, q)
    assert len(geo["curved"]["doors"]) > 0 and len(geo["curved"]["piers"]) > 0
    assert min(math.dist(d[:2], d[2:]) for d in geo["curved"]["doors"]) > 0.3, "zero-length door spandrel"
    return over


def plot(geo, over, out):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    from matplotlib.patches import Polygon
    fig, ax = plt.subplots(figsize=(15, 12))
    ax.add_patch(Polygon(geo["plans"]["typ"]["slab_outline"], fc="#f4f4f4", ec="0.5"))
    for w in geo["core_walls"]:
        ax.plot(*zip(w["p1"], w["p2"]), color="k", lw=5)
    for b in geo["core_beams"]:
        ax.plot(*zip(b["p1"], b["p2"]), color="#e67e22", lw=4)
    for b in geo["plans"]["typ"]["beams"]:
        ax.plot([b[0], b[2]], [b[1], b[3]], color="#2e6da4", lw=2)
    for nm, pr in geo["curved"]["piers"].items():
        p = np.array(pr["pts"])
        ax.plot(p[:, 0], p[:, 1], color="#c0392b", lw=6, marker="|", ms=8)
        ax.annotate(nm, p[len(p) // 2], color="#c0392b", fontsize=11, weight="bold", xytext=(5, 5),
                    textcoords="offset points")
    for d in geo["curved"]["doors"]:
        ax.plot([d[0], d[2]], [d[1], d[3]], color="#e67e22", lw=3, ls=":")
    for c in geo["columns"]:
        ax.add_patch(plt.Circle((c["x"], c["y"]), 0.4, fc="#1f4e79" if c["id"][0] in "PR" else "#333", zorder=5))
        ax.annotate(c["id"], (c["x"], c["y"]), xytext=(5, 5), textcoords="offset points", fontsize=8)
    for kind, L, a, b in over:
        ax.plot([a[0], b[0]], [a[1], b[1]], color="red", lw=5, alpha=0.5)
        ax.annotate(f"{L} m > 6.5", ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2), color="red", fontsize=11, weight="bold")
    ax.set_aspect("equal"), ax.set_xlim(-19, 31), ax.set_ylim(-11.5, 26)
    ax.set_title("VF – kati tip nga DWG-ja jote (modeli analitik: panele muri, nyje, trarë të ndarë)")
    fig.savefig(out, dpi=100, bbox_inches="tight")


if __name__ == "__main__":
    if not DXF.exists() or DXF.stat().st_mtime < DWG.stat().st_mtime:
        convert()
    geo, members, bad, removed, on_beam = build()
    over = check(geo, members, bad)
    (ROOT / "data" / OUT).write_text(json.dumps(geo, indent=1))
    plot(geo, over, ROOT / "figures" / OUT.replace("geometry_", "").replace(".json", "_geometry.png"))
    n_pan = sum(len(p["pts"]) - 1 for p in geo["curved"]["piers"].values())
    wl = sum(plen(p["pts"]) for p in geo["curved"]["piers"].values())
    print(f"columns {len(geo['columns'])} (removed {removed}), piers {len(geo['curved']['piers'])} ({wl:.1f} m, "
          f"{n_pan} panels), doors {len(geo['curved']['doors'])}, core beams {len(geo['core_beams'])}, "
          f"tower beam segments {len(geo['plans']['typ']['beams'])}, members {len(members)}")
    print("pier end columns:", {k: v["cols"] for k, v in geo["curved"]["piers"].items() if v["cols"]})
    print("spans over 6.5 m:", over)
    print("doors not between wall ends (skipped):", ORPHAN_DOORS)
    print("beam ends resting on another beam:", on_beam)
    print("member end supports:", sorted({e for mb in members for e in mb["ends"]}))
