"""Stage 4: seismic checks from the analysed model (EN 1998-1): modes, torsional flexibility, wall/column shear
share -> structural type -> q, regularity in elevation, base shear vs lateral force method, drift, theta,
overturning. Writes data/results_s04.json. Usage: uv run python s04_seismic.py <q used in the analysis>"""
import json
import sys
from pathlib import Path

import numpy as np

from etabs import connect, table
from actions import sd, TC
from s02_build_model import STORIES, ELEV, HEIGHTS, GEO

ROOT = Path(__file__).resolve().parents[1]
Q = float(sys.argv[1]) if len(sys.argv) > 1 else 3.0
AMP = float(sys.argv[2]) if len(sys.argv) > 2 else 1.0  # 1/(1-theta) already applied to Ex/Ey in the model (s03)
NU = 0.5            # EN 1998-1 §4.4.3.2(2), importance class II
ABOVE = STORIES[4:]  # K01..K21: storeys above the seismic reference level ±0.00 (rigid basement box)


def plan_recesses(outline):
    """EN 1998-1 §4.2.3.2(4): area of each recess between the floor outline and its convex envelope, as a fraction of
    the floor area. The hull vertices of a simple polygon are outline vertices in the same cyclic order, so each recess
    is the outline chain between two consecutive hull vertices, closed by the hull edge."""
    p = np.asarray(outline, float)
    n = len(p)

    def area(c):
        return 0.5 * abs(np.dot(c[:, 0], np.roll(c[:, 1], -1)) - np.dot(c[:, 1], np.roll(c[:, 0], -1)))

    def cross(o, a, b):
        return (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])

    order = sorted(range(n), key=lambda i: tuple(p[i]))
    hull = []
    for seq in (order, order[::-1]):  # Andrew's monotone chain, on vertex indices
        part = []
        for i in seq:
            while len(part) >= 2 and cross(p[part[-2]], p[part[-1]], p[i]) <= 1e-9:
                part.pop()
            part.append(i)
        hull += part[:-1]
    on_hull = sorted(set(hull))
    floor = area(p)
    return [area(p[[i % n for i in range(a, b + 1)]]) / floor
            for a, b in zip(on_hull, on_hull[1:] + [on_hull[0] + n]) if b - a > 1]


