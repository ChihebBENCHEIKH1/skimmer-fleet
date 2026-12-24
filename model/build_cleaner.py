"""Floating water cleaner - concept model for Blender.

In Blender: Scripting tab > Open > this file > choose MODE > Run Script.
It clears the current scene first, so run it in a new file.
Command line: blender -b -P build_cleaner.py -- hero --render out.png
Scale: 1 Blender unit = 10 cm. The water surface is at z = 0.
"""
import math
import os
import sys

import bpy
from mathutils import Vector

MODE = "hero"  # "hero", "cutaway", "exploded" or "animation"

# ---- Sizes: change these and run again (1 unit = 10 cm) ----
# design/budget.py reads these too, and checks power, weight and floating.
BIN_RADIUS = 1.7
BIN_TOP = 1.5         # the bin starts 15 cm down, leaving the rim room to move
BIN_DEPTH = 5.2
WALL = 0.1
RIM_DEPTH = 0.1       # pump on: the lip sits 10 mm under the surface
RIM_BOTTOM = 2.6
RIM_FLOAT_BOTTOM = 0.05
RIM_FLOAT_TOP = 0.3   # the rim needs floats that stand out of the water, or it has no height to settle at
RIM_FLOAT_SPAN = 60   # degrees around the rim. Water and trash flow in between the three floats
FLOAT_DISTANCE = 4.2
FLOAT_RADIUS = 1.02
PANEL_WIDTH = 3.4     # one solar panel per float
PANEL_LENGTH = 2.2
GUARD_RADIUS = 2.4
GUARD_POSTS = 12
MOTOR_DISTANCE = 4.4  # one motor under each battery float
MOTOR_DEPTH = 1.62
MOTOR_RING = 0.42     # keeps weed, fish and fingers away from the propeller
LAKE_DEPTH = 30       # 3 m, where the anchor lies the rest of the time
EYE = (0, 4.75, 4.7)  # the camera on its mast, looking down at the water
EYE_TARGET = (0, -1.2, 0)
EYE_FIELD = 66        # degrees
FRAMES = 120

# How far the exploded view moves each group up or down
APART = {"Guard": 7.6, "Rim": 5.4, "Bag": 3.4, "Floats": 0.2, "Bin": -0.2, "Pump": -1.9}


def material(name, color, rough=0.45, metal=0.0, alpha=1.0, glow=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    node = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    node.inputs["Base Color"].default_value = (*color, 1)
    node.inputs["Roughness"].default_value = rough
    node.inputs["Metallic"].default_value = metal
    node.inputs["Alpha"].default_value = alpha
    node.inputs["Emission Color"].default_value = (*color, 1)
    node.inputs["Emission Strength"].default_value = glow
    return mat


def add(name, data, mat, parent=None):
    obj = bpy.data.objects.new(name, data)
    bpy.context.scene.collection.objects.link(obj)
    if mat:
        data.materials.append(mat)
    obj.parent = parent
    return obj


def lathe(name, profile, mat, sweep=360, start=0, segments=96, parent=None):
    """Spin a closed (radius, z) outline around the vertical axis."""
    full = sweep >= 360
    count = segments if full else segments + 1
    verts, faces, n = [], [], len(profile)
    for i in range(count):
        a = math.radians(start + sweep * i / segments)
        verts += [(r * math.cos(a), r * math.sin(a), z) for r, z in profile]
    for i in range(segments):
        j = (i + 1) % count
        for k in range(n):
            m = (k + 1) % n
            faces.append((i * n + k, j * n + k, j * n + m, i * n + m))
    if not full:
        faces += [tuple(range(n)), tuple(range((count - 1) * n, count * n))[::-1]]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    mesh.validate()
    mesh.shade_smooth()
    mesh.set_sharp_from_angle(angle=math.radians(35))
    return add(name, mesh, mat, parent)


def tube(name, points, radius, mat, parent=None, closed=False):
    curve = bpy.data.curves.new(name, "CURVE")
    curve.dimensions = "3D"
    curve.bevel_depth = radius
    curve.bevel_resolution = 6
    curve.use_fill_caps = True
    spline = curve.splines.new("POLY" if closed else "BEZIER")
    if closed:
        spline.points.add(len(points) - 1)
        for p, co in zip(spline.points, points):
            p.co = (*co, 1)
        spline.use_cyclic_u = True
    else:
        spline.bezier_points.add(len(points) - 1)
        for p, co in zip(spline.bezier_points, points):
            p.co = co
            p.handle_left_type = p.handle_right_type = "AUTO"
    return add(name, curve, mat, parent)


def box(name, size, loc, mat, rot=(0, 0, 0), parent=None):
    x, y, z = (s / 2 for s in size)
    verts = [(i, j, k) for i in (-x, x) for j in (-y, y) for k in (-z, z)]
    faces = [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)]
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(verts, [], faces)
    obj = add(name, mesh, mat, parent)
    obj.location, obj.rotation_euler = loc, rot
    bevel = obj.modifiers.new("Bevel", "BEVEL")
    bevel.width, bevel.segments = min(size) * 0.18, 3
    return obj


