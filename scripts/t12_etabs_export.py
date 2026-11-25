"""Export from the final ETABS model (model/Tower21_vf_bb100.edb) what the rebar drawings need:
- data/vf_bb100/frames.csv: every beam / lintel frame (story, label, section, end points) -> plan position of the
  ETABS design labels (design_beams.csv, check_coupling.csv);
- data/vf_bb100/raft_map.csv: raft element-point design moments (Wood-Armer, ENV-ULS + ENV-SEIS) -> required
  bottom / top steel per direction and the out-of-plane shear, with coordinates (where the base mesh needs extra bars).
Opens the model in the Tower21 ETABS session (re-runs the analysis if the results are not loaded); never saves.
Usage: VARIANT=vf_bb100 uv run python t12_etabs_export.py"""
import os

os.environ.setdefault("VARIANT", "vf_bb100")
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import s05c_foundation_slabs as C5  # noqa: E402
from etabs import connect, ok  # noqa: E402
from s02_build_model import ROOT, EDB  # noqa: E402

OUT = ROOT / "data" / os.environ["VARIANT"]


def frames(m):
    r = m.FrameObj.GetAllFrames(0, [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [])
    n, names, props, stories = r[0], r[1], r[2], r[3]
    xi, yi, zi, xj, yj, zj = r[6:12]
    rows = []
    for k in range(n):
        if abs(zi[k] - zj[k]) > 0.05:                      # columns
            continue
        lab = m.FrameObj.GetLabelFromName(names[k], "", "")
        rows.append({"name": names[k], "label": lab[0], "story": lab[1] or stories[k], "section": props[k],
                     "x1": xi[k], "y1": yi[k], "x2": xj[k], "y2": yj[k], "z": zi[k]})
    return pd.DataFrame(rows)


def raft_map(m):
    names = list(m.GroupDef.GetAssignments("RAFT", 0, [], [])[2])
    m.Results.Setup.DeselectAllCasesAndCombosForOutput()
    for c in ("ENV-ULS", "ENV-SEIS"):
        m.Results.Setup.SetComboSelectedForOutput(c)
    rows = []
    for nm in names:
        r = m.Results.AreaForceShell(nm, 0, 0, *[[] for _ in range(23)])
        ok(r[-1], f"AreaForceShell {nm}")
        pts = r[3]
        for i, pt in enumerate(pts):
            x, y, _, ret = m.PointElm.GetCoordCartesian(pt, 0, 0, 0, "Global")
            rows.append({"pt": pt, "x": x, "y": y, "M11": r[14][i], "M22": r[15][i], "M12": r[16][i],
                         "V13": r[20][i], "V23": r[21][i]})
    d = pd.DataFrame(rows)
    bx, by, tx, ty = C5.wood_armer(d.M11.values, d.M22.values, d.M12.values)
    req = lambda mm: np.array([C5.as_req(v, C5.D_RAFT) or 999 for v in mm])   # noqa: E731
    d["As_bot_x"], d["As_bot_y"], d["As_top_x"], d["As_top_y"] = req(bx), req(by), req(-tx), req(-ty)
    d["V"] = np.maximum(d.V13.abs(), d.V23.abs())
    g = d.groupby(["x", "y"]).agg({c: "max" for c in ("As_bot_x", "As_bot_y", "As_top_x", "As_top_y", "V")})
    return g.reset_index()


def main():
    _, m = connect()
    if os.path.normcase(m.GetModelFilename()) != os.path.normcase(str(EDB)):
        ok(m.File.OpenFile(str(EDB)), "open the final model")
    f = frames(m)
    f.to_csv(OUT / "frames.csv", index=False)
    try:                                                   # results not loaded with the file: rerun the analysis
        rm = raft_map(m)
    except RuntimeError:
        ok(m.Analyze.RunAnalysis(), "analysis")
        rm = raft_map(m)
    rm.to_csv(OUT / "raft_map.csv", index=False)
    print(len(f), "frames;", len(rm), "raft points; As_bot max", round(rm[["As_bot_x", "As_bot_y"]].max().max(), 1))


if __name__ == "__main__":
    main()
