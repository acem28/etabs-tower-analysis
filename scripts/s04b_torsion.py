"""Stage 4b: direct torsional radius r/ls (EN 1998-1 §4.2.3.2(6)) of a saved variant, instead of the period proxy
in s04 (r/ls ~ T_translation / T_torsion).

Method (multi-storey approximation, Fardis et al., Designers' Guide to EN 1998-1, §4.2.3.2; Makarios and
Anastassiadis 1998): three static patterns on the tower floors K01-K21 with the lateral-force-method height shape
s_i = m_i z_i. TX and TY are storey forces through each floor's centre of mass (CM), spread over the 31 column tops
plus a correcting couple. TZ applies storey torques of the same shape. At every floor a rigid in-plane motion
(u, v, rz) about the CM is fitted to the column-top displacements. This gives a 3x3 flexibility, hence a stiffness K.
- Torsional stiffness about the centre of stiffness: K_t = Schur complement of K.
- r_x = sqrt(K_t / K_yy), r_y = sqrt(K_t / K_xx).
- ls = sqrt(polar mass moment / mass) of the floor.
It also reports the lobe-tip drift ratio (max column drift / CM drift) under TX/TY with +-5 % accidental eccentricity.

Works on a copy (model/_tors/): opens model/Tower21_<v>.EDB, reads the floor masses, saves as the copy (results
dropped), adds the patterns, analyses only them. The variant's own model and results are not changed.
Usage: uv run python s04b_torsion.py rec_sr [rec_c ...]   -> data/<v>/results_torsion.json
Self-check (no ETABS): uv run python s04b_torsion.py --test"""
import json
import sys

import numpy as np

F_TOT = 10000.0          # kN (TX, TY) and kNm (TZ) summed over the tower: linear, cancels in r; large for precision
TOWER0, ECC = 4, 0.05    # STORIES index of K01; accidental eccentricity ratio (EC8 §4.3.2(1))



def rigid_fit(xy, uv, cm):
    """Least-squares rigid in-plane motion (u0, v0, rz) about cm from joint displacements uv (n x 2) at xy (n x 2)."""
    dx, dy, n = xy[:, 0] - cm[0], xy[:, 1] - cm[1], len(xy)
    a = np.zeros((2 * n, 3))
    a[:n, 0], a[:n, 2], a[n:, 1], a[n:, 2] = 1, -dy, 1, dx
    return np.linalg.lstsq(a, np.concatenate([uv[:, 0], uv[:, 1]]), rcond=None)[0]


def radii(d):
    """d: 3x3 floor response, rows (u0, v0, rz), columns cases TX, TY, TZ, all with the same load amplitude.
    Returns r_x, r_y (m), K_t and the stiffness-centre offset (ex, ey) from the CM."""
    k = np.linalg.inv(d)
    k = (k + k.T) / 2                                   # reciprocity; removes fitting noise
    ktt, kto = k[:2, :2], k[:2, 2]
    k_t = k[2, 2] - kto @ np.linalg.solve(ktt, kto)
    ex, ey = k[1, 2] / k[1, 1], -k[0, 2] / k[0, 0]
    return float(np.sqrt(k_t / k[1, 1])), float(np.sqrt(k_t / k[0, 0])), float(k_t), float(ex), float(ey)


def couple(xy, c, moment):
    """Forces (n x 2) at points xy forming a pure couple `moment` about any point (zero resultant)."""
    rx, ry = xy[:, 0] - c[0], xy[:, 1] - c[1]
    return moment * np.column_stack([-ry, rx]) / (rx ** 2 + ry ** 2).sum()


