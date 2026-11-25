"""Structural drawings of scheme A (pa ndërhyrje, variant paf) -> DXF and DWG in "PA design/04_DWG_Strukturore".
Units cm, in the coordinates of the structural DWG's typical sheet (XREF at 0,0 lands on it), A1 sheets at 1:100.
Sheets: K-01 foundation, K-02 basements, K-03 ±0.00, K-04 +6.47, K-05 typical floor, K-06 levels and section,
K-07 column schedule, K-08 wall schedule. Section bands come from s02 (the model), bars from the checks of the
final run (data/paf). DWG by AutoCAD's core console (headless). Albanian texts. Scheme A has no curved walls: the
facade columns P1-P13 are planted on transfer beams at ±0.00, a perimeter band 100x70 and belts 60x140 (behind the
green facade bands) run along the slab edge.
Usage: uv run python t09_drawings.py   (self-check: every sheet has its walls / columns, DWG files exist)"""
import math
import os
import shutil
import subprocess
from pathlib import Path

os.environ["VARIANT"] = os.environ.get("PA_VARIANT", "paf4")   # final variant (s15_report_PA.FINAL)
import ezdxf  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from ezdxf.enums import TextEntityAlignment as TA  # noqa: E402
from shapely.geometry import LineString, Point, Polygon as SPoly  # noqa: E402
from shapely.ops import unary_union  # noqa: E402

import s02_build_model as S  # noqa: E402

ROOT = S.ROOT
ACE = ROOT.parent / "PA design"
OUT = ACE / "04_DWG_Strukturore"
DATA = ROOT / "data" / S.VARIANT
ACCORE = Path(r"C:\Program Files\Autodesk\AutoCAD 2026\accoreconsole.exe")
OX, OY = 245254.1831520399, -89057.35807723453
GEO = S.GEO
DATE = "2026-11-09"
DISCLAIMER = "Studim projektimi. Nuk eshte per ndertim pa kontrollin dhe firmen e inxhinierit te licencuar."
LAYERS = {  # name: (ACI colour, lineweight 1/100 mm, linetype)
    "S_KORNIZA": (7, 50, "CONTINUOUS"), "S_TEKST": (7, 25, "CONTINUOUS"), "S_AKSE": (1, 18, "CENTER"),
    "S_SOLETA": (8, 25, "CONTINUOUS"), "S_HAPJE": (8, 18, "CONTINUOUS"), "S_BERTHAMA": (7, 50, "CONTINUOUS"),
    "S_KOLONA_RE": (3, 50, "CONTINUOUS"), "S_MURE_BODRUM": (8, 50, "CONTINUOUS"), "S_KOLONA": (5, 50, "CONTINUOUS"),
    "S_TRARE_70x40": (42, 25, "DASHED"), "S_TRARE_1m": (30, 35, "DASHDOT"), "S_THEMEL": (3, 50, "CONTINUOUS"),
    "S_BREZ_100x70": (4, 35, "DASHED"), "S_BREZ_60x140": (6, 50, "DASHED"), "S_TRANSFER": (1, 50, "DASHED"),
    "S_HATCH": (8, 13, "CONTINUOUS"), "S_DIM": (2, 18, "CONTINUOUS"), "S_TABELA": (7, 25, "CONTINUOUS"),
}
CLS = {35: "C35/45", 45: "C45/55", 50: "C50/60", 60: "C60/75"}
A1 = (84.1, 59.4)                       # m at 1:100
FRAME_LL = (-23.0, -17.0)               # lower-left of the A1 frame (model m)


def cad(s):
    """AutoCAD control codes for the special characters of TEXT (diameter, plus-minus, degree)."""
    return str(s).replace("Ø", "%%c").replace("±", "%%p").replace("°", "%%d")


def P(p):
    return (p[0] * 100 + OX, p[1] * 100 + OY)


