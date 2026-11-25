"""Stage 5e: ±0.00 backstay transfer (W4) and raft-soil contact of a saved, analysed variant.

1. From the variant's own results: RS base shears / overturning moments (K-3 bottom) and the linear seismic soil
   pressures of the raft (share of points in tension: a linear spring model lets the soil pull).
2. On a copy (model/_bk/): pier label PW on all basement walls, Modal + Ex + Ey rerun. The PW shear at the top of
   K00 is the force the ±0.00 slab hands to the perimeter walls (backstay).
3. Raft contact without tension (EN 1998-5 §5.4.1.1, EN 1997-1 §6.5.4): raft + 4 basement storeys of walls and
   slabs act as a rigid box, linear pressure on the part in contact. Seismic effects x gamma_Rd Omega = 1.4
   (EN 1998-1 §4.4.2.6(8), common foundation), E_main + 0.3 E_other, moments taken to the raft underside.
   (A nonlinear ETABS run with compression-only springs did not converge; the rigid-box method is the standard one.)
4. ±0.00 slab connections (EN 1998-1 §4.4.2.5 gamma_d = 1.3; EN 1992-1-1 §6.2.5 interface, c = 0 for cyclic
   action): dowels at the core and the perimeter walls, tie (collector) steel, least slab thickness.
Writes data/<v>/results_s05e.json. Usage: uv run python s05e_backstay_raft.py lw_sr [lw_sr_rd]   test: --test"""
import json
import math
import sys

import numpy as np

GAMMA_D, MU, FYD, FCD = 1.3, 0.7, 434.8e3, 35 / 1.5 * 1e3      # C35/45 slab, B500C
NU = 0.6 * (1 - 35 / 250)
GAMMA_RD_OMEGA = 1.4
T_RAFT = 2.50


def interface(v_kn_m, t):
    """EN 1992-1-1 §6.2.5 with c = 0 (cyclic) and sigma_n = 0: dowel steel (cm2/m) for v (kN/m) through a joint of
    thickness t, and the upper limit 0.5 nu fcd t (kN/m)."""
    return v_kn_m / (MU * FYD) * 1e4, 0.5 * NU * FCD * t


def t_needed(v_kn_m):
    """Least slab thickness (5 cm steps, >= 0.20 m) whose interface limit carries v."""
    t = 0.20
    while interface(v_kn_m, t)[1] < v_kn_m:
        t += 0.05
    return round(t, 2)


def slab_check(vx, vy, core_x, core_y, per_x, per_y, t=0.20):
    """vx, vy: analysis transfer (kN). core_x / per_x: interface length of faces parallel to X at the core /
    perimeter walls (m). Shear along the parallel faces + half the force as a tie at the transverse faces."""
    out = {}
    for d, v, lc, lp, lt in (("X", vx, core_x, per_x, core_y), ("Y", vy, core_y, per_y, core_x)):
        f = GAMMA_D * v
        vc, vp = f / lc, f / lp
        out[d] = {"V_analysis": v, "V_design": f,
                  "v_core": vc, "As_dowel_core": interface(vc, t)[0], "v_lim": interface(vc, t)[1],
                  "t_core_needed": t_needed(vc),
                  "v_perim": vp, "As_dowel_perim": interface(vp, t)[0],
                  "tie_force": f / 2, "As_tie_cm2": f / 2 / FYD * 1e4, "tie_width": lt}
    return out


def band_needed(sl, il, step=0.5):
    """Width (m) of the thickened ±0.00 band around the core so that at its edge the 20 cm slab carries the shear."""
    cx, cy = il["core_x"] / 2, il["core_y"] / 2
    b = 2.0
    while max(sl["X"]["V_design"] / (2 * (cx + 2 * b)), sl["Y"]["V_design"] / (2 * (cy + 2 * b))) > sl["X"]["v_lim"]:
        b += step
    return b


def grid(poly, h=0.5):
    """Cell centres (n x 2) of an h-grid inside a polygon, and the cell area."""
    from matplotlib.path import Path
    p = np.asarray(poly, float)
    xs = np.arange(p[:, 0].min() + h / 2, p[:, 0].max(), h)
    ys = np.arange(p[:, 1].min() + h / 2, p[:, 1].max(), h)
    xx, yy = np.meshgrid(xs, ys)
    pts = np.column_stack([xx.ravel(), yy.ravel()])
    return pts[Path(p).contains_points(pts)], h * h


