"""Shared Blender geometry, materials and framing for Material Lab and Eclat."""
import math

import bmesh
import bpy
import mathutils

FILL = 0.95        # share of the picture the object spans (engine.TILE_SHARE)


# ── basics ──────────────────────────────────────────────────────────────────

def rgb(hexcolor):
    h = hexcolor.lstrip("#")
    srgb = [int(h[k:k + 2], 16) / 255 for k in (0, 2, 4)]
    return [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in srgb] + [1.0]


def clear():
    for coll in (bpy.data.objects, bpy.data.meshes, bpy.data.curves, bpy.data.materials,
                 bpy.data.lights, bpy.data.cameras, bpy.data.worlds):
        for item in list(coll):
            coll.remove(item)


def link(name, bm):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    obj = bpy.data.objects.new(name, mesh)
    bpy.context.scene.collection.objects.link(obj)
    return obj


def activate(obj):
    bpy.ops.object.select_all(action="DESELECT")
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj


def smooth(obj, angle=0.7):
    activate(obj)
    try:
        bpy.ops.object.shade_smooth_by_angle(angle=angle)
    except Exception:
        bpy.ops.object.shade_smooth()


def bevel(obj, width, segments=4, limit=50):
    mod = obj.modifiers.new("bevel", "BEVEL")
    mod.width, mod.segments, mod.limit_method, mod.angle_limit = width, segments, "ANGLE", math.radians(limit)
    activate(obj)
    bpy.ops.object.modifier_apply(modifier="bevel")


def loft(name, rings, top=True, bottom=True):
    """A mesh through rings of as many points each, from the bottom one up (counter-clockwise)."""
    bm = bmesh.new()
    verts = [[bm.verts.new(p) for p in ring] for ring in rings]
    for a, b in zip(verts, verts[1:]):
        k = len(a)
        for j in range(k):
            bm.faces.new((a[j], a[(j + 1) % k], b[(j + 1) % k], b[j]))
    if bottom:
        bm.faces.new(list(reversed(verts[0])))
    if top:
        bm.faces.new(verts[-1])
    return link(name, bm)


def prism(name, pts, height, z0=0.0):
    return loft(name, [[(x, y, z0) for x, y in pts], [(x, y, z0 + height) for x, y in pts]])


def arc(cx, cy, r, a0, a1, steps):
    return [(cx + r * math.cos(math.radians(a0 + (a1 - a0) * k / steps)),
             cy + r * math.sin(math.radians(a0 + (a1 - a0) * k / steps))) for k in range(steps + 1)]


# ── materials ───────────────────────────────────────────────────────────────

