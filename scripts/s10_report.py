"""Stage 10: the combined Albanian report - why the DWG structure is not safe, the options studied (same model, loads
and checks for each), and the full calculation of the recommended economical solution that keeps the architecture.
  report/Relacion_Konstruktiv_dhe_Alternativat_TOWER21.docx/.pdf
Reads data/<variant>/, data/quantities.json, data/results_s05d.json and figures/. Usage: uv run python s10_report.py"""
import json
import sys
from pathlib import Path

import numpy as np
import pandas as pd

import s06_report as R
from actions import sd, qp, earth_pressure, water_pressure
from report_lib import new_doc, toc, h, p, bullets, note, table, fig, page_break, to_pdf, yes, f0, f1, f2, f3

ROOT = Path(__file__).resolve().parents[1]
DATA, FIGS, OUT = ROOT / "data", ROOT / "figures", ROOT / "report"
RENDERS = ROOT.parent / "Pamje render per strukturen"
STORIES, HEIGHTS, ELEV, LEVEL, order = R.STORIES, R.HEIGHTS, R.ELEV, R.LEVEL, R.order
REC = "rec"
OPTS = ["fixed", "eco", "eco_flush", "eco_edge", "eco_outrig", "eco_lobe", REC]
LABEL = {"asdrawn": "Projekti origjinal (DWG)", "fixed": "A", "eco": "B", "eco_flush": "C1", "eco_edge": "C2",
         "eco_outrig": "D", "eco_lobe": "E", REC: "R"}
TITLE = {
    "asdrawn": "Projekti origjinal (DWG)",
    "fixed": "Përforcim i rëndë: bërthamë me kuti të ndara, mure 80/60/40 cm, kolona Ø110/Ø100/Ø90/Ø80",
    "eco": "Bërthamë e lidhur: kutitë lidhen me trarë 100 cm mbi korridorin e hollit, mure 50/40/30 cm",
    "eco_flush": "B + trarë perimetrikë të sheshtë 150×40 brenda soletës (të fshehur)",
    "eco_edge": "B + trarë perimetrikë 40×80 midis kolonave të fasadës",
    "eco_outrig": "B + mure lidhëse 40 cm nga bërthama te kolonat, vetëm në katet 4.90 m",
    "eco_lobe": "B + tre mure 30 cm në krahët e planit, nga themeli në tarracë",
    REC: "C2 e optimizuar: kolona Ø80 mbi tokë (Ø90 vetëm në parkim), mure bodrumi 60 cm",
}
ARCH = {
    "fixed": ("I madh", "Muret e bërthamës dyfishohen (holli dhe shkallët ngushtohen ose bërthama zgjerohet); "
                        "kolona Ø100-Ø110 në parkim dhe në katin përdhe."),
    "eco": ("I vogël", "Trarë 100 cm mbi korridorin e hollit (lartësia e lirë 2.50 m, mbi tavanin e varur); mure "
                       "+10 cm në katet e poshtme."),
    "eco_flush": ("Asnjë", "Trarët janë brenda trashësisë 40 cm të soletës."),
    "eco_edge": ("I vogël", "Tra 40 cm nën soletë përgjatë fasadës, mbi dritaret/dyert e ballkonit, brenda "
                            "apartamenteve; plani dhe fasada nuk ndryshojnë."),
    "eco_outrig": ("I madh", "Katet 4.90 m janë brezat transparentë të fasadës (ambiente të përbashkëta / "
                             "kopshte); muret lidhëse i ndajnë këto hapësira."),
    "eco_lobe": ("I madh", "Tre mure të plota kalojnë nëpër apartamente dhe parkim në të gjitha katet."),
    REC: ("I vogël", "Si C2; kolonat mbeten Ø80 si në projektin arkitektonik mbi tokë."),
}


def load(v):
    d = DATA / v
    r = {"s04": json.loads((d / "results_s04.json").read_text())}
    for k in ("s03", "s05b", "s05c"):
        f = d / f"results_{k}.json"
        if f.exists():
            r[k] = json.loads(f.read_text())
    for k in ("check_columns", "check_walls", "check_wall_shear", "check_coupling", "check_beams"):
        f = d / f"{k}.csv"
        if f.exists():
            r[k] = pd.read_csv(f)
    r["s05d"] = json.loads((DATA / "results_s05d.json").read_text(encoding="utf-8"))
    return r


def checks_ok(r):
    b = r.get("s05b")
    return None if b is None else all(b[k] for k in ("columns_ok", "walls_ok", "wall_shear_ok", "coupling_ok",
                                                      "beams_ok"))


def pct(a, b):
    return f"{100 * (a / b - 1):+.0f}%"


def cover(doc):
    doc.add_paragraph()
    p(doc, "RELACION TEKNIK KONSTRUKTIV", bold=True, size=22, align="center")
    p(doc, "Verifikimi i projektit origjinal, alternativat dhe zgjidhja e rekomanduar", size=12, align="center")
    fig(doc, RENDERS / "WhatsApp Image 2026-11-06 at 19.41.40.jpeg", "", width=11)
    p(doc, "OBJEKTI: " + R.OBJ, bold=True, size=10, align="center")
    p(doc, "Rev. 1 - për shqyrtim dhe miratim nga projektuesi dhe arkitekti", italic=True, size=9.5, align="center")
    doc.add_paragraph()
    p(doc, 'POROSITËS: "<zhvilluesi>" sh.p.k', size=10.5)
    p(doc, f'PËRGATITI: "<STUDIO PROJEKTIMI>" sh.p.k, {R.LIC}', size=10.5)
    p(doc, f"Ing. <Inxhinieri i licencuar>, {R.LIC}", size=10.5)
    p(doc, "TIRANË, NËNTOR 2026", bold=True, size=11, align="center")
    page_break(doc)


