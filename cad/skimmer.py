"""The device as real parts: how they are joined, what they weigh and what has to be made.

The outer sizes come from the 3D model (model/build_cleaner.py). Everything that a picture can leave out is here:
wall thickness, bolts, seals, tube bends and the gaps between moving parts. All sizes are in millimetres.
The water surface is at z = 0 and the lake lies in the x-y plane.
"""
import sys
from dataclasses import dataclass
from math import pi
from pathlib import Path

from build123d import (Align, Axis, Box, BuildLine, BuildSketch, Circle, Color, Cylinder, EllipticalCenterArc, FilletPolyline, Keep,
                       Line, Part, Plane, Polygon, Polyline, Pos, RectangleRounded, Rot, Torus, extrude, fillet, make_face,
                       revolve, split, sweep)

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "design"))
from sizes import model_sizes  # noqa: E402

MODEL = model_sizes()
S = {name: value * 100 for name, value in MODEL.items() if isinstance(value, (int, float))}
BOTTOM, MIDDLE = (Align.CENTER, Align.CENTER, Align.MIN), (Align.CENTER, Align.CENTER, Align.CENTER)

# ---- Sizes that only matter when something is built ----
GAP = 0.3              # between a tube and the hole it is pushed into
ARM = (20, 1.5)        # tube: outside, wall
STRUT = (14, 1.5)      # carries a motor, or the camera
RING_TUBE = (9, 1.0)
POST_TUBE = (7, 1.0)
ARM_Z = -200           # height of the arms where they leave the bin
ARM_BEND = 40
BOX = (142, 92, 40)    # inside: 136 x 86 x 37, for four 32700 cells of 32 x 70 mm side by side
BOX_WALL = 3
BOX_Z = 90
FLANGE = (158, 108, 5)
SEAL = (3.2, 2.2)      # groove for a 3 mm rubber cord: wide, deep
LID = 4
PANEL_Z, PANEL_TILT = 155, 8
FOOT_BLOCK = 36

GRAMS = {              # for each cubic centimetre
    "aluminium": 2.70, "plastic (HDPE)": 0.95, "plastic (ASA, printed)": 1.07, "foam": 0.035, "rubber": 1.15, "twin-wall sheet": 0.22,
}
COLOURS = {"aluminium": (0.72, 0.75, 0.79), "plastic (HDPE)": (0.86, 0.88, 0.90), "plastic (ASA, printed)": (0.95, 0.42, 0.13),
           "foam": (0.93, 0.93, 0.90), "rubber": (0.12, 0.12, 0.13), "twin-wall sheet": (0.60, 0.66, 0.72), "bought": (0.16, 0.18, 0.22)}


@dataclass
class Piece:
    name: str
    shape: Part
    material: str          # one of GRAMS, or "bought"
    kg: float = 0.0        # only for bought pieces: from a datasheet, or an assumption of design/budget.py
    slides: bool = False   # moves with the water surface, not with the device

    @property
    def weight(self):
        return self.kg if self.material == "bought" else self.shape.volume / 1000 * GRAMS[self.material] / 1000


def around(angle, shape):
    """A shape made on the x axis, turned to the direction of an arm."""
    return Rot(0, 0, angle) * shape


def tube(points, size, bend=0):
    """A bent tube along (x, z) points."""
    outside, wall = size
    with BuildLine(Plane.XZ) as path:
        FilletPolyline(*points, radius=bend) if bend else Polyline(*points)
    start = Plane(path.line @ 0, z_dir=path.line % 0)
    return sweep(start * Circle(outside / 2) - start * Circle(outside / 2 - wall), path.line), sweep(start * Circle(outside / 2), path.line)


def bore(diameter, length, x, z, direction="z", y=0):
    turn = {"z": Rot(), "x": Rot(0, 90, 0), "y": Rot(90, 0, 0)}[direction]
    return Pos(x, y, z) * turn * Cylinder(diameter / 2, length, align=MIDDLE)


# ---- Bin, rim and guard ----

R, WALL, TOP, DEPTH = S["BIN_RADIUS"], S["WALL"], -S["BIN_TOP"], -S["BIN_DEPTH"]
COLLAR = R + 12
ARMS = {90: "camera", 210: "battery A", 330: "battery B"}
BOLTS = [(y, z) for y in (-28, 28) for z in (-14, 14)]


