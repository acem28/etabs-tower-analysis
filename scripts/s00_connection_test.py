"""Stage 0 check: start ETABS, make a 1-storey test frame, save, run, read a result, close."""
from pathlib import Path
from etabs import connect, ok, KN_M_C

out = Path(__file__).resolve().parents[1] / "model" / "_connection_test" / "test.edb"
out.parent.mkdir(parents=True, exist_ok=True)

obj, m = connect(start=True)
try:
    ok(m.InitializeNewModel(KN_M_C), "InitializeNewModel")
    ok(m.File.NewGridOnly(1, 3.0, 3.0, 2, 2, 5.0, 5.0), "NewGridOnly")
    name = ok(m.FrameObj.AddByCoord(0, 0, 0, 0, 0, 3, "", "Default", "", "Global"), "AddByCoord")[0]
    ok(m.PointObj.SetRestraint(m.FrameObj.GetPoints(name, "", "")[0], [True] * 6), "SetRestraint")
    ok(m.File.Save(str(out)), "Save")
    ok(m.Analyze.RunAnalysis(), "RunAnalysis")
    m.Results.Setup.DeselectAllCasesAndCombosForOutput()
    m.Results.Setup.SetCaseSelectedForOutput("Dead")
    r = m.Results.BaseReact(0, [], [], [], [], [], [], [], [], [], 0, 0, 0)
    fz = r[6][0]
    ver = m.GetVersion("", 0)
    print(f"ETABS {ver[0]} OK | column {name} | base reaction Fz (Dead) = {fz:.3f} kN")
    assert fz > 0, "self-weight reaction must be positive"
finally:
    obj.ApplicationExit(False)
