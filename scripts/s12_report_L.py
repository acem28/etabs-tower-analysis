"""Stage 12: Albanian report on the final structural solution L (variant lw_sr): coupled core + 3 barbell walls in the
lobes, no perimeter beams. Mostly visual: KPI comparison, spectrum, torsion and drift profiles, storey shears,
utilisation charts and heat maps, per-storey schedule, sensitivity, quantities.
Reads data/<variant>/, data/quantities.json, figures/. Writes figures/rL_*.png and
report/Relacion_Zgjidhja_Perfundimtare_TOWER21.docx/.pdf. Usage: uv run python s12_report_L.py"""
import json
import os
from pathlib import Path

os.environ["VARIANT"] = "lw_sr"           # before s02 is imported anywhere: section bands of design L

import matplotlib  # noqa: E402
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
import pandas as pd  # noqa: E402

import s02_build_model as S2  # noqa: E402
import s06_report as R  # noqa: E402
import s08_figures as F8  # noqa: E402
from actions import sd, se  # noqa: E402
from report_lib import new_doc, toc, h, p, bullets, note, table, fig, page_break, to_pdf, f0, f2  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DATA, FIGS, OUT = ROOT / "data", ROOT / "figures", ROOT / "report"
RENDERS = ROOT.parent / "Pamje render per strukturen"
L = "lw_sr"
SENS = {"lw_sr_c15": "Trarët lidhës 0.15 EI", "lw_sr_w35": "Muret e krahëve 0.35",
        "lw_sr_ks05": "Toka më e butë (ks × 0.5)", "lw_sr_ks2": "Toka më e fortë (ks × 2)",
        "lw_sr_rd": "Soleta krejt të ngurta"}
STO, LEVEL = R.STORIES, R.LEVEL
SHORT = {"K-3": "B-4", "K-2": "B-3", "K-1": "B-2", "K00": "B-1", "K01": "P",
         **{f"K{i:02d}": str(i - 1) for i in range(2, 22)}}         # B = basement, P = ground floor
COL = {"dwg": "#b03a2e", "r": "#e59866", "r_sr": "#f0b27a", "c2": "#d4ac0d", "l": "#1e8449"}
plt.rcParams.update({"font.size": 9, "axes.titlesize": 10})


def load(v):
    d = DATA / v
    r = {k: json.loads((d / f"results_{k}.json").read_text()) for k in ("s04", "s05b", "s05c", "s05e", "torsion")
         if (d / f"results_{k}.json").exists()}
    for k in ("check_columns", "check_walls", "check_wall_shear", "check_coupling", "check_boundary", "check_beams",
              "check_web_thickness"):
        if (d / f"{k}.csv").exists():
            r[k] = pd.read_csv(d / f"{k}.csv")
    return r


def ok_all(r):
    b = r["s05b"]
    return all(b[k] for k in ("columns_ok", "walls_ok", "wall_shear_ok", "coupling_ok", "beams_ok"))


def rls(r):
    """(period proxy min, direct min over all floors, direct at K10)."""
    s4, t = r["s04"], r.get("torsion")
    k10 = next((min(f["rx_ls"], f["ry_ls"]) for f in t["floors"] if f["story"] == "K10"), None) if t else None
    return min(s4["rx_ls"], s4["ry_ls"]), (min(t["rx_ls_min"], t["ry_ls_min"]) if t else None), k10


def save(fig_, name):
    out = FIGS / f"rL_{name}.png"
    fig_.savefig(out, dpi=170, bbox_inches="tight")
    plt.close(fig_)
    return out


def tower_y(n):
    return range(n), [SHORT[s] for s in STO[4:4 + n]]


# ------------------------------------------------------------------------------------------------------- figures
def fig_kpi(V, Q):
    """Four comparison panels: torsion, q, base shear, materials (DWG / R as first modelled / R realistic / L)."""
    keys = [("asdrawn", "Projekti\norigjinal", COL["dwg"]), ("rec_c", "R\n(model i parë)", COL["r"]),
            ("rec_sr", "R\n(model realist)", COL["r_sr"]), (L, "L\n(përfundimtare)", COL["l"])]
    fg, ax = plt.subplots(1, 4, figsize=(15, 3.6))
    x = np.arange(len(keys))
    vals = [min(V[k]["s04"]["rx_ls"], V[k]["s04"]["ry_ls"]) for k, _, _ in keys]
    ax[0].bar(x, vals, color=[c for *_, c in keys])
    ax[0].axhline(1.0, color="k", ls="--", lw=1)
    ax[0].set_title("Rezistenca ndaj rrotullimit r/ls\n(duhet ≥ 1.0)")
    qs = [V[k]["s04"]["q"] for k, _, _ in keys]
    ax[1].bar(x, qs, color=[c for *_, c in keys])
    ax[1].set_title("Faktori i sjelljes q\n(më i madh = forca më të vogla)")
    vb = [max(V[k]["s04"]["V_base"].values()) / 1000 for k, _, _ in keys]
    ax[2].bar(x, vb, color=[c for *_, c in keys])
    ax[2].set_title("Forca prerëse në bazë\n(MN, drejtimi më i ngarkuar)")
    qk = [k for k in ("asdrawn", "rec", L)]
    lab = ["Projekti\norigjinal", "R", "L"]
    w = 0.38
    ax[3].bar(np.arange(3) - w / 2, [Q[k]["concrete_total"] / 1000 for k in qk], w, color="#7f8c8d", label="beton (1000 m³)")
    ax[3].bar(np.arange(3) + w / 2, [Q[k]["steel_total"] / 100 for k in qk], w, color="#2c3e50", label="çelik (100 t)")
    ax[3].set_xticks(range(3), lab)
    ax[3].legend(fontsize=7.5, loc="lower center")
    ax[3].set_title("Materialet (pa soletat)")
    for a, vv in zip(ax[:3], (vals, qs, vb)):
        a.set_xticks(x, [k[1] for k in keys], fontsize=8)
        for i, v in enumerate(vv):
            a.text(i, v, f"{v:.2f}" if v < 10 else f"{v:.1f}", ha="center", va="bottom", fontsize=8)
    for a in ax:
        a.grid(alpha=0.3, axis="y")
        a.spines[["top", "right"]].set_visible(False)
    plt.tight_layout()
    return save(fg, "kpi")


def fig_spectrum(V):
    t = np.linspace(0.01, 4.5, 400)
    fg, ax = plt.subplots(figsize=(10, 4))
    ax.plot(t, [se(x) for x in t], color="#7f8c8d", lw=1.5, label="spektri elastik Se (5%)")
    ax.plot(t, [sd(x, 1.6) for x in t], color=COL["dwg"], lw=1.5, ls="--", label="spektri i projektimit, q = 1.60 (DWG)")
    ax.plot(t, [sd(x, 2.64) for x in t], color=COL["l"], lw=2.2, label="spektri i projektimit, q = 2.64 (L)")
    ax.axhline(0.0588, color="k", lw=0.8, ls=":")
    ax.text(4.0, 0.064, "kufiri β·ag = 0.0588 g", fontsize=7.5, ha="center")
    s4 = V[L]["s04"]
    for T, lab in ((s4["T_y"], "T1"), (s4["T_x"], "T2"), (s4["T_tors"], "T3 (rrotullim)")):
        ax.axvline(T, color=COL["l"], lw=0.8, alpha=0.6)
        ax.text(T, 0.30, f" {lab} = {T:.2f} s", rotation=90, fontsize=7.5, va="bottom", color=COL["l"])
    ax.set_xlabel("perioda T (s)"), ax.set_ylabel("nxitimi spektral (g)")
    ax.set_ylim(0, 0.9), ax.set_xlim(0, 4.5), ax.grid(alpha=0.3), ax.legend(fontsize=8)
    ax.set_title("Spektri sizmik (agR = 0.294 g, toka C) dhe periodat kryesore të zgjidhjes L")
    return save(fg, "spectrum")


