"""Mode shapes of the first three modes of each variant, drawn as the roof-plan rigid-diaphragm motion, from the
variant's saved, analysed model (model/Tower21_<variant>.EDB opened in the Tower21 ETABS session).
Writes figures/modes_<variant>.png and data/<variant>/modes_cm.csv. Usage: uv run python s09_modes.py asdrawn eco ..."""
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

from etabs import connect, ok, table
from s02_build_model import GEO, ROOT

OUTLINE = np.array(GEO["plans"]["typ"]["slab_outline"])
NAME = {"asdrawn": "Projekti origjinal", "fixed": "A – Përforcim i rëndë", "eco": "B – Bërthamë e lidhur",
        "eco_edge": "C2 – B + trarë perimetrikë", "eco_outrig": "D – B + mure lidhëse", "eco_lobe": "E – B + mure në krahë",
        "eco_flush": "C1 – B + trarë të sheshtë", "rec": "Zgjidhja e rekomanduar"}


def kind(r):
    big = max(r.UX, r.UY, r.RZ)
    return "përdredhje" if big == r.RZ else ("translacion X" if big == r.UX else "translacion Y")


def main(variants):
    _, m = connect()
    for v in variants:
        ok(m.File.OpenFile(str(ROOT / "model" / f"Tower21_{v}.EDB")), f"open {v}")
        md = table(m, "Modal Participating Mass Ratios", cases=["Modal"]).head(3)
        cm = table(m, "Diaphragm Center Of Mass Displacements", cases=["Modal"])
        cm = cm[cm.Story == "K21"]
        cm.to_csv(ROOT / "data" / v / "modes_cm.csv", index=False)
        fig, ax = plt.subplots(1, 3, figsize=(12.5, 4.6))
        # the table rounds modal displacements to ~1 significant digit: read the CM point through the API instead
        pt = str(cm.Point.iloc[0])
        m.Results.Setup.DeselectAllCasesAndCombosForOutput()
        m.Results.Setup.SetCaseSelectedForOutput("Modal")
        m.Results.Setup.SetOptionModeShape(1, 3, False)   # default output is mode 1 only
        ms = None
        for item in (0, 1):
            ms = m.Results.ModeShape(pt, item, 0, *[[] for _ in range(11)])
            if ms[-1] == 0 and ms[0] > 0:
                break
        shape = {int(n): (u1, u2, r3) for n, u1, u2, r3 in zip(ms[5], ms[6], ms[7], ms[11])}
        for i, (_, r) in enumerate(md.iterrows()):
            row = cm[cm.StepNumber == r.Mode].iloc[0]
            x0, y0 = float(row.X), float(row.Y)
            ux, uy, rz = shape[int(r.Mode)]
            dx = ux - rz * (OUTLINE[:, 1] - y0)
            dy = uy + rz * (OUTLINE[:, 0] - x0)
            sc = 6.0 / max(np.hypot(dx, dy).max(), 1e-12)
            a = ax[i]
            a.fill(OUTLINE[:, 0], OUTLINE[:, 1], fc="#eeeeee", ec="#999", lw=0.8)
            a.fill(OUTLINE[:, 0] + sc * dx, OUTLINE[:, 1] + sc * dy, fc="none", ec="#c0392b", lw=1.6)
            step = max(len(OUTLINE) // 24, 1)
            for (x, y), ddx, ddy in list(zip(OUTLINE, dx, dy))[::step]:
                a.annotate("", (x + sc * ddx, y + sc * ddy), (x, y), arrowprops=dict(arrowstyle="->", color="#c0392b", lw=0.6))
            a.plot(x0, y0, "k+", ms=8)
            a.set_aspect("equal"), a.axis("off")
            a.set_title(f"Forma {int(r.Mode)}: T = {r.Period:.2f} s – {kind(r)}\n"
                        f"masë UX {r.UX:.0%}, UY {r.UY:.0%}, RZ {r.RZ:.0%}", fontsize=9)
        fig.suptitle(f"{NAME.get(v, v)}: tre format e para të lëkundjes (pamje e tarracës, e zmadhuar)", fontsize=10)
        plt.tight_layout()
        fig.savefig(ROOT / "figures" / f"modes_{v}.png", dpi=160)
        plt.close(fig)
        print(v, md[["Mode", "Period", "UX", "UY", "RZ"]].round(3).to_dict("records"))


if __name__ == "__main__":
    main(sys.argv[1:])