class Sheet:
    def __init__(self, no, title, subtitle=""):
        self.no, self.title, self.subtitle = no, title, subtitle
        self.doc = ezdxf.new("R2018", setup=True)
        self.doc.header["$INSUNITS"] = 5
        self.doc.header["$LTSCALE"] = 50
        for n, (c, lw, lt) in LAYERS.items():
            self.doc.layers.add(n, color=c, lineweight=lw, linetype=lt)
        self.msp = self.doc.modelspace()
        self.counts = {}

    def _n(self, layer):
        self.counts[layer] = self.counts.get(layer, 0) + 1

    def pline(self, pts, layer, close=False, width=None):
        a = {"layer": layer}
        if width:
            a["const_width"] = width * 100
        self.msp.add_lwpolyline([P(p) for p in pts], close=close, dxfattribs=a)
        self._n(layer)

    def line(self, a, b, layer):
        self.msp.add_line(P(a), P(b), dxfattribs={"layer": layer})

    def shape(self, geom, layer, hatch=None, scale=15):
        """Shapely (Multi)Polygon -> closed outlines (+ hatch)."""
        polys = getattr(geom, "geoms", [geom])
        for g in polys:
            if g.is_empty or g.area < 1e-4:
                continue
            rings = [list(g.exterior.coords)] + [list(r.coords) for r in g.interiors]
            for r in rings:
                self.pline(r, layer, close=True)
            if hatch:
                h = self.msp.add_hatch(color=256, dxfattribs={"layer": "S_HATCH"})
                if hatch == "SOLID":
                    h.set_solid_fill(color=8)
                else:
                    h.set_pattern_fill(hatch, scale=scale)
                for i, r in enumerate(rings):
                    h.paths.add_polyline_path([P(p) for p in r], is_closed=True, flags=1 if i == 0 else 0)

    def circle(self, c, d, layer, fill=True):
        self.msp.add_circle(P(c), d * 50, dxfattribs={"layer": layer})
        if fill:
            h = self.msp.add_hatch(color=256, dxfattribs={"layer": layer})
            h.set_pattern_fill("ANSI31", scale=10)
            h.paths.add_edge_path().add_arc(P(c), d * 50, 0, 360)
        self._n(layer)

    def text(self, p, s, h=0.25, layer="S_TEKST", align=TA.MIDDLE_CENTER, rot=0.0):
        s = cad(s)
        t = self.msp.add_text(s, height=h * 100, rotation=rot, dxfattribs={"layer": layer})
        t.set_placement(P(p), align=align)

    def mtext(self, p, s, h=0.25, width=20.0, layer="S_TEKST"):
        m = self.msp.add_mtext(s, dxfattribs={"layer": layer, "char_height": h * 100, "width": width * 100})
        m.set_location(P(p))

    def dim(self, a, b, base, angle=0.0):
        ov = {"dimtxt": 22, "dimasz": 15, "dimexo": 10, "dimexe": 10, "dimdec": 0, "dimgap": 6, "dimclrt": 2}
        d = self.msp.add_linear_dim(base=P(base), p1=P(a), p2=P(b), angle=angle, dimstyle="EZDIM", override=ov,
                                    dxfattribs={"layer": "S_DIM"})
        d.render()

    def rdim(self, c, r, ang):
        ov = {"dimtxt": 22, "dimasz": 15, "dimdec": 0, "dimgap": 6}
        d = self.msp.add_radius_dim(center=P(c), radius=r * 100, angle=ang, dimstyle="EZ_RADIUS", override=ov,
                                    dxfattribs={"layer": "S_DIM"})
        d.render()

    def table(self, x, y, rows, widths, h=0.6, th=0.22, head=True):
        """Grid table, top-left at (x, y) in model m; returns the bottom y."""
        W = sum(widths)
        for i, row in enumerate(rows):
            yt = y - i * h
            self.line((x, yt), (x + W, yt), "S_TABELA")
            xx = x
            for w, cell in zip(widths, row):
                self.text((xx + 0.15, yt - h / 2), str(cell), th * (1.15 if head and i == 0 else 1.0), "S_TABELA",
                          TA.MIDDLE_LEFT)
                xx += w
        yb = y - len(rows) * h
        self.line((x, yb), (x + W, yb), "S_TABELA")
        xx = x
        for w in [0] + list(widths):
            xx += w
            self.line((xx, y), (xx, yb), "S_TABELA")
        return yb

    def frame(self, scale="1:100"):
        x0, y0 = FRAME_LL
        W, H = A1
        self.pline([(x0, y0), (x0 + W, y0), (x0 + W, y0 + H), (x0, y0 + H)], "S_KORNIZA", close=True)
        self.pline([(x0 + 2, y0 + 1), (x0 + W - 1, y0 + 1), (x0 + W - 1, y0 + H - 1), (x0 + 2, y0 + H - 1)],
                   "S_KORNIZA", close=True)
        tx, ty = x0 + W - 1 - 19, y0 + 1
        self.pline([(tx, ty), (tx + 19, ty), (tx + 19, ty + 8), (tx, ty + 8)], "S_KORNIZA", close=True)
        for yy in (2.2, 3.6, 5.6):
            self.line((tx, ty + yy), (tx + 19, ty + yy), "S_KORNIZA")
        self.text((tx + 0.4, ty + 7.0), "PA design  -  TOWER 21", 0.55, align=TA.MIDDLE_LEFT)
        self.text((tx + 0.4, ty + 6.2), "Projekti konstruktiv - skema A (pa nderhyrje)", 0.3, align=TA.MIDDLE_LEFT)
        self.text((tx + 0.4, ty + 4.9), f"{self.no}  {self.title}", 0.45, align=TA.MIDDLE_LEFT)
        if self.subtitle:
            self.text((tx + 0.4, ty + 4.1), self.subtitle, 0.26, align=TA.MIDDLE_LEFT)
        self.text((tx + 0.4, ty + 2.9), f"Shkalla {scale}    Data {DATE}    Njesia: cm (kuotat ne m)", 0.26,
                  align=TA.MIDDLE_LEFT)
        self.text((tx + 0.4, ty + 1.6), "Kodet: EN 1990, 1991, 1992-1-1, 1992-1-2, 1997-1, 1998-1, 1998-5", 0.22,
                  align=TA.MIDDLE_LEFT)
        self.text((tx + 0.4, ty + 0.7), DISCLAIMER, 0.2, align=TA.MIDDLE_LEFT)

    def save(self, stem):
        OUT.mkdir(parents=True, exist_ok=True)
        p = OUT / f"{self.no}_{stem}.dxf"
        self.doc.saveas(p)
        return p


