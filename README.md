# Tower 21: scripted ETABS seismic design of a 21-storey tower

**A Python pipeline that drives ETABS through its COM API. It builds, loads, analyses and checks a 21-storey +
4-basement reinforced-concrete tower to Eurocode 2 / Eurocode 8 (DCM). It compares ~9 structural schemes and their
sensitivity variants, then generates the full design package: report, drawings, rebar drawings, IFC and an
interactive 3D model.**

![Python](https://img.shields.io/badge/Python-3.12+-3776AB) ![ETABS](https://img.shields.io/badge/ETABS-22.5%20OAPI-0a5c8a) ![Eurocodes](https://img.shields.io/badge/codes-EN%201990%20%C2%B7%201992%20%C2%B7%201998-6b7280) ![License](https://img.shields.io/badge/license-All%20rights%20reserved-lightgrey)

> Design study. Every result is for review and signature by a licensed structural engineer and is not for
> construction as is. Client and project identifiers were removed from this repository. The source DWG, the model
> files and the project data are not included.

## The problem

The architect's structure for a 79 m tower (21 storeys over 4 basements, high-seismicity site, agR = 0.294 g, soil
C) had never been checked. Clicking a model together in ETABS by hand would take days per scheme and is hard to
repeat. Comparing many schemes fairly, with the same loads, the same checks and the same quantity take-off, is not
realistic that way.

This project makes the whole design **reproducible from code**: one command per scheme rebuilds the ETABS model from
the DWG geometry, re-runs the analysis and every check, and writes the results to JSON/CSV. The same geometry then
drives the drawings, the IFC model and the report.

## Key features

- **DWG → model:** `s01_geometry.py` extracts columns, core walls, beams, slab outlines and basement walls from the
  DXF with ezdxf and aligns the plan sheets. `s02_build_model.py` builds the ETABS model:
  - 25 storeys and a 2.5 m raft on area springs
  - Circular columns D80–D110, core and curved walls 30–50 cm, coupling beams up to 45×200
  - A waffle slab
  - Cracked-stiffness property modifiers
  - C35/45 to C60/75 concrete and B500C steel
- **Loads and actions (`s03`):**
  - 14 load patterns, including facade, wind storey forces, earth and water pressure
  - User-defined EC8 design and elastic spectra
  - 60-mode Ritz modal analysis
  - Ex / Ey (design) and Ex-el / Ey-el (elastic, for drift) response-spectrum cases with 5% accidental eccentricity
  - Mass source G + ψ2·Q
  - 21 EN 1990 combinations and envelopes
- **Seismic classification (`s04`):**
  - Regularity in plan (including the plan-recess rule of EN 1998-1 §4.2.3.2(4)) and in elevation
  - Torsional flexibility (r/ls) and the structural system
  - Behaviour factor q, modal vs lateral-force base shear
  - Interstorey drift and the P-Δ sensitivity θ with the 1/(1−θ) amplification
  - Overturning
- **Member design and checks (`s05*`):**
  - ETABS concrete frame design to Eurocode 2-2004, with combos and code set through the API
  - Scripted DCM checks: core walls and boundary elements, wall shear, coupling beams with diagonal reinforcement,
    columns (νd), raft, slabs, fire R120, ties, anchorage, backstay effect at ±0.00
- **Option study:** about nine structural schemes, each on its own git branch or tag. Each has sensitivity variants:
  coupling-beam stiffness, soil spring ×0.5 / ×2, rigid diaphragm, backstay upper bound.
- **Advanced analyses:**
  - Nonlinear static pushover (EN 1998-1 N2 method, fibre wall hinges, ASCE 41 hinges) on a copy of the model; one push direction is post-processed so far
  - Staged construction in 56 stages
- **Deliverables from code:**
  - Albanian report (python-docx → PDF)
  - Structural drawings K-01…K-08 and rebar drawings A-01…A-06 (ezdxf → DXF, then headless AutoCAD → DWG)
  - An IFC4 model (ifcopenshell) with a reinforcement property set
  - A self-contained three.js 3D viewer

## Screenshots

| Interactive 3D model (`s11_html3d.py`)* | ETABS model as built by the scripts |
|---|---|
| ![3D viewer](docs/images/viewer_3d.png) | ![ETABS model](docs/images/etabs_model.png) |

\*Captured with Playwright from the generated HTML. The project name in the panel header was redacted for this
screenshot.

**First three mode shapes** (T = 2.78 s Y, 2.49 s X, 2.15 s torsion):

![Mode shapes](docs/images/modes.png)

