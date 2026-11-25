import sys, ezdxf, matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from ezdxf.addons.drawing import RenderContext, Frontend
from ezdxf.addons.drawing.matplotlib import MatplotlibBackend
from ezdxf.addons.drawing.config import Configuration, BackgroundPolicy, ColorPolicy
doc = ezdxf.readfile(sys.argv[1]); msp = doc.modelspace()
x1,y1,x2,y2 = map(float, sys.argv[3:7]); dpi=int(sys.argv[7]) if len(sys.argv)>7 else 200
w=x2-x1; h=y2-y1; W=16; H=max(2,W*h/w)
fig = plt.figure(figsize=(W,H)); ax = fig.add_axes([0,0,1,1])
cfg = Configuration(background_policy=BackgroundPolicy.WHITE, color_policy=ColorPolicy.BLACK)
ents=[e for e in msp if True]
def inbox(e):
    try:
        from ezdxf import bbox
        b=bbox.extents([e])
        return b.has_data and b.extmax.x>=x1 and b.extmin.x<=x2 and b.extmax.y>=y1 and b.extmin.y<=y2
    except Exception: return False
sel=[e for e in ents if inbox(e)]
Frontend(RenderContext(doc), MatplotlibBackend(ax), config=cfg).draw_entities(sel)
ax.set_xlim(x1,x2); ax.set_ylim(y1,y2); ax.set_aspect('equal'); ax.axis('off')
fig.savefig(sys.argv[2], dpi=dpi, facecolor='white'); print(len(sel),'entities')
