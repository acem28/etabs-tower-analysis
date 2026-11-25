"""Stage 15: Albanian report on scheme A (pa ndërhyrje në arkitekturë): the DWG structure fitted inside the
architecture, with new columns in the empty facade pilasters, a perimeter band, belts behind the green facade bands
and transfer beams at ±0.00. Visual; overlay with the architecture; torsion probes and design loop; analytical
model; global behaviour; member checks; reinforcement schedules (same bands as the drawings z09 / z11); extra checks;
sensitivity; the main calculations step by step; quantities; deliverables.
Reads data/<variant>/, data/quantities.json, data/arch/ (z00), figures/. Writes figures/rPA_*.png and
"PA design/01_Relacioni/Relacion_Projekti_PA_TOWER21.docx/.pdf". Usage: uv run python s15_report_PA.py"""
import json
import math
import os
from pathlib import Path

FINAL = os.environ.get("PA_VARIANT", "paf4")     # the final variant of the design loop
os.environ["VARIANT"] = FINAL                   # before s02 is imported anywhere
import s02_build_model as S2  # noqa: E402,I001

import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import s12_report_L as R12  # noqa: E402   (generic figures: drift, raft, boundary, slab text)
import s06_report as R  # noqa: E402
import s08_figures as F8  # noqa: E402
from actions import sd, se  # noqa: E402
from report_lib import new_doc, toc, h, p, bullets, note, table, fig, page_break, to_pdf, f0, f2  # noqa: E402

import z01_board as ZB  # noqa: E402       (architecture overlay drawing helpers)
import z09_drawings_PA as DW  # noqa: E402  (schedule bands shared with the drawings)

os.environ["VARIANT"] = FINAL
ROOT = Path(__file__).resolve().parents[1]
DATA, FIGS = ROOT / "data", ROOT / "figures"
PA = ROOT.parent / "PA design"
T = FINAL
# torsion probes (modal + direct r/ls only, t02_torsion_probe.py): what each hidden / visible measure gives
PROBES = [("pa", "A siç u propozua: 14 kolona Ø80 në pilastra, brez i sheshtë 150×40", "asnjë"),
          ("pa_h40", "+ kolona sa pilastri, trarë mbi dyer sa lejon muri, brez 120×40 (EC8)", "asnjë"),
          ("pa_bR", "+ kolona fasade Ø100 + breza 60×140 pas brezave të gjelbër (6 nivele)", "asnjë"),
          ("pa_bd20", "+ brezi perimetral 20 cm nën soletë (120×60)", "brez 20 cm nën soletë"),
          ("pa_bd30", "+ brezi perimetral 30 cm nën soletë (100×70)  → zgjidhja", "brez 30 cm nën soletë")]
LOOP = [("paf", "1", "Skema A e plotë (pa_bd30) me 14 kolona të reja"),
        ("paf2", "2", "P14 mbetet pilastër dekorativ (trarët transferues nën të nuk mjaftonin)"),
        ("paf3", "3", "17 kolonat e fasadës Ø110 vetëm në bodrume (mbajnë edhe kolonat e reja)"),
        ("paf4", "4", "përdhe 6.47 m: muret e bërthamës 45 cm (EC8 hs/15); W10, W11 ndarje jo-mbajtëse")]
SENS = {f"{T}_c15": "Trarët lidhës 0.15 EI", f"{T}_ks05": "Toka më e butë (ks × 0.5)",
        f"{T}_ks2": "Toka më e fortë (ks × 2)", f"{T}_rd": "Soleta krejt të ngurta"}
STO, SHORT = R.STORIES, R12.SHORT
COL = {"dwg": "#b03a2e", "t": "#1e8449", "grey": "#7f8c8d"}
CLS = {45: "C45/55", 50: "C50/60", 60: "C60/75"}
plt.rcParams.update({"font.size": 9, "axes.titlesize": 10})
load, ok_all, rls = R12.load, R12.ok_all, R12.rls
NEW = [c for c in S2.GEO["columns"] if c.get("from")]           # planted facade columns of the final design
NEW_XY = [(c["x"], c["y"]) for c in NEW]


def save(fig_, name):
    out = FIGS / f"rPA_{name}.png"
    fig_.savefig(out, dpi=170, bbox_inches="tight")
    plt.close(fig_)
    return out


R12.save = save


def span(a, b):
    return SHORT[a] if a == b else f"{SHORT[a]} … {SHORT[b]}"


def bar_set(as_cm2, dias=(16, 20, 25), nmin=2):
    import z11_rebar_PA as RB
    return "{}Ø{}".format(*RB.bar_set(as_cm2, dias, nmin=nmin))


def lintel_name(x, y):
    m, n = min((math.dist((x, y), np.add(b["p1"], b["p2"]) / 2), b["id"]) for b in S2.GEO["core_beams"])
    return n if m < 0.3 else "?"


# ---------------------------------------------------------------------------------------------------- figures
def draw_struct(ax, story, k_arch, furn=True, labels=False):
    """Architecture sheet k_arch (grey) + scheme A structure of `story`."""
    ZB.arch(ax, k_arch, furn=furn)
    i = STO.index(story)
    plan = S2.GEO["plans"][S2.PLAN.get(story, "typ")]
    for b in plan["beams"]:
        ax.plot([b[0], b[2]], [b[1], b[3]], color="#5dade2", lw=1.4, alpha=0.6, zorder=3)
    if story in S2.TOWER:
        belt = story in S2.BELT_STOREYS
        for pl in S2.GEO["band"]:
            a = np.array(pl)
            ax.plot(a[:, 0], a[:, 1], color="#8e44ad" if belt else ZB.BLUE, lw=3.4 if belt else 2.6, alpha=0.8, zorder=4)
    if story == "K00":
        for t_ in S2.GEO["transfer"]:
            ax.plot([t_[0], t_[2]], [t_[1], t_[3]], color=ZB.PURPLE, lw=3.4, zorder=6)
    ZB.core(ax)
    for c in S2.GEO["columns"]:
        if i < STO.index(c.get("from", STO[0])):
            if story == "K00":
                ax.add_patch(plt.Circle((c["x"], c["y"]), 0.5, fc="white", ec=ZB.GREEN, lw=1.6, zorder=7))
            continue
        d = S2.col_d(story, c.get("group", "std"))
        new = bool(c.get("from"))
        ax.add_patch(plt.Circle((c["x"], c["y"]), d / 2, fc=ZB.GREEN if new else ZB.DRED, ec="k", lw=0.4, zorder=7))
        if labels:
            ax.text(c["x"], c["y"] + d / 2 + 0.25, c["id"], fontsize=5.5, ha="center",
                    color=ZB.GREEN if new else ZB.DRED, zorder=8)
    ax.set_aspect("equal")
    ax.axis("off")


LEG = [("kolonë e re Ø100 brenda pilastrit", dict(marker="o", color=ZB.GREEN, ms=8, ls="none")),
       ("kolonë ekzistuese (Ø80 brenda, Ø100 fasadë)", dict(marker="o", color=ZB.DRED, ms=7, ls="none")),
       ("bërthama 40 cm, trarë mbi dyer / korridor", dict(color=ZB.RED, lw=4)),
       ("brez perimetral 100×70", dict(color=ZB.BLUE, lw=3)), ("brez 60×140 pas brezit të gjelbër", dict(color="#8e44ad", lw=3)),
       ("trarë 70×40 brenda soletës", dict(color="#5dade2", lw=2)), ("tra transferues 80×150 (±0.00)", dict(color=ZB.PURPLE, lw=3))]


def legend(fg_, ncol=4, y=0.0):
    fg_.legend(handles=[plt.Line2D([], [], label=lab, **kw) for lab, kw in LEG], loc="lower center", ncol=ncol,
               fontsize=7.5, frameon=False, bbox_to_anchor=(0.5, y))


def fig_concept():
    fg, ax = plt.subplots(1, 2, figsize=(15, 6.6))
    draw_struct(ax[0], "K02", 2, labels=True)
    ax[0].set_xlim(-20, 32), ax[0].set_ylim(-12, 26.5)
    ax[0].set_title("Kati tip +6.475: arkitektura (gri) + struktura", fontsize=10)
    draw_struct(ax[1], "K00", 4, furn=True)
    ax[1].set_xlim(-22, 35), ax[1].set_ylim(-17, 31)
    ax[1].set_title("±0.00 mbi parkim: kolonat e reja fillojnë mbi trarë transferues", fontsize=10)
    legend(fg, ncol=4, y=-0.04)
    plt.tight_layout()
    return save(fg, "concept")


def fig_levels():
    """The same structure on every architectural plan: setback typical, ground floor, basement."""
    fg, ax = plt.subplots(1, 3, figsize=(16, 5.6))
    for a, (story, k, title) in zip(ax, (("K10", 1, "Kati tip me tërheqje (+9.975 …), brez 60×140 te K10"),
                                           ("K01", 3, "Kati 0 (±0.00 → +6.47): brezi 60×140 në +6.47"),
                                           ("K-1", 4, "Bodrumet: kolonat ekzistuese deri në themel"))):
        draw_struct(a, story, k, furn=k != 3)
        a.set_xlim(-22 if k == 4 else -20, 35 if k == 4 else 32), a.set_ylim(-17 if k == 4 else -12, 31 if k == 4 else 26.5)
        a.set_title(title, fontsize=9)
    legend(fg, ncol=4, y=-0.06)
    plt.tight_layout()
    return save(fg, "levels")


def fig_probes(V):
    keys = [k for k, *_ in PROBES if k in V]
    vals = [rls(V[k])[1] for k in keys]
    col = ["#7fb3d5" if PROBES[i][2] == "asnjë" else COL["t"] for i, k in enumerate(keys)]
    fg, ax = plt.subplots(figsize=(11, 3.9))
    y = np.arange(len(keys))
    ax.barh(y, vals, color=col)
    for i, v in enumerate(vals):
        ax.text(v, i, f" {v:.3f}", va="center", fontsize=8)
    ax.axvline(1.0, color="#c0392b", lw=1.5)
    ax.set_yticks(y, [next(d for k_, d, _ in PROBES if k_ == k) for k in keys], fontsize=7.5)
    ax.invert_yaxis(), ax.set_xlim(0.7, 1.15), ax.grid(alpha=0.3, axis="x")
    ax.set_xlabel("r/ls drejtpërdrejt, kati më i dobët (duhet ≥ 1.0)")
    ax.set_title("Si u arrit rezistenca ndaj rrotullimit: blu = pa asnjë ndryshim, jeshile = brez 20–30 cm nën soletë")
    return save(fg, "probes")


