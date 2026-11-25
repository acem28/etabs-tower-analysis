"""Stage 2 check: 3D picture drawn from the objects ETABS actually holds (not from geometry.json)."""
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from mpl_toolkits.mplot3d.art3d import Poly3DCollection

from etabs import connect

ROOT = Path(__file__).resolve().parents[1]

_, m = connect()
f = m.FrameObj.GetAllFrames(0, [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [], [])
n, props, x1, y1, z1, x2, y2, z2 = f[0], f[2], f[6], f[7], f[8], f[9], f[10], f[11]
a = m.AreaObj.GetAllAreas(0, [], [], 0, [], [], [], [], [])
an, ades, npts, delim, px, py, pz = a[0], a[2], a[3], a[4], a[6], a[7], a[8]

fig = plt.figure(figsize=(12, 14))
ax = fig.add_subplot(projection="3d")
colour = lambda prop: "k" if prop.startswith("K-D") else "tab:red" if prop in ("T-70x40", "T-100x40") else "orange"
for i in range(n):
    ax.plot([x1[i], x2[i]], [y1[i], y2[i]], [z1[i], z2[i]], color=colour(props[i]), lw=0.4)
walls, start = [], 0
for i in range(an):
    end = delim[i] + 1
    pts = list(zip(px[start:end], py[start:end], pz[start:end]))
    start = end
    zs = [p[2] for p in pts]
    if max(zs) - min(zs) > 0.5:  # vertical = wall
        walls.append(pts)
ax.add_collection3d(Poly3DCollection(walls, facecolor="tab:blue", alpha=0.25, edgecolor="tab:blue", lw=0.2))
ax.set_box_aspect((1, 0.9, 1.6))
ax.view_init(elev=18, azim=-60)
ax.set_title(f"ETABS model as stored: {n} frames, {an} areas")
from s02_build_model import VARIANT
fig.savefig(ROOT / "figures" / f"model_3d_{VARIANT}.png", dpi=110, bbox_inches="tight")
print("frames", n, "areas", an, "walls drawn", len(walls))
