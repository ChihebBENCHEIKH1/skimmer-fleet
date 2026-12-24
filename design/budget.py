"""Checks that the design adds up: power, weight, floating and moving.

Run: python3 design/budget.py
Sizes come from the 3D model, limits from the C code, motor and battery values from
the simulator and false alarms from the measured vision results, so they all stay
in step.
"""
import json
import re
from math import atan, degrees, pi, sqrt

from sizes import ROOT, model_sizes

size = {k: v / 10 for k, v in model_sizes().items() if isinstance(v, (int, float))}  # in metres


def numbers(path, pattern=r"#define (\w+)\s+([\d.]+)"):
    return {name: float(value) for name, value in re.findall(pattern, (ROOT / path).read_text())}


limit = numbers("firmware/pump_control.c") | numbers("firmware/move_control.c")
simulated = numbers("simulator/device.c")
lake = numbers("backend/src/main/kotlin/fleet/model/Lake.kt", r"const val (\w+) = (\d+)")

# Worst case: a wrong answer lasts as long as the leaf that caused it stays in view.
false_alarms = json.loads((ROOT / "vision/results.json").read_text())["test"]["false_alarms"]

# ---- Assumptions: replace with measurements ----
PUMP_W = simulated["PUMP_W"]             # 3,000 L/h pump at 12 V
PUMP_LITRES_PER_S = 3000 / 3600
CAMERA_BOARD_W = simulated["BOARD_W"]    # average, looking a few times a minute
MOTORS_W = simulated["MOTORS_W"]         # both motors, full power
SPEED = simulated["METRES_PER_S"]        # a slow walk
PUMP_SHARE = 0.10      # part of the day with trash in view
SUN_HOURS = 3.5        # full-sun hours per day, spring to autumn
USABLE = 0.70          # tilt, dirt, heat, charging losses
PANEL_W_PER_M2 = 180
BATTERY_WH = simulated["BATTERY_WH"]     # 12.8 V, 10 Ah LiFePO4
SHARED_KG = {"solar panels (flexible)": 1.2, "pump": 0.8, "arms and guard": 1.2, "boxes": 0.4}
BATTERY_FLOATS_KG = {"battery": 1.3, "motors": 0.3}                                   # two floats
CAMERA_FLOAT_KG = {"camera and electronics": 0.5, "winch": 0.3, "GPS and modem": 0.1}  # the third float
ANCHOR_KG = 1.0        # hangs under the camera float while moving, else lies on the ground
ANCHOR_HOLDS_N = 6     # before it drags through mud
WIND_AREA_M2 = 0.1     # what sticks out of the water
DRAG = 1.1             # for a blunt shape, in water and in wind
MOTOR_EFFICIENCY = 0.25  # small propellers, slow boat

always_on = PUMP_W * 24 * 10 / 12 + CAMERA_BOARD_W * 24
pump_share = PUMP_SHARE + (1 - PUMP_SHARE) * false_alarms
on_demand = PUMP_W * 24 * pump_share + CAMERA_BOARD_W * 24
panel_w = 3 * size["PANEL_WIDTH"] * size["PANEL_LENGTH"] * PANEL_W_PER_M2
solar_day = panel_w * SUN_HOURS * USABLE
most_false_alarms = max(0, ((solar_day - CAMERA_BOARD_W * 24) / (PUMP_W * 24) - PUMP_SHARE) / (1 - PUMP_SHARE))

r = size["FLOAT_RADIUS"]
floats_l = 3 * (4 / 3 * pi * r * r * 0.8 * r + pi * r * r * 0.04) * 1000
anchored_kg = sum((SHARED_KG | BATTERY_FLOATS_KG | CAMERA_FLOAT_KG).values())
moving_kg = anchored_kg + ANCHOR_KG

# How far the device leans when the camera float carries more than a battery float.
deeper_per_kg = 1 / (1000 * pi * r * r)
lever = size["FLOAT_DISTANCE"] * 1.5
extra_kg = sum(CAMERA_FLOAT_KG.values()) - sum(BATTERY_FLOATS_KG.values()) / 2
lean_anchored, lean_moving = (atan(kg * deeper_per_kg / lever) for kg in (extra_kg, extra_kg + ANCHOR_KG))
camera_float_kg = sum(SHARED_KG.values()) / 3 + sum(CAMERA_FLOAT_KG.values()) + ANCHOR_KG