def polar(r, degrees, z=0.0):
    a = math.radians(degrees)
    return (r * math.cos(a), r * math.sin(a), z)


def group(name, z=0.0):
    obj = add(name, None, None)
    obj.location.z = z
    return obj


def solar_material():
    """Dark cells separated by thin silver lines."""
    mat = material("Solar cells", (0.01, 0.03, 0.12), 0.15)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    shader = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
    coord, cells = nodes.new("ShaderNodeTexCoord"), nodes.new("ShaderNodeTexBrick")
    cells.offset = 0
    for name, value in (("Scale", 1), ("Brick Width", 0.55), ("Row Height", 0.52), ("Mortar Size", 0.012)):
        cells.inputs[name].default_value = value
    cells.inputs["Color1"].default_value = cells.inputs["Color2"].default_value = (0.01, 0.03, 0.14, 1)
    cells.inputs["Mortar"].default_value = (0.4, 0.45, 0.5, 1)
    links.new(coord.outputs["Object"], cells.inputs["Vector"])
    links.new(cells.outputs["Color"], shader.inputs["Base Color"])
    return mat


def add_motor(m, angle, parent):
    """A propeller in a ring, under a float. Both motors push along the y axis."""
    x, y, _ = polar(MOTOR_DISTANCE, angle)
    tube("Motor strut", [(x, y, -0.85), (x, y, -MOTOR_DEPTH + 0.1)], 0.07, m["metal"], parent)
    r, half = MOTOR_RING, 0.24
    shapes = [("Motor", [(0.001, -0.5), (0.1, -0.46), (0.16, -0.3), (0.16, 0.2), (0.08, 0.34), (0.001, 0.36)], "dark"),
              ("Motor ring", [(r, -half), (r + 0.05, -half), (r + 0.07, 0), (r + 0.04, half), (r, half)], "accent")]
    for name, outline, look in shapes:
        part = lathe(name, outline, m[look], segments=48, parent=parent)
        part.location, part.rotation_euler = (x, y, -MOTOR_DEPTH), (math.radians(90), 0, 0)
    for i in range(3):
        turn = math.radians(i * 120 + 20)
        middle = (x + math.sin(turn) * 0.24, y - 0.24, -MOTOR_DEPTH + math.cos(turn) * 0.24)
        box("Propeller blade", (0.13, 0.03, 0.3), middle, m["metal"], (0, turn, math.radians(25)), parent)


def add_anchor(m, depth, parent):
    """The winch sits dry in the electronics box. Its rope runs down through the float."""
    x, y, _ = polar(FLOAT_DISTANCE, 90)
    lathe("Rope guide", [(0.05, -1.25), (0.12, -1.25), (0.12, -0.8), (0.05, -0.8)], m["metal"], segments=32, parent=parent).location = (x, y, 0)
    tube("Anchor rope", [(x, y, -1.2), (x, y, -depth + 0.7)], 0.03, m["net"], parent)
    anchor = lathe("Anchor", [(0.001, -0.12), (0.3, -0.08), (0.5, 0.08), (0.53, 0.14), (0.3, 0.02), (0.07, 0), (0.07, 0.7), (0.001, 0.72)],
                   m["dark"], segments=48, parent=parent)
    anchor.location = (x, y, -depth)


