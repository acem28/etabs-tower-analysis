#!/usr/bin/env bash
# Full pipeline for one variant: run_all.sh <variant> <q> <amp>. Logs in ../model/<variant>_*.log
set -e
cd "$(dirname "$0")"
export VARIANT=$1 PYTHONIOENCODING=utf-8
Q=$2
AMP=$3
L=../model/${VARIANT}
uv run python -u make_model.py "$Q" "$AMP" > "${L}_make.log" 2>&1
uv run python -u s03b_check.py > "${L}_s03b.log" 2>&1
uv run python -u s04_seismic.py "$Q" "$AMP" > "${L}_s04.log" 2>&1
uv run python -u s05a_frame_design.py > "${L}_s05a.log" 2>&1
uv run python -u s05b_members.py > "${L}_s05b.log" 2>&1
uv run python -u s05c_foundation_slabs.py > "${L}_s05c.log" 2>&1
uv run python -u s02c_view3d.py > "${L}_view.log" 2>&1
uv run python snapshot.py
echo "variant ${VARIANT} done"
