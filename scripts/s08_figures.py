"""Stage 8 figures (no ETABS needed): floor plans and core details of every variant, drawn from geometry.json and
the s02 bands, plus the comparison charts from data/<variant>/ and data/quantities.json. PNGs go to figures/.
Usage: uv run python s08_figures.py asdrawn fixed eco eco_edge eco_outrig eco_lobe"""
import importlib
import json
import math
import os
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Polygon
import numpy as np
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
FIGS, DATA = ROOT / "figures", ROOT / "data"
BOX_COL = {"A": "#1f77b4", "B": "#2ca02c", "C": "#9467bd", "D": "#8c564b"}
NAME = {"asdrawn": "Projekti origjinal (DWG)", "fixed": "A – Përforcim i rëndë", "eco": "B – Bërthamë e lidhur",
        "eco_edge": "C – B + trarë perimetrikë", "eco_outrig": "D – B + mure lidhëse në katet 4.90 m",
        "eco_lobe": "E – B + mure në krahët e planit", "eco_flush": "C1 – B + trarë të sheshtë 150×40",
        "rec": "R – Zgjidhja e rekomanduar (C2 e optimizuar)"}
NAME["eco_edge"] = "C2 – B + trarë perimetrikë 40×80"
NAME["lw_sr"] = "L – Bërthamë e lidhur + 3 mure në krahë (pa trarë perimetrikë)"
NAME["rlw_sr"] = "R + 3 mure në krahë"
NAME["tr"] = "T – Trung: bërthamë + mure harkore + trarë rrezorë"
NAME["vf"] = "VF – skema e porositësit (DWG përfundimtar)"
NAME["vf_bb100"] = "VF – zgjidhja përfundimtare (mure harkore me kolona në skaje)"
NAME.update({k: "Skema A – struktura brenda arkitekturës" for k in ("paf", "paf2", "paf3", "paf4")})


def load(variant):
    os.environ["VARIANT"] = variant
    import s02_build_model as s02
    return importlib.reload(s02)


def wall_poly(p1, p2, t):
    (x1, y1), (x2, y2) = p1, p2
    ln = math.dist(p1, p2)
    nx, ny = -(y2 - y1) / ln * t / 2, (x2 - x1) / ln * t / 2
    return [(x1 + nx, y1 + ny), (x2 + nx, y2 + ny), (x2 - nx, y2 - ny), (x1 - nx, y1 - ny)]


