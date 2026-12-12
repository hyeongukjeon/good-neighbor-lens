"""White clay city model + neon orange data, rendered with EEVEE (Blender 5.x, headless).

blender -b --factory-startup -P tools/film/city.py -- <shot.json> <outdir> [--still SEC] [--scale 0.5]

A shot spec names a scene (a site exported by scene_data.py, or "seoul"), a duration, camera keys and
which data layers animate. Besides frames it writes anchors.json: the screen position of named 3D points
on every frame, so the HTML overlay can pin its glass panels to the model.
"""
import json
import math
import random
import sys
from pathlib import Path

import bmesh
import bpy
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

argv = sys.argv[sys.argv.index("--") + 1:]
SPEC = json.loads(Path(argv[0]).read_text(encoding="utf-8"))
OUT = Path(argv[1]).resolve()
STILL = float(argv[argv.index("--still") + 1]) if "--still" in argv else None
SCALE = float(argv[argv.index("--scale") + 1]) if "--scale" in argv else 1.0
DATA = Path(__file__).resolve().parents[2] / "outputs" / "film" / "data"
FPS = SPEC.get("fps", 30)
NF = max(1, round(SPEC["dur"] * FPS))
rng = random.Random(7)

ORANGE = (1.0, 0.18, 0.0)          # ~#FF4E00 in linear
ORANGE_SOFT = (1.0, 0.42, 0.12)
CLAY = (0.86, 0.86, 0.85)
GROUND = (0.72, 0.72, 0.71)
ROAD = (0.60, 0.60, 0.595)
GRAPHITE = (0.05, 0.055, 0.06)


# ---------------------------------------------------------------- materials
def mat(name, color, rough=0.8, emit=0.0, emit_color=None, alpha=1.0):
    m = bpy.data.materials.get(name) or bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes.get("Principled BSDF")
    b.inputs["Base Color"].default_value = (*color, 1)
    b.inputs["Roughness"].default_value = rough
    if emit:
        b.inputs["Emission Color"].default_value = (*(emit_color or color), 1)
        b.inputs["Emission Strength"].default_value = emit
    if alpha < 1:
        b.inputs["Alpha"].default_value = alpha
        try:
            m.surface_render_method = "BLENDED"
        except Exception:  # noqa: BLE001
            pass
    m.diffuse_color = (*color, 1)
    return m


