"""Stage 11: interactive 3D view (one self-contained HTML file) of a variant's concrete structure, built from the same
geometry and section bands as the ETABS model (s02): raft, basement walls, columns, core walls, lobe walls, coupling
beams, flush/edge beams, slabs. Opens in any browser (three.js from a CDN, so it needs internet once).
Usage: uv run python s11_html3d.py [variant]   (default lw_sr) -> report/TOWER21_3D_<variant>.html"""
import json
import math
import os
import sys
from pathlib import Path

VARIANT = sys.argv[1] if len(sys.argv) > 1 else "lw_sr"
os.environ["VARIANT"] = VARIANT
import s02_build_model as s  # noqa: E402  (reads VARIANT at import)

ROOT = Path(__file__).resolve().parents[1]
CLS = {45: "C45/55", 50: "C50/60", 60: "C60/75"}
r3 = lambda v: round(float(v), 3)


def build():
    st, el = s.STORIES, s.ELEV
    z0 = {x: (s.BASE if i == 0 else el[i - 1]) for i, x in enumerate(st)}
    z1 = dict(zip(st, el))
    plan = lambda x: s.PLAN.get(x, "typ")
    t_sl = {x: 0.40 if plan(x) == "typ" else 0.20 for x in st}
    cxy = s._cols()
    d = {"variant": VARIANT, "stories": st, "elev": [r3(e) for e in el], "cols": [], "walls": [], "beams": [],
         "slabs": [], "outlines": {k: [[r3(a), r3(b)] for a, b in v["slab_outline"]] for k, v in s.GEO["plans"].items()},
         "holes": [[[r3(a), r3(b)] for a, b in o] for o in s.GEO["core_openings"]],
         "raft": {"outline": [[r3(a), r3(b)] for a, b in s.GEO["basement_wall"]["outer_face"]], "z0": -15.27, "z1": s.BASE}}
    lobe = [(cxy[a], cxy[b]) for a, b in s.LOBE_WALLS] if "lobe" in s.EXTRAS else []
    chords = s.edge_chords() if "edge" in s.EXTRAS else []
    for i, x in enumerate(st):
        for c in s.GEO["columns"]:      # [x, y, z0, z1, D, class, storey, id]
            if i < st.index(c.get("from", st[0])):     # pa: planted column, starts above the transfer beam
                continue
            g_ = c.get("group", "std")
            d["cols"].append([r3(c["x"]), r3(c["y"]), r3(z0[x]), r3(z1[x] - t_sl[x]), s.col_d(x, g_),
                              CLS[s.col_fck(x, g_)], i, c["id"]])
        for w in s.GEO["core_walls"]:   # [x1, y1, x2, y2, z0, z1, t, kind, class, storey, id]
            d["walls"].append([*map(r3, w["p1"]), *map(r3, w["p2"]), r3(z0[x]), r3(z1[x]), s.wall_t(x, w["t"]), "core",
                               CLS[s.wall_fck(x)], i, w["id"]])
        for k, (a, b) in enumerate(lobe):
            d["walls"].append([r3(a[0]), r3(a[1]), r3(b[0]), r3(b[1]), r3(z0[x]), r3(z1[x]), s.lobe_t(x)
                               if s.LOBE_PIERS else s.EXTRA_T, "lobe", CLS[s.lobe_fck(x)], i, f"L{k + 1}"])
        for pier, pr in getattr(s, "CURVED_PIERS", {}).items():      # design T: curved walls (shown as lobe walls)
            for a, b in zip(pr["pts"], pr["pts"][1:]):
                d["walls"].append([r3(a[0]), r3(a[1]), r3(b[0]), r3(b[1]), r3(z0[x]), r3(z1[x]), s.lobe_t(x), "lobe",
                                   CLS[s.lobe_fck(x)], i, pier])
        if getattr(s, "CURVED_PIERS", None):
            for kind, segs, sec in (("door", s.GEO["curved"]["doors"], s.door_sec(x)),
                                    ("link", s.GEO["curved"]["links"], s.link_sec(x))):
                bw, hb = (int(v) / 100 for v in sec[2:].split("x"))
                for sg in segs:
                    d["beams"].append([*map(r3, sg), r3(z1[x]), hb, bw, "coupling", "C35/45", i,
                                       f"{kind} {int(bw * 100)}×{int(hb * 100)}"])
        if x in s.BASEMENTS:
            cl = s.GEO["basement_wall"]["centreline"]
            for a, b in zip(cl, cl[1:] + cl[:1]):
                d["walls"].append([r3(a[0]), r3(a[1]), r3(b[0]), r3(b[1]), r3(z0[x]), r3(z1[x]), 0.30, "basement",
                                   "C35/45", i, "WB"])
        edge_here = chords if x in s.TOWER else []
        same = lambda bm, a_, b_: ((math.dist(bm[:2], a_) < 0.3 and math.dist(bm[2:], b_) < 0.3)
                                   or (math.dist(bm[:2], b_) < 0.3 and math.dist(bm[2:], a_) < 0.3))
        for bm in s.GEO["plans"][plan(x)]["beams"]:   # [x1, y1, x2, y2, z_top, h, b, kind, class, storey, label]
            if not any(same(bm, a_, b_) for _, _, a_, b_ in edge_here):
                d["beams"].append([*map(r3, bm), r3(z1[x]), 0.40, 0.70, "flush", "C35/45", i, "70×40"])
        for _, _, a_, b_ in edge_here:
            d["beams"].append([r3(a_[0]), r3(a_[1]), r3(b_[0]), r3(b_[1]), r3(z1[x]), 0.80, 0.40, "edge", "C35/45", i,
                               "40×80"])
        if "band" in s.EXTRAS and x in s.TOWER:          # pa: perimeter band / belts behind the green bands
            belt = s.C.get("belt") and x in s.BELT_STOREYS
            bw_, bh_ = s.C["belt"] if belt else (s.C.get("band_w", 1.5), s.C.get("band_h", 0.4))
            for pl in s.GEO["band"]:
                for a_, b_ in zip(pl, pl[1:]):
                    d["beams"].append([r3(a_[0]), r3(a_[1]), r3(b_[0]), r3(b_[1]), r3(z1[x]), bh_, bw_, "edge",
                                       "C35/45", i, f"{'brez' if belt else 'brez perimetral'} {int(bw_ * 100)}×{int(bh_ * 100)}"])
        if "transfer" in s.EXTRAS and x == "K00":
            for t_ in s.GEO["transfer"]:
                d["beams"].append([*map(r3, t_), r3(z1[x]), 1.50, 0.80, "edge", "C35/45", i, "transferues 80×150"])
        for b in s.GEO["core_beams"]:
            sec = s.lintel_sec(x, b)
            bw, hb = (int(v) / 100 for v in sec[2:].split("x"))
            d["beams"].append([*map(r3, b["p1"]), *map(r3, b["p2"]), r3(z1[x]), hb, bw, "coupling", "C35/45", i,
                               f"{b['id']} {int(bw * 100)}×{int(hb * 100)}"])
        d["slabs"].append({"plan": plan(x), "z0": r3(z1[x] - t_sl[x]), "t": t_sl[x], "storey": i,
                           "kind": "waffle 40 cm" if plan(x) == "typ" else "solid 20 cm"})
    return d


