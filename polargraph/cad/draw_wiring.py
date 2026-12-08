"""Draws cad/wiring.png: UNO Q + 3 SG90 servos on a 4xAAA pack + MPU-6050, power bank for the board."""
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patheffects as pe
from matplotlib.patches import Rectangle, FancyBboxPatch, Circle

RED, BLK, ORG, BRN, SDA_C, SCL_C, V33 = "#d62728", "#222222", "#e6c200", "#7b4a2a", "#2e86de", "#27ae60", "#e84393"
BOARD, SERVO, PACK, BANK, IMU, HUB = "#1f6f78", "#3b6fb6", "#8a8a8a", "#555555", "#2e9e6b", "#f4f1e8"

fig, ax = plt.subplots(figsize=(18, 11.5))
ax.set_xlim(0, 172); ax.set_ylim(0, 112); ax.set_aspect("equal"); ax.axis("off")
ax.text(86, 108, "Wiring: UNO Q + 3 × S51 (9 g) servos + MPU-6050", ha="center", fontsize=18, weight="bold")


def wire(pts, color, lw=3, over=False, dot=True):
    xs, ys = zip(*pts)
    fx = [pe.Stroke(linewidth=lw + 4, foreground="white"), pe.Normal()] if over else None
    ax.plot(xs, ys, color=color, lw=lw, solid_capstyle="round", solid_joinstyle="round",
            zorder=4 if over else 3, path_effects=fx)
    if dot:
        ax.add_patch(Circle(pts[-1], .75, fc=color, ec="k", lw=.5, zorder=8))


def pin(x, y, name, below=False):
    ax.add_patch(Rectangle((x - 1.1, y - 1.1), 2.2, 2.2, fc="#111", ec="#ddd", lw=.8, zorder=6))
    ax.text(x, y + (2.7 if below else -2.7), name, ha="center", va="center", fontsize=8.5, color="white", weight="bold", zorder=6)


def junction(x, y, c=BLK):
    ax.add_patch(Circle((x, y), 1.0, fc=c, ec="k", lw=.5, zorder=9))


# ---------------- UNO Q ----------------
bx, by, bw, bh = 40, 38, 62, 34
ax.add_patch(FancyBboxPatch((bx, by), bw, bh, boxstyle="round,pad=0.6", fc=BOARD, ec="k", lw=1.5))
ax.text(bx + bw / 2, by + bh / 2 + 1, "ARDUINO UNO Q", ha="center", va="center", color="white", fontsize=16, weight="bold")
ax.text(bx + bw / 2, by + bh / 2 - 3.5, "(top view, USB-C on the left)", ha="center", va="center", color="white", fontsize=9)
ax.add_patch(Rectangle((bx - 3, by + 13), 5, 8, fc="#bbb", ec="k", zorder=4))
TY, BY = by + bh - 2.5, by + 2.5
for n, x in {"SCL": 46, "SDA": 51, "D10": 70, "D9": 75, "D6": 86}.items():
    pin(x, TY, n)
for n, x in {"3.3V": 52, "5V": 58, "GND": 64, "GND ": 70}.items():
    pin(x, BY, n.strip(), below=True)
ax.text(58, BY + 5.6, "5V: leave empty", ha="center", fontsize=7.5, color="#ffd", weight="bold")
ax.text(bx + bw - 1, TY - 6, "digital header", ha="right", fontsize=8, color="#cfe", style="italic")
ax.text(bx + bw - 1, BY + 5, "power header", ha="right", fontsize=8, color="#cfe", style="italic")

# ---------------- power bank -> UNO Q ----------------
ax.add_patch(FancyBboxPatch((13, 49), 17, 12, boxstyle="round,pad=0.6", fc=BANK, ec="k", lw=1.5))
ax.text(21.5, 56.5, "POWER\nBANK", ha="center", va="center", color="white", fontsize=11, weight="bold")
ax.text(21.5, 50.5, "5 V 3 A", ha="center", va="center", color="white", fontsize=8)
wire([(30.6, 55), (bx - 3, 55)], "#999", lw=6, dot=False)
ax.text(33.5, 57.5, "USB-C", ha="center", fontsize=9, weight="bold")
ax.text(21.5, 45.3, "board only", ha="center", fontsize=9, weight="bold", color=BANK)

# ---------------- MPU-6050 (pins: VCC GND SCL SDA, like the real GY-521) ----------------
ax.add_patch(Rectangle((1, 86), 34, 14, fc=IMU, ec="k", lw=1.5))
ax.text(18, 96.5, "MPU-6050", ha="center", color="white", fontsize=12, weight="bold")
ax.text(18, 93.2, "(rides on a lower arm)", ha="center", color="white", fontsize=8)
for n, x in {"VCC": 4, "GND": 9, "SCL": 24, "SDA": 30}.items():
    ax.add_patch(Rectangle((x - 1, 85), 2, 2, fc="#111", zorder=6))
    ax.text(x, 89, n, ha="center", fontsize=7.5, color="white", weight="bold")
wire([(4, 85), (4, 33), (52, 33), (52, BY - 1.4)], V33, lw=2.6, over=True)
wire([(9, 85), (9, 30), (64, 30), (64, BY - 1.4)], BLK, lw=2.6)
wire([(24, 85), (24, 79), (46, 79), (46, TY + 1.4)], SCL_C, lw=2.6)
wire([(30, 85), (30, 82), (51, 82), (51, TY + 1.4)], SDA_C, lw=2.6)
ax.text(5, 35, "VCC → 3.3V (not 5V!)", color=V33, fontsize=9, weight="bold")
ax.text(10, 27.5, "GND → GND", color=BLK, fontsize=9, weight="bold")
ax.text(36, 80, "SCL", color=SCL_C, fontsize=8, weight="bold", va="bottom")
ax.text(40, 83, "SDA", color=SDA_C, fontsize=8, weight="bold", va="bottom")

