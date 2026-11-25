"""Stage 5f: ductile-wall detailing of a variant (EN 1998-1 DCM), pure Python on data/<v>/check_walls.csv and
check_columns.csv (s05b):
- web thickness bwo >= max(0.15, hs/20), hs = clear storey height (§5.4.1.2.3(1)), every wall, every storey;
- boundary elements in the critical region (K00 ... top of hcr): curvature ductility by the general method of
  §5.4.3.4.2(6)b - fibre section, unconfined concrete spalls at 3.5 per mil, confined concrete per EN 1992-1-1
  §3.1.9 with sigma_2 = 0.5 alpha omega_wd fck (so that eps_cu2,c = 0.0035 + 0.1 alpha omega_wd, EC8 (5.4)),
  steel elastic-plastic; phi_y = first yield x M_u / M_y' (bilinear); required mu_phi = 2 q0 - 1 (§5.2.3.4(3),
  B500C so no x1.5). For each pier, storey and direction: least confined length lc from each compression edge
  and the hoops (omega_wd >= 0.08, s <= min(b0/2, 175 mm, 8 dbL), legs <= 200 mm apart, §5.4.3.4.2(4),(9));
- thickness of the confined parts: bw >= 0.20, >= hs/15 (lc <= max(2 bw, 0.2 lw)) or hs/10 (§5.4.3.4.2(10)).
Barbell lobe walls: the end columns are confined by their own spiral (check_columns); lc beyond them runs into
the web. Writes data/<v>/check_boundary.csv. Usage: uv run python s05f_boundary.py lw_sr     self-check: --test"""
import importlib
import json
import math
import os
import re
import sys

import numpy as np
import pandas as pd

FYD, ES, EPS_UD = 500e3 / 1.15, 200e6, 0.0675        # B500C, eps_ud = 0.9 eps_uk
COVER = 0.035
HOOPS = [(p, s) for p in (0.010, 0.012, 0.014, 0.016) for s in (0.150, 0.125, 0.100, 0.075)]


def law(fck, sigma2=0.0):
    """Design parabola-rectangle (fcd kPa, eps_c2, eps_cu2, n); confined per EN 1992-1-1 (3.24)-(3.27)."""
    if fck <= 50:
        fcd, ec2, ecu, n = fck / 1.5 * 1e3, 0.002, 0.0035, 2.0
    else:
        fcd, ec2, ecu, n = (fck / 1.5 * 1e3, 0.002 + 0.000085 * (fck - 50) ** 0.53,
                            0.0026 + 0.035 * ((90 - fck) / 100) ** 4, 1.4 + 23.4 * ((90 - fck) / 100) ** 4)
    if sigma2 <= 0:
        return fcd, ec2, ecu, n
    r = 1 + 5 * sigma2 / fck if sigma2 <= 0.05 * fck else 1.125 + 2.5 * sigma2 / fck
    return fcd * r, ec2 * r ** 2, ecu + 0.2 * sigma2 / fck, n


def rect_hoops(b0, h0, phi, s):
    """omega_wd (as a volume ratio x fyd/fcd later) and alpha for rectangular hoops + cross-ties, legs <= 0.20 m."""
    nb, nh = max(math.ceil(b0 / 0.20), 1), max(math.ceil(h0 / 0.20), 1)
    a = math.pi * phi ** 2 / 4
    rho = a * ((nb + 1) * h0 + (nh + 1) * b0) / (b0 * h0 * s)
    alpha_n = 1 - (2 * nb * (b0 / nb) ** 2 + 2 * nh * (h0 / nh) ** 2) / (6 * b0 * h0)
    alpha_s = (1 - s / (2 * b0)) * (1 - s / (2 * h0))
    return rho, alpha_n * alpha_s


def spiral(d, phi, s):
    """Spiral + 2 internal ties (as s05b.confinement): volume ratio and alpha (EC8 5.17b)."""
    a1 = math.pi * phi ** 2 / 4
    d0 = d - 2 * COVER - phi
    rho = (math.pi * d0 * a1 + 2 * d0 * a1) / (s * math.pi * d0 ** 2 / 4)
    return rho, 1 - s / (2 * d0), d0


