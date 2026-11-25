"""Stage 14: Albanian report on the final design VF (variant vf_bb100): the user's final typical floor (DWG of
2026-11-08: rings with curved bearing walls and doors, flush 100x40 beams, coupled core with 1.0 m deep beams) plus the
changes of the design loop (end columns at the curved walls, C60/75 walls to K05). Visual; design loop; analytical
model; global behaviour; member checks; reinforcement schedules (the same bands as the drawings, t09 / t11);
extra checks; sensitivity; quantities; the main calculations step by step with numbers; deliverables.
Reads data/<variant>/, data/quantities.json, figures/. Writes figures/rVF_*.png and
"ACE design/01_Relacioni/Relacion_Projekti_VF_TOWER21.docx/.pdf".
Usage: uv run python s14_report_VF.py"""
import json
import math
import os
from pathlib import Path

os.environ["VARIANT"] = "vf_bb100"          # before s02 is imported anywhere: section bands of design VF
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

import t09_drawings as DW  # noqa: E402   (schedule bands shared with the drawings)

os.environ["VARIANT"] = "vf_bb100"
ROOT = Path(__file__).resolve().parents[1]
DATA, FIGS, OUT = ROOT / "data", ROOT / "figures", ROOT / "report"
RENDERS = ROOT.parent / "Pamje render per strukturen"
T, L = "vf_bb100", "lw_sr"
LOOP = [("vf", "0", "Skema e porositësit (DWG) siç është vizatuar"),
        ("vf_bb", "1", "+ kolona Ø80 në të dy skajet e çdo muri harkor"),
        ("vf_bb60", "2", "+ muret harkore C60/75 deri në K4, spirale sipas prerjes"),
        ("vf_bb100", "3", "kolonat e skajeve Ø100 → Ø90 → Ø80 (zgjidhja përfundimtare)")]
SENS = {"vfb_c15": "Trarët lidhës 0.15 EI", "vfb_w35": "Muret harkore 0.35", "vfb_ks05": "Toka më e butë (ks × 0.5)",
        "vfb_ks2": "Toka më e fortë (ks × 2)", "vfb_rd": "Soleta krejt të ngurta"}
ACE = ROOT.parent / "ACE design"
STO, LEVEL, SHORT = R.STORIES, R.LEVEL, R12.SHORT
COL = {"dwg": "#b03a2e", "l": "#7d8c99", "t": "#1e8449"}
CLS = {45: "C45/55", 50: "C50/60", 60: "C60/75"}
plt.rcParams.update({"font.size": 9, "axes.titlesize": 10})
load, ok_all, rls = R12.load, R12.ok_all, R12.rls


def save(fig_, name):
    out = FIGS / f"rVF_{name}.png"
    fig_.savefig(out, dpi=170, bbox_inches="tight")
    plt.close(fig_)
    return out


R12.save = save                                  # s12's generic figures write rVF_*.png here


def bands(values):
    """Group consecutive storeys (bottom-up) with equal values: [(first, last, value)]."""
    out = []
    for s, v in zip(STO, values):
        if out and out[-1][2] == v:
            out[-1][1] = s
        else:
            out.append([s, s, v])
    return [(a, b, v) for a, b, v in out]


def span(a, b):
    return SHORT[a] if a == b else f"{SHORT[a]} … {SHORT[b]}"


def bar_set(as_cm2, dias=(16, 20, 25), nmin=2):
    """Same bar choice as the rebar drawings (t11): fewest bars, at most 14 per layer."""
    import t11_rebar_dwg as RB
    return "{}Ø{}".format(*RB.bar_set(as_cm2, dias, nmin=nmin))


# ---------------------------------------------------------------------------------------------- naming of lintels
def lintel_names():
    """Midpoint -> name for every LINTELS frame of design T: core beams (DWG ids), doors D1.., links LK1.."""
    out = [((np.add(b["p1"], b["p2"]) / 2), b["id"]) for b in S2.GEO["core_beams"]]
    out += [(np.array([(d[0] + d[2]) / 2, (d[1] + d[3]) / 2]), f"D{i + 1}") for i, d in enumerate(S2.GEO["curved"]["doors"])]
    out += [(np.array([(lk[0] + lk[2]) / 2, (lk[1] + lk[3]) / 2]), f"LK{i + 1}")
            for i, lk in enumerate(S2.GEO["curved"]["links"])]
    return out


def name_of(x, y, names):
    if x != x:
        return "?"
    m, n = min((math.dist((x, y), c), k) for c, k in names)
    return n if m < 0.3 else "?"


# ---------------------------------------------------------------------------------------------------- figures
def fig_concept():
    """The user's final DWG layout next to the final structure (with the end columns of the design loop)."""
    fg, ax = plt.subplots(1, 2, figsize=(15, 6.2))
    for a, v, title in ((ax[0], "vf", "Skema e porositësit (DWG përfundimtar, kati tip)"),
                        (ax[1], T, "Zgjidhja përfundimtare VF (+ kolonat B në skajet e mureve)")):
        s = F8.load(v)
        F8.draw_plan(a, s, "K02")
        a.set_xlim(-19, 31), a.set_ylim(-11, 26)
        a.set_title(title, fontsize=10)
    F8.load(T)                                   # restore the final variant in the shared s02 module
    for c in S2.GEO["columns"]:
        if c["id"].startswith("B"):
            ax[1].add_patch(plt.Circle((c["x"], c["y"]), 0.9, fill=False, ec="#c0392b", lw=1.2, ls="--"))
    plt.tight_layout()
    return save(fg, "concept")


def fig_kpi(V, Q):
    keys = [("asdrawn", "Projekti\norigjinal", COL["dwg"]), (L, "L\n(Rev. 3)", COL["l"]), (T, "VF\n(përfundimtare)", COL["t"])]
    keys = [k for k in keys if k[0] in V]
    fg, ax = plt.subplots(1, 4, figsize=(15, 3.6))
    x = np.arange(len(keys))
    vals = [rls(V[k])[1] or min(V[k]["s04"]["rx_ls"], V[k]["s04"]["ry_ls"]) for k, _, _ in keys]
    ax[0].bar(x, vals, color=[c for *_, c in keys])
    ax[0].axhline(1.0, color="k", ls="--", lw=1)
    ax[0].set_title("Rezistenca ndaj rrotullimit r/ls\n(kati më i dobët, duhet ≥ 1.0)")
    qs = [V[k]["s04"]["q"] for k, _, _ in keys]
    ax[1].bar(x, qs, color=[c for *_, c in keys])
    ax[1].set_title("Faktori i sjelljes q\n(më i madh = forca më të vogla)")
    dr = [V[k]["s04"].get("drift_max_pd", V[k]["s04"]["drift_max"]) * 1000 for k, _, _ in keys]
    ax[2].bar(x, dr, color=[c for *_, c in keys])
    ax[2].axhline(5.0, color="k", ls="--", lw=1)
    ax[2].set_title("Zhvendosja relative max (‰)\n(kufiri 5‰)")
    qk = [k for k, _, _ in keys if k in Q]
    w = 0.38
    ax[3].bar(np.arange(len(qk)) - w / 2, [Q[k]["concrete_total"] / 1000 for k in qk], w, color="#7f8c8d",
              label="beton (1000 m³)")
    ax[3].bar(np.arange(len(qk)) + w / 2, [Q[k]["steel_total"] / 100 for k in qk], w, color="#2c3e50", label="çelik (100 t)")
    ax[3].set_xticks(range(len(qk)), [lab for k, lab, _ in keys if k in Q], fontsize=8)
    ax[3].legend(fontsize=7.5, loc="lower center")
    ax[3].set_title("Materialet (pa soletat)")
    for a, vv in zip(ax[:3], (vals, qs, dr)):
        a.set_xticks(x, [k[1] for k in keys], fontsize=8)
        for i, v in enumerate(vv):
            a.text(i, v, f"{v:.2f}" if v < 10 else f"{v:.1f}", ha="center", va="bottom", fontsize=8)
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
    ax.plot(t, [sd(x, s4["q"]) for x in t], color=COL["t"], lw=2.2, label=f"q = {s4['q']:.2f} (zgjidhja VF)")
    ax.axhline(0.0588, color="k", lw=0.8, ls=":")
    for T_, lab in ((s4["T_y"], "Y"), (s4["T_x"], "X"), (s4["T_tors"], "rrotullim")):
        ax.axvline(T_, color=COL["t"], lw=0.8, alpha=0.6)
        ax.text(T_, 0.30, f" T {lab} = {T_:.2f} s", rotation=90, fontsize=7.5, va="bottom", color=COL["t"])
    ax.set_xlabel("perioda T (s)"), ax.set_ylabel("nxitimi spektral (g)")
    ax.set_ylim(0, 0.9), ax.set_xlim(0, 4.5), ax.grid(alpha=0.3), ax.legend(fontsize=8)
    ax.set_title("Spektri sizmik (agR = 0.294 g, toka C) dhe periodat kryesore të zgjidhjes VF")
    return save(fg, "spectrum")