# ---------------- servo hub (mini breadboard) ----------------
hx, hy, hw, hh = 112, 40, 50, 16
ax.add_patch(Rectangle((hx, hy), hw, hh, fc=HUB, ec="k", lw=1.5))
ax.plot([hx + 2, hx + hw - 2], [hy + 9, hy + 9], color=RED, lw=1.6, ls="--")
ax.plot([hx + 2, hx + hw - 2], [hy + 4, hy + 4], color=BLK, lw=1.6, ls="--")
ax.text(hx + hw / 2, hy + 12.5, "SERVO HUB  (mini breadboard)", ha="center", fontsize=8.5, weight="bold")
ax.text(hx + hw - 1.5, hy + 9, "+", color=RED, fontsize=12, weight="bold", ha="right", va="center")
ax.text(hx + 1.5, hy + 4, "–", color=BLK, fontsize=12, weight="bold", va="center")
SLOTS = [("PEN LIFT", "D6", 86, 80, 120), ("LEFT ARM", "D9", 75, 85, 136), ("RIGHT ARM", "D10", 70, 90, 152)]
for name, p, px, up, sx in SLOTS:
    # yellow signal: board pin -> up -> over -> down into this slot's own row
    wire([(px, TY + 1.4), (px, up), (sx + 3, up), (sx + 3, hy + hh)], ORG, lw=3)
    ax.text(sx + 4, up + 1, p, color=ORG, fontsize=9, weight="bold", va="bottom")
    # the servo's plug sits in the hub: brown on –, red on +, yellow in the signal row
    for dx, c, yy in ((-3, BRN, hy + 4), (0, RED, hy + 9), (3, ORG, hy + hh - 1)):
        ax.plot([sx + dx, sx + dx], [yy, hy - 0.3], color=c, lw=2.6, zorder=5)
        ax.add_patch(Circle((sx + dx, yy), .7, fc=c, ec="k", lw=.5, zorder=7))
    # servo body below the hub
    ax.plot([sx - 3, sx - 3], [hy, 31], color=BRN, lw=2.6); ax.plot([sx, sx], [hy, 31], color=RED, lw=2.6)
    ax.plot([sx + 3, sx + 3], [hy, 31], color=ORG, lw=2.6)
    ax.add_patch(Rectangle((sx - 6.5, 17), 13, 14, fc=SERVO, ec="k", lw=1.5, zorder=4))
    ax.add_patch(Circle((sx, 21.5), 2.3, fc="white", ec="k", zorder=5))
    ax.text(sx, 28, "S51", color="white", fontsize=8.5, weight="bold", ha="center", zorder=6)
    ax.text(sx, 14.5, name, fontsize=9, weight="bold", ha="center", color=SERVO)
ax.text(hx + hw / 2, 11.3, "servo wires: brown = –   red = +   yellow = signal", ha="center", fontsize=8.5)

# ---------------- 4xAAA pack -> hub, and the shared ground ----------------
ax.add_patch(FancyBboxPatch((6, 4), 26, 14, boxstyle="round,pad=0.6", fc=PACK, ec="k", lw=1.5))
ax.text(19, 14.2, "4 × AAA PACK", ha="center", color="white", fontsize=11, weight="bold")
for i in range(4):
    ax.add_patch(Rectangle((8.5 + i * 5.6, 6), 4.6, 3.6, fc="#e8c547", ec="k", lw=.6, zorder=6))
ax.text(19, 1.2, "servos only (≈ 4.8–6 V)", ha="center", fontsize=9, weight="bold", color="#555")
# red: along the very bottom, up the right side, into the hub's + rail
wire([(32.6, 7), (167, 7), (167, hy + 9), (hx + hw, hy + 9)], RED, lw=3.2)
ax.text(100, 8.2, "red  (+)", color=RED, fontsize=9, weight="bold")
# black: into the hub's – rail, with a branch up to the UNO Q GND = shared ground
wire([(32.6, 15), (108, 15), (108, hy + 4), (hx, hy + 4)], BLK, lw=3.2)
wire([(70, 15), (70, BY - 1.4)], BLK, lw=3.2)
junction(70, 15)
ax.text(85, 16.3, "black  (–)", color=BLK, fontsize=9, weight="bold")
ax.annotate("SHARED GROUND: AAA –  to  UNO Q GND\n(without this the servos won't listen)", (70, 24), (75, 22.5),
            fontsize=8.5, weight="bold", va="center", arrowprops=dict(arrowstyle="-", lw=1))

# ---------------- rules ----------------
notes = ("RULES\n"
         "1. Servo + comes ONLY from the AAA pack, never the UNO Q's 5V pin\n"
         "   (3 servos jumping at once can reset the board).\n"
         "2. AAA –, all servo browns and UNO Q GND are joined.\n"
         "3. MPU-6050 runs on 3.3V.\n"
         "4. Arm shaky or twitching? Fresh AAAs first.")
ax.text(110, 94, notes, fontsize=9, va="bottom", family="monospace",
        bbox=dict(fc="#fffbe6", ec="#d4b106", boxstyle="round,pad=0.6"))

out = __file__.replace("draw_wiring.py", "wiring.png")
fig.savefig(out, dpi=130, bbox_inches="tight")
print(out)
