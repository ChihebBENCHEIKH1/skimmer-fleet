"""Draws the dimensioned side section and top view: design/drawing.svg.

Run: python3 design/drawing.py
Every size comes from the 3D model, so the drawing always matches it.
"""
from math import atan2, cos, degrees, radians, sin

from sizes import ROOT, model_sizes

S = model_sizes()
SCALE = 62  # pixels per unit (10 cm)
R, WALL, TOP, DEPTH = S["BIN_RADIUS"], S["WALL"], S["BIN_TOP"], S["BIN_DEPTH"]
FD, FR, GR = S["FLOAT_DISTANCE"], S["FLOAT_RADIUS"], S["GUARD_RADIUS"]
PW, PL = S["PANEL_WIDTH"], S["PANEL_LENGTH"]
LIP, RIM_BOTTOM = S["RIM_DEPTH"], S["RIM_BOTTOM"]
FLOAT_LOW, FLOAT_HIGH, FLOAT_SPAN = S["RIM_FLOAT_BOTTOM"], S["RIM_FLOAT_TOP"], S["RIM_FLOAT_SPAN"]
MD, MZ, RING = S["MOTOR_DISTANCE"], -S["MOTOR_DEPTH"], S["MOTOR_RING"]
RING_HALF = .24  # half the length of the ring around a propeller
EYE_Y, EYE_Z = S["EYE"][1], S["EYE"][2]
ANGLES = (90, 210, 330)

out = []


class View:
    """Turns model units into pixels, with the origin of the view at (x0, y0)."""

    def __init__(self, x0, y0):
        self.x0, self.y0 = x0, y0

    def at(self, x, y):
        return self.x0 + x * SCALE, self.y0 - y * SCALE

    def shape(self, points, style):
        out.append(f'<polygon points="{" ".join("%.1f,%.1f" % self.at(*p) for p in points)}" {style}/>')

    def line(self, a, b, style='class="thin"'):
        (x1, y1), (x2, y2) = self.at(*a), self.at(*b)
        out.append(f'<line x1="{x1:.1f}" y1="{y1:.1f}" x2="{x2:.1f}" y2="{y2:.1f}" {style}/>')

    def circle(self, centre, radius, style):
        x, y = self.at(*centre)
        out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{radius * SCALE:.1f}" {style}/>')

    def text(self, where, words, anchor="middle", turn=0, style="note"):
        x, y = self.at(*where)
        out.append(f'<text x="{x:.1f}" y="{y:.1f}" text-anchor="{anchor}" class="{style}" transform="rotate({turn} {x:.1f} {y:.1f})">{words}</text>')

    def across(self, x1, x2, y, from_y, label="", style="mm"):
        """Horizontal dimension at height y, for edges at height from_y."""
        for x in (x1, x2):
            self.line((x, from_y), (x, y + (0.08 if y > from_y else -0.08)))
        self.line((x1, y), (x2, y), 'class="size"')
        self.text(((x1 + x2) / 2, y + 0.08), f"{label}{abs(x2 - x1) * 100:.0f}", style=style)

    def upright(self, y1, y2, x, from_x, label=""):
        """Vertical dimension at x, for edges at from_x."""
        for y in (y1, y2):
            self.line((from_x, y), (x + (0.08 if x > from_x else -0.08), y))
        self.line((x, y1), (x, y2), 'class="size"')
        self.text((x - 0.08, (y1 + y2) / 2), f"{label}{abs(y2 - y1) * 100:.0f}", turn=-90, style="mm")

    def pointer(self, target, where, words, anchor="start"):
        self.line(target, where)
        self.circle(target, 0.035, 'fill="#1d2b36"')
        self.text((where[0] + (0.08 if anchor == "start" else -0.08), where[1] - 0.05), words, anchor)


