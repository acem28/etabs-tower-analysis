"""One A3 board for the architect: what the final scheme A (paf4) changes in the architecture, where, and how much.
Plans (typical floor, ground floor, basement -1) with numbered call-outs, four small section details and a table.
Run: uv run python z14_changes_board.py -> figures/arch/ndryshimet_ark.png + "PA design/08_Figura/Ndryshimet_ne_arkitekture.pdf"
"""
import json

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402

import z01_board as B  # noqa: E402
from z01_board import RED, GREEN, BLUE, ORANGE, PURPLE, GREY  # noqa: E402

PA = json.load(open(B.ROOT / "data" / "geometry_PA3.json"))
NEW = [c for c in PA["columns"] if c.get("from")]                 # planted columns P1-P13
SHAFT = [w for w in B.G["core_walls"] if w["t"] < 0.40]           # W10 / W11 (DWG), now partitions
CEN = np.array([6.0, 6.0])                                        # call-outs point away from the core
MID, LOW, NONE = "#e67e22", "#d4ac0d", GREEN                     # impact: medium / small / none
ROWS = [  # nr, change, where, effect on the architecture, impact colour
    (1, "Brez perimetral 100×70", "buza e soletës, katet tip", "30 cm nën soletë pranë fasadës, 1 m i gjerë", MID),
    (2, "Trarë korridori 80 cm", "korridori i bërthamës, çdo kat", "lartësia e lirë në korridor 2.60 m", LOW),
    (3, "Trarë transferues 80×150", "tavani i bodrumit −1", "2.35 m e lirë mbi parkim", LOW),
    (4, "Mure bërthame 45 cm", "vetëm kati përdhe (6.47 m)", "faqja nga holli del +5 cm", LOW),
    (5, "Kolona fasade Ø100 / Ø110", "13 pilastra bosh P1–P13", "40 cm brenda dhomës, si Ø80 e DWG", MID),
    (6, "W10, W11 jo-mbajtëse", "brenda shahtit të ashensorëve", "ndarje çeliku / murature EI 120", NONE),
    (7, "P14 mbetet dekorativ", "maja e krahut verior", "asnjë ndryshim", NONE),
]


def callout(ax, n, p, col, d=4.0, xl=None, yl=None):
    p = np.asarray(p, float)
    v = p - CEN
    q = p + v / (np.linalg.norm(v) or 1) * d
    if xl:
        q = np.clip(q, [xl[0] + 1, yl[0] + 1], [xl[1] - 1, yl[1] - 1])
    ax.plot([p[0], q[0]], [p[1], q[1]], color="k", lw=0.8, zorder=11)
    ax.plot(*p, "o", ms=4, color="k", zorder=11)
    ax.text(*q, str(n), ha="center", va="center", fontsize=11, weight="bold", color="w", zorder=12,
            bbox=dict(boxstyle="circle,pad=0.3", fc=col, ec="k", lw=0.8))


def core(ax, k01=False):
    for w in PA["core_walls"]:
        ax.plot([w["p1"][0], w["p2"][0]], [w["p1"][1], w["p2"][1]], color=RED, lw=(0.45 if k01 else 0.40) * 11,
                solid_capstyle="butt", zorder=5)
    for b in PA["core_beams"]:
        cor = b["id"] in B.CORRIDOR_BEAMS
        ax.plot([b["p1"][0], b["p2"][0]], [b["p1"][1], b["p2"][1]], color=ORANGE if cor else "0.55",
                lw=4 if cor else 2, zorder=6)


def cols(ax, planted=False):
    for c in PA["columns"]:
        new = bool(c.get("from"))
        fc = ("white" if planted else GREEN) if new else B.DRED
        ax.add_patch(plt.Circle((c["x"], c["y"]), 0.5, fc=fc, ec=GREEN if new else "k", lw=1.4 if new else 0.4,
                                zorder=7))
    p = B.P[13]
    ax.add_patch(plt.Circle(p, 0.5, fc="none", ec=GREY, lw=1.4, ls="--", zorder=7))