def facts():
    """Headline results of the variant from data/<variant>/ (whatever the last run produced)."""
    dd = ROOT / "data" / VARIANT
    out = {}
    try:
        s4 = json.loads((dd / "results_s04.json").read_text())
        out.update(q=s4["q"], period_rls=round(min(s4["rx_ls"], s4["ry_ls"]), 2), drift=round(s4["drift_max"] * 1000, 1),
                   T=[round(s4["T_x"], 2), round(s4["T_y"], 2), round(s4["T_tors"], 2)])
        t = json.loads((dd / "results_torsion.json").read_text())
        out["direct_rls"] = round(min(t["rx_ls_min"], t["ry_ls_min"]), 2)
        s5 = json.loads((dd / "results_s05b.json").read_text())
        out["checks"] = all(s5[k] for k in ("columns_ok", "walls_ok", "wall_shear_ok", "coupling_ok", "beams_ok"))
        qn = json.loads((ROOT / "data" / "quantities.json").read_text()).get(VARIANT, {})
        out.update(concrete=round(qn.get("concrete_total", 0)), steel=round(qn.get("steel_total", 0)))
    except (FileNotFoundError, KeyError):
        pass
    return out


HTML = r"""<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Tower 21 3D</title>
<style>
:root{--bg:#eceae6;--panel:#fffffffa;--ink:#1d1d1f;--muted:#6b6b70;--line:#d4d2cc;--accent:#c4553a}
@media (prefers-color-scheme:dark){:root{--bg:#18181a;--panel:#232326f5;--ink:#ececee;--muted:#9a9aa2;--line:#3a3a3f;--accent:#e8836a}}
html,body{margin:0;height:100%;background:var(--bg);color:var(--ink);font:14px/1.4 system-ui,-apple-system,Segoe UI,sans-serif;overflow:hidden}
#c{position:fixed;inset:0}
.panel{position:fixed;top:12px;left:12px;width:290px;max-width:calc(100vw - 24px);max-height:calc(100vh - 24px);overflow:auto;
 background:var(--panel);border:1px solid var(--line);border-radius:12px;padding:14px 16px;box-sizing:border-box;box-shadow:0 4px 18px #0002}
h1{font-size:16px;margin:0 0 2px}.sub{color:var(--muted);font-size:12px;margin-bottom:10px}
.row{display:flex;align-items:center;gap:8px;margin:4px 0;cursor:pointer;user-select:none}
.sw{width:14px;height:14px;border-radius:3px;flex:none;border:1px solid #0003}
.facts{margin-top:10px;padding-top:10px;border-top:1px solid var(--line);font-size:12.5px}
.facts b{font-variant-numeric:tabular-nums}.ok{color:#2e8b57}.bad{color:var(--accent)}
input[type=range]{width:100%}label.small{font-size:12px;color:var(--muted)}
#info{position:fixed;right:12px;bottom:12px;max-width:min(320px,calc(100vw - 24px));background:var(--panel);border:1px solid var(--line);
 border-radius:10px;padding:10px 12px;font-size:12.5px;display:none}
.toggle{float:right;border:1px solid var(--line);background:none;color:var(--ink);border-radius:6px;padding:2px 8px;cursor:pointer}
.panel.closed .body,.panel.closed .sub{display:none}.panel.closed{width:auto}
@media (max-width:700px){.panel{width:auto;right:12px}}
.note{color:var(--muted);font-size:11.5px;margin-top:8px}
</style></head><body>
<canvas id="c"></canvas>
<div class="panel" id="panel"><button class="toggle" id="tg">menu</button>
<h1>TOWER 21 – concrete structure</h1><div class="sub" id="sub"></div>
<div class="body">
<div id="layers"></div>
<div style="margin-top:10px"><label class="small" for="cut">Show up to storey: <b id="cutv"></b></label>
<input type="range" id="cut" min="0" step="1"></div>
<div class="row"><input type="checkbox" id="only"><label for="only" class="small">only that storey</label></div>
<div class="facts" id="facts"></div>
<div class="note">Drag to rotate, scroll/pinch to zoom, right-drag to pan. Click an element for its section.
Study model, not for construction: needs the licensed engineer's review.</div>
</div></div>
<div id="info"></div>
<script src="https://cdnjs.cloudflare.com/ajax/libs/three.js/r128/three.min.js"></script>
<script src="https://cdn.jsdelivr.net/npm/three@0.128.0/examples/js/controls/OrbitControls.js"></script>
<script>
const D = __DATA__, F = __FACTS__;
const LAYERS = {
 lobe:{name:D.variant.startsWith("tr")?"Curved walls M1-M9 (30 cm, 50 cm in basements)":"New lobe walls (30 cm, 50 cm in basements)",color:0xd2603f,on:true},
 core:{name:"Core walls",color:0x6f7680,on:true},
 cols:{name:D.variant.startsWith("tr")?"Columns (round Ø80-Ø110)":"Columns (round Ø80 / Ø90)",color:0x9aa0a8,on:true},
 coupling:{name:D.variant.startsWith("tr")?"Coupling beams, door beams, wall-core links (h 100)":"Core coupling beams (h 100)",color:0xd9a35b,on:true},
 edge:{name:"Edge beams 40×80",color:0xb5523b,on:true},
 flush:{name:"Floor beams 70×40 (inside slab)",color:0xb8b2a7,on:false},
 slabs:{name:"Slabs",color:0xcfccc4,on:true},
 basement:{name:"Basement walls 30 cm",color:0xa9adb3,on:true},
 raft:{name:"Raft 2.50 m",color:0x85807a,on:true}};
const dark = matchMedia("(prefers-color-scheme: dark)").matches;
const cv = document.getElementById("c");
const R = new THREE.WebGLRenderer({canvas:cv,antialias:true}); R.setPixelRatio(Math.min(devicePixelRatio,2));
const S = new THREE.Scene(); S.background = new THREE.Color(dark?0x18181a:0xeceae6);
const C = new THREE.PerspectiveCamera(40,1,0.5,2000);
const O = new THREE.OrbitControls(C,cv); O.enableDamping = true;
S.add(new THREE.HemisphereLight(0xffffff, dark?0x303035:0xb9b4aa, 0.85));
const sun = new THREE.DirectionalLight(0xffffff,0.55); sun.position.set(60,120,80); S.add(sun);
// plan (X,Y), up Z  ->  three (x, z, -y), centred on the plan
const cx = 6.3, cy = 4.8, P = (x,y,z)=>new THREE.Vector3(x-cx, z, -(y-cy));
const groups = {}, picks = [];
for (const k in LAYERS) { groups[k] = new THREE.Group(); S.add(groups[k]); }
const mat = (k,op)=>new THREE.MeshLambertMaterial({color:LAYERS[k].color,transparent:op<1,opacity:op,depthWrite:op>=1});
function inst(kind, geo, items, place, op=1){
  if(!items.length) return; const m = new THREE.InstancedMesh(geo, mat(kind,op), items.length);
  const o = new THREE.Object3D();
  items.forEach((it,i)=>{ place(o,it); o.updateMatrix(); m.setMatrixAt(i,o.matrix); });
  m.userData = {kind, items, storeyOf: it=>it.st}; groups[kind].add(m); picks.push(m); return m;
}
// columns (sorted by storey so mesh.count cuts by height)
const cols = D.cols.map(c=>({x:c[0],y:c[1],z0:c[2],z1:c[3],d:c[4],cls:c[5],st:c[6],id:c[7]}));
inst("cols", new THREE.CylinderGeometry(0.5,0.5,1,20), cols, (o,c)=>{
  o.position.copy(P(c.x,c.y,(c.z0+c.z1)/2)); o.rotation.set(0,0,0); o.scale.set(c.d,c.z1-c.z0,c.d); });
// walls and beams as boxes along their centreline
function box(o, x1,y1,x2,y2, zb, zt, t){
  const L = Math.hypot(x2-x1,y2-y1); o.position.copy(P((x1+x2)/2,(y1+y2)/2,(zb+zt)/2));
  o.rotation.set(0, Math.atan2(y2-y1, x2-x1), 0); o.scale.set(L, zt-zb, t); }
const BOX = new THREE.BoxGeometry(1,1,1);
const walls = D.walls.map(w=>({x1:w[0],y1:w[1],x2:w[2],y2:w[3],z0:w[4],z1:w[5],t:w[6],kind:w[7],cls:w[8],st:w[9],id:w[10]}));
for (const k of ["core","lobe","basement"])
  inst(k, BOX, walls.filter(w=>w.kind===k), (o,w)=>box(o,w.x1,w.y1,w.x2,w.y2,w.z0,w.z1,w.t), k==="basement"?0.55:1);
const beams = D.beams.map(b=>({x1:b[0],y1:b[1],x2:b[2],y2:b[3],zt:b[4],h:b[5],b:b[6],kind:b[7],cls:b[8],st:b[9],id:b[10]}));
for (const k of ["coupling","edge","flush"])
  inst(k, BOX, beams.filter(b=>b.kind===k), (o,b)=>box(o,b.x1,b.y1,b.x2,b.y2,b.zt-b.h,b.zt,b.b));
// slabs (one extruded mesh per storey, core shafts as holes) and the raft
function shape(pts, holes){ const s = new THREE.Shape(pts.map(p=>new THREE.Vector2(p[0]-cx,p[1]-cy)));
  (holes||[]).forEach(h=>s.holes.push(new THREE.Path(h.map(p=>new THREE.Vector2(p[0]-cx,p[1]-cy))))); return s; }
const slabMeshes = [];
const slabGeo = {};
D.slabs.forEach(sl=>{
  const key = sl.plan+"|"+sl.t;
  slabGeo[key] = slabGeo[key] || new THREE.ExtrudeGeometry(shape(D.outlines[sl.plan], D.holes), {depth:sl.t, bevelEnabled:false});
  const m = new THREE.Mesh(slabGeo[key], mat("slabs",0.42)); m.rotation.x = -Math.PI/2; m.position.y = sl.z0;
  m.userData = {kind:"slabs", item:{...sl, st:sl.storey}}; groups.slabs.add(m); slabMeshes.push(m); picks.push(m); });
const raft = new THREE.Mesh(new THREE.ExtrudeGeometry(shape(D.raft.outline), {depth:D.raft.z1-D.raft.z0, bevelEnabled:false}), mat("raft",1));
raft.rotation.x = -Math.PI/2; raft.position.y = D.raft.z0; raft.userData = {kind:"raft", item:{st:-1}}; groups.raft.add(raft); picks.push(raft);
// ±0.00 ground line
const g = new THREE.GridHelper(80, 16, dark?0x55555c:0xb0aca4, dark?0x333338:0xd2cfc8); g.position.y = 0; S.add(g);
// UI: layers
const lay = document.getElementById("layers");
for (const k in LAYERS){ if(!groups[k].children.length) continue;
  const row = document.createElement("label"); row.className="row";
  row.innerHTML = `<input type="checkbox" ${LAYERS[k].on?"checked":""}><span class="sw" style="background:#${LAYERS[k].color.toString(16).padStart(6,"0")}"></span>${LAYERS[k].name}`;
  const cb = row.querySelector("input"); groups[k].visible = LAYERS[k].on; cb.onchange = ()=>{groups[k].visible = cb.checked;};
  lay.appendChild(row); }
// UI: storey cut
const cut = document.getElementById("cut"), only = document.getElementById("only"), cutv = document.getElementById("cutv");
cut.max = D.stories.length-1; cut.value = D.stories.length-1;
function applyCut(){
  const n = +cut.value; cutv.textContent = `${D.stories[n]} (top ${D.elev[n].toFixed(2)} m)`;
  const keep = st => only.checked ? st===n : st<=n;
  picks.forEach(m=>{
    if (m.isInstancedMesh){ const o = new THREE.Object3D(), M = new THREE.Matrix4(); const its = m.userData.items;
      if(!m.userData.base){ m.userData.base = its.map((_,i)=>{const t=new THREE.Matrix4(); m.getMatrixAt(i,t); return t;}); }
      its.forEach((it,i)=>{ M.copy(m.userData.base[i]); if(!keep(it.st)) M.makeScale(0,0,0); m.setMatrixAt(i,M); });
      m.instanceMatrix.needsUpdate = true; m.computeBoundingSphere && m.computeBoundingSphere(); }
    else if (m.userData.kind==="slabs") m.visible = keep(m.userData.item.st);
    else if (m.userData.kind==="raft") m.visible = !only.checked || n===0;
  });
}
cut.oninput = applyCut; only.onchange = applyCut; applyCut();
// facts
document.getElementById("sub").textContent = `Variant ${D.variant} · 21 floors + 4 basements · roof +79.27 m`;
const fx = document.getElementById("facts"); const L = [];
if (F.direct_rls!==undefined) L.push(`Twist check r/ls (need ≥ 1.00): <b class="${F.direct_rls>=1?'ok':'bad'}">${F.direct_rls.toFixed(2)}</b> direct, <b>${F.period_rls.toFixed(2)}</b> by periods`);
if (F.q!==undefined) L.push(`Behaviour factor q: <b>${F.q}</b> · periods X/Y/twist: <b>${F.T.join(" / ")} s</b>`);
if (F.drift!==undefined) L.push(`Max drift: <b>${F.drift}‰</b> (limit 5‰)`);
if (F.checks!==undefined) L.push(`Member checks: <b class="${F.checks?'ok':'bad'}">${F.checks?'all pass':'some fail'}</b>`);
if (F.concrete) L.push(`Concrete <b>${F.concrete.toLocaleString()} m³</b> · steel <b>${F.steel.toLocaleString()} t</b> (no slabs)`);
fx.innerHTML = L.join("<br>") || "No analysis results found for this variant.";
// click info
const ray = new THREE.Raycaster(), mouse = new THREE.Vector2(), info = document.getElementById("info");
cv.addEventListener("click", e=>{
  const r = cv.getBoundingClientRect(); mouse.set((e.clientX-r.left)/r.width*2-1, -(e.clientY-r.top)/r.height*2+1);
  ray.setFromCamera(mouse, C); const hit = ray.intersectObjects(picks.filter(m=>m.parent.visible && m.visible), false)[0];
  if(!hit){ info.style.display="none"; return; }
  const m = hit.object, k = m.userData.kind; let it = m.isInstancedMesh ? m.userData.items[hit.instanceId] : m.userData.item;
  const st = it.st>=0 ? D.stories[it.st] : "foundation"; let t = `<b>${LAYERS[k].name}</b><br>Storey ${st}`;
  if (k==="cols") t += `<br>Column ${it.id}: Ø${Math.round(it.d*100)} ${it.cls}`;
  else if (["core","lobe","basement"].includes(k)) t += `<br>Wall ${it.id}: ${Math.round(it.t*100)} cm ${it.cls}, length ${Math.hypot(it.x2-it.x1,it.y2-it.y1).toFixed(2)} m`;
  else if (["coupling","edge","flush"].includes(k)) t += `<br>Beam ${it.id} (b×h cm), ${it.cls}`;
  else if (k==="slabs") t += `<br>${it.kind}, C35/45`; else if (k==="raft") t += `<br>2.50 m thick, C35/45, top −12.77`;
  info.innerHTML = t; info.style.display = "block"; });
// panel toggle (phones)
const panel = document.getElementById("panel");
document.getElementById("tg").onclick = ()=>panel.classList.toggle("closed");
if (innerWidth < 700) panel.classList.add("closed");          // small screens: show the model first
// camera + loop
C.position.set(135, 80, 135); O.target.set(0, 26, 0);   // whole tower (-15 ... +79 m) in view
function size(){ R.setSize(innerWidth, innerHeight, false); C.aspect = innerWidth/innerHeight; C.updateProjectionMatrix(); }
addEventListener("resize", size); size();
(function loop(){ requestAnimationFrame(loop); O.update(); R.render(S, C); })();
</script></body></html>
"""


def main():
    out = ROOT / "report" / f"TOWER21_3D_{VARIANT}.html"
    html = HTML.replace("__DATA__", json.dumps(build(), separators=(",", ":"), ensure_ascii=False))
    out.write_text(html.replace("__FACTS__", json.dumps(facts())), encoding="utf-8")
    print("wrote", out, f"{out.stat().st_size / 1024:.0f} kB")


if __name__ == "__main__":
    main()
