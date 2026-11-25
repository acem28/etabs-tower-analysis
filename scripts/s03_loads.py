"""Stage 3: load patterns, loads, modal + EC8 response-spectrum cases, mass source and EN 1990 combinations.
Attaches to the open Tower21 model (built by s02). Values: docs/PLAN.md and actions.py."""
import math
import sys

from etabs import connect, ok
from actions import spectrum_points, wind_story_forces, earth_pressure, water_pressure
from s02_build_model import GEO, ELEV, STORIES, EDB

Q_FACTOR = float(sys.argv[1]) if len(sys.argv) > 1 else 3.0  # behaviour factor, set from Stage 4 classification
AMP = float(sys.argv[2]) if len(sys.argv) > 2 else 1.0  # EN 1998-1 §4.4.2.2(3): 1/(1-theta) on Ex/Ey when 0.1 < theta <= 0.2
FACADE = 3.5  # kN/m along the tower edge, every level from ±0.00 to the roof
RAFT_UNDERSIDE, WATER_LEVEL = 15.27, 4.5  # depths below ±0.00

# pattern -> ETABS type (1 Dead, 2 SuperDead, 3 Live, 6 Wind, 7 Snow, 8 Other, 11 RoofLive); ETABS refuses
# the earth-pressure types through the API, so earth (HE) and water (HW) are "Other" and enter combos as permanent
PATTERNS = {"Gs": 2, "Gm": 2, "GR": 2, "Gf": 2, "Q": 3, "QC": 3, "QF": 3, "QH": 11, "S": 7,
            "WX": 6, "WY": 6, "HE": 8, "HW": 8}
# floor loads kN/m2 by storey type (notes: finishes 2.0, partitions 1.5, terrace layers 2.0; Q upper end of ranges)
FLOOR = {"basement": {"Gs": 2.0, "QF": 2.5},
         "ground": {"Gs": 2.0, "Gm": 1.5, "QC": 5.0},
         "residential": {"Gs": 2.0, "Gm": 1.5, "Q": 2.0},
         "roof": {"GR": 2.0, "QH": 0.4, "S": 0.40}}
G_ALL = ["G", "Gs", "Gm", "GR", "Gf", "HE", "HW"]
PSI2 = {"Q": 0.3, "QC": 0.6, "QF": 0.6}          # EN 1990 Tab. A1.1 (A: 0.3, C/D/F: 0.6; H and snow: 0)
PSI1 = {"Q": 0.5, "QC": 0.7, "QF": 0.7}
PSI0 = {"Q": 0.7, "QC": 0.7, "QF": 0.7}


def poly_area(P):
    return abs(sum(P[i - 1][0] * P[i][1] - P[i][0] * P[i - 1][1] for i in range(len(P))) / 2)


def storey_type(s):
    return "basement" if s in ("K-3", "K-2", "K-1") else "ground" if s == "K00" else "roof" if s == "K21" else "residential"


def group(m, name):
    r = m.GroupDef.GetAssignments(name, 0, [], [])
    return list(r[2])


def edit_table(m, key, fields, rows):
    flat = [str(v) for r in rows for v in r]
    ok(m.DatabaseTables.SetTableForEditingArray(key, 0, fields, len(rows), flat), f"stage {key}")
    r = m.DatabaseTables.ApplyEditedTables(True, 0, 0, 0, 0, "")
    if r[0] or r[1]:
        raise RuntimeError(f"{key}: {r[0]} fatal, {r[1]} errors\n{r[4]}")


def patterns(m):
    ok(m.LoadPatterns.ChangeName("Dead", "G"), "rename Dead")
    ok(m.LoadCases.ChangeName("Dead", "G"), "rename Dead case")
    ok(m.LoadCases.Delete("Live"), "delete Live case")
    ok(m.LoadPatterns.Delete("Live"), "delete Live")
    for name, kind in PATTERNS.items():
        ok(m.LoadPatterns.Add(name, kind, 0, True), f"pattern {name}")


def floor_loads(m):
    for n in group(m, "SLABS"):
        story = m.AreaObj.GetLabelFromName(n, "", "")[1]
        for pat, val in FLOOR[storey_type(story)].items():
            ok(m.AreaObj.SetLoadUniform(n, pat, val, 10, True, "Global"), f"floor load {pat}")