def fig_kpi(V, Q):
    keys = [("asdrawn", "Projekti\norigjinal (DWG)", COL["dwg"]), (T, "Skema A\n(përfundimtare)", COL["t"])]
    keys = [k for k in keys if k[0] in V]
    fg, ax = plt.subplots(1, 4, figsize=(15, 3.6))
    x = np.arange(len(keys))
    vals = [rls(V[k])[1] or min(V[k]["s04"]["rx_ls"], V[k]["s04"]["ry_ls"]) for k, _, _ in keys]
    qs = [V[k]["s04"]["q"] for k, _, _ in keys]
    dr = [V[k]["s04"].get("drift_max_pd", V[k]["s04"]["drift_max"]) * 1000 for k, _, _ in keys]
    for a, vv, t, lim in ((ax[0], vals, "Rezistenca ndaj rrotullimit r/ls\n(kati më i dobët, duhet ≥ 1.0)", 1.0),
                          (ax[1], qs, "Faktori i sjelljes q\n(më i madh = forca më të vogla)", None),
                          (ax[2], dr, "Zhvendosja relative max (‰)\n(kufiri 5‰)", 5.0)):
        a.bar(x, vv, color=[c for *_, c in keys])
        if lim:
            a.axhline(lim, color="k", ls="--", lw=1)
        a.set_title(t), a.set_xticks(x, [k[1] for k in keys], fontsize=8)
        for i, v in enumerate(vv):
            a.text(i, v, f"{v:.2f}" if v < 10 else f"{v:.1f}", ha="center", va="bottom", fontsize=8)
    qk = [k for k, _, _ in keys if k in Q]
    w = 0.38
    ax[3].bar(np.arange(len(qk)) - w / 2, [Q[k]["concrete_total"] / 1000 for k in qk], w, color="#7f8c8d",
              label="beton (1000 m³)")
    ax[3].bar(np.arange(len(qk)) + w / 2, [Q[k]["steel_total"] / 100 for k in qk], w, color="#2c3e50", label="çelik (100 t)")
    ax[3].set_xticks(range(len(qk)), [lab for k, lab, _ in keys if k in Q], fontsize=8)
    ax[3].legend(fontsize=7.5, loc="lower center"), ax[3].set_title("Materialet (pa soletat)")
    for a in ax:
        a.grid(alpha=0.3, axis="y")
        a.spines[["top", "right"]].set_visible(False)
    plt.tight_layout()
    return save(fg, "kpi")


def fig_spectrum(s4):
    t = np.linspace(0.01, 4.5, 400)
    fg, ax = plt.subplots(figsize=(10, 4))
    ax.plot(t, [se(x) for x in t], color="#7f8c8d", lw=1.5, label="spektri elastik Se (5%)")
    ax.plot(t, [sd(x, 1.6) for x in t], color=COL["dwg"], lw=1.5, ls="--", label="q = 1.60 (sistem fleksibël në përdredhje)")
    ax.plot(t, [sd(x, s4["q"]) for x in t], color=COL["t"], lw=2.2, label=f"q = {s4['q']:.2f} (skema A)")
    ax.axhline(0.0588, color="k", lw=0.8, ls=":")
    for T_, lab in ((s4["T_y"], "Y"), (s4["T_x"], "X"), (s4["T_tors"], "rrotullim")):
        ax.axvline(T_, color=COL["t"], lw=0.8, alpha=0.6)
        ax.text(T_, 0.30, f" T {lab} = {T_:.2f} s", rotation=90, fontsize=7.5, va="bottom", color=COL["t"])
    ax.set_xlabel("perioda T (s)"), ax.set_ylabel("nxitimi spektral (g)")
    ax.set_ylim(0, 0.9), ax.set_xlim(0, 4.5), ax.grid(alpha=0.3), ax.legend(fontsize=8)
    ax.set_title("Spektri sizmik (agR = 0.294 g, toka C) dhe periodat kryesore të skemës A")
    return save(fg, "spectrum")


def fig_torsion(V):
    fg, ax = plt.subplots(figsize=(10, 5.5))
    for v, lab, st, c in (("pa", "A pa përforcime (provë)", ":", COL["grey"]), ("pa_bR", "A vetëm me elemente të fshehura",
                                                                                 "--", "#7fb3d5"),
                          (T, "Skema A përfundimtare", "-", COL["t"])):
        t = V.get(v, {}).get("torsion")
        if t:
            ax.plot([min(f["rx_ls"], f["ry_ls"]) for f in t["floors"]], range(len(t["floors"])), st, color=c, lw=2.2,
                    label=lab)
    env = [V[k]["torsion"]["floors"] for k in [T, *SENS] if "torsion" in V.get(k, {})]
    if len(env) > 1:
        a = np.array([[min(f["rx_ls"], f["ry_ls"]) for f in e] for e in env])
        ax.fill_betweenx(range(a.shape[1]), a.min(0), a.max(0), color=COL["t"], alpha=0.15,
                         label="rastet e ndjeshmërisë")
    ax.axvline(1.0, color="#c0392b", lw=1.5)
    ax.text(1.003, 0.2, "kufiri 1.0 (nën të: 'fleksibël në përdredhje', q = 1.6)", color="#c0392b", fontsize=8)
    yy, lab = R12.tower_y(21)
    ax.set_yticks(yy, lab), ax.set_ylabel("kati (P = përdhe)")
    ax.set_xlabel("r / ls i llogaritur drejtpërdrejt (më i vogli i dy drejtimeve)")
    ax.set_title("Rezistenca ndaj rrotullimit, kat pas kati"), ax.grid(alpha=0.3), ax.legend(fontsize=8, loc="lower right")
    return save(fg, "torsion")


def fig_elevation():
    z = [S2.BASE] + list(S2.ELEV)
    fg, ax = plt.subplots(1, 3, figsize=(14, 5.4), sharey=True)
    series = [("kolonat e brendshme Ø (cm)", [S2.col_d(s) * 100 for s in STO], [S2.col_fck(s) for s in STO], "#566573"),
              ("kolonat e fasadës Ø (cm)", [S2.col_d(s, "big") * 100 for s in STO], [S2.col_fck(s, "big") for s in STO],
               "#1f4e79"),
              ("muret e bërthamës (cm)", [S2.wall_t(s, 0.4) * 100 for s in STO], [S2.wall_fck(s) for s in STO], "#34495e")]
    cls_col = {45: "#d6eaf8", 50: "#aed6f1", 60: "#5dade2"}
    for a, (lab, val, fck, c) in zip(ax, series):
        for i in range(len(STO)):
            a.barh((z[i] + z[i + 1]) / 2, val[i], height=z[i + 1] - z[i], color=cls_col[fck[i]], edgecolor=c, lw=0.6)
        for i in range(len(STO)):
            if i == 0 or val[i] != val[i - 1] or fck[i] != fck[i - 1]:
                a.text(val[i] * 1.02, (z[i] + z[i + 1]) / 2, f"{val[i]:.0f} cm  {CLS[fck[i]]}", va="center", fontsize=7.5)
        a.axhline(0, color="k", lw=0.8)
        a.set_xlim(0, max(val) * 1.8), a.set_xlabel(lab, fontsize=8.5), a.grid(alpha=0.25, axis="x")
    for st in S2.BELT_STOREYS:
        for a in ax:
            a.axhline(S2.ELEV[STO.index(st)], color="#8e44ad", lw=1, ls="--")
    ax[0].set_ylabel("kuota (m)  —  ±0.00 = vija e zezë, brezat 60×140 = vijat vjollcë")
    handles = [plt.Rectangle((0, 0), 1, 1, color=cls_col[k]) for k in (45, 50, 60)]
    ax[2].legend(handles, [CLS[k] for k in (45, 50, 60)], fontsize=8, loc="upper right")
    fg.suptitle("Skema A: përmasat dhe klasat e betonit sipas lartësisë", fontsize=10)
    plt.tight_layout()
    return save(fg, "elevation")


def fig_coupling(cp):
    pv = cp.pivot_table(index="story", columns="name", values="V_ed", aggfunc="max").reindex(STO[::-1])
    dg = cp[~cp.conv_ok].groupby(["story", "name"]).agg(n=("n32_diag", "max"), f=("phi_diag", "max"))
    fg, ax = plt.subplots(figsize=(11, 6.6))
    im = ax.imshow(pv.values / 1000, cmap="YlOrRd", aspect="auto", vmin=0, vmax=max(3.0, np.nanmax(pv.values) / 1000))
    ax.set_xticks(range(len(pv.columns)), pv.columns, fontsize=7, rotation=90)
    ax.set_yticks(range(len(pv.index)), [SHORT[s] for s in pv.index], fontsize=7)
    for i, s in enumerate(pv.index):
        for j, b in enumerate(pv.columns):
            v = pv.values[i, j]
            if v == v:
                mark = f"\n{int(dg.loc[(s, b), 'n'])}Ø{int(dg.loc[(s, b), 'f'])}" if (s, b) in dg.index else ""
                ax.text(j, i, f"{v / 1000:.1f}{mark}", ha="center", va="center", fontsize=5,
                        fontweight="bold" if mark else None)
    plt.colorbar(im, ax=ax, label="forca prerëse VEd (MN)")
    ax.set_title("Trarët e bërthamës (mbi dyer dhe mbi korridor); me shkronja të trasha = armim diagonal për diagonale",
                 fontsize=9)
    return save(fg, "coupling")


def fig_sensitivity(V):
    keys = [k for k in [T, *SENS] if k in V]
    labs = ["Bazë (realist)", *[SENS[k] for k in keys[1:]]]
    pr = [min(V[k]["s04"]["rx_ls"], V[k]["s04"]["ry_ls"]) for k in keys]
    dr = [rls(V[k])[1] or np.nan for k in keys]
    fg, ax = plt.subplots(figsize=(10, 3.8))
    y = np.arange(len(keys))
    ax.barh(y - 0.2, pr, 0.4, color="#82e0aa", label="nga periodat")
    ax.barh(y + 0.2, dr, 0.4, color=COL["t"], label="drejtpërdrejt (kati më i dobët)")
    for i, (a, b) in enumerate(zip(pr, dr)):
        ax.text(a, i - 0.2, f" {a:.2f}", va="center", fontsize=7.5)
        ax.text(b, i + 0.2, f" {b:.2f}", va="center", fontsize=7.5)
    ax.axvline(1.0, color="#c0392b", lw=1.5)
    ax.set_yticks(y, labs), ax.invert_yaxis(), ax.set_xlim(0.6, max(max(pr), np.nanmax(dr)) * 1.15)
    ax.set_xlabel("r / ls (duhet ≥ 1.0)"), ax.legend(fontsize=8, loc="lower right"), ax.grid(alpha=0.3, axis="x")
    ax.set_title("Skema A në supozime më të pafavorshme")
    return save(fg, "sensitivity")


