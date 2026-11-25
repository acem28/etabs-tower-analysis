"""Stage 2: build the Tower 21 ETABS model from data/geometry.json (units kN, m, C).

Levels follow the DWG section: raft top -12.77 = base, basement slabs -9.80/-6.82/-3.85/±0.00,
+6.47, then 18 x 3.50 m and 2 x 4.90 m storeys (K10 and K17) up to +79.27.
Leaves ETABS open with the saved model model/Tower21.edb.
"""
import json
import math
import os
import time
from itertools import accumulate
from pathlib import Path

from etabs import connect, ok, KN_M_C

ROOT = Path(__file__).resolve().parents[1]
T0 = time.time()

BASE = -12.77
STORIES = (["K-3", "K-2", "K-1", "K00", "K01"] + [f"K{i:02d}" for i in range(2, 22)])
HEIGHTS = [2.97, 2.98, 2.97, 3.85, 6.47] + [4.90 if i in (10, 17) else 3.50 for i in range(2, 22)]
ELEV = [round(BASE + z, 3) for z in accumulate(HEIGHTS)]
assert abs(ELEV[3]) < 1e-6 and abs(ELEV[4] - 6.47) < 1e-6 and abs(ELEV[-1] - 79.27) < 1e-6, ELEV
PLAN = {"K-3": "basement", "K-2": "basement", "K-1": "basement", "K00": "pm000", "K01": "p647"}  # rest: typ

# VARIANT (env): asdrawn = DWG as given; fixed = heavy strengthening (thick uncoupled core boxes, big columns);
# eco* = economical options: the four core boxes coupled into one core by deep beams across the lift lobby, plus
# (eco_edge) perimeter edge beams, (eco_outrig) outrigger walls in the two 4.90 m storeys, (eco_lobe) walls in the lobes.
# Bands: (last storey of the band, value, fck) listed bottom-up.
INTER_BOX = ("T-2sh", "T-ash3a", "T-ash3b", "T-sh2c", "T-sh2d", "T-sh2a", "T-sh2b")  # beams joining two core boxes
ECO = {"col": [("K02", 0.90, 60), ("K05", 0.80, 60), ("K08", 0.80, 50), ("K21", 0.80, 45)],
       "wall": [("K00", 0.80, 60), ("K10", 0.50, 50), ("K17", 0.40, 45), ("K21", 0.30, 45)], "shaft": 0.25,
       "lintel_h": 1.00, "links": (), "waffle": (0.07, 0.16), "deep_ei": 0.2, "extras": ()}
