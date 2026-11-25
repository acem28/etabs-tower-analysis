"""Comparison boards for the user's choice (Albanian): typical-floor schemes with their torsion result, and
foundation options drawn on the chosen floor geometry with preliminary volumes.
Usage: uv run python t03_schemes_board.py   -> figures/zgjedhja_katet.png, figures/zgjedhja_themelet.png"""
import importlib
import json
import math
import os
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.path import Path as MPath  # noqa: E402
from matplotlib.patches import Polygon  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DATA, FIGS = ROOT / "data", ROOT / "figures"
# (variant, short name, one-line description)
SCHEMES = json.loads(os.environ.get("SCHEMES", "null")) or [
    ["lw_sr", "L", "3 mure të drejta në krahë (e miratuar më parë)"],
    ["tr", "T1", "skica jote: mure harkore + rreth i mbyllur"],
    ["trp_b", "T2", "rreth i hapur nga jugu (patkua)"],
    ["trp_u", "TU", "shënimet e tua: K30→KW, rreth në 4 copa"],
]


def nf(x):
    return f"{x:,.0f}".replace(",", " ")


def load(v):
    os.environ["VARIANT"] = v
    import s02_build_model as s02
    return importlib.reload(s02)


def rls(v):
    """(r_x/ls, r_y/ls) direct minimum over the floors, or None."""
    for f in ("probe.json", "results_torsion.json"):
        p = DATA / v / f
        if p.exists():
            d = json.loads(p.read_text())
            if "rx_ls_direct" in d:
                return d["rx_ls_direct"], d["ry_ls_direct"]
            if "rx_ls_min" in d:
                return d["rx_ls_min"], d["ry_ls_min"]
    return None


def counts(s):
    g = s.GEO
    wall = sum(math.dist(p, q) for pr in getattr(s, "CURVED_PIERS", {}).values() for p, q in zip(pr["pts"], pr["pts"][1:]))
    if s.LOBE_PIERS:
        xy = s._cols()
        wall = sum(math.dist(xy[a], xy[b]) for a, b in s.LOBE_WALLS)
    return len(g["columns"]), wall


def floors_board():
    import s08_figures as F8
    n = len(SCHEMES)
    cols = min(n, 3)
    rows = math.ceil(n / cols)
    fig, axes = plt.subplots(rows, cols, figsize=(6.2 * cols, 5.6 * rows))
    for ax, (v, name, desc) in zip(np.ravel(axes), SCHEMES):
        s = F8.load(v)
        F8.draw_plan(ax, s, "K02", labels=False)
        ax.set_xlim(-19, 31), ax.set_ylim(-11, 26)
        r = rls(v)
        ncol, wall = counts(s)
        ok = r is not None and min(r) >= 1.0
        col = "#1e8449" if ok else "#c0392b"
        txt = (f"rrotullimi r/ls = {min(r):.2f}  {'✓ kalon' if ok else '✗ < 1.0'}" if r else "rrotullimi: në llogaritje")
        ax.set_title(f"{name} – {desc}", fontsize=10.5, fontweight="bold")
        ax.text(0.5, -0.02, f"{txt}\n{ncol} kolona · {wall:.0f} m mure të reja për kat", transform=ax.transAxes,
                ha="center", va="top", fontsize=10, color=col, fontweight="bold")
        for sp in ax.spines.values():
            sp.set_visible(False)
    for ax in np.ravel(axes)[n:]:
        ax.axis("off")
    fig.suptitle("Skemat e katit tip: zgjidh njërën (jeshile = nuk rrotullohet, kalon kodin)", fontsize=13)
    plt.tight_layout(rect=(0, 0, 1, 0.96))
    out = FIGS / "zgjedhja_katet.png"
    fig.savefig(out, dpi=120, bbox_inches="tight")
    plt.close(fig)
    return out


def raster(poly, h=0.25):
    p = np.asarray(poly)
    xs, ys = np.arange(p[:, 0].min(), p[:, 0].max(), h), np.arange(p[:, 1].min(), p[:, 1].max(), h)
    X, Y = np.meshgrid(xs + h / 2, ys + h / 2)
    pts = np.column_stack([X.ravel(), Y.ravel()])
    return pts[MPath(p).contains_points(pts)], h * h


