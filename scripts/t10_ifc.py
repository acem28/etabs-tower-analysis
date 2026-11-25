"""IFC4 model of the final design VF (variant vf_bb100) -> "ACE design/03_IFC/TOWER21_VF.ifc".
Every storey of the analysis model: circular columns, core walls, curved walls (true plan outline from the wall
panels), flush 100x40 beams (one IfcBeam per drawn member, curved ones as their plan outline), deep 1.0 m beams
(core coupling beams, door spandrels), slabs with the shaft openings, basement walls and the 2.50 m raft.
Sections, concrete classes and storey bands come from s02 (the ETABS model); a property set "ACE_Struktura"
carries section, concrete and the reinforcement chosen by the checks. Coordinates in metres, model origin =
grid 1 x grid 7 (as ETABS). Usage: uv run python t10_ifc.py   (self-check: element counts, every shape builds)"""
import math
import os

os.environ["VARIANT"] = "vf_bb100"
import ifcopenshell  # noqa: E402
import ifcopenshell.api as api  # noqa: E402
import ifcopenshell.geom  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402
from shapely.geometry import LineString, Point, Polygon as SPoly  # noqa: E402
from shapely.ops import unary_union  # noqa: E402

import s02_build_model as S  # noqa: E402

ROOT = S.ROOT
OUT = ROOT.parent / "ACE design" / "03_IFC" / "TOWER21_VF.ifc"
DATA = ROOT / "data" / "vf_bb100"
GEO = S.GEO
CLS = {35: "C35/45", 45: "C45/55", 50: "C50/60", 60: "C60/75"}


class Model:
    def __init__(self):
        f = self.f = api.run("project.create_file", version="IFC4")
        self.project = api.run("root.create_entity", f, ifc_class="IfcProject", name="TOWER 21 - ACE design (VF)")
        units = [api.run("unit.add_si_unit", f, unit_type=t) for t in ("LENGTHUNIT", "AREAUNIT", "VOLUMEUNIT")]
        api.run("unit.assign_unit", f, units=units)
        model = api.run("context.add_context", f, context_type="Model")
        self.body = api.run("context.add_context", f, context_type="Model", context_identifier="Body",
                            target_view="MODEL_VIEW", parent=model)
        self.site = api.run("root.create_entity", f, ifc_class="IfcSite", name="Tower21")
        self.building = api.run("root.create_entity", f, ifc_class="IfcBuilding", name="TOWER 21")
        api.run("aggregate.assign_object", f, products=[self.site], relating_object=self.project)
        api.run("aggregate.assign_object", f, products=[self.building], relating_object=self.site)
        self.storeys, self.mats, self.n = {}, {}, {}

    def storey(self, name, elev):
        st = api.run("root.create_entity", self.f, ifc_class="IfcBuildingStorey", name=name)
        st.Elevation = float(elev)
        api.run("aggregate.assign_object", self.f, products=[st], relating_object=self.building)
        self.storeys[name] = st
        return st

    def mat(self, name):
        if name not in self.mats:
            self.mats[name] = api.run("material.add_material", self.f, name=name,
                                      category="steel" if name.startswith("B500") else "concrete")
        return self.mats[name]

    def _profile(self, poly):
        """shapely Polygon -> IfcArbitraryClosedProfileDef (with voids if it has holes)."""
        f = self.f

        def curve(coords):
            pts = [tuple(map(float, c)) for c in coords[:-1]]
            return f.create_entity("IfcIndexedPolyCurve", Points=f.create_entity("IfcCartesianPointList2D",
                                   CoordList=pts + [pts[0]]))
        outer = curve(list(poly.exterior.coords))
        if poly.interiors:
            return f.create_entity("IfcArbitraryProfileDefWithVoids", ProfileType="AREA", OuterCurve=outer,
                                   InnerCurves=[curve(list(r.coords)) for r in poly.interiors])
        return f.create_entity("IfcArbitraryClosedProfileDef", ProfileType="AREA", OuterCurve=outer)

    def add(self, cls, name, storey, geom, z0, depth, material, props, predefined=None):
        """Extruded plan shape(s) from z0 up by depth, contained in the storey."""
        polys = [g for g in getattr(geom, "geoms", [geom]) if g.area > 1e-4]
        if not polys:
            return None
        e = api.run("root.create_entity", self.f, ifc_class=cls, name=name, predefined_type=predefined)
        items = []
        for g in polys:
            prof = self._profile(g.simplify(0.002))
            rep = api.run("geometry.add_profile_representation", self.f, context=self.body, profile=prof, depth=depth)
            items += list(rep.Items)
        rep.Items = items
        api.run("geometry.assign_representation", self.f, product=e, representation=rep)
        m = np.eye(4)
        m[2, 3] = z0
        api.run("geometry.edit_object_placement", self.f, product=e, matrix=m, is_si=True)
        api.run("spatial.assign_container", self.f, products=[e], relating_structure=storey)
        api.run("material.assign_material", self.f, products=[e], material=self.mat(material))
        ps = api.run("pset.add_pset", self.f, product=e, name="ACE_Struktura")
        api.run("pset.edit_pset", self.f, pset=ps, properties={k: str(v) for k, v in props.items()})
        self.n[cls] = self.n.get(cls, 0) + 1
        return e