def self_test():
    # one storey: CM at origin, stiffness centre at (ex, ey) = (2, -3), kx 100, ky 150, k_theta_R 9000
    kx, ky, kt, ex, ey = 100.0, 150.0, 9000.0, 2.0, -3.0
    t = np.array([[1, 0, -ey], [0, 1, ex]])                # (u_R, v_R) = t @ (u0, v0, rz)
    k = t.T @ np.diag([kx, ky]) @ t + np.diag([0, 0, kt])
    r_x, r_y, k_t, ex_, ey_ = radii(np.linalg.inv(k))
    assert abs(k_t - kt) < 1e-6 and abs(r_x - (kt / ky) ** 0.5) < 1e-9 and abs(r_y - (kt / kx) ** 0.5) < 1e-9
    assert abs(ex_ - ex) < 1e-9 and abs(ey_ - ey) < 1e-9
    xy = np.array([[0, 0], [10, 0], [10, 8], [0, 8], [5, 13]], float)
    u0, v0, rz, cm = 0.01, -0.02, 0.001, np.array([4.0, 3.0])
    uv = np.column_stack([u0 - rz * (xy[:, 1] - cm[1]), v0 + rz * (xy[:, 0] - cm[0])])
    assert np.allclose(rigid_fit(xy, uv, cm), [u0, v0, rz])
    f = couple(xy, xy.mean(axis=0), 50.0)
    m_about = (xy[:, 0] - 7) * f[:, 1] - (xy[:, 1] + 2) * f[:, 0]   # about an arbitrary point
    assert np.allclose(f.sum(axis=0), 0) and abs(m_about.sum() - 50.0) < 1e-9
    print("self-test passed")


def floor_mass(jm, stories):
    """Storey mass, CM and polar mass moment about the CM from ETABS 'Assembled Joint Masses' (Story, UX, RZ, X, Y).
    Works for rigid and semi-rigid diaphragms ('Mass Summary by Diaphragm' is empty for semi-rigid ones)."""
    out = {}
    for s in stories:
        g = jm[jm.Story == s]
        mass = g.UX.sum()
        cm = np.array([(g.UX * g.X).sum(), (g.UX * g.Y).sum()]) / mass
        out[s] = (cm, float(mass), float((g.UX * ((g.X - cm[0]) ** 2 + (g.Y - cm[1]) ** 2)).sum() + g.RZ.sum()))
    return out