def make_bin():
    body = Pos(0, 0, DEPTH) * Cylinder(R, TOP - DEPTH, align=BOTTOM) + Pos(0, 0, ARM_Z) * Cylinder(COLLAR, 44, align=MIDDLE)
    body -= Pos(0, 0, DEPTH + WALL) * Cylinder(R - WALL, TOP - DEPTH, align=BOTTOM)
    for angle in ARMS:  # blind holes: the rim slides along the inside, so no bolt may come through
        for y, z in BOLTS:
            body -= around(angle, bore(6.4, 14, COLLAR - 7, ARM_Z + z, "x", y))
    return body - around(270, bore(41, 40, R, DEPTH + WALL + 33, "x"))


# The rim is one ring: thin, so a lower water level inside hardly changes how deep it floats.
RIM_OUT, RIM_IN = R - WALL - 3, R - WALL - 6
RIM_EDGE_AREA = pi * (RIM_OUT ** 2 - RIM_IN ** 2)
RIM_FLOAT_AREA = pi * ((R + 30) ** 2 - RIM_OUT ** 2) * MODEL["RIM_FLOAT_SPAN"] / 360
HOOP = (138, 5, 1)     # of the catch bag: ring radius, tube radius, wall


def ring_part(inside, outside, low, high, middle=0, span=360):
    """A ring with a rectangular section, or a piece of one around the direction [middle]."""
    section = Plane.XZ * Polygon((inside, low), (outside, low), (outside, high), (inside, high), align=None)
    return Rot(0, 0, middle - span / 2) * revolve(section, Axis.Z, revolution_arc=span)


def make_rim_ring():
    """Water flows in over the low parts of the edge. The high parts hold the floats."""
    low, lip, high, span = -S["RIM_BOTTOM"], -S["RIM_DEPTH"], S["RIM_FLOAT_TOP"], MODEL["RIM_FLOAT_SPAN"]
    ring = ring_part(RIM_IN, RIM_OUT, low, lip)
    for angle in ARMS:
        ring += ring_part(RIM_IN, RIM_OUT, lip, high, angle, span)
        ring += ring_part(HOOP[0] - 4, RIM_IN, -111, -105, angle + 60, 10)      # carries the hoop of the bag
    return ring


def make_rim_float():
    block = ring_part(RIM_OUT, R + 30, -S["RIM_FLOAT_BOTTOM"], S["RIM_FLOAT_TOP"], 0, MODEL["RIM_FLOAT_SPAN"])
    return fillet(block.edges().filter_by(Axis.Z), 6)


def make_rim_seal():
    """Rubber. Without it more water comes through the gap than over the rim."""
    return ring_part(RIM_OUT, R - WALL, -S["RIM_BOTTOM"] + 2, -S["RIM_BOTTOM"] + 10)


def make_guard():
    radius, (outside, wall) = S["GUARD_RADIUS"], RING_TUBE
    pieces, rings = [], []
    for z in (-172, 50):
        rings.append(Pos(0, 0, z) * Torus(radius, outside / 2))
        pieces.append(("Guard ring", rings[-1] - Pos(0, 0, z) * Torus(radius, outside / 2 - wall)))
    post = Pos(radius, 0, -172) * (Cylinder(POST_TUBE[0] / 2, 222, align=BOTTOM) - Cylinder(POST_TUBE[0] / 2 - POST_TUBE[1], 222, align=BOTTOM))
    count = MODEL["GUARD_POSTS"]
    for i in range(count):  # starts between two arms, so no post stands on a clip
        pieces.append(("Guard post", around(15 + i * 360 / count, post) - rings[0] - rings[1]))
    return pieces


# ---- What joins an arm to the bin, the guard and a float ----

def make_bracket():
    """Bolted to the collar of the bin. The arm is pushed in and locked with one screw."""
    plate = Pos(COLLAR + 4, 0, ARM_Z) * Box(24, 78, 44) & Pos(0, 0, ARM_Z) * Cylinder(COLLAR + 9, 44, align=MIDDLE)
    socket = bore(ARM[0] + 12, 44, COLLAR + 22, ARM_Z, "x")
    bracket = plate + socket - Pos(0, 0, ARM_Z) * Cylinder(COLLAR, 60, align=MIDDLE)
    bracket -= bore(ARM[0] + GAP, 44, COLLAR + 28, ARM_Z, "x")
    for y, z in BOLTS:
        bracket -= bore(5.4, 60, COLLAR, ARM_Z + z, "x", y)
    return bracket - bore(4.3, 60, COLLAR + 34, ARM_Z)