def facade_loads(m):
    """Facade line load as point loads on the slab-edge vertices (each takes half of both adjacent chords).
    ponytail: ETABS drops ~55 % of a line load drawn on null frames along a slab boundary (checked), points don't."""
    edge = GEO["plans"]["typ"]["slab_outline"]
    n = len(edge)
    share = [FACADE * (math.dist(edge[i - 1], edge[i]) + math.dist(edge[i], edge[(i + 1) % n])) / 2 for i in range(n)]
    # ±0.00: the tower edge lies inside the larger basement-roof slab, where loose points would not be meshed
    # (they become free masses); spread the ground-floor facade weight over that slab instead
    k00 = [a for a in group(m, "SLABS") if m.AreaObj.GetLabelFromName(a, "", "")[1] == "K00"]
    a_k00 = poly_area(GEO["plans"]["pm000"]["slab_outline"]) - sum(poly_area(o) for o in GEO["core_openings"])
    for a in k00:
        ok(m.AreaObj.SetLoadUniform(a, "Gf", sum(share) / a_k00, 10, True, "Global"), "facade K00")
    for i, s in enumerate(STORIES[4:], start=4):  # K01 .. K21: points merge onto the slab-edge vertices
        for (x, y), f in zip(edge, share):
            p = ok(m.PointObj.AddCartesian(x, y, ELEV[i], "", "", "Global", False, 0), "facade point")[0]  # merge onto slab vertex
            ok(m.PointObj.SetLoadForce(p, "Gf", [0, 0, -f, 0, 0, 0], True, "Global"), "facade load")


def basement_loads(m):
    """Earth (HE) and water (HW) pressure on the basement walls, normal to each panel, pointing inward;
    water uplift on the raft. Panels follow the CCW wall centreline, so inward = left normal."""
    for n in group(m, "BASEMENT-WALL"):
        pts = m.AreaObj.GetPoints(n, 0, [])[1]
        xyz = [m.PointObj.GetCoordCartesian(p, 0, 0, 0)[:3] for p in pts]
        (x1, y1, z0), (x2, y2, _), (_, _, z1) = xyz[0], xyz[1], xyz[2]
        L = math.hypot(x2 - x1, y2 - y1)
        nx, ny = -(y2 - y1) / L, (x2 - x1) / L
        d_top, d_bot = -max(z0, z1), -min(z0, z1)
        for pat, fn in (("HE", earth_pressure), ("HW", water_pressure)):
            p = (fn(d_top) + 4 * fn((d_top + d_bot) / 2) + fn(d_bot)) / 6  # Simpson average over the panel
            if p > 0:
                ok(m.AreaObj.SetLoadUniform(n, pat, p * nx, 4, True, "Global"), "wall X")
                ok(m.AreaObj.SetLoadUniform(n, pat, p * ny, 5, False, "Global"), "wall Y")
    uplift = water_pressure(RAFT_UNDERSIDE)
    for n in group(m, "RAFT"):
        ok(m.AreaObj.SetLoadUniform(n, "HW", uplift, 6, True, "Global"), "uplift")


def wind_loads(m):
    xs = [p[0] for p in GEO["plans"]["typ"]["slab_outline"]]
    ys = [p[1] for p in GEO["plans"]["typ"]["slab_outline"]]
    levels = ELEV[4:]  # K01 .. K21, metres above ±0.00
    tops = {}
    for n in group(m, "COLUMNS"):
        story = m.FrameObj.GetLabelFromName(n, "", "")[1]
        tops.setdefault(story, []).append(m.FrameObj.GetPoints(n, "", "")[1])
    out = {}
    for pat, width, axis in (("WX", max(ys) - min(ys), 0), ("WY", max(xs) - min(xs), 1)):
        forces = wind_story_forces(levels, width)
        for s, f in zip(STORIES[4:], forces):
            for p in tops[s]:
                v = [0.0] * 6
                v[axis] = f / len(tops[s])
                ok(m.PointObj.SetLoadForce(p, pat, v, True, "Global"), "wind point")
        out[pat] = sum(forces)
    return out


