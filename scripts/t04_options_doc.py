"""All typical-floor options in one document for the user's choice (Albanian): an overview page (all plans + a table)
and one page per option (large plan, numbers, pros / cons). A4 landscape PDF + overview PNG.
Usage: uv run python t04_options_doc.py  -> report/Opsionet_e_skemes_TOWER21_v2.pdf, figures/opsionet_te_gjitha.png"""
import json
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from matplotlib.backends.backend_pdf import PdfPages  # noqa: E402

import s08_figures as F8  # noqa: E402
from t03_schemes_board import counts, rls  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]
DATA, FIGS, OUT = ROOT / "data", ROOT / "figures", ROOT / "report"
GREEN, RED = "#1e8449", "#c0392b"
# (variant, name, title, what it is, pros, cons)
OPTIONS = [
    ("lw_sr", "L", "3 mure të drejta në krahë (zgjidhja e vjetër)",
     "Bërthama e lidhur + 3 mure 30 cm të drejta midis kolonave ekzistuese (K5-K3, K23-K20, K16-K14). Të 31 kolonat "
     "mbeten.",
     ["e verifikuar plotësisht, ka relacion (v3)", "më pak mure të reja (21 m për kat)", "planimetria ndryshon pak"],
     ["nuk ka mure harkore: nuk është ideja jote"]),
    ("tr", "T1", "Skica jote: harqe + rreth R 4.3 m",
     "Mure harkore në anën e krahëve nga bërthama, me dyer, të lidhura me bërthamën; rreth R 4.3 m në krahun e "
     "sipërm; kolona në qendër të krahëve anësore; trarë rrezorë.",
     ["ideja jote e plotë", "skemë trarësh e rregullt"],
     ["ndërtesa rrotullohet shumë (0.89 < 1.0)", "muret skajore të harqeve shumë të ngarkuara"]),
    ("trp_b", "T2a", "Rreth i hapur nga jugu (patkua)",
     "Si T1, por pjesa jugore e rrethit hiqet.", ["më pak mur"], ["më keq: rrethi i hapur nuk punon (0.80)"]),
    ("trp_c", "T2b", "Patkua + 2 dyer në krahët e sipërm",
     "Si T2a, me dy dyer në secilin krah harkor të sipërm.", ["më shumë hapje"], ["0.81 < 1.0"]),
    ("trp_d", "T2c", "Patkua R 5.5 m + 2 dyer",
     "Si T2b, me rreth më të madh (R 5.5 m).", ["rrethi i madh ndihmon (+0.10)"], ["ende 0.92 < 1.0"]),
    ("trp_e", "T2d", "Patkua + krahët e sipërm me trarë të sheshtë",
     "Si T2b, krahët e sipërm lidhen me bërthamën me trarë 70×40 (jo 100 cm).", ["lidhje më të lehta"],
     ["0.83 < 1.0"]),
    ("trp_u", "TU", "Shënimet e tua: rreth në 4 copa, K30 → KW",
     "Kolona K30 (dhe K20) zhvendosen te fasada ku takohen krahët; tra prej saj te rrethi dhe te bërthama; rrethi "
     "ndahet në 4 copa muri me hapje midis.",
     ["planimetri e lirë rreth rrethit", "trarë të rregullt te fasada"],
     ["rrotullohet shumë (0.70): 4 copa të hapura nuk e mbajnë rrotullimin"]),
    ("trp_f", "T4", "Skica jote + rreth i mbyllur R 5.5 m",
     "Si T1, por rrethi i krahut të sipërm bëhet më i madh (R 5.5 m) dhe mbetet i mbyllur me 2 dyer nga holli.",
     ["kalon kodin (1.07)", "më afër idesë sate", "19 kolona, trarë të rregullt"],
     ["rezervë e vogël (7%)", "duhen trashur muret harkore në katet e poshtme"]),
    ("trp_r3", "T3", "Tre rrathë të mbyllur (një në çdo krah)",
     "Si T1, plus një rreth i mbyllur R 4.3 m në qendër të krahëve anësore (në vend të kolonave CL, CR).",
     ["kalon me rezervë të mirë (1.19)", "tre krahë të njëjtë, shumë i rregullt", "17 kolona"],
     ["më shumë mure (103 m për kat)", "dhoma të rrumbullakëta në të tre apartamentet"]),
    ("trp_conD", "D", "Korniza + mure harkore në anën e jashtme",
     "Në çdo krah: kolonë e madhe në qendër, rreth trarësh R 4.5 m me 2–3 kolona, dhe mur harkor b.a. në pjesën e "
     "jashtme të rrethit (120°, me një derë). Trarë rrezorë nga qendra te çdo kolonë e fasadës. Bërthama lidhet me "
     "rrathët me trarë 70×40; asnjë mur i ri pranë bërthamës.",
     ["kalon kodin (1.18), njësoj si L", "pak mure (25 m për kat)", "zona rreth bërthamës e lirë",
      "fortësia si L (periodat 2.7 / 2.9 s)"],
     ["28 kolona: një kolonë e madhe në mes të çdo apartamenti", "muret harkore kalojnë nëpër dhomat e jashtme",
      "armimi dhe kontrollet e plota ende pa bërë"]),
]


