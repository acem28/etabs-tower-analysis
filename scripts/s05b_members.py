"""Stage 5b: columns (EC8 DCM nu_d and confinement, EC2 steel vs 20Ø32 + spiral Ø12/10) and core walls
(EC8 DCM ductile walls: nu_d <= 0.4, shear x1.5, web steel, boundary steel from N-M interaction) on the analysed
model. Reads ETABS forces + data/design_columns.csv (s05a). Writes data/check_columns.csv, check_walls.csv,
results_s05b.json. Run: uv run python s05b_members.py   (self-check: uv run python s05b_members.py --test)"""
import json
import math
import sys

import numpy as np
import pandas as pd

from s02_build_model import (ROOT, GEO, STORIES, HEIGHTS, ELEV, BASE, FIXED, LINTEL_H, CORE_BOX, LOBE_PIERS, LOBE_COLS,
                             CURVED_PIERS,
                             lobe_t, lobe_fck,
                             col_d, col_fck,
                             wall_t, wall_fck)

FCK = {"col": 45e3, "wall": 45e3}
FCD = 45e3 / 1.5              # kPa, C45/55, alpha_cc = 1.0, gamma_c = 1.5 (also in the seismic situation, EC8 §5.2.4)
FYD, ES, ECU = 500e3 / 1.15, 200e6, 0.0035
Q0 = json.loads((ROOT / "data" / "results_s04.json").read_text())["q0"]  # Stage 4 system -> mu_phi = 2 q0 - 1
A32, A22, A12 = (math.pi * d ** 2 / 4 for d in (0.032, 0.022, 0.012))
WEB = [(0.016, 0.15), (0.020, 0.15), (0.022, 0.16), (0.025, 0.15), (0.025, 0.10), (0.028, 0.10), (0.032, 0.10),
       (0.032, 0.08)]  # horizontal web bars, 2 faces
WEB_H = [(0.010, 0.20), (0.012, 0.20), (0.012, 0.15)] + WEB   # horizontal, lightest first
SEIS, ULS = ["SEIS-X", "SEIS-Y"], ["ENV-ULS"]
HW = ELEV[-1]                 # wall height above the seismic reference level ±0.00


def bottom_z(story):
    i = STORIES.index(story)
    return BASE if i == 0 else ELEV[i - 1]


# ---------------------------------------------------------------- columns
# transverse options (spiral + 2 internal ties, same bar and pitch), lightest first; the notes give Ø12/10
TRANS = [(0.010, 0.15), (0.010, 0.10), (0.012, 0.15), (0.012, 0.10), (0.014, 0.10), (0.014, 0.075), (0.016, 0.075),
         (0.018, 0.075), (0.020, 0.075)]   # pa: D110 basement facade columns need omega_wd ~0.19-0.24
TRANS_NOTES = (0.012, 0.10)
# longitudinal options (number of bars, Ø mm), lightest first: 16 bars with the diameter stepping up the height
# (bars line up from storey to storey, laps stay simple), then more Ø32; as drawn: 20Ø32 of the notes
LONG = [(16, f) for f in (20, 22, 25, 28, 32)] + [(n, 32) for n in (20, 24, 28, 32)]
BASE_ZONE = ("K-3", "K00", "K01")   # critical regions at the column base: the raft and ±0.00 (top of the rigid box)


def confinement(d, phi, s, fcd=FCD):
    """omega_wd and alpha (spiral, EC8 5.17b) for a spiral + 2 internal ties; Asw/s (cm2/m) from 4 legs."""
    a1 = math.pi * phi ** 2 / 4
    d0 = d - 2 * 0.035 - phi
    rho = (math.pi * d0 * a1 + 2 * d0 * a1) / (s * math.pi * d0 ** 2 / 4)
    return rho * FYD / fcd, 1 - s / (2 * d0), 4 * a1 / s * 1e4, d0


def columns(m):
    from etabs import table
    f = table(m, "Element Forces - Columns", combos=SEIS + ULS + ["SLS-QP"])
    ids = [c["id"] for c in GEO["columns"]]
    barbell = {f"C{ids.index(k) + 1}" for k in LOBE_COLS}   # lobe-wall end columns: checked with their wall
    grp = {f"C{i + 1}": c.get("group", "std") for i, c in enumerate(GEO["columns"])}   # design T: two sizes
    f = f[~f.Column.isin(barbell)]
    des0 = pd.read_csv(ROOT / "data" / "design_columns.csv")
    des0 = des0[~des0.Label.isin(barbell)]
    rows = []
    for g in sorted({v for k, v in grp.items() if k not in barbell}, reverse=True):   # "std" first
        rows += _columns_group(f[f.Column.map(grp) == g], des0[des0.Label.map(grp) == g], g)
    out = pd.DataFrame(rows)
    out["ok"] = ((out.nu_d <= 0.65) & (out.As_req <= out.As_prov + 1e-6) & (out.rho <= 0.04)
                 & (out.Asw_req <= out.Asw_prov) & (out.omega_req <= out.omega_prov))
    out.to_csv(ROOT / "data" / "check_columns.csv", index=False)
    return out


