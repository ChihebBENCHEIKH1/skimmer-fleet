"""Draws the engineering model the way CAD programs show it: shaded, with its edges in black.

    python cad/export.py picture.npz                        (in the CAD environment)
    python cad/picture.py picture.npz whole renders/engineering.png    (in the Blender environment)
    python cad/picture.py picture.npz cut renders/section.png
"""
import sys
from math import cos, radians, sin

import bpy
import numpy as np
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector
from PIL import Image, ImageDraw, ImageFont

COLOURS = {"aluminium": (0.50, 0.55, 0.61), "plastic (HDPE)": (0.72, 0.77, 0.82), "plastic (ASA, printed)": (0.92, 0.25, 0.04),
           "foam": (0.80, 0.80, 0.74), "rubber": (0.03, 0.03, 0.035), "twin-wall sheet": (0.35, 0.42, 0.50), "bought": (0.05, 0.10, 0.22)}
# Direction of the eye (around, up), the middle of the picture in millimetres, and its width.
VIEWS = {"whole": ((150, 24), (-29, 17, -74), 1750), "cut": ((13, 11), (0, 150, -165), 1420)}
# What to point at in the cut: text, point in millimetres, place of the text in the picture (0 to 1)
NOTES = [("Mast of the camera", (0, 565, 190), (0.835, 0.06)), ("Lid on a rubber cord,\nscrews outside of it", (0, 468, 133), (0.835, 0.17)),
         ("Foot: holds the arm,\nthe mast and the box", (0, 452, 66), (0.835, 0.31)), ("Rope to the anchor\ngoes down in here", (0, 440, -110), (0.835, 0.45)),
         ("Arm, 20 x 1.5 mm", (0, 330, -147), (0.835, 0.59)), ("Clip, holds the guard", (0, 240, -205), (0.835, 0.69)),
         ("Bracket, 4 screws\ninto the collar", (0, 196, -218), (0.835, 0.78)),
         ("Float with battery\nand solar panel", (-364, -210, 58), (0.02, 0.17)), ("Rim float", (-150, -87, 28), (0.02, 0.33)),
         ("Rim ring, slides\nin the bin", (0, -155.5, -140), (0.02, 0.44)), ("Rubber seal", (0, -158.5, -254), (0.02, 0.59)),
         ("Bin", (0, -165, -350), (0.02, 0.70)), ("Pump and its outlet", (0, -75, -470), (0.02, 0.90))]


def material(name, colour, rough=0.45, metal=0.0):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    shader = next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")
    shader.inputs["Base Color"].default_value = (*colour, 1)
    shader.inputs["Roughness"].default_value, shader.inputs["Metallic"].default_value = rough, metal
    return mat


def add(name, data, mat):
    obj = bpy.data.objects.new(name, data)
    data.materials.append(mat)
    bpy.context.collection.objects.link(obj)
    return obj


def outline_material():
    """Black where the surface faces away from the eye, else invisible."""
    mat = material("outline", (0, 0, 0), 1)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    shader, output = (next(n for n in nodes if n.type == kind) for kind in ("BSDF_PRINCIPLED", "OUTPUT_MATERIAL"))
    side, glass, mix = (nodes.new(kind) for kind in ("ShaderNodeNewGeometry", "ShaderNodeBsdfTransparent", "ShaderNodeMixShader"))
    links.new(side.outputs["Backfacing"], mix.inputs[0])
    links.new(glass.outputs[0], mix.inputs[1])
    links.new(shader.outputs[0], mix.inputs[2])
    links.new(mix.outputs[0], output.inputs[0])
    return mat


def add_outline(mesh, width, mat):
    """A slightly larger copy around a part. Only its far side shows, as a thin line around the part."""
    shell = mesh.copy()
    shell.materials.clear()
    shell.vertices.foreach_set("co", (np.array([v.co for v in mesh.vertices]) + width * np.array([v.normal for v in mesh.vertices])).astype("f4").ravel())
    obj = add(f"{mesh.name} outline", shell, mat)
    obj.visible_shadow = obj.visible_diffuse = obj.visible_glossy = False


def add_piece(data, key, materials, edge_width):
    name, kind = data[key + "about"]
    mesh = bpy.data.meshes.new(str(name))
    # The CAD program lists the corners of each face apart. Shared corners are joined, so the outline has no gaps.
    points, same = np.unique(data[key + "points"].round(3), axis=0, return_inverse=True)
    triangles = same.ravel()[data[key + "triangles"]]
    triangles = triangles[(np.diff(np.sort(triangles, axis=1), axis=1) > 0).all(axis=1)]
    mesh.from_pydata(points.tolist(), [], triangles.tolist())
    mesh.shade_smooth()
    mesh.set_sharp_from_angle(angle=radians(25))
    mesh.materials.append(materials[str(kind)])
    mesh.materials.append(materials["cut " + str(kind)])
    corners = points[triangles]
    on_cut = np.abs(corners[:, :, 0]).max(1) < 1e-3
    if key.startswith("cut"):
        mesh.polygons.foreach_set("material_index", on_cut.astype("i4"))
    bpy.context.collection.objects.link(bpy.data.objects.new(str(name), mesh))
    add_outline(mesh, edge_width * 2, materials["outline"])

    curve = bpy.data.curves.new(f"{name} edges", "CURVE")
    curve.dimensions, curve.bevel_depth, curve.bevel_resolution = "3D", edge_width, 1
    for line in np.split(data[key + "lines"], data[key + "ends"])[:-1]:
        spline = curve.splines.new("POLY")
        spline.points.add(len(line) - 1)
        spline.points.foreach_set("co", np.column_stack([line, np.ones(len(line))]).astype("f4").ravel())
    add(curve.name, curve, materials["edge"])


