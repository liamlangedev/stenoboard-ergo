#!/usr/bin/env python3
"""README-Figuren direkt aus den PCB-Daten rendern.

  python3 tools/layout_map.py            # docs/layout_*.png + docs/pitch_*.png
  python3 tools/layout_map.py --check    # parse only, print the numbers

Source is keyboard/kicad/stenoboard_ergo.kicad_pcb; the key positions are not
maintained here but read from the footprints, so figure and board cannot drift
apart.

Every figure is produced twice (light/dark) because the README is read in both
colour modes on GitHub.
"""
from __future__ import annotations

import argparse
import os
import re
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon, Rectangle
import matplotlib.transforms as mtransforms
from PIL import Image

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PCB = os.path.join(ROOT, "keyboard/kicad/stenoboard_ergo.kicad_pcb")
OUT = os.path.join(ROOT, "docs")

# Choc 1u cap, measured (not the 15 mm of the first calculation).
CAP_W, CAP_H = 17.5, 16.5

# Steno legend of the plover keymap, mapped via the matrix position.
LEGEND = {
    (0, 0): "#", (0, 1): "T", (0, 2): "P", (0, 3): "H", (0, 4): "*",
    (0, 5): "*", (0, 6): "F", (0, 7): "P", (0, 8): "L", (0, 9): "T", (0, 10): "D",
    (1, 0): "S", (1, 1): "K", (1, 2): "W", (1, 3): "R", (1, 4): "*",
    (1, 5): "*", (1, 6): "R", (1, 7): "B", (1, 8): "G", (1, 9): "S", (1, 10): "Z",
    (2, 2): "FN", (2, 3): "A", (2, 4): "O", (2, 5): "E", (2, 6): "U", (2, 7): "#",
}

MATRIX = {}
for _c in range(11):
    MATRIX[f"S{1 + _c}"] = (0, _c)
    MATRIX[f"S{12 + _c}"] = (1, _c)
for _c in range(2, 8):
    MATRIX[f"S{23 + _c - 2}"] = (2, _c)

THEMES = {
    "dark": dict(
        bg="#0d1117", board="#111a14", board_edge="#238636",
        key="#21262d", key_edge="#57606a", key_text="#f0f6fc",
        accent="#3d2c00", accent_edge="#d29922", accent_text="#e3b341",
        dim="#7d8590", accent_dim="#c9a227",
        pico_fill="#0b2a4a", pico_edge="#1f6feb", pico_text="#79c0ff",
        thumb_box="#8957e5", thumb_text="#a371f7",
        good="#3fb950", bad="#f85149", spine="#30363d",
        hand_l="#1f6feb", hand_l_edge="#58a6ff",
        hand_r="#da3633", hand_r_edge="#f85149",
    ),
    "light": dict(
        bg="#ffffff", board="#f2f8f3", board_edge="#1a7f37",
        key="#ffffff", key_edge="#8c959f", key_text="#1f2328",
        accent="#fff8e1", accent_edge="#bf8700", accent_text="#7d4e00",
        dim="#59636e", accent_dim="#9a6700",
        pico_fill="#ddf4ff", pico_edge="#0969da", pico_text="#0550ae",
        thumb_box="#8250df", thumb_text="#6639ba",
        good="#1a7f37", bad="#cf222e", spine="#d0d7de",
        hand_l="#cfdfff", hand_l_edge="#0969da",
        hand_r="#ffdfe0", hand_r_edge="#cf222e",
    ),
}


def _sexp(text: str, start: int) -> str:
    """Klammer-balance ab start -> ganzer Ausdruck."""
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "(":
            depth += 1
        elif text[i] == ")":
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
    raise ValueError("unbalancierte Klammer")


def parse_pcb(path: str):
    src = open(path, encoding="utf-8").read()

    keys = {}
    for m in re.finditer(r'\(footprint "', src):
        blk = _sexp(src, m.start())
        ref = re.search(r'\(property "Reference" "([^"]+)"', blk) or \
            re.search(r'\(fp_text reference "([^"]+)"', blk)
        if not ref or not ref.group(1).startswith("S"):
            continue
        at = re.search(r'\(at ([-0-9.]+) ([-0-9.]+)(?: ([-0-9.]+))?\)', blk)
        if not at:
            continue
        keys[ref.group(1)] = (float(at.group(1)), float(at.group(2)),
                              float(at.group(3)) if at.group(3) else 0.0)

    outline = None
    for m in re.finditer(r"\(gr_poly\b", src):
        blk = _sexp(src, m.start())
        if "Edge.Cuts" in blk:
            outline = [(float(a), float(b))
                       for a, b in re.findall(r"\(xy ([-0-9.]+) ([-0-9.]+)\)", blk)]
    if outline is None or len(keys) != 28:
        raise SystemExit(f"PCB unreadable: {len(keys)} switches, outline={bool(outline)}")
    return keys, outline