def fibres(legs, cols, conf):
    """Concrete fibres: arrays x, y, A, fck, sigma2 (confined core if > 0 or -1 = core that may be confined),
    cover flag. legs: [(p1, p2, t, fck)], cols: [(centre, d, fck, sigma2)]. Leg core fibres get sigma2 = conf
    (decided later by position); cover (outer 0.04 m each face) is unconfined."""
    xs, ys, ar, fk, cv, kind, leg = [], [], [], [], [], [], []
    for li, (p1, p2, t, fck) in enumerate(legs):
        ln = math.dist(p1, p2)
        u = (np.subtract(p2, p1)) / ln
        nrm = np.array([-u[1], u[0]])
        nl = max(int(ln / 0.05), 2)
        core = t - 2 * 0.04
        layers = [(-t / 2 + 0.02, 0.04, 1)] + [(-core / 2 + (j + 0.5) * core / 4, core / 4, 0) for j in range(4)] \
            + [(t / 2 - 0.02, 0.04, 1)]
        for i in range(nl):
            s_ = (i + 0.5) * ln / nl
            for o, w, is_cov in layers:
                x, y = np.add(p1, u * s_ + nrm * o)
                xs.append(x), ys.append(y), ar.append(w * ln / nl), fk.append(fck), cv.append(is_cov), kind.append(0), leg.append(li)
    for c, d, fck, _ in cols:
        r = d / 2
        rc = r - 0.05
        for k, (r0, r1) in enumerate([(rc * i / 4, rc * (i + 1) / 4) for i in range(4)] + [(rc, r)]):
            for j in range(24):
                th = (j + 0.5) * 2 * math.pi / 24
                rm = (r0 + r1) / 2
                xs.append(c[0] + rm * math.cos(th)), ys.append(c[1] + rm * math.sin(th))
                ar.append((r1 ** 2 - r0 ** 2) * math.pi / 24), fk.append(fck), cv.append(int(k == 4)), kind.append(1), leg.append(-1)
    return {k: np.array(v, float) for k, v in
            dict(x=xs, y=ys, a=ar, fck=fk, cover=cv, col=kind, leg=leg).items()}


def stress(eps, fcd, ec2, ecu, n):
    s = np.where(eps >= ec2, fcd, fcd * (1 - (1 - np.clip(eps, 0, None) / ec2) ** n))
    return np.where((eps > 0) & (eps <= ecu), s, 0.0)