# ------------------------------------------------------------------ chapter 1
def ch_summary(doc, ra, rr, Q):
    s4a, s4r = ra["s04"], rr["s04"]
    qa, qr, qf = Q["asdrawn"], Q[REC], Q["fixed"]
    h(doc, "1. PËRMBLEDHJE")
    dc, ds = qr["concrete_total"] / qa["concrete_total"] - 1, qr["steel_total"] / qa["steel_total"] - 1
    note(doc, "Përfundimi: struktura e TOWER 21 sipas vizatimeve DWG NUK është e sigurt sipas SSH EN 1998-1 dhe "
              "SSH EN 1992-1-2. Zgjidhja e rekomanduar (Kap. 6 - 9) e bën ndërtesën të sigurt duke ruajtur planin "
              "arkitektonik, kolonat Ø80 mbi tokë dhe fasadën, me "
              f"{abs(100 * dc):.0f}% {'më shumë' if dc > 0 else 'më pak'} beton dhe {abs(100 * ds):.0f}% "
              f"{'më shumë' if ds > 0 else 'më pak'} çelik (pa soletat) se projekti origjinal.")
    fig(doc, FIGS / "summary_kpi.png", "Projekti origjinal (DWG), përforcimi i rëndë (A) dhe zgjidhja e rekomanduar (R) "
        "me një shikim", width=16.5)
    p(doc, "Çfarë nuk shkon në projektin origjinal:", bold=True)
    c, w, sh, cp = ra["check_columns"], ra["check_walls"], ra["check_wall_shear"], ra["check_coupling"]
    bullets(doc, [
        f"Ndërtesa rrotullohet para se të lëkundet anash: moda e parë është përdredhje (T = {s4a['T_tors']:.2f} s, "
        f"rx/ls = {s4a['rx_ls']:.2f}, ry/ls = {s4a['ry_ls']:.2f} < 1). Kodi e klasifikon si 'sistem fleksibël në "
        f"përdredhje' dhe lejon vetëm q = {s4a['q']:.1f}, pra forca sizmike shumë të mëdha.",
        f"Kolonat Ø80 janë të mbingarkuara: νd deri {c.nu_d.max():.2f} (kufiri 0.65); vetëm nga peshat "
        f"(G + ψ2Q) νd = {c.nu_qp.max():.2f}.",
        f"Bërthama (mure 40 cm) nuk mban dot përkuljen dhe forcën normale në {int(w.rho_b.isna().sum())} kate-kuti "
        f"(kërkon > 4% armim) dhe shtypet nga forca prerëse në bodrumin -1 (deri "
        f"{(sh.V_ed / sh.VRd_max).max():.2f} × kapaciteti).",
        f"{cp[~cp.ok].label.nunique()} nga {cp.label.nunique()} arkitrarët 40×40 të bërthamës nuk mund të armohen.",
        "Soleta me kasetë (pllaka 5 cm, brinjë 15 cm), muret e ashensorit 20 cm dhe soletat 20 cm njëdrejtimëshe "
        "nuk plotësojnë R120; pllaka e themelit ka më pak se armimi minimal."])
    p(doc, "Zgjidhja e rekomanduar (alternativa C2, e optimizuar):", bold=True)
    bullets(doc, [
        "Katër kutitë e bërthamës lidhen në një bërthamë të vetme me trarë lidhës 100 cm të thellë me armim "
        "diagonal (mbi dyert dhe mbi korridorin e hollit, të fshehur mbi tavanin e varur).",
        "Trarë perimetrikë 40×80 midis kolonave të fasadës në krahët e trefletëshit (11 për kat, nga përdhe në "
        "tarracë): ndalojnë rrotullimin e ndërtesës.",
        f"Me këto dy masa sistemi bëhet 'sistem me mure të lidhura' jo-fleksibël në përdredhje: q = {s4r['q']:.2f} në "
        f"vend të {s4a['q']:.1f}, forca prerëse në bazë zvogëlohet rreth 40% dhe gjithë struktura del më e lehtë.",
        "Mure bërthame 60 cm në bodrum, 50 / 40 / 30 cm mbi tokë; kolona Ø80 mbi tokë (C60/75 - C45/55 sipas "
        "katit) dhe Ø90 vetëm në katet e parkimit.",
        "Soletë me kasetë me pllakë 7 cm + masetto 5 cm dhe brinjë 16 cm; muret e ashensorit 25 cm; pllaka e "
        "themelit me dy rrjeta në çdo faqe."])
    p(doc, "Ekonomia (Kap. 5.4):", bold=True)
    table(doc, ["", "Projekti origjinal (nuk plotëson)", "A - Përforcim i rëndë", "R - Rekomanduar"], [
        ("Betoni (m³)", f0(qa["concrete_total"]), f0(qf["concrete_total"]), f0(qr["concrete_total"])),
        ("Çeliku pa soletat (t)", f0(qa["steel_total"]), f0(qf["steel_total"]), f0(qr["steel_total"])),
        ("Ndryshimi ndaj DWG: beton / çelik", "-", f"{pct(qf['concrete_total'], qa['concrete_total'])} / "
                                                   f"{pct(qf['steel_total'], qa['steel_total'])}",
         f"{pct(qr['concrete_total'], qa['concrete_total'])} / {pct(qr['steel_total'], qa['steel_total'])}"),
        ("Plotëson kodin", "Jo", "Po", yes(checks_ok(rr)))], widths=[4.6, 4, 3.6, 3.6], status_col=None)
    p(doc, "Çfarë duhet të bëjë projektuesi: të futë ndryshimet e Kap. 10 në vizatime, të detajojë trarët lidhës "
           "dhe trarët perimetrikë, të marrë miratimin e arkitektit për trarët perimetrikë 40×80 dhe trarët e "
           "hollit, dhe të konfirmojë parametrat gjeoteknikë të shtresës 3.")


# ------------------------------------------------------------------ chapter 2
def ch_object(doc, ra):
    h(doc, "2. OBJEKTI DHE KONCEPTI KONSTRUKTIV")
    p(doc, 'Objekti: "TOWER 21", godinë banimi dhe shërbimi me 21 kate mbitokë dhe 4 kate nëntokë, në rrugën '
           '"<rruga>", Bashkia Tiranë; subjekt zhvillues: "<zhvilluesi>" sh.p.k.')
    p(doc, "Plani i kateve mbitokë ka formë trefletëshe ≈ 47 × 34 m (≈ 932 m²); bazamenti ≈ 1 556 m². Lartësia "
           "mbi tokë është +79.27 m; pllaka e themelit ka kuotën e sipërme -12.77 m. Fasada është xhami me "
           "kolona-fletë të gjelbra dhe dy breza transparentë në katet me lartësi 4.90 m (katet 9 dhe 16), që janë "
           "elementi kryesor arkitektonik i kullës. Zgjidhja konstruktive duhet t'i ruajë të gjitha këto.")
    fig(doc, FIGS / "renders_pair.jpg", "Projekti arkitektonik: kulla në qytet (majtas) dhe fasada me kolonat-fletë dhe "
        "brezat transparentë të kateve 4.90 m (djathtas)", width=15)
    table(doc, ["Niveli", "Lartësia e katit", "Përdorimi"], [
        ("Bodrum -4 ... -1 (soleta -9.80 / -6.82 / -3.85 / ±0.00)", "2.97 - 3.85 m", "Parkim, teknike"),
        ("Përdhe (±0.00 → +6.47)", "6.47 m", "Shërbime / dyqane"),
        ("Katet 1 - 20 (deri +79.27)", "3.50 m; 4.90 m te katet 9 dhe 16", "Banim"),
        ("Tarraca", "-", "E pashfrytëzueshme")], widths=[7, 4.5, 4.5])
    p(doc, "Sistemi mbajtës sipas DWG: bërthamë qendrore e ashensorëve dhe shkallëve (katër kuti A, B, C, D me mure "
           "40 cm, të lidhura me trarë 40×40), 31 kolona rrethore Ø80 nga themeli në tarracë, trarë të sheshtë 70×40 "
           "në rrjetë radiale, soletë me kasetë 40 cm, mure bodrumi 30 cm dhe pllakë themeli 250 cm.")
    fig(doc, FIGS / "plan_asdrawn.png", "Projekti origjinal: plani i katit tip dhe bërthama (ngjyrat = kutitë A-D)",
        width=16)
    fig(doc, FIGS / "model_3d_asdrawn.png", "Modeli 3D ETABS i strukturës sipas DWG", width=9)