def save_png(fig, path):
    """Save, then re-quantise: flat-colour figures shrink a lot this way."""
    fig.savefig(path, dpi=150 if "pitch" in path else 190,
                facecolor=fig.get_facecolor())
    im = Image.open(path).convert("RGB")
    q = im.quantize(colors=128, method=Image.MEDIANCUT, dither=Image.NONE)
    q.save(path, optimize=True)


def load():
    keys, outline = parse_pcb(PCB)
    out = []
    for ref, (x, y, rot) in keys.items():
        row, col = MATRIX[ref]
        legend = LEGEND[(row, col)]
        out.append({"ref": ref, "row": row, "col": col, "x": x, "y": y, "rot": rot,
                    "legend": legend,
                    "accent": legend.startswith(("*", "#")) or legend == "FN"})
    return out, outline


def render_layout(keys, outline, path, th):
    fig, ax = plt.subplots(figsize=(11.6, 5.2))
    fig.patch.set_facecolor(th["bg"])
    ax.set_facecolor(th["bg"])

    ax.add_patch(Polygon(outline, closed=True, facecolor=th["board"],
                         edgecolor=th["board_edge"], linewidth=1.4, zorder=1))

    # Pico: 2x20-Header, Modul 21 x 51 mm, steht quer im Mittelsteg.
    ax.add_patch(Rectangle((-10.5, -25.5), 21, 51, facecolor=th["pico_fill"],
                           edgecolor=th["pico_edge"], linewidth=1.2,
                           linestyle=(0, (3, 2)), zorder=2))
    ax.text(0, 0, "PICO W", rotation=90, ha="center", va="center",
            color=th["pico_text"], fontsize=7.5, zorder=3)

    for k in keys:
        fill, edge = ((th["accent"], th["accent_edge"]) if k["accent"]
                      else (th["key"], th["key_edge"]))
        t = mtransforms.Affine2D().rotate_deg_around(k["x"], k["y"], k["rot"]) + ax.transData
        ax.add_patch(Rectangle((k["x"] - CAP_W / 2, k["y"] - CAP_H / 2), CAP_W, CAP_H,
                               facecolor=fill, edgecolor=edge, linewidth=1.6,
                               joinstyle="round", zorder=3, transform=t))
        ax.text(k["x"], k["y"] + 0.4, k["legend"], ha="center", va="center",
                color=th["accent_text"] if k["accent"] else th["key_text"],
                fontsize=15, fontweight="bold", zorder=4, transform=t)
        ax.text(k["x"] - CAP_W / 2 + 1.4, k["y"] - CAP_H / 2 + 1.6, k["ref"],
                ha="left", va="top",
                color=th["accent_dim"] if k["accent"] else th["dim"],
                fontsize=6.5, zorder=4, transform=t)

    # mark the thumb cluster so the 3 degrees become visible
    for x0, x1, label in ((-66.5, -13.0, "\u22123\u00b0"), (13.0, 66.5, "+3\u00b0")):
        ax.add_patch(Rectangle((x0, 32.4), x1 - x0, 22.0, fill=False,
                               edgecolor=th["thumb_box"], linewidth=0.9,
                               linestyle=(0, (4, 3)), zorder=5))
        ax.text((x0 + x1) / 2, 31.2, f"thumb  {label}", ha="center", va="bottom",
                color=th["thumb_text"], fontsize=7.5, zorder=5)

    # Masse
    ax.annotate("", xy=(-109.5, 60.5), xytext=(127, 60.5),
                arrowprops=dict(arrowstyle="<->", color=th["dim"], lw=0.8))
    ax.text(8.75, 59.3, "236.5 mm", ha="center", va="bottom", color=th["dim"], fontsize=8)
    ax.annotate("", xy=(131.5, -30.6), xytext=(131.5, 56.5),
                arrowprops=dict(arrowstyle="<->", color=th["dim"], lw=0.8))
    ax.text(132.5, 13, "87.1 mm", rotation=-90, ha="center", va="center",
            color=th["dim"], fontsize=8)
    for x in (-22, 22):
        ax.plot([x, x], [-30.0, -19.0], color=th["good"], lw=0.6, alpha=0.7)
    ax.annotate("", xy=(-22, -33.5), xytext=(22, -33.5),
                arrowprops=dict(arrowstyle="<->", color=th["good"], lw=0.8))
    ax.text(0, -35.4, "44 mm asterisk gap", ha="center", va="bottom",
            color=th["good"], fontsize=8)

    ax.set_xlim(-124, 152)
    ax.set_ylim(66, -38)
    ax.set_aspect("equal")
    ax.axis("off")
    fig.tight_layout(pad=0.2)
    save_png(fig, path)
    plt.close(fig)
    print("OK", os.path.relpath(path, ROOT))