def plans(fig):
    xl, yl = (-20, 32), (-12, 26.5)
    ax = fig.add_axes([0.0, 0.40, 0.44, 0.52])
    B.arch(ax, 2)
    for pl in PA["band"]:
        a = np.array(pl)
        ax.plot(a[:, 0], a[:, 1], color=BLUE, lw=4, alpha=0.8, zorder=4, solid_capstyle="round")
    core(ax)
    cols(ax)
    for w in SHAFT:
        ax.plot([w["p1"][0], w["p2"][0]], [w["p1"][1], w["p2"][1]], color=GREY, lw=2.2, ls=(0, (1, 1)), zorder=8)
    B.frame(ax, "Kati tip (K02–K21)", xl, yl)
    band = np.array(PA["band"][4])
    callout(ax, 1, band[len(band) // 2], MID, xl=xl, yl=yl)
    b = next(b for b in PA["core_beams"] if b["id"] == "T-2sh")
    callout(ax, 2, np.mean([b["p1"], b["p2"]], axis=0) + [0, 0], LOW, d=9, xl=xl, yl=yl)
    callout(ax, 5, (NEW[4]["x"], NEW[4]["y"]), MID, xl=xl, yl=yl)
    callout(ax, 6, (9.8, 6.6), NONE, d=10, xl=xl, yl=yl)
    callout(ax, 7, B.P[13], NONE, xl=xl, yl=yl)

    a2 = fig.add_axes([0.44, 0.40, 0.28, 0.52])
    B.arch(a2, 3, furn=False)
    core(a2, k01=True)
    cols(a2)
    B.frame(a2, "Kati përdhe ±0.00 (K01, 6.47 m)", (-14, 26), yl)
    callout(a2, 4, (2.0, 4.7), LOW, d=7, xl=(-14, 26), yl=yl)

    xb, yb = (-22, 34), (-17, 31)
    a3 = fig.add_axes([0.72, 0.40, 0.28, 0.52])
    B.arch(a3, 4)
    for s in PA["transfer"]:
        a3.plot([s[0], s[2]], [s[1], s[3]], color=PURPLE, lw=3.2, zorder=6)
    core(a3)
    cols(a3, planted=True)
    B.frame(a3, "Bodrumi −1 (parkim)", xb, yb)
    s = min(PA["transfer"], key=lambda s: s[0] + s[2])          # a left-hand segment, label stays inside
    callout(a3, 3, ((s[0] + s[2]) / 2, (s[1] + s[3]) / 2), LOW, d=6, xl=xb, yl=yb)
    B.legend(ax, fig=fig, ncol=7, fs=8.5, y=0.385, items=[
        ("kolonë e re në pilastër", dict(marker="o", color=GREEN, ms=9)),
        ("kolonë ekzistuese", dict(marker="o", color=B.DRED, ms=8)),
        ("bërthama", dict(color=RED, lw=4)),
        ("trarë korridori 80 cm", dict(color=ORANGE, lw=4)),
        ("brez perimetral 100×70", dict(color=BLUE, lw=4)),
        ("trarë transferues", dict(color=PURPLE, lw=3)),
        ("W10/W11 ndarje · P14 dekor", dict(color=GREY, lw=2, ls=":"))])


def dim(ax, x, y0, y1, txt, side=1):
    ax.annotate("", (x, y0), (x, y1), arrowprops=dict(arrowstyle="<->", lw=0.8))
    ax.text(x + 0.12 * side, (y0 + y1) / 2, txt, fontsize=8.5, va="center", ha="left" if side > 0 else "right",
            weight="bold")


def detail(fig, box, title, n, col):
    ax = fig.add_axes(box)
    ax.set_aspect("equal")
    ax.axis("off")
    ax.set_title(f"      {title}", fontsize=9.5, weight="bold", loc="left")
    ax.text(0.03, 1.035, str(n), transform=ax.transAxes, fontsize=10, weight="bold", color="w", ha="center",
            va="center", bbox=dict(boxstyle="circle,pad=0.3", fc=col, ec="k", lw=0.8))
    return ax


def rect(ax, x0, y0, w, h, **kw):
    ax.add_patch(plt.Rectangle((x0, y0), w, h, **{"fc": "0.8", "ec": "k", "lw": 0.6, **kw}))


def details(fig):
    w, y, h = 0.118, 0.07, 0.25
    # 1: band 100x70 hung under the 40 cm slab at the facade
    ax = detail(fig, [0.005, y, w, h], "Brezi në fasadë", 1, MID)
    rect(ax, 0, -0.40, 3.2, 0.40)
    rect(ax, 0.1, -0.70, 1.0, 0.70, fc=BLUE, alpha=0.8)
    ax.plot([0, 0], [-1.8, -0.7], color="#76d7ea", lw=3)
    dim(ax, 1.35, -0.40, -0.70, "30 cm")
    ax.text(1.9, -0.2, "soleta 40", fontsize=7.5, va="center", color="0.3")
    ax.text(0.6, -0.55, "1.00", fontsize=7.5, ha="center", va="center", color="w", weight="bold")
    ax.text(1.8, -1.3, "dhoma", fontsize=8, color="0.4")
    ax.text(-0.15, -1.3, "fasada", fontsize=8, color="0.4", rotation=90, ha="right", va="center")
    ax.set_xlim(-0.6, 3.3)
    ax.set_ylim(-1.9, 0.3)
    # 2: corridor beam 80 cm between two core walls
    ax = detail(fig, [0.13, y, w, h], "Korridori i bërthamës", 2, LOW)
    rect(ax, -0.4, -3.5, 0.4, 3.1, fc=RED, alpha=0.8)
    rect(ax, 1.9, -3.5, 0.4, 3.1, fc=RED, alpha=0.8)
    rect(ax, -0.4, -0.40, 2.7, 0.40)
    rect(ax, 0, -0.80, 1.9, 0.40, fc=ORANGE)
    rect(ax, -0.4, -3.90, 2.7, 0.40)
    rect(ax, -0.4, -3.50, 2.7, 0.10, fc="0.95")
    dim(ax, 0.95, -3.40, -0.80, "2.60 m\ne lirë")
    ax.set_xlim(-0.6, 2.6)
    ax.set_ylim(-4.0, 0.3)
    # 3: transfer beam 80x150 in the ceiling of basement -1, new column on top
    ax = detail(fig, [0.255, y, w, h], "Parkimi në bodrum −1", 3, LOW)
    rect(ax, -1.2, -0.40, 4.0, 0.40)
    rect(ax, -0.4, -1.50, 0.8, 1.10, fc=PURPLE, alpha=0.85)
    rect(ax, -0.5, 0, 1.0, 1.2, fc=GREEN, alpha=0.85)
    rect(ax, -1.2, -4.25, 4.0, 0.40)
    rect(ax, 0.6, -3.85, 1.9, 1.45, fc="0.9", ec="0.5")
    ax.text(1.55, -3.1, "makina", fontsize=8, ha="center", color="0.4")
    dim(ax, -0.7, -3.85, -1.50, "2.35 m\ne lirë", side=-1)
    ax.text(0.6, 0.6, "P (e re)", fontsize=8, color=GREEN, weight="bold")
    ax.set_xlim(-2.2, 2.9)
    ax.set_ylim(-4.35, 1.4)
    # 4: K01 core wall 40 -> 45 cm, +5 cm towards the lobby (plan)
    ax = detail(fig, [0.38, y, w, h], "Muri në përdhe (plan)", 4, LOW)
    rect(ax, 0, 0, 3.0, 0.40, fc=RED, alpha=0.8)
    rect(ax, 0, -0.05, 3.0, 0.05, fc="k")
    ax.plot([0, 3.0], [0, 0], color="w", lw=0.8, ls="--")
    ax.text(1.5, 0.2, "40 cm (si DWG)", fontsize=8, ha="center", va="center", color="w", weight="bold")
    ax.annotate("+5 cm", (2.2, -0.04), (2.4, -0.7), fontsize=9, weight="bold", ha="center",
                arrowprops=dict(arrowstyle="->", lw=0.8))
    ax.text(1.0, -0.8, "holli", fontsize=8.5, color="0.4", ha="center")
    ax.text(1.0, 0.9, "shkalla / ashensori", fontsize=8, color="0.4", ha="center")
    ax.set_xlim(-0.2, 3.2)
    ax.set_ylim(-1.6, 1.6)


def table(fig):
    ax = fig.add_axes([0.51, 0.04, 0.485, 0.33])
    ax.axis("off")
    ax.set_xlim(0, 1)
    ax.set_ylim(0, 1)
    xs = [0.0, 0.035, 0.30, 0.575]
    for x, hd in zip(xs[1:], ("Ndryshimi", "Ku", "Çfarë sheh arkitekti")):
        ax.text(x, 0.97, hd, fontsize=9.5, weight="bold", va="top")
    ax.plot([0, 1], [0.91, 0.91], color="k", lw=0.8)
    yy = 0.85
    for n, what, where, eff, col in ROWS:
        ax.text(0.012, yy, str(n), fontsize=9.5, weight="bold", color="w", ha="center", va="center",
                bbox=dict(boxstyle="circle,pad=0.25", fc=col, ec="k", lw=0.6))
        for x, t in zip(xs[1:], (what, where, eff)):
            ax.text(x, yy, t, fontsize=9.2, va="center")
        yy -= 0.087
    ax.plot([0, 1], [yy + 0.04, yy + 0.04], color="0.6", lw=0.5)
    ax.text(0.0, yy - 0.02, "Ndikimi:", fontsize=8.8, weight="bold", va="center")
    for i, (c, t) in enumerate([(MID, "mesatar – duhet koordinim"), (LOW, "i vogël"), (NONE, "pa ndikim")]):
        ax.plot(0.12 + i * 0.27, yy - 0.02, "o", ms=9, color=c, mec="k", mew=0.6)
        ax.text(0.14 + i * 0.27, yy - 0.02, t, fontsize=8.8, va="center")
    ax.text(0.0, yy - 0.11, "Të fshehura, pa ndikim: breza 60×140 pas shiritave të gjelbër (katet 1, 9, 10, 16, 17, "
            "21), gjysma e jashtme e kolonave në pilastra.", fontsize=8.5, va="center", color="0.25")
    ax.text(0.0, yy - 0.18, "⚠ Parkimi: vizatimi aktual përplaset edhe me kolonat e DWG origjinal – arkitekti ta "
            "rishikojë.", fontsize=8.5, va="center", color="#922b21", weight="bold")


def main():
    assert len(NEW) == 13 and {w["id"] for w in SHAFT} == {"W10", "W11"}
    assert not {"W10", "W11"} & {w["id"] for w in PA["core_walls"]}
    fig = plt.figure(figsize=(16.54, 11.69))
    fig.text(0.015, 0.985, "TOWER 21 – Çfarë ndryshon në arkitekturë (Skema A)", fontsize=18, weight="bold",
             va="top")
    fig.text(0.015, 0.952, "7 ndryshime të vogla. Muret, dritaret, dyert dhe hapësirat mbeten si në projekt. "
             "Numrat në plan = numrat në tabelë.", fontsize=11, va="top", color="0.25")
    plans(fig)
    details(fig)
    table(fig)
    fig.text(0.015, 0.008, "Studim projektimi – rishikohet dhe nënshkruhet nga inxhinier i licencuar para ndërtimit.",
             fontsize=7.5, color="0.4")
    out = B.FIG / "ndryshimet_ark.png"
    fig.savefig(out, dpi=110)
    pa = B.ROOT.parent / "PA design" / "08_Figura"
    pa.mkdir(parents=True, exist_ok=True)
    fig.savefig(pa / "Ndryshimet_ne_arkitekture.pdf")
    fig.savefig(pa / "Ndryshimet_ne_arkitekture.png", dpi=110)
    print(out, pa / "Ndryshimet_ne_arkitekture.pdf")


if __name__ == "__main__":
    main()
