"""Scheme boards for approval (Albanian, A3 landscape PDF + PNG per page): the structure that fits the architecture
without changing it. Inputs: data/arch/arch_items.pkl (z00_arch.py) and data/geometry.json (DWG structure).
Run: uv run python z01_board.py  -> report/Skemat_pa_nderhyrje_TOWER21.pdf, figures/arch/board_<n>.png
Self-check at the end: every new column sits in an architectural pilaster on the ground floor and on both typical
floors, and lands on a parking stall in the basement (so it is planted on a transfer beam at +-0.00)."""
import json
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.backends.backend_pdf import PdfPages  # noqa: E402
from matplotlib.lines import Line2D  # noqa: E402

import z00_arch as A  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
G = json.load(open(ROOT / "data" / "geometry.json"))
ITEMS = A.load()
OUT, FIG = ROOT / "report", ROOT / "figures" / "arch"
RED, DRED, GREEN, BLUE, ORANGE, PURPLE, GREY = "#c0392b", "#7b241c", "#1e8449", "#1f5fa8", "#e67e22", "#7d3c98", "#7f8c8d"
# empty facade pilasters (architectural column symbol, no structural column), model metres; P15/P16 exist on the
# typical floors only (not on the ground floor), so they stay decorative
P = [(9.35, 23.90), (15.18, 17.87), (18.11, 10.70), (25.50, 7.53), (29.89, 0.39), (26.81, -7.41), (18.56, -9.58),
     (12.08, -4.63), (-12.63, -8.58), (-17.45, -1.73), (-14.73, 6.20), (-7.21, 9.54), (-3.21, 15.77), (1.11, 22.96)]
P_TYP_ONLY = [(1.69, -3.05), (-4.25, -8.72)]
OUTLINE = np.array(G["plans"]["typ"]["slab_outline"])
COLS = {c["id"]: np.array([c["x"], c["y"]]) for c in G["columns"]}
# corridor openings crossed by coupling beams (from the DWG core beams that span a corridor, not a door in a wall)
CORRIDOR_BEAMS = {"T-ash3a", "T-ash3b", "T-sh2c", "T-sh2d", "T-2sh"}


def outline_index(p):
    return int(np.argmin(np.linalg.norm(OUTLINE - np.asarray(p), axis=1)))


def dist_outline(p):
    return float(np.min(np.linalg.norm(OUTLINE - np.asarray(p), axis=1)))


FACADE = sorted([k for k, p in COLS.items() if dist_outline(p) < 0.8], key=lambda k: outline_index(COLS[k]))
INTERIOR = [k for k in COLS if k not in FACADE]


def ring_neighbours(p):
    """The existing facade columns before and after p along the slab edge (transfer beam supports)."""
    i = outline_index(p)
    idx = [(outline_index(COLS[k]), k) for k in FACADE]
    n = len(OUTLINE)
    prev = min(idx, key=lambda t: (i - t[0]) % n)[1]
    nxt = min(idx, key=lambda t: (t[0] - i) % n)[1]
    return prev, nxt


# ---------------------------------------------------------------- drawing helpers
def arch(ax, k, furn=True, lw=0.6):
    for kind, pts in ITEMS[k]:
        if kind in ("wall", "glass", "stair") or (furn and kind in ("furn", "door", "car")) or kind.startswith("col"):
            c = {"wall": "0.35", "glass": "#76d7ea", "stair": "0.7", "furn": "0.85", "door": "0.8", "car": "0.85"}
            xs, ys = zip(*pts)
            ax.plot(xs, ys, color=c.get(kind, "0.55"), lw=lw if kind == "wall" else 0.35, zorder=1)


def frame(ax, title, xl=(-20, 32), yl=(-12, 26.5)):
    ax.set_aspect("equal")
    ax.set_xlim(*xl)
    ax.set_ylim(*yl)
    ax.axis("off")
    ax.set_title(title, fontsize=11, weight="bold", loc="left")