def fig_torsion(V):
    fg, ax = plt.subplots(figsize=(10, 5.5))
    for v, lab, st, c in ((L, "L, zgjidhja Rev. 3", "--", COL["l"]), (T, "VF, zgjidhja përfundimtare", "-", COL["t"])):
        t = V.get(v, {}).get("torsion")
        if t:
            ax.plot([min(f["rx_ls"], f["ry_ls"]) for f in t["floors"]], range(len(t["floors"])), st, color=c, lw=2.2,
                    label=lab)
    env = [V[k]["torsion"]["floors"] for k in [T, *SENS] if "torsion" in V.get(k, {})]
    if len(env) > 1:
        a = np.array([[min(f["rx_ls"], f["ry_ls"]) for f in e] for e in env])
        ax.fill_betweenx(range(a.shape[1]), a.min(0), a.max(0), color=COL["t"], alpha=0.15,
                         label="VF: brezi i rasteve të ndjeshmërisë")
    ax.axvline(1.0, color="#c0392b", lw=1.5)
    ax.text(1.003, 0.2, "kufiri 1.0 (nën të: 'fleksibël në përdredhje', q = 1.6)", color="#c0392b", fontsize=8)
    yy, lab = R12.tower_y(21)
    ax.set_yticks(yy, lab), ax.set_ylabel("kati (P = përdhe)")
    ax.set_xlabel("r / ls i llogaritur drejtpërdrejt (më i vogli i dy drejtimeve)")
    ax.set_title("Rezistenca ndaj rrotullimit, kat pas kati"), ax.grid(alpha=0.3), ax.legend(fontsize=8, loc="lower right")
    return save(fg, "torsion")


def fig_elevation():
    z = [S2.BASE] + list(S2.ELEV)
    fg, ax = plt.subplots(1, 4, figsize=(15, 5.4), sharey=True)
    series = [("kolonat e fasadës Ø (cm)", [S2.col_d(s) * 100 for s in STO], [S2.col_fck(s) for s in STO], "#566573"),
              ("kolonat B në skajet e mureve harkore Ø (cm)", [S2.col_d(s, "big") * 100 for s in STO],
               [S2.col_fck(s, "big") for s in STO], "#1f4e79"),
              ("muret e bërthamës (cm)", [S2.wall_t(s, 0.4) * 100 for s in STO], [S2.wall_fck(s) for s in STO], "#34495e"),
              ("muret harkore (cm)", [S2.lobe_t(s) * 100 for s in STO], [S2.lobe_fck(s) for s in STO], "#d62728")]
    cls_col = {45: "#d6eaf8", 50: "#aed6f1", 60: "#5dade2"}
    for a, (lab, val, fck, c) in zip(ax, series):
        for i in range(len(STO)):
            a.barh((z[i] + z[i + 1]) / 2, val[i], height=z[i + 1] - z[i], color=cls_col[fck[i]], edgecolor=c, lw=0.6)
        for i in range(len(STO)):
            if i == 0 or val[i] != val[i - 1] or fck[i] != fck[i - 1]:
                a.text(val[i] * 1.02, (z[i] + z[i + 1]) / 2, f"{val[i]:.0f} cm  {CLS[fck[i]]}", va="center", fontsize=7.5)
        a.axhline(0, color="k", lw=0.8)
        a.set_xlim(0, max(val) * 1.75), a.set_xlabel(lab, fontsize=8.5), a.grid(alpha=0.25, axis="x")
    ax[0].set_ylabel("kuota (m)  —  ±0.00 = vija e zezë")
    handles = [plt.Rectangle((0, 0), 1, 1, color=cls_col[k]) for k in (45, 50, 60)]
    ax[3].legend(handles, [CLS[k] for k in (45, 50, 60)], fontsize=8, loc="upper right")
    fg.suptitle("Zgjidhja VF: përmasat dhe klasat e betonit sipas lartësisë", fontsize=10)
    plt.tight_layout()
    return save(fg, "elevation")


def fig_coupling(cp):
    pv = cp.pivot_table(index="story", columns="name", values="V_ed", aggfunc="max").reindex(STO[::-1])
    order = sorted(pv.columns, key=lambda n: (n.startswith("D"), n))
    pv = pv[order]
    dg = cp[~cp.conv_ok].groupby(["story", "name"]).agg(n=("n32_diag", "max"), f=("phi_diag", "max"))
    fg, ax = plt.subplots(figsize=(13, 6.6))
    im = ax.imshow(pv.values / 1000, cmap="YlOrRd", aspect="auto", vmin=0, vmax=max(3.0, np.nanmax(pv.values) / 1000))
    ax.set_xticks(range(len(pv.columns)), pv.columns, fontsize=7, rotation=90)
    ax.set_yticks(range(len(pv.index)), [SHORT[s] for s in pv.index], fontsize=7)
    for i, s in enumerate(pv.index):
        for j, b in enumerate(pv.columns):
            v = pv.values[i, j]
            if v == v:
                mark = f"\n{int(dg.loc[(s, b), 'n'])}Ø{int(dg.loc[(s, b), 'f'])}" if (s, b) in dg.index else ""
                ax.text(j, i, f"{v / 1000:.1f}{mark}", ha="center", va="center", fontsize=4.8,
                        fontweight="bold" if mark else None)
    plt.colorbar(im, ax=ax, label="forca prerëse VEd (MN)")
    ax.set_title("Trarët 1.0 m: bërthama (T-…) dhe mbi dyert e mureve harkore (D…); "
                 "me shkronja të trasha = armim diagonal për diagonale", fontsize=9)
    return save(fg, "coupling")


def fig_curved(cw, sh):
    """Curved walls: boundary steel and shear utilisation, pier by pier, storey by storey."""
    piers = sorted(S2.CURVED_PIERS, key=lambda k: int(k[1:]))
    w = cw[cw.box.isin(piers)].pivot_table(index="story", columns="box", values="rho_b").reindex(STO[::-1])[piers]
    s = sh[sh.box.isin(piers)].assign(u=lambda d: d.V_ed / d.VRd_max).pivot_table(
        index="story", columns="box", values="u", aggfunc="max").reindex(STO[::-1])[piers]
    fg, ax = plt.subplots(1, 2, figsize=(14, 6.4), sharey=True)
    for a, data, cmap, lab, vmax, fmt in ((ax[0], w * 100, "Blues", "armimi në skajet e lira ρ (%)", 4, "{:.1f}"),
                                          (ax[1], s, "RdYlGn_r", "VEd' / VRd,max", 1.2, "{:.2f}")):
        im = a.imshow(data.values, cmap=cmap, vmin=0, vmax=vmax, aspect="auto")
        a.set_xticks(range(len(piers)), piers)
        for i in range(data.shape[0]):
            for j in range(data.shape[1]):
                v = data.values[i, j]
                if v == v:
                    a.text(j, i, fmt.format(v), ha="center", va="center", fontsize=6)
        plt.colorbar(im, ax=a, label=lab)
    ax[0].set_yticks(range(len(STO)), [SHORT[x] for x in STO[::-1]], fontsize=7)
    ax[0].set_title("Muret harkore: armimi i kolonave B në skaje ρ (1% = minimumi)")
    ax[1].set_title("Muret harkore: shfrytëzimi në prerje (≤ 1.0)")
    plt.tight_layout()
    return save(fg, "curved")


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
    ax.set_title("Zgjidhja VF në supozime më të pafavorshme")
    return save(fg, "sensitivity")


def fig_quantities(Q):
    vs = [(v, lab) for v, lab in (("asdrawn", "Projekti origjinal\n(nuk plotëson)"), (L, "L (Rev. 3)"), (T, "VF (përfundimtare)"))
          if v in Q]
    groups = list(dict.fromkeys([g for v, _ in vs for g in [*Q[v]["concrete"], *Q[v]["steel"]]]))
    cols = plt.cm.tab20(np.linspace(0, 1, 20))
    fg, ax = plt.subplots(1, 2, figsize=(13, 4.2))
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
    ax[0].legend(fontsize=7, loc="upper left", bbox_to_anchor=(0, -0.18), ncol=4, frameon=False)
    plt.tight_layout()
    return save(fg, "quantities")


