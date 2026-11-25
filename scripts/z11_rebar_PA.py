"""Reinforcement drawings of scheme A (paf) -> "PA design/05_DWG_Armimi" (DXF + DWG), A1, Albanian.
A-01 columns (sections per storey band: interior D80 and facade D100 incl. P1-P13)
A-02 walls (core boxes per band; boundary elements of the critical region from s05f)
A-03 core lintels (over doors in the walls, over the corridors; diagonal bars where EC8 §5.5.3.5 needs them)
A-04 beams: flush 70x40, perimeter band 100x70, belts 60x140, transfer beams 80x150 (bars per storey band)
A-05 raft (base mesh, where extra bars are needed from the ETABS moment map, section)
A-06 slabs (waffle rib, 20 cm slabs, ±0.00 band with dowels and collectors from s05e)
Bars are the ones chosen by the checks of the final run (data/paf), rounded to real bar sets.
Usage: uv run python z11_rebar_PA.py   (needs t12_etabs_export.py output for A-05)"""
import json
import math

import numpy as np
import pandas as pd
from ezdxf.enums import TextEntityAlignment as TA
from shapely.geometry import LineString

import z09_drawings_PA as D

S, GEO, DATA = D.S, D.GEO, D.DATA
OUT = D.ACE / "05_DWG_Armimi"
K = 5.0                                     # detail scale 1:20 on a 1:100 sheet
CLS = D.CLS
STO = S.STORIES
BAND_LAB = {"K-3": "B-4", "K-2": "B-3", "K-1": "B-2", "K00": "B-1", "K01": "P"}


def short(s):
    return BAND_LAB.get(s, f"K{int(s[1:]) - 1}")      # K02 = kati 1 ... K21 = kati 20 (as the reports)


def span(a, b):
    return short(a) if a == b else f"{short(a)} - {short(b)}"


area, heavier = D.area, D.heavier


def bar_set(as_cm2, dias=(16, 20, 25, 28, 32), nmin=2, nmax=14):
    """Fewest bars n Ø d (n >= nmin) with area >= as_cm2."""
    best = None
    for d in dias:
        n = max(nmin, math.ceil(as_cm2 / area(d) - 1e-9))
        if n <= nmax and (best is None or n * d ** 2 < best[0] * best[1] ** 2):
            best = (n, d)
    return best or (math.ceil(as_cm2 / area(dias[-1])), dias[-1])


def mesh(as_cm2m, opts=((12, 20), (14, 20), (16, 20), (16, 15), (20, 20), (20, 15), (22, 16), (25, 20), (25, 15),
                         (28, 15), (32, 15), (32, 12.5), (32, 10))):
    for d, s in opts:
        if area(d) / (s / 100) >= as_cm2m - 1e-9:
            return d, s
    return opts[-1]


class Sheet(D.Sheet):
    def save(self, stem):
        OUT.mkdir(parents=True, exist_ok=True)
        p = OUT / f"{self.no}_{stem}.dxf"
        self.doc.saveas(p)
        return p

    def rect(self, x, y, w, h, layer="S_BERTHAMA"):
        self.pline([(x, y), (x + w, y), (x + w, y + h), (x, y + h)], layer, close=True)

    def dot(self, c, d):
        self.circle(c, max(d, 0.07), "S_KOLONA", fill=True)


# ------------------------------------------------------------------ data
def lintel_names():
    return [(np.add(b["p1"], b["p2"]) / 2, b["id"]) for b in GEO["core_beams"]]