def core(ax, deep=True):
    for w in G["core_walls"]:
        ax.plot([w["p1"][0], w["p2"][0]], [w["p1"][1], w["p2"][1]], color=RED, lw=w["t"] * 11, solid_capstyle="butt",
                zorder=5)
    for b in G["core_beams"]:
        ls = (0, (2, 1)) if b["id"] in CORRIDOR_BEAMS else "-"
        ax.plot([b["p1"][0], b["p2"][0]], [b["p1"][1], b["p2"][1]], color=ORANGE if deep else "0.5", lw=3.2, ls=ls,
                zorder=6)


def columns(ax, new=True, planted=False, labels=True):
    for k, p in COLS.items():
        ax.add_patch(plt.Circle(p, 0.42, fc=DRED, ec="k", lw=0.4, zorder=7))
        if labels:
            ax.text(p[0], p[1] - 0.95, k, fontsize=5.5, ha="center", color=DRED, zorder=8)
    if new:
        for i, p in enumerate(P):
            ax.add_patch(plt.Circle(p, 0.42, fc="white" if planted else GREEN, ec=GREEN, lw=1.6, zorder=7))
            if labels:
                ax.text(p[0], p[1] + 0.65, f"P{i + 1}", fontsize=6.5, ha="center", color=GREEN, weight="bold", zorder=8)


def ring(ax, color=BLUE, lw=3.0):
    o = np.vstack([OUTLINE, OUTLINE[:1]])
    ax.plot(o[:, 0], o[:, 1], color=color, lw=lw, alpha=0.75, zorder=4, solid_capstyle="round")


def flush_beams(ax, plan="typ"):
    for b in G["plans"][plan]["beams_raw"]:
        ax.plot([b[0], b[2]], [b[1], b[3]], color="#5dade2", lw=1.6, alpha=0.6, zorder=3)


def transfer(ax):
    for p in P:
        for k in ring_neighbours(p):
            q = COLS[k]
            ax.plot([p[0], q[0]], [p[1], q[1]], color=PURPLE, lw=3.2, alpha=0.85, zorder=6)


def legend(ax, items, loc="lower left", fs=8, fig=None, ncol=1, y=0.035):
    hs = []
    for lab, kw in items:
        if kw.get("marker"):
            hs.append(Line2D([], [], label=lab, **{"ls": "none", **kw}))
        else:
            hs.append(Line2D([], [], label=lab, **kw))
    if fig is not None:
        fig.legend(handles=hs, loc="lower center", bbox_to_anchor=(0.5, y), ncol=ncol, fontsize=fs, frameon=False)
    else:
        ax.legend(handles=hs, loc=loc, fontsize=fs, frameon=True, framealpha=0.95)


def textbox(ax, lines, x=0.0, y=1.0, fs=10, title=None, color="k"):
    ax.axis("off")
    dy = fs * 1.6 / 72 / (ax.get_position().height * ax.figure.get_figheight())
    yy = y
    if title:
        ax.text(x, yy, title, fontsize=fs + 3, weight="bold", va="top", transform=ax.transAxes, color=color)
        yy -= 0.07
    for ln in lines:
        bold = ln.startswith("**")
        ln = ln.strip("*")
        ax.text(x, yy, ln, fontsize=fs, va="top", transform=ax.transAxes, weight="bold" if bold else "normal")
        yy -= dy * (1 + ln.count("\n"))


def page(n, title, sub=None):
    fig = plt.figure(figsize=(16.54, 11.69))
    fig.text(0.02, 0.975, title, fontsize=17, weight="bold", va="top")
    if sub:
        fig.text(0.02, 0.94, sub, fontsize=10.5, va="top", color="0.25")
    fig.text(0.02, 0.012, "TOWER 21  |  Skemat e strukturës pa ndërhyrje në arkitekturë  |  studim për aprovim, "
             "jo për ndërtim: llogaritja ETABS vjen pas aprovimit; projekti final rishikohet dhe nënshkruhet nga "
             "inxhinier i licencuar", fontsize=7.5, color="0.4")
    fig.text(0.985, 0.012, f"{n}", fontsize=9, ha="right", color="0.4")
    return fig


