"""Stage 2 check: run the Dead (self-weight) case and compare the base reaction with a hand estimate from geometry.json."""
import json
import math
from pathlib import Path

from etabs import ok
from s02_build_model import GEO, ELEV, BASE, STORIES, PLAN, EDB

GAMMA = 25.0


def poly_area(P):
    return abs(sum(P[i - 1][0] * P[i][1] - P[i][0] * P[i - 1][1] for i in range(len(P))) / 2)


def hand_estimate():
    H = ELEV[-1] - BASE
    shafts = sum(poly_area(o) for o in GEO["core_openings"])
    parts = {
        "columns": len(GEO["columns"]) * math.pi * 0.4 ** 2 * GAMMA * H,
        "core walls": sum(math.dist(w["p1"], w["p2"]) * w["t"] for w in GEO["core_walls"]) * GAMMA * H,
        "lintels": sum(math.dist(b["p1"], b["p2"]) * b["b"] * b["h"] for b in GEO["core_beams"]) * GAMMA * len(STORIES),
        "basement walls": sum(math.dist(a, b) for a, b in zip(GEO["basement_wall"]["centreline"],
                              GEO["basement_wall"]["centreline"][1:] + GEO["basement_wall"]["centreline"][:1])) * 0.30 * GAMMA * (0 - BASE),
        "raft": poly_area(GEO["basement_wall"]["outer_face"]) * 2.50 * GAMMA,
        "slabs": 0.0, "beams": 0.0,
    }
    waffle = 0.05 + 0.35 * (1 - (0.50 / 0.65) ** 2)  # m3/m2: 5 cm top + 15/65 ribs, 35 cm deep
    for s in STORIES:
        plan = GEO["plans"][PLAN.get(s, "typ")]
        t = waffle if PLAN.get(s, "typ") == "typ" else 0.20
        parts["slabs"] += (poly_area(plan["slab_outline"]) - shafts) * t * GAMMA
        parts["beams"] += sum(math.dist(b[:2], b[2:]) for b in plan["beams"]) * 0.70 * 0.40 * GAMMA * 0.5
    return parts


def main():
    from etabs import connect
    obj, m = connect()  # attach to the open model
    if "tower21" not in m.GetModelFilename(True).lower():
        raise RuntimeError("attached ETABS does not hold the Tower21 model")
    ok(m.Analyze.SetRunCaseFlag("", False, True), "flags off")
    ok(m.Analyze.SetRunCaseFlag("Dead", True, False), "Dead on")
    ok(m.Analyze.RunAnalysis(), "RunAnalysis")
    m.Results.Setup.DeselectAllCasesAndCombosForOutput()
    m.Results.Setup.SetCaseSelectedForOutput("Dead")
    fz = m.Results.BaseReact(0, [], [], [], [], [], [], [], [], [], 0, 0, 0)[6][0]
    est = hand_estimate()
    total = sum(est.values())
    print({k: round(v) for k, v in est.items()})
    print(f"hand estimate {total:,.0f} kN | ETABS Dead base reaction {fz:,.0f} kN | ratio {fz / total:.3f}")
    assert abs(fz / total - 1) < 0.05, "self-weight differs from hand estimate by more than 5 %"


if __name__ == "__main__":
    main()