def make_clip():
    """Sits on an arm and holds the guard. The ring snaps in from above."""
    x, ring_z = S["GUARD_RADIUS"], -172
    clip = Pos(x, 0, ARM_Z - 14) * Box(18, 30, ring_z - ARM_Z + 16, align=BOTTOM)
    clip -= bore(ARM[0] + GAP, 40, x, ARM_Z, "x")
    clip -= Pos(0, 0, ring_z) * Torus(x, RING_TUBE[0] / 2 + GAP / 2)
    return clip - Pos(x, 0, ring_z) * Box(8, 40, 20, align=BOTTOM)


FD, MD = S["FLOAT_DISTANCE"], S["MOTOR_DISTANCE"]
MAST_Z = BOX_Z - 6 - 18


def make_foot():
    """Under each box: takes the arm, and a second tube for a motor or the anchor rope. The hole at the side is for the mast."""
    foot = Pos(FD, 0, BOX_Z - 6) * Box(80, 120, 6, align=BOTTOM)
    foot += Pos((FD - 16 + 500) / 2, 0, BOX_Z - 6 - FOOT_BLOCK) * Box(500 - FD + 16, 32, FOOT_BLOCK, align=BOTTOM)
    foot -= bore(ARM[0] + GAP, FOOT_BLOCK, FD, BOX_Z - 6 - FOOT_BLOCK / 2)
    foot -= bore(STRUT[0] + GAP, 80, MD, BOX_Z - FOOT_BLOCK / 2)
    foot -= bore(STRUT[0] + GAP, 44, 480, MAST_Z, "x")
    for x, y in FOOT_SCREWS:
        foot -= bore(4.3, 20, FD + x, BOX_Z, y=y)
    return foot


FOOT_SCREWS = [(x, y) for x in (-30, 30) for y in (-50, 50)]


def arm_path():
    return [(COLLAR + 8, ARM_Z), (S["GUARD_RADIUS"] + 30, ARM_Z), (FD, -80), (FD, BOX_Z - 7)]


# ---- Floats, boxes and panels ----

def make_float(holes):
    """Two halves around the arm. The middle is a 40 mm cylinder, above and below it is half a ball, flattened."""
    r, flat, high = S["FLOAT_RADIUS"], 20, S["FLOAT_RADIUS"] * 0.8
    with BuildSketch(Plane.XZ) as outline:
        with BuildLine():
            EllipticalCenterArc((0, flat), r, high, 0, arc_size=90)
            Line((0, flat + high), (0, -flat - high))
            EllipticalCenterArc((0, -flat), r, high, 270, arc_size=90)
            Line((r, -flat), (r, flat))
        make_face()
    body = Pos(FD, 0, 5) * revolve(outline.sketch, Axis.Z)
    for hole in holes:
        body -= hole
    return [split(body, Plane.XZ, keep=side) for side in (Keep.TOP, Keep.BOTTOM)]


def in_box(shape):
    """From box coordinates (long side on x) to the place on the arm."""
    return Pos(FD, 0, BOX_Z) * Rot(0, 0, 90) * shape


def screws(length, width):
    return [(x, y) for x in (-length / 2, 0, length / 2) for y in (-width / 2, width / 2)] + [(x, 0) for x in (-length / 2, length / 2)]


LID_SCREWS = screws(FLANGE[0] - 9, FLANGE[1] - 9)


