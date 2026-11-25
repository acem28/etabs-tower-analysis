"""Scheme A: transfer beams at ±0.00 under the 14 planted facade columns (P1-P14). The basement is a rigid box, so
±0.00 is the base of the superstructure and the transfer beams are designed like foundation elements, by capacity
design (EN 1998-1 §4.4.2.6(2), §5.8.1): E_Fd = E_F,G + gamma_Rd * Omega * E_F,E with gamma_Rd = 1.0 (q <= 3) and
Omega = q (upper bound of Rd/Ed of the planted column), so the beam stays elastic. Also EN 1990 ULS (ENV-ULS).
Section 80 x 150 (C35/45, B500C), d = 1.42 m: flexural steel, shear links (theta 45°), VRd,max.
Reads the open ETABS model (VARIANT) -> data/<v>/check_transfer.csv. Usage: VARIANT=paf uv run python z03_transfer.py
Self-check: --test"""
import json
import math
import os
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
B, H, D = 0.80, 1.50, 1.42
FCD, FYD = 35e3 / 1.5, 500e3 / 1.15
NU1 = 0.6 * (1 - 35 / 250)


def design(m_ed, v_ed):
    """As (cm2) for m_ed (kNm), links Asw/s (cm2/m) for v_ed (kN), VRd,max (kN) with cot(theta) = 1."""
    z = 0.9 * D
    as_req = m_ed / (z * FYD) * 1e4
    asw = v_ed / (z * FYD) * 1e4
    vrd_max = B * z * NU1 * FCD / 2
    return as_req, asw, vrd_max


def capacity(qp, seis, omega):
    """|qp| + omega * the largest seismic increment over qp (same station)."""
    return abs(qp) + omega * max(abs(s_ - qp) for s_ in seis)


def test():
    as_req, asw, vrd = design(10000.0, 4000.0)
    assert abs(as_req - 10000 / (0.9 * 1.42 * FYD) * 1e4) < 1e-6 and vrd > 4000
    assert capacity(100.0, [150.0, 40.0], 2.0) == 100 + 2 * 60
    print("z03 self-check passed")


def main():
    from etabs import connect, table
    v = os.environ["VARIANT"]
    q = json.loads((ROOT / "data" / v / "results_s04.json").read_text())["q"]
    omega = q                                     # gamma_Rd = 1.0 for q <= 3 (§4.4.2.6(2))
    _, m = connect()
    f = table(m, "Element Forces - Beams", combos=["SEIS-X", "SEIS-Y", "ENV-ULS", "SLS-QP"], group="TRANSFER")
    rows = []
    for (story, beam), g in f.groupby(["Story", "Beam"]):
        best = None
        for st, gs in g.groupby(g.Station.round(3)):
            qp = gs[gs.OutputCase == "SLS-QP"]
            if qp.empty:
                continue
            mq, vq = float(qp.M3.iloc[0]), float(qp.V2.iloc[0])
            se = gs[gs.OutputCase.isin(["SEIS-X", "SEIS-Y"])]
            ul = gs[gs.OutputCase == "ENV-ULS"]
            m_cd = max(capacity(mq, se.M3, omega), ul.M3.abs().max())
            v_cd = max(capacity(vq, se.V2, omega), ul.V2.abs().max())
            best = (m_cd, v_cd) if best is None else (max(best[0], m_cd), max(best[1], v_cd))
        as_req, asw, vrd = design(*best)
        rows.append({"story": story, "beam": beam, "M_cd": best[0], "V_cd": best[1], "As_req": as_req,
                     "As_max": 0.04 * B * D * 1e4, "Asw_req": asw, "VRd_max": vrd,
                     "ok": bool(as_req <= 0.04 * B * D * 1e4 and best[1] <= vrd)})
    out = pd.DataFrame(rows)
    out.to_csv(ROOT / "data" / v / "check_transfer.csv", index=False)
    print(out.round(1).to_string(index=False))
    print(f"q = {q}, Omega = {omega}; all ok: {bool(out.ok.all())}; max As {out.As_req.max():.0f} cm2 "
          f"(= {math.ceil(out.As_req.max() / 8.04)} Ø32), max V/VRd,max {(out.V_cd / out.VRd_max).max():.2f}")


if __name__ == "__main__":
    test() if "--test" in sys.argv else main()
