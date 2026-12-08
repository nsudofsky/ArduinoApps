"""Draws cad/arm_sketch.png: top view, side views (pen down / up) and the pen joint, sizes in mm."""
import math
from pathlib import Path
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle, Circle, FancyArrowPatch

GAP, L1, L2 = 28, 60, 80
ARM, SERVO, LIFT, PLATE, BASE, PEN, IMU = "#d9822b", "#3b6fb6", "#7a5ab8", "#cfe0f5", "#eeeeee", "#c0392b", "#2e9e6b"


def elbow(m, p, outward):
    dx, dy = p[0] - m[0], p[1] - m[1]; d = math.hypot(dx, dy)
    a = (L1**2 - L2**2 + d**2) / (2 * d); h = math.sqrt(L1**2 - a**2)
    mx, my = m[0] + a * dx / d, m[1] + a * dy / d
    c = [(mx + h * dy / d, my - h * dx / d), (mx - h * dy / d, my + h * dx / d)]
    return min(c) if outward < 0 else max(c)


def dim(ax, a, b, text, off=(0, 0), color="k"):
    ax.add_patch(FancyArrowPatch(a, b, arrowstyle="<->", mutation_scale=10, color=color, lw=1))
    ax.text((a[0] + b[0]) / 2 + off[0], (a[1] + b[1]) / 2 + off[1], text, ha="center", va="center",
            fontsize=9, color=color, bbox=dict(fc="white", ec="none", pad=1))


fig = plt.figure(figsize=(16, 12))
fig.suptitle("SG90 drawing arm (five-bar linkage)   ·   all sizes in mm", fontsize=15, weight="bold")

# ---------------- top view ----------------
ax = fig.add_axes([0.01, 0.03, 0.47, 0.88]); ax.set_title("TOP VIEW (looking down at the table)", fontsize=12, weight="bold")
ax.add_patch(Rectangle((-50, -55), 122, 70, fc=BASE, ec="k", lw=1.5))
ax.text(-47, -50, "BASE PLATE  122 × 70 × 4", fontsize=9, va="top")
ax.add_patch(Rectangle((-35, -50), 70, 45, fc=PLATE, ec=SERVO, lw=1.5))
ax.text(0, -46, "TILT PLATE  70 × 45 × 4", fontsize=9, ha="center", va="top", color=SERVO)
ax.plot([-35, 35], [-55, -55], color="k", lw=4); ax.text(0, -58, "hinge along the back edge (M3 bolt or tape)", ha="center", fontsize=9, va="bottom")
ML, MR = (-GAP / 2, -20), (GAP / 2, -20)
for m in (ML, MR):
    ax.add_patch(Rectangle((m[0] - 6.25, m[1] - 17), 12.5, 23, fc=SERVO, ec="k", alpha=.85))
    ax.add_patch(Circle(m, 2.5, fc="white", ec="k", zorder=5))
ax.text(-GAP / 2 - 9, -31, "arm\nSG90", color=SERVO, fontsize=9, ha="right", va="center")
ax.text(GAP / 2 + 9, -31, "arm\nSG90", color=SERVO, fontsize=9, ha="left", va="center")
dim(ax, (ML[0], -40), (MR[0], -40), "28")
ax.add_patch(Rectangle((40, -27), 23, 13, fc=LIFT, ec="k", alpha=.9, zorder=4))
ax.text(51.5, -20.5, "lift SG90\non its side", color="white", fontsize=7.5, ha="center", va="center", weight="bold", zorder=5)
ax.add_patch(Rectangle((44, -14), 5, 4, fc="#555", zorder=5))                      # shaft, pointing to the front
ax.plot([46.5, 22], [-8, -8], color=LIFT, lw=5, solid_capstyle="round", zorder=6)   # lever, reaching in under the plate
ax.plot([22, 35], [-8, -8], color="white", lw=1, ls=":", zorder=7)
ax.text(52, -4, "shaft points to the FRONT;\nlever reaches LEFT, under the\nplate's front-right corner", fontsize=8, color=LIFT, va="top")
ax.text(60, -32, "side holder\n(2 small walls)", fontsize=7.5, ha="center", va="bottom", color="#555")
ax.plot([39, 39], [-29, -12], color="#555", lw=2); ax.plot([64, 64], [-29, -12], color="#555", lw=2)
pen = (0, 105)
eL, eR = elbow(ML, pen, -1), elbow(MR, pen, +1)
for m, e in ((ML, eL), (MR, eR)):
    ax.plot([m[0], e[0]], [m[1], e[1]], color=ARM, lw=8, solid_capstyle="round", zorder=3)
    ax.plot([e[0], pen[0]], [e[1], pen[1]], color=ARM, lw=6, solid_capstyle="round", alpha=.75, zorder=2)
    ax.add_patch(Circle(e, 3, fc="white", ec="k", zorder=6))