def draw_plan(ax, s, story, core_only=False, labels=True):
    G = s.GEO
    pl = G["plans"]["typ"]
    if not core_only:
        ax.add_patch(Polygon(pl["slab_outline"], closed=True, fc="#f3f3f3", ec="#888", lw=0.8))
        for x1, y1, x2, y2 in pl["beams"]:
            ax.plot([x1, x2], [y1, y2], color="#c9a27a", lw=1.6, zorder=1)
        for _, _, a, b in (s.edge_chords() if s.EXTRAS & {"edge", "flush"} else []):
            ax.plot([a[0], b[0]], [a[1], b[1]], color="#d62728" if "edge" in s.EXTRAS else "#f7b6b2",
                    lw=3.2 if "edge" in s.EXTRAS else 6, zorder=2)
        cxy = s._cols()
        if "outrigger" in s.EXTRAS:
            for a, b in s.outrigger_lines():
                ax.plot([a[0], b[0]], [a[1], b[1]], color="#e377c2", lw=4, alpha=0.8, zorder=2)
        if "lobe" in s.EXTRAS:
            for a, b in s.LOBE_WALLS:
                ax.add_patch(Polygon(wall_poly(cxy[a], cxy[b], s.EXTRA_T * 2), fc="#e377c2", ec="k", lw=0.5, zorder=3))
        for pier, pr in getattr(s, "CURVED_PIERS", {}).items():          # design T: curved walls, doors, links
            for a, b in zip(pr["pts"], pr["pts"][1:]):
                ax.add_patch(Polygon(wall_poly(a, b, s.lobe_t(story) * 2), fc="#d62728", ec="none", zorder=3))
            if labels:
                m_ = pr["pts"][len(pr["pts"]) // 2]
                ax.text(m_[0] + 0.5, m_[1] + 0.5, pier, fontsize=6.5, color="#a01010", fontweight="bold", zorder=8)
        if getattr(s, "CURVED_PIERS", None):
            for x1, y1, x2, y2 in G["curved"]["doors"]:
                ax.plot([x1, x2], [y1, y2], color="#ff7f0e", lw=3, ls=":", zorder=6)
            for x1, y1, x2, y2 in G["curved"]["links"]:
                ax.plot([x1, x2], [y1, y2], color="#ff7f0e", lw=4, zorder=6, solid_capstyle="butt")
        for c in G["columns"]:
            dcol = s.col_d(story, c.get("group", "std"))
            ax.add_patch(Circle((c["x"], c["y"]), dcol / 2 * 1.6, fc="#1f4e79" if c.get("group") == "big" else "#555",
                                ec="k", lw=0.4, zorder=4))
            if labels:
                ax.text(c["x"] + 0.6, c["y"] + 0.5, c["id"], fontsize=5.5, color="#333")
    for w in G["core_walls"]:
        t = s.wall_t(story, w["t"])
        ax.add_patch(Polygon(wall_poly(w["p1"], w["p2"], t), fc=BOX_COL[s.CORE_BOX[w["id"]]], ec="k", lw=0.4,
                             alpha=0.85, zorder=5))
        if core_only:
            mx, my = (w["p1"][0] + w["p2"][0]) / 2, (w["p1"][1] + w["p2"][1]) / 2
            ax.text(mx, my, f"{w['id']}\n{t * 100:.0f}", fontsize=6.5, ha="center", va="center", color="w",
                    fontweight="bold", zorder=7)
    for b in G["core_beams"]:
        sec = s.lintel_sec(story, b)
        link = b["id"] in s.LINK_BEAMS
        deep = not sec.endswith("x40")
        (x1, y1), (x2, y2) = b["p1"], b["p2"]
        ax.plot([x1, x2], [y1, y2], color="#ff7f0e" if deep else "#d62728", lw=5 if deep else 2.2,
                ls=":" if link else "-", zorder=6, solid_capstyle="butt")
        if core_only:
            lab = sec.split("-")[1].replace("x", "×") + (" (nyje)" if link else "")
            ax.text((x1 + x2) / 2, (y1 + y2) / 2 + (0.25 if abs(y1 - y2) < 0.1 else 0), lab, fontsize=5.5,
                    ha="center", va="bottom", rotation=90 if abs(x1 - x2) < 0.1 else 0, color="#7a3b00", zorder=8)
    ax.set_aspect("equal")
    ax.axis("off")


def plans(variants):
    for v in variants:
        s = load(v)
        fig, ax = plt.subplots(1, 2, figsize=(13, 6.2), gridspec_kw={"width_ratios": [1.55, 1]})
        draw_plan(ax[0], s, "K01")
        ax[0].set_xlim(-19, 31), ax[0].set_ylim(-11, 26)
        ax[0].set_title(f"{NAME[v]}: kat tip (kolona Ø{s.col_d('K01') * 100:.0f} në përdhe)", fontsize=10)
        draw_plan(ax[1], s, "K01", core_only=True)
        ax[1].set_xlim(-1, 12.8), ax[1].set_ylim(-1, 8.6)
        t = sorted({round(s.wall_t(st, 0.4) * 100) for st in s.STORIES})
        ax[1].set_title(f"Bërthama në përdhe (trashësi cm; muret {t[0]}–{t[-1]} cm në lartësi)", fontsize=9)
        handles = [plt.Line2D([], [], color=c, lw=6, label=f"kutia {k}") for k, c in BOX_COL.items()]
        handles += [plt.Line2D([], [], color="#ff7f0e", lw=5, label="tra lidhës i thellë (h 100)"),
                    plt.Line2D([], [], color="#d62728", lw=2.2, label="tra/arkitra 40×40"),
                    plt.Line2D([], [], color="#d62728", lw=2.2, ls=":", label="lidhje me nyje")]
        if "curved" in s.EXTRAS:
            handles += [plt.Line2D([], [], color="#d62728", lw=4, label="mur harkor b.a. 30 cm (me derë)"),
                        plt.Line2D([], [], color="#ff7f0e", lw=3, ls=":", label="tra mbi derë (h 100)"),
                        plt.Line2D([], [], color="#1f4e79", marker="o", lw=0, ms=8, label="kolonë qendre krahu")]
        elif s.EXTRAS:
            handles += [plt.Line2D([], [], color={"edge": "#d62728", "flush": "#f7b6b2"}.get(next(iter(s.EXTRAS)), "#e377c2"), lw=4,
                                   label={"edge": "tra perimetrik 40×80", "outrigger": "mur lidhës (vetëm K10, K17)",
                                          "lobe": "mur i ri b.a. 30 cm", "flush": "tra i sheshtë 150×40"}[next(iter(s.EXTRAS))])]
        ax[1].legend(handles=handles, fontsize=7, loc="upper center", bbox_to_anchor=(0.5, -0.02), ncol=2, frameon=False)
        plt.tight_layout()
        fig.savefig(FIGS / f"plan_{v}.png", dpi=170)
        plt.close(fig)
        print("plan", v)


def elevation(variants):
    """Wall thickness, column diameter and concrete class up the height, side by side for the variants."""
    fig, axes = plt.subplots(1, 2, figsize=(11, 5.5), sharey=True)
    for v in variants:
        s = load(v)
        z = [s.BASE] + list(s.ELEV)
        tw = [s.wall_t(st, 0.4) * 100 for st in s.STORIES]
        dc = [s.col_d(st) * 100 for st in s.STORIES]
        axes[0].step(tw + [tw[-1]], z, where="post", lw=2, label=NAME[v])
        axes[1].step(dc + [dc[-1]], z, where="post", lw=2, label=NAME[v])
    for a, lab in zip(axes, ("trashësia e mureve të bërthamës (cm)", "diametri i kolonave (cm)")):
        a.axhline(0, color="k", lw=0.6)
        a.set_xlabel(lab), a.grid(alpha=0.3)
    axes[0].set_ylabel("kuota (m)")
    axes[1].legend(fontsize=8)
    plt.tight_layout()
    fig.savefig(FIGS / "elevation_sizes.png", dpi=160)
    plt.close(fig)


STO = ["K-3", "K-2", "K-1", "K00", "K01"] + [f"K{i:02d}" for i in range(2, 22)]
LEVEL = {"K-3": "B-4", "K-2": "B-3", "K-1": "B-2", "K00": "B-1", "K01": "P"}
LEVEL.update({f"K{i:02d}": f"{i - 1}" for i in range(2, 22)})


def utilisation(ref, rec):
    """Why the DWG design fails, against the recommended design: column nu_d, wall boundary steel, wall shear."""
    cr = {v: pd.read_csv(DATA / v / "check_columns.csv").groupby("story").max(numeric_only=True).reindex(STO)
          for v in (ref, rec)}   # design T: two column groups per storey -> the worse
    fig, ax = plt.subplots(1, 3, figsize=(13, 6), sharey=True)
    y = np.arange(len(STO))
    for v, c, off in ((ref, "#c0392b", -0.2), (rec, "#1e8449", 0.2)):
        ax[0].barh(y + off, cr[v].nu_d, height=0.4, color=c, label=NAME[v])
    ax[0].axvline(0.65, color="k", ls="--", lw=1)
    ax[0].text(0.66, len(STO) - 1, "kufiri 0.65", fontsize=7)
    ax[0].set_xlabel("νd = NEd / (Ac·fcd) e kolonës më të ngarkuar")
    wr = {v: pd.read_csv(DATA / v / "check_walls.csv") for v in (ref, rec)}
    for v, c, off in ((ref, "#c0392b", -0.2), (rec, "#1e8449", 0.2)):
        g = wr[v].assign(rb=wr[v].rho_b.fillna(0.05)).groupby("story").rb.max().reindex(STO)
        ax[1].barh(y + off, g * 100, height=0.4, color=c, label=NAME[v])
    ax[1].axvline(4.0, color="k", ls="--", lw=1)
    ax[1].text(4.05, len(STO) - 1, "4% max", fontsize=7)
    ax[1].set_xlabel("armatura në skajet e mureve ρ (%) – 5% = e pamundur (> 4%)")
    sr = {v: pd.read_csv(DATA / v / "check_wall_shear.csv") for v in (ref, rec)}
    for v, c, off in ((ref, "#c0392b", -0.2), (rec, "#1e8449", 0.2)):
        g = (sr[v].V_ed / sr[v].VRd_max).groupby(sr[v].story).max().reindex(STO)
        ax[2].barh(y + off, g, height=0.4, color=c, label=NAME[v])
    ax[2].axvline(1.0, color="k", ls="--", lw=1)
    ax[2].set_xlabel("VEd / VRd,max i murit më të ngarkuar")
    ax[0].set_yticks(y, [LEVEL[s] for s in STO], fontsize=7)
    ax[0].set_ylabel("kati (B = bodrum, P = përdhe)")
    for a in ax:
        a.grid(alpha=0.3, axis="x")
    ax[2].legend(fontsize=8, loc="lower right")
    plt.tight_layout()
    fig.savefig(FIGS / f"utilisation_{ref}_{rec}.png", dpi=160)
    plt.close(fig)


def shear_heatmap(v):
    sh = pd.read_csv(DATA / v / "check_wall_shear.csv")
    sh["r"] = sh.V_ed / sh.VRd_max
    pv = sh.pivot_table(index="story", columns="wall", values="r", aggfunc="max").reindex(STO[::-1])
    pv = pv[sorted(pv.columns, key=lambda w: (w[0] != "W", w[0], int(w[1:])))]   # core walls first, then piers
    fig, ax = plt.subplots(figsize=(8, 6.5))
    im = ax.imshow(pv.values, cmap="RdYlGn_r", vmin=0, vmax=1.6, aspect="auto")
    ax.set_xticks(range(len(pv.columns)), pv.columns, fontsize=8)
    ax.set_yticks(range(len(pv.index)), [LEVEL[s] for s in pv.index], fontsize=7)
    for i in range(pv.shape[0]):
        for j in range(pv.shape[1]):
            val = pv.values[i, j]
            if val == val:
                ax.text(j, i, f"{val:.2f}", ha="center", va="center", fontsize=5.5,
                        color="w" if val > 1.0 else "k", fontweight="bold" if val > 1.0 else None)
    plt.colorbar(im, ax=ax, label="VEd / VRd,max (> 1.00 = muri shtypet nga prerja)")
    ax.set_title(f"{NAME[v]}: prerja në muret e bërthamës", fontsize=10)
    plt.tight_layout()
    fig.savefig(FIGS / f"shear_map_{v}.png", dpi=160)
    plt.close(fig)


def quantities_chart(variants):
    q = json.loads((DATA / "quantities.json").read_text(encoding="utf-8"))
    vs = [v for v in variants if v in q]
    groups = list(q[vs[0]]["concrete"])
    for g in (k for v in vs for k in q[v]["concrete"]):
        if g not in groups:
            groups.append(g)
    cols = plt.cm.tab10(np.linspace(0, 1, 10))
    fig, ax = plt.subplots(1, 2, figsize=(13, 5.2))
    for k, (key, unit) in enumerate((("concrete", "m³"), ("steel", "t"))):
        left = np.zeros(len(vs))
        for i, g in enumerate(groups):
            vals = np.array([q[v][key].get(g, 0.0) for v in vs])
            if vals.sum() == 0:
                continue
            ax[k].barh(range(len(vs)), vals, left=left, color=cols[i % 10], label=g)
            left += vals
        for i, tot in enumerate(left):
            ax[k].text(tot, i, f" {tot:,.0f}".replace(",", " "), va="center", fontsize=8)
        ax[k].set_yticks(range(len(vs)), [NAME[v] for v in vs], fontsize=8)
        ax[k].invert_yaxis()
        ax[k].set_xlabel(("Betoni" if key == "concrete" else "Çeliku i armimit (pa soletat)") + f" ({unit})")
        ax[k].grid(alpha=0.3, axis="x")
        ax[k].set_xlim(0, left.max() * 1.15)
    ax[0].legend(fontsize=7, loc="lower left", bbox_to_anchor=(0, -0.42), ncol=4, frameon=False)
    plt.tight_layout()
    fig.savefig(FIGS / "quantities.png", dpi=160, bbox_inches="tight")
    plt.close(fig)


def options_grid(variants):
    fig, axes = plt.subplots(2, 4, figsize=(17, 8.6))
    for ax, v in zip(axes.flat, variants):
        s = load(v)
        draw_plan(ax, s, "K01", labels=False)
        ax.set_xlim(-18.5, 30.5), ax.set_ylim(-10.5, 25.5)
        t = sorted({round(s.wall_t(st, 0.4) * 100) for st in s.STORIES})
        dc = sorted({round(s.col_d(st) * 100) for st in s.STORIES})
        ax.set_title(f"{NAME[v]}\nmure {t[-1]}→{t[0]} cm, kolona Ø{dc[-1]}" + (f"→Ø{dc[0]}" if len(dc) > 1 else ""),
                     fontsize=8.5)
    for ax in list(axes.flat)[len(variants):]:
        ax.axis("off")
    plt.tight_layout()
    fig.savefig(FIGS / "options_grid.png", dpi=150)
    plt.close(fig)


def summary_kpi(ref="asdrawn", heavy="fixed", rec="rec"):
    """One-glance comparison for the summary page: torsion, q, column nu_d, materials."""
    vs = (ref, heavy, rec)
    lab = ["DWG", "A", "R"]
    col = ["#c0392b", "#7f8c8d", "#1e8449"]
    s4 = {v: json.loads((DATA / v / "results_s04.json").read_text()) for v in vs}
    cc = {v: pd.read_csv(DATA / v / "check_columns.csv") for v in vs}
    q = json.loads((DATA / "quantities.json").read_text(encoding="utf-8"))
    fig, ax = plt.subplots(1, 4, figsize=(13, 3.1))
    panels = [("min r/ls (≥ 1: nuk rrotullohet)", [min(s4[v]["rx_ls"], s4[v]["ry_ls"]) for v in vs], 1.0, "{:.2f}"),
              ("faktori i sjelljes q", [s4[v]["q"] for v in vs], None, "{:.2f}"),
              ("νd max i kolonave (≤ 0.65)", [cc[v].nu_d.max() for v in vs], 0.65, "{:.2f}")]
    for a, (title, vals, lim, fmt) in zip(ax, panels):
        a.barh(lab, vals, color=col)
        for i, x in enumerate(vals):
            a.text(x, i, " " + fmt.format(x), va="center", fontsize=9)
        if lim:
            a.axvline(lim, color="k", ls="--", lw=1)
        a.set_title(title, fontsize=9.5)
        a.invert_yaxis()
        a.set_xlim(0, max(vals) * 1.3)
        a.grid(alpha=0.3, axis="x")
    a = ax[3]
    y = np.arange(3)
    conc = [q[v]["concrete_total"] / 1000 for v in vs]
    st = [q[v]["steel_total"] / 100 for v in vs]
    a.barh(y - 0.2, conc, 0.4, color=col, alpha=0.55, label="beton (1000 m³)")
    a.barh(y + 0.2, st, 0.4, color=col, hatch="///", edgecolor="w", label="çelik (100 t)")
    for i in range(3):
        a.text(conc[i], i - 0.2, f" {q[vs[i]]['concrete_total']:,.0f} m³".replace(",", " "), va="center", fontsize=8)
        a.text(st[i], i + 0.2, f" {q[vs[i]]['steel_total']:,.0f} t".replace(",", " "), va="center", fontsize=8)
    a.set_yticks(y, lab)
    a.invert_yaxis()
    a.set_xlim(0, max(conc + st) * 1.45)
    a.set_title("materialet (pa çelikun e soletave)", fontsize=9.5)
    a.grid(alpha=0.3, axis="x")
    fig.text(0.5, -0.02, "DWG = projekti origjinal (nuk plotëson kodin);  A = përforcim i rëndë;  R = zgjidhja e rekomanduar",
             ha="center", fontsize=8.5)
    plt.tight_layout()
    fig.savefig(FIGS / "summary_kpi.png", dpi=170, bbox_inches="tight")
    plt.close(fig)


def renders_pair():
    from PIL import Image
    src = ROOT.parent / "Pamje render per strukturen"
    ims = [Image.open(src / f).convert("RGB") for f in ("WhatsApp Image 2026-11-06 at 19.41.40.jpeg", "2.jpeg")]
    h = 900
    ims = [im.resize((int(im.width * h / im.height), h)) for im in ims]
    out = Image.new("RGB", (sum(im.width for im in ims) + 20, h), "white")
    x = 0
    for im in ims:
        out.paste(im, (x, 0))
        x += im.width + 20
    out.save(FIGS / "renders_pair.jpg", quality=88)


if __name__ == "__main__":
    vs = sys.argv[1:] or ["asdrawn", "fixed", "eco", "eco_flush", "eco_edge", "eco_outrig", "eco_lobe", "rec"]
    plans(vs)
    elevation([v for v in ("asdrawn", "fixed", "rec") if v in vs])
    options_grid(vs)
    if "rec" in vs:
        utilisation("asdrawn", "rec")
        shear_heatmap("rec")
    shear_heatmap("asdrawn")
    quantities_chart(vs)
    if "rec" in vs:
        summary_kpi()
    renders_pair()