# ------------------------------------------------------------------ chapter 3
def ch_basis(doc, rr):
    h(doc, "3. BAZAT E PROJEKTIMIT DHE MODELI")
    h(doc, "3.1 Kodet", 2)
    p(doc, "SSH EN 1990, 1991-1-1/-1-3/-1-4/-1-7, 1992-1-1/-1-2, 1997-1, 1998-1, 1998-5, SSH EN 206, SSH EN 10080; "
           "ku Aneksi Kombëtar nuk jep vlerë, përdoren vlerat e rekomanduara të EN. Klasa e duktilitetit DCM; "
           "klasa e rëndësisë II (γI = 1.0); jetëgjatësia 50 vjet; klasa 3 e integritetit strukturor.")
    h(doc, "3.2 Materialet", 2)
    table(doc, ["Klasa", "Kolonat", "Muret e bërthamës", "Elementë të tjerë", "fcd (MPa)", "Ecm (MPa)"], [
        ("C60/75", "bodrum -4 → kati 4", "-", "-", "40.0", "39 100"),
        ("C50/60", "katet 5 - 7", "bodrum -4 → kati 9", "-", "33.3", "37 300"),
        ("C45/55", "katet 8 - 20", "katet 10 - 20", "-", "30.0", "36 300"),
        ("C35/45", "-", "-", "trarë, soleta, themel, mure bodrumi", "23.3", "34 100")],
        widths=[1.8, 3.2, 3.2, 4.4, 1.7, 1.7])
    p(doc, "Çeliku B500C: fyk = 500 MPa, fyd = 435 MPa, klasa C për elementët parësorë sizmikë. γc = 1.50, γs = 1.15 "
           "edhe në situatën sizmike. Mbulesat: pllaka e themelit 50 mm, muret e bodrumit 40 mm (nga dheu), kolona "
           "dhe mure 35 mm, trarë 30 mm, soleta 25 mm (35 mm poshtë soletave 20 cm), brinjët 30 mm.")
    h(doc, "3.3 Trualli dhe sizmiciteti", 2)
    table(doc, ["Parametri", "Vlera"], [
        ("agR (475 vjet) / kategoria e truallit / S", "0.294 g / C / 1.15"),
        ("TB / TC / TD / β", "0.20 / 0.60 / 2.00 s / 0.20"),
        ("Tabani i themelit", "-15.27 m, shtresa 3 zhavorr i ngjeshur (E = 50 MPa)"),
        ("Shtresa 4 (17.0 - 20.5 m)", "φ' = 24°, c' = 80 kPa, γ = 20.1 kN/m³"),
        ("Uji nëntokësor", "-4.50 m nga ±0.00")], widths=[8, 8])
    note(doc, "Për shtresën 3 janë marrë φ' = 35°, c' = 0, γ = 21 kN/m³ (vlera tipike); të konfirmohen me raportin "
              "gjeologjik të këtij sheshi.")
    h(doc, "3.4 Ngarkesat dhe kombinimet", 2)
    table(doc, ["Ngarkesa", "Vlera"], [
        ("Pesha vetjake (nga modeli); soleta me kasetë 40 cm (7/16 cm)", "25 kN/m³; ≈ 5.3 kN/m²"),
        ("Shtresat / muret ndarëse / tarraca", "2.00 / 1.50 / 2.00 kN/m²"),
        ("Fasada në perimetër", "3.50 kN/m"),
        ("Q: banim / shërbime / parkim / tarracë", "2.0 / 5.0 / 2.5 / 0.4 kN/m²"),
        ("Bora / era (qp në majë)", f"0.40 kN/m² / {qp(79.27):.2f} kN/m²"),
        ("Dheu K0 = 0.5 + uji nën -4.50 (në -12.77)", f"{earth_pressure(12.77):.1f} + {water_pressure(12.77):.1f} kPa"),
        ("Masa sizmike", "G + 0.3 Q (banim), + 0.6 Q (shërbime, parkim)")], widths=[10, 6])
    p(doc, "Kombinimet sipas SSH EN 1990: ULS1 = 1.35G + 1.5Q + 0.75S; ULS2-4 me erën; SEIS-X = G + ψ2Q + Ex + 0.3Ey; "
           "SEIS-Y = G + ψ2Q + 0.3Ex + Ey; SLS karakteristike, të shpeshta dhe pothuajse të përhershme. Rastet "
           "spektrale përfshijnë jashtëqendërsinë aksidentale ±5% dhe koeficientin 1/(1 - θ).")
    h(doc, "3.5 Modeli llogaritës ETABS", 2)
    table(doc, ["Aspekti", "Modelimi"], [
        ("Programi", "ETABS 22.5.0; modeli ndërtohet automatikisht nga DWG me skripte (dorëzohen me modelin)"),
        ("Kolona, trarë", "Elemente 'frame'; trarët lidhës dhe perimetrikë të varur nga soleta"),
        ("Mure, soleta, pllaka", "Elemente 'shell'; pllaka e themelit shell e trashë 2.50 m"),
        ("Diafragmat", "E ngurtë në çdo kat"),
        ("Trualli", "Suste ks = 20 000 kN/m³ nën pllakë dhe në muret e bodrumit; pa mbështetje të tjera"),
        ("Ngurtësia e plasaritur", "0.5 EI / 0.5 GA (§4.3.1(7)); soleta 0.25 në përkulje; trarët lidhës me armim "
                                   "diagonal 0.2 EI"),
        ("Analiza dinamike", "60 mode Ritz, spektrale CQC; jashtëqendërsi aksidentale ±5%")], widths=[4.5, 11.5])
    p(doc, "Çdo alternativë (Kap. 5) u llogarit me të njëjtin model, të njëjtat ngarkesa, spektër, kombinime dhe "
           "kontrolle; ndryshon vetëm gjeometria e elementëve.")


