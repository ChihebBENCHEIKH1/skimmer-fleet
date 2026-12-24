"""Draws the workshop sheet of one part, the bracket that joins an arm to the bin: cad/arm-bracket.svg.

Run: python cad/sheet.py
The lines and the sizes both come from the engineering model, so they cannot disagree.
"""
from math import cos, radians, sin
from pathlib import Path

import numpy as np
from build123d import Align, Axis, Box, GeomType, Plane, Pos

import skimmer as cad

SCALE = 5.2                  # pixels for each millimetre
PLATE, HOLES = (78, 44, 9), (56, 28)
MIDDLE_X = cad.COLLAR + 22   # of the bracket, along the arm
out = []


def points_of(edge):
    steps = 2 if edge.geom_type == GeomType.LINE else max(12, int(edge.length))
    return [((edge @ t).X, (edge @ t).Y) for t in np.linspace(0, 1, steps)]


class View:
    """Millimetres to pixels, with the middle of the view at (x0, y0)."""

    def __init__(self, x0, y0):
        self.x0, self.y0 = x0, y0

    def at(self, x, y):
        return self.x0 + x * SCALE, self.y0 - y * SCALE

    def path(self, points, style):
        out.append(f'<path d="M{" L".join("%.1f,%.1f" % self.at(*p) for p in points)}" class="{style}"/>')

    def edges(self, shape, eye, up, hidden=True):
        seen, behind = shape.drawing_view(eye, up, (MIDDLE_X, 0, cad.ARM_Z))
        for edge in behind if hidden else []:
            self.path(points_of(edge), "hidden")
        for edge in seen:
            self.path(points_of(edge), "edge")

    def text(self, x, y, words, anchor="middle", turn=0, style="mm"):
        a, b = self.at(x, y)
        out.append(f'<text x="{a:.1f}" y="{b:.1f}" text-anchor="{anchor}" class="{style}" transform="rotate({turn} {a:.1f} {b:.1f})">{words}</text>')

    def across(self, x1, x2, y, from_y, words=None):
        """A horizontal size at height y, for edges at height from_y."""
        for x in (x1, x2):
            self.path([(x, from_y), (x, y + (1 if y > from_y else -1))], "thin")
        self.path([(x1, y), (x2, y)], "size")
        self.text((x1 + x2) / 2, y + 1.2, words or f"{abs(x2 - x1):g}")

    def upright(self, y1, y2, x, from_x, words=None):
        for y in (y1, y2):
            self.path([(from_x, y), (x + (1 if x > from_x else -1), y)], "thin")
        self.path([(x, y1), (x, y2)], "size")
        self.text(x - 1.2, (y1 + y2) / 2, words or f"{abs(y2 - y1):g}", turn=-90)

    def pointer(self, target, where, words, anchor="start"):
        self.path([where, target], "arrow")
        self.text(where[0] + (1 if anchor == "start" else -1), where[1] - 1, words, anchor)


def front(v, part):
    """Seen from the float, along the arm."""
    v.edges(part, (1000, 0, cad.ARM_Z), (0, 0, 1))
    v.path([(0, 27), (0, -27)], "middle")
    v.path([(-44, 0), (44, 0)], "middle")
    for y, z in cad.BOLTS:
        v.path([(y - 5, z), (y + 5, z)], "middle")
        v.path([(y, z - 5), (y, z + 5)], "middle")
    for z in (27, -27):
        v.path([(0, z), (6, z)], "arrow")
        v.text(-3, z - 1, "A", style="view")
    wide, high, _ = PLATE
    v.across(-wide / 2, wide / 2, -34, -high / 2)
    v.across(-HOLES[0] / 2, HOLES[0] / 2, 32, HOLES[1] / 2 + 5)
    v.upright(-high / 2, high / 2, -46, -wide / 2)
    v.upright(-HOLES[1] / 2, HOLES[1] / 2, 48, HOLES[0] / 2 + 5)
    a = radians(135)
    v.pointer((HOLES[0] / 2 + 2.7 * cos(radians(60)), HOLES[1] / 2 + 2.7 * sin(radians(60))), (34, 27), "4 × Ø 5.4")
    v.pointer((16 * cos(a), 16 * sin(a)), (-10, 25), "Ø 32", "end")


