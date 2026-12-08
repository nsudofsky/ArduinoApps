"""Download doodles from Google's Quick, Draw! dataset and save them as pen strokes for the plotter.

Each doodle in the dataset is already a list of pen strokes (lines of x,y points), which is exactly
what a plotter needs. We stream the start of each category's file (never the whole thing, they are
huge), keep CANDIDATES doodles that Google's own model recognized and scale them into a 0..1 box.

Candidates go to laptop/candidates/<name>.json with a numbered picture in laptop/previews/<name>.png.
Look at the pictures, write the numbers you like in picks.json ({"cat": [3, 7], ...}; the robot
draws the first one), and run again: only the picked doodles are copied to python/drawings/<name>.json.
Whatever files are in python/drawings IS the robot's vocabulary: the LLM grammar, the regex baseline
and the eval all read the list from there. Already-downloaded categories are not downloaded again.

    .venv/bin/python ArduinoApps/polargraph/laptop/get_drawings.py
    .venv/bin/python ArduinoApps/polargraph/laptop/get_drawings.py --add "bicycle" "coffee cup"
"""
import argparse
import json
import ssl
import urllib.parse
import urllib.request
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

APP = Path(__file__).resolve().parents[1]
OUT = APP / "python" / "drawings"
PREVIEWS = APP / "laptop" / "previews"
CANDS = APP / "laptop" / "candidates"
PICKS = APP / "laptop" / "picks.json"
try:                                     # python.org installs on macOS ship without certificates
    import certifi
    SSL = ssl.create_default_context(cafile=certifi.where())
except ImportError:
    SSL = ssl.create_default_context()
URL = "https://storage.googleapis.com/quickdraw_dataset/full/simplified/{}.ndjson"

START = ["cat", "house", "star", "sun", "tree", "fish", "flower", "car", "smiley face", "cloud"]
CANDIDATES = 12     # doodles kept per category to choose from (see previews/)
MAX_STROKES = 12    # skip scribbly doodles: every stroke is a pen up/down on the board
LOOK_AT = 400       # how many doodles to read from the start of the file


def fetch(name):
    """Read the first LOOK_AT doodles of a category, streaming, and return the good ones."""
    url = URL.format(urllib.parse.quote(name))
    good = []
    with urllib.request.urlopen(url, timeout=30, context=SSL) as f:
        for i, line in enumerate(f):
            if i >= LOOK_AT:
                break
            d = json.loads(line)
            if d["recognized"] and 2 <= len(d["drawing"]) <= MAX_STROKES:
                good.append(d["drawing"])
    return good[:CANDIDATES]


def normalize(drawing):
    """Strokes [[xs],[ys]] in 0..255 -> [[[x,y],...], ...] in a 0..1 box, aspect kept, y down."""
    xs = [x for s in drawing for x in s[0]]
    ys = [y for s in drawing for y in s[1]]
    x0, y0 = min(xs), min(ys)
    span = max(max(xs) - x0, max(ys) - y0) or 1
    w, h = (max(xs) - x0) / span, (max(ys) - y0) / span
    dx, dy = (1 - w) / 2, (1 - h) / 2              # center it in the box
    return [[[round((x - x0) / span + dx, 4), round((y - y0) / span + dy, 4)]
             for x, y in zip(s[0], s[1])] for s in drawing]


def preview(name, doodles):
    cols = min(6, len(doodles))
    rows = (len(doodles) + cols - 1) // cols
    fig, axes = plt.subplots(rows, cols, figsize=(2.2 * cols, 2.4 * rows), squeeze=False)
    for ax in axes.flat:
        ax.axis("off")
    for i, (ax, strokes) in enumerate(zip(axes.flat, doodles)):
        for s in strokes:
            ax.plot([p[0] for p in s], [p[1] for p in s], "k-", lw=2)
        ax.set_xlim(-0.05, 1.05), ax.set_ylim(1.05, -0.05), ax.set_aspect("equal"), ax.axis("off")
        ax.set_title(f"#{i}: {len(strokes)} strokes", fontsize=9)
    fig.suptitle(name)
    fig.tight_layout()
    fig.savefig(PREVIEWS / f"{name.replace(' ', '_')}.png", dpi=80)
    plt.close(fig)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--add", nargs="*", help="extra categories (Quick, Draw! names)")
    args = ap.parse_args()
    for d in (OUT, PREVIEWS, CANDS):
        d.mkdir(parents=True, exist_ok=True)
    picks = json.loads(PICKS.read_text()) if PICKS.exists() else {}
    names = sorted({p.stem.replace("_", " ") for p in CANDS.glob("*.json")} | set(START) | set(args.add or []))
    for name in names:
        file = name.replace(" ", "_") + ".json"
        if not (CANDS / file).exists():
            try:
                doodles = [normalize(d) for d in fetch(name)]
            except Exception as e:
                print(f"{name}: download failed ({e})")
                continue
            if not doodles:
                print(f"{name}: no usable doodles")
                continue
            (CANDS / file).write_text(json.dumps(doodles))
            preview(name, doodles)
            print(f"{name}: downloaded {len(doodles)} candidates -> previews/{name.replace(' ', '_')}.png")
        doodles = json.loads((CANDS / file).read_text())
        chosen = [doodles[i] for i in picks.get(name, [0]) if i < len(doodles)]
        (OUT / file).write_text(json.dumps({"word": name, "doodles": chosen}))
        print(f"{name}: robot uses #{picks.get(name, [0])}")


if __name__ == "__main__":
    main()
