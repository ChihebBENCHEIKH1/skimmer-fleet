"""Asks the engineering model what a picture cannot answer: do the parts fit, does it float, can it be made?

Run: python cad/check.py        (needs cad/requirements.txt, takes about a minute)
"""
import sys
import tempfile
from dataclasses import replace
from math import atan, degrees, pi, sqrt
from pathlib import Path

from build123d import Align, Box, Part, Pos, export_step, import_step

import skimmer as cad

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "design"))
import budget  # noqa: E402

PRINTER = (220, 220, 250)     # millimetres, a common home printer
GAP_LENGTH = 0.11             # metres the ring reaches into the bin


def centre(shape):
    p = shape.center()
    return p.X, p.Y, p.Z


def under_water(shape, level=0.0):
    """The part of a shape below the water: what pushes it up."""
    box = shape.bounding_box()
    if box.max.Z <= level:
        return shape
    if box.min.Z >= level:
        return None
    return shape & Pos(0, 0, level) * Box(4000, 4000, 4000, align=(Align.CENTER, Align.CENTER, Align.MAX))


def collisions(pieces, others):
    """Pairs that take up the same space. Pieces that only touch are fine."""
    boxes = {id(p): p.shape.bounding_box() for p in [*pieces, *others]}
    found = []
    for i, a in enumerate(pieces):
        for b in others[i + 1:] if others is pieces else others:
            one, two = boxes[id(a)], boxes[id(b)]
            if any(getattr(one.max, k) <= getattr(two.min, k) or getattr(two.max, k) <= getattr(one.min, k) for k in "XYZ"):
                continue
            shared = a.shape & b.shape
            volume = shared.volume if shared else 0
            if volume > 1:  # cubic millimetres
                found.append(f"{a.name} / {b.name}: {volume:.0f} mm3")
    return found


def loose(pieces, reach=0.6):
    """Pieces that nothing holds: no chain of parts within [reach] millimetres leads from them to the bin."""
    boxes = [p.shape.bounding_box() for p in pieces]
    held, waiting = [], list(range(1, len(pieces)))   # the bin comes first
    new = [0]
    while new:
        a = new.pop()
        held.append(a)
        for b in list(waiting):
            one, two = boxes[a], boxes[b]
            near = all(getattr(one.max, k) + reach > getattr(two.min, k) and getattr(two.max, k) + reach > getattr(one.min, k) for k in "XYZ")
            if near and pieces[a].shape.distance_to(pieces[b].shape) <= reach:
                waiting.remove(b)
                new.append(b)
    return [pieces[i].name for i in waiting]


def float_height(pieces, extra_kg=0.0):
    """How far the device sinks below the line it was drawn at, and how it leans with [extra_kg] under the camera float."""
    kg = sum(p.weight for p in pieces)
    weight_at = [sum(p.weight * centre(p.shape)[k] for p in pieces) / kg for k in range(3)]
    wet = [w for w in (under_water(p.shape) for p in pieces) if w]
    litres = sum(w.volume for w in wet) / 1e6
    lift_at = [sum(w.volume * centre(w)[k] for w in wet) / 1e6 / litres for k in range(3)]
    r, d = cad.S["FLOAT_RADIUS"], cad.S["FLOAT_DISTANCE"]
    surface = 3 * pi * r ** 2
    sinks = (kg + extra_kg - litres) * 1e6 / surface
    # Upright means: when it leans, the water pushes it back harder than its weight pulls it over.
    stiffness = 3 * (pi * r ** 4 / 4 + pi * r ** 2 * d ** 2 / 2) / 1e6 + litres * lift_at[2] - kg * weight_at[2]
    lean = lambda extra: degrees(atan((kg * weight_at[1] - litres * lift_at[1] + extra * d) / stiffness))
    return kg, litres, sinks, stiffness / kg, lean(0), lean(extra_kg)


def rim_height(pieces, drop):
    """Depth of the lip when the water inside stands [drop] mm lower than the lake.

    The lower edge of the ring then gets less push from below, so the three floats sink deeper.
    """
    rim = [p for p in pieces if p.slides]
    kg = sum(p.weight for p in rim)
    litres = sum(w.volume for w in (under_water(p.shape) for p in rim) if w) / 1e6
    floats = 3 * cad.RIM_FLOAT_AREA
    return cad.S["RIM_DEPTH"] + ((kg - litres) * 1e6 + cad.RIM_EDGE_AREA * drop) / floats


def drop_while_pumping(pieces):
    """The level inside falls until the lip is deep enough to let in what the pump takes out."""
    start = rim_height(pieces, 0)
    return max(0, water_over_lip() - start) / (rim_height(pieces, 1) - start)