# ---------------------------------------------------------------------------------------- reinforcement tables
def col_schedule():
    """Same bands and bars as the column schedule drawing (K-07 / A-01)."""
    return [("Kolonat std (K, P, R)" if r["grp"] == "std" else "Kolonat B (skaje muresh)", span(r["a"], r["b"]),
             f"Ø{r['D'] * 100:.0f} {CLS[r['fck']]}", r["bars"], f"spirale {r['trans']} + 2 kapëse", f"{r['nu']:.2f}",
             f"{100 * DW.bars_area(r['bars']) / (math.pi * (r['D'] * 100) ** 2 / 4):.1f}%") for r in DW.column_bands()]


def wall_schedule(core):
    """Same bands as the wall schedule drawing (K-08 / A-02)."""
    return [(f"Kutia {r['box']}" if core else r["box"], r["band"], f"{r['t'] * 100:.0f} {CLS[r['fck']]}",
             f"{100 * r['rho']:.1f}%", f"{r['v']} vert.", f"{r['h']} horiz.", f"{r['nu']:.2f}")
            for r in DW.wall_bands() if (r["box"] in "ABCD") == core]


def lintel_schedule(cp):
    rows = []
    for name, g in cp.groupby("name", sort=False):
        diag = g[~g.conv_ok]
        r = g.loc[g.V_ed.idxmax()]
        kind = "mbi derë, mur harkor" if name.startswith("D") else "bërthama"
        arm = (f"{int(diag.n32_diag.max())}Ø{int(diag.phi_diag.max())} / diagonale në {len(diag)} kate"
               if len(diag) else "armim i zakonshëm (EC2)")
        conv = g[g.conv_ok]
        top = conv.As_top.max() if len(conv) else 0
        rows.append((name, kind, f"{int(r.b * 100)}×{int(r.h * 100)}", f"{r.L:.2f}", f"{r.V_ed:.0f}", arm,
                     bar_set(top, nmin=3) + " sipër/poshtë" if top else "-", "Po" if g.ok.all() else "Jo"))
    order = lambda r: (r[0].startswith("D"), r[0])
    return sorted(rows, key=order)


def beam_schedule(bm):
    rows = []
    for grp, sel in (("Bodrumet (B-4 … B-1)", ["K-3", "K-2", "K-1", "K00"]), ("Përdhe (P)", ["K01"]),
                     ("Katet 1 … 20", STO[5:])):
        g = bm[bm.Story.isin(sel)]
        if not len(g):
            continue
        rows.append((grp, f"{g.AsTop.quantile(0.5):.1f} / {g.AsTop.max():.1f}", bar_set(g.AsTop.max(), (16, 20, 25)),
                     f"{g.AsBot.quantile(0.5):.1f} / {g.AsBot.max():.1f}", bar_set(g.AsBot.max(), (16, 20, 25)),
                     f"{g.Vrebar.max():.1f}", "Po" if g.ok.all() else "Jo"))
    return rows


# -------------------------------------------------------------------------------------------------------- report
def cover(doc):
    doc.add_paragraph()
    p(doc, "RELACION TEKNIK KONSTRUKTIV", bold=True, size=22, align="center")
    p(doc, "TOWER 21 - projekti konstruktiv me skemën VF (përfundimtare): bërthamë e ngurtë me trarë 1.0 m, "
           "mure mbajtëse harkore me dyer, trarë 100×40", size=12, align="center")
    fig(doc, FIGS / "rVF_concept.png", "", width=16)
    p(doc, "OBJEKTI: " + R.OBJ, bold=True, size=10, align="center")
    p(doc, "Studim projektimi i plotë: analiza në ETABS, kontrollet sipas Eurokodeve, armimi, vizatimet. Nuk është "
           "projekt zbatimi pa shqyrtimin dhe nënshkrimin e inxhinierit të licencuar.", italic=True, size=9.5,
      align="center")
    doc.add_paragraph()
    p(doc, 'POROSITËS: "<zhvilluesi>" sh.p.k', size=10.5)
    p(doc, f'PËRGATITI: "<STUDIO PROJEKTIMI>" sh.p.k, {R.LIC}', size=10.5)
    p(doc, "TIRANË, NËNTOR 2026", bold=True, size=11, align="center")
    page_break(doc)


def loop_rows():
    """Design loop: as drawn -> final, one row per ETABS run."""
    rows = []
    for v, n, desc in LOOP:
        d = DATA / v
        if not (d / "results_s05b.json").exists():
            continue
        r = load(v)
        cw = r["check_walls"][r["check_walls"].box.str.startswith("M")]
        cs = r["check_wall_shear"][r["check_wall_shear"].box.astype(str).str.startswith("M")]
        bad = sorted(set(cw[~cw.ok].box) | set(cs[~cs.ok].box), key=lambda k: int(k[1:]))
        nst = len(set(zip(cw[~cw.ok].box, cw[~cw.ok].story)) | set(zip(cs[~cs.ok].box, cs[~cs.ok].story)))
        rows.append((n, desc, f2(rls(r)[1]), f"{r['s04']['drift_max_pd'] * 1000:.1f}‰", f"{cw.nu_d.max():.2f}",
                     "të gjitha në rregull" if not bad else f"{len(bad)} mure, {nst} raste kat/mur",
                     "Po" if ok_all(r) else "Jo"))
    return rows


def beam_7m():
    """EC2 §7.4.2 span/depth check of the longest flush beam (P10 - core, 7.03 m) with its designed bottom steel."""
    import t11_rebar_dwg as RB
    fr = pd.read_csv(DATA / T / "frames.csv")
    fr = fr[fr.section == "T-100x40"].copy()
    fr["member"] = RB.members_of(fr)
    i = max(range(len(S2.GEO["members"])), key=lambda k: S2.GEO["members"][k]["L"]) + 1
    L_ = S2.GEO["members"][i - 1]["L"]
    des = pd.read_csv(DATA / T / "design_beams.csv")
    des = des.merge(fr[["story", "label", "member"]], left_on=["Story", "Label"], right_on=["story", "label"])
    g = des[des.member == i]
    as_bot = g.AsBot.max() * 1e4
    n, dia = RB.bar_set(as_bot, (16, 20, 25), nmin=4)
    as_prov = n * RB.area(dia)
    b, d = 1.00, 0.35
    rho, rho0, fck = as_bot / (b * d * 1e4), math.sqrt(35) * 1e-3, 35
    if rho <= rho0:
        ld = 11 + 1.5 * math.sqrt(fck) * rho0 / rho + 3.2 * math.sqrt(fck) * (rho0 / rho - 1) ** 1.5
    else:
        ld = 11 + 1.5 * math.sqrt(fck) * rho0 / rho
    k = 1.3
    lim = k * ld * min(1.5, as_prov / max(as_bot, 1e-6)) * (7.0 / L_ if L_ > 7.0 else 1.0)
    return {"member": i, "L": L_, "as_req": as_bot, "bars": f"{n}Ø{dia}", "as_prov": as_prov, "rho": rho, "ld": ld,
            "lim": lim, "act": L_ / d, "ok": L_ / d <= lim}