# ------------------------------------------------------------------ chapter 4: why the DWG fails
def ch_deficiencies(doc, ra, rr):
    s4a = ra["s04"]
    c, w, sh, cp = ra["check_columns"], ra["check_walls"], ra["check_wall_shear"], ra["check_coupling"]
    h(doc, "4. PROJEKTI ORIGJINAL: PSE NUK ËSHTË I SIGURT")
    fire_bad = [x for x in ra["s05d"]["asdrawn"] if not x["ok"]]
    f = ra["s05c"]["raft"]
    h(doc, "4.1 Përmbledhja e kontrolleve", 2)
    table(doc, ["Kontrolli", "Rezultati në DWG", "Kufiri", "Plotësohet"], [
        ("Rregullsia në përdredhje rx/ls, ry/ls", f"{s4a['rx_ls']:.2f} / {s4a['ry_ls']:.2f}", "≥ 1.00", "Jo"),
        ("Kolonat Ø80: νd = NEd/(Ac fcd)", f"deri {c.nu_d.max():.2f}", "≤ 0.65", yes(c.nu_d.max() <= 0.65)),
        ("Kolonat Ø80: armimi 20Ø32", f"deri {c.As_req.max():.0f} cm²", f"{c.As_prov.iloc[0]:.0f} cm²",
         yes((c.As_req <= c.As_prov).all())),
        ("Bërthama: armimi skajor (përkulje + N)", f"> 4% në {int(w.rho_b.isna().sum())} kate-kuti", "≤ 4%",
         yes(w.rho_b.notna().all())),
        ("Bërthama: νd i kutive", f"deri {w.nu_d.max():.2f}", "≤ 0.40", yes(w.nu_d.max() <= 0.40)),
        ("Bërthama: forca prerëse VEd' / VRd,max", f"deri {(sh.V_ed / sh.VRd_max).max():.2f}", "≤ 1.00",
         yes((sh.V_ed <= sh.VRd_max).all())),
        ("Arkitrarët 40×40", f"{cp[~cp.ok].label.nunique()} nga {cp.label.nunique()} nuk armohen", "-",
         yes(cp.ok.all())),
        ("R120", f"{len(fire_bad)} elementë nën minimum", "SSH EN 1992-1-2", yes(not fire_bad)),
        ("Pllaka e themelit: armimi", f"{f['As_base']:.1f} cm²/m për faqe", f"≥ {f['As_min']:.1f} cm²/m",
         yes(f["As_base"] >= f["As_min"]))], widths=[6.5, 4, 3, 2.5], status_col=3)
    h(doc, "4.2 Sjellja globale: ndërtesa rrotullohet", 2)
    fig(doc, FIGS / "modes_asdrawn.png", "Projekti origjinal: tre format e para të lëkundjes (pamje nga lart)",
        width=16)
    p(doc, f"Moda e parë (T = {s4a['T_tors']:.2f} s) është rrotullim i ndërtesës rreth bërthamës, jo lëkundje anësore. "
           "Shkaku: e gjithë rezistenca anësore është në një bërthamë të vogël (≈ 12 × 8 m) në qendër të një plani "
           "47 × 34 m, ndërsa masa është në krahët e trefletëshit, 15 - 25 m larg qendrës. Kolonat dhe trarët e "
           "sheshtë 70×40 në perimetër janë shumë fleksibël për ta frenuar rrotullimin. Sipas SSH EN 1998-1 "
           f"§4.2.3.2 dhe Tab. 5.1 kjo është 'sistem fleksibël në përdredhje': q0 = 2.0, dhe me parregullsinë në "
           f"lartësi (katet 4.90 m dhe 6.47 m) q = {s4a['q']:.1f}. Forcat sizmike projektuese janë rreth 1.8 herë më të "
           "mëdha se për të njëjtën ndërtesë pa këtë problem (q = 2.88). Gjithashtu θ = "
           f"{s4a['theta_max']:.2f} > 0.10: efektet e rendit të dytë rrisin forcat edhe me {100 * (s4a['amp_in_model'] - 1):.0f}%.")
    h(doc, "4.3 Kolonat dhe bërthama", 2)
    fig(doc, FIGS / f"utilisation_asdrawn_{REC}.png", "Shfrytëzimi i kolonave dhe i bërthamës: projekti origjinal "
        "(i kuq) dhe zgjidhja e rekomanduar (jeshil); vija e ndërprerë = kufiri i kodit", width=16.5)
    p(doc, f"Kolonat: forca normale e reduktuar νd arrin {c.nu_d.max():.2f} në bazë, ndërsa kodi lejon 0.65 që "
           f"kolona të ketë duktilitet. Vetëm ngarkesat vertikale japin νd = {c.nu_qp.max():.2f} ({f0(c.N_qp.max())} kN "
           "për 25 kate): Ø80 me C45/55 është i vogël për këtë ngarkesë, pavarësisht nga tërmeti.")
    p(doc, "Bërthama: me forcat e q = 1.6, kutitë e bërthamës me mure 40 cm kërkojnë më shumë se 4% armim në skajet "
           "e mureve nga bodrumi deri në katin 13 - 16 (shiriti '5%' në grafik = e pamundur). Kutitë janë të vogla "
           "(2.8 - 7.4 m) dhe të lidhura vetëm me trarë 40×40, prandaj secila përkulet më vete.")
    fig(doc, FIGS / "shear_map_asdrawn.png", "Projekti origjinal: forca prerëse / kapaciteti në çdo mur dhe kat",
        width=13)
    p(doc, "Forca prerëse: në bodrumin -1 (B-1) të gjitha muret kalojnë kapacitetin e betonit (deri "
           f"{(sh.V_ed / sh.VRd_max).max():.2f}×). Soleta ±0.00 dhe muret e bodrumit e 'mbërthejnë' bërthamën: "
           "momenti përmbysës kthehet si çift forcash horizontale midis soletës ±0.00 dhe themelit (efekti backstay) "
           "dhe e gjithë kjo forcë kalon nëpër muret 40 cm të bodrumit -1.")
    h(doc, "4.4 Arkitrarët e bërthamës 40×40", 2)
    rows = []
    for lab, g in cp.groupby("label"):
        x = g.loc[g.V_ed.idxmax()]
        rows.append((lab, f"{100 * x.b:.0f}×{100 * x.h:.0f}", f2(x.L), f0(x.V_ed), f0(x.M_ed), yes(g.ok.all())))
    rows.sort(key=lambda t: int(t[0][1:]))
    table(doc, ["Trau", "b×h (cm)", "L (m)", "VEd max (kN)", "MEd max (kNm)", "Plotësohet"], rows,
          widths=[2, 2.4, 2, 2.8, 2.8, 2.4], status_col=5)
    p(doc, "Trarët 40×40 midis kutive marrin forca prerëse deri "
           f"{cp.V_ed.max():.0f} kN. Në 40 cm lartësi nuk ka vend për armim diagonal (kërkon h ≥ 60 cm) dhe armimi "
           "konvencional nuk e mban forcën: trau shkatërrohet nga prerja (thyerje e brishtë) që në tërmetet e "
           "mesme.")
    h(doc, "4.5 Zjarri, themeli dhe elementë të tjerë", 2)
    table(doc, ["Elementi", "Kërkesa R120", "Në DWG", "Plotësohet"],
          [(x["element"], x["req"], x["prov"], yes(x["ok"])) for x in ra["s05d"]["asdrawn"]],
          widths=[7, 3.4, 3.4, 2.2], status_col=3)
    bullets(doc, [
        "Soleta me kasetë: pllaka 5 cm dhe brinjët 15 cm janë nën minimumin (12 cm me shtresën jo të djegshme, "
        "brinjë 16 cm): në zjarr pllaka çahet dhe brinjët humbasin armaturën.",
        "Muret e brendshme të ashensorëve 20 cm: nën 22 cm të kërkuar për mure mbajtëse R120.",
        f"Pllaka e themelit 250 cm me një rrjetë Ø22/16 për faqe ({f['As_base']:.1f} cm²/m) ka më pak se armimi "
        f"minimal {f['As_min']:.1f} cm²/m: rrezik plasaritjeje nga tkurrja dhe temperatura në një pllakë kaq të "
        "trashë."])
    h(doc, "4.6 Shkaqet kryesore", 2)
    bullets(doc, [
        "Sizmiciteti i lartë i sheshit (ag·S = 0.34 g) dhe ndërtesë e lartë 79 m.",
        "Ndërtesa nuk ka rezistencë në përdredhje: bërthamë e vogël qendrore dhe asnjë element i ngurtë në "
        "perimetër → q = 1.6.",
        "Kutitë e bërthamës nuk punojnë së bashku (trarë 40×40).",
        "Kolonat janë dimensionuar vetëm për forcën vertikale, pa kufirin e duktilitetit të kodit sizmik.",
        "Detajet e zjarrit dhe armimi minimal i themelit nuk janë kontrolluar."])