# ------------------------------------------------------------------ A-01 columns
def col_section(sh, c, d, bars, trans, title, lines):
    n, phi = (int(x) for x in bars.split("Ø"))
    ps, ss = int(trans[1:].split("/")[0]), trans.split("/")[1]
    sh.circle(c, d * K, "S_BERTHAMA", fill=False)
    r_sp = d / 2 - 0.035 - ps / 2000
    sh.msp.add_circle(D.P(c), r_sp * K * 100, dxfattribs={"layer": "S_TRARE_1m"})
    rb = d / 2 - 0.035 - ps / 1000 - phi / 2000
    for k in range(n):
        a = 2 * math.pi * k / n + math.pi / 2
        sh.dot((c[0] + rb * K * math.cos(a), c[1] + rb * K * math.sin(a)), phi / 1000 * K)
    for a in (math.pi / 4, 3 * math.pi / 4):             # 2 internal ties through opposite bars
        p, q = [(c[0] + s_ * r_sp * K * math.cos(a), c[1] + s_ * r_sp * K * math.sin(a)) for s_ in (1, -1)]
        sh.line(p, q, "S_TRARE_1m")
    y = c[1] - d * K / 2 - 0.8
    sh.text((c[0], y), title, 0.42)
    for i, t in enumerate(lines):
        sh.text((c[0], y - 0.75 - 0.55 * i), t, 0.3)