def main():
    _, m = connect()
    res = {"q_analysis": Q, "amp_in_model": AMP}

    # --- modes
    md = table(m, "Modal Participating Mass Ratios", cases=["Modal"])
    md = md[["Mode", "Period", "UX", "UY", "RZ", "SumUX", "SumUY", "SumRZ"]].head(60)
    res["modes"] = md.to_dict("records")
    first = md.head(6)
    print(first.round(3).to_string(index=False))
    # translational modes among the first 6 (the tower's): over all 60 modes the stiff basement box (~0.23 s) can carry
    # more UX than the tower mode when X sway and torsion couple (review item A13). Coupled modes: use s04b (direct r/ls).
    tx = first.loc[first["UX"].idxmax()]
    ty = first.loc[first["UY"].idxmax()]
    # fundamental torsional mode: the first mode where rotation dominates (the stiff basement box on springs
    # has short-period rotation modes with large RZ that are not the building's torsion)
    rot = md[(md.RZ >= md[["UX", "UY"]].max(axis=1)) & (md.RZ >= 0.05)]
    tt = rot.iloc[0] if len(rot) else md.loc[md["RZ"].idxmax()]
    res.update(T_x=tx.Period, T_y=ty.Period, T_tors=tt.Period, mode_x=int(tx.Mode), mode_y=int(ty.Mode), mode_t=int(tt.Mode))
    # torsional flexibility (as in the example): r/ls ~ T_translation / T_torsion; flexible if < 1
    res["rx_ls"], res["ry_ls"] = ty.Period / tt.Period, tx.Period / tt.Period
    res["torsionally_flexible"] = bool(min(res["rx_ls"], res["ry_ls"]) < 1.0)
    print(f"T_x {tx.Period:.3f} s (mode {int(tx.Mode)}), T_y {ty.Period:.3f} s (mode {int(ty.Mode)}), "
          f"T_torsion {tt.Period:.3f} s (mode {int(tt.Mode)}) -> r/ls = {res['rx_ls']:.2f} / {res['ry_ls']:.2f}")

    # --- storey shears and masses above ±0.00
    sf = table(m, "Story Forces", cases=["Ex", "Ey"])
    sf = sf[sf["Location"] == "Bottom"]
    vx = sf[sf.OutputCase == "Ex"].set_index("Story")["VX"].abs() / AMP  # design shears before P-delta amplification
    vy = sf[sf.OutputCase == "Ey"].set_index("Story")["VY"].abs() / AMP
    mass = table(m, "Mass Summary by Story").set_index("Story")["UX"]  # kN s2/m = t
    w_above = 9.80665 * mass.reindex(ABOVE).sum()
    res["W_above"] = w_above
    res["V_base"] = {"X": vx["K01"], "Y": vy["K01"]}
    res["storey_shear"] = {"X": {k: float(vx[k]) for k in ABOVE}, "Y": {k: float(vy[k]) for k in ABOVE}}
    res["storey_mass"] = {k: float(mass[k]) for k in STORIES}

    # --- wall / column share of the base shear just above ±0.00 (columns: sum of |V| is an upper bound)
    cf = table(m, "Element Forces - Columns", cases=["Ex", "Ey"])
    cf = cf[(cf.Story == "K01") & (cf.Station == cf.groupby("Column")["Station"].transform("min"))]
    col_x = cf[cf.OutputCase == "Ex"]["V2"].abs().sum() / AMP
    col_y = cf[cf.OutputCase == "Ey"]["V3"].abs().sum() / AMP
    res["wall_share"] = {"X": 1 - col_x / vx["K01"], "Y": 1 - col_y / vy["K01"]}
    print(f"base shear above ±0.00: X {vx['K01']:,.0f} kN, Y {vy['K01']:,.0f} kN; walls take "
          f"{res['wall_share']['X']:.0%} / {res['wall_share']['Y']:.0%}")

    # --- degree of coupling at the wall base (EN 1998-1 §5.1.2: coupled wall system if the coupling beams reduce the
    # sum of the wall base moments by >= 25 %): 1 - sum |M_box| / M_overturning at the bottom of K01
    pf = table(m, "Pier Forces", cases=["Ex", "Ey"])
    pf = pf[(pf.Story == "K01") & (pf.Location == "Bottom")]
    sfk = table(m, "Story Forces", cases=["Ex", "Ey"])
    sfk = sfk[(sfk.Story == "K01") & (sfk.Location == "Bottom")].set_index("OutputCase")
    res["coupling_ratio"] = {}
    for d, case, mcol in (("X", "Ex", "MY"), ("Y", "Ey", "MX")):
        g_ = pf[pf.OutputCase == case]
        m_box = (g_.M2 ** 2 + g_.M3 ** 2).pow(0.5).groupby(g_.Pier).max().sum()   # resultant: conservative
        res["coupling_ratio"][d] = 1 - m_box / abs(sfk.loc[case, mcol])
    print("coupling ratio at the wall base:", {k: round(v, 2) for k, v in res["coupling_ratio"].items()})

    # --- regularity in plan: compactness, EN 1998-1 §4.2.3.2(4), each recess <= 5 % of the floor area
    # ponytail: only compactness is checked; once it fails the plan is irregular whatever the other criteria say
    recesses = plan_recesses(GEO["plans"]["typ"]["slab_outline"])
    regular_plan = max(recesses, default=0.0) <= 0.05
    res.update(plan_recesses=recesses, regular_in_plan=regular_plan)
    print(f"plan recesses {[round(r, 3) for r in recesses]} of the floor area (limit 0.05 each) -> "
          f"regular in plan {regular_plan}")
    # alpha_u/alpha_1, §5.2.2.2(5): 1.2 for coupled wall and wall-equivalent dual systems; a building not regular in
    # plan takes the average with 1.0, §5.2.2.2(6), unless a pushover analysis gives it
    au = 1.2 if regular_plan else 1.1

    # --- structural type and q (EN 1998-1 Tab. 5.1, DCM)
    if res["torsionally_flexible"]:
        system, q0 = "torsionally flexible system", 2.0
    elif min(res["wall_share"].values()) >= 0.65 and min(res["coupling_ratio"].values()) >= 0.25:
        system, q0 = "coupled wall system", 3.0 * au
    elif min(res["wall_share"].values()) >= 0.65:
        system, q0 = "uncoupled wall system", 3.0       # alpha_u/alpha_1 = 1.0, the lowest value (safe side)
    else:
        system, q0 = "wall-equivalent dual system", 3.0 * au
    kw = 1.0  # alpha0 = sum hw / sum lw >> 2 for a 92 m core
    # regularity in elevation: storey stiffness k = V / (drift h) from the elastic cases, masses per storey
    sfe = table(m, "Story Forces", cases=["Ex-el", "Ey-el"])
    sfe = sfe[sfe["Location"] == "Bottom"]
    v_el = {"X": sfe[sfe.OutputCase == "Ex-el"].set_index("Story")["VX"].abs(),
            "Y": sfe[sfe.OutputCase == "Ey-el"].set_index("Story")["VY"].abs()}
    dre = table(m, "Story Drifts", cases=["Ex-el", "Ey-el"])
    drift = {d: dre[(dre.Direction == d) & (dre.OutputCase == f"E{d.lower()}-el")].groupby("Story")["Drift"].max()
             for d in ("X", "Y")}
    k = {d: [v_el[d][s] / (drift[d][s] * h) for s, h in zip(ABOVE, HEIGHTS[4:])] for d in ("X", "Y")}
    ratios = {d: [k[d][i] / k[d][i + 1] for i in range(len(ABOVE) - 1)] for d in ("X", "Y")}
    stiff_ratio = min(min(r) for r in ratios.values())
    masses = [mass[s] for s in ABOVE]
    mass_ratio = max(masses[i] / masses[i + 1] for i in range(len(masses) - 2))  # roof excluded (EC8: roof is lighter)
    res["storey_stiffness"] = {d: dict(zip(ABOVE, k[d])) for d in k}
    for d in ("X", "Y"):
        low = sorted(zip(ratios[d], ABOVE))[:3]
        print(f"stiffness k_i/k_i+1 lowest in {d}: " + ", ".join(f"{s} {r:.2f}" for r, s in low))
    # EC8 §4.2.3.3(3): stiffness constant or reducing gradually upwards. Quantified as in NTC 2018 §7.2.1:
    # from one storey to the one above, stiffness may drop <= 30 % and rise <= 10 %; mass ratio <= 1.5 (roof excl.)
    rise = max(1 / r for rs in ratios.values() for r in rs)
    res["stiffness_rise_max"] = rise
    regular_elev = stiff_ratio >= 0.70 and rise <= 1.10 and mass_ratio <= 1.5
    q = q0 * kw * (1.0 if regular_elev else 0.8)
    res.update(system=system, q0=q0, kw=kw, stiffness_ratio_min=stiff_ratio, mass_ratio_max=mass_ratio,
               regular_in_elevation=regular_elev, q=round(q, 2))
    print(f"system: {system}; q0 {q0}, regular in elevation {regular_elev} "
          f"(min stiffness ratio {stiff_ratio:.2f}, max rise {rise:.2f}, max mass ratio {mass_ratio:.2f}) -> q = {q:.2f}")

    # --- base shear vs lateral force method (EN 1998-1 §4.3.3.2)
    for d, T in (("X", tx.Period), ("Y", ty.Period)):
        lam = 0.85 if T <= 2 * TC else 1.0
        fb = sd(T, q) * w_above * lam
        res[f"Fb_{d}"] = fb
        res[f"ratio_modal_LFM_{d}"] = res["V_base"][d] / fb
        print(f"{d}: Sd(T1={T:.3f}) = {sd(T, q):.4f} g, Fb = {fb:,.0f} kN, modal/LFM = {res['V_base'][d] / fb:.2f}")

    # --- drift d_r = q*d_e = elastic drift (cases Ex-el/Ey-el), P-delta theta with the design storey shear
    gravity = table(m, "Story Forces", combos=["SLS-QP"])
    gravity = gravity[gravity.Location == "Bottom"].groupby("Story")["P"].min().abs()
    rows = []
    for s, h in zip(ABOVE, HEIGHTS[4:]):
        for d, v in (("X", vx), ("Y", vy)):
            dr_h = drift[d][s]  # interstorey drift ratio of the elastic response (equal-displacement rule)
            theta = gravity[s] * dr_h * h / (v[s] * h)
            # §4.4.2.2(3): 0.1 < theta <= 0.2 -> the storey's seismic effects, its drift included, x 1/(1-theta)
            pd_ = 1 / (1 - theta) if theta > 0.1 else 1.0
            rows.append({"story": s, "dir": d, "h": h, "dr_h": dr_h, "dr_nu_h": dr_h * NU, "theta": theta,
                         "dr_nu_h_pd": dr_h * NU * pd_})
    res["drifts"] = rows
    worst = max(rows, key=lambda r: r["dr_nu_h"])
    worst_t = max(rows, key=lambda r: r["theta"])
    worst_pd = max(rows, key=lambda r: r["dr_nu_h_pd"])
    res["drift_max"], res["theta_max"] = worst["dr_nu_h"], worst_t["theta"]
    res["drift_max_pd"], res["drift_max_pd_story"] = worst_pd["dr_nu_h_pd"], f"{worst_pd['story']} {worst_pd['dir']}"
    print(f"max dr*nu/h with P-delta = {worst_pd['dr_nu_h_pd']:.4f} at {res['drift_max_pd_story']} (limit 0.005)")
    th = worst_t["theta"]
    res["amp_required"] = 1.0 if th <= 0.1 else 1 / (1 - th) if th <= 0.2 else None  # >0.2: P-delta analysis, >0.3: not allowed
    print(f"max dr*nu/h = {worst['dr_nu_h']:.4f} at {worst['story']} {worst['dir']} (limit 0.005); "
          f"max theta = {worst_t['theta']:.3f} at {worst_t['story']} {worst_t['dir']} (limit 0.10)")
    print(f"P-delta amplification required 1/(1-theta) = {res['amp_required']}, in model {AMP:.3f}")

    # --- overturning about the raft edge (rigid body): Ma from the design storey moment at the raft top,
    # Mp = (G + psi2 Q - uplift) x lever from the raft centroid to its nearest edge
    sfb = table(m, "Story Forces", cases=["Ex", "Ey"])
    sfb = sfb[(sfb.Story == "K-3") & (sfb.Location == "Bottom")].set_index("OutputCase")
    br = table(m, "Base Reactions", combos=["SLS-QP"])
    w_net = br["FZ"].abs().max()
    raft = np.array(GEO["basement_wall"]["outer_face"])
    cx, cy = raft.mean(axis=0)
    lever = {"X": min(cx - raft[:, 0].min(), raft[:, 0].max() - cx), "Y": min(cy - raft[:, 1].min(), raft[:, 1].max() - cy)}
    ma = {"X": abs(sfb.loc["Ex", "MY"]), "Y": abs(sfb.loc["Ey", "MX"])}
    res["overturning"] = {d: {"Ma": ma[d], "Mp": w_net * lever[d], "ratio": w_net * lever[d] / ma[d]} for d in ma}
    res["W_net_raft"] = w_net
    for d, o in res["overturning"].items():
        print(f"overturning {d}: Ma {o['Ma']:,.0f} kNm, Mp {o['Mp']:,.0f} kNm (W-U {w_net:,.0f} kN, lever {lever[d]:.1f} m) -> {o['ratio']:.2f}")

    (ROOT / "data" / "results_s04.json").write_text(json.dumps(res, indent=1, default=float))


if __name__ == "__main__":
    main()