def fig_quantities(Q):
    vs = [(v, lab) for v, lab in (("asdrawn", "Projekti origjinal\n(nuk plotëson)"), (T, "Skema A")) if v in Q]
    groups = list(dict.fromkeys([g for v, _ in vs for g in [*Q[v]["concrete"], *Q[v]["steel"]]]))
    cols = plt.cm.tab20(np.linspace(0, 1, 20))
    fg, ax = plt.subplots(1, 2, figsize=(13, 3.6))
    for k, (key, unit) in enumerate((("concrete", "m³"), ("steel", "t"))):
        left = np.zeros(len(vs))
        for i, g in enumerate(groups):
            vals = np.array([Q[v][key].get(g, 0.0) for v, _ in vs])
            if vals.sum():
                ax[k].barh(range(len(vs)), vals, left=left, color=cols[i % 20], label=g)
                left += vals
        for i, tot in enumerate(left):
            ax[k].text(tot, i, f" {tot:,.0f}".replace(",", " "), va="center", fontsize=8)
        ax[k].set_yticks(range(len(vs)), [lab for _, lab in vs]), ax[k].invert_yaxis()
        ax[k].set_xlabel(("Betoni" if key == "concrete" else "Çeliku i armimit, pa soletat") + f" ({unit})")
        ax[k].set_xlim(0, left.max() * 1.15), ax[k].grid(alpha=0.3, axis="x")
    ax[0].legend(fontsize=7, loc="upper left", bbox_to_anchor=(0, -0.22), ncol=4, frameon=False)
    plt.tight_layout()
    return save(fg, "quantities")


# ---------------------------------------------------------------------------------------- tables
def col_schedule():
    return [("Kolonat e brendshme" if r["grp"] == "std" else "Kolonat e fasadës (K + P)", span(r["a"], r["b"]),
             f"Ø{r['D'] * 100:.0f} {CLS[r['fck']]}", r["bars"], f"spirale {r['trans']} + 2 kapëse", f"{r['nu']:.2f}",
             f"{100 * DW.bars_area(r['bars']) / (math.pi * (r['D'] * 100) ** 2 / 4):.1f}%") for r in DW.column_bands()]


def wall_schedule():
    return [(f"Kutia {r['box']}", r["band"], f"{r['t'] * 100:.0f} {CLS[r['fck']]}", f"{100 * r['rho']:.1f}%",
             f"{r['v']} vert.", f"{r['h']} horiz.", f"{r['nu']:.2f}") for r in DW.wall_bands()]


def lintel_schedule(cp):
    rows = []
    for name, g in cp.groupby("name", sort=False):
        diag = g[~g.conv_ok]
        r = g.loc[g.V_ed.idxmax()]
        kind = "mbi korridor" if name in S2.CORRIDOR_BEAMS else "mbi derë (në mur)"
        arm = (f"{int(diag.n32_diag.max())}Ø{int(diag.phi_diag.max())} / diagonale në {len(diag)} kate"
               if len(diag) else "armim i zakonshëm (EC2)")
        conv = g[g.conv_ok]
        top = conv.As_top.max() if len(conv) else 0
        rows.append((name, kind, f"{int(r.b * 100)}×{int(g.h.min() * 100)}…{int(g.h.max() * 100)}", f"{r.L:.2f}",
                     f"{r.V_ed:.0f}", arm, bar_set(top, nmin=3) + " sipër/poshtë" if top else "-",
                     "Po" if g.ok.all() else "Jo"))
    return sorted(rows)


def beam_schedule(bm):
    rows = []
    names = {"T-70x40": "Trarë 70×40", "T-FLUSH": "Brez perimetral 100×70", "T-BELT": "Breza 60×140",
             "TR-80x150": "Trarë transferues 80×150"}
    for sec, lab in names.items():
        g = bm[bm.DesignSect == sec]
        if not len(g):
            continue
        rows.append((lab, f"{g.AsTop.quantile(0.5):.1f} / {g.AsTop.max():.1f}", bar_set(g.AsTop.max(), (16, 20, 25, 28, 32)),
                     f"{g.AsBot.quantile(0.5):.1f} / {g.AsBot.max():.1f}", bar_set(g.AsBot.max(), (16, 20, 25, 28, 32)),
                     f"{g.Vrebar.max():.1f}", "Po" if g.ok.all() else "Jo"))
    return rows


# -------------------------------------------------------------------------------------------------------- report
def cover(doc, figs):
    doc.add_paragraph()
    p(doc, "RELACION TEKNIK KONSTRUKTIV", bold=True, size=22, align="center")
    p(doc, "TOWER 21 - skema A: struktura brenda arkitekturës (bërthamë e lidhur, kolona në pilastrat e "
           "fasadës, brez perimetral dhe breza të fshehur)", size=12, align="center")
    fig(doc, figs["concept"], "", width=16.5)
    p(doc, "OBJEKTI: " + R.OBJ, bold=True, size=10, align="center")
    p(doc, "Studim projektimi i plotë: analiza në ETABS, kontrollet sipas Eurokodeve, armimi, vizatimet. Nuk është "
           "projekt zbatimi pa shqyrtimin dhe nënshkrimin e inxhinierit të licencuar.", italic=True, size=9.5,
      align="center")
    p(doc, 'POROSITËS: "<zhvilluesi>" sh.p.k', size=10.5)
    p(doc, f'PËRGATITI: "<STUDIO PROJEKTIMI>" sh.p.k, {R.LIC}', size=10.5)
    p(doc, "TIRANË, NËNTOR 2026", bold=True, size=11, align="center")
    page_break(doc)


def loop_rows(V):
    rows = []
    for v, n, desc in LOOP:
        if v not in V or "s05b" not in V[v]:
            continue
        r = V[v]
        c = r["check_columns"]
        tr = DATA / v / "check_transfer.csv"
        tr_ok = pd.read_csv(tr).ok.all() if tr.exists() else None
        rows.append((n, desc, f2(rls(r)[1]), f"{r['s04']['drift_max_pd'] * 1000:.1f}‰", f"{c.nu_d.max():.2f}",
                     "-" if tr_ok is None else ("Po" if tr_ok else "Jo"), "Po" if ok_all(r) and tr_ok else "Jo"))
    return rows