def fig_torsion(V):
    fg, ax = plt.subplots(figsize=(10, 5.5))
    for v, lab, st, c in (("rec_c", "R, modeli i parë (trarë 'të ngjitur' te soleta)", "--", COL["r"]),
                          ("rec_sr", "R, model realist", ":", COL["r_sr"]), ("eco_edge_sr", "C2, model realist", "-.", COL["c2"]),
                          (L, "L, zgjidhja përfundimtare", "-", COL["l"])):
        t = V[v].get("torsion")
        if t:
            ax.plot([min(f["rx_ls"], f["ry_ls"]) for f in t["floors"]], range(len(t["floors"])), st, color=c, lw=2.2,
                    label=lab)
    env = [V[k]["torsion"]["floors"] for k in [L, *SENS] if "torsion" in V.get(k, {})]
    if len(env) > 1:
        a = np.array([[min(f["rx_ls"], f["ry_ls"]) for f in e] for e in env])
        ax.fill_betweenx(range(a.shape[1]), a.min(0), a.max(0), color=COL["l"], alpha=0.15,
                         label="L: brezi i rasteve të ndjeshmërisë")
    ax.axvline(1.0, color="#c0392b", lw=1.5)
    ax.text(1.003, 0.2, "kufiri 1.0 (nën të: 'fleksibël në përdredhje', q = 1.6)", color="#c0392b", fontsize=8)
    yy, lab = tower_y(21)
    ax.set_yticks(yy, lab), ax.set_ylabel("kati (P = përdhe)")
    ax.set_xlabel("r / ls i llogaritur drejtpërdrejt (më i vogli i dy drejtimeve)")
    ax.set_title("Rezistenca ndaj rrotullimit, kat pas kati"), ax.grid(alpha=0.3), ax.legend(fontsize=8, loc="lower right")
    return save(fg, "torsion")


def fig_drift(s4):
    dr = pd.DataFrame(s4["drifts"])
    fg, ax = plt.subplots(1, 3, figsize=(13, 5.2), sharey=True)
    yy, lab = tower_y(21)
    for d, c in (("X", "#2e86c1"), ("Y", "#d35400")):
        g = dr[dr.dir == d]
        ax[0].plot(g.dr_nu_h * 1000, yy, color=c, lw=2, marker="o", ms=3, label=f"drejtimi {d}")
        if "dr_nu_h_pd" in g:
            ax[0].plot(g.dr_nu_h_pd * 1000, yy, color=c, lw=1, ls="--", label=f"{d} me P-Δ (× 1/(1-θ))")
        ax[1].plot(g.theta, yy, color=c, lw=2, marker="o", ms=3, label=f"drejtimi {d}")
    vs = s4["storey_shear"]
    ax[2].plot([vs["X"][s] / 1000 for s in STO[4:]], yy, color="#2e86c1", lw=2, label="X")
    ax[2].plot([vs["Y"][s] / 1000 for s in STO[4:]], yy, color="#d35400", lw=2, label="Y")
    ax[0].axvline(5.0, color="#c0392b", lw=1.2)
    ax[0].set_xlabel("ν·dr/h (‰), kufiri 5‰"), ax[0].set_title("Zhvendosja relative e katit")
    ax[1].axvline(0.10, color="#7f8c8d", lw=1, ls="--")
    ax[1].axvline(0.20, color="#c0392b", lw=1.2)
    ax[1].set_xlabel("θ: 0.10 - 0.20 → forcat × 1/(1-θ)"), ax[1].set_title("Efekti P-Δ (θ)")
    ax[2].set_xlabel("forca prerëse e katit (MN)"), ax[2].set_title("Forca prerëse sizmike sipas lartësisë")
    ax[0].set_yticks(yy, lab), ax[0].set_ylabel("kati (P = përdhe)")
    for a in ax:
        a.grid(alpha=0.3), a.legend(fontsize=8)
    plt.tight_layout()
    return save(fg, "drift")


def fig_elevation():
    """Section sizes and concrete classes of L up the height."""
    z = [S2.BASE] + list(S2.ELEV)
    fg, ax = plt.subplots(1, 3, figsize=(13, 5.4), sharey=True)
    series = [("kolonat Ø (cm)", [S2.col_d(s) * 100 for s in STO], [S2.col_fck(s) for s in STO], "#566573"),
              ("muret e bërthamës (cm)", [S2.wall_t(s, 0.4) * 100 for s in STO], [S2.wall_fck(s) for s in STO], "#34495e"),
              ("muret në krahë (cm)", [S2.lobe_t(s) * 100 for s in STO], [S2.lobe_fck(s) for s in STO], "#d2603f")]
    cls_col = {45: "#d6eaf8", 50: "#aed6f1", 60: "#5dade2"}
    for a, (lab, val, fck, c) in zip(ax, series):
        for i in range(len(STO)):
            a.barh((z[i] + z[i + 1]) / 2, val[i], height=z[i + 1] - z[i], color=cls_col[fck[i]], edgecolor=c, lw=0.6)
        for i in range(len(STO)):
            if i == 0 or val[i] != val[i - 1] or fck[i] != fck[i - 1]:
                a.text(val[i] * 1.02, (z[i] + z[i + 1]) / 2, f"{val[i]:.0f} cm  C{fck[i]}/{ {45: 55, 50: 60, 60: 75}[fck[i]] }",
                       va="center", fontsize=7.5)
        a.axhline(0, color="k", lw=0.8)
        a.set_xlim(0, max(val) * 1.6), a.set_xlabel(lab), a.grid(alpha=0.25, axis="x")
    for z_, t in ((S2.ELEV[STO.index("K10")], "brezi transparent K10"), (S2.ELEV[STO.index("K17")], "brezi transparent K17")):
        ax[0].axhline(z_, color="#5dade2", lw=0.8, ls=":")
        ax[0].text(1, z_ + 0.4, t, fontsize=7, color="#2874a6")
    ax[0].set_ylabel("kuota (m)  —  ±0.00 = vija e zezë")
    handles = [plt.Rectangle((0, 0), 1, 1, color=cls_col[k]) for k in (45, 50, 60)]
    ax[2].legend(handles, ["C45/55", "C50/60", "C60/75"], fontsize=8, loc="upper right")
    fg.suptitle("Zgjidhja L: përmasat dhe klasat e betonit sipas lartësisë", fontsize=10)
    plt.tight_layout()
    return save(fg, "elevation")


def fig_coupling(cp):
    cp = cp.assign(lab=cp.label)
    pv = cp.pivot_table(index="story", columns="lab", values="V_ed", aggfunc="max").reindex(STO[::-1])
    dg = cp[~cp.conv_ok].set_index(["story", "lab"]).n32_diag
    fg, ax = plt.subplots(figsize=(9, 6.2))
    im = ax.imshow(pv.values / 1000, cmap="YlOrRd", aspect="auto", vmin=0, vmax=max(3.0, np.nanmax(pv.values) / 1000))
    ax.set_xticks(range(len(pv.columns)), pv.columns, fontsize=8)
    ax.set_yticks(range(len(pv.index)), [SHORT[s] for s in pv.index], fontsize=7)
    for i, s in enumerate(pv.index):
        for j, b in enumerate(pv.columns):
            v = pv.values[i, j]
            if v == v:
                mark = f"\n{dg[(s, b)]}Ø32" if (s, b) in dg.index else ""
                ax.text(j, i, f"{v / 1000:.1f}{mark}", ha="center", va="center", fontsize=5.5,
                        fontweight="bold" if mark else None)
    plt.colorbar(im, ax=ax, label="forca prerëse VEd (MN)")
    ax.set_title("Trarët lidhës të bërthamës: forca prerëse (MN); me shkronja të trasha = armim diagonal")
    return save(fg, "coupling")