# ------------------------------------------------------------------ plan contents
CORE_AXES_X = [("1", 0.0), ("2", 2.95), ("3", 5.75), ("4", 5.97), ("5", 7.87), ("6", 11.72)]
CORE_AXES_Y = [("7", 0.0), ("8", 2.80), ("9", 4.70), ("10", 7.50)]


def walls_core(story):
    return unary_union([LineString([w["p1"], w["p2"]]).buffer(S.wall_t(story, w["t"]) / 2, cap_style="square",
                                                              join_style="mitre") for w in GEO["core_walls"]])


def col_xy(story):
    """Columns standing in the storey (planted P1-P13 only from K01 up)."""
    i = S.STORIES.index(story)
    return [(c["id"], (c["x"], c["y"]), c.get("group", "std")) for c in GEO["columns"]
            if i >= S.STORIES.index(c.get("from", S.STORIES[0]))]


def band_geom(story, slab):
    """Perimeter band 100x70 (or belt 60x140 at the belt storeys) along GEO["band"], tower floors only."""
    if story not in S.TOWER:
        return None, None
    belt = story in S.BELT_STOREYS
    w = S.C["belt"][0] if belt else S.C["band_w"]
    g = unary_union([LineString(pl).buffer(w / 2, cap_style="flat", join_style="mitre") for pl in GEO["band"]])
    return g.intersection(slab.buffer(0.6)), ("S_BREZ_60x140" if belt else "S_BREZ_100x70")