def math_chapter(doc, rt, s4):
    from actions import AG, S as SOIL, TC, TD, BETA
    h(doc, "12. LLOGARITJET KRYESORE HAP PAS HAPI")
    p(doc, "Ky kapitull tregon formulat e Eurokodeve dhe numrat e modelit përfundimtar, që çdo rezultat i "
           "relacionit të mund të kontrollohet me dorë.", align="justify")
    p(doc, "12.1 Veprimi sizmik (EN 1998-1 §3.2.2.5)", bold=True)
    q = s4["q"]
    rows = []
    for dirn, T_ in (("X", s4["T_x"]), ("Y", s4["T_y"])):
        if T_ <= TC:
            form = f"ag·S·2.5/q = {AG}·{SOIL}·2.5/{q:.2f}"
        elif T_ <= TD:
            form = f"ag·S·2.5/q·(TC/T) = {AG}·{SOIL}·2.5/{q:.2f}·({TC}/{T_:.3f})"
        else:
            form = f"ag·S·2.5/q·(TC·TD/T²) = {AG}·{SOIL}·2.5/{q:.2f}·({TC}·{TD}/{T_:.3f}²)"
        rows.append((dirn, f"{T_:.3f} s", form, f"{sd(T_, q):.4f} g", f"≥ β·ag = {BETA * AG:.4f} g"))
    table(doc, ["Drejtimi", "T1", "Sd(T1)", "Vlera", "Kufiri i poshtëm"], rows, widths=[1.6, 1.6, 8.2, 2.2, 3], size=8)
    p(doc, f"Faktori i sjelljes: q = q0 · kw · 0.8 = 3.0 · αu/α1 · kw · 0.8 = {s4['q0']:.2f} · {s4['kw']:.2f} · 0.8 = "
           f"{q:.2f} ({s4['system']}, DCM; αu/α1 = (1 + 1.2)/2 = 1.1 sepse plani nuk është i rregullt; 0.8 sepse "
           f"lartësia nuk është e rregullt).", size=9.5)
    p(doc, f"Forca prerëse në bazë: metoda e forcave anësore Fb,X = {f0(s4['Fb_X'])} kN, Fb,Y = {f0(s4['Fb_Y'])} kN mbi "
           f"peshën sizmike W = {f0(s4['W_above'])} kN; analiza modale spektrale (CQC, 60 moda) "
           f"{f0(s4['V_base']['X'])} / {f0(s4['V_base']['Y'])} kN.", size=9.5)
    p(doc, "12.2 Rezistenca ndaj rrotullimit (EN 1998-1 §4.2.3.2(6))", bold=True)
    fl = min(rt["torsion"]["floors"], key=lambda f: min(f["rx_ls"], f["ry_ls"]))
    p(doc, "Ndërtesa nuk është 'fleksibël në përdredhje' nëse r ≥ ls në të dy drejtimet, me r = √(Kθ/K) dhe "
           "ls = rrezja e inercisë së masës së katit. Në modelin 3D r llogaritet drejtpërdrejt: kati ngarkohet me "
           "forcë dhe me moment, nga zhvendosjet dhe rrotullimet merren ngurtësitë.", size=9.5, align="justify")
    p(doc, f"Kati më i dobët: {SHORT[fl['story']]}: ls = {fl['ls']:.2f} m, rx/ls = {fl['rx_ls']:.3f}, ry/ls = "
           f"{fl['ry_ls']:.3f} ≥ 1.0 → nuk është fleksibël në përdredhje, q = {q:.2f} lejohet.", size=9.5)
    p(doc, "12.3 Zhvendosjet dhe efekti P-Δ (§4.4.2.2, §4.4.3.2)", bold=True)
    dr = pd.DataFrame(s4["drifts"])
    w1 = dr.loc[dr.dr_nu_h_pd.idxmax()]
    p(doc, f"dr = q · de; kontrolli dr · ν / h ≤ 0.005 me ν = 0.5. Maksimumi: {w1.dr_nu_h_pd * 1000:.2f}‰ në katin "
           f"{SHORT[w1.story]}, drejtimi {w1.dir} → në rregull. θ max = {s4['theta_max']:.3f}; modeli përdor faktorin "
           f"{s4['amp_in_model']:.2f} ≥ 1/(1-θ) = {s4['amp_required']:.3f}.", size=9.5)
    p(doc, "12.4 Kolonat: forca normale e reduktuar (§5.4.3.2.1(3))", bold=True)
    c = rt["check_columns"]
    for grp, lab in (("std", "e brendshme"), ("big", "e fasadës")):
        cg = c[c.group == grp]
        rc = cg.loc[cg.nu_d.idxmax()]
        ac = math.pi * rc.D ** 2 / 4
        p(doc, f"Kolona {lab} më e ngarkuar: kati {SHORT[rc.story]}, Ø{rc.D * 100:.0f} {CLS[int(rc.fck)]}: "
               f"NEd = {f0(rc.N_seis)} kN, Ac = π·{rc.D:.2f}²/4 = {ac:.3f} m², fcd = {rc.fck:.0f}/1.5 = "
               f"{rc.fck / 1.5:.1f} MPa → νd = {rc.nu_d:.2f} ≤ 0.65.", size=9.5)
    p(doc, "12.5 Muret: forca normale dhe prerja (§5.4.3.4.1, §5.4.2.4(7), EN 1992-1-1 §6.2.3)", bold=True)
    w = rt["check_walls"]
    rw = w.loc[w.nu_d.idxmax()]
    p(doc, f"νd = NEd / (Ac · fcd) ≤ 0.40. Më i ngarkuari: kutia {rw.box}, kati {SHORT[rw.story]}, {CLS[int(rw.fck)]}: "
           f"Ac = {rw.A:.3f} m² → νd = {rw.nu_d:.2f} ≤ 0.40.", size=9.5)
    sh = rt["check_wall_shear"].assign(u=lambda d_: d_.V_ed / d_.VRd_max)
    rs = sh.loc[sh.u.idxmax()]
    p(doc, f"Prerja: VEd' = 1.5 · VEd (DCM). VRd,max = αcw · bw · z · ν1 · fcd / (cotθ + tanθ). Rasti më i "
           f"shfrytëzuar: {rs.wall}, kati {SHORT[rs.story]}: bw = {rs.t:.2f} m, VEd' = {f0(rs.V_ed)} kN, VRd,max = "
           f"{f0(rs.VRd_max)} kN → {rs.u:.2f} ≤ 1.0. Asw/s = {rs.Asw_req:.1f} cm²/m → {rs.web} në dy faqe.", size=9.5)
    p(doc, "12.6 Trarët lidhës me armim diagonal (§5.5.3.5)", bold=True)
    cp = rt["check_coupling"]
    dg = cp[~cp.conv_ok]
    if len(dg):
        r = dg.loc[dg.V_ed.idxmax()]
        p(doc, f"VEd ≤ 2 · Asi · fyd · sinα. Trari më i ngarkuar ({lintel_name(r.x, r.y)}, kati {SHORT[r.story]}): "
               f"b×h = {r.b * 100:.0f}×{r.h * 100:.0f} cm, L = {r.L:.2f} m, VEd = {f0(r.V_ed)} kN → Asi = "
               f"{r.Asi_diag:.1f} cm² për diagonale → {int(r.n32_diag)}Ø{int(r.phi_diag)}.", size=9.5)
    p(doc, "12.7 Trarët transferues nën kolonat e reja (§4.4.2.6, projektim me kapacitet)", bold=True)
    tp = DATA / T / "check_transfer.csv"
    if tp.exists():
        tr = pd.read_csv(tp)
        rr = tr.loc[(tr.V_cd / tr.VRd_max).idxmax()]
        p(doc, f"EFd = EF,G + γRd · Ω · EF,E me γRd = 1.0 (q ≤ 3) dhe Ω = q = {s4['q']:.2f} (kufiri i sipërm): trari "
               f"mbetet elastik. Rasti më i rëndë: M = {f0(rr.M_cd)} kNm, V = {f0(rr.V_cd)} kN; seksioni 80×150, d = 1.42 m: "
               f"As = M / (0.9 d fyd) = {rr.As_req:.0f} cm²; VRd,max = b·z·ν1·fcd/2 = {f0(rr.VRd_max)} kN → "
               f"{rr.V_cd / rr.VRd_max:.2f} ≤ 1.0.", size=9.5)
    bp = DATA / T / "check_band.csv"
    if bp.exists():
        bn = pd.read_csv(bp)
        bn["u"] = bn[["V_cd", "V_Ed"]].max(axis=1) / bn.VRd_max
        rb = bn.loc[bn.u.idxmax()]
        p(doc, "12.8 Brezi perimetral dhe brezat: prerja me kapacitet (§5.4.2.2)", bold=True)
        p(doc, "Brezi ndjek buzën e lakuar të soletës, ndaj në model është i ndarë në copa ≈ 1 m. Kontrolli bëhet për "
               "çdo tra të plotë midis dy kolonave: VCd = Vg + γRd · (MRb⁻ + MRb⁺) / lcl, γRd = 1.0 (DCM), MRb nga "
               f"armatura e nevojshme. Rasti më i shfrytëzuar: {rb.section}, kati {SHORT[rb.story]}, lcl = {rb.L_cl:.2f} m, "
               f"Vg = {f0(rb.V_g)} kN, VCd = {f0(rb.V_cd)} kN, VEd (analiza) = {f0(rb.V_Ed)} kN, VRd,max = "
               f"{f0(rb.VRd_max)} kN → {rb.u:.2f} ≤ 1.0; stafa {rb.Asw_req:.1f} cm²/m.", size=9.5)
    p(doc, "12.9 Themeli (EN 1997-1, EN 1998-5)", bold=True)
    rf = rt["s05c"]["raft"]
    rr = rt["s05e"]["raft_rigid"] if "s05e" in rt else None
    p(doc, f"Presioni max nën pllakë (ULS) {rf['p_ENV-ULS']['max']:.0f} kPa kundrejt rezistencës së shtresës 3 "
           f"R/A = {rf['R_A_layer3']:.0f} kPa; ulja max = p(QP)/ks = {rf['settle_mm']['max']:.1f} mm."
      + (f" Kontakti pa tërheqje: e/B = {rr['e_x'] / rr['B_x']:.3f} / {rr['e_y'] / rr['B_y']:.3f} ≤ 1/6, kontakt "
         f"{100 * rr['contact_min']:.0f}%." if rr else ""), size=9.5)
    p(doc, f"Siguria ndaj përmbysjes: Mstab / Mpërmb = {s4['overturning']['X']['ratio']:.1f} (X) dhe "
           f"{s4['overturning']['Y']['ratio']:.1f} (Y) > 1.0.", size=9.5)


def deliverables(doc):
    h(doc, "14. DORËZIMI: DOSJA 'PA design'")
    items = []
    for sub, desc in (("01_Relacioni", "ky relacion (DOCX dhe PDF)"),
                      ("02_ETABS", "modeli ETABS përfundimtar (.EDB) i analizuar dhe eksporti tekst (.e2k)"),
                      ("03_IFC", "modeli analitik/fizik IFC4 (kolona, mure, trarë, breza, soleta, themel) me materialet "
                                 "dhe armimin si veti"),
                      ("04_DWG_Strukturore", "planet K-01 … K-08 (themeli, bodrumet, ±0.00, +6.47, kati tip, nivelet, "
                                             "tabelat e kolonave dhe mureve), DWG dhe DXF"),
                      ("05_DWG_Armimi", "vizatimet e armimit A-01 … A-06, DWG dhe DXF"),
                      ("06_Modeli_3D", "modeli 3D interaktiv HTML (hapet në çdo shfletues)"),
                      ("07_Rezultatet", "tabelat e kontrolleve (CSV) dhe rezultatet e analizës (JSON)"),
                      ("08_Figura", "figurat e relacionit, mbivendosjet me arkitekturën dhe pamjet e modelit")):
        n = 2 if sub == "01_Relacioni" else (len(list((PA / sub).glob("*"))) if (PA / sub).exists() else 0)
        items.append((sub, desc, str(n)))
    table(doc, ["Dosja", "Përmbajtja", "Skedarë"], items, widths=[3.6, 11.4, 1.4])


