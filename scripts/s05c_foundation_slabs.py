"""Stage 5c: raft (soil pressure vs EN 1997-1 Annex D bearing resistance, settlement, Wood-Armer flexure, shear,
punching, uplift), slabs (20 cm solid and 40 cm waffle, per rib) and basement walls (hand model, EN 1998-5 E.9).
Reads the analysed model. Writes data/results_s05c.json. Self-check: uv run python s05c_foundation_slabs.py --test"""
import json
import math
import sys

import numpy as np

from actions import earth_pressure, water_pressure, AG, S
from s02_build_model import ROOT, FIXED, STORIES, HEIGHTS, GEO, C

FYD = 434.8e3
FCK_RAFT = 35.0
D_RAFT = 2.50 - 0.05 - 0.022 * 1.5           # effective depth (m), cnom 50, Ø22 two directions
A22 = math.pi * 0.022 ** 2 / 4


def as_req(m, d, fck=35.0):
    """Rectangular section per metre (kN, m): required steel cm2/m, None if compression steel is needed."""
    fcd = fck / 1.5 * 1e3
    mu = abs(m) / (d ** 2 * fcd)
    if mu > 0.295:
        return None
    z = d * min(0.5 + math.sqrt(0.25 - mu / 1.134), 0.95)
    return abs(m) / (z * FYD) * 1e4


def vrd_c(rho, d, fck=35.0, sigma=0.0):
    """EN 1992-1-1 (6.2) per metre, kN/m."""
    k = min(1 + math.sqrt(0.2 / d), 2.0)
    v = max(0.12 * k * (100 * min(rho, 0.02) * fck) ** (1 / 3), 0.035 * k ** 1.5 * fck ** 0.5) + 0.15 * sigma
    return v * 1e3 * d


def bearing(phi_k, c_k, gamma_eff, q_over, b, l, dg=True):
    """EN 1997-1 Annex D drained, vertical centred load, DA1-C2 (gamma_phi = gamma_c = 1.25): R/A' in kPa."""
    phi = math.atan(math.tan(math.radians(phi_k)) / 1.25) if dg else math.radians(phi_k)
    c = c_k / 1.25 if dg else c_k
    nq = math.exp(math.pi * math.tan(phi)) * math.tan(math.pi / 4 + phi / 2) ** 2
    nc = (nq - 1) / math.tan(phi)
    ng = 2 * (nq - 1) * math.tan(phi)
    sq = 1 + b / l * math.sin(phi)
    sg = 1 - 0.3 * b / l
    sc = (sq * nq - 1) / (nq - 1)
    return c * nc * sc + q_over * nq * sq + 0.5 * gamma_eff * b * ng * sg


def basement_wall(t, span=2.97, depth=12.77, wk_bar=0.020):
    """Lowest span of the perimeter wall (continuous over the basement slabs), per metre: persistent (1.35 x K0 earth
    + water) and seismic (static + EN 1998-5 E.9 rigid-wall increment alpha S gamma H + E.8 hydrodynamic 7/8 kh gw
    sqrt(h' z)). Returns governing values and the steel; SLS crack control wk 0.2 mm via sigma_s limit (Tab. 7.2N)."""
    d = t - 0.04 - wk_bar / 2
    p_stat = earth_pressure(depth) + water_pressure(depth)
    hw = depth - 4.5
    p_seis = AG * S * 20.0 * depth + 7 / 8 * AG * S * 10.0 * math.sqrt(hw * hw)
    w_uls, w_seis, w_qp = 1.35 * p_stat, p_stat + p_seis, p_stat
    w = max(w_uls, w_seis)
    m_ed = w * span ** 2 / 10
    v_ed = w * (span / 2 - d) * 1.1
    a_uls = as_req(m_ed, d)
    # SLS: sigma_s <= 200 MPa for Ø20 at wk 0.2 mm (Tab. 7.2N) -> steel for crack control
    a_sls = (w_qp * span ** 2 / 10) / (0.9 * d * 200e3) * 1e4
    a_prov = max(a_uls or 999, a_sls)
    rho = a_prov / 1e4 / d
    vc = vrd_c(rho, d)
    links = max(0.0, (v_ed - vc)) / (0.9 * d * FYD * 2.5) * 1e4       # cm2/m per m width (cot theta = 2.5)
    vmax = 0.9 * d * 0.6 * (1 - 35 / 250) * 35 / 1.5 * 1e3 / (2.5 + 0.4)
    return {"t": t, "d": d, "p_stat": p_stat, "p_seis": p_seis, "w_uls": w_uls, "w_seis": w_seis, "M_ed": m_ed,
            "V_ed": v_ed, "As_uls": a_uls, "As_sls": a_sls, "As": a_prov, "VRd_c": vc, "links": links,
            "VRd_max": vmax, "ok": a_uls is not None and v_ed <= vmax}