def run(v):
    import shutil

    import importlib
    import os

    from etabs import connect, ok, table, KN_M_C
    os.environ["VARIANT"] = v                           # the variant's geometry (design T has 22 columns)
    import s02_build_model
    s02_build_model = importlib.reload(s02_build_model)
    ROOT, STORIES, ELEV, GEO = s02_build_model.ROOT, s02_build_model.STORIES, s02_build_model.ELEV, s02_build_model.GEO

    tower = STORIES[TOWER0:]
    s4 = json.loads((ROOT / "data" / v / "results_s04.json").read_text())
    shape = np.array([s4["storey_mass"][s] * ELEV[STORIES.index(s)] for s in tower])
    shape /= shape.sum()
    out_dir = ROOT / "model" / "_tors"
    out_dir.mkdir(exist_ok=True)
    obj, m = connect(start=True)
    obj.Hide()
    try:
        ok(m.File.OpenFile(str(ROOT / "model" / f"Tower21_{v}.EDB")), f"open {v}")
        ok(m.SetPresentUnits(KN_M_C), "units")
        floor = floor_mass(table(m, "Assembled Joint Masses"), tower)
        ok(m.File.Save(str(out_dir / f"Tower21_{v}_tors.EDB")), "save as copy")   # Save(path) = Save As
        ok(m.SetModelIsLocked(False), "unlock")
        ok(m.GroupDef.SetGroup("TORS"), "group")
        cols = list(m.GroupDef.GetAssignments("COLUMNS", 0, [], [])[2])
        pts = {}                                           # storey -> [(point, x, y)] column tops
        for c in cols:
            for p in m.FrameObj.GetPoints(c, "", "")[:2]:
                x, y, z = m.PointObj.GetCoordCartesian(p, 0, 0, 0)[:3]
                for s in tower:
                    if abs(z - ELEV[STORIES.index(s)]) < 1e-3:
                        pts.setdefault(s, {})[p] = (x, y)
        if len(pts) != len(tower) or any(len(p) != len(GEO["columns"]) for p in pts.values()):
            raise RuntimeError(f"column tops per storey {({s: len(p) for s, p in pts.items()})}, {len(cols)} columns")
        for s in tower:
            for p in pts[s]:
                ok(m.PointObj.SetGroupAssign(p, "TORS"), "group point")
        for pat in ("TX", "TY", "TZ"):
            ok(m.LoadPatterns.Add(pat, 8, 0, True), f"pattern {pat}")
        for s, sh in zip(tower, shape):
            names = list(pts[s])
            xy = np.array([pts[s][p] for p in names])
            c0, cm, f = xy.mean(axis=0), floor[s][0], F_TOT * sh
            loads = {"TX": np.tile([f / len(xy), 0], (len(xy), 1)) + couple(xy, c0, f * (c0[1] - cm[1])),
                     "TY": np.tile([0, f / len(xy)], (len(xy), 1)) + couple(xy, c0, -f * (c0[0] - cm[0])),
                     "TZ": couple(xy, c0, f)}
            for pat, fxy in loads.items():
                for p, (fx, fy) in zip(names, fxy):
                    ok(m.PointObj.SetLoadForce(p, pat, [fx, fy, 0, 0, 0, 0], True, "Global"), "load")
        ok(m.Analyze.SetRunCaseFlag("", False, True), "flags off")
        for pat in ("TX", "TY", "TZ"):
            ok(m.Analyze.SetRunCaseFlag(pat, True, False), f"{pat} on")
        ok(m.Analyze.RunAnalysis(), "analysis")
        disp = {}
        for pat in ("TX", "TY", "TZ"):
            m.Results.Setup.DeselectAllCasesAndCombosForOutput()
            m.Results.Setup.SetCaseSelectedForOutput(pat)
            r = m.Results.JointDispl("TORS", 2, 0, *[[] for _ in range(11)])
            ok(r, f"displacements {pat}")
            disp[pat] = {o: (u1, u2) for o, u1, u2 in zip(r[1], r[6], r[7])}
    finally:
        try:
            obj.ApplicationExit(False)
        except Exception:   # ETABS already gone (seen once after a rigid-floor run); results were read above
            pass

    olx =np.array(GEO["plans"]["typ"]["slab_outline"])
    lx, ly = np.ptp(olx[:, 0]), np.ptp(olx[:, 1])
    rows, prev = [], None
    for s, sh in zip(tower, shape):
        names = list(pts[s])
        xy = np.array([pts[s][p] for p in names])
        cm, mass, mmi = floor[s]
        f = F_TOT * sh
        uv = {pat: np.array([disp[pat][p] for p in names]) for pat in disp}
        d = np.column_stack([rigid_fit(xy, uv[pat], cm) for pat in ("TX", "TY", "TZ")])
        r_x, r_y, k_t, ex, ey = radii(d / f)
        ls = (mmi / mass) ** 0.5
        row = {"story": s, "rx_ls": r_x / ls, "ry_ls": r_y / ls, "ls": ls, "e_x": ex, "e_y": ey}
        # lobe-tip drift: column drift in the load direction / drift of the CM, worst of +-5 % eccentricity
        for pat, k, L in (("TX", 0, ly), ("TY", 1, lx)):
            worst = 0.0
            for sign in (1, -1):
                u = uv[pat][:, k] + sign * ECC * L * uv["TZ"][:, k]
                u_cm = (d[k, 0 if pat == "TX" else 1] + sign * ECC * L * d[k, 2])
                if prev is not None:
                    u_b, u_cm_b = prev[pat][sign]
                    worst = max(worst, float(np.max(np.abs(u - u_b)) / abs(u_cm - u_cm_b)))
                row.setdefault("_cur", {}).setdefault(pat, {})[sign] = (u, u_cm)
            row[f"tip_ratio_{pat}"] = worst if prev is not None else None
        prev = row.pop("_cur")
        rows.append(row)
    res = {"variant": v, "method": "static flexibility, shape m_i z_i, column-top rigid fit", "floors": rows,
           "rx_ls_min": min(r["rx_ls"] for r in rows), "ry_ls_min": min(r["ry_ls"] for r in rows)}
    (ROOT / "data" / v / "results_torsion.json").write_text(json.dumps(res, indent=1))
    print(f"{v}: direct r/ls min over K01-K21 = {res['rx_ls_min']:.3f} / {res['ry_ls_min']:.3f} "
          f"(s04 period proxy {s4['rx_ls']:.3f} / {s4['ry_ls']:.3f})")
    for r in rows:
        print(f"  {r['story']}: r_x/ls {r['rx_ls']:.3f}  r_y/ls {r['ry_ls']:.3f}  e ({r['e_x']:+.2f}, {r['e_y']:+.2f}) m"
              + (f"  tip drift ratio X {r['tip_ratio_TX']:.2f} Y {r['tip_ratio_TY']:.2f}" if r["tip_ratio_TX"] else ""))


if __name__ == "__main__":
    if sys.argv[1:] == ["--test"]:
        self_test()
    else:
        for variant in sys.argv[1:]:
            run(variant)
