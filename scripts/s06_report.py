"""Stage 6: the two Albanian reports, generated from the results in data/fixed and data/asdrawn.
  report/Relacion_Teknik_Konstruktiv_TOWER21.docx/.pdf  - full report, strengthened structure (fixed variant)
  report/Verifikimi_Projektit_Origjinal_TOWER21.docx/.pdf - deficiencies of the DWG structure and why
Usage: uv run python s06_report.py [--no-pdf]"""
import json
import sys
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
import pandas as pd

from actions import sd, se, qp, TB, TC, TD, AG, S, earth_pressure, water_pressure
D_RAFT = 2.50 - 0.05 - 0.022 * 1.5   # raft effective depth (as in s05c)
from report_lib import (new_doc, toc, h, p, bullets, note, table, fig, page_break, to_pdf, yes, f0, f1, f2, f3, OK)

ROOT = Path(__file__).resolve().parents[1]
DATA, FIGS, OUT = ROOT / "data", ROOT / "figures", ROOT / "report"
STORIES = ["K-3", "K-2", "K-1", "K00", "K01"] + [f"K{i:02d}" for i in range(2, 22)]
HEIGHTS = [2.97, 2.98, 2.97, 3.85, 6.47] + [4.90 if i in (10, 17) else 3.50 for i in range(2, 22)]
ELEV = list(np.round(-12.77 + np.cumsum(HEIGHTS), 2))
LEVEL = {"K-3": "Bodrum -4", "K-2": "Bodrum -3", "K-1": "Bodrum -2", "K00": "Bodrum -1", "K01": "Përdhe (dyqane)"}
LEVEL.update({f"K{i:02d}": f"Kati {i - 1}" for i in range(2, 22)})
OBJ = ('"TOWER 21", GODINË BANIMI DHE SHËRBIMI ME 21 KATE MBITOKË DHE 4 KATE NËNTOKË, ME VENDNDODHJE NË '
       'rrugën "<rruga>", BASHKIA TIRANË, ME SUBJEKT ZHVILLUES SHOQËRINË "TOWER21" SH.P.K')
LIC = "Nr. Lic. ________"


def load(variant):
    d = DATA / variant
    r = {k: json.loads((d / f"results_{k}.json").read_text()) for k in ("s03", "s04", "s05b", "s05c")}
    for k in ("check_columns", "check_walls", "check_wall_shear", "check_coupling", "check_beams"):
        r[k] = pd.read_csv(d / f"{k}.csv")
    r["s05d"] = json.loads((DATA / "results_s05d.json").read_text(encoding="utf-8"))
    return r


def order(df, col="story"):
    return df.assign(_o=df[col].map(STORIES.index)).sort_values("_o").drop(columns="_o")


# ------------------------------------------------------------------ figures
def figures(r, tag):
    s4 = r["s04"]
    out = {}
    t = np.linspace(0.0, 4.5, 400)
    plt.figure(figsize=(7.5, 4))
    plt.plot(t, [se(x) for x in t], label="Se elastik (ξ = 5%)")
    plt.plot(t, [sd(x, s4["q"]) for x in t], label=f"Sd projektues, q = {s4['q']:.2f}")
    for name, tt in (("T1,X", s4["T_x"]), ("T1,Y", s4["T_y"]), ("Tθ", s4["T_tors"])):
        plt.axvline(tt, color="grey", ls=":", lw=1)
        plt.text(tt, 0.8, f" {name}={tt:.2f}s", rotation=90, fontsize=7, va="top")
    plt.xlabel("T (s)"), plt.ylabel("S (g)"), plt.grid(alpha=0.3), plt.legend(fontsize=8)
    plt.title("Spektri i reagimit SSH EN 1998-1, tipi 1, trualli C, agR = 0.294 g", fontsize=9)
    out["spectrum"] = FIGS / f"spectrum_{tag}.png"
    plt.tight_layout(), plt.savefig(out["spectrum"], dpi=160), plt.close()

    dr = pd.DataFrame(s4["drifts"])
    zs = {s: ELEV[STORIES.index(s)] for s in STORIES}
    fig_, ax = plt.subplots(1, 3, figsize=(10, 5.2), sharey=True)
    for d, c in (("X", "tab:blue"), ("Y", "tab:red")):
        g = dr[dr["dir"] == d]
        z = [zs[s] for s in g.story]
        ax[0].plot(g.dr_nu_h * 1000, z, "o-", ms=3, color=c, label=d)
        ax[1].plot(g.theta, z, "o-", ms=3, color=c, label=d)
        sh = s4["storey_shear"][d]
        ax[2].plot([sh[s] / 1000 for s in g.story], z, "o-", ms=3, color=c, label=d)
    ax[0].axvline(5.0, color="k", ls="--", lw=1)
    ax[0].set_xlabel("ν·dr/h (‰), kufiri 5‰")
    ax[1].axvline(0.10, color="k", ls="--", lw=1)
    ax[1].set_xlabel("θ, kufiri 0.10")
    ax[2].set_xlabel("V kati (MN)")
    ax[0].set_ylabel("kuota (m)")
    for a in ax:
        a.grid(alpha=0.3), a.legend(fontsize=8)
    plt.tight_layout()
    out["drift"] = FIGS / f"drift_{tag}.png"
    plt.savefig(out["drift"], dpi=160), plt.close()
    return out


# ------------------------------------------------------------------ shared chapters
def cover(doc, title, subtitle, variant_line):
    for _ in range(3):
        doc.add_paragraph()
    p(doc, title, bold=True, size=20, align="center")
    p(doc, subtitle, size=12, align="center")
    doc.add_paragraph()
    p(doc, "OBJEKTI: " + OBJ, bold=True, size=11, align="center")
    doc.add_paragraph()
    p(doc, variant_line, italic=True, size=10, align="center")
    for _ in range(4):
        doc.add_paragraph()
    p(doc, 'POROSITËS: "<zhvilluesi>" sh.p.k', size=11)
    p(doc, f'PËRGATITI: "<STUDIO PROJEKTIMI>" sh.p.k, {LIC}', size=11)
    p(doc, f"Ing. <Inxhinieri i licencuar>, {LIC}", size=11)
    for _ in range(5):
        doc.add_paragraph()
    p(doc, "TIRANË 2026", bold=True, size=12, align="center")
    page_break(doc)


def ch_codes(doc, n):
    h(doc, f"{n}. KODET DHE REFERENCAT")
    p(doc, "Llogaritja është bërë sipas standardeve SSH EN (Eurokodet). Ku Aneksi Kombëtar shqiptar nuk jep "
           "vlerë, janë përdorur vlerat e rekomanduara të EN.")
    table(doc, ["Standardi", "Përmbajtja"], [
        ("SSH EN 1990:2002", "Bazat e projektimit, kombinimet e veprimeve"),
        ("SSH EN 1991-1-1", "Pesha vetjake dhe ngarkesat e shfrytëzimit"),
        ("SSH EN 1991-1-3 / 1-4", "Bora / Era"),
        ("SSH EN 1991-1-7", "Veprime aksidentale, integriteti strukturor"),
        ("SSH EN 1992-1-1", "Projektimi i strukturave prej betoni"),
        ("SSH EN 1992-1-2", "Projektimi ndaj zjarrit i strukturave prej betoni"),
        ("SSH EN 1997-1", "Projektimi gjeoteknik"),
        ("SSH EN 1998-1", "Projektimi sizmik i ndërtesave"),
        ("SSH EN 1998-5", "Themelet, muret mbajtëse dhe aspektet gjeoteknike sizmike"),
        ("SSH EN 206", "Betoni: specifikimi dhe klasat e ekspozimit"),
        ("SSH EN 10080", "Çeliku i armimit")], widths=[4.5, 11.5])
    p(doc, "Dokumente bazë: planimetritë dhe prerjet konstruktive (DWG), të dhënat e projektimit të dorëzuara nga "
           "porositësi (ngarkesat, parametrat sizmikë dhe gjeologjikë, armimet), raporti gjeologo-inxhinierik dhe "
           "raporti i vlerësimit sizmik të sheshit.")


def ch_materials(doc, n):
    h(doc, f"{n}. MATERIALET")
    p(doc, "Klasat e betonit janë C45/55 për elementët vertikalë parësorë sizmikë (kolona, mure të bërthamës) dhe "
           "C35/45 për trarët, soletat, pllakën e themelit dhe muret perimetrale të bodrumit. Klasat në shënimet e "
           "projektit (C35/40, C45/50) nuk janë klasa të SSH EN 206; janë zëvendësuar me klasat standarde më të "
           "afërta në anën e sigurisë.")
    table(doc, ["Elementi", "Klasa", "fck (MPa)", "fcd (MPa)", "fctm (MPa)", "Ecm (MPa)"], [
        ("Kolona; mure të bërthamës nga përdhe e lart", "C45/55", "45", "30.0", "3.8", "36 300"),
        ("Mure të bërthamës në bodrum (varianti i përforcuar)", "C60/75", "60", "40.0", "4.4", "39 100"),
        ("Trarë, soleta, pllaka e themelit, mure bodrumi", "C35/45", "35", "23.3", "3.2", "34 100"),
        ("Beton pastrimi", "C12/15", "-", "-", "-", "-")], widths=[6, 2, 2, 2, 2, 2])
    p(doc, "Pesha volumore e betonit arme 25 kN/m³, ν = 0.2, αT = 1×10⁻⁵ /°C; γc = 1.50 dhe γs = 1.15 edhe në "
           "situatën sizmike (SSH EN 1998-1 §5.2.4). Çeliku B500C (SSH EN 10080, SSH EN 1992-1-1 Aneks C): "
           "fyk = 500 MPa, fyd = 435 MPa, Es = 200 000 MPa, k ≥ 1.15, εuk ≥ 7.5% - klasa C kërkohet për elementët "
           "parësorë sizmikë (SSH EN 1998-1 §5.4.1.1).")
    table(doc, ["Elementi", "Klasa e ekspozimit", "cmin,dur (mm)", "cnom (mm)"], [
        ("Pllaka e themelit (nën ujë)", "XC2", "25", "50"),
        ("Muret e bodrumit, faqja nga dheu", "XC2", "25", "40"),
        ("Kolona, mure të brendshme (deri te stafa)", "XC1", "15", "35"),
        ("Trarë të brendshëm", "XC1", "15", "30"),
        ("Soleta të brendshme / brinjët e kasetave", "XC1", "15", "25 / 30"),
        ("Tarraca, elementë të jashtëm", "XC3", "25", "35")], widths=[7, 3, 3, 3])


