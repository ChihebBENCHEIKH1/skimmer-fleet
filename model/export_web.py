"""Makes the files the 3D page shows: docs/skimmer.glb and docs/light.hdr.

    python model/export_web.py        (or: blender -b -P model/export_web.py)

The device comes from build_cleaner.py, so the page and the pictures always show the same one.
The model holds one animation: its parts move from their place to where the exploded view has
them, the winch lets the anchor down and the water shrinks away. The slider on the page moves
through it.
"""
import sys
from pathlib import Path

import bpy
import numpy as np
from bpy_extras import anim_utils

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "model"))
import build_cleaner as model  # noqa: E402

METRES = 0.1     # 1 Blender unit = 10 cm
FRAMES = 24      # length of the animation: 1 second
DRY = 5          # the frame where the water is gone
WATER_RADIUS = 6.4
WATER_DEPTH = 5.4
ANCHOR_DROP = 5  # far enough to see the anchor below the bin
# Taken apart, the device is almost twice as tall. It also gets smaller and rises (in metres), so all of it
# stays in the picture from every side while the camera stays where the visitor left it.
APART_SIZE = 0.88
APART_RISE = 0.13

# Lamps around the model: direction, height above the horizon, width (all in degrees), colour
LAMPS = [(60, 55, 32, (7, 7, 7.5)), (175, 25, 34, (0.3, 2.6, 4.2)), (-70, 20, 36, (4.4, 0.6, 2.8)), (60, -60, 40, (0.5, 0.4, 1.2))]


def image(name, pixels, light=False):
    """A Blender image from rows of colours, the lowest row first."""
    height, width, _ = pixels.shape
    img = bpy.data.images.new(name, width, height, float_buffer=light)
    img.pixels.foreach_set(np.dstack([pixels, np.ones((height, width))]).astype("f").ravel())
    return img


def solar_material():
    """The cells as a picture, because web viewers do not know Blender's own patterns."""
    height, width, line = 440, 680, 3
    cells = np.full((height, width, 3), (0.05, 0.12, 0.34))
    for x in np.linspace(line, width - line, 7).astype(int):
        cells[:, x - line:x + line] = (0.62, 0.68, 0.75)
    for y in np.linspace(line, height - line, 5).astype(int):
        cells[y - line:y + line] = (0.62, 0.68, 0.75)
    img = image("Solar cells", cells)
    img.pack()
    mat = model.material("Solar cells", (0.01, 0.03, 0.12), 0.25)
    nodes, links = mat.node_tree.nodes, mat.node_tree.links
    texture = nodes.new("ShaderNodeTexImage")
    texture.image = img
    links.new(texture.outputs["Color"], next(n for n in nodes if n.type == "BSDF_PRINCIPLED").inputs["Base Color"])
    return mat


def lay_flat(mesh):
    """Spread the whole picture over the top of a panel."""
    places = np.array([v.co[:2] for v in mesh.vertices])
    places = (places - places.min(0)) / np.ptp(places, axis=0)
    layer = mesh.uv_layers.new(name="Top").data
    for loop in mesh.loops:
        layer[loop.index].uv = places[loop.vertex_index]


def add_water(m, device):
    """A round piece of the lake, with the same trash as in the first picture of the README."""
    water = model.group("Water")
    water.parent = device
    lip = model.BIN_RADIUS - 0.13
    model.lathe("Lake", [(lip, 0.03 - model.RIM_DEPTH), (lip + 0.4, 0), (WATER_RADIUS, 0), (WATER_RADIUS, -WATER_DEPTH), (0.001, -WATER_DEPTH)],
                m["lake"], parent=water)
    others = set(bpy.data.objects)
    model.add_trash(m, "hero")
    for piece in set(bpy.data.objects) - others:
        piece.parent = bpy.data.objects["Bag"] if piece.location.z < -1 else water
    return water


def move(obj, channel, frames):
    """One value per frame. No easing, so the labels on the page can follow with a multiplication."""
    for frame, value in frames.items():
        setattr(obj, channel, value)
        obj.keyframe_insert(channel, frame=frame)
    data = obj.animation_data
    for curve in anim_utils.action_get_channelbag_for_slot(data.action, data.action_slot).fcurves:
        for key in curve.keyframe_points:
            key.interpolation = "LINEAR"


def let_anchor_down():
    """The rope gets longer, and its upper end stays in the winch."""
    anchor, rope = bpy.data.objects["Anchor"], bpy.data.objects["Anchor rope"]
    x, y, z = anchor.location
    move(anchor, "location", {0: (x, y, z), FRAMES: (x, y, z - ANCHOR_DROP)})
    top, bottom = (point.co.z for point in rope.data.splines[0].bezier_points)
    longer = 1 + ANCHOR_DROP / (top - bottom)
    move(rope, "scale", {0: (1, 1, 1), FRAMES: (1, 1, longer)})
    move(rope, "location", {0: (0, 0, 0), FRAMES: (0, 0, top * (1 - longer))})


def save_light(path):
    """A dark evening sky with coloured lamps. The device reflects it."""
    height, width = 128, 256
    turn = (np.arange(width) + 0.5) / width * 2 * np.pi - np.pi
    rise = ((np.arange(height) + 0.5) / height - 0.5)[:, None] * np.pi
    sky = np.dstack([np.broadcast_to(0.16 + 0.12 * np.cos(rise) * part, (height, width)) for part in (0.9, 0.9, 1.6)])
    for side, up, size, colour in LAMPS:
        side, up, half = np.radians((side, up, size / 2))
        away = np.arccos(np.clip(np.sin(rise) * np.sin(up) + np.cos(rise) * np.cos(up) * np.cos(turn - side), -1, 1))
        sky += np.clip((half * 1.5 - away) / half, 0, 1)[..., None] * colour
    img = image("Light", sky, light=True)
    img.file_format, img.filepath_raw = "HDR", str(path)
    img.save()


def main(folder):
    folder.mkdir(exist_ok=True)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    materials = model.materials() | {"solar": solar_material(), "lake": model.material("Lake", (0.02, 0.35, 0.45), 0.08, alpha=0.3)}
    together = dict.fromkeys(model.APART, 0)  # not empty, so the anchor hangs close enough to see it
    device = model.build_device(materials, False, together)
    move(device, "scale", {0: [METRES] * 3, FRAMES: [METRES * APART_SIZE] * 3})
    move(device, "location", {0: (0, 0, 0), FRAMES: (0, 0, APART_RISE)})
    for obj in bpy.data.objects:
        if obj.name.startswith("Solar panel"):
            lay_flat(obj.data)
    for name, height in model.APART.items():
        move(bpy.data.objects[name], "location", {0: (0, 0, 0), FRAMES: (0, 0, height)})
    let_anchor_down()
    move(add_water(materials, device), "scale", {0: (1, 1, 1), DRY: (0.001, 0.001, 0.001)})

    scene = bpy.context.scene
    scene.frame_start, scene.frame_end, scene.render.fps = 0, FRAMES, FRAMES
    scene.frame_set(0)
    bpy.ops.export_scene.gltf(filepath=str(folder / "skimmer.glb"), export_format="GLB", export_apply=True,
                              export_animation_mode="ACTIVE_ACTIONS", export_force_sampling=False)
    save_light(folder / "light.hdr")


if __name__ == "__main__":
    main(ROOT / "docs")