def main():
    names = ["asdrawn", *[k for k, *_ in PROBES], *[k for k, *_ in LOOP], *SENS, f"{T}_bk"]
    V = {v: load(v) for v in dict.fromkeys(names) if (DATA / v / "results_s04.json").exists()}
    for v in names:                              # probes have only probe.json + results_torsion.json
        if v not in V and (DATA / v / "results_torsion.json").exists():
            V[v] = {"torsion": json.loads((DATA / v / "results_torsion.json").read_text()),
                    "s04": {"rx_ls": 9, "ry_ls": 9}}
    Q = json.loads((DATA / "quantities.json").read_text(encoding="utf-8"))
    rt, s4 = V[T], V[T]["s04"]
    have_bk = [v for v in (T, f"{T}_bk") if "s05e" in V.get(v, {})]
    if have_bk:
        from s05e_backstay_raft import band_needed
        R12.SLAB_T = max(V[v]["s05e"]["slab_000"][d]["t_core_needed"] for v in have_bk for d in "XY")
        R12.BAND = band_needed(R12.slab_envelope(*[V[v]["s05e"]["slab_000"] for v in have_bk]),
                               V[have_bk[0]]["s05e"]["interface_lengths"])
    pr_, dmin, d10 = rls(rt)
    cp = rt["check_coupling"].copy()
    cp["name"] = [lintel_name(x, y) for x, y in zip(cp.x, cp.y)]
    F8.shear_heatmap(T)
    F8.utilisation("asdrawn", T)
    figs = {"concept": fig_concept(), "levels": fig_levels(), "probes": fig_probes(V), "kpi": fig_kpi(V, Q),
            "spectrum": fig_spectrum(s4), "torsion": fig_torsion(V), "drift": R12.fig_drift(s4),
            "elev": fig_elevation(), "coupling": fig_coupling(cp),
            "sens": fig_sensitivity(V) if any(k in V and "s05b" in V[k] for k in SENS) else None,
            "qty": fig_quantities(Q) if T in Q else None, "raft": R12.fig_raft(rt["s05e"]) if "s05e" in rt else None,
            "boundary": R12.fig_boundary(rt["check_boundary"]) if "check_boundary" in rt else None}
    c, w, sh, b5 = rt["check_columns"], rt["check_walls"], rt["check_wall_shear"], rt["s05b"]
    sh = sh.assign(u=sh.V_ed / sh.VRd_max)
    diag = cp[~cp.conv_ok]
    tr = pd.read_csv(DATA / T / "check_transfer.csv")
    bnd = pd.read_csv(DATA / T / "check_band.csv") if (DATA / T / "check_band.csv").exists() else pd.DataFrame()
    n_new = len(NEW)
    passed = ok_all(rt) and tr.ok.all() and dmin >= 1.0 and s4["drift_max_pd"] <= 0.005
    qa, qt = Q["asdrawn"], Q.get(T, Q["asdrawn"])

    doc = new_doc()
    cover(doc, figs)
    h(doc, "PËRMBAJTJA")
    toc(doc)
    page_break(doc)

    # 1 ------------------------------------------------------------------------------------------------ summary
    h(doc, "1. PËRMBLEDHJE")
    note(doc, ("Përfundimi: me skemën A, TOWER 21 plotëson të gjitha kontrollet e SSH EN 1998-1 (DCM), "
               "SSH EN 1992-1-1 dhe SSH EN 1997-1 të kryera në këtë studim. " if passed else
               "Përfundimi: zgjidhja NUK i plotëson ende të gjitha kontrollet - shih kapitujt 7-10. ") +
         "Struktura është vendosur brenda arkitekturës: planimetritë, hapësirat, fasada dhe parkimi nuk ndryshojnë. "
         f"Fasada ka pilastra të gjelbër që arkitektura i vizaton tashmë; në {n_new} prej tyre, bosh në DWG, vendosen "
         "kolona të reja. Ndryshimi i vetëm i dukshëm është brezi perimetral 30 cm nën soletë në buzë të fasadës.")
    fig(doc, figs["kpi"], "Me një shikim: projekti origjinal (DWG) dhe skema A.", width=17)
    table(doc, ["", "Projekti origjinal (DWG)", "Skema A (përfundimtare)"], [
        ("Elementet vertikale", "bërthamë + 31 kolona", f"bërthamë + {len(S2.GEO['columns'])} kolona "
                                                         f"({n_new} të reja në pilastra)"),
        ("r/ls (kati më i dobët, ≥ 1.0)", f2(min(V['asdrawn']['s04']['rx_ls'], V['asdrawn']['s04']['ry_ls'])), f2(dmin)),
        ("Faktori i sjelljes q", "1.60", f"{s4['q']:.2f}"),
        ("Periodat X / Y / rrotullim (s)", "3.01 / 3.48 / 4.04", f"{s4['T_x']:.2f} / {s4['T_y']:.2f} / {s4['T_tors']:.2f}"),
        ("Zhvendosja relative max me P-Δ", "4.8‰", f"{s4['drift_max_pd'] * 1000:.1f}‰"),
        ("Kontrollet e elementeve", "Jo", "Po" if ok_all(rt) and tr.ok.all() else "Jo"),
        ("Beton / çelik (m³ / t)", f"{f0(qa['concrete_total'])} / {f0(qa['steel_total'])}",
         f"{f0(qt['concrete_total'])} / {f0(qt['steel_total'])}")], widths=[5.6, 5, 5.8])
    page_break(doc)

    # 2 ------------------------------------------------------------------------------------ overlay with architecture
    h(doc, "2. ARKITEKTURA DHE STRUKTURA: MBIVENDOSJA")
    p(doc, "Të 7 planet e arkitekturës (4 bodrume, kati 0, kati tip +6.475 dhe kati tip me tërheqje +9.975) u "
           "mbivendosën me strukturën e DWG-së në të njëjtat koordinata (boshtet 1 dhe 7). Nga krahasimi:", align="justify")
    bullets(doc, [
        "Bërthama (shkallët dhe ashensorët) është e njëjtë në çdo kat: mbetet me konturin e vizatuar, mure 40 cm.",
        "Muret e korridoreve dhe të apartamenteve ndryshojnë midis katit 0 dhe kateve tip, dhe midis dy kateve tip: "
        "mure të reja b.a. aty do të ndryshonin arkitekturën, prandaj nuk përdoren.",
        f"Fasada ka pilastra të gjelbër (gjysmë-cilindra R ≈ 0.6 m). 17 kanë kolonë brenda; {n_new + 1} të tjerë janë "
        "bosh nga kati 0 deri në çati; prerja e arkitektit i vizaton si beton të plotë.",
        "Në bodrume këta pilastra bien mbi vende parkimi: kolonat e reja fillojnë mbi ±0.00, mbi trarë transferues.",
        "Prerja e arkitektit tregon breza të gjelbër 2.6 m të lartë në fasadë te soletat e kateve 1, 9, 10, 16, 17 dhe "
        "21: pas tyre fshihen breza betoni 60×140 pa u dukur."])
    fig(doc, figs["levels"], "E njëjta strukturë mbi planet e arkitekturës: kati me tërheqje, kati 0 dhe bodrumet.",
        width=17)
    table(doc, ["Elementi", "Skema A", "Ndryshim në arkitekturë"], [
        ("Bërthama", "4 kuti b.a., mure 40 cm (45 cm në përdhe, +5 cm nga holli), kontur si DWG; C60/75 → C45/55; "
         "W10, W11 brenda shahtit të ashensorëve: ndarje jo-mbajtëse", "5 cm në përdhe"),
        ("Trarët mbi dyert e bërthamës", "brenda murit mbi derë: 130 cm (kati tip), 200 cm (P, K10, K17), 80 cm (bodrume)",
         "asnjë"),
        ("Trarët mbi korridorin e bërthamës", "5 copë, 80 cm: nën to mbeten 2.60 m", "tavan i varur në korridor"),
        ("Kolonat e fasadës", f"{17 + n_new} kolona Ø100 (Ø110 në bodrume, sipas kontrollit): gjysma e jashtme brenda "
                              "pilastrit, pjesa e brendshme 40 cm si kolonat Ø80 të DWG", "asnjë"),
        ("Kolonat e brendshme", "14 kolona Ø80 si DWG", "asnjë"),
        ("Brezi perimetral", "100×70 në buzë të soletës: 30 cm nën soletën 40 cm", "30 cm nën soletë në buzë"),
        ("Brezat e thellë", "60×140 te K01, K09, K10, K16, K17, K21, pas brezave të gjelbër", "asnjë"),
        ("Trarët transferues", f"{len(S2.GEO['transfer'])} × 80×150 në tavanin e bodrumit -1 (mbi parkim 2.35 m)",
         "asnjë në plan"),
        ("Soletat, themeli", "kasetë 40 cm, bodrumet 20 cm, pllakë 2.50 m si DWG", "asnjë")], widths=[4.2, 8.4, 3.8])
    page_break(doc)

    # 3 ------------------------------------------------------------------------------------ design loop
    h(doc, "3. SI U ARRIT ZGJIDHJA: PROVAT DHE CIKLI I PROJEKTIMIT")
    p(doc, "Kushti kryesor i EC8 për këtë plan trefletësh është rezistenca ndaj rrotullimit r/ls ≥ 1.0; pa të, "
           "ndërtesa quhet 'fleksibël në përdredhje' dhe q bie në 1.6 (forca rreth 65% më të mëdha). Çdo masë u provua "
           "në ETABS (analizë modale + llogaritje e drejtpërdrejtë e r/ls kat pas kati):", align="justify")
    table(doc, ["Prova", "Çfarë u shtua", "r/ls min", "Ndryshim i dukshëm"],
          [(k, d, f2(rls(V[k])[1]), vis) for k, d, vis in PROBES if k in V], widths=[1.8, 9.2, 1.8, 3.6], size=8)
    fig(doc, figs["probes"], "Masat e fshehura e çojnë r/ls deri në ~0.95; brezi perimetral 30 cm nën soletë e çon mbi "
                             "1.0 me rezervë.", width=16.5)
    p(doc, "Pas zgjedhjes, modeli i plotë u analizua me të gjitha kontrollet. Ku diçka nuk kalonte, u bë ndryshimi më i "
           "vogël i mundshëm dhe analiza u përsërit:", align="justify")
    table(doc, ["Cikli", "Ndryshimi", "r/ls", "Zhvendosja", "νd kolona", "Transferuesit", "Gjithçka OK"],
          loop_rows(V), widths=[1.2, 6.4, 1.3, 1.8, 1.8, 2.2, 1.7], size=8, status_col=6)
    page_break(doc)

    # 4 -------------------------------------------------------------------------------------- basis
    h(doc, "4. TË DHËNAT DHE BAZA E PROJEKTIMIT")
    table(doc, ["Parametri", "Vlera"], [
        ("Ndërtesa", "21 kate mbi tokë + 4 bodrume; tarraca +79.27 m; plan trefletësh ~932 m²/kat"),
        ("Lartësitë e kateve", "bodrumet 2.97-3.85 m, përdhe 6.47 m, 18 kate 3.50 m, 2 kate 4.90 m"),
        ("Themeli", "pllakë 2.50 m, kuota e sipërme -12.77 m, mbi shtresën 3 (zhavorr i ngjeshur)"),
        ("Kodet", "SSH EN 1990, 1991, 1992-1-1, 1992-1-2 (R120), 1997-1, 1998-1 (DCM), 1998-5"),
        ("Sizmiciteti", "agR = 0.294 g, γI = 1.0, toka C: S = 1.15, TB / TC / TD = 0.20 / 0.60 / 2.00 s, β = 0.20"),
        ("Sistemi strukturor", f"{s4['system']}: muret marrin {100 * min(s4['wall_share'].values()):.0f}% të forcës "
                               f"në bazë, koeficienti i lidhjes {min(s4['coupling_ratio'].values()):.2f}"),
        ("Faktori i sjelljes", f"q = q0 · kw · 0.8 = {s4['q0']:.2f} × {s4['kw']:.2f} × 0.8 = {s4['q']:.2f}"),
        ("Efekti P-Δ", f"θmax = {s4['theta_max']:.3f} → 1/(1-θ) = {s4['amp_required']:.3f}; përdorur {s4['amp_in_model']:.2f}"),
        ("Materialet", "C45/55 - C60/75 mure e kolona, C35/45 soleta, trarë, themel; çelik B500C"),
        ("Ngarkesat", "G sipas modelit + 2.0 / 1.5 kN/m² shtresa / ndarëse; Q = 2.0 (banim), 5.0 (dyqane), 2.5 "
                      "(parkim) kN/m²; fasada 3.5 kN/m; era vb0 = 30 m/s; masa sizmike G + ψ2Q")], widths=[4, 12.4])
    fig(doc, figs["spectrum"], "Spektri elastik dhe spektrat e projektimit me periodat e skemës A.", width=16.5)
    page_break(doc)

    # 5 -------------------------------------------------------------------------------------- analytical model
    h(doc, "5. MODELI ANALITIK NË ETABS")
    p(doc, "Modeli 3D u ndërtua i plotë me skripte nga gjeometria e DWG-së dhe e arkitekturës (ETABS 22.5, kN-m), nga "
           "themeli deri në tarracë: 25 nivele.", align="justify")
    table(doc, ["Elementi", "Si modelohet", "Numri"], [
        ("Kolonat", "frame rrethore; të rejat P fillojnë mbi trarët transferues në ±0.00",
         f"{len(S2.GEO['columns'])} ({n_new} nga ±0.00)"),
        ("Muret e bërthamës", "shell (wall), etiketa 'pier' A-D: çdo kuti një seksion i përbërë",
         f"{len(S2.GEO['core_walls'])} mure × 25"),
        ("Trarët e bërthamës", "frame të varur nga soleta, thellësi sipas katit (80-200 cm), 0.2 EI",
         f"{len(S2.GEO['core_beams'])} × 25"),
        ("Brezi perimetral / brezat", "frame 100×70 / 60×140 të varur nga soleta, përgjatë buzës (0.6 m brenda)",
         f"{sum(len(pl) - 1 for pl in S2.GEO['band'])} segmente / kat"),
        ("Trarët transferues", "frame 80×150 të varur nga soleta ±0.00", str(len(S2.GEO["transfer"]))),
        ("Trarët 70×40", "frame brenda soletës, 0.5 EI, gjysma e peshës", f"{len(S2.GEO['plans']['typ']['beams'])} / kat tip"),
        ("Soletat", "shell kasetë 40 cm / 20 cm, diafragmë gjysmë e ngurtë", "25"),
        ("Themeli dhe toka", "pllakë 2.50 m mbi susta ks = 20 000 kN/m³; muret e bodrumit me susta anësore", "1 pllakë"),
        ("Ngurtësia e çarë", "0.5 EI / 0.5 GA mure e kolona (EC8 §4.3.1(7)); soleta 0.25 në përkulje", "gjithë modeli"),
        ("Analiza", "modale Ritz 60 moda, spektrale CQC, kombinimet EN 1990, P-Δ, ekscentricitet ±5%", "gjithë modeli")],
          widths=[4, 9.4, 3])
    fig(doc, figs["elev"], "Përmasat dhe klasat e betonit sipas lartësisë.", width=17)
    if (FIGS / f"model_3d_{T}.png").exists():
        fig(doc, FIGS / f"model_3d_{T}.png", "Modeli 3D në ETABS i skemës A.", width=11)
    page_break(doc)

    # 6 -------------------------------------------------------------------------------------- global behaviour
    h(doc, "6. SJELLJA GLOBALE")
    md = s4["modes"][:3]
    table(doc, ["Moda", "T (s)", "UX", "UY", "RZ", "Lloji"],
          [(m["Mode"], f"{m['Period']:.2f}", f"{m['UX']:.2f}", f"{m['UY']:.2f}", f"{m['RZ']:.2f}",
            "rrotullim" if m["RZ"] >= max(m["UX"], m["UY"]) else "lëkundje anash") for m in md],
          widths=[1.5, 1.8, 1.8, 1.8, 1.8, 4])
    table(doc, ["Madhësia", "Vlera", "Kufiri / komenti", "Plotëson"], [
        ("r/ls nga periodat", f"{pr_:.2f}", "≥ 1.0", "Po" if pr_ >= 1 else "Jo"),
        ("r/ls i drejtpërdrejtë: min / K10", f"{dmin:.2f} / {d10:.2f}", "≥ 1.0 në çdo kat", "Po" if dmin >= 1 else "Jo"),
        ("Forca prerëse në bazë X / Y", f"{f0(s4['V_base']['X'])} / {f0(s4['V_base']['Y'])} kN",
         f"modale / forcat anësore ({f0(s4['Fb_X'])} / {f0(s4['Fb_Y'])} kN) = {s4['ratio_modal_LFM_X']:.2f} / "
         f"{s4['ratio_modal_LFM_Y']:.2f} ≥ 0.85",
         "Po" if min(s4["ratio_modal_LFM_X"], s4["ratio_modal_LFM_Y"]) >= 0.85 else "Jo"),
        ("Zhvendosja relative ν·dr/h max", f"{s4['drift_max'] * 1000:.1f}‰ (me P-Δ {s4['drift_max_pd'] * 1000:.1f}‰)",
         "≤ 5‰", "Po" if s4["drift_max_pd"] <= 0.005 else "Jo"),
        ("θ max", f"{s4['theta_max']:.3f}", "≤ 0.20 (me 1/(1-θ))", "Po" if s4["theta_max"] <= 0.2 else "Jo"),
        ("Siguria ndaj përmbysjes X / Y", f"{s4['overturning']['X']['ratio']:.1f} / {s4['overturning']['Y']['ratio']:.1f}",
         "> 1.0", "Po")], widths=[5.8, 3.8, 4.6, 2.2], status_col=3)
    fig(doc, figs["torsion"], "Rezistenca ndaj rrotullimit kat pas kati.", width=16)
    fig(doc, figs["drift"], "Zhvendosja relative e kateve, koeficienti θ dhe forca prerëse sizmike sipas lartësisë.",
        width=17)
    page_break(doc)

    # 7 -------------------------------------------------------------------------------------- member checks
    h(doc, "7. KONTROLLI I ELEMENTEVE")
    cs, cb = c[c.group == "std"], c[c.group == "big"]
    table(doc, ["Elementi", "Rezultati", "Kufiri", "Plotëson"], [
        ("Kolonat e brendshme: νd max", f"{cs.nu_d.max():.2f}", "≤ 0.65 (DCM)", "Po" if cs.ok.all() else "Jo"),
        ("Kolonat e fasadës: νd max", f"{cb.nu_d.max():.2f}", "≤ 0.65 (DCM)", "Po" if cb.ok.all() else "Jo"),
        ("Bërthama: νd / armimi skajor max", f"{w.nu_d.max():.2f} / {100 * w.rho_b.max():.1f}%", "≤ 0.40 / ≤ 4%",
         "Po" if w.ok.all() else "Jo"),
        ("Muret: VEd'/VRd,max max", f"{sh.u.max():.2f} ({sh.loc[sh.u.idxmax(), 'wall']}, "
                                    f"{SHORT[sh.loc[sh.u.idxmax(), 'story']]})", "≤ 1.0", "Po" if b5["wall_shear_ok"] else "Jo"),
        ("Trarët e bërthamës", f"{len(diag)} raste me armim diagonal" +
         (f", max {int(diag.n32_diag.max())}Ø{int(diag.phi_diag.max())}" if len(diag) else ""), "≤ 8 (12) shufra / diag.",
         "Po" if b5["coupling_ok"] else "Jo"),
        ("Trarët 70×40, brezi, brezat (EC2, DCM)", "pa gabime" if b5["beams_ok"] else "me gabime", "pa paralajmërime ETABS; As ≤ 4%",
         "Po" if b5["beams_ok"] else "Jo"),
        ("Brezi 100×70 dhe brezat 60×140: prerja me kapacitet (çdo tra midis dy kolonave)",
         f"V/VRd,max max {(bnd[['V_cd', 'V_Ed']].max(axis=1) / bnd.VRd_max).max():.2f}" if len(bnd) else "-", "≤ 1.0",
         "Po" if (len(bnd) and bnd.ok.all()) else "Jo"),
        ("Trarët transferues (kapacitet, Ω = q)", f"V/VRd,max max {(tr.V_cd / tr.VRd_max).max():.2f}; As max "
                                                  f"{tr.As_req.max():.0f} cm²", "≤ 1.0 / ≤ 4%", "Po" if tr.ok.all() else "Jo")],
          widths=[6.2, 4.6, 3.6, 2], status_col=3)
    fig(doc, FIGS / f"utilisation_asdrawn_{T}.png", "Projekti origjinal (e kuqe) kundrejt skemës A (jeshile).", width=17)
    fig(doc, FIGS / f"shear_map_{T}.png", "Shfrytëzimi në prerje i çdo muri në çdo kat (VEd'/VRd,max).", width=15)
    fig(doc, figs["coupling"], "Forca prerëse në trarët e bërthamës.", width=16)
    page_break(doc)

    # 8 -------------------------------------------------------------------------------------- reinforcement
    h(doc, "8. ARMIMI I STRUKTURËS")
    p(doc, "Armimi është ai që kalon kontrollet e kapitullit 7, i grupuar në të njëjtat breza katesh si vizatimet "
           "(K-07, K-08, A-01 … A-06): për çdo brez merret rasti më i rëndë. Mbulesa: 35 mm kolona dhe mure, 30 mm "
           "trarë, 50 mm themeli. Çeliku B500C.", align="justify")
    p(doc, "8.1 Kolonat", bold=True)
    table(doc, ["Grupi", "Katet", "Seksioni", "Armimi gjatësor", "Armimi tërthor", "νd max", "ρ"], col_schedule(),
          widths=[3.6, 2.3, 2.4, 2.0, 3.3, 1.3, 1.2], size=7.5)
    p(doc, "8.2 Muret e bërthamës", bold=True)
    table(doc, ["Kutia", "Katet", "Trashësia", "ρ skajor", "Vertikale (2 faqe)", "Horizontale (2 faqe)", "νd"],
          wall_schedule(), widths=[1.8, 2.3, 2.4, 1.6, 3.2, 3.4, 1.2], size=7.5)
    p(doc, "8.3 Trarët e bërthamës", bold=True)
    table(doc, ["Trari", "Lloji", "b×h (cm)", "L (m)", "VEd max (kN)", "Armimi diagonal", "Armimi gjatësor", "OK"],
          lintel_schedule(cp), widths=[1.4, 3.0, 2.0, 1.2, 1.8, 4.0, 2.6, 0.9], size=7, status_col=7)
    p(doc, "8.4 Trarët, brezi perimetral, brezat dhe trarët transferues", bold=True)
    table(doc, ["Tipi", "As sipër mes. / max (cm²)", "Shufra sipër", "As poshtë mes. / max (cm²)", "Shufra poshtë",
                "Stafa (cm²/m)", "OK"], beam_schedule(rt["check_beams"]),
          widths=[3.6, 2.6, 2.0, 2.6, 2.0, 1.8, 1.0], size=7.5, status_col=6)
    p(doc, f"Trarët transferues projektohen me kapacitet (12.7): As max {tr.As_req.max():.0f} cm², stafa "
           f"{tr.Asw_req.max():.1f} cm²/m; detajet në A-04.", size=9, italic=True)
    p(doc, "8.5 Skajet e mureve në zonën kritike", bold=True)
    rows = []
    for (box, st), g in (rt["check_boundary"].groupby(["box", "story"], sort=False) if "check_boundary" in rt else []):
        g = g.dropna(subset=["mu"])
        if not len(g):
            continue
        k = g.lc.idxmax()
        rows.append((box, SHORT[st], f"{g.lc.max():.2f} m", g.loc[k, "hoop"], f"{g.omega_wd.max():.2f}",
                     f"{g.mu.min():.1f}", f"{100 * g.t_conf.min():.0f} / {100 * g.t_needed.max():.0f} cm",
                     "Po" if g.ok.all() else "Jo"))
    table(doc, ["Muri", "Kati", "lc max", "Stafa", "ωwd", "μφ min", "t / t nevojshme", "Plotëson"], rows,
          widths=[1.4, 1.2, 1.8, 2, 1.4, 1.6, 3, 1.8], size=7.5, status_col=7)
    rf = rt["s05c"]["raft"]
    p(doc, "8.6 Themeli dhe soleta ±0.00", bold=True)
    table(doc, ["Elementi", "Armimi", "Komenti"], [
        ("Pllaka e themelit 2.50 m", f"rrjetë bazë {rf['As_base']:.1f} cm²/m në çdo faqe dhe drejtim; lokalisht deri "
                                     f"{rf['As_req_bot']:.0f} cm²/m", "shtesat në A-05"),
        ("Prerja në pllakë", f"maks. lokal {f0(rf['V_max'])} kN/m kundrejt VRd,c {f0(rf['VRd_c'])} kN/m",
         "stafa prerjeje nën bërthamë dhe kolona ku VEd > VRd,c"),
        ("Soleta ±0.00", f"{100 * R12.SLAB_T:.0f} cm në brez {R12.BAND:.0f} m rreth bërthamës", "kunja dhe kolektorë: 9.3")],
          widths=[4, 7.4, 5])

    # 9 -------------------------------------------------------------------------------------- extra checks
    h(doc, "9. VERIFIKIME SHTESË")
    r5e = rt.get("s05e")
    p(doc, "9.1 Zhvendosjet me efektin P-Δ", bold=True)
    dr = pd.DataFrame(s4["drifts"])
    w0, w1 = dr.loc[dr.dr_nu_h.idxmax()], dr.loc[dr.dr_nu_h_pd.idxmax()]
    table(doc, ["", "ν·dr/h max", "Kati", "θ i katit", "Kufiri", "Plotëson"], [
        ("Pa P-Δ", f"{w0.dr_nu_h * 1000:.2f}‰", SHORT[w0.story] + " " + w0.dir, f"{w0.theta:.3f}", "5‰",
         "Po" if w0.dr_nu_h <= 0.005 else "Jo"),
        ("Me P-Δ: × 1/(1-θ) ku θ > 0.1", f"{w1.dr_nu_h_pd * 1000:.2f}‰", SHORT[w1.story] + " " + w1.dir,
         f"{w1.theta:.3f}", "5‰", "Po" if w1.dr_nu_h_pd <= 0.005 else "Jo")], widths=[6, 2.2, 2, 1.8, 1.6, 1.8],
          status_col=5)
    if r5e:
        backstay_and_raft(doc, rt, r5e, V, have_bk)
    if figs["boundary"]:
        p(doc, "9.4 Duktiliteti i skajeve të mureve", bold=True)
        fig(doc, figs["boundary"], "Duktiliteti i lakimit në skajet e mureve (kërkohet μφ ≥ 2q0 - 1).", width=17)
    extra_checks_tail(doc, rt)
    nonlinear_checks(doc)

    # 10 ------------------------------------------------------------------------------------- sensitivity
    if figs["sens"]:
        h(doc, "10. NDJESHMËRIA")
        p(doc, "Zgjidhja u kontrollua me supozime më të pafavorshme për ngurtësinë dhe tokën; çdo rast është analizë e "
               "plotë në ETABS me të gjitha kontrollet e elementeve.", align="justify")
        fig(doc, figs["sens"], "Rezistenca ndaj rrotullimit në rastet e ndjeshmërisë (kufiri 1.0).", width=16)
        rows = [("Modeli bazë (realist)", f2(pr_), f2(dmin), f"{s4['drift_max_pd'] * 1000:.1f}‰", "Po" if ok_all(rt) else "Jo")]
        for v, lab in SENS.items():
            if v in V and "s05b" in V[v]:
                a, b, _ = rls(V[v])
                rows.append((lab, f2(a), f2(b) if b else "-", f"{V[v]['s04']['drift_max_pd'] * 1000:.1f}‰",
                             "Po" if ok_all(V[v]) else "Jo"))
        table(doc, ["Rasti", "r/ls nga periodat", "r/ls i drejtpërdrejtë min", "Zhvendosja max me P-Δ", "Kontrollet"],
              rows, widths=[6, 2.6, 3.2, 2.6, 2], status_col=4)

    # 11 ------------------------------------------------------------------------------------- what the architect gets
    h(doc, "11. ÇFARË DUHET TË DIJË ARKITEKTI")
    bullets(doc, [
        "Brezi perimetral 100×70: buza e soletës bëhet 70 cm (30 cm nën soletë) në gjithë perimetrin e kateve 1-20. Në "
        "katet me tërheqje ndodhet nën buzën e tarracës; në katet pa tërheqje mbi xhamat (mund të fshihet në tavan "
        "ose në kutinë e perdeve).",
        "Trarët mbi korridorin e bërthamës janë 80 cm: nën ta mbeten 2.60 m nga dyshemeja e përfunduar.",
        "Në katin përdhe (6.47 m) muret e bërthamës janë 45 cm: faqja nga holli del 5 cm.",
        "Muret W10 dhe W11 brenda shahtit të ashensorëve janë ndarje jo-mbajtëse (ndarëse çeliku midis ashensorëve, "
        "murature e zjarrdurueshme EI 120 drejt shahtit të instalimeve).",
        "Kolonat e fasadës Ø100: gjysma e jashtme mbush pilastrin, pjesa e brendshme del 40 cm si kolonat e DWG.",
        "Trarët transferues 80×150 në tavanin e bodrumit -1: nën ta mbeten 2.35 m mbi parkim.",
        "Pilastri P14 (maja e krahut verior) mbetet dekorativ, si dy pilastrat e katit tip që nuk zbresin në katin 0.",
        "Brezat 60×140 te katet 1, 9, 10, 16, 17 dhe 21 fshihen pas brezave të gjelbër që arkitektura ka tashmë."])

    # 12 ------------------------------------------------------------------------------------- the math
    math_chapter(doc, rt, s4)

    # 13 ------------------------------------------------------------------------------------- quantities + open
    h(doc, "13. SASITË E MATERIALEVE DHE ÇFARË MBETET")
    if figs["qty"]:
        fig(doc, figs["qty"], "Betoni dhe çeliku sipas elementeve (pa çelikun e soletave).", width=17)
    keys = list(dict.fromkeys([*qt["concrete"], *qt["steel"], *qa["concrete"]]))
    table(doc, ["Elementi", "Beton DWG", "Beton A", "Çelik DWG", "Çelik A"],
          [(k, f0(qa["concrete"].get(k, 0)), f0(qt["concrete"].get(k, 0)), f0(qa["steel"].get(k, 0)),
            f0(qt["steel"].get(k, 0))) for k in keys] +
          [("Gjithsej (m³ / t)", f0(qa["concrete_total"]), f0(qt["concrete_total"]), f0(qa["steel_total"]),
            f0(qt["steel_total"]))], widths=[5.6, 2.6, 2.6, 2.6, 2.6])
    p(doc, "Punë që mbeten para nënshkrimit", bold=True)
    bullets(doc, [
        "Arkitekti konfirmon brezin perimetral 30 cm nën soletë dhe tavanin e korridorit të bërthamës (kapitulli 11).",
        "Detajimi i plotë i shufrave (forma, gjatësi, mbivendosje) në projektin e zbatimit; nyjet brez-kolonë.",
        "Raporti gjeoteknik përfundimtar (ulja, parametrat e tokës).",
        "Shqyrtimi dhe nënshkrimi nga inxhinieri i licencuar."])
    deliverables(doc)
    p(doc, "Ky relacion është studim analitik, i përgatitur me ETABS dhe skripte llogaritëse. Nuk është projekt "
           "zbatimi; çdo dimension dhe armim duhet të shqyrtohet dhe të miratohet nga inxhinieri i licencuar përpara "
           "përdorimit.", italic=True, size=9)
    out = PA / "01_Relacioni" / "Relacion_Projekti_PA_TOWER21.docx"
    out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(out)
    print("pages:", to_pdf(out), out)



