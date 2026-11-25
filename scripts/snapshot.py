"""Copy the current run's results into data/<VARIANT>/ (the reports read from there). Run after the pipeline:
make_model -> s03b_check -> s04_seismic -> s05a_frame_design -> s05b_members -> s05c_foundation_slabs."""
import shutil

from s02_build_model import ROOT, VARIANT

FILES = ["results_s03.json", "results_s04.json", "results_s05b.json", "results_s05c.json", "design_columns.csv",
         "design_beams.csv", "check_columns.csv", "check_walls.csv", "check_wall_shear.csv", "check_coupling.csv",
         "check_beams.csv"] + (["check_band.csv"] if (ROOT / "data" / "check_band.csv").exists() else [])

dst = ROOT / "data" / VARIANT
dst.mkdir(exist_ok=True)
for f in FILES:
    shutil.copy2(ROOT / "data" / f, dst / f)
print("copied", len(FILES), "files to", dst)
