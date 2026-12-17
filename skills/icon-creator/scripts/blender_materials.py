"""Build the Material Lab objects from SVG reliefs in Blender Cycles.

Run inside Blender via styles_material_lab.prepare(). Each scene uses a
dedicated compact geometry for the smaller frames of the Windows icon.
All lengths are in scene units, with the carrier roughly two units wide.
"""

import json
import random
import sys
import traceback
from math import asin, cos, degrees, floor, hypot, pi, radians, sin, sqrt, tan, tau
from pathlib import Path

import bpy
import mathutils

sys.path.insert(0, str(Path(__file__).resolve().parent))
import blender_objects as b  # noqa: E402

V = mathutils.Vector
scene = bpy.context.scene

PALETTES = (
    ("FF4167", "90002D", "FF986F", "FFE6CC"),
    ("9670FC", "32145C", "DB8DFF", "FFD4F7"),
    ("FF8722", "A82332", "FFD233", "FFFFAE"),
    ("1685FF", "062167", "4EDFFF", "B2FFF9"),
    ("00CA96", "00445A", "97F654", "D5FFAF"),
    ("486080", "112440", "77E0F7", "DBF6FF"),
)


def configure():
    scene.render.engine = "CYCLES"
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.view_settings.view_transform = "Khronos PBR Neutral"
    scene.cycles.use_denoising = True
    scene.cycles.max_bounces = 8
    scene.cycles.transparent_max_bounces = 8
    scene.cycles.transmission_bounces = 6
    scene.cycles.sample_clamp_indirect = 4

    scene.cycles.device = "CPU"
    pref = bpy.context.preferences.addons["cycles"].preferences
    try:
        pref.compute_device_type = "OPTIX"
        pref.get_devices()
        for device in pref.devices:
            device.use = device.type == "OPTIX"
        if any(device.use for device in pref.devices):
            scene.cycles.device = "GPU"
    except (TypeError, RuntimeError) as error:
        print("Using Cycles CPU", error)
    try:
        bpy.ops.preferences.addon_enable(module="io_curve_svg")
    except RuntimeError:
        pass


def mat(color, rough=0.33, metal=0, coat=0.18, trans=0, glow=0, ior=1.48):
    m = b.material("M" + color, color, rough, metal, coat, 0.11)
    p = b.nodes_of(m)[1].inputs
    p["IOR"].default_value = ior
    p["Transmission Weight"].default_value = trans
    if glow:
        p["Emission Color"].default_value = b.rgb(color)
        p["Emission Strength"].default_value = glow
    return m


def pigment(m, colors, axis=(0.28, 0.72, 0), noise=0, emit=0):
    t, p = b.nodes_of(m)
    add = t.nodes.new
    link = t.links.new
    g = add("ShaderNodeTexCoord").outputs["Generated"]
    dot = add("ShaderNodeVectorMath")
    dot.operation = "DOT_PRODUCT"
    link(g, dot.inputs[0])
    dot.inputs[1].default_value = axis
    factor = dot.outputs[1]
    if noise:
        n = add("ShaderNodeTexNoise")
        n.inputs["Scale"].default_value = 1.9
        n.inputs["Detail"].default_value = 1.2
        link(g, n.inputs["Vector"])
        sub = add("ShaderNodeMath")
        sub.operation = "SUBTRACT"
        link(n.outputs[0], sub.inputs[0])
        sub.inputs[1].default_value = 0.5
        a = add("ShaderNodeMath")
        a.operation = "MULTIPLY_ADD"
        link(sub.outputs[0], a.inputs[0])
        a.inputs[1].default_value = noise
        link(factor, a.inputs[2])
        factor = a.outputs[0]
    ramp = add("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "EASE"
    el = ramp.color_ramp.elements
    el.remove(el[1])
    for j, c in enumerate(colors):
        st = el[0] if not j else el.new(j / (len(colors) - 1))
        st.color = b.rgb(c)
    link(factor, ramp.inputs[0])
    link(ramp.outputs[0], p.inputs["Base Color"])
    if emit:
        link(ramp.outputs[0], p.inputs["Emission Color"])
        p.inputs["Emission Strength"].default_value = emit
    return m


def finish(o, m, x=0, y=0, z=0, angle=0):
    o.data.materials.append(m)
    o.location = (x, y, z)
    o.rotation_euler.z = radians(angle)
    return o


def outline(w, h, r, N=20):
    r = min(r, w * 0.4999, h * 0.4999)
    return sum(
        [
            b.arc((w / 2 - r) * x, (h / 2 - r) * y, r, i * 90, i * 90 + 90, N)
            for i, (x, y) in enumerate([(1, 1), (-1, 1), (-1, -1), (1, -1)])
        ],
        [],
    )


def rr(w, h, r, z, t, m, bevel=0.02, x=0, y=0, angle=0, N=16):
    e = min(bevel, 0.499 * t, 0.995 * r)
    sec = 7
    profile = []
    for a in range(sec + 1):
        rad = pi * a / (2 * sec)
        profile.append((e * (1 - sin(rad)), e * (1 - cos(rad))))
    profile += [(q, t - v) for q, v in reversed(profile)]
    o = b.loft(
        "profile", [[(X, Y, Z) for X, Y in outline(w - 2 * d, h - 2 * d, r - d, N)] for d, Z in profile]
    )
    for p in o.data.polygons:
        p.use_smooth = len(p.vertices) == 4
    return finish(o, m, x, y, z, angle)


def disk(r, z, t, m, e=0.008, x=0, y=0):
    return rr(2 * r, 2 * r, r, z, t, m, e, x, y, N=32)


def thread(pts, r, m, loop=True):
    data = bpy.data.curves.new("bead", "CURVE")
    data.dimensions = "3D"
    data.bevel_depth = r
    data.bevel_resolution = 4
    data.use_fill_caps = True
    line = data.splines.new("POLY")
    line.points.add(len(pts) - 1)
    for p, co in zip(line.points, pts):
        p.co = (*co, 1)
    line.use_cyclic_u = loop
    o = bpy.data.objects.new("fillet", data)
    scene.collection.objects.link(o)
    return finish(o, m)


def border(d, r, z, wire, m):
    return thread([(x, y, z) for x, y in outline(d, d, r)], wire, m)


def ring(R, z, r, m, a=0, beta=360):
    return thread([(x, y, z) for x, y in b.arc(0, 0, R, a, beta, 192)], r, m, False)


def softbox(loc, energy, w, h, color="FFFFFF", spin=0):
    light = bpy.data.lights.new("Softbox", "AREA")
    o = bpy.data.objects.new("Light", light)
    scene.collection.objects.link(o)
    light.shape = "RECTANGLE"
    light.size, light.size_y = w, h
    light.energy = energy
    light.color = b.rgb(color)[:3]
    o.location = loc
    o.rotation_euler = (-V(loc)).to_track_quat("-Z", "Y").to_euler()
    o.rotation_euler.rotate_axis("Z", radians(spin))


def bevelplate(points, z, thickness, m, radius=0.012, name="Sheet"):
    obj = b.prism(name, points, thickness)
    if radius:
        b.bevel(obj, radius, 5, 45)
        b.smooth(obj, 0.66)
        n = obj.modifiers.new("Face normals", "WEIGHTED_NORMAL")
        n.keep_sharp = True
    return finish(obj, m, 0, 0, z)


def batched(name, rings, m):
    points = []
    faces = []
    for base, top in rings:
        n = len(base)
        j = len(points)
        points.extend(base)
        points.extend(top)
        faces.extend([tuple(reversed(range(j, j + n))), tuple(range(j + n, j + n + n))])
        for k in range(n):
            l = (k + 1) % n
            faces.append((j + k, j + l, j + n + l, j + n + k))
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(points, [], faces)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    scene.collection.objects.link(obj)
    return finish(obj, m)


def linework(strokes, wire, m):
    data = bpy.data.curves.new("Linework", "CURVE")
    data.dimensions = "3D"
    data.bevel_depth = wire
    data.bevel_resolution = 2
    data.use_fill_caps = True
    for pts in strokes:
        seg = data.splines.new("POLY")
        seg.points.add(len(pts) - 1)
        for p, co in zip(seg.points, pts):
            p.co = (*co, 1)
    o = bpy.data.objects.new("Lines", data)
    scene.collection.objects.link(o)
    return finish(o, m)


def lens(r, z, h, material):
    levels = [
        [(x, y, z + h * (1 - (k / 40) ** 2)) for x, y in b.arc(0, 0, r * k / 40, 0, 360, 144)[:-1]]
        for k in range(40, 0, -1)
    ]
    obj = b.loft("Lens", levels)
    for p in obj.data.polygons:
        p.use_smooth = True
    return finish(obj, material)


def partial_glass(tint, density, metal=0.12):
    m = mat(tint, 0.084, metal, 0.3, 0.92, ior=1.41)
    tree, node = b.nodes_of(m)
    add = tree.nodes.new
    link = tree.links.new
    alpha = add("ShaderNodeBsdfTransparent")
    mix = add("ShaderNodeMixShader")
    mix.inputs[0].default_value = density
    link(alpha.outputs[0], mix.inputs[1])
    link(node.outputs[0], mix.inputs[2])
    link(mix.outputs[0], tree.nodes["Material Output"].inputs["Surface"])
    return m


def curvepath(*knots, steps=16):
    pts = []
    for p0, p1, p2, p3 in zip(knots[::3], knots[1::3], knots[2::3], knots[3::3]):
        for i in range(steps):
            t = i / steps
            pts.append(
                tuple(
                    a * (1 - t) ** 3 + 3 * d * (1 - t) ** 2 * t + 3 * e * t * t * (1 - t) + f * t**3
                    for a, d, e, f in zip(p0, p1, p2, p3)
                )
            )
    pts.append(knots[-1])
    return pts


def stamp(pts, k, z, t, e, m, cy=0):
    rings = []
    e = min(e, t * 0.49)
    prof = [(e * (1 - sin(i * pi / 14)), e * (1 - cos(i * pi / 14))) for i in range(8)]
    prof += [(q, t - v) for q, v in reversed(prof)]
    for d, h in prof:
        rings.append([(x * (k - d), y * (k - d) + cy, z + h) for x, y in pts])
    obj = b.loft("Stamped profile", rings)
    for p in obj.data.polygons:
        p.use_smooth = len(p.vertices) == 4
    return finish(obj, m)


def contour(coords, z, h, m, e=0.004):
    poly = list(coords)
    if sum(p[0] * q[1] - p[1] * q[0] for p, q in zip(poly, poly[1:] + poly[:1])) < 0:
        poly.reverse()
    if not e:
        return finish(b.prism("Layer", poly, h, z), m)
    return bevelplate(poly, z, h, m, e)


def goldtone():
    return pigment(
        mat("EFCA78", 0.23, 0.86, 0.27),
        ["9C5620", "FFDC8C", "FFF4CD", "C17832", "F7C475"],
        (0.3, 0.7, 0),
        0,
        0.05,
    )


def localring(cx, cy, r, z, g, m, start=0, end=360):
    return linework([[(x, y, z) for x, y in b.arc(cx, cy, r, start, end, 132)]], g, m)


def bead(x, y, z, r, m):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=16, ring_count=10, radius=r)
    obj = bpy.context.object
    for p in obj.data.polygons:
        p.use_smooth = True
    return finish(obj, m, x, y, z)