def clay_windows():
    """Clay with a faint window grid on walls (floors every 3.2 m), from object-space coordinates."""
    m = bpy.data.materials.new("ClayWin")
    m.use_nodes = True
    nt = m.node_tree
    b = nt.nodes.get("Principled BSDF")
    b.inputs["Roughness"].default_value = 0.85
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(tc.outputs["Object"], sep.inputs[0])
    geo = nt.nodes.new("ShaderNodeNewGeometry")
    nsep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(geo.outputs["Normal"], nsep.inputs[0])

    def op(o, a, b_=None, clamp=False):
        n = nt.nodes.new("ShaderNodeMath")
        n.operation = o
        n.use_clamp = clamp
        for i, v in enumerate((a, b_)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                nt.links.new(v, n.inputs[i])
        return n.outputs[0]

    fz = op("FRACT", op("DIVIDE", sep.outputs["Z"], 3.2))
    rowwin = op("MULTIPLY", op("GREATER_THAN", fz, 0.38), op("LESS_THAN", fz, 0.78))
    along = op("ADD", sep.outputs["X"], sep.outputs["Y"])
    fx = op("FRACT", op("DIVIDE", along, 2.6))
    colwin = op("MULTIPLY", op("GREATER_THAN", fx, 0.22), op("LESS_THAN", fx, 0.78))
    wall = op("LESS_THAN", op("ABSOLUTE", nsep.outputs["Z"]), 0.5)
    above = op("GREATER_THAN", sep.outputs["Z"], 3.0)
    win = op("MULTIPLY", op("MULTIPLY", rowwin, colwin), op("MULTIPLY", wall, above))
    mix = nt.nodes.new("ShaderNodeMix")
    mix.data_type = "RGBA"
    nt.links.new(win, mix.inputs["Factor"])
    mix.inputs["A"].default_value = (*CLAY, 1)
    mix.inputs["B"].default_value = (0.70, 0.71, 0.72, 1)
    nt.links.new(mix.outputs["Result"], b.inputs["Base Color"])
    m.diffuse_color = (*CLAY, 1)
    return m


# ---------------------------------------------------------------- geometry helpers
def new_obj(name, me, material=None, coll=None):
    o = bpy.data.objects.new(name, me)
    (coll or bpy.context.scene.collection).objects.link(o)
    if material:
        o.data.materials.append(material)
    return o


def extrude(name, rings, h, material, z0=0.0, bevel=0.0):
    bm = bmesh.new()
    for ring in rings:
        if len(ring) < 3:
            continue
        verts = [bm.verts.new((x, y, z0)) for x, y in ring]
        try:
            f = bm.faces.new(verts)
        except ValueError:
            continue
        if f.normal.z < 0:
            f.normal_flip()
        r = bmesh.ops.extrude_face_region(bm, geom=[f])
        top = [v for v in r["geom"] if isinstance(v, bmesh.types.BMVert)]
        bmesh.ops.translate(bm, verts=top, vec=(0, 0, h))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    o = new_obj(name, me, material)
    if bevel:
        mod = o.modifiers.new("bev", "BEVEL")
        mod.width = bevel
        mod.segments = 2
        mod.limit_method = "ANGLE"
    return o


def strip_mesh(name, polylines, z, material):
    """Flat strips along polylines: [(pts, width)]."""
    bm = bmesh.new()
    for pts, w in polylines:
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            dx, dy = x2 - x1, y2 - y1
            L = math.hypot(dx, dy)
            if L < 0.01:
                continue
            nx, ny = -dy / L * w / 2, dx / L * w / 2
            ex, ey = dx / L * w * 0.25, dy / L * w * 0.25  # overlap joints a little
            vs = [bm.verts.new((x1 - ex + nx, y1 - ey + ny, z)), bm.verts.new((x1 - ex - nx, y1 - ey - ny, z)),
                  bm.verts.new((x2 + ex - nx, y2 + ey - ny, z)), bm.verts.new((x2 + ex + nx, y2 + ey + ny, z))]
            bm.faces.new(vs)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return new_obj(name, me, material)


def dashes(pts, dash=3.0, gap=4.0):
    out, carry = [], 0.0
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        L = math.hypot(x2 - x1, y2 - y1)
        s = carry
        while s < L:
            e = min(L, s + dash)
            a, b = s / L, e / L
            out.append([(x1 + (x2 - x1) * a, y1 + (y2 - y1) * a), (x1 + (x2 - x1) * b, y1 + (y2 - y1) * b)])
            s = e + gap
        carry = s - L
    return out


def resample(pts, step):
    out = []
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        L = math.hypot(x2 - x1, y2 - y1)
        n = max(1, int(L / step))
        for i in range(n):
            out.append((x1 + (x2 - x1) * i / n, y1 + (y2 - y1) * i / n, math.atan2(y2 - y1, x2 - x1)))
    return out


def uv_sphere(name, r, material, seg=16):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_uvsphere(bm, u_segments=seg, v_segments=max(8, seg // 2), radius=r)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(material)
    return me


def cylinder(name, r, h, material, seg=16, z0=0.0):
    me = bpy.data.meshes.new(name)
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=seg, radius1=r, radius2=r, depth=h)
    bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, z0 + h / 2))
    bm.to_mesh(me)
    bm.free()
    me.materials.append(material)
    return me


def tree_mesh(material_trunk, material_crown):
    me = bpy.data.meshes.new("Tree")
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=8, radius1=0.18, radius2=0.14, depth=3.0)
    bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, 1.5))
    n0 = len(bm.verts)
    bmesh.ops.create_uvsphere(bm, u_segments=14, v_segments=8, radius=2.1)
    crown = bm.verts[n0:] if hasattr(bm.verts, "__getitem__") else None
    bm.verts.ensure_lookup_table()
    bmesh.ops.translate(bm, verts=[bm.verts[i] for i in range(n0, len(bm.verts))], vec=(0, 0, 4.4))
    bm.faces.ensure_lookup_table()
    me.materials.append(material_trunk)
    me.materials.append(material_crown)
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
        p.material_index = 1 if p.center.z > 2.6 else 0
    return me