def fig_sensitivity(V):
    keys = [L, *SENS]
    labs = ["Bazë (realist)", *SENS.values()]
    pr = [min(V[k]["s04"]["rx_ls"], V[k]["s04"]["ry_ls"]) for k in keys]
    dr = [rls(V[k])[1] or np.nan for k in keys]
    fg, ax = plt.subplots(figsize=(10, 3.8))
    y = np.arange(len(keys))
    ax.barh(y - 0.2, pr, 0.4, color="#82e0aa", label="nga periodat")
    ax.barh(y + 0.2, dr, 0.4, color=COL["l"], label="drejtpërdrejt (kati më i dobët)")
    for i, (a, b) in enumerate(zip(pr, dr)):
        ax.text(a, i - 0.2, f" {a:.2f}", va="center", fontsize=7.5)
        ax.text(b, i + 0.2, f" {b:.2f}", va="center", fontsize=7.5)
    ax.axvline(1.0, color="#c0392b", lw=1.5)
    ax.set_yticks(y, labs), ax.invert_yaxis(), ax.set_xlim(0.8, 1.4)
    ax.set_xlabel("r / ls (duhet ≥ 1.0)"), ax.legend(fontsize=8, loc="lower right"), ax.grid(alpha=0.3, axis="x")
    ax.set_title("Zgjidhja L në supozime më të pafavorshme: rezistenca ndaj rrotullimit mbetet mbi 1.0")
    return save(fg, "sensitivity")


def fig_quantities(Q):
    vs = [("asdrawn", "Projekti origjinal\n(nuk plotëson)"), ("rec", "R"), (L, "L (përfundimtare)")]
    groups = list(dict.fromkeys([*Q[L]["concrete"], *Q[L]["steel"]]))
    cols = plt.cm.tab10(np.linspace(0, 1, 10))
    fg, ax = plt.subplots(1, 2, figsize=(13, 4.2))
    for k, (key, unit) in enumerate((("concrete", "m³"), ("steel", "t"))):
        left = np.zeros(len(vs))
        for i, g in enumerate(groups):
            vals = np.array([Q[v][key].get(g, 0.0) for v, _ in vs])
            if vals.sum():
                ax[k].barh(range(len(vs)), vals, left=left, color=cols[i % 10], label=g)
                left += vals
        for i, tot in enumerate(left):
            ax[k].text(tot, i, f" {tot:,.0f}".replace(",", " "), va="center", fontsize=8)
        ax[k].set_yticks(range(len(vs)), [lab for _, lab in vs]), ax[k].invert_yaxis()
        ax[k].set_xlabel(("Betoni" if key == "concrete" else "Çeliku i armimit, pa soletat") + f" ({unit})")
        ax[k].set_xlim(0, left.max() * 1.15), ax[k].grid(alpha=0.3, axis="x")
    ax[0].legend(fontsize=7, loc="upper left", bbox_to_anchor=(0, -0.18), ncol=4, frameon=False)
    plt.tight_layout()
    return save(fg, "quantities")


BAND = 4.0   # m, thickened ±0.00 slab around the core
SLAB_T = 0.20   # set in main() from s05e


def bars_for(cm2_m):
    """Lightest bars on two faces (Ø mm, spacing cm) giving at least cm2_m per metre."""
    opts = sorted(((2 * np.pi * d ** 2 / 4 / 100 / s * 100, d, s) for d in (12, 14, 16, 20, 25)
                   for s in (20, 15, 12.5, 10)))
    a, d, s = next(o for o in opts if o[0] >= cm2_m)
    return f"Ø{d}/{s:g} në dy faqe ({a:.0f} cm²/m)"


def slab_envelope(*sls):
    """Field-wise maximum of several s05e slab_000 results (semi-rigid and rigid floors)."""
    return {d: {k: max(s[d][k] for s in sls) for k in sls[0][d]} for d in "XY"}


def slab000_text(sl, il):
    """Detailing of the ±0.00 slab from the s05e numbers."""
    cx, cy = il["core_x"] / 2, il["core_y"] / 2
    v_edge = max(sl["X"]["V_design"] / (2 * (cx + 2 * BAND)), sl["Y"]["V_design"] / (2 * (cy + 2 * BAND)))
    t = max(sl["X"]["t_core_needed"], sl["Y"]["t_core_needed"])
    dow = max(sl["X"]["As_dowel_core"], sl["Y"]["As_dowel_core"])
    tie = {d: sl[d]["As_tie_cm2"] / sl[d]["tie_width"] for d in "XY"}
    per = max(sl["X"]["As_dowel_perim"], sl["Y"]["As_dowel_perim"])
    out = [f"Soleta ±0.00 bëhet {100 * t:.0f} cm në një brez {BAND:.0f} m rreth bërthamës; pjesa tjetër mbetet 20 cm. "
           f"Në skajin e brezit prerja bie në {v_edge:.0f} kN/m, nën {sl['X']['v_lim']:.0f} kN/m që mban soleta 20 cm.",
           f"Lidhja soletë-bërthamë: {dow:.0f} cm²/m shufra që kalojnë kontaktin → {bars_for(dow)}, të ankoruara në muret "
           f"e bërthamës.",
           f"Kolektorët: {tie['X']:.0f} cm²/m (forca X) dhe {tie['Y']:.0f} cm²/m (forca Y) përgjatë faqeve tërthore të "
           f"bërthamës, të zgjatur në soletë përtej brezit.",
           f"Lidhja soletë-mure bodrumi: {per:.0f} cm²/m → {bars_for(per)}; muret 30 cm e marrin këtë prerje me rezervë.",
           "Hapjet në soletën ±0.00 (rampa, shkallë) mbahen jashtë brezit; çdo hapje brenda tij kërkon rillogaritje.",
           "Forcat e tabelës janë më të mëdhatë nga dy modelet: modeli bazë dhe kufiri i sipërm (soleta ±0.00 40 cm e "
           "pacarë në gjithë planin + tokë e butë ks × 0.5). Modeli me soleta krejt të ngurta jep forcë rreth dy herë më "
           "të madhe, por një soletë me ngurtësi të pafundme nuk është fizike dhe nuk përdoret për këtë kontroll."]
    return out


def fig_raft(r5e):
    """Rigid raft on no-tension soil: pressure under the worst seismic case (least contact)."""
    from s05e_backstay_raft import grid, rigid_contact
    rr = r5e["raft_rigid"]
    name, c = min(rr["cases"].items(), key=lambda kv: kv[1]["contact_share"])
    pts, da = grid(S2.GEO["basement_wall"]["outer_face"], 0.5)
    pf = rigid_contact(pts, da, rr["N"], c["Mx"], c["My"], field=True)
    fg, ax = plt.subplots(figsize=(8.5, 6.2))
    sc = ax.scatter(pts[:, 0], pts[:, 1], c=pf, s=9, marker="s", cmap="YlOrBr", vmin=0, linewidths=0)
    ax.scatter(pts[pf <= 0, 0], pts[pf <= 0, 1], s=9, marker="s", color="#d6eaf8", linewidths=0)
    o = np.array(S2.GEO["basement_wall"]["outer_face"] + S2.GEO["basement_wall"]["outer_face"][:1])
    ax.plot(o[:, 0], o[:, 1], color="k", lw=1)
    cw = S2.GEO["core_walls"]
    for w in cw:
        ax.plot([w["p1"][0], w["p2"][0]], [w["p1"][1], w["p2"][1]], color="#2c3e50", lw=2.5)
    plt.colorbar(sc, ax=ax, label="presioni në tokë (kPa)")
    ax.set_aspect("equal"), ax.axis("off")
    ax.set_title(f"Pllaka e themelit nën rastin më të pafavorshëm ({name}, efekti sizmik × 1.4):\n"
                 f"kontakt {100 * c['contact_share']:.0f}% e sipërfaqes, p max {c['p_max']:.0f} kPa "
                 f"(blu e çelët = pa kontakt)", fontsize=9)
    return save(fg, "raft")