# ------------------------------------------------------------------ chapter 5: options
def ch_options(doc, Q, rs):
    h(doc, "5. ALTERNATIVAT E STUDIUARA")
    h(doc, "5.1 Qëllimi dhe metoda", 2)
    p(doc, "Qëllimi: një strukturë e sigurt për banim dhe punë, që ruan projektin arkitektonik (planet, kolonat, "
           "fasadën dhe brezat transparentë) dhe nuk mbingarkohet me beton dhe çelik. U studiuan gjashtë "
           "alternativa; secila u modelua në ETABS dhe u kontrollua plotësisht (klasifikimi sizmik dhe q, driftet, "
           "θ, kolonat, bërthama, trarët lidhës, trarët, themeli, zjarri), dhe sasitë e materialeve u matën me të "
           "njëjtat rregulla.")
    rows = [(LABEL[v], TITLE[v], ARCH[v][0]) for v in OPTS if v != REC]
    table(doc, ["Alt.", "Përshkrimi", "Ndikimi arkitektonik"], rows, widths=[1.2, 11.3, 3.5])
    fig(doc, FIGS / "options_grid.png", "Alternativat në planin e katit tip (bërthama me ngjyra; të kuqe = trarë "
        "perimetrikë; rozë = mure të reja)", width=16.5)
    h(doc, "5.2 Rezultatet", 2)
    rows = []
    for v in ["asdrawn"] + OPTS:
        s4 = rs[v]["s04"]
        ok = checks_ok(rs[v])
        glob = v != "eco_flush"          # C1: only the global check (its forces were computed with q = 2.88)
        rows.append((LABEL[v] if v != "asdrawn" else "DWG", f"{s4['T_tors']:.2f}", f"{min(s4['rx_ls'], s4['ry_ls']):.2f}",
                     f"{s4['q']:.2f}", f0(max(s4["V_base"].values())) if glob else "-",
                     f"{1000 * s4['drift_max']:.1f}‰" if glob else "-", f"{s4['theta_max']:.3f}" if glob else "-",
                     "-" if ok is None else yes(ok)))
    table(doc, ["Alt.", "Tθ (s)", "min r/ls", "q", "V bazë max (kN)", "ν·dr/h", "θ", "Plotëson"], rows,
          widths=[1.4, 1.6, 1.8, 1.4, 2.8, 1.8, 1.6, 2], status_col=7)
    p(doc, "Shënime: 'min r/ls' ≥ 1.00 do të thotë që ndërtesa nuk është fleksibël në përdredhje; atëherë kodi lejon "
           "q = 3.0·1.2·0.8 = 2.88 për sistem me mure të lidhura (koeficienti i lidhjes së mureve në bazë ≥ 25%). "
           "C1 u ndal pas analizës globale: me r/ls < 1 mbetet si B. Alternativat që nuk plotësojnë kodin me "
           "përmasat e studiuara do të kërkonin mure më të trasha se A.")
    for v in ("eco", "eco_edge", "eco_outrig", "eco_lobe"):
        s4 = rs[v]["s04"]
        b = rs[v].get("s05b", {})
        fails = [n for k, n in (("columns_ok", "kolonat"), ("walls_ok", "bërthama në përkulje"),
                                ("wall_shear_ok", "bërthama në prerje"), ("coupling_ok", "trarët lidhës"),
                                ("beams_ok", "trarët")) if b and not b.get(k, True)]
        short = s4["amp_required"] is None or s4["amp_in_model"] < s4["amp_required"] - 1e-3
        p(doc, f"{LABEL[v]}: Tθ = {s4['T_tors']:.2f} s, rx/ls = {s4['rx_ls']:.2f}, ry/ls = {s4['ry_ls']:.2f} → "
               f"{'jo-fleksibël' if not s4['torsionally_flexible'] else 'fleksibël'} në përdredhje, q = {s4['q']:.2f}. "
               + ("Plotëson të gjitha kontrollet" if not fails else "Nuk plotësohen: " + ", ".join(fails))
               + (f" (llogaritje paraprake: 1/(1 - θ) në model {s4['amp_in_model']:.2f}, e nevojshme "
                  f"{s4['amp_required'] or 0:.2f})." if short else "."))
    h(doc, "5.3 Sasitë e materialeve", 2)
    fig(doc, FIGS / "quantities.png", "Betoni dhe çeliku sipas alternativës dhe elementit", width=16.5)
    vs = ["asdrawn"] + [v for v in OPTS if v in Q]
    groups = list(Q["asdrawn"]["concrete"])
    for v in vs:
        for g in Q[v]["concrete"]:
            if g not in groups:
                groups.append(g)
    rows = [(g, *[f0(Q[v]["concrete"].get(g, 0)) for v in vs]) for g in groups]
    rows.append(("Betoni gjithsej (m³)", *[f0(Q[v]["concrete_total"]) for v in vs]))
    rows += [(g + " (t)", *[f0(Q[v]["steel"].get(g, 0)) for v in vs]) for g in groups if any(Q[v]["steel"].get(g) for v in vs)]
    rows.append(("Çeliku gjithsej pa soletat (t)", *[f0(Q[v]["steel_total"]) for v in vs]))
    table(doc, ["Elementi (m³ / t)", *[("DWG" if v == "asdrawn" else LABEL[v]) for v in vs]], rows,
          widths=[4.6] + [11.4 / len(vs)] * len(vs), size=7.5)
    p(doc, "Rregullat e matjes janë të njëjta për të gjitha alternativat (s07_quantities.py): betoni nga gjeometria e "
           "modelit; çeliku nga armimi i kontrolluar (kolona, mure, trarë lidhës, trarë), pllaka e themelit nga "
           "kërkesa e momenteve dhe muret e bodrumit nga llogaritja; +10% për xhuntime. Çeliku i soletave është i "
           "njëjtë për të gjitha alternativat dhe nuk përfshihet. Për DWG çeliku merret nga shënimet e projektit, "
           "edhe pse nuk mjafton.")
    h(doc, "5.4 Vlerësimi dhe zgjedhja", 2)
    qa = Q["asdrawn"]
    rows = []
    for v in OPTS:
        if v not in Q:
            continue
        ok = checks_ok(rs[v])
        rows.append((LABEL[v], "-" if ok is None else yes(ok), ARCH[v][0],
                     pct(Q[v]["concrete_total"], qa["concrete_total"]), pct(Q[v]["steel_total"], qa["steel_total"])))
    table(doc, ["Alt.", "Plotëson kodin", "Ndikimi arkitektonik", "Betoni ndaj DWG", "Çeliku ndaj DWG"], rows,
          widths=[1.5, 3, 4, 3.5, 3.5], status_col=1)
    bullets(doc, [
        "A plotëson kodin, por është më e rënda dhe ndryshon arkitekturën (mure 80 cm, kolona Ø100-Ø110).",
        "B (vetëm lidhja e bërthamës) nuk mjafton: ndërtesa mbetet fleksibël në përdredhje (q = 1.6) dhe kutitë "
        "marrin tërheqje të madhe nga lidhja.",
        "C1 (trarë të sheshtë të fshehur) nuk e ndryshon përdredhjen: trau 40 cm i lartë është shumë fleksibël.",
        "C2 (trarë perimetrikë 40×80) e bën ndërtesën jo-fleksibël në përdredhje → q = 2.88, forcat bien ≈ 40% dhe "
        "të gjitha kontrollet plotësohen me margjina; ndikimi arkitektonik është i vogël (tra mbi dritare).",
        "D (mure lidhëse në katet 4.90 m) nuk e zgjidh përdredhjen (q = 1.6), e ngurtëson ndërtesën (forca prerëse "
        "në bazë më e madhja), i mbingarkon kolonat (νd > 1) dhe prish brezat transparentë të fasadës.",
        "E (mure në krahë) ndihmon në përdredhje por kalon nëpër apartamente dhe parkim.",
        "Rekomandohet C2 e optimizuar (R): kolonat Ø80 të arkitektit mbi tokë, mure bodrumi 60 cm."])


# ------------------------------------------------------------------ chapter 6: recommended, global
def ch_rec_global(doc, rr):
    s4 = rr["s04"]
    h(doc, "6. ZGJIDHJA E REKOMANDUAR: SJELLJA GLOBALE")
    h(doc, "6.1 Përshkrimi", 2)
    fig(doc, FIGS / f"plan_{REC}.png", "Zgjidhja e rekomanduar: plani i katit tip (majtas) dhe bërthama e lidhur "
        "(djathtas, trashësitë në përdhe)", width=16.5)
    fig(doc, FIGS / "elevation_sizes.png", "Trashësia e mureve të bërthamës dhe diametri i kolonave në lartësi",
        width=15)
    fig(doc, FIGS / f"model_3d_{REC}.png", "Modeli 3D ETABS i zgjidhjes së rekomanduar", width=9)
    h(doc, "6.2 Përdredhja, klasifikimi dhe faktori i sjelljes", 2)
    table(doc, ["Hapi", "Vlera"], [
        ("Periodat T_X / T_Y / T_θ (s)", f"{s4['T_x']:.3f} / {s4['T_y']:.3f} / {s4['T_tors']:.3f}"),
        ("rx/ls ≈ T_Y/T_θ; ry/ls ≈ T_X/T_θ", f"{s4['rx_ls']:.2f} / {s4['ry_ls']:.2f} (≥ 1.0: jo-fleksibël)"),
        ("Pjesa e forcës prerëse që marrin muret X / Y",
         f"{100 * s4['wall_share']['X']:.0f}% / {100 * s4['wall_share']['Y']:.0f}% (≥ 65%: sistem me mure)"),
        ("Koeficienti i lidhjes së mureve në bazë X / Y",
         f"{s4['coupling_ratio']['X']:.2f} / {s4['coupling_ratio']['Y']:.2f} (≥ 0.25: mure të lidhura)"),
        ("Sistemi (Tab. 5.1)", "Sistem me mure të lidhura" if "coupled" in s4["system"] else s4["system"]),
        ("q0 = 3.0·αu/α1, αu/α1 = 1.2", f2(s4["q0"])),
        ("Rregullsia në lartësi", "Jo (katet 6.47 m dhe 4.90 m) → × 0.8" if not s4["regular_in_elevation"] else "Po"),
        ("q", f2(s4["q"]))], widths=[8, 8])
    p(doc, "Trarët perimetrikë 40×80 formojnë me kolonat e fasadës rama që frenojnë rrotullimin; bërthama e lidhur "
           "punon si një tub i vetëm. Moda rrotulluese kalon në vendin e tretë, pas dy modave translative.")
    fig(doc, FIGS / f"modes_{REC}.png", "Zgjidhja e rekomanduar: tre format e para të lëkundjes", width=16)
    h(doc, "6.3 Spektri, forca prerëse në bazë dhe modet", 2)
    fig(doc, FIGS / f"spectrum_{REC}.png", "Spektri elastik dhe projektues", width=13)
    table(doc, ["Madhësia", "X", "Y"], [
        ("W mbi ±0.00 (kN)", f0(s4["W_above"]), f0(s4["W_above"])),
        ("T1 (s) / Sd(T1) (g)", f"{s4['T_x']:.2f} / {sd(s4['T_x'], s4['q']):.4f}",
         f"{s4['T_y']:.2f} / {sd(s4['T_y'], s4['q']):.4f}"),
        ("Fb, metoda e forcave anësore (kN)", f0(s4["Fb_X"]), f0(s4["Fb_Y"])),
        ("V në bazë, analiza modale (kN)", f0(s4["V_base"]["X"]), f0(s4["V_base"]["Y"])),
        ("V / W", f"{100 * s4['V_base']['X'] / s4['W_above']:.1f}%", f"{100 * s4['V_base']['Y'] / s4['W_above']:.1f}%")],
        widths=[8, 4, 4])
    last = s4["modes"][-1]
    p(doc, f"Me 60 mode Ritz masa kumulative arrin {100 * last['SumUX']:.0f}% (X) dhe {100 * last['SumUY']:.0f}% (Y) "
           "e masës totale të modelit (përfshirë bodrumin dhe themelin); mbi ±0.00 kalon 90%. Spektri ka kufirin e "
           "poshtëm β·ag = 0.059 g, që vepron për modat e para.")
    h(doc, "6.4 Driftet, efektet e rendit të dytë dhe përmbysja", 2)
    fig(doc, FIGS / f"drift_{REC}.png", "Driftet ν·dr/h, koeficienti θ dhe forcat prerëse të kateve", width=16)
    ov = s4["overturning"]
    amp_ok = s4["amp_required"] is not None and s4["amp_in_model"] >= s4["amp_required"] - 1e-3
    table(doc, ["Kontrolli", "Rezultati", "Kufiri", "Plotësohet"], [
        ("Drifti ν·dr/h max", f"{1000 * s4['drift_max']:.1f}‰", "5.0‰", yes(s4["drift_max"] <= 0.005)),
        ("θ max", f3(s4["theta_max"]), "≤ 0.20 me 1/(1-θ)", yes(s4["theta_max"] <= 0.2)),
        ("1/(1-θ) në model", f3(s4["amp_in_model"]), f"≥ {s4['amp_required']:.3f}", yes(amp_ok)),
        ("Përmbysja X / Y: Mp/Ma", f"{ov['X']['ratio']:.1f} / {ov['Y']['ratio']:.1f}", "≥ 1.5",
         yes(min(ov["X"]["ratio"], ov["Y"]["ratio"]) >= 1.5))], widths=[6, 3.5, 4, 2.5], status_col=3)