def mu_phi(f, bars, u, n_ed, lc, sig_web, sig_col):
    """Curvature ductility in direction u (compression on +u) at axial force n_ed (kN, compression +), with leg
    core fibres confined (sigma_2 = sig_web) within lc of either edge and column cores confined by sig_col.
    Returns (mu_phi, phi_u, phi_y, M_u)."""
    p = f["x"] * u[0] + f["y"] * u[1]
    pb = bars[:, 0] * u[0] + bars[:, 1] * u[1]
    edge, low = p.max(), p.min()
    pc = (f["a"] * p).sum() / f["a"].sum()            # moments about the gross centroid
    conf = (f["cover"] == 0) & (((f["col"] == 0) & ((edge - p <= lc) | (p - low <= lc))) | (f["col"] == 1))
    groups = []                     # (positions, areas, law, crushing counts as failure)
    for fck in np.unique(f["fck"]):
        base = f["fck"] == fck
        for sel, lw_, crit in (
                (base & ~conf & (f["cover"] == 1), law(fck), False),         # cover: spalls, no failure
                (base & ~conf & (f["cover"] == 0), law(fck), True),          # unconfined core: lc too short
                (base & conf & (f["col"] == 0), law(fck, sig_web), True),
                (base & conf & (f["col"] == 1), law(fck, sig_col), True)):
            if sel.any():
                groups.append((p[sel], f["a"][sel], lw_, crit))

    def forces(phi, c):
        top = edge - c
        nc = mc = 0.0
        fail = False
        for pp, aa, lw_, crit in groups:
            e = phi * (pp - top)
            s = stress(e, *lw_) * aa
            nc += s.sum()
            mc += (s * (pp - pc)).sum()
            if crit and e.max() > lw_[2]:
                fail = True
        es = phi * (pb - top)
        fs = np.clip(es * ES, -FYD, FYD) * bars[:, 2]
        return nc + fs.sum(), mc + (fs * (pb - pc)).sum(), fail or es.min() < -EPS_UD, es.min()

    def solve(phi):
        # N(c) rises to a peak (beyond it the spalled fibres drop out): bracket below the peak
        cs = np.geomspace(1e-3, 3 * (edge - low) + 0.002 / phi, 40)
        ns = [forces(phi, c)[0] for c in cs]
        k = int(np.argmax(ns))
        lo, hi = 1e-4, cs[k]
        if ns[k] < n_ed or forces(phi, lo)[0] > n_ed:
            return None
        for _ in range(40):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if forces(phi, mid)[0] < n_ed else (lo, mid)
        return forces(phi, (lo + hi) / 2)

    h = edge - low
    my = phy = last = None
    prev = None
    phis = list(np.geomspace(1e-5 / h, 1.0 / h, 70))
    bad = None
    for phi in phis:
        r = solve(phi)
        if r is None or r[2]:
            bad = phi
            break
        if phy is None and r[3] <= -FYD / ES:
            if prev is None:
                phy, my = phi, r[1]
            else:                       # interpolate first yield between the two steps
                k = (-FYD / ES - prev[2]) / (r[3] - prev[2])
                phy, my = prev[0] + k * (phi - prev[0]), prev[1] + k * (r[1] - prev[1])
        prev = (phi, r[1], r[3])
        last = (phi, r[1])
    if last is None or phy is None:
        return 0.0, 0.0, 0.0, 0.0
    if bad is not None:                 # refine the ultimate curvature between the last good and first bad step
        lo, hi = last[0], bad
        for _ in range(8):
            mid = (lo + hi) / 2
            r = solve(mid)
            if r is None or r[2]:
                hi = mid
            else:
                lo, last = mid, (mid, r[1])
    phi_u, m_u = last
    phi_y = phy * m_u / my
    return phi_u / phi_y, phi_u, phi_y, m_u


def parse_bar(s):
    m = re.search(r"(\d+)/([\d.]+)", str(s))
    return float(m.group(1)) / 1000, float(m.group(2)) / 100