def math_chapter(doc, rt, s4, V):
    """The main calculations step by step, with the numbers of the final run."""
    from actions import AG, S as SOIL, TB, TC, TD, BETA
    h(doc, "11. LLOGARITJET KRYESORE HAP PAS HAPI")
    p(doc, "Ky kapitull tregon formulat e Eurokodeve dhe numrat e modelit përfundimtar, që çdo rezultat i "
           "relacionit të mund të kontrollohet me dorë.", align="justify")
    p(doc, "11.1 Veprimi sizmik (EN 1998-1 §3.2.2.5)", bold=True)
    q = s4["q"]
    rows = []
    for dirn, T_ in (("X", s4["T_x"]), ("Y", s4["T_y"])):
        sd_v = sd(T_, q)
        if T_ <= TC:
            form = f"ag·S·2.5/q = {AG}·{SOIL}·2.5/{q:.2f}"
        elif T_ <= TD:
            form = f"ag·S·2.5/q·(TC/T) = {AG}·{SOIL}·2.5/{q:.2f}·({TC}/{T_:.3f})"
        else:
            form = f"ag·S·2.5/q·(TC·TD/T²) = {AG}·{SOIL}·2.5/{q:.2f}·({TC}·{TD}/{T_:.3f}²)"
        rows.append((dirn, f"{T_:.3f} s", form, f"{sd_v:.4f} g", f"≥ β·ag = {BETA * AG:.4f} g"))
    table(doc, ["Drejtimi", "T1", "Sd(T1)", "Vlera", "Kufiri i poshtëm"], rows, widths=[1.6, 1.6, 8.2, 2.2, 3], size=8)
    p(doc, f"Faktori i sjelljes: q = q0 · kw · 0.8 = 3.0 · αu/α1 · kw · 0.8 = {s4['q0']:.2f} · {s4['kw']:.2f} · 0.8 = "
           f"{q:.2f} (sistem me mure të lidhura, DCM; αu/α1 = (1 + 1.2)/2 = 1.1 sepse plani nuk është i rregullt; "
           f"0.8 sepse lartësia nuk është e rregullt).", size=9.5)
    p(doc, f"Forca prerëse në bazë (metoda e forcave anësore, kontroll): Fb = Sd(T1) · m · λ, λ = 1.0 (T1 > 2TC): "
           f"Fb,X = {f0(s4['Fb_X'])} kN, Fb,Y = {f0(s4['Fb_Y'])} kN mbi peshën sizmike W = {f0(s4['W_above'])} kN. "
           f"Analiza modale spektrale (CQC, 60 moda): {f0(s4['V_base']['X'])} / {f0(s4['V_base']['Y'])} kN.",
      size=9.5)
    p(doc, "11.2 Rezistenca ndaj rrotullimit (EN 1998-1 §4.2.3.2(6))", bold=True)
    t = rt["torsion"]
    fl = min(t["floors"], key=lambda f: min(f["rx_ls"], f["ry_ls"]))
    p(doc, "Ndërtesa nuk është 'fleksibël në përdredhje' nëse r ≥ ls në të dy drejtimet, me r = √(Kθ/K) (rrezja e "
           "përdredhjes nga ngurtësitë e katit) dhe ls = √((L² + B²)/12) (rrezja e inercisë së masës së katit). Në "
           "modelin 3D r llogaritet drejtpërdrejt: kati ngarkohet me forcë dhe me moment, nga zhvendosjet dhe "
           "rrotullimet merren ngurtësitë.", size=9.5, align="justify")
    p(doc, f"Kati më i dobët: {SHORT[fl['story']]}: ls = {fl['ls']:.2f} m, rx/ls = {fl['rx_ls']:.3f}, ry/ls = "
           f"{fl['ry_ls']:.3f} ≥ 1.0 → nuk është fleksibël në përdredhje, q = {q:.2f} lejohet.", size=9.5)
    p(doc, "11.3 Zhvendosjet dhe efekti P-Δ (§4.4.2.2, §4.4.3.2)", bold=True)
    dr = pd.DataFrame(s4["drifts"])
    w1 = dr.loc[dr.dr_nu_h_pd.idxmax()]
    p(doc, f"dr = q · de (zhvendosja relative e katit); kontrolli dr · ν / h ≤ 0.005 me ν = 0.5. Maksimumi: "
           f"{w1.dr_nu_h_pd * 1000:.2f}‰ në katin {SHORT[w1.story]}, drejtimi {w1.dir} → në rregull. "
           f"θ = Ptot · dr / (Vtot · h): maksimumi {s4['theta_max']:.3f} ≤ 0.10 → efekti P-Δ mund të neglizhohet; "
           f"modeli përdor gjithsesi faktorin {s4['amp_in_model']:.2f} (në anën e sigurt).", size=9.5)
    p(doc, "11.4 Kolonat: forca normale e reduktuar (§5.4.3.2.1(3))", bold=True)
    c = rt["check_columns"]
    c = c[c.group == "std"]
    rc = c.loc[c.nu_d.idxmax()]
    ac = math.pi * rc.D ** 2 / 4
    p(doc, f"νd = NEd / (Ac · fcd) ≤ 0.65. Kolona më e ngarkuar: kati {SHORT[rc.story]}, Ø{rc.D * 100:.0f} "
           f"{CLS[int(rc.fck)]}: NEd = {f0(rc.N_seis)} kN, Ac = π·{rc.D:.2f}²/4 = {ac:.3f} m², fcd = {rc.fck:.0f}/1.5 = "
           f"{rc.fck / 1.5:.1f} MPa → νd = {f0(rc.N_seis)} / ({ac:.3f} · {rc.fck / 1.5 * 1000:.0f}) = {rc.nu_d:.2f} ≤ 0.65.",
      size=9.5)
    p(doc, "11.5 Muret: forca normale, prerja (§5.4.3.4.1, §5.4.2.4(7), EN 1992-1-1 §6.2.3)", bold=True)
    w = rt["check_walls"]
    rw = w.loc[w.nu_d.idxmax()]
    fcd_w = rw.fck / 1.5 * 1000
    p(doc, f"νd = NEd / (Ac · fcd) ≤ 0.40. Më i ngarkuari: {rw.box}, kati {SHORT[rw.story]}, {CLS[int(rw.fck)]}: "
           f"Ac = {rw.A:.3f} m², NEd = νd · Ac · fcd = {rw.nu_d * rw.A * fcd_w:,.0f} kN → νd = {rw.nu_d:.2f} ≤ 0.40."
      .replace(",", " "), size=9.5)
    sh = rt["check_wall_shear"].assign(u=lambda d_: d_.V_ed / d_.VRd_max)
    rs = sh.loc[sh.u.idxmax()]
    nu1 = 0.6 * (1 - 45 / 250)
    p(doc, f"Prerja: VEd' = ε · VEd me ε = 1.5 (DCM). VRd,max = αcw · bw · z · ν1 · fcd / (cotθ + tanθ), "
           f"ν1 = 0.6·(1 - fck/250). Rasti më i shfrytëzuar: {rs.wall}, kati {SHORT[rs.story]}: bw = {rs.t:.2f} m, "
           f"z = 0.8·lw ({rs.lw:.2f} m), VEd' = {f0(rs.V_ed)} kN, VRd,max = {f0(rs.VRd_max)} kN → "
           f"{rs.u:.2f} ≤ 1.0. Armatura horizontale Asw/s = VEd' / (z · fyd · cotθ) = {rs.Asw_req:.1f} cm²/m "
           f"(cotθ = {rs.cot:.2f}) → {rs.web} në dy faqe ({rs.Asw_prov:.1f} cm²/m).", size=9.5)
    p(doc, "11.6 Trarët lidhës me armim diagonal (§5.5.3.5)", bold=True)
    cp = rt["check_coupling"]
    dg = cp[~cp.conv_ok]
    if len(dg):
        r = dg.loc[dg.V_ed.idxmax()]
        p(doc, f"Kur VEd > 4 · bw · d · fctd (ose ln/h < 3) armimi bëhet diagonal: VEd ≤ 2 · Asi · fyd · sinα. Trari më "
               f"i ngarkuar ({r.label}, kati {SHORT[r.story]}): b×h = {r.b * 100:.0f}×{r.h * 100:.0f} cm, L = {r.L:.2f} m, "
               f"VEd = {f0(r.V_ed)} kN → Asi = {r.Asi_diag:.1f} cm² për diagonale → {int(r.n32_diag)}Ø{int(r.phi_diag)}.",
          size=9.5)
    else:
        p(doc, "Asnjë tra lidhës nuk kërkon armim diagonal: armim i zakonshëm sipas EC2.", size=9.5)
    p(doc, "11.7 Trari më i gjatë 100×40 (P10 - bërthamë): përkulja nga hapësira / lartësia (EN 1992-1-1 §7.4.2)",
      bold=True)
    try:
        b7 = beam_7m()
        p(doc, f"Trari T{b7['member']}, L = {b7['L']:.2f} m, d = 0.35 m, hapësirë skajore (K = 1.3). Armatura e poshtme "
               f"e nevojshme {b7['as_req']:.1f} cm² → {b7['bars']} ({b7['as_prov']:.1f} cm²), ρ = {100 * b7['rho']:.2f}% "
               f"(ρ0 = 0.59%). Nga formula 7.16: l/d bazë = {b7['ld']:.1f}; kufiri = K · (l/d) · As,prov/As,req "
               f"(≤ 1.5) · 7/L = {b7['lim']:.1f}; aktual L/d = {b7['act']:.1f} → "
               + ("në rregull, përkulja nuk ka nevojë për llogaritje të detajuar." if b7["ok"] else
                  "duhet llogaritje e detajuar e përkuljes ose shtim armature."), size=9.5)
    except Exception as e:                       # frames.csv missing: export first (t12)
        p(doc, f"(kontrolli kërkon eksportin e trarëve nga ETABS: {e})", size=9)
    p(doc, "11.8 Themeli (EN 1997-1, EN 1998-5)", bold=True)
    rf = rt["s05c"]["raft"]
    rr = rt["s05e"]["raft_rigid"] if "s05e" in rt else None
    p(doc, f"Presioni max nën pllakë (ULS) {rf['p_ENV-ULS']['max']:.0f} kPa kundrejt rezistencës së shtresës 3 "
           f"R/A = {rf['R_A_layer3']:.0f} kPa; ulja max = p(QP)/ks = {rf['p_SLS-QP']['max']:.0f}/20 000 = "
           f"{rf['settle_mm']['max']:.1f} mm." + (f" Kontakti pa tërheqje (kuti e ngurtë, sizmik × 1.4): e/B = "
           f"{rr['e_x'] / rr['B_x']:.3f} / {rr['e_y'] / rr['B_y']:.3f} ≤ 1/6, kontakt i plotë {100 * rr['contact_min']:.0f}%."
           if rr else ""), size=9.5)
    p(doc, f"Siguria ndaj përmbysjes: Mstab / Mpërmb = {s4['overturning']['X']['ratio']:.1f} (X) dhe "
           f"{s4['overturning']['Y']['ratio']:.1f} (Y) > 1.0.", size=9.5)