# ------------------------------------------------------------------ chapter 7: recommended, elements
def ch_rec_design(doc, rr):
    h(doc, "7. ZGJIDHJA E REKOMANDUAR: PROJEKTIMI I ELEMENTËVE")
    p(doc, "Elementët parësorë sizmikë projektohen për DCM (SSH EN 1998-1 Kap. 5.4): kolonat dhe trarët me ETABS "
           "(Eurocode 2-2004, CEN, DC Medium), bërthama dhe themelet me kontrolle të veçanta.")
    w, sh, cp = order(rr["check_walls"]), order(rr["check_wall_shear"]), order(rr["check_coupling"])
    h(doc, "7.1 Bërthama: muret", 2)
    p(doc, "Çdo kuti (A: W1-W4, B: W5-W7, W10, W11, C: W12-W15, D: W16) projektohet si prerje e përbërë me "
           "kontroll biaksial (SSH EN 1992-1-1 (5.39)) dhe prerje me fibra; për çdo kombinim sizmik merren njëkohësisht "
           "vlerat ekstreme të N, M2, M3, përfshirë tërheqjen nga trarët lidhës. Momenti në lartësi merret me "
           "mbështjellësen lineare të zhvendosur me hcr (§5.4.2.4(5)); VEd' = 1.5 VEd (§5.4.2.4(7)).")
    zones = [("K-3", "K00", "Bodrum"), ("K01", "K10", "Përdhe - kati 9"), ("K11", "K17", "Katet 10 - 16"),
             ("K18", "K21", "Katet 17 - 20")]
    rows = []
    for box in "ABCD":
        for a, b, name in zones:
            z = w[(w.box == box) & w.story.map(lambda s: STORIES.index(a) <= STORIES.index(s) <= STORIES.index(b))]
            i = z.rho_b.idxmax()
            rows.append((box, name, f"{100 * z.rho_b.max():.1f}%", z.loc[i, "web_v"] if "web_v" in z else "Ø22/16",
                         f2(z.nu_d.max()), f0(z.N_min.min()), f0(z.M3.max()), yes(z.ok.all())))
    table(doc, ["Kutia", "Zona", "ρ skajor", "Shpirti vert.", "νd", "N min (kN)", "M3 (kNm)", "Plotësohet"], rows,
          widths=[1.3, 3.2, 1.7, 2.1, 1.3, 2.2, 2.2, 2], size=8, status_col=7)
    p(doc, "ρ skajor = armimi gjatësor i elementit skajor lc = max(0.15 lw; 1.5 bw) në çdo skaj muri (0.5% ≤ ρ ≤ 4%); "
           "shpirti vertikal është më i lehti që plotëson kontrollin dhe ≥ 0.2% (SSH EN 1992-1-1 §9.6.2); armimi "
           "horizontal ≥ 0.1% dhe sipas forcës prerëse. Elementët skajorë mbështillen me stafa Ø10/10 në zonën "
           "kritike hcr dhe Ø10/15 më lart.")
    rows = []
    for wall, g in sh.groupby("wall", sort=False):
        x = g.loc[(g.V_ed / g.VRd_max).idxmax()]
        rows.append((wall, f"{100 * g.t.min():.0f}-{100 * g.t.max():.0f}", LEVEL[x.story], f0(x.V_ed), f0(x.VRd_max),
                     g.loc[g.Asw_req.idxmax(), "web"], yes(g.ok.all())))
    rows.sort(key=lambda t: int(t[0][1:]))
    table(doc, ["Muri", "t (cm)", "Kati kritik", "VEd' (kN)", "VRd,max (kN)", "Armimi horiz. max", "Plotësohet"],
          rows, widths=[1.4, 1.8, 1.8, 2.2, 2.4, 3, 2], size=8, status_col=6)
    h(doc, "7.2 Bërthama: trarët lidhës", 2)
    names = {"B71": "mbi derën e kutisë A", "B72": "holli, A-B (veri)", "B73": "dera e ashensorit B",
             "B74": "dera e ashensorit B", "B75": "hapja e kutisë C", "B76": "W12-W16 (jug)", "B77": "W15-W16",
             "B78": "holli, C-A", "B79": "holli, C-A", "B80": "holli, C-B", "B81": "W16-W7 (lindje)"}
    rows = []
    for lab, g in cp.groupby("label", sort=False):
        x = g.loc[g.V_ed.idxmax()]
        diag = g[~g.conv_ok]
        arm = ("konvencional" if diag.empty else
               f"diagonal {int(diag.n32_diag.max())}Ø{int(diag.loc[diag.n32_diag.idxmax(), 'phi_diag'])}")
        rows.append((lab, names.get(lab, ""), f"{100 * g.b.min():.0f}-{100 * g.b.max():.0f}×{100 * x.h:.0f}",
                     f2(x.L), f0(x.V_ed), arm, yes(g.ok.all())))
    rows.sort(key=lambda t: int(t[0][1:]))
    table(doc, ["Trau", "Pozicioni", "b×h (cm)", "L (m)", "VEd max (kN)", "Armimi", "Plotësohet"], rows,
          widths=[1.3, 3.4, 2.2, 1.3, 2.2, 3.4, 2], size=8, status_col=6)
    p(doc, "Të gjithë trarët e bërthamës janë 100 cm të thellë (nga soleta deri te koka e derës; lartësia e lirë "
           "2.50 m), me gjerësi sa muri. Ku ETABS nuk gjen armim konvencional, trau armohet diagonalisht (SSH EN 1998-1 "
           "§5.5.3.5): VEd ≤ 2·Asi·fyd·sin α, çdo diagonale me stafa Ø10/10 dhe ankorim 1.5 lbd në mur. Në trarët "
           "e tjerë armimi konvencional plotëson edhe kushtet e DCM. Ngurtësia në model: 0.2 EI.")
    h(doc, "7.3 Kolonat", 2)
    c = order(rr["check_columns"])
    table(doc, ["Kati", "Ø (cm)", "Klasa", "NEd sizm. (kN)", "νd", "As,nev (cm²)", "Armimi", "Stafa", "ωwd nev/ωwd",
                "Plotësohet"],
          [(LEVEL[x.story], f"{100 * x.D:.0f}", f"C{int(x.fck)}", f0(x.N_seis), f2(x.nu_d), f1(x.As_req),
            x.bars, x.trans, f"{x.omega_req:.3f}/{x.omega_prov:.3f}" if x.omega_req else "-", yes(x.ok))
           for x in c.itertuples()],
          widths=[2.2, 1.1, 1.2, 2, 1.1, 1.8, 1.6, 1.8, 2.2, 1.7], size=7, status_col=9)
    p(doc, "νd ≤ 0.65 (§5.4.3.2.1(3)). Armimi gjatësor: më i lehti me As ≥ As,nev (ETABS) dhe ≥ 1% Ac, shufra ≤ 200 mm "
           "larg njëra-tjetrës. Mbështjellja α·ωwd ≥ 30 μφ νd εsy,d bc/b0 - 0.035 (μφ = 2q0 - 1) kontrollohet në "
           "zonat kritike në bazë të kolonës (mbi themel dhe mbi ±0.00, ku formohen nyjat plastike); në katet e tjera "
           "spiralja plotëson forcën prerëse dhe hapin s ≤ min(b0/2; 175 mm; 8 dbL) (§5.4.3.2.2). Spirale + 2 stafa "
           "të brendshme; zona kritike lcr = max(D; lcl/6; 0.45 m); në katin përdhe (6.47 m) dhe në katet 4.90 m "
           "stafat e zonës kritike vazhdojnë në gjithë lartësinë. Kolona e kontrolluar është më e ngarkuara e katit; "
           "e njëjta prerje përdoret për të gjitha 31 kolonat.")
    h(doc, "7.4 Trarët", 2)
    b = rr["check_beams"]
    for sec, name in (("T-70x40", "Trarët e sheshtë 70×40"), ("T-EDGE", "Trarët perimetrikë 40×80")):
        g = b[b.DesignSect == sec] if "DesignSect" in b else b
        if len(g):
            p(doc, f"{name}: armimi i nevojshëm lart mesatarisht {g.AsTop.median():.0f} cm², 95% ≤ "
                   f"{g.AsTop.quantile(0.95):.0f} cm², max {g.AsTop.max():.0f} cm²; poshtë max {g.AsBot.max():.0f} cm²; "
                   f"stafa max {g.Vrebar.max():.1f} cm²/m. {'Plotësohen të gjithë.' if g.ok.all() else 'Disa nuk plotësohen.'}")
    p(doc, "Trarët perimetrikë 40×80 janë elementë parësorë: zona kritike lcr = hw = 80 cm në të dy skajet, stafa "
           "s ≤ min(hw/4; 24 dbw; 225; 8 dbL); armimi lart ≥ 2Ø16 i vazhduar në gjithë perimetrin (lidhje "
           "perimetrale). Përdredhja në trarët e sheshtë është përdredhje pajtueshmërie (§6.3.1(2)): stafa të "
           "mbyllura dhe armim anësor minimal.")
    h(doc, "7.5 Soletat", 2)
    sl = rr["s05c"]["slabs"]
    rows = []
    for st, x in sl.items():
        if x["type"] == "SL-20":
            rows.append((LEVEL[st], "20 cm e plotë", f1(x["M_bot"]), f1(x["M_top"]),
                         f"{x['As_bot']:.1f} / {x['As_top']:.1f} cm²/m", yes(x["ok"])))
        else:
            rows.append((LEVEL[st], "kasetë 40 cm", f1(x["M_bot"]), f1(x["M_top"]),
                         f"{x['As_bot_rib']:.1f} / {x['As_top_rib']:.1f} cm²/brinjë", yes(x["ok"])))
    table(doc, ["Kati", "Soleta", "M+ (kNm/m)", "M- (kNm/m)", "As poshtë / lart", "Plotësohet"], rows,
          widths=[2.2, 2.6, 2.2, 2.2, 4.6, 2.2], status_col=5)
    p(doc, "Soleta me kasetë: pllaka 7 cm + masetto çimentoje ≥ 5 cm, brinjë 16 cm çdo 65 cm, stafa Ø8/20 në "
           "brinjë, zonë e plotë rreth kolonave dhe mureve. Soletat 20 cm: mbulesë 35 mm poshtë (R120).")
    h(doc, "7.6 Gjatësitë e ankorimit dhe të xhuntimit", 2)
    an = rr["s05d"]["anchorage"]
    table(doc, ["Ø (mm)", "lbd C35/45 (cm)", "l0 C35/45 (cm)", "lbd C45/55 (cm)", "l0 C45/55 (cm)"],
          [(x["phi"], x["C35/45"][0], x["C35/45"][1], x["C45/55"][0], x["C45/55"][1]) for x in an],
          widths=[2, 3, 3, 3, 3])
    p(doc, "SSH EN 1992-1-1 §8.4, §8.7: lidhje e mirë, σsd = fyd, xhuntim 50% në një prerje (α6 = 1.4). Për C50/60 "
           "dhe C60/75 përdoren vlerat e C45/55 (në anën e sigurisë). Shufrat e kolonave dhe të elementëve skajorë "
           "xhuntohen jashtë zonave kritike.")
    h(doc, "7.7 Deformimet dhe elementët jo-strukturorë", 2)
    p(doc, "Shigjetat nën ngarkesat e shfrytëzimit kufizohen sipas SSH EN 1992-1-1 §7.4 (L/250 afatgjatë, L/500 për "
           "elementë që mbajnë mure); soleta me kasetë 40 cm dhe soletat 20 cm plotësojnë raportin L/d për hapësirat "
           "e rrjetës radiale (≤ 8.9 m). Muret ndarëse dhe mbushëse lidhen me kolonat dhe trarët me ankera çdo "
           "50 - 60 cm, me brez beton-arme në mes për mure mbi 4 m (katet 4.90 m dhe 6.47 m); fasada dhe parapetet "
           "lidhen për Fa = Sa·Wa·γa/qa (§4.3.5.2). Driftet e kateve (≤ 3.7‰ < 5‰) i mbrojnë elementët e brishtë.")