def ch_site(doc, n):
    h(doc, f"{n}. KUSHTET GJEOLOGJIKE DHE SIZMIKE TË SHESHIT")
    h(doc, f"{n}.1 Trualli dhe uji nëntokësor", 2)
    p(doc, "Sipas të dhënave të dorëzuara, tabani i themelit mbështetet në shtresën 3, zhavorr i ngjeshur me modul "
           "elasticiteti E = 50 MPa. Poshtë saj (17.0 - 20.5 m nga terreni) ndodhet argjilit/alevrolit i përajruar "
           "me φ' = 24°, c' = 80 kPa, γ = 20.1 kN/m³, Eoed = 19.5 MPa. Niveli i ujërave nëntokësore merret në "
           "-4.50 m nga kuota ±0.00. Kuota e tabanit të pllakës është -15.27 m; nën të vendosen 10 cm beton "
           "pastrimi C12/15 dhe 30 cm zhavorr i ngjeshur (gërmimi deri në -15.67 m).")
    note(doc, "Për shtresën 3 janë përdorur φ' = 35°, c' = 0, γ = 21 kN/m³ (vlera tipike për zhavorr të ngjeshur, të "
              "njëjta me raportin gjeologjik të sheshit fqinj). Të verifikohen me raportin gjeologjik të këtij sheshi.")
    h(doc, f"{n}.2 Parametrat sizmikë", 2)
    table(doc, ["Parametri", "Vlera"], [
        ("Nxitimi referencë në shkëmb agR (TNCR = 475 vjet, PNCR = 10% në 50 vjet)", "0.294 g"),
        ("Vs,30 e matur (MASW)", "234 m/s"),
        ("Kategoria e truallit", "C"),
        ("Tipi i spektrit", "Tipi 1"),
        ("Faktori i truallit S", "1.15"),
        ("TB / TC / TD", "0.20 / 0.60 / 2.00 s"),
        ("Shuarja ξ / faktori η", "5% / 1.00"),
        ("Klasa e rëndësisë / faktori γI", "II / 1.00"),
        ("Nxitimi projektues ag = γI·agR (në model)", "0.294 g"),
        ("Kufiri i poshtëm β", "0.20")], widths=[11, 5])


def ch_basis(doc, n):
    h(doc, f"{n}. PARAMETRAT BAZË TË PROJEKTIMIT")
    p(doc, "Jetëgjatësia projektuese është 50 vjet (SSH EN 1990 Tab. 2.1, kategoria 4). Ndërtesa e banimit me "
           "shërbime në katin përdhe i përket klasës së rëndësisë II (SSH EN 1998-1 §4.2.5, γI = 1.0), klasës së "
           "pasojave CC2 dhe klasës së besueshmërisë RC2 (SSH EN 1990 Aneks B, KFI = 1.0). Me 21 kate mbitokë, "
           "ndërtesa i përket klasës 3 të integritetit strukturor sipas SSH EN 1991-1-7 Tab. A.1 (Kap. 14). "
           "Klasa e duktilitetit: DCM.")


def ch_loads(doc, n, r, fixed):
    h(doc, f"{n}. NGARKESAT LLOGARITËSE NË PROJEKT")
    h(doc, f"{n}.1 Ngarkesat e përhershme (G)", 2)
    waffle = "5.3" if fixed else "4.8"
    table(doc, ["Përbërësi", "Vlera"], [
        ("Pesha vetjake e elementëve (llogaritet automatikisht nga modeli)", "25 kN/m³"),
        (f"Soleta me kasetë h = 40 cm (pllaka {'7' if fixed else '5'} cm, brinjë {'16' if fixed else '15'}/65 cm), "
         "automatikisht", f"≈ {waffle} kN/m²"),
        ("Shtresat mbi soletë (dysheme, izolim, suva)", "2.00 kN/m²"),
        ("Muret ndarëse të brendshme, të shpërndara në soletë", "1.50 kN/m²"),
        ("Tarraca: shtresa, hidroizolim, termoizolim", "2.00 kN/m²"),
        ("Fasada, në perimetrin e soletave", "3.50 kN/m")], widths=[12, 4])
    h(doc, f"{n}.2 Ngarkesat e shfrytëzimit (Q)", 2)
    table(doc, ["Zona", "Kategoria", "Rekomanduar (kN/m²)", "E marrë (kN/m²)", "ψ0 / ψ1 / ψ2"], [
        ("Banesa, ballkone, shkallë", "A", "1.5 - 4.0", "2.0", "0.7 / 0.5 / 0.3"),
        ("Kati përdhe: shërbime / tregti", "C3 / D1", "4.0 - 5.0", "5.0", "0.7 / 0.7 / 0.6"),
        ("Parkim nëntokë (≤ 30 kN), rampa", "F", "1.5 - 2.5; Qk = 20 kN", "2.5", "0.7 / 0.7 / 0.6"),
        ("Tarraca e pashfrytëzueshme", "H", "0.4", "0.4", "0 / 0 / 0")], widths=[5, 2, 3.5, 2.5, 3])
    h(doc, f"{n}.3 Bora dhe era", 2)
    s3 = dict((row[0], row) for row in r["s03"]["reactions"])
    p(doc, f"Bora (SSH EN 1991-1-3): sk = 0.50 kN/m², μ1 = 0.8, s = 0.40 kN/m². Era (SSH EN 1991-1-4): kategoria "
           f"e terrenit III (z0 = 0.3 m), vb,0 = 30 m/s, presioni i pikut në majë qp(79.27 m) = {qp(79.27):.2f} kN/m², "
           f"cf = 1.3. Forca e erës në bazë: {f0(abs(s3['WX'][1]))} kN në drejtimin X (era godet faqen 33.6 m) dhe "
           f"{f0(abs(s3['WY'][2]))} kN në drejtimin Y (faqja 46.9 m). Forcat aplikohen në nyjet e kolonave në çdo "
           "kat. Rasti sizmik është përcaktues për elementët vertikalë.")
    h(doc, f"{n}.4 Presioni i dheut dhe i ujit mbi muret e bodrumit", 2)
    p(doc, f"Muret e bodrumit mbështeten në soletat e çdo kati dhe nuk lejojnë zhvendosje; përdoret presioni në qetësi "
           f"K0 = 0.5, me γ = 20 kN/m³ mbi ujë dhe γ' = 10 kN/m³ nën ujë, mbingarkesë q = 10 kN/m² dhe presion "
           f"hidrostatik nën -4.50 m. Në kuotën -12.77: dheu {earth_pressure(12.77):.1f} kPa + uji "
           f"{water_pressure(12.77):.1f} kPa. Nënpresioni i ujit në tabanin e pllakës (-15.27): "
           f"{10 * (15.27 - 4.5):.1f} kPa. Në situatën sizmike shtohet presioni dinamik i dheut për mure të ngurtë "
           "(SSH EN 1998-5 Aneks E.9) dhe presioni hidrodinamik (E.8), Kap. 11.")
    h(doc, f"{n}.5 Ngarkesat sizmike", 2)
    p(doc, "Veprimi sizmik jepet me spektrin e SSH EN 1998-1 me parametrat e Kap. 4.2 dhe faktorin e sjelljes të "
           "Kap. 9.4. Masa sizmike: G + ψE·Q me ψE = ψ2 (φ = 1.0): 0.3 për banesat, 0.6 për katet C/D/F, 0 për "
           "tarracën dhe borën. Jashtëqendërsia aksidentale ±5% futet në rastet spektrale. Përbërësi vertikal "
           "nuk merret (SSH EN 1998-1 §4.3.3.5.2: avg = 0.26 g > 0.25 g, por ndërtesa nuk ka trarë me hapësirë "
           "≥ 20 m, konsola > 5 m, elementë të paranderur ose kolona mbi trarë).")
    h(doc, f"{n}.6 Veprime të tjera", 2)
    p(doc, "Temperatura, tkurrja dhe zvarritja trajtohen me armim minimal (SSH EN 1992-1-1 §7.3.2) dhe me shirita "
           "vonues betonimi çdo 30 - 40 m në pllakën e themelit, muret dhe soletat e bodrumit (bazamenti ≈ 1 556 m²).")


def ch_combos(doc, n, r):
    h(doc, f"{n}. KOMBINIMI I NGARKESAVE")
    p(doc, "Kombinimet janë ndërtuar sipas SSH EN 1990 §6.4.3 dhe §6.5.3 me koeficientët ψ të Tab. A1.1. Presioni i "
           "dheut dhe i ujit futen si veprime të përhershme (G).")
    amp = r["s04"]["amp_in_model"]
    table(doc, ["Emri", "Kombinimi"], [
        ("ULS1", "1.35 G + 1.5 (Q + QC + QF + QH) + 0.75 S"),
        ("ULS2 (W±)", "1.35 G + 1.5 W + 1.05 (Q + QC + QF)"),
        ("ULS3 (W±)", "1.35 G + 1.5 (Q + QC + QF + QH) + 0.9 W"),
        ("ULS4 (W±)", "1.0 G + 1.5 W (G e favorshme)"),
        ("SEIS-X", "G + 0.3 Q + 0.6 (QC + QF) + Ex + 0.3 Ey"),
        ("SEIS-Y", "G + 0.3 Q + 0.6 (QC + QF) + 0.3 Ex + Ey"),
        ("SLS-CHAR / FREQ / QP", "G + Q + 0.5 S / G + ψ1 Q / G + ψ2 Q")], widths=[4, 12])
    p(doc, "Rezultatet e rasteve spektrale Ex, Ey janë me shenjë ±, prandaj çdo kombinim sizmik përfshin të gjitha "
           f"kombinimet e shenjave. Rastet Ex, Ey përfshijnë koeficientin e efekteve të rendit të dytë "
           f"1/(1 - θ) = {amp:.3f} (Kap. 9.8). Rastet Ex-el, Ey-el (spektri elastik, pa q) përdoren vetëm për "
           "zhvendosjet.")


