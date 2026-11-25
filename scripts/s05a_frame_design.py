"""Stage 5a: ETABS concrete frame design to EN 1992-1-1 (CEN default), DCM framing, on the analysed model.
Columns D80 and beams/lintels are designed (required steel), then compared with the reinforcement in the notes:
columns 20Ø32 + spiral Ø12/10. Writes data/results_s05a.json. Run after make_model + s03b (analysis)."""
import json
import math

from etabs import connect, ok, table
from s02_build_model import ROOT, EDB, LINTEL_SECTIONS, COL_SECTIONS

DESIGN_COMBOS = (["ULS1"] + [f"ULS{k}-{w}" for k in (2, 3, 4) for w in ("WX+", "WX-", "WY+", "WY-")]
                 + ["SEIS-X", "SEIS-Y"])
AS_COL_PROV = 20 * math.pi * 0.032 ** 2 / 4 * 1e4  # cm2, 20Ø32 from the notes


def main():
    obj, m = connect()  # window stays visible: results of an analysis run while hidden were lost on Unhide
    try:
        ok(m.SetModelIsLocked(False), "unlock")
        bars = list(m.PropRebar.GetNameList(0, [])[1])
        print("rebar sizes:", bars)
        b32, b12 = ("32" if "32" in bars else "32d"), ("12" if "12" in bars else "12d")
        # circular column, spiral, clear cover 35 mm to the spiral (XC1, S4, cmin,b of Ø32 governs), 20 bars, design mode
        for name in COL_SECTIONS:  # bar count only sets the layout; design mode returns the required area
            nbar = {80: 20, 90: 24, 100: 28, 110: 32, 120: 36}[int(name[3:].rstrip("MH"))]
            ok(m.PropFrame.SetRebarColumn(name, "B500C", "B500C", 2, 2, 0.035, nbar, 0, 0, b32, b12, 0.10, 0, 0, True),
               f"column rebar {name}")
        have = set(m.PropFrame.GetNameList(0, [])[1])
        for s in [x for x in ("T-70x40", "T-100x40", "T-EDGE", "T-FLUSH", "T-BELT", "TR-80x150", *LINTEL_SECTIONS)
                  if x in have]:  # cover 30+10+10 mm; pa: belts and transfer beams too
            ok(m.PropFrame.SetRebarBeam(s, "B500C", "B500C", 0.05, 0.05, 0, 0, 0, 0), f"beam rebar {s}")
        ok(m.DesignConcrete.SetCode("Eurocode 2-2004"), "code")  # before the run: SetCode clears analysis results
        ok(m.Analyze.SetRunCaseFlag("", True, True), "all cases on")
        ok(m.Analyze.RunAnalysis(), "analysis")
        ec2 = m.DesignConcrete.Eurocode_2_2004
        # CEN default; nominal curvature 2nd order; reliability class 2; torsion not designed: in flush beams it is
        # compatibility torsion (EN 1992-1-1 6.3.1(2)), covered by minimum closed stirrups (9.2.3)
        for item, val in ((1, 1), (3, 2), (17, 2), (19, 0)):
            ok(ec2.SetPreference(item, val), f"pref {item}")
        groups = set(m.GroupDef.GetNameList(0, [])[1])
        for grp in [g_ for g_ in ("COLUMNS", "BEAMS", "LINTELS", "EXTRA", "TRANSFER") if g_ in groups]:
            ok(ec2.SetOverwrite(grp, 1, 2, 1), f"DCM {grp}")  # framing type = DC Medium, on the group
        for c in m.RespCombo.GetNameList(0, [])[1]:  # only our EN 1990 combos, no auto-generated ones
            m.DesignConcrete.SetComboStrength(c, c in DESIGN_COMBOS)
        ok(m.DesignConcrete.StartDesign(), "design")
        ok(m.File.Save(), "save")  # plain Save: Save(path) acts as Save As and drops the analysis results
        col = table(m, "Concrete Column Design Summary - Eurocode 2-2004")
        beam = table(m, "Concrete Beam Design Summary - Eurocode 2-2004")
    finally:
        pass
    col.to_csv(ROOT / "data" / "design_columns.csv", index=False)
    beam.to_csv(ROOT / "data" / "design_beams.csv", index=False)
    print(col.columns.tolist())
    print(beam.columns.tolist())
    print(col.head(3).to_string())
    print(beam.head(3).to_string())


if __name__ == "__main__":
    main()