def backstay_and_raft(doc, rt, r5e, V, have_bk):
    figs_raft = R12.fig_raft(r5e)
    p(doc, "9.2 Kontakti i themelit me tokën (pa tërheqje)", bold=True)
    rr = r5e["raft_rigid"]
    table(doc, ["Madhësia", "Vlera", "Komenti"], [
        ("Ngarkesa vertikale G + ψ2Q - nënpresioni", f"{f0(rr['N'])} kN", "SLS-QP"),
        ("Ekscentriciteti e / gjatësia e pllakës", f"X {rr['e_x'] / rr['B_x']:.3f} / Y {rr['e_y'] / rr['B_y']:.3f}",
         "≤ 1/6 = kontakt i plotë"),
        ("Pjesa në kontakt, rasti më i keq", f"{100 * rr['contact_min']:.0f}%", "pllaka + bodrumi si kuti e ngurtë"),
        ("Presioni max (sizmik, kuti e ngurtë)", f"{rr['p_max']:.0f} kPa",
         f"rezistenca e shtresës 3: {rt['s05c']['raft']['R_A_layer3']:.0f} kPa")], widths=[6, 4.4, 6])
    fig(doc, figs_raft, "Presioni nën pllakë në rastin më të pafavorshëm, me tokë që nuk merr tërheqje.", width=12)
    p(doc, "9.3 Soleta ±0.00 dhe kolektorët", bold=True)
    sl_, il = R12.slab_envelope(*[V[v]["s05e"]["slab_000"] for v in have_bk]), r5e["interface_lengths"]
    table(doc, ["", "Drejtimi X", "Drejtimi Y"], [
        ("Forca që soleta ±0.00 ia jep mureve të bodrumit", f"{f0(sl_['X']['V_analysis'])} kN", f"{f0(sl_['Y']['V_analysis'])} kN"),
        ("Forca e projektimit × γd = 1.3", f"{f0(sl_['X']['V_design'])} kN", f"{f0(sl_['Y']['V_design'])} kN"),
        ("Trashësia e nevojshme pranë bërthamës", f"{100 * sl_['X']['t_core_needed']:.0f} cm",
         f"{100 * sl_['Y']['t_core_needed']:.0f} cm"),
        ("Kunjat te bërthama / te muret e bodrumit", f"{sl_['X']['As_dowel_core']:.0f} / {sl_['X']['As_dowel_perim']:.0f} cm²/m",
         f"{sl_['Y']['As_dowel_core']:.0f} / {sl_['Y']['As_dowel_perim']:.0f} cm²/m"),
        ("Kolektorët", f"{sl_['X']['As_tie_cm2']:.0f} cm²", f"{sl_['Y']['As_tie_cm2']:.0f} cm²")], widths=[7.6, 4.4, 4.4])
    bullets(doc, R12.slab000_text(sl_, il))