def ch_analysis(doc, n, r, fixed):
    s4, s3 = r["s04"], r["s03"]
    h(doc, f"{n}. ANALIZA STATIKE DHE DINAMIKE")
    h(doc, f"{n}.1 Kuota e referimit të veprimit sizmik", 2)
    p(doc, "Katet e bodrumit me mure perimetrale beton-arme formojnë një kuti të ngurtë; veprimi sizmik vlerësohet "
           "mbi kuotën ±0.00 (SSH EN 1998-1 §4.2.1.4). Modeli përfshin bodrumin, pllakën e themelit mbi suste dhe "
           "sustat horizontale të dheut, kështu që forcat në elementët e bodrumit dalin nga analiza.")
    h(doc, f"{n}.2 Rregullsia në lartësi (§4.2.3.3)", 2)
    k = s4["storey_stiffness"]
    rows = []
    above = STORIES[4:]
    for i, s in enumerate(above[:-1]):
        rx, ry = k["X"][s] / k["X"][above[i + 1]], k["Y"][s] / k["Y"][above[i + 1]]
        if min(rx, ry) < 0.85 or s in ("K01", "K10", "K17"):
            rows.append((s, LEVEL[s], f2(HEIGHTS[STORIES.index(s)]), f2(rx), f2(ry), f2(1 / min(rx, ry))))
    table(doc, ["Kati", "Niveli", "h (m)", "kX,i / kX,i+1", "kY,i / kY,i+1", "Rritja lart"], rows,
          widths=[1.6, 3.2, 1.6, 2.6, 2.6, 2.6])
    p(doc, f"Ngurtësia anësore e katit llogaritet k = V / (dr / h) nga rastet elastike. Katet me lartësi 4.90 m "
           f"(K10, K17) janë më të buta: ngurtësia rritet {100 * (s4['stiffness_rise_max'] - 1):.0f}% te kati sipër "
           "(kufiri i zakonshëm +10% / -30%, NTC 2018 §7.2.1 si interpretim sasior i §4.2.3.3). Masat ndryshojnë "
           f"gradualisht (raporti maksimal {s4['mass_ratio_max']:.2f} ≤ 1.50, pa tarracën). Ndërtesa është e "
           "parregullt në lartësi; q0 reduktohet me 20% dhe përdoret analiza modale spektrale.")
    h(doc, f"{n}.3 Rregullsia në plan dhe fleksibiliteti në përdredhje (§4.2.3.2)", 2)
    p(doc, f"Rrezet e përdredhjes vlerësohen nga periodat: rx/ls ≈ TY/Tθ = {s4['T_y']:.3f}/{s4['T_tors']:.3f} = "
           f"{s4['rx_ls']:.2f} dhe ry/ls ≈ TX/Tθ = {s4['T_x']:.3f}/{s4['T_tors']:.3f} = {s4['ry_ls']:.2f}. "
           + ("Të paktën njëri raport është < 1.0, prandaj sistemi është fleksibël në përdredhje (§4.2.3.2(6)) "
              "dhe i parregullt në plan." if s4["torsionally_flexible"] else
              "Të dy raportet janë ≥ 1.0: sistemi nuk është fleksibël në përdredhje."))
    if fixed:
        p(doc, "Bërthama është kompakte (≈ 12 × 8 m) në një plan trefletësh ≈ 47 × 34 m, pa mure në perimetër; "
               "rezistenca në përdredhje vjen kryesisht nga bërthama dhe ramat e sheshta me kolona.")
    h(doc, f"{n}.4 Klasifikimi i sistemit dhe faktori i sjelljes", 2)
    table(doc, ["Hapi", "Vlera"], [
        ("Pjesa e forcës prerëse në bazë që marrin muret (X / Y)",
         f"{100 * s4['wall_share']['X']:.0f}% / {100 * s4['wall_share']['Y']:.0f}%"),
        ("Sistemi (Tab. 5.1)", "Sistem fleksibël në përdredhje" if s4["torsionally_flexible"] else s4["system"]),
        ("q0 bazë, DCM", f2(s4["q0"])),
        ("kw", f2(s4["kw"])),
        ("Reduktim për parregullsi në lartësi", "× 0.8" if not s4["regular_in_elevation"] else "× 1.0"),
        ("q i përdorur në model", f2(s4["q"]))], widths=[11, 5])
    h(doc, f"{n}.5 Spektri projektues", 2)
    fig(doc, FIGS / f"spectrum_{'fixed' if fixed else 'asdrawn'}.png", "Spektri elastik dhe projektues", width=14)
    h(doc, f"{n}.6 Modet e lëkundjeve", 2)
    md = pd.DataFrame(s4["modes"]).head(10)

    def form(row):
        big = max(("Translative X", row.UX), ("Translative Y", row.UY), ("Rrotulluese", row.RZ), key=lambda x: x[1])
        return big[0]
    table(doc, ["Moda", "T (s)", "UX", "UY", "RZ", "ΣUX", "ΣUY", "ΣRZ", "Forma"],
          [(int(x.Mode), f3(x.Period), f"{100 * x.UX:.1f}%", f"{100 * x.UY:.1f}%", f"{100 * x.RZ:.1f}%",
            f"{100 * x.SumUX:.1f}%", f"{100 * x.SumUY:.1f}%", f"{100 * x.SumRZ:.1f}%", form(x)) for x in md.itertuples()],
          widths=[1.2, 1.5, 1.5, 1.5, 1.5, 1.6, 1.6, 1.6, 3])
    last = s4["modes"][-1]
    p(doc, f"Me 60 mode Ritz masa kumulative arrin {100 * last['SumUX']:.1f}% (X), {100 * last['SumUY']:.1f}% (Y) "
           f"dhe {100 * last['SumRZ']:.1f}% (RZ) e masës totale të modelit (përfshirë bodrumin), mbi 90% të kërkuar.")
    h(doc, f"{n}.7 Forca prerëse në bazë", 2)
    table(doc, ["Madhësia", "X", "Y"], [
        ("W mbi ±0.00 (kN)", f0(s4["W_above"]), f0(s4["W_above"])),
        ("T1 (s)", f3(s4["T_x"]), f3(s4["T_y"])),
        ("Sd(T1) (g)", f"{sd(s4['T_x'], s4['q']):.4f}", f"{sd(s4['T_y'], s4['q']):.4f}"),
        ("Fb, metoda e forcave anësore (kN)", f0(s4["Fb_X"]), f0(s4["Fb_Y"])),
        ("V në bazë nga analiza modale, mbi ±0.00 (kN)", f0(s4["V_base"]["X"]), f0(s4["V_base"]["Y"])),
        ("Raporti modale / Fb", f2(s4["ratio_modal_LFM_X"]), f2(s4["ratio_modal_LFM_Y"])),
        ("V / W", f"{100 * s4['V_base']['X'] / s4['W_above']:.1f}%", f"{100 * s4['V_base']['Y'] / s4['W_above']:.1f}%")],
        widths=[9, 3.5, 3.5])
    p(doc, "Vlerat janë para koeficientit 1/(1-θ). Kontrolli i peshës: reaksioni vertikal i modelit për peshën "
           "vetjake dhe ngarkesat e shtuara përputhet me llogaritjen e dorës (Shtojca A).")
    h(doc, f"{n}.8 Driftet, efektet e rendit të dytë dhe përmbysja", 2)
    fig(doc, FIGS / f"drift_{'fixed' if fixed else 'asdrawn'}.png",
        "Driftet ndërkatëshe ν·dr/h, koeficienti θ dhe forcat prerëse të kateve", width=16)
    ov = s4["overturning"]
    amp_ok = s4["amp_required"] is not None and s4["amp_in_model"] >= s4["amp_required"] - 1e-3
    table(doc, ["Kontrolli", "Rezultati", "Kufiri", "Plotësohet"], [
        ("Drifti ndërkatësh ν·dr/h, max (ν = 0.5, dr nga spektri elastik)", f"{1000 * s4['drift_max']:.1f}‰",
         "5.0‰ (elementë jo-strukturorë të brishtë)", yes(s4["drift_max"] <= 0.005)),
        ("Koeficienti θ = Ptot·dr / (Vtot·h), max", f3(s4["theta_max"]), "0.10; 0.10-0.20 me 1/(1-θ); ≤ 0.30",
         yes(s4["theta_max"] <= 0.3 and amp_ok)),
        ("Koeficienti 1/(1-θ) në model", f3(s4["amp_in_model"]),
         f"≥ {s4['amp_required']:.3f}" if s4["amp_required"] else "-", yes(amp_ok)),
        ("Përmbysja X: Mp / Ma", f2(ov["X"]["ratio"]), "≥ 1.5", yes(ov["X"]["ratio"] >= 1.5)),
        ("Përmbysja Y: Mp / Ma", f2(ov["Y"]["ratio"]), "≥ 1.5", yes(ov["Y"]["ratio"] >= 1.5))],
        widths=[7, 2.5, 4.5, 2], status_col=3)
    p(doc, f"Momenti stabilizues llogaritet me peshën G + ψ2Q minus nënpresionin e ujit ({f0(s4['W_net_raft'])} kN) "
           "rreth skajit të pllakës më afër qendrës.")
    h(doc, f"{n}.9 Elementët jo-strukturorë", 2)
    p(doc, "Muret ndarëse dhe mbushëse prej tulle nuk futen në model; lidhen me kolonat dhe trarët me ankera çdo "
           "50 - 60 cm dhe brez beton-arme në mes për mure mbi 4 m (katet 4.90 m dhe 6.47 m). Parapetet llogariten "
           "me Fa = Sa·Wa·γa/qa (§4.3.5.2), γa = 1.0, qa = 1.0; në majë Sa ≈ S·α·2.5 = 0.85, pra Fa ≈ 0.85 Wa. "
           "Fasada lidhet me soletat për të njëjtën forcë.")