def _columns_group(f, des, group):
    seis = f[f.OutputCase.isin(SEIS)]
    n_seis = -seis.groupby("Story")["P"].min()
    n_qp = -f[f.OutputCase == "SLS-QP"].groupby("Story")["P"].min()      # gravity part of the seismic situation
    n_uls = -f[f.OutputCase == "ENV-ULS"].groupby("Story")["P"].min()
    as_req = des.groupby("Story")["As"].max() * 1e4
    v_req = des.groupby("Story")[["VMajRebar", "VMinRebar"]].max().max(axis=1) * 1e4
    n_err = des[des.ErrMsg != "No Message"].groupby("Story")["Label"].nunique()
    mu_phi, esyd = 2 * Q0 - 1, FYD / ES
    rows = []
    for s in STORIES:
        d, fcd = col_d(s, group), col_fck(s, group) / 1.5 * 1e3
        a_c = math.pi * d ** 2 / 4
        nu = n_seis[s] / (a_c * fcd)
        if FIXED:   # lightest bars with As >= As_req and >= 1 % Ac (§5.4.3.2.2(1)), bars <= 200 mm apart (11)
            n_min = math.ceil(math.pi * (d - 0.13) / 0.20)
            need = max(as_req[s], 0.01 * a_c * 1e4)
            nbar, phl = next(((n, f) for n, f in LONG if n >= n_min and n * math.pi * (f / 1000) ** 2 / 4 * 1e4 >= need),
                             LONG[-1])   # none is enough: the heaviest, and the check below fails
        else:
            nbar, phl = 20, 32
        a_s = nbar * math.pi * (phl / 1000) ** 2 / 4
        # confinement (8) is required in the critical region at the column base; everywhere: shear, s <= min(b0/2,
        # 175 mm, 8 dbL) (§5.4.3.2.2(10)-(11)). As drawn: the notes' Ø12/10, checked with (8) in every storey
        base = s in BASE_ZONE or not FIXED
        for phi, sp in (TRANS if FIXED else [TRANS_NOTES]):
            om, alpha, asw, d0 = confinement(d, phi, sp, fcd)
            om_req = max(0.08, (30 * mu_phi * nu * esyd * d / d0 - 0.035) / alpha) if base else 0.0
            if om >= om_req and asw >= v_req[s] and (not FIXED or sp <= min(d0 / 2, 0.175, 8 * phl / 1000) + 1e-9):
                break
        rows.append({"story": s, "group": group, "D": d, "fck": col_fck(s, group), "N_ULS": n_uls[s],
                     "N_seis": n_seis[s], "nu_d": nu,
                     "N_qp": n_qp[s], "nu_qp": n_qp[s] / (a_c * fcd),
                     "As_req": as_req[s], "n32": nbar, "phi_l": phl, "bars": f"{nbar}Ø{phl}",
                     "As_prov": a_s * 1e4, "rho": a_s / a_c,
                     "trans": f"Ø{int(phi * 1000)}/{sp * 100:g}", "Asw_req": v_req[s], "Asw_prov": asw,
                     "omega_req": om_req, "omega_prov": om, "n_nu_fail": int(n_err.get(s, 0))})
    return rows


# ---------------------------------------------------------------- walls: composite core boxes (EC8 §5.4.3.4)
# Flexure + axial on each box as one section (pier labels A-D = boxes), biaxial per EN 1992-1-1 (5.39);
# shear per wall leg: the box shear in a direction is shared by the legs parallel to it (by area), x epsilon = 1.5.
def box_legs(box, story):
    if box in LOBE_PIERS:  # barbell lobe wall: web between the column faces + the two round end columns (boundaries)
        a, b = (np.array(next((c["x"], c["y"]) for c in GEO["columns"] if c["id"] == k)) for k in LOBE_PIERS[box])
        d, u = col_d(story), (b - a) / np.linalg.norm(b - a)
        return [({"id": box, "p1": list(a + u * d / 2), "p2": list(b - u * d / 2), "t": lobe_t(story),
                  "barbell": (list(a), list(b), d)}, lobe_t(story))]
    if box in CURVED_PIERS:  # curved pier (design T): one leg per arc chord; boundary zones only at the pier's ends,
        pr = CURVED_PIERS[box]          # an end that is a column is a barbell end (the column is the boundary)
        pts = [np.array(q) for q in pr["pts"]]
        xy = {c["id"]: (c["x"], c["y"]) for c in GEO["columns"]}
        ends = [tuple(map(float, pts[0])), tuple(map(float, pts[-1]))]
        col_at = [next((k for k in pr["cols"] if math.dist(xy[k], e) < 0.05), None) for e in ends]
        grp = next((c.get("group", "std") for c in GEO["columns"] if c["id"] in (col_at[0], col_at[1])), "std")
        d, t = col_d(story, grp), lobe_t(story)
        if col_at[0]:
            pts[0] = pts[0] + (pts[1] - pts[0]) / np.linalg.norm(pts[1] - pts[0]) * d / 2   # web from the column face
        if col_at[1]:
            pts[-1] = pts[-1] + (pts[-2] - pts[-1]) / np.linalg.norm(pts[-2] - pts[-1]) * d / 2
        total = sum(np.linalg.norm(b_ - a_) for a_, b_ in zip(pts, pts[1:]))
        lc = max(0.15 * total, 1.5 * t)
        legs = []
        for i, (a_, b_) in enumerate(zip(pts, pts[1:])):
            legs.append(({"id": box, "p1": list(a_), "p2": list(b_), "t": t, "curved": True,
                          "b1": i == 0 and not col_at[0], "b2": i == len(pts) - 2 and not col_at[1], "lc": lc,
                          "end_cols": [(list(ends[j]), d) for j in (0, 1) if col_at[j]] if i == 0 else []}, t))
        return legs
    return [(w, wall_t(story, w["t"])) for w in GEO["core_walls"] if CORE_BOX[w["id"]] == box]