def draw_plan(sh, story, plan_key, label):
    plan = GEO["plans"][plan_key]
    slab = SPoly(plan["slab_outline"])
    sh.shape(slab, "S_SOLETA")
    for op in GEO["core_openings"]:
        sh.pline(op, "S_HAPJE", close=True)
        sh.line(op[0], op[2], "S_HAPJE")
        sh.line(op[1], op[3], "S_HAPJE")
    if story in S.BASEMENTS:
        cl = GEO["basement_wall"]["centreline"]
        bw = LineString(cl + cl[:1]).buffer(GEO["basement_wall"].get("t", 0.3) / 2, join_style="mitre")
        sh.shape(bw, "S_MURE_BODRUM", hatch="ANSI31", scale=10)
    core = walls_core(story)
    sh.shape(core, "S_BERTHAMA", hatch="ANSI31", scale=12)
    cols = []
    for cid, xy, grp in col_xy(story):
        d = S.col_d(story, grp)
        cols.append(Point(xy).buffer(d / 2))
        lay = "S_KOLONA_RE" if cid.startswith("P") else "S_KOLONA"
        sh.circle(xy, d, lay)
        sh.text((xy[0] + d / 2 + 0.15, xy[1] + d / 2 + 0.05), cid, 0.22, lay, TA.BOTTOM_LEFT)
    if story == "K00":                              # planted columns: marked above the transfer beams
        for c in GEO["columns"]:
            if c.get("from"):
                sh.msp.add_circle(P((c["x"], c["y"])), 50, dxfattribs={"layer": "S_KOLONA_RE"})
                sh.text((c["x"] + 0.65, c["y"] + 0.55), c["id"] + " (fillon mbi ±0.00)", 0.22, "S_KOLONA_RE",
                        TA.BOTTOM_LEFT)
    solid = unary_union([core, *cols])
    # flush beams 70x40 (dashed outline, inside the slab), perimeter band / belts, transfer beams, deep beams
    beams = unary_union([LineString([b[:2], b[2:]]).buffer(0.35, cap_style="flat") for b in plan["beams"]])
    sh.shape(beams.intersection(slab).difference(solid), "S_TRARE_70x40")
    bg, blay = band_geom(story, slab)
    if bg is not None:
        sh.shape(bg.difference(solid), blay)
    if story == "K00":
        tr = unary_union([LineString([t_[:2], t_[2:]]).buffer(0.40, cap_style="flat") for t_ in GEO["transfer"]])
        sh.shape(tr.difference(solid), "S_TRANSFER")
    deep = [LineString([b["p1"], b["p2"]]).buffer(max(b["b"], S.wall_t(story, 0.40)) / 2, cap_style="flat")
            for b in GEO["core_beams"]]
    sh.shape(unary_union(deep).difference(solid), "S_TRARE_1m")
    for box, xy in {"A": (2.9, 6.1), "B": (9.8, 7.0), "C": (8.0, 1.4), "D": (11.0, 1.4)}.items():
        sh.text(xy, box, 0.45, "S_BERTHAMA")
    # axes of the core, lobe centres and ring radii
    for n, x in CORE_AXES_X:
        sh.line((x, -3.0), (x, 9.6), "S_AKSE")
        sh.msp.add_circle(P((x, 10.1)), 45, dxfattribs={"layer": "S_AKSE"})
        sh.text((x, 10.1), n, 0.3, "S_AKSE")
    for n, y in CORE_AXES_Y:
        sh.line((-3.4, y), (13.4, y), "S_AKSE")
        sh.msp.add_circle(P((13.9, y)), 45, dxfattribs={"layer": "S_AKSE"})
        sh.text((13.9, y), n, 0.3, "S_AKSE")
    # overall dimensions
    xs, ys = [p[0] for p in plan["slab_outline"]], [p[1] for p in plan["slab_outline"]]
    sh.dim((min(xs), min(ys)), (max(xs), min(ys)), (0, min(ys) - 2.0))
    sh.dim((min(xs), min(ys)), (min(xs), max(ys)), (min(xs) - 2.0, 0), angle=90)
    sh.dim((0.0, -3.0), (11.72, -3.0), (0, -3.6))
    sh.dim((-3.4, 0.0), (-3.4, 7.5), (-4.0, 0), angle=90)
    sh.text((4.0, 31.5), label, 0.7, align=TA.MIDDLE_CENTER)


def legend(sh, x, y):
    items = [("S_BERTHAMA", "Mure berthame b.a. 40 cm (45 ne K01), kontur si DWG (K-08)"),
             ("S_KOLONA", "Kolona b.a. rrethore ekzistuese (sipas K-07)"),
             ("S_KOLONA_RE", "Kolona te reja P1-P13 brenda pilastrave te fasades"),
             ("S_TRARE_70x40", "Trare te sheshte 70x40 brenda soletes (si DWG)"),
             ("S_BREZ_100x70", "Brez perimetral 100x70 (30 cm nen soleten)"),
             ("S_BREZ_60x140", "Brez i thelle 60x140 pas brezave te gjelber te fasades"),
             ("S_TRANSFER", "Trare transferues 80x150 (tavani i -1, nen P1-P13)"),
             ("S_TRARE_1m", "Trare berthame: mbi dyer ne mur / mbi korridor 80 cm"),
             ("S_AKSE", "Akset e berthames")]
    sh.text((x, y), "LEGJENDA", 0.4, align=TA.MIDDLE_LEFT)
    for i, (lay, txt) in enumerate(items):
        yy = y - 1.0 - i * 0.8
        sh.line((x, yy), (x + 1.6, yy), lay)
        sh.text((x + 2.0, yy), txt, 0.26, align=TA.MIDDLE_LEFT)
    return y - 1.0 - len(items) * 0.8


def notes(sh, x, y, lines, title="SHENIME"):
    sh.text((x, y), title, 0.4, align=TA.MIDDLE_LEFT)
    for i, t in enumerate(lines):
        sh.text((x, y - 0.9 - i * 0.6), t, 0.24, align=TA.MIDDLE_LEFT)
    return y - 0.9 - len(lines) * 0.6