# ------------------------------------------------------------------ design chapter (fixed)
def ch_design(doc, n, r):
    h(doc, f"{n}. PROJEKTIMI I ELEMENTËVE")
    p(doc, "Elementët parësorë sizmikë projektohen për klasën DCM (SSH EN 1998-1 Kap. 5.4). Kolonat dhe trarët "
           "projektohen me modulin e projektimit të betonit të ETABS (Eurocode 2-2004, CEN, 'DC Medium'), "
           "bërthama dhe themelet me kontrolle të veçanta të dokumentuara më poshtë.")
    # walls
    h(doc, f"{n}.1 Bërthama (muret dhe trarët e lidhjes)", 2)
    w, sh = order(r["check_walls"]), order(r["check_wall_shear"])
    p(doc, "Bërthama përbëhet nga katër kuti: A (W1-W4), B (W5-W7, W10, W11), C (W12-W15) dhe D (W16). Në përkulje "
           "dhe forcë normale çdo kuti projektohet si prerje e përbërë (SSH EN 1998-1 §5.4.3.4), me kontroll biaksial "
           "sipas SSH EN 1992-1-1 (5.39) dhe prerje me fibra (parabolë-drejtkëndësh sipas SSH EN 1992-1-1 Tab. 3.1: εcu2 = 3.5‰, për C60/75 2.9‰). Për çdo kombinim "
           "sizmik merren vlerat ekstreme të N, M2, M3 (në anën e sigurisë). Momenti projektues në lartësi merret "
           "me mbështjellësen lineare të zhvendosur me hcr (§5.4.2.4(5)). Forca prerëse VEd' = 1.5 VEd (§5.4.2.4(7)) "
           "ndahet te muret paralele me drejtimin, në raport me sipërfaqen; armimi horizontal llogaritet me "
           "pjerrësinë më të madhe të lejuar të shiritave 1 ≤ cot θ ≤ 2.5 (SSH EN 1992-1-1 §6.2.3).")
    zones = [("K-3", "K00", "Bodrum"), ("K01", "K09", "Përdhe - Kati 8"), ("K10", "K17", "Kati 9 - 16"),
             ("K18", "K21", "Kati 17 - 20")]
    rows = []
    for box in "ABCD":
        for a, b, name in zones:
            z = w[(w.box == box) & w.story.map(lambda s: STORIES.index(a) <= STORIES.index(s) <= STORIES.index(b))]
            rho = z.rho_b.max()
            rows.append((box, name, f2(z.nu_d.max()), "> 4%" if z.rho_b.isna().any() else f"{100 * rho:.1f}%",
                         f0(z.N_max.max()), f0(z.N_min.min()), f0(z.M3.max()), yes(z.ok.all())))
    table(doc, ["Kutia", "Zona", "νd max", "ρ skajor", "N max (kN)", "N min (kN)", "M3 max (kNm)", "Plotësohet"],
          rows, widths=[1.3, 3.2, 1.6, 1.8, 2.2, 2.2, 2.4, 1.8], status_col=7)
    p(doc, "ρ skajor = armimi gjatësor i nevojshëm në elementët skajorë (gjatësi lc = max(0.15 lw; 1.5 bw) në çdo "
           "skaj muri, kufiri 4%), pranë armimit të shpirtit Ø22/16 në dy faqe. νd ≤ 0.40 (§5.4.3.4.1(2)).")
    rows = []
    for wall, g in sh.groupby("wall", sort=False):
        i = (g.V_ed / g.VRd_max).idxmax()
        x = g.loc[i]
        rows.append((wall, f"{100 * x.t:.0f}", f2(x.lw), x.story, f0(x.V_ed), f0(x.VRd_max), f1(g.Asw_req.max()),
                     g.loc[g.Asw_req.idxmax(), "web"], yes(g.ok.all())))
    rows.sort(key=lambda t: int(t[0][1:]))
    table(doc, ["Muri", "t (cm)", "lw (m)", "Kati kritik", "VEd' (kN)", "VRd,max (kN)", "Asw,h (cm²/m)",
                "Armimi horiz.", "Plotësohet"], rows, widths=[1.2, 1.2, 1.3, 1.6, 1.9, 2.1, 2.0, 2.2, 1.8],
          status_col=8)
    cp = order(r["check_coupling"])
    rows = []
    for lab, g in cp.groupby("label", sort=False):
        x = g.loc[g.V_ed.idxmax()]
        kind = "lidhje e nyjëzuar" if x.h < 0.6 else "tra lidhës"
        rows.append((lab, kind, f"{100 * x.b:.0f}×{100 * x.h:.0f}", f2(x.L), f0(x.V_ed),
                     "konvencional" if g.conv_ok.all() else
                     f"diagonal {int(g.loc[g.Asi_diag.idxmax(), 'n32_diag'])}Ø{int(g.loc[g.Asi_diag.idxmax(), 'phi_diag'])}",
                     yes(g.ok.all())))
    rows.sort(key=lambda t: int(t[0][1:]))
    table(doc, ["Trau", "Tipi", "b×h (cm)", "L (m)", "VEd max (kN)", "Armimi", "Plotësohet"], rows,
          widths=[1.5, 3.3, 2.0, 1.4, 2.2, 3.6, 2.0], status_col=6)
    p(doc, "Trarët lidhës mbi hapjet e dyerve brenda kutive projektohen me armim diagonal (SSH EN 1998-1 §5.5.3.5): "
           "VEd ≤ 2·Asi·fyd·sin α; çdo diagonale mbështillet me stafa Ø10/10 dhe ankorohet 1.5 lbd në mur. Ngurtësia "
           "e tyre në model është 0.2 EI (trarë të thellë me armim diagonal). Trarët që lidhin kuti të ndryshme "
           "përmes hollit dhe te muri W16 (T-2sh, T-ash3a/b, T-sh2a/b/c/d) janë lidhje të nyjëzuara: mbajnë "
           "ngarkesa vertikale dhe forcat e transmetuara nga soleta, të kontrolluara në distancën d nga mbështetja "
           "(SSH EN 1992-1-1 §6.2.1(8)); kutia D (W16) punon si mur i veçuar.")
    # columns
    h(doc, f"{n}.2 Kolonat", 2)
    c = order(r["check_columns"])
    table(doc, ["Kati", "Ø (cm)", "NEd ULS (kN)", "νd", "As,nev (cm²)", "Armimi", "ρ", "Stafa (spirale + 2)",
                "ωwd nev / ωwd", "Plotësohet"],
          [(x.story, f"{100 * x.D:.0f}", f0(x.N_ULS), f2(x.nu_d), f1(x.As_req), f"{int(x.n32)}Ø32",
            f"{100 * x.rho:.1f}%", x.trans, f"{x.omega_req:.3f} / {x.omega_prov:.3f}", yes(x.ok))
           for x in c.itertuples()], widths=[1.2, 1.1, 1.9, 1.1, 1.7, 1.6, 1.2, 2.2, 2.3, 1.7], size=7.5, status_col=9)
    p(doc, "νd = NEd/(Ac·fcd) ≤ 0.65 (§5.4.3.2.1(3)). Mbështjellja: α·ωwd ≥ 30 μφ νd εsy,d bc/b0 - 0.035, me "
           "μφ = 2q0 - 1 (§5.4.3.2.2(8)), ωwd ≥ 0.08. Zona kritike lcr = max(D; lcl/6; 0.45 m); në katin përdhe "
           "(6.47 m) dhe në katet 4.90 m stafat e zonës kritike vazhdojnë në gjithë lartësinë. Shufrat xhuntohen "
           "jashtë zonave kritike.")
    # beams
    h(doc, f"{n}.3 Trarët", 2)
    b = r["check_beams"]
    bad = b[~b.ok]
    p(doc, "Përdredhja në trarët e sheshtë vjen nga pajtueshmëria me soletën (jo nga ekuilibri), prandaj sipas "
           "SSH EN 1992-1-1 §6.3.1(2) nuk llogaritet në ULS; vendosen stafa të mbyllura dhe armim gjatësor anësor "
           "minimal (§9.2.3).")
    p(doc, f"Trarët e sheshtë 70×40 projektohen me ETABS (EC2, DCM). Armimi i nevojshëm: lart mesatarisht "
           f"{b.AsTop.median():.0f} cm², 95% e trarëve ≤ {b.AsTop.quantile(0.95):.0f} cm², maksimumi "
           f"{b.AsTop.max():.0f} cm²; poshtë maksimumi {b.AsBot.max():.0f} cm². Forca prerëse projektuese nga "
           "momentet kapacitive VEd = VG+ψ2Q ± (MRb,1 + MRb,2)/lcl; zona kritike lcr = hw, stafa s ≤ min(hw/4; 24 dbw; "
           "225; 8 dbL).")
    if len(bad):
        note(doc, "Trarët që nuk plotësojnë kontrollin e ETABS: " + ", ".join(f"{x.Label} ({x.Story})" for x in
                                                                           bad.itertuples())
             + ". Shkaku: përdredhja + forca prerëse në tra të sheshtë 70×40 pranë bërthamës. Zgjidhja: prerje 70×60 "
               "(e varur 20 cm) ose zonë e plotë e soletës përreth; të kontrollohet në fazën e detajimit.")
    h(doc, f"{n}.4 Nyjat dhe hierarkia e rezistencave", 2)
    p(doc, "Në sistemin me mure kushti ΣMRc ≥ 1.3 ΣMRb nuk është i detyrueshëm (§5.2.3.3(2)); stafat e kolonës "
           "vazhdojnë në nyje me hapin e zonës kritike.")
    # slabs
    h(doc, f"{n}.5 Soletat", 2)
    sl = r["s05c"]["slabs"]
    rows = []
    for st, x in sl.items():
        if x["type"] == "SL-20":
            rows.append((st, "20 cm e plotë", f1(x["M_bot"]), f1(x["M_top"]),
                         f"{x['As_bot']:.1f} / {x['As_top']:.1f} cm²/m", f"{x['V']:.0f} / {x['VRd_c']:.0f}",
                         f"{x['links']:.1f}" if x["links"] else "-", yes(x["ok"])))
        else:
            rows.append((st, "kasetë 40 cm", f1(x["M_bot"]), f1(x["M_top"]),
                         f"{x['As_bot_rib']:.1f} / {x['As_top_rib']:.1f} cm²/brinjë",
                         f"{x['V']:.0f} / {x['VRd_c_solid']:.0f}", f"{x['links']:.1f}" if x["links"] else "-",
                         yes(x["ok"])))
    table(doc, ["Kati", "Soleta", "M+ (kNm/m)", "M- (kNm/m)", "As poshtë / lart", "VEd / VRd,c (kN/m)",
                "Lidhëse (cm²/m²)", "Plotësohet"], rows, widths=[1.2, 2.3, 1.8, 1.8, 3.8, 2.4, 1.9, 1.7],
          status_col=7)
    wf = [x for x in sl.values() if x["type"] != "SL-20"]
    if wf:
        x = max(wf, key=lambda y: y["V_rib"])
        p(doc, f"Forca prerëse e soletave: vlerat në tabelë (percentili 99) janë pranë mureve, kolonave dhe trarëve, "
               f"ku soleta është e plotë; aty ku VEd > VRd,c vendosen lidhëse (cot θ = 2.5), me VEd < VRd,max. "
               f"Në brinjët e kasetës, në skajin e zonës së plotë, VEd = q·L/2·0.65 = {x['V_rib']:.0f} kN për brinjë "
               f"(L = {x['L_max']:.1f} m) kundrejt VRd,c = {x['VRd_c_rib']:.0f} kN pa stafa dhe VRd,s = "
               f"{x['VRd_s_rib']:.0f} kN me stafa Ø8/20 me dy degë; stafat Ø8/20 vendosen në të gjitha brinjët.")
    def pick(a_req, options):
        return next((name for name, a in options if a >= a_req), options[-1][0] + " (+ shtesë)")
    mesh = [(f"Ø{d}/{s}", np.pi * d ** 2 / 4 / s) for d, s in ((10, 16), (12, 16), (12, 12.5), (14, 12.5),
                                                                       (16, 12.5), (16, 10), (20, 10))]
    ribs = [(f"2Ø{d}", 2 * np.pi * d ** 2 / 4 / 100) for d in (12, 14, 16, 20, 25)]
    s20 = [x for x in sl.values() if x["type"] == "SL-20"]
    waf = [x for x in sl.values() if x["type"] != "SL-20"]
    txt = ("Vlerat janë percentili 99 i mbështjellëses ULS (Wood-Armer), për të përjashtuar majat numerike në "
           "nyjet e kolonave dhe të mureve. ")
    if s20:
        ab, at = max(x["As_bot"] for x in s20), max(x["As_top"] for x in s20)
        txt += (f"Soleta 20 cm: poshtë {pick(ab, mesh)} në dy drejtimet (As,nev {ab:.1f} cm²/m), lart rrjetë "
                f"Ø12/16 me shtesa mbi trarë dhe mure deri {pick(at, mesh)} (As,nev {at:.1f} cm²/m). ")
    if waf:
        ab, at = max(x["As_bot_rib"] for x in waf), max(x["As_top_rib"] for x in waf)
        mu = max(x["mu_top_rib"] for x in waf)
        txt += (f"Kaseta: {pick(ab, ribs)} poshtë në çdo brinjë (As,nev {ab:.1f} cm²), lart {pick(at, ribs)} për "
                f"brinjë (As,nev {at:.1f} cm²) dhe rrjetë Ø8/20 në pllakën e sipërme; "
                + ("rreth kolonave dhe mureve zona e plotë (pa mbushje) 1.0 - 1.5 m, sepse μ i brinjës në moment "
                   f"negativ arrin {mu:.2f} > 0.295." if mu > 0.295 else
                   "rreth kolonave dhe mureve zona e plotë (pa mbushje) për forcën prerëse."))
    p(doc, txt)
    # anchorage
    h(doc, f"{n}.6 Gjatësitë e ankorimit dhe të xhuntimit", 2)
    an = r["s05d"]["anchorage"]
    table(doc, ["Ø (mm)", "lbd C35/45 (cm)", "l0 C35/45 (cm)", "lbd C45/55 (cm)", "l0 C45/55 (cm)",
                "lbd C35/45 lidhje e dobët (cm)"],
          [(x["phi"], x["C35/45"][0], x["C35/45"][1], x["C45/55"][0], x["C45/55"][1], x["C35/45 poor bond"])
           for x in an], widths=[1.6, 2.6, 2.6, 2.6, 2.6, 3.6])
    p(doc, "SSH EN 1992-1-1 §8.4 dhe §8.7: lidhje e mirë, σsd = fyd, α1-α5 = 1.0; xhuntim 50% në një prerje "
           "(α6 = 1.4).")