def leak(gap, drop):
    """Litres per second through an open gap around the ring, with friction."""
    area = 2 * pi * (cad.R - cad.WALL) * gap / 1e6
    losses = 1.5 + 0.03 * GAP_LENGTH / (2 * gap / 1000)
    return area * sqrt(2 * 9.81 * drop / 1000 / losses) * 1000


def water_over_lip():
    """Depth of the water that runs over the lip when the pump is on, between the floats."""
    length = 2 * pi * cad.RIM_IN / 1000 * (1 - 3 * cad.MODEL["RIM_FLOAT_SPAN"] / 360)
    return (budget.PUMP_LITRES_PER_S / 1000 / length / (0.6 * 2 / 3 * sqrt(2 * 9.81))) ** (2 / 3) * 1000


def step_comes_back(pieces):
    """Writes the assembly as STEP, reads it again and compares the volume of every piece."""
    with tempfile.TemporaryDirectory() as folder:
        file = str(Path(folder) / "skimmer.step")
        export_step(Part(label="Skimmer", children=[p.shape for p in pieces]), file)
        again = import_step(file)
        before, after = (sorted(s.volume for s in shapes) for shapes in ([x for p in pieces for x in p.shape.solids()], again.solids()))
        return len(before) == len(after) and all(abs(a - b) <= 1e-4 * a for a, b in zip(before, after))


def main():
    pieces = cad.build()
    fixed, rim = [p for p in pieces if not p.slides], [p for p in pieces if p.slides]
    hits = collisions(pieces, pieces)
    travel = budget.rise_at_stop + rim_height(pieces, budget.drop_at_stop) - cad.S["RIM_DEPTH"]
    for moved in (travel / 2, travel):
        lower = [replace(p, shape=Pos(0, 0, -moved) * p.shape) for p in rim]
        hits += [f"{hit} (bin {moved:.0f} mm higher)" for hit in collisions(lower, fixed)]

    kg, litres, sinks, stiffness, lean_anchored, lean_moving = float_height(fixed, budget.ANCHOR_KG)
    on_floats = sum(p.weight for p in fixed) - sum(w.volume for w in (under_water(p.shape) for p in fixed if "Float" not in p.name) if w) / 1e6
    first, last = rim_height(pieces, 0), rim_height(pieces, budget.drop_at_stop)
    pumping = drop_while_pumping(pieces)
    parts = cad.made_parts()
    printed = {name: sorted(parts[name].bounding_box().size) for name in cad.PRINTED}

    print(f"Pieces                        : {len(pieces)}, {sum(p.weight for p in pieces):.1f} kg with the bin and the rim")
    print(f"Weight on the three floats    : {on_floats:.1f} kg after what the water carries, budget.py assumes {budget.anchored_kg:.1f}")
    print(f"Floats sink                   : {sinks:+.0f} mm from the line they were drawn at, anchor up")
    print(f"Leans to the camera side      : {lean_anchored:.1f} degrees, {lean_moving:.1f} with the anchor up")
    print(f"Lip of the rim under water    : {first:.0f} mm at the start, {last:.0f} mm with a full bag")
    print(f"Water over the lip            : {water_over_lip():.0f} mm deep between the rim floats, with the level inside {pumping:.0f} mm lower")
    print(f"Open gap around the rim       : would let in {leak(3, 20):.1f} L/s, the pump moves {budget.PUMP_LITRES_PER_S:.1f}. So it has a seal")
    for hit in hits:
        print("Same space:", hit)
    hanging = loose(pieces)
    for name in hanging:
        print("Held by nothing:", name)

    checks = {
        "every part is one closed solid": all(len(p.solids()) == 1 and p.is_valid for p in parts.values()),
        "no two parts share the same space, over the whole travel of the rim": not hits,
        "every part is held by its neighbours": not hanging,
        "printed parts fit a home printer": all(a <= b for size in printed.values() for a, b in zip(size, sorted(PRINTER))),
        "it floats within 15 mm of the drawn line, anchor up": abs(sinks) <= 15,
        "it stays upright": stiffness > 0 and lean_moving < 5,
        "lip stays under water from the first minute to a full bag": 0 < first < last < 25,
        "a clean bag is not taken for a full one": pumping < budget.drop_at_limit / 2,
        "rim floats never go under": last - cad.S["RIM_DEPTH"] < cad.S["RIM_FLOAT_TOP"] - 10,
        "budget.py assumes enough weight": budget.anchored_kg >= on_floats,
        "the STEP file opens again with the same parts": step_comes_back(pieces),
    }
    for name, ok in checks.items():
        print("OK  " if ok else "FAIL", name)
    return all(checks.values())


if __name__ == "__main__":
    raise SystemExit(not main())