def numbers(v):
    """Periods and direct r/ls of a variant."""
    p = DATA / v / "probe.json"
    if p.exists():
        d = json.loads(p.read_text())
        return d["T_x"], d["T_y"], d["T_t"], d["rx_ls_direct"], d["ry_ls_direct"]
    s4 = json.loads((DATA / v / "results_s04.json").read_text())
    r = rls(v)
    return s4["T_x"], s4["T_y"], s4["T_tors"], r[0], r[1]


def plan(ax, v, labels=True):
    s = F8.load(v)
    F8.draw_plan(ax, s, "K02", labels=labels)
    ax.set_xlim(-19, 31), ax.set_ylim(-11, 26)
    return s


def overview():
    nr = math.ceil(len(OPTIONS) / 3)
    fig, axes = plt.subplots(nr, 3, figsize=(19, 5.7 * nr))
    rows = []
    for ax, (v, name, title, *_rest) in zip(axes.ravel(), OPTIONS):
        s = plan(ax, v, labels=False)
        tx, ty, tt, rx, ry = numbers(v)
        ncol, wall = counts(s)
        ok = min(rx, ry) >= 1.0
        ax.set_title(f"{name} – {title}", fontsize=12, fontweight="bold")
        ax.text(0.5, -0.01, f"r/ls = {min(rx, ry):.2f}  {'✓ KALON' if ok else '✗ nuk kalon'}\n{ncol} kolona · "
                f"{wall:.0f} m mure të reja / kat", transform=ax.transAxes, ha="center", va="top", fontsize=12,
                color=GREEN if ok else RED, fontweight="bold")
        rows.append((name, min(rx, ry), ok))
    for ax in axes.ravel()[len(OPTIONS):]:
        ax.axis("off")
    fig.suptitle("TOWER 21 – të gjitha opsionet e katit tip (r/ls ≥ 1.0 = ndërtesa nuk rrotullohet shumë)",
                 fontsize=15)
    plt.tight_layout(rect=(0, 0, 1, 0.97))
    out = FIGS / "opsionet_te_gjitha.png"
    fig.savefig(out, dpi=110, bbox_inches="tight")
    return fig, out


def page(v, name, title, what, pros, cons):
    fig = plt.figure(figsize=(16.5, 11.7))
    ax = fig.add_axes((0.01, 0.04, 0.62, 0.86))
    s = plan(ax, v)
    tx, ty, tt, rx, ry = numbers(v)
    ncol, wall = counts(s)
    ok = min(rx, ry) >= 1.0
    fig.text(0.02, 0.95, f"Opsioni {name}: {title}", fontsize=19, fontweight="bold")
    x0, y = 0.65, 0.88
    fig.text(x0, y, "Çfarë është", fontsize=13, fontweight="bold")
    y -= 0.03
    import textwrap
    for line in textwrap.wrap(what, 52):
        fig.text(x0, y, line, fontsize=11.5)
        y -= 0.026
    y -= 0.02
    fig.text(x0, y, "Numrat", fontsize=13, fontweight="bold")
    y -= 0.035
    for lab, val, good in (("Rrotullimi r/ls (duhet ≥ 1.0)", f"{min(rx, ry):.2f}", ok),
                           ("   drejtimi X / Y", f"{ry:.2f} / {rx:.2f}", None),
                           ("Periodat X / Y / rrotullim", f"{tx:.2f} / {ty:.2f} / {tt:.2f} s", None),
                           ("Kolona", f"{ncol}", None), ("Mure të reja për kat", f"{wall:.0f} m", None)):
        fig.text(x0, y, lab, fontsize=11.5)
        fig.text(x0 + 0.24, y, val, fontsize=12, fontweight="bold",
                 color=(GREEN if good else RED) if good is not None else "k")
        y -= 0.03
    y -= 0.015
    fig.text(x0, y, "Pse po", fontsize=13, fontweight="bold", color=GREEN)
    y -= 0.03
    for t in pros:
        fig.text(x0, y, "+ " + t, fontsize=11.5, color=GREEN)
        y -= 0.027
    y -= 0.01
    fig.text(x0, y, "Pse jo", fontsize=13, fontweight="bold", color=RED)
    y -= 0.03
    for t in cons:
        for i, line in enumerate(textwrap.wrap(t, 50)):
            fig.text(x0, y, ("– " if i == 0 else "  ") + line, fontsize=11.5, color=RED)
            y -= 0.027
    fig.text(x0, 0.06, "✓ KALON KODIN" if ok else "✗ NUK KALON (rrotullohet shumë)", fontsize=20, fontweight="bold",
             color=GREEN if ok else RED)
    fig.text(0.02, 0.015, "Kati tip (K02). E kuqe = mure harkore b.a.; portokalli = trarë 100 cm (lidhje / mbi dyer); "
             "kafe = trarë 70×40 brenda soletës; blu = kolona të reja në qendër. Themeli për të gjitha: F1, pllakë 2.50 m.",
             fontsize=10, color="#555")
    return fig


def main():
    OUT.mkdir(exist_ok=True)
    pdf_path = OUT / "Opsionet_e_skemes_TOWER21_v2.pdf"
    with PdfPages(pdf_path) as pdf:
        fig, png = overview()
        pdf.savefig(fig)
        plt.close(fig)
        for opt in OPTIONS:
            fig = page(*opt)
            pdf.savefig(fig)
            plt.close(fig)
    print(pdf_path, png)


if __name__ == "__main__":
    main()