CFG = {
    "asdrawn": {"col": [("K21", 0.80, 45)], "wall": [("K21", None, 45)], "shaft": None, "lintel_h": 0.40,
                "links": (), "waffle": (0.05, 0.15), "deep_ei": 0.5, "extras": ()},
    "fixed": {"col": [("K-1", 1.10, 45), ("K04", 1.00, 45), ("K08", 0.90, 45), ("K21", 0.80, 45)],
              "wall": [("K00", 0.80, 60), ("K10", 0.80, 45), ("K17", 0.60, 45), ("K21", 0.40, 45)], "shaft": 0.30,
              "lintel_h": 1.00, "links": INTER_BOX, "waffle": (0.07, 0.16), "deep_ei": 0.2, "extras": ()},
    "eco": ECO,
    "eco_edge": {**ECO, "extras": ("edge",)},
    "eco_flush": {**ECO, "extras": ("flush",)},
    "eco_outrig": {**ECO, "extras": ("outrigger",)},
    "eco_lobe": {**ECO, "extras": ("lobe",)},
    # recommended: option C (coupled core + perimeter edge beams) trimmed to the lightest sizes that pass:
    # columns Ø80 above ground (Ø90 only in the parking levels), core walls 60 cm in the basement
    "rec": {**ECO, "col": [("K00", 0.90, 60), ("K05", 0.80, 60), ("K08", 0.80, 50), ("K21", 0.80, 45)],
            "wall": [("K00", 0.60, 50), ("K10", 0.50, 50), ("K17", 0.40, 45), ("K21", 0.30, 45)],
            "extras": ("edge",)},
}
# beam-offset diagnostics on R (design-log entry 1). The hung edge/coupling beams use top-centre insertion with the
# stiffness transformed to the offset, under rigid diaphragms: the diaphragm stops the beam top from stretching,
# so the beam may act as fully composite with an infinitely stiff slab flange. edge_tf / lintel_tf = False drops
# the transform (lower bound). semi = semi-rigid diaphragms + physical offsets + composite stiffness halved.
CFG.update({
    "rec_c": CFG["rec"],                                              # control: R as is, run at q 2.64
    "rec_ne": {**CFG["rec"], "edge_tf": False},
    "rec_nl": {**CFG["rec"], "lintel_tf": False},
    "rec_nb": {**CFG["rec"], "edge_tf": False, "lintel_tf": False},
    "rec_sr": {**CFG["rec"], "semi": True},
    # W3 sensitivity on the best-estimate model (design-log entry 2): edge beams 0.35 EI, coupling beams 0.15 / 0.3 EI
    "rec_sr_e35": {**CFG["rec"], "semi": True, "edge_ei": 0.35},
    "rec_sr_c15": {**CFG["rec"], "semi": True, "deep_ei": 0.15},
    "rec_sr_c30": {**CFG["rec"], "semi": True, "deep_ei": 0.30},
    # torsion fix candidates (design-log entry 3), best-estimate modelling: lobe walls (option E positions), with and
    # without R's edge beams
    "rlw_sr": {**CFG["rec"], "semi": True, "extras": ("edge", "lobe")},
    # storey overrides from the EC8 wall detailing check (s05f, design-log entry 4): K01 is 6.47 m (clear 6.27 m), so
    # webs >= hs/20 (§5.4.1.2.3) and confined wall ends >= hs/15 = 0.42 m (§5.4.3.4.2(10)); in K00 the lift-shaft
    # walls reach the confined end zone of box B (hs/10 = 0.37 m)
    "lw_sr": {**CFG["rec"], "semi": True, "extras": ("lobe",),
              "t_over": {"K00": {"shaft": 0.40}, "K01": {"lobe": 0.45, "shaft": 0.50}}},
})
# W3 sensitivity on the lobe-wall design (design-log entry 3)
CFG.update({
    "lw_sr_c15": {**CFG["lw_sr"], "deep_ei": 0.15},
    "lw_sr_w35": {**CFG["lw_sr"], "lobe_mod": 0.35},
    "lw_sr_ks05": {**CFG["lw_sr"], "ks": 0.5},
    "lw_sr_ks2": {**CFG["lw_sr"], "ks": 2.0},
    "lw_sr_rd": {**CFG["lw_sr"], "rigid_d": True},
    # backstay upper bound for the ±0.00 slab design (s05e): uncracked 40 cm slab at ±0.00 over the whole plan +
    # soft soil; a rigid diaphragm (lw_sr_rd) is not physical for the transfer forces
    "lw_sr_bk": {**CFG["lw_sr"], "ks": 0.5, "slab000": 0.40},
    "eco_edge_sr": {**CFG["eco_edge"], "semi": True},   # report option C2 in the best-estimate modelling
})
# design T ("trung", branch trung-T): the user's scheme - L's coupled core + curved bearing walls in the two side
# lobes (with doors, tied to the core by deep links) + a regular radial beam layout with a column at each lobe
# centre; the DWG interior columns are removed (geometry from t01_geometry_T.py). Curved walls follow the lobe-wall
# rules of L (30 cm, 45 cm in K01, 50 cm C60/75 in the basements); lobe-centre and ring columns are larger.
CFG.update({
    "tr": {**CFG["lw_sr"], "extras": ("curved",), "geo": "geometry_T.json",
           "col_big": [("K00", 1.10, 60), ("K05", 1.00, 60), ("K10", 1.00, 50), ("K21", 0.90, 45)]},
})
# sensitivity of design T (same set as L): coupling beams 0.15 EI, curved walls 0.35, soft / stiff soil, rigid floors,
# backstay upper bound for the ±0.00 slab
CFG.update({
    "tr_c15": {**CFG["tr"], "deep_ei": 0.15},
    "tr_w35": {**CFG["tr"], "lobe_mod": 0.35},
    "tr_ks05": {**CFG["tr"], "ks": 0.5},
    "tr_ks2": {**CFG["tr"], "ks": 2.0},
    "tr_rd": {**CFG["tr"], "rigid_d": True},
    "tr_bk": {**CFG["tr"], "ks": 0.5, "slab000": 0.40},
    # torsion probes (t02_torsion_probe.py): b = top ring open to the south (horseshoe), c = b + 2 doors in each
    # upper arm, d = c with ring R 5.5 (geometries from t01 with T_RING_OPEN / T_UP_DOORS / T_RING_R)
    "trp_b": {**CFG["tr"], "geo": "geometry_Tb.json"},
    "trp_c": {**CFG["tr"], "geo": "geometry_Tc.json"},
    "trp_d": {**CFG["tr"], "geo": "geometry_Td.json"},
    "trp_e": {**CFG["tr"], "geo": "geometry_Te.json"},   # c + the upper arms tied to the core by flush 70x40 beams
    "trp_u": {**CFG["tr"], "geo": "geometry_Tu.json"},   # the user's markup: KW/KE columns, ring in 4 wall pieces
    "trp_r3": {**CFG["tr"], "geo": "geometry_Tr3.json"},  # three closed rings (side lobes too, no CL/CR columns)
    "trp_f": {**CFG["tr"], "geo": "geometry_Tf.json"},    # T1 with the closed top ring at R 5.5
    # concept D of the four-concept sheet: frames + curved walls on the outer side of each lobe (t05_geometry_D.py)
    "trp_conD": {**CFG["tr"], "geo": "geometry_D.json"},
})
# design VF (the user's final typical floor, t08_geometry_VF.py): rings with curved walls and doors, flush 100x40
# beams (curved and straight), all other sections, storey heights and the raft as approved; sensitivity set as T
CFG["vf"] = {**CFG["tr"], "geo": "geometry_VF.json", "beam": "T-100x40"}
# design loop 1: VF fails at the curved walls (short 30 cm piers without boundary columns, K01-K09): a D80 column at
# both ends of every curved wall makes them barbell walls, as the lobe walls of L (t08_geometry_VF.py, VF_BB=1)
CFG["vf_bb"] = {**CFG["vf"], "geo": "geometry_VFbb.json"}
# design loop 2: vf_bb leaves nu_d 0.40-0.435 in the curved walls M7 / M11 at K01-K03: C60/75 for the curved walls
# up to K05 (the columns are C60/75 there already); the end columns' spirals are sized for their wall-shear share
CFG["vf_bb60"] = {**CFG["vf_bb"], "lobe_c60": ("K01", "K02", "K03", "K04", "K05")}
# design loop 3: vf_bb60 needs > 4 % steel in the D80 end columns of M4 at K02 (and 4 % in M2, M3, M9, M10): end
# columns D100 to K05, D90 to K10, D80 above (sizes of the project), centres 0.50 m inside the drawn wall ends so
# the doors stay 1.20 m clear (t08_geometry_VF.py with VF_BB=1 VF_BB_IN=0.50 VF_BB_GROUP=big)
CFG["vf_bb100"] = {**CFG["vf_bb60"], "geo": "geometry_VFbb100.json",
                   "col_big": [("K00", 1.00, 60), ("K05", 1.00, 60), ("K10", 0.90, 50), ("K21", 0.80, 45)]}
# final VF design (approved by the user 2026-11-08) = vf_bb100; its sensitivity set, as for L and T
CFG.update({f"vfb_{k}": {**CFG["vf_bb100"], **v} for k, v in {
    "c15": {"deep_ei": 0.15}, "w35": {"lobe_mod": 0.35}, "ks05": {"ks": 0.5}, "ks2": {"ks": 2.0},
    "rd": {"rigid_d": True}, "bk": {"ks": 0.5, "slab000": 0.40}}.items()})
CFG.update({f"vf_{k}": {**CFG["vf"], **v} for k, v in {
    "c15": {"deep_ei": 0.15}, "w35": {"lobe_mod": 0.35}, "ks05": {"ks": 0.5}, "ks2": {"ks": 2.0},
    "rd": {"rigid_d": True}, "bk": {"ks": 0.5, "slab000": 0.40}}.items()})