def build_device(m, cut, lift):
    """lift = how far to pull parts apart for the exploded view."""
    sweep, start = (230, 335) if cut else (360, 0)
    body = group("Device")
    parts = {k: group(k) for k in ("Rim", "Guard", "Bag", "Bin", "Pump", "Floats")}
    for key, obj in parts.items():
        obj.parent = body
        obj.location.z = lift.get(key, 0)

    r, d, w = BIN_RADIUS, BIN_DEPTH, WALL
    lathe("Bin body", [(0.001, -d), (r, -d), (r, -BIN_TOP), (r - w, -BIN_TOP), (r - w, -d + w), (0.001, -d + w)],
          m["shell"], sweep, start, parent=parts["Bin"])
    lathe("Bin collar", [(r, -2.2), (r + 0.12, -2.15), (r + 0.12, -1.85), (r, -1.8)],
          m["accent"], sweep, start, parent=parts["Bin"])

    # Floating rim: a thin ring that slides inside the bin and hangs from three floats. It stays
    # at the surface while the bin rises and sinks with the water level inside it.
    outside, inside = r - 0.13, r - 0.16
    lathe("Floating rim", [(inside, -RIM_BOTTOM), (outside, -RIM_BOTTOM), (outside, -RIM_DEPTH), (inside, -RIM_DEPTH)],
          m["accent"], sweep, start, parent=parts["Rim"])
    low, high = -RIM_FLOAT_BOTTOM, RIM_FLOAT_TOP
    for a in (90, 210, 330):
        for turn in (0, 360):  # only the part of each float that the cutaway shows
            first, last = max(a + turn - RIM_FLOAT_SPAN / 2, start), min(a + turn + RIM_FLOAT_SPAN / 2, start + sweep)
            if first < last:
                lathe("Rim float", [(inside, low - 0.02), (outside, low - 0.02), (outside, low), (r + 0.24, low), (r + 0.3, low + 0.06),
                                    (r + 0.3, high - 0.06), (r + 0.24, high), (inside, high)],
                      m["accent"], last - first, first, 24, parts["Rim"])

    # Wildlife guard: posts wide enough apart for a bottle, fixed to the arms.
    ring = [polar(GUARD_RADIUS, i * 5) for i in range(72)]
    for z in (0.5, -1.72):
        tube("Guard ring", [(x, y, z) for x, y, _ in ring], 0.045, m["metal"], parts["Guard"], closed=True)
    for i in range(GUARD_POSTS):
        a = i * 360 / GUARD_POSTS
        tube("Guard post", [polar(GUARD_RADIUS, a, 0.5), polar(GUARD_RADIUS, a, -1.72)], 0.035, m["metal"], parts["Guard"])

    # Catch bag: a coarse surface turned into netting by a Wireframe modifier.
    bag = lathe("Catch bag", [(1.38, -1.0), (1.36, -1.3), (1.34, -1.6), (1.31, -1.9), (1.27, -2.2), (1.2, -2.5),
                              (1.05, -2.78), (0.75, -2.95), (0.4, -3.0), (0.02, -3.02), (0.4, -2.99), (0.75, -2.94),
                              (1.04, -2.77), (1.19, -2.5), (1.26, -2.2), (1.3, -1.9), (1.33, -1.6), (1.35, -1.3)],
                m["net"], 360, 0, 40, parts["Bag"])
    net = bag.modifiers.new("Netting", "WIREFRAME")
    net.thickness = 0.035
    tube("Bag hoop", [polar(1.38, i * 5, -1.0) for i in range(72)], 0.05, m["metal"], parts["Bag"], closed=True)

    base = -d + w
    lathe("Pump", [(0.001, base), (0.72, base), (0.75, base + 0.08), (0.75, base + 0.58), (0.6, base + 0.73), (0.001, base + 0.73)],
          m["dark"], parent=parts["Pump"])
    lathe("Pump band", [(0.75, base + 0.23), (0.78, base + 0.23), (0.78, base + 0.43), (0.75, base + 0.43)], m["accent"], parent=parts["Pump"])
    tube("Water outlet", [polar(0.7, 270, base + 0.33), polar(1.6, 270, base + 0.33), polar(2.4, 270, base + 0.33)], 0.2, m["dark"], parts["Pump"])

    # Three equal floats, each with a box and a solar panel, so the weight is balanced.
    f, fr = parts["Floats"], FLOAT_RADIUS
    for a, content in ((90, "Electronics box"), (210, "Battery box A"), (330, "Battery box B")):
        half = [(math.cos(t) * fr, math.sin(t) * fr) for t in (math.radians(-90 + 10 * i) for i in range(19))]
        outline = [(max(x, 0.001), z * 0.8 + (0.2 if z > 0 else -0.2)) for x, z in half]
        pod = lathe("Float", outline, m["shell"], segments=48, parent=f)
        pod.location = polar(FLOAT_DISTANCE, a, 0.05)
        band = lathe("Float band", [(fr, -0.1), (fr + 0.03, -0.1), (fr + 0.03, 0.1), (fr, 0.1)], m["accent"], segments=48, parent=f)
        band.location = polar(FLOAT_DISTANCE, a, 0.05)
        tube("Arm", [polar(r + 0.1, a, -2.0), polar(GUARD_RADIUS, a, -1.78), polar(FLOAT_DISTANCE, a, -0.6)], 0.1, m["metal"], f)
        turn = math.radians(a - 90)
        box(content, (1.3, 0.9, 0.42), polar(FLOAT_DISTANCE, a, 1.18), m["shell"], (0, 0, turn), f)
        tilt = (math.radians(-8), 0, turn)  # the outer edge is lower, so rain runs off
        box("Solar frame", (PANEL_WIDTH + 0.1, PANEL_LENGTH + 0.1, 0.07), polar(FLOAT_DISTANCE, a, 1.55), m["metal"], tilt, f)
        box("Solar panel", (PANEL_WIDTH, PANEL_LENGTH, 0.04), polar(FLOAT_DISTANCE, a, 1.59), m["solar"], tilt, f)

    # Two motors move the box. The anchor holds it in place, and comes up only for a trip.
    for a in (210, 330):
        add_motor(m, a, f)
    add_anchor(m, 5.0 if lift else LAKE_DEPTH, f)  # exploded view: low enough to see it

    # Camera on a mast behind the electronics.
    x, y, z = EYE
    tube("Camera mast", [(x, FLOAT_DISTANCE + 0.9, 0.1), (x, FLOAT_DISTANCE + 1.45, 1.6), (x, FLOAT_DISTANCE + 1.3, 3.8), (x, y + 0.25, z + 0.15)], 0.07, m["metal"], f)
    look = (Vector(EYE_TARGET) - Vector(EYE)).to_track_quat("-Z", "Y").to_euler()
    back = (Vector(EYE) - Vector(EYE_TARGET)).normalized()
    box("Camera", (0.6, 0.45, 0.4), Vector(EYE) + back * 0.3, m["shell"], look, f)
    lens = lathe("Camera lens", [(0.001, -0.06), (0.15, -0.06), (0.15, 0.06), (0.001, 0.06)], m["dark"], segments=32, parent=f)
    lens.location, lens.rotation_euler = Vector(EYE) + back * 0.09, look
    box("Status light", (0.1, 0.1, 0.05), Vector(EYE) + back * 0.3 + Vector((0.22, 0, 0.25)), m["led"], look, f)
    return body