# Moving: push the bin and the floats through the water, on battery alone.
front_m2 = 2 * size["BIN_RADIUS"] * size["BIN_DEPTH"] + 3 * (pi / 2 * r * 0.8 * r + 2 * r * 0.02)
motors_needed_w = 0.5 * 1000 * DRAG * front_m2 * SPEED ** 3 / MOTOR_EFFICIENCY
longest_trip_m = 2 * lake["RADIUS_METRES"]
wh_per_m = (MOTORS_W + CAMERA_BOARD_W) / SPEED / 3600
mv_per_wh = (simulated["FULL_MV"] - simulated["EMPTY_MV"]) / BATTERY_WH
arrives_mv = limit["MOVE_START_MV"] - longest_trip_m * wh_per_m * mv_per_wh
metres_per_day = max(0, solar_day - on_demand) / wh_per_m
anchor_wind = sqrt(ANCHOR_HOLDS_N / (0.5 * 1.2 * DRAG * WIND_AREA_M2))

# Lowering the water inside by h pushes the bin up: it displaces more than it holds.
inside_area = pi * (size["BIN_RADIUS"] - size["WALL"]) ** 2
rise_per_drop = inside_area / (3 * pi * r * r)
full_level = (size["BIN_DEPTH"] - size["WALL"]) * 1000
drop_at_limit = (full_level - limit["BLOCKED_LEVEL_MM"]) / (1 + rise_per_drop)
fall_mm_s = PUMP_LITRES_PER_S / inside_area
drop_at_stop = drop_at_limit + fall_mm_s * limit["BLOCKED_AFTER_MS"] / 1000 / (1 + rise_per_drop)
rise_at_stop = drop_at_stop * rise_per_drop
rim_travel = (size["BIN_TOP"] - size["RIM_FLOAT_BOTTOM"]) * 1000


def main():
    print(f"Energy, pump nearly always on : {always_on:4.0f} Wh/day, needs a {always_on / SUN_HOURS / USABLE:.0f} W panel")
    print(f"Energy, pump only for trash   : {on_demand:4.0f} Wh/day, needs a {on_demand / SUN_HOURS / USABLE:.0f} W panel")
    print(f"Three solar panels            : {panel_w:4.0f} W, {solar_day:.0f} Wh/day")
    print(f"False alarms                  : {false_alarms:4.1%} measured, solar allows up to {most_false_alarms:.1%}")
    print(f"Battery alone lasts           : {BATTERY_WH * 0.8 / on_demand:4.1f} days")
    print(f"Floats                        : {floats_l:4.1f} L, carry {floats_l / 2:.1f} kg half under water")
    print(f"Weight to carry               : {anchored_kg:4.1f} kg, {moving_kg:.1f} kg with the anchor up")
    print(f"Leans to the camera side      : {degrees(lean_anchored):4.1f} degrees, {degrees(lean_moving):.1f} with the anchor up")
    print(f"Bin rises                     : {rise_per_drop:4.2f} cm per cm of water drop inside")
    print(f"Rise when a full bag stops it : {rise_at_stop:4.0f} mm, rim can move {rim_travel:.0f} mm")
    print(f"Motors at {SPEED} m/s            : {motors_needed_w:4.0f} W needed, {MOTORS_W:.0f} W planned")
    print(f"Longest trip, {longest_trip_m:.0f} m           : {longest_trip_m / SPEED / 60:4.0f} min, {longest_trip_m * wh_per_m:.0f} Wh, from {limit['MOVE_START_MV'] / 1000:.2f} to {arrives_mv / 1000:.2f} V")
    print(f"Spare sun is enough for       : {metres_per_day:4.0f} m a day")
    print(f"Anchor holds in wind up to    : {anchor_wind * 3.6:4.0f} km/h")

    checks = {
        "solar covers a day": solar_day >= on_demand,
        "battery covers a day without sun": BATTERY_WH * 0.8 >= on_demand,
        "floats carry the weight, anchor up": floats_l / 2 >= moving_kg,
        "camera float stays above water, anchor up": floats_l / 3 >= camera_float_kg,
        "rim stays level while pumping": 2 * size["BIN_RADIUS"] * lean_anchored < size["RIM_DEPTH"],
        "rim keeps floating until the pump stops": rise_at_stop < rim_travel,
        "motors are strong enough": MOTORS_W >= motors_needed_w,
        "longest trip ends before the motors stop": arrives_mv > limit["MOVE_STOP_MV"],
        "longest trip fits in the time limit": longest_trip_m / SPEED * 1000 < limit["GIVE_UP_MS"],
        "simulator has the same sun": abs(simulated["SOLAR_WH_PER_DAY"] - solar_day) < 1,
    }
    for name, ok in checks.items():
        print("OK  " if ok else "FAIL", name)
    return all(checks.values())


if __name__ == "__main__":
    raise SystemExit(not main())