def circle_section(c, d, rho, n_bars=16, cover=0.06):
    """Round column at c (diameter d) as concrete fibres (same format as box_section) and n_bars bars, total rho Ac."""
    conc, bars, r = [], [], d / 2
    for i in range(6):                                   # 6 rings x 24 sectors
        r0, r1 = r * i / 6, r * (i + 1) / 6
        for j in range(24):
            th = (j + 0.5) * 2 * math.pi / 24
            rm, a = (r0 + r1) / 2, (r1 ** 2 - r0 ** 2) * math.pi / 24
            conc.append((c[0] + rm * math.cos(th), c[1] + rm * math.sin(th), a, 1.0, 0.0, a ** 0.5, a ** 0.5))
    a_s = rho * math.pi * d ** 2 / 4 / n_bars
    for j in range(n_bars):
        th = j * 2 * math.pi / n_bars
        bars.append((c[0] + (r - cover) * math.cos(th), c[1] + (r - cover) * math.sin(th), a_s))
    return conc, bars


WEB_V = [(0.022, 0.16), (0.025, 0.15), (0.028, 0.15), (0.032, 0.15)]   # vertical web bars, both faces
WEB_V_DES = sorted([(0.010, 0.20), (0.012, 0.20), (0.016, 0.20), (0.016, 0.15), (0.020, 0.15)] + WEB_V,
                   key=lambda w: w[0] ** 2 / w[1])   # designed variants: lightest first, >= 0.2 % (EN 1992-1-1 9.6.2)


def box_section(legs, rho_b, web=WEB_V[0]):
    """Concrete fibres [x, y, area, ux, uy, ds, dt] and bars [x, y, area] of a box; boundary steel = rho_b x lc x t
    at every leg end, vertical web bars `web` (Ø, spacing) on both faces between the boundary zones (notes: Ø22/16).
    Global coordinates."""
    conc, bars = [], []
    for w, t in legs:
        (x1, y1), (x2, y2) = w["p1"], w["p2"]
        ln = math.dist(w["p1"], w["p2"])
        ux, uy = (x2 - x1) / ln, (y2 - y1) / ln
        nx, ny = -uy, ux
        nl, nt = max(int(ln / 0.05), 4), 6
        ds, dt = ln / nl, t / nt
        for i in range(nl):
            s = (i + 0.5) * ds
            for j in range(nt):
                o = -t / 2 + (j + 0.5) * dt
                conc.append((x1 + ux * s + nx * o, y1 + uy * s + ny * o, ds * dt, ux, uy, ds, dt))
        if "curved" in w:            # arc chord: web bars over the leg, boundary steel only at a free pier end
            phi_w, s_w = web
            lc = min(w["lc"], ln - 0.1)
            a0, a1 = (lc if w["b1"] else 0.0), (ln - lc if w["b2"] else ln)
            for s in np.arange(a0 + s_w / 2, a1, s_w):
                for side in (-1, 1):
                    off = side * (t / 2 - 0.05)
                    bars.append((x1 + ux * s + nx * off, y1 + uy * s + ny * off, math.pi * phi_w ** 2 / 4))
            for c, d in w["end_cols"]:
                cc, cb = circle_section(c, d, max(rho_b, 0.01))   # end column: >= 1 % (EC8 §5.4.3.2.2(1))
                conc += cc
                bars += cb
            for flag, sgn in ((w["b1"], 1), (w["b2"], -1)):
                if flag:
                    for s in np.linspace(0.06, lc - 0.06, 3):
                        e = s if sgn > 0 else ln - s
                        bars.append((x1 + ux * e, y1 + uy * e, rho_b * lc * t / 3))
            continue
        lc = 0.0 if "barbell" in w else max(0.15 * ln, 1.5 * t)     # barbell: web bars over the whole web
        phi_w, s_w = web
        pos = np.arange(lc + s_w / 2, ln - lc, s_w)
        for s in pos - (pos.mean() - ln / 2 if len(pos) else 0):  # centred on the leg
            for side in (-1, 1):
                off = side * (t / 2 - 0.05)
                bars.append((x1 + ux * s + nx * off, y1 + uy * s + ny * off, math.pi * phi_w ** 2 / 4))
        if "barbell" in w:                    # boundary steel = rho_b of each end column (no web boundary zones)
            pa, pb, d = w["barbell"]
            for c in (pa, pb):
                cc, cb = circle_section(c, d, max(rho_b, 0.01))   # columns keep >= 1 % (EC8 §5.4.3.2.2(1))
                conc += cc
                bars += cb
            continue
        for s in np.linspace(0.06, lc - 0.06, 3):
            for e in (s, ln - s):
                bars.append((x1 + ux * e, y1 + uy * e, rho_b * lc * t / 3))
    return np.array(conc), np.array(bars)


def concrete_law(fck):
    """fcd (kPa), eps_c2, eps_cu2, n of the parabola-rectangle law (EN 1992-1-1 Tab. 3.1)."""
    if fck <= 50:
        return fck / 1.5 * 1e3, 0.002, 0.0035, 2.0
    return (fck / 1.5 * 1e3, 0.002 + 0.000085 * (fck - 50) ** 0.53, 0.0026 + 0.035 * ((90 - fck) / 100) ** 4,
            1.4 + 23.4 * ((90 - fck) / 100) ** 4)


LAW = concrete_law(45)


