#!/usr/bin/env python3
"""Render the Stenoboard Ergo from the KiCad data (no KiCad, no 3D model).

  python3 tools/render_board.py             # docs/board_front.png + docs/board_back.png
  python3 tools/render_board.py --view top  # front side only
  python3 tools/render_board.py --check     # count what was found

Reads keyboard/kicad/stenoboard_ergo.kicad_pcb: outline, tracks, pads, drills
and silk. What is drawn is what is on the board -- no 3D interpretation, but
with copper, gold and silkscreen instead of a flat plot. The background stays
transparent so the image works in both light and dark mode.
"""
from __future__ import annotations

import argparse
import math
import os
import re
import sys

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Circle, Polygon, Rectangle, Wedge
import matplotlib.transforms as mtransforms

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PCB = os.path.join(ROOT, "keyboard/kicad/stenoboard_ergo.kicad_pcb")
OUT = os.path.join(ROOT, "docs")

# --- Palette ------------------------------------------------------------
MASK = "#12351f"          # Loetstopplack
MASK_EDGE = "#3fb950"     # Boardkante
CU_TOP = "#b8763a"        # Kupfer unter Lack, von oben
CU_BOT = "#7a4a22"
SILK = "#dfe7e2"          # Siebdruck
PAD = "#e3c05a"           # Gold (ENIG)
PAD_EDGE = "#8a6d1f"
HOLE = "#080d0a"          # Bohrung
REF = "#c8d3cc"

MM2PT = 72.0 / 25.4       # 1 mm in pt, before the figure is scaled


def _sexp(text: str, start: int) -> str:
    depth = 0
    for i in range(start, len(text)):
        if text[i] == "(":
            depth += 1
        elif text[i] == ")":
            depth -= 1
            if depth == 0:
                return text[start:i + 1]
    raise ValueError("unbalancierte Klammer")


def _num(pat: str, blk: str, default=None):
    m = re.search(pat, blk)
    return float(m.group(1)) if m else default


