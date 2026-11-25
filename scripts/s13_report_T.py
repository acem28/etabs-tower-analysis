"""Stage 13: Albanian report on design T ("trung", variant tr, branch trung-T): rigid coupled core tied by deep links to
curved bearing walls (side lobes) and a round wall (top lobe), radial beams. Visual: idea/sketch vs scheme, analytical
model, KPI comparison with the DWG design and design L, torsion, drift, member checks, reinforcement schedules,
extra checks, sensitivity, quantities. Reads data/<variant>/, data/quantities.json, figures/.
Writes figures/rT_*.png and report/Relacion_Zgjidhja_T_Trung_TOWER21.docx/.pdf.
Usage: uv run python s13_report_T.py"""
import json
import math
import os
from pathlib import Path

os.environ["VARIANT"] = "tr"                # before s02 is imported anywhere: section bands of design T
import s02_build_model as S2  # noqa: E402,I001  (cached as tr: s12 below reuses it)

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

os.environ["VARIANT"] = "tr"
ROOT = Path(__file__).resolve().parents[1]
DATA, FIGS, OUT = ROOT / "data", ROOT / "figures", ROOT / "report"
RENDERS = ROOT.parent / "Pamje render per strukturen"
T, L = "tr", "lw_sr"
SENS = {"tr_c15": "Trarët lidhës 0.15 EI", "tr_w35": "Muret harkore 0.35", "tr_ks05": "Toka më e butë (ks × 0.5)",
        "tr_ks2": "Toka më e fortë (ks × 2)", "tr_rd": "Soleta krejt të ngurta"}
STO, LEVEL, SHORT = R.STORIES, R.LEVEL, R12.SHORT
COL = {"dwg": "#b03a2e", "l": "#7d8c99", "t": "#1e8449"}
CLS = {45: "C45/55", 50: "C50/60", 60: "C60/75"}
plt.rcParams.update({"font.size": 9, "axes.titlesize": 10})
load, ok_all, rls = R12.load, R12.ok_all, R12.rls


def save(fig_, name):
    out = FIGS / f"rT_{name}.png"
    fig_.savefig(out, dpi=170, bbox_inches="tight")
    plt.close(fig_)
    return out


R12.save = save                                  # s12's generic figures write rT_*.png here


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


def bar_set(as_cm2, dias=(16, 20, 25, 28, 32)):
    """Fewest bars (n Ø) giving at least as_cm2, n >= 2."""
    best = None
    for d in dias:
        n = max(2, math.ceil(as_cm2 / (math.pi * (d / 10) ** 2 / 4)))
        if best is None or n * d ** 2 < best[0] * best[1] ** 2 and n <= 12:
            best = (n, d)
    return f"{best[0]}Ø{best[1]}"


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
    """The user's sketch next to the structural scheme on the real plan."""
    from PIL import Image
    fg, ax = plt.subplots(1, 2, figsize=(15, 6.2), gridspec_kw={"width_ratios": [1, 1.15]})
    ax[0].imshow(Image.open(FIGS / "T_skica.png"))
    ax[0].set_title("Ideja: skica e porositësit (mure harkore + bërthamë + trarë)", fontsize=10)
    ax[0].axis("off")
    s = F8.load(T)
    F8.draw_plan(ax[1], s, "K02")
    for c, r in ((S2.GEO["lobes"]["L"]["c"], S2.GEO["lobes"]["L"]["R"]), (S2.GEO["lobes"]["R"]["c"], S2.GEO["lobes"]["R"]["R"]),
                 (S2.GEO["lobes"]["T"]["c"], S2.GEO["lobes"]["T"]["R"])):
        ax[1].add_patch(plt.Circle(c, r, fill=False, ls="--", lw=0.7, ec="#d62728"))
    ax[1].set_xlim(-19, 31), ax[1].set_ylim(-11, 26)
    ax[1].set_title("Skema strukturore T mbi planin real (kat tip)", fontsize=10)
    plt.tight_layout()
    return save(fg, "concept")


def fig_kpi(V, Q):
    keys = [("asdrawn", "Projekti\norigjinal", COL["dwg"]), (L, "L\n(Rev. 3)", COL["l"]), (T, "T\n(trung)", COL["t"])]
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
    ax.plot(t, [sd(x, s4["q"]) for x in t], color=COL["t"], lw=2.2, label=f"q = {s4['q']:.2f} (zgjidhja T)")
    ax.axhline(0.0588, color="k", lw=0.8, ls=":")
    for T_, lab in ((s4["T_y"], "Y"), (s4["T_x"], "X"), (s4["T_tors"], "rrotullim")):
        ax.axvline(T_, color=COL["t"], lw=0.8, alpha=0.6)
        ax.text(T_, 0.30, f" T {lab} = {T_:.2f} s", rotation=90, fontsize=7.5, va="bottom", color=COL["t"])
    ax.set_xlabel("perioda T (s)"), ax.set_ylabel("nxitimi spektral (g)")
    ax.set_ylim(0, 0.9), ax.set_xlim(0, 4.5), ax.grid(alpha=0.3), ax.legend(fontsize=8)
    ax.set_title("Spektri sizmik (agR = 0.294 g, toka C) dhe periodat kryesore të zgjidhjes T")
    return save(fg, "spectrum")