def ch_foundation(doc, n, r):
    f, bw = r["s05c"]["raft"], r["s05c"]["basement_wall"]
    h(doc, f"{n}. THEMELET")
    h(doc, f"{n}.1 Përshkrimi", 2)
    p(doc, "Themeli është pllakë beton-arme C35/45 me trashësi 250 cm nën gjithë bazamentin (≈ 1 556 m²), me tabanin "
           "në -15.27 m, mbi shtresën 3 (zhavorr i ngjeshur). Pllaka modelohet me elemente shell të trasha mbi suste "
           "Winkler ks = 20 000 kN/m³ (kufiri i poshtëm, për momentet maksimale).")
    h(doc, f"{n}.2 Presionet në taban dhe kapaciteti mbajtës", 2)
    ra = min(f["R_A_layer3"], f["R_A_layer4"])
    table(doc, ["Situata", "p max (kPa)", "p min (kPa)", "R/A' (kPa)", "Plotësohet"], [
        ("SLS karakteristike", f0(f["p_SLS-CHAR"]["max"]), f0(f["p_SLS-CHAR"]["min"]), "-", "-"),
        ("ULS (mbështjellëse)", f0(f["p_ENV-ULS"]["max"]), f0(f["p_ENV-ULS"]["min"]), f0(ra),
         yes(f["p_ENV-ULS"]["max"] <= ra)),
        ("Sizmike (mbështjellëse)", f0(f["p_ENV-SEIS"]["max"]), f0(f["p_ENV-SEIS"]["min"]), f0(ra),
         yes(f["p_ENV-SEIS"]["max"] <= ra))], widths=[5, 2.6, 2.6, 2.6, 2.4], status_col=4)
    p(doc, f"Kapaciteti mbajtës sipas SSH EN 1997-1 Aneks D, kushte të drenuara, DA1-C2 (γφ' = γc' = 1.25), "
           f"B' ≈ 30 m, L' ≈ 45 m, mbingarkesa efektive në taban q' ≈ {20 * 4.5 + 11 * 10.77:.0f} kPa: shtresa 3 "
           f"R/A' = {f0(f['R_A_layer3'])} kPa; kontrolli me parametrat e shtresës 4 (2 m më poshtë) "
           f"R/A' = {f0(f['R_A_layer4'])} kPa. Presione negative (shkëputje) "
           + ("nuk ka." if f["p_ENV-SEIS"]["min"] >= 0 else
              f"deri {f0(-f['p_ENV-SEIS']['min'])} kPa shfaqen lokalisht në kombinimet sizmike; në këto zona "
              "vendoset rrjetë e plotë lart dhe poshtë."))
    h(doc, f"{n}.3 Uljet", 2)
    p_eff0 = 20 * 4.5 + 11.0 * (15.27 - 4.5)          # effective overburden removed at the raft underside
    s_ok = f["settle_mm"]["max"] <= 50
    p(doc, f"Me ks = 20 000 kN/m³ ulja e pllakës nën G + ψ2Q del {f['settle_mm']['max']:.0f} mm (maksimumi) dhe "
           f"{f['settle_mm']['min']:.0f} mm (minimumi), kufiri 50 mm - {'plotësohet' if s_ok else 'NUK plotësohet'}; "
           f"ulja diferenciale {f['settle_mm']['max'] - f['settle_mm']['min']:.0f} mm. Presioni mesatar efektiv në "
           f"taban (pas nënpresionit) është {f['p_mean_QP']:.0f} kPa, ndërsa gërmimi heq ≈ {p_eff0:.0f} kPa presion "
           "efektiv: themeli është pothuajse i kompensuar, prandaj uljet reale do të jenë më të vogla se vlerat e "
           "modelit Winkler.")
    h(doc, f"{n}.4 Armimi i pllakës", 2)
    table(doc, ["Madhësia", "Poshtë", "Lart"], [
        ("Momenti projektues max, Wood-Armer (kNm/m)", f0(f["M_bot"]), f0(-f["M_top"])),
        ("As e nevojshme max (cm²/m)", f1(f["As_req_bot"]), f1(f["As_req_top"])),
        ("As e nevojshme, percentili 95 (cm²/m)", f1(f["As_req_bot_p95"]), f1(f["As_req_top_p95"])),
        ("As,min = 0.26 fctm/fyk·b·d (cm²/m)", f1(f["As_min"]), f1(f["As_min"])),
        ("Pjesa e pllakës ku As,nev > As,min", f"{100 * f['frac_bot_over_min']:.0f}%",
         f"{100 * f['frac_top_over_min']:.0f}%")], widths=[8, 4, 4])
    base = 2 * 3.80 / 0.16
    extras = [("Ø25/16", 30.7), ("Ø25/10", 49.1), ("Ø32/10", 80.4), ("2 shtresa Ø32/10", 160.8),
              ("2 shtresa Ø32/8", 201.1), ("3 shtresa Ø32/8", 301.6)]
    add = lambda need: next((nm for nm, a in extras if a >= need), "> 3 shtresa Ø32/8")
    txt = (f"Armimi bazë: dy rrjeta Ø22/16 poshtë dhe dy lart ({base:.1f} cm²/m për drejtim e për faqe, ≥ As,min = "
           f"{f['As_min']:.1f} cm²/m); rrjeta e tretë e shënimeve bëhet rrjeta e dytë në çdo faqe. ")
    for face, a_max, a95, frac in (("poshtë", f["As_req_bot"], f["As_req_bot_p95"], f["frac_bot_over_min"]),
                                   ("lart", f["As_req_top"], f["As_req_top_p95"], f["frac_top_over_min"])):
        if a_max > base:
            txt += (f"Faqja {face}: As,nev deri {a_max:.0f} cm²/m nën muret e bërthamës (percentili 95: {a95:.0f} "
                    f"cm²/m; {100 * frac:.0f}% e pllakës kërkon > As,min) - shtesë {add(a_max - base)} në zonën nën "
                    f"bërthamë dhe {add(max(a95 - base, 0.1))} në brezin rreth saj, sipas kontureve të momenteve. ")
    p(doc, txt if len(txt) > 200 else txt + "Armimi bazë mbulon kudo momentet projektuese.")
    h(doc, f"{n}.5 Forca prerëse dhe çpimi", 2)
    vmax_r = 0.9 * D_RAFT * 0.6 * (1 - 35 / 250) * 35 / 1.5 * 1e3 / 2.9
    link = lambda v: v / (0.9 * D_RAFT * 434.8e3 * 2.5) * 1e4
    grids = [("Ø16/30×30", 2.01 / 0.09), ("Ø16/25×25", 2.01 / 0.0625), ("Ø20/25×25", 3.14 / 0.0625),
             ("Ø20/20×20", 3.14 / 0.04)]
    gpick = lambda need: next((nm for nm, a in grids if a >= need), "Ø25/20×20")
    p(doc, f"Forca prerëse për njësi gjatësie: percentili 99 = {f0(f['V_p99'])} kN/m, maksimumi lokal "
           f"{f0(f['V_max'])} kN/m (nyjet e lidhjes me muret), ndërsa VRd,c ≈ {f0(f['VRd_c'])} kN/m dhe VRd,max = "
           f"{f0(vmax_r)} kN/m (cot θ = 2.5) - {'plotësohet' if f['V_max'] <= vmax_r else 'NUK plotësohet'}. "
           f"Në zonat ku VEd > VRd,c (rreth bërthamës) vendosen lidhëse: {link(f['V_p99']):.1f} cm²/m² → "
           f"{gpick(link(f['V_p99']))}, dhe pranë mureve {link(f['V_max']):.1f} cm²/m² → {gpick(link(f['V_max']))}.")
    c = r["check_columns"]
    i = c.N_ULS.idxmax()
    d_r, dcol, n_ed = 2.42, c.D[i], c.N_ULS[i]
    u1 = np.pi * (dcol + 4 * d_r)
    v_ed = n_ed / (u1 * d_r) / 1e3
    rho = 2 * 3.80 / 0.16 / 1e4 / d_r
    k_ = min(1 + np.sqrt(0.2 / d_r), 2.0)
    v_rd = max(0.12 * k_ * (100 * rho * 35) ** (1 / 3), 0.035 * k_ ** 1.5 * 35 ** 0.5)
    p(doc, f"Çpimi nën kolonën më të ngarkuar (Ø{100 * dcol:.0f}, NEd = {f0(n_ed)} kN, d = {d_r} m), "
           f"§6.4.4(2): edhe pa reduktimin nga reaksioni i dheut, në perimetrin u1 = {u1:.1f} m (2d) "
           f"vEd = {v_ed:.2f} MPa {'<' if v_ed < v_rd else '>'} vRd,c = {v_rd:.2f} MPa; në perimetrat më afër "
           "kolonës rezistenca rritet me 2d/a dhe reaksioni i dheut brenda perimetrit e zvogëlon forcën. "
           + ("Nuk nevojitet armim çpimi." if v_ed < v_rd else "Nevojitet armim çpimi."))
    h(doc, f"{n}.6 Kontrolli ndaj ngritjes nga uji (UPL)", 2)
    react = {row[0]: row[3] for row in r["s03"]["reactions"]}
    g_perm = sum(react[k] for k in ("G", "Gs", "Gm", "GR", "Gf"))
    u = -react["HW"]                     # uplift on the raft (the lateral water pressures cancel)
    p(doc, f"Nënpresioni në taban {107.7:.1f} kPa mbi sipërfaqen e pllakës jep U = {f0(u)} kN (reaksioni i rastit HW "
           f"në model). Pesha e përhershme (G, pa ngarkesat e shfrytëzimit) = {f0(g_perm)} kN; "
           f"G,stb,d = 0.9 × G = {f0(0.9 * g_perm)} kN {'>' if 0.9 * g_perm > u else '<'} V,dst,d = 1.0 × U - "
           f"{'plotësohet' if 0.9 * g_perm > u else 'NUK plotësohet'} (SSH EN 1997-1 §2.4.7.4). Gjatë ndërtimit, "
           f"para se pesha të kalojë U/0.9 ≈ {f0(u / 0.9)} kN, niveli i ujit mbahet i ulur me drenazh.")
    h(doc, f"{n}.7 Muret e bodrumit", 2)
    w30 = bw["t30"]
    table(doc, ["Madhësia (hapësira e poshtme -12.77 / -9.80, t = 30 cm)", "Vlera"], [
        ("Presioni statik në bazë (dhe K0 + ujë)", f"{w30['p_stat']:.0f} kPa"),
        ("Presioni sizmik (E.9 mur i ngurtë + E.8 hidrodinamik)", f"{w30['p_seis']:.0f} kPa"),
        ("Ngarkesa projektuese max (ULS 1.35×statik / sizmik)", f"{w30['w_uls']:.0f} / {w30['w_seis']:.0f} kPa"),
        ("MEd ≈ wL²/10", f"{w30['M_ed']:.0f} kNm/m"),
        ("As nga ULS / nga çarja wk ≤ 0.2 mm (σs ≤ 200 MPa)", f"{w30['As_uls']:.1f} / {w30['As_sls']:.1f} cm²/m"),
        ("VEd në d nga mbështetja / VRd,c", f"{w30['V_ed']:.0f} / {w30['VRd_c']:.0f} kN/m"),
        ("Lidhëse të nevojshme (cot θ = 2.5)", f"{w30['links']:.1f} cm²/m²"),
        ("VRd,max", f"{w30['VRd_max']:.0f} kN/m")], widths=[11, 5])
    bars = [(f"Ø{d}/{sp}", np.pi * d ** 2 / 4 / sp) for d, sp in
            ((12, 15), (16, 15), (16, 12), (20, 15), (20, 12), (20, 10), (20, 9), (25, 12), (25, 10), (25, 8))]
    pick = lambda a: next((nm for nm, av in bars if av >= a), "Ø25/7")
    a_out, a_in = w30["As"], w30["As"] * 10 / 14          # supports (wL2/10, earth face) / span (wL2/14, inner face)
    links = w30["links"]
    p(doc, f"Armimi i hapësirës së poshtme (bodrum -4 dhe -3): vertikal {pick(a_out)} në faqen nga dheu (mbështetjet, "
           f"As = {a_out:.1f} cm²/m) dhe {pick(a_in)} në faqen e brendshme (hapësira, M ≈ wL²/14, As = {a_in:.1f} "
           f"cm²/m), horizontal Ø12/15 në dy faqet"
           + (f", lidhëse Ø10 në rrjetë 25×20 cm ({4 * 0.785 / 0.20:.1f} cm²/m² ≥ {links:.1f})" if links > 0 else "")
           + ". Në katet -2 dhe -1 presioni është më i vogël; armimi zvogëlohet sipas të njëjtës skemë. Bodrumi "
             "hidroizolohet nga jashtë në pllakë dhe në mure.")


