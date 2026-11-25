#!/usr/bin/env bash
# Scheme A (pa ndërhyrje) after the design loop: sensitivity set, backstay/raft, wall ends, fire, modes, exports,
# quantities, 3D, drawings, IFC, report and the "PA design" folder. Usage: bash run_pa_final.sh <final variant>
# Logs in ../model/<v>_*.log
cd "$(dirname "$0")"
export PYTHONIOENCODING=utf-8
V=${1:-paf4}
[ -f ../model/skip_final_$V ] && { echo "skip final chain for $V"; exit 0; }
for s in c15 ks05 ks2 rd bk; do
  bash run_all.sh ${V}_$s 2.64 1.17 || echo "FAIL run_all ${V}_$s"
  [ "$s" != bk ] && { VARIANT=${V}_$s uv run python -u s04b_torsion.py ${V}_$s > ../model/${V}_${s}_tors.log 2>&1 || echo "FAIL tors ${V}_$s"; }
  echo "done ${V}_$s $(date +%H:%M)"
done
export VARIANT=$V
L=../model/${V}_post
uv run python -u s05e_backstay_raft.py $V ${V}_rd > ${L}_s05e.log 2>&1 || echo "FAIL s05e"
uv run python -u s05e_backstay_raft.py ${V}_bk > ${L}_s05e_bk.log 2>&1 || echo "FAIL s05e bk"
uv run python -u s05f_boundary.py $V > ${L}_s05f.log 2>&1 || echo "FAIL s05f"
uv run python -u s05d_fire_ties_anchor.py $V > ${L}_s05d.log 2>&1 || echo "FAIL s05d"
cp ../data/results_s05d.json ../data/$V/results_s05d.json && git -C .. checkout -- data/results_s05d.json
uv run python -u s09_modes.py $V > ${L}_s09.log 2>&1 || echo "FAIL s09"
uv run python -u t12_etabs_export.py > ${L}_t12.log 2>&1 || echo "FAIL t12"
uv run python -u s07_quantities.py asdrawn $V > ${L}_s07.log 2>&1 || echo "FAIL s07"
uv run python -u s11_html3d.py $V > ${L}_s11.log 2>&1 || echo "FAIL s11"
uv run python -u z09_drawings_PA.py > ${L}_z09.log 2>&1 || echo "FAIL z09"
uv run python -u z11_rebar_PA.py > ${L}_z11.log 2>&1 || echo "FAIL z11"
uv run python -u z10_ifc_PA.py > ${L}_z10.log 2>&1 || echo "FAIL z10"
uv run python -u z13_package_PA.py > ${L}_z13a.log 2>&1 || echo "FAIL z13"
uv run python -u s15_report_PA.py > ${L}_s15.log 2>&1 || echo "FAIL s15"
uv run python -u z13_package_PA.py > ${L}_z13.log 2>&1 || echo "FAIL z13 (2)"
echo "post done $(date +%H:%M)"