| Design spectrum and main periods | Drift, P-Δ θ and storey shear |
|---|---|
| ![Spectrum](docs/images/spectrum.png) | ![Drift](docs/images/drift.png) |

**Core-wall shear utilisation VEd / VRd,max per storey:**

![Wall shear utilisation](docs/images/wall_shear_utilisation.png)

## Architecture

![Pipeline](docs/images/architecture.svg)

```mermaid
flowchart LR
    DWG[Architect's DWG / DXF] --> S01[s01 geometry<br/>ezdxf]
    S01 --> S02[s02 build model<br/>comtypes -> ETABS 22.5]
    S02 --> S03[s03 loads, EC8 spectrum,<br/>Ritz modal, combos]
    S03 --> S04[s04 seismic classification<br/>q, drift, theta]
    S04 --> S05[s05 member checks<br/>EC2 / EC8 DCM]
    S05 --> SENS[sensitivity, pushover,<br/>staged construction]
    S04 --> REP[report DOCX/PDF]
    S05 --> DRW[drawings + rebar DXF/DWG]
    SENS --> IFC[IFC4 + 3D HTML]
```

| Script group | Role |
|---|---|
| `etabs.py` | Thin COM layer: start ETABS or attach to the window by title, any display table as a pandas DataFrame, return-code checks |
| `s00`–`s05*` | Connection test, geometry, model build, loads, seismic, member checks |
| `s06`–`s15` | Reports, quantities, figures, mode shapes, 3D HTML |
| `t01`–`t14`, `z00`–`z16` | Scheme studies, drawings, IFC, rebar drawings, packaging, transfer structure, pushover, staged construction |
| `run_all.sh` | One command per variant: build → checks → snapshot |

## Results (final scheme)

From the saved analysis output of the scheme that keeps the architecture unchanged:

| Quantity | Value |
|---|---|
| Periods T₁ / T₂ / T₃ | 2.78 s (Y) / 2.49 s (X) / 2.155 s (torsion) |
| Structural system | Wall-equivalent dual system, not torsionally flexible |
| Behaviour factor q | 2.64 (q₀ 3.3, irregular in plan and in elevation) |
| Design base shear | X 23,000 kN / Y 19,750 kN |
| Max drift dr·ν/h | 3.3 ‰ (3.8 ‰ with P-Δ amplification), limit 5 ‰ |
| Max θ | 0.113 → amplification 1.13 needed, 1.17 used |
| Modal mass (60 Ritz modes) | 100 % in X and Y |

## Tech stack

Python 3.12 · ETABS 22.5 OAPI through comtypes (COM) · pandas · NumPy · SciPy · Matplotlib · ezdxf · ifcopenshell ·
python-docx · openpyxl · uv · AutoCAD Core Console (DXF → DWG) · three.js (viewer) · git (one branch or tag per
scheme).

## Setup and run

Requirements: Windows, a licensed ETABS 22.5, and Python 3.12 with [uv](https://docs.astral.sh/uv/). The project
geometry (`data/tower21.dxf` → `data/geometry.json`) is not included, so you need your own DXF prepared the same way.

```bash
uv sync
cd scripts
uv run python s00_connection_test.py     # starts ETABS, builds a 1-storey frame, checks the self-weight reaction
uv run python s01_geometry.py            # DXF -> data/geometry.json + overlay plots
bash run_all.sh <variant> <q> <1/(1-theta)>   # e.g. bash run_all.sh rec 2.64 1.00
uv run python s04b_torsion.py <variant>       # direct torsional-radius check
uv run python s07_quantities.py <variants...> # concrete and steel per variant
uv run python s11_html3d.py <variant>         # interactive 3D HTML
```

Variants are defined in the `CFG` dictionary in `scripts/s02_build_model.py`. Logs go to `model/<variant>_*.log` and
results to `data/<variant>/`. No environment variables or secrets are used.

### ETABS API lessons learned

- `File.Save(path)` acts as *Save As* and drops the analysis results; use `File.Save()` after an analysis.
- `DesignConcrete.SetCode` clears the results too, so call it before `RunAnalysis`.
- Attach by window title, with exactly one matching ETABS window open.
- Hiding the object view during the build makes model generation ~100× faster.

## Roadmap

- Finish the pushover post-processing (hinge-state table export) for all four push directions
- Package the COM layer as a reusable `etabs-py` helper with typed table access
- Continuous comparison against an independent lightweight Python model for quick scheme screening

## License

Copyright (c) 2026 Fabion Minaj. All rights reserved. See [LICENSE](LICENSE).