def seismic(m):
    rows = []
    for fname, pts in (("EC8-Sd", spectrum_points(Q_FACTOR)), ("EC8-Se", spectrum_points(1.0, elastic=True))):
        rows += [[fname, t, round(v, 5), 0.05 if i == 0 else ""] for i, (t, v) in enumerate(pts)]
    edit_table(m, "Functions - Response Spectrum - User Defined", ["Name", "Period", "Value", "DampRatio"], rows)
    ok(m.LoadCases.Delete("Modal"), "delete eigen modal")
    ok(m.LoadCases.ModalRitz.SetCase("Modal"), "ritz")
    ok(m.LoadCases.ModalRitz.SetNumberModes("Modal", 60, 1), "ritz modes")
    ok(m.LoadCases.ModalRitz.SetLoads("Modal", 3, ["Accel"] * 3, ["UX", "UY", "RZ"], [0] * 3, [99.0] * 3), "ritz loads")
    # Ex/Ey: design spectrum (forces). Ex-el/Ey-el: elastic spectrum, for displacements only:
    # ds = q*de equals the elastic response for T > TC, and the beta*ag floor is a force floor, not a displacement one
    for name, u, fn in (("Ex", "U1", "EC8-Sd"), ("Ey", "U2", "EC8-Sd"), ("Ex-el", "U1", "EC8-Se"), ("Ey-el", "U2", "EC8-Se")):
        ok(m.LoadCases.ResponseSpectrum.SetCase(name), f"RS {name}")
        sf = 9.80665 * (AMP if fn == "EC8-Sd" else 1.0)  # amplification on design forces only, never on drifts
        ok(m.LoadCases.ResponseSpectrum.SetLoads(name, 1, [u], [fn], [sf], ["Global"], [0.0]), "RS load")
        ok(m.LoadCases.ResponseSpectrum.SetModalCase(name, "Modal"), "RS modal")
        ok(m.LoadCases.ResponseSpectrum.SetEccentricity(name, 0.05), "RS eccentricity")
    loads = [("Gs", 1), ("Gm", 1), ("GR", 1), ("Gf", 1)] + [(p, v) for p, v in PSI2.items()]
    first = ["MsSrc1", "Yes", "Yes", "No", "Yes", "Yes", "Yes", "Yes", "No", "", ""]
    rows = [first + [loads[0][0], loads[0][1]]] + [["MsSrc1"] + [""] * 10 + [p, v] for p, v in loads[1:]]
    edit_table(m, "Mass Source Definition", ["Name", "IsDefault", "IncLateral", "IncVertical", "LumpMass", "SourceSelf",
                                             "SourceAdded", "SourceLoads", "MoveMass", "RatioX", "RatioY",
                                             "LoadPattern", "Multiplier"], rows)


def combos(m):
    made = set()

    def add(name, items, kind=0):  # kind 0 = linear add, 1 = envelope
        ok(m.RespCombo.Add(name, kind), f"combo {name}")
        for case, sf in items:
            ok(m.RespCombo.SetCaseList(name, 1 if case in made else 0, case, sf), f"{name}<-{case}")
        made.add(name)

    g = lambda f: [(c, f) for c in G_ALL]
    q_all = [("Q", 1.5), ("QC", 1.5), ("QF", 1.5), ("QH", 1.5)]
    add("ULS1", g(1.35) + q_all + [("S", 0.75)])
    for w, s in (("WX", 1), ("WX", -1), ("WY", 1), ("WY", -1)):
        tag = f"{w}{'+' if s > 0 else '-'}"
        add(f"ULS2-{tag}", g(1.35) + [(w, 1.5 * s)] + [(p, 1.5 * v) for p, v in PSI0.items()])
        add(f"ULS3-{tag}", g(1.35) + q_all + [(w, 0.9 * s)])
        add(f"ULS4-{tag}", g(1.0) + [(w, 1.5 * s)])
    seis = g(1.0) + list(PSI2.items())
    add("SEIS-X", seis + [("Ex", 1.0), ("Ey", 0.3)])
    add("SEIS-Y", seis + [("Ex", 0.3), ("Ey", 1.0)])
    add("SLS-CHAR", g(1.0) + [("Q", 1), ("QC", 1), ("QF", 1), ("QH", 1), ("S", 0.5)])
    add("SLS-FREQ", g(1.0) + list(PSI1.items()))
    add("SLS-QP", g(1.0) + list(PSI2.items()))
    uls = ["ULS1"] + [f"ULS{k}-{w}" for k in (2, 3, 4) for w in ("WX+", "WX-", "WY+", "WY-")]
    add("ENV-ULS", [(c, 1) for c in uls], kind=1)
    add("ENV-SEIS", [("SEIS-X", 1), ("SEIS-Y", 1)], kind=1)
    add("ENV-DESIGN", [("ENV-ULS", 1), ("ENV-SEIS", 1)], kind=1)


def main(m=None):
    m = m or connect()[1]
    ok(m.SetModelIsLocked(False), "unlock")
    patterns(m)
    floor_loads(m)
    facade_loads(m)
    basement_loads(m)
    wind = wind_loads(m)
    seismic(m)
    combos(m)
    ok(m.File.Save(str(EDB)), "Save")
    print(f"loads applied; q = {Q_FACTOR}, P-delta amplification {AMP:.3f}; wind base shear WX {wind['WX']:,.0f} kN, WY {wind['WY']:,.0f} kN")


if __name__ == "__main__":
    main()