# ---------------------------------------------------------------- pages
def p1():
    fig = page(1, "1. Çfarë kemi: arkitektura + struktura e DWG-së",
               "Kati tip +6.475: arkitektura (gri) e mbivendosur me strukturën e vizatuar (kuq = bërthama dhe kolonat, "
               "blu = trarët e sheshtë në soletë)")
    ax = fig.add_axes([0.01, 0.1, 0.6, 0.8])
    arch(ax, 2)
    flush_beams(ax)
    core(ax, deep=False)
    columns(ax, new=False)
    frame(ax, "")
    legend(ax, fig=fig, ncol=4, items=[("bërthama (4 kuti, mure 40 cm)", dict(color=RED, lw=4)), ("trarë 40×40 midis kutive", dict(color="0.5", lw=3)),
                ("kolonë Ø80 (31 copë)", dict(marker="o", color=DRED, ms=8)), ("trarë të sheshtë 70×40", dict(color="#5dade2", lw=2))])
    t = fig.add_axes([0.63, 0.1, 0.35, 0.78])
    textbox(t, [
        "**Pse nuk mjafton struktura e vizatuar (analiza e mëparshme):",
        "• ndërtesa rrotullohet para se të lëkundet: r/ls = 0.86 / 0.74 < 1",
        "  → EC8 jep q = 1.6 (forca sizmike shumë të mëdha)",
        "• kolonat Ø80 të mbingarkuara: νd deri 0.98 (kufiri 0.65)",
        "• muret e bërthamës: duhet > 4% hekur, prerja dështon në K00",
        "• 7 nga 11 trarët 40×40 midis kutive nuk projektohen",
        "",
        "**Shkaku kryesor:",
        "• gjithë ngurtësia është në një bërthamë të vogël (12 × 8 m)",
        "• masa e kateve është larg, në tre krahët (15–25 m)",
        "• në perimetër ka pak kolona (rreth 8 m larg njëra-tjetrës)",
        "",
        "**Rregulli i kësaj zgjidhjeje:",
        "• NUK lëvizim asnjë mur, dritare, derë, hapësirë",
        "• struktura e re vendoset VETËM brenda elementeve",
        "  që arkitektura i ka tashmë",
    ], fs=11)
    return fig


def p2():
    fig = page(2, "2. Ku mund të fshihet struktura pa prekur arkitekturën",
               "Kemi krahasuar të 7 planet e arkitekturës (bodrume, kati 0, dy katet tip) me strukturën")
    ax = fig.add_axes([0.0, 0.09, 0.56, 0.82])
    arch(ax, 2)
    core(ax)
    columns(ax, new=False, labels=False)
    for i, p in enumerate(P):
        ax.add_patch(plt.Circle(p, 0.75, fc="none", ec=GREEN, lw=2.4, zorder=8))
        ax.text(p[0], p[1] + 0.95, f"P{i + 1}", fontsize=7, ha="center", color=GREEN, weight="bold")
    for p in P_TYP_ONLY:
        ax.add_patch(plt.Circle(p, 0.75, fc="none", ec=GREY, lw=1.5, ls="--", zorder=8))
    ring(ax, lw=2)
    frame(ax, "Kati tip +6.475")
    legend(ax, fig=fig, ncol=3, items=[("pilastër fasade PA kolonë (14 copë, P1–P14)", dict(marker="o", mfc="none", mec=GREEN, mew=2, ms=11)),
                ("pilastër vetëm në katet tip (s'zbret në kat 0)", dict(marker="o", mfc="none", mec=GREY, ms=11, ls="none")),
                ("kolonë ekzistuese", dict(marker="o", color=DRED, ms=8)), ("bërthama", dict(color=RED, lw=4)),
                ("buza e soletës (brez i sheshtë i mundshëm)", dict(color=BLUE, lw=2.5))], fs=9)
    a2 = fig.add_axes([0.56, 0.5, 0.21, 0.38])
    arch(a2, 3, furn=False)
    core(a2, deep=False)
    columns(a2, labels=False)
    frame(a2, "Kati 0 (±0.00): pilastrat P ekzistojnë")
    a3 = fig.add_axes([0.78, 0.5, 0.21, 0.38])
    arch(a3, 4)
    columns(a3, planted=True, labels=False)
    frame(a3, "Bodrumi −1: P bien mbi parkim", xl=(-22, 34), yl=(-17, 31))
    t = fig.add_axes([0.57, 0.1, 0.42, 0.36])
    textbox(t, [
        "**Gjetja kryesore: fasada ka 31 pilastra të njëjtë (gjysmë-cilindrat e gjelbër).",
        "  Vetëm 17 kanë kolonë brenda. 14 pilastra (P1–P14) janë bosh nga kati 0 deri në çati",
        "  (2 të tjerë ekzistojnë vetëm në katet tip, ndaj mbeten dekorativë).",
        "  → aty mund të vendosen kolona të vërteta pa ndryshuar asgjë në pamje.",
        "",
        "**Çfarë është e lirë: bërthama (kuti shkallësh / ashensorësh), pilastrat e fasadës,",
        "  trashësia e soletës (40 cm), muret mbi dyert e bërthamës, kurora mbi +79.27.",
        "**Çfarë NUK është e lirë: muret e korridoreve (në katin 0 janë në vend tjetër),",
        "  muret e apartamenteve (dy katet tip kanë ndarje të ndryshme), vendet e parkimit.",
        "  → nuk vendosim mure të reja: do të ndryshonin katin 0 ose parkimin.",
    ], fs=10)
    return fig