def side(v):
    """Section through the middle: front of the device on the left, camera on the right."""
    v.shape([(-4.3, 0), (6.2, 0), (6.2, -5.6), (-4.3, -5.6)], 'fill="#e4f1f6"')
    v.line((-4.3, 0), (6.2, 0), 'stroke="#2b87ad" stroke-width="2"')
    v.shape([(-R, -TOP), (-R, -DEPTH), (R, -DEPTH), (R, -TOP), (R - WALL, -TOP), (R - WALL, -DEPTH + WALL),
             (WALL - R, -DEPTH + WALL), (WALL - R, -TOP)], 'class="cut"')
    floor = -DEPTH + WALL
    v.shape([(-.75, floor), (.75, floor), (.75, floor + .58), (.6, floor + .73), (-.6, floor + .73), (-.75, floor + .58)], 'class="dark"')
    for sign in (-1, 1):
        v.shape([(sign * x, y) for x, y in ((R - .16, -RIM_BOTTOM), (R - .13, -RIM_BOTTOM), (R - .13, -LIP), (R - .16, -LIP))], 'class="rim"')
        v.line((sign * GR, .5), (sign * GR, -1.72), 'class="metal"')
    # The cut meets one rim float, on the camera side. The other two are in front of it.
    v.shape([(x, y) for x in (R - .13, R + .3) for y in ((-FLOAT_LOW, FLOAT_HIGH) if x < R else (FLOAT_HIGH, -FLOAT_LOW))], 'class="rim"')
    v.shape([(R - .16, -LIP), (R - .13, -LIP), (R - .13, FLOAT_HIGH), (R - .16, FLOAT_HIGH)], 'class="rim"')
    v.shape([(-R * .87, -FLOAT_LOW), (-R * .3, -FLOAT_LOW), (-R * .3, FLOAT_HIGH), (-R * .87, FLOAT_HIGH)], 'class="behind"')
    v.line((-GR, .5), (GR, .5), 'class="metal"')
    v.shape([(-1.38, -1), (-1.31, -1.9), (-1.2, -2.5), (-.75, -2.95), (0, -3.02), (.75, -2.95), (1.2, -2.5), (1.31, -1.9), (1.38, -1)], 'class="net"')
    v.line((-.7, -DEPTH + .43), (-2.4, -DEPTH + .43), 'stroke="#46525c" stroke-width="22"')

    def pod(y, solid):
        style = 'class="part"' if solid else 'class="behind"'
        points = [(FR * cos(radians(a)), FR * sin(radians(a)) * .8 + (.2 if a > 0 else -.2) + .05) for a in range(-90, 91, 10)]
        v.shape([(y + a, b) for a, b in points] + [(y - a, b) for a, b in reversed(points)], style)
    front = -FD * sin(radians(30))
    pod(front, False)
    v.shape([(front - .65, .97), (front + .65, .97), (front + .65, 1.39), (front - .65, 1.39)], 'class="behind"')
    motor = -MD * sin(radians(30))
    v.line((motor, -.9), (motor, MZ + RING), 'class="behind"')
    v.shape([(motor - RING_HALF, MZ - RING), (motor + RING_HALF, MZ - RING), (motor + RING_HALF, MZ + RING), (motor - RING_HALF, MZ + RING)], 'class="behind"')
    v.line((R + .1, -2), (GR, -1.78), 'class="metal"')
    v.line((GR, -1.78), (FD, -.6), 'class="metal"')
    v.line((FD, -.9), (FD, -2.1), 'class="rope"')
    pod(FD, True)
    v.shape([(FD - .45, .97), (FD + .45, .97), (FD + .45, 1.39), (FD - .45, 1.39)], 'class="part"')
    drop = PL / 2 * sin(radians(8))
    v.line((FD - PL / 2, 1.58 + drop), (FD + PL / 2, 1.58 - drop), 'stroke="#1f3f8f" stroke-width="7"')
    for a, b in (((FD + .9, .1), (FD + 1.45, 1.6)), ((FD + 1.45, 1.6), (FD + 1.3, 3.8)), ((FD + 1.3, 3.8), (EYE_Y + .25, EYE_Z + .15))):
        v.line(a, b, 'class="metal"')
    v.circle((EYE_Y + .1, EYE_Z), .22, 'class="dark"')
    target = S["EYE_TARGET"][1]
    middle = degrees(atan2(-EYE_Z, target - EYE_Y))
    for half in (-S["EYE_FIELD"] / 2, S["EYE_FIELD"] / 2):
        a = radians(middle + half)
        reach = min(EYE_Z / -sin(a), 7.5) if sin(a) < 0 else 7.5
        v.line((EYE_Y, EYE_Z), (EYE_Y + cos(a) * reach, EYE_Z + sin(a) * reach), 'class="sight"')

    for sign in (-1, 1):
        v.line((sign * 3.0, -.14), (sign * 2.08, -.14), 'class="flow"')
    v.line((0, -3.3), (0, -4.1), 'class="flow"')
    v.line((-2.45, -DEPTH + .43), (-3.2, -DEPTH + .43), 'class="flow"')

    v.across(-R, R, -5.95, -DEPTH, "Ø ")
    v.upright(-DEPTH, 0, -4.0, -R)
    v.upright(-DEPTH, -TOP, -3.5, -R)
    v.across(0, FD, 2.25, 1.6)
    v.across(FD - FR, FD + FR, -1.35, 0, "Ø ", "wet")
    v.upright(0, EYE_Z, 6.05, EYE_Y)
    v.pointer((R - .145, -.8), (2.75, -2.75), f"Floating rim, lip {LIP * 100:.0f} mm deep,")
    v.text((2.83, -3.05), f"slides {(TOP - FLOAT_LOW) * 100:.0f} mm in the bin", "start")
    v.pointer((1.0, -2.7), (2.75, -3.6), "Catch bag")
    v.pointer((.6, -DEPTH + .5), (2.75, -4.35), "Pump, 12 V 30 W")
    v.pointer((R - .3, -DEPTH + .1), (2.75, -4.95), "Water level sensor on the floor")
    v.text((FD, -2.38), "Rope to the anchor")
    v.line((motor - .1, MZ - RING), (-2.65, -2.5))
    v.text((-2.75, -2.72), "Two motors")
    v.text((-2.85, -DEPTH + .7), "Outlet")
    v.text((-4.2, .12), "Water", "start")
    v.text((EYE_Y - .5, EYE_Z + .12), "Camera", "end")
    v.text((0.6, 3.5), f"Camera view, {S['EYE_FIELD']}°", "start")