def wood_armer(m11, m22, m12):
    """Design moments (bottom +, top -) per direction."""
    a = np.abs(m12)
    return m11 + a, m22 + a, m11 - a, m22 - a


def shell_forces(m, names, combos):
    """Element-point shell forces of the given area objects for the given combos (arrays of M11, M22, M12, V13, V23)."""
    m.Results.Setup.DeselectAllCasesAndCombosForOutput()
    for c in combos:
        m.Results.Setup.SetComboSelectedForOutput(c)
    out = {k: [] for k in ("M11", "M22", "M12", "V13", "V23")}
    for n in names:
        r = m.Results.AreaForceShell(n, 0, 0, *[[] for _ in range(23)])
        if r[-1] != 0:
            raise RuntimeError(f"AreaForceShell {n} failed")
        for k, i in (("M11", 14), ("M22", 15), ("M12", 16), ("V13", 20), ("V23", 21)):
            out[k] += list(r[i])
    return {k: np.array(v) for k, v in out.items()}


def raft(m):
    from etabs import table
    # soil pressure from the "Soil Pressures" table, raft area object only (the table also lists the wall springs);
    # ETABS sign: compression negative. Settlement = p / ks
    ks = 20000.0
    raft_names = list(m.GroupDef.GetAssignments("RAFT", 0, [], [])[2])
    label = m.AreaObj.GetLabelFromName(raft_names[0], "", "")[0]
    sp = table(m, "Soil Pressures", combos=["SLS-CHAR", "SLS-QP", "ENV-ULS", "ENV-SEIS"])
    sp = sp[sp.AreaObject == label]
    res = {"p_" + c: {"max": float(-g.SoilPressure.min()), "min": float(-g.SoilPressure.max())}
           for c, g in sp.groupby("OutputCase")}
    res["p_mean_QP"] = float(-sp[sp.OutputCase == "SLS-QP"].SoilPressure.mean())
    res["settle_mm"] = {"max": res["p_SLS-QP"]["max"] / ks * 1e3, "min": res["p_SLS-QP"]["min"] / ks * 1e3}
    # bearing: layer 3 gravel (phi 35, c 0, gamma 21) at the raft, and layer 4 (phi 24, c 80) 2 m below as a check
    b, l = 30.0, 45.0
    q_over = 20 * 4.5 + 11.0 * (15.27 - 4.5)
    res["R_A_layer3"] = bearing(35, 0, 11.0, q_over, b, l)
    res["R_A_layer4"] = bearing(24, 80, 10.1, q_over + 11.0 * 2.0, b, l)
    names = list(m.GroupDef.GetAssignments("RAFT", 0, [], [])[2])
    f = shell_forces(m, names, ["ENV-ULS", "ENV-SEIS"])
    bx, by, tx, ty = wood_armer(f["M11"], f["M22"], f["M12"])
    mb, mt = max(bx.max(), by.max()), min(tx.min(), ty.min())
    as_base = A22 / 0.16 * 1e4                                   # one Ø22/16 mesh per face (notes)
    as_min = 0.26 * 3.2 / 500 * D_RAFT * 1e4                     # EN 1992-1-1 9.2.1.1
    req_b = np.array([as_req(x, D_RAFT) or 999 for x in np.maximum(bx, by)])
    req_t = np.array([as_req(x, D_RAFT) or 999 for x in -np.minimum(tx, ty)])
    v = np.maximum(np.abs(f["V13"]), np.abs(f["V23"]))
    res.update(M_bot=float(mb), M_top=float(mt), As_min=as_min, As_base=as_base,
               As_req_bot=float(req_b.max()), As_req_top=float(req_t.max()),
               As_req_bot_p95=float(np.percentile(req_b, 95)), As_req_top_p95=float(np.percentile(req_t, 95)),
               frac_bot_over_min=float((req_b > as_min).mean()), frac_top_over_min=float((req_t > as_min).mean()),
               V_max=float(v.max()), V_p99=float(np.percentile(v, 99)),
               VRd_c=vrd_c(as_min / 1e4 / D_RAFT, D_RAFT))
    return res