def storey_table(stories):
    rows = [["Kati", "Kuota e soletes (m)", "Lartesia (m)", "Soleta"]]
    for s in stories:
        i = S.STORIES.index(s)
        rows.append([s, f"{S.ELEV[i]:+.2f}", f"{S.HEIGHTS[i]:.2f}",
                     "waffle 40 cm" if S.PLAN.get(s, "typ") == "typ" else "e plote 20 cm"])
    return rows


GENERAL = ["Betoni: kolona/mure sipas tabelave K-07/K-08; trare, soleta, themel C35/45.",
           "Celiku: B500C (EN 10080), klasa C e duktilitetit.",
           "Mbulesa nominale: kolona/mure 35 mm, trare 30, soleta 25, themel 50 mm.",
           "Projektim sizmik: EN 1998-1 DCM, q = 2.64, ag = 0.294 g, toka C (S 1.15), Tipi 1.",
           "Kuotat ne metra nga ±0.00; permasat ne cm.",
           "Shih relacionin teknik per llogaritjet dhe kontrollet."]


def sheet_plan(no, title, story, plan_key, label, extra=()):
    sh = Sheet(no, title, label)
    sh.frame()
    draw_plan(sh, story, plan_key, label)
    y = legend(sh, 33.5, 40.0)
    y = notes(sh, 33.5, y - 1.0, GENERAL + list(extra))
    return sh


def sheet_foundation():
    sh = Sheet("K-01", "Plani i themelit", "Pllake themeli h = 250 cm, kuota e poshtme -15.27, e siperme -12.77")
    sh.frame()
    raft = SPoly(GEO["basement_wall"]["outer_face"])
    sh.shape(raft, "S_THEMEL")
    sh.shape(raft.buffer(-0.05), "S_THEMEL")
    story = "K-3"
    cl = GEO["basement_wall"]["centreline"]
    sh.shape(LineString(cl + cl[:1]).buffer(0.15, join_style="mitre"), "S_MURE_BODRUM", hatch="ANSI31", scale=10)
    sh.shape(walls_core(story), "S_BERTHAMA", hatch="ANSI31", scale=12)
    for cid, xy, grp in col_xy(story):
        sh.circle(xy, S.col_d(story, grp), "S_KOLONA")
        sh.text((xy[0] + 0.6, xy[1] + 0.6), cid, 0.22, "S_KOLONA", TA.BOTTOM_LEFT)
    xs, ys = zip(*GEO["basement_wall"]["outer_face"])
    sh.dim((min(xs), min(ys)), (max(xs), min(ys)), (0, min(ys) - 2.0))
    sh.dim((min(xs), min(ys)), (min(xs), max(ys)), (min(xs) - 2.0, 0), angle=90)
    sh.text((4.0, 31.5), "PLANI I THEMELIT (pllake 250 cm)", 0.7)
    rf = __import__("json").loads((DATA / "results_s05c.json").read_text())["raft"]
    y = legend(sh, 33.5, 40.0)
    notes(sh, 33.5, y - 1.0, GENERAL + [
        "Pllaka: h = 2.50 m, C35/45, mbi shtresen e zhavorrit te ngjeshur 20 cm + beton varfer 10 cm.",
        f"Shtypja max ULS {rf['p_ENV-ULS']['max']:.0f} kPa; ulja max {rf['settle_mm']['max']:.1f} mm.",
        f"Rrjeti baze: {rf['As_base']:.1f} cm2/m lart e poshte, ne te dy drejtimet (shih A-05).",
        "Kolonat dhe muret ankorohen ne pllake me kanxha 90 grade (shih A-01, A-02)."])
    return sh


