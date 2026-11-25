"""IFC4 analytical/physical model of scheme A (variant paf) -> "PA design/03_IFC/TOWER21_PA.ifc".
Every storey of the ETABS model: circular columns (D80 interior, D100 facade; P1-P14 from ±0.00 up), core walls,
flush 70x40 beams, perimeter band 100x70 and belts 60x140 (hung from the slab top), transfer beams 80x150 at ±0.00,
core lintels (depth per storey as in s02), slabs with the shaft openings, basement walls, 2.50 m raft. Property set
"PA_Struktura" carries section, concrete and the reinforcement chosen by the checks. Metres, origin = grid 1 x grid 7
(as ETABS). Reuses t10's Model class. Usage: uv run python z10_ifc_PA.py  (self-check: counts, every shape builds)"""
import os

os.environ["VARIANT"] = os.environ.get("PA_VARIANT", "paf4")   # final variant (s15_report_PA.FINAL)
import ifcopenshell  # noqa: E402
import ifcopenshell.geom  # noqa: E402
import pandas as pd  # noqa: E402
from shapely.geometry import LineString, Point, Polygon as SPoly  # noqa: E402
from shapely.ops import unary_union  # noqa: E402

import s02_build_model as S  # noqa: E402
import t10_ifc as T  # noqa: E402  (Model class; its VARIANT line runs before ours is read by s02 only once)

ROOT = S.ROOT
OUT = ROOT.parent / "PA design" / "03_IFC" / "TOWER21_PA.ifc"
DATA = ROOT / "data" / S.VARIANT
GEO = S.GEO
CLS = T.CLS


def reinforcement():
    col = pd.read_csv(DATA / "check_columns.csv")
    walls = pd.read_csv(DATA / "check_walls.csv")
    shear = pd.read_csv(DATA / "check_wall_shear.csv")
    out = {}
    for s in S.STORIES:
        cs = {g: col[(col.group == g) & (col.story == s)] for g in ("std", "big")}
        out[s] = {"col": {g: (f"{c.bars.iloc[0]} + spirale {c.trans.iloc[0]}" if len(c) else "") for g, c in cs.items()},
                  "wall": {r.box: f"rho_b {100 * r.rho_b:.1f}%, vertikale {r.web_v}"
                           for r in walls[walls.story == s].itertuples()},
                  "web_h": {r.wall: r.web for r in shear[shear.story == s].itertuples()}}
    return out


def line_shape(pts, w):
    return LineString(pts).buffer(w / 2, cap_style="flat", join_style="mitre")