def p3():
    fig = page(3, "3. SKEMA A (e rekomanduar): bërthamë e lidhur + unazë kolonash në pilastrat e fasadës",
               "Të gjitha elementet janë brenda vijave të arkitekturës. Jeshile = kolona të reja P1–P14 brenda "
               "pilastrave ekzistues.")
    specs = [(2, "Kati tip +6.475 (K02–K21)", "typ"), (1, "Kati tip me tërheqje (+9.975 …)", "typ"),
             (3, "Kati 0 ±0.00 → +6.475 (K01, 6.47 m)", "pm000"), (4, "Bodrumi −1 … −4 (K00 … K-3)", "basement")]
    boxes = [[0.0, 0.48, 0.5, 0.4], [0.5, 0.48, 0.5, 0.4], [0.0, 0.08, 0.5, 0.38], [0.5, 0.08, 0.5, 0.38]]
    for (k, title, plan), box in zip(specs, boxes):
        ax = fig.add_axes(box)
        arch(ax, k, furn=k != 4)
        if k == 4:
            transfer(ax)
            flush_beams(ax, "basement")
            core(ax)
            columns(ax, planted=True, labels=False)
            frame(ax, title + ": P mbi trarë transferues në tavanin e −1", xl=(-22, 34), yl=(-17, 31))
        else:
            flush_beams(ax, "typ" if k != 3 else "p647")
            ring(ax)
            core(ax)
            columns(ax, labels=k == 2)
            frame(ax, title)
    legend(fig.axes[0], fig=fig, ncol=4, fs=8.5, items=[("kolonë e re Ø80 në pilastër (P1–P14)", dict(marker="o", color=GREEN, ms=9)),
                         ("kolonë ekzistuese Ø80", dict(marker="o", color=DRED, ms=8)),
                         ("bërthama 40 cm (kontur i pandryshuar)", dict(color=RED, lw=4)),
                         ("trarë lidhës: mbi dyer (në mur) / mbi korridor (- -)", dict(color=ORANGE, lw=3)),
                         ("brez perimetral i sheshtë 120×40 (brenda soletës)", dict(color=BLUE, lw=3)),
                         ("trarë të sheshtë 70×40 (si DWG)", dict(color="#5dade2", lw=2)),
                         ("trarë transferues (vetëm tavani i −1)", dict(color=PURPLE, lw=3)),
                         ("P fillon mbi ±0.00 (poshtë është parkim)", dict(marker="o", mfc="white", mec=GREEN, mew=2, ms=9, ls="none"))])
    return fig