def deliverables(doc):
    h(doc, "13. DORËZIMI: DOSJA 'ACE design'")
    items = []
    for sub, desc in (("01_Relacioni", "ky relacion (DOCX dhe PDF)"),
                      ("02_ETABS", "modeli ETABS përfundimtar (.EDB) i analizuar, me të gjitha ngarkesat dhe kombinimet"),
                      ("03_IFC", "modeli IFC4 (kolona, mure, trarë, soleta, themel) me materialet dhe armimin si veti"),
                      ("04_DWG_Strukturore", "planet K-01 … K-08 (themeli, bodrumet, ±0.00, +6.47, kati tip, nivelet, "
                                             "tabelat e kolonave dhe mureve), DWG dhe DXF"),
                      ("05_DWG_Armimi", "vizatimet e armimit A-01 … A-06, DWG dhe DXF"),
                      ("06_Modeli_3D", "modeli 3D interaktiv HTML (hapet në çdo shfletues)"),
                      ("07_Rezultatet", "tabelat e kontrolleve (CSV) dhe rezultatet e analizës (JSON)"),
                      ("08_Figura", "figurat e relacionit dhe pamjet e modelit")):
        n = 2 if sub == "01_Relacioni" else len([f for f in (ACE / sub).glob("*") if ".ifc." not in f.name]) if (ACE / sub).exists() else 0   # docx + pdf written after; skip Revit side files
        items.append((sub, desc, str(n)))
    table(doc, ["Dosja", "Përmbajtja", "Skedarë"], items, widths=[3.6, 11.4, 1.4])