def person_mesh(material):
    me = bpy.data.meshes.new("Person")
    bm = bmesh.new()
    bmesh.ops.create_cone(bm, cap_ends=True, segments=10, radius1=0.24, radius2=0.2, depth=1.35)
    bmesh.ops.translate(bm, verts=bm.verts, vec=(0, 0, 0.68))
    n0 = len(bm.verts)
    bmesh.ops.create_uvsphere(bm, u_segments=10, v_segments=6, radius=0.17)
    bm.verts.ensure_lookup_table()
    bmesh.ops.translate(bm, verts=[bm.verts[i] for i in range(n0, len(bm.verts))], vec=(0, 0, 1.55))
    bm.to_mesh(me)
    bm.free()
    for p in me.polygons:
        p.use_smooth = True
    me.materials.append(material)
    return me


def ring_mesh(name, r, width, material, seg=160, dashed=True):
    bm = bmesh.new()
    for i in range(seg):
        if dashed and i % 2:
            continue
        a1, a2 = 2 * math.pi * i / seg, 2 * math.pi * (i + 1) / seg
        vs = [bm.verts.new(((r - width / 2) * math.cos(a), (r - width / 2) * math.sin(a), 0)) for a in (a1, a2)]
        vs += [bm.verts.new(((r + width / 2) * math.cos(a), (r + width / 2) * math.sin(a), 0)) for a in (a2, a1)]
        bm.faces.new(vs)
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    return new_obj(name, me, material)


# ---------------------------------------------------------------- scene
def reset():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    for eng in ("BLENDER_EEVEE", "BLENDER_EEVEE_NEXT"):
        try:
            sc.render.engine = eng
            break
        except TypeError:
            continue
    sc.render.resolution_x = int(1920 * SCALE) // 2 * 2
    sc.render.resolution_y = int(1080 * SCALE) // 2 * 2
    sc.render.fps = FPS
    sc.frame_start, sc.frame_end = 0, NF - 1
    sc.view_settings.view_transform = "Standard"
    sc.view_settings.look = "None"
    sc.view_settings.exposure = SPEC.get("exposure", -0.15)
    try:
        sc.eevee.taa_render_samples = SPEC.get("samples", 24)
        sc.eevee.use_shadows = True
        sc.eevee.use_raytracing = SPEC.get("raytrace", False)
        sc.eevee.fast_gi_method = "GLOBAL_ILLUMINATION"
    except AttributeError:
        pass
    sc.render.film_transparent = False
    sc.render.image_settings.file_format = "PNG"
    sc.render.image_settings.color_mode = "RGB"
    w = bpy.data.worlds.new("W")
    w.use_nodes = True
    bg = w.node_tree.nodes.get("Background")
    bg.inputs["Color"].default_value = (0.93, 0.93, 0.925, 1)
    bg.inputs["Strength"].default_value = 0.55
    sc.world = w
    sun = bpy.data.lights.new("Sun", "SUN")
    sun.energy = 2.6
    sun.angle = math.radians(6)
    so = new_obj("Sun", sun)
    so.rotation_euler = (math.radians(42), math.radians(8), math.radians(SPEC.get("sun_az", 140)))
    compositor(sc)
    return sc


def compositor(sc):
    """Bloom on the orange only: glare with a high threshold (Blender 5 node-group compositor)."""
    try:
        ng = bpy.data.node_groups.new("Comp", "CompositorNodeTree")
        sc.compositing_node_group = ng
        rl = ng.nodes.new("CompositorNodeRLayers")
        gl = ng.nodes.new("CompositorNodeGlare")
        out = ng.nodes.new("NodeGroupOutput")
        ng.interface.new_socket("Image", in_out="OUTPUT", socket_type="NodeSocketColor")
        for k, v in (("Type", "Bloom"), ("Threshold", 1.05), ("Strength", 0.55), ("Size", 0.6)):
            sock = gl.inputs.get(k)
            if sock is not None:
                sock.default_value = v
            elif k == "Type":
                gl.glare_type = "BLOOM"
        ng.links.new(rl.outputs["Image"], gl.inputs["Image"])
        ng.links.new(gl.outputs["Image"], out.inputs[0])
    except Exception as e:  # noqa: BLE001
        print("compositor skipped:", e)


