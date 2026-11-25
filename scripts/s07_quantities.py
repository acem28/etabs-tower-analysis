"""Stage 7: material quantities (concrete m3, reinforcing steel t) of every variant, measured the same way, from the
model geometry (s02 bands) and the checked reinforcement in data/<variant>/. Writes data/quantities.json.
Usage: uv run python s07_quantities.py asdrawn fixed eco ...   (self-check: --test)

Measurement rules (identical for all variants, so the comparison is fair):
- columns: clear height (storey height - slab), longitudinal bars from check_columns (n Ø32), spiral + 2 ties;
- core walls: centreline length x t x storey height; boundary steel rho_b x lc x t at both ends of every leg,
  vertical web Ø22/16 both faces, horizontal web from check_wall_shear, Ø10 hoops at 10 cm around the boundary zones;
- coupling beams: diagonal cages (n bars x 2 diagonals, + 50 Ø anchorage each end) where needed, else ETABS steel;
- flush / edge beams: ETABS EC2 steel (top + bottom over the length, + stirrups);
- slabs: waffle as equivalent thickness + solid zones 2.6 x 2.6 m at every column; 20 cm slabs solid;
- raft: As,min both faces both ways + the area fraction that needs more (p95 of the requirement);
- laps and anchorage: +10 % on all longitudinal bars. Steel density 7.85 t/m3.
The as-drawn variant uses the reinforcement of the notes (05-Armimet): Ø32 at the wall ends (taken as 1 %),
Ø22/16 webs, raft Ø22/16 each face, columns 20Ø32 + Ø12/10."""
import importlib
import json
import math
import os
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RHO_S = 7.85  # t/m3
A = lambda phi: math.pi * phi ** 2 / 4
LAP = 1.10


def area(p):
    return abs(sum(p[i - 1][0] * p[i][1] - p[i][0] * p[i - 1][1] for i in range(len(p))) / 2)


def waffle_teq(top, rib, h=0.40, s=0.65):
    """Equivalent concrete thickness of a two-way ribbed slab (ribs at s both ways)."""
    return top + (h - top) * rib * (2 * s - rib) / s ** 2


def load(variant):
    os.environ["VARIANT"] = variant
    import s02_build_model as s02
    return importlib.reload(s02)


