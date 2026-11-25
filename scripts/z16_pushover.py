"""Nonlinear static (pushover) analysis of the final scheme A (paf4), EN 1998-1 §4.3.3.4.2 + Annex B (N2 method).
Works on a copy: model/Tower21_paf4_po.EDB (the final model is not touched).
Plastic hinges above ±0.00 (the basement is an elastic box, as in the design): core walls = auto fiber P-M3 wall
hinges in the EC8 critical region h_cr (K01-K03, capacity-designed above) with the designed vertical steel; core
lintels = user M3 hinges from our coupling-beam design (ASCE 41-17 Tab. 10-19); columns = ASCE 41-17 P-M2-M3 auto
hinges (ETABS design rebar); slab beams, band, belts and transfer beams elastic, checked force-controlled at d_t.
Cases: gravity G + psi2 Q (nonlinear, P-delta), then pushes in +X, -X, +Y, -Y with the two EC8 load patterns
(uniform = mass proportional, modal = first mode in that direction), conjugate-displacement control (~1 m at the roof).
Read: capacity curve (storey shear at ±0.00 vs roof centre-of-mass displacement above ±0.00), N2 target displacement
d_t, curve reaching 1.5 d_t, hinge states at d_t, alpha_u/alpha_1, wall shear at d_t vs VRd.
Usage: uv run python z16_pushover.py build | read"""
import json
import math
import os
import shutil
import sys

os.environ.setdefault("VARIANT", "paf4")
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from actions import se, TC  # noqa: E402
from etabs import connect, ok, table, nl_output  # noqa: E402
from s02_build_model import ROOT, STORIES, TOWER  # noqa: E402

V = os.environ["VARIANT"]
TAG = os.environ.get("PO_TAG", "")                 # diagnostics: separate copy per test
SRC, PO = ROOT / "model" / f"Tower21_{V}.EDB", ROOT / "model" / f"Tower21_{V}_po{TAG}.EDB"
# wall fiber hinges: "all" storeys, "crit" = EC8 critical region h_cr = 11.94 m (K01-K03, capacity-designed above),
# or "none" (diagnostic)
WALLS = os.environ.get("PO_WALLS", "crit")
TOL = float(os.environ.get("PO_TOL", "1e-3"))
MAXNULL = int(os.environ.get("PO_MAXNULL", "200"))   # small = stop at a stall, keep the steps so far     # relative force convergence (ETABS default 1e-4)
OUT = ROOT / "data" / V
GRAV = "PO-G"
GRAV_LOADS = {"G": 1, "Gs": 1, "Gm": 1, "GR": 1, "Gf": 1, "HE": 1, "HW": 1, "Q": 0.3, "QC": 0.6, "QF": 0.6}
D_CONJ = 0.55                # conjugate displacement target (~0.9-1.0 m at the roof)
G_ACC = 9.80665
HINGE_STORIES = set(TOWER) | {"K00"}               # K00 only for the transfer beams in its ceiling (±0.00)


def cases():
    """name -> (direction 1/2, sign, pattern). Modal: mode 2 = X, mode 1 = Y (s04)."""
    out = {}
    for d, u, mode in ((1, "X", 2), (2, "Y", 1)):
        for sg in (1, -1):
            for pat in ("U", "M"):
                out[f"PO-{u}{'+' if sg > 0 else '-'}{pat}"] = (d, sg, pat, mode)
    only = [c for c in os.environ.get("PO_CASES", "").split(",") if c]
    return {k: v for k, v in out.items() if not only or k in only}


def edit_table(m, key, fields, rows):
    flat = [str(v) for r in rows for v in r]
    ok(m.DatabaseTables.SetTableForEditingArray(key, 0, fields, len(rows), flat), f"stage {key}")
    r = m.DatabaseTables.ApplyEditedTables(True, 0, 0, 0, 0, "")
    if r[0] or r[1]:
        raise RuntimeError(f"{key}: {r[0]} fatal, {r[1]} errors: {r[4][-3000:]}")
    return f"{key}: {len(rows)} rows; "