def dist_to_segments(pts, segs):
    d = np.full(len(pts), np.inf)
    for a, b in segs:
        a, b = np.asarray(a, float), np.asarray(b, float)
        ab = b - a
        t = np.clip(((pts - a) @ ab) / (ab @ ab), 0, 1)
        d = np.minimum(d, np.linalg.norm(pts - (a + t[:, None] * ab), axis=1))
    return d


def foundation_board(v="tr"):
    """Three raft options on the floor geometry of variant v, with preliminary concrete volumes."""
    s = load(v)
    g = s.GEO
    raft = g["basement_wall"]["outer_face"]
    pts, da = raster(raft)
    walls = [(w["p1"], w["p2"]) for w in g["core_walls"]]
    walls += [(p, q) for pr in getattr(s, "CURVED_PIERS", {}).values() for p, q in zip(pr["pts"], pr["pts"][1:])]
    if s.LOBE_PIERS:
        xy = s._cols()
        walls += [(xy[a], xy[b]) for a, b in s.LOBE_WALLS]
    big = [(c["x"], c["y"]) for c in g["columns"] if c.get("group") == "big"]
    colxy = [(c["x"], c["y"]) for c in g["columns"]]
    d_w = dist_to_segments(pts, walls)
    d_b = np.min([np.hypot(*(pts - np.array(c)).T) for c in big], axis=0) if big else np.full(len(pts), np.inf)
    thick = (d_w <= 3.0) | (d_b <= 2.5)                      # F2: 2.50 m under walls / core / big columns
    area = len(pts) * da
    a_thick = thick.sum() * da
    beams = g["plans"]["basement"]["beams"]
    rib_len = sum(math.dist(b[:2], b[2:]) for b in beams)
    opts = [("F1", "Pllakë e njëtrajtshme 2.50 m", "si në zgjidhjen L; e verifikuar për L",
             area * 2.50, None),
            ("F2", "Pllakë 1.80 m, e trashur në 2.50 m\nnën bërthamë, mure dhe kolonat e mëdha",
             "më pak beton; kërkon kontroll shpimi te kolonat dhe kalim të pjerrët 1:1", a_thick * 2.50 + (area - a_thick) * 1.80,
             thick),
            ("F3", "Pllakë 1.50 m + trarë themeli\n1.00 × 2.60 m nën linjat e trarëve",
             "beton më pak, por gërmim më i thellë (trarët poshtë pllakës) dhe kallëpe më shumë",
             area * 1.50 + rib_len * 1.00 * 1.10, None)]
    fig, axes = plt.subplots(1, 3, figsize=(19, 6.6))
    for ax, (key, title, note, vol, mask) in zip(axes, opts):
        ax.add_patch(Polygon(raft, fc="#e8e4dc", ec="k", lw=1))
        if mask is not None:
            ax.scatter(pts[mask, 0], pts[mask, 1], s=1.2, c="#b9770e", marker="s", lw=0)
        if key == "F3":
            for b in beams:
                ax.plot([b[0], b[2]], [b[1], b[3]], color="#b9770e", lw=4.5, solid_capstyle="butt")
        cl = g["basement_wall"]["centreline"]
        ax.plot(*np.array(cl + cl[:1]).T, color="#555", lw=1.5)
        for a, b in walls:
            ax.plot([a[0], b[0]], [a[1], b[1]], color="#c0392b", lw=2.6)
        for c in colxy:
            ax.add_patch(plt.Circle(c, 0.55, fc="#1f4e79", ec="k", lw=0.4, zorder=5))
        ax.set_aspect("equal"), ax.axis("off")
        ax.set_title(f"{key} – {title}", fontsize=10.5, fontweight="bold", wrap=True)
        ax.text(0.5, -0.02, f"betoni ≈ {nf(vol)} m³ ({vol / (area * 2.5) * 100:.0f}% e F1)\n{note}",
                transform=ax.transAxes, ha="center", va="top", fontsize=9.5)
    fig.suptitle(f"Skemat e themelit (pllaka {nf(area)} m², kuota -12.77 m) – vlerësim paraprak, kontrollohet "
                 "plotësisht pas zgjedhjes", fontsize=12.5)
    plt.tight_layout(rect=(0, 0, 1, 0.94))
    out = FIGS / "zgjedhja_themelet.png"
    fig.savefig(out, dpi=120, bbox_inches="tight")
    plt.close(fig)
    return out, {k: round(v_) for k, _, _, v_, _ in opts}


if __name__ == "__main__":
    print(floors_board())
    print(foundation_board(os.environ.get("FOUND_V", "tr")))