def rigid_contact(pts, da, n, mx, my, field=False):
    """Rigid raft on no-tension soil: p = a + b x + c y on the cells in contact, sum p = n, sum p y = mx,
    sum p x = my (moments about the gross centroid; mx about the X axis -> varies with y). Iterates the contact
    set. Returns (contact share, p_max, p_min in contact, converged); field=True: the cell pressures (0 = lifted)."""
    c0 = pts.mean(axis=0)
    x, y = pts[:, 0] - c0[0], pts[:, 1] - c0[1]
    act, conv = np.ones(len(pts), bool), False
    for _ in range(200):
        a_ = np.column_stack([np.ones(act.sum()), x[act], y[act]])
        coef = np.linalg.solve(a_.T @ a_ * da, np.array([n, my, mx]))
        p = coef[0] + coef[1] * x + coef[2] * y
        new = act & (p > 0)
        if new.sum() == act.sum():
            conv = True
            break
        if new.sum() < 10:
            break
        act = new
    if field:
        return np.where(act, p, 0.0)
    if not conv:
        return float(act.mean()), float("inf"), 0.0, False
    return float(act.mean()), float(p[act].max()), float(p[act].min()), True


def test():
    a, lim = interface(100.0, 0.20)
    assert abs(a - 100 / (0.7 * 434.8e3) * 1e4) < 1e-9 and abs(lim - 0.5 * 0.516 * 23333.3 * 0.2) < 1
    assert t_needed(1000) == 0.20 and t_needed(1300) == 0.25
    r = slab_check(10000, 8000, 20, 10, 100, 70)["X"]
    assert abs(r["v_core"] - 650) < 1e-9 and abs(r["As_tie_cm2"] - 6500 / FYD * 1e4) < 1e-9
    # rigid strip B = 10 m (1 m deep): e = B/6 -> triangle, full contact, p_max = 2 N / B; e = B/3 -> half contact
    pts, da = grid([(0, 0), (10, 0), (10, 1), (0, 1)], 0.05)
    s, pmax, pmin, ok = rigid_contact(pts, da, 1000.0, 0.0, 1000.0 * 10 / 6)
    assert ok and s > 0.99 and abs(pmax - 200) < 3 and pmin < 3, (s, pmax, pmin)
    s, pmax, _, ok = rigid_contact(pts, da, 1000.0, 0.0, 1000.0 * 10 / 3)
    assert ok and abs(s - 0.5) < 0.02 and abs(pmax - 400) < 10, (s, pmax)
    print("s05e self-check passed")