def top(v):
    for a in ANGLES:
        c, s = cos(radians(a)), sin(radians(a))
        v.line((c * (R + .1), s * (R + .1)), (c * FD, s * FD), 'class="metal"')
        v.circle((c * FD, s * FD), FR, 'class="part"')
        # along = outwards from the centre, wide = sideways
        corner = lambda along, wide: (c * (FD + along) - s * wide, s * (FD + along) + c * wide)
        v.shape([corner(PL / 2, -PW / 2), corner(PL / 2, PW / 2), corner(-PL / 2, PW / 2), corner(-PL / 2, -PW / 2)], 'class="solar"')
    v.circle((0, 0), R - .13, 'class="hole"')
    for a in ANGLES:
        arc = [radians(a - FLOAT_SPAN / 2 + FLOAT_SPAN * i / 20) for i in range(21)]
        v.shape([(radius * cos(b), radius * sin(b)) for radius, way in ((R - .13, 1), (R + .3, -1)) for b in arc[::way]], 'class="rim"')
    v.circle((0, 0), GR, 'class="metal"')
    for i in range(S["GUARD_POSTS"]):
        a = radians(i * 360 / S["GUARD_POSTS"])
        v.circle((GR * cos(a), GR * sin(a)), .07, 'class="dark"')
    v.circle((0, EYE_Y), .22, 'class="dark"')
    v.text((0, -.05), "Bag")
    v.pointer(((R + .1) * cos(radians(195)), (R + .1) * sin(radians(195))), (-2.75, 1.0), "Rim float", "end")
    v.text((0, FD - .35), "Camera and electronics", style="light")
    for a, name in ((210, "Battery A"), (330, "Battery B")):
        x, y = MD * cos(radians(a)), MD * sin(radians(a))
        v.text((x, y + .5), name, style="light")
        v.shape([(x - RING, y - RING_HALF), (x + RING, y - RING_HALF), (x + RING, y + RING_HALF), (x - RING, y + RING_HALF)], 'class="under"')
        v.text((x, y - .08), "Motor", style="light")

    v.across(-PW / 2, PW / 2, FD + PL / 2 + .35, FD + PL / 2)
    v.upright(FD - PL / 2, FD + PL / 2, 2.2, PW / 2)
    side_x = FD * cos(radians(30)) + PL / 2 * cos(radians(30)) + PW / 2 * sin(radians(30))
    low = -(FD * .5 + PL / 2 * .5 + PW / 2 * cos(radians(30)))
    v.across(-side_x, side_x, low - .5, low + .8)
    v.across(-GR, GR, low - .02, 0, "Guard Ø ")
    gap = 2 * GR * sin(radians(180 / S["GUARD_POSTS"])) - .07
    v.pointer((GR * cos(radians(45)), GR * sin(radians(45))), (2.7, 2.35), f"{gap * 100:.0f} mm between posts")
    v.text((-2.5, 2.35), "Three equal floats, 120° apart", "end")