def sheet_levels():
    sh = Sheet("K-06", "Nivelet dhe prerja skematike", "Kuotat, lartesite e kateve, sistemi strukturor")
    sh.frame()
    x0, z0, sc = -15.0, -14.0, 0.62          # schematic section: 1 m height -> 0.62 m on the sheet
    zs = [S.BASE] + list(S.ELEV)
    for z in zs:
        y = z0 + (z - S.BASE) * sc
        sh.line((x0, y), (x0 + 30, y), "S_SOLETA")
        sh.text((x0 - 0.5, y), f"{z:+.2f}", 0.28, align=TA.MIDDLE_RIGHT)
    for i, s in enumerate(S.STORIES):
        y = z0 + ((zs[i] + zs[i + 1]) / 2 - S.BASE) * sc
        sh.text((x0 + 31, y), f"{s}  h = {S.HEIGHTS[i]:.2f} m", 0.26, align=TA.MIDDLE_LEFT)
    ytop = z0 + (zs[-1] - S.BASE) * sc
    for xx, lay in ((x0 + 12, "S_BERTHAMA"), (x0 + 18, "S_BERTHAMA"), (x0 + 1, "S_KOLONA"),
                    (x0 + 29, "S_KOLONA"), (x0 + 7.5, "S_KOLONA"), (x0 + 22.5, "S_KOLONA")):
        sh.pline([(xx - 0.25, z0), (xx + 0.25, z0), (xx + 0.25, ytop), (xx - 0.25, ytop)], lay, close=True)
    y00 = z0 + (0.0 - S.BASE) * sc                 # planted facade columns P from ±0.00, transfer beam below
    for xx in (x0 + 4.0, x0 + 26.0):
        sh.pline([(xx - 0.25, y00), (xx + 0.25, y00), (xx + 0.25, ytop), (xx - 0.25, ytop)], "S_KOLONA_RE", close=True)
        sh.pline([(xx - 3.0, y00 - 1.5 * sc), (xx + 3.0, y00 - 1.5 * sc), (xx + 3.0, y00), (xx - 3.0, y00)],
                 "S_TRANSFER", close=True)
    for st in S.BELT_STOREYS:                      # belts behind the green facade bands
        yb_ = z0 + (S.ELEV[S.STORIES.index(st)] - S.BASE) * sc
        for xa in (x0 + 0.5, x0 + 25.5):
            sh.pline([(xa, yb_ - 1.4 * sc), (xa + 4.0, yb_ - 1.4 * sc), (xa + 4.0, yb_), (xa, yb_)], "S_BREZ_60x140",
                     close=True)
    sh.pline([(x0 - 1, z0 - 2.5 * sc), (x0 + 31, z0 - 2.5 * sc), (x0 + 31, z0), (x0 - 1, z0)], "S_THEMEL", close=True)
    sh.text((x0 + 15, z0 - 1.25 * sc), "PLLAKE THEMELI 250 cm", 0.3)
    sh.text((x0 + 15, ytop + 1.2), "PRERJE SKEMATIKE (jo ne shkalle)", 0.5)
    yb = sh.table(33.5, 41.0, storey_table(S.STORIES[::-1]), [3.0, 6.0, 4.0, 6.0], h=0.62)
    notes(sh, 33.5, yb - 1.2, [
        "Sistemi: berthame e lidhur + unaze kolonash ne fasade (31) me brez perimetral dhe 6 breza te thelle.",
        "Berthama: 4 kuti (A, B, C, D) me konturin e DWG, te lidhura me trare mbi dyer dhe mbi korridor.",
        "Kolonat P1-P13 fillojne mbi ±0.00 (mbi trare transferues 80x150 ne tavanin e -1).",
        "Brezat 60x140 ne K01, K09, K10, K16, K17, K21: pas brezave te gjelber te fasades.",
        "Diafragma: soleta waffle 40 cm (kati tip), 20 cm (bodrume).",
        "±0.00: soleta transferon forcen sizmike te muret perimetrike te bodrumit.",
        "Themeli: pllake 250 cm mbi gjithe gjurmen e bodrumit."], "SISTEMI STRUKTUROR")
    return sh


# fixed storey bands of the schedules (drawings and report): envelope of the checks inside each band
BANDS = [("B-4 - B-1", S.STORIES[0:4]), ("P", ["K01"]), ("K1 - K4", S.STORIES[5:9]), ("K5 - K9", S.STORIES[9:14]),
         ("K10 - K16", S.STORIES[14:21]), ("K17 - K20", S.STORIES[21:25])]


def area(phi_mm):
    return math.pi * phi_mm ** 2 / 400


def heavier(a, b):
    """Of two 'Øphi/s' strings the one with more steel per metre ('-' loses)."""
    if a in ("-", None) or a != a:
        return b
    if b in ("-", None) or b != b:
        return a
    f = lambda t: area(int(t[1:].split("/")[0])) / float(t.split("/")[1])  # noqa: E731
    return a if f(a) >= f(b) else b


def bars_area(bars):
    n, d = (int(x) for x in bars.split("Ø"))
    return n * area(d)