def build():
    M = T.Model()
    M.project.Name = "TOWER 21 - PA design (skema A, pa nderhyrje)"
    rb = reinforcement()
    zs = [S.BASE] + list(S.ELEV)
    base = M.storey("Themeli -12.77", S.BASE)
    M.add("IfcFooting", "Pllake themeli 250 cm", base, SPoly(GEO["basement_wall"]["outer_face"]), S.BASE - 2.50, 2.50,
          "C35/45", {"Seksioni": "pllake h = 2.50 m", "Betoni": "C35/45"})
    bw, bh = S.C["band_w"], S.C["band_h"]
    tw, th = S.C["belt"]
    for i, s in enumerate(S.STORIES):
        z0, z1 = zs[i], zs[i + 1]
        h = z1 - z0
        st = M.storey(f"{s} ({z1:+.2f})", z0)
        plan = GEO["plans"][S.PLAN.get(s, "typ")]
        slab_t = 0.40 if S.PLAN.get(s, "typ") == "typ" else 0.20
        for c in GEO["columns"]:
            if i < S.STORIES.index(c.get("from", S.STORIES[0])):
                continue
            grp = c.get("group", "std")
            d, fck = S.col_d(s, grp), S.col_fck(s, grp)
            M.add("IfcColumn", c["id"], st, Point(c["x"], c["y"]).buffer(d / 2, 24), z0, h - slab_t, CLS[fck],
                  {"Seksioni": f"D{d * 100:.0f}", "Betoni": CLS[fck], "Armatura": rb[s]["col"][grp], "Kati": s,
                   "Lloji": "kolone e re ne pilaster (mbi ±0.00)" if c.get("from") else
                   ("kolone fasade" if grp == "big" else "kolone e brendshme")})
        for w in GEO["core_walls"]:
            t = S.wall_t(s, w["t"])
            g = LineString([w["p1"], w["p2"]]).buffer(t / 2, cap_style="square", join_style="mitre")
            box = S.CORE_BOX[w["id"]]
            M.add("IfcWall", f"{w['id']} (kutia {box})", st, g, z0, h - slab_t, CLS[S.wall_fck(s)],
                  {"Trashesia": f"{t * 100:.0f} cm", "Betoni": CLS[S.wall_fck(s)], "Pier": box,
                   "Armatura": rb[s]["wall"].get(box, ""), "Horizontale": rb[s]["web_h"].get(w["id"], "")})
        if s in S.BASEMENTS:
            cl = GEO["basement_wall"]["centreline"]
            for j, (a, b) in enumerate(zip(cl, cl[1:] + cl[:1])):
                M.add("IfcWall", f"Mur bodrumi {j + 1}", st, line_shape([a, b], 0.30), z0, h - slab_t, "C35/45",
                      {"Trashesia": "30 cm", "Betoni": "C35/45"})
        slab = SPoly(plan["slab_outline"]).difference(unary_union([SPoly(o) for o in GEO["core_openings"]]))
        M.add("IfcSlab", f"Soleta {s}", st, slab, z1 - slab_t, slab_t, "C35/45",
              {"Seksioni": "waffle 40 cm (brinje 16/65, pllake 7 cm)" if slab_t == 0.40 else "e plote 20 cm",
               "Betoni": "C35/45"}, predefined="FLOOR")
        for j, b in enumerate(plan["beams"]):
            M.add("IfcBeam", f"Tra 70x40 {j + 1} {s}", st, line_shape([b[:2], b[2:]], 0.70), z1 - 0.40, 0.40,
                  "C35/45", {"Seksioni": "70x40 (brenda soletes)", "Betoni": "C35/45"})
        if s in S.TOWER:
            belt = s in S.BELT_STOREYS
            w_, d_ = (tw, th) if belt else (bw, bh)
            for j, pl in enumerate(GEO["band"]):
                M.add("IfcBeam", f"{'Brez 60x140' if belt else 'Brez perimetral'} {j + 1} {s}", st, line_shape(pl, w_),
                      z1 - d_, d_, "C35/45", {"Seksioni": f"{w_ * 100:.0f}x{d_ * 100:.0f} (i varur nga soleta)",
                                              "Lloji": "brez i fshehur pas brezit te gjelber" if belt else
                                              "brez perimetral (30 cm nen soleten)", "Betoni": "C35/45"})
        if s == "K00":
            for j, t_ in enumerate(GEO["transfer"]):
                M.add("IfcBeam", f"Tra transferues {j + 1}", st, line_shape([t_[:2], t_[2:]], 0.80), z1 - 1.50, 1.50,
                      "C35/45", {"Seksioni": "80x150", "Lloji": "tra transferues nen kolonen P", "Betoni": "C35/45"})
        for b in GEO["core_beams"]:
            sec = S.lintel_sec(s, b)
            bw_, h_ = (int(v) / 100 for v in sec[2:].split("x"))
            M.add("IfcBeam", f"{b['id']} {s}", st, line_shape([b["p1"], b["p2"]], bw_), z1 - h_, h_, "C35/45",
                  {"Seksioni": f"{bw_ * 100:.0f}x{h_ * 100:.0f}", "Betoni": "C35/45",
                   "Lloji": "tra mbi korridor" if b["id"] in S.CORRIDOR_BEAMS else "tra mbi dere (ne mur)"})
    OUT.parent.mkdir(parents=True, exist_ok=True)
    M.f.write(str(OUT))
    return M


def check():
    f = ifcopenshell.open(str(OUT))
    n = {c: len(f.by_type(c)) for c in ("IfcColumn", "IfcWall", "IfcBeam", "IfcSlab", "IfcFooting", "IfcBuildingStorey")}
    n_planted = sum(1 for c in GEO["columns"] if c.get("from"))
    assert n["IfcColumn"] == len(GEO["columns"]) * len(S.STORIES) - n_planted * S.STORIES.index("K01"), n
    assert n["IfcSlab"] == len(S.STORIES) and n["IfcFooting"] == 1, n
    settings = ifcopenshell.geom.settings()
    for cls in ("IfcColumn", "IfcWall", "IfcBeam", "IfcSlab", "IfcFooting"):
        for e in f.by_type(cls)[:: max(1, len(f.by_type(cls)) // 25)]:
            assert len(ifcopenshell.geom.create_shape(settings, e).geometry.verts) > 0, e
    return n


if __name__ == "__main__":
    build()
    print(OUT, check(), round(OUT.stat().st_size / 1e6, 1), "MB")
