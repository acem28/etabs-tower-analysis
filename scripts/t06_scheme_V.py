"""Scheme V (user brief of 2026-11-08): rigid core whose walls are tied by 1.0 m deep beams; wide curved beams
100x40; no beam longer than 6.5 m between its supports (columns, walls, core); curved bearing walls with door
openings. Every lobe is a wheel: a ring of radius r around the lobe centre (wall or curved beam), straight spokes
from the ring to the facade columns, a curved perimeter beam along the facade, deep 1.0 m ties from the ring to the
core corners. The versions differ only in which part of each ring is a wall:
  V1 closed rings, 2 doors | V2 closed rings, 4 doors | V3 half rings on the facade side | V4 the user's sketch:
  half rings facing the core in the side lobes, closed ring in the top lobe.
Where a ring is a beam, a column sits at every spoke / tie node; perimeter bays longer than 6.5 m get a new column.
A span is measured between supports only (a beam resting on a beam does not count as supported).
Run: uv run python t06_scheme_V.py  -> figures/V1..V4_plan.png, figures/V_skemat.png (self-check asserts)"""
import math

import numpy as np

import t01_geometry_T as T

pol, ang = T.pol, T.ang
G, COLS = T.G, T.COLS
MAX_SPAN, DOOR, SEG = 6.5, 1.2, 1.2
CORE_C = (5.86, 3.75)
CORE_SEGS = [(w["p1"], w["p2"]) for w in G["core_walls"]]
LOBES = {"L": dict(c=T.CL, r=5.0, fac=["K8", "K7", "K4", "K1", "K31"], ties=[(0.0, 4.7), (2.95, 0.0)]),
         "R": dict(c=T.CR, r=5.0, fac=["K11", "K12", "K14", "K17", "K19"], ties=[(11.72, 4.7), (11.72, 0.0)]),
         "T": dict(c=T.CT, r=4.5, fac=["K30", "K29", "K26", "K22", "K20"], ties=[(0.0, 7.5), (5.97, 7.5), (11.72, 7.5)])}
PERIM = ["K8", "K7", "K4", "K1", "K31", "K30", "K29", "K26", "K22", "K20", "K19", "K17", "K14", "K12", "K11", "K10",
         "K9"]
EXTRA = [("K30", (0.0, 7.5)), ("K9", (5.18, 0.0)), ("K10", (8.97, 0.0))]   # straight beams to the core
OUTLINE = np.array(G["plans"]["typ"]["slab_outline"])


def core_dir(lobe):
    return ang(LOBES[lobe]["c"], CORE_C)


# version: lobe -> (wall ranges as (from, to) offsets from the core direction in deg, door offsets)
FULL = [(0.0, 360.0)]
VERSIONS = {
    "V1": ("Unaza të mbyllura, 2 dyer", {k: (FULL, [0.0, 180.0]) for k in LOBES}),
    "V2": ("Unaza të mbyllura, 4 dyer", {k: (FULL, [0.0, 90.0, 180.0, 270.0]) for k in LOBES}),
    "V3": ("Gjysmë-unaza nga fasada", {k: ([(90.0, 270.0)], [180.0]) for k in LOBES}),
    "V4": ("Skica jote: harqe nga bërthama + unazë sipër",
           {"L": ([(-90.0, 90.0)], [0.0]), "R": ([(-90.0, 90.0)], [0.0]), "T": (FULL, [0.0, 180.0])}),
}


# ------------------------------------------------------------------ polyline helpers
def plen(p):
    return float(sum(math.dist(a, b) for a, b in zip(p, p[1:])))


def arc(c, r, a0, a1, seg=SEG):
    n = max(1, math.ceil(abs(a1 - a0) * math.pi / 180 * r / seg))
    return [pol(c, r, a) for a in np.linspace(a0, a1, n + 1)]


