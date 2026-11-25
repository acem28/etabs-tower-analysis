"""Design actions (pure Python, no ETABS): EC8 spectrum, EN 1991-1-4 wind, at-rest earth + water pressure.
Values are the project data from the handwritten notes (docs/PLAN.md). Run this file to self-check."""
import math

# --- seismic, SSH EN 1998-1 (Type 1 spectrum, ground C)
AG, S, TB, TC, TD, BETA = 0.294, 1.15, 0.20, 0.60, 2.00, 0.20  # ag in g (gamma_I = 1.0)


def sd(T, q):
    """Design spectrum Sd(T)/g, EN 1998-1 §3.2.2.5 (4.13)-(4.16)."""
    if T <= TB:
        return AG * S * (2 / 3 + T / TB * (2.5 / q - 2 / 3))
    if T <= TC:
        return AG * S * 2.5 / q
    if T <= TD:
        return max(AG * S * 2.5 / q * TC / T, BETA * AG)
    return max(AG * S * 2.5 / q * TC * TD / T ** 2, BETA * AG)


def se(T):
    """Elastic spectrum Se(T)/g, EN 1998-1 §3.2.2.2 (eta = 1, 5 % damping); no lower bound."""
    if T <= TB:
        return AG * S * (1 + T / TB * 1.5)
    if T <= TC:
        return AG * S * 2.5
    if T <= TD:
        return AG * S * 2.5 * TC / T
    return AG * S * 2.5 * TC * TD / T ** 2


def spectrum_points(q, tmax=6.0, elastic=False):
    ts = sorted({round(t, 3) for t in [0, 0.05, 0.1, 0.15, TB, TC, TD, tmax]
                 + [TC + i * 0.1 for i in range(1, 15)] + [TD + i * 0.25 for i in range(1, 17)]})
    return [(t, se(t) if elastic else sd(t, q)) for t in ts if t <= tmax]


# --- wind, SSH EN 1991-1-4: vb0 = 30 m/s, terrain III (z0 = 0.3 m, zmin = 5 m), cf = 1.3, cs cd = 1
VB, Z0, ZMIN, RHO, CF = 30.0, 0.3, 5.0, 1.25, 1.3
KR = 0.19 * (Z0 / 0.05) ** 0.07


def qp(z):
    """Peak velocity pressure kN/m2 at height z above ground (co = 1, kI = 1)."""
    z = max(z, ZMIN)
    vm = KR * math.log(z / Z0) * VB
    iv = 1 / math.log(z / Z0)
    return (1 + 7 * iv) * 0.5 * RHO * vm ** 2 / 1000


def wind_story_forces(levels, width, crown=2.8):
    """Force per floor level (kN): cf * qp(z) * width * tributary height. levels = elevations above ground (>0)."""
    out = []
    for i, z in enumerate(levels):
        below = (z - (levels[i - 1] if i else 0.0)) / 2
        above = (levels[i + 1] - z) / 2 if i + 1 < len(levels) else crown
        out.append(CF * qp(z) * width * (below + above))
    return out


# --- earth + water on basement walls (at rest), depth d below ±0.00
K0, GAMMA, GAMMA_SUB, GAMMA_W, SURCHARGE, ZW = 0.5, 20.0, 10.0, 10.0, 10.0, 4.5


def earth_pressure(d):
    """Horizontal effective earth pressure (kPa) at depth d: K0 (sigma'v + q)."""
    sv = GAMMA * min(d, ZW) + GAMMA_SUB * max(d - ZW, 0.0)
    return K0 * (sv + SURCHARGE)


def water_pressure(d):
    return GAMMA_W * max(d - ZW, 0.0)


if __name__ == "__main__":
    # notes: qp(79.27 m) = 1.8 kN/m2 ; example spectrum: Se plateau 0.845 g, Sd(q=2.4) plateau 0.352 g, floor 0.0588 g
    assert abs(qp(79.27) - 1.83) < 0.03, qp(79.27)
    assert abs(se(0.4) - 0.845) < 0.002 and abs(sd(0.4, 2.4) - 0.352) < 0.002 and abs(sd(5.0, 3.0) - 0.0588) < 0.001
    assert abs(earth_pressure(12.77) - 91.35) < 0.1 and abs(water_pressure(12.77) - 82.7) < 0.01
    assert abs(se(3.0) - 0.1127) < 0.0005 and se(6.0) < BETA * AG  # example table: Se(3.0) = 0.1127 g; no floor
    print(f"qp(79.27) = {qp(79.27):.2f} kN/m2, kr = {KR:.4f}")
    print(f"Se plateau {se(0.4):.3f} g | Sd(q=3.0) plateau {sd(0.4, 3.0):.3f} g | beta*ag {BETA * AG:.4f} g")
    print(f"at raft top -12.77: earth {earth_pressure(12.77):.1f} kPa + water {water_pressure(12.77):.1f} kPa")
    print("all checks passed")