def material(name, color, rough=0.4, metallic=0.0, coat=0.0, coat_rough=0.08, sss=0.0, sheen=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    inputs = mat.node_tree.nodes["Principled BSDF"].inputs

    def put(key, value):
        if key in inputs:
            inputs[key].default_value = value
    put("Base Color", rgb(color)), put("Roughness", rough), put("Metallic", metallic)
    put("Coat Weight", coat), put("Coat Roughness", coat_rough), put("Sheen Weight", sheen)
    if sss:
        put("Subsurface Weight", sss), put("Subsurface Radius", (0.25, 0.12, 0.08)), put("Subsurface Scale", 0.25)
    return mat


def nodes_of(mat):
    tree = mat.node_tree
    return tree, tree.nodes["Principled BSDF"]


def bump(mat, scale, strength, detail=3.0, kind="noise", stretch=None, distance=0.02):
    """Relief from a generated texture: noise, or the bands of a wave (stretch = object-space scale)."""
    tree, bsdf = nodes_of(mat)
    coord = tree.nodes.new("ShaderNodeTexCoord")
    mapping = tree.nodes.new("ShaderNodeMapping")
    if stretch:
        mapping.inputs["Scale"].default_value = stretch
    tree.links.new(coord.outputs["Object"], mapping.inputs["Vector"])
    if kind == "wave":
        tex = tree.nodes.new("ShaderNodeTexWave")
        tex.inputs["Scale"].default_value = scale
        tex.inputs["Distortion"].default_value = 0.6
        tex.inputs["Detail"].default_value = detail
        height = tex.outputs["Fac"]
    else:
        tex = tree.nodes.new("ShaderNodeTexNoise")
        tex.inputs["Scale"].default_value = scale
        tex.inputs["Detail"].default_value = detail
        height = tex.outputs["Fac"]
    tree.links.new(mapping.outputs["Vector"], tex.inputs["Vector"])
    node = tree.nodes.new("ShaderNodeBump")
    node.inputs["Strength"].default_value = strength
    node.inputs["Distance"].default_value = distance
    tree.links.new(height, node.inputs["Height"])
    tree.links.new(node.outputs["Normal"], bsdf.inputs["Normal"])
    return tex, mapping


# ── the emblem ──────────────────────────────────────────────────────────────

def import_svg(path):
    before = set(bpy.data.objects)
    bpy.ops.import_curve.svg(filepath=path)
    return [o for o in bpy.data.objects if o not in before and o.type == "CURVE"]


def to_mesh(objs, extrude, bevel_depth):
    for o in objs:
        o.data.dimensions, o.data.fill_mode = "2D", "BOTH"
        o.data.extrude, o.data.bevel_depth = extrude, bevel_depth
        o.data.bevel_resolution, o.data.resolution_u = 4, 24
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.convert(target="MESH")
    if len(objs) > 1:
        bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    smooth(obj, 0.6)
    obj.data.materials.clear()
    return obj


def emblem(job, size, z, thick, edge, mat, details_mat, cx=0.0, cy=0.0):
    """The emblem lying on the plane z, its longer side `size`, `thick` high with a rounded edge;
    its details as thin inlays in details_mat on top of it."""
    shape = import_svg(job["shape"])
    details = import_svg(job["details"]) if job.get("details") else []
    # Separate overlapping paths in multi-part reliefs to prevent coplanar faces.
    if job.get("layer_step"):
        for layer in (shape, details):
            for i, curve in enumerate(layer):
                curve.location.z += i * job["layer_step"]
    if not shape:
        raise ValueError("no shape")
    pts = [o.matrix_world @ mathutils.Vector(c) for o in shape for c in o.bound_box]
    lo = mathutils.Vector((min(p.x for p in pts), min(p.y for p in pts), 0))
    hi = mathutils.Vector((max(p.x for p in pts), max(p.y for p in pts), 0))
    center, scale = (lo + hi) / 2, size / max(hi.x - lo.x, hi.y - lo.y)
    for o in shape + details:
        o.location = (o.location - center) * scale
        o.scale = o.scale * scale
    k = shape[0].scale.x
    edge = min(edge, thick / 2 * 0.9)
    body = to_mesh(shape, (thick / 2 - edge) / k, edge / k)
    body.location = (cx, cy, z + thick / 2)
    body.data.materials.append(mat)
    parts = [body]
    if details:
        t = max(0.004, thick * 0.25)
        inlay = to_mesh(details, t / 2 / k, 0.0)
        inlay.location = (cx, cy, z + thick + t / 2 - 0.001)
        inlay.data.materials.append(details_mat)
        parts.append(inlay)
    return parts


def frame(cam):
    bpy.context.view_layer.update()
    inv = cam.matrix_world.inverted()
    pts = [inv @ (o.matrix_world @ v.co) for o in bpy.data.objects if o.type == "MESH" for v in o.data.vertices]
    x0, x1 = min(p.x for p in pts), max(p.x for p in pts)
    y0, y1 = min(p.y for p in pts), max(p.y for p in pts)
    side = max(x1 - x0, y1 - y0) / FILL
    cam.data.ortho_scale = side
    cam.data.shift_x, cam.data.shift_y = (x0 + x1) / 2 / side, (y0 + y1) / 2 / side