ax.text(eL[0] - 14, (ML[1] + eL[1]) / 2 + 8, "upper arm\n60", color=ARM, ha="right", fontsize=10, weight="bold")
ax.text(eR[0] + 8, eR[1] - 2, "upper arm\n60", color=ARM, ha="left", fontsize=10, weight="bold")
ax.text((eL[0] + pen[0]) / 2 - 10, (eL[1] + pen[1]) / 2, "lower arm\n80", color=ARM, ha="right", fontsize=10, weight="bold")
ax.text((eR[0] + pen[0]) / 2 + 10, (eR[1] + pen[1]) / 2, "lower arm\n80", color=ARM, ha="left", fontsize=10, weight="bold")
ax.text(eL[0] - 5, eL[1] + 6, "elbow\n(M3 bolt)", fontsize=8, ha="right")
ax.add_patch(Rectangle((8, 84), 16, 12, fc=IMU, ec="k", zorder=4)); ax.text(26, 90, "MPU-6050\non a lower arm", fontsize=8, color=IMU, va="center")
ax.add_patch(Circle(pen, 6, fc="white", ec=PEN, lw=2.5, zorder=7)); ax.add_patch(Circle(pen, 2, fc=PEN, zorder=8))
ax.text(0, 116, "PEN JOINT: pen points straight down", ha="center", color=PEN, fontsize=10, weight="bold")
ax.add_patch(Rectangle((-80, 75), 160, 70, fc="none", ec="#999", ls="--"))
ax.text(-78, 143, "drawing area on the paper (about 160 × 70 at full reach)", fontsize=8, color="#777", va="bottom")
ax.text(0, 152, "FRONT  (you)", ha="center", fontsize=10, weight="bold")
ax.set_xlim(-95, 100); ax.set_ylim(160, -68); ax.set_aspect("equal"); ax.axis("off")

# ---------------- side views ----------------
def side(ax, up):
    ax.set_title("SIDE VIEW  ·  PEN " + ("UP" if up else "DOWN"), fontsize=12, weight="bold", color=PEN if up else "k")
    ax.add_patch(Rectangle((0, 0), 100, 4, fc=BASE, ec="k"))
    ax.plot([-5, 230], [-1, -1], color="#bbb", lw=3); ax.text(225, -3, "paper", fontsize=8, color="#888", ha="right", va="top")
    ang = math.radians(3.2 if up else 0)
    rot = lambda x, y: (6 + (x - 6) * math.cos(ang) - (y - 10) * math.sin(ang), 10 + (x - 6) * math.sin(ang) + (y - 10) * math.cos(ang))
    plate = [rot(6, 8), rot(76, 8), rot(76, 12), rot(6, 12)]
    ax.fill(*zip(*plate), fc=PLATE, ec=SERVO, lw=1.5)
    sv = [rot(30, 12), rot(43, 12), rot(43, 35), rot(30, 35)]; ax.fill(*zip(*sv), fc=SERVO, ec="k")
    a0, a1 = rot(36, 36), rot(205, 36)
    ax.plot([a0[0], a1[0]], [a0[1], a1[1]], color=ARM, lw=6, solid_capstyle="round")
    p0, p1 = rot(205, 46), rot(205, 6)
    ax.plot([p0[0], p1[0]], [p0[1], p1[1]], color=PEN, lw=7, solid_capstyle="butt")
    ax.add_patch(Circle((6, 8), 2.5, fc="k")); ax.text(6, 15, "hinge", ha="center", fontsize=8)
    tip = (70, 8.6 + (4 if up else 0))
    ax.plot([58, tip[0]], [7, tip[1]] if up else [7.6, 7.6], color=LIFT, lw=4, solid_capstyle="round")
    ax.add_patch(Circle((58, 7), 1.8, fc="#555"))
    ax.text(58, -4, "lift lever (its servo sits beside the plate)", fontsize=7.5, color=LIFT, va="top", ha="center")
    ax.text(120, a1[1] + 6, "arms", color=ARM, fontsize=9)
    ax.text(p1[0] + 6, p1[1], "pen tip " + ("lifted ~4 mm" if up else "on the paper"), fontsize=9, color=PEN, va="center")
    if up:
        ax.annotate("lever swings up ~15°,\nlifts the plate's front ~4 mm", (70, 13), (95, 28), fontsize=8, color=LIFT, arrowprops=dict(arrowstyle="->", color=LIFT))
    else:
        ax.text(90, 22, "plate rests flat,\npen sits on paper by its own weight", fontsize=8)
    ax.set_xlim(-8, 260); ax.set_ylim(-8, 58); ax.set_aspect("equal"); ax.axis("off")

side(fig.add_axes([0.5, 0.71, 0.48, 0.2]), up=False)
side(fig.add_axes([0.5, 0.52, 0.48, 0.2]), up=True)