def column_bands():
    """Column schedule rows (interior std and facade big), one per (section, concrete) band: the heaviest bars and
    spiral of the storeys in it, from check_columns."""
    c = pd.read_csv(DATA / "check_columns.csv")
    per = []
    for grp in ("std", "big"):
        cg = c[c.group == grp].set_index("story")
        for s in S.STORIES:
            if s in cg.index:
                r = cg.loc[s]
                per.append((grp, s, float(r.D), int(r.fck), r.bars, r.trans, float(r.nu_d)))
    out = []
    for grp in ("std", "big"):
        for g, s, d, fck, bars, tr, nu in [x for x in per if x[0] == grp]:
            o = out[-1] if out and out[-1]["grp"] == grp and (out[-1]["D"], out[-1]["fck"]) == (d, fck) else None
            if o:
                o["b"] = s
                o["bars"] = bars if bars_area(bars) > bars_area(o["bars"]) else o["bars"]
                o["trans"], o["nu"] = heavier(o["trans"], tr), max(o["nu"], nu)
            else:
                out.append({"grp": grp, "a": s, "b": s, "D": d, "fck": fck, "bars": bars, "trans": tr, "nu": nu})
    return out


def wall_bands():
    """Wall schedule rows per core box / curved wall and storey band: thickness, class, boundary ratio, web bars."""
    w = pd.read_csv(DATA / "check_walls.csv")
    sh = pd.read_csv(DATA / "check_wall_shear.csv")
    boxes = ["A", "B", "C", "D"]
    out = []
    for box in boxes:
        for lab, sts in BANDS:
            g = w[(w.box == box) & w.story.isin(sts)]
            hs = sh[(sh.box.astype(str) == box) & sh.story.isin(sts)]
            core = box in "ABCD"
            t = max(S.wall_t(s, 0.40) if core else S.lobe_t(s) for s in sts)
            fck = min(S.wall_fck(s) if core else S.lobe_fck(s) for s in sts)
            v = h = "-"
            for x in g.web_v:
                v = heavier(v, x)
            for x in hs.web:
                h = heavier(h, x)
            out.append({"box": box, "band": lab, "t": t, "fck": fck, "rho": float(g.rho_b.max()), "v": v, "h": h,
                        "nu": float(g.nu_d.max())})
    return out


def sheet_columns():
    sh = Sheet("K-07", "Tabela e kolonave", "Kolonat e brendshme (D80) dhe kolonat e fasades (D100, perfshi P1-P13)")
    sh.frame()
    rows = [["Katet", "Kolona", "D (cm)", "Betoni", "Armatura gjatesore", "Spirale + 2 kapse", "nu_d max"]]
    for r in column_bands():
        rows.append([f"{r['a']} - {r['b']}", "brendshme" if r["grp"] == "std" else "fasade (K + P)",
                     f"{r['D'] * 100:.0f}", CLS[r["fck"]], r["bars"], r["trans"], f"{r['nu']:.2f}"])
    yb = sh.table(-20.0, 40.0, rows, [5.0, 6.0, 3.0, 4.0, 6.0, 6.0, 3.0], h=0.7, th=0.26)
    notes(sh, -20.0, yb - 1.5, [
        "Armatura e cdo brezi eshte mbeshtjellesja (max) e kateve te brezit, nga kontrollet e ETABS / EC8.",
        "Kolonat e fasades D100: qendra 10 cm jashte buzes se soletes; gjysma e jashtme mbushet ne pilaster,",
        "pjesa e brendshme del 40 cm ne dhome si kolonat D80 te DWG. P1-P13 fillojne mbi ±0.00 (shih K-03).",
        "Spiralja: hapi s <= min(b0/2, 175 mm, 8 dbL); kapset e brendshme me te njejtin diameter e hap.",
        "Mbulesa 35 mm deri te spiralja. Detajet: A-01."])
    ids = [c["id"] for c in GEO["columns"]]
    sh.text((14.0, 40.0), "KOLONAT SIPAS TIPIT", 0.4, align=TA.MIDDLE_LEFT)
    grp_of = {c["id"]: c.get("group", "std") for c in GEO["columns"]}
    groups = {"brendshme D80": [i for i in ids if grp_of[i] == "std"],
              "fasade D100": [i for i in ids if grp_of[i] == "big"]}
    y = 39.0
    for g, lst in groups.items():
        for k in range(0, len(lst), 11):
            sh.text((14.0, y), (g + ": " if k == 0 else "      ") + ", ".join(lst[k:k + 11]), 0.24, align=TA.MIDDLE_LEFT)
            y -= 0.6
    return sh


