"""Design L (lw_sr: coupled core + 3 straight lobe walls) typical floor -> DXF for the user's CAD work, as the plan in
the schemes board. Same conventions as t07 (cm, typical-sheet coordinates of the structural DWG: paste / XREF at 0,0).
Walls are polylines with their real thickness as width, columns circles with a solid hatch.
Usage: uv run python t14_dxf_L.py [K02]   -> report/Skema_L_TOWER21_<storey>.dxf"""
import math
import os
import sys

import ezdxf

os.environ["VARIANT"] = "lw_sr"
import s02_build_model as S  # noqa: E402
from t07_dxf_V import OX, OY, add_path, cm  # noqa: E402

LAYERS = {  # name: (ACI colour, lineweight 1/100 mm, linetype)
    "L_SOLETA": (8, 25, "CONTINUOUS"), "L_TRARE": (33, 35, "CONTINUOUS"),
    "L_BERTHAMA_A": (5, 50, "CONTINUOUS"), "L_BERTHAMA_B": (3, 50, "CONTINUOUS"),
    "L_BERTHAMA_C": (190, 50, "CONTINUOUS"), "L_BERTHAMA_D": (34, 50, "CONTINUOUS"),
    "L_TRARE_LIDHES_h100": (30, 50, "CONTINUOUS"), "L_MURE_KRAHE": (221, 50, "CONTINUOUS"),
    "L_KOLONA": (250, 35, "CONTINUOUS"), "L_EMRA": (7, 18, "CONTINUOUS")}


def export(story="K02"):
    G = S.GEO
    doc = ezdxf.new("R2013", setup=True)
    doc.header["$INSUNITS"] = 5                                    # cm, as the structural DWG
    doc.header["$LTSCALE"] = 50
    for name, (col, lw, lt) in LAYERS.items():
        doc.layers.add(name, color=col, lineweight=lw, linetype=lt)
    msp = doc.modelspace()
    msp.add_lwpolyline([cm(p) for p in G["plans"]["typ"]["slab_outline"]], close=True, dxfattribs={"layer": "L_SOLETA"})
    for x1, y1, x2, y2 in G["plans"]["typ"]["beams"]:
        add_path(msp, [(x1, y1), (x2, y2)], "L_TRARE")
    for w in G["core_walls"]:
        add_path(msp, [w["p1"], w["p2"]], f"L_BERTHAMA_{S.CORE_BOX[w['id']]}", width=S.wall_t(story, w["t"]))
    for b in G["core_beams"]:
        sec = S.lintel_sec(story, b)                              # L-<b>x<h>, cm
        add_path(msp, [b["p1"], b["p2"]], "L_TRARE_LIDHES_h100", width=int(sec[2:].split("x")[0]) / 100)
    xy = S._cols()
    t = S.lobe_t(story)
    for pier, (a, b) in S.LOBE_PIERS.items():
        add_path(msp, [xy[a], xy[b]], "L_MURE_KRAHE", width=t)
        m = ((xy[a][0] + xy[b][0]) / 2, (xy[a][1] + xy[b][1]) / 2)
        msp.add_text(f"{pier} {t * 100:.0f} cm", height=25, dxfattribs={"layer": "L_EMRA"}).set_placement(
            (cm(m)[0] + 40, cm(m)[1] + 40))
    for c in G["columns"]:
        r = S.col_d(story, c.get("group", "std")) * 50
        msp.add_circle(cm((c["x"], c["y"])), r, dxfattribs={"layer": "L_KOLONA"})
        msp.add_hatch(color=256, dxfattribs={"layer": "L_KOLONA"}).paths.add_edge_path().add_arc(
            cm((c["x"], c["y"])), r, 0, 360)
        msp.add_text(c["id"], height=25, dxfattribs={"layer": "L_EMRA"}).set_placement(
            (cm((c["x"], c["y"]))[0] + 50, cm((c["x"], c["y"]))[1] + 50))
    x0, y0 = cm((-18.0, -13.0))
    notes = [f"TOWER21 - zgjidhja L (lw_sr): berthame e lidhur + 3 mure te drejta ne krahe, kati {story}",
             "Njesia: cm. Koordinatat = plani tip i DWG-se konstruktive (vendos ne 0,0).",
             f"Kolona D{S.col_d(story) * 100:.0f}. Mure berthame {S.wall_t(story, 0.4) * 100:.0f} cm "
             f"(boshtet e ashensorit {S.wall_t(story, 0.3) * 100:.0f} cm), mure krahesh {t * 100:.0f} cm.",
             f"Trare lidhes te berthames h {S.LINTEL_H * 100:.0f} cm (diagonale). Skice studimi, jo per ndertim."]
    for i, s in enumerate(notes):
        msp.add_text(s, height=30, dxfattribs={"layer": "L_EMRA"}).set_placement((x0, y0 - i * 55))
    out = S.ROOT / "report" / f"Skema_L_TOWER21_{story}.dxf"
    doc.saveas(out)
    return out


def check(path, story):
    msp = ezdxf.readfile(path).modelspace()
    n = {lay: len(msp.query(f'*[layer=="{lay}"]')) for lay in LAYERS}
    assert n["L_KOLONA"] == 2 * len(S.GEO["columns"]), n               # circle + hatch each
    assert n["L_MURE_KRAHE"] == 3 and n["L_TRARE_LIDHES_h100"] == len(S.GEO["core_beams"]), n
    assert sum(n[f"L_BERTHAMA_{k}"] for k in "ABCD") == len(S.GEO["core_walls"]), n
    assert n["L_TRARE"] == len(S.GEO["plans"]["typ"]["beams"]), n
    # a facade column sits where the DWG has it (K26, cm), as in t07
    k26 = next(c for c in S.GEO["columns"] if c["id"] == "K26")
    assert math.dist(cm((k26["x"], k26["y"])), (245779.9, -86628.1)) < 1.0
    # lobe walls are 30 cm wide (constant width in cm)
    assert all(abs(e.dxf.const_width - S.lobe_t(story) * 100) < 1e-6 for e in msp.query('LWPOLYLINE[layer=="L_MURE_KRAHE"]'))
    return n


if __name__ == "__main__":
    st = sys.argv[1] if len(sys.argv) > 1 else "K02"
    out = export(st)
    print(out, check(out, st))