# ------------------------------------------------------------------ chapter 8-9: foundation, fire
def ch_found_fire(doc, rr):
    R.ch_foundation(doc, 8, rr)
    h(doc, "8.8 Mbrojtja e gropës", 2)
    p(doc, "Mbrojtja e gropës (sipas të dhënave: perde pilotash Ø1000, L = 28 m, me 3 rreshta ankerash çdo 2.2 m) "
           "projektohet veçmas. Gropa ka thellësi ≈ 15.7 m dhe uji është në -4.50 m: drenazhi mban ujin ≥ 0.5 m nën "
           "fundin e gërmimit derisa pesha e ndërtesës të mjaftojë kundër ngritjes (Kap. 8.6).")
    h(doc, "9. REZISTENCA NDAJ ZJARRIT DHE INTEGRITETI STRUKTUROR")
    table(doc, ["Elementi", "Kërkesa R120 (b / a, mm)", "Në projekt (b / a, mm)", "Plotësohet"],
          [(x["element"], x["req"], x["prov"], yes(x["ok"])) for x in rr["s05d"][REC]],
          widths=[7, 3.4, 3.4, 2.2], status_col=3)
    t = rr["s05d"]["ties"]
    bullets(doc, [
        f"Lidhje horizontale të brendshme për L = {t['L']:.1f} m: Ti = {t['Ti']:.0f} kN → As = {t['As_i']:.1f} cm² "
        "(≥ 3Ø25 të vazhduara në çdo tra).",
        f"Lidhje perimetrale: Tp = {t['Tp']:.0f} kN → As = {t['As_p']:.1f} cm² (armimi i vazhduar i trarëve "
        "perimetrikë 40×80).",
        f"Lidhje vertikale: kolonat dhe muret të vazhduara nga themeli në tarracë (tërheqje {t['Nv']:.0f} kN).",
        "Goditja e automjeteve në parkim: Fdx = 50 kN, Fdy = 25 kN në 0.5 m - kolonat Ø90 i përballojnë."])