def p4():
    fig = page(4, "4. SKEMA A: si punon dhe çfarë përmban",
               "Prerje skematike (lartësitë nga prerja e arkitekturës) dhe lista e elementeve")
    ax = fig.add_axes([0.02, 0.05, 0.3, 0.83])
    levels = [-12.775, -9.80, -6.825, -3.85, 0.0, 6.475] + [6.475 + 3.5 * i for i in range(1, 9)]
    z = levels[-1] + 4.9
    levels.append(z)
    for i in range(6):
        z += 3.5
        levels.append(z)
    z += 4.9
    levels.append(z)
    for i in range(4):
        z += 3.5
        levels.append(z)
    W, C = 23.0, 6.0
    ax.add_patch(plt.Rectangle((-W / 2 - 4, -15.275), W + 8, 2.5, fc="0.75", ec="k", lw=0.6))
    ax.add_patch(plt.Rectangle((-W / 2 - 4, -12.775), W + 8, 12.775, fc="#f2f3f4", ec="k", lw=1.6))
    for zz in levels:
        x0 = -W / 2 - 4 if zz <= 0 else -W / 2
        ax.plot([x0, -x0], [zz, zz], color="0.3", lw=0.8)
    ax.add_patch(plt.Rectangle((-C / 2, -12.775), C, levels[-1] + 12.775, fc=RED, alpha=0.75))
    for x in (-W / 2, W / 2, -W / 4, W / 4):
        ax.plot([x, x], [-12.775 if abs(x) > W / 3 else 0, levels[-1]], color=DRED, lw=3)
    for x in (-W / 2 + 2.6, W / 2 - 2.6):
        ax.plot([x, x], [0, levels[-1]], color=GREEN, lw=3)
        ax.plot([x - 2.6, x + 2.6], [0, 0], color=PURPLE, lw=4)
    ax.add_patch(plt.Rectangle((-W / 2, levels[-1]), W, 3.4, fc="none", ec=GREY, lw=1, ls="--"))
    ax.text(0, levels[-1] + 1.7, "kurora (A+: brez i fshehur)", ha="center", fontsize=8, color=GREY)
    for zz, lab in [(levels[13], "K10: 4.90 m (brez transparent)"), (levels[20], "K17: 4.90 m (brez transparent)"),
                    (6.475, "K01: kati 0, 6.47 m"), (-6.5, "4 bodrume (kuti e ngurtë)"), (-14.0, "radier 2.50 m")]:
        ax.text(W / 2 + 0.8, zz - 1.2, lab, fontsize=7.5, va="center")
    ax.text(0, 40, "bërthama", rotation=90, ha="center", color="w", fontsize=9, weight="bold")
    ax.set_xlim(-W / 2 - 5, W / 2 + 14)
    ax.set_ylim(-16, levels[-1] + 5)
    ax.axis("off")
    ax.set_title("Prerje skematike", fontsize=11, weight="bold", loc="left")
    rows = [
        ("Bërthama", "4 kuti, mure 40 cm, kontur i pandryshuar; klasë betoni më e lartë poshtë", "e njëjta"),
        ("Trarë mbi dyert e bërthamës", "h ≈ 100 cm brenda murit mbi derë (dera 2.10 m)", "asnjë"),
        ("Trarë lidhës mbi korridor", "5 copë, h ≈ 80 cm, poshtë tyre 2.60 m (tavani i korridorit)", "konfirmo tavanin"),
        ("Kolona ekzistuese", "31 × Ø80; C60/75 poshtë, C45/55 lart; bërthamë çeliku nëse νd > 0.65", "asnjë"),
        ("Kolona të reja P1–P14", "14 × Ø80 brenda pilastrave të fasadës, K01 → çati", "asnjë"),
        ("Brez perimetral", "120×40 i sheshtë, brenda soletës, lidh të 31 kolonat e fasadës", "asnjë"),
        ("Trarë transferues", "14 × ≈ 80×150, hapësirë ~8 m, në tavanin e bodrumit −1 (mbi parkim)", "asnjë në plan"),
        ("Soleta", "waffle 40 cm si DWG (topping 7 cm, brinjë 16 cm për R120)", "asnjë"),
        ("Themeli", "radier 2.50 m + mure bodrumi si DWG (kontrollohen)", "asnjë"),
        ("A+ (vetëm nëse duhet)", "brez betoni i fshehur brenda kurorës mbi +79.27", "asnjë"),
    ]
    t = fig.add_axes([0.35, 0.42, 0.63, 0.46])
    t.axis("off")
    tb = t.table(cellText=[list(r) for r in rows], colLabels=["Elementi", "Çfarë / sa", "Ndryshim në arkitekturë"],
                 colWidths=[0.2, 0.6, 0.2], loc="upper left", cellLoc="left")
    tb.auto_set_font_size(False)
    tb.set_fontsize(9)
    tb.scale(1, 2.0)
    for (r, c), cell in tb.get_celld().items():
        if r == 0:
            cell.set_facecolor("#d5dbdb")
            cell.set_text_props(weight="bold")
        elif c == 2:
            cell.set_facecolor("#d5f5e3" if cell.get_text().get_text() in ("asnjë", "e njëjta", "asnjë në plan")
                               else "#fdebd0")
    w = fig.add_axes([0.35, 0.06, 0.63, 0.3])
    textbox(w, [
        "**Si punon (thjesht):",
        "• Bërthama mban pjesën më të madhe të forcës horizontale (si një trung i fortë).",
        "• 31 kolonat e fasadës (17 + 14 të reja) + brezi i sheshtë në buzë të çdo solete formojnë një unazë.",
        "  Me kolona çdo ~4 m në vend të ~8 m, unaza bëhet shumë më e fortë dhe e ndalon rrotullimin.",
        "• Bodrumi (4 kate me mure perimetrale) punon si kuti e ngurtë: kolonat e reja fillojnë mbi ±0.00.",
        "**Qëllimi në ETABS: r/ls ≥ 1.0 → sistem i rregullt në rrotullim, q ≈ 2.6 (jo 1.6), forca ~40% më të vogla.",
        "  Nëse del pak nën 1.0: shtojmë A+ (brezin në kurorë). Nëse prapë jo: kalojmë te Skema B.",
    ], fs=10)
    return fig


