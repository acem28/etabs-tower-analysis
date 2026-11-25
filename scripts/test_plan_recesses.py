"""Check of the plan-compactness rule in s04 (EN 1998-1 §4.2.3.2(4)). Usage: uv run python test_plan_recesses.py"""
from s04_seismic import plan_recesses, GEO

assert plan_recesses([(0, 0), (2, 0), (2, 2), (0, 2)]) == []                    # square: no recess
r = plan_recesses([(0, 0), (2, 0), (2, 1), (1, 1), (1, 2), (0, 2)])            # L: notch triangle 0.5 / floor 3
assert len(r) == 1 and abs(r[0] - 0.5 / 3) < 1e-9, r
tower21 = sorted(plan_recesses(GEO["plans"]["typ"]["slab_outline"]), reverse=True)
assert abs(tower21[0] - 0.121) < 0.002 and max(tower21[1:]) < 0.05, tower21     # shapely gave 12.1 / 4.1 / 4.0 %
print("ok", [round(x, 3) for x in tower21])
