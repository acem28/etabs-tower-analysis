"""Design T torsion probes: build a geometry variant, run the modal case only (period proxy r/ls) and the direct
static torsion check of s04b (r/ls from floor flexibility), without the design steps. Storey masses for the s04b
load shape come from data/tr (close enough for comparing layouts). Writes data/<v>/probe.json.
Usage: uv run python t02_torsion_probe.py trp_b trp_c ...   (variants defined in s02 CFG)"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def modal(v):
    from etabs import connect, ok, table
    _, m = connect()
    ok(m.Analyze.SetRunCaseFlag("", False, True), "flags off")
    ok(m.Analyze.SetRunCaseFlag("Modal", True, False), "modal on")
    ok(m.Analyze.RunAnalysis(), "modal")
    md = table(m, "Modal Participating Mass Ratios", cases=["Modal"]).head(60)
    first = md.head(6)
    tx, ty = first.loc[first.UX.idxmax()], first.loc[first.UY.idxmax()]
    rot = md[(md.RZ >= md[["UX", "UY"]].max(axis=1)) & (md.RZ >= 0.05)]
    tt = rot.iloc[0] if len(rot) else md.loc[md.RZ.idxmax()]
    ok(m.File.Save(), "save")
    return {"T_x": float(tx.Period), "T_y": float(ty.Period), "T_t": float(tt.Period),
            "rx_ls_proxy": float(ty.Period / tt.Period), "ry_ls_proxy": float(tx.Period / tt.Period),
            "modes": first[["Mode", "Period", "UX", "UY", "RZ"]].round(3).to_dict("records")}


def close_tower21():
    from etabs import connect
    try:
        obj, _ = connect()
        obj.ApplicationExit(False)
    except RuntimeError:
        pass


def probe(v):
    env = {**os.environ, "VARIANT": v, "PYTHONIOENCODING": "utf-8"}
    with open(ROOT / "model" / f"{v}_make.log", "w", encoding="utf-8") as fh:
        r = subprocess.run([sys.executable, "-u", "make_model.py", "2.64", "1.17"], cwd=Path(__file__).parent,
                           stdout=fh, stderr=subprocess.STDOUT, env=env)
    if r.returncode:
        raise RuntimeError(f"make_model failed for {v}")
    res = modal(v)
    close_tower21()
    d = ROOT / "data" / v
    d.mkdir(exist_ok=True)
    shutil.copy2(ROOT / "data" / "tr" / "results_s04.json", d / "results_s04.json")   # storey masses for the shape
    with open(ROOT / "model" / f"{v}_tors.log", "w", encoding="utf-8") as fh:
        r = subprocess.run([sys.executable, "-u", "s04b_torsion.py", v], cwd=Path(__file__).parent, stdout=fh,
                           stderr=subprocess.STDOUT, env=env)
    if r.returncode:
        raise RuntimeError(f"s04b failed for {v}")
    t = json.loads((d / "results_torsion.json").read_text())
    res.update(rx_ls_direct=t["rx_ls_min"], ry_ls_direct=t["ry_ls_min"])
    (d / "probe.json").write_text(json.dumps(res, indent=1))
    print(f"{v}: T x/y/t {res['T_x']:.3f}/{res['T_y']:.3f}/{res['T_t']:.3f}  proxy r/ls {res['rx_ls_proxy']:.2f}/"
          f"{res['ry_ls_proxy']:.2f}  direct {res['rx_ls_direct']:.3f}/{res['ry_ls_direct']:.3f}", flush=True)


if __name__ == "__main__":
    for variant in sys.argv[1:]:
        probe(variant)
