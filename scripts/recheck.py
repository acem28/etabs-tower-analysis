"""Re-run the member checks (s05b) on the saved, analysed model of each variant after a change to the check rules,
without rebuilding or re-analysing: opens model/Tower21_<v>.EDB in the Tower21 ETABS session, restores that variant's
ETABS design tables and Stage 4 results, runs s05b and copies the check files back to data/<v>/.
Usage: uv run python recheck.py fixed eco eco_edge rec ..."""
import os
import shutil
import subprocess
import sys
from pathlib import Path

from etabs import connect, ok, KN_M_C

ROOT = Path(__file__).resolve().parents[1]
IN = ["design_columns.csv", "design_beams.csv", "results_s04.json"]
OUT = ["check_columns.csv", "check_walls.csv", "check_wall_shear.csv", "check_coupling.csv", "check_beams.csv",
       "results_s05b.json"]

for v in sys.argv[1:]:
    d = ROOT / "data" / v
    for f in IN:
        shutil.copy2(d / f, ROOT / "data" / f)
    _, m = connect()
    ok(m.File.OpenFile(str(ROOT / "model" / f"Tower21_{v}.EDB")), f"open {v}")
    ok(m.SetPresentUnits(KN_M_C), "units")   # a fresh ETABS session may open the model in other units (results x1000)
    log = ROOT / "model" / f"{v}_recheck.log"
    with open(log, "w", encoding="utf-8") as fh:
        r = subprocess.run([sys.executable, "-u", "s05b_members.py"], cwd=Path(__file__).parent, stdout=fh,
                           stderr=subprocess.STDOUT, env={**os.environ, "VARIANT": v, "PYTHONIOENCODING": "utf-8"})
    if r.returncode:
        raise RuntimeError(f"s05b failed for {v}, see {log}")
    for f in OUT:
        shutil.copy2(ROOT / "data" / f, d / f)
    print(v, (d / "results_s05b.json").read_text().replace("\n", " "))