def reinforcement():
    """Per storey: std column bars, end-column bars (big group), wall web / boundary steel, from the final checks."""
    col = pd.read_csv(DATA / "check_columns.csv")
    col = col[col.group == "std"].set_index("story")
    walls = pd.read_csv(DATA / "check_walls.csv")
    shear = pd.read_csv(DATA / "check_wall_shear.csv")
    out = {}
    for s in S.STORIES:
        cw = walls[(walls.story == s)]
        out[s] = {"col": f"{col.loc[s, 'bars']} + spirale {col.loc[s, 'trans']}" if s in col.index else "",
                  "wall": {r.box: f"rho_b {100 * r.rho_b:.1f}%, vertikale {r.web_v}" for r in cw.itertuples()},
                  "web_h": {r.wall: r.web for r in shear[shear.story == s].itertuples()}}
    return out


def build():
    M = Model()
    rb = reinforcement()
    zs = [S.BASE] + list(S.ELEV)
    # raft
    base = M.storey("Themeli -12.77", S.BASE)
    M.add("IfcFooting", "Pllake themeli 250 cm", base, SPoly(GEO["basement_wall"]["outer_face"]), S.BASE - 2.50, 2.50,
          "C35/45", {"Seksioni": "pllake h = 2.50 m", "Betoni": "C35/45"})
    members = GEO.get("members", [])
    member_lines = [LineString(mb["pts"]) for mb in members]
    for i, s in enumerate(S.STORIES):
        z0, z1 = zs[i], zs[i + 1]
        h = z1 - z0
        st = M.storey(f"{s} ({z1:+.2f})", z0)
        plan = GEO["plans"][S.PLAN.get(s, "typ")]
        slab_t = 0.40 if S.PLAN.get(s, "typ") == "typ" else 0.20
        # columns
        for c in GEO["columns"]:
            grp = c.get("group", "std")
            d, fck = S.col_d(s, grp), S.col_fck(s, grp)
            pier = S.LOBE_COLS.get(c["id"])
            bars = rb[s]["col"] if pier is None else "element kufitar i murit " + pier + " (shih tabelen K-07)"
            M.add("IfcColumn", c["id"], st, Point(c["x"], c["y"]).buffer(d / 2, 24), z0, h - slab_t, CLS[fck],
                  {"Seksioni": f"D{d * 100:.0f}", "Betoni": CLS[fck], "Armatura": bars, "Kati": s})
        # core walls
        for w in GEO["core_walls"]:
            t = S.wall_t(s, w["t"])
            g = LineString([w["p1"], w["p2"]]).buffer(t / 2, cap_style="square", join_style="mitre")
            box = S.CORE_BOX[w["id"]]
            M.add("IfcWall", f"{w['id']} (kutia {box})", st, g, z0, h - slab_t, CLS[S.wall_fck(s)],
                  {"Trashesia": f"{t * 100:.0f} cm", "Betoni": CLS[S.wall_fck(s)], "Pier": box,
                   "Armatura": rb[s]["wall"].get(box, ""), "Horizontale": rb[s]["web_h"].get(w["id"], "")})
        # curved walls
        for k, pr in GEO["curved"]["piers"].items():
            t = S.lobe_t(s)
            g = LineString(pr["pts"]).buffer(t / 2, cap_style="flat", join_style="mitre")
            M.add("IfcWall", f"Mur harkor {k}", st, g, z0, h - slab_t, CLS[S.lobe_fck(s)],
                  {"Trashesia": f"{t * 100:.0f} cm", "Betoni": CLS[S.lobe_fck(s)], "Pier": k,
                   "Kolona ne skaje": ", ".join(pr["cols"]), "Armatura": rb[s]["wall"].get(k, ""),
                   "Horizontale": rb[s]["web_h"].get(k, "")})
        # basement walls
        if s in S.BASEMENTS:
            cl = GEO["basement_wall"]["centreline"]
            for j, (a, b) in enumerate(zip(cl, cl[1:] + cl[:1])):
                M.add("IfcWall", f"Mur bodrumi {j + 1}", st, LineString([a, b]).buffer(0.15, cap_style="flat"), z0,
                      h - slab_t, "C35/45", {"Trashesia": "30 cm", "Betoni": "C35/45"})
        # slab with the shaft openings
        slab = SPoly(plan["slab_outline"]).difference(unary_union([SPoly(o) for o in GEO["core_openings"]]))
        M.add("IfcSlab", f"Soleta {s}", st, slab, z1 - slab_t, slab_t, "C35/45",
              {"Seksioni": "waffle 40 cm (brinje 16/65, pllake 7 cm)" if slab_t == 0.40 else "e plote 20 cm",
               "Betoni": "C35/45"}, predefined="FLOOR")
        # flush beams 100x40: drawn members + extra basement / ground-floor beams of the DWG
        for j, mb in enumerate(members):
            g = LineString(mb["pts"]).buffer(0.5, cap_style="flat", join_style="mitre")
            M.add("IfcBeam", f"Tra 100x40 {j + 1} {s}", st, g, z1 - 0.40, 0.40, "C35/45",
                  {"Seksioni": "100x40 (brenda soletes)", "Lloji": "harkor" if mb["kind"] == "curved" else "i drejte",
                   "Gjatesia (m)": f"{mb['L']:.2f}", "Betoni": "C35/45"})
        extra = [b for b in plan["beams"]
                 if not any(LineString([b[:2], b[2:]]).centroid.distance(ln) < 0.05 for ln in member_lines)]
        for j, b in enumerate(extra):
            M.add("IfcBeam", f"Tra 100x40 DWG {j + 1} {s}", st, LineString([b[:2], b[2:]]).buffer(0.5, cap_style="flat"),
                  z1 - 0.40, 0.40, "C35/45", {"Seksioni": "100x40", "Betoni": "C35/45"})
        # deep beams 1.0 m: core coupling beams and door spandrels (hung from the slab top)
        for b in GEO["core_beams"]:
            bw = max(b["b"], S.wall_t(s, 0.40))
            M.add("IfcBeam", f"{b['id']} {s}", st, LineString([b["p1"], b["p2"]]).buffer(bw / 2, cap_style="flat"),
                  z1 - S.LINTEL_H, S.LINTEL_H, "C35/45",
                  {"Seksioni": f"{bw * 100:.0f}x{S.LINTEL_H * 100:.0f}", "Lloji": "tra lidhes i berthames",
                   "Betoni": "C35/45"})
        for j, d in enumerate(GEO["curved"]["doors"]):
            t = S.lobe_t(s)
            M.add("IfcBeam", f"Tra mbi dere {j + 1} {s}", st, LineString([d[:2], d[2:]]).buffer(t / 2, cap_style="flat"),
                  z1 - S.LINTEL_H, S.LINTEL_H, "C35/45",
                  {"Seksioni": f"{t * 100:.0f}x{S.LINTEL_H * 100:.0f}", "Lloji": "tra mbi dere", "Betoni": "C35/45"})
    OUT.parent.mkdir(parents=True, exist_ok=True)
    M.f.write(str(OUT))
    return M


def check(M):
    f = ifcopenshell.open(str(OUT))
    n = {c: len(f.by_type(c)) for c in ("IfcColumn", "IfcWall", "IfcBeam", "IfcSlab", "IfcFooting", "IfcBuildingStorey")}
    assert n["IfcColumn"] == len(GEO["columns"]) * len(S.STORIES), n
    assert n["IfcSlab"] == len(S.STORIES) and n["IfcFooting"] == 1, n
    settings = ifcopenshell.geom.settings()
    for cls in ("IfcColumn", "IfcWall", "IfcBeam", "IfcSlab", "IfcFooting"):
        for e in f.by_type(cls)[:: max(1, len(f.by_type(cls)) // 25)]:
            shape = ifcopenshell.geom.create_shape(settings, e)
            assert len(shape.geometry.verts) > 0, e
    return n


if __name__ == "__main__":
    M = build()
    print(OUT, check(M), round(OUT.stat().st_size / 1e6, 1), "MB")