def run(v):
    os.environ["VARIANT"] = v
    import s02_build_model as s02
    s02 = importlib.reload(s02)
    import s05b_members as s5
    s5 = importlib.reload(s5)
    root = s02.ROOT
    d = root / "data" / v
    cw = pd.read_csv(d / "check_walls.csv", encoding="utf-8")
    cc = pd.read_csv(d / "check_columns.csv", encoding="utf-8")
    cc = (cc[cc.group == "std"] if "group" in cc else cc).set_index("story")   # wall end columns are "std"
    curved = getattr(s02, "CURVED_PIERS", {})
    q0 = json.loads((d / "results_s04.json").read_text())["q0"]
    mu_req = 2 * q0 - 1
    H = dict(zip(s02.STORIES, s02.HEIGHTS))
    slab = lambda st: 0.40 if s02.PLAN.get(st, "typ") == "typ" else 0.20
    hs = {st: H[st] - slab(st) for st in s02.STORIES}       # clear height (slab at the storey top)
    rows, web_rows = [], []
    # web thickness, every wall leg, every storey
    for st in s02.STORIES:
        for w in s02.GEO["core_walls"]:
            t = s02.wall_t(st, w["t"])
            web_rows.append({"wall": w["id"], "story": st, "t": t, "need": max(0.15, hs[st] / 20)})
        for p in list(s02.LOBE_PIERS) + list(curved):
            web_rows.append({"wall": p, "story": st, "t": s02.lobe_t(st), "need": max(0.15, hs[st] / 20)})
    web = pd.DataFrame(web_rows)
    web["ok"] = web.t >= web.need - 1e-6
    for box, g in cw.groupby("box"):
        hcr = float(g.hcr.iloc[0])
        # K00 (one storey below the base) and K01; K02/K03 inside hcr have the K01 section with less axial force
        crit = ["K00", "K01"]
        for st in crit:
            r = g[g.story == st].iloc[0]
            legs0 = s5.box_legs(box, st)
            fck_w = s02.lobe_fck(st) if (box in s02.LOBE_PIERS or box in curved) else s02.wall_fck(st)
            web_v = parse_bar(r.web_v)
            _, bars = s5.box_section(legs0, float(r.rho_b), web_v)
            legs = [(w["p1"], w["p2"], t, fck_w) for w, t in legs0]
            cols = []
            sig_col = 0.0
            if box in s02.LOBE_PIERS:
                pa, pb, dcol = legs0[0][0]["barbell"]
                phi_c, s_c = parse_bar(cc.loc[st, "trans"])
                rho_c, al_c, _ = spiral(dcol, phi_c, s_c)
                fck_c = s02.col_fck(st)
                om_c = rho_c * FYD / (fck_c / 1.5 * 1e3)
                sig_col = 0.5 * al_c * om_c * fck_c
                cols = [(pa, dcol, fck_c, sig_col), (pb, dcol, fck_c, sig_col)]
            ends_col = {}
            if box in curved:                       # curved pier: end columns (if any) are spiral-confined
                ec = legs0[0][0]["end_cols"]
                if ec:
                    phi_c, s_c = parse_bar(cc.loc[st, "trans"])
                    dcol = ec[0][1]
                    rho_c, al_c, _ = spiral(dcol, phi_c, s_c)
                    fck_c = s02.col_fck(st)
                    sig_col = 0.5 * al_c * rho_c * FYD / (fck_c / 1.5 * 1e3) * fck_c
                    cols = [(c_, d_, fck_c, sig_col) for c_, d_ in ec]
                    ends_col = {tuple(np.round(c_, 3)): d_ for c_, d_ in ec}
            f = fibres(legs, cols, 0.0)
            dirs = []
            if box in curved:                       # bending along the chord of the arm, both signs
                pe = [np.array(q) for q in curved[box]["pts"]]
                u = (pe[-1] - pe[0]) / np.linalg.norm(pe[-1] - pe[0])
                dirs = [("chord +", u), ("chord -", -u)]
            elif box in s02.LOBE_PIERS:
                u = np.subtract(legs0[0][0]["p2"], legs0[0][0]["p1"])
                u = u / np.linalg.norm(u)
                dirs = [("in-plane +", u), ("in-plane -", -u)]
            else:
                dirs = [("+X", np.array([1.0, 0])), ("-X", np.array([-1.0, 0])),
                        ("+Y", np.array([0, 1.0])), ("-Y", np.array([0, -1.0]))]
            n_ed = float(r.N_max)
            for name, u in dirs:
                p = f["x"] * u[0] + f["y"] * u[1]
                lw = p.max() - p.min()
                col_depth = cols[0][1] if cols else 0.0
                if box in curved:                   # only the compressed end decides: column there or free end
                    pe = [np.array(q) for q in curved[box]["pts"]]
                    tip = pe[0] if np.dot(pe[0], u) > np.dot(pe[-1], u) else pe[-1]
                    col_depth = ends_col.get(tuple(np.round(tip, 3)), 0.0)
                    cols_here = col_depth > 0
                else:
                    cols_here = bool(cols)
                best = None
                pmax, pmin = p.max(), p.min()
                if lw < 3 * max(t for _, t in legs0):     # out-of-plane of a single wall: not a ductile direction
                    continue
                for lc in np.arange(col_depth, lw + 0.01, 0.05):   # 5 cm steps (pa: lc just under max(2bw, 0.2lw)); short walls may need confining all along
                    band_ = (f["col"] == 0) & ((pmax - p <= lc) | (p - pmin <= lc))   # legs reaching into the zones
                    ts = [legs0[int(i)][1] for i in np.unique(f["leg"][band_])]
                    t_min = min(ts) if ts else min(t for _, t in legs0)
                    b0 = t_min - 2 * COVER - 0.012
                    s_max = min(b0 / 2, 0.175, 8 * 0.025)
                    h0 = max(lc - col_depth, 0.25)
                    opts = []
                    for phi_h, s_h in HOOPS:
                        if s_h <= s_max + 1e-9:
                            rho_h, al = rect_hoops(b0, h0, phi_h, s_h)
                            om = rho_h * FYD / (fck_w / 1.5 * 1e3)
                            if om >= 0.08:
                                opts.append((om * al, phi_h, s_h, om, al))
                    opts.sort()
                    test_ = lambda o: mu_phi(f, bars, u, n_ed, lc, 0.5 * o[4] * o[3] * fck_w, sig_col)[0]
                    if not opts or (mu_top := test_(opts[-1])) < mu_req:
                        continue
                    lo_i, hi_i, mu_hi = -1, len(opts) - 1, mu_top   # lightest passing hoop (monotone in alpha omega)
                    while hi_i - lo_i > 1:
                        mid = (lo_i + hi_i) // 2
                        mu_m = test_(opts[mid])
                        lo_i, hi_i, mu_hi = (lo_i, mid, mu_m) if mu_m >= mu_req else (mid, hi_i, mu_hi)
                    o = opts[hi_i]
                    best = (lc, o[1], o[2], o[3], o[4], mu_hi, t_min)
                    break
                lc_out = best[0] if best else None
                lc_web = (lc_out - col_depth) if (best and cols_here) else lc_out
                t_min = best[6] if best else min(t for _, t in legs0)
                t_conf = col_depth if (cols_here and lc_web is not None and lc_web <= 1e-6) else t_min
                need_t = None
                if lc_out is not None:
                    long_ = (lc_web or 0) > max(2 * t_min, 0.2 * lw)
                    need_t = 0.80 if (cols_here and lc_web <= 1e-6) else max(0.20, hs[st] / (10 if long_ else 15))
                rows.append({"box": box, "story": st, "dir": name, "N": n_ed, "lw": lw, "hs": hs[st],
                             "mu_req": mu_req, "mu": best[5] if best else None, "lc": lc_out,
                             "lc_web": lc_web, "hoop": f"Ø{best[1] * 1000:.0f}/{best[2] * 100:g}" if best else None,
                             "omega_wd": best[3] if best else None, "alpha": best[4] if best else None,
                             "t_conf": t_conf, "t_needed": need_t,
                             "ok": bool(best) and t_conf >= (need_t or 9) - 1e-6})
                print(rows[-1], flush=True)
    out = pd.DataFrame(rows)
    out.to_csv(d / "check_boundary.csv", index=False, encoding="utf-8")
    web.to_csv(d / "check_web_thickness.csv", index=False, encoding="utf-8")
    bad = web[~web.ok]
    print(f"{v}: boundary elements {int(out.ok.sum())}/{len(out)} ok; web thickness fails: "
          f"{bad[['wall', 'story', 't', 'need']].to_dict('records')}")
    return out, web