# scheme A "pa" (pa ndërhyrje, approved 2026-11-08): no change to the architecture. DWG core boxes (40 cm, outline as
# drawn) coupled by deep lintels over the doors inside the walls (1.00 m; 0.80 m in the 2.97 m basement storeys) and
# 0.80 m beams across the core corridors (2.60 m clear under them); the 17 DWG facade columns + 14 new Ø80 columns
# in the empty facade pilasters (planted at ±0.00 on transfer beams, parking below), all Ø80; a flush 150x40 band
# inside the slab edge joining the 31 facade columns on every tower floor (z02_geometry_PA.py -> geometry_PA.json)
CORRIDOR_BEAMS = ("T-2sh", "T-ash3a", "T-ash3b", "T-sh2c", "T-sh2d")
CFG["pa"] = {"col": [("K05", 0.80, 60), ("K10", 0.80, 50), ("K21", 0.80, 45)],
             "wall": [("K05", 0.40, 60), ("K10", 0.40, 50), ("K21", 0.40, 45)], "shaft": None,
             "lintel_h": 1.00, "lintel_h_low": 0.80, "lintel_h_corr": 0.80, "links": (), "waffle": (0.07, 0.16),
             "deep_ei": 0.2, "extras": ("band", "transfer"), "semi": True, "geo": "geometry_PA.json"}
# scheme A torsion probes (r/ls 0.97 / 0.85 < 1): hidden stiffeners only.
#   band_w: wider flush band (solid slab strip at the edge); band_h > 0.40: down-stand band (visible, info only)
#   fac_rect: facade columns oval 120x60 inside the pilaster (long side along the facade), modelled as the
#             rectangle with the same area and strong-axis I (1.04 x 0.54)
#   lintel_by: in-wall door lintels as deep as the wall above the door allows (door head 2.10 m + 0.10 floor)
LINTEL_BY = {"K00": 1.55, "K01": 2.00, "K10": 2.00, "K17": 2.00, "_typ": 1.30}
CFG.update({
    "pa_all": {**CFG["pa"], "band_w": 2.50, "fac_rect": (1.04, 0.54), "lintel_by": LINTEL_BY},
    "pa_bl": {**CFG["pa"], "band_w": 2.50, "lintel_by": LINTEL_BY},
    "pa_dn": {**CFG["pa"], "band_w": 2.50, "band_h": 0.60, "fac_rect": (1.04, 0.54), "lintel_by": LINTEL_BY},
    # EC8 §5.4.1.2.1(3): a primary beam framing into a column is at most min(bc + hw, 2 bc) wide (bc = 0.60 normal to
    # the facade for the pilaster column): the band counts with 1.20 m at most
    "pa_h40": {**CFG["pa"], "band_w": 1.20, "fac_rect": (1.04, 0.54), "lintel_by": LINTEL_BY},
    "pa_e60": {**CFG["pa"], "band_w": 1.20, "band_h": 0.60, "fac_rect": (1.04, 0.54), "lintel_by": LINTEL_BY},
    "pa_e70": {**CFG["pa"], "band_w": 1.00, "band_h": 0.70, "fac_rect": (1.04, 0.54), "lintel_by": LINTEL_BY},
})
# belts: the architectural section (DWG, cut through pilaster P11) shows 2.6 m tall green scalloped facade bands at the
# slabs KATI 1, 9, 10, 16, 17 and 21 (= tops of model storeys K01, K09, K10, K16, K17, K21), reaching ~1.4-1.6 m
# below the slab: a deep perimeter belt hung from the slab (60 x 140 from the slab top) stays hidden behind them
BELT_STOREYS = ("K01", "K09", "K10", "K16", "K17", "K21")
CFG.update({
    "pa_b": {**CFG["pa_h40"], "belt": (0.60, 1.40)},
    "pa_b0": {**CFG["pa"], "band_w": 1.20, "belt": (0.60, 1.40)},          # belts with round D80 facade columns
    # round D100 facade columns, centre 0.10 m outside the slab edge: the outer half fills the pilaster (half disc
    # R 0.60), the inner part reaches 0.40 m into the room as the DWG D80 columns do (z02: group "big")
    "pa_bR": {**CFG["pa"], "band_w": 1.20, "belt": (0.60, 1.40), "lintel_by": LINTEL_BY,
              "col_big": [("K05", 1.00, 60), ("K10", 1.00, 50), ("K21", 1.00, 45)]},
})
# pa_bR + a small down-stand of the perimeter band on the other tower floors (20 / 30 cm under the 40 cm slab)
CFG.update({"pa_bd20": {**CFG["pa_bR"], "band_h": 0.60}, "pa_bd30": {**CFG["pa_bR"], "band_w": 1.00, "band_h": 0.70}})
# FINAL scheme A (torsion probes 2026-11-08: hidden-only pa_bR r/ls 1.07 / 0.95 < 1; pa_bd20 1.17 / 1.05; pa_bd30
# 1.20 / 1.07): pa_bd30 = D100 facade columns in the pilasters (14 new, planted at ±0.00), perimeter band 100x70
# (30 cm under the slab), belts 60x140 behind the green facade bands, deep in-wall lintels, 0.80 corridor beams
CFG["paf"] = CFG["pa_bd30"]
# design loop 1 (2026-11-09): paf passes walls, wall shear, coupling, beams, torsion (direct 1.20 / 1.07), but the
# transfer beams under P14 (top-lobe tip, V/VRd,max 3.9 with Omega = q) and the basement facade columns (nu_d 0.66)
# fail: P14 stays a decorative pilaster (geometry_PA2.json = z02 --drop 14)
CFG["paf2"] = {**CFG["paf"], "geo": "geometry_PA2.json"}
# design loop 2: paf2 passes everything except the 17 facade columns in the basements (nu_d 0.657 at K-3, confinement
# omega 0.237 > 0.209 at K-3 / K00): they carry the planted columns' loads from the transfer beams -> D110 below ±0.00
CFG["paf3"] = {**CFG["paf2"], "col_big": [("K00", 1.10, 60), ("K05", 1.00, 60), ("K10", 1.00, 50), ("K21", 1.00, 45)]}
# design loop 3: paf3 still fails EC8 detailing in the 6.47 m ground storey K01 (s05f): confined wall ends need
# bw >= hs/15 = 0.42 m (§5.4.3.4.2(10)) and the 20 / 25 cm lift-shaft walls W10 / W11 need bw >= hs/20 (§5.4.1.2.3)
# and form box B's confined ends in K00: core walls 45 cm in K01 (+5 cm on the lobby face), W10 / W11 become
# non-structural partitions (steel separator between the lifts, masonry to the riser): geometry_PA3.json
CFG["paf4"] = {**CFG["paf3"], "geo": "geometry_PA3.json", "t_over": {"K01": {"core": 0.45}}}
CFG.update({f"paf4_{k}": {**CFG["paf4"], **v} for k, v in {
    "c15": {"deep_ei": 0.15}, "ks05": {"ks": 0.5}, "ks2": {"ks": 2.0}, "rd": {"rigid_d": True},
    "bk": {"ks": 0.5, "slab000": 0.40}}.items()})
