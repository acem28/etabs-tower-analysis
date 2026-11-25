"""Assemble the deliverable folder "ACE design" next to the project (final design VF = variant vf_bb100):
01_Relacioni (s14), 02_ETABS (final .EDB), 03_IFC (t10), 04_DWG_Strukturore (t09), 05_DWG_Armimi (t11),
06_Modeli_3D (s11 HTML), 07_Rezultatet (checks CSV / results JSON of the final run + sensitivity summary),
08_Figura (report figures and model views), README.txt. Copies only; generators run before.
Usage: uv run python t13_package.py   (self-check: every folder has its files)"""
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ACE = ROOT.parent / "ACE design"
V = "vf_bb100"
SENS = ["vfb_rd", "vfb_c15", "vfb_w35", "vfb_ks05", "vfb_ks2", "vfb_bk"]


def copy(src, dst_dir, name=None):
    dst_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src, dst_dir / (name or src.name))


def sensitivity_summary():
    rows = {}
    for v in [V] + SENS:
        d = ROOT / "data" / v
        if not (d / "results_s04.json").exists():
            continue
        s4 = json.loads((d / "results_s04.json").read_text())
        t = json.loads((d / "results_torsion.json").read_text()) if (d / "results_torsion.json").exists() else {}
        b = json.loads((d / "results_s05b.json").read_text()) if (d / "results_s05b.json").exists() else {}
        rows[v] = {"T_x": s4["T_x"], "T_y": s4["T_y"], "rls_direct_min": min(t.get("rx_ls_min", 9), t.get("ry_ls_min", 9)),
                   "drift_max_pd": s4.get("drift_max_pd"), "theta_max": s4["theta_max"], "checks": b}
    return rows


def main():
    ACE.mkdir(exist_ok=True)
    copy(ROOT / "model" / f"Tower21_{V}.EDB", ACE / "02_ETABS", "TOWER21_VF.EDB")
    copy(ROOT / "model" / f"Tower21_{V}.$et", ACE / "02_ETABS", "TOWER21_VF.e2k")   # ETABS text model (import)
    html = ROOT / "report" / f"TOWER21_3D_{V}.html"
    if html.exists():
        copy(html, ACE / "06_Modeli_3D", "TOWER21_VF_3D.html")
    res = ACE / "07_Rezultatet"
    for f in sorted((ROOT / "data" / V).glob("*")):
        if f.suffix in (".csv", ".json"):
            copy(f, res)
    copy(ROOT / "data" / "geometry_VFbb100.json", res, "gjeometria_VF.json")
    (res / "ndjeshmeria_permbledhje.json").write_text(json.dumps(sensitivity_summary(), indent=1), encoding="utf-8")
    figs = ACE / "08_Figura"
    for pat in ("rVF_*.png", "VF_*.png", f"*{V}*.png"):
        for f in (ROOT / "figures").glob(pat):
            copy(f, figs)
    (ACE / "README.txt").write_text(README, encoding="utf-8")
    for sub in ("02_ETABS", "03_IFC", "04_DWG_Strukturore", "05_DWG_Armimi", "07_Rezultatet", "08_Figura"):
        assert any((ACE / sub).glob("*")), sub
    print({p.name: len(list(p.glob("*"))) for p in sorted(ACE.iterdir()) if p.is_dir()})


README = """TOWER 21 - ACE design: projekti konstruktiv me skemen VF (perfundimtare)
Data: 2026-11-08

01_Relacioni          Relacioni teknik konstruktiv (DOCX, PDF): analiza, kontrollet, armimi, llogaritjet hap pas hapi.
02_ETABS              Modeli ETABS 22.5 perfundimtar (TOWER21_VF.EDB). Hapeni ne ETABS dhe ekzekutoni analizen
                      (Run Analysis) per te pare rezultatet; ngarkesat, kombinimet dhe seksionet jane te gjitha brenda.
                      TOWER21_VF.e2k: i njejti model si tekst (File > Import > ETABS .e2k).
03_IFC                Modeli IFC4 (TOWER21_VF.ifc) per Revit / ArchiCAD / Tekla / BIM viewer: kolona, mure, trare,
                      soleta, themel; veti "ACE_Struktura" me seksionin, betonin dhe armimin.
04_DWG_Strukturore    K-01 ... K-08: themeli, bodrumet, ±0.00, +6.47, kati tip, nivelet, tabelat e kolonave dhe mureve.
                      DWG (AutoCAD 2018) dhe DXF; njesia cm, koordinatat si plani tip i DWG-se konstruktive.
05_DWG_Armimi         A-01 ... A-06: kolonat, muret, trare lidhes 1.0 m, trare 100x40, pllaka e themelit, soletat.
06_Modeli_3D          Modeli 3D interaktiv (HTML): hapet me dy klikime ne shfletues.
07_Rezultatet         Tabelat e kontrolleve (CSV) dhe rezultatet e analizes (JSON), gjeometria, ndjeshmeria.
08_Figura             Figurat e relacionit dhe pamjet e modelit.

Kodet: SSH EN 1990, 1991, 1992-1-1, 1992-1-2, 1997-1, 1998-1 (DCM), 1998-5.
Studim projektimi: nuk eshte per ndertim pa shqyrtimin dhe nenshkrimin e inxhinierit te licencuar.
"""

if __name__ == "__main__":
    main()
