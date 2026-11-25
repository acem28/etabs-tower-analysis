"""Scheme V version -> DXF for the user to edit in CAD. Units cm, placed on the typical-floor sheet of the structural
DWG (same coordinates: paste / XREF at 0,0 and it lands on the plan). Arcs are true ARCs (centreline), walls and
core walls are polylines with their real thickness as width, columns are circles D 80 cm with a solid hatch.
Usage: uv run python t07_dxf_V.py [V3]   -> report/Skema_V3_TOWER21.dxf"""
import math
import sys

import ezdxf
import numpy as np

import t06_scheme_V as V

OX, OY = 245254.1831520399, -89057.35807723453   # model origin (grid 1 x grid 7) on the typical sheet, cm (s01)
WALL_T, COL_D = 0.30, 0.80
LAYERS = {  # name: (ACI colour, lineweight 1/100 mm, linetype)
    "V_SOLETA": (8, 25, "CONTINUOUS"), "V_BERTHAMA_MURE": (7, 50, "CONTINUOUS"),
    "V_TRARE_1m_THELLE": (30, 50, "CONTINUOUS"), "V_MURE_HARKORE_30": (1, 50, "CONTINUOUS"),
    "V_DYER": (30, 35, "DASHED"), "V_TRARE_HARKORE_100x40": (5, 50, "CONTINUOUS"),
    "V_TRARE_DREJTE_100x40": (42, 35, "CONTINUOUS"), "V_KOLONA": (250, 35, "CONTINUOUS"),
    "V_KOLONA_TE_REJA": (150, 35, "CONTINUOUS"), "V_QENDRAT": (3, 18, "CENTER"), "V_EMRA": (7, 18, "CONTINUOUS"),
    "V_GJATESI": (8, 18, "CONTINUOUS")}


def cm(p):
    return (p[0] * 100 + OX, p[1] * 100 + OY)


