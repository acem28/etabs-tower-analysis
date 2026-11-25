"""Stage 3 check: run all cases, compare base reactions of every load pattern with hand totals,
and save modal / response-spectrum results to data/results_s03.json for Stage 4."""
import json
import math
import sys
from pathlib import Path

from etabs import connect, ok
from s02_build_model import GEO
from s03_loads import FLOOR, FACADE, RAFT_UNDERSIDE
from actions import water_pressure

ROOT = Path(__file__).resolve().parents[1]


def area(P):
    return abs(sum(P[i - 1][0] * P[i][1] - P[i][0] * P[i - 1][1] for i in range(len(P))) / 2)


def expected():
    shafts = sum(area(o) for o in GEO["core_openings"])
    a_bas = area(GEO["plans"]["basement"]["slab_outline"]) - shafts
    a_tow = area(GEO["plans"]["typ"]["slab_outline"]) - shafts
    n = {"basement": (3, a_bas), "ground": (1, a_bas), "residential": (20, a_tow), "roof": (1, a_tow)}
    exp = {}
    for kind, (count, a) in n.items():
        for pat, v in FLOOR[kind].items():
            exp[pat] = exp.get(pat, 0) + count * a * v
    edge = GEO["plans"]["typ"]["slab_outline"]
    exp["Gf"] = FACADE * 22 * sum(math.dist(a, b) for a, b in zip(edge, edge[1:] + edge[:1]))
    exp["HW"] = -water_pressure(RAFT_UNDERSIDE) * area(GEO["basement_wall"]["outer_face"])  # uplift (upward)
    return exp


def base_react(m, case):
    m.Results.Setup.DeselectAllCasesAndCombosForOutput()
    m.Results.Setup.SetCaseSelectedForOutput(case)
    r = m.Results.BaseReact(0, [], [], [], [], [], [], [], [], [], 0, 0, 0)
    return r[4][0], r[5][0], r[6][0]


def main():
    _, m = connect()
    if "--no-run" not in sys.argv:
        ok(m.Analyze.SetRunCaseFlag("", True, True), "all cases on")
        ok(m.Analyze.RunAnalysis(), "RunAnalysis")

    exp = expected()
    rows = []
    for case in ["G", "Gs", "Gm", "GR", "Gf", "Q", "QC", "QF", "QH", "S", "HE", "HW", "WX", "WY"]:
        fx, fy, fz = base_react(m, case)
        rows.append((case, fx, fy, fz, exp.get(case)))
        e = exp.get(case)
        flag = "" if e is None else f"  expected Fz {e:>12,.0f}  ratio {fz / e:.3f}"
        print(f"{case:3s} Fx {fx:>10,.0f}  Fy {fy:>10,.0f}  Fz {fz:>12,.0f}{flag}")
        if e:
            assert abs(fz / e - 1) < 0.03, f"{case}: base reaction differs from hand total"

    # modal results
    m.Results.Setup.DeselectAllCasesAndCombosForOutput()
    m.Results.Setup.SetCaseSelectedForOutput("Modal")
    p = m.Results.ModalParticipatingMassRatios(0, *[[] for _ in range(16)])
    modes = [{"mode": i + 1, "T": p[4][i], "UX": p[5][i], "UY": p[6][i], "RZ": p[13][i],
              "sumUX": p[8][i], "sumUY": p[9][i], "sumRZ": p[16][i]} for i in range(p[0])]
    for md in modes[:8]:
        print(f"mode {md['mode']:2d} T={md['T']:.3f}s  UX {md['UX']:.3f}  UY {md['UY']:.3f}  RZ {md['RZ']:.3f}")
    print(f"cumulative after {len(modes)} modes: UX {modes[-1]['sumUX']:.3f}  UY {modes[-1]['sumUY']:.3f}  RZ {modes[-1]['sumRZ']:.3f}")
    ex, ey = base_react(m, "Ex"), base_react(m, "Ey")
    print(f"RS base shear (all levels, incl. basement springs): Ex {ex[0]:,.0f} kN  Ey {ey[1]:,.0f} kN")
    out = {"reactions": rows, "modes": modes, "rs_base": {"Ex": ex, "Ey": ey}}
    (ROOT / "data" / "results_s03.json").write_text(json.dumps(out, indent=1))


if __name__ == "__main__":
    main()