def sheet_walls():
    sh = Sheet("K-08", "Tabela e mureve", "Trashesia, betoni dhe armatura e mureve te berthames")
    sh.frame()
    rows = [["Muri", "Katet", "t (cm)", "Betoni", "rho skaj", "Vertikale (2 faqe)", "Horizontale (2 faqe)", "nu_d"]]
    for r in wall_bands():
        rows.append([r["box"], r["band"], f"{r['t'] * 100:.0f}", CLS[r["fck"]], f"{100 * r['rho']:.1f}%", r["v"],
                     r["h"], f"{r['nu']:.2f}"])
    half = (len(rows) + 1) // 2
    widths = [1.8, 3.2, 1.6, 2.6, 2.0, 3.4, 3.4, 1.6]
    sh.table(-20.5, 41.0, rows[:half], widths, h=0.55, th=0.22)
    yb = sh.table(0.5, 41.0, [rows[0]] + rows[half:], widths, h=0.55, th=0.22)
    bpath = DATA / "check_boundary.csv"
    extra = []
    if bpath.exists():
        bd = pd.read_csv(bpath)
        extra = [f"Elementet kufitare (zona kritike): lc max {bd.lc.max():.2f} m, detajet ne A-02 (EC8 §5.4.3.4.2)."]
    notes(sh, 22.0, 20.0, extra + [
        "Kutite A-D: rho skaj = armatura ne skajet e kutise (EC8 §5.4.3.4).",
        "Muret 45 cm ne K01 (+5 cm nga holli); W10, W11 ndarje jo-mbajtese (celik / murature).",
        "Muret e bodrumit: 30 cm C35/45.",
        "Trashesia ne zonen kufitare >= hs/15 dhe >= 20 cm (EC8 §5.4.3.4.2(10))."])
    return sh


def to_dwg(dxf_paths):
    """DXF -> DWG (AutoCAD 2018 format) with the core console, one call per file."""
    for p in dxf_paths:
        scr = p.with_suffix(".scr")
        scr.write_text(f'_.FILEDIA\n0\n_.SAVEAS\n2018\n"{p.with_suffix(".dwg")}"\n_.QUIT\n_Y\n')
        if p.with_suffix(".dwg").exists():
            p.with_suffix(".dwg").unlink()
        subprocess.run([str(ACCORE), "/i", str(p), "/s", str(scr), "/l", "en-US"], capture_output=True, timeout=300)
        scr.unlink()


def main():
    sheets = [sheet_foundation(),
              sheet_plan("K-02", "Plani i bodrumeve", "K-3", "basement", "PLANI I BODRUMEVE K-3, K-2, K-1 (-9.80 / -6.82 / -3.85)",
                         ["Muret perimetrike 30 cm marrin presionin e dheut dhe forcen nga ±0.00."]),
              sheet_plan("K-03", "Plani ±0.00", "K00", "pm000", "PLANI I SOLETES ±0.00 (trare transferues nen P1-P13)",
                         ["Trare transferues 80x150 ne tavanin e -1 (lartesia e lire mbi parkim ~2.35 m).",
                          "Soleta ±0.00: 20 cm + brezi rreth berthames sipas relacionit (backstay)."]),
              sheet_plan("K-04", "Plani +6.47", "K01", "p647", "PLANI I SOLETES +6.47 (K01) me brezin 60x140",
                         ["Brezi 60x140 pas brezit te gjelber te fasades (kuota +6.47)."]),
              sheet_plan("K-05", "Plani i katit tip", "K02", "typ", "PLANI I KATIT TIP K02 - K21 (+9.97 ... +79.27)",
                         ["Brez perimetral 100x70 (30 cm nen soleten) ne katet tip;",
                          "brez 60x140 ne K09, K10, K16, K17, K21 (pas brezave te gjelber).",
                          "Kolonat dhe muret ndryshojne ne lartesi: shih K-07 dhe K-08."]),
              sheet_levels(), sheet_columns(), sheet_walls()]
    names = ["Themeli", "Bodrumet", "Plani_000", "Plani_647", "Kati_tip", "Nivelet", "Tabela_kolonave", "Tabela_mureve"]
    paths = [sh.save(n) for sh, n in zip(sheets, names)]
    to_dwg(paths)
    for sh, p in zip(sheets, paths):
        assert p.with_suffix(".dwg").exists(), p
        if sh.no in ("K-02", "K-03"):
            assert sh.counts.get("S_KOLONA", 0) == 31 and not sh.counts.get("S_KOLONA_RE"), (sh.no, sh.counts)
        if sh.no in ("K-04", "K-05"):
            assert sh.counts.get("S_KOLONA", 0) + sh.counts.get("S_KOLONA_RE", 0) == len(GEO["columns"]), sh.counts
            assert sh.counts.get("S_BREZ_100x70", 0) + sh.counts.get("S_BREZ_60x140", 0) >= 1, sh.counts
    print("sheets:", [p.name for p in paths])


if __name__ == "__main__":
    main()