def key(obj, path, frame, value, interp="BEZIER"):
    setattr(obj, path, value) if not isinstance(value, (tuple, list)) else setattr(obj, path, value)
    obj.keyframe_insert(path, frame=frame)


def ease(t):
    t = max(0.0, min(1.0, t))
    return t * t * (3 - 2 * t)


def pop(obj, t_sec, dur=0.45, final=1.0):
    """Scale 0 -> overshoot -> 1 starting at t_sec."""
    f0 = round(t_sec * FPS)
    obj.scale = (0, 0, 0)
    obj.keyframe_insert("scale", frame=max(0, f0 - 1))
    obj.scale = (final * 1.25,) * 3
    obj.keyframe_insert("scale", frame=f0 + round(dur * FPS * 0.6))
    obj.scale = (final,) * 3
    obj.keyframe_insert("scale", frame=f0 + round(dur * FPS))


def build_site(d):
    clayw = clay_windows()
    clay = mat("Clay", CLAY, 0.85)
    ground = mat("Ground", GROUND, 0.95)
    road = mat("Road", ROAD, 0.95)
    paint = mat("Paint", (0.95, 0.95, 0.95), 0.6)
    neon = mat("Neon", ORANGE, 0.45, emit=SPEC.get("dc_glow", 0.55), emit_color=ORANGE)
    neon_pt = mat("NeonPt", ORANGE, 0.4, emit=0.9, emit_color=ORANGE)
    graph = mat("Graphite", GRAPHITE, 0.5)
    ctrl = mat("Control", (0.42, 0.44, 0.47), 0.5)
    crown = mat("Crown", (0.90, 0.90, 0.89), 0.9)

    plane = bpy.data.meshes.new("Ground")
    R = 700
    plane.from_pydata([(-R, -R, -0.05), (R, -R, -0.05), (R, R, -0.05), (-R, R, -0.05)], [], [(0, 1, 2, 3)])
    new_obj("Ground", plane, ground)
    # pale city blocks: a raised plinth everywhere, roads cut as darker strips on top
    strip_mesh("Roads", [(r["pts"], r["w"]) for r in d["roads"]], 0.02, road)
    lines = []
    for r in d["roads"]:
        if r["w"] >= 11:
            lines += [(seg, 0.25) for seg in dashes(r["pts"])]
    if lines:
        strip_mesh("Lanes", lines, 0.04, paint)
    # sidewalks: lighter strips along each road edge
    side = []
    for r in d["roads"]:
        pts = r["pts"]
        for sgn in (-1, 1):
            off = []
            for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
                L = math.hypot(x2 - x1, y2 - y1) or 1
                nx, ny = -(y2 - y1) / L, (x2 - x1) / L
                o = sgn * (r["w"] / 2 + 1.6)
                off.append([(x1 + nx * o, y1 + ny * o), (x2 + nx * o, y2 + ny * o)])
            side += [(seg, 3.2) for seg in off]
    strip_mesh("Sidewalks", side, 0.06, mat("Walk", (0.80, 0.80, 0.79), 0.9))

    homes = []
    for i, b in enumerate(d["buildings"]):
        if b["dc"]:
            continue
        o = extrude(f"B{i}", b["rings"], b["h"], clayw, z0=0.0)
        if b["home"]:
            homes.append((o, b))
    dc_b = next((b for b in d["buildings"] if b["dc"]), None)
    dc = extrude("DC", dc_b["rings"] if dc_b else [d["dc_ring"]], dc_b["h"] if dc_b else 40, neon)

    # trees along road edges, skipping big roads' middle
    tm = tree_mesh(clay, crown)
    for r in d["roads"]:
        for x, y, a in resample(r["pts"], 11.0):
            for sgn in (-1, 1):
                if rng.random() < 0.35:
                    continue
                o = sgn * (r["w"] / 2 + 2.4)
                t = new_obj("Tree", tm)
                t.location = (x - math.sin(a) * o, y + math.cos(a) * o, 0.06)
                s = 0.8 + rng.random() * 0.45
                t.scale = (s, s, s)
    return {"dc": dc, "neon_pt": neon_pt, "ctrl": ctrl, "graph": graph, "homes": homes, "clayw": clayw}


