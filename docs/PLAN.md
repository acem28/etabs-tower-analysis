# Tower 21 — ETABS model & structural report (approved plan, 2026-11-06)

Goal: Albanian "Relacion Teknik Konstruktiv" for TOWER 21 (21 storeys + 4 basements,
<street>, Tirana; developer <client>; author <design studio>, Ing. <Inxhinieri i licencuar>),
same chapters as the reference example, every number from our ETABS 22.5 model. Target: Tue 2026-11-10 20:00.

## Decisions (user, 2026-11-06)
| Topic | Decision |
|---|---|
| Codes | SSH EN (Eurocodes), EN recommended values where no Albanian NA |
| Site data | Seismic + geotech values from the handwritten notes, used as given (agR 0.294g, soil C, S 1.15, TB/TC/TD 0.20/0.60/2.00, water -4.50) |
| Concrete | C35/45: raft, basement walls, slabs, beams. C45/55: columns, core walls. Steel B500C |
| Heights | DWG section: 18 storeys x 3.50 + 2 x 4.90 (9->10, 16->17), top slab +79.27 |
| Shoring | Out of scope (separate design) |
| ETABS link | Python + comtypes scripts (primary); csi-etabs MCP (rclab-auth/csi-mcp v1.0.0) installed for interactive work |

## Defaults (change if wrong)
- Waffle slab 40 cm: top slab 5 cm, ribs 15 cm @ 65 cm, polystyrene filler (G self = 5 kN/m2 as given)
- Beams 70x40 = 70 wide x 40 deep; flush with waffle, 20 cm downstand under 20 cm slabs
- Q: values from notes, upper end of each range; roof (H) 0.4 + snow 0.4
- Groundwater -4.50 from ±0.00; facade line load ~3.5 kN/m at slab edges; crown above +79.27 non-structural
- Ramp designed separately, applied as loads; DCM, q from analysis

## Stages
0. Setup: folder, git, env, ETABS connection test
1. Geometry from DWG -> data/geometry.json + overlay PNG for user check
2. ETABS model build (materials, sections, levels, elements, raft on springs, cracked stiffness, mass)
3. Loads + EC8 spectrum + combinations
4. Analysis + validation (modes, base shear, regularity, q, drift, theta, overturning)
5. Design checks (columns, beams, core walls DCM, slabs, raft, basement walls, fire R120, robustness)
6. Report .docx + .pdf (Albanian)
7. Engineer review & signature

Rule: no check is reported as "plotësohet" unless the analysis shows it.

## Outcome of Stages 4-5 (2026-11-07)
The DWG structure (`VARIANT=asdrawn`) fails EC8 DCM / EC2-1-2:
- columns D80 have νd up to 1.0;
- the core boxes (40 cm walls) fail in flexure + axial and in shear;
- 8 of 11 core lintels 40x40 cannot be designed;
- the waffle slab fails R120.

The user asked (2026-11-07) for both a deficiency report and a fixed, checked version (`VARIANT=fixed`):
- core walls 80/60/40 cm (C60/75 in the basement);
- internal shaft walls 30 cm;
- 1.0 m diagonal coupling beams over the doors inside each box;
- pinned links between boxes;
- columns D110/D100/D90/D80;
- waffle slab with a 7 cm top slab and 16 cm ribs.

The system remains torsionally flexible. The stiffness jumps +39% above the 4.90 m storeys, so it is irregular in
elevation and q = 1.6.
