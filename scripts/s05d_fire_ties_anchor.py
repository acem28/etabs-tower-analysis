"""Stage 5d: fire resistance R120 by EN 1992-1-2 tabulated data (Tab. 5.2a, 5.4, 5.6, 5.8, 5.11), robustness ties
(EN 1991-1-7 Annex A, class 3 -> as 2b + risk assessment; EN 1992-1-1 §9.10) and anchorage / lap lengths
(EN 1992-1-1 §8.4, §8.7). Pure Python. Writes data/results_s05d.json for both variants."""
import importlib
import json
import math
import os
import sys

from s02_build_model import ROOT, GEO

# axis distance a = cnom + stirrup + bar/2 (mm). Cover: EN 1992-1-1 §4.4.1, S4, dev 10 mm (as in the example report)
COVER = {"col": 35, "wall": 35, "beam": 30, "slab": 25, "rib": 30, "raft": 50, "bwall": 40}


def fire(variant):
    os.environ["VARIANT"] = variant
    import s02_build_model as s02
    s = importlib.reload(s02)
    fixed = variant != "asdrawn"
    rows = []
    # columns, Tab. 5.2a, mu_fi = 0.7 (conservative), exposed on more than one side: R120 -> 450/51 (b >= 450)
    a = COVER["col"] + 12 + 32 / 2
    ds = sorted({round(s.col_d(st) * 100) for st in s.STORIES} | {round(d * 100) for _, d, _ in s.C.get("col_big", [])})
    rows.append((f"Kolona Ø{ds[0]}" + (f"-Ø{ds[-1]}" if len(ds) > 1 else "") + ", μfi = 0.7", "450 / 51",
                 f"{ds[0] * 10} / {a:.0f}", ds[0] * 10 >= 450 and a >= 51))
    # load-bearing walls exposed on two sides, Tab. 5.4, mu_fi = 0.7: REI 120 -> 220/35
    a = COVER["wall"] + 22 / 2
    ts = sorted({round(s.wall_t(st, 0.40) * 100) for st in s.STORIES})
    rows.append((f"Mure bërthame t = {ts[0]}" + (f"-{ts[-1]}" if len(ts) > 1 else "") + " cm, dy faqe", "220 / 35",
                 f"{ts[0] * 10} / {a:.0f}", ts[0] * 10 >= 220 and a >= 35))
    if any(w["t"] < 0.40 for w in s.GEO["core_walls"]):   # pa (paf4): W10/W11 are non-structural partitions
        t_int = round(min(s.wall_t(st, 0.20) for st in s.STORIES) * 1000)
        rows.append((f"Mure të brendshme ashensori t = {t_int / 10:.0f} cm", "220 / 35", f"{t_int} / {a:.0f}",
                     t_int >= 220))
    # continuous beams, Tab. 5.6: R120 -> bmin 500 with a = 30 (b = 700)
    a = COVER["beam"] + 10 + 25 / 2
    bw = int(s.BEAM.split("-")[1].split("x")[0]) * 10   # T-70x40 / T-100x40
    rows.append((f"Trarë të vazhduar {bw // 10}×40", "500 / 30 (asd = 40)", f"{bw} / {a:.0f}", bw >= 500 and a >= 40))
    if "edge" in s.EXTRAS:   # Tab. 5.6, continuous beams R120, b = 400 -> a >= 35 (300/35 row)
        rows.append(("Trarë perimetrikë 40×80", "300 / 35", f"400 / {a:.0f}", a >= 35))
    # solid slabs 20 cm, Tab. 5.8: REI 120 hs 120, a 20 (two-way) / 40 (one-way); fixed: cnom 35 at the soffit
    cs = 35 if fixed else COVER["slab"]
    a = cs + 12 / 2
    rows.append(("Soleta monolite 20 cm (njëdrejtimëshe në rastin më të keq)", "120 / 40", f"200 / {a:.0f}", a >= 40))
    # two-way ribbed (waffle) slabs, one restrained edge, Tab. 5.11: REI 120 ribs 160/45, flange hs 120 / a 20
    top, rib = (round(v * 1000) for v in s.C["waffle"])
    screed = 50 if fixed else 0
    a = COVER["rib"] + 8 + 16 / 2
    rows.append(("Soletë me kasetë 40 cm: brinjët", "160 / 45", f"{rib} / {a:.0f}", rib >= 160 and a >= 45))
    rows.append(("Soletë me kasetë: pllaka e sipërme (+ massetto jo e djegshme)", "hs ≥ 120",
                 f"{top + screed}", top + screed >= 120))
    return [{"element": e, "req": r, "prov": p, "ok": bool(o)} for e, r, p, o in rows]


def ties():
    """Horizontal internal / peripheral ties for the largest column bay (EN 1991-1-7 A.5.1)."""
    spans = sorted(math.dist(b[:2], b[2:]) for b in GEO["plans"]["typ"]["beams"])
    L = spans[-1]
    s = L                                                   # tie spacing ~ bay width (radial grid: conservative)
    gk, qk, psi = 5.0 + 2.0 + 1.5, 2.0, 0.5                 # waffle + finishes + partitions; residential, psi1
    ti = max(0.8 * (gk + psi * qk) * s * L, 75.0)
    tp = max(0.4 * (gk + psi * qk) * s * L, 75.0)
    fyk = 500e3                                             # ties at characteristic strength (accidental situation)
    nv = (gk + psi * qk) * s * L                            # vertical tie: largest single-storey load on a column
    return {"L": L, "Ti": ti, "As_i": ti / fyk * 1e4, "Tp": tp, "As_p": tp / fyk * 1e4, "Nv": nv,
            "As_v": nv / fyk * 1e4, "impact": {"Fdx": 50.0, "Fdy": 25.0, "h": 0.5}}


def anchorage():
    """lbd (alpha = 1, straight bars, good bond) and lap l0 (alpha6 = 1.4, 50 % lapped) in cm."""
    out = []
    for phi in (10, 12, 14, 16, 20, 22, 25, 28, 32):
        row = {"phi": phi}
        for cls, fctk in (("C35/45", 2.2), ("C45/55", 2.7)):
            eta2 = 1.0 if phi <= 32 else (132 - phi) / 100
            fbd = 2.25 * 1.0 * eta2 * fctk / 1.5
            lb = phi / 4 * 434.8 / fbd
            lbd = max(lb, 0.3 * lb, 10 * phi, 100)
            row[cls] = (round(lbd / 10), round(max(1.4 * lbd, 0.3 * 1.4 * lb, 15 * phi, 200) / 10))
        row["C35/45 poor bond"] = round(row["C35/45"][0] / 0.7)
        out.append(row)
    return out


def main(variants):
    res = {v: fire(v) for v in variants}
    res["ties"], res["anchorage"] = ties(), anchorage()
    (ROOT / "data" / "results_s05d.json").write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    for v in variants:
        print(v, [(r["element"][:28], r["ok"]) for r in res[v]])
    print({k: round(v, 1) if isinstance(v, float) else v for k, v in res["ties"].items()})
    print(res["anchorage"][0], res["anchorage"][-1])
    # self-check: C35/45 Ø16 lbd ~ 53 cm (example report Kap. 10.6: 53 cm)
    assert abs(res["anchorage"][3]["C35/45"][0] - 53) <= 1, res["anchorage"][3]


if __name__ == "__main__":
    main(sys.argv[1:] or ["asdrawn", "fixed"])