def walk_layers(d, st):
    """Walk points appear in walking order between walk.t0 and walk.t1; people walk the trails."""
    spec = SPEC.get("walk")
    if SPEC.get("show_walk", True) is False:
        return []
    pts = d["walk"]
    frames = sorted([p for p in pts if p["kind"] == "frame"], key=lambda p: (p["video"], p["walk_m"] or 0))
    photos = [p for p in pts if p["kind"] == "photo"]
    order = frames + photos
    dot_dc = uv_sphere("DotDC", 1.1, st["neon_pt"])
    dot_ct = uv_sphere("DotCt", 1.0, st["ctrl"])
    stick = cylinder("Stick", 0.12, 6.0, st["graph"], seg=6)
    head_dc = uv_sphere("HeadDC", 1.0, st["neon_pt"])
    head_ct = uv_sphere("HeadCt", 0.9, st["ctrl"])
    objs = []
    for i, p in enumerate(order):
        dc_side = p["zone"] == "dc_frontage"
        if p["kind"] == "frame":
            o = new_obj(f"P_{p['id']}", dot_dc if dc_side else dot_ct)
            o.location = (p["x"], p["y"], 1.2)
        else:
            o = bpy.data.objects.new(f"P_{p['id']}", None)
            bpy.context.scene.collection.objects.link(o)
            o.location = (p["x"], p["y"], 0.1)
            s = new_obj(f"S_{p['id']}", stick)
            s.parent = o
            hd = new_obj(f"H_{p['id']}", head_dc if dc_side else head_ct)
            hd.parent = o
            hd.location = (0, 0, 6.6)
        objs.append(o)
        if spec:
            t = spec["t0"] + (spec["t1"] - spec["t0"]) * i / max(1, len(order) - 1)
            pop(o, t)
    # people on the walked trails, density from the counted pedestrians per 100 m
    if SPEC.get("people"):
        pm = person_mesh(mat("Person", (0.03, 0.03, 0.035), 0.6))
        by_zone = d["summary"]["public_life"]["by_zone"]
        trails = {}
        for p in frames:
            trails.setdefault(p["video"], []).append(p)
        for vid, tp in trails.items():
            if len(tp) < 3:
                continue
            zone = max(("dc_frontage", "opposite", "neighbour"), key=lambda z: sum(q["zone"] == z for q in tp))
            per = (by_zone.get(zone) or {}).get("per_100m", 8.0)
            path = [(q["x"], q["y"]) for q in tp]
            L = sum(math.hypot(b[0] - a[0], b[1] - a[1]) for a, b in zip(path, path[1:]))
            n = max(1, round(per * L / 100 * SPEC.get("people_scale", 1.0)))
            for k in range(n):
                o = new_obj("Ped", pm)
                o.scale = (SPEC.get("person_size", 1.7),) * 3  # stylised: readable from a bird's-eye camera
                s0, v = rng.random() * L, (1.1 + rng.random() * 0.4) * (1 if rng.random() < 0.5 else -1)
                lat = (rng.random() - 0.5) * 2.2
                for f in range(0, NF, 3):
                    s = (s0 + v * f / FPS) % L
                    x, y, a = along(path, s)
                    o.location = (x - math.sin(a) * lat, y + math.cos(a) * lat, 0.07)
                    o.keyframe_insert("location", frame=f)
    return objs


def along(path, s):
    for (x1, y1), (x2, y2) in zip(path, path[1:]):
        L = math.hypot(x2 - x1, y2 - y1)
        if s <= L and L > 0:
            k = s / L
            return x1 + (x2 - x1) * k, y1 + (y2 - y1) * k, math.atan2(y2 - y1, x2 - x1)
        s -= L
    (x1, y1), (x2, y2) = path[-2], path[-1]
    return x2, y2, math.atan2(y2 - y1, x2 - x1)