def mode_sign(mode, d):
    mc = pd.read_csv(OUT / "modes_cm.csv")
    r = mc[(mc.Story == "K21") & (mc.StepNumber == mode)].iloc[0]
    return 1 if r["UX" if d == 1 else "UY"] > 0 else -1


def monitor_point(m):
    """Roof joint closest to the K21 centre of mass (a core corner)."""
    mc = pd.read_csv(OUT / "modes_cm.csv")
    cx, cy = mc[mc.Story == "K21"].iloc[0][["X", "Y"]]
    best = None
    for p in m.PointObj.GetNameList(0, [])[1]:
        if m.PointObj.GetLabelFromName(p, "", "")[1] != "K21":
            continue
        x, y, _, _ = m.PointObj.GetCoordCartesian(p, 0, 0, 0)
        dd = math.hypot(x - cx, y - cy)
        if best is None or dd < best[0]:
            best = (dd, p)
    return best[1]


def hinges(m):
    fr = m.FrameObj.GetAllFrames(0, [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [])
    beams, cols = [], []
    for n, sec in zip(fr[1], fr[2]):
        lab, st, _ = m.FrameObj.GetLabelFromName(n, "", "")
        if st not in HINGE_STORIES:
            continue
        if sec.startswith("K-"):
            if st != "K00":
                cols.append((st, lab, n))
        elif sec.startswith("L-") and st != "K00":
            beams.append((st, lab, n, (0.05, 0.95)))
    # ponytail: slab beams 70x40, the band / belts and the transfer beams (capacity-designed, Omega = q) stay elastic;
    # their demand at d_t is checked as force-controlled in read(). Auto hinges "From Design" failed here: the ETABS
    # design leaves As = 0 at some stations of the lintels / transfer beams -> zero-strength hinges, no convergence.
    fr_opt = os.environ.get("PO_FRAMES", "all")             # diagnostics: none / beams / cols
    if fr_opt in ("none", "cols"):
        beams = []
    if fr_opt in ("none", "beams"):
        cols = []
    log = ""
    defs, rows = lintel_hinges(beams)
    if rows:
        log += edit_table(m, "Hinge Definitions - Moment M3",
                          ["Name", "IsSymmetric", "AddBC", "AddCD", "FDType", "Point", "Force", "Displ", "UseYldForce",
                           "UseYldDispl", "FDPosForSF", "FDPosDispSF", "FDNegForSF", "FDNegDispSF", "BeyondE", "IOPos",
                           "LSPos", "CPPos", "IONeg", "LSNeg", "CPNeg", "HysType"], defs)
        log += edit_table(m, "Frame Assignments - Hinge - User",
                          ["Story", "Label", "UniqueName", "AssignHinge", "SaveFibResp", "DistType", "RelDist",
                           "LenOWType"], rows)
    print("beam hinges", len(rows))
    cf = ["Story", "Label", "UniqueName", "DOF", "PFrom", "PCaseGrav", "ColBehavior", "ReinfRatio", "DropsLoad",
          "StrLimitRatio", "SaveFibResp", "DistType", "RelDist", "LenOWType"]
    rows = [[st, lab, n, "P-M2-M3", "Case/Combo", GRAV, "Determined by Program", "From Design", "No", 1.1, "No",
             "Relative Distance", rd, "None"] for st, lab, n in cols for rd in (0.05, 0.95)]
    log += edit_table(m, "Frame Assignments - Hinge - ASCE 41-17 - Concrete Column", cf, rows) if rows else ""
    print("column hinges", len(rows))
    core = set(m.GroupDef.GetAssignments("CORE", 0, [], [])[2])
    walls = []
    for n in m.AreaObj.GetNameList(0, [])[1]:
        lab, st, _ = m.AreaObj.GetLabelFromName(n, "", "")
        keep = {"all": TOWER, "crit": ("K01", "K02", "K03"), "none": ()}[WALLS]
        if n in core and st in keep:
            walls.append((st, lab, n))
    rho = wall_rho()
    if not walls:
        return log
    log += edit_table(m, "Area Assignments - Wall Hinge Reinforcement",
                      ["Story", "Label", "UniqueName", "ReinfOption", "VertRebar", "VertRebarMat", "HorizRebar",
                       "HorizRebarMat"],
                      [[st, lab, n, "Uniform Ratio", rho[st], "B500C", 0.0025, "B500C"] for st, lab, n in walls])
    log += edit_table(m, "Area Assignments - Wall Hinge - Auto Fiber PM3",
                      ["Story", "Label", "UniqueName", "HingeProp", "HingeType", "SaveFibResp"],
                      [[st, lab, n, "Auto Fiber P-M3", "Auto Fiber P-M3", "No"] for st, lab, n in walls])
    print("wall hinges", len(walls))
    return log


def confined_concrete(m):
    """Wall fiber concrete: the boundary elements are confined by design (s05f: hoops, omega_wd ~ 0.28, alpha ~ 0.57)
    -> eps_cu2,c = 0.0035 + 0.1 alpha omega_wd ~ 0.019 (EN 1998-1 5.4.3.4.2(6)). Use 0.015 (conservative) and a
    gentle final slope; unconfined Mander (0.0035, slope -0.1) crushed the wall toes and stalled the solver.
    The whole concrete table is written back (the import replaces it)."""
    cd = table(m, "Material Properties - Concrete Data")
    on = cd.Material.str.startswith("C") & cd.Material.str.contains("/")
    cd.loc[on, "SCap"] = 0.015
    cd.loc[on, "FinalSlope"] = -0.05
    edit_table(m, "Material Properties - Concrete Data", list(cd.columns), cd.values.tolist())
    chk = table(m, "Material Properties - Concrete Data")
    assert (chk[chk.Material.isin(cd.Material[on])].SCap == 0.015).all(), chk.to_string()
    print("confined concrete for the fibers:", list(cd.Material[on]), flush=True)


def lintel_hinges(beams):
    """User M3 hinges for the core lintels from the coupling-beam design (data/<v>/check_coupling.csv):
    diagonal bars (conv_ok False): M_y = V_Rd L / 2, V_Rd = 2 A_si f_yd sin(alpha) (EN 1998-1 5.5.3.5);
    otherwise M_y = min(As_top, As_bot) f_yd 0.9 d. Acceptance ASCE 41-17 Table 10-19: diagonal IO/LS/CP
    0.006/0.018/0.03 (a 0.03), conventional 0.010/0.020/0.025 (a 0.025). ponytail: backbone without the strength drop
    after C (plateau to 2b) - the drop stalled the solver at ~0.5 m; any hinge past CP is still flagged."""
    cp = pd.read_csv(OUT / "check_coupling.csv").set_index(["story", "label"])
    fyd = 500e3 / 1.15
    defs, rows = [], []
    for st, lab, n, rds in beams:
        if (st, lab) not in cp.index:
            continue
        c = cp.loc[(st, lab)]
        c = c.iloc[0] if isinstance(c, pd.DataFrame) else c
        d = c.h - 0.05
        if bool(c.conv_ok):
            my = min(c.As_top, c.As_bot) * 1e-4 * fyd * 0.9 * d
            a, b, r, acc = 0.025, 0.05, 0.75, (0.010, 0.020, 0.025)
        else:
            alpha = math.atan((c.h - 0.2) / c.L)
            my = 2 * c.Asi_diag * 1e-4 * fyd * math.sin(alpha) * c.L / 2
            a, b, r, acc = 0.03, 0.05, 0.8, (0.006, 0.018, 0.030)
        name = f"LH-{st}-{lab}"
        for pt, fv, dv in (("A", 0, 0), ("B", 1, 0), ("C", 1.1, a), ("D", 1.1, b), ("E", 1.1, 2 * b)):
            defs.append([name, "Yes", "No", "No", "Moment-Rotation", pt, fv, dv, "No", "No", round(my, 1), 1,
                         round(my, 1), 1, "Drops to Zero", *acc, *(-x for x in acc), "Isotropic"])
        rows += [[st, lab, n, name, "No", "Relative Distance", rd, "None"] for rd in rds]
    return defs, rows


def wall_rho():
    """Vertical steel ratio per storey for the uniform fiber layout: the mean of the confined ends (rho_b) and the
    web minimum 0.25 %, weighted by the confined length share (~ 2 x 0.65 m of a ~5 m wall) -> conservative."""
    w = pd.read_csv(OUT / "check_walls.csv")
    rb = w.groupby("story").rho_b.max()
    return {st: round(0.26 * rb.get(st, rb.min()) + 0.74 * 0.0025, 4) for st in TOWER}


def build():
    shutil.copy(SRC, PO)
    _, m = connect(start=True)              # own ETABS window (the stage model may be running in the other one)
    ok(m.File.OpenFile(str(PO)), "open copy")
    m.SetPresentUnits(6)                    # kN, m (a new ETABS window starts in kN, mm)
    m.SetModelIsLocked(False)
    confined_concrete(m)
    ok(m.Diaphragm.SetDiaphragm("DR", False), "rigid diaphragm")
    for n in m.GroupDef.GetAssignments("SLABS", 0, [], [])[2]:
        ok(m.AreaObj.SetDiaphragm(n, "DR"), "rigid floors")
    N = m.LoadCases.StaticNonlinear
    ok(N.SetCase(GRAV), "gravity case")
    log = hinges(m)
    try:
        n_h = len(table(m, "Frame Assignments - Hinge - Summary"))
    except RuntimeError:
        n_h = 0
    print("frame hinges in the model", n_h, flush=True)
    (OUT / "pushover_hinge_log.txt").write_text(str(log), encoding="utf-8")
    ok(N.SetLoads(GRAV, len(GRAV_LOADS), ["Load"] * len(GRAV_LOADS), list(GRAV_LOADS),
                  [float(v) for v in GRAV_LOADS.values()]), "gravity loads")
    ok(N.SetGeometricNonlinearity(GRAV, 1), "P-delta")
    mon = monitor_point(m)
    for name, (d, sg, pat, mode) in cases().items():
        ok(N.SetCase(name), name)
        ok(N.SetInitialCase(name, GRAV), "initial")
        if pat == "U":
            ok(N.SetLoads(name, 1, ["Accel"], ["UX" if d == 1 else "UY"], [-1.0 * sg]), "uniform")
        else:
            ok(N.SetLoads(name, 1, ["Mode"], [str(mode)], [1.0 * sg * mode_sign(mode, d)]), "modal")
        ok(N.SetModalCase(name, "Modal"), "modal case")
        ok(N.SetGeometricNonlinearity(name, 1), "P-delta")
        ok(N.SetLoadApplication(name, 2, 1, D_CONJ, 1, d, mon, ""), "displacement control")
        ok(N.SetResultsSaved(name, True, 20, 200, True), "steps")
        ok(N.SetSolControlParameters(name, 600, MAXNULL, 10, 20, TOL, True, 0.10, 20, 0.1, 1.618), "solution")
        ok(N.SetHingeUnloading(name, 2), "local redistribution")
    ok(m.Analyze.SetRunCaseFlag("", True, True), "all linear cases (design needs them)")
    ok(m.Analyze.SetRunCaseFlag(GRAV, False, False), "no gravity NL yet")
    for c in cases():
        ok(m.Analyze.SetRunCaseFlag(c, False, False), f"no {c} yet")
    ok(m.File.Save(str(PO)), "save")
    print("monitor point", mon, "linear run", flush=True)
    ok(m.Analyze.RunAnalysis(), "linear run")
    ok(m.DesignConcrete.StartDesign(), "concrete design (rebar for the hinges)")
    print("design done, running pushover", flush=True)
    for c in [GRAV] + list(cases()):
        ok(m.Analyze.SetRunCaseFlag(c, True, False), f"run {c}")
    ok(m.Analyze.RunAnalysis(), "run")
    print("analysis done, reading", flush=True)
    read(m)
    print("done")


# ------------------------------------------------------------------------------------------------ N2 (Annex B)
def n2(dn, fb, mass, phi):
    """EC8 Annex B. dn, fb: MDOF curve (m, kN), mass (t) and phi (top = 1) per storey above ±0.00.
    Returns dict with Gamma, m*, F*y, d*y, T*, d*t, d_t (MDOF), and the bilinear points."""
    mst = float(np.sum(mass * phi))
    gam = mst / float(np.sum(mass * phi ** 2))
    ds, fs = dn / gam, fb / gam
    dm = float(ds[np.nonzero(fs >= 0.995 * fs.max())[0][-1]])      # end of the plateau = mechanism
    for _ in range(20):                                             # B.5: iterate with d*m = d*t
        k = ds <= dm + 1e-12
        fy = float(fs[k].max())
        em = float(np.trapezoid(np.append(fs[k], np.interp(dm, ds, fs)), np.append(ds[k], dm)))
        dy = min(max(2 * (dm - em / fy), 1e-4), dm)
        tst = 2 * math.pi * math.sqrt(mst * dy / fy)
        det = se(tst) * G_ACC * (tst / 2 / math.pi) ** 2
        dt = det
        if tst < TC:
            fe = se(tst) * G_ACC * mst
            dt = det if fy >= fe else max(det, det / (fe / fy) * (1 + (fe / fy - 1) * TC / tst))
        new = min(dt, float(ds[-1]))
        if abs(new - dm) < 0.005 * dm:
            break
        dm = max(new, dy)
    return {"Gamma": gam, "m_star": mst, "Fy_star": fy, "dy_star": dy, "dm_star": dm, "T_star": tst,
            "dt_star": dt, "dt": gam * dt, "Fy_mdof": fy * gam}


def read(m=None):
    if m is None:
        _, m = connect(title=PO.stem)
        m.SetPresentUnits(6)
    nl_output(m, 2)                          # step by step (the default is the envelope)
    s4 = json.loads((OUT / "results_s04.json").read_text())
    tw = [s for s in STORIES if s in TOWER]
    mass = np.array([s4["storey_mass"][s] for s in tw])
    mc = pd.read_csv(OUT / "modes_cm.csv")
    res, curves = {}, {}
    for name, (d, sg, pat, mode) in cases().items():
        u = "UX" if d == 1 else "UY"
        if pat == "U":
            phi = np.ones(len(tw))
        else:
            sh = mc[mc.StepNumber == mode].set_index("Story")[u]
            phi = np.array([sh[s] for s in tw]) / sh["K21"]
        cm = table(m, "Diaphragm Center Of Mass Displacements", cases=[name])
        stp = "StepNum" if "StepNum" in cm else "StepNumber"
        cm = cm[cm.Story.isin(["K21", "K00"])].pivot_table(index=stp, columns="Story", values=u)
        dn = sg * (cm["K21"] - cm["K00"])
        sf = table(m, "Story Forces", cases=[name])
        stp2 = "StepNum" if "StepNum" in sf else "StepNumber"
        sf = sf[(sf.Story == "K01") & (sf.Location == "Bottom")].set_index(stp2)["VX" if d == 1 else "VY"]
        fb = sg * -sf.reindex(dn.index)
        if fb.max() < 0:
            fb = -fb
        dn, fb = dn.values, fb.values
        r = n2(dn, fb, mass, phi)
        r["d_max"] = float(dn.max())
        r["reaches_1p5dt"] = bool(dn.max() >= 1.5 * r["dt"])
        r["V_at_dt"] = float(np.interp(r["dt"], dn, fb))
        r["V_max"] = float(fb.max())
        r["step_at_dt"] = int(np.searchsorted(dn, r["dt"]))
        res[name] = r
        curves[name] = {"d": dn.tolist(), "V": fb.tolist()}
    hs = hinge_check(m, res, curves)
    fc = force_controlled(m, res)
    for key in ("Hinge States", "Fiber Hinge States"):        # last step of each case, for inspection
        try:
            h = table(m, key, cases=list(res))
            stp = "StepNum" if "StepNum" in h else "StepNumber"
            h = h[h[stp] == h.groupby("OutputCase")[stp].transform("max")]
            h.to_csv(OUT / f"pushover_{key.split()[0].lower()}_last{TAG}.csv", index=False)
        except RuntimeError as e:
            print(key, e)
    out = {"cases": res, "hinges": hs, "force_controlled": fc}
    (OUT / f"pushover_part{TAG}.json").write_text(json.dumps({"out": out, "curves": curves}, default=float),
                                                 encoding="utf-8")
    print(json.dumps(out, indent=1, default=float))
    merge()


def merge():
    """Combine the parts (one per ETABS window: PO_TAG) -> results_pushover.json, pushover_curves.json, figure."""
    res, hs, curves, fc = {}, {}, {}, {}
    for f in sorted(OUT.glob("pushover_part*.json")):
        d = json.loads(f.read_text(encoding="utf-8"))
        res.update(d["out"]["cases"])
        hs.update(d["out"]["hinges"])
        curves.update(d["curves"])
        for k, v in d["out"]["force_controlled"].items():
            fc[k] = (fc.get(k, True) and v) if k == "ok" else max(fc.get(k, 0.0), v)
    out = {"cases": res, "hinges": hs, "force_controlled": fc, "dt_max": max(r["dt"] for r in res.values()),
           "all_reach_1p5dt": all(r["reaches_1p5dt"] for r in res.values()), "n_cases": len(res)}
    (OUT / "results_pushover.json").write_text(json.dumps(out, indent=1, default=float), encoding="utf-8")
    (OUT / "pushover_curves.json").write_text(json.dumps(curves), encoding="utf-8")
    figure(res, curves)
    return out


def hinge_check(m, res, curves):
    """Frame hinge states at the step of d_t + alpha_u / alpha_1 = V_max / V at the first yielding hinge.
    OK at d_t: no hinge past Collapse Prevention (acceptance) and none past E."""
    out = {}
    for name, r in res.items():
        try:
            h = table(m, "Hinge States", cases=[name])
        except RuntimeError as e:
            out[name] = {"error": str(e)}
            continue
        stp = "StepNum" if "StepNum" in h else "StepNumber"
        state = next((c for c in h.columns if c.lower() in ("hingestate", "state")), None)
        acc = next((c for c in h.columns if "acc" in c.lower() or "status" in c.lower()), None)
        if state is None:
            out[name] = {"columns": list(h.columns)}
            continue
        yielded = h[~h[state].astype(str).str.startswith("A to")]
        first = int(yielded[stp].min()) if len(yielded) else None
        k = min(r["step_at_dt"], int(h[stp].max()))
        at = h[h[stp] == k]
        st_counts = at[state].astype(str).value_counts().to_dict()
        ac_counts = at[acc].astype(str).value_counts().to_dict() if acc else {}
        bad = sum(v for s_, v in st_counts.items() if s_.startswith(">E"))      # lintel C-D is now a plateau
        bad += sum(v for s_, v in ac_counts.items() if ">CP" in s_)
        c = curves[name]
        v_first = float(np.interp(first, range(len(c["V"])), c["V"])) if first is not None else None
        out[name] = {"states_at_dt": st_counts, "acceptance_at_dt": ac_counts, "first_yield_step": first,
                     "ok_at_dt": bad == 0}
        if v_first:
            r["au_a1"] = r["V_max"] / v_first
    return out


def force_controlled(m, res):
    """Elastic members at d_t (worst case over the pushes): transfer beams V and M against their capacity-design
    values (z03: V_cd <= VRd,max, M_cd -> As), band / belts V against VRd,max (check_band)."""
    tr = pd.read_csv(OUT / "check_transfer.csv")
    bd = pd.read_csv(OUT / "check_band.csv")
    out = {"transfer_V_over_VRdmax": 0.0, "transfer_M_over_Mcd": 0.0, "band_V_over_VRdmax": 0.0}
    for name, r in res.items():
        for grp, keys in (("TRANSFER", ("V2", "M3")), ("EXTRA", ("V2",))):
            f = table(m, "Element Forces - Beams", cases=[name], group=grp)
            stp = "StepNum" if "StepNum" in f else "StepNumber"
            f = f[f[stp] == min(r["step_at_dt"], int(f[stp].max()))]
            if grp == "TRANSFER":
                out["transfer_V_over_VRdmax"] = max(out["transfer_V_over_VRdmax"], f.V2.abs().max() / tr.VRd_max.min())
                out["transfer_M_over_Mcd"] = max(out["transfer_M_over_Mcd"], f.M3.abs().max() / tr.M_cd.max())
            else:
                out["band_V_over_VRdmax"] = max(out["band_V_over_VRdmax"], f.V2.abs().max() / bd.VRd_max.min())
    out["ok"] = bool(max(out.values()) <= 1.0)
    return out


def figure(res, curves):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, axs = plt.subplots(1, 2, figsize=(11, 4.6), sharey=True)
    for ax, u in zip(axs, "XY"):
        for name, c in curves.items():
            if name[3] != u:
                continue
            col = "#1f5fa8" if name.endswith("U") else "#1e8449"
            ax.plot(c["d"], np.array(c["V"]) / 1e3, color=col, ls="-" if "+" in name else "--", lw=1.6,
                    label=f"{name[3:5]} {'uniforme' if name.endswith('U') else 'modale'}")
            r = res[name]
            ax.plot(r["dt"], r["V_at_dt"] / 1e3, "o", color="#c0392b", ms=6)
            ax.axvline(1.5 * r["dt"], color="#c0392b", lw=0.5, ls=":")
        ax.set_title(f"Kurba e kapacitetit {u}", fontsize=10)
        ax.set_xlabel("zhvendosja e majës mbi ±0.00 (m)")
        ax.grid(alpha=0.3)
        ax.legend(fontsize=7)
    axs[0].set_ylabel("forca prerëse në ±0.00 (MN)")
    fig.text(0.5, 0.01, "pika e kuqe = zhvendosja e synuar d_t (EC8 N2); vija e pikëzuar = 1.5 d_t", ha="center", fontsize=8)
    fig.tight_layout(rect=(0, 0.04, 1, 1))
    out = ROOT / "figures" / f"rPA_pushover_{V}.png"
    fig.savefig(out, dpi=130)
    print(out)


def test():
    """Elastic-perfectly plastic curve: N2 must give d_y back and T* from k = F/d."""
    mass, phi = np.array([1000.0] * 3), np.array([1 / 3, 2 / 3, 1.0])
    d = np.linspace(0, 0.5, 51)
    f = np.minimum(d / 0.1, 1.0) * 5000.0
    r = n2(d, f, mass, phi)
    gam = r["Gamma"]
    assert abs(r["dy_star"] - 0.1 / gam) < 2e-3, r
    assert abs(r["T_star"] - 2 * math.pi * math.sqrt(r["m_star"] * r["dy_star"] / r["Fy_star"])) < 1e-9
    print("z16 self-check passed", {k: round(v, 3) for k, v in r.items()})


if __name__ == "__main__":
    {"build": build, "read": lambda: read(), "merge": merge, "test": test}[sys.argv[1]]()
