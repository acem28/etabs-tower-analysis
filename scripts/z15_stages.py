"""Construction-stage analysis of the final scheme A (paf4) with creep and shrinkage (ETABS time dependence
EN 1992-1-1:2004, RH 60 %, cement N). Works on a copy: model/Tower21_paf4_cs.EDB (the final model is not touched).
Stages: one per storey (K-3 ... K21, 7 days each: columns, walls, beams and slab of that storey + their self weight,
concrete 7 days old when loaded), finishes + partitions + facade + earth (60 days), then the quasi-permanent live
load (psi2) and the long term up to 10 000 days. Gravity stiffness: walls uncracked in membrane (as the columns,
A x 1.0); the seismic 0.5 modifiers stay on bending. Compared with the one-step linear SLS-QP of the same copy:
  - vertical shortening of the core, of the new columns P (on the transfer beams) and of the facade columns
  - differential movement after the structure is complete, per span (limit L/500, partitions / finishes)
  - forces in the transfer beams, perimeter band / belts and core lintels; axial force in the columns
Usage: uv run python z15_stages.py build   (copy + set up + run, ~30-60 min)
       uv run python z15_stages.py read    (results -> data/paf4/check_stages.csv, results_stages.json, figure)"""
import json
import math
import os
import shutil
import sys

os.environ.setdefault("VARIANT", "paf4")
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

from etabs import connect, ok, table, nl_output  # noqa: E402
from s02_build_model import ROOT, STORIES, ELEV  # noqa: E402

V = os.environ["VARIANT"]
SRC, CS = ROOT / "model" / f"Tower21_{V}.EDB", ROOT / "model" / f"Tower21_{V}_cs.EDB"
OUT = ROOT / "data" / V
AGE, CYCLE, FIN, LONG = 7, 7, 60, 10000          # days
CASE, MON = "CS", "CS_MON"
ST = ["Base"] + STORIES                           # the raft sits on the "Base" storey
LIN = ["G", "Gs", "Gm", "GR", "Gf", "HE", "HW", "Q", "QC", "QF"]
FINISH = ["Gs", "Gm", "GR", "Gf", "HE", "HW"]
PSI2 = {"Q": 0.3, "QC": 0.6, "QF": 0.6}
GEO = json.load(open(ROOT / "data" / "geometry_PA3.json"))
NEW = {(round(c["x"], 1), round(c["y"], 1)) for c in GEO["columns"] if c.get("from")}


def edit_table(m, key, fields, rows):
    """Same as s03_loads.edit_table (s03 reads sys.argv when imported)."""
    flat = [str(v) for r in rows for v in r]
    ok(m.DatabaseTables.SetTableForEditingArray(key, 0, fields, len(rows), flat), f"stage {key}")
    r = m.DatabaseTables.ApplyEditedTables(True, 0, 0, 0, 0, "")
    if r[0] or r[1]:
        raise RuntimeError(f"{key}: {r[0]} fatal, {r[1]} errors: {r[4]}")


def label(obj, n):
    lab, st, _ = obj.GetLabelFromName(n, "", "")
    return lab, st