def render_pitch(path, th):
    """V1 (fingertip spacing) against V2 (19 mm grid), real cap size.

    Column order per hand, outside in: pinky, ring, middle, index, asterisk.
    The asterisk column is the index extension on the inside, not the pinky
    column on the outside (the old vergleich_pitch.py had that inverted).
    """
    dy = {"pinky": 8.8, "ring": -1.1, "middle": 0.0, "index": 8.8}
    row, gap = 18.0, 120.0
    layouts = [
        ("V1  fingertip spacing (measured dx, rejected)",
         {"pinky": 35.7, "ring": 15.5, "index": 20.3}),
        ("V2  19 mm switch grid (chosen)",
         {"pinky": 38.0, "ring": 19.0, "index": 19.0}),
    ]

    fig, axes = plt.subplots(2, 1, figsize=(9.4, 7.6))
    fig.patch.set_facecolor(th["bg"])
    for ax, (title, dx) in zip(axes, layouts):
        ax.set_facecolor(th["bg"])
        keys, pos = [], {}
        for sign in (-1, 1):
            mx = sign * gap / 2
            off = {
                "pinky": sign * dx["pinky"],
                "ring": sign * dx["ring"],
                "middle": 0.0,
                "index": -sign * dx["index"],
                "asterisk": -sign * (dx["index"] + 19),
            }
            for f, o in off.items():
                kx = mx + o
                pos[(f, sign)] = kx
                for ky in ((dy[f] - row, dy[f]) if f in dy else (dy["index"] - row, dy["index"])):
                    keys.append((kx, ky, f, sign, 0.0))
        # thumbs: real board values so the figure matches the PCB
        for kx, ky, rot in ((-60, 44.7, -3), (-41, 41.0, -3), (-22, 45.0, -3),
                            (22, 45.0, 3), (41, 41.0, 3), (60, 44.7, 3)):
            keys.append((kx, ky, "thumb", -1 if kx < 0 else 1, rot))

        for kx, ky, lab, sign, rot in keys:
            col = th["hand_l"] if sign < 0 else th["hand_r"]
            edge = th["hand_l_edge"] if sign < 0 else th["hand_r_edge"]
            if lab == "asterisk":
                col, edge = th["accent"], th["accent_edge"]
            t = mtransforms.Affine2D().rotate_deg_around(kx, ky, rot) + ax.transData
            ax.add_patch(Rectangle((kx - CAP_W / 2, ky - CAP_H / 2), CAP_W, CAP_H,
                                   facecolor=col, edgecolor=edge, linewidth=1.1,
                                   joinstyle="round", transform=t))
            txt = "*" if lab == "asterisk" else ("T" if lab == "thumb" else lab[0].upper())
            ax.text(kx, ky, txt, ha="center", va="center", fontsize=6.2,
                    color=th["accent_text"] if lab == "asterisk" else th["key_text"],
                    fontweight="bold", transform=t)

        # ring/middle gap, left hand: arrow out of the free field below
        xr, xm = pos[("ring", -1)], pos[("middle", -1)]
        g = abs(xr - xm) - CAP_W
        col = th["bad"] if g < 0 else th["good"]
        ax.annotate(f"ring/middle cap gap {g:+.1f} mm",
                    xy=((xr + xm) / 2, dy["ring"] + CAP_H / 2 + 0.8),
                    xytext=((xr + xm) / 2 + 7, dy["ring"] + 22), textcoords="data",
                    color=col, fontsize=8, ha="left", va="center",
                    arrowprops=dict(arrowstyle="->", color=col, lw=0.9,
                                    shrinkA=2, shrinkB=1))

        ax.set_title(title, color=th["key_text"], fontsize=10.5, pad=8, loc="left")
        xs = [k[0] for k in keys]
        ax.set_xlim(min(xs) - 16, max(xs) + 16)
        ax.set_ylim(62, -34)
        ax.set_aspect("equal")
        ax.grid(True, color=th["spine"], linewidth=0.6)
        ax.tick_params(colors=th["dim"], labelsize=7)
        for sp in ax.spines.values():
            sp.set_color(th["spine"])
        ax.set_ylabel("y [mm]", color=th["dim"], fontsize=7)

    fig.tight_layout(pad=0.8)
    save_png(fig, path)
    plt.close(fig)
    print("OK", os.path.relpath(path, ROOT))


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    keys, outline = load()
    xs = [p[0] for p in outline]
    ys = [p[1] for p in outline]
    print(f"Board {max(xs) - min(xs):.1f} x {max(ys) - min(ys):.1f} mm, "
          f"{len(keys)} Switches, {len(outline)} Umriss-Punkte")
    if args.check:
        for k in sorted(keys, key=lambda k: int(k["ref"][1:])):
            print(f"  {k['ref']:>3}  r{k['row']}c{k['col']:<2} "
                  f"({k['x']:7.2f},{k['y']:6.2f}) rot {k['rot']:+.0f}  {k['legend']}")
        return

    os.makedirs(OUT, exist_ok=True)
    for name, th in THEMES.items():
        render_layout(keys, outline, os.path.join(OUT, f"layout_{name}.png"), th)
        render_pitch(os.path.join(OUT, f"pitch_{name}.png"), th)


if __name__ == "__main__":
    sys.exit(main())