def run(v):
    from etabs import connect, ok, table, KN_M_C
    from s02_build_model import ROOT, GEO

    out_dir = ROOT / "model" / "_bk"
    out_dir.mkdir(exist_ok=True)
    s4 = json.loads((ROOT / "data" / v / "results_s04.json").read_text())
    res = {"variant": v}
    obj, m = connect(start=True)
    obj.Hide()
    val = lambda df, case, col: float(df[df.OutputCase == case][col].abs().max())
    try:
        ok(m.File.OpenFile(str(ROOT / "model" / f"Tower21_{v}.EDB")), f"open {v}")
        ok(m.SetPresentUnits(KN_M_C), "units")
        sf = table(m, "Story Forces", cases=["Ex", "Ey"])
        base = sf[(sf.Story == "K-3") & (sf.Location == "Bottom")]
        res["M_base_RS"] = {"Ex_MY": val(base, "Ex", "MY"), "Ex_MX": val(base, "Ex", "MX"),
                            "Ey_MX": val(base, "Ey", "MX"), "Ey_MY": val(base, "Ey", "MY")}
        res["V_base_RS"] = {"X": val(base, "Ex", "VX"), "Y": val(base, "Ey", "VY")}
        raft_names = list(m.GroupDef.GetAssignments("RAFT", 0, [], [])[2])
        label = m.AreaObj.GetLabelFromName(raft_names[0], "", "")[0]
        sp = table(m, "Soil Pressures", combos=["ENV-SEIS"])
        sp = sp[sp.AreaObject == label]
        least = sp.groupby("Joint").SoilPressure.max()          # ETABS: compression < 0
        res["linear_seis_tension_share"] = float((least > 0).mean())
        res["linear_seis_p_min"] = float(-least.max())
        ok(m.File.Save(str(out_dir / f"Tower21_{v}_bk.EDB")), "save as copy")
        ok(m.SetModelIsLocked(False), "unlock")
        ok(m.PierLabel.SetPier("PW"), "pier PW")
        for n in m.GroupDef.GetAssignments("BASEMENT-WALL", 0, [], [])[2]:
            ok(m.AreaObj.SetPier(n, "PW"), "PW assign")
        ok(m.Analyze.SetRunCaseFlag("", False, True), "flags off")
        for c in ("Modal", "Ex", "Ey"):
            ok(m.Analyze.SetRunCaseFlag(c, True, False), f"{c} on")
        ok(m.Analyze.RunAnalysis(), "analysis")
        sf2 = table(m, "Story Forces", cases=["Ex", "Ey"])
        b2 = sf2[(sf2.Story == "K-3") & (sf2.Location == "Bottom")]
        res["check_RS_unchanged"] = {"X": val(b2, "Ex", "VX"), "Y": val(b2, "Ey", "VY")}
        pf = table(m, "Pier Forces", cases=["Ex", "Ey"])
        pw = pf[(pf.Pier == "PW") & (pf.Story == "K00") & (pf.Location == "Top")]
        res["PW_K00_top"] = {r.OutputCase: float(math.hypot(r.V2, r.V3)) for r in pw.itertuples()}
        pwb = pf[(pf.Pier == "PW") & (pf.Location == "Top")]
        res["PW_top_by_storey_Ex"] = {r.Story: float(math.hypot(r.V2, r.V3)) for r in pwb[pwb.OutputCase == "Ex"].itertuples()}
        k01 = pf[(pf.Location == "Bottom") & (pf.Story == "K01") & (pf.OutputCase == "Ex")]
        res["piers_K01_bottom_Ex"] = {r.Pier: float(math.hypot(r.V2, r.V3)) for r in k01.itertuples()}
    finally:
        try:
            obj.ApplicationExit(False)
        except Exception:
            pass

    # --- raft contact, rigid box, no tension
    pts, da = grid(GEO["basement_wall"]["outer_face"], 0.5)
    n = s4["W_net_raft"]
    mb, vb = res["M_base_RS"], res["V_base_RS"]
    mx_e = {"Ex": (mb["Ex_MX"], mb["Ex_MY"] + vb["X"] * T_RAFT), "Ey": (mb["Ey_MX"] + vb["Y"] * T_RAFT, mb["Ey_MY"])}
    cases = {}
    for main, other in (("Ex", "Ey"), ("Ey", "Ex")):
        for s1 in (1, -1):
            for s2 in (1, -1):
                mx = GAMMA_RD_OMEGA * (s1 * mx_e[main][0] + 0.3 * s2 * mx_e[other][0])
                my = GAMMA_RD_OMEGA * (s1 * mx_e[main][1] + 0.3 * s2 * mx_e[other][1])
                share, pmax, pmin, conv = rigid_contact(pts, da, n, mx, my)
                cases[f"{main}{'+' if s1 > 0 else '-'} 0.3{other}{'+' if s2 > 0 else '-'}"] = {
                    "Mx": mx, "My": my, "contact_share": share, "p_max": pmax, "converged": conv}
    p = np.asarray(GEO["basement_wall"]["outer_face"])
    res["raft_rigid"] = {"N": n, "area": len(pts) * da, "B_x": float(np.ptp(p[:, 0])), "B_y": float(np.ptp(p[:, 1])),
                         "e_x": GAMMA_RD_OMEGA * mx_e["Ex"][1] / n, "e_y": GAMMA_RD_OMEGA * mx_e["Ey"][0] / n,
                         "cases": cases, "contact_min": min(c["contact_share"] for c in cases.values()),
                         "p_max": max(c["p_max"] for c in cases.values())}

    # --- ±0.00 slab connections (interface lengths: core outer faces, perimeter wall lengths)
    cw = np.array([w["p1"] for w in GEO["core_walls"]] + [w["p2"] for w in GEO["core_walls"]])
    core_x, core_y = 2 * float(np.ptp(cw[:, 0])), 2 * float(np.ptp(cw[:, 1]))
    cl = GEO["basement_wall"]["centreline"]
    seg = [(math.dist(a, b), abs(b[1] - a[1]) < abs(b[0] - a[0])) for a, b in zip(cl, cl[1:] + cl[:1])]
    per_x, per_y = sum(l for l, isx in seg if isx), sum(l for l, isx in seg if not isx)
    res["slab_000"] = slab_check(res["PW_K00_top"]["Ex"], res["PW_K00_top"]["Ey"], core_x, core_y, per_x, per_y)
    res["interface_lengths"] = {"core_x": core_x, "core_y": core_y, "perim_x": per_x, "perim_y": per_y}
    (ROOT / "data" / v / "results_s05e.json").write_text(json.dumps(res, indent=1, default=float))
    print(json.dumps(res, indent=1, default=float))


if __name__ == "__main__":
    if sys.argv[1:] == ["--test"]:
        test()
    else:
        for variant in sys.argv[1:]:
            run(variant)