CFG.update({f"paf3_{k}": {**CFG["paf3"], **v} for k, v in {
    "c15": {"deep_ei": 0.15}, "ks05": {"ks": 0.5}, "ks2": {"ks": 2.0}, "rd": {"rigid_d": True},
    "bk": {"ks": 0.5, "slab000": 0.40}}.items()})
CFG.update({f"paf2_{k}": {**CFG["paf2"], **v} for k, v in {
    "c15": {"deep_ei": 0.15}, "ks05": {"ks": 0.5}, "ks2": {"ks": 2.0}, "rd": {"rigid_d": True},
    "bk": {"ks": 0.5, "slab000": 0.40}}.items()})
CFG.update({f"paf_{k}": {**CFG["paf"], **v} for k, v in {
    "c15": {"deep_ei": 0.15}, "ks05": {"ks": 0.5}, "ks2": {"ks": 2.0}, "rd": {"rigid_d": True},
    "bk": {"ks": 0.5, "slab000": 0.40}}.items()})
VARIANT = os.environ.get("VARIANT", "asdrawn")
C = CFG[VARIANT]
GEO = json.loads((ROOT / "data" / C.get("geo", "geometry.json")).read_text())
FIXED = VARIANT != "asdrawn"   # a designed variant: bars are chosen by the checks, not taken from the notes
EDB = ROOT / "model" / f"Tower21_{VARIANT}.edb"
LINTEL_H = C["lintel_h"]   # DWG: flush 40x40 lintels; designed: spandrel hung from the slab to the door head
SUF = {45: "", 50: "M", 60: "H"}                       # section-name suffix -> concrete class
MAT = {45: "C45/55", 50: "C50/60", 60: "C60/75"}
EXTRAS = set(C["extras"])
BEAM = C.get("beam", "T-70x40")   # flush plan beam section (70x40 in L / T, 100x40 in VF)
EDGE_TF, LINTEL_TF, SEMI = C.get("edge_tf", True), C.get("lintel_tf", True), C.get("semi", False)
DIAPH = "DSR" if SEMI and not C.get("rigid_d") else "D1"   # rigid_d: semi variant on rigid floors (upper bound)


def band(rows, story):
    i = STORIES.index(story)
    return next(r[1:] for r in rows if i <= STORIES.index(r[0]))


def _col_rows(group):
    return C["col_big"] if group == "big" and "col_big" in C else C["col"]


def col_d(story, group="std"):
    """Column diameter (m) in a storey; group "big" = lobe-centre / ring columns of design T."""
    return band(_col_rows(group), story)[0]


def col_fck(story, group="std"):
    return band(_col_rows(group), story)[1]


def col_sec(story, group="std", fac=False):
    if fac and C.get("fac_rect") and STORIES.index(story) >= 4:   # pa probes: oval facade column above ±0.00 only
        a, b = C["fac_rect"]
        return f"K-R{int(round(a * 100))}x{int(round(b * 100))}{SUF[col_fck(story, group)]}"
    return f"K-D{int(round(col_d(story, group) * 100))}{SUF[col_fck(story, group)]}"


def wall_t(story, t):
    """Core wall thickness (m) in a storey; t = DWG thickness (< 0.40: internal shaft walls W10/W11)."""
    tb = band(C["wall"], story)[0]
    if tb is None:
        return t
    o = C.get("t_over", {}).get(story, {})
    if t < 0.40:
        return o.get("shaft") or C["shaft"] or t
    return max(tb, o.get("core", 0.0))


def wall_fck(story):
    """Core-wall concrete fck (MPa) in a storey."""
    return band(C["wall"], story)[1]


def wall_sec(story, t):
    return f"W-{int(round(wall_t(story, t) * 100))}{SUF[wall_fck(story)]}"


def sec_fck(name):
    return {v: k for k, v in SUF.items() if v}.get(name[-1], 45)


# fixed variant: beams that join two different core boxes across the lift lobby / corridor are pinned links
# (DWG flush section, gravity only); eco variants couple the boxes with these beams instead
LINK_BEAMS = set(C["links"])


def lintel_sec(story, beam):
    """Section of a core beam: DWG b x 40 (as drawn, and links); coupling beams b = wall thickness, h = LINTEL_H."""
    if not FIXED or beam["id"] in LINK_BEAMS:
        return f"L-{int(round(beam['b'] * 100))}x40"
    b = max(beam["b"], wall_t(story, 0.40))
    h = C["lintel_by"].get(story, C["lintel_by"]["_typ"]) if C.get("lintel_by") else LINTEL_H
    if story in ("K-3", "K-2", "K-1") and C.get("lintel_h_low"):        # 2.97 m parking storeys: door head 2.10 m
        h = C["lintel_h_low"]
    if beam["id"] in CORRIDOR_BEAMS and C.get("lintel_h_corr"):          # across a corridor: 2.60 m clear under it
        h = min(h, C["lintel_h_corr"])
    return f"L-{int(round(b * 100))}x{int(round(h * 100))}"


# core boxes: walls of one box share a pier label, so ETABS integrates them into one composite pier (EC8 §5.4.3.4)
CORE_BOX = {"W1": "A", "W2": "A", "W3": "A", "W4": "A", "W5": "B", "W6": "B", "W7": "B", "W10": "B", "W11": "B",
            "W12": "C", "W13": "C", "W14": "C", "W15": "C", "W16": "D"}
LINTEL_SECTIONS = sorted({lintel_sec(s, b) for s in STORIES for b in GEO["core_beams"]})
COL_SECTIONS = sorted({col_sec(s, g, f) for s in STORIES for g in ("std", "big") for f in (False, True)})
WALL_SECTIONS = sorted({wall_sec(s, w["t"]) for s in STORIES for w in GEO["core_walls"]})
TOWER = STORIES[STORIES.index("K01"):]           # storeys of the tower above ±0.00 (same column layout)
OUTRIG_STOREYS = [s for s, h in zip(STORIES, HEIGHTS) if h == 4.90]   # K10, K17: the two tall storeys
CORE_BOX_XY = (-0.3, -0.3, 12.0, 7.8)           # core bounding box (m), to find beams that frame into it