def mrd_dir(n_ed, conc, bars, c0, u):
    """Moment capacity (kNm, about the axis normal to u through c0) at axial force n_ed (compression +),
    compression on the +u side. EC2 parabola-rectangle (eps_c2 2, eps_cu2 3.5 per mil) at fibre centroids,
    strains from the true section edge; steel elastic-plastic."""
    pc = (conc[:, :2] - c0) @ u
    ps = (bars[:, :2] - c0) @ u
    half = 0.5 * (np.abs(conc[:, 3] * u[0] + conc[:, 4] * u[1]) * conc[:, 5]
                  + np.abs(-conc[:, 4] * u[0] + conc[:, 3] * u[1]) * conc[:, 6])
    edge = (pc + half).max()

    fcd, ec2, ecu, nexp = LAW

    def nm(c):
        ec = np.clip(ecu * (pc - (edge - c)) / c, 0.0, None)
        sc = np.where(ec >= ec2, fcd, fcd * (1 - (1 - ec / ec2) ** nexp)) * conc[:, 2]
        fs = np.clip(ES * ecu * (ps - (edge - c)) / c, -FYD, FYD) * bars[:, 2]
        return sc.sum() + fs.sum(), (sc * pc).sum() + (fs * ps).sum()

    lo, hi = 1e-4, 50 * (edge - pc.min())
    if not (nm(lo)[0] <= n_ed <= nm(hi)[0]):
        return 0.0
    for _ in range(50):
        mid = (lo + hi) / 2
        lo, hi = (mid, hi) if nm(mid)[0] < n_ed else (lo, mid)
    return nm(lo)[1]


def biaxial_ok(n_ed, m2, m3, conc, bars, c0, e2, e3):
    """EN 1992-1-1 (5.39): (M2/MRd2)^a + (M3/MRd3)^a <= 1, a = 1 ... 2 with N/NRd; capacities min of both signs."""
    nrd = conc[:, 2].sum() * LAW[0] + bars[:, 2].sum() * FYD
    r = n_ed / nrd
    if r >= 1:
        return False
    a = np.interp(r, [0.1, 0.7, 1.0], [1.0, 1.5, 2.0])
    mr3 = min(mrd_dir(n_ed, conc, bars, c0, e2), mrd_dir(n_ed, conc, bars, c0, -e2))
    mr2 = min(mrd_dir(n_ed, conc, bars, c0, e3), mrd_dir(n_ed, conc, bars, c0, -e3))
    if min(mr2, mr3) <= 0:
        return False
    return (abs(m2) / mr2) ** a + (abs(m3) / mr3) ** a <= 1.0


def rho_boundary(cases, legs, c0, e2, e3):
    """Least boundary steel ratio (0.5 ... 4 %) so that all (N, M2, M3) cases pass, with the lightest vertical web
    bars that make it possible (designed variants; as drawn only the notes' Ø22/16). Returns (rho, web) or
    (None, heaviest web) if 4 % is not enough."""
    t_max = max(t for _, t in legs)
    webs = [w for w in WEB_V_DES if 2 * math.pi * w[0] ** 2 / 4 / w[1] >= 0.002 * t_max] if FIXED else WEB_V[:1]
    first = None
    for web in webs:                          # lightest web that keeps the boundary <= 3 % (less congestion),
        def need(rho):                        # else the lightest web that works with <= 4 %
            conc, bars = box_section(legs, rho, web)
            return all(biaxial_ok(n, m2, m3, conc, bars, c0, e2, e3) for n, m2, m3 in cases)
        if need(0.005):                       # EC8 §5.4.3.4.2(8): rho_v >= 0.5 % in boundary elements
            return 0.005, web
        if not need(0.04):
            continue
        lo, hi = 0.005, 0.04
        for _ in range(12):
            mid = (lo + hi) / 2
            lo, hi = (lo, mid) if need(mid) else (mid, hi)
        if hi <= 0.03:
            return hi, web
        first = first or (hi, web)
    return first or (None, web)


def web_bars(asw_req, t=0.40):
    """Horizontal web steel on both faces: the notes' Ø22/16 as drawn; designed variants: lightest option with
    Asw >= requirement and >= 0.1 % of the wall section (EN 1992-1-1 9.6.3)."""
    for phi, sp in ([(0.022, 0.16)] if not FIXED else WEB_H):
        prov = 2 * math.pi * phi ** 2 / 4 / sp * 1e4
        if prov >= max(asw_req, 0.001 * t * 1e4):
            break
    return {"web": f"Ø{int(phi * 1000)}/{sp * 100:g}", "Asw_prov": prov}