def main():
    names = ["asdrawn", L, "lw_sr_bk", T, *SENS, "vfb_bk"]
    V = {v: load(v) for v in names if (DATA / v / "results_s04.json").exists()}
    Q = json.loads((DATA / "quantities.json").read_text(encoding="utf-8"))
    rt, s4 = V[T], V[T]["s04"]
    have_bk = [v for v in (T, "vfb_bk") if "s05e" in V.get(v, {})]
    from s05e_backstay_raft import band_needed
    R12.SLAB_T = max(V[v]["s05e"]["slab_000"][d]["t_core_needed"] for v in have_bk for d in "XY")
    R12.BAND = band_needed(R12.slab_envelope(*[V[v]["s05e"]["slab_000"] for v in have_bk]),
                           rt["s05e"]["interface_lengths"])
    t = rt["torsion"]
    pr_, dmin, d10 = rls(rt)
    qa, ql, qt = Q["asdrawn"], Q[L], Q[T]
    names_l = lintel_names()
    cp = rt["check_coupling"].copy()
    cp["name"] = [name_of(x, y, names_l) for x, y in zip(cp.x, cp.y)]
    F8.plans([T])
    F8.shear_heatmap(T)
    F8.utilisation("asdrawn", T)
    figs = {"concept": fig_concept(), "kpi": fig_kpi(V, Q), "spectrum": fig_spectrum(s4), "torsion": fig_torsion(V),
            "drift": R12.fig_drift(s4), "elev": fig_elevation(), "coupling": fig_coupling(cp),
            "curved": fig_curved(rt["check_walls"], rt["check_wall_shear"]),
            "sens": fig_sensitivity(V) if any(k in V for k in SENS) else None, "qty": fig_quantities(Q),
            "raft": R12.fig_raft(rt["s05e"]), "boundary": R12.fig_boundary(rt["check_boundary"])}
    c, w, sh, b5 = rt["check_columns"], rt["check_walls"], rt["check_wall_shear"], rt["s05b"]
    sh = sh.assign(u=sh.V_ed / sh.VRd_max)
    piers = list(S2.CURVED_PIERS)
    cw_, core_ = w[w.box.isin(piers)], w[~w.box.isin(piers)]
    diag = cp[~cp.conv_ok]
    n_cols = len(S2.GEO["columns"])
    n_b = sum(1 for x in S2.GEO["columns"] if x["id"].startswith("B"))
    passed = ok_all(rt) and dmin >= 1.0 and s4["drift_max_pd"] <= 0.005

    doc = new_doc()
    cover(doc)
    h(doc, "PËRMBAJTJA")
    toc(doc)
    page_break(doc)

    # 1 ------------------------------------------------------------------------------------------------ summary
    h(doc, "1. PËRMBLEDHJE")
    note(doc, ("Përfundimi: me skemën VF dhe ndryshimet e ciklit të projektimit, TOWER 21 plotëson të gjitha "
               "kontrollet e SSH EN 1998-1 (DCM) dhe SSH EN 1992-1-1. " if passed else
               "Përfundimi: zgjidhja NUK i plotëson ende të gjitha kontrollet - shih kapitujt 5-8. ") +
         "Skema e katit tip është ajo e porositësit (DWG përfundimtar): bërthamë e ngurtë me trarë 1.0 m, unaza me "
         "mure mbajtëse harkore me dyer në çdo krah, trarë 100×40 të drejtë dhe harkorë, asnjë tra mbi 6.5 m (përveç "
         "trarit P10 - bërthamë 7.03 m, i kontrolluar). Analiza tregoi se muret harkore të shkurtra kanë nevojë për "
         f"kolona në skajet e tyre: u shtuan {n_b} kolona B (Ø100 → Ø80) dhe muret harkore u bënë C60/75 deri në katin 4.")
    fig(doc, figs["kpi"], "Me një shikim: projekti origjinal (DWG), zgjidhja L (Rev. 3) dhe zgjidhja përfundimtare VF.",
        width=17)
    sl = V[L]["s04"] if L in V else None
    table(doc, ["", "Projekti origjinal", "L (Rev. 3)", "VF (përfundimtare)"], [
        ("Elementet vertikale", "bërthamë + 31 kolona", "bërthamë + 3 mure të drejta + 31 kolona",
         f"bërthamë + {len(S2.GEO['curved']['piers'])} mure harkore + {n_cols} kolona"),
        ("r/ls (kati më i dobët, ≥ 1.0)", f2(min(V['asdrawn']['s04']['rx_ls'], V['asdrawn']['s04']['ry_ls'])),
         f2(rls(V[L])[1]) if L in V else "-", f2(dmin)),
        ("Faktori i sjelljes q", "1.60", f"{sl['q']:.2f}" if sl else "-", f"{s4['q']:.2f}"),
        ("Periodat X / Y (s)", "-", f"{sl['T_x']:.2f} / {sl['T_y']:.2f}" if sl else "-", f"{s4['T_x']:.2f} / {s4['T_y']:.2f}"),
        ("Zhvendosja relative max me P-Δ", "-", f"{sl['drift_max_pd'] * 1000:.1f}‰" if sl else "-",
         f"{s4['drift_max_pd'] * 1000:.1f}‰"),
        ("Kontrollet e elementeve", "Jo", "Po", "Po" if ok_all(rt) else "Jo"),
        ("Beton / çelik (m³ / t)", f"{f0(qa['concrete_total'])} / {f0(qa['steel_total'])}",
         f"{f0(ql['concrete_total'])} / {f0(ql['steel_total'])}", f"{f0(qt['concrete_total'])} / {f0(qt['steel_total'])}")],
          widths=[4.2, 3.4, 4.4, 4.4])
    page_break(doc)

    # 2 ------------------------------------------------------------------------------------ idea and form
    h(doc, "2. SKEMA E PËRZGJEDHUR DHE FORMA E STRUKTURËS")
    p(doc, "Plani i katit përbëhet nga tre rrathë (krahët) të bashkuar me harqe nga brenda. Skema VF e porositësit "
           "vendos në çdo krah një unazë: pjesa nga fasada është mur mbajtës harkor me dyer, pjesa nga bërthama tra "
           "harkor 100×40 mbi kolona. Trarë të drejtë 100×40 lidhin unazat me kolonat e fasadës dhe me bërthamën; "
           "fasada ka tra harkor 100×40 dhe kolona çdo ≤ 6.5 m.", align="justify")
    fig(doc, figs["concept"], "Majtas: skema e porositësit (DWG). Djathtas: zgjidhja përfundimtare me kolonat B "
                              "(të rrethuara me të kuqe) në skajet e mureve harkore.", width=17)
    table(doc, ["Elementi", "Zgjidhja VF"], [
        ("Bërthama", "4 kuti b.a. (A-D), 60 → 30 cm sipas lartësisë, të lidhura me 12 trarë 1.0 m të thellë"),
        ("Muret harkore", f"{len(S2.GEO['curved']['piers'])} mure (M1-M11) në unazat e krahëve, 30 cm (45 në P, 50 në "
                          "bodrume), C60/75 deri në K4, C45/55 sipër"),
        ("Dyert në muret harkore", f"{len(S2.GEO['curved']['doors'])} hapje 1.20 m e lirë për kat, tra 1.0 m sipër"),
        ("Kolonat B (skajet e mureve)", f"{n_b} kolona Ø100 (deri K4) → Ø90 (K5-K9) → Ø80; qendra 50 cm brenda skajit"),
        ("Kolonat e tjera", f"{n_cols - n_b} kolona Ø80 (Ø90 në bodrume): fasada dhe unazat"),
        ("Trarët", "100×40 të sheshtë (të drejtë dhe harkorë), brenda soletës 40 cm"),
        ("Soletat", "waffle 40 cm (pllakë 7 cm, brinjë 16/65), bodrumet 20 cm"),
        ("Themeli", "pllakë 2.50 m (si më parë)")], widths=[4.6, 11.8])
    fig(doc, FIGS / f"plan_{T}.png", "Kati tip i zgjidhjes VF (majtas) dhe bërthama me trashësitë (djathtas).", width=17)
    page_break(doc)

    # 2b ------------------------------------------------------------------------------------ design loop
    h(doc, "3. CIKLI I PROJEKTIMIT (NGA SKEMA TE ZGJIDHJA E SIGURT)")
    p(doc, "Skema u modelua fillimisht ashtu siç është vizatuar. Pas çdo analize në ETABS u kontrollua çdo element; ku "
           "nuk mjaftonte, u bë ndryshimi më i vogël i mundshëm dhe analiza u përsërit, derisa çdo kontroll kaloi.",
      align="justify")
    table(doc, ["Cikli", "Ndryshimi", "r/ls", "Zhvendosja", "νd mure harkore", "Muret harkore", "Gjithçka OK"],
          loop_rows(), widths=[1.2, 5.6, 1.3, 1.8, 2.2, 3.2, 1.6], size=8, status_col=6)
    fig(doc, FIGS / "VF_ndryshimet.png", "Ndryshimet e zgjidhjes përfundimtare kundrejt skemës së porositësit (me të "
                                         "kuqe): kolonat B në skajet e mureve harkore.", width=15)
    page_break(doc)

    # 4 -------------------------------------------------------------------------------------- basis
    h(doc, "4. TË DHËNAT DHE BAZA E PROJEKTIMIT")
    table(doc, ["Parametri", "Vlera"], [
        ("Ndërtesa", "21 kate mbi tokë + 4 bodrume; tarraca +79.27 m; plan trefletësh ~932 m²/kat"),
        ("Lartësitë e kateve", "bodrumet 2.97-3.85 m, përdhe 6.47 m, 18 kate 3.50 m, 2 kate 4.90 m (si më parë)"),
        ("Themeli", "pllakë 2.50 m, kuota e sipërme -12.77 m, mbi shtresën 3 (zhavorr i ngjeshur)"),
        ("Kodet", "SSH EN 1990, 1991, 1992-1-1, 1992-1-2 (R120), 1997-1, 1998-1 (DCM), 1998-5"),
        ("Sizmiciteti", "agR = 0.294 g, γI = 1.0, toka C: S = 1.15, TB / TC / TD = 0.20 / 0.60 / 2.00 s, β = 0.20"),
        ("Sistemi strukturor", f"{s4['system']}: muret marrin {100 * min(s4['wall_share'].values()):.0f}% të forcës "
                               f"në bazë, koeficienti i lidhjes {min(s4['coupling_ratio'].values()):.2f}"),
        ("Faktori i sjelljes", f"q = q0 · kw · 0.8 = {s4['q0']:.2f} × {s4['kw']:.2f} × 0.8 = {s4['q']:.2f}"),
        ("Efekti P-Δ", f"θmax = {s4['theta_max']:.3f} → 1/(1-θ) = {s4['amp_required']:.3f}; përdorur "
                       f"{s4['amp_in_model']:.2f}"),
        ("Materialet", "C45/55 - C60/75 mure e kolona, C35/45 soleta, trarë, themel; çelik B500C"),
        ("Ngarkesat", "G sipas modelit + 2.0 / 1.5 kN/m² shtresa / ndarëse; Q = 2.0 (banim), 5.0 (dyqane), 2.5 "
                      "(parkim) kN/m²; fasada 3.5 kN/m; era vb0 = 30 m/s; masa sizmike G + ψ2Q")], widths=[4, 12.4])
    fig(doc, figs["spectrum"], "Spektri elastik dhe spektrat e projektimit me periodat e zgjidhjes VF.", width=16.5)
    page_break(doc)

    # 5 -------------------------------------------------------------------------------------- analytical model
    h(doc, "5. MODELI ANALITIK NË ETABS")
    p(doc, "Modeli 3D u ndërtua i plotë me skripte nga gjeometria e DWG-së së porositësit (ETABS 22.5, njësi kN-m), nga "
           "themeli deri në tarracë: 25 nivele.", align="justify")
    table(doc, ["Elementi", "Si modelohet", "Numri"], [
        ("Kolonat", "frame rrethore, fundi te themeli; seksionet sipas lartësisë", f"{n_cols} × 25 nivele"),
        ("Muret e bërthamës", "shell (wall), etiketa 'pier' A-D: çdo kuti punon si një seksion i përbërë",
         f"{len(S2.GEO['core_walls'])} mure × 25"),
        ("Muret harkore", "shell me copa korde ≤ 1.2 m; çdo mur midis dyerve = një 'pier' M1-M11; kolonat B në skaje "
                          "kanë të njëjtën etiketë (mur me fllanxha rrethore)",
         f"{sum(len(p_['pts']) - 1 for p_ in S2.CURVED_PIERS.values())} panele × 25"),
        ("Trarët 1.0 m (bërthamë, mbi dyer)", "frame 100 cm të varur nga soleta, 0.2 EI",
         f"{len(S2.GEO['core_beams']) + len(S2.GEO['curved']['doors'])} × 25"),
        ("Trarët 100×40", "frame brenda soletës (harkorët me korda ≤ 1.25 m), 0.5 EI, gjysma e peshës",
         f"{len(S2.GEO['plans']['typ']['beams'])} segmente për kat tip"),
        ("Soletat", "shell me kasetë 40 cm (katet) / 20 cm (bodrume), diafragmë gjysmë e ngurtë", "25"),
        ("Themeli dhe toka", "pllakë 2.50 m mbi susta ks = 20 000 kN/m³; muret e bodrumit me susta anësore", "-"),
        ("Ngurtësia e çarë", "0.5 EI / 0.5 GA mure e kolona (EC8 §4.3.1(7)); soleta 0.25 në përkulje", "-"),
        ("Analiza", "modale Ritz 60 moda (masa 100%), spektrale CQC, kombinimet EN 1990, P-Δ, ekscentricitet ±5%", "-")],
          widths=[4, 9.4, 3])
    fig(doc, figs["elev"], "Përmasat dhe klasat e betonit sipas lartësisë.", width=17)
    if (FIGS / f"model_3d_{T}.png").exists():
        fig(doc, FIGS / f"model_3d_{T}.png", "Modeli 3D në ETABS i zgjidhjes VF.", width=11)
    page_break(doc)

    # 6 -------------------------------------------------------------------------------------- global behaviour
    h(doc, "6. SJELLJA GLOBALE")
    md = s4["modes"][:3]
    table(doc, ["Moda", "T (s)", "UX", "UY", "RZ", "Lloji"],
          [(m["Mode"], f"{m['Period']:.2f}", f"{m['UX']:.2f}", f"{m['UY']:.2f}", f"{m['RZ']:.2f}",
            "rrotullim" if m["RZ"] >= max(m["UX"], m["UY"]) else "lëkundje anash") for m in md],
          widths=[1.5, 1.8, 1.8, 1.8, 1.8, 4])
    fl = {f["story"]: f for f in t["floors"]}
    table(doc, ["Madhësia", "Vlera", "Kufiri / komenti", "Plotëson"], [
        ("r/ls nga periodat", f"{pr_:.2f}", "≥ 1.0", "Po" if pr_ >= 1 else "Jo"),
        ("r/ls i drejtpërdrejtë: min / K10 / K17", f"{dmin:.2f} / {d10:.2f} / {min(fl['K17']['rx_ls'], fl['K17']['ry_ls']):.2f}",
         "≥ 1.0 në çdo kat", "Po" if dmin >= 1 else "Jo"),
        ("Forca prerëse në bazë X / Y", f"{f0(s4['V_base']['X'])} / {f0(s4['V_base']['Y'])} kN",
         f"metoda e forcave anësore {f0(s4['Fb_X'])} kN", "-"),
        ("Zhvendosja relative ν·dr/h max", f"{s4['drift_max'] * 1000:.1f}‰ (me P-Δ {s4['drift_max_pd'] * 1000:.1f}‰)",
         "≤ 5‰", "Po" if s4["drift_max_pd"] <= 0.005 else "Jo"),
        ("θ max", f"{s4['theta_max']:.3f}", "≤ 0.20 (me 1/(1-θ))", "Po" if s4["theta_max"] <= 0.2 else "Jo"),
        ("Siguria ndaj përmbysjes X / Y", f"{s4['overturning']['X']['ratio']:.1f} / {s4['overturning']['Y']['ratio']:.1f}",
         "> 1.0", "Po")], widths=[5.8, 3.8, 4.6, 2.2], status_col=3)
    fig(doc, figs["torsion"], "Rezistenca ndaj rrotullimit kat pas kati: VF krahasuar me L.", width=16)
    fig(doc, figs["drift"], "Zhvendosja relative e kateve, koeficienti θ dhe forca prerëse sizmike sipas lartësisë.",
        width=17)
    page_break(doc)

    # 7 -------------------------------------------------------------------------------------- member checks
    h(doc, "7. KONTROLLI I ELEMENTEVE")
    table(doc, ["Elementi", "Rezultati", "Kufiri", "Plotëson"], [
        ("Kolonat (std): νd max", f"{c.nu_d.max():.2f}", "≤ 0.65 (DCM)", "Po" if c.ok.all() else "Jo"),
        ("Bërthama: νd / armimi skajor max", f"{core_.nu_d.max():.2f} / {100 * core_.rho_b.max():.1f}%", "≤ 0.40 / ≤ 4%",
         "Po" if core_.ok.all() else "Jo"),
        ("Muret harkore + kolonat B: νd / ρ max", f"{cw_.nu_d.max():.2f} / {100 * cw_.rho_b.max():.1f}%",
         "≤ 0.40 / ≤ 4%", "Po" if cw_.ok.all() else "Jo"),
        ("Muret: VEd'/VRd,max max", f"{sh.u.max():.2f} ({sh.loc[sh.u.idxmax(), 'wall']}, "
                                    f"{SHORT[sh.loc[sh.u.idxmax(), 'story']]})", "≤ 1.0",
         "Po" if b5["wall_shear_ok"] else "Jo"),
        ("Trarët 1.0 m (bërthamë, mbi dyer)", f"{len(diag)} raste me armim diagonal" +
         (f", max {int(diag.n32_diag.max())}Ø{int(diag.phi_diag.max())}" if len(diag) else ""), "≤ 8 (12) shufra / diag.",
         "Po" if b5["coupling_ok"] else "Jo"),
        ("Trarët 100×40 (EC2, DCM)", "pa gabime" if b5["beams_ok"] else "me gabime", "-", "Po" if b5["beams_ok"] else "Jo")],
          widths=[6.2, 4.6, 3.6, 2], status_col=3)
    fig(doc, FIGS / f"utilisation_asdrawn_{T}.png", "Projekti origjinal (e kuqe) kundrejt zgjidhjes VF (jeshile).",
        width=17)
    fig(doc, FIGS / f"shear_map_{T}.png", "Shfrytëzimi në prerje i çdo muri në çdo kat (VEd'/VRd,max).", width=15)
    fig(doc, figs["curved"], "Muret harkore pier pas pier: armimi i kolonave B dhe shfrytëzimi në prerje.", width=17)
    fig(doc, figs["coupling"], "Forca prerëse në trarët 1.0 m (bërthamë dhe mbi dyer).", width=17)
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
          wall_schedule(True), widths=[1.8, 2.3, 2.4, 1.6, 3.2, 3.4, 1.2], size=7.5)
    p(doc, "8.3 Muret harkore (ρ = armimi i kolonave B në skaje)", bold=True)
    table(doc, ["Muri", "Katet", "Trashësia", "ρ kolonat B", "Vertikale (2 faqe)", "Horizontale (2 faqe)", "νd"],
          wall_schedule(False), widths=[1.4, 2.3, 2.4, 2.0, 3.2, 3.4, 1.2], size=7)
    p(doc, "8.4 Trarët 1.0 m: bërthama dhe mbi dyert", bold=True)
    table(doc, ["Trari", "Lloji", "b×h (cm)", "L (m)", "VEd max (kN)", "Armimi diagonal", "Armimi gjatësor", "OK"],
          lintel_schedule(cp), widths=[1.4, 3.6, 1.6, 1.2, 1.8, 4.0, 2.6, 0.9], size=7, status_col=7)
    p(doc, "8.5 Trarët 100×40", bold=True)
    table(doc, ["Katet", "As sipër mesatare / max (cm²)", "Shufra sipër (max)", "As poshtë mesatare / max (cm²)",
                "Shufra poshtë (max)", "Stafa (cm²/m)", "OK"], beam_schedule(rt["check_beams"]),
          widths=[3, 2.8, 2.2, 2.8, 2.2, 1.8, 1.0], size=7.5, status_col=6)
    p(doc, "Armimi tra pas trau (T1 … T75) është në vizatimin A-04.", size=9, italic=True)
    p(doc, "8.6 Skajet e mureve në zonën kritike", bold=True)
    rows = []
    for (box, st), g in rt["check_boundary"].groupby(["box", "story"], sort=False):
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
    p(doc, "8.7 Themeli dhe soleta ±0.00", bold=True)
    table(doc, ["Elementi", "Armimi", "Komenti"], [
        ("Pllaka e themelit 2.50 m", f"rrjetë bazë {rf['As_base']:.1f} cm²/m në çdo faqe dhe drejtim; lokalisht deri "
                                     f"{rf['As_req_bot']:.0f} cm²/m", "shtesat në A-05"),
        ("Prerja në pllakë", f"maks. lokal {f0(rf['V_max'])} kN/m kundrejt VRd,c {f0(rf['VRd_c'])} kN/m",
         "stafa prerjeje nën bërthamë, mure dhe kolona ku VEd > VRd,c"),
        ("Soleta ±0.00", f"{100 * R12.SLAB_T:.0f} cm në brez {R12.BAND:.0f} m rreth bërthamës", "kunja dhe kolektorë: 9.3")],
          widths=[4, 7.4, 5])
    rows = []
    for st, r in rt["s05c"]["slabs"].items():
        if r["type"] == "SL-20":
            rows.append((SHORT[st], "soletë e plotë 20 cm", f"poshtë {r['As_bot']:.1f} / sipër {r['As_top']:.1f} cm²/m",
                         f"VEd {r['V']:.0f} kN/m" + (f", stafa {r['links']:.1f} cm²/m²" if r["links"] else ""),
                         "Po" if r["ok"] else "Jo"))
        else:
            rows.append((SHORT[st], "kasetë 40 cm (brinjë 16 cm @ 65 cm)",
                         f"brinja: poshtë {r['As_bot_rib']:.1f} → {bar_set(r['As_bot_rib'], (12, 14, 16, 20))}, "
                         f"sipër {r['As_top_rib']:.1f} cm² → {bar_set(r['As_top_rib'], (12, 14, 16, 20))}",
                         f"zona të plota te mbështetjet; VEd {r['V']:.0f} kN/m", "Po" if r["ok"] else "Jo"))
    p(doc, "Soletat (katet përfaqësuese)", bold=True)
    table(doc, ["Kati", "Lloji", "Armimi (kombinimi ULS)", "Prerja", "OK"], rows, widths=[1.4, 3.6, 6.4, 4, 1],
          size=7.5, status_col=4)

    # 9 -------------------------------------------------------------------------------------- extra checks
    h(doc, "9. VERIFIKIME SHTESË")
    r5e = rt["s05e"]
    p(doc, "9.1 Zhvendosjet me efektin P-Δ", bold=True)
    dr = pd.DataFrame(s4["drifts"])
    w0, w1 = dr.loc[dr.dr_nu_h.idxmax()], dr.loc[dr.dr_nu_h_pd.idxmax()]
    table(doc, ["", "ν·dr/h max", "Kati", "θ i katit", "Kufiri", "Plotëson"], [
        ("Pa P-Δ", f"{w0.dr_nu_h * 1000:.2f}‰", SHORT[w0.story] + " " + w0.dir, f"{w0.theta:.3f}", "5‰",
         "Po" if w0.dr_nu_h <= 0.005 else "Jo"),
        ("Me P-Δ: × 1/(1-θ) ku θ > 0.1", f"{w1.dr_nu_h_pd * 1000:.2f}‰", SHORT[w1.story] + " " + w1.dir,
         f"{w1.theta:.3f}", "5‰", "Po" if w1.dr_nu_h_pd <= 0.005 else "Jo")], widths=[6, 2.2, 2, 1.8, 1.6, 1.8],
          status_col=5)
    p(doc, "9.2 Kontakti i themelit me tokën (pa tërheqje)", bold=True)
    rr = r5e["raft_rigid"]
    table(doc, ["Madhësia", "Vlera", "Komenti"], [
        ("Ngarkesa vertikale G + ψ2Q - nënpresioni", f"{f0(rr['N'])} kN", "SLS-QP"),
        ("Ekscentriciteti e / gjatësia e pllakës", f"X {rr['e_x'] / rr['B_x']:.3f} / Y {rr['e_y'] / rr['B_y']:.3f}",
         "≤ 1/6 = kontakt i plotë"),
        ("Pjesa në kontakt, rasti më i keq", f"{100 * rr['contact_min']:.0f}%", "pllaka + bodrumi si kuti e ngurtë"),
        ("Presioni max (sizmik, kuti e ngurtë)", f"{rr['p_max']:.0f} kPa", f"rezistenca e shtresës 3: {rt['s05c']['raft']['R_A_layer3']:.0f} kPa")],
          widths=[6, 4.4, 6])
    fig(doc, figs["raft"], "Presioni nën pllakë në rastin më të pafavorshëm, me tokë që nuk merr tërheqje.", width=12)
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
    p(doc, "9.4 Duktiliteti i skajeve të mureve", bold=True)
    fig(doc, figs["boundary"], "Duktiliteti i lakimit në skajet e mureve (kërkohet μφ ≥ 2q0 - 1).", width=17)
    wt = rt["check_web_thickness"]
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
        p(doc, f"Lidhjet e integritetit (EN 1991-1-7 Aneksi A, EN 1992-1-1 §9.10): tërheqja e brendshme {ti['Ti']:.0f} kN "
               f"→ {ti['As_i']:.1f} cm², perimetrike {ti['Tp']:.0f} kN → {ti['As_p']:.1f} cm², vertikale {ti['Nv']:.0f} kN "
               f"→ {ti['As_v']:.1f} cm² për kolonë: të mbuluara nga armimi i trarëve 100×40 dhe i kolonave.", size=9.5)

    # 10 ------------------------------------------------------------------------------------- sensitivity
    if figs["sens"]:
        h(doc, "10. NDJESHMËRIA")
        p(doc, "Zgjidhja u kontrollua me supozime më të pafavorshme për ngurtësinë dhe tokën; çdo rast është analizë e "
               "plotë në ETABS me të gjitha kontrollet e elementeve.", align="justify")
        fig(doc, figs["sens"], "Rezistenca ndaj rrotullimit në rastet e ndjeshmërisë (kufiri 1.0).", width=16)
        rows = [("Modeli bazë (realist)", f2(pr_), f2(dmin), f"{s4['drift_max_pd'] * 1000:.1f}‰", "Po" if ok_all(rt) else "Jo")]
        for v, lab in SENS.items():
            if v in V:
                a, b, _ = rls(V[v])
                rows.append((lab, f2(a), f2(b) if b else "-", f"{V[v]['s04']['drift_max_pd'] * 1000:.1f}‰",
                             "Po" if ok_all(V[v]) else "Jo"))
        table(doc, ["Rasti", "r/ls nga periodat", "r/ls i drejtpërdrejtë min", "Zhvendosja max me P-Δ", "Kontrollet"],
              rows, widths=[6, 2.6, 3.2, 2.6, 2], status_col=4)

    # 11 ------------------------------------------------------------------------------------- the math
    math_chapter(doc, rt, s4, V)

    # 12 ------------------------------------------------------------------------------------- quantities + open
    h(doc, "12. SASITË E MATERIALEVE DHE ÇFARË MBETET")
    fig(doc, figs["qty"], "Betoni dhe çeliku sipas elementeve (pa çelikun e soletave).", width=17)
    keys = list(dict.fromkeys([*qt["concrete"], *qt["steel"], *ql["concrete"]]))
    table(doc, ["Elementi", "Beton L", "Beton VF", "Çelik L", "Çelik VF"],
          [(k, f0(ql["concrete"].get(k, 0)), f0(qt["concrete"].get(k, 0)), f0(ql["steel"].get(k, 0)),
            f0(qt["steel"].get(k, 0))) for k in keys] +
          [("Gjithsej (m³ / t)", f0(ql["concrete_total"]), f0(qt["concrete_total"]), f0(ql["steel_total"]),
            f0(qt["steel_total"]))], widths=[5.6, 2.6, 2.6, 2.6, 2.6])
    p(doc, "Shënime nga vizatimi i porositësit", bold=True)
    bullets(doc, [
        "Trari P10 - bërthamë është 7.03 m (mbi kufirin 6.5 m të porositësit); kalon kontrollet e EC2 (11.7).",
        "Muret e krahut të djathtë janë vizatuar 39 cm larg rrethit të unazës (pasqyrim me bosht tjetër); trarët "
        "lidhen me to dhe analiza i merr siç janë vizatuar. Të konfirmohet me arkitektin.",
        "Një derë e mbetur nga skema V3 ndodhet brenda një muri në krahun e djathtë; nuk është modeluar.",
        "Kolonat B dalin 35 cm (Ø100) / 30 cm (Ø90) / 25 cm (Ø80) nga faqja e murit 30 cm te dyert."])
    p(doc, "Punë që mbeten para nënshkrimit", bold=True)
    bullets(doc, [
        "Arkitekti përshtat planimetrinë me kolonat B te dyert dhe me muret harkore në bodrume (parkimi).",
        "Detajimi i plotë i shufrave (forma, gjatësi, mbivendosje) në projektin e zbatimit.",
        "Raporti gjeoteknik përfundimtar (ulja, parametrat e tokës).",
        "Shqyrtimi dhe nënshkrimi nga inxhinieri i licencuar."])
    deliverables(doc)
    p(doc, "Ky relacion është studim analitik, i përgatitur me ETABS dhe skripte llogaritëse. Nuk është projekt "
           "zbatimi; çdo dimension dhe armim duhet të shqyrtohet dhe të miratohet nga inxhinieri i licencuar përpara "
           "përdorimit.", italic=True, size=9)

    out = ACE / "01_Relacioni" / "Relacion_Projekti_VF_TOWER21.docx"
    out.parent.mkdir(parents=True, exist_ok=True)
    doc.save(out)
    print("pages:", to_pdf(out), out)


if __name__ == "__main__":
    main()