def sheet_columns():
    sh = Sheet("A-01", "Armimi i kolonave", "Seksione tip sipas brezave te kateve, shkalla 1:20")
    sh.frame()
    items = D.column_bands()
    cols, dx, dy = 4, 13.0, 16.0
    for i, b in enumerate(items):
        cx, cy = -14.0 + (i % cols) * dx, 33.5 - (i // cols) * dy
        rho = 100 * D.bars_area(b["bars"]) / (math.pi * (b["D"] * 100) ** 2 / 4)
        col_section(sh, (cx, cy), b["D"], b["bars"], b["trans"],
                    ("Kolona e brendshme" if b["grp"] == "std" else "Kolona fasade (K + P)") + f"  {span(b['a'], b['b'])}",
                    [f"D{b['D'] * 100:.0f}  {CLS[b['fck']]}", f"{b['bars']}  (rho {rho:.1f}%)",
                     f"spirale {b['trans']} + 2 kapse"])
    D.notes(sh, 37.0, 12.0, [
        "Mbulesa 35 mm deri te spiralja (XC1, R120).",
        "Zona kritike: max(1.5 D, lc/6, 60 cm) mbi/nen cdo solete;",
        "ne zonen kritike te bazes (themel, ±0.00, +6.47) spiralja e treguar,",
        "hapi s <= min(b0/2, 175 mm, 8 dbL) (EC8 §5.4.3.2.2).",
        "Mbivendosja e shufrave gjatesore jashte zones kritike, 1.5 lbd.",
        "Kolonat P1-P13: fillojne mbi trarin transferues ±0.00 (A-04),",
        "shufrat ankorohen ne tra me kanxha 90 grade, lbd + 10 Ø.",
        "Kanxhat e spirales 135 grade, 10 Ø."], "SHENIME")
    return sh


# ------------------------------------------------------------------ A-02 walls
def sheet_walls():
    sh = Sheet("A-02", "Armimi i mureve", "Berthama (kutite A-D), mure 40 cm")
    sh.frame()
    rows = [["Muri", "Katet", "t (cm)", "Betoni", "rho skaj", "Vertikale (2 faqe)", "Horizontale (2 faqe)"]]
    for r in D.wall_bands():
        rows.append([r["box"], r["band"], f"{r['t'] * 100:.0f}", CLS[r["fck"]], f"{100 * r['rho']:.1f}%", r["v"], r["h"]])
    half = (len(rows) + 1) // 2
    sh.table(-20.5, 41.0, rows[:half], [1.8, 3.4, 1.6, 2.6, 2.0, 3.4, 3.4], h=0.5, th=0.2)
    sh.table(-1.5, 41.0, [rows[0]] + rows[half:], [1.8, 3.4, 1.6, 2.6, 2.0, 3.4, 3.4], h=0.5, th=0.2)
    # boundary elements of the critical region (s05f)
    bp = DATA / "check_boundary.csv"
    if bp.exists():
        bd = pd.read_csv(bp).dropna(subset=["mu"])
        brow = [["Muri", "Kati", "lc (m)", "Stafa / kapse", "omega_wd", "mu_phi", "OK"]]
        for (box, st), g in bd.groupby(["box", "story"], sort=False):
            k = g.lc.idxmax()
            brow.append([box, short(st), f"{g.lc.max():.2f}", g.loc[k, "hoop"], f"{g.omega_wd.max():.2f}",
                         f"{g.mu.min():.1f}", "Po" if g.ok.all() else "Jo"])
        sh.table(19.5, 41.0, brow[:40], [1.6, 1.4, 1.6, 2.6, 2.0, 1.8, 1.2], h=0.5, th=0.2)
    # typical details: core wall end and curved wall with its end columns (1:20 / 1:50)
    x0, y0 = 36.5, 10.0
    t, lc = 0.50, 0.90
    sh.rect(x0, y0, lc * K, t * K)
    sh.line((x0 + lc * K, y0), (x0 + lc * K + 2.5, y0), "S_BERTHAMA")
    sh.line((x0 + lc * K, y0 + t * K), (x0 + lc * K + 2.5, y0 + t * K), "S_BERTHAMA")
    for i in range(6):
        for yy in (y0 + 0.065 * K, y0 + (t - 0.065) * K):
            sh.dot((x0 + (0.065 + i * (lc - 0.13) / 5) * K, yy), 0.025 * K)
    sh.rect(x0 + 0.045 * K, y0 + 0.045 * K, (lc - 0.09) * K, (t - 0.09) * K, "S_TRARE_1m")
    sh.text((x0 + lc * K / 2, y0 - 0.8), "DETAJ 1: skaji i murit te berthames ne zonen kritike (1:20)", 0.3)
    sh.text((x0 + lc * K / 2, y0 - 1.4), "lc dhe stafat sipas tabeles; shufrat e skajit sipas rho skaj", 0.24)
    D.notes(sh, -20.0, -4.0, [
        "Mbulesa 35 mm. Rrjetat vertikale/horizontale ne te dy faqet.",
        "Kapse S Ø8 (4/m2) midis faqeve; ne zonen kufitare stafa te mbyllura.",
        "Mbivendosja e vertikaleve jashte hcr; ne hcr te ndershkruara.",
        "Muret e berthames 40 cm (kontur si DWG): C60/75 deri K05, C50/60 deri K10, C45/55 siper."], "SHENIME")
    return sh


# ------------------------------------------------------------------ A-03 coupling beams
def sheet_lintels():
    sh = Sheet("A-03", "Armimi i trareve lidhes", "Berthama: trare mbi dyer (ne mur) dhe mbi korridor (80 cm)")
    sh.frame()
    cp = pd.read_csv(DATA / "check_coupling.csv")
    names = lintel_names()
    cp["name"] = [min((math.dist((x, y), c), n) for c, n in names)[1] for x, y in zip(cp.x, cp.y)]
    rows = [["Trari", "Katet", "b x h (cm)", "L (m)", "VEd max (kN)", "Armimi", "Stafa"]]
    for name, g in cp.groupby("name", sort=False):
        for lab, sts in D.BANDS:
            gs = g[g.story.isin(sts)]
            if not len(gs):
                continue
            r = gs.loc[gs.V_ed.idxmax()]
            dg = gs[~gs.conv_ok]
            if len(dg):
                arm = f"diagonale 2 x {int(dg.n32_diag.max())}Ø{int(dg.phi_diag.max())}"
            else:
                n, d = bar_set(max(gs.As_top.max(), gs.As_bot.max()), (16, 20, 25), nmin=3)
                arm = f"{n}Ø{d} siper + {n}Ø{d} poshte"
            rows.append([name, lab, f"{int(gs.b.max() * 100)}x{int(r.h * 100)}", f"{gs.L.max():.2f}", f"{gs.V_ed.max():.0f}",
                         arm, "Ø10/10 (4 krahe)"])
    third = math.ceil((len(rows) - 1) / 2)
    sh.table(-20.5, 41.0, rows[:third + 1], [1.6, 3.2, 2.2, 1.4, 2.4, 5.4, 3.0], h=0.45, th=0.19)
    sh.table(1.5, 41.0, [rows[0]] + rows[third + 1:], [1.6, 3.2, 2.2, 1.4, 2.4, 5.4, 3.0], h=0.45, th=0.19)
    # detail: diagonally reinforced beam (EC8 §5.5.3.5), 1:20
    x0, y0, L, h = 25.0, -5.0, 1.9, 0.8
    sh.rect(x0, y0, L * K, h * K)
    for s_ in (-1, 1):
        a, b = (x0 - 0.6 * K, y0 + (0.15 if s_ > 0 else 0.85) * h * K), (x0 + (L + 0.6) * K, y0 + (0.85 if s_ > 0 else 0.15) * h * K)
        for o in (-0.12, 0.12):
            sh.line((a[0], a[1] + o), (b[0], b[1] + o), "S_KOLONA")
    sh.text((x0 + L * K / 2, y0 - 0.8), "DETAJ: tra me armim diagonal (EC8 §5.5.3.5), 1:20", 0.3)
    sh.text((x0 + L * K / 2, y0 - 1.4), "VEd <= 2 Asi fyd sin(alfa); diagonalet ankorohen 1.5 lbd ne mure", 0.24)
    sh.text((x0 + L * K / 2, y0 - 2.0), "stafa rreth cdo diagonale Ø10/10; armim i shperndare Ø12/15 ne te dy faqet", 0.24)
    return sh


# ------------------------------------------------------------------ A-04 flush beams 100x40
def members_of(fr):
    """ETABS frame -> drawn member index (by midpoint on the member polyline)."""
    lines = [LineString(mb["pts"]) for mb in GEO["members"]]
    out = []
    for r in fr.itertuples():
        m = LineString([(r.x1, r.y1), (r.x2, r.y2)]).interpolate(0.5, normalized=True)
        d = [ln.distance(m) for ln in lines]
        i = int(np.argmin(d))
        out.append(i + 1 if d[i] < 0.05 else 0)
    return out


def sheet_beams():
    sh = Sheet("A-04", "Armimi i trareve 100x40", "Kati tip K02 - K21 dhe katet e poshtme: shufrat sipas brezave")
    sh.frame()
    fr = pd.read_csv(DATA / "frames.csv")
    fr = fr[fr.section == "T-100x40"].copy()
    fr["member"] = members_of(fr)
    des = pd.read_csv(DATA / "design_beams.csv")
    des = des[des.DesignSect == "T-100x40"].merge(fr[["story", "label", "member"]], left_on=["Story", "Label"],
                                                   right_on=["story", "label"], how="left")
    bands = [("B-4 - P", STO[:5]), ("K1 - K9", STO[5:14]), ("K10 - K20", STO[14:])]
    rows = [["Tra", "L (m)"] + [f"{b} {x}" for b, _ in bands for x in ("siper", "poshte")] + ["Stafa (4 krahe)"]]
    for i, mb in enumerate(GEO["members"], start=1):
        row = [f"T{i}", f"{mb['L']:.2f}"]
        vmax = 0.0
        for _, sts in bands:
            g = des[(des.member == i) & des.Story.isin(sts)]
            if not len(g):
                row += ["-", "-"]
                continue
            top, bot = g.AsTop.max() * 1e4, g.AsBot.max() * 1e4
            vmax = max(vmax, g.VRebar.max() * 1e4)
            row += ["{}Ø{}".format(*bar_set(top, (16, 20, 25), nmin=4)), "{}Ø{}".format(*bar_set(bot, (16, 20, 25), nmin=4))]
        s_req = 4 * area(10) / max(vmax, 1e-6) * 100            # cm, 4 legs Ø10
        row.append(f"Ø10/10 kritike, Ø10/{min(20, 5 * math.floor(s_req / 5)):.0f} mes")
        rows.append(row)
    # plan with member numbers
    for b in GEO["plans"]["typ"]["beams"]:
        sh.line(b[:2], b[2:], "S_TRARE_100x40")
    for w in GEO["core_walls"]:
        sh.line(w["p1"], w["p2"], "S_BERTHAMA")
    for pr in GEO["curved"]["piers"].values():
        sh.pline(pr["pts"], "S_MURE_HARKORE")
    for c in GEO["columns"]:
        sh.circle((c["x"], c["y"]), 0.8, "S_KOLONA", fill=False)
    for i, mb in enumerate(GEO["members"], start=1):
        p = LineString(mb["pts"]).interpolate(0.5, normalized=True)
        sh.text((p.x, p.y + 0.3), f"T{i}", 0.3, "S_DIM")
    sh.table(33.0, 41.5, rows[:40], [1.3, 1.4, 2.0, 2.0, 2.0, 2.0, 2.0, 2.0, 4.6], h=0.45, th=0.18)
    if len(rows) > 40:
        sh.table(33.0, 41.5 - 40 * 0.45 - 1.0, [rows[0]] + rows[40:], [1.3, 1.4, 2.0, 2.0, 2.0, 2.0, 2.0, 2.0, 4.6],
                 h=0.45, th=0.18)
    D.notes(sh, -20.0, -11.0, [
        "Trare te sheshte 100x40 brenda soletes, C35/45, mbulesa 30 mm. Shufrat 'siper' jane ne mbeshtetje,",
        "'poshte' ne hapesire (max i brezit). Zona kritike: 2h = 80 cm nga faqja e mbeshtetjes (EC8 §5.4.3.1.2).",
        "Trari T i numeruar ne plan; katet e poshtme kane edhe trare te DWG (shih K-02/K-03)."], "SHENIME")
    return sh


def sheet_beams_pa():
    """A-04: bars of every beam type per storey band (envelope of the ETABS EC2/DCM design) + transfer beams."""
    sh = Sheet("A-04", "Armimi i trareve", "Trare 70x40, brez 100x70, breza 60x140, trare transferues 80x150")
    sh.frame()
    des = pd.read_csv(DATA / "design_beams.csv")
    bw, bh = S.C["band_w"], S.C["band_h"]
    tw, th = S.C["belt"]
    types = [("T-70x40", "Tra i sheshte 70x40", 0.70, 0.40), ("T-FLUSH", f"Brez perimetral {bw * 100:.0f}x{bh * 100:.0f}", bw, bh),
             ("T-BELT", f"Brez i thelle {tw * 100:.0f}x{th * 100:.0f}", tw, th), ("TR-80x150", "Tra transferues 80x150", 0.8, 1.5)]
    rows = [["Tipi", "Katet", "Siper (mbeshtetje)", "Poshte (hapesire)", "Stafa (4 krahe Ø10/12)"]]
    for sec, name, b, h in types:
        g0 = des[des.DesignSect == sec]
        for lab, sts in D.BANDS:
            g = g0[g0.Story.isin(sts)]
            if not len(g):
                continue
            top, bot, v = g.AsTop.max() * 1e4, g.AsBot.max() * 1e4, g.VRebar.max() * 1e4
            if sec in ("T-FLUSH", "T-BELT") and (DATA / "check_band.csv").exists():   # member-level capacity shear
                cb = pd.read_csv(DATA / "check_band.csv")
                cb = cb[(cb.section == sec) & cb.story.isin(sts)]
                v = max(v, cb.Asw_req.max() if len(cb) else 0.0)
            dias = (16, 20, 25, 28, 32)
            n_t, d_t = bar_set(max(top, 0.0013 * b * (h - 0.05) * 1e4), dias, nmin=4, nmax=24)
            n_b, d_b = bar_set(max(bot, 0.0013 * b * (h - 0.05) * 1e4), dias, nmin=4, nmax=24)
            phi = 12 if v > 4 * area(10) / 0.10 else 10
            s_ = min(15, 2.5 * math.floor(4 * area(phi) / max(v, 1e-6) * 100 / 2.5))
            rows.append([name, lab, f"{n_t}Ø{d_t}", f"{n_b}Ø{d_b}", f"Ø{phi}/{max(s_, 7.5):g} (kritike Ø{phi}/7.5)"])
    yb = sh.table(-20.5, 41.0, rows, [8.6, 4.6, 5.6, 5.6, 9.0], h=0.75, th=0.3)
    tp = DATA / "check_transfer.csv"
    if tp.exists():
        t = pd.read_csv(tp)
        n32 = math.ceil(t.As_req.max() / area(32))
        D.notes(sh, 16.0, 41.0, [
            f"Projektim me kapacitet (EC8 §4.4.2.6): M max {t.M_cd.max():.0f} kNm, V max {t.V_cd.max():.0f} kN.",
            f"Armatura: {n32}Ø32 poshte dhe {max(4, math.ceil(n32 / 2))}Ø32 siper (+ Ø16 anesore cdo 20 cm).",
            f"Stafa: {t.Asw_req.max():.1f} cm2/m (Ø12/10 me 4 krahe), VEd/VRd,max {(t.V_cd / t.VRd_max).max():.2f}.",
            "Kolona P ankorohet ne tra me 90 grade; trari ankorohet ne kolonat fqinje K.",
            "Lartesia e lire nen tra mbi parkim: 3.85 - 1.50 = 2.35 m."], "TRARET TRANSFERUES (nen P1-P13)")
    x0, y0 = -18.0, yb - 9.0                                   # band / belt section details 1:20
    for i, (name, b, h) in enumerate([(f"brez {bw * 100:.0f}x{bh * 100:.0f}", bw, bh), (f"brez {tw * 100:.0f}x{th * 100:.0f}", tw, th)]):
        xs = x0 + i * 22.0
        sh.rect(xs, y0, b * K, h * K, "S_BERTHAMA")
        sh.rect(xs - 1.5, y0 + (h - 0.40) * K, b * K + 3.0, 0.40 * K, "S_SOLETA")
        sh.rect(xs + 0.04 * K, y0 + 0.04 * K, (b - 0.08) * K, (h - 0.08) * K, "S_TRARE_1m")
        sh.text((xs + b * K / 2, y0 - 0.8), f"DETAJ: {name} (1:20), varur nga soleta 40 cm", 0.28)
    D.notes(sh, -20.0, y0 - 3.0, [
        "Breza 60x140 vetem ne K01, K09, K10, K16, K17, K21: pas brezave te gjelber te fasades (te padukshem).",
        "Brezi perimetral: 30 cm nen soleten; lidhet me te gjitha kolonat e fasades (nyje sipas EC8 §5.4.3.3).",
        "Zona kritike e trareve: 2h nga faqja e kolones; mbulesa 30 mm; C35/45."], "SHENIME")
    return sh


# ------------------------------------------------------------------ A-05 raft
def sheet_raft():
    sh = Sheet("A-05", "Armimi i pllakes se themelit", "h = 250 cm, rrjeta baze + shtesa ku momentet e kerkojne")
    sh.frame()
    rf = json.loads((DATA / "results_s05c.json").read_text())["raft"]
    rm = pd.read_csv(DATA / "raft_map.csv")
    base = rf["As_base"]
    raft = GEO["basement_wall"]["outer_face"]
    sh.pline(raft, "S_THEMEL", close=True)
    for w in GEO["core_walls"]:
        sh.line(w["p1"], w["p2"], "S_BERTHAMA")
    for c in GEO["columns"]:
        if not c.get("from"):
            sh.circle((c["x"], c["y"]), 0.9, "S_KOLONA", fill=False)
    extra = rm[(rm[["As_bot_x", "As_bot_y"]].max(axis=1) > base) | (rm[["As_top_x", "As_top_y"]].max(axis=1) > base)]
    for r in extra.itertuples():
        need = max(r.As_bot_x, r.As_bot_y, r.As_top_x, r.As_top_y)
        sh.msp.add_circle(D.P((r.x, r.y)), 18, dxfattribs={"layer": "S_DIM", "color": 1 if need > 2 * base else 2})
    d0, s0 = mesh(base)
    add_b = max(0.0, rm[["As_bot_x", "As_bot_y"]].max().max() - base)
    add_t = max(0.0, rm[["As_top_x", "As_top_y"]].max().max() - base)
    def adds(need):   # ponytail: one added mesh between the base bars, a 2nd layer only where one is not enough
        out = []
        while need > 1e-9 and len(out) < 2:
            d, s = mesh(need)
            out.append(f"Ø{d}/{s:g}")
            need -= area(d) / (s / 100)
        assert need <= 1e-9, f"raft peak not covered: {need:.1f} cm2/m left"
        return " + shtrese e dyte ".join(out)
    sb, st = adds(add_b), adds(add_t)
    vmax = max(rm.V.max(), rf["V_max"])
    z = 0.9 * (2.50 - 0.10)                                   # raft 2.50 m, d ~ 2.40 m
    s_v = next(s for s in (30, 25, 20, 15) if area(16) / (s / 100) ** 2 * 1e-4 * z * 434.8e3 * 2.5 >= vmax)
    D.notes(sh, 33.5, 40.0, [
        f"Rrjeta baze: Ø{d0}/{s0:g} lart dhe poshte, ne te dy drejtimet ({base:.1f} cm2/m).",
        f"Shtese poshte (pikat e verdha/kuqe): {sb} midis shufrave baze" if add_b else "Shtese poshte: nuk nevojitet",
        f"Shtese lart: {st} midis shufrave baze" if add_t else "Shtese lart: nuk nevojitet",
        f"Pikat: {len(extra)} nga {len(rm)} pika te rrjetes kerkojne me shume se rrjeta baze.",
        f"Prerja: VEd max {vmax:.0f} kN/m kundrejt VRd,c {rf['VRd_c']:.0f} kN/m:",
        f"stafa vertikale Ø16/{s_v}x{s_v} (cot 2.5) nen berthame dhe nen muret / kolonat ku VEd > VRd,c.",
        "Shufrat e kolonave dhe mureve: kanxha 90 grade mbi rrjeten e poshtme, ankorim lbd.",
        "Mbulesa 50 mm. Betoni C35/45, shtrese pastrimi 10 cm C12/15."], "ARMIMI I PLLAKES")
    x0, y0 = 33.5, 22.0                                          # section 1:20 (part)
    sh.rect(x0, y0, 20.0, 2.5 * K * 0.4)
    for yy in (y0 + 0.25, y0 + 2.5 * K * 0.4 - 0.25):
        for i in range(25):
            sh.dot((x0 + 0.4 + i * 0.8, yy), 0.1)
    sh.text((x0 + 10, y0 - 0.8), "PRERJE TIP E PLLAKES (1:50): rrjete lart e poshte, stafa ku kerkohet", 0.3)
    return sh


# ------------------------------------------------------------------ A-06 slabs
def sheet_slabs():
    sh = Sheet("A-06", "Armimi i soletave", "Waffle 40 cm (katet), 20 cm (bodrumet), ±0.00 (diafragma)")
    sh.frame()
    sl = json.loads((DATA / "results_s05c.json").read_text())["slabs"]
    rows = [["Kati", "Lloji", "Poshte", "Siper", "Prerja", "OK"]]
    for s, r in sl.items():
        if r["type"] == "SL-20":
            db, sb = mesh(r["As_bot"], ((10, 20), (10, 15), (12, 20), (12, 15), (12, 10), (14, 15), (16, 15)))
            dt, st = mesh(r["As_top"], ((10, 20), (10, 15), (12, 20), (12, 15), (12, 10), (14, 15), (16, 15), (16, 10)))
            rows.append([short(s), "e plote 20 cm", f"Ø{db}/{sb:g}", f"Ø{dt}/{st:g}",
                         f"stafa {r['links']:.1f} cm2/m2" if r["links"] else "pa stafa", "Po" if r["ok"] else "Jo"])
        else:
            nb, dbb = bar_set(r["As_bot_rib"], (12, 14, 16, 20), nmin=2)
            nt, dtt = bar_set(r["As_top_rib"], (12, 14, 16, 20), nmin=2)
            rows.append([short(s), "waffle 40 (brinje 16/65)", f"{nb}Ø{dbb} / brinje", f"{nt}Ø{dtt} / brinje",
                         "zona te plota te mbeshtetjet", "Po" if r["ok"] else "Jo"])
    yb = sh.table(-20.0, 40.0, rows, [2.0, 5.0, 4.0, 4.0, 6.0, 1.5], h=0.6, th=0.24)
    x0, y0 = -18.0, yb - 8.0                                       # waffle rib detail 1:20
    for i in range(3):
        xr = x0 + i * 0.65 * K
        sh.rect(xr, y0, 0.16 * K, 0.33 * K, "S_BERTHAMA")
        for xx in (xr + 0.04 * K, xr + 0.12 * K):
            sh.dot((xx, y0 + 0.04 * K), 0.016 * K)
    sh.rect(x0, y0 + 0.33 * K, 1.46 * K, 0.07 * K, "S_BERTHAMA")
    sh.text((x0 + 3.5, y0 - 0.8), "DETAJ: brinjet e soletes waffle (1:20), rrjete Ø8/20 ne pllaken 7 cm", 0.3)
    e = json.loads((DATA / "results_s05e.json").read_text()) if (DATA / "results_s05e.json").exists() else None
    if e:
        sl0 = e["slab_000"]
        D.notes(sh, 10.0, yb - 2.0, [
            f"Soleta ±0.00: forca ne muret e bodrumit X {sl0['X']['V_analysis'] / 1000:.1f} MN, Y {sl0['Y']['V_analysis'] / 1000:.1f} MN;",
            f"projektimi x 1.3: trashesia pranë berthames {100 * max(sl0['X']['t_core_needed'], sl0['Y']['t_core_needed']):.0f} cm.",
            f"Kunja te berthama {max(sl0['X']['As_dowel_core'], sl0['Y']['As_dowel_core']):.0f} cm2/m, te muret e bodrumit "
            f"{max(sl0['X']['As_dowel_perim'], sl0['Y']['As_dowel_perim']):.0f} cm2/m.",
            f"Kolektoret: {sl0['X']['As_tie_cm2']:.0f} cm2 (X) / {sl0['Y']['As_tie_cm2']:.0f} cm2 (Y) ne brezin perreth berthames."],
            "SOLETA ±0.00 (DIAFRAGMA)")
    return sh


def main():
    sheets = [(sheet_columns(), "Kolonat"), (sheet_walls(), "Muret"), (sheet_lintels(), "Trare_lidhes")]
    sheets.append((sheet_beams_pa(), "Trare_brez_transfer"))
    if (DATA / "raft_map.csv").exists():
        sheets.append((sheet_raft(), "Themeli"))
    sheets.append((sheet_slabs(), "Soletat"))
    paths = [sh.save(n) for sh, n in sheets]
    D.to_dwg(paths)
    for p in paths:
        assert p.with_suffix(".dwg").exists(), p
    print("sheets:", [p.name for p in paths])


if __name__ == "__main__":
    main()