def main():
    width, height = 1500, 860
    out.append(f'''<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {width} {height}" font-family="Helvetica, Arial, sans-serif">
<defs>
<marker id="a" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="8" markerHeight="8" orient="auto-start-reverse"><path d="M0,1.5 L10,5 L0,8.5 z" fill="#1d2b36"/></marker>
<marker id="f" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="5" markerHeight="5" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="#2b87ad"/></marker>
<marker id="r" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="5" markerHeight="5" orient="auto"><path d="M0,0 L10,5 L0,10 z" fill="#2e8b57"/></marker>
</defs>
<style>
text {{ fill: #1d2b36 }} .note {{ font-size: 14px }} .mm {{ font-size: 15px; font-weight: 600 }} .light {{ font-size: 14px; fill: #fff }}
.wet {{ font-size: 15px; font-weight: 600; paint-order: stroke; stroke: #e4f1f6; stroke-width: 7px }}
.title {{ font-size: 22px; font-weight: 600 }}
.thin {{ stroke: #6d7c88; stroke-width: .8 }} .size {{ stroke: #1d2b36; stroke-width: 1.1; marker-start: url(#a); marker-end: url(#a) }}
.cut {{ fill: #9fb0bb; stroke: #1d2b36; stroke-width: 1.3 }} .rim {{ fill: #f08a4b; stroke: #1d2b36; stroke-width: 1.3 }} .hole {{ fill: #fff; stroke: #1d2b36 }}
.dark {{ fill: #46525c; stroke: #1d2b36 }} .part {{ fill: #f4f6f7; stroke: #1d2b36; stroke-width: 1.3 }}
.behind {{ fill: none; stroke: #6d7c88; stroke-width: 1.1; stroke-dasharray: 6 4 }}
.under {{ fill: none; stroke: #fff; stroke-width: 1.1; stroke-dasharray: 6 4 }}
.rope {{ stroke: #2e8b57; stroke-width: 2.2; marker-end: url(#r) }}
.net {{ fill: none; stroke: #2e8b57; stroke-width: 2.2; stroke-dasharray: 3 3 }} .metal {{ fill: none; stroke: #7d8a94; stroke-width: 4 }}
.solar {{ fill: #1f3f8f; fill-opacity: .88; stroke: #1d2b36; stroke-width: 1.3 }}
.sight {{ stroke: #b3541e; stroke-width: 1.1; stroke-dasharray: 9 5 }} .flow {{ stroke: #2b87ad; stroke-width: 3; marker-end: url(#f) }}
</style>
<rect width="100%" height="100%" fill="#fff"/>
<text x="40" y="46" class="title">Side section</text><text x="810" y="46" class="title">Top view</text>
<text x="40" y="{height - 22}" class="note">Floating water cleaner, concept. Sizes in millimetres, read from model/build_cleaner.py. Rim shown with the pump on. Dashed: a front float and its motor, and the motors under the panels.</text>''')
    side(View(330, 400))
    top(View(1130, 465))
    out.append("</svg>")
    (ROOT / "design/drawing.svg").write_text("\n".join(out) + "\n")


if __name__ == "__main__":
    main()