def p5():
    fig = page(5, "5. Krahasimi i skemave dhe hapat e ardhshëm")
    ax = fig.add_axes([0.0, 0.5, 0.33, 0.38])
    arch(ax, 2, furn=False)
    core(ax)
    columns(ax, new=False, labels=False)
    frame(ax, "B: pa kolona të reja, gjithçka më e fortë")
    ax2 = fig.add_axes([0.33, 0.5, 0.33, 0.38])
    arch(ax2, 2, furn=False)
    core(ax2)
    columns(ax2, new=False, labels=False)
    walls_c = [((-6.22, 2.00), (-0.20, 4.78)), ((-0.35, 3.00), (-9.20, -1.35)), ((11.92, 4.50), (20.22, 0.6)),
               ((11.92, 2.79), (20.41, -1.12)), ((5.92, 7.7), (5.92, 13.0)), ((7.92, 7.7), (7.92, 13.0))]
    for a, b in walls_c:
        ax2.plot([a[0], b[0]], [a[1], b[1]], color=ORANGE, lw=4)
    frame(ax2, "C: mure në korridore (NUK përdoret)")
    ax3 = fig.add_axes([0.66, 0.5, 0.33, 0.38])
    arch(ax3, 2, furn=False)
    ring(ax3)
    core(ax3)
    columns(ax3, labels=False)
    frame(ax3, "A: unazë kolonash (REKOMANDOHET)")
    rows = [
        ["Ndryshim në arkitekturë", "asnjë (vetëm tavani i korridorit\nnë bërthamë për t'u konfirmuar)",
         "asnjë", "PO: mure në katin 0 dhe\nnë parkim"],
        ["Rrotullimi (shkaku i problemit)", "zgjidhet (pritet r/ls ≥ 1.0)", "mbetet (q = 1.6)", "zgjidhet"],
        ["Forcat sizmike", "të moderuara (q ≈ 2.6)", "të mëdha (q = 1.6)", "të moderuara"],
        ["Çeliku / kosto", "mesatare", "e lartë (profile çeliku\nnë mure e kolona)", "mesatare"],
        ["Zbatimi", "i thjeshtë (kolona e trarë\ntë zakonshëm + 14 transferues)", "i vështirë (kompozit)", "i thjeshtë"],
        ["Rreziku", "duhet vërtetuar r/ls në ETABS", "zhvendosja afër kufirit 5‰", "refuzohet nga arkitekti"],
    ]
    t = fig.add_axes([0.02, 0.22, 0.96, 0.26])
    t.axis("off")
    tb = t.table(cellText=rows, colLabels=["", "A (rekomanduar)", "B (rezervë)", "C (vetëm për krahasim)"],
                 colWidths=[0.22, 0.28, 0.25, 0.25], loc="upper left", cellLoc="left")
    tb.auto_set_font_size(False)
    tb.set_fontsize(9)
    tb.scale(1, 2.35)
    for (r, c), cell in tb.get_celld().items():
        if r == 0:
            cell.set_facecolor("#d5dbdb")
            cell.set_text_props(weight="bold")
        elif c == 1:
            cell.set_facecolor("#d5f5e3")
    w = fig.add_axes([0.02, 0.04, 0.96, 0.14])
    textbox(w, [
        "**Pas aprovimit:",
        "  1) modeli ETABS i Skemës A (nga DWG + arkitektura)   2) kontrolli i rrotullimit (r/ls) dhe q   "
        "3) analiza sizmike EC8 + kombinimet EN 1990   4) kontrollet EC2 / EC8 / EC7 / zjarri R120",
        "**Dorëzimi:",
        "  modeli ETABS (.EDB + .e2k)   •   modeli analitik (3D, IFC, plane strukturore DWG)   •   "
        "relacioni final në shqip me të gjitha llogaritjet, figurat dhe tabelat",
    ], fs=10.5)
    return fig


