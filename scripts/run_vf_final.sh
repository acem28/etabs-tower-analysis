#!/usr/bin/env bash
# Final verification queue for design VF (vf_bb100): sensitivity set + backstay/raft + detailing + fire + modes
cd "$(dirname "$0")"
export PYTHONIOENCODING=utf-8
for v in vfb_rd vfb_c15 vfb_w35 vfb_ks05 vfb_ks2 vfb_bk; do
  bash run_all.sh $v 2.64 1.17 || echo "FAIL run_all $v"
  VARIANT=$v uv run python -u s04b_torsion.py $v > ../model/${v}_tors.log 2>&1 || echo "FAIL tors $v"
  echo "done $v $(date +%H:%M)"
done
VARIANT=vf_bb100 uv run python -u s05e_backstay_raft.py vf_bb100 vfb_rd > ../model/vf_bb100_s05e.log 2>&1 || echo "FAIL s05e"
VARIANT=vf_bb100 uv run python -u s05f_boundary.py vf_bb100 > ../model/vf_bb100_s05f.log 2>&1 || echo "FAIL s05f"
VARIANT=vf_bb100 uv run python -u s05d_fire_ties_anchor.py vf_bb100 > ../model/vf_bb100_s05d.log 2>&1 || echo "FAIL s05d"
VARIANT=vf_bb100 uv run python -u s09_modes.py vf_bb100 > ../model/vf_bb100_s09.log 2>&1 || echo "FAIL s09"
echo "queue done $(date +%H:%M)"
