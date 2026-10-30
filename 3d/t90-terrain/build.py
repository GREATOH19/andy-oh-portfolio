"""T-90 (1:45) terrain diorama, hollow, for Arduino + breadboard + power bank.
Two parts, each fits a 256x256 Bambu A1 bed, no supports:
  tray.3mf  - open-top box (the hollow body), print as-is
  plate.3mf - terrain lid, print flat-side down, screws to tray corner posts
Run: python3 build.py
"""
import numpy as np, trimesh
from trimesh.creation import box, cylinder
from trimesh.boolean import difference, union

W, D = 230.0, 150.0          # footprint (mm); tank 1:48 ~ 198 x 79 mm
H_TRAY = 45.0                # tray height; interior ~ 223 x 143 x 42
WALL, FLOOR = 3.5, 3.0
SLAB = 5.0                   # plate thickness under terrain (door groove 2mm deep in underside)
EXT, DT = 5.4, 3.0           # front door rail depth, door thickness
DOOR_X0, DOOR_X1, SILL = 20.0, W-20.0, 6.0  # door opening in the front wall, sill height
RES = 1.0                    # heightfield grid step
rng = np.random.default_rng(45)

def smooth(t):
    t = np.clip(t, 0, 1); return t*t*(3-2*t)

# ---------- terrain height (above slab) ----------
nx, ny = int(W/RES), int(D/RES)
xs, ys = np.linspace(0, W, nx+1), np.linspace(0, D, ny+1)
X, Y = np.meshgrid(xs, ys, indexing="ij")

noise = np.zeros_like(X)
for f, a in [(0.018, 1.0), (0.041, 0.55), (0.09, 0.25)]:
    for _ in range(3):
        th = rng.uniform(0, np.pi); ph = rng.uniform(0, 6.28)
        noise += a*np.sin(f*2*np.pi*(X*np.cos(th)+Y*np.sin(th))*0.5 + ph)
noise = (noise - noise.min())/(noise.max()-noise.min())

# flat road corridor along X (tank ~212 x 84 mm), hills outside
cy, half = D/2, 50.0
corr = smooth((np.abs(Y-cy)-half)/24.0)
Hh = corr*(3 + 7*noise)
# gentle dirt-track ruts inside corridor
Hh += (1-corr)*0.35*(np.sin((Y-cy)/6.0)**2)

# rocks outside corridor
for _ in range(30):
    rx, ry = rng.uniform(10, W-10), rng.uniform(8, D-8)
    if abs(ry-cy) < half+4: continue
    r = rng.uniform(4, 8); ht = rng.uniform(3, 6)
    ang = rng.uniform(0, 6.28)
    dx, dy = X-rx, Y-ry
    d = np.hypot(dx, dy)*(1+0.25*np.sin(3*np.arctan2(dy, dx)+ang))
    Hh = np.maximum(Hh, ht*np.clip(1-(d/r)**2, 0, 1)**0.6)

# flatten screw zones & wire slot area
SCREWS = [(8.5, 8.5), (W-8.5, 8.5), (8.5, D-8.5), (W-8.5, D-8.5)]
for sx, sy in SCREWS:
    Hh *= smooth((np.hypot(X-sx, Y-sy)-8)/6.0)
Hh = np.maximum(Hh, 0)
Z = SLAB + Hh

# ---------- watertight heightfield solid ----------
def idx_top(i, j): return i*(ny+1)+j
n = (nx+1)*(ny+1)
top = np.column_stack([X.ravel(), Y.ravel(), Z.ravel()])
bot = np.column_stack([X.ravel(), Y.ravel(), np.zeros(n)])
verts = np.vstack([top, bot])
F = []
I, J = np.meshgrid(np.arange(nx), np.arange(ny), indexing="ij")
a = (I*(ny+1)+J).ravel(); b = a+(ny+1); c = b+1; d = a+1
F += [np.column_stack([a, b, c]), np.column_stack([a, c, d])]            # top (up)
F += [np.column_stack([a+n, c+n, b+n]), np.column_stack([a+n, d+n, c+n])] # bottom (down)
edges = [  # (top ids along edge, outward-facing order)
    ([idx_top(i, 0) for i in range(nx+1)], False),
    ([idx_top(i, ny) for i in range(nx+1)], True),
    ([idx_top(0, j) for j in range(ny+1)], True),
    ([idx_top(nx, j) for j in range(ny+1)], False),
]
S = []
for ids, flip in edges:
    for p, q in zip(ids[:-1], ids[1:]):
        t = [p, q, q+n, p, q+n, p+n] if not flip else [q, p, q+n, p, p+n, q+n]
        S += [t[:3], t[3:]]
mesh = trimesh.Trimesh(verts, np.vstack(F+[np.array(S)]), process=True)
mesh.fix_normals()
plate = mesh

