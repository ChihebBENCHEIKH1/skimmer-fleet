"""Makes labelled training pictures of the water, seen from the bin's own camera.

    blender -b -P vision/make_dataset.py -- OUT_DIR COUNT SEED [unseen]

Every picture gets random water, light, camera shake, trash and harmless clutter.
Blender knows where each object is, so the labels need no manual work.
"unseen" uses kinds of trash that the training pictures never contain.

Output: OUT_DIR/SEED.npz with images (N, 96, 96, 3), labels (N, 12, 12), and the
12 x 12 mask of cells to ignore because they show the bag.
"""
import math
import random
import sys
from pathlib import Path

import bpy
import numpy as np
from bpy_extras.object_utils import world_to_camera_view
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "model"))
import build_cleaner as model  # noqa: E402

SIZE, GRID = 96, 12
TRAIN_KINDS = ("bottle", "can", "ball", "wrapper")
UNSEEN_KINDS = ("cup", "carton")
CLUTTER = ("leaf", "leaf", "leaf", "foam", "twig")


def make_object(kind, m):
    if kind == "bottle":
        return model.bottle({"bottle": m}, 0)
    if kind == "can":
        return model.can({"can": m}, 0)
    if kind == "ball":
        return model.ball({"ball": m}, 0)
    if kind == "wrapper":
        return model.box("Wrapper", (0.9, 0.6, 0.08), (0, 0, 0), m)
    if kind == "cup":
        return model.lathe("Cup", [(0.001, -0.5), (0.25, -0.5), (0.38, 0.5), (0.001, 0.5)], m, segments=24)
    if kind == "carton":
        return model.box("Carton", (0.6, 0.6, 1.1), (0, 0, 0), m)
    if kind == "leaf":
        return model.lathe("Leaf", [(0.001, -0.01), (0.3, -0.01), (0.3, 0.01), (0.001, 0.01)], m, segments=12)
    if kind == "foam":
        return model.lathe("Foam", [(0.001, -0.01), (0.4, -0.01), (0.4, 0.01), (0.001, 0.01)], m, segments=9)
    return model.tube("Twig", [(-0.8, 0, 0), (0, 0.1, 0), (0.8, 0, 0)], 0.04, m)


class Pool:
    """Objects are made once and reused, which is much faster than rebuilding."""

    def __init__(self, kinds, copies, colours, alpha=1.0):
        self.items, self.colours = [], colours
        for i in range(copies):
            for kind in kinds:
                mat = model.material(f"{kind} {i}", (1, 1, 1), 0.35, alpha=alpha if kind == "bottle" else 1)
                self.items.append((kind, make_object(kind, mat), mat))

    def scatter(self, rng, count, in_view=None):
        for _, obj, _ in self.items:
            obj.location = (0, 0, -50)
        chosen = rng.sample(self.items, count)
        for kind, obj, mat in chosen:
            for _ in range(20):  # most trash is placed where the camera can see it
                x, y, _ = model.polar(math.sqrt(rng.uniform(2.75 ** 2, 7.5 ** 2)), rng.uniform(0, 360))
                if not in_view or in_view(x, y):
                    break
            obj.location = (x, y, 0.03)
            flat = kind in ("wrapper", "leaf", "foam", "twig")
            obj.rotation_euler = (0 if flat else math.radians(90) + rng.uniform(-0.25, 0.25), 0, rng.uniform(0, 6.28))
            size = rng.uniform(0.75, 1.15)
            obj.scale = (size, size * (rng.uniform(0.45, 1) if kind in ("leaf", "foam") else 1), size)
            shader(mat).inputs["Base Color"].default_value = (*self.colours(rng, kind), 1)
        return [obj for _, obj, _ in chosen]


def shader(mat):
    return next(n for n in mat.node_tree.nodes if n.type == "BSDF_PRINCIPLED")


def trash_colour(rng, kind):
    if kind == "bottle" and rng.random() < 0.5:
        return rng.choice([(0.55, 0.7, 0.75), (0.1, 0.45, 0.15), (0.2, 0.5, 0.8)])
    return tuple(rng.uniform(0.02, 0.95) for _ in range(3))


def clutter_colour(rng, kind):
    if kind == "foam":
        return (rng.uniform(0.6, 0.85),) * 3
    k = rng.uniform(0.3, 1)
    return (0.4 * k, rng.uniform(0.15, 0.4) * k, 0.05 * k)


def visible(scene, cam, point, trash=()):
    """True when nothing but water or trash is between the camera and the point."""
    u, v, depth = world_to_camera_view(scene, cam, point)
    if depth <= 0 or not (0 <= u < 1 and 0 <= v < 1):
        return False
    eye = cam.matrix_world.translation
    graph = bpy.context.evaluated_depsgraph_get()
    hit, _, _, _, first, _ = scene.ray_cast(graph, eye, (point - eye).normalized())
    return hit and (first.original in trash or first.name.startswith("Water"))


def label_grid(scene, cam, trash):
    """Marks the cell holding the centre of each piece of trash.

    1 = trash the camera sees, 2 = only partly visible, so the training skips it.
    """
    grid = np.zeros((GRID, GRID), np.uint8)
    for obj in trash:
        seen = 0
        for along in (-0.35, 0, 0.35):
            point = obj.matrix_world @ (Vector((0, along, 0)) if obj.name.startswith("Wrapper") else Vector((0, 0, along)))
            point.z = 0.12
            seen += visible(scene, cam, point, trash)
        u, v, depth = world_to_camera_view(scene, cam, obj.location)
        if seen and depth > 0:
            row, col = (min(max(int(k * GRID), 0), GRID - 1) for k in (1 - v, u))
            grid[row, col] = 1 if seen >= 2 or grid[row, col] == 1 else 2
    return grid