def walls(m):
    from etabs import table
    f = table(m, "Pier Forces", combos=SEIS + ULS)
    f = f[f.Location == "Bottom"]
    props = table(m, "Pier Section Properties")
    ang_col = next(c for c in props.columns if "Angle" in c)
    hs1 = HEIGHTS[STORIES.index("K01")] - 0.40
    rows, shear_rows = [], []
    for box, g in f.groupby("Pier"):
        legs0 = box_legs(box, "K01")
        lw = max(max(abs(w["p2"][0] - w["p1"][0]), abs(w["p2"][1] - w["p1"][1])) for w, _ in legs0)
        if box in CURVED_PIERS:          # curved pier: lw = distance between its ends (chord of the arm)
            pp = CURVED_PIERS[box]["pts"]
            lw = math.dist(pp[0], pp[-1])
        hcr = min(max(lw, HW / 6), 2 * lw, 2 * hs1)       # EC8 §5.4.3.4.2(1), n >= 7: <= 2 hs
        base = {c: g[(g.OutputCase == c) & (g.Story == "K01")] for c in SEIS}
        mb = {c: (b_["M2"].abs().max(), b_["M3"].abs().max()) for c, b_ in base.items()}
        for story, gs in g.groupby("Story"):
            global LAW
            fck = lobe_fck(story) if (box in LOBE_PIERS or box in CURVED_PIERS) else wall_fck(story)
            LAW = concrete_law(fck)
            legs = box_legs(box, story)
            pr = props[(props.Story == story) & (props.Pier == box)].iloc[0]
            a = math.radians(float(pr[ang_col]))
            e2, e3 = np.array([math.cos(a), math.sin(a)]), np.array([-math.sin(a), math.cos(a)])
            conc0, _ = box_section(legs, 0.0)
            area = conc0[:, 2].sum()
            c0 = (conc0[:, :2] * conc0[:, 2:3]).sum(axis=0) / area
            zb = bottom_z(story)
            k = 1.0 if zb <= hcr else max(0.0, 1 - (zb - hcr) / HW)   # §5.4.2.4(5) envelope, shifted by hcr
            se, us = gs[gs.OutputCase.isin(SEIS)], gs[gs.OutputCase == "ENV-ULS"]
            # one case set per seismic combination (EC8 §4.3.3.5.1: E_x + 0.3 E_y and 0.3 E_x + E_y),
            # with the envelope maxima of that combination (RS results are not concurrent: conservative)
            cases = []
            for c in SEIS:
                gc = gs[gs.OutputCase == c]
                m2 = max(gc["M2"].abs().max(), k * mb[c][0])
                m3 = max(gc["M3"].abs().max(), k * mb[c][1])
                cases += [(-gc["P"].min(), m2, m3), (-gc["P"].max(), m2, m3)]
            mu2, mu3 = us["M2"].abs().max(), us["M3"].abs().max()
            cases += [(-us["P"].min(), mu2, mu3), (-us["P"].max(), mu2, mu3)]
            m2 = max(c_[1] for c_ in cases)
            m3 = max(c_[2] for c_ in cases)
            rho, web_v = rho_boundary(cases, legs, c0, e2, e3)
            rows.append({"box": box, "story": story, "A": area, "N_max": max(c[0] for c in cases),
                         "N_min": min(c[0] for c in cases), "M2": m2, "M3": m3, "angle": math.degrees(a),
                         "nu_d": -se["P"].min() / (area * LAW[0]), "rho_b": rho, "hcr": hcr, "fck": fck,
                         "web_v": f"Ø{web_v[0] * 1000:.0f}/{web_v[1] * 100:.0f}"})
            v2 = max(1.5 * se["V2"].abs().max(), us["V2"].abs().max())   # epsilon = 1.5, DCM §5.4.2.4(7)
            v3 = max(1.5 * se["V3"].abs().max(), us["V3"].abs().max())
            for e, v in ((e2, v2), (e3, v3)):
                if box in CURVED_PIERS:
                    # curved pier: elastic share of each chord ~ its shear area x cos^2 -> one equivalent web of
                    # length L_e = sum(ln cos^2) and thickness t in this direction, z = 0.8 L_e. An end column
                    # (barbell) takes its share by shear area (0.9 A) and is checked as a round section
                    # (bw = D, z = 0.72 D, its own spiral); across a nearly straight arm it carries most of the shear.
                    t = legs[0][1]
                    le = sum(math.dist(w["p1"], w["p2"]) * np.dot(np.subtract(w["p2"], w["p1"]) /
                             math.dist(w["p1"], w["p2"]), e) ** 2 for w, _ in legs)
                    ecol = legs[0][0]["end_cols"]
                    a_col = sum(0.9 * math.pi * d_ ** 2 / 4 for _, d_ in ecol)
                    v_col = v * a_col / (a_col + t * le)
                    v_web = v - v_col
                    z = 0.8 * max(le, 0.3)
                    vmax45 = t * z * 0.6 * (1 - fck / 250) * LAW[0] / 2
                    r_ = v_web / vmax45
                    cot = 2.5 if r_ <= 0.69 else ((2 / r_ + math.sqrt((2 / r_) ** 2 - 4)) / 2 if r_ <= 1 else 1.0)
                    asw = v_web / (z * FYD * cot) * 1e4
                    row = {"box": box, "wall": box, "story": story, "lw": le, "t": t, "V_ed": v_web,
                           "VRd_max": vmax45, "cot": cot, "Asw_req": asw, **web_bars(asw, t), "V_col": v_col}
                    if ecol:
                        d_ = ecol[0][1]
                        fck_c = col_fck(story)
                        vmax_c = len(ecol) * d_ * 0.72 * d_ * 0.6 * (1 - fck_c / 250) * fck_c / 1.5 * 1e3 / 2
                        row.update(VRd_max_col=vmax_c,
                                   Asw_col_req=v_col / len(ecol) / (0.72 * d_ * FYD * 1.0) * 1e4)   # cot 1, 2 legs
                    shear_rows.append(row)
                    continue
                par = [(w, t) for w, t in legs
                       if abs(np.dot(np.subtract(w["p2"], w["p1"]) / math.dist(w["p1"], w["p2"]), e)) > 0.9]
                tot = sum(math.dist(w["p1"], w["p2"]) * t for w, t in par)
                for w, t in par:
                    ln = math.dist(w["p1"], w["p2"])
                    v_leg = v * ln * t / tot
                    # z = 0.8 lw over the whole wall; a barbell wall's lw runs to the outer faces of its end columns
                    z = 0.8 * (math.dist(*w["barbell"][:2]) + w["barbell"][2] if "barbell" in w else ln)
                    vmax45 = t * z * 0.6 * (1 - fck / 250) * LAW[0] / 2
                    # EN 1992-1-1 6.2.3: largest cot(theta) <= 2.5 with VEd <= VRd,max(theta)
                    r_ = v_leg / vmax45
                    cot = 2.5 if r_ <= 0.69 else ((2 / r_ + math.sqrt((2 / r_) ** 2 - 4)) / 2 if r_ <= 1 else 1.0)
                    asw = v_leg / (z * FYD * cot) * 1e4
                    shear_rows.append({"box": box, "wall": w["id"], "story": story, "lw": ln, "t": t, "V_ed": v_leg,
                                       "VRd_max": vmax45, "cot": cot, "Asw_req": asw, **web_bars(asw, t)})
    out, sh = pd.DataFrame(rows), pd.DataFrame(shear_rows)
    sh["ok"] = (sh.V_ed <= sh.VRd_max) & (sh.Asw_req <= sh.Asw_prov)
    out["ok"] = (out.nu_d <= 0.40) & out.rho_b.notna()
    out.to_csv(ROOT / "data" / "check_walls.csv", index=False)
    sh.to_csv(ROOT / "data" / "check_wall_shear.csv", index=False)
    return out, sh


