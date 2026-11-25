"""Architecture DWG (structure + architecture plans, 2026-11-08) -> data/arch/arch.dxf (headless accoreconsole on a
copy, the user's open AutoCAD is not touched) -> data/arch/arch_items.pkl (per sheet, model coordinates) and overlay
PNGs figures/arch/ov_<k>.png.
Model axes: metres, origin = grid 1 x grid 7. Sheet k (1 = top) has grid 1 at X1 and grid 7 at Y7(k) (found from the
7055 cm dimension line on grid 7 of every sheet).
Run: uv run python z00_arch.py [--re]   (--re: convert the DWG again and re-extract)"""
import json
import math
import pickle
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

import ezdxf
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

ROOT = Path(__file__).resolve().parents[1]
HERE = ROOT / "data" / "arch"
FIG = ROOT / "figures" / "arch"
DWG = ROOT.parent / "DWG e Struktures" / "Tower 21 konstruktiv -planet e strukturave + aRKITEKTURA .dwg"
ACCORE = Path(r"C:\Program Files\Autodesk\AutoCAD 2026\accoreconsole.exe")
X1, Y7_2, DY = 110718.31, -38625.21, 13168.53
SHEETS = {1: "Kati tip me terheqje (+9.975 ...)", 2: "Kati tip (+6.475)", 3: "Kati 0 (+-0.00)",
          4: "Kati -1 (-3.85)", 5: "Kati -2 (-6.825)", 6: "Kati -3 (-9.80)", 7: "Kati -4 (-12.775)"}
LAYERS = {"wall": {"_SAAS_MURE", "Mure"}, "glass": {"XHAM"}, "door": {"DYER", "_SAAS_DYER"},
          "furn": {"MOBILIM", "MOBILIMI", "_SAAS_Mobilim Plan", "_SAAS_Mobilim Sanitar", "SANITARE", "_SAAS_MOBILIM"},
          "col": {"Kolona", "_SAAS_h-kolona"}, "balc": {"-SAAS_h ballkonesh"}, "corr": {"_SAAS_h-korridor"},
          "stair": {"shkalla"}, "car": {"nr siper makinave", "Makina"}}
LAY2KIND = {l: k for k, ls in LAYERS.items() for l in ls}


def convert():
    tmp = Path(tempfile.mkdtemp())
    shutil.copy(DWG, tmp / "in.dwg")
    (tmp / "go.scr").write_text("_.FILEDIA\n0\n_.DXFOUT\nout.dxf\n_V\n2013\n16\n_.QUIT\n_Y\n")
    subprocess.run([str(ACCORE), "/i", str(tmp / "in.dwg"), "/s", str(tmp / "go.scr"), "/l", "en-US"], cwd=tmp,
                   timeout=600, capture_output=True)
    HERE.mkdir(parents=True, exist_ok=True)
    shutil.move(tmp / "out.dxf", HERE / "arch.dxf")
    shutil.rmtree(tmp, ignore_errors=True)


def load():
    return pickle.load(open(HERE / "arch_items.pkl", "rb"))


def y7(k):
    return -24715.43 if k == 1 else Y7_2 - (k - 2) * DY  # sheet 1 sits 7.41 m higher (dimension line, grid 7)


def segs(e, kind=None):
    t = e.dxftype()
    if t == "INSERT":
        try:
            for v in e.virtual_entities():
                lay = v.dxf.layer if v.dxf.layer != "0" else e.dxf.layer
                yield from segs(v, LAY2KIND.get(lay, kind))
        except Exception:
            return
        return
    k = LAY2KIND.get(e.dxf.layer, kind)
    if k is None:
        return
    try:
        if t == "LINE":
            yield k, [(e.dxf.start.x, e.dxf.start.y), (e.dxf.end.x, e.dxf.end.y)]
        elif t in ("LWPOLYLINE", "POLYLINE", "ARC", "CIRCLE", "SPLINE", "ELLIPSE"):
            p = ezdxf.path.make_path(e)
            pts = [(v.x, v.y) for v in p.flattening(2)]
            if len(pts) > 1:
                yield k, pts
        elif t == "HATCH":
            for bp in e.paths:
                p = ezdxf.path.from_hatch_boundary_path(bp)
                pts = [(v.x, v.y) for v in p.flattening(2)]
                if len(pts) > 1:
                    yield k + "_h", pts
    except Exception:
        return