def quantities(variant):
    s = load(variant)
    d = ROOT / "data" / variant
    G, ST, H = s.GEO, s.STORIES, dict(zip(s.STORIES, s.HEIGHTS))
    designed = variant != "asdrawn"
    plan = lambda st: s.PLAN.get(st, "typ")
    teq_waf = waffle_teq(*s.C["waffle"])
    t_slab = {st: (0.40 if plan(st) == "typ" else 0.20) for st in ST}      # structural depth at the storey top
    teq = {st: (teq_waf if plan(st) == "typ" else 0.20) for st in ST}      # concrete per m2 of slab
    ncol = len(G["columns"])
    conc, steel = {}, {}

    # raft + basement walls (common)
    a_raft = area(G["basement_wall"]["outer_face"])
    conc["Themeli (pllaka 2.50 m)"] = a_raft * 2.50
    cl = G["basement_wall"]["centreline"]
    per = sum(math.dist(a, b) for a, b in zip(cl, cl[1:] + cl[:1]))
    h_bas = sum(H[st] for st in ("K-3", "K-2", "K-1", "K00"))
    conc["Mure perimetrale bodrumi"] = per * 0.30 * h_bas
    r5c = json.loads((d / "results_s05c.json").read_text())
    rf = r5c["raft"]
    if designed:
        as_min = rf["As_min"]
        extra = (rf["frac_bot_over_min"] * max(rf["As_req_bot_p95"] - as_min, 0)
                 + rf["frac_top_over_min"] * max(rf["As_req_top_p95"] - as_min, 0))
        cm2_per_m = 2 * 2 * as_min + 2 * extra            # 2 faces x 2 directions + extra both directions
    else:
        cm2_per_m = 3 * 2 * A(0.022) / 0.16 * 1e4          # notes: 3 meshes Ø22/16 two ways
    steel["Themeli (pllaka 2.50 m)"] = cm2_per_m * 1e-4 * a_raft * LAP * RHO_S
    bw = r5c["basement_wall"]["t30"]
    steel["Mure perimetrale bodrumi"] = ((bw["As"] + A(0.012) / 0.15 * 1e4 + 2 * A(0.012) / 0.20 * 1e4) * 1e-4
                                         * per * h_bas * LAP * RHO_S)

    # columns
    cc_all = pd.read_csv(d / "check_columns.csv")
    vc = vs = 0.0
    for grp in (cc_all.group.unique() if "group" in cc_all else ["std"]):   # design T: std + big columns
        cc = (cc_all[cc_all.group == grp] if "group" in cc_all else cc_all).set_index("story")
        for st in ST:
            # columns standing in this storey (pa: planted columns start at c["from"]); per group when grouped
            n_g = sum(1 for c in G["columns"] if (c.get("group", "std") == grp or "group" not in cc_all)
                      and ST.index(st) >= ST.index(c.get("from", ST[0])))
            dd = s.col_d(st, grp)
            hc = H[st] - t_slab[st]
            vc += n_g * A(dd) * hc
            a_long = (cc.loc[st, "As_prov"] / 1e4 if designed and "phi_l" in cc else
                      (int(cc.loc[st, "n32"]) if designed else 20) * A(0.032))
            phi_t, sp = (float(v) / (1000 if i == 0 else 100) for i, v in enumerate(cc.loc[st, "trans"][1:].split("/")))
            d0 = dd - 2 * 0.035 - phi_t
            vs += n_g * (a_long * H[st] * LAP + A(phi_t) * (math.pi * d0 + 2 * d0) / sp * hc)
    conc["Kolona"], steel["Kolona"] = vc, vs * RHO_S

    # core walls
    cw = pd.read_csv(d / "check_walls.csv")
    rho_b = cw.set_index(["box", "story"])["rho_b"]
    web_of = (cw.set_index(["box", "story"])["web_v"] if "web_v" in cw else pd.Series(dtype=str))
    sh = pd.read_csv(d / "check_wall_shear.csv").groupby(["wall", "story"])["Asw_prov"].max()
    vc = vs = 0.0
    for st in ST:
        for w in G["core_walls"]:
            t = s.wall_t(st, w["t"])
            ln = math.dist(w["p1"], w["p2"])
            vc += ln * t * H[st]
            lc = max(0.15 * ln, 1.5 * t)
            rb = rho_b.get((s.CORE_BOX[w["id"]], st), float("nan")) if designed else 0.01
            rb = 0.04 if rb != rb else rb                  # failing as drawn (> 4 %): count the 4 % cap
            wv = web_of.get((s.CORE_BOX[w["id"]], st), "Ø22/16") if designed else "Ø22/16"
            phi_w, s_w = (float(x) for x in wv[1:].split("/"))
            web_v = 2 * A(phi_w / 1000) / (s_w / 100) * max(ln - 2 * lc, 0)
            asw = sh.get((w["id"], st), 2 * A(0.022) / 0.16 * 1e4) / 1e4 if designed else 2 * A(0.022) / 0.16
            hoops = A(0.010) * 2 * (lc + t) / 0.10 * 2      # two boundary zones per leg
            vs += (2 * rb * lc * t + web_v) * H[st] * LAP + asw * ln * H[st] + hoops * H[st]
    conc["Mure të bërthamës"], steel["Mure të bërthamës"] = vc, vs * RHO_S

    # coupling beams / lintels
    cp = pd.read_csv(d / "check_coupling.csv")
    vc = vs = 0.0
    for _, r in cp.iterrows():
        vc += r.b * max(r.h - teq[r.story], 0) * r.L
        if r.h >= 0.6 and not r.conv_ok:
            phi = r.phi_diag / 1000
            alpha = math.atan((r.h - 0.2) / r.L)
            diag = 2 * r.n32_diag * A(phi) * (r.L / math.cos(alpha) + 2 * 50 * phi)
            vs += diag * 1.35                                   # + confining hoops and the minimum bars, ~35 %
        else:
            vs += (r.As_top + r.As_bot) * 1e-4 * (r.L + 1.2) * 1.3
    conc["Trarë lidhës të bërthamës"], steel["Trarë lidhës të bërthamës"] = vc, vs * RHO_S

    # flush beams 70x40 and edge beams 40x80 (ETABS design)
    db = pd.read_csv(d / "design_beams.csv")
    db = db[db.DesignSect.isin(["T-70x40", "T-100x40", "T-EDGE", "T-FLUSH", "T-BELT", "TR-80x150"])]
    g = db.groupby(["Story", "Label", "DesignSect"]).agg(L=("Station", "max"), top=("AsTop", "max"),
                                                          bot=("AsBot", "max"), v=("VRebar", "max")).reset_index()
    g["L"] += 0.4                                                # stations stop short of the support faces
    vc = vs = 0.0
    for _, r in g.iterrows():
        b, h = {"T-70x40": (0.70, 0.40), "T-100x40": (1.00, 0.40), "T-EDGE": (0.40, 0.80),
                "T-FLUSH": (s.C.get("band_w", 1.50), s.C.get("band_h", 0.40)), "T-BELT": s.C.get("belt", (0.6, 1.4)),
                "TR-80x150": (0.80, 1.50)}[r.DesignSect]
        vc += b * max(h - teq[r.Story], 0) * r.L
        vs += (r.top + r.bot) * r.L * LAP + r.v * r.L * (b + h)
    conc["Trarë"], steel["Trarë"] = vc, vs * RHO_S

    # slabs (concrete only: the slab steel is the same for every variant and is not part of the comparison)
    shafts = sum(area(o) for o in G["core_openings"])
    vc = 0.0
    for st in ST:
        a_sl = area(G["plans"][plan(st)]["slab_outline"]) - shafts
        vc += a_sl * teq[st]
        if plan(st) == "typ":
            vc += ncol * 2.6 ** 2 * (0.40 - teq_waf)            # solid zones around the columns
    # ±0.00 slab (s05e, envelope with the backstay upper-bound sibling _bk): thickened 4 m band around the core, dowels at the core
    # and the basement walls (1.5 m bars), collectors over the band + 4 m anchorage
    e5 = [json.loads(f.read_text()) for f in (d / "results_s05e.json", ROOT / "data" / f"{variant}_bk" / "results_s05e.json")
          if f.exists()]
    if e5:
        sl = {k: max(e["slab_000"][dd][k] for e in e5 for dd in "XY") for k in e5[0]["slab_000"]["X"]}
        il = e5[0]["interface_lengths"]
        from s05e_backstay_raft import band_needed
        env = {dd: {k: max(e["slab_000"][dd][k] for e in e5) for k in e5[0]["slab_000"][dd]} for dd in "XY"}
        cx, cy, band = il["core_x"] / 2, il["core_y"] / 2, band_needed(env, il)
        vc += ((cx + 2 * band) * (cy + 2 * band) - cx * cy) * (sl["t_core_needed"] - 0.20)
        a_ = (sl["As_dowel_core"] * 2 * (cx + cy) * 1.5 + sl["As_dowel_perim"] * (il["perim_x"] + il["perim_y"]) * 1.5
              + 2 * sl["As_tie_cm2"] * (2 * band + 4.0)) * 1e-4
        steel["Soleta ±0.00 (kunja, kolektorë)"] = a_ * LAP * RHO_S
    conc["Soleta"] = vc

    # extra elements (eco options)
    vc = 0.0
    if "outrigger" in s.EXTRAS or "lobe" in s.EXTRAS:
        cxy = s._cols()
        lines = (s.outrigger_lines() if "outrigger" in s.EXTRAS else [(cxy[a], cxy[b]) for a, b in s.LOBE_WALLS])
        storeys = s.OUTRIG_STOREYS if "outrigger" in s.EXTRAS else ST
        t_of = s.lobe_t if s.LOBE_PIERS else (lambda st: s.EXTRA_T)          # lobe walls: 40 cm in the basements
        vc = sum(math.dist(a, b) * t_of(st) * H[st] for st in storeys for a, b in lines)
        steel["Mure shtesë"] = vc * 0.012 * RHO_S * LAP * 2     # ~1.2 % each way (DCM wall minimum + boundaries)
        if s.LOBE_PIERS:   # barbell boundary steel above the 1 % already counted in the end columns
            rb = cw.set_index(["box", "story"])["rho_b"]
            steel["Mure shtesë"] += sum(max(rb.get((p, st), 0.01) - 0.01, 0) * 2 * A(s.col_d(st)) * H[st]
                                        for p in s.LOBE_PIERS for st in ST) * LAP * RHO_S
    if vc:
        conc["Mure shtesë"] = vc
    if getattr(s, "CURVED_PIERS", None):   # design T: curved walls, measured like the core walls (per pier, storey)
        import s05b_members as s5
        s5 = importlib.reload(s5)
        vc = vs = 0.0
        for pier in s.CURVED_PIERS:
            for st in ST:
                legs = s5.box_legs(pier, st)
                t = legs[0][1]
                ln = sum(math.dist(w["p1"], w["p2"]) for w, _ in legs)
                lc = legs[0][0]["lc"]
                n_free = sum(w["b1"] + w["b2"] for w, _ in legs)
                vc += ln * t * H[st]
                rb = rho_b.get((pier, st), float("nan"))
                rb = 0.04 if rb != rb else rb
                phi_w, s_w = (float(x) for x in web_of.get((pier, st), "Ø12/20")[1:].split("/"))
                web_v = 2 * A(phi_w / 1000) / (s_w / 100) * max(ln - n_free * lc, 0)
                asw = sh.get((pier, st), 2 * A(0.010) / 0.20 * 1e4) / 1e4
                hoops = A(0.010) * 2 * (lc + t) / 0.10 * 2 * n_free / 2
                cols_extra = sum(max(rb - 0.01, 0) * A(dd_) for _, dd_ in legs[0][0]["end_cols"])
                vs += (n_free * rb * lc * t + web_v + cols_extra) * H[st] * LAP + asw * ln * H[st] + hoops * H[st]
        conc["Mure harkore"], steel["Mure harkore"] = vc, vs * RHO_S
    tot_c, tot_s = sum(conc.values()), sum(steel.values())
    return {"concrete": conc, "steel": steel, "concrete_total": tot_c, "steel_total": tot_s}


def test():
    assert abs(waffle_teq(0.05, 0.15) - (0.05 + 0.35 * 0.15 * 1.15 / 0.4225)) < 1e-9
    assert abs(area([(0, 0), (2, 0), (2, 3), (0, 3)]) - 6) < 1e-9
    print("s07 self-check passed")


def main(variants):
    out = {}
    for v in variants:
        q = quantities(v)
        out[v] = q
        print(f"{v:12s} concrete {q['concrete_total']:9,.0f} m3   steel {q['steel_total']:7,.0f} t (slabs excluded)")
        for k in q["concrete"]:
            print(f"   {k:32s} {q['concrete'][k]:8,.0f} m3  {q['steel'].get(k, 0):7,.0f} t")
    p = ROOT / "data" / "quantities.json"
    old = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    p.write_text(json.dumps({**old, **out}, indent=1, ensure_ascii=False), encoding="utf-8")


if __name__ == "__main__":
    test() if "--test" in sys.argv else main(sys.argv[1:] or ["asdrawn", "fixed"])