def extra_checks_tail(doc, rt):
    wt = rt.get("check_web_thickness", pd.DataFrame({"ok": []}))
    p(doc, f"Trashësia minimale e shpirtit të mureve (≥ hs/20): {int(wt.ok.sum())}/{len(wt)} kontrolle në rregull.",
      size=9.5)
    s5d = DATA / T / "results_s05d.json"
    if s5d.exists():
        d5 = json.loads(s5d.read_text(encoding="utf-8"))
        p(doc, "9.5 Rezistenca ndaj zjarrit R120 (EN 1992-1-2, tabelat) dhe lidhjet e integritetit", bold=True)
        table(doc, ["Elementi", "Kërkohet (bmin / a, mm)", "Ka (mm)", "Plotëson"],
              [(r["element"], r["req"], r["prov"], "Po" if r["ok"] else "Jo") for r in d5[T]],
              widths=[7.4, 3.6, 3.2, 2.2], size=8, status_col=3)
        ti = d5["ties"]
        p(doc, f"Lidhjet e integritetit (EN 1991-1-7, EN 1992-1-1 §9.10): tërheqja e brendshme {ti['Ti']:.0f} kN → "
               f"{ti['As_i']:.1f} cm², perimetrike {ti['Tp']:.0f} kN → {ti['As_p']:.1f} cm² (e mbuluar nga brezi "
               f"perimetral), vertikale {ti['Nv']:.0f} kN → {ti['As_v']:.1f} cm² për kolonë.", size=9.5)