def extract(dxf):
    doc = ezdxf.readfile(dxf)
    out = {k: [] for k in SHEETS}
    for e in doc.modelspace():
        for kind, pts in segs(e):
            cx = sum(p[0] for p in pts) / len(pts)
            cy = sum(p[1] for p in pts) / len(pts)
            if not (X1 - 4000 < cx < X1 + 5500):
                continue
            for k in SHEETS:
                if abs(cy - y7(k)) < 4500:
                    out[k].append((kind, [((x - X1) / 100, (y - y7(k)) / 100) for x, y in pts]))
                    break
    return out


def draw_struct(ax, g, plan="typ", alpha=1.0):
    for b in g["plans"][plan]["beams_raw"]:
        ax.plot([b[0], b[2]], [b[1], b[3]], color="#1f77b4", lw=3.0, alpha=0.35 * alpha, solid_capstyle="butt")
    for w in g["core_walls"]:
        ax.plot([w["p1"][0], w["p2"][0]], [w["p1"][1], w["p2"][1]], color="#d62728", lw=w["t"] * 9, alpha=0.55 * alpha,
                solid_capstyle="butt")
    for b in g["core_beams"]:
        ax.plot([b["p1"][0], b["p2"][0]], [b["p1"][1], b["p2"][1]], color="#ff7f0e", lw=3, alpha=alpha)
    for c in g["columns"]:
        ax.add_patch(plt.Circle((c["x"], c["y"]), c["D"] / 2, fc="#d62728", ec="k", lw=0.5, alpha=0.7 * alpha))
        ax.text(c["x"], c["y"], c["id"], fontsize=5, ha="center", va="center", color="w")


STYLE = {"wall": ("k", 0.7), "wall_h": ("0.35", 0.5), "glass": ("#17becf", 0.6), "door": ("#2ca02c", 0.4),
         "furn": ("0.75", 0.3), "col": ("#9467bd", 0.6), "col_h": ("#9467bd", 0.6), "balc": ("#bcbd22", 0.4),
         "balc_h": ("#bcbd22", 0.4), "stair": ("0.6", 0.3), "car": ("0.8", 0.3), "corr_h": ("#e377c2", 0.3)}


def plot_sheet(ax, items, kinds=None):
    for kind, pts in items:
        if kinds and kind not in kinds:
            continue
        c, lw = STYLE.get(kind, ("0.8", 0.3))
        xs, ys = zip(*pts)
        ax.plot(xs, ys, color=c, lw=lw)


if __name__ == "__main__":
    cache = HERE / "arch_items.pkl"
    if "--re" in sys.argv or not (HERE / "arch.dxf").exists():
        convert()
    if not cache.exists() or "--re" in sys.argv:
        pickle.dump(extract(HERE / "arch.dxf"), open(cache, "wb"))
    FIG.mkdir(parents=True, exist_ok=True)
    items = pickle.load(open(cache, "rb"))
    g = json.load(open(ROOT / "data" / "geometry.json"))
    plan_of = {1: "typ", 2: "p647", 3: "pm000", 4: "basement", 5: "basement", 6: "basement", 7: "basement"}
    for k in SHEETS:
        fig, ax = plt.subplots(figsize=(16, 12))
        plot_sheet(ax, items[k])
        draw_struct(ax, g, plan_of[k])
        ax.set_aspect("equal"); ax.set_xlim(-27, 37); ax.set_ylim(-22, 30); ax.grid(lw=0.2)
        ax.set_title(f"{SHEETS[k]}: arkitektura (zi) + struktura DWG (kuq/blu)")
        fig.savefig(FIG / f"ov_{k}.png", dpi=110, bbox_inches="tight"); plt.close(fig)
        print(k, len(items[k]), {kk: sum(1 for i in items[k] if i[0] == kk) for kk in set(i[0] for i in items[k])})