def fit_arc(pts):
    """(centre, r, (start, end)) in model metres if all points lie on one circle (CCW start -> end), else None.
    Circle through the first, middle and last point; every point must be within 1 cm of it."""
    if len(pts) < 3:
        return None
    (x1, y1), (x2, y2), (x3, y3) = pts[0], pts[len(pts) // 2], pts[-1]
    d = 2 * (x1 * (y2 - y3) + x2 * (y3 - y1) + x3 * (y1 - y2))
    if abs(d) < 1e-6:
        return None
    s1, s2, s3 = x1 ** 2 + y1 ** 2, x2 ** 2 + y2 ** 2, x3 ** 2 + y3 ** 2
    c = ((s1 * (y2 - y3) + s2 * (y3 - y1) + s3 * (y1 - y2)) / d, (s1 * (x3 - x2) + s2 * (x1 - x3) + s3 * (x2 - x1)) / d)
    r = math.dist(c, pts[0])
    if r > 50 or max(abs(math.dist(c, p) - r) for p in pts) > 0.01:
        return None
    a = [math.degrees(math.atan2(p[1] - c[1], p[0] - c[0])) for p in pts]
    ccw = ((a[1] - a[0]) % 360) < 180
    return c, r, (a[0], a[-1]) if ccw else (a[-1], a[0])


def add_path(msp, pts, layer, width=None):
    """ARC / LINE for a beam centreline; with width: an LWPOLYLINE (bulged if circular) of that constant width."""
    pts = [tuple(map(float, p)) for p in pts]
    arc_ = fit_arc(pts)
    if width is None:
        if arc_:
            c, r, (a0, a1) = arc_
            msp.add_arc(cm(c), r * 100, a0, a1, dxfattribs={"layer": layer})
        elif len(pts) == 2:
            msp.add_line(cm(pts[0]), cm(pts[1]), dxfattribs={"layer": layer})
        else:
            msp.add_lwpolyline([cm(p) for p in pts], dxfattribs={"layer": layer})
        return
    if arc_:
        c, r, _ = arc_
        a0 = math.atan2(pts[0][1] - c[1], pts[0][0] - c[0])
        a1 = math.atan2(pts[-1][1] - c[1], pts[-1][0] - c[0])
        sweep = (a1 - a0 + math.pi) % (2 * math.pi) - math.pi
        if abs(sweep) < 1e-6 or math.dist(pts[0], pts[-1]) < 1e-6:     # closed ring: two halves
            seq = [(pts[0], 1.0), (pts[len(pts) // 2], 1.0), (pts[0], 0.0)]
        else:
            # true sweep follows the polyline direction (may exceed 180 deg)
            tot = sum(((math.atan2(q[1] - c[1], q[0] - c[0]) - math.atan2(p[1] - c[1], p[0] - c[0]) + math.pi)
                       % (2 * math.pi) - math.pi) for p, q in zip(pts, pts[1:]))
            seq = [(pts[0], math.tan(tot / 4)), (pts[-1], 0.0)]
        msp.add_lwpolyline([(*cm(p), 0, 0, b) for p, b in seq], format="xyseb",
                           dxfattribs={"layer": layer, "const_width": width * 100})
    else:
        msp.add_lwpolyline([cm(p) for p in pts], dxfattribs={"layer": layer, "const_width": width * 100})


def export(v="V3"):
    title, spec = V.VERSIONS[v]
    cols, beams, walls, lintels = V.build(spec)
    doc = ezdxf.new("R2013", setup=True)
    doc.header["$INSUNITS"] = 5                                    # cm, as the structural DWG
    doc.header["$LTSCALE"] = 50
    for name, (col, lw, lt) in LAYERS.items():
        doc.layers.add(name, color=col, lineweight=lw, linetype=lt)
    msp = doc.modelspace()
    msp.add_lwpolyline([cm(p) for p in V.OUTLINE], close=True, dxfattribs={"layer": "V_SOLETA"})
    for w in V.G["core_walls"]:
        add_path(msp, [w["p1"], w["p2"]], "V_BERTHAMA_MURE", width=w["t"])
    for b in V.G["core_beams"]:
        add_path(msp, [b["p1"], b["p2"]], "V_TRARE_1m_THELLE")
    layer = {"curved": "V_TRARE_HARKORE_100x40", "straight": "V_TRARE_DREJTE_100x40", "deep": "V_TRARE_1m_THELLE"}
    for k, p in beams:
        add_path(msp, p, layer[k])
        L = V.plen(p)
        m = V.at(p, L / 2)
        msp.add_text(f"{L:.2f}", height=18, dxfattribs={"layer": "V_GJATESI"}).set_placement(
            cm(m), align=ezdxf.enums.TextEntityAlignment.MIDDLE_CENTER)
    for _, w in walls:
        add_path(msp, w, "V_MURE_HARKORE_30", width=WALL_T)
    for d in lintels:
        add_path(msp, d, "V_DYER")
    for k, p in cols.items():
        lay = "V_KOLONA" if k.startswith("K") else "V_KOLONA_TE_REJA"
        msp.add_circle(cm(p), COL_D * 50, dxfattribs={"layer": lay})
        msp.add_hatch(color=256, dxfattribs={"layer": lay}).paths.add_edge_path().add_arc(cm(p), COL_D * 50, 0, 360)
        msp.add_text(k, height=25, dxfattribs={"layer": "V_EMRA"}).set_placement(
            (cm(p)[0] + 50, cm(p)[1] + 50), align=ezdxf.enums.TextEntityAlignment.BOTTOM_LEFT)
    for lobe, lv in V.LOBES.items():
        x, y = cm(lv["c"])
        msp.add_line((x - 60, y), (x + 60, y), dxfattribs={"layer": "V_QENDRAT"})
        msp.add_line((x, y - 60), (x, y + 60), dxfattribs={"layer": "V_QENDRAT"})
        msp.add_text(f"Qendra {lobe}  R unaze = {lv['r'] * 100:.0f} cm", height=20,
                     dxfattribs={"layer": "V_QENDRAT"}).set_placement((x + 40, y - 80))
    x0, y0 = cm((-18.0, -13.0))
    notes = [f"TOWER21 - skema {v}: {title}", "Njesia: cm. Koordinatat = plani tip i DWG-se konstruktive.",
             "Mure harkore 30 cm (me te trasha ne katet e poshtme), dyer 120 cm me tra 100 cm siper.",
             "Trare harkore dhe te drejte 100x40; lidhjet me berthamen dhe traret e berthames 40x100 (1 m te thelle).",
             "Kolona D80. Asnje tra mbi 650 cm midis mbeshtetjeve. Skice studimi, jo per ndertim."]
    for i, t in enumerate(notes):
        msp.add_text(t, height=30, dxfattribs={"layer": "V_EMRA"}).set_placement((x0, y0 - i * 55))
    out = V.T.ROOT / "report" / f"Skema_{v}_TOWER21.dxf"
    doc.saveas(out)
    return out, cols, beams, walls, lintels


def check(path, cols, beams, walls, lintels):
    d = ezdxf.readfile(path)
    msp = d.modelspace()
    n = {lay: len(msp.query(f'*[layer=="{lay}"]')) for lay in LAYERS}
    assert n["V_KOLONA"] + n["V_KOLONA_TE_REJA"] == 2 * len(cols), n        # circle + hatch each
    assert n["V_MURE_HARKORE_30"] == len(walls) and n["V_DYER"] == len(lintels), n
    # every ARC reproduces its polyline: ends match within 1 cm
    for k, p in beams:
        a = fit_arc(p)
        if a:
            c, r, (a0, a1) = a
            ends = {tuple(np.round(V.pol(c, r, x), 2)) for x in (a0, a1)}
            assert all(min(math.dist(q, e) for e in ends) < 0.01 for q in (p[0], p[-1])), (k, p[0], p[-1], ends)
    # a facade column sits where the DWG has it (K26, cm)
    assert math.dist(cm(V.COLS["K26"]), (245779.9, -86628.1)) < 1.0
    return n


if __name__ == "__main__":
    out, *data = export(sys.argv[1] if len(sys.argv) > 1 else "V3")
    print(out, check(out, *data))