def test():
    # unconfined vs confined 3.0 x 0.4 m wall with 1 % end steel: confinement must raise the ductility,
    # and a confined length over the whole wall must give a ductility of several units at low axial load
    f = fibres([((0, 0), (3.0, 0), 0.4, 45)], [], 0.0)
    bars = np.array([[x, y, 0.4 * 0.45 * 0.01 / 4] for x in (0.1, 0.3, 2.7, 2.9) for y in (-0.15, 0.15)])
    u = np.array([1.0, 0])
    n = 0.10 * 3.0 * 0.4 * 30e3
    mu0 = mu_phi(f, bars, u, n, 0.0, 0.0, 0.0)[0]
    rho, al = rect_hoops(0.318, 0.75, 0.012, 0.10)
    om = rho * FYD / 30e3
    mu1 = mu_phi(f, bars, u, n, 0.75, 0.5 * al * om * 45, 0.0)[0]
    assert mu1 > mu0 > 1, (mu0, mu1)
    assert abs(mu_phi(f, bars, -u, n, 0.0, 0.0, 0.0)[0] - mu0) < 1e-6 * mu0      # symmetric section
    assert abs(law(45, 0.0)[2] - 0.0035) < 1e-12 and law(45, 2.0)[2] > 0.0035
    print(f"s05f self-check passed: mu_phi unconfined {mu0:.1f}, lc 0.75 m confined {mu1:.1f} (omega {om:.2f})")


if __name__ == "__main__":
    if sys.argv[1:] == ["--test"]:
        test()
    else:
        for variant in sys.argv[1:]:
            run(variant)