def fig_boundary(cb):
    """Curvature ductility of every wall end in K00 and K01 against the EC8 requirement."""
    cb = cb.dropna(subset=["mu"]).copy()
    cb["lab"] = cb.box + " " + cb.story.map(SHORT) + " " + cb.dir.str.replace("in-plane ", "")
    fg, ax = plt.subplots(figsize=(13, 4.0))
    colr = ["#1e8449" if o else "#c0392b" for o in cb.ok]
    ax.bar(range(len(cb)), cb.mu.clip(upper=15), color=colr)
    ax.axhline(cb.mu_req.iloc[0], color="k", ls="--", lw=1.2)
    ax.text(len(cb) - 0.5, cb.mu_req.iloc[0] + 0.2, f"kërkohet μφ ≥ {cb.mu_req.iloc[0]:.1f}", ha="right", fontsize=8)
    for i, (m_, lc) in enumerate(zip(cb.mu, cb.lc)):
        ax.text(i, min(m_, 15) + 0.15, f"{lc:.2f}", ha="center", fontsize=6, rotation=90)
    ax.set_xticks(range(len(cb)), cb.lab, rotation=90, fontsize=6.5)
    ax.set_ylabel("duktiliteti i lakimit μφ (prerë në 15)")
    ax.set_title("Skajet e mureve në zonën kritike (B-1 dhe P): duktiliteti me armimin e propozuar; mbi shtyllë: "
                 "gjatësia e zonës së shtrënguar lc (m)")
    ax.grid(alpha=0.3, axis="y")
    plt.tight_layout()
    return save(fg, "boundary")


def schedule_rows(rl):
    """One row per storey: geometry, sections, classes, utilisations."""
    c = rl["check_columns"].set_index("story")
    w = rl["check_walls"]
    core = w[~w.box.str.startswith("L")].groupby("story").rho_b.max()
    lobe = w[w.box.str.startswith("L")].groupby("story").rho_b.max()
    dr = pd.DataFrame(rl["s04"]["drifts"]).groupby("story").agg(d=("dr_nu_h", "max"), th=("theta", "max"))
    rows = []
    for i, s in enumerate(STO):
        cls = lambda f: f"C{f}/{ {45: 55, 50: 60, 60: 75}[f] }"
        rows.append((LEVEL[s].replace("Përdhe (dyqane)", "Përdhe"), f"{S2.HEIGHTS[i]:.2f}",
                     f"Ø{S2.col_d(s) * 100:.0f} {cls(S2.col_fck(s))}", c.loc[s, "bars"], c.loc[s, "trans"],
                     f"{c.loc[s, 'nu_d']:.2f}", f"{S2.wall_t(s, 0.4) * 100:.0f} {cls(S2.wall_fck(s))}",
                     f"{100 * core.get(s, np.nan):.1f}%", f"{S2.lobe_t(s) * 100:.0f} {cls(S2.lobe_fck(s))}",
                     f"{100 * max(lobe.get(s, 0.01), 0.01):.1f}%",
                     f"{dr.d[s] * 1000:.1f}" if s in dr.index else "-", f"{dr.th[s]:.3f}" if s in dr.index else "-"))
    return rows[::-1]


# -------------------------------------------------------------------------------------------------------- report
def cover(doc):
    doc.add_paragraph()
    p(doc, "RELACION TEKNIK KONSTRUKTIV", bold=True, size=22, align="center")
    p(doc, "Zgjidhja përfundimtare strukturore (L): bërthamë e lidhur + tre mure në krahët e planit", size=12,
      align="center")
    fig(doc, RENDERS / "WhatsApp Image 2026-11-06 at 19.41.40.jpeg", "", width=11)
    p(doc, "OBJEKTI: " + R.OBJ, bold=True, size=10, align="center")
    p(doc, "Rev. 3 - për shqyrtim nga projektuesi dhe arkitekti. Studim analitik, jo projekt zbatimi.", italic=True,
      size=9.5, align="center")
    doc.add_paragraph()
    p(doc, 'POROSITËS: "<zhvilluesi>" sh.p.k', size=10.5)
    p(doc, f'PËRGATITI: "<STUDIO PROJEKTIMI>" sh.p.k, {R.LIC}', size=10.5)
    p(doc, "TIRANË, NËNTOR 2026", bold=True, size=11, align="center")
    page_break(doc)