def ch_fire(doc, n, r, variant):
    h(doc, f"{n}. REZISTENCA NDAJ ZJARRIT DHE INTEGRITETI STRUKTUROR")
    p(doc, "Klasa e kërkuar e rezistencës ndaj zjarrit është R120 (ndërtesë banimi mbi 28 m me parkim nëntokë). "
           "Kontrolli bëhet me vlerat tabelare të SSH EN 1992-1-2 Kap. 5 (μfi = 0.7 në anën e sigurisë); distanca e "
           "boshtit të shufrave a = cnom + Ø stafës + Ø/2.")
    table(doc, ["Elementi", "Kërkesa R120 (b / a, mm)", "Në projekt (b / a, mm)", "Plotësohet"],
          [(x["element"], x["req"], x["prov"], yes(x["ok"])) for x in r["s05d"][variant]],
          widths=[7, 3.4, 3.4, 2.2], status_col=3)
    t = r["s05d"]["ties"]
    p(doc, "Integriteti strukturor (SSH EN 1991-1-7 Aneks A, klasa 3: lidhje si për klasën 2b dhe vlerësim i "
           "rrezikut):")
    bullets(doc, [
        f"Lidhje horizontale të brendshme në çdo soletë për hapësirën maksimale L = {t['L']:.1f} m: "
        f"Ti = 0.8 (gk + ψqk) s L = {t['Ti']:.0f} kN → As = {t['As_i']:.1f} cm² (≥ 3Ø25 të vazhduara në çdo tra, "
        "të xhuntuara me l0 të plotë).",
        f"Lidhje perimetrale: Tp = {t['Tp']:.0f} kN → As = {t['As_p']:.1f} cm² (2Ø20 të vazhduara në perimetër).",
        f"Lidhje vertikale: çdo kolonë dhe mur i vazhduar nga themeli në tarracë, për tërheqje {t['Nv']:.0f} kN "
        f"(As = {t['As_v']:.1f} cm² << armimi i kolonave).",
        "Goditja e automjeteve në parkim (Tab. 4.1): Fdx = 50 kN, Fdy = 25 kN në 0.5 m - kolonat Ø80-Ø110 i "
        "përballojnë me rezervë të madhe.",
        "Objekti nuk ka furnizim me gaz me tubacion; shpërthimi nuk merret si veprim projektues."])


def appendix(doc, r):
    h(doc, "SHTOJCA A. TË DHËNA NGA MODELI ETABS")
    s3, s4 = r["s03"], r["s04"]
    table(doc, ["Etiketa ETABS", "Niveli", "Kuota e sipërme (m)", "h (m)", "Masa (t)"],
          [(s, LEVEL[s], f2(ELEV[i]), f2(HEIGHTS[i]), f0(s4["storey_mass"][s])) for i, s in enumerate(STORIES)],
          widths=[2.6, 4, 3.2, 2, 2.6], size=8)
    names = {"G": "Pesha vetjake", "Gs": "Shtresat", "Gm": "Muret ndarëse", "GR": "Tarraca", "Gf": "Fasada",
             "Q": "Q banim", "QC": "Q shërbime", "QF": "Q parkim", "QH": "Q tarracë", "S": "Bora",
             "HW": "Nënpresioni + uji", "HE": "Dheu (vetëbalancuar)", "WX": "Era X", "WY": "Era Y"}
    rows = []
    for c, fx, fy, fz, exp in s3["reactions"]:
        rows.append((c, names.get(c, c), f0(fx), f0(fy), f0(fz), "-" if exp is None else f"{fz / exp:.3f}"))
    table(doc, ["Rasti", "Përshkrimi", "FX (kN)", "FY (kN)", "FZ (kN)", "Model / dorë"], rows,
          widths=[1.5, 4, 2.5, 2.5, 3, 2.5], size=8)
    p(doc, "Ngarkesat e shpërndara dhe të fasadës kontrollohen me totalet e llogaritura me dorë (raporti 1.000). "
           "Modeli ETABS (skedari .EDB) dhe skriptet që e ndërtojnë nga DWG dorëzohen bashkë me relacionin.")


# ------------------------------------------------------------------ report 1: fixed variant
def main_report(r, ra):
    doc = new_doc()
    cover(doc, "RELACION TEKNIK KONSTRUKTIV", "Mbi llogaritjet bazë statike dhe dinamike të objektit",
          "Struktura e përforcuar - Rev. 0, për kontroll dhe miratim nga projektuesi")
    note(doc, "Ky relacion i përket strukturës së përforcuar. Struktura sipas DWG origjinal nuk plotëson kërkesat e "
              "SSH EN 1998-1 dhe SSH EN 1992-1-2 (shih raportin e veçantë 'Verifikimi i projektit konstruktiv "
              "origjinal'). Ndryshimet ndaj DWG janë në Kap. 15 dhe duhet të miratohen e të futen në vizatime para "
              "përdorimit të këtij relacioni.")
    p(doc, "PËRMBAJTJA", bold=True)
    toc(doc)
    page_break(doc)
    h(doc, "1. PËRSHKRIMI I PËRGJITHSHËM I OBJEKTIT")
    p(doc, 'Objekti: "TOWER 21", godinë banimi dhe shërbimi me 21 kate mbitokë dhe 4 kate nëntokë, me '
           'vendndodhje në rrugën "<rruga>", Bashkia Tiranë, me subjekt zhvillues shoqërinë "<zhvilluesi>" sh.p.k.')
    p(doc, 'Porositës: "<zhvilluesi>" sh.p.k.')
    p(doc, "Ndërtesa ka 21 kate mbitokë (kati përdhe për shërbime/dyqane dhe 20 kate banimi) dhe 4 kate nëntokë për "
           "parkim automjetesh; tarraca është e pashfrytëzueshme. Plani i kateve mbitokë ka formë trefletëshe rreth "
           "47 × 34 m (≈ 932 m²), ndërsa bazamenti ka sipërfaqe ≈ 1 556 m². Lartësia mbi tokë është +79.27 m, "
           "pllaka e themelit ka kuotën e sipërme -12.77 m dhe tabanin -15.27 m.")
    table(doc, ["Niveli", "Lartësia e katit", "Përdorimi"], [
        ("Bodrum -4 ... -1 (soleta -9.80 / -6.82 / -3.85 / ±0.00)", "2.97 - 3.85 m", "Parkim, teknike"),
        ("Përdhe (±0.00 → +6.47)", "6.47 m", "Shërbime / dyqane"),
        ("Katet 1 - 20 (deri +79.27)", "3.50 m; 4.90 m te katet 9 dhe 16", "Banim"),
        ("Tarraca", "-", "E pashfrytëzueshme")], widths=[7, 4.5, 4.5])
    p(doc, "Struktura është beton-arme monolite pa fuga sizmike. Sistemi mbajtës (varianti i përforcuar):")
    bullets(doc, [
        "Bërthama qendrore e ashensorëve dhe shkallëve, katër kuti (A, B, C, D) me mure 80 cm (themel - kati 8; "
        "në bodrum C60/75), 60 cm (katet 9 - 16) dhe 40 cm (katet 17 - 20); muret e brendshme të ashensorëve 30 cm.",
        "Trarë lidhës beton-arme 100 cm të thellë mbi hapjet e dyerve brenda kutive (armim diagonal); trarët që "
        "lidhin kuti të ndryshme (holli, W16) janë lidhje të nyjëzuara.",
        "31 kolona rrethore, Ø110 (bodrum -4 ... -2), Ø100 (bodrum -1 ... kati 3), Ø90 (katet 4 - 7) dhe Ø80 më "
        "lart, të vazhduara nga themeli në tarracë (pa transferime).",
        "Trarë të sheshtë 70×40 cm në rrjetën radiale; soletë me kasetë h = 40 cm (pllaka 7 cm, brinjë 16 cm çdo "
        "65 cm, mbushje polistiroli/tulle) në katet 1 - 20; soleta monolite 20 cm në bodrum, ±0.00 dhe +6.47.",
        "Mure perimetrale bodrumi 30 cm dhe pllakë themeli 250 cm mbi bazament elastik."])
    fig(doc, FIGS / "model_3d_fixed.png", "Pamje 3-dimensionale e modelit llogaritës (ETABS)", width=11)
    fig(doc, FIGS / "geom_typ.png", "Plani i katit tip: kolonat, bërthama dhe trarët (nga DWG)", width=14)
    ch_codes(doc, 2)
    ch_materials(doc, 3)
    ch_site(doc, 4)
    ch_basis(doc, 5)
    h(doc, "6. ANALIZA DHE LLOGARITJA KOMPJUTERIKE")
    p(doc, "Analiza statike dhe dinamike është kryer me programin ETABS 22.5.0 (Computers and Structures Inc.). "
           "Modeli është ndërtuar automatikisht nga vizatimet DWG përmes API-së së ETABS (skriptet dorëzohen bashkë "
           "me modelin), me 775 kolona, 1 287 trarë, 275 trarë të bërthamës, 350 panele muri, 60 panele muri "
           "bodrumi, 25 soleta dhe pllakën e themelit. Analiza dinamike: analizë modale me vektorë Ritz (60 mode) dhe "
           "metodë spektrale me kombinim CQC.")
    table(doc, ["Aspekti", "Modelimi"], [
        ("Kolona, trarë", "Elemente 'frame'; trarët lidhës të bërthamës të varur nga soleta (pika 8)"),
        ("Mure, soleta, pllaka e themelit", "Elemente 'shell' (mure: membranë + përkulje; pllaka: shell e trashë)"),
        ("Diafragmat e kateve", "Diafragmë e ngurtë (D1), 3 shkallë lirie për kat"),
        ("Trualli", "Suste Winkler ks = 20 000 kN/m³ nën pllakë; suste horizontale 20 000 kN/m³ në muret e bodrumit"),
        ("Ngurtësia e plasaritur (§4.3.1(7))", "0.5 EI dhe 0.5 GA për kolona, trarë dhe mure; soleta 0.25 në "
                                              "përkulje; trarët lidhës 0.2 EI; përdredhja e trarëve 0.1"),
        ("Jashtëqendërsia aksidentale", "±5% e dimensionit pingul, në rastet spektrale"),
        ("Efektet e rendit të dytë", "Me koeficientin 1/(1 - θ) në rastet sizmike (§4.4.2.2(3))"),
        ("Masa", "G + 0.3 Q (banim) + 0.6 Q (shërbime, parkim)")], widths=[5, 11])
    ch_loads(doc, 7, r, True)
    ch_combos(doc, 8, r)
    ch_analysis(doc, 9, r, True)
    ch_design(doc, 10, r)
    ch_foundation(doc, 11, r)
    h(doc, "12. MBROJTJA E GROPËS")
    p(doc, "Mbrojtja e gropës (sipas të dhënave: perde pilotash Ø1000, L = 28 m, me 3 rreshta ankerash çdo 2.2 m) "
           "nuk është pjesë e këtij relacioni dhe projektohet veçmas. Gropa ka thellësi ≈ 15.7 m dhe niveli i ujit "
           "është -4.50 m; drenazhi i gropës duhet të mbajë ujin ≥ 0.5 m nën fundin e gërmimit deri sa pesha e "
           "ndërtesës të mjaftojë kundër ngritjes (Kap. 11.6).")
    h(doc, "13. DEFORMIMET")
    p(doc, "Elementët kontrollohen për shigjetat nën ngarkesat e shfrytëzimit me kufijtë: konsola L/180; trarë që "
           "mbajnë materiale të thyeshme L/360; trarë që mbajnë mure L/500; të tjerë L/200; shigjeta afatgjatë e "
           "soletave L/250 (SSH EN 1992-1-1 §7.4). Soleta me kasetë h = 40 cm dhe soleta 20 cm plotësojnë raportin "
           "L/d të §7.4.2 për hapësirat e rrjetës radiale. Zhvendosjet sizmike: Kap. 9.8.")
    ch_fire(doc, 14, r, "fixed")
    h(doc, "15. NDRYSHIMET NDAJ DWG DHE SHËNIME PËR ZBATIMIN")
    h(doc, "15.1 Ndryshimet e nevojshme ndaj projektit origjinal", 2)
    table(doc, ["Elementi", "DWG origjinal", "Varianti i përforcuar", "Arsyeja"], [
        ("Muret e bërthamës", "40 cm, C45/55", "80 cm (themel - kati 8; C60/75 në bodrum), 60 cm (9 - 16), "
                                                "40 cm (17 - 20)",
         "Përkulje + forcë normale e kutive, forcë prerëse në bodrum"),
        ("Muret e brendshme të ashensorëve", "25 / 20 cm", "30 cm", "R120 (≥ 22 cm), forca prerëse"),
        ("Trarët mbi dyert e bërthamës", "40×40 të sheshtë", "Trarë lidhës b = trashësia e murit, h = 100 cm, "
                                                            "armim diagonal", "Trarët 40×40 nuk projektohen dot"),
        ("Trarët midis kutive (holli, W16)", "40×40 / 30×40 / 60×40 lidhës", "Të njëjtat prerje, të nyjëzuara",
         "Lidhja e kutive të ndryshme kërkon forca prerëse që nuk armohen dot në trarë 40 cm; kutitë punojnë veçmas"),
        ("Kolonat", "Ø80 në gjithë lartësinë", "Ø110 / Ø100 / Ø90 / Ø80 (Kap. 1)", f"νd ≤ 0.65 (deri {ra['check_columns'].nu_d.max():.2f} në DWG)"),
        ("Soleta me kasetë", "Pllaka 5 cm, brinjë 15 cm", "Pllaka 7 cm + ≥ 5 cm masetto çimentoje, brinjë 16 cm",
         "R120 (SSH EN 1992-1-2 Tab. 5.11)"),
        ("Mbulesa e soletave 20 cm", "-", "cnom = 35 mm poshtë", "R120 për panele njëdrejtimëshe"),
        ("Pllaka e themelit", "3 rrjeta Ø22/16", "2 rrjeta Ø22/16 në çdo faqe + shtesa nën bërthamë",
         "As,min (40 cm²/m) dhe momentet")],
        widths=[3.4, 3.4, 5.2, 4], size=8)
    h(doc, "15.2 Shënime për zbatimin", 2)
    bullets(doc, [
        "Betoni dhe çeliku sipas Kap. 3, me certifikatë; mbulesat sipas Kap. 3 dhe 14.",
        "Gjatësitë e ankorimit dhe të xhuntimit sipas Kap. 10.6; stafat me grepa 135°.",
        "Trarët lidhës me armim diagonal betonohen bashkë me muret; diagonalet ankorohen 1.5 lbd në mur.",
        "Heqja e kallëpeve të soletave dhe trarëve pas 7 - 14 ditësh; kujdesi ndaj betonit të paktën 7 ditë.",
        "Kampionë betoni për çdo betonim dhe prova për çelikun.",
        "Pas gërmimit verifikohen trualli i tabanit dhe niveli i ujit; nëse ndryshojnë nga të dhënat, llogaritja "
        "rishikohet."])
    h(doc, "15.3 Pika për t'u konfirmuar nga projektuesi", 2)
    bullets(doc, [
        "Parametrat e shtresës 3 (φ' = 35°, c' = 0) dhe ks = 20 000 kN/m³ nga raporti gjeologjik i sheshit.",
        "Trashësitë e reja të mureve dhe diametrat e kolonave ndaj arkitekturës (hapësirat e ashensorëve, parkimi).",
        "Lartësia e trarëve lidhës 100 cm (lartësia e dyerve ≤ 2.40 m nga dyshemeja).",
        "Hipotezat e modelimit: ngurtësia 0.2 EI e trarëve lidhës me armim diagonal; soleta ±0.00 si diafragmë e "
        "ngurtë (kufi i sipërm për forcën prerëse të bërthamës në bodrum); përdredhja e trarëve të sheshtë si "
        "përdredhje pajtueshmërie (§6.3.1(2)).",
        "Lidhjet e nyjëzuara midis kutive (detaji i mbështetjes në mur me lejim rrotullimi, p.sh. shirit neopreni ose "
        "armim i ndërprerë) - të detajohen në vizatime.",
        "Numrat e licencës në kopertinë."])
    page_break(doc)
    appendix(doc, r)
    path = OUT / "Relacion_Teknik_Konstruktiv_TOWER21.docx"
    doc.save(path)
    return path