def test():
    # one 3.0 x 0.4 m leg in pure bending, no boundary steel: lever-arm hand check within 15 %
    w = {"id": "T", "p1": [0.0, 0.0], "p2": [3.0, 0.0], "t": 0.4}
    conc, bars = box_section([(w, 0.4)], 0.0)
    c0, u = np.array([1.5, 0.0]), np.array([1.0, 0.0])
    m0 = mrd_dir(0.0, conc, bars, c0, u)
    tens = bars[:, 2].sum() * FYD                       # at N = 0 nearly all web steel yields in tension
    x = tens / (0.8095 * 0.4 * FCD)
    hand = tens * (1.5 - 0.416 * x)  # parabola-rectangle: force 0.81 x b fcd, resultant 0.416 x from the edge
    assert 0.85 < m0 / hand < 1.15, (m0, hand)
    assert mrd_dir(1e9, conc, bars, c0, u) == 0.0                       # beyond the squash load
    assert abs(m0 - mrd_dir(0.0, conc, bars, c0, -u)) < 0.02 * m0       # symmetric leg: both signs equal
    ok_big = biaxial_ok(5000.0, 0.0, 0.5 * m0, conc, bars, c0, u, np.array([0.0, 1.0]))
    assert ok_big and not biaxial_ok(5000.0, 0.0, 5 * m0, conc, bars, c0, u, np.array([0.0, 1.0]))
    # barbell lobe wall: 5 m x 0.3 m web + two Ø80 end columns, bars = 2 % of each column
    bb = {"id": "B", "p1": [0.4, 0.0], "p2": [5.4, 0.0], "t": 0.3, "barbell": ([0.0, 0.0], [5.8, 0.0], 0.8)}
    conc, bars = box_section([(bb, 0.3)], 0.02, WEB_V_DES[0])
    a_col = math.pi * 0.8 ** 2 / 4
    assert abs(conc[:, 2].sum() - (5.0 * 0.3 + 2 * a_col)) < 1e-6
    assert abs(sorted(bars[:, 2])[-1] - 0.02 * a_col / 16) < 1e-9          # column bars are the heaviest
    # curved pier: 90 deg arc R 4, 0.3 m thick, chords of ~1.2 m: section area = arc length x t (within 1 %)
    angs = np.linspace(0, math.pi / 2, 7)
    arc = [[4 * math.cos(a), 4 * math.sin(a)] for a in angs]
    legs = [({"id": "Mx", "p1": p, "p2": q, "t": 0.3, "curved": True, "b1": i == 0, "b2": i == 5, "lc": 0.9,
              "end_cols": []}, 0.3) for i, (p, q) in enumerate(zip(arc, arc[1:]))]
    conc, bars = box_section(legs, 0.02, WEB_V_DES[0])
    chord_len = sum(math.dist(p, q) for p, q in zip(arc, arc[1:]))
    assert abs(conc[:, 2].sum() - chord_len * 0.3) < 1e-6
    assert abs(bars[:, 2].max() - 0.02 * 0.9 * 0.3 / 3) < 1e-9                   # boundary bars only at the 2 ends
    assert sum(bars[:, 2] == bars[:, 2].max()) == 6
    print("s05b self-check passed", round(m0), "kNm")


