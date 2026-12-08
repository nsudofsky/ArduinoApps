"""Where on the paper, in millimetres, and what angle each arm servo needs. Plain math, no LLM.

Five-bar arm, seen from above, standing BEHIND the robot:
    origin = halfway between the two arm-servo shafts, x to the RIGHT, y FORWARD (away from the robot).
    left shaft (-GAP/2, 0), right shaft (+GAP/2, 0); upper arms L1, lower arms L2, meeting at the pen.
    Elbows bend OUTWARD (left elbow to the left, right elbow to the right).

Inverse kinematics, for each servo M and pen P (two circles meeting):
    d = |P - M|,  base = direction from M to P,  a = acos((L1^2 + d^2 - L2^2) / (2 L1 d))
    left upper-arm angle = base + a     right upper-arm angle = base - a      (world degrees, 0 = +x)
Servo command = 90 + SIGN * (arm angle - HOME), with HOME = the arm's angle at servo 90
(the horns were put on at 90 with the arms pointing 45 deg outward-forward).
"""
import json
import math
from pathlib import Path

GAP, L1, L2 = 40.0, 60.0, 84.0          # mm: shaft spacing, upper arm, lower arm = elbow bolt to PEN CENTRE (both measured 2026-12-07 from a top-down photo; the pen sits ~4 mm past the 80 mm hole)
HOME = {"L": 135.0, "R": 45.0}           # world angle of each upper arm when its servo is at 90
SIGN = {"L": -1.0, "R": -1.0}            # -1: a bigger servo angle turns the arm CLOCKWISE from above (found from /grid, 2026-12-07)
TRIM = {"L": 0.0, "R": 0.0}              # degrees, fixes a horn that sits a spline tooth off
SERVO_MIN, SERVO_MAX = 5.0, 175.0

# Safe drawing zone (mm, x0, y0, x1, y1). Starts 64 mm out: the robot's box reaches ~54 mm in front of
# the shafts and the pen hit it there (squashed the near row, 2026-12-07). Widest area that keeps the
# servos 10+ deg from their stops and the arm short of full stretch, 50 mm deep (two rows of small).
DRAW_AREA = (-54.0, 64.0, 54.0, 114.0)
GAP_MM = 3.0                             # doodles must stay this far apart
SIZES = {"small": 23.0, "medium": 32.0, "large": 48.0}   # mm, the doodle's box side
SEGMENT = 1.0                            # mm: lines are cut into pieces this long (the arm isn't linear)

DRAWINGS = Path(__file__).with_name("drawings")


def load(subject, which=0):
    """Strokes of a drawing in its 0..1 box (y down, like Quick, Draw!): [[[x, y], ...], ...]."""
    doodles = json.loads((DRAWINGS / f"{subject.replace(' ', '_')}.json").read_text())["doodles"]
    return doodles[which % len(doodles)]


def box(where, size):
    """(left, top, side) in mm of a doodle's square at a named spot. 'top' = far from the robot."""
    s = SIZES[size]
    x0, y0, x1, y1 = DRAW_AREA
    col = 0 if "left" in where else 2 if "right" in where else 1
    row = 0 if "top" in where else 2 if "bottom" in where else 1
    return x0 + ((x1 - x0) - s) * col / 2, y1 - ((y1 - y0) - s) * row / 2, s


def overlaps(a, b):
    """Do two boxes (left, top, side) come closer than GAP_MM?"""
    (la, ta, sa), (lb, tb, sb) = a, b
    return not (la + sa + GAP_MM <= lb or lb + sb + GAP_MM <= la or
                ta - sa - GAP_MM >= tb or tb - sb - GAP_MM >= ta)


# The robot picks every spot itself: the row nearest the robot ("bottom") first, middle then sides,
# then the far row. (The area already sits as close to the base as the servos can safely reach.)
FREE_ORDER = ["bottom", "bottom_left", "bottom_right", "top", "top_left", "top_right", "center", "left", "right"]


def place(subject, where="center", size="medium", which=0):
    """The drawing as strokes in paper millimetres."""
    left, top, s = box(where, size)
    return [[(left + x * s, top - y * s) for x, y in stroke] for stroke in load(subject, which)]


def inside(strokes):
    x0, y0, x1, y1 = DRAW_AREA
    return all(x0 - 1e-6 <= x <= x1 + 1e-6 and y0 - 1e-6 <= y <= y1 + 1e-6 for stroke in strokes for x, y in stroke)


def path_length(strokes):
    return sum(math.dist(a, b) for stroke in strokes for a, b in zip(stroke, stroke[1:]))


def arm_angles(x, y):
    """World angles (deg) of the left and right upper arms for the pen at (x, y)."""
    out = {}
    for side, mx in (("L", -GAP / 2), ("R", GAP / 2)):
        dx, dy = x - mx, y
        d = math.hypot(dx, dy)
        if not abs(L1 - L2) < d < L1 + L2:
            raise ValueError(f"({x:.0f}, {y:.0f}) mm is out of the arm's reach")
        a = math.degrees(math.acos((L1 ** 2 + d ** 2 - L2 ** 2) / (2 * L1 * d)))
        base = math.degrees(math.atan2(dy, dx))
        out[side] = base + a if side == "L" else base - a
    return out["L"], out["R"]


def servo_angles(x, y):
    """Servo commands (deg, 0..180) for the left and right arm servos."""
    wl, wr = arm_angles(x, y)
    sl = 90 + SIGN["L"] * (wl - HOME["L"]) + TRIM["L"]
    sr = 90 + SIGN["R"] * (wr - HOME["R"]) + TRIM["R"]
    for s in (sl, sr):
        if not SERVO_MIN <= s <= SERVO_MAX:
            raise ValueError(f"({x:.0f}, {y:.0f}) mm needs a servo at {s:.0f} deg")
    return sl, sr


def segments(strokes, step=SEGMENT):
    """Cut every line into step-mm pieces, so straight lines stay straight."""
    out = []
    for stroke in strokes:
        pts = [stroke[0]]
        for a, b in zip(stroke, stroke[1:]):
            n = max(1, math.ceil(math.dist(a, b) / step))
            pts += [(a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n) for k in range(1, n + 1)]
        out.append(pts)
    return out


def home_xy():
    """Where the pen is with both servos at 90."""
    ml, mr = (-GAP / 2, 0.0), (GAP / 2, 0.0)
    el = (ml[0] + L1 * math.cos(math.radians(HOME["L"])), L1 * math.sin(math.radians(HOME["L"])))
    er = (mr[0] + L1 * math.cos(math.radians(HOME["R"])), L1 * math.sin(math.radians(HOME["R"])))
    mid = ((el[0] + er[0]) / 2, (el[1] + er[1]) / 2)
    half = math.dist(el, er) / 2
    h = math.sqrt(L2 ** 2 - half ** 2)
    ux, uy = (er[0] - el[0]) / (2 * half), (er[1] - el[1]) / (2 * half)
    return mid[0] - uy * h, mid[1] + ux * h


def matrix_bits(subject, cols=13, rows=8):
    """A tiny preview of the doodle for the 13x8 LED matrix: 104 '0'/'1' characters, row by row."""
    grid = [[0] * cols for _ in range(rows)]
    scale = rows - 1
    off = (cols - rows) // 2
    for stroke in segments([[(x * 100, y * 100) for x, y in s] for s in load(subject)], step=2):
        for x, y in stroke:
            grid[round(y / 100 * scale)][off + round(x / 100 * scale)] = 1
    return "".join(str(v) for row in grid for v in row)