# ------------------------------------------------------------------ chapter 10: actions for the engineer
def ch_actions(doc, ra, rr):
    h(doc, "10. ÇFARË DUHET TË NDRYSHOJË PROJEKTUESI")
    h(doc, "10.1 Ndryshimet në vizatime", 2)
    cr = order(rr["check_columns"])
    nu_a = ra["check_columns"].nu_d.max()
    table(doc, ["Elementi", "DWG origjinal", "Zgjidhja e rekomanduar", "Pse"], [
        ("Trarët e bërthamës (mbi dyert dhe mbi korridorin e hollit)", "40×40 të sheshtë",
         "b = trashësia e murit, h = 100 cm, të varur nga soleta; armim diagonal ku kërkohet (Kap. 7.2)",
         "Bëjnë bërthamën të punojë si një e tërë; 40×40 nuk armohen"),
        ("Trarë perimetrikë (i ri)", "-", "40×80 midis kolonave të fasadës: K31-K1-K4-K7-K8, K20-K22-K26-K29, "
                                         "K11-K12-K14-K17-K19, përdhe - tarracë",
         "Ndalojnë rrotullimin → q = 2.88"),
        ("Muret e bërthamës", "40 cm, C45/55", "60 cm C50/60 (bodrum), 50 cm C50/60 (përdhe - kati 9), 40 cm (10 - 16), "
                                               "30 cm (17 - 20)", "Përkulje + N, forca prerëse në bodrum"),
        ("Muret e brendshme të ashensorit", "25 / 20 cm", "25 cm", "R120"),
        ("Kolonat", "Ø80 C45/55", "Ø90 C60/75 (bodrum); Ø80 C60/75 (përdhe - kati 4), C50/60 (5 - 7), C45/55 (8 - 20)",
         f"νd ≤ 0.65 (DWG: {nu_a:.2f})"),
        ("Soleta me kasetë", "pllaka 5 cm, brinjë 15 cm", "pllaka 7 cm + masetto ≥ 5 cm, brinjë 16 cm, stafa Ø8/20",
         "R120"),
        ("Soletat 20 cm", "-", "mbulesë 35 mm poshtë", "R120"),
        ("Pllaka e themelit", "3 rrjeta Ø22/16", "2 rrjeta Ø22/16 në çdo faqe + shtesa nën bërthamë (Kap. 8.4)",
         "As,min dhe momentet"),
        ("Muret e bodrumit", "30 cm", "30 cm, Ø20/9 vertikal nga dheu + lidhëse (Kap. 8.7)", "Presioni + tërmeti")],
        widths=[3.6, 2.6, 6.2, 3.6], size=8)
    h(doc, "10.2 Detaje që duhet të vizatohen", 2)
    bullets(doc, [
        "Kafazet diagonale të trarëve lidhës: diagonalet ankorohen 1.5 lbd në mur, stafa Ø10/10 rreth çdo diagonaleje, "
        "armim minimal horizontal dhe vertikal i trarit (EN 1998-1 §5.5.3.5).",
        "Elementët skajorë të mureve: armimi gjatësor sipas Kap. 7.1, stafa Ø10/10 në hcr, xhuntime jashtë hcr.",
        "Trarët perimetrikë 40×80: nyjat me kolonat Ø80 (armimi i trarit kalon brenda kolonës), stafa të dendura në "
        "80 cm nga kolona, vazhdimësia e armimit lart dhe poshtë në gjithë perimetrin.",
        "Kolonat: spirale + 2 stafa të brendshme sipas Kap. 7.3; zona kritike në gjithë lartësinë e katit përdhe dhe "
        "të kateve 4.90 m.",
        "Soleta me kasetë: zona të plota rreth kolonave dhe mureve, stafa Ø8/20 në brinjë.",
        "Shirita vonues betonimi në themel dhe bodrum çdo 30 - 40 m; hidroizolimi i bodrumit."])
    h(doc, "10.3 Pika për t'u konfirmuar", 2)
    bullets(doc, [
        "Miratimi i arkitektit për trarët perimetrikë 40×80 (tra 40 cm nën soletë mbi dritaret e fasadës) dhe për "
        "trarët 100 cm mbi korridorin e hollit (lartësia e lirë 2.50 m).",
        "Parametrat e shtresës 3 (φ' = 35°, c' = 0) dhe ks nga raporti gjeologjik i sheshit.",
        "Disponueshmëria e betonit C60/75 me kontroll cilësie në kantier (kolonat bodrum - kati 4).",
        "Hipotezat e modelit: trarët lidhës 0.2 EI; soleta ±0.00 diafragmë e ngurtë (kufi i sipërm për prerjen në "
        "bodrum); përdredhja e trarëve të sheshtë si përdredhje pajtueshmërie.",
        "Numrat e licencës; mbrojtja e gropës (projekt i veçantë)."])


def ch_conclusion(doc, ra, rr, Q):
    h(doc, "11. PËRFUNDIME")
    s4a, s4r = ra["s04"], rr["s04"]
    p(doc, f"Projekti konstruktiv origjinal i TOWER 21 nuk është i sigurt: ndërtesa është fleksibël në përdredhje "
           f"(q = {s4a['q']:.1f}), kolonat dhe bërthama janë të mbingarkuara, arkitrarët e bërthamës nuk armohen dhe "
           "disa elementë nuk kanë rezistencën R120. Projekti nuk duhet zbatuar pa ndryshime.")
    qa, qr = Q["asdrawn"], Q[REC]
    p(doc, f"Zgjidhja e rekomanduar lidh kutitë e bërthamës dhe shton trarë perimetrikë 40×80 në fasadë. Ndërtesa "
           f"bëhet sistem me mure të lidhura jo-fleksibël në përdredhje (q = {s4r['q']:.2f}) dhe plotëson të gjitha "
           f"kontrollet e SSH EN 1998-1, 1992-1-1, 1992-1-2 dhe 1997-1, me drift {1000 * s4r['drift_max']:.1f}‰. "
           f"Kërkon {pct(qr['concrete_total'], qa['concrete_total'])} beton dhe {pct(qr['steel_total'], qa['steel_total'])} "
           "çelik ndaj projektit origjinal (i cili nuk plotëson kodin) dhe ruan planin arkitektonik, kolonat Ø80 mbi "
           "tokë dhe fasadën.")
    p(doc, "Ky relacion është përgatitur nga modeli ETABS dhe kontrollet e dokumentuara; duhet të shqyrtohet dhe të "
           "nënshkruhet nga projektuesi i licencuar para dorëzimit.")


def main():
    OUT.mkdir(exist_ok=True)
    rs = {v: load(v) for v in ["asdrawn"] + OPTS if (DATA / v / "results_s04.json").exists()}
    ra, rr = rs["asdrawn"], rs[REC]
    Q = json.loads((DATA / "quantities.json").read_text(encoding="utf-8"))
    R.figures(rr, REC)
    doc = new_doc()
    cover(doc)
    p(doc, "PËRMBAJTJA", bold=True)
    toc(doc)
    page_break(doc)
    ch_summary(doc, ra, rr, Q)
    page_break(doc)
    ch_object(doc, ra)
    ch_basis(doc, rr)
    page_break(doc)
    ch_deficiencies(doc, ra, rr)
    page_break(doc)
    ch_options(doc, Q, rs)
    page_break(doc)
    ch_rec_global(doc, rr)
    ch_rec_design(doc, rr)
    ch_found_fire(doc, rr)
    ch_actions(doc, ra, rr)
    ch_conclusion(doc, ra, rr, Q)
    page_break(doc)
    R.appendix(doc, rr)
    path = OUT / "Relacion_Konstruktiv_dhe_Alternativat_TOWER21.docx"
    doc.save(path)
    print("written", path)
    if "--no-pdf" not in sys.argv:
        print("pdf pages:", to_pdf(path))


if __name__ == "__main__":
    main()