# ---------------------------------------------------------------- core lintels / spandrels and flush beams
def coupling(m):
    """Core coupling beams: ETABS EC2 result (conventional bars) and, where that fails, diagonal bars as in
    EN 1998-1 §5.5.3.5: VEd <= 2 Asi fyd sin(alpha). OK when either works with <= 8 bars per diagonal."""
    from etabs import table
    f = table(m, "Element Forces - Beams", combos=SEIS + ULS, group="LINTELS")
    des = pd.read_csv(ROOT / "data" / "design_beams.csv")
    des = des[des.DesignSect.str.startswith("L-")]
    bad = des[des.ErrMsg != "No Message"].groupby(["Story", "Label"]).size()
    rows = []
    for (story, label), g in f.groupby(["Story", "Beam"]):
        sec = des[(des.Story == story) & (des.Label == label)]
        b, hb = (float(v) / 100 for v in sec.DesignSect.iloc[0].split("-")[1].split("x"))
        span = g.Station.max()
        d = hb - 0.05
        link = FIXED and hb <= 0.40    # pinned link beam (fixed variant): EC2 shear at d from the supports (6.2.1(8))
        inner = g[(g.Station >= d) & (g.Station <= span - d)] if link else g
        v_ed = (inner if len(inner) else g).V2.abs().max()
        alpha = math.atan((hb - 2 * 0.10) / span)
        asi = v_ed / (2 * FYD * math.sin(alpha)) * 1e4
        conv_ok = (story, label) not in bad.index
        if link:   # VRd,max (theta 45) and flexural steel <= 4 %
            m_ed = (inner if len(inner) else g).M3.abs().max()
            conv_ok = bool(v_ed <= b * 0.9 * d * 0.6 * (1 - 35 / 250) * 35 / 1.5 * 1e3 / 2
                           and m_ed / (0.9 * d * FYD) <= 0.04 * b * d)
        n_diag = math.ceil(asi / (A32 * 1e4))
        phi_d = 32
        if n_diag > (12 if b >= 0.6 else 8):           # heavier diagonals: Ø40 bars
            phi_d, n_diag = 40, math.ceil(asi / (math.pi * 0.04 ** 2 / 4 * 1e4))
        try:                                           # mid-point, so the report can name the beam
            pa, pb = m.FrameObj.GetPoints(str(sec.UniqueName.iloc[0]), "", "")[:2]
            xm, ym = np.mean([m.PointObj.GetCoordCartesian(q, 0, 0, 0)[:2] for q in (pa, pb)], axis=0)
        except Exception:
            xm = ym = float("nan")
        rows.append({"story": story, "label": label, "x": float(xm), "y": float(ym), "b": b, "h": hb, "L": span,
                     "V_ed": v_ed,
                     "M_ed": g.M3.abs().max(), "As_top": sec.AsTop.max() * 1e4, "As_bot": sec.AsBot.max() * 1e4,
                     "conv_ok": conv_ok, "Asi_diag": asi, "n32_diag": n_diag, "phi_diag": phi_d,
                     # diagonal cages need depth: only deep coupling beams (h >= 0.6 m) may use them
                     "ok": conv_ok or (hb >= 0.6 and n_diag <= (12 if b >= 0.6 else 8))})
    out = pd.DataFrame(rows)
    out.to_csv(ROOT / "data" / "check_coupling.csv", index=False)
    return out


def band_members(m):
    """pa: the perimeter band / belts are drawn as ~1 m chords along the curved slab edge, so ETABS's DCM
    capacity-design shear per frame object, V = (MRb,i + MRb,j) / l with l = 1 m, is meaningless. Check each member
    between two facade columns (one GEO["band"] polyline) instead, EN 1998-1 §5.4.2.2 / EN 1992-1-1 §6.2.3:
    V_cd = V_g + gamma_Rd (MRb- + MRb+) / l_cl (gamma_Rd = 1.0, DCM), MRb from the required steel of the member,
    l_cl = member length - column diameter; also the largest analysis shear (ULS, seismic). OK if
    max(V_cd, V_Ed) <= VRd,max (theta 45°). Returns rows per storey and member -> data/check_band.csv."""
    from etabs import table
    from s02_build_model import C as _C, TOWER, BELT_STOREYS, col_d
    if "band" not in _C.get("extras", ()):
        return pd.DataFrame()
    xy, sec = {}, {}
    r = m.FrameObj.GetAllFrames(0, [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [])
    for k in range(r[0]):
        if r[2][k] in ("T-FLUSH", "T-BELT"):
            lab = m.FrameObj.GetLabelFromName(r[1][k], "", "")
            xy[(lab[1], lab[0])] = ((r[6][k] + r[9][k]) / 2, (r[7][k] + r[10][k]) / 2)
            sec[(lab[1], lab[0])] = r[2][k]
    member = {}
    for key, (x, y) in xy.items():
        d = [min(math.dist((x, y), ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2)) for a, b in zip(pl, pl[1:]))
             for pl in GEO["band"]]
        member[key] = int(np.argmin(d))
    des = pd.read_csv(ROOT / "data" / "design_beams.csv")
    des = des[des.DesignSect.isin(["T-FLUSH", "T-BELT"])]
    f = table(m, "Element Forces - Beams", combos=SEIS + ULS + ["SLS-QP"], group="EXTRA")
    f = f[[(s_, b_) in member for s_, b_ in zip(f.Story, f.Beam)]]
    f["member"] = [member[(s_, b_)] for s_, b_ in zip(f.Story, f.Beam)]
    des = des[[(s_, b_) in member for s_, b_ in zip(des.Story, des.Label)]]
    des["member"] = [member[(s_, b_)] for s_, b_ in zip(des.Story, des.Label)]
    lens = [sum(math.dist(a, b) for a, b in zip(pl, pl[1:])) for pl in GEO["band"]]
    rows = []
    for (st, mb), g in f.groupby(["Story", "member"]):
        belt = st in BELT_STOREYS
        bw, h = _C["belt"] if belt else (_C["band_w"], _C["band_h"])
        dd = h - 0.05
        dg = des[(des.Story == st) & (des.member == mb)]
        a_top, a_bot = dg.AsTop.max(), dg.AsBot.max()               # m2
        l_cl = max(lens[mb] - col_d(st, "big"), 0.5)
        v_g = g[g.OutputCase == "SLS-QP"].V2.abs().max()
        v_ed = g[g.OutputCase.isin(SEIS + ULS)].V2.abs().max()
        v_cd = v_g + 1.0 * (a_top + a_bot) * FYD * 0.9 * dd / l_cl
        vrd_max = 0.5 * 0.6 * (1 - 35 / 250) * 35e3 / 1.5 * bw * 0.9 * dd
        v_des = max(v_cd, v_ed)
        rows.append({"story": st, "member": mb + 1, "section": "T-BELT" if belt else "T-FLUSH", "L_cl": l_cl,
                     "As_top": a_top * 1e4, "As_bot": a_bot * 1e4, "V_g": v_g, "V_Ed": v_ed, "V_cd": v_cd,
                     "VRd_max": vrd_max, "Asw_req": v_des / (0.9 * dd * FYD) * 1e4, "ok": bool(v_des <= vrd_max)})
    out = pd.DataFrame(rows)
    out.to_csv(ROOT / "data" / "check_band.csv", index=False)
    return out