# front rail extension of the lid + door groove on its underside (door top rides here)
ext = box([W, EXT, SLAB]); ext.apply_translation([W/2, -EXT/2+0.01, SLAB/2])
plate = union([plate, ext])
groove = box([W-4+1, 3.8, 2.0]); groove.apply_translation([(W-4-1)/2, -1.9, 1.0-0.01])
plate = difference([plate, groove])
# wiring hole in the middle of the terrain: hidden under the tank hull
from shapely.geometry import LineString
cap = trimesh.creation.extrude_polygon(LineString([(-10, 0), (10, 0)]).buffer(8), 20)
cap.apply_translation([W/2, D/2, -5])
plate = difference([plate, cap])
for sx, sy in SCREWS:
    h = cylinder(radius=1.7, height=20, sections=24); h.apply_translation([sx, sy, 0])
    cone = trimesh.creation.cone(radius=3.4, height=1.7, sections=24)
    cone.apply_transform(trimesh.transformations.rotation_matrix(np.pi, [1,0,0]))
    cone.apply_translation([sx, sy, SLAB+0.0])
    plate = difference([plate, h, cone])

# ---------- tray ----------
outer = box([W, D, H_TRAY]); outer.apply_translation([W/2, D/2, H_TRAY/2])
inner = box([W-2*WALL, D-2*WALL, H_TRAY]); inner.apply_translation([W/2, D/2, FLOOR+H_TRAY/2])
tray = difference([outer, inner])
# corner posts with M3 pilot holes
for sx, sy in SCREWS:
    px = box([9, 9, H_TRAY-FLOOR]); px.apply_translation([sx, sy, FLOOR+(H_TRAY-FLOOR)/2])
    # keep posts inside the walls
    tray = union([tray, px])
    pilot = cylinder(radius=1.3, height=12, sections=20); pilot.apply_translation([sx, sy, H_TRAY-6+0.01])
    tray = difference([tray, pilot])
# --- sliding door on the front (y=0) wall: notch open to the top, lid closes it ---
notch = box([DOOR_X1-DOOR_X0, WALL+2, H_TRAY-SILL+1]); notch.apply_translation([(DOOR_X0+DOOR_X1)/2, WALL/2-0.5, SILL+(H_TRAY-SILL+1)/2])
tray = difference([tray, notch])
fl = box([W, EXT, FLOOR]); fl.apply_translation([W/2, -EXT/2+0.01, FLOOR/2])        # floor ledge the door rests on
lip = box([W, 1.6, 35]); lip.apply_translation([W/2, -EXT+0.8, 17.5])                  # outer lip
stop = box([4, EXT, H_TRAY]); stop.apply_translation([W-2, -EXT/2+0.01, H_TRAY/2])  # right stop
tray = union([tray, fl, lip, stop])
# PIR sensor (HC-SR501: dome ~23 mm) raised on the back wall, dome pokes out through the hole
pir = cylinder(radius=12.3, height=WALL+6, sections=48)
pir.apply_transform(trimesh.transformations.rotation_matrix(np.pi/2, [1, 0, 0]))
pir.apply_translation([W/2, D-WALL/2, 26])
tray = difference([tray, pir])
# small arched (no-bridge) USB/power cable port, back wall, low, off to one side
from shapely.geometry import Polygon
port = trimesh.creation.extrude_polygon(Polygon([(-8,0),(8,0),(8,5),(0,12),(-8,5)]), 12)
port.apply_transform(trimesh.transformations.rotation_matrix(np.pi/2, [1,0,0]))
port.apply_translation([W-32, D+1, FLOOR])
tray = difference([tray, port])

# --- door: slides left along X, pulls out completely. Print flat. ---
door = box([W-4, DT, H_TRAY-FLOOR-0.2+1.4-0.0]); door.apply_translation([(W-4)/2, -0.4-DT/2, FLOOR+0.2+(H_TRAY-FLOOR+1.2)/2])
pull = trimesh.creation.extrude_polygon(LineString([(-6, 0), (6, 0)]).buffer(4), 10)
pull.apply_transform(trimesh.transformations.rotation_matrix(np.pi/2, [1,0,0]))
pull.apply_translation([22, -0.4, 25])
door = difference([door, pull])

for name, m in [("tray", tray), ("plate", plate), ("door", door)]:
    m.merge_vertices()
    print(name, "watertight:", m.is_watertight, "volume cm3: %.1f" % (m.volume/1000),
          "bounds:", np.round(m.bounds[1]-m.bounds[0], 1), "tris:", len(m.faces))
    m.export(f"{name}.3mf")

# ---- print orientation + combined file ----
door.apply_transform(trimesh.transformations.rotation_matrix(np.pi/2, [1, 0, 0]))  # lay flat (3 mm tall)
door.apply_translation(-door.bounds[0])
door.export("door.3mf")
parts = []
y = 0.0
for m in (tray.copy(), plate.copy(), door.copy()):
    m.apply_translation([-m.bounds[0][0], y-m.bounds[0][1], -m.bounds[0][2]])
    y = m.bounds[1][1] + 10
    parts.append(m)
sc = trimesh.Scene()
for n, m in zip(("tray", "plate", "door"), parts):
    sc.add_geometry(m, node_name=n, geom_name=n)
sc.export("t90-terrain-all.3mf")
print("door printed flat:", np.round(door.bounds[1]-door.bounds[0], 1))