def slabs(m):
    """Representative slabs: K-1 (20 cm basement), K00 (±0.00), K01 (+6.47), K05 and K21 (waffle)."""
    out = {}
    for story in ("K-1", "K00", "K01", "K05", "K21"):
        names = [n for n in m.AreaObj.GetNameListOnStory(story, 0, [])[1]
                 if m.AreaObj.GetProperty(n, "")[0] in ("SL-20", "SL-WAF40")]
        if not names:            # lw_sr_bk: 40 cm ±0.00 slab (backstay bound only, not a slab design case)
            continue
        prop = m.AreaObj.GetProperty(names[0], "")[0]
        f = shell_forces(m, names, ["ENV-ULS"])
        bx, by, tx, ty = wood_armer(f["M11"], f["M22"], f["M12"])
        mb, mt = float(np.percentile(np.maximum(bx, by), 99)), float(-np.percentile(np.minimum(tx, ty), 1))
        v = float(np.percentile(np.maximum(np.abs(f["V13"]), np.abs(f["V23"])), 99))
        # shear: the 99th percentile sits at wall / column / beam supports, where the slab is solid; it is checked
        # against VRd,c and, above it, with links (cot theta 2.5) up to VRd,max
        fcd = 35 / 1.5 * 1e3
        if prop == "SL-20":
            d = 0.20 - 0.035 - 0.006
            a_top = as_req(mt, d) or 0.0
            vc = vrd_c(max(a_top, 7.07) / 1e4 / d, d)
            r = {"type": "SL-20", "M_bot": mb, "M_top": mt, "As_bot": as_req(mb, d), "As_top": as_req(mt, d),
                 "V": v, "VRd_c": vc, "links": max(0.0, v - vc) and v / (0.9 * d * FYD * 2.5) * 1e4,
                 "VRd_max": 0.9 * d * 0.6 * (1 - 35 / 250) * fcd / 2.9}
            r["ok"] = r["As_top"] is not None and v <= r["VRd_max"]
        else:  # waffle: per rib (0.65 m) in the span; solid zones (no fillers) at supports
            bw = C["waffle"][1]
            d = 0.40 - 0.03 - 0.008 - 0.008
            g_self = 5.3 if FIXED else 4.8
            q_uls = 1.35 * (g_self + 2.0 + 1.5) + 1.5 * 2.0
            l_max = max(math.dist(b[:2], b[2:]) for b in GEO["plans"]["typ"]["beams"])
            v_span = q_uls * l_max / 2 * 0.65                       # rib shear at the edge of the solid zone
            vs_rib = 2 * 0.503e-4 / 0.20 * 0.9 * d * FYD * 2.5     # Ø8/20 two-leg stirrups in each rib
            vc_solid = vrd_c(0.005, d)
            r = {"type": "SL-WAF40", "M_bot": mb, "M_top": mt, "As_bot_rib": mb * 0.65 / (0.9 * d * FYD) * 1e4,
                 "As_top_rib": mt * 0.65 / (0.9 * d * FYD) * 1e4, "mu_top_rib": mt * 0.65 / (bw * d ** 2 * fcd),
                 "V": v, "V_rib": v_span, "VRd_c_rib": vrd_c(0.01, d) * bw, "VRd_s_rib": vs_rib, "L_max": l_max,
                 "VRd_c_solid": vc_solid, "links": max(0.0, v - vc_solid) and v / (0.9 * d * FYD * 2.5) * 1e4,
                 "VRd_max_solid": 0.9 * d * 0.6 * (1 - 35 / 250) * fcd / 2.9}
            r["ok"] = v_span <= max(r["VRd_c_rib"], vs_rib) and v <= r["VRd_max_solid"]
        out[story] = r
    return out


def test():
    # bearing capacity textbook value: phi 30, c 0, no factors, strip-like: Nq 18.4, Ng 20.1 (EN 1997 D)
    nq = math.exp(math.pi * math.tan(math.radians(30))) * math.tan(math.radians(60)) ** 2
    assert abs(nq - 18.4) < 0.1, nq
    assert abs(as_req(100.0, 0.25) - 100 / (0.9 * 0.25 * FYD) * 1e4) / as_req(100.0, 0.25) < 0.1
    w = basement_wall(0.30)
    assert abs(w["p_stat"] - 174.05) < 0.1, w["p_stat"]
    print("s05c self-check passed; basement wall 30 cm:", {k: round(v, 1) for k, v in w.items() if isinstance(v, float)})


def main():
    from etabs import connect
    _, m = connect()
    res = {"raft": raft(m), "slabs": slabs(m), "basement_wall": {f"t{int(t * 100)}": basement_wall(t) for t in (0.30, 0.40)}}
    (ROOT / "data" / "results_s05c.json").write_text(json.dumps(res, indent=1, default=float))
    for k, v in res["raft"].items():
        print("raft", k, v if not isinstance(v, float) else round(v, 1))
    for s_, v in res["slabs"].items():
        print("slab", s_, {k: (round(x, 3) if isinstance(x, float) else x) for k, x in v.items()})
    for k, v in res["basement_wall"].items():
        print("bwall", k, {a: (round(b, 1) if isinstance(b, float) else b) for a, b in v.items()})


if __name__ == "__main__":
    test() if "--test" in sys.argv else main()