def bottle(m, i):
    return lathe(f"Bottle {i}", [(0.001, -0.9), (0.3, -0.9), (0.32, -0.8), (0.32, 0.3), (0.12, 0.65), (0.12, 0.85), (0.001, 0.85)], m["bottle"], segments=32)


def can(m, i):
    return lathe(f"Can {i}", [(0.001, -0.55), (0.27, -0.55), (0.32, -0.45), (0.32, 0.45), (0.27, 0.55), (0.001, 0.55)], m["can"], segments=32)


def ball(m, i):
    pts = [(max(0.3 * math.cos(t), 0.001), 0.3 * math.sin(t)) for t in (math.radians(-90 + 12 * k) for k in range(16))]
    return lathe(f"Ball {i}", pts, m["ball"], segments=32)


AFLOAT = 0.24  # empty bottles and cans are light: most of them stays above the water
TIP = 1.2      # from here on, a piece tips over the lip of the rim


def trash_path(t, angle, swirl, reach, slot):
    """t from 0 to 1: drift in, pass between guard posts and rim floats, tip over the lip into the bag.

    Returns the place and how far the front points down, in degrees.
    """
    if t < 0.75:
        r = reach + (TIP - reach) * (t / 0.75) ** 1.3
        return Vector(polar(r, angle + swirl * max(r - GUARD_RADIUS - 0.6, 0), AFLOAT)), 0
    k = (t - 0.75) / 0.25
    end = Vector(slot)
    pos = Vector(polar(TIP, angle, AFLOAT)).lerp(end, k)
    pos.z = AFLOAT + (end.z - AFLOAT) * k * k
    return pos, 60 * math.sin(math.pi * k)