def front(ax, up):
    ax.set_title("FRONT VIEW  ·  " + ("PEN UP" if up else "PEN DOWN"), fontsize=11, weight="bold", color=PEN if up else "k")
    ax.add_patch(Rectangle((-50, 0), 122, 4, fc=BASE, ec="k"))
    lift = 4 if up else 0
    tilt = math.atan2(lift * 0.35, 70)                          # front edge rises a bit more on the lever side
    y0 = 8 + lift * 0.8
    ax.fill([-35, 35, 35, -35], [y0 - tilt * 35 * 0 - 0, y0 + lift * 0.25, y0 + 4 + lift * 0.25, y0 + 4], fc=PLATE, ec=SERVO, lw=1.5)
    for x in (-GAP / 2, GAP / 2):
        ax.add_patch(Rectangle((x - 6, y0 + 4 + (lift * 0.1 if x > 0 else 0)), 12, 22, fc=SERVO, ec="k"))
    ax.add_patch(Rectangle((40, 4), 23, 22, fc=LIFT, ec="k", alpha=.9)); ax.text(51.5, 18, "lift\nSG90", color="white", fontsize=8, ha="center", va="center", weight="bold")
    shaft = (46.5, 9)
    a = math.radians(15 if up else 0)
    tip = (shaft[0] - 24 * math.cos(a), shaft[1] + 24 * math.sin(a))
    ax.plot([shaft[0], tip[0]], [shaft[1], tip[1]], color=LIFT, lw=5, solid_capstyle="round", zorder=5)
    ax.add_patch(Circle(shaft, 2.2, fc="#555", zorder=6))
    if up:
        ax.annotate("servo turns ~15°:\nlever tip lifts the plate", tip, (-20, 38), fontsize=8, color=LIFT, arrowprops=dict(arrowstyle="->", color=LIFT))
    else:
        ax.text(-30, 36, "lever lies flat under the plate;\nplate rests on the base", fontsize=8)
    ax.set_xlim(-55, 80); ax.set_ylim(-3, 48); ax.set_aspect("equal"); ax.axis("off")


front(fig.add_axes([0.5, 0.3, 0.24, 0.22]), up=False)
front(fig.add_axes([0.75, 0.3, 0.24, 0.22]), up=True)

# ---------------- pen joint ----------------
ax = fig.add_axes([0.52, 0.02, 0.2, 0.26]); ax.set_title("PEN JOINT (cut through)", fontsize=12, weight="bold")
ax.add_patch(Rectangle((-4, -6), 8, 46, fc=PEN, alpha=.9)); ax.text(0, 42, "pen", ha="center", color=PEN, fontsize=9)
for y, lbl in ((24, "lower arm L (ring)"), (14, "lower arm R (ring)")):
    ax.add_patch(Rectangle((-26, y), 20, 6, fc=ARM, ec="k")); ax.add_patch(Rectangle((6, y), 20, 6, fc=ARM, ec="k"))
    ax.text(28, y + 3, lbl, fontsize=8, va="center")
ax.add_patch(Rectangle((-6, 6), 2, 28, fc="#999")); ax.add_patch(Rectangle((4, 6), 2, 28, fc="#999"))
ax.add_patch(Rectangle((-9, 32), 18, 2, fc="#999")); ax.add_patch(Rectangle((-9, 6), 18, 2, fc="#999"))
ax.text(-12, 33, "collar", fontsize=7, ha="right"); ax.text(-12, 7, "collar", fontsize=7, ha="right")
ax.text(28, 21, "washer between", fontsize=7, va="center", color="#666")
ax.plot([-30, 30], [-6, -6], color="#bbb", lw=3); ax.text(6, -3, "tip ~2 below", fontsize=8)
ax.text(0, -13, "tube hole = pen Ø + 0.3\narm rings spin freely on the tube", ha="center", fontsize=8)
ax.set_xlim(-32, 60); ax.set_ylim(-18, 48); ax.set_aspect("equal"); ax.axis("off")

# ---------------- one arm ----------------
ax = fig.add_axes([0.74, 0.03, 0.25, 0.24]); ax.set_title("ARM SHAPES (8 wide × 3 thick)", fontsize=12, weight="bold")
ax.add_patch(Rectangle((0, 20), 70, 8, fc=ARM, ec="k")); ax.add_patch(Circle((5, 24), 2.5, fc="white")); ax.add_patch(Circle((65, 24), 1.6, fc="white"))
dim(ax, (5, 33), (65, 33), "60"); ax.text(5, 16, "fits servo horn", fontsize=7, ha="center"); ax.text(65, 16, "M3 hole", fontsize=7, ha="center")
ax.add_patch(Rectangle((0, -6), 92, 8, fc=ARM, ec="k")); ax.add_patch(Circle((5, -2), 1.6, fc="white"))
ax.add_patch(Circle((85, -2), 9, fc=ARM, ec="k")); ax.add_patch(Circle((85, -2), 5, fc="white"))
dim(ax, (5, 9), (85, 9), "80"); ax.text(5, -10, "M3 hole", fontsize=7, ha="center"); ax.text(85, -15, "ring for pen tube", fontsize=7, ha="center")
ax.text(-2, 24, "upper\n×2", fontsize=8, ha="right", va="center"); ax.text(-2, -2, "lower\n×2", fontsize=8, ha="right", va="center")
ax.set_xlim(-14, 100); ax.set_ylim(-20, 38); ax.set_aspect("equal"); ax.axis("off")

fig.savefig(Path(__file__).with_name("arm_sketch.png"), dpi=110)