def check():
    """New columns: in a pilaster on the ground floor and on both typical floors, and on a parking stall below."""
    sym = {}
    for k in (1, 2, 3):
        cs = []
        for kind, pts in ITEMS[k]:
            if kind.startswith("col"):
                cs.append(np.mean(np.array(pts), axis=0))
        sym[k] = np.array(cs)
    for i, p in enumerate(P):
        for k in (1, 2, 3):
            assert np.min(np.linalg.norm(sym[k] - p, axis=1)) < 0.3, (f"P{i + 1}", k)
        assert min(np.linalg.norm(COLS[c] - p) for c in COLS) > 2.0, f"P{i + 1} too close to a column"
    for p in P_TYP_ONLY:
        assert np.min(np.linalg.norm(sym[3] - p, axis=1)) > 0.3
    print(f"check ok: {len(P)} new columns in pilasters on K0 + both typical floors; facade columns {len(FACADE)}, "
          f"interior {len(INTERIOR)}")
    for i, p in enumerate(P):
        a, b = ring_neighbours(p)
        print(f"  P{i + 1}: transfer between {a} and {b}, span {np.linalg.norm(COLS[a] - COLS[b]):.1f} m")


if __name__ == "__main__":
    check()
    OUT.mkdir(exist_ok=True)
    FIG.mkdir(parents=True, exist_ok=True)
    with PdfPages(OUT / "Skemat_pa_nderhyrje_TOWER21.pdf") as pdf:
        for n, f in enumerate([p1, p2, p3, p4, p5], 1):
            fig = f()
            pdf.savefig(fig)
            fig.savefig(FIG / f"board_{n}.png", dpi=80)
            plt.close(fig)
    print(OUT / "Skemat_pa_nderhyrje_TOWER21.pdf")