def add_trash(m, mode):
    animated = mode == "animation"
    # (maker, way in between the posts and the rim floats in degrees, side it drifts in from,
    #  start distance, resting place, delay)
    plan = [(bottle, 255, 16, 5.6, (0.5, -0.35, -2.3), 0.0), (can, 135, 16, 4.9, (-0.65, 0.0, -2.3), 0.05),
            (ball, 165, 16, 4.8, (0.05, 0.65, -2.4), 0.2), (bottle, 15, 16, 6.0, (-0.2, 0.45, -1.64), 0.35),
            (ball, 45, -16, 6.4, (0.85, -0.3, -1.64), 0.15), (can, 285, -16, 5.6, (0.0, -0.6, -1.64), 0.25)]

    def place(obj, t, angle, swirl, reach, slot):
        obj.location, down = trash_path(t, angle, swirl, reach, slot)
        r = math.hypot(obj.location.x, obj.location.y)
        # Lengthwise towards the bin between the posts, turning freely further out.
        yaw = angle + 90 + 25 * max(r - GUARD_RADIUS - 0.9, 0)
        obj.rotation_euler = (math.radians(90 - down), 0, math.radians(yaw))

    still = {"hero": (0.5, 0.3, 1, 0.2, 0.25, 1), "cutaway": (1, 1, 1, 0.35, 0.3, None)}
    for i, (make, angle, swirl, reach, slot, delay) in enumerate(plan):
        if not animated and still[mode][i] is None:
            continue
        obj = make(m, i)
        if not animated:
            place(obj, still[mode][i], angle, swirl, reach, slot)
            continue
        for f in range(1, FRAMES + 1, 3):
            place(obj, min(max((f / FRAMES - delay) / 0.65, 0), 1), angle, swirl, reach, slot)
            obj.keyframe_insert("location", frame=f)
            obj.keyframe_insert("rotation_euler", frame=f)


def add_water(m, cut):
    lip = BIN_RADIUS - 0.13
    sweep, start = (230, 335) if cut else (360, 0)
    outer = 7 if cut else 60
    lathe("Water", [(lip, 0.03 - RIM_DEPTH), (lip + 0.4, 0), (outer, 0), (outer, -0.02), (lip + 0.4, -0.02), (lip, 0.01 - RIM_DEPTH)],
          m["water"], sweep, start)
    if cut:  # blue backdrop so the waterline is easy to read
        box("Underwater backdrop", (60, 0.1, 20), (0, 7.2, -10.05), m["deep"])


def label(text, at, target, m, cam):
    curve = bpy.data.curves.new(text, "FONT")
    curve.body, curve.size, curve.align_y = text, 0.42, "CENTER"
    obj = add("Label " + text, curve, m["ink"])
    obj.location, obj.rotation_euler = at, cam.rotation_euler
    tube("Line " + text, [Vector(at) + Vector((-0.15, 0, 0)), target], 0.012, m["ink"])


def aim(obj, target):
    obj.rotation_euler = (Vector(target) - obj.location).to_track_quat("-Z", "Y").to_euler()


def add_light(name, kind, loc, power, size, target=(0, 0, 0)):
    data = bpy.data.lights.new(name, kind)
    data.energy = power
    if kind == "AREA":
        data.size = size
    else:
        data.angle = math.radians(size)
    obj = add(name, data, None)
    obj.location = loc
    aim(obj, target)


def materials(cut=False):
    return {
        "shell": material("Shell white", (0.8, 0.83, 0.82), 0.35),
        "accent": material("Safety orange", (0.95, 0.22, 0.03), 0.4),
        "metal": material("Metal", (0.55, 0.58, 0.6), 0.3, 1),
        "dark": material("Pump graphite", (0.035, 0.045, 0.055), 0.4),
        "net": material("Netting", (0.02, 0.3, 0.25), 0.7),
        "solar": solar_material(),
        "led": material("Status green", (0.05, 1, 0.3), glow=6),
        "water": material("Water", (0.01, 0.2, 0.25), 0.08, alpha=0.35 if cut else 0.82),
        "deep": material("Deep water", (0.03, 0.27, 0.34), 1.0),
        "bottle": material("Bottle", (0.15, 0.5, 0.85), 0.15, alpha=0.75),
        "can": material("Can", (0.75, 0.04, 0.06), 0.3, 0.6),
        "ball": material("Ball", (0.95, 0.75, 0.05), 0.5),
        "ink": material("Ink", (0.02, 0.05, 0.07), 0.9),
    }