def paper(width, height):
    """The light grey to white background of a CAD program."""
    rows = np.linspace(0, 1, height)[:, None, None]
    top, bottom = np.array([196, 208, 222]), np.array([250, 251, 252])
    return Image.fromarray(np.broadcast_to(top + (bottom - top) * rows, (height, width, 3)).astype("u1"))


def write_notes(picture, scene, camera):
    draw, (width, height) = ImageDraw.Draw(picture), picture.size
    font = ImageFont.load_default(size=height / 44)
    ink = (24, 34, 44)
    for text, point, (u, v) in NOTES:
        x1, y1, _ = world_to_camera_view(scene, camera, Vector(point))
        target, at = (x1 * width, (1 - y1) * height), (u * width, v * height)
        left, top, right, bottom = draw.multiline_textbbox(at, text, font=font)
        start = (left - 10, (top + bottom) / 2) if u > 0.5 else (right + 10, (top + bottom) / 2)
        draw.line([start, target], fill=ink, width=round(height / 540))
        dot = height / 270
        draw.ellipse((target[0] - dot, target[1] - dot, target[0] + dot, target[1] + dot), fill=ink)
        draw.text(at, text, font=font, fill=ink)


def main(source, view, out, width=1920, samples=96):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene, height = bpy.context.scene, width * 9 // 16
    data = np.load(source)
    (around, up), middle, span = VIEWS[view]
    materials = {kind: material(kind, colour, 0.35 if kind == "aluminium" else 0.5) for kind, colour in COLOURS.items()}
    materials |= {f"cut {kind}": material(f"cut {kind}", [c * 0.55 + 0.45 for c in colour], 0.9) for kind, colour in COLOURS.items()}
    materials["edge"], materials["outline"] = material("edge", (0.004, 0.005, 0.008), 1), outline_material()
    scene.cycles.transparent_max_bounces = 64
    for key in sorted({name.rsplit("/", 1)[0] + "/" for name in data.files if name.startswith(view)}):
        add_piece(data, key, materials, span / width * 0.7)

    a, b = radians(around), radians(up)
    eye = Vector((cos(b) * cos(a), cos(b) * sin(a), sin(b)))
    camera = bpy.data.objects.new("Eye", bpy.data.cameras.new("Eye"))
    camera.data.type, camera.data.ortho_scale, camera.data.clip_end = "ORTHO", span, 10000
    camera.location = Vector(middle) + eye * 3000
    camera.rotation_euler = (-eye).to_track_quat("-Z", "Y").to_euler()
    bpy.context.collection.objects.link(camera)
    scene.camera = camera
    for turn, rise, power in ((-35, 50, 2.2), (60, 25, 0.9)):  # from the left and above, and a weaker one from the right
        lamp = bpy.data.objects.new("Lamp", bpy.data.lights.new("Lamp", "SUN"))
        lamp.data.energy, lamp.data.angle = power, radians(20)
        c, d = radians(around + turn), radians(rise)
        lamp.rotation_euler = (-Vector((cos(d) * cos(c), cos(d) * sin(c), sin(d)))).to_track_quat("-Z", "Y").to_euler()
        bpy.context.collection.objects.link(lamp)
    scene.world = bpy.data.worlds.new("Room")
    scene.world.use_nodes = True
    next(n for n in scene.world.node_tree.nodes if n.type == "BACKGROUND").inputs[1].default_value = 0.8
    next(n for n in scene.world.node_tree.nodes if n.type == "BACKGROUND").inputs[0].default_value = (0.9, 0.95, 1, 1)

    scene.render.engine, scene.cycles.samples, scene.cycles.use_denoising = "CYCLES", samples, True
    scene.render.film_transparent, scene.view_settings.view_transform = True, "Standard"
    scene.render.resolution_x, scene.render.resolution_y = width, height
    scene.render.filepath = out
    bpy.ops.render.render(write_still=True)
    device = Image.open(out).convert("RGBA")
    picture = paper(width, height)
    picture.paste(device, (0, 0), device)
    if view == "cut":
        write_notes(picture, scene, camera)
    picture.save(out)


if __name__ == "__main__":
    main(*sys.argv[1:4], *map(int, sys.argv[4:]))