def setback_rings(d, st):
    spec = SPEC.get("rings")
    if not spec:
        return
    cx = sum(x for x, _ in d["dc_ring"]) / len(d["dc_ring"])
    cy = sum(y for _, y in d["dc_ring"]) / len(d["dc_ring"])
    neon = mat("RingNeon", ORANGE, 0.4, emit=1.2, emit_color=ORANGE)
    grey = mat("RingGrey", (0.25, 0.27, 0.3), 0.5)
    for k, (r, m) in enumerate(((61, neon), (152, grey))):
        # setback = offset of the building footprint (as measured), drawn as a dashed band; grows out from the building
        ring = [(x - cx, y - cy) for x, y in d["setback"][str(r)]]
        segs = [(seg, 3.0 if r == 61 else 2.4) for seg in dashes(ring + ring[:1], dash=5.0, gap=4.0)]
        o = strip_mesh(f"Ring{r}", segs, 0.0, m)
        o.location = (cx, cy, 0.3)
        t0 = spec["t0"] + k * 1.2
        s0 = 0.35 if r == 61 else 0.5
        o.scale = (s0, s0, 1)
        o.keyframe_insert("scale", frame=max(0, round(t0 * FPS) - 1))
        o.scale = (1, 1, 1)
        o.keyframe_insert("scale", frame=round((t0 + 1.4) * FPS))
        hide = (0, 0, 0)
        o.scale = hide
        o.keyframe_insert("scale", frame=max(0, round(t0 * FPS) - 2))
    # homes inside 152 m warm up
    warm = mat("HomeWarm", (0.98, 0.80, 0.70), 0.85)
    for o, b in st["homes"]:
        if b.get("d_dc") is not None and b["d_dc"] <= 152:
            o.data.materials[0] = warm


def build_seoul(d):
    S = 0.01  # 1 unit = 100 m
    plate = mat("Plate", CLAY, 0.85)
    river = mat("River", (0.66, 0.67, 0.68), 0.4)
    ground = mat("Ground", (0.80, 0.80, 0.79), 0.95)
    plane = bpy.data.meshes.new("Ground")
    R = 2000
    plane.from_pydata([(-R, -R, -0.5), (R, -R, -0.5), (R, R, -0.5), (-R, R, -0.5)], [], [(0, 1, 2, 3)])
    new_obj("Ground", plane, ground)
    for i, ring in enumerate(d.get("boundary", [])):
        extrude(f"Seoul{i}", [[(x * S, y * S) for x, y in ring]], 2.0, plate, z0=-0.4)
    for i, ring in enumerate(d.get("river", [])):
        extrude(f"River{i}", [[(x * S, y * S) for x, y in ring]], 0.08, river, z0=1.6)
    neon = mat("PinNeon", ORANGE, 0.45, emit=0.7, emit_color=ORANGE)
    graph = mat("Graphite", GRAPHITE, 0.5)
    bars = SPEC.get("bars")
    pin = SPEC.get("pins")
    stick = cylinder("Stick", 0.6, 1.0, graph, seg=10)
    head = uv_sphere("Head", 4.2, neon)
    col = cylinder("Col", 4.5, 1.0, neon, seg=32)
    for i, s in enumerate(d["sites"]):
        x, y = s["x"] * S, s["y"] * S
        if pin:
            root = bpy.data.objects.new(f"Pin_{s['site']}", None)
            bpy.context.scene.collection.objects.link(root)
            root.location = (x, y, 1.65)
            st_ = new_obj("PinStick", stick, coll=None)
            st_.parent = root
            st_.scale = (1, 1, 24)
            hd = new_obj("PinHead", head)
            hd.parent = root
            hd.location = (0, 0, 27)
            pop(root, pin["t0"] + i * pin.get("step", 0.25))
        if bars:
            o = new_obj(f"Bar_{s['site']}", col)
            o.location = (x, y, 1.65)
            h = (s["score"] or 0) * bars.get("k", 0.5)
            if bars["t0"] < 0:
                o.scale = (1, 1, h)
                continue
            f0 = round((bars["t0"] + (s["rank"] - 1) * bars.get("step", 0.15)) * FPS)
            o.scale = (1, 1, 0.001)
            o.keyframe_insert("scale", frame=max(0, f0 - 1))
            o.scale = (1, 1, h)
            o.keyframe_insert("scale", frame=f0 + round(1.2 * FPS))