def main(mode, output=None, samples=64, width=1280, trash=True):
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj)
    scene = bpy.context.scene
    cut, exploded = mode == "cutaway", mode == "exploded"
    m = materials(cut)
    device = build_device(m, cut, APART if exploded else {})

    if not exploded:
        add_water(m, cut)
        if trash:
            add_trash(m, mode)
        if not cut:  # ripples
            nodes, links = m["water"].node_tree.nodes, m["water"].node_tree.links
            shader = next(n for n in nodes if n.type == "BSDF_PRINCIPLED")
            coord, noise, bump = (nodes.new(t) for t in ("ShaderNodeTexCoord", "ShaderNodeTexNoise", "ShaderNodeBump"))
            noise.inputs["Scale"].default_value = 1.1
            bump.inputs["Strength"].default_value = 0.25
            links.new(coord.outputs["Object"], noise.inputs["Vector"])
            links.new(noise.outputs[0], bump.inputs["Height"])
            links.new(bump.outputs["Normal"], shader.inputs["Normal"])
    if mode == "animation":
        for f in range(1, FRAMES + 1, 6):
            device.location.z = 0.03 * math.sin(2 * math.pi * f / 60)
            device.keyframe_insert("location", frame=f)

    views = {"hero": ((2.6, -17, 11.8), (0, 0.9, 1.35), 38), "animation": ((2.6, -17, 11.8), (0, 0.9, 1.35), 38),
             "cutaway": ((4.0, -24, 4.2), (0, 0, 0.0), 43), "exploded": ((23, -28, 10), (1.9, 1.5, 0.7), 45)}
    loc, target, lens = views[mode]
    cam = add("View camera", bpy.data.cameras.new("View camera"), None)
    cam.location, cam.data.lens = loc, lens
    aim(cam, target)
    scene.camera = cam

    if exploded:
        # (text, label height, point on the part)
        for text, z, point in [("Wildlife guard", 7.6, (1.9, 1.45, 7.2)), ("Floating rim", 5.2, (1.24, 0.96, 4.6)),
                               ("Trash-spotting camera", 3.9, (0.4, 4.9, 4.9)), ("Catch bag", 2.5, (1.1, 0.85, 1.9)),
                               ("Solar panels", 1.2, (1.7, 4.0, 1.8)), ("Floats, battery, electronics", -0.1, (4.2, -1.3, -0.1)),
                               ("Two motors", -1.4, (3.9, -2.2, -1.42)), ("Anchor on a winch", -2.6, (0.45, 4.2, -4.8)),
                               ("Bin", -4.6, (1.34, 1.04, -4.9)), ("Pump", -6.7, (0.6, 0.45, -6.6))]:
            label(text, (4.5, 3.6, z), point, m, cam)

    add_light("Sun", "SUN", (6, -4, 10), 3.0, 6)
    add_light("Soft fill", "AREA", (-8, -8, 6), 700, 7, (0, 0, -1))
    world = bpy.data.worlds.new("Sky")
    scene.world = world
    world.use_nodes = True
    sky = next(n for n in world.node_tree.nodes if n.type == "BACKGROUND")
    sky.inputs[0].default_value = (0.72, 0.84, 0.9, 1)
    sky.inputs[1].default_value = 0.8

    scene.render.engine = "CYCLES"
    scene.cycles.samples, scene.cycles.use_denoising = samples, True
    scene.view_settings.view_transform = "AgX"
    scene.render.resolution_x, scene.render.resolution_y = width, width * 9 // 16
    scene.frame_end, scene.render.fps = FRAMES, 24
    if output:
        scene.render.filepath = output
        bpy.ops.render.render(animation=mode == "animation", write_still=True)


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:] if "--" in sys.argv else []
    out = args[args.index("--render") + 1] if "--render" in args else None
    size = int(args[args.index("--width") + 1]) if "--width" in args else 1280
    main(args[0] if args else MODE, out, int(args[args.index("--samples") + 1]) if "--samples" in args else 64, size)
    if "--save" in args:
        # Only the scene. A normal save adds editor settings, with the path of your home folder.
        bpy.data.libraries.write(os.path.abspath(args[args.index("--save") + 1]), {bpy.context.scene}, path_remap="NONE", compress=True)