def section(v, part):
    """Cut along the arm. Outwards is to the right."""
    half = part & Pos(0, 0, 0) * Box(4000, 4000, 4000, align=(Align.CENTER, Align.MIN, Align.CENTER))
    for face in half.faces().filter_by(Axis.Y):
        if abs(face.center().Y) < 0.01:
            loops = []
            for wire in [face.outer_wire(), *face.inner_wires()]:
                corners = [(p.X - MIDDLE_X, p.Z - cad.ARM_Z) for p in (wire @ t for t in np.linspace(0, 1, 400))]
                loops.append("M" + " L".join("%.1f,%.1f" % v.at(*c) for c in corners) + " Z")
            out.append(f'<path d="{" ".join(loops)}" class="cut"/>')
    v.edges(half, (MIDDLE_X, -1000, cad.ARM_Z), (0, 0, 1), hidden=False)
    v.path([(-30, 0), (28, 0)], "middle")
    screw, bore = cad.COLLAR + 34 - MIDDLE_X, (cad.ARM[0] + cad.GAP) / 2
    v.path([(screw, 20), (screw, -20)], "middle")
    inside = cad.COLLAR - MIDDLE_X
    v.across(inside, inside + 44, -34, -16)
    v.across(inside, screw, -27, -17)
    v.across(inside, inside + PLATE[2], 32, 22)
    v.upright(-bore, bore, 31, 22, f"Ø {bore * 2:g}")
    v.pointer((screw + 2.15, 14), (18, 24), "Ø 4.3 through")
    v.pointer((inside + 3, 5), (-32, 14), "6 left", "end")


def above(v, part):
    """Seen from above. The bin is at the top of the picture."""
    v.edges(part, (MIDDLE_X, 0, 1000), (-1, 0, 0))
    v.path([(0, 27), (0, -26)], "middle")
    turn = radians(8)
    v.pointer((-cad.COLLAR * sin(turn), 22 + cad.COLLAR * (1 - cos(turn))), (-24, 32), f"R {cad.COLLAR:g}, as the collar of the bin")


def main():
    part = cad.make_bracket()
    grams = part.volume / 1000 * cad.GRAMS["plastic (ASA, printed)"]
    size = part.bounding_box().size
    assert (round(size.Y), round(size.Z)) == PLATE[:2] and cad.BOLTS[3] == (HOLES[0] / 2, HOLES[1] / 2), "the sheet is older than the bracket"
    out.append('''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 1500 900" font-family="Helvetica, Arial, sans-serif">
<defs>
<marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse"><path d="M0,1.5 L10,5 L0,8.5 z" style="fill: #1d2b36"/></marker>
<pattern id="h" width="9" height="9" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="9" height="9" fill="#fde7da"/><line x1="0" y1="0" x2="0" y2="9" stroke="#b3541e" stroke-width="1.4"/></pattern>
</defs>
<style>
text { fill: #1d2b36 } path { fill: none; stroke-linecap: round; stroke-linejoin: round }
.mm { font-size: 16px; font-weight: 600 } .view { font-size: 18px; font-weight: 600 } .note { font-size: 15px } .title { font-size: 24px; font-weight: 600 }
.edge { stroke: #1d2b36; stroke-width: 2 } .hidden { stroke: #6d7c88; stroke-width: 1; stroke-dasharray: 6 4 }
.cut { fill: url(#h); fill-rule: evenodd; stroke: #1d2b36; stroke-width: 2 }
.thin { stroke: #6d7c88; stroke-width: .8 } .middle { stroke: #b3541e; stroke-width: .9; stroke-dasharray: 14 4 3 4 }
.size { stroke: #1d2b36; stroke-width: 1.1; marker-start: url(#a); marker-end: url(#a) } .arrow { stroke: #1d2b36; stroke-width: 1.1; marker-end: url(#a) }
.frame { stroke: #1d2b36; stroke-width: 1.6 }
</style>
<rect width="100%" height="100%" fill="#fff"/><path d="M20,20 H1480 V880 H20 Z" class="frame"/>''')
    one, two, three, four = View(330, 270), View(830, 270), View(330, 700), View(1300, 300)
    front(one, part)
    section(two, part)
    above(three, part)
    four.edges(part, (1000, -700, 500), (0, 0, 1), hidden=False)
    one.text(0, 44, "From the float", style="view")
    two.text(0, 44, "Section A-A", style="view")
    three.text(0, 38, "From above", style="view")
    left, high = 720, 640
    rows = [("Part", f"Arm bracket, {cad.PRINTED[0]}.step"), ("Needed", "3, one for each arm"), ("Material", "ASA, printed in 3D"),
            ("Weight", f"{grams:.0f} g if printed solid"), ("Fit", f"Tube of {cad.ARM[0]} mm, hole {cad.GAP} mm wider. Print one and try it first"),
            ("Joined with", "4 M5 screws in the collar of the bin, 1 M4 screw through the arm")]
    out.append(f'<path d="M{left},{high} H1480 M{left},{high} V880" class="frame"/>')
    for i, (name, value) in enumerate(rows):
        y = high + 36 + i * 32
        out.append(f'<text x="{left + 20}" y="{y}" class="mm">{name}</text><text x="{left + 140}" y="{y}" class="note">{value}</text>')
        out.append(f'<path d="M{left},{y + 11} H1480" class="thin"/>')
    out.append(f'<text x="{left + 20}" y="{high + 228}" class="note">Skimmer, concept. Sizes in millimetres, first-angle views. Drawn by cad/sheet.py.</text></svg>')
    (Path(__file__).resolve().parent / "arm-bracket.svg").write_text("\n".join(out) + "\n")


if __name__ == "__main__":
    main()