def _cols():
    return {c["id"]: (c["x"], c["y"]) for c in GEO["columns"]}


def edge_chords():
    """Perimeter edge beams (eco_edge): chords between consecutive perimeter columns (within 2 m of the slab edge,
    ordered by angle around the plan centroid) whose midpoint lies inside the slab, i.e. along the convex lobes."""
    import numpy as np
    from matplotlib.path import Path as MPath
    poly = np.array(GEO["plans"]["typ"]["slab_outline"])
    path, c0 = MPath(poly), poly.mean(axis=0)

    def dseg(p, a, b):
        t_ = np.clip(np.dot(p - a, b - a) / np.dot(b - a, b - a), 0, 1)
        return np.linalg.norm(p - (a + t_ * (b - a)))

    per = sorted((math.atan2(y - c0[1], x - c0[0]), k, (x, y)) for k, (x, y) in _cols().items()
                 if min(dseg(np.array((x, y)), poly[i], poly[(i + 1) % len(poly)]) for i in range(len(poly))) < 2.0)
    out = []
    for (_, ka, a), (_, kb, b) in zip(per, per[1:] + per[:1]):
        if path.contains_point(((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)):
            out.append((ka, kb, a, b))
    return out


def outrigger_lines():
    """Outrigger walls (eco_outrig): along every typical-floor beam that runs from the core to a column."""
    x0, y0, x1, y1 = CORE_BOX_XY
    inside = lambda x, y: x0 <= x <= x1 and y0 <= y <= y1
    cols = list(_cols().values())
    out = []
    for xa, ya, xb, yb in GEO["plans"]["typ"]["beams"]:
        for core, col in (((xa, ya), (xb, yb)), ((xb, yb), (xa, ya))):
            if inside(*core) and any(math.dist(col, c) < 0.3 for c in cols):
                out.append((core, col))
    return out


# eco_lobe: one RC wall in each lobe along an existing beam line, placed tangentially (best for torsion)
LOBE_WALLS = [("K5", "K3"), ("K23", "K20"), ("K16", "K14")]
LOBE_PIERS = {f"L{i + 1}": pair for i, pair in enumerate(LOBE_WALLS)} if "lobe" in EXTRAS else {}  # s05b checks them
# design T: curved piers M1... = polylines of wall panels (chords of the arc); "cols" = end columns that are the
# pier's boundary elements (as the barbell lobe walls of L)
CURVED_PIERS = GEO.get("curved", {}).get("piers", {}) if "curved" in EXTRAS else {}
EXTRA_T = 0.30 if EXTRAS & {"lobe", "curved"} else 0.40   # lobe / curved walls 30 cm; outrigger walls 40 cm
EXTRA_WALL = f"WX-{int(EXTRA_T * 100)}"
# lobe walls are 40 cm in the basements (backstay shear, design-log entry 3) and work as barbell walls with their two
# end columns as boundary elements: the columns carry the wall's pier label, so s05b checks wall + columns as one
LOBE_T_BASE, LOBE_WALL_BASE = 0.50, "WX-50"   # 40 cm failed shear at K00 with rigid floors (lw_sr_rd, 1.18)
BASEMENTS = ("K-3", "K-2", "K-1", "K00")


def lobe_t(story):
    if story in BASEMENTS:
        return LOBE_T_BASE
    return C.get("t_over", {}).get(story, {}).get("lobe", EXTRA_T)


def lobe_sec(story):
    if story in BASEMENTS:
        return LOBE_WALL_BASE
    return f"WX-{int(round(lobe_t(story) * 100))}{SUF[lobe_fck(story)]}"


def lobe_fck(story):
    """Lobe walls: C60/75 in the basements (same pour as the basement columns; backstay shear, entry 3) and in the
    storeys listed in C["lobe_c60"] (VF loop 2: nu_d of the curved walls at K01-K03), else C45/55."""
    return 60 if story in BASEMENTS or story in C.get("lobe_c60", ()) else 45


LOBE_COLS = {k: pier for pier, pair in LOBE_PIERS.items() for k in pair}   # column id -> lobe pier
LOBE_COLS.update({k: pier for pier, pr in CURVED_PIERS.items() for k in pr["cols"]})   # and curved-wall end columns


def door_sec(story):
    """Spandrel over a door of a curved wall: as thick as the wall, LINTEL_H deep, hung from the slab."""
    return f"L-{int(round(lobe_t(story) * 100))}x{int(round(LINTEL_H * 100))}"


def link_sec(story):
    """Deep link from a curved-wall end to the core: as wide as the core wall (>= 40 cm), LINTEL_H deep."""
    return f"L-{int(round(max(0.40, wall_t(story, 0.40)) * 100))}x{int(round(LINTEL_H * 100))}"


if CURVED_PIERS:
    LINTEL_SECTIONS = sorted(set(LINTEL_SECTIONS) | {f(s) for s in STORIES for f in (door_sec, link_sec)})

# materials (EN 1992-1-1 Tab. 3.1): name -> (fck kPa, Ecm kPa)
CONCRETE = {"C35/45": (35e3, 34.08e6), "C45/55": (45e3, 36.28e6), "C50/60": (50e3, 37.28e6),
            "C60/75": (60e3, 39.10e6)}
ks_v, ks_h = (20000.0 * C.get("ks", 1.0),) * 2  # kN/m3 raft (vertical) / basement walls (horizontal); ks = W3 factor

# stiffness modifiers, EN 1998-1 §4.3.1(7): cracked = 0.5 of flexural and shear stiffness
# semi variant: a hung beam's composite bending stiffness comes from its axial area x offset^2, so EC8 §4.3.1(7)
# "half the gross stiffness" halves A as well; otherwise A stays uncracked (as in R)
# Sensitivity (edge_ei, deep_ei) scales A by the same ratio as EI, so the whole composite stiffness moves.
A_HUNG = 0.5 if SEMI else 1
EDGE_EI = C.get("edge_ei", 0.5)
A_EDGE = A_HUNG * EDGE_EI / 0.5 if SEMI else 1
A_DEEP = A_HUNG * C["deep_ei"] / 0.2 if SEMI else 1
FRAME_MOD = {  # [A, As2, As3, J, I22, I33, mass, weight]
    **{name: [1, 0.5, 0.5, 1, 0.5, 0.5, 1, 1] for name in COL_SECTIONS},
    "T-70x40": [1, 0.5, 0.5, 0.1, 0.5, 0.5, 0.5, 0.5],  # 0.5 weight/mass: half the beam is already slab
    "T-100x40": [1, 0.5, 0.5, 0.1, 0.5, 0.5, 0.5, 0.5],  # VF wide flush beam, same rule
    "T-EDGE": [A_EDGE, 0.5, 0.5, 0.1, 0.5, EDGE_EI, 0.5, 0.5],  # eco_edge perimeter beam 40x80, half in the slab
    "T-FLUSH": [1, 0.5, 0.5, 0.1, 0.5, 0.5, 0.5, 0.5],  # eco_flush perimeter band beam 150x40 inside the slab
    "TR-80x150": [A_HUNG, 0.5, 0.5, 0.1, 0.5, 0.5, 1, 1],  # pa: transfer beam under a planted column, hung at ±0.00
    "T-BELT": [A_HUNG, 0.5, 0.5, 0.1, 0.5, 0.5, 1, 1],     # pa: belt behind the green facade bands, hung
    # coupling beams: deep diagonally reinforced spandrels 0.2 EI (Paulay & Priestley), flush 40x40 0.5 EI
    **{name: [1 if name.endswith("x40") else A_DEEP, 0.5, 0.5, 0.1, 0.5,
              0.5 if name.endswith("x40") else C["deep_ei"], 1, 1] for name in LINTEL_SECTIONS},
}
LOBE_SECTIONS = {lobe_sec(st) for st in STORIES} if (LOBE_PIERS or CURVED_PIERS) else set()
AREA_MOD = {  # [f11, f22, f12, m11, m22, m12, v13, v23, mass, weight]
    **{name: [0.5] * 8 + [1, 1] for name in WALL_SECTIONS},
    **{name: [C.get("lobe_mod", 0.5)] * 8 + [1, 1] for name in {EXTRA_WALL, LOBE_WALL_BASE} | LOBE_SECTIONS},
    "SL-20": [1, 1, 1, 0.25, 0.25, 0.25, 1, 1, 1, 1], "SL-40": [1, 1, 1, 0.25, 0.25, 0.25, 1, 1, 1, 1], "SL-WAF40": [1, 1, 1, 0.25, 0.25, 0.25, 1, 1, 1, 1],
}


def add_area(m, pts, z, prop, name=""):
    xs, ys = [p[0] for p in pts], [p[1] for p in pts]
    zs = z if isinstance(z, list) else [z] * len(pts)
    return ok(m.AreaObj.AddByCoord(len(pts), xs, ys, zs, name, prop, "", "Global"), f"area {prop}")[3]


def add_frame(m, a, b, prop):
    return ok(m.FrameObj.AddByCoord(a[0], a[1], a[2], b[0], b[1], b[2], "", prop, "", "Global"), f"frame {prop}")[0]


def wall_panel(m, p1, p2, z0, z1, prop):
    return add_area(m, [p1, p2, p2, p1], [z0, z0, z1, z1], prop)


def hang(m, n, transform, slab_t):
    """Hang a beam from the slab (top-centre insertion). The slab shell sits on its mid-plane at storey level
    (MIDDLE), so in the semi variant the beam top is raised by slab_t/2 to the real slab top (physical offset)."""
    dz = slab_t / 2 if SEMI else 0.0
    ok(m.FrameObj.SetInsertionPoint(n, 8, False, transform, [0.0, 0.0, dz], [0.0, 0.0, dz], "Global"), "hang")


def define(m):
    # drop the US steel/concrete defaults of a new ETABS model, so the report tables list only our properties
    for name in m.PropFrame.GetNameList(0, [])[1]:
        m.PropFrame.Delete(name)
    for name in m.PropArea.GetNameList(0, [])[1]:
        m.PropArea.Delete(name)
    for name in m.PropMaterial.GetNameList(0, [])[1]:
        m.PropMaterial.Delete(name)
    for name, (fck, ecm) in CONCRETE.items():
        ok(m.PropMaterial.SetMaterial(name, 2), "SetMaterial")
        ok(m.PropMaterial.SetMPIsotropic(name, ecm, 0.2, 1.0e-5), "SetMPIsotropic")
        ok(m.PropMaterial.SetWeightAndMass(name, 1, 25.0), "SetWeightAndMass")
        ok(m.PropMaterial.SetOConcrete_1(name, fck, False, 1.0, 2, 1, 0.002, 0.0035, -0.1, 0, 0), "SetOConcrete_1")
    ok(m.PropMaterial.SetMaterial("B500C", 6), "SetMaterial rebar")
    ok(m.PropMaterial.SetMPUniaxial("B500C", 200e6, 1.17e-5), "SetMPUniaxial")
    ok(m.PropMaterial.SetORebar_1("B500C", 500e3, 575e3, 500e3, 575e3, 1, 1, 0.01, 0.075, -0.1, False), "SetORebar_1")

    for name in COL_SECTIONS:
        if name.startswith("K-R"):
            a_, b_ = (int(v) / 100 for v in name[3:].rstrip("MH").split("x"))
            ok(m.PropFrame.SetRectangle(name, MAT[sec_fck(name)], a_, b_), "oval column section")
            continue
        ok(m.PropFrame.SetCircle(name, MAT[sec_fck(name)], int(name[3:].rstrip("MH")) / 100), "column section")
    ok(m.PropFrame.SetRectangle("T-70x40", "C35/45", 0.40, 0.70), "beam section")
    ok(m.PropFrame.SetRectangle("T-100x40", "C35/45", 0.40, 1.00), "wide beam section")
    ok(m.PropFrame.SetRectangle("T-EDGE", "C35/45", 0.80, 0.40), "edge beam section")
    ok(m.PropFrame.SetRectangle("T-FLUSH", "C35/45", C.get("band_h", 0.40), C.get("band_w", 1.50)),
       "flush band beam section")
    ok(m.PropFrame.SetRectangle("TR-80x150", "C35/45", 1.50, 0.80), "transfer beam section")
    bw_, bh_ = C.get("belt", (0.60, 1.40))
    ok(m.PropFrame.SetRectangle("T-BELT", "C35/45", bh_, bw_), "belt beam section")
    for name in LINTEL_SECTIONS:
        b_, h_ = (int(v) / 100 for v in name[2:].split("x"))
        ok(m.PropFrame.SetRectangle(name, "C35/45", h_, b_), "lintel section")
    for name, mod in FRAME_MOD.items():
        ok(m.PropFrame.SetModifiers(name, mod), f"modifiers {name}")

    ok(m.PropArea.SetSlab("SL-20", 0, 1, "C35/45", 0.20), "slab 20")
    ok(m.PropArea.SetSlab("SL-40", 0, 1, "C35/45", 0.40), "slab 40")
    ok(m.PropArea.SetSlab("SL-WAF40", 4, 1, "C35/45", 0.40), "waffle")
    # designed variants: top slab 7 cm and ribs 16 cm for R120 (EN 1992-1-2 Tab. 5.11, with >= 5 cm cement screed)
    top, rib = C["waffle"]
    ok(m.PropArea.SetSlabWaffle("SL-WAF40", 0.40, top, rib, rib, 0.65, 0.65), "waffle ribs")
    ok(m.PropArea.SetSlab("RAFT-250", 5, 2, "C35/45", 2.50), "raft")
    for name, t, mat in [(w, int(w[2:].rstrip("MH")) / 100, MAT[sec_fck(w)]) for w in WALL_SECTIONS] + [
            ("WB-30", 0.30, "C35/45"), (EXTRA_WALL, EXTRA_T, "C45/55"), (LOBE_WALL_BASE, LOBE_T_BASE, MAT[lobe_fck("K00")])] + [
            (n_, int(n_[3:].rstrip("MH")) / 100, MAT[sec_fck(n_)])
            for n_ in sorted(LOBE_SECTIONS - {EXTRA_WALL, LOBE_WALL_BASE})]:
        ok(m.PropArea.SetWall(name, 1, 1, mat, t), f"wall {name}")
    for name, mod in AREA_MOD.items():
        ok(m.PropArea.SetModifiers(name, mod), f"modifiers {name}")

    if DIAPH == "DSR":  # the default rigid D1 cannot be modified through the API (ret 1): add a semi-rigid one
        ok(m.Diaphragm.SetDiaphragm(DIAPH, True), "semi-rigid diaphragm")
    ok(m.PropAreaSpring.SetAreaSpringProp("SOIL-V", 0, 0, ks_v, 0), "raft spring")
    ok(m.PropAreaSpring.SetAreaSpringProp("SOIL-H", 0, 0, ks_h, 0), "wall spring")
    for g in ("COLUMNS", "BEAMS", "LINTELS", "CORE", "BASEMENT-WALL", "SLABS", "RAFT", "EXTRA", "TRANSFER"):
        ok(m.GroupDef.SetGroup(g), f"group {g}")
    for box in sorted(set(CORE_BOX.values())) + list(LOBE_PIERS) + list(CURVED_PIERS):
        ok(m.PierLabel.SetPier(box), "pier label")


def build(m):
    cols = GEO["columns"]
    counts = dict.fromkeys(("columns", "walls", "beams", "lintels", "slabs", "openings", "basement walls",
                            "edge beams", "extra walls", "curved walls", "curved lintels"), 0)
    chords = edge_chords() if EXTRAS & {"edge", "flush"} else []
    edge_sec = "T-EDGE" if "edge" in EXTRAS else "T-FLUSH"
    same = lambda b, a_, b_: (math.dist(b[:2], a_) < 0.3 and math.dist(b[2:], b_) < 0.3) or         (math.dist(b[:2], b_) < 0.3 and math.dist(b[2:], a_) < 0.3)
    cxy = _cols()

    for i, story in enumerate(STORIES):
        z0, z1 = (BASE if i == 0 else ELEV[i - 1]), ELEV[i]
        plan = GEO["plans"][PLAN.get(story, "typ")]
        slab_prop = "SL-WAF40" if PLAN.get(story, "typ") == "typ" else "SL-20"
        slab_t = 0.40 if slab_prop == "SL-WAF40" else 0.20
        if story == "K00" and C.get("slab000"):
            slab_prop, slab_t = "SL-40", C["slab000"]

        for c in cols:
            if "from" in c and i < STORIES.index(c["from"]):   # planted column (pa): starts on a transfer beam
                continue
            n = add_frame(m, (c["x"], c["y"], z0), (c["x"], c["y"], z1),
                          col_sec(story, c.get("group", "std"), c.get("fac", False)))
            if c.get("fac") and C.get("fac_rect") and i >= 4:   # long side (local 2) along the facade tangent
                ok(m.FrameObj.SetLocalAxes(n, c["ang"]), "column axes")
            m.FrameObj.SetGroupAssign(n, "COLUMNS")
            if c["id"] in LOBE_COLS:                    # barbell lobe wall: the column is its boundary element
                ok(m.FrameObj.SetPier(n, LOBE_COLS[c["id"]]), "lobe column pier")
            counts["columns"] += 1
        for w in GEO["core_walls"]:
            n = wall_panel(m, w["p1"], w["p2"], z0, z1, wall_sec(story, w["t"]))
            ok(m.AreaObj.SetPier(n, CORE_BOX[w["id"]]), "SetPier")
            m.AreaObj.SetGroupAssign(n, "CORE")
            counts["walls"] += 1
        if story in ("K-3", "K-2", "K-1", "K00"):
            cl = GEO["basement_wall"]["centreline"]
            for a, b in zip(cl, cl[1:] + cl[:1]):
                n = wall_panel(m, a, b, z0, z1, "WB-30")
                ok(m.AreaObj.SetSpringAssignment(n, "SOIL-H"), "wall spring")
                m.AreaObj.SetGroupAssign(n, "BASEMENT-WALL")
                counts["basement walls"] += 1

        edge_here = chords if story in TOWER else []
        for bm in plan["beams"]:
            if any(same(bm, a_, b_) for _, _, a_, b_ in edge_here):
                continue                                  # replaced by the edge beam on the same chord
            n = add_frame(m, (bm[0], bm[1], z1), (bm[2], bm[3], z1), BEAM)
            m.FrameObj.SetGroupAssign(n, "BEAMS")
            counts["beams"] += 1
        for _, _, a_, b_ in edge_here:   # eco_edge: down-stand 40x80 hung from the slab top; eco_flush: 150x40 flush
            n = add_frame(m, (*a_, z1), (*b_, z1), edge_sec)
            if edge_sec == "T-EDGE":
                hang(m, n, EDGE_TF, slab_t)
            m.FrameObj.SetGroupAssign(n, "EXTRA")
            counts["edge beams"] += 1
        if "band" in EXTRAS and story in TOWER:          # pa: flush band along the slab edge, facade columns
            belt = C.get("belt") and story in BELT_STOREYS
            for pl in GEO["band"]:
                for a_, b_ in zip(pl, pl[1:]):
                    if belt:                             # deep belt behind the green band instead of the band
                        n = add_frame(m, (*a_, z1), (*b_, z1), "T-BELT")
                        hang(m, n, EDGE_TF, slab_t)
                        m.FrameObj.SetGroupAssign(n, "EXTRA")
                        counts["edge beams"] += 1
                        continue
                    n = add_frame(m, (*a_, z1), (*b_, z1), "T-FLUSH")
                    if C.get("band_h", 0.40) > 0.40:     # down-stand band: hung from the slab top
                        hang(m, n, EDGE_TF, slab_t)
                    m.FrameObj.SetGroupAssign(n, "EXTRA")
                    counts["edge beams"] += 1
        if "transfer" in EXTRAS and story == "K00":      # pa: transfer beams under the planted columns
            for t_ in GEO["transfer"]:
                n = add_frame(m, (t_[0], t_[1], z1), (t_[2], t_[3], z1), "TR-80x150")
                hang(m, n, LINTEL_TF, slab_t)
                m.FrameObj.SetGroupAssign(n, "TRANSFER")
                counts["edge beams"] += 1
        walls_x = []
        if "outrigger" in EXTRAS and story in OUTRIG_STOREYS:
            walls_x = outrigger_lines()
        if "lobe" in EXTRAS:                              # continuous from the raft to the roof
            walls_x = [(cxy[a_], cxy[b_]) for a_, b_ in LOBE_WALLS]
        for k, (a_, b_) in enumerate(walls_x):
            n = wall_panel(m, a_, b_, z0, z1, lobe_sec(story) if LOBE_PIERS else EXTRA_WALL)
            if LOBE_PIERS:
                ok(m.AreaObj.SetPier(n, list(LOBE_PIERS)[k]), "lobe pier")
            m.AreaObj.SetGroupAssign(n, "EXTRA")
            counts["extra walls"] += 1
        for pier, pr in CURVED_PIERS.items():             # curved walls, raft to roof
            for p_, q_ in zip(pr["pts"], pr["pts"][1:]):
                n = wall_panel(m, p_, q_, z0, z1, lobe_sec(story))
                ok(m.AreaObj.SetPier(n, pier), "curved pier")
                m.AreaObj.SetGroupAssign(n, "EXTRA")
                counts["curved walls"] += 1
        if CURVED_PIERS:                                  # door spandrels and deep links to the core, hung
            for seg, sec in [(d_, door_sec(story)) for d_ in GEO["curved"]["doors"]] + [
                    (l_, link_sec(story)) for l_ in GEO["curved"]["links"]]:
                n = add_frame(m, (seg[0], seg[1], z1), (seg[2], seg[3], z1), sec)
                hang(m, n, LINTEL_TF, slab_t)
                m.FrameObj.SetGroupAssign(n, "LINTELS")
                counts["curved lintels"] += 1
        for b in GEO["core_beams"]:
            sec = lintel_sec(story, b)
            n = add_frame(m, (*b["p1"], z1), (*b["p2"], z1), sec)
            if not sec.endswith("x40"):  # top-centre insertion: the spandrel hangs from the slab to the door head
                hang(m, n, LINTEL_TF, slab_t)
            if b["id"] in LINK_BEAMS:  # pinned link: M2, M3 released at both ends, torsion at one end
                ok(m.FrameObj.SetReleases(n, [False, False, False, True, True, True],
                                          [False, False, False, False, True, True], [0.0] * 6, [0.0] * 6), "release")
            m.FrameObj.SetGroupAssign(n, "LINTELS")
            counts["lintels"] += 1

        n = add_area(m, plan["slab_outline"], z1, slab_prop)
        ok(m.AreaObj.SetDiaphragm(n, DIAPH), "SetDiaphragm")
        m.AreaObj.SetGroupAssign(n, "SLABS")
        counts["slabs"] += 1
        for op in GEO["core_openings"]:
            n = add_area(m, op, z1, "None")
            ok(m.AreaObj.SetOpening(n, True), "SetOpening")
            counts["openings"] += 1
        print(f"{story} done at {time.time() - T0:.0f} s", flush=True)

    n = add_area(m, GEO["basement_wall"]["outer_face"], BASE, "RAFT-250")
    ok(m.AreaObj.SetSpringAssignment(n, "SOIL-V"), "raft spring")
    m.AreaObj.SetGroupAssign(n, "RAFT")
    # ETABS puts pinned supports at the base of columns/walls drawn from the Base level: remove them, the building
    # rests only on the raft (vertical) and basement-wall (horizontal) springs
    freed = 0
    for pt in m.PointObj.GetNameList(0, [])[1]:
        if any(m.PointObj.GetRestraint(pt, [])[0]):
            ok(m.PointObj.SetRestraint(pt, [False] * 6), "free base point")
            freed += 1
    counts["base restraints removed"] = freed
    return counts


def main():
    try:  # close a previous Tower21 session of ours, so exactly one Tower21 window exists afterwards
        old, _ = connect()
        old.ApplicationExit(False)
    except RuntimeError:
        pass
    obj, m = connect(start=True)
    obj.Hide()  # CSI: a hidden window makes the API much faster
    try:
        ok(m.InitializeNewModel(KN_M_C), "InitializeNewModel")
        ok(m.File.NewBlank(), "NewBlank")
        n = len(STORIES)
        ok(m.Story.SetStories_2(BASE, n, STORIES, HEIGHTS, [False] * n, ["None"] * n, [False] * n, [0.0] * n, [0] * n),
           "SetStories_2")
        define(m)
        counts = build(m)
    except Exception:
        obj.ApplicationExit(False)  # never leave a hidden ETABS behind
        raise
    EDB.parent.mkdir(exist_ok=True)
    ok(m.File.Save(str(EDB)), "Save")
    obj.Unhide()
    m.View.RefreshView(0, True)
    print("saved", EDB)
    print(counts)


if __name__ == "__main__":
    main()