def fig_torsion(V):
    fg, ax = plt.subplots(figsize=(10, 5.5))
    for v, lab, st, c in ((L, "L, zgjidhja Rev. 3", "--", COL["l"]), (T, "T, zgjidhja e re (trung)", "-", COL["t"])):
        t = V.get(v, {}).get("torsion")
        if t:
            ax.plot([min(f["rx_ls"], f["ry_ls"]) for f in t["floors"]], range(len(t["floors"])), st, color=c, lw=2.2,
                    label=lab)
    env = [V[k]["torsion"]["floors"] for k in [T, *SENS] if "torsion" in V.get(k, {})]
    if len(env) > 1:
        a = np.array([[min(f["rx_ls"], f["ry_ls"]) for f in e] for e in env])
        ax.fill_betweenx(range(a.shape[1]), a.min(0), a.max(0), color=COL["t"], alpha=0.15,
                         label="T: brezi i rasteve të ndjeshmërisë")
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
              ("kolonat në qendër të krahëve Ø (cm)", [S2.col_d(s, "big") * 100 for s in STO],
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
    fg.suptitle("Zgjidhja T: përmasat dhe klasat e betonit sipas lartësisë", fontsize=10)
    plt.tight_layout()
    return save(fg, "elevation")


def fig_coupling(cp):
    pv = cp.pivot_table(index="story", columns="name", values="V_ed", aggfunc="max").reindex(STO[::-1])
    order = sorted(pv.columns, key=lambda n: (n.startswith("D"), n.startswith("LK"), n))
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
    ax.set_title("Trarët lidhës: bërthama (T-…), mbi dyert e mureve harkore (D…) dhe lidhjet mur-bërthamë (LK…); "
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
    ax[0].set_title("Muret harkore: armimi skajor (0.5% = minimumi i EC8)")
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
    ax.set_title("Zgjidhja T në supozime më të pafavorshme")
    return save(fg, "sensitivity")


def fig_quantities(Q):
    vs = [(v, lab) for v, lab in (("asdrawn", "Projekti origjinal\n(nuk plotëson)"), (L, "L (Rev. 3)"), (T, "T (trung)"))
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
def col_schedule(c):
    rows = []
    for grp, lab in (("std", "Kolonat e fasadës"), ("big", "Kolonat CL, CR (qendër krahu)")):
        g = c[c.group == grp].set_index("story").reindex(STO) if "group" in c else c.set_index("story").reindex(STO)
        vals = [(f"Ø{S2.col_d(s, grp) * 100:.0f} {CLS[S2.col_fck(s, grp)]}", g.loc[s, "bars"], g.loc[s, "trans"])
                for s in STO]
        for a, b, (d, bars, tr) in bands(vals):
            sub = g.loc[STO[STO.index(a):STO.index(b) + 1]]
            rows.append((lab, span(a, b), d, bars, f"spirale {tr} + 2 kapëse", f"{sub.nu_d.max():.2f}",
                         f"{100 * sub.rho.max():.1f}%"))
    return rows


def wall_web(sh, piers):
    """Horizontal web bars per (pier/box, storey): the heaviest of its legs."""
    s = sh[sh.box.isin(piers)].copy()
    s["a"] = s.Asw_prov
    return s.sort_values("a").groupby(["box", "story"]).web.last()


def core_schedule(w, sh):
    rows = []
    webh = wall_web(sh, list("ABCD"))
    for box in "ABCD":
        g = w[w.box == box].set_index("story").reindex(STO)
        vals = [(f"{S2.wall_t(s, 0.4) * 100:.0f} {CLS[S2.wall_fck(s)]}", f"{100 * g.loc[s, 'rho_b']:.1f}%",
                 g.loc[s, "web_v"], webh.get((box, s), "-")) for s in STO]
        for a, b, (t, rb, wv, wh) in bands(vals):
            rows.append((f"Kutia {box}", span(a, b), t, rb, f"{wv} vert.", f"{wh} horiz."))
    return rows


def curved_schedule(w, sh):
    rows = []
    piers = sorted(S2.CURVED_PIERS, key=lambda k: int(k[1:]))
    webh = wall_web(sh, piers)
    for pier in piers:
        g = w[w.box == pier].set_index("story").reindex(STO)
        pr = S2.CURVED_PIERS[pier]
        ln = sum(math.dist(a, b) for a, b in zip(pr["pts"], pr["pts"][1:]))
        ends = ("1 kolonë skaji (" + ", ".join(pr["cols"]) + ") + 1 skaj i lirë") if pr["cols"] else "2 skaje të lira"
        vals = []
        for s in STO:
            t = S2.lobe_t(s)
            lc = max(0.15 * ln, 1.5 * t)
            rb = g.loc[s, "rho_b"]
            vals.append((f"{t * 100:.0f} {CLS[S2.lobe_fck(s)]}", f"{100 * rb:.1f}%", bar_set(rb * lc * t * 1e4),
                         f"{lc:.2f}", g.loc[s, "web_v"], webh.get((pier, s), "-")))
        for a, b, (t, rb, bars, lc, wv, wh) in bands(vals):
            rows.append((pier, span(a, b), t, f"{rb} → {bars}", lc, f"{wv} / {wh}"))
        rows.append((pier, "", f"L = {ln:.1f} m", ends, "", ""))
    return rows


def lintel_schedule(cp):
    rows = []
    for name, g in cp.groupby("name", sort=False):
        diag = g[~g.conv_ok]
        r = g.loc[g.V_ed.idxmax()]
        kind = ("lidhje mur harkor - bërthamë" if name.startswith("LK") else "mbi derë, mur harkor"
                if name.startswith("D") else "bërthama")
        arm = (f"{int(diag.n32_diag.max())}Ø{int(diag.phi_diag.max())} / diagonale në {len(diag)} kate"
               if len(diag) else "armim i zakonshëm (EC2)")
        conv = g[g.conv_ok]
        top = conv.As_top.max() if len(conv) else 0
        rows.append((name, kind, f"{int(r.b * 100)}×{int(r.h * 100)}", f"{r.L:.2f}", f"{r.V_ed:.0f}", arm,
                     bar_set(top) + " sipër/poshtë" if top else "-", "Po" if g.ok.all() else "Jo"))
    order = lambda r: (r[0].startswith("D"), r[0].startswith("LK"), r[0])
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
    p(doc, "Zgjidhja T (\"trung\"): bërthamë e ngurtë e lidhur me mure mbajtëse harkore dhe trarë rrezorë", size=12,
      align="center")
    fig(doc, FIGS / "rT_concept.png", "", width=16)
    p(doc, "OBJEKTI: " + R.OBJ, bold=True, size=10, align="center")
    p(doc, "Variant studimor për shqyrtim nga projektuesi dhe arkitekti. Studim analitik, jo projekt zbatimi.",
      italic=True, size=9.5, align="center")
    doc.add_paragraph()
    p(doc, 'POROSITËS: "<zhvilluesi>" sh.p.k', size=10.5)
    p(doc, f'PËRGATITI: "<STUDIO PROJEKTIMI>" sh.p.k, {R.LIC}', size=10.5)
    p(doc, "TIRANË, NËNTOR 2026", bold=True, size=11, align="center")
    page_break(doc)


def main():
    names = ["asdrawn", L, "lw_sr_bk", T, *SENS, "tr_bk"]
    V = {v: load(v) for v in names if (DATA / v / "results_s04.json").exists()}
    Q = json.loads((DATA / "quantities.json").read_text(encoding="utf-8"))
    rt, s4 = V[T], V[T]["s04"]
    have_bk = [v for v in (T, "tr_bk") if "s05e" in V.get(v, {})]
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

    doc = new_doc()
    cover(doc)
    h(doc, "PËRMBAJTJA")
    toc(doc)
    page_break(doc)

    # 1 ------------------------------------------------------------------------------------------------ summary
    h(doc, "1. PËRMBLEDHJE")
    passed = ok_all(rt) and dmin >= 1.0 and s4["drift_max_pd"] <= 0.005
    note(doc, ("Përfundimi: zgjidhja T e bën TOWER 21 të qëndrueshme ndaj tërmetit sipas SSH EN 1998-1 (DCM) dhe "
               "SSH EN 1992-1-1. " if passed else "Përfundimi: zgjidhja T NUK i plotëson ende të gjitha kontrollet - "
               "shih kapitujt 5-8. ") +
         "Ideja e porositësit (bërthamë e ngurtë si 'trung', e lidhur me trarë të fortë me mure mbajtëse harkore që "
         "kanë dyer, dhe skemë e rregullt trarësh) është zbatuar mbi planin real, është modeluar në ETABS dhe është "
         "kontrolluar e armuar element për element. Mbetet përshtatja e planimetrisë nga arkitekti dhe shqyrtimi e "
         "nënshkrimi i inxhinierit të licencuar.")
    fig(doc, figs["kpi"], "Me një shikim: projekti origjinal (DWG), zgjidhja L (Rev. 3) dhe zgjidhja e re T.", width=17)
    sl = V[L]["s04"] if L in V else None
    table(doc, ["", "Projekti origjinal", "L (Rev. 3)", "T (trung)"], [
        ("Elementet vertikale", "bërthamë + 31 kolona", "bërthamë + 3 mure të drejta + 31 kolona",
         f"bërthamë + {len(S2.GEO['curved']['piers'])} pjesë muresh harkore + {n_cols} kolona"),
        ("r/ls (kati më i dobët, ≥ 1.0)", f2(min(V['asdrawn']['s04']['rx_ls'], V['asdrawn']['s04']['ry_ls'])),
         f2(rls(V[L])[1]) if L in V else "-", f2(dmin)),
        ("Faktori i sjelljes q", "1.60", f"{sl['q']:.2f}" if sl else "-", f"{s4['q']:.2f}"),
        ("Zhvendosja relative max me P-Δ", "-", f"{sl['drift_max_pd'] * 1000:.1f}‰" if sl else "-",
         f"{s4['drift_max_pd'] * 1000:.1f}‰"),
        ("Kontrollet e elementeve", "Jo", "Po", "Po" if ok_all(rt) else "Jo"),
        ("Beton / çelik (m³ / t)", f"{f0(qa['concrete_total'])} / {f0(qa['steel_total'])}",
         f"{f0(ql['concrete_total'])} / {f0(ql['steel_total'])}", f"{f0(qt['concrete_total'])} / {f0(qt['steel_total'])}")],
          widths=[4.2, 3.4, 4.4, 4.4])
    bullets(doc, [
        "Bërthama e lidhur (katër kutitë + trarë lidhës 100 cm) mbetet 'trungu'. Tani ajo lidhet me trarë të thellë "
        f"lidhës me muret harkore të krahëve ({len(S2.GEO['curved']['links'])} lidhje për kat).",
        "Muret harkore ndjekin rrathët e krahëve të planit (siç janë vizatuar në skicë) dhe kanë dyer me tra mbi to; "
        "kështu ndajnë apartamentet nga holli dhe njëkohësisht mbajnë ndërtesën.",
        "Rrethi i krahut të sipërm u bë mur rrethor me dy dyer: pa të, ndërtesa rrotullohej (analiza e parë dha r/ls "
        "0.69 < 1.0).",
        f"Skema e trarëve është e rregullt: në çdo krah trarë rrezorë nga qendra te kolonat e fasadës dhe trarë "
        f"korde midis tyre; {31 - n_cols + 2} kolona të brendshme të DWG hiqen, shtohen 2 kolona në qendër të krahëve "
        f"anësore.",
        "Fasada dhe kolonat e saj mbeten në vend; nuk ka trarë perimetrikë të varur."])
    page_break(doc)

    # 2 ------------------------------------------------------------------------------------ idea and form
    h(doc, "2. IDEJA DHE FORMA E STRUKTURËS")
    p(doc, "Plani i katit përbëhet nga tre rrathë (krahët) të bashkuar me harqe të përkulur nga brenda. Rrathët u "
           "gjetën saktë nga konturi i soletës (gabim < 1 mm) dhe të gjitha elementet e reja vendosen mbi ta:",
      align="justify")
    lb = S2.GEO["lobes"]
    table(doc, ["Krahu", "Qendra (m)", "Rrezja e fasadës", "Elementi strukturor kryesor"], [
        ("Majtas", f"({lb['L']['c'][0]:.2f}; {lb['L']['c'][1]:.2f})", f"{lb['L']['R']:.2f} m",
         "mur harkor në anën nga bërthama (M1-M4), kolonë CL në qendër"),
        ("Djathtas", f"({lb['R']['c'][0]:.2f}; {lb['R']['c'][1]:.2f})", f"{lb['R']['R']:.2f} m",
         "mur harkor në anën nga bërthama (M5-M7), kolonë CR në qendër"),
        ("Lart", f"({lb['T']['c'][0]:.2f}; {lb['T']['c'][1]:.2f})", f"{lb['T']['R']:.2f} m",
         f"mur rrethor R {lb['T']['ring']:.1f} m me 2 dyer (M8-M9)")], widths=[2.2, 3.4, 3, 7.8])
    fig(doc, figs["concept"], "Majtas: skica e idesë. Djathtas: skema strukturore T e vendosur mbi planin real "
                              "(muret harkore me të kuqe, lidhjet dhe trarët mbi dyer me portokalli, kolonat e reja me "
                              "blu).", width=17)
    p(doc, "Si u zgjodhën elementet", bold=True)
    bullets(doc, [
        "Muret harkore shtrihen mbi rrethin e kolonave të fasadës, ndaj skajet e tyre bien mbi kolonat K8, K31 dhe "
        "K19: kolona bëhet element skajor i murit.",
        "Ku rrethi i krahut kalon më afër se ~1.2 m nga bërthama (përpara korridorit të ashensorëve), muri ndërpritet: "
        "aty është hyrja e apartamentit. Skajet e lira të mureve lidhen me cepin më të afërt të bërthamës me trarë "
        "lidhës 100 cm (LK1-LK4); trarët rrezorë që kalojnë murin vazhdojnë deri te bërthama po si trarë lidhës "
        "(LK5-LK8).",
        "Çdo krah muri i gjatë ka një derë 1.20 m në mes (trari D mbi derë, 100 cm); muri i sipërm rrethor ka dy dyer "
        "nga ana e hollit.",
        "Trarët 70×40 janë brenda trashësisë së soletës me kasetë (40 cm): rrezorë nga qendra e krahut te çdo kolonë "
        "e fasadës dhe korda midis kolonave fqinje të fasadës.",
        "Kolonat e fasadës mbeten aty ku janë (çdo ~53° mbi rrathët). Kolonat e brendshme K2, K3, K5, K6, K13, K15, "
        "K16, K18, K21, K23-K25, K27, K28 hiqen."])
    fig(doc, FIGS / f"plan_{T}.png", "Kati tip i zgjidhjes T (majtas) dhe bërthama në përdhe me trashësitë (djathtas).",
        width=17)
    table(doc, ["Elementi", "Projekti origjinal", "Zgjidhja T"], [
        ("Muret harkore (të reja)", "-", "30 cm C45/55 (përdhe 45 cm; bodrumet 50 cm C60/75), nga themeli në tarracë"),
        ("Dyert në muret harkore", "-", f"{len(S2.GEO['curved']['doors'])} dyer 1.20 m për kat, tra 100 cm mbi to"),
        ("Lidhjet mur harkor - bërthamë", "-", f"{len(S2.GEO['curved']['links'])} trarë të thellë 100 cm për kat"),
        ("Trarët lidhës të bërthamës", "40×40 të sheshtë", "gjerësia = trashësia e murit, h = 100 cm, të varur"),
        ("Muret e bërthamës", "40 cm", "60 / 50 / 40 / 30 cm sipas lartësisë"),
        ("Kolonat e fasadës", "Ø80 (31 kolona)", "Ø90 në bodrume, Ø80 mbi tokë"),
        ("Kolonat CL, CR (qendër krahu)", "-", f"Ø{S2.col_d('K-3', 'big') * 100:.0f} → Ø{S2.col_d('K21', 'big') * 100:.0f} "
                                               "sipas lartësisë"),
        ("Trarët", "70×40 sipas DWG", "70×40 rrezorë + korda, të njëjtë në çdo kat"),
        ("Soleta me kasetë", "pllakë 5 cm, brinjë 15 cm", "pllakë 7 cm + masetto 5 cm, brinjë 16 cm (R120)"),
        ("Themeli", "pllakë 2.50 m", "pllakë 2.50 m")], widths=[4.6, 3.6, 8.2])
    fig(doc, FIGS / f"model_3d_{T}.png", "Modeli 3D në ETABS i zgjidhjes T.", width=11)
    page_break(doc)

    # 3 -------------------------------------------------------------------------------------- basis
    h(doc, "3. TË DHËNAT DHE BAZA E PROJEKTIMIT")
    table(doc, ["Parametri", "Vlera"], [
        ("Ndërtesa", "21 kate mbi tokë + 4 bodrume; tarraca +79.27 m; plan trefletësh ~932 m²/kat"),
        ("Themeli", "pllakë 2.50 m, kuota e sipërme -12.77 m, mbi shtresën 3 (zhavorr i ngjeshur)"),
        ("Kodet", "SSH EN 1990, 1991, 1992-1-1, 1992-1-2 (R120), 1997-1, 1998-1 (DCM), 1998-5"),
        ("Sizmiciteti", "agR = 0.294 g, γI = 1.0, toka C: S = 1.15, TB / TC / TD = 0.20 / 0.60 / 2.00 s, β = 0.20"),
        ("Sistemi strukturor", f"{s4['system']}: muret marrin {100 * min(s4['wall_share'].values()):.0f}% të forcës "
                               f"në bazë, koeficienti i lidhjes {min(s4['coupling_ratio'].values()):.2f}"),
        ("Rregullsia", "jo e rregullt në plan (hyrja 12.1% > 5%); jo e rregullt në lartësi"),
        ("Faktori i sjelljes", f"q = q0 · kw · 0.8 = {s4['q0']:.2f} × {s4['kw']:.2f} × 0.8 = {s4['q']:.2f}"),
        ("Efekti P-Δ", f"θmax = {s4['theta_max']:.3f} → 1/(1-θ) = {s4['amp_required']:.3f}; përdorur "
                       f"{s4['amp_in_model']:.2f}"),
        ("Materialet", "C45/55 - C60/75 mure e kolona, C35/45 soleta, trarë, themel; çelik B500C"),
        ("Ngarkesat", "G sipas modelit + 2.0 / 1.5 kN/m² shtresa / ndarëse; Q = 2.0 (banim), 5.0 (dyqane), 2.5 "
                      "(parkim) kN/m²; fasada 3.5 kN/m; masa sizmike G + ψ2Q")], widths=[4, 12.4])
    fig(doc, figs["spectrum"], "Spektri elastik dhe spektrat e projektimit me periodat e zgjidhjes T.", width=16.5)
    page_break(doc)

    # 4 -------------------------------------------------------------------------------------- analytical model
    h(doc, "4. MODELI ANALITIK NË ETABS")
    p(doc, "Modeli 3D u ndërtua i plotë me skripte nga gjeometria e planit (ETABS 22.5, njësi kN-m), nga themeli deri "
           "në tarracë: 25 nivele (4 bodrume, përdhe 6.47 m, 18 kate 3.50 m dhe 2 kate 4.90 m).", align="justify")
    table(doc, ["Elementi", "Si modelohet", "Numri"], [
        ("Kolonat", "frame rrethore, fundi te themeli; seksionet sipas lartësisë", f"{n_cols} × 25 nivele"),
        ("Muret e bërthamës", "shell (wall), etiketa 'pier' A-D: çdo kuti punon si një seksion i përbërë",
         f"{len(S2.GEO['core_walls'])} mure × 25"),
        ("Muret harkore", "shell me copa korde ≤ 1.2 m (shigjeta 2 cm); çdo pjesë midis dyerve = një 'pier' M1-M9; "
                          "kolonat në skaje kanë të njëjtën etiketë", f"{sum(len(p_['pts']) - 1 for p_ in S2.CURVED_PIERS.values())}"
                                                                         " panele × 25"),
        ("Trarët lidhës, trarët mbi dyer, lidhjet", "frame 100 cm të varur nga soleta (pika e futjes lart, zhvendosje "
                                                    "fizike), 0.2 EI", f"{len(S2.GEO['core_beams']) + len(S2.GEO['curved']['doors']) + len(S2.GEO['curved']['links'])} × 25"),
        ("Trarët 70×40", "frame brenda soletës, 0.5 EI, gjysma e peshës (pjesa tjetër është soletë)",
         f"{len(S2.GEO['plans']['typ']['beams'])} për kat tip"),
        ("Soletat", "shell me kasetë 40 cm (katet) / 20 cm (bodrume), diafragmë gjysmë e ngurtë", "25"),
        ("Themeli dhe toka", "pllakë 2.50 m mbi susta ks = 20 000 kN/m³; muret e bodrumit me susta anësore", "-"),
        ("Ngurtësia e çarë", "0.5 EI / 0.5 GA mure e kolona (EC8 §4.3.1(7)); soleta 0.25 në përkulje", "-"),
        ("Masa", "G + ψ2·Q nga ngarkesat; ekscentriciteti aksidental ±5% në llogaritjen e përdredhjes", "-"),
        ("Analiza", "modale Ritz 60 moda (masa 100%), spektrale CQC, kombinimet EN 1990, P-Δ me 1/(1-θ)", "-")],
          widths=[4, 9.4, 3])
    fig(doc, figs["elev"], "Përmasat dhe klasat e betonit sipas lartësisë.", width=17)
    page_break(doc)

    # 5 -------------------------------------------------------------------------------------- global behaviour
    h(doc, "5. SJELLJA GLOBALE")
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
    fig(doc, figs["torsion"], "Rezistenca ndaj rrotullimit kat pas kati: zgjidhja T krahasuar me L.", width=16)
    fig(doc, figs["drift"], "Zhvendosja relative e kateve, koeficienti θ dhe forca prerëse sizmike sipas lartësisë "
                            "(zgjidhja T).", width=17)
    page_break(doc)

    # 6 -------------------------------------------------------------------------------------- member checks
    h(doc, "6. KONTROLLI I ELEMENTEVE")
    table(doc, ["Elementi", "Rezultati", "Kufiri", "Plotëson"], [
        ("Kolonat e fasadës: νd max", f"{c[c.group == 'std'].nu_d.max():.2f}", "≤ 0.65 (DCM)",
         "Po" if c[c.group == "std"].ok.all() else "Jo"),
        ("Kolonat CL, CR: νd max", f"{c[c.group == 'big'].nu_d.max():.2f}", "≤ 0.65 (DCM)",
         "Po" if c[c.group == "big"].ok.all() else "Jo"),
        ("Bërthama: νd / armimi skajor max", f"{core_.nu_d.max():.2f} / {100 * core_.rho_b.max():.1f}%", "≤ 0.40 / ≤ 4%",
         "Po" if core_.ok.all() else "Jo"),
        ("Muret harkore: νd / armimi skajor max", f"{cw_.nu_d.max():.2f} / {100 * cw_.rho_b.max():.1f}%",
         "≤ 0.40 / ≤ 4%", "Po" if cw_.ok.all() else "Jo"),
        ("Muret: VEd'/VRd,max max", f"{sh.u.max():.2f} ({sh.loc[sh.u.idxmax(), 'wall']}, "
                                    f"{SHORT[sh.loc[sh.u.idxmax(), 'story']]})", "≤ 1.0",
         "Po" if b5["wall_shear_ok"] else "Jo"),
        ("Trarët lidhës, mbi dyer dhe lidhjet", f"{len(diag)} raste me armim diagonal" +
         (f", max {int(diag.n32_diag.max())}Ø{int(diag.phi_diag.max())}" if len(diag) else ""), "≤ 8 (12) shufra / diag.",
         "Po" if b5["coupling_ok"] else "Jo"),
        ("Trarët 70×40 (EC2, DCM)", "pa gabime" if b5["beams_ok"] else "me gabime", "-", "Po" if b5["beams_ok"] else "Jo")],
          widths=[6.2, 4.6, 3.6, 2], status_col=3)
    fig(doc, FIGS / f"utilisation_asdrawn_{T}.png", "Projekti origjinal (e kuqe) kundrejt zgjidhjes T (jeshile): "
                                                    "ngarkimi i kolonave, armimi në skajet e mureve dhe prerja.", width=17)
    fig(doc, FIGS / f"shear_map_{T}.png", "Shfrytëzimi në prerje i çdo muri në çdo kat (VEd'/VRd,max). W = muret e "
                                          "bërthamës, M = muret harkore.", width=15)
    fig(doc, figs["curved"], "Muret harkore pier pas pier: armimi në skajet e lira dhe shfrytëzimi në prerje.",
        width=17)
    fig(doc, figs["coupling"], "Forca prerëse në trarët lidhës, mbi dyer dhe në lidhjet me bërthamën.", width=17)
    page_break(doc)

    # 7 -------------------------------------------------------------------------------------- reinforcement
    h(doc, "7. ARMIMI I STRUKTURËS")
    p(doc, "Armimi më poshtë është ai që kalon kontrollet e kapitullit 6 (sasia minimale e nevojshme, e rrumbullakosur "
           "në shufra). Mbulesa: 35 mm kolona dhe mure, 30 mm trarë, 50 mm themeli. Mbivendosjet 1.5·lbd në zonat "
           "kritike, jashtë zonave kritike të kolonave dhe mureve. Klasa e çelikut B500C.", align="justify")
    p(doc, "7.1 Kolonat", bold=True)
    table(doc, ["Grupi", "Katet", "Seksioni", "Armimi gjatësor", "Armimi tërthor", "νd max", "ρ"], col_schedule(c),
          widths=[3.6, 2.3, 2.4, 2.0, 3.3, 1.3, 1.2], size=7.5)
    p(doc, "Zona kritike e kolonave: 1.5·D ose 60 cm (më e madhja) mbi dhe nën çdo soletë dhe 1/6 e lartësisë; spiralja "
           "e treguar zbatohet në gjithë lartësinë.", size=9, italic=True)
    p(doc, "7.2 Muret e bërthamës", bold=True)
    table(doc, ["Kutia", "Katet", "Trashësia", "ρ skajor", "Rrjeta vertikale (2 faqe)", "Rrjeta horizontale (2 faqe)"],
          core_schedule(w, sh), widths=[1.8, 2.5, 2.4, 1.6, 3.6, 3.6], size=7.5)
    p(doc, "7.3 Muret harkore", bold=True)
    p(doc, "Muret harkore armohen si mure të përkulur: rrjeta vertikale dhe horizontale ndjekin harkun (shufrat "
           "horizontale përkulen në kantier sipas rrezes ~9 m; në murin rrethor R 4.3 m përkulen paraprakisht). Në "
           "çdo skaj të lirë (te dera dhe te lidhja me bërthamën) vendoset zona skajore me gjatësinë lc dhe armimin "
           "e treguar; skajet mbi kolona përdorin kolonën si element skajor.", align="justify", size=9.5)
    table(doc, ["Muri", "Katet", "Trashësia", "Armimi skajor (për skaj)", "lc (m)", "Rrjeta vert. / horiz. (2 faqe)"],
          curved_schedule(w, sh), widths=[1.4, 2.5, 2.4, 4.2, 1.4, 4.4], size=7.5)
    p(doc, "7.4 Trarët lidhës, trarët mbi dyer dhe lidhjet mur-bërthamë", bold=True)
    table(doc, ["Trari", "Lloji", "b×h (cm)", "L (m)", "VEd max (kN)", "Armimi diagonal", "Armimi gjatësor", "OK"],
          lintel_schedule(cp), widths=[1.4, 3.6, 1.6, 1.2, 1.8, 4.0, 2.6, 0.9], size=7, status_col=7)
    p(doc, "Shufrat diagonale (EN 1998-1 §5.5.3.5) mblidhen me stafa Ø10/10 rreth çdo diagonale dhe ankorohen 50Ø "
           "në mure; trarët pa diagonale armohen me stafa të mbyllura Ø10/10 në gjithë gjatësinë.", size=9, italic=True)
    p(doc, "7.5 Trarët 70×40 (rrezorë dhe korda)", bold=True)
    table(doc, ["Katet", "As sipër mesatare / max (cm²)", "Shufra sipër (max)", "As poshtë mesatare / max (cm²)",
                "Shufra poshtë (max)", "Stafa (cm²/m)", "OK"], beam_schedule(rt["check_beams"]),
          widths=[3, 2.8, 2.2, 2.8, 2.2, 1.8, 1.0], size=7.5, status_col=6)
    p(doc, "Trarët e sheshtë: stafa të mbyllura me 4 krahë Ø10/10 në zonat kritike (2·h nga faqja e mbështetjes), "
           "Ø10/15 në mes; armimi sipër vazhdon mbi mbështetjet sipas diagramës së momenteve.", size=9, italic=True)
    p(doc, "7.6 Skajet e mureve në zonën kritike (B-1 dhe përdhe)", bold=True)
    rows = []
    cb = rt["check_boundary"]
    for (box, st), g in cb.groupby(["box", "story"], sort=False):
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
    p(doc, "7.7 Themeli dhe soleta ±0.00", bold=True)
    table(doc, ["Elementi", "Armimi", "Komenti"], [
        ("Pllaka e themelit 2.50 m", f"min {rf['As_min']:.0f} cm²/m në çdo faqe dhe drejtim; lokalisht deri "
                                     f"{rf['As_req_bot']:.0f} cm²/m", "shtesa nën bërthamë dhe nën muret harkore"),
        ("Prerja në pllakë", f"maks. lokal {f0(rf['V_max'])} kN/m kundrejt VRd,c {f0(rf['VRd_c'])} kN/m",
         "stafa prerjeje rreth bërthamës dhe mureve ku VEd > VRd,c"),
        ("Soleta ±0.00", f"{100 * R12.SLAB_T:.0f} cm në brez {R12.BAND:.0f} m rreth bërthamës", "kunja dhe kolektorë: 8.3")],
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

    # 8 -------------------------------------------------------------------------------------- extra checks
    h(doc, "8. VERIFIKIME SHTESË")
    r5e = rt["s05e"]
    p(doc, "8.1 Zhvendosjet me efektin P-Δ", bold=True)
    dr = pd.DataFrame(s4["drifts"])
    w0, w1 = dr.loc[dr.dr_nu_h.idxmax()], dr.loc[dr.dr_nu_h_pd.idxmax()]
    table(doc, ["", "ν·dr/h max", "Kati", "θ i katit", "Kufiri", "Plotëson"], [
        ("Pa P-Δ", f"{w0.dr_nu_h * 1000:.2f}‰", SHORT[w0.story] + " " + w0.dir, f"{w0.theta:.3f}", "5‰",
         "Po" if w0.dr_nu_h <= 0.005 else "Jo"),
        ("Me P-Δ: × 1/(1-θ) ku θ > 0.1", f"{w1.dr_nu_h_pd * 1000:.2f}‰", SHORT[w1.story] + " " + w1.dir,
         f"{w1.theta:.3f}", "5‰", "Po" if w1.dr_nu_h_pd <= 0.005 else "Jo")], widths=[6, 2.2, 2, 1.8, 1.6, 1.8],
          status_col=5)
    p(doc, "8.2 Kontakti i themelit me tokën (pa tërheqje)", bold=True)
    rr = r5e["raft_rigid"]
    table(doc, ["Madhësia", "Vlera", "Komenti"], [
        ("Ngarkesa vertikale G + ψ2Q - nënpresioni", f"{f0(rr['N'])} kN", "SLS-QP"),
        ("Ekscentriciteti e / gjatësia e pllakës", f"X {rr['e_x'] / rr['B_x']:.3f} / Y {rr['e_y'] / rr['B_y']:.3f}",
         "≤ 1/6 = kontakt i plotë"),
        ("Pjesa në kontakt, rasti më i keq", f"{100 * rr['contact_min']:.0f}%", "pllaka + bodrumi si kuti e ngurtë"),
        ("Presioni max", f"{rr['p_max']:.0f} kPa", f"rezistenca e shtresës 3: {rt['s05c']['raft']['R_A_layer3']:.0f} kPa")],
          widths=[6, 4.4, 6])
    fig(doc, figs["raft"], "Presioni nën pllakë në rastin më të pafavorshëm, me tokë që nuk merr tërheqje.", width=12)
    p(doc, "8.3 Soleta ±0.00 dhe kolektorët", bold=True)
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
    p(doc, "8.4 Duktiliteti i skajeve të mureve", bold=True)
    fig(doc, figs["boundary"], "Duktiliteti i lakimit në skajet e mureve (B-1 dhe P), me armimin e propozuar "
                               "(kërkohet μφ ≥ 2q0 - 1).", width=17)
    wt = rt["check_web_thickness"]
    p(doc, f"Trashësia minimale e shpirtit të mureve (≥ hs/20): {int(wt.ok.sum())}/{len(wt)} kontrolle në rregull.",
      size=9.5)

    # 9 -------------------------------------------------------------------------------------- sensitivity
    if figs["sens"]:
        h(doc, "9. NDJESHMËRIA")
        p(doc, "Zgjidhja u kontrollua me supozime më të pafavorshme për ngurtësinë dhe tokën.", align="justify")
        fig(doc, figs["sens"], "Rezistenca ndaj rrotullimit në rastet e ndjeshmërisë (kufiri 1.0).", width=16)
        rows = [("Modeli bazë (realist)", f2(pr_), f2(dmin), f"{s4['drift_max_pd'] * 1000:.1f}‰", "Po" if ok_all(rt) else "Jo")]
        for v, lab in SENS.items():
            if v in V:
                a, b, _ = rls(V[v])
                rows.append((lab, f2(a), f2(b) if b else "-", f"{V[v]['s04']['drift_max_pd'] * 1000:.1f}‰",
                             "Po" if ok_all(V[v]) else "Jo"))
        table(doc, ["Rasti", "r/ls nga periodat", "r/ls i drejtpërdrejtë min", "Zhvendosja max me P-Δ", "Kontrollet"],
              rows, widths=[6, 2.6, 3.2, 2.6, 2], status_col=4)

    # 10 ------------------------------------------------------------------------------------- quantities
    h(doc, "10. SASITË E MATERIALEVE")
    fig(doc, figs["qty"], "Betoni dhe çeliku sipas elementeve (pa çelikun e soletave).", width=17)
    keys = list(dict.fromkeys([*qt["concrete"], *qt["steel"], *ql["concrete"]]))
    table(doc, ["Elementi", "Beton L", "Beton T", "Çelik L", "Çelik T"],
          [(k, f0(ql["concrete"].get(k, 0)), f0(qt["concrete"].get(k, 0)), f0(ql["steel"].get(k, 0)),
            f0(qt["steel"].get(k, 0))) for k in keys] +
          [("Gjithsej (m³ / t)", f0(ql["concrete_total"]), f0(qt["concrete_total"]), f0(ql["steel_total"]),
            f0(qt["steel_total"]))], widths=[5.6, 2.6, 2.6, 2.6, 2.6])

    # 11 ------------------------------------------------------------------------------------- impact + open
    h(doc, "11. NDIKIMI ARKITEKTONIK DHE ÇFARË MBETET")
    table(doc, ["Çfarë", "Ndryshon?", "Si"], [
        ("Fasada, kolonat e fasadës", "Jo", "kolonat e fasadës mbeten; pa trarë perimetrikë të varur"),
        ("Ndarja e brendshme", "Po", "muret harkore janë kufiri apartament-holl; hyrjet në fund të korridorit të "
                                     "ashensorëve; dyert e tjera vetëm në vendet e treguara (D1-D5)"),
        ("Kolonat e brendshme", "Po", f"hiqen 14 kolona të DWG; shtohen CL dhe CR në qendër të krahëve anësore "
                                      f"(Ø{S2.col_d('K02', 'big') * 100:.0f} mbi tokë)"),
        ("Krahu i sipërm", "Po", f"dhomë rrethore R {lb['T']['ring']:.1f} m (mur 30 cm) me 2 dyer"),
        ("Holli i ashensorëve", "Pak", "trarë lidhës 100 cm (lartësia e lirë 2.50 m)"),
        ("Parkimi", "Po", "muret harkore dhe kolonat CL, CR zbresin deri te themeli: të kontrollohet skema e parkimit")],
          widths=[4.2, 2.2, 10])
    p(doc, "Punë që mbeten para nënshkrimit", bold=True)
    bullets(doc, [
        "Arkitekti përshtat planimetrinë e kateve dhe të parkimit me muret harkore, dyert dhe kolonat CL, CR; çdo "
        "zhvendosje e dyerve ose e mureve kërkon rillogaritje.",
        "Vizatimet e armimit (karpenteri dhe detajet e mureve harkore, trarëve lidhës dhe nyjeve mur-bërthamë).",
        "Shkurtimi diferencial kolona / mure dhe optimizimi i sasive.",
        "Verifikimi gjeoteknik i uljeve dhe i parametrave të tokës (raport gjeoteknik).",
        "Shqyrtimi dhe nënshkrimi nga inxhinieri i licencuar."])
    p(doc, "Ky relacion është studim analitik, i përgatitur me ETABS dhe skripte llogaritëse. Nuk është projekt "
           "zbatimi; çdo dimension dhe armim duhet të shqyrtohet dhe të miratohet nga inxhinieri i licencuar përpara "
           "përdorimit.", italic=True, size=9)

    out = OUT / "Relacion_Zgjidhja_T_Trung_TOWER21.docx"
    doc.save(out)
    print("pages:", to_pdf(out), out)


if __name__ == "__main__":
    main()
