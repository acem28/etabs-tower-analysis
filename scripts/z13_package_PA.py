"""Assemble the deliverable folder "PA design" (scheme A, pa ndërhyrje në arkitekturë) next to the project:
01_Relacioni (s15), 02_ETABS (final .EDB + .e2k), 03_IFC (z10), 04_DWG_Strukturore (z09), 05_DWG_Armimi (z11),
06_Modeli_3D (s11 HTML), 07_Rezultatet (checks CSV / results JSON + sensitivity + torsion probes),
08_Figura (report figures, architecture overlays, scheme boards), README.txt. Copies only; generators run before.
Usage: uv run python z13_package_PA.py   (self-check: every folder has its files)"""
import json

from s15_report_PA import FINAL as V, SENS, PROBES
import t13_package as T13

ROOT = T13.ROOT
PA = ROOT.parent / "PA design"
T13.V, T13.SENS = V, [*SENS, f"{V}_bk"]


def main():
    PA.mkdir(exist_ok=True)
    T13.copy(ROOT / "model" / f"Tower21_{V}.EDB", PA / "02_ETABS", "TOWER21_PA.EDB")
    T13.copy(ROOT / "model" / f"Tower21_{V}.$et", PA / "02_ETABS", "TOWER21_PA.e2k")
    html = ROOT / "report" / f"TOWER21_3D_{V}.html"
    if html.exists():
        T13.copy(html, PA / "06_Modeli_3D", "TOWER21_PA_3D.html")
    res = PA / "07_Rezultatet"
    for f in sorted((ROOT / "data" / V).glob("*")):
        if f.suffix in (".csv", ".json"):
            T13.copy(f, res)
    T13.copy(ROOT / "data" / "geometry_PA3.json", res, "gjeometria_PA.json")
    (res / "ndjeshmeria_permbledhje.json").write_text(json.dumps(T13.sensitivity_summary(), indent=1), encoding="utf-8")
    probes = {k: json.loads((ROOT / "data" / k / "probe.json").read_text()) for k, *_ in PROBES
              if (ROOT / "data" / k / "probe.json").exists()}
    (res / "provat_e_rrotullimit.json").write_text(json.dumps(probes, indent=1), encoding="utf-8")
    figs = PA / "08_Figura"
    for pat in ("rPA_*.png", f"*{V}*.png", "arch/board_*.png", "arch/ov_*.png"):
        for f in (ROOT / "figures").glob(pat):
            T13.copy(f, figs)
    T13.copy(ROOT / "report" / "Skemat_pa_nderhyrje_TOWER21.pdf", figs)
    (PA / "README.txt").write_text(README, encoding="utf-8")
    for sub in ("01_Relacioni", "02_ETABS", "03_IFC", "04_DWG_Strukturore", "05_DWG_Armimi", "06_Modeli_3D",
                "07_Rezultatet", "08_Figura"):
        assert any((PA / sub).glob("*")), sub
    print({p.name: len(list(p.glob("*"))) for p in sorted(PA.iterdir()) if p.is_dir()})


README = """TOWER 21 - PA design: projekti konstruktiv me skemen A (pa nderhyrje ne arkitekture)
Data: 2026-11-09

01_Relacioni          Relacioni teknik konstruktiv (DOCX, PDF): mbivendosja me arkitekturen, provat, analiza,
                      kontrollet, armimi, llogaritjet hap pas hapi.
02_ETABS              Modeli ETABS 22.5 perfundimtar (TOWER21_PA.EDB). Hapeni ne ETABS dhe ekzekutoni analizen
                      (Run Analysis); ngarkesat, kombinimet dhe seksionet jane brenda. TOWER21_PA.e2k: i njejti
                      model si tekst (File > Import > ETABS .e2k).
03_IFC                Modeli analitik / fizik IFC4 (TOWER21_PA.ifc) per Revit / ArchiCAD / Tekla / BIM viewer:
                      kolona, mure, trare, breza, trare transferues, soleta, themel; veti "PA_Struktura".
04_DWG_Strukturore    K-01 ... K-08: themeli, bodrumet, ±0.00 (trare transferues), +6.47, kati tip, nivelet,
                      tabelat e kolonave dhe mureve. DWG (AutoCAD 2018) dhe DXF; cm, koordinatat e DWG konstruktive.
05_DWG_Armimi         A-01 ... A-06: kolonat, muret, trare te berthames, trare/breza/transferues, themeli, soletat.
06_Modeli_3D          Modeli 3D interaktiv (HTML): hapet me dy klikime ne shfletues.
07_Rezultatet         Tabelat e kontrolleve (CSV), rezultatet (JSON), gjeometria, ndjeshmeria, provat e rrotullimit.
08_Figura             Figurat e relacionit, mbivendosjet me arkitekturen, fletet e skemave.

Kodet: SSH EN 1990, 1991, 1992-1-1, 1992-1-2, 1997-1, 1998-1 (DCM), 1998-5.
Studim projektimi: nuk eshte per ndertim pa shqyrtimin dhe nenshkrimin e inxhinierit te licencuar.
"""

if __name__ == "__main__":
    main()