def at(p, s):
    """Point at arc length s along polyline p."""
    for a, b in zip(p, p[1:]):
        d = math.dist(a, b)
        if s <= d:
            t = s / d
            return (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
        s -= d
    return tuple(p[-1])


def sub(p, s0, s1):
    out, acc = [at(p, s0)], 0.0
    for a, b in zip(p, p[1:]):
        acc += math.dist(a, b)
        if s0 < acc < s1:
            out.append(tuple(b))
    return out + [at(p, s1)]


def outline_path(p, q):
    """Slab-edge path between the points nearest to columns p and q (shorter way round), ends snapped to them."""
    n = len(OUTLINE)
    i, j = (int(np.argmin(np.hypot(*(OUTLINE - np.array(x)).T))) for x in (p, q))
    fwd = [OUTLINE[(i + k) % n] for k in range((j - i) % n + 1)]
    bwd = [OUTLINE[(i - k) % n] for k in range((i - j) % n + 1)]
    mid = min(fwd, bwd, key=plen)
    return [tuple(p)] + [tuple(x) for x in mid[1:-1]] + [tuple(q)]


def dist_seg(p, a, b):
    a, b, p = map(np.asarray, (a, b, p))
    t = np.clip(np.dot(p - a, b - a) / np.dot(b - a, b - a), 0, 1)
    return float(np.linalg.norm(p - (a + t * (b - a))))


# ------------------------------------------------------------------ build one version
def build(spec):
    cols = {k: COLS[k] for k in PERIM}                 # kind by name: K* facade, P* new perimeter, R* ring
    beams, walls, lintels = [], [], []                 # beams: (kind, pts) kind in curved / straight / deep
    # perimeter: curved beam along the facade, a new column wherever a bay is longer than MAX_SPAN
    np_ = 0
    for a, b in zip(PERIM, PERIM[1:] + PERIM[:1]):
        lobe = next((k for k, v in LOBES.items() if a in v["fac"] and b in v["fac"]
                     and abs(math.dist(v["c"], COLS[a]) - math.dist(v["c"], COLS[b])) < 0.3), None)
        if lobe:
            c = LOBES[lobe]["c"]
            r = (math.dist(c, COLS[a]) + math.dist(c, COLS[b])) / 2
            a0, a1 = ang(c, COLS[a]), ang(c, COLS[b])
            a1 = a0 + ((a1 - a0 + 180) % 360 - 180)
            path = [COLS[a]] + arc(c, r, a0, a1)[1:-1] + [COLS[b]]
        else:
            path = outline_path(COLS[a], COLS[b])
        L = plen(path)
        n = math.ceil(L / MAX_SPAN - 1e-9)
        cuts = [L * i / n for i in range(n + 1)]
        for s0, s1 in zip(cuts, cuts[1:]):
            beams.append(("curved", sub(path, s0, s1)))
        for s in cuts[1:-1]:
            np_ += 1
            cols[f"P{np_}"] = at(path, s)
    # rings
    for lobe, v in LOBES.items():
        c, r = v["c"], v["r"]
        ranges, door_offs = spec[lobe]
        cd = core_dir(lobe)
        nodes = sorted({ang(c, COLS[f]) % 360 for f in v["fac"]} | {ang(c, t) % 360 for t in v["ties"]})

        def snap(a):
            near = min(nodes, key=lambda n_: abs((a - n_ + 180) % 360 - 180))
            return near if abs((a - near + 180) % 360 - 180) < 15 else a % 360

        closed = ranges == FULL
        wr = [] if closed else [(snap(cd + w0), snap(cd + w1)) for w0, w1 in ranges]

        def in_wall(a):
            return closed or any((a - w0) % 360 < (w1 - w0) % 360 for w0, w1 in wr)

        # doors: centre of the free arc between two nodes nearest to each requested direction
        gaps = [(n0, n1 if n1 > n0 else n1 + 360) for n0, n1 in zip(nodes, nodes[1:] + nodes[:1])]
        half = math.degrees(DOOR / r) / 2
        doors = []
        for off in door_offs:
            want = (cd + off) % 360
            ok = [g for g in gaps if (g[1] - g[0]) * math.pi / 180 * r > DOOR + 0.8 and in_wall((g[0] + g[1]) / 2 % 360)]
            g = min(ok, key=lambda g: abs(((g[0] + g[1]) / 2 - want + 180) % 360 - 180))
            doors.append(((g[0] + g[1]) / 2) % 360)
        brk = sorted(set(nodes) | {x % 360 for w in wr for x in w} | {(d + s * half) % 360 for d in doors for s in (-1, 1)})
        pieces = []
        for a0, a1 in zip(brk, brk[1:] + [brk[0] + 360]):
            m = ((a0 + a1) / 2) % 360
            kind = ("door" if any(abs((m - d + 180) % 360 - 180) < half for d in doors)
                    else "wall" if in_wall(m) else "beam")
            pieces.append([kind, a0, a1])
        # rotate so the list starts at a kind change, then merge runs of the same kind
        k0 = next((i for i in range(len(pieces)) if pieces[i][0] != pieces[i - 1][0]), 0)
        pieces = pieces[k0:] + [[k, a0 + 360, a1 + 360] for k, a0, a1 in pieces[:k0]]
        runs = []
        for k, a0, a1 in pieces:
            if runs and runs[-1][0] == k:
                runs[-1][2] = a1
            else:
                runs.append([k, a0, a1])
        beam_nodes = []
        for k, a0, a1 in runs:
            if k == "wall":
                angs = [a0] + [n_ + 360 * j for n_ in nodes for j in (0, 1, 2) if a0 + 0.5 < n_ + 360 * j < a1 - 0.5] + [a1]
                pts = []
                for x0, x1 in zip(sorted(angs), sorted(angs)[1:]):
                    pts += arc(c, r, x0, x1)[(1 if pts else 0):]
                walls.append((lobe, pts))
            elif k == "door":
                lintels.append(arc(c, r, a0, a1))
            else:
                inner = sorted(n_ + 360 * j for n_ in nodes for j in (0, 1, 2) if a0 + 0.5 < n_ + 360 * j < a1 - 0.5)
                sup = [a0] + inner + [a1]
                for x0, x1 in list(zip(sup, sup[1:])):              # long ring bay: a column at mid-arc
                    n = math.ceil((x1 - x0) * math.pi / 180 * r / MAX_SPAN - 1e-9)
                    inner += [x0 + (x1 - x0) * i / n for i in range(1, n)]
                inner.sort()
                sup = [a0] + inner + [a1]
                beam_nodes += inner
                for x0, x1 in zip(sup, sup[1:]):
                    beams.append(("curved", arc(c, r, x0, x1)))
        for i, a in enumerate(sorted(set(round(x % 360, 4) for x in beam_nodes))):
            cols[f"R{lobe}{i + 1}"] = pol(c, r, a)
        for f in v["fac"]:
            beams.append(("straight", [pol(c, r, ang(c, COLS[f])), COLS[f]]))
        for t in v["ties"]:
            beams.append(("deep", [pol(c, r, ang(c, t)), t]))
    for f, t in EXTRA:
        beams.append(("straight", [COLS[f], t]))
    # concave bottom edge: the new perimeter column(s) between K8-K9 and K10-K11 tie to the nearest core corner
    corners = [(2.95, 0.0), (11.72, 0.0)]
    for k, p in list(cols.items()):
        if k.startswith("P") and p[1] < -1.0 and 0.0 < p[0] < 14.0:
            t = min(corners, key=lambda q: math.dist(q, p))
            beams.append(("straight", [p, t]))
    return cols, beams, walls, lintels


def supported(p, cols, walls):
    return (min(math.dist(p, q) for q in cols.values()) < 0.45
            or any(min(math.dist(p, q) for q in w) < 0.05 for _, w in walls)
            or min(dist_seg(p, a, b) for a, b in CORE_SEGS) < 0.05)


def stats(cols, beams, walls, lintels):
    spans = [plen(p) for k, p in beams]
    unsup = [p for k, p in beams for q in (p[0], p[-1]) if not supported(q, cols, walls)]
    wall_len = sum(plen(w) for _, w in walls)
    n_int = sum(1 for k in cols if k.startswith("R"))
    return dict(max_span=max(spans), over=sum(s > MAX_SPAN + 1e-6 for s in spans), unsup=len(unsup),
                n_cols=len(cols), n_int=n_int, n_perim=len(cols) - n_int, wall=wall_len, doors=len(lintels))


def check():
    for v, (_, spec) in VERSIONS.items():
        s = stats(*build(spec))
        assert s["over"] == 0 and s["unsup"] == 0, (v, s)


# ------------------------------------------------------------------ drawing
COL_C = {"curved": "#2e6da4", "straight": "#a0763c", "deep": "#e67e22"}


def draw(ax, v, labels=True):
    from matplotlib.patches import Circle, Polygon
    title, spec = VERSIONS[v]
    cols, beams, walls, lintels = build(spec)
    s = stats(cols, beams, walls, lintels)
    ax.add_patch(Polygon(OUTLINE, fc="#f4f4f4", ec="0.55", lw=0.8))
    for b in G["core_beams"]:
        ax.plot(*zip(b["p1"], b["p2"]), color=COL_C["deep"], lw=4, solid_capstyle="butt")
    for w in G["core_walls"]:
        ax.plot(*zip(w["p1"], w["p2"]), color="k", lw=5 if w["t"] >= 0.4 else 3, solid_capstyle="butt")
    for k, p in beams:
        p = np.array(p)
        ax.plot(p[:, 0], p[:, 1], color=COL_C[k], lw={"curved": 3.2, "straight": 2.2, "deep": 4.5}[k],
                solid_capstyle="butt", zorder=2)
        if labels:
            L = plen(p)
            m = at(p, L / 2)
            ax.text(*m, f"{L:.1f}", fontsize=6.5, ha="center", va="center", zorder=6,
                    color="#c0392b" if L > MAX_SPAN else "#333",
                    bbox=dict(boxstyle="round,pad=0.1", fc="white", ec="none", alpha=0.8))
    for _, w in walls:
        w = np.array(w)
        ax.plot(w[:, 0], w[:, 1], color="#c0392b", lw=6, solid_capstyle="butt", zorder=3)
    for d in lintels:
        d = np.array(d)
        ax.plot(d[:, 0], d[:, 1], color=COL_C["deep"], lw=2.5, ls=(0, (1, 1)), zorder=3)
    for k, (x, y) in cols.items():
        fc = "#1f4e79" if k.startswith("R") else "#7f8c8d" if k.startswith("P") else "#333"
        ax.add_patch(Circle((x, y), 0.42, fc=fc, ec="k", lw=0.4, zorder=5))
    ax.set_aspect("equal")
    ax.set_xlim(-19, 31), ax.set_ylim(-11.5, 26)
    ax.axis("off")
    return s


def legend(fig, y=0.015):
    import matplotlib.lines as ml
    h = [ml.Line2D([], [], color="k", lw=5, label="mure bërthame"),
         ml.Line2D([], [], color=COL_C["deep"], lw=4.5, label="trarë të thellë 1.0 m (bërthamë + lidhje)"),
         ml.Line2D([], [], color="#c0392b", lw=6, label="mur harkor mbajtës"),
         ml.Line2D([], [], color=COL_C["deep"], lw=2.5, ls=(0, (1, 1)), label="derë (tra 1.0 m sipër)"),
         ml.Line2D([], [], color=COL_C["curved"], lw=3.2, label="tra harkor 100×40"),
         ml.Line2D([], [], color=COL_C["straight"], lw=2.2, label="tra i drejtë 100×40"),
         ml.Line2D([], [], marker="o", ls="", mfc="#333", mec="k", ms=8, label="kolonë ekzistuese"),
         ml.Line2D([], [], marker="o", ls="", mfc="#7f8c8d", mec="k", ms=8, label="kolonë e re në fasadë"),
         ml.Line2D([], [], marker="o", ls="", mfc="#1f4e79", mec="k", ms=8, label="kolonë e re brenda")]
    fig.legend(handles=h, loc="lower center", ncol=5, fontsize=9.5, frameon=False, bbox_to_anchor=(0.5, y))


def summary(s):
    return (f"{s['n_cols']} kolona ({s['n_perim']} në fasadë, {s['n_int']} brenda) · {s['wall']:.0f} m mure "
            f"harkore/kat · {s['doors']} dyer · tra më i gjatë {s['max_span']:.2f} m")


if __name__ == "__main__":
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    check()
    ROOT = T.ROOT
    for v, (title, _) in VERSIONS.items():
        fig, ax = plt.subplots(figsize=(15, 12))
        s = draw(ax, v)
        ax.set_title(f"{v} – {title}", fontsize=17, fontweight="bold")
        fig.text(0.5, 0.075, summary(s), ha="center", fontsize=12)
        legend(fig)
        fig.savefig(ROOT / "figures" / f"{v}_plan.png", dpi=110, bbox_inches="tight")
        plt.close(fig)
        print(v, summary(s))
    fig, axes = plt.subplots(2, 2, figsize=(20, 18.5))
    for ax, v in zip(axes.ravel(), VERSIONS):
        s = draw(ax, v, labels=False)
        ax.set_title(f"{v} – {VERSIONS[v][0]}", fontsize=15, fontweight="bold")
        ax.text(0.5, 0.0, summary(s), transform=ax.transAxes, ha="center", va="top", fontsize=11, fontweight="bold")
    fig.suptitle("TOWER21 – skema V: bërthamë e fortë + trarë 1.0 m, trarë harkorë 100×40, asnjë tra mbi 6.5 m, "
                 "mure harkore me dyer", fontsize=15)
    legend(fig, 0.0)
    plt.tight_layout(rect=(0, 0.05, 1, 0.97), h_pad=4)
    fig.savefig(ROOT / "figures" / "V_skemat.png", dpi=100, bbox_inches="tight")
    print("ok")