def make_box():
    """Watertight: a rubber cord lies in the groove, and every screw is outside of it."""
    long, wide, high = BOX
    box = extrude(RectangleRounded(long, wide, 8), high)
    box += Pos(0, 0, high - FLANGE[2]) * extrude(RectangleRounded(FLANGE[0], FLANGE[1], 10), FLANGE[2])
    box -= Pos(0, 0, BOX_WALL) * extrude(RectangleRounded(long - 2 * BOX_WALL, wide - 2 * BOX_WALL, 5), high)
    ring = RectangleRounded(long + 2 * SEAL[0] - 2, wide + 2 * SEAL[0] - 2, 8) - RectangleRounded(long - 2, wide - 2, 6)
    box -= Pos(0, 0, high - SEAL[1]) * extrude(ring, SEAL[1])
    for x, y in LID_SCREWS:
        box -= Pos(x, y, high) * Cylinder(1.7, 20)
    for y, x in FOOT_SCREWS:
        box -= Pos(x, y, 0) * Cylinder(2.15, 20)
    return box - Pos(0, MD - FD, 0) * Cylinder(3, 20)      # cable of the motor, or the rope: filled with a gland


def make_lid():
    """Its four posts carry the panel and are cut at the angle of the panel."""
    lid = Pos(0, 0, BOX[2]) * extrude(RectangleRounded(FLANGE[0], FLANGE[1], 10), LID)
    under = Pos(0, 0, PANEL_Z - BOX_Z) * Rot(PANEL_TILT, 0, 0) * Pos(0, 0, -3) * Box(400, 300, 60, align=BOTTOM)
    for x in (-60, 60):
        for y in (-35, 35):
            lid += Pos(x, y, BOX[2]) * (Cylinder(6, 40, align=BOTTOM)) - under
            lid -= Pos(x, y, BOX[2] + LID + 10) * Cylinder(1.7, 18)
    for x, y in LID_SCREWS:
        lid -= Pos(x, y, BOX[2]) * Cylinder(2.15, 20)
    return lid


def make_panel():
    long, wide = S["PANEL_WIDTH"], S["PANEL_LENGTH"]
    place = Pos(0, 0, PANEL_Z - BOX_Z) * Rot(PANEL_TILT, 0, 0)
    return place * Box(long + 10, wide + 10, 6), place * Pos(0, 0, 3) * Box(long, wide, 3, align=BOTTOM)


# ---- Motors ----

MZ, DUCT = -S["MOTOR_DEPTH"], S["MOTOR_RING"]


def make_motor_ring():
    """Ring, motor holder and the socket for the strut in one piece."""
    def along(shape):
        return Pos(MD, 0, MZ) * Rot(90, 0, 0) * shape
    ring = along(Cylinder(DUCT + 5, 48)) + Pos(MD, 0, MZ + DUCT + 2) * Cylinder(12, 20, align=BOTTOM)
    ring -= along(Cylinder(DUCT, 60))
    holder = along(Pos(0, 0, -12) * Cylinder(19.5, 24))
    for i in range(3):
        holder += along(Rot(0, 0, 90 + 120 * i) * Pos(30, 0, -12) * Box(26, 3, 24))
    ring += holder - along(Cylinder(16.2, 80))
    ring -= bore(STRUT[0] + GAP, 40, MD, MZ + DUCT + 25)
    return ring - bore(3.3, 40, MD, MZ + DUCT + 14, "y")


def make_motor():
    turned = Pos(MD, 0, MZ) * Rot(90, 0, 0)
    shaft = turned * Pos(0, 0, 24) * Cylinder(2, 11, align=BOTTOM)
    motor = turned * Pos(0, 0, -6) * Cylinder(16, 60) + shaft
    propeller = turned * Pos(0, 0, 30) * Cylinder(9, 10) - shaft
    for i in range(3):
        propeller += turned * Rot(0, 0, 120 * i) * Pos(22, 0, 30) * Rot(25, 0, 0) * Box(32, 14, 2)
    return motor, propeller


# ---- The whole device ----