def wheelribs(x, y, inner, radius, z, h, count, material, angle=0.32):
    parts = []
    for i in range(count):
        a = i * tau / count
        d = tau * angle / count
        parts.append(
            [
                [
                    (x + r * cos(a + ph), y + r * sin(a + ph), v)
                    for r, ph in [(inner, -d), (radius, -d * 0.82), (radius, d * 0.82), (inner, d)]
                ]
                for v in (z, z + h)
            ]
        )
    batched("Radial milling", parts, material)


def extrusion(line, z, h, m, x=0, y=0):
    return contour([(p + x, q + y) for p, q in line], z, h, m, 0)


def sweep(coords, z, w, m):
    return thread([(x, y, z) for x, y in coords], w, m, False)


def metalset():
    return (
        mat("DFE3E4", 0.24, 0.91),
        mat("606673", 0.31, 0.84),
        mat("0D1015", 0.44, 0.27),
        mat("252831", 0.34, 0.53),
    )


class Studio:
    def __init__(self, job):
        self.job = job
        self.name = job["name"]
        self.idx = job["palette"]
        self.small = job["size"] <= 160
        self.main, self.deep, self.light, _ = PALETTES[self.idx]

    def mark(self, size, z, t, e, top, detail, x=0, y=0):
        edge = {"GitHub": 0.0018, "Docker": 0.0035}.get(self.name, e)
        if self.job["logo"]:
            edge = min(edge, 0.002 if self.name != "Docker" else 0.0035)
        return b.emblem(self.job, size, z, t, min(e, edge), top, detail, x, y)

    def fit(self, factor=1):
        # Optical corrections are tied to the silhouette, independently of color.
        scale = {
            "Music": 1.01,
            "GitHub": 1,
            "Games": 1.21,
            "Docker": 1.17,
            "Downloads": 0.975,
            "Settings": 1.014,
        }
        return scale.get(self.name, 0.94) * factor

    def stage(self, tilt=14, yaw=-7, roll=0):
        world = bpy.data.worlds.new("Studio")
        scene.world = world
        world.use_nodes = True
        bg = world.node_tree.nodes.get("Background")
        bg.inputs[0].default_value = (0.82, 0.9, 1, 1)
        bg.inputs[1].default_value = 0.39
        softbox((-3.3, 4, 5.5), 345, 4.2, 3.8, "FFFAEF", -18)
        softbox((4.8, -1, 3.6), 120, 2, 4.5, "C8DCFF")
        softbox((0.4, 3.1, 0.8), 120, 3.9, 0.45, "D7F9FF")
        softbox((-2, -4, 1), 48, 3, 0.6, "FFF2E5")
        softbox((-4, -1, 0.3), 55, 0.5, 3.2, "FFE7CB")
        eye = V((tan(radians(yaw)), -tan(radians(tilt)), 1)).normalized() * 10
        cam = bpy.data.objects.new("Orthographic", bpy.data.cameras.new("Cam"))
        scene.collection.objects.link(cam)
        cam.data.type = "ORTHO"
        cam.location = eye
        right = V((0, 1, 0)).cross(eye).normalized()
        cam.rotation_euler = (
            mathutils.Matrix((right, eye.normalized().cross(right), eye.normalized())).transposed().to_euler()
        )
        cam.rotation_euler.rotate_axis("Z", radians(-roll))
        scene.camera = cam
        b.FILL = 0.97 if self.small else 0.936
        b.frame(cam)

    def calibre(self):
        # Knurled dial and indexed luminous markers.
        shell = mat("767F8E", 0.30, 0.9)
        b.bump(shell, 120, 0.075, 1, stretch=(1, 3, 1), distance=0.003)
        steel = mat("D7DDE2", 0.21, 0.93, 0.1)
        graphite = mat("282D36", 0.31, 0.74)
        black = mat("0B1018", 0.36, 0.26)
        face = mat("20232A", 0.39, 0.45)
        b.bump(face, 96, 0.18, 2, stretch=(1, 1, 1), distance=0.004)
        orange = mat("FF4809", 0.23, 0, 0.4, glow=0.28)
        lume = mat("F6EFE3", 0.28, 0.19, 0.3, glow=0.27)
        accent = mat(
            ["FF5069", "DFBEFF", "FF9226", "50BCFF", "6EFFBE", "EAFCFF"][self.idx], 0.23, 0.2, 0.28, glow=0.46
        )
        rr(1.93, 1.93, 0.54, -0.055, 0.23, graphite, 0.099)
        rr(1.98, 1.98, 0.52, 0.025, 0.21, shell, 0.078)
        rr(1.94, 1.94, 0.52, 0.17, 0.083, steel, 0.037)
        rr(1.90, 1.90, 0.50, 0.214, 0.06, graphite, 0.027)
        border(1.877, 0.5, 0.254, 0.012, shell)
        disk(0.915, 0.233, 0.07, black, 0.023)
        disk(0.882, 0.25, 0.068, steel, 0.025)
        disk(0.856, 0.284, 0.052, shell, 0.018)
        disk(0.817, 0.30, 0.047, black, 0.019)
        disk(0.792, 0.317, 0.043, face, 0.017)
        ring(0.803, 0.353, 0.011, steel)
        ring(0.675, 0.360, 0.006, black)
        ring(0.654, 0.36, 0.003, shell)
        for k in range(60):
            if self.small and k % 5:
                continue
            a = k * tau / 60
            major = k % 5 == 0
            rad = 0.72 if major else 0.744
            rr(
                0.052 if self.small else 0.029 if major else 0.012,
                0.092 if major else 0.041,
                0.005,
                0.358,
                0.009,
                orange if k == 0 else lume if major else steel,
                0.002,
                -sin(a) * rad,
                cos(a) * rad,
                k * 6,
                2,
            )
        for x in [] if self.small else [-0.701, 0.701]:
            for y in [-0.701, 0.701]:
                disk(0.073, 0.263, 0.035, black, 0.011, x, y)
                disk(0.059, 0.288, 0.025, steel, 0.011, x, y)
                rr(0.082, 0.017, 0.007, 0.312, 0.004, graphite, 0.001, x, y, 45 if x * y < 0 else -45, 4)
        ring(0.837, 0.337, 0.009, orange, 44, 103)
        ring(0.835, 0.337, 0.005, steel, 130, 260)
        self.mark(
            (1.115 if self.small else 1)
            * {
                "Music": 0.94,
                "GitHub": 1.03,
                "Games": 1.135,
                "Docker": 1.13,
                "Downloads": 0.97,
                "Settings": 1.04,
            }.get(self.name, 0.94),
            0.364,
            0.07,
            0.009 if self.name != "Docker" else 0.004,
            accent,
            black,
        )
        self.stage(8, 4, 0) if self.small else self.stage(11, 5, 0)

    def iris(self):
        # A rotating shutter on a turned lens barrel.
        barrel = mat("15161F", 0.26, 0.68, 0.23)
        metal = mat("525968", 0.28, 0.86)
        bright = mat("D0D9EB", 0.17, 0.95)
        black = mat("05060F", 0.4, 0.15)
        red = mat("FF3924", 0.14, 0.28, 0.14, glow=0.55)
        petrol = mat("1E2536", 0.22, 0.74, 0.4)
        disk(0.932, -0.194, 0.148, barrel, 0.046)
        disk(0.951, -0.107, 0.046, bright, 0.019)
        disk(0.978, -0.075, 0.289, barrel, 0.023)
        if not self.small:
            ribs = []
            for i in range(112):
                a = i * tau / 112
                ribs.append(
                    [
                        [
                            (q * cos(a + ph), q * sin(a + ph), z)
                            for q, ph in [(0.973, -0.018), (0.997, -0.013), (0.997, 0.013), (0.973, 0.018)]
                        ]
                        for z in (-0.033, 0.151)
                    ]
                )
            batched("Knurl", ribs, metal)
        disk(0.983, 0.146, 0.086, metal, 0.018)
        disk(0.955, 0.203, 0.044, bright, 0.012)
        disk(0.941, 0.226, 0.059, barrel, 0.022)
        disk(0.903, 0.244, 0.056, petrol, 0.014)
        disk(0.835, 0.246, 0.042, black, 0.012)
        ring(0.909, 0.304, 0.007, metal)
        ring(0.833, 0.297, 0.009, bright)
        disk(0.805, 0.281, 0.03, black, 0.012)
        # Interlocking curved leaves, each sweeping to the following sector.
        for j in range(9):
            angle = j * 40
            pts = []
            for r, q in [(0.806, angle + i * 0.99) for i in range(41)]:
                pts.append((r * cos(radians(q)), r * sin(radians(q))))
            for k in range(1, 21):
                t = k / 20
                r = 0.806 - 0.249 * t
                a = radians(angle + 39.6 - 26 * t - 9 * t * t)
                pts.append((r * cos(a), r * sin(a)))
            for k in range(1, 41):
                a = radians(angle + 39.6 - 35 - 0.99 * k)
                pts.append((0.557 * cos(a), 0.557 * sin(a)))
            for k in range(19, 0, -1):
                t = k / 20
                r = 0.806 - 0.249 * t
                a = radians(angle - 26 * t - 9 * t * t)
                pts.append((r * cos(a), r * sin(a)))
            blade = pigment(
                mat(self.main, 0.28, 0.6, 0.35), [self.deep, self.main, self.light], (0.54, 0.46, 0), 0, 0.072
            )
            bevelplate(pts, 0.311, 0.025, blade, 0.004, "Aperture")
        disk(0.579, 0.312, 0.045, barrel, 0.017)
        ring(0.563, 0.357, 0.009, bright)
        center = pigment(
            mat("13142D", 0.23, 0.31, 0.38), ["070D18", "0D1224", "101427", self.deep], (0.12, 0.88, 0), 0.35
        )
        disk(0.553, 0.334, 0.036, center, 0.014)
        if not self.small:
            for i in range(3):
                ring(0.856 + 0.014 * i, 0.299, 0.0045, black)
            disk(0.039, 0.299, 0.011, red, 0.005, -0.59, 0.643)
            disk(0.016, 0.299, 0.011, bright, 0.005, -0.493, 0.72)
        self.mark(
            self.fit(0.80 if not self.small else 0.883),
            0.376,
            0.051,
            0.007,
            mat("F8FFFF", 0.24, 0.19, 0.3, glow=0.42),
            black,
        )
        lens(0.806, 0.354, 0.152, partial_glass("D5F9FF", 0.29))
        softbox((-1.4, 2.4, 5.4), 54, 1.65, 0.43, "DCD8FF", -16)
        self.stage(16, -9, 0) if not self.small else self.stage(7, -3)

    def forma(self):
        # Stone-colored instrument, floating ceramic key and offset thumb switch.
        cream = mat("F9F4E7", 0.36, 0.1, 0.11)
        bone = mat("E9E2D0", 0.38, 0.13, 0.06)
        warm = mat("A7A295", 0.38, 0.32)
        charcoal = mat("222124", 0.36, 0.14)
        seal = mat("100F14", 0.5)
        orange = mat("FF5008", 0.29, 0.17, 0.23, glow=0.12)
        red = mat("F35325", 0.23, 0.13, glow=0.17)
        b.bump(bone, 97, 0.16, 2, distance=0.003)
        rr(1.896, 1.908, 0.327, -0.167, 0.17, warm, 0.064)
        rr(1.905, 1.924, 0.33, -0.066, 0.077, seal, 0.029)
        rr(1.962, 1.97, 0.341, -0.024, 0.28, bone, 0.095)
        rr(1.678, 1.338, 0.265, 0.232, 0.053, warm, 0.025, 0, 0.165)
        rr(1.645, 1.311, 0.254, 0.258, 0.047, seal, 0.019, 0, 0.165)
        rr(1.568, 1.239, 0.226, 0.258, 0.161, cream, 0.077, 0, 0.168)
        ink = mat(["DB2444", "292834", "EF570E", "006ABD", "008265", "313537"][self.idx], 0.35, 0.17, 0.22)
        self.mark(self.fit(0.909 if not self.small else 1.019), 0.418, 0.025, 0.005, ink, cream, 0, 0.165)
        if not self.small:
            for i in range(9):
                x = -0.765 + i * 0.077
                rr(0.037, 0.184, 0.018, 0.254, 0.008, warm, 0.004, x, -0.66, N=5)
                rr(0.027, 0.167, 0.013, 0.26, 0.004, charcoal, 0.002, x, -0.665, N=5)
            disk(0.042, 0.254, 0.014, warm, 0.005, 0.042, -0.66)
            disk(0.03, 0.264, 0.015, mat("FF8D38", 0.18, glow=0.85), 0.007, 0.042, -0.66)
        rr(0.594, 0.212, 0.106, 0.251, 0.023, warm, 0.011, 0.504, -0.664)
        rr(0.563, 0.188, 0.094, 0.267, 0.018, seal, 0.008, 0.504, -0.664)
        rr(0.317, 0.16, 0.08, 0.28, 0.088, orange, 0.035, 0.614, -0.664)
        if not self.small:
            for j in range(4):
                rr(0.012, 0.097, 0.005, 0.368, 0.007, red, 0.003, 0.55 + j * 0.043, -0.66, N=3)
        else:
            rr(0.71, 0.086, 0.04, 0.252, 0.024, charcoal, 0.009, -0.435, -0.665)
        self.stage(14, 11, -2.5) if not self.small else self.stage(7, 4)

    def nixie(self):
        # A glow discharge tube on a two-step nickel socket.
        hot = ["FE2048", "AD54FF", "FF7D0E", "059BFF", "00E999", "FE5920"][self.idx]
        core = ["FF6D63", "E799FF", "FFAA45", "62D7FF", "41FFB8", "FF8C40"][self.idx]
        rim = mat("353338", 0.32, 0.68)
        coal = mat("0E0C11", 0.5)
        backing = mat("24181C", 0.42, 0.51)
        copper = mat("BC7548", 0.22, 0.81)
        nickel = mat("AD9E89", 0.24, 0.86)
        wire = mat("90705E", 0.42, 0.88)
        glass = partial_glass("FCF6EE", 0.36, 0.1)

        # Continuous glass dome. Flatten the rear to give the tube a broad face.
        def vessel(radius, m, offset):
            waves = [(-0.659, 0.928), (-0.565, 0.998), (0.343, 1)]
            for k in range(1, 37):
                a = pi * 0.5 * k / 37
                waves.append((0.343 + 0.66 * sin(a) ** 0.72, cos(a) ** 0.72))
            sections = [
                [(x, y + offset, -z * 0.62) for x, z in b.arc(0, 0, radius * q, 0, 360, 144)[:-1]]
                for y, q in waves
            ]
            obj = b.loft("Vacuum bulb", sections)
            for p in obj.data.polygons:
                p.use_smooth = True
            return finish(obj, m)

        vessel(0.821, glass, 0)
        # Two wire bus bars and a recessed perforated anode.
        rr(1.48, 1.52, 0.47, -0.172, 0.119, coal, 0.041, 0, 0.115)
        rr(1.325, 1.463, 0.406, -0.095, 0.06, backing, 0.03, 0, 0.114)
        if not self.small:
            grid = []
            for j in range(-9, 10):
                for i in range(-8, 9):
                    x = (i + 0.5 * (j % 2)) * 0.084
                    y = j * 0.072
                    if (
                        abs(x) > 0.568
                        or abs(y) > 0.623
                        or (abs(x) > 0.29 and abs(y) > 0.37 and hypot(abs(x) - 0.29, abs(y) - 0.37) > 0.24)
                    ):
                        continue
                    grid.append([(a, c + 0.102, -0.024) for a, c in b.arc(x, y, 0.0485, 30, 390, 6)])
            linework(grid, 0.0045, wire)
            for i in range(-2, 3):
                thread(
                    [(i * 0.11, -0.632, 0.086), (i * 0.11, -0.42, 0.086), (i * 0.077, -0.333, 0.06)],
                    0.014,
                    copper,
                    False,
                )
            for x in (-0.624, 0.624):
                thread([(x, -0.684, 0.072), (x, 0.602, 0.072)], 0.017, nickel, False)
                for y in [-0.443, 0.497]:
                    rr(0.092, 0.065, 0.016, 0.026, 0.084, copper, 0.014, x, y, N=4)
                    disk(0.021, 0.11, 0.015, rim, 0.006, x, y)
            for x in (-0.29, 0.29):
                disk(0.024, 0.012, 0.075, copper, 0.008, x, 0.716)
            thread([(-0.309, 0.716, 0.036), (0, 0.793, 0.036), (0.309, 0.716, 0.036)], 0.016, copper, False)
        power = mat(hot, 0.29, 0, 0.23, glow=3.0)
        white = mat(core, 0.22, 0.07, 0.14, glow=2.8)
        width = self.fit(0.979 if not self.small else 1.095)
        if self.small:
            self.mark(width, 0.066, 0.044, 0.008, white, coal, 0, 0.118)
        else:
            # Keep a bright wire around the dimmer colored glass fill.
            colored = mat(hot, 0.25, 0.12, 0.17, glow=0.48)
            self.mark(width, 0.066, 0.048, 0.009, colored, coal, 0, 0.118)
            paths = b.import_svg(self.job["shape"])
            pts = [o.matrix_world @ V(c) for o in paths for c in o.bound_box]
            a = V((min(p.x for p in pts), min(p.y for p in pts), 0))
            c = V((max(p.x for p in pts), max(p.y for p in pts), 0))
            s = width / max(c.x - a.x, c.y - a.y)
            for obj in paths:
                obj.location = (obj.location - (a + c) * 0.5) * s + V((0, 0.118, 0.123))
                obj.scale = obj.scale * s
                data = obj.data
                data.dimensions = "3D"
                data.bevel_depth = (0.012 if self.name == "Docker" else 0.016) / obj.scale.x
                data.bevel_resolution = 4
                data.resolution_u = 18
                data.materials.clear()
                data.materials.append(mat(core, 0.23, glow=6))

        # Rolled base, gasket and plug contacts.
        def band(y, w, h, m):
            o = rr(w, w * 0.66, 0.319, -h / 2, h, m, min(0.025, h * 0.32))
            o.rotation_euler.x = pi / 2
            o.location = (0, y, 0)

        band(-0.617, 1.573, 0.146, rim)
        band(-0.617, 1.656, 0.055, nickel)
        band(-0.741, 1.537, 0.18, nickel)
        band(-0.849, 1.569, 0.077, copper)
        band(-0.921, 1.492, 0.112, coal)
        if not self.small:
            for i in range(-1, 2):
                band(-0.74 + i * 0.036, 1.546, 0.012, rim)
        for i in range(-2, 3):
            rr(0.097, 0.205, 0.048, -0.055, 0.111, nickel, 0.04, i * 0.259, -0.985, N=6)
        rr(0.174, 0.089, 0.044, 0.507, 0.036, rim, 0.016, 0, -0.726)
        rr(0.107, 0.033, 0.016, 0.54, 0.009, power, 0.004, 0, -0.726)
        softbox((-4.64, 0.7, 1.35), 108, 1.04, 4.7, "FFF6DA")
        softbox((3.72, 0.5, 1.02), 66, 0.48, 5, "CAD6FF")
        self.stage(5, -6, 0)
        scene.cycles.samples = 32 if self.small else 108
        scene.world.node_tree.nodes.get("Background").inputs[1].default_value = 0.21
        for o in scene.objects:
            if o.type == "LIGHT":
                o.data.energy *= 0.64

    def silicon(self):
        # Gold castellations and orange wire bonds fan out from a raised die.
        metal = mat("D69242", 0.24, 0.85)
        gold = mat("FFCF78", 0.22, 0.87, 0.28)
        dark = mat("101521", 0.35, 0.41)
        shell = mat("2F3946", 0.37, 0.7)
        sub = pigment(
            mat(self.main, 0.25, 0.67, 0.23),
            [self.deep, self.deep, self.main, self.deep],
            (0.52, 0.48, 0),
            0.61,
            0.043,
        )
        silicon = pigment(
            mat(self.main, 0.19, 0.51, 0.31),
            [self.deep, self.main, self.deep, self.main],
            (0.17, 0.83, 0),
            0.45,
            0.115,
        )
        white = mat("F7F9FF", 0.23, 0.16, 0.3, glow=0.22)
        rr(1.865, 1.865, 0.153, -0.14, 0.179, dark, 0.061)
        rr(1.877, 1.877, 0.146, -0.01, 0.094, shell, 0.036)
        rr(1.817, 1.817, 0.126, 0.044, 0.07, sub, 0.027)
        border(1.758, 0.089, 0.113, 0.008, gold)
        count = 7 if self.small else 12
        posts = []
        traces = []
        for side in range(4):
            a = side * pi / 2

            def rot(x, y, z):
                return (x * cos(a) - y * sin(a), x * sin(a) + y * cos(a), z)

            for i in range(count):
                u = (i - (count - 1) / 2) * (1.55 / count)
                width = 0.061 if self.small else 0.038
                for y, dy, z, t in [(0.978, 0.104, -0.102, 0.074), (0.94, 0.025, -0.054, 0.129)]:
                    posts.append(
                        [
                            [
                                rot(u + dx, y + v, h)
                                for dx, v in [(-width, -dy), (width, -dy), (width, dy), (-width, dy)]
                            ]
                            for h in [z, z + t]
                        ]
                    )
                x = u * 0.78
                v = 0.778 - (i % 3) * 0.035
                traces.append(
                    [rot(u, 0.879, 0.123), rot(u, 0.816, 0.123), rot(x, v, 0.123), rot(x, 0.563, 0.152)]
                )
            if not self.small:
                for i in range(4):
                    x = 0.716
                    y = -0.341 + i * 0.225
                    X, Y, Z = rot(x, y, 0.122)
                    rr(0.114, 0.077, 0.016, Z, 0.061, metal, 0.013, X, Y, side * 90, N=4)
                    rr(0.071, 0.077, 0.013, Z + 0.015, 0.055, dark, 0.012, X, Y, side * 90, N=4)
        batched("Edge contacts", posts, gold)
        linework(traces, 0.009 if not self.small else 0.017, gold)
        for x in [-0.737, 0.737]:
            for y in [-0.737, 0.737]:
                disk(0.062, 0.113, 0.017, metal, 0.007, x, y)
                disk(0.04, 0.13, 0.009, dark, 0.004, x, y)
                disk(0.024, 0.138, 0.007, gold, 0.002, x, y)
        side = 1.36 if self.small else 1.216
        rr(side + 0.065, side + 0.065, 0.107, 0.116, 0.149, dark, 0.037)
        rr(side, side, 0.083, 0.231, 0.068, gold, 0.026)
        rr(side - 0.043, side - 0.043, 0.071, 0.277, 0.072, silicon, 0.024)
        border(side - 0.132, 0.045, 0.348, 0.005, metal)
        self.mark(self.fit(0.902 if not self.small else 1.047), 0.35, 0.07, 0.01, white, dark)
        self.stage(22, 18, -9) if not self.small else self.stage(8, 7, -4)


    def summit(self):
        # Miniature layered landscape inside a bronze architectural arch.
        palettes = [
            ("311348", "9F245F", "FF6347", "FFC572"),
            ("151035", "482385", "AD63E6", "FF9890"),
            ("531033", "B23525", "FF882E", "FFE285"),
            ("061044", "164A9D", "03AED0", "88ECFF"),
            ("021935", "075465", "03B781", "F6F993"),
            ("111D40", "215184", "CF7388", "FFCC79"),
        ]
        night, mid, sunset, horizon = palettes[self.idx]
        brass = goldtone()
        ivory = mat("FFF8DA", 0.43, 0.18, 0.16, glow=0.37)
        dark = mat("091329", 0.45, 0.26)
        rim = mat("374054", 0.26, 0.68)
        glint = mat("FFDC90", 0.29, 0.49, glow=0.15)
        arch = (
            b.arc(0.642, -0.725, 0.195, -90, 0, 12)
            + b.arc(0, 0.177, 0.837, 0, 180, 72)
            + b.arc(-0.642, -0.725, 0.195, 180, 270, 12)
        )
        stamp(arch, 1, -0.11, 0.181, 0.065, rim)
        stamp(arch, 0.969, 0.025, 0.113, 0.043, brass)
        stamp(arch, 0.924, 0.073, 0.105, 0.034, dark)
        sky = pigment(
            mat(mid, 0.55, 0, 0.03),
            (
                [night, mid, horizon, mid, night, night]
                if self.small
                else [night, mid, horizon, sunset, mid, night]
            ),
            (0, 1, 0),
            0.09,
            0.12,
        )
        stamp(arch, 0.895, 0.164, 0.021, 0.006, sky)
        thread([(x * 0.897, y * 0.897, 0.186) for x, y in arch], 0.009, glint)
        rng = random.Random(274 + self.idx)

        def sheet(line, z, m):
            outline = [(-0.748, -0.643)] + line + [(0.748, -0.643)]
            outline += b.arc(0.571, -0.643, 0.177, 0, -90, 10)[1:]
            outline += b.arc(-0.571, -0.643, 0.177, -90, -180, 10)[:-1]
            contour(outline, z, 0.023, m, 0.002)

        if not self.small:
            for i in range(13):
                x = rng.uniform(-0.645, 0.645)
                y = rng.uniform(0.194, 0.80)
                if hypot(x, y - 0.137) < 0.70 and hypot(x, y - 0.342) > 0.44:
                    disk(rng.uniform(0.004, 0.012), 0.187, 0.007, ivory, 0.001, x, y)
        # The moon is the project mark.
        self.mark(
            self.fit(0.807 if not self.small else 0.823), 0.193, 0.064, 0.008, ivory, mat(mid), 0, 0.354
        )
        distant = mat(mid, 0.7, 0, 0)
        sheet(
            [
                (-0.748, -0.178),
                (-0.60, -0.036),
                (-0.39, -0.215),
                (-0.241, -0.102),
                (-0.07, -0.256),
                (0.22, -0.134),
                (0.314, -0.18),
                (0.54, 0.034),
                (0.748, -0.163),
            ],
            0.206,
            distant,
        )
        rock = mat("24355B", 0.62, 0, 0)
        shade = mat("0F1E3D", 0.62, 0, 0)
        snow = mat("FDF3DE", 0.5, 0, 0.08, glow=0.13)
        peaks = [
            (-0.748, -0.134),
            (-0.53, 0.036),
            (-0.242, -0.278),
            (-0.12, -0.175),
            (0.055, -0.315),
            (0.428, -0.03),
            (0.512, -0.131),
            (0.657, -0.022),
            (0.748, -0.105),
        ]
        sheet(peaks, 0.236, rock)
        contour([(-0.53, 0.036), (-0.242, -0.278), (0.01, -0.463), (-0.438, -0.425)], 0.26, 0.012, shade, 0)
        contour([(0.428, -0.03), (0.512, -0.131), (0.701, -0.387), (0.478, -0.462)], 0.26, 0.012, shade, 0)
        if not self.small:
            contour(
                [
                    (-0.655, -0.06),
                    (-0.53, 0.036),
                    (-0.371, -0.132),
                    (-0.49, -0.072),
                    (-0.515, -0.09),
                    (-0.548, -0.029),
                ],
                0.273,
                0.004,
                snow,
                0,
            )
            contour(
                [
                    (0.246, -0.167),
                    (0.428, -0.03),
                    (0.504, -0.121),
                    (0.431, -0.09),
                    (0.397, -0.13),
                    (0.377, -0.112),
                ],
                0.273,
                0.004,
                snow,
                0,
            )
        water = pigment(mat(sunset, 0.35, 0.32), [mid, sunset, horizon], (0, 1, 0), 0.16, 0.22)
        sheet([(-0.748, -0.395), (0.748, -0.395)], 0.28, water)
        for sign in (-1, 1):
            tree = mat("12334B", 0.63, 0, 0.03)
            shore = [
                (-0.748, -0.202),
                (-0.57, -0.258),
                (-0.412, -0.362),
                (-0.214, -0.421),
                (-0.114, -0.486),
                (-0.39, -0.599),
                (-0.54, -0.635),
            ]
            if sign > 0:
                shore = [
                    (-0.748, -0.234),
                    (-0.422, -0.305),
                    (-0.198, -0.42),
                    (-0.188, -0.451),
                    (-0.342, -0.543),
                    (-0.583, -0.62),
                ]
            contour([(x * sign, y) for x, y in shore] + [(-0.748 * sign, -0.661)], 0.31, 0.016, tree, 0)
            if not self.small:
                for j in range(7):
                    x = (0.308 + j * 0.060) * sign
                    y = -0.462 + 0.021 * j
                    h = rng.uniform(0.095, 0.185) + 0.017 * j
                    shape = [
                        (0, h),
                        (-0.17 * h, 0.53 * h),
                        (-0.077 * h, 0.53 * h),
                        (-0.23 * h, 0.26 * h),
                        (-0.12 * h, 0.26 * h),
                        (-0.27 * h, 0),
                        (0.27 * h, 0),
                        (0.12 * h, 0.26 * h),
                        (0.23 * h, 0.26 * h),
                        (0.077 * h, 0.53 * h),
                        (0.17 * h, 0.53 * h),
                    ]
                    contour([(u + x, v + y) for u, v in shape], 0.33, 0.012, dark, 0)
        sheet(
            [
                (-0.748, -0.551),
                (-0.63, -0.52),
                (-0.34, -0.688),
                (-0.15, -0.739),
                (0.127, -0.718),
                (0.421, -0.582),
                (0.748, -0.463),
            ],
            0.36,
            dark,
        )
        if not self.small:
            for i in range(5):
                rr(
                    0.155 - 0.014 * i,
                    0.013,
                    0.005,
                    0.306,
                    0.005,
                    ivory,
                    0.002,
                    0.033 * sin(i * 5),
                    -0.418 - i * 0.051,
                    N=4,
                )
        self.stage(3, -2)

    def forge(self):
        # Chamfered enamel-on-steel industrial case with corner fasteners and hazard bars.
        color = ["CC2333", "6644BC", "FD8A04", "0763CB", "04946A", "E8B624"][self.idx]
        black = mat("141619", 0.5, 0.51)
        low = mat("090B0E", 0.42, 0.34)
        steel = mat("BAC4C8", 0.22, 0.91)
        iron = mat("494E58", 0.31, 0.84, 0.21)
        brush = mat("838B90", 0.34, 0.85)
        b.bump(brush, 120, 0.2, 2, stretch=(1, 3, 1), distance=0.003)
        warn = mat("FFB416", 0.26, 0.25, 0.28, glow=0.22)
        led = mat("FF4505", 0.19, 0.15, 0.25, glow=1.6)
        paint = mat(color, 0.37, 0.31, 0.23)
        b.bump(paint, 95, 0.22, 2, distance=0.003)
        enamel = mat("FFF8E3", 0.37, 0.14, 0.15, glow=0.15)
        pts = [
            (0.567, 1),
            (-0.567, 1),
            (-1, 0.567),
            (-1, -0.567),
            (-0.567, -1),
            (0.567, -1),
            (1, -0.567),
            (1, 0.567),
        ]
        stamp(pts, 1, -0.125, 0.22, 0.059, iron)
        stamp(pts, 0.997, 0.033, 0.102, 0.049, brush)
        stamp(pts, 0.961, 0.118, 0.074, 0.036, black)
        stamp(pts, 0.94, 0.158, 0.083, 0.038, paint)
        stamp(pts, 0.762, 0.19, 0.09, 0.031, low)
        stamp(pts, 0.721, 0.25, 0.078, 0.032, iron)
        stamp(pts, 0.682, 0.268, 0.096, 0.043, black)
        if not self.small:
            thread([(x * 0.655, y * 0.655, 0.36) for x, y in pts], 0.004, steel)
            for i in range(-9, 10):
                w = 1.268 - max(0, abs(i) - 5) * 0.136
                rr(w, 0.013, 0.005, 0.36, 0.006, low, 0.002, 0, 0.066 * i, N=3)
        for x in (-1, 1):
            for y in (-1, 1):
                X = x * 0.626
                Y = y * 0.626
                disk(0.085, 0.236, 0.018, black, 0.006, X, Y)
                disk(0.061, 0.25, 0.025, steel, 0.011, X, Y)
                if not self.small:
                    contour(b.arc(X, Y, 0.035, 0, 360, 6)[:-1], 0.274, 0.003, low, 0)
            rr(0.132, 0.853, 0.032, 0.232, 0.021, black, 0.01, x * 0.849, 0, N=4)
            for i in range(3 if self.small else 6):
                Y = (i - 1) * 0.237 if self.small else (i - 2.5) * 0.134
                rr(0.093, 0.066, 0.013, 0.252, 0.012, warn if i == 0 else iron, 0.005, x * 0.849, Y, N=5)
        for sign in (-1, 1):
            rr(1.055, 0.141, 0.032, 0.226, 0.03, low, 0.011, 0, 0.85 * sign, N=4)
            for i in range(-3, 4):
                x = 0.134 * i
                contour(
                    [
                        (x - 0.062, 0.795 * sign),
                        (x + 0.017, 0.795 * sign),
                        (x + 0.071, 0.906 * sign),
                        (x - 0.008, 0.906 * sign),
                    ],
                    0.257,
                    0.008,
                    warn if sign < 0 else brush,
                    0.002,
                )
        if not self.small:
            for i in range(3):
                rr(0.118, 0.035, 0.01, 0.364, 0.009, led, 0.004, (i - 1) * 0.143, -0.582, N=3)
        self.mark(self.fit(0.945 if not self.small else 1.034), 0.367, 0.067, 0.012, enamel, low)
        self.stage(15, -13, 1) if not self.small else self.stage(7, -4)


    def tide(self):
        # A circular seascape. Cut waves from stacked, solid sheets using cubic crests.
        gold = goldtone()
        dark = mat("0C2133", 0.35, 0.49)
        foam = mat("FFF5DB", 0.40, 0.01, 0.1, glow=0.21)
        a, c, d = [
            "B42F3E CC294B 571537",
            "E578A4 9836B3 351467",
            "F77A26 DA3C08 710731",
            "14ACD6 075BC7 0D1962",
            "01B79A 006E83 002F50",
            "3D90AC 384777 101338",
        ][self.idx].split()
        sky = pigment(
            mat(c, 0.4, 0.08, 0.07),
            (["FFCE72", "FFF3B5", c, d, d] if self.small else ["FFCE72", "FFF3B5", a, c, d]),
            (0.03, 0.97, 0),
            0.025,
            0.14,
        )
        disk(0.998, -0.144, 0.234, dark, 0.077)
        disk(0.968, 0.02, 0.093, gold, 0.04)
        disk(0.935, 0.079, 0.084, sky, 0.035)
        ring(0.937, 0.142, 0.014, gold)
        self.mark(
            self.fit(0.94 if self.small else 0.88) * (0.91 if self.idx == 2 else 1),
            0.166,
            0.072,
            0.013,
            foam,
            mat(d),
            0,
            0.335,
        )
        ink = mat("08203C", 0.42, 0.09)
        cerulean = mat("166390", 0.38, 0.13)
        aqua = mat("43C6BE", 0.39, 0.14)
        sea = mat("0B3B63", 0.41, 0.03)
        surf = mat("8CE4DF", 0.44, 0.025)

        def wave(line, z, m, r=0.915):
            lft, rgt = line[0][1], line[-1][1]
            l, right = degrees(asin(lft / r)), degrees(asin(rgt / r))
            x0 = -sqrt(r * r - lft * lft)
            x1 = sqrt(r * r - rgt * rgt)
            path = [(x0 + (x + (-line[0][0])) * (x1 - x0) / (line[-1][0] - line[0][0]), y) for x, y in line]
            path += b.arc(0, 0, r, right, -180 - l, 80)[1:-1]
            extrusion(path, z, 0.014, m)

        wave(
            curvepath(
                (-0.79, -0.205),
                (-0.624, -0.144),
                (-0.515, 0.03),
                (-0.314, -0.14),
                (0.176, -0.514),
                (0.48, -0.154),
                (0.835, 0.039),
            ),
            0.178,
            surf,
        )
        wave(
            curvepath(
                (-0.78, -0.235),
                (-0.373, -0.263),
                (-0.22, -0.464),
                (0.13, -0.29),
                (0.573, -0.122),
                (0.489, 0.146),
                (0.77, 0.125),
            ),
            0.208,
            cerulean,
        )
        wave(
            curvepath(
                (-0.776, -0.336),
                (-0.39, -0.505),
                (0.12, -0.574),
                (0.436, -0.311),
                (0.635, -0.134),
                (0.663, 0.058),
                (0.837, 0.04),
            ),
            0.227,
            foam,
        )
        wave(
            curvepath(
                (-0.78, -0.37),
                (-0.11, -0.552),
                (0.26, -0.525),
                (0.49, -0.315),
                (0.707, -0.083),
                (0.664, 0.011),
                (0.84, -0.018),
            ),
            0.251,
            sea,
        )
        # A curling breaker, its foam suspended above the lower wave.
        wave(
            curvepath(
                (-0.802, 0.076),
                (-0.666, 0.202),
                (-0.437, 0.072),
                (-0.419, -0.144),
                (-0.46, -0.105),
                (-0.565, -0.116),
                (-0.55, -0.226),
                (-0.49, -0.586),
                (0.44, -0.747),
                (0.815, -0.213),
            ),
            0.265,
            foam,
        )
        wave(
            curvepath(
                (-0.84, -0.046),
                (-0.651, 0.131),
                (-0.524, 0.04),
                (-0.463, -0.063),
                (-0.587, -0.011),
                (-0.683, -0.186),
                (-0.536, -0.322),
                (-0.24, -0.686),
                (0.395, -0.75),
                (0.805, -0.26),
            ),
            0.285,
            aqua,
        )
        wave(
            curvepath(
                (-0.861, -0.141),
                (-0.772, 0.006),
                (-0.692, -0.031),
                (-0.637, -0.021),
                (-0.747, -0.152),
                (-0.624, -0.313),
                (-0.538, -0.39),
                (-0.226, -0.68),
                (0.359, -0.77),
                (0.793, -0.362),
            ),
            0.305,
            sea,
        )
        wave(
            curvepath(
                (-0.804, -0.34),
                (-0.649, -0.287),
                (-0.546, -0.754),
                (-0.065, -0.688),
                (0.212, -0.619),
                (0.486, -0.459),
                (0.698, -0.506),
            ),
            0.334,
            foam,
        )
        wave(
            curvepath(
                (-0.78, -0.418),
                (-0.617, -0.374),
                (-0.416, -0.781),
                (-0.115, -0.724),
                (0.235, -0.701),
                (0.513, -0.458),
                (0.678, -0.565),
            ),
            0.351,
            ink,
        )
        if not self.small:
            for x, y, r in [
                (-0.754, 0.209, 0.029),
                (-0.673, 0.268, 0.018),
                (-0.396, -0.085, 0.019),
                (-0.347, -0.135, 0.011),
                (0.654, 0.176, 0.022),
                (0.735, 0.242, 0.017),
                (0.572, 0.099, 0.013),
            ]:
                disk(r, 0.27, 0.018, foam, 0.007, x, y)
            sweep(
                curvepath((-0.739, -0.161), (-0.693, -0.275), (-0.526, -0.519), (-0.361, -0.553)),
                0.324,
                0.009,
                surf,
            )
            sweep(
                curvepath((-0.308, -0.802), (0.083, -0.936), (0.394, -0.557), (0.598, -0.628)),
                0.37,
                0.009,
                cerulean,
            )
            sweep(
                curvepath((0.405, -0.449), (0.649, -0.35), (0.686, -0.179), (0.818, -0.127)),
                0.274,
                0.009,
                aqua,
            )
        self.stage(4, 0)

    def apex(self):
        # A machined alloy rim, ventilated brake and individual rubber tread blocks.
        steel, tin, dark, charcoal = metalset()
        rubber = mat("1E1F22", 0.52, 0.045, 0.02)
        b.bump(rubber, 127, 0.23, 1, distance=0.003)
        silver = mat("DBDDE0", 0.26, 0.83, 0.26)
        oxide = mat("68696D", 0.39, 0.68)
        graphite = mat("13161B", 0.28, 0.6)
        red = mat("EF2715", 0.25, 0.25, 0.3)
        ivory = mat("F7FFF7", 0.3, 0.14, 0.12, glow=0.22)
        accent = mat(["CB122F", "7342D4", "ED6205", "025ED3", "008664", "364A66"][self.idx], 0.23, 0.36, 0.33)
        disk(0.98, -0.25, 0.475, rubber, 0.136)
        if not self.small:
            for i in range(3):
                localring(0, 0, 0.794 + i * 0.037, 0.222, 0.006, dark)
            for a in [-36, 143]:
                localring(0, 0, 0.838, 0.224, 0.017, accent, a, a + 66)
            parts = []
            for i in range(66):
                a = tau * i / 66
                for z0, z1, offset in [
                    (-0.185, -0.069, -0.038),
                    (-0.052, 0.052, 0.025),
                    (0.069, 0.178, 0.043),
                ]:
                    rings = []
                    for r in (0.956, 0.996):
                        ringpts = []
                        for z, t in [(z0, -0.036), (z0, 0.036), (z1, 0.036 + offset), (z1, -0.036 + offset)]:
                            rad = r - 0.026 * (abs(z) > 0.17)
                            ringpts.append((rad * cos(a + t), rad * sin(a + t), z))
                        rings.append(ringpts)
                    parts.append(rings)
            batched("Treads", parts, rubber)
        disk(0.782, 0.212, 0.04, steel, 0.016)
        disk(0.745, 0.234, 0.031, graphite, 0.008)
        disk(0.697, 0.249, 0.029, dark, 0.009)
        disk(0.657, 0.256, 0.034, oxide, 0.013)
        if not self.small:
            for r in (0.56, 0.62):
                wheelribs(0, 0, r - 0.013, r + 0.013, 0.289, 0.006, 30, dark, 0.15)
            localring(0, 0, 0.729, 0.263, 0.007, silver)
            localring(0, 0, 0.69, 0.279, 0.008, charcoal)
        rr(0.177, 0.517, 0.077, 0.288, 0.062, red, 0.026, 0.555, 0.025, -6)
        if not self.small:
            for j in range(3):
                rr(0.106, 0.019, 0.008, 0.348, 0.009, dark, 0.004, 0.575, 0.06 * j - 0.04, -6, N=3)
        for i in range(5):
            a = tau * i / 5 + pi / 2

            def spoke(coords):
                return [(x * cos(a) - y * sin(a), x * sin(a) + y * cos(a)) for x, y in coords]

            contour(
                spoke(
                    [
                        (0.361, -0.122),
                        (0.728, -0.202),
                        (0.739, -0.075),
                        (0.481, 0),
                        (0.739, 0.075),
                        (0.728, 0.202),
                        (0.361, 0.122),
                    ]
                ),
                0.324,
                0.08,
                tin,
                0.019,
            )
            for sign in (-1, 1):
                contour(
                    spoke(
                        [
                            (0.409, 0.019 * sign),
                            (0.727, 0.094 * sign),
                            (0.719, 0.158 * sign),
                            (0.415, 0.091 * sign),
                        ]
                    ),
                    0.385,
                    0.045,
                    silver,
                    0.009,
                )
        localring(0, 0, 0.742, 0.387, 0.028, silver)
        localring(0, 0, 0.713, 0.359, 0.015, graphite)
        r = 0.464 if not self.small else 0.565
        disk(r + 0.037, 0.345, 0.115, graphite, 0.026)
        disk(r + 0.006, 0.435, 0.048, silver, 0.018)
        disk(r - 0.021, 0.46, 0.046, accent, 0.022)
        if not self.small:
            for i in range(5):
                a = tau * i / 5 + pi / 2
                x, y = 0.513 * cos(a), 0.513 * sin(a)
                disk(0.038, 0.414, 0.032, graphite, 0.009, x, y)
                contour(b.arc(x, y, 0.026, 0, 360, 6)[:-1], 0.443, 0.019, steel, 0.005)
        self.mark(
            self.fit(0.692 if not self.small else 0.874)
            * (0.889 if self.name in ("Music", "Games") else 0.95),
            0.507,
            0.04,
            0.007,
            ivory,
            dark,
        )
        self.stage(15, 18, -1) if not self.small else self.stage(5, 6)


MODELS = {
    "calibre": Studio.calibre,
    "iris": Studio.iris,
    "forma": Studio.forma,
    "nixie": Studio.nixie,
    "silicon": Studio.silicon,
    "summit": Studio.summit,
    "forge": Studio.forge,
    "tide": Studio.tide,
    "apex": Studio.apex,
}


def render(job):
    b.clear()
    # The importer creates a collection per SVG. Avoid retaining these in a long batch.
    for collection in list(bpy.data.collections):
        if not collection.objects:
            bpy.data.collections.remove(collection)
    scene.cycles.samples = job["samples"]
    scene.render.resolution_x = scene.render.resolution_y = job["size"]
    MODELS[job["style"]](Studio(job))
    scene.render.filepath = job["out"]
    bpy.ops.render.render(write_still=True)


def main():
    jobs = Path(sys.argv[sys.argv.index("--") + 1])
    configure()
    for job in json.loads(jobs.read_text(encoding="utf-8")):
        try:
            render(job)
            print("DONE", job["out"], flush=True)
        except Exception:
            print("FAILED", job["out"], traceback.format_exc()[-600:].replace("\n", " | "), flush=True)


if __name__ == "__main__":
    main()