def bag_mask(scene, cam):
    """Cells that show the opening of the bin, where collected trash is visible."""
    mask = np.zeros((GRID, GRID), np.uint8)
    for r in np.linspace(0, model.BIN_RADIUS + 0.25, 12):
        for a in range(0, 360, 5):
            u, v, _ = world_to_camera_view(scene, cam, Vector(model.polar(r, a)))
            mask[int((1 - v) * GRID), int(u * GRID)] = 1
    return mask


def main(out, count, seed, unseen):
    rng = random.Random(seed)
    model.main("hero", trash=False)
    scene = bpy.context.scene

    cam_data = bpy.data.cameras.new("Eye")
    cam_data.angle = math.radians(model.EYE_FIELD)
    cam_data.clip_start = 0.01
    cam = model.add("Eye", cam_data, None)
    cam.location = model.EYE
    model.aim(cam, model.EYE_TARGET)
    still = cam.rotation_euler.copy()
    scene.camera = cam
    for part in ("Camera", "Camera lens"):  # the camera does not see its own body
        bpy.data.objects[part].hide_render = True
        bpy.data.objects[part].hide_viewport = True  # so the visibility test ignores it too

    trash_pool = Pool(UNSEEN_KINDS if unseen else TRAIN_KINDS, 3, trash_colour, 0.7)
    clutter_pool = Pool(CLUTTER, 3, clutter_colour)
    in_bag = [make_object(k, model.material("In bag " + k, (1, 1, 1), 0.4)) for k in ("bottle", "can", "ball")]

    water = shader(bpy.data.materials["Water"])
    noise = next(n for n in bpy.data.materials["Water"].node_tree.nodes if n.type == "TEX_NOISE")
    bump = next(n for n in bpy.data.materials["Water"].node_tree.nodes if n.type == "BUMP")
    sun = bpy.data.objects["Sun"]
    sky = next(n for n in scene.world.node_tree.nodes if n.type == "BACKGROUND")

    render = scene.render
    render.resolution_x = render.resolution_y = SIZE
    render.image_settings.file_format = "PNG"
    render.use_persistent_data = True
    render.threads_mode, render.threads = "FIXED", 3
    scene.cycles.samples, scene.cycles.use_denoising = 24, False
    scene.cycles.max_bounces = 4
    picture = str(Path(out) / f"tmp-{seed}.png")
    render.filepath = picture

    images, labels = [], []
    bpy.context.view_layer.update()
    mask = bag_mask(scene, cam)
    for i in range(count):
        trash = trash_pool.scatter(rng, rng.randint(1, 4) if i % 2 else 0,
                                   lambda x, y: visible(scene, cam, Vector((x, y, 0.12))))
        clutter_pool.scatter(rng, rng.randint(0, 9))
        for obj in in_bag:
            obj.location = (rng.uniform(-0.6, 0.6), rng.uniform(-0.6, 0.6), -2.2 if rng.random() < 0.6 else -50)
            obj.rotation_euler = [rng.uniform(0, 6.28) for _ in range(3)]
            shader(obj.data.materials[0]).inputs["Base Color"].default_value = (*trash_colour(rng, "can"), 1)

        base = rng.choice([(0.01, 0.2, 0.25), (0.05, 0.13, 0.05), (0.12, 0.09, 0.04), (0.02, 0.04, 0.06), (0.03, 0.12, 0.3)])
        water.inputs["Base Color"].default_value = (*[c * rng.uniform(0.6, 1.6) for c in base], 1)
        water.inputs["Roughness"].default_value = rng.uniform(0.02, 0.25)
        noise.inputs["Scale"].default_value = rng.uniform(0.5, 4)
        bump.inputs["Strength"].default_value = rng.uniform(0.05, 0.7)
        sun.data.energy = rng.choice([0.2, 1.5, 3, 5]) * rng.uniform(0.7, 1.3)
        sun.rotation_euler = (math.radians(rng.uniform(5, 65)), 0, rng.uniform(0, 6.28))
        sky.inputs[1].default_value = rng.uniform(0.35, 1.2)
        cam.rotation_euler = [a + math.radians(rng.uniform(-1.5, 1.5)) for a in still]

        bpy.context.view_layer.update()
        labels.append(label_grid(scene, cam, trash))
        bpy.ops.render.render(write_still=True)
        img = bpy.data.images.load(picture)
        pixels = np.array(img.pixels[:], np.float32).reshape(SIZE, SIZE, 4)[::-1, :, :3]
        bpy.data.images.remove(img)
        images.append((pixels * 255 + 0.5).astype(np.uint8))
    Path(picture).unlink()
    np.savez_compressed(Path(out) / f"{seed}.npz", images=np.stack(images), labels=np.stack(labels), mask=mask)


if __name__ == "__main__":
    args = sys.argv[sys.argv.index("--") + 1:]
    Path(args[0]).mkdir(parents=True, exist_ok=True)
    main(args[0], int(args[1]), int(args[2]), "unseen" in args)