def nonlinear_checks(doc):
    """9.6 construction stages with creep / shrinkage (z15) and 9.7 pushover N2 (z16), when their results exist."""
    yes = lambda b: "Po" if b else "Jo"  # noqa: E731
    fs, fp = DATA / T / "results_stages.json", DATA / T / "results_pushover.json"
    if fs.exists():
        r = json.loads(fs.read_text(encoding="utf-8"))
        rc, top = r["recheck"], r["top_mm"]
        p(doc, "9.6 Fazat e ndërtimit me zvarritje dhe tkurrje (EN 1992-1-1 §3.1.4, EN 1992-1-1 Shtojca B)", bold=True)
        p(doc, f"Modeli u ndërtua në ETABS kat pas kati ({r['stages']} faza: çdo kat 7 ditë me peshën e vet, pastaj "
               "përfundimet, ndarjet, fasada dhe dheu, pastaj ngarkesa e përhershme e banimit ψ2Q deri në 10 000 ditë "
               "≈ 27 vjet). Betoni ka zvarritje dhe tkurrje sipas EN 1992-1-1 (RH 60%, çimento klasa N). Rezultati "
               "krahasohet me analizën e zakonshme ku e gjithë godina ngarkohet në një hap.", size=9.5, align="justify")
        lab = {"core": "bërthama", "new": "kolonat e reja P", "col": "kolonat e brendshme"}
        table(doc, ["Ulja vertikale në majë (K21)", "Linear, një hap", "Me faza + 27 vjet",
                    "Pas përfundimit të strukturës", "Pas ndarjeve"],
              [(lab[k], f"{v['lin']:.0f} mm", f"{v['cs']:.0f} mm", f"{v['after']:.0f} mm", f"{v['part']:.0f} mm")
               for k, v in top.items()], widths=[4.4, 2.6, 2.8, 3.6, 2.6])
        w = r["diff_worst"]
        table(doc, ["Kontrolli", "Vlera", "Kufiri", "Plotëson"], [
            ("Ulja diferenciale pas ndarjeve (δ/L max, EN 1992-1-1 §7.4.1(5))",
             f"1/{1 / r['diff_ratio_max']:.0f} ({w['d_part_mm']:.0f} mm në {w['L']:.1f} m)", "≤ 1/500",
             yes(r["diff_ok"])),
            ("Trarët transferues: V / VRd,max me forcat e fazave", f2(rc["transfer_V_over_VRdmax"]), "≤ 1.0",
             yes(rc["transfer_V_over_VRdmax"] <= 1)),
            ("Trarët transferues: As e nevojshme / As max", f2(rc["transfer_As_over_Asmax"]), "≤ 1.0",
             yes(rc["transfer_As_over_Asmax"] <= 1)),
            ("Brezi dhe brezat: V / VRd,max me forcat e fazave", f2(rc["band_V_over_VRdmax"]), "≤ 1.0",
             yes(rc["band_V_over_VRdmax"] <= 1)),
            ("Kolonat: νd max me rishpërndarjen nga zvarritja", f2(rc["column_nu_d"]), "≤ 0.65",
             yes(rc["column_nu_d"] <= 0.65))], widths=[7.6, 4.0, 2.2, 2.2], status_col=3)
        if not r["diff_ok"]:
            bullets(doc, [
                f"Ulja diferenciale më e madhe është te kolona e brendshme {w['L']:.1f} m nga bërthama, në katet e "
                f"sipërme: {w['d_part_mm']:.0f} mm pas vendosjes së ndarjeve (1/{1 / r['diff_ratio_max']:.0f}), pak mbi "
                "1/500. Kolona e ngarkuar shumë zvarritet më shumë se bërthama. Llogaritja është në anën e sigurt: ETABS "
                "nuk e merr parasysh hekurin e kolonës, që e frenon zvarritjen (zakonisht 10-20%).",
                f"Masat, pa ndryshim në strukturë: (1) kompensim i niveleve gjatë ndërtimit: kallëpi i kolonave të "
                f"brendshme ngrihet sipas uljes diferenciale pas përfundimit të strukturës (deri {r['diff_struct_mm']:.0f}"
                " mm në katet e sipërme), kështu soletat mbeten në nivel; (2) ndarjet pranë bërthamës me fugë "
                "elastike ≥ 10 mm në krye."])
        fig(doc, ROOT / "figures" / f"rPA_stages_{T}.png",
            "Shkurtimi vertikal sipas lartësisë dhe ulja diferenciale pas përfundimit të strukturës.", width=16)
    if fp.exists():
        r = json.loads(fp.read_text(encoding="utf-8"))
        p(doc, "9.7 Analiza jolineare statike (pushover, EN 1998-1 §4.3.3.4.2 dhe Shtojca B)", bold=True)
        p(doc, "Mbi ±0.00 u vendosën nyje plastike: muret e bërthamës me fibra P-M3 dhe armimin e projektuar në zonën "
               "kritike h_cr (katet 0-2, sipër muret janë projektuar të mbeten elastike); trarët lidhës të bërthamës me "
               "nyje M3 nga armimi ynë (diagonal ose i zakonshëm, ASCE 41-17 Tab. 10-19); kolonat me nyje P-M2-M3 "
               "(ASCE 41-17). Trarët transferues, brezat dhe trarët e soletës mbeten elastikë dhe kontrollohen me forcat "
               "te d_t. Soletat si diafragma të ngurta. Pas ngarkesës G + ψ2Q (me P-Δ), godina shtyhet në ±X dhe ±Y me "
               "dy shpërndarje forcash (uniforme dhe sipas modës së parë); d_t me metodën N2 (spektri elastik).",
          size=9.5, align="justify")
        rows = []
        for name, c in r["cases"].items():
            hs = r["hinges"].get(name, {})
            rows.append((name.replace("PO-", ""), f2(c["Gamma"]), f2(c["T_star"]), f"{c['dt'] * 100:.0f} cm",
                         f"{c['V_at_dt'] / 1e3:.1f} MN", yes(c["reaches_1p5dt"]),
                         f2(c["au_a1"]) if c.get("au_a1") else "-", yes(hs.get("ok_at_dt", True))))
        table(doc, ["Rasti", "Γ", "T* (s)", "d_t", "V në d_t", "Arrin 1.5·d_t", "αu/α1", "Nyjet në d_t"], rows,
              widths=[1.8, 1.4, 1.6, 1.8, 2.2, 2.4, 1.6, 2.6], status_col=7)
        fig(doc, ROOT / "figures" / f"rPA_pushover_{T}.png",
            "Kurbat e kapacitetit; pika e kuqe = zhvendosja e synuar d_t, vija e pikëzuar = 1.5·d_t.", width=16)
        fc = r.get("force_controlled")
        if fc:
            table(doc, ["Elementet që mbeten elastike, te d_t", "Vlera", "Kufiri", "Plotëson"], [
                ("Trarët transferues: V / VRd,max", f2(fc["transfer_V_over_VRdmax"]), "≤ 1.0",
                 yes(fc["transfer_V_over_VRdmax"] <= 1)),
                ("Trarët transferues: M / M i projektimit me kapacitet", f2(fc["transfer_M_over_Mcd"]), "≤ 1.0",
                 yes(fc["transfer_M_over_Mcd"] <= 1)),
                ("Brezi dhe brezat: V / VRd,max", f2(fc["band_V_over_VRdmax"]), "≤ 1.0",
                 yes(fc["band_V_over_VRdmax"] <= 1))], widths=[8.4, 2.4, 2.2, 2.2], status_col=3)
        if r.get("summary"):
            bullets(doc, r["summary"])


if __name__ == "__main__":
    main()