def build():
    """Every piece in its place, with the pump on and an empty bag."""
    pieces = [Piece("Bin", make_bin(), "plastic (HDPE)"),
              Piece("Rim ring", make_rim_ring(), "plastic (HDPE)", slides=True),
              Piece("Rim seal", make_rim_seal(), "rubber", slides=True),
              Piece("Bag hoop", Pos(0, 0, -100) * (Torus(HOOP[0], HOOP[1]) - Torus(HOOP[0], HOOP[1] - HOOP[2])), "aluminium", slides=True)]
    pieces += [Piece(f"Rim float, {name}", around(angle, make_rim_float()), "foam", slides=True) for angle, name in ARMS.items()]
    pieces += [Piece(name, shape, "aluminium") for name, shape in make_guard()]

    pump = Pos(0, 0, DEPTH + WALL) * Cylinder(75, 73, align=BOTTOM)
    outlet = around(270, bore(40, 170, 155, DEPTH + WALL + 33, "x")) - Pos(0, 0, DEPTH + WALL) * Cylinder(75, 73, align=BOTTOM)
    pieces += [Piece("Pump", pump, "bought", 0.8), Piece("Water outlet", outlet, "bought", 0.05)]

    bracket, clip, foot, box, lid = make_bracket(), make_clip(), make_foot(), in_box(make_box()), in_box(make_lid())
    arm, arm_solid = tube(arm_path(), ARM, ARM_BEND)
    strut, strut_solid = tube([(MD, MZ + DUCT + 6), (MD, BOX_Z - 1)], STRUT)
    guide, guide_solid = tube([(MD, -125), (MD, BOX_Z - 1)], STRUT)
    mast, mast_solid = tube([(459, MAST_Z), (565, MAST_Z), (565, 380), (486, 489)], STRUT, 35)
    sheet, panel = (in_box(shape) for shape in make_panel())
    motor_ring, (motor, propeller) = make_motor_ring(), make_motor()
    box_outside = in_box(extrude(RectangleRounded(BOX[0], BOX[1], 8), BOX[2]))
    battery = in_box(Pos(0, 0, BOX_WALL) * Box(130, 71, 33, align=BOTTOM))
    electronics = in_box(Pos(-44, 0, BOX_WALL) * Box(44, 74, 26, align=BOTTOM))
    winch = in_box(Pos(26, 12, BOX_WALL + 1) * Box(84, 50, 32, align=BOTTOM))

    for angle, carries in ARMS.items():
        camera = carries == "camera"
        second, second_solid = (guide, guide_solid) if camera else (strut, strut_solid)
        in_foam = [arm_solid, second_solid, foot, box_outside, bore(STRUT[0] + GAP, 44, 480, MAST_Z, "x")] + ([mast_solid] if camera else [])
        made = [("Arm bracket", bracket, "plastic (ASA, printed)"), ("Guard clip", clip, "plastic (ASA, printed)"),
                ("Foot", foot, "plastic (ASA, printed)"), ("Box", box, "plastic (ASA, printed)"), ("Lid", lid, "plastic (ASA, printed)"),
                ("Arm", arm, "aluminium"), ("Rope guide" if camera else "Motor strut", second, "aluminium"),
                ("Panel support", sheet, "twin-wall sheet")]
        made += [(f"Float half {side}", half, "foam") for side, half in zip("AB", make_float(in_foam))]
        bought = [("Solar panel", panel, 0.3)]
        if camera:
            x, z = (value * 100 for value in MODEL["EYE"][1:])
            made.append(("Camera mast", mast, "aluminium"))
            bought += [("Electronics with GPS and modem", electronics, 0.45), ("Winch", winch, 0.3),
                       ("Camera", Pos(x, 0, z + 22) * Box(40, 60, 30) - mast_solid, 0.15)]
        else:
            made.append(("Motor ring", motor_ring, "plastic (ASA, printed)"))
            bought += [("Battery", battery, 0.65), ("Motor", motor, 0.12), ("Propeller", propeller, 0.03)]
        pieces += [Piece(f"{name}, {carries}", around(angle, shape), material) for name, shape, material in made]
        pieces += [Piece(f"{name}, {carries}", around(angle, shape), "bought", kg) for name, shape, kg in bought]

    for piece in pieces:
        piece.shape.label = piece.name
        piece.shape.color = Color(*COLOURS[piece.material])
    return pieces


PRINTED = ("arm-bracket", "guard-clip", "foot", "box", "lid", "motor-ring")


def made_parts():
    """What has to be made, each once: for a printer or a workshop."""
    return {"arm-bracket": make_bracket(), "guard-clip": make_clip(), "foot": make_foot(), "box": make_box(), "lid": make_lid(),
            "motor-ring": make_motor_ring(), "bin": make_bin(), "rim-ring": make_rim_ring(), "rim-float": make_rim_float(),
            "rim-seal": make_rim_seal(), "arm": tube(arm_path(), ARM, ARM_BEND)[0]}