# ---------------------------------------------------------------- camera
def camera():
    cam = bpy.data.cameras.new("Cam")
    cam.clip_start, cam.clip_end = 1, 20000
    co = new_obj("Cam", cam)
    bpy.context.scene.camera = co
    keys = SPEC["cam"]
    if SPEC.get("dof"):
        cam.dof.use_dof = True
        cam.dof.aperture_fstop = SPEC["dof"]

    def place(k):
        tx, ty, tz = k["target"]
        el, az, dist = math.radians(k["elev"]), math.radians(k["azim"]), k["dist"]
        p = Vector((tx + dist * math.cos(el) * math.cos(az), ty + dist * math.cos(el) * math.sin(az), tz + dist * math.sin(el)))
        return p, Vector((tx, ty, tz))

    for f in range(NF):
        t = f / FPS
        a = max([k for k in keys if k["t"] <= t] or [keys[0]], key=lambda k: k["t"])
        b = min([k for k in keys if k["t"] > t] or [keys[-1]], key=lambda k: k["t"])
        u = ease((t - a["t"]) / (b["t"] - a["t"])) if b["t"] > a["t"] else 0.0
        mix = {n: a[n] + (b[n] - a[n]) * u for n in ("elev", "azim", "dist", "lens")}
        mix["target"] = [a["target"][i] + (b["target"][i] - a["target"][i]) * u for i in range(3)]
        p, tgt = place(mix)
        co.location = p
        co.rotation_euler = (tgt - p).to_track_quat("-Z", "Y").to_euler()
        cam.lens = mix["lens"]
        co.keyframe_insert("location", frame=f)
        co.keyframe_insert("rotation_euler", frame=f)
        cam.keyframe_insert("lens", frame=f)
        if SPEC.get("dof"):
            cam.dof.focus_distance = (tgt - p).length
            cam.keyframe_insert("dof.focus_distance", frame=f)
    return co


def anchors(d, cam_obj):
    names = {}
    for a in SPEC.get("anchors", []):
        if "xyz" in a:
            names[a["name"]] = Vector(a["xyz"])
        elif a.get("of") == "dc_top":
            cx = sum(x for x, _ in d["dc_ring"]) / len(d["dc_ring"])
            cy = sum(y for _, y in d["dc_ring"]) / len(d["dc_ring"])
            h = next((b["h"] for b in d["buildings"] if b["dc"]), 40)
            names[a["name"]] = Vector((cx, cy, h + a.get("dz", 0)))
        elif a.get("of") == "point":
            p = next(p for p in d["walk"] if p["id"] == a["id"])
            names[a["name"]] = Vector((p["x"], p["y"], a.get("z", 2)))
        elif a.get("of") == "zone":
            ps = [p for p in d["walk"] if p["zone"] == a["zone"] and p["kind"] == "frame"]
            names[a["name"]] = Vector((sum(p["x"] for p in ps) / len(ps), sum(p["y"] for p in ps) / len(ps), a.get("z", 1)))
        elif a.get("of") == "site":
            s = next(s for s in d["sites"] if s["site"] == a["site"])
            names[a["name"]] = Vector((s["x"] * 0.01, s["y"] * 0.01, a.get("z", 15)))
    sc = bpy.context.scene
    out = {"fps": FPS, "w": 1920, "h": 1080, "frames": []}
    for f in range(NF):
        sc.frame_set(f)
        row = {}
        for n, v in names.items():
            c = world_to_camera_view(sc, cam_obj, v)
            row[n] = [round(c.x * 1920, 1), round((1 - c.y) * 1080, 1), int(c.z > 0)]
        out["frames"].append(row)
    (OUT / "anchors.json").write_text(json.dumps(out), encoding="utf-8")


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    sc = reset()
    d = json.loads((DATA / f"{SPEC['scene']}.json").read_text(encoding="utf-8"))
    if SPEC["scene"] == "seoul":
        build_seoul(d)
    else:
        st = build_site(d)
        walk_layers(d, st)
        setback_rings(d, st)
    cam = camera()
    anchors(d, cam)
    if "--anchors-only" in argv:
        return
    if STILL is not None:
        sc.frame_set(min(NF - 1, round(STILL * FPS)))
        sc.render.filepath = str(OUT / f"still_{STILL:05.2f}.png")
        bpy.ops.render.render(write_still=True)
    else:
        sc.render.filepath = str(OUT / "f_")
        bpy.ops.render.render(animation=True)


main()