# ------------------------------------------------------------------ report 2: as-drawn deficiencies
def deficiency_report(ra, rf):
    s4a, s4f = ra["s04"], rf["s04"]
    doc = new_doc()
    cover(doc, "VERIFIKIMI I PROJEKTIT KONSTRUKTIV ORIGJINAL", "Raport i mangësive dhe i shkaqeve të tyre",
          "Struktura sipas vizatimeve DWG dhe të dhënave të dorëzuara - Rev. 0")
    p(doc, "PËRMBAJTJA", bold=True)
    toc(doc)
    page_break(doc)
    h(doc, "1. QËLLIMI DHE PËRFUNDIMI")
    p(doc, "Struktura e TOWER 21 u modelua në ETABS 22.5 ashtu siç jepet në vizatimet DWG dhe në shënimet e "
           "projektimit (kolona Ø80, bërthamë me mure 40 cm, trarë 40×40 mbi dyert e bërthamës, trarë 70×40, soletë "
           "me kasetë 40 cm, pllakë themeli 250 cm) dhe u kontrollua sipas SSH EN 1998-1, SSH EN 1992-1-1 dhe "
           "SSH EN 1992-1-2 me të njëjtat ngarkesa, kombinime dhe hipoteza si relacioni kryesor.")
    note(doc, "Përfundimi: struktura sipas DWG NUK plotëson kërkesat e kodit. Kolonat kalojnë kufirin e forcës normale "
              "të reduktuar, bërthama nuk ka rezistencë të mjaftueshme në përkulje dhe forcë prerëse, trarët 40×40 të "
              "bërthamës nuk mund të armohen, dhe soleta me kasetë nuk plotëson R120. Nuk lejohet përdorimi i "
              "projektit pa ndryshimet e Kap. 6.")
    c, w, sh, cp = ra["check_columns"], ra["check_walls"], ra["check_wall_shear"], ra["check_coupling"]
    fire_bad = [x for x in ra["s05d"]["asdrawn"] if not x["ok"]]
    rows = [
        ("Kolonat Ø80: νd = NEd/(Ac fcd)", f"deri {c.nu_d.max():.2f}", "≤ 0.65",
         yes(c.nu_d.max() <= 0.65), f"{int((c.nu_d > 0.65).sum())} kate"),
        ("Kolonat Ø80: armimi 20Ø32", f"deri {c.As_req.max():.0f} cm²", f"{c.As_prov.iloc[0]:.0f} cm²",
         yes((c.As_req <= c.As_prov).all()), f"{int((c.As_req > c.As_prov).sum())} kate"),
        ("Bërthama: νd i kutive", f"deri {w.nu_d.max():.2f}", "≤ 0.40", yes(w.nu_d.max() <= 0.40),
         ", ".join(sorted(w[w.nu_d > 0.4].box.unique())) or "-"),
        ("Bërthama: armimi skajor në përkulje + N", "> 4% në " + f"{int(w.rho_b.isna().sum())} kate-kuti", "≤ 4%",
         yes(w.rho_b.notna().all()), ", ".join(sorted(w[w.rho_b.isna()].box.unique())) or "-"),
        ("Bërthama: VEd' = 1.5 VEd ≤ VRd,max", f"deri {(sh.V_ed / sh.VRd_max).max():.2f} × VRd,max", "≤ 1.00",
         yes((sh.V_ed <= sh.VRd_max).all()), f"{sh[sh.V_ed > sh.VRd_max].wall.nunique()} mure"),
        ("Trarët 40×40 të bërthamës", f"{cp[~cp.ok].label.nunique()} nga {cp.label.nunique()} nuk armohen",
         "të armueshëm", yes(cp.ok.all()), f"VEd deri {cp.V_ed.max():.0f} kN"),
        ("Rezistenca ndaj zjarrit R120", f"{len(fire_bad)} elementë", "SSH EN 1992-1-2", yes(not fire_bad),
         "; ".join(x["element"].split(":")[0] for x in fire_bad))]
    table(doc, ["Kontrolli", "Rezultati", "Kufiri", "Plotësohet", "Shtrirja"], rows,
          widths=[5, 3.2, 2.2, 1.8, 3.8], size=8, status_col=3)
    h(doc, "2. MODELI DHE HIPOTEZAT")
    fig(doc, FIGS / "model_3d_asdrawn.png", "Modeli ETABS i strukturës sipas DWG", width=10)
    p(doc, "Modeli, materialet (C45/55 për kolona e mure, C35/45 për pjesën tjetër, B500C), ngarkesat (Kap. 7 i "
           "relacionit), spektri (agR = 0.294 g, trualli C, S = 1.15), kombinimet dhe ngurtësia e plasaritur janë të "
           "njëjta me relacionin kryesor. Ndryshon vetëm gjeometria e elementëve, që ndjek DWG pa ndryshime. "
           "Trarët 40×40 të bërthamës modelohen si trarë lidhës me ngurtësi 0.5 EI.")
    h(doc, "3. SJELLJA SIZMIKE E STRUKTURËS ORIGJINALE")
    md = pd.DataFrame(s4a["modes"]).head(3)
    table(doc, ["Moda", "T (s)", "UX", "UY", "RZ"],
          [(int(x.Mode), f3(x.Period), f"{100 * x.UX:.1f}%", f"{100 * x.UY:.1f}%", f"{100 * x.RZ:.1f}%")
           for x in md.itertuples()], widths=[2, 2.5, 2.5, 2.5, 2.5])
    first = ("Moda e parë" if s4a["mode_t"] == 1 else f"Moda rrotulluese (moda {s4a['mode_t']})")
    p(doc, f"{first} (T = {s4a['T_tors']:.2f} s) është rrotulluese: rx/ls ≈ {s4a['rx_ls']:.2f}, "
           f"ry/ls ≈ {s4a['ry_ls']:.2f} < 1.0. Sistemi është fleksibël në përdredhje, prandaj q0 = 2.0 (DCM) dhe, "
           f"me parregullsinë në lartësi (katet 4.90 m), q = {s4a['q']:.2f}. Driftet ν·dr/h arrijnë "
           f"{1000 * s4a['drift_max']:.1f}‰ (kufiri 5‰) dhe θ = {s4a['theta_max']:.3f} > 0.10, prandaj forcat "
           f"sizmike shumëzohen me 1/(1 - θ) = {s4a['amp_in_model']:.3f}. Forca prerëse mbi ±0.00: "
           f"X {f0(s4a['V_base']['X'])} kN, Y {f0(s4a['V_base']['Y'])} kN; muret marrin "
           f"{100 * s4a['wall_share']['X']:.0f}% / {100 * s4a['wall_share']['Y']:.0f}%.")
    fig(doc, FIGS / "drift_asdrawn.png", "Struktura origjinale: driftet, θ dhe forcat prerëse të kateve", width=15)
    h(doc, "4. MANGËSITË E GJETURA")
    h(doc, "4.1 Kolonat Ø80", 2)
    c = order(c)
    table(doc, ["Kati", "NEd ULS (kN)", "NEd sizmik (kN)", "νd", "As,nev (cm²)", "As (20Ø32)", "Plotësohet"],
          [(x.story, f0(x.N_ULS), f0(x.N_seis), f2(x.nu_d), f1(x.As_req), f1(x.As_prov), yes(x.ok))
           for x in c.itertuples()], widths=[1.4, 2.4, 2.4, 1.6, 2.2, 2.2, 1.8], size=7.5, status_col=6)
    p(doc, f"Edhe pa tërmet, ngarkesa G + ψ2Q në bazë jep NEd/(Ac fcd) = {c.nu_qp.max():.2f} "
           f"{'>' if c.nu_qp.max() > 0.65 else '≤'} 0.65: kolonat Ø80 janë të vogla për 25 kate me hapësira deri "
           "8.9 m. Me tërmet, forca normale rritet nga efekti i ramave të lidhura me bërthamën.")
    h(doc, "4.2 Bërthama", 2)
    rows = []
    for box in "ABCD":
        z = w[w.box == box]
        bad = order(z[~z.ok])
        rows.append((box, f2(z.nu_d.max()), f0(z.N_min.min()), f0(z.M3.max()),
                     f"{len(bad)} kate" if len(bad) else "-", yes(z.ok.all())))
    table(doc, ["Kutia", "νd max", "N min (kN)", "M3 max (kNm)", "Kate që nuk plotësohen", "Plotësohet"], rows,
          widths=[1.6, 2, 2.6, 2.8, 4, 2], status_col=5)
    rows = []
    for wall, g in sh.groupby("wall"):
        rows.append((wall, f"{100 * g.t.iloc[0]:.0f}", f2((g.V_ed / g.VRd_max).max()), f1(g.Asw_req.max()),
                     f1(g.Asw_prov.iloc[0]), yes(g.ok.all())))
    rows.sort(key=lambda t: int(t[0][1:]))
    table(doc, ["Muri", "t (cm)", "VEd'/VRd,max", "Asw,nev (cm²/m)", "Ø22/16 (cm²/m)", "Plotësohet"], rows,
          widths=[1.6, 1.6, 2.6, 3, 3, 2], status_col=5)
    bad_boxes = ", ".join(sorted(w[~w.ok].box.unique())) or "-"
    p(doc, f"Kutitë e bërthamës janë të vogla (2.8 - 7.4 m) dhe të lidhura dobët; në kutitë {bad_boxes} përkulja me "
           "tërheqje të madhe (nga ndërveprimi i kutive përmes trarëve 40×40) kërkon > 4% armim në skajet e mureve "
           "ose forca normale e reduktuar kalon 0.40. Në katin K00 (bodrumi -1) forca prerëse rritet nga efekti i "
           "soletës ±0.00 (backstay) dhe kalon VRd,max të mureve 40 cm.")
    h(doc, "4.3 Trarët 40×40 të bërthamës", 2)
    rows = []
    for lab, g in cp.groupby("label"):
        x = g.loc[g.V_ed.idxmax()]
        rows.append((lab, f"{100 * x.b:.0f}×{100 * x.h:.0f}", f2(x.L), f0(x.V_ed), f0(x.M_ed), f1(x.As_top),
                     int(g.n32_diag.max()), yes(g.ok.all())))
    rows.sort(key=lambda t: int(t[0][1:]))
    table(doc, ["Trau", "b×h", "L (m)", "VEd (kN)", "MEd (kNm)", "As lart (cm²)", "Ø32 / diagonale", "Plotësohet"],
          rows, widths=[1.4, 1.6, 1.4, 2, 2, 2.2, 2.4, 2], status_col=7)
    badc = cp[~cp.ok]
    p(doc, "Trarët 40×40 lidhin kutitë e bërthamës dhe marrin forca prerëse shumë të mëdha; seksioni 40 cm nuk ka "
           "lartësi për armim diagonal (kafazet diagonale kërkojnë h ≥ 60 cm), ndërsa armimi konvencional del "
           f"{badc.As_top.min():.0f} - {badc.As_top.max():.0f} cm² në trarët që nuk plotësohen, mbi kufirin e "
           "prerjes ose me VEd > VRd,max.")
    h(doc, "4.4 Rezistenca ndaj zjarrit R120", 2)
    table(doc, ["Elementi", "Kërkesa R120", "Në DWG", "Plotësohet"],
          [(x["element"], x["req"], x["prov"], yes(x["ok"])) for x in ra["s05d"]["asdrawn"]],
          widths=[7, 3.4, 3.4, 2.2], status_col=3)
    h(doc, "4.5 Elementë të tjerë", 2)
    b = ra["check_beams"]
    bad = b[~b.ok]
    f = ra["s05c"]["raft"]
    bullets(doc, [
        "Trarët 70×40: " + (", ".join(f"{x.Label} ({x.Story})" for x in bad.itertuples()) +
                            " - forca prerëse + përdredhja kalon kufirin." if len(bad) else "plotësojnë kontrollin."),
        f"Pllaka e themelit: armimi minimal As,min = {f['As_min']:.1f} cm²/m për d = 2.42 m; një rrjetë Ø22/16 "
        f"({3.80 / 0.16:.1f} cm²/m) në faqe nuk e plotëson - nevojiten dy rrjeta në çdo faqe.",
        "Muret e bodrumit 30 cm: armimi plotësohet vetëm me Ø20/9 dhe lidhëse (Kap. 11.7 i relacionit)."])
    h(doc, "5. PSE NDODHIN KËTO MANGËSI")
    bullets(doc, [
        "Sizmiciteti i lartë: ag·S = 0.34 g në truall C. Për ndërtesë 79 m të lartë dhe fleksibël në përdredhje, "
        "kodi lejon vetëm q = 1.6, pra forcat projektuese janë deri 1.5 - 1.9 herë më të mëdha se për një sistem me "
        "mure jo-fleksibël në përdredhje (q = 2.4 - 3.0), përveç zonës ku vepron kufiri i poshtëm β·ag.",
        "Bërthama është e vogël dhe qendrore (≈ 12 × 8 m) në një plan 47 × 34 m, pa mure në perimetër: ndërtesa "
        f"rrotullohet lehtë (moda rrotulluese T = {s4a['T_tors']:.2f} s, moda {s4a['mode_t']}) dhe momenti përmbysës përqendrohet "
        "në pak mure 40 cm.",
        "Kutitë e bërthamës janë të lidhura vetëm me trarë 40×40 në nivelin e soletës, që nuk kanë as ngurtësi as "
        "rezistencë për t'i bërë të punojnë së bashku.",
        f"Kolonat Ø80 mbajnë deri {f0(c.N_qp.max())} kN nga ngarkesat vertikale (G + ψ2Q) në bazë, për 25 kate; "
        "kjo forcë kalon kufirin e duktilitetit të DCM (νd ≤ 0.65) edhe pa tërmet.",
        "Soleta me kasetë me pllakë 5 cm dhe brinjë 15 cm është nën minimumet tabelare për R120 (pllaka ≥ 12 cm, "
        "brinjët ≥ 16 cm)."])
    h(doc, "6. MASAT E PROPOZUARA DHE VERIFIKIMI")
    p(doc, "Masat e mëposhtme u futën në model dhe u verifikuan me të njëjtat kontrolle (relacioni kryesor):")
    cf, wf, shf, cpf = rf["check_columns"], rf["check_walls"], rf["check_wall_shear"], rf["check_coupling"]
    table(doc, ["Kontrolli", "DWG origjinal", "Varianti i përforcuar"], [
        ("Moda e parë", f"{s4a['T_tors']:.2f} s rrotulluese", f"{pd.DataFrame(s4f['modes']).iloc[0].Period:.2f} s"),
        ("rx/ls, ry/ls", f"{s4a['rx_ls']:.2f} / {s4a['ry_ls']:.2f}", f"{s4f['rx_ls']:.2f} / {s4f['ry_ls']:.2f}"),
        ("Drifti ν·dr/h max", f"{1000 * s4a['drift_max']:.1f}‰", f"{1000 * s4f['drift_max']:.1f}‰"),
        ("θ max", f3(s4a["theta_max"]), f3(s4f["theta_max"])),
        ("Kolonat: νd max", f2(ra["check_columns"].nu_d.max()), f2(cf.nu_d.max())),
        ("Kolonat: plotësohen", yes(ra["check_columns"].ok.all()), yes(cf.ok.all())),
        ("Bërthama, përkulje + N: plotësohet", yes(ra["check_walls"].ok.all()), yes(wf.ok.all())),
        ("Bërthama, forca prerëse: plotësohet", yes(ra["check_wall_shear"].ok.all()), yes(shf.ok.all())),
        ("Trarët lidhës: plotësohen", yes(ra["check_coupling"].ok.all()), yes(cpf.ok.all())),
        ("R120: plotësohet", yes(all(x["ok"] for x in ra["s05d"]["asdrawn"])),
         yes(all(x["ok"] for x in ra["s05d"]["fixed"])))], widths=[6, 5, 5])
    bullets(doc, [
        "Muret e bërthamës 80 / 60 / 40 cm (themel - kati 8 / 9 - 16 / 17 - 20), C60/75 në bodrum; muret e "
        "brendshme 30 cm.",
        "Trarë lidhës 100 cm të thellë me armim diagonal mbi dyert brenda kutive; trarët midis kutive të nyjëzuar.",
        "Kolona Ø110 / Ø100 / Ø90 në pjesën e poshtme, Ø80 më lart.",
        "Soletë me kasetë me pllakë 7 cm, brinjë 16 cm dhe masetto ≥ 5 cm; mbulesë 35 mm në soletat 20 cm.",
        "Pllaka e themelit me dy rrjeta Ø22/16 në çdo faqe dhe shtesa nën bërthamë."])
    note(doc, "Alternativë që kërkon vendim arkitektonik: mure shtesë në perimetër (në krahët e trefletëshit) do ta "
              "bënin sistemin jo-fleksibël në përdredhje (q deri 2.4 - 3.0) dhe do të zvogëlonin ndjeshëm trashësitë "
              "e bërthamës dhe diametrat e kolonave.")
    path = OUT / "Verifikimi_Projektit_Origjinal_TOWER21.docx"
    doc.save(path)
    return path


def main():
    OUT.mkdir(exist_ok=True)
    rf, ra = load("fixed"), load("asdrawn")
    figures(rf, "fixed")
    figures(ra, "asdrawn")
    paths = [main_report(rf, ra), deficiency_report(ra, rf)]
    for pth in paths:
        print("written", pth)
        if "--no-pdf" not in sys.argv:
            print("  pdf pages:", to_pdf(pth))


if __name__ == "__main__":
    main()