def parse_board(path: str):
    src = open(path, encoding="utf-8").read()

    outline = None
    for m in re.finditer(r"\(gr_poly\b", src):
        blk = _sexp(src, m.start())
        if "Edge.Cuts" in blk:
            outline = [(float(a), float(b))
                       for a, b in re.findall(r"\(xy ([-0-9.]+) ([-0-9.]+)\)", blk)]
    if not outline:
        raise SystemExit("no Edge.Cuts polygon found")

    tracks = []
    for m in re.finditer(r"\(segment\b", src):
        blk = _sexp(src, m.start())
        a = re.search(r"\(start ([-0-9.]+) ([-0-9.]+)\)", blk)
        b = re.search(r"\(end ([-0-9.]+) ([-0-9.]+)\)", blk)
        layer = re.search(r'\(layer "([^"]+)"\)', blk)
        tracks.append({
            "x1": float(a.group(1)), "y1": float(a.group(2)),
            "x2": float(b.group(1)), "y2": float(b.group(2)),
            "w": _num(r"\(width ([-0-9.]+)\)", blk, 0.2),
            "layer": layer.group(1) if layer else "F.Cu",
        })

    # Board-level silkscreen shapes (the plant logo is drawn as gr_poly).
    shapes = []
    for m in re.finditer(r"\(gr_(poly|line)\b", src):
        blk = _sexp(src, m.start())
        layer = re.search(r'\(layer "([^"]+)"\)', blk)
        if not layer or "Silk" not in layer.group(1):
            continue
        w = _num(r"\(width ([-0-9.]+)\)", blk, 0.15)
        if m.group(1) == "poly":
            pts = [(float(a), float(b))
                   for a, b in re.findall(r"\(xy ([-0-9.]+) ([-0-9.]+)\)", blk)]
            if len(pts) >= 3:
                shapes.append({"layer": layer.group(1), "w": w,
                               "p": pts + [pts[0]]})
        else:
            a = re.search(r"\(start ([-0-9.]+) ([-0-9.]+)\)", blk)
            b = re.search(r"\(end ([-0-9.]+) ([-0-9.]+)\)", blk)
            if a and b:
                shapes.append({"layer": layer.group(1), "w": w,
                               "p": [(float(a.group(1)), float(a.group(2))),
                                     (float(b.group(1)), float(b.group(2)))]})

    vias = []
    for m in re.finditer(r"\(via\b", src):
        blk = _sexp(src, m.start())
        at = re.search(r"\(at ([-0-9.]+) ([-0-9.]+)\)", blk)
        if not at:
            continue
        vias.append({"x": float(at.group(1)), "y": float(at.group(2)),
                     "size": _num(r"\(size ([-0-9.]+)\)", blk, 0.6),
                     "drill": _num(r"\(drill ([-0-9.]+)\)", blk, 0.3)})

    parts = []
    for m in re.finditer(r'\(footprint "', src):
        blk = _sexp(src, m.start())
        at = re.search(r"\(at ([-0-9.]+) ([-0-9.]+)(?: ([-0-9.]+))?\)", blk)
        if not at:
            continue
        fx, fy = float(at.group(1)), float(at.group(2))
        frot = float(at.group(3)) if at.group(3) else 0.0
        ref = re.search(r'\(property "Reference" "([^"]+)"', blk) or \
            re.search(r'\(fp_text reference "([^"]+)"', blk)

        pads = []
        for pm in re.finditer(r"\(pad\b", blk):
            sub = _sexp(blk, pm.start())
            head = re.match(r'\(pad "([^"]*)" (\w+) ?(\w*)', sub)
            pat = re.search(r"\(at ([-0-9.]+) ([-0-9.]+)(?: ([-0-9.]+))?\)", sub)
            size = re.search(r"\(size ([-0-9.]+) ([-0-9.]+)\)", sub)
            if not (head and pat and size):
                continue
            drill = re.search(r"\(drill(?: oval)? ([-0-9.]+)(?: ([-0-9.]+))?\)", sub)
            pads.append({
                "kind": head.group(3) or "rect",
                "x": float(pat.group(1)), "y": float(pat.group(2)),
                "rot": float(pat.group(3)) if pat.group(3) else 0.0,
                "w": float(size.group(1)), "h": float(size.group(2)),
                "drill": float(drill.group(1)) if drill else 0.0,
                "hole": head.group(2) != "smd",
                "gold": head.group(2) != "np_thru_hole",
            })

        lines = []
        pfx = re.compile(r"\(fp_(line|rect|poly|circle)\b")
        for lm in pfx.finditer(blk):
            sub = _sexp(blk, lm.start())
            layer = re.search(r'\(layer "([^"]+)"\)', sub)
            layer = layer.group(1) if layer else ""
            if not layer.startswith(("F.SilkS", "B.SilkS")):
                continue
            w = _num(r"\(width ([-0-9.]+)\)", sub, 0.12)
            if lm.group(1) == "line":
                a = re.search(r"\(start ([-0-9.]+) ([-0-9.]+)\)", sub)
                b = re.search(r"\(end ([-0-9.]+) ([-0-9.]+)\)", sub)
                lines.append({"layer": layer, "w": w, "kind": "line",
                              "p": [(float(a.group(1)), float(a.group(2))),
                                    (float(b.group(1)), float(b.group(2)))]})
            elif lm.group(1) == "rect":
                a = re.search(r"\(start ([-0-9.]+) ([-0-9.]+)\)", sub)
                b = re.search(r"\(end ([-0-9.]+) ([-0-9.]+)\)", sub)
                x0, y0 = float(a.group(1)), float(a.group(2))
                x1, y1 = float(b.group(1)), float(b.group(2))
                lines.append({"layer": layer, "w": w, "kind": "line",
                              "p": [(x0, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0)]})
            elif lm.group(1) == "poly":
                pts = [(float(a), float(b))
                       for a, b in re.findall(r"\(xy ([-0-9.]+) ([-0-9.]+)\)", sub)]
                if pts:
                    lines.append({"layer": layer, "w": w, "kind": "line",
                                  "p": pts + [pts[0]]})

        texts = []
        for pm in re.finditer(r'\(property "Reference" "([^"]+)"', blk):
            sub = _sexp(blk, pm.start())
            layer = re.search(r'\(layer "([^"]+)"\)', sub)
            at2 = re.search(r"\(at ([-0-9.]+) ([-0-9.]+)(?: ([-0-9.]+))?\)", sub)
            if not at2 or not layer or "hide" in sub and "(hide yes)" in sub:
                continue
            if not layer.group(1).startswith("F.SilkS"):
                continue
            texts.append({"txt": pm.group(1), "x": float(at2.group(1)),
                          "y": float(at2.group(2)),
                          "rot": float(at2.group(3)) if at2.group(3) else 0.0,
                          "layer": layer.group(1),
                          "size": _num(r"\(size ([-0-9.]+)", sub, 1.0)})
        for tm in re.finditer(r'\(fp_text (?:reference|user) "([^"]+)"', blk):
            sub = _sexp(blk, tm.start() - 1 if False else tm.start())
            layer = re.search(r'\(layer "([^"]+)"\)', sub)
            at2 = re.search(r"\(at ([-0-9.]+) ([-0-9.]+)(?: ([-0-9.]+))?\)", sub)
            if not at2 or not layer or not layer.group(1).startswith("F.SilkS"):
                continue
            txt = tm.group(1)
            if "${" in txt:
                continue
            texts.append({"txt": txt, "x": float(at2.group(1)), "y": float(at2.group(2)),
                          "rot": float(at2.group(3)) if at2.group(3) else 0.0,
                          "layer": layer.group(1),
                          "size": _num(r"\(size ([-0-9.]+)", sub, 1.0)})

        parts.append({"ref": ref.group(1) if ref else "", "x": fx, "y": fy, "rot": frot,
                      "pads": pads, "silk": lines, "texts": texts})

    return outline, tracks, parts, vias, shapes


