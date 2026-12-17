"""Runs inside Blender (background): renders emblems as small objects, one material per layer.

Usage (emblem_3d.py builds the job list and starts Blender):
    blender -b --factory-startup --python blender_emblems.py -- <jobs.json>

Each job: {"shape": svg, "details": svg or null, "out": png, "size": px,
           "shape_mat": spec, "details_mat": spec, "accent": "#RRGGBB"}
Optional: "details_mode": "cut" (the details left transparent, holes through the body);
"view": "iso" (render_iso: the emblem standing on a plinth, "plinth_mat", seen in
three-quarter view).
A material spec is "plastic" (white), "accent" (glossy plastic in the job's accent), "metal",
"glass" or "#RRGGBB" (plastic of that color). The silhouette is extruded with a rounded bevel; the
details are thin raised inlays on its top face. Seen from the front (orthographic), a large soft
light at the top left and a faint one at the bottom right, transparent background; the emblem fills
2/2.3 of the frame.
"""
import json
import sys

import bpy
import mathutils

E, B = 0.10, 0.045          # half thickness and bevel radius of a 2-unit emblem
FRAME = 2.3                 # orthographic width: the emblem's longer side is 2


def rgb(hexcolor):
    h = hexcolor.lstrip("#")
    srgb = [int(h[k:k + 2], 16) / 255 for k in (0, 2, 4)]
    return [c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in srgb] + [1.0]


def material(spec, accent):
    mat = bpy.data.materials.new(spec)
    mat.use_nodes = True
    if spec == "holdout":
        nodes = mat.node_tree.nodes
        nodes.remove(nodes["Principled BSDF"])
        hold = nodes.new("ShaderNodeHoldout")
        mat.node_tree.links.new(hold.outputs[0], nodes["Material Output"].inputs["Surface"])
        return mat
    bsdf = mat.node_tree.nodes["Principled BSDF"]
    inputs = bsdf.inputs

    def put(name, value):
        if name in inputs:
            inputs[name].default_value = value

    if spec == "metal":
        put("Base Color", (0.80, 0.82, 0.85, 1)), put("Metallic", 1.0), put("Roughness", 0.22)
    elif spec == "glass":
        put("Base Color", (0.85, 0.93, 1.0, 1)), put("Roughness", 0.05)
        put("Transmission Weight", 1.0), put("IOR", 1.45)
    else:
        color = (0.93, 0.93, 0.94, 1) if spec == "plastic" else rgb(accent if spec == "accent" else spec)
        put("Base Color", color), put("Roughness", 0.30 if spec == "plastic" else 0.22)
        put("Coat Weight", 0.35), put("Coat Roughness", 0.08)
    return mat


def clear():
    for coll in (bpy.data.objects, bpy.data.meshes, bpy.data.curves, bpy.data.materials,
                 bpy.data.lights, bpy.data.cameras, bpy.data.worlds):
        for item in list(coll):
            coll.remove(item)


def import_svg(path):
    before = set(bpy.data.objects)
    bpy.ops.import_curve.svg(filepath=path)
    return [o for o in bpy.data.objects if o not in before and o.type == "CURVE"]


def bounds(objs):
    pts = [o.matrix_world @ mathutils.Vector(c) for o in objs for c in o.bound_box]
    lo = mathutils.Vector((min(p.x for p in pts), min(p.y for p in pts), min(p.z for p in pts)))
    hi = mathutils.Vector((max(p.x for p in pts), max(p.y for p in pts), max(p.z for p in pts)))
    return lo, hi


def to_mesh(objs, extrude, bevel):
    for o in objs:
        o.data.dimensions, o.data.fill_mode = "2D", "BOTH"
        o.data.extrude, o.data.bevel_depth = extrude, bevel
        o.data.bevel_resolution, o.data.resolution_u = 6, 24
    bpy.ops.object.select_all(action="DESELECT")
    for o in objs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = objs[0]
    bpy.ops.object.convert(target="MESH")
    if len(objs) > 1:
        bpy.ops.object.join()
    obj = bpy.context.view_layer.objects.active
    bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
    try:
        bpy.ops.object.shade_smooth_by_angle(angle=0.6)
    except Exception:
        bpy.ops.object.shade_auto_smooth(angle=0.6)
    obj.data.materials.clear()
    return obj


def stage(scene):
    world = bpy.data.worlds.new("world")
    scene.world = world
    world.use_nodes = True
    bg = world.node_tree.nodes["Background"]
    bg.inputs["Color"].default_value, bg.inputs["Strength"].default_value = (0.75, 0.78, 0.82, 1), 0.55
    cam = bpy.data.objects.new("cam", bpy.data.cameras.new("cam"))
    cam.data.type, cam.data.ortho_scale, cam.location = "ORTHO", FRAME, (0, 0, 10)
    scene.collection.objects.link(cam)
    scene.camera = cam
    for name, loc, energy, size in (("key", (-2.5, 3.5, 5.0), 420, 3.0), ("rim", (2.5, -3.0, 3.0), 90, 2.0)):
        light = bpy.data.objects.new(name, bpy.data.lights.new(name, "AREA"))
        light.data.energy, light.data.size, light.location = energy, size, loc
        light.rotation_euler = (mathutils.Vector((0, 0, 0)) - mathutils.Vector(loc)).to_track_quat("-Z", "Y").to_euler()
        scene.collection.objects.link(light)


def render(job):
    clear()
    scene = bpy.context.scene
    shape = import_svg(job["shape"])
    details = import_svg(job["details"]) if job.get("details") else []
    if not shape:
        raise ValueError("no shape")
    lo, hi = bounds(shape)
    center, scale = (lo + hi) / 2, 2.0 / max(hi.x - lo.x, hi.y - lo.y)
    for o in shape + details:
        o.location = (o.location - center) * scale
        o.scale = o.scale * scale
    k = shape[0].scale.x
    body = to_mesh(shape, (E - B) / k, B / k)
    body.data.materials.append(material(job.get("shape_mat", "plastic"), job["accent"]))
    if details:
        inlay = to_mesh(details, 0.022 / k, 0.012 / k)
        inlay.location.z = E + 0.004              # raised on the top face
        # "cut": a holdout material leaves the inlays transparent, holes through the body as the
        # flat emblems knock their details out (a boolean cut broke on overlapping details)
        spec = "holdout" if job.get("details_mode") == "cut" else job.get("details_mat", "accent")
        inlay.data.materials.append(material(spec, job["accent"]))
    stage(scene)
    scene.render.film_transparent = True
    scene.render.resolution_x = scene.render.resolution_y = job.get("size", 512)
    scene.render.image_settings.file_format, scene.render.image_settings.color_mode = "PNG", "RGBA"
    scene.view_settings.view_transform = "Standard"
    scene.render.filepath = job["out"]
    bpy.ops.render.render(write_still=True)


def main():
    jobs = json.load(open(sys.argv[sys.argv.index("--") + 1], encoding="utf-8"))
    try:
        bpy.ops.preferences.addon_enable(module="io_curve_svg")
    except Exception:
        pass
    for engine in ("BLENDER_EEVEE_NEXT", "BLENDER_EEVEE", "CYCLES"):
        try:
            bpy.context.scene.render.engine = engine
            break
        except TypeError:
            continue
    for job in jobs:
        try:
            render(job)
            print("DONE", job["out"], flush=True)
        except Exception as e:      # one failing emblem must not stop the batch
            print("FAILED", job["out"], repr(e), flush=True)


main()
