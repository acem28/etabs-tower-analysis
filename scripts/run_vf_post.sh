#!/usr/bin/env bash
# After run_vf_final.sh: the last ETABS step (backstay upper bound), exports, quantities, 3D, drawings, IFC,
# report and the "ACE design" folder for the final design VF (vf_bb100). Logs in ../model/vf_post_*.log
cd "$(dirname "$0")"
export PYTHONIOENCODING=utf-8 VARIANT=vf_bb100
L=../model/vf_post
uv run python -u s05e_backstay_raft.py vfb_bk > ${L}_s05e_bk.log 2>&1 || echo "FAIL s05e vfb_bk"
uv run python -u t12_etabs_export.py > ${L}_t12.log 2>&1 || echo "FAIL t12"
cp ../data/results_s05d.json ../data/vf_bb100/results_s05d.json && git -C .. checkout -- data/results_s05d.json
uv run python -u s07_quantities.py vf_bb100 > ${L}_s07.log 2>&1 || echo "FAIL s07"
uv run python -u s11_html3d.py vf_bb100 > ${L}_s11.log 2>&1 || echo "FAIL s11"
uv run python -u t09_drawings.py > ${L}_t09.log 2>&1 || echo "FAIL t09"
uv run python -u t11_rebar_dwg.py > ${L}_t11.log 2>&1 || echo "FAIL t11"
uv run python -u t10_ifc.py > ${L}_t10.log 2>&1 || echo "FAIL t10"
uv run python -u t13_package.py > ${L}_t13a.log 2>&1 || echo "FAIL t13"
uv run python -u s14_report_VF.py > ${L}_s14.log 2>&1 || echo "FAIL s14"
uv run python -u t13_package.py > ${L}_t13.log 2>&1 || echo "FAIL t13 (2)"
echo "post done $(date +%H:%M)"