def _xf(x: float, y: float, rot: float):
    """Footprint-lokal -> Board-Koordinaten (KiCad dreht mathematisch positiv)."""
    a = math.radians(rot)
    return (x * math.cos(a) - y * math.sin(a), x * math.sin(a) + y * math.cos(a))


def draw(outline, tracks, parts, vias, shapes, side: str, path: str,
         dip: float = 0.0):
    merge = side == "bottom"
    fig_w = 15.0
    xs = [p[0] for p in outline]
    ys = [p[1] for p in outline]
    span_x = max(xs) - min(xs)
    span_y = max(ys) - min(ys)
    fig_h = fig_w * (span_y + span_x * dip) / span_x

    fig = plt.figure(figsize=(fig_w, fig_h))
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_facecolor("none")
    fig.patch.set_alpha(0)

    def sx(x):
        return -x if merge else x

    # board with a soft edge
    poly = [(sx(x), y) for x, y in outline]
    for lw, al in ((9, 0.05), (4.5, 0.10), (2.2, 0.18)):
        ax.add_patch(Polygon(poly, closed=True, facecolor="none", edgecolor=MASK_EDGE,
                             linewidth=lw, alpha=al, joinstyle="round", zorder=1))
    ax.add_patch(Polygon(poly, closed=True, facecolor=MASK, edgecolor=MASK_EDGE,
                         linewidth=1.1, joinstyle="round", zorder=2))

    # faint gradient in the mask so the surface does not look dead
    import numpy as np
    g = np.linspace(0.0, 1.0, 256)
    grad = np.add.outer(g * 0.6, g * 0.4)[..., None]
    base = np.array([plt.matplotlib.colors.to_rgb("#0f2c1a")])
    hi = np.array([plt.matplotlib.colors.to_rgb("#173f26")])
    rgb = base + (hi - base) * grad[::-1]
    img = ax.imshow(rgb, extent=[min(poly, key=lambda q: q[0])[0],
                                 max(poly, key=lambda q: q[0])[0],
                                 max(ys), min(ys)],
                    aspect="auto", zorder=2.5, interpolation="bilinear")
    img.set_clip_path(Polygon(poly, closed=True, transform=ax.transData))

    mm2pt = fig_w * 72.0 / (span_x * 1.06)
    clip = Polygon(poly, closed=True, transform=ax.transData)

    copper_top, copper_bot = (CU_BOT, CU_TOP) if merge else (CU_TOP, CU_BOT)
    for t in tracks:
        near = t["layer"] == ("B.Cu" if merge else "F.Cu")
        col = copper_top if near else copper_bot
        ln, = ax.plot([sx(t["x1"]), sx(t["x2"])], [t["y1"], t["y2"]],
                      color=col, solid_capstyle="round", zorder=3 if near else 2.6,
                      linewidth=max(0.5, t["w"] * mm2pt * 1.25),
                      alpha=1.0 if near else 0.45)
        ln.set_clip_path(clip)

    # pads and drills
    for part in parts:
        for p in part["pads"]:
            lx, ly = _xf(p["x"], p["y"], part["rot"])
            px, py = sx(part["x"] + lx), part["y"] + ly
            rot = part["rot"] + p["rot"]
            if p["kind"] == "circle" or abs(p["w"] - p["h"]) < 1e-6:
                ax.add_patch(Circle((px, py), p["w"] / 2, facecolor=PAD if p["gold"] else MASK,
                                    edgecolor=PAD_EDGE if p["gold"] else MASK_EDGE,
                                    linewidth=0.5, zorder=4))
            else:
                t = mtransforms.Affine2D().rotate_deg_around(px, py, -rot if merge else rot) \
                    + ax.transData
                r = min(p["w"], p["h"]) * 0.25
                ax.add_patch(Rectangle((px - p["w"] / 2, py - p["h"] / 2), p["w"], p["h"],
                                       facecolor=PAD if p["gold"] else MASK,
                                       edgecolor=PAD_EDGE if p["gold"] else MASK_EDGE,
                                       linewidth=0.5, zorder=4, transform=t,
                                       joinstyle="round"))
                del r
            if p["drill"]:
                ax.add_patch(Circle((px, py), p["drill"] / 2, facecolor=HOLE,
                                    edgecolor="none", zorder=5))

    # vias: copper ring plus drill
    for v in vias:
        ax.add_patch(Circle((sx(v["x"]), v["y"]), v["size"] / 2, facecolor=PAD,
                            edgecolor=PAD_EDGE, linewidth=0.4, zorder=4))
        ax.add_patch(Circle((sx(v["x"]), v["y"]), v["drill"] / 2, facecolor=HOLE,
                            edgecolor="none", zorder=5))

    # board-level silk (the plant logo between the thumb rows)
    for sh in shapes:
        if sh["layer"].startswith("B.SilkS") != merge:
            continue
        l, = ax.plot([sx(x) for x, _ in sh["p"]], [y for _, y in sh["p"]],
                     color=SILK, alpha=0.85, solid_capstyle="round",
                     linewidth=max(0.6, sh["w"] * mm2pt), zorder=6.5)
        l.set_clip_path(clip)

    # silkscreen + references
    for part in parts:
        for ln in part["silk"]:
            if ln["layer"].startswith("B.SilkS") != merge:
                continue
            pts = [_xf(x, y, part["rot"]) for x, y in ln["p"]]
            gx = [sx(part["x"] + x) for x, _ in pts]
            gy = [part["y"] + y for _, y in pts]
            l, = ax.plot(gx, gy, color=SILK, alpha=0.55, solid_capstyle="round",
                         linewidth=max(0.45, ln["w"] * mm2pt),
                         zorder=6 if merge else 5.5)
            l.set_clip_path(clip)
        for tx in part["texts"]:
            if tx["layer"].startswith("B.SilkS") != merge:
                continue
            lx, ly = _xf(tx["x"], tx["y"], part["rot"])
            ax.text(sx(part["x"] + lx), part["y"] + ly, tx["txt"],
                    ha="center", va="center", color=REF, alpha=0.9,
                    fontsize=max(2.6, tx["size"] * mm2pt * 0.95),
                    rotation=(-(part["rot"] + tx["rot"]) if merge
                              else part["rot"] + tx["rot"]),
                    zorder=7)

    ax.set_xlim(min(sx(x) for x in xs) - span_x * 0.02,
                max(sx(x) for x in xs) + span_x * 0.02)
    ax.set_ylim(max(ys) + span_y * 0.06, min(ys) - span_y * 0.06)
    ax.set_aspect("equal")
    ax.axis("off")
    fig.savefig(path, dpi=200, transparent=True)
    plt.close(fig)
    print("OK", os.path.relpath(path, ROOT),
          f"({sum(len(p['pads']) for p in parts)} pads, {len(tracks)} tracks, "
          f"{len(vias)} vias)")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--view", choices=["top", "bottom", "both"], default="both")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()

    outline, tracks, parts, vias, shapes = parse_board(PCB)
    xs = [p[0] for p in outline]
    ys = [p[1] for p in outline]
    print(f"Board {max(xs) - min(xs):.1f} x {max(ys) - min(ys):.1f} mm | "
          f"{len(tracks)} tracks | {len(vias)} vias | {len(parts)} footprints | "
          f"{sum(len(p['pads']) for p in parts)} Pads | "
          f"{sum(len(p['silk']) for p in parts)} Silk-Linien")
    if args.check:
        for p in parts:
            print(f"  {p['ref']:>4} at ({p['x']:7.2f},{p['y']:6.2f}) rot {p['rot']:+.0f} "
                  f"pads={len(p['pads'])} silk={len(p['silk'])}")
        return

    os.makedirs(OUT, exist_ok=True)
    if args.view in ("top", "both"):
        draw(outline, tracks, parts, vias, shapes, "top",
             os.path.join(OUT, "board_front.png"))
    if args.view in ("bottom", "both"):
        draw(outline, tracks, parts, vias, shapes, "bottom",
             os.path.join(OUT, "board_back.png"))


if __name__ == "__main__":
    sys.exit(main())