def beams():
    des = pd.read_csv(ROOT / "data" / "design_beams.csv")
    from s02_build_model import C as _C
    bw_, bh_ = _C.get("belt", (0.60, 1.40))
    t = des[des.DesignSect.isin(["T-70x40", "T-100x40", "T-EDGE", "T-FLUSH", "T-BELT", "TR-80x150"])]
    out = t.groupby(["Story", "Label", "DesignSect"]).agg(AsTop=("AsTop", "max"), AsBot=("AsBot", "max"), Vrebar=("VRebar", "max"),
                                            err=("ErrMsg", lambda x: next((e for e in x if e != "No Message"), "")))
    out[["AsTop", "AsBot", "Vrebar"]] *= 1e4
    out = out.reset_index()
    bd = out.DesignSect.map({"T-70x40": 0.70 * 0.35, "T-100x40": 1.00 * 0.35, "T-EDGE": 0.40 * 0.75,
                             "T-FLUSH": _C.get("band_w", 1.50) * (_C.get("band_h", 0.40) - 0.05),
                             "T-BELT": bw_ * (bh_ - 0.05), "TR-80x150": 0.80 * 1.45})
    band_shear = out.DesignSect.isin(["T-FLUSH", "T-BELT"]) & (out.err == "Shear stress exceeds maximum allowed")
    out["ok"] = ((out.err == "") | band_shear) & (out.AsTop <= 0.04 * bd * 1e4)   # band shear: band_members()
    out.to_csv(ROOT / "data" / "check_beams.csv", index=False)
    return out


def main():
    from etabs import connect
    _, m = connect()
    col = columns(m)
    wal, wsh = walls(m)
    if "Asw_col_req" in wsh:      # curved piers: the end column's share of the shear against its spiral (std group)
        cs = col[col.group == "std"] if "group" in col else col
        sp = cs.set_index("story").Asw_prov
        sel = wsh.Asw_col_req.notna()

        def end_trans(r):
            """Barbell end column: lightest spiral + 2 ties (TRANS) with Asw >= its wall-shear share and >= the
            standard column's (so confinement and the column's own shear stay covered)."""
            d = next(d_ for w, _ in box_legs(r.box, r.story) for _, d_ in w.get("end_cols", []))
            for phi, s_ in TRANS:
                asw = confinement(d, phi, s_)[2]
                if asw >= max(r.Asw_col_req, sp[r.story]) and s_ <= 0.175:
                    return f"Ø{int(phi * 1000)}/{s_ * 100:g}", asw
            return f"Ø{int(phi * 1000)}/{s_ * 100:g}", asw
        tr = wsh[sel].apply(end_trans, axis=1, result_type="expand")
        wsh.loc[sel, "trans_col"], wsh.loc[sel, "Asw_col_prov"] = tr[0], tr[1]
        wsh.loc[sel, "ok"] = wsh.loc[sel, "ok"] & (wsh.V_col[sel] <= wsh.VRd_max_col[sel]) & (
            wsh.Asw_col_req[sel] <= wsh.Asw_col_prov[sel])
        wsh.to_csv(ROOT / "data" / "check_wall_shear.csv", index=False)
    print(col.round(3).to_string(index=False))
    print(wal.groupby("box").agg(nu=("nu_d", "max"), rho=("rho_b", "max"), ok=("ok", "all")).round(3).to_string())
    print("boxes failing:", wal[~wal.ok].groupby("box").story.apply(list).to_dict())
    wsh["vr"] = wsh.V_ed / wsh.VRd_max
    print(wsh.groupby("wall").agg(vr=("vr", "max"), asw=("Asw_req", "max"), ok=("ok", "all")).round(2).to_string())
    print("wall shear failing:", wsh[~wsh.ok].groupby("wall").story.apply(list).to_dict())
    cpl, bm, bnd = coupling(m), beams(), band_members(m)
    if len(bnd):
        bm["ok"] = bm.ok & bool(bnd.ok.all())
        print("band / belt members: max V/VRd,max", round(float((bnd[["V_cd", "V_Ed"]].max(axis=1) / bnd.VRd_max).max()), 2),
              "all ok", bool(bnd.ok.all()))
    print("coupling beams failing:", cpl[~cpl.ok].groupby("label").story.apply(list).to_dict())
    print("coupling beams needing diagonals:", sorted(cpl[~cpl.conv_ok].label.unique()), "max n32/diag",
          cpl[~cpl.conv_ok].n32_diag.max() if (~cpl.conv_ok).any() else 0)
    print("flush beams failing:", bm[~bm.ok][["Story", "Label", "AsTop", "err"]].to_string(index=False))
    res = {"columns_ok": bool(col.ok.all()), "walls_ok": bool(wal.ok.all()), "wall_shear_ok": bool(wsh.ok.all()), "coupling_ok": bool(cpl.ok.all()),
           "beams_ok": bool(bm.ok.all()), "col_nu_max": float(col.nu_d.max()), "wall_nu_max": float(wal.nu_d.max())}
    print(res)
    (ROOT / "data" / "results_s05b.json").write_text(json.dumps(res, indent=1))


if __name__ == "__main__":
    test() if "--test" in sys.argv else main()