def main():
    names = ["asdrawn", "rec", "rec_c", "rec_ne", "rec_nl", "rec_nb", "rec_sr", "eco_edge_sr", L, *SENS, "lw_sr_bk"]
    V = {v: load(v) for v in names if (DATA / v / "results_s04.json").exists()}
    Q = json.loads((DATA / "quantities.json").read_text(encoding="utf-8"))
    rl, s4 = V[L], V[L]["s04"]
    global SLAB_T, BAND
    SLAB_T = max(V[v]["s05e"]["slab_000"][d]["t_core_needed"] for v in (L, "lw_sr_bk")
                 if "s05e" in V.get(v, {}) for d in "XY")
    from s05e_backstay_raft import band_needed
    BAND = band_needed(slab_envelope(*[V[v]["s05e"]["slab_000"] for v in (L, "lw_sr_bk") if "s05e" in V.get(v, {})]),
                       rl["s05e"]["interface_lengths"])
    t = rl["torsion"]
    pr, dmin, d10 = rls(rl)
    qa, qr, ql = Q["asdrawn"], Q["rec"], Q[L]
    F8.shear_heatmap(L)                     # figures/shear_map_lw_sr.png
    F8.utilisation("asdrawn", L)           # figures/utilisation_asdrawn_lw_sr.png
    figs = {"kpi": fig_kpi(V, Q), "spectrum": fig_spectrum(V), "torsion": fig_torsion(V), "drift": fig_drift(s4),
            "elev": fig_elevation(), "coupling": fig_coupling(rl["check_coupling"]), "sens": fig_sensitivity(V),
            "qty": fig_quantities(Q), "raft": fig_raft(rl["s05e"]), "boundary": fig_boundary(rl["check_boundary"])}

    doc = new_doc()
    cover(doc)
    h(doc, "PËRMBAJTJA")
    toc(doc)
    page_break(doc)

    # 1 ---------------------------------------------------------------------------------------------- summary
    h(doc, "1. PËRMBLEDHJE")
    note(doc, "Përfundimi: zgjidhja L e bën TOWER 21 të qëndrueshme ndaj tërmetit sipas SSH EN 1998-1 (DCM) dhe "
              "SSH EN 1992-1-1, me rezervë të mirë, duke ruajtur fasadën ashtu siç është vizatuar. Të gjitha kontrollet "
              "e elementeve plotësohen në modelin realist dhe në pesë rastet e ndjeshmërisë. Mbetet miratimi i "
              "arkitektit për tre muret e reja dhe shqyrtimi e nënshkrimi i inxhinierit të licencuar.")
    fig(doc, figs["kpi"], "Me një shikim: projekti origjinal, zgjidhja R (në modelin e parë dhe në modelin realist) dhe "
                          "zgjidhja përfundimtare L.", width=17)
    table(doc, ["", "Projekti origjinal", "R (Rev. 1)", "L (përfundimtare)"], [
        ("Klasifikimi sizmik", "fleksibël në përdredhje", "mure të lidhura vetëm në modelin e parë", "mure të lidhura"),
        ("r/ls (kërkohet ≥ 1.0)", f2(min(V['asdrawn']['s04']['rx_ls'], V['asdrawn']['s04']['ry_ls'])),
         "1.11 → 0.97 me model realist", f"{dmin:.2f} - {pr:.2f}"),
        ("Faktori i sjelljes q", "1.60", "2.88 (duhet 2.64)", f"{s4['q']:.2f}"),
        ("Zhvendosja relative max", f"{V['asdrawn']['s04']['drift_max'] * 1000:.1f}‰", "3.7‰",
         f"{s4['drift_max'] * 1000:.1f}‰ (me P-Δ {s4['drift_max_pd'] * 1000:.1f}‰)"),
        ("Kontrollet e elementeve", "Jo", "Jo (B81 në K01 me q 2.64)", "Po" if ok_all(rl) else "Jo"),
        ("Fasada", "-", "trarë 40×80 në çdo kat", "pa ndryshim"),
        ("Beton / çelik (m³ / t)", f"{f0(qa['concrete_total'])} / {f0(qa['steel_total'])}",
         f"{f0(qr['concrete_total'])} / {f0(qr['steel_total'])}", f"{f0(ql['concrete_total'])} / {f0(ql['steel_total'])}")],
          widths=[4, 3.6, 4.6, 4.2])
    bullets(doc, [
        "Problemi i projektit origjinal: ndërtesa rrotullohet më lehtë se sa lëkundet anash, sepse ngurtësia është në "
        "bërthamën e vogël në qendër, ndërsa masa është larg, në tre krahët e planit.",
        "Trarët perimetrikë (R / C2) dukeshin të mjaftueshëm vetëm në modelin e parë; me model realist rezerva zhduket.",
        "Zgjidhja L: bërthama e lidhur + tre mure 30 cm në krahët e planit, pa trarë perimetrikë. Fasada nuk ndryshon.",
        "Rev. 3 shton pesë kontrolle (kapitulli 7): P-Δ në zhvendosje, kontakti i themelit pa tërheqje, soleta ±0.00 "
        "me kolektorët, duktiliteti i skajeve të mureve dhe trashësia minimale. Ndryshimet: muret në krahë 45 cm dhe "
        "muret e ashensorit 50 cm vetëm në përdhe (6.47 m), muret e ashensorit 40 cm në B-1, soleta ±0.00 e trashur "
        "pranë bërthamës. Të gjitha modelet u rillogaritën."])
    page_break(doc)

    # 2 ---------------------------------------------------------------------------------------- basis
    h(doc, "2. TË DHËNAT DHE BAZA E PROJEKTIMIT")
    table(doc, ["Parametri", "Vlera"], [
        ("Ndërtesa", "21 kate mbi tokë + 4 bodrume; tarraca +79.27 m; plan trefletësh ~932 m²/kat; 31 kolona rrethore"),
        ("Themeli", "pllakë 2.50 m, kuota e sipërme -12.77 m, mbi shtresën 3 (zhavorr i ngjeshur)"),
        ("Kodet", "SSH EN 1990, 1991, 1992-1-1, 1992-1-2 (R120), 1997-1, 1998-1 (DCM), 1998-5"),
        ("Sizmiciteti", "agR = 0.294 g, γI = 1.0, toka C: S = 1.15, TB / TC / TD = 0.20 / 0.60 / 2.00 s, β = 0.20"),
        ("Sistemi strukturor", f"mure të lidhura: muret marrin {100 * min(s4['wall_share'].values()):.0f}% të forcës në bazë, "
                               f"koeficienti i lidhjes {min(s4['coupling_ratio'].values()):.2f} (≥ 0.25)"),
        ("Rregullsia", "jo e rregullt në plan (një hyrje = 12.1% e sipërfaqes > 5%); jo e rregullt në lartësi"),
        ("Faktori i sjelljes", "q = q0 · kw · 0.8 = (3.0 × 1.1) × 1.0 × 0.8 = 2.64"),
        ("Efekti P-Δ", f"θmax = {s4['theta_max']:.3f} → 1/(1-θ) = {s4['amp_required']:.3f}; përdorur "
                       f"{s4['amp_in_model']:.2f}"),
        ("Ngurtësia e çarë", "0.5 EI / 0.5 GA mure, kolona, trarë; 0.2 EI trarët lidhës; soleta gjysmë të ngurta"),
        ("Toka", "susta ks = 20 000 kN/m³ nën pllakë dhe në muret e bodrumit"),
        ("Ngarkesat", "G sipas modelit + 2.0 / 1.5 kN/m² shtresa / ndarëse; Q = 2.0 (banim), 5.0 (dyqane), 2.5 (parkim) kN/m²; "
                      "fasada 3.5 kN/m; masa sizmike G + ψ2Q")], widths=[4, 12.4])
    fig(doc, figs["spectrum"], "Spektri elastik dhe spektrat e projektimit. Periodat e gjata të ndërtesës bien në "
                               "kufirin e poshtëm të spektrit.", width=16.5)
    page_break(doc)

    # 3 ------------------------------------------------------------------------------------------ why R/C2 fail
    h(doc, "3. PSE NUK MJAFTOJNË TRARËT PERIMETRIKË (R / C2)")
    p(doc, "Në modelin e Rev. 1 trarët perimetrikë dhe trarët lidhës ishin vendosur nën soletë me zhvendosje të "
           "ngurtësisë, ndërsa soletat ishin diafragma pafundësisht të ngurta. Kështu çdo tra punonte si i bashkuar me "
           "një fllanxhë pafund të ngurtë, shumë më i ngurtë se në realitet. Kontrolli u bë me modele diagnostike dhe "
           "me një model realist (soleta gjysmë të ngurta, trarët në lartësinë e vërtetë, ngurtësia e çarë sipas EC8).",
      align="justify")
    rows = []
    for v, lab in (("rec_c", "R, modeli i Rev. 1"), ("rec_ne", "R pa zhvendosjen e trarëve perimetrikë"),
                   ("rec_nl", "R pa zhvendosjen e trarëve lidhës"), ("rec_nb", "R pa të dyja"),
                   ("rec_sr", "R, model realist"), ("eco_edge_sr", "C2, model realist"), (L, "L, model realist")):
        if v in V:
            a, _, c = rls(V[v])
            rows.append((lab, f2(a), f2(c) if c else "-", "Po" if a >= 1.0 and (c is None or c >= 1.0) else "Jo"))
    table(doc, ["Modeli", "r/ls nga periodat", "r/ls i drejtpërdrejtë, kati K10", "≥ 1.0 ?"], rows,
          widths=[6.5, 3, 4.5, 2.2], status_col=3)
    fig(doc, figs["torsion"], "Rezistenca ndaj rrotullimit kat pas kati. R dhe C2 bien nën kufirin 1.0 në modelin "
                              "realist; L qëndron mbi 1.1 në çdo kat dhe në të gjitha rastet e ndjeshmërisë (brezi i "
                              "gjelbër).", width=16.5)
    p(doc, "Pse trarë më të mëdhenj nuk e zgjidhin: kornizat e fasadës kufizohen nga kolonat e holla Ø80. Kur ngurtësia "
           "e trarëve perimetrikë u ul 30%, r/ls ndryshoi vetëm 0.016. Duhen elemente të ngurta dhe larg qendrës: mure "
           "në krahët e planit.", align="justify")
    page_break(doc)

    # 4 ------------------------------------------------------------------------------------------- the solution
    h(doc, "4. ZGJIDHJA L")
    fig(doc, FIGS / f"plan_{L}.png", "Kati tip: bërthama e lidhur (djathtas, me trashësitë në përdhe) dhe tre muret e "
                                     "reja (rozë) midis kolonave K5-K3, K23-K20 dhe K16-K14.", width=17)
    table(doc, ["Elementi", "Projekti origjinal", "Zgjidhja L"], [
        ("Muret në krahë (të reja)", "-", "3 mure 30 cm C45/55 (përdhe 45 cm; bodrumet 50 cm C60/75), nga themeli në "
                                         "tarracë; "
                                         "kolonat në skaje janë elemente skajore të murit"),
        ("Trarët lidhës të bërthamës", "40×40 të sheshtë", "gjerësia = trashësia e murit, h = 100 cm, të varur nga "
                                                          "soleta"),
        ("Muret e bërthamës", "40 cm", "60 / 50 / 40 / 30 cm sipas lartësisë (Fig. 4.2)"),
        ("Muret e ashensorit", "20-25 cm", "25 cm (R120); 50 cm në përdhe, 40 cm në B-1 (skajet e shtrënguara)"),
        ("Soleta ±0.00", "20 cm", f"20 cm; {100 * SLAB_T:.0f} cm në një brez {BAND:.0f} m rreth bërthamës + kolektorë"),
        ("Kolonat", "Ø80", "Ø90 në bodrume, Ø80 mbi tokë; C60/75 → C45/55 sipas lartësisë (Fig. 4.2)"),
        ("Trarët perimetrikë", "-", "asnjë: fasada pa ndryshim"),
        ("Soleta me kasetë", "pllakë 5 cm, brinjë 15 cm", "pllakë 7 cm + masetto 5 cm, brinjë 16 cm (R120)"),
        ("Themeli", "pllakë 2.50 m", "pllakë 2.50 m, dy rrjeta për faqe + armim shtesë nën bërthamë, stafa prerjeje"),
        ("Muret perimetrale të bodrumit", "30 cm", "30 cm")], widths=[4.2, 3.6, 8.6])
    fig(doc, figs["elev"], "Fig. 4.2 - Përmasat dhe klasat e betonit të kolonave, mureve të bërthamës dhe mureve në "
                           "krahë sipas lartësisë.", width=17)
    fig(doc, FIGS / f"model_3d_{L}.png", "Modeli 3D në ETABS i zgjidhjes L.", width=11)
    page_break(doc)

    # 5 ---------------------------------------------------------------------------------------- global results
    h(doc, "5. SJELLJA GLOBALE")
    md = s4["modes"][:3]
    table(doc, ["Moda", "T (s)", "UX", "UY", "RZ", "Lloji"],
          [(m["Mode"], f"{m['Period']:.2f}", f"{m['UX']:.2f}", f"{m['UY']:.2f}", f"{m['RZ']:.2f}",
            "rrotullim" if m["RZ"] >= max(m["UX"], m["UY"]) else "lëkundje anash") for m in md],
          widths=[1.5, 1.8, 1.8, 1.8, 1.8, 4])
    fl = {f["story"]: f for f in t["floors"]}
    table(doc, ["Madhësia", "Vlera", "Kufiri / komenti", "Plotëson"], [
        ("r/ls nga periodat", f"{pr:.2f}", "≥ 1.0", "Po" if pr >= 1 else "Jo"),
        ("r/ls i drejtpërdrejtë: min / K10 / K17", f"{dmin:.2f} / {d10:.2f} / {min(fl['K17']['rx_ls'], fl['K17']['ry_ls']):.2f}",
         "≥ 1.0 në çdo kat", "Po" if dmin >= 1 else "Jo"),
        ("Forca prerëse në bazë X / Y", f"{f0(s4['V_base']['X'])} / {f0(s4['V_base']['Y'])} kN",
         f"metoda e forcave anësore {f0(s4['Fb_X'])} kN", "-"),
        ("Zhvendosja relative ν·dr/h max", f"{s4['drift_max'] * 1000:.1f}‰ (me P-Δ {s4['drift_max_pd'] * 1000:.1f}‰)",
         "≤ 5‰", "Po" if s4["drift_max_pd"] <= 0.005 else "Jo"),
        ("θ max", f"{s4['theta_max']:.3f}", "≤ 0.20 (me 1/(1-θ))", "Po" if s4["theta_max"] <= 0.2 else "Jo"),
        ("Zhvendosja në skaj / në qendër", f"{max(f['tip_ratio_TY'] for f in t['floors'] if f['tip_ratio_TY']):.2f}",
         "informative", "-"),
        ("Siguria ndaj përmbysjes X / Y", f"{s4['overturning']['X']['ratio']:.1f} / {s4['overturning']['Y']['ratio']:.1f}",
         "> 1.0", "Po")], widths=[5.8, 3.8, 4.6, 2.2], status_col=3)
    fig(doc, figs["drift"], "Zhvendosja relative e kateve, koeficienti θ dhe forca prerëse sizmike sipas lartësisë "
                            "(zgjidhja L).", width=17)
    page_break(doc)

    # 6 ---------------------------------------------------------------------------------------- member checks
    h(doc, "6. KONTROLLI I ELEMENTEVE")
    c, w, sh, cp = rl["check_columns"], rl["check_walls"], rl["check_wall_shear"], rl["check_coupling"]
    sh = sh.assign(u=sh.V_ed / sh.VRd_max)
    lobe, core, diag = w[w.box.str.startswith("L")], w[~w.box.str.startswith("L")], cp[~cp.conv_ok]
    b5 = rl["s05b"]
    table(doc, ["Elementi", "Rezultati", "Kufiri", "Plotëson"], [
        ("Kolonat: νd max", f"{c.nu_d.max():.2f}", "≤ 0.65 (DCM)", "Po" if b5["columns_ok"] else "Jo"),
        ("Kolonat: armimi gjatësor", f"{c.bars.iloc[-1]} … {c.bars.iloc[4]}", "1% - 4%", "Po" if b5["columns_ok"] else "Jo"),
        ("Bërthama: νd / armimi skajor max", f"{core.nu_d.max():.2f} / {100 * core.rho_b.max():.1f}%", "≤ 0.40 / ≤ 4%",
         "Po" if b5["walls_ok"] else "Jo"),
        ("Muret në krahë: νd / armimi i kolonave skajore", f"{lobe.nu_d.max():.2f} / {100 * max(lobe.rho_b.max(), 0.01):.1f}%",
         "≤ 0.40 / ≤ 4%", "Po" if b5["walls_ok"] else "Jo"),
        ("Muret: VEd'/VRd,max max", f"{sh.u.max():.2f} ({sh.loc[sh.u.idxmax(), 'wall']}, {sh.loc[sh.u.idxmax(), 'story']})",
         "≤ 1.0", "Po" if b5["wall_shear_ok"] else "Jo"),
        ("Trarët lidhës", f"{len(diag)} me armim diagonal" + (f", max {diag.n32_diag.max()}Ø{diag.phi_diag.max()}"
                                                               if len(diag) else ""), "≤ 8 shufra / diagonale",
         "Po" if b5["coupling_ok"] else "Jo"),
        ("Trarët 70×40 (EC2, DCM)", "pa gabime", "-", "Po" if b5["beams_ok"] else "Jo")],
          widths=[6.2, 4.6, 3.6, 2], status_col=3)
    fig(doc, FIGS / f"utilisation_asdrawn_{L}.png", "Projekti origjinal (e kuqe) kundrejt zgjidhjes L (jeshile): ngarkimi "
                                                    "i kolonave, armimi në skajet e mureve dhe prerja në mure, kat pas "
                                                    "kati.", width=17)
    fig(doc, FIGS / f"shear_map_{L}.png", "Shfrytëzimi në prerje i çdo muri në çdo kat (VEd'/VRd,max): të gjitha < 1.0. "
                                          "L1-L3 janë muret e reja në krahë.", width=14)
    fig(doc, figs["coupling"], "Forca prerëse në trarët lidhës të bërthamës; vetëm një tra (B76 në përdhe) kërkon "
                               "armim diagonal.", width=14)
    p(doc, "Tabela e elementeve sipas katit", bold=True)
    table(doc, ["Kati", "h (m)", "Kolona", "Shufrat", "Stafat", "νd", "Bërthama", "ρ skaj", "Muret në krahë",
                "ρ kolonë skaj", "drift ‰", "θ"], schedule_rows(rl),
          widths=[1.7, 1.0, 2.0, 1.3, 1.3, 0.9, 1.9, 1.1, 1.9, 1.3, 1.1, 1.0], size=7)
    rf = rl["s05c"]["raft"]
    p(doc, "Themeli dhe soletat", bold=True)
    table(doc, ["Kontrolli", "Rezultati", "Komenti"], [
        ("Presioni në tokë SLS (kuazi-permanent)", f"{rf['p_SLS-QP']['min']:.0f} - {rf['p_SLS-QP']['max']:.0f} kPa",
         f"mesatarja {rf['p_mean_QP']:.0f} kPa; rezistenca shumë më e madhe"),
        ("Presioni max ULS", f"{rf['p_ENV-ULS']['max']:.0f} kPa", ""),
        ("Presioni min sizmik", f"{rf['p_ENV-SEIS']['min']:.0f} kPa", "shkëputje lokale në një cep: të verifikohet me "
                                                                        "susta vetëm-shtypëse"),
        ("Ulja (vlerësim me susta)", f"{rf['settle_mm']['min']:.0f} - {rf['settle_mm']['max']:.0f} mm", "p / ks"),
        ("Armimi i pllakës", f"min {rf['As_min']:.0f} cm²/m; lokalisht deri {rf['As_req_bot']:.0f} cm²/m",
         "shtesa nën bërthamë"),
        ("Prerja në pllakë", f"maks. lokal {f0(rf['V_max'])} kN/m > VRd,c {f0(rf['VRd_c'])} kN/m",
         "stafa prerjeje rreth bërthamës dhe mureve"),
        ("Soletat (5 kate tip)", "plotësojnë", "")], widths=[5, 5, 6.4])


    # 7 ---------------------------------------------------------------------------------------- extra checks
    h(doc, "7. VERIFIKIME SHTESË (Rev. 3)")
    r5e, cb, wt = rl["s05e"], rl["check_boundary"], rl["check_web_thickness"]
    p(doc, "Pas shqyrtimit të Rev. 2 u shtuan pesë kontrolle: zhvendosjet me efektin P-Δ, kontakti i themelit me tokën "
           "pa tërheqje, transferimi i forcave në soletën ±0.00, duktiliteti i skajeve të mureve dhe trashësia minimale "
           "e mureve. Si rezultat u trashën disa mure vetëm në katin përdhe (6.47 m) dhe në B-1; modeli u rillogarit "
           "i plotë me këto ndryshime.", align="justify")
    p(doc, "7.1 Zhvendosjet me efektin P-Δ", bold=True)
    dr = pd.DataFrame(s4["drifts"])
    w0, w1 = dr.loc[dr.dr_nu_h.idxmax()], dr.loc[dr.dr_nu_h_pd.idxmax()]
    table(doc, ["", "ν·dr/h max", "Kati", "θ i katit", "Kufiri", "Plotëson"], [
        ("Pa P-Δ", f"{w0.dr_nu_h * 1000:.2f}‰", SHORT[w0.story] + " " + w0.dir, f"{w0.theta:.3f}", "5‰",
         "Po" if w0.dr_nu_h <= 0.005 else "Jo"),
        ("Me P-Δ: × 1/(1-θ) në çdo kat ku θ > 0.1", f"{w1.dr_nu_h_pd * 1000:.2f}‰", SHORT[w1.story] + " " + w1.dir,
         f"{w1.theta:.3f}", "5‰", "Po" if w1.dr_nu_h_pd <= 0.005 else "Jo")], widths=[6, 2.2, 2, 1.8, 1.6, 1.8],
          status_col=5)
    p(doc, "Në katin me zhvendosjen më të madhe θ është i vogël, prandaj aty P-Δ nuk e rrit zhvendosjen; në katet me "
           "θ > 0.1 zhvendosja e rritur mbetet nën kufi. Vija me ndërprerje në figurën e kapitullit 5 tregon "
           "zhvendosjen me P-Δ.", align="justify", size=9)

    p(doc, "7.2 Kontakti i themelit me tokën (pa tërheqje)", bold=True)
    rr = r5e["raft_rigid"]
    table(doc, ["Madhësia", "Vlera", "Komenti"], [
        ("Ngarkesa vertikale G + ψ2Q - nënpresioni", f"{f0(rr['N'])} kN", "reaksioni i sustave, SLS-QP"),
        ("Momenti sizmik × γRd·Ω = 1.4 (EC8 §4.4.2.6(8))", f"X {f0(1.4 * r5e['M_base_RS']['Ex_MY'] / 1000)} / "
         f"Y {f0(1.4 * r5e['M_base_RS']['Ey_MX'] / 1000)} MNm", "në nivelin e pllakës, + 0.3 nga drejtimi tjetër"),
        ("Ekscentriciteti e / gjatësia e pllakës", f"X {rr['e_x'] / rr['B_x']:.3f} / Y {rr['e_y'] / rr['B_y']:.3f}",
         "≤ 1/3 (EN 1997-1 §6.5.4); ≤ 1/6 = kontakt i plotë"),
        ("Pjesa në kontakt, rasti më i keq", f"{100 * rr['contact_min']:.0f}%", "pllaka + bodrumi si kuti e ngurtë"),
        ("Presioni max", f"{rr['p_max']:.0f} kPa", f"rezistenca e shtresës 3: {rl['s05c']['raft']['R_A_layer3']:.0f} kPa"),
        ("Modeli linear me susta (për krahasim)", f"{100 * r5e['linear_seis_tension_share']:.1f}% e pikave në tërheqje, "
         f"min {r5e['linear_seis_p_min']:.0f} kPa", "lokale, nga mbështjellësja e modave; pa rëndësi për stabilitetin")],
          widths=[6, 4.4, 6])
    fig(doc, figs["raft"], "Presioni nën pllakë në rastin më të pafavorshëm, me tokë që nuk merr tërheqje.", width=12.5)

    p(doc, "7.3 Soleta ±0.00 dhe kolektorët (transferimi i forcës te muret e bodrumit)", bold=True)
    sl, il = slab_envelope(*[V[v]["s05e"]["slab_000"] for v in (L, "lw_sr_bk") if "s05e" in V.get(v, {})]), \
        r5e["interface_lengths"]
    table(doc, ["", "Drejtimi X", "Drejtimi Y"], [
        ("Forca prerëse në bazë (spektri i projektimit)", f"{f0(r5e['V_base_RS']['X'])} kN", f"{f0(r5e['V_base_RS']['Y'])} kN"),
        ("Forca që soleta ±0.00 ia jep mureve të bodrumit", f"{f0(sl['X']['V_analysis'])} kN", f"{f0(sl['Y']['V_analysis'])} kN"),
        ("Forca e projektimit × γd = 1.3 (EC8 §4.4.2.5)", f"{f0(sl['X']['V_design'])} kN", f"{f0(sl['Y']['V_design'])} kN"),
        (f"Prerja në kontaktin soletë-bërthamë (faqet {il['core_x']:.1f} / {il['core_y']:.1f} m)",
         f"{f0(sl['X']['v_core'])} kN/m", f"{f0(sl['Y']['v_core'])} kN/m"),
        ("Kufiri 0.5·ν·fcd·t për soletë 20 cm", f"{f0(sl['X']['v_lim'])} kN/m", f"{f0(sl['Y']['v_lim'])} kN/m"),
        ("Trashësia e nevojshme e soletës pranë bërthamës", f"{100 * sl['X']['t_core_needed']:.0f} cm",
         f"{100 * sl['Y']['t_core_needed']:.0f} cm"),
        ("Kunjat në kontaktin me bërthamën (μ = 0.7, c = 0)", f"{sl['X']['As_dowel_core']:.1f} cm²/m",
         f"{sl['Y']['As_dowel_core']:.1f} cm²/m"),
        ("Kunjat në kontaktin me muret e bodrumit", f"{sl['X']['As_dowel_perim']:.1f} cm²/m",
         f"{sl['Y']['As_dowel_perim']:.1f} cm²/m"),
        ("Kolektorët (tërheqje = gjysma e forcës)", f"{sl['X']['As_tie_cm2']:.0f} cm²", f"{sl['Y']['As_tie_cm2']:.0f} cm²")],
          widths=[7.6, 4.4, 4.4])
    bullets(doc, slab000_text(sl, il))

    p(doc, "7.4 Skajet e mureve: duktiliteti dhe shtrëngimi (EC8 §5.4.3.4.2)", bold=True)
    p(doc, "Për çdo mur u llogarit lakimi deri në thyerje me prerje me fibra (betoni jashtë stafave shkëputet në 3.5‰, "
           "betoni i shtrënguar sipas EN 1992-1-1 §3.1.9). Për çdo skaj u gjet gjatësia më e vogël e zonës së shtrënguar "
           "dhe stafat më të lehta që japin μφ ≥ 2q0 - 1 = 5.6. Muret në krahë shtrëngohen nga spiralja e kolonave skajore.",
      align="justify")
    fig(doc, figs["boundary"], "Duktiliteti i lakimit në skajet e mureve (B-1 dhe P), me armimin e propozuar.", width=17)
    rows = []
    for (box, st), g in cb.groupby(["box", "story"], sort=False):
        g = g.dropna(subset=["mu"])
        if not len(g):
            continue
        k = g.lc.idxmax()
        rows.append((box, SHORT[st], f"{g.lc.max():.2f} m", g.loc[k, "hoop"], f"{g.omega_wd.max():.2f}",
                     f"{g.mu.min():.1f}", f"{100 * g.t_conf.min():.0f} / {100 * g.t_needed.max():.0f} cm",
                     "Po" if g.ok.all() else "Jo"))
    table(doc, ["Muri", "Kati", "lc max", "Stafa", "ωwd", "μφ min", "t / t nevojshme", "Plotëson"], rows,
          widths=[1.4, 1.2, 1.8, 2, 1.4, 1.6, 3, 1.8], status_col=7)

    p(doc, "7.5 Trashësia minimale e mureve", bold=True)
    table(doc, ["Muri", "Kati", "Rev. 2", "Rev. 3", "Rregulla"], [
        ("Muret në krahë L1-L3", "P (6.47 m)", "30 cm", f"{100 * S2.lobe_t('K01'):.0f} cm",
         "shpirti ≥ hs/20; skaji i shtrënguar ≥ hs/15 = 42 cm"),
        ("Muret e ashensorit W10, W11", "P (6.47 m)", "25 cm", f"{100 * S2.wall_t('K01', 0.25):.0f} cm",
         "hyjnë në zonën e shtrënguar të kutisë B"),
        ("Muret e ashensorit W10, W11", "B-1", "25 cm", f"{100 * S2.wall_t('K00', 0.25):.0f} cm", "skaji i shtrënguar ≥ hs/10"),
        ("Të gjitha muret, katet e tjera", "-", "-", "pa ndryshim", f"{int(wt.ok.sum())}/{len(wt)} kontrolle në rregull")],
          widths=[4.4, 2.2, 1.6, 1.6, 6.6])
    # 8 ---------------------------------------------------------------------------------------- sensitivity
    h(doc, "8. NDJESHMËRIA")
    p(doc, "Zgjidhja u kontrollua edhe me supozime më të pafavorshme për ngurtësinë dhe tokën. Në të gjitha rastet "
           "klasifikimi mbetet 'mure të lidhura' (q = 2.64) dhe të gjitha kontrollet e elementeve plotësohen.",
      align="justify")
    fig(doc, figs["sens"], "Rezistenca ndaj rrotullimit në rastet e ndjeshmërisë (kufiri 1.0).", width=16)
    rows = [("Modeli bazë (realist)", f2(pr), f2(dmin), f"{s4['drift_max_pd'] * 1000:.1f}‰", "Po" if ok_all(rl) else "Jo")]
    for v, lab in SENS.items():
        if v in V:
            a, b, _ = rls(V[v])
            rows.append((lab, f2(a), f2(b) if b else "-", f"{V[v]['s04']['drift_max_pd'] * 1000:.1f}‰",
                         "Po" if ok_all(V[v]) else "Jo"))
    table(doc, ["Rasti", "r/ls nga periodat", "r/ls i drejtpërdrejtë min", "Zhvendosja max me P-Δ", "Kontrollet"], rows,
          widths=[6, 2.6, 3.2, 2.6, 2], status_col=4)
    p(doc, "Të gjitha rastet e ndjeshmërisë janë rillogaritur me konfigurimin përfundimtar (Rev. 3): muret në krahë "
           "50 cm C60/75 në bodrume, 45 cm në përdhe, muret e ashensorit të trashura në përdhe dhe B-1.", italic=True,
      size=9)

    # 8 ---------------------------------------------------------------------------------------- quantities
    h(doc, "9. SASITË E MATERIALEVE")
    fig(doc, figs["qty"], "Betoni dhe çeliku sipas elementeve (pa çelikun e soletave).", width=17)
    keys = list(dict.fromkeys([*ql["concrete"], *ql["steel"]]))
    table(doc, ["Elementi", "Beton DWG", "Beton L", "Çelik DWG", "Çelik L"],
          [(k, f0(qa["concrete"].get(k, 0)), f0(ql["concrete"].get(k, 0)), f0(qa["steel"].get(k, 0)), f0(ql["steel"].get(k, 0)))
           for k in keys] + [("Gjithsej (m³ / t)", f0(qa["concrete_total"]), f0(ql["concrete_total"]),
                              f0(qa["steel_total"]), f0(ql["steel_total"]))], widths=[5.6, 2.6, 2.6, 2.6, 2.6])
    p(doc, "Projekti origjinal nuk plotëson kodin, ndaj krahasimi me të tregon koston e sigurisë, jo kursim.",
      italic=True, size=9)

    # 9 ---------------------------------------------------------------------------------------- impact + open items
    h(doc, "10. NDIKIMI ARKITEKTONIK DHE ÇFARË MBETET")
    table(doc, ["Çfarë", "Ndryshon?", "Si"], [
        ("Fasada, brezat transparentë", "Jo", "pa trarë perimetrikë"),
        ("Planet, kolonat Ø80 mbi tokë", "Jo", "-"),
        ("Tre mure në krahë", "Po", "30 cm (45 cm në përdhe), në çdo kat, përgjatë linjave ku sot ka trarë "
                                    "(K5-K3, K23-K20, K16-K14); "
                                    "50 cm në parkim"),
        ("Holli i ashensorëve", "Pak", "trarë lidhës 100 cm (lartësia e lirë 2.50 m)"),
        ("Muret e bërthamës", "Pak", "më të trasha (60 / 50 / 40 / 30 cm)"),
        ("Parkimi", "Pak", "kolona Ø90, muret në krahë 50 cm")], widths=[5, 2.2, 9.2])
    p(doc, "Punë që mbeten para nënshkrimit", bold=True)
    bullets(doc, [
        "Miratimi i arkitektit për tre muret; pozicioni mund të zhvendoset pak sipas planimetrisë, me ri-kontroll.",
        "Vizatimet e armimit: skajet e mureve (Tabela 7.4), trarët lidhës, soleta ±0.00 me kolektorët (7.3).",
        "Shkurtimi diferencial kolona / mure dhe optimizimi i sasive.",
        "Verifikimi gjeoteknik i uljeve dhe i parametrave të tokës (raport gjeoteknik).",
        "Shqyrtimi dhe nënshkrimi nga inxhinieri i licencuar."])
    p(doc, "Ky relacion është studim analitik, i përgatitur me ETABS dhe skripte llogaritëse. Nuk është projekt "
           "zbatimi; çdo dimension dhe armim duhet të shqyrtohet dhe të miratohet nga inxhinieri i licencuar përpara "
           "përdorimit.", italic=True, size=9)

    out = OUT / "Relacion_Zgjidhja_Perfundimtare_TOWER21_v3.docx"   # v1/v2 PDFs may be open in a viewer
    doc.save(out)
    print("pages:", to_pdf(out), out)


if __name__ == "__main__":
    main()