def build():
    shutil.copy(SRC, CS)
    _, m = connect(start=True)              # own ETABS window
    ok(m.File.OpenFile(str(CS)), "open copy")
    m.SetPresentUnits(6)
    m.SetModelIsLocked(False)
    for p in m.PropArea.GetNameList(0, [])[1]:
        if p.startswith("W-"):
            mods = list(m.PropArea.GetModifiers(p, [])[0])
            mods[0:3] = [1.0, 1.0, 1.0]
            ok(m.PropArea.SetModifiers(p, mods), f"modifiers {p}")
    mats = [n for n in m.PropMaterial.GetNameList(0, [])[1] if n.startswith("C") and "/" in n]
    edit_table(m, "Material Properties - Time Dependence - Eurocode 2-2004",
               ["Material", "RelHumid", "ShrinkStart", "CementType"],
               [[n, 60, 3, "Class N"] for n in mats])
    # the code above only sets parameters; creep / shrinkage / aging are switched on in Concrete Data (all rows are
    # written back, the import replaces the whole table)
    cd = table(m, "Material Properties - Concrete Data")
    on = cd.Material.isin(mats)
    for c, v_on, v_off in (("TimeType", "Eurocode 2-2004", "CEB-FIP 90"), ("TimeE", "Yes", "No"), ("EFact", 1, 1),
                           ("TimeCreep", "Yes", "No"), ("CreepFact", 1, 1), ("TimeShrink", "Yes", "No"),
                           ("ShrinkFact", 1, 1), ("CreepType", "Dirichlet Series", "Dirichlet Series"),
                           ("CreepTerms", 5, 5)):
        cd[c] = [v_on if o else v_off for o in on]
    edit_table(m, "Material Properties - Concrete Data", list(cd.columns), cd.values.tolist())
    chk = table(m, "Material Properties - Concrete Data")
    assert (chk[chk.Material.isin(mats)].TimeCreep == "Yes").all(), chk.to_string()
    print(chk[["Material", "TimeType", "TimeE", "TimeCreep", "TimeShrink"]].to_string(), flush=True)
    for st in ST:
        ok(m.GroupDef.SetGroup(f"CS_{st}"), "group")
    ok(m.GroupDef.SetGroup(MON), "group mon")
    pts = {}
    fr = m.FrameObj.GetAllFrames(0, [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [])
    for k, n in enumerate(fr[1]):
        st = label(m.FrameObj, n)[1]
        ok(m.FrameObj.SetGroupAssign(n, f"CS_{st}", False, 0), "frame group")
        if fr[2][k].startswith("K-"):                          # column: monitor its top joint
            j = m.FrameObj.GetPoints(n, "", "")[1]
            pts[j] = ("col", st)
    core = set(m.GroupDef.GetAssignments("CORE", 0, [], [])[2])
    for n in m.AreaObj.GetNameList(0, [])[1]:
        st = label(m.AreaObj, n)[1]
        ok(m.AreaObj.SetGroupAssign(n, f"CS_{st}", False, 0), "area group")
        if n in core:
            for p in m.AreaObj.GetPoints(n, 0, [])[1]:
                pts.setdefault(p, ("core", None))
    info = {}
    for p in m.PointObj.GetNameList(0, [])[1]:
        lab, st = label(m.PointObj, p)
        ok(m.PointObj.SetGroupAssign(p, f"CS_{st}", False, 0), "point group")
        if p in pts:
            x, y, z, _ = m.PointObj.GetCoordCartesian(p, 0, 0, 0)
            kind = pts[p][0]
            if kind == "col":
                kind = "new" if (round(x, 1), round(y, 1)) in NEW else "col"
            info[p] = {"story": st, "label": lab, "x": x, "y": y, "z": z, "kind": kind}
            ok(m.PointObj.SetGroupAssign(p, MON, False, 0), "mon group")
    (OUT / "stages_points.json").write_text(json.dumps(info), encoding="utf-8")

    L = m.LoadCases.StaticNonlinearStaged
    stages = [(f"Kati {st}", CYCLE) for st in ST] + [("Perfundimet", FIN), ("Afatgjate", LONG)]
    n = len(stages)
    ok(L.SetCase(CASE), "staged case")
    ok(L.SetStageDefinitions_2(CASE, n, [float(d) for _, d in stages], [True] * n, [s for s, _ in stages], [""] * n),
       "stage definitions")
    for i, st in enumerate(ST, 1):
        ok(L.SetStageData_2(CASE, i, 2, [1, 4], ["Group"] * 2, [f"CS_{st}"] * 2, [float(AGE), 0.0], ["", "Load"],
                            ["", "G"], [0.0, 1.0]), f"stage {st}")
    k = len(FINISH)
    ok(L.SetStageData_2(CASE, n - 1, k, [4] * k, ["Group"] * k, ["All"] * k, [0.0] * k, ["Load"] * k, FINISH,
                        [1.0] * k), "stage finishes")
    k = len(PSI2)
    ok(L.SetStageData_2(CASE, n, k, [4] * k, ["Group"] * k, ["All"] * k, [0.0] * k, ["Load"] * k, list(PSI2),
                        list(PSI2.values())), "stage long term")
    ok(L.SetMaterialNonlinearity(CASE, True), "time dependence")
    ok(L.SetGeometricNonlinearity(CASE, 0), "geo nonlin")
    ok(L.SetResultsSaved(CASE, 1, 1, 12), "results saved (>= 12 creep sub-steps per stage)")
    ok(m.Analyze.SetRunCaseFlag("", False, True), "run flags off")
    for c in LIN + [CASE]:
        ok(m.Analyze.SetRunCaseFlag(c, True, False), f"run {c}")
    ok(m.File.Save(str(CS)), "save")
    print("running", CS.name, flush=True)
    ok(m.Analyze.RunAnalysis(), "run")
    print("analysis done, reading", flush=True)
    read(m)                                 # read before any save: a save here came back unlocked (no results)
    print("done")


def neighbours(df, p, r=12.0):
    """Other monitored points of the same storey within r (not the same column), for the span check."""
    d = np.hypot(df.x - p.x, df.y - p.y)
    return df[(d > 1.0) & (d < r)].assign(L=d[(d > 1.0) & (d < r)])


def read(m=None):
    if m is None:
        _, m = connect(title=CS.stem)
        m.SetPresentUnits(6)
    nl_output(m, 2)                          # stage by stage, not the envelope
    info = pd.DataFrame(json.loads((OUT / "stages_points.json").read_text())).T
    info.index.name = "UniqueName"
    d = table(m, "Joint Displacements", cases=[CASE], combos=["SLS-QP"], group=MON)
    d.UniqueName = d.UniqueName.astype(str)
    lin = d[d.OutputCase == "SLS-QP"].groupby("UniqueName").Uz.mean()
    cs = d[d.OutputCase == CASE]
    steps = sorted(cs.StepNumber.dropna().unique())
    lab = cs.drop_duplicates("StepNumber").set_index("StepNumber").StepLabel.astype(str)
    s_struct = max(k for k, v in lab.items() if v.startswith(f"Kati {STORIES[-1]}"))   # structure complete
    s_fin = max(k for k, v in lab.items() if v.startswith("Perfundimet - 1"))         # finishes + partitions on
    s_end = steps[-1]                                                                   # end of the long term
    uz = cs.pivot_table(index="UniqueName", columns="StepNumber", values="Uz")
    pt = info.join(pd.DataFrame({"lin": lin, "cs": uz[s_end], "after": uz[s_end] - uz[s_struct],
                                 "part": uz[s_end] - uz[s_fin]}), how="inner")
    for c in ("x", "y", "z", "lin", "cs", "after", "part"):
        pt[c] = pt[c].astype(float)
    # shortening profile: mean per storey and kind
    prof = pt[pt.story.isin(STORIES)].groupby(["story", "kind"])[["lin", "cs", "after", "part"]].mean().reset_index()
    prof["elev"] = [ELEV[STORIES.index(s)] for s in prof.story]
    # differential movement column vs its neighbours on the same storey: after the frame is complete ("after", what
    # the level compensation has to absorb) and after the partitions / finishes are in ("part", EN 1992-1-1 7.4.1(5)
    # span/500 for parts that can be damaged)
    rows = []
    for st, g in pt[pt.story.isin(STORIES[STORIES.index("K01"):])].groupby("story"):
        for name, p in g[g.kind != "core"].iterrows():
            nb = neighbours(g, p)
            if len(nb):
                rel = (nb.part - p.part).abs() / nb.L
                j = rel.idxmax()
                rows.append({"story": st, "point": p.label, "kind": p.kind, "to": nb.loc[j, "kind"], "L": nb.loc[j, "L"],
                             "d_part_mm": abs(nb.loc[j, "part"] - p.part) * 1e3, "ratio": rel.max(),
                             "ratio_struct": ((nb.after - p.after).abs() / nb.L).max(),
                             "d_after_mm": ((nb.after - p.after).abs()).max() * 1e3})
    diff = pd.DataFrame(rows)
    # forces: CS (end) vs linear SLS-QP
    frc, delta = [], {}
    for grp, kind in (("TRANSFER", "transfer"), ("EXTRA", "brez"), ("LINTELS", "trare lidhes")):
        f = table(m, "Element Forces - Beams", cases=[CASE], combos=["SLS-QP"], group=grp)
        f = f[(f.OutputCase == "SLS-QP") | (f.StepNumber == s_end)]
        g = f.groupby(["Story", "Beam", "OutputCase"])[["V2", "M3"]].agg(lambda s: s.abs().max()).unstack("OutputCase")
        for q in ("V2", "M3"):
            a, b = g[(q, CASE)], g[(q, "SLS-QP")]
            delta[(kind, q)] = (a - b).clip(lower=0)                 # extra gravity force from the stages
            frc.append({"group": kind, "force": q, "max_lin": b.max(), "max_cs": a.max(),
                        "ratio_of_max": a.max() / b.max(), "d_max": float((a - b).max())})
    c = table(m, "Element Forces - Columns", cases=[CASE], combos=["SLS-QP"], group="COLUMNS")
    c = c[(c.OutputCase == "SLS-QP") | (c.StepNumber == s_end)]
    n = c.groupby(["Story", "Column", "OutputCase"]).P.min().unstack("OutputCase")
    rn = (n[CASE] / n["SLS-QP"]).replace([np.inf, -np.inf], np.nan).dropna()
    frc.append({"group": "kolona", "force": "N", "max_lin": -n["SLS-QP"].min(), "max_cs": -n[CASE].min(),
                "ratio_of_max": n[CASE].min() / n["SLS-QP"].min(), "d_max": float(rn.max())})
    frc = pd.DataFrame(frc)
    # design re-check with the stage forces added to the gravity part (conservative: the largest increase of the
    # group on every member). Transfer: capacity V/M of z03 + dV/dM; band: V_cd + dV; columns: nu_d + (r-1) nu_qp
    tr = pd.read_csv(OUT / "check_transfer.csv")
    t_dv = float(delta[("transfer", "V2")].max())
    t_dm = float(delta[("transfer", "M3")].max())
    tr_u = float(((tr.V_cd + t_dv) / tr.VRd_max).max())
    tr_as = float(((tr.M_cd + t_dm) / (0.9 * 1.42 * 500e3 / 1.15) * 1e4 / tr.As_max).max())
    bd = pd.read_csv(OUT / "check_band.csv")
    b_u = float(((bd[["V_cd", "V_Ed"]].max(axis=1) + delta[("brez", "V2")].max()) / bd.VRd_max).max())
    co = pd.read_csv(OUT / "check_columns.csv")
    # extra compression (kN) per storey and column group (facade "big" = D100/D110 sections, interior "std" = D80)
    fa = m.FrameObj.GetAllFrames(0, [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [])
    grp = {}
    for nm, sec in zip(fa[1], fa[2]):
        if sec.startswith("K-"):
            lab_, st_, _ = m.FrameObj.GetLabelFromName(nm, "", "")
            grp[(st_, lab_)] = "big" if ("D100" in sec or "D110" in sec) else "std"
    dn = (n["SLS-QP"] - n[CASE]).clip(lower=0).rename("dN").reset_index()
    dn["group"] = [grp.get((st, c_), "std") for st, c_ in zip(dn.Story, dn.Column)]
    dn = dn.groupby(["Story", "group"]).dN.max()
    co["dnu"] = [dn.get((st, g), 0.0) / (math.pi * d_ ** 2 / 4 * fck * 1e3 / 1.5)
                 for st, g, d_, fck in zip(co.story, co.group, co.D, co.fck)]
    nu = float((co.nu_d + co.dnu).max())
    recheck = {"transfer_V_over_VRdmax": tr_u, "transfer_As_over_Asmax": tr_as, "band_V_over_VRdmax": b_u,
               "column_nu_d": nu, "ok": bool(tr_u <= 1 and tr_as <= 1 and b_u <= 1 and nu <= 0.65)}
    top = prof[prof.story == "K21"].set_index("kind")
    res = {"stages": len(steps), "days_total": len(ST) * CYCLE + FIN + LONG,
           "top_mm": {k: {"lin": -top.loc[k, "lin"] * 1e3, "cs": -top.loc[k, "cs"] * 1e3,
                          "after": -top.loc[k, "after"] * 1e3, "part": -top.loc[k, "part"] * 1e3} for k in top.index},
           "diff_max_mm": float(diff.d_part_mm.max()), "diff_ratio_max": float(diff.ratio.max()),
           "diff_struct_mm": float(diff.d_after_mm.max()), "diff_struct_ratio": float(diff.ratio_struct.max()),
           "diff_worst": diff.loc[diff.ratio.idxmax()].to_dict(), "diff_ok": bool(diff.ratio.max() <= 1 / 500),
           "forces": frc.to_dict("records"), "recheck": recheck}
    prof.to_csv(OUT / "stages_profile.csv", index=False)
    diff.to_csv(OUT / "check_stages.csv", index=False)
    (OUT / "results_stages.json").write_text(json.dumps(res, indent=1, default=float), encoding="utf-8")
    print(json.dumps(res, indent=1, default=float))
    figure(prof, diff)


def figure(prof, diff):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, (a, b) = plt.subplots(1, 2, figsize=(11, 5.2), gridspec_kw={"width_ratios": [1.2, 1]})
    names = {"core": ("bërthama", "#c0392b"), "col": ("kolonat ekzistuese", "#7b241c"), "new": ("kolonat e reja P", "#1e8449")}
    for k, (lab, col) in names.items():
        p = prof[prof.kind == k].sort_values("elev")
        a.plot(-p.cs * 1e3, p.elev, color=col, lw=2, label=f"{lab}: me faza + zvarritje")
        a.plot(-p.lin * 1e3, p.elev, color=col, lw=1, ls="--", label=f"{lab}: linear një hap")
    a.axhline(0, color="0.5", lw=0.6)
    a.set_xlabel("ulja vertikale (mm)")
    a.set_ylabel("lartësia (m)")
    a.set_title("Shkurtimi vertikal sipas lartësisë", fontsize=10)
    a.legend(fontsize=7)
    a.grid(alpha=0.3)
    g = diff.groupby("story").ratio.max()
    b.barh([ELEV[STORIES.index(s)] for s in g.index], g.values * 500, height=2.2, color="#1f5fa8")
    b.axvline(1.0, color="#c0392b", lw=1.5)
    b.set_xlabel("(δ/L) / (1/500) pas përfundimit të strukturës")
    b.set_title("Ulja diferenciale midis mbështetjeve", fontsize=10)
    b.text(1.02, 2, "kufiri L/500", color="#c0392b", fontsize=8)
    b.grid(alpha=0.3)
    fig.tight_layout()
    out = ROOT / "figures" / f"rPA_stages_{V}.png"
    fig.savefig(out, dpi=130)
    print(out)


if __name__ == "__main__":
    {"build": build, "read": lambda: read()}[sys.argv[1]]()
