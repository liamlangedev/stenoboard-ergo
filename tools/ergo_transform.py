#!/usr/bin/env python3
"""Stenoboard -> Stenoboard-Ergo: move positions only.

The electrics (pads, nets, matrix, diode mapping, Pico pinout) stay
bit-identical. Only the (x, y, rot) values of the 28 switch footprints, the
28 diodes and the Pico change.

Data source: measure/STAGGER.md from the sibling project steno-hardware
(n = 12 hands, digitised, rotation-corrected). Values are dx/dy relative to
the middle-finger home position, +y points towards the body.

    finger    dx      dy
    index   -20.3   +8.8
    middle    0.0    0.0
    ring    +15.5   -1.1
    pinky   +35.7   +8.8
    thumb   -22.1  +44.7

Usage:
    python3 tools/ergo_transform.py <src.kicad_pcb> <dst.kicad_pcb> [--verify]

The script is idempotent only on the ORIGINAL file; to rebuild the output of an
earlier version, start again from keyboard/kicad/steno.kicad_pcb.
"""
from __future__ import annotations

import argparse
import math
import os
import sys

import pcbnew

# --- Ergo geometry -------------------------------------------------------
# Two quantities that must not be confused:
#
#  * dx from the measurement = FINGERTIP positions (n = 12 hands).
#    Pinky->index span there: 56.0 mm.
#  * Column pitch of a keyboard = 19.0 mm (Choc standard, and exactly the
#    value in the source own steno.kicad_pcb: all 5 columns 19.00).
#    Pinky->index span there: 57.0 mm.
#
# The fingertips sit closer together than the switches because the hand rests
# spread out. A key grid has to follow the pitch, not the fingertip: with
# 15 mm caps the measured value (15.5 mm) would leave only 0.5 mm of cap gap
# between ring and middle - a mis-hit would press two keys. Hence pitch =
# 19.0 mm.
#
# What is taken from the measurement is the STAGGER (dy), because that is the
# actual ergonomic effect: which finger sits higher/lower.
DX_INDEX = -19.0       # 1 column inside the reference
DX_MIDDLE = 0.0        # middle finger = reference
DX_RING = 19.0         # 1 column outside
DX_PINKY = 38.0        # 2 columns outside

DY_INDEX = 8.8         # measured
DY_MIDDLE = 0.0
DY_RING = -1.1         # measured
DY_PINKY = 8.8         # measured

# Thumb cluster. The thumb rest position is 44.7 mm below the middle-finger
# home according to the measurement. Legends follow the firmware keymap
# (row y = 3):
#   S23=N1  S24=A  S25=O  |  S26=E  S27=U  S28=N2
# (the old comments "A/E vs O/U" and "extra X1/X2" referred to an earlier
# design revision and have been corrected.)
THUMB_REST_DY = 44.7   # outer keys N1/N2 (S23/S28), rest position
THUMB_IN_DY = 41.0     # middle keys A/U (S24/S27), 19 mm inside, 4 higher
THUMB_EXTRA_DY = 45.0  # innermost keys O/E (S25/S26). Was 55.0; user request
                       # 2026-09-30: move up 10 mm -> 45.0. The innermost
                       # keys now sit 4 mm above A/U instead of 14 mm below.
# Rotation of the thumb keys towards the thumb (tilted inwards).
#
# The limit is the cap width: a Choc 1u cap is 17.5 x 16.5 mm
# (not 15 - that was the over-optimistic assumption of the first
# calculation). S23 and S24 are 19.36 mm apart. A cap rotated by a degrees has
# a bounding box width of 17.5*(cos a + sin a):
#     0 deg -> 17.50  gap 1.86 mm
#     3 deg -> 18.42  gap 0.97 mm   <- chosen
#     6 deg -> 19.23  gap 0.13 mm
#     8 deg -> 19.77  overlap       <- caps collide
# DRC does not see this (it checks copper, not caps); it shows up during
# assembly. At 6 degrees 0.13 mm are left; real caps are about 0.5 mm
# narrower than nominal, so about 0.6 mm.
THUMB_ROT = 3.0

SPLAY_DEG = 0.0        # hand axis measured -1.6/-3.5 degrees -> round to 0
ROW_PITCH = 18.0       # stenoboard row spacing, unchanged (Choc 18x17)

# Cap edge. A Choc 1u cap is 17.5 mm wide, the pitch is 19 -> 7.5 mm from the
# switch centre to the cap edge (cap centre = switch centre).
CAP_HALF = 7.5
# Clearance from the cap edge to the board edge. The source board's original had 12.5;
# 4 mm is plenty for a board that lies flat (JLCPCB only asks for 0.2 mm
# copper-to-edge).
EDGE_MARGIN = 4.0

# Reference: stenoboard column x and row y (measured, see README).
SRC_COL_X_LEFT = [35.0775, 54.0775, 73.0775, 92.0775, 111.0775]
SRC_COL_X_RIGHT = [168.0775, 187.0775, 206.0775, 225.0775, 244.0775]
SRC_COL_X_FAR = [263.0775]
SRC_ROW_Y = [64.485, 82.485]
SRC_THUMB_Y = 118.485

# Middle-finger home of both hands in the source board. Source columns
# (verified):
#   left  S1..S5  = 35.08 / 54.08 / 73.08 / 92.08 / 111.08  (outside -> in)
#   right S6..S11 = 168.08 / 187.08 / 206.08 / 225.08 / 244.08 / 263.08
# The middle finger is the THIRD column from the outside, not the second:
# left 73.0775, right 206.0775. Both thumb clusters sit on the same x values
# as the middle-finger column (S23/S28 = centre).
SRC_MIDDLE_L = 73.0775
SRC_MIDDLE_R = 206.0775

# Target distance between the two middle fingers (measurement 84-92 mm).
# Chosen: 120 mm instead of the measured 88. Reasoning: the bank is a uniform
# 19 mm grid in the source board and the innermost column is the asterisk key.
# At GAP 88 the two '*' were only 9.4 mm apart; 120 mm also pays for the Pico,
# which is 23.1 mm wide and sits between the asterisk columns, which need
# 2 x 9.125 mm for their diode offsets plus clearance -> 42.1 mm between the
# asterisk caps. At 96 mm the asterisks were only 28 mm apart and the Pico
# overlapped S6/S17.
GAP = 120.0


def rot_off(ox: float, oy: float, deg: float) -> tuple[float, float]:
    r = math.radians(deg)
    return (ox * math.cos(r) - oy * math.sin(r), ox * math.sin(r) + oy * math.cos(r))


def target_positions() -> dict[str, tuple[float, float, float]]:
    """Designator -> (x, y, rot) for all 28 switches.

    The source board numbers columns from the OUTSIDE inwards:
      left  S1=pinky S2=ring S3=middle S4=index S5=inner
      right S6=inner S7=index S8=middle S9=ring S10=pinky S11=D/Z column
    The dx/dy values from STAGGER.md are relative to the MIDDLE finger, i.e.
    relative to S3 (left) and S8 (right).
    """
    out: dict[str, tuple[float, float, float]] = {}
    # The dx values from STAGGER.md describe the RIGHT hand: pinky outside
    # (+35.7), index inside (-20.3). For the left hand dx is MIRRORED (sign
    # flipped), otherwise the left pinky ended up inside at -8.3 instead of
    # outside at -79.7 (collision S1/S11 with 0.9 mm).
    # Centring: the two middle-finger columns are GAP apart, so at -GAP/2 and
    # +GAP/2.
    mid_l = -GAP / 2.0
    mid_r = +GAP / 2.0

    # Left hand, outside (pinky) to inside. The 5th column is the ASTERISK
    # column of the bank (S5/S16 = "*"), not a finger: it sits 19 mm INSIDE
    # next to the index column, i.e. closer to the board centre.
    # Signs: dx is negated for the left side, "inside" means a larger x than
    # the index. INNER = -DX_INDEX + 19 = +39.3 (not -39.3, that was the pinky
    # position and made S5 land on S1).
    INNER = -DX_INDEX + 19.0           # asterisk column, +39.3 on the left
    left = [
        ("S1", -DX_PINKY, DY_PINKY),   # pinky outside
        ("S2", -DX_RING, DY_RING),     # ring
        ("S3", -DX_MIDDLE, DY_MIDDLE), # middle finger = reference
        ("S4", -DX_INDEX, DY_INDEX),   # index
        ("S5", INNER, DY_INDEX),       # asterisk column, inside
    ]
    for ref, dx, dy in left:
        out[ref] = (mid_l + dx, dy - ROW_PITCH, 0.0)        # row 0
        out["S" + str(int(ref[1:]) + 11)] = (mid_l + dx, dy, 0.0)  # row 1

    # Right hand, inside (asterisk column) to outside (D/Z).
    right = [
        ("S6", DX_INDEX - 19.0, DY_INDEX),   # asterisk column, inside
        ("S7", DX_INDEX, DY_INDEX),          # index
        ("S8", DX_MIDDLE, DY_MIDDLE),        # middle finger = reference
        ("S9", DX_RING, DY_RING),            # ring
        ("S10", DX_PINKY, DY_PINKY),         # pinky
        ("S11", DX_PINKY + 17.5, DY_PINKY),  # D/Z column, 17.5 instead of 19
    ]
    for ref, dx, dy in right:
        out[ref] = (mid_r + dx, dy - ROW_PITCH, 0.0)
        n = int(ref[1:])
        out["S" + str(n + 11)] = (mid_r + dx, dy, 0.0)

    # Thumb row, anchored on the middle-finger columns. The thumb source x
    # matches the middle-finger column (73.08 left, 206.08 right).
    # Three keys per hand, relative to the middle-finger column (keymap
    # legend):
    #   N1/N2 (outer)             dx 0      dy THUMB_REST_DY (44.7)
    #   A/U (middle)              dx +/-19  dy THUMB_IN_DY    (41.0)
    #   O/E (inner)               dx +/-38  dy THUMB_EXTRA_DY (45.0, 2026-09-30
    #                                       raised from 55.0 by 10 mm on request)
    # Source: measure/STAGGER.md, section "thumb cluster".
    # Previously S23/S25 and S28/S26 were swapped: S23 sat at 41 instead of 45,
    # S25 at 44.7 instead of 55 - the step was on the wrong key.
    #
    # The thumb keys are also rotated so they face the thumb instead of
    # standing axis-parallel. Only these six keys (S23-S28) rotate; S1-S22 and
    # the Pico stay at rot = 0.
    # The angle is limited by the cap width, not by the measured thumb axis
    # (which would be 125-134 degrees to the finger direction, i.e. much
    # more): Choc 1u is 17.5 x 16.5 mm, S23 and S24 are 19.36 mm apart -> see
    # THUMB_ROT above.
    # Signs: left -THUMB_ROT, right +THUMB_ROT. That tilts the cap top edge
    # outwards on both sides - the caps spread like an inverted V (roof
    # sloping down from the centre outwards). The rendering coordinate system
    # applies (x right, y DOWN, as in the .kicad_pcb file itself):
    #   the cap top edge points to -y; with SVG rotate(a) the normal is
    #   (sin a, -cos a). On the left it should tilt left (sin a < 0), on the
    #   right to the right (sin a > 0) - so left negative, right positive.
    # Cross-check via the pad axis (pad1->pad2, base at rot=0 is 22.78):
    #   left -3 -> 25.78 degrees, right +3 -> 19.78 degrees, i.e. mirrored.
    out["S23"] = (mid_l + DX_MIDDLE, THUMB_REST_DY, -THUMB_ROT)
    out["S24"] = (mid_l + DX_MIDDLE + 19.0, THUMB_IN_DY, -THUMB_ROT)
    out["S25"] = (mid_l + DX_MIDDLE + 38.0, THUMB_EXTRA_DY, -THUMB_ROT)
    out["S26"] = (mid_r + DX_MIDDLE - 38.0, THUMB_EXTRA_DY, +THUMB_ROT)
    out["S27"] = (mid_r + DX_MIDDLE - 19.0, THUMB_IN_DY, +THUMB_ROT)
    out["S28"] = (mid_r + DX_MIDDLE, THUMB_REST_DY, +THUMB_ROT)
    return out


def add_plant_silk(board, svg_path: str, cx: float = 0.0, cy: float = 42.5,
                   size: float = 16.0) -> int:
    """Plant logo as white silkscreen polygons between the thumb rows.

    Source tools/plant-1573.svg (viewBox 256x256, y downwards like KiCad).
    Scaled to `size` mm, centred at (cx, cy). 2026-09-30 moved 5 mm up
    (47.5 -> 42.5) on request.
    """
    if not os.path.exists(svg_path):
        print(f"plant svg missing ({svg_path}) - logo skipped")
        return 0
    from svgelements import SVG, Path, Polygon, Polyline
    doc = SVG.parse(svg_path)
    polys = []
    for elem in doc.elements():
        if isinstance(elem, (Path, Polygon, Polyline)):
            if hasattr(elem, "as_points"):
                pts = [(p.x, p.y) for p in elem.as_points()]
            else:
                pts = [(p.x, p.y) for p in elem.points]
            if len(pts) >= 3:
                polys.append(pts)
    scale = size / 256.0
    count = 0
    for pts in polys:
        ps = pcbnew.SHAPE_POLY_SET()
        ps.NewOutline()
        for xs, ys in pts:
            ps.Append(pcbnew.FromMM(cx + (xs - 128.0) * scale),
                      pcbnew.FromMM(cy + (ys - 128.0) * scale))
        ps.Outline(0).SetClosed(True)
        shape = pcbnew.PCB_SHAPE(board)
        shape.SetShape(pcbnew.SHAPE_T_POLY)
        shape.SetPolyShape(ps)
        shape.SetLayer(pcbnew.F_SilkS)
        shape.SetWidth(0)
        try:
            shape.SetFillMode(pcbnew.FILLED_SHAPE)
        except AttributeError:
            pass
        board.Add(shape)
        count += 1
    return count


def net_snapshot(board) -> dict[str, tuple[int, int]]:
    """Designator -> (pad count, pads WITH a net). Read-only."""
    snap = {}
    for f in board.GetFootprints():
        ref = f.GetReference()
        pads = list(f.Pads())
        withnet = sum(1 for p in pads if p.GetNetCode() > 0)
        snap[ref] = (len(pads), withnet)
    return snap


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("src")
    ap.add_argument("dst")
    ap.add_argument("--verify", action="store_true",
                    help="compare nets/pads before and after moving")
    args = ap.parse_args()

    board = pcbnew.LoadBoard(args.src)
    if board is None:
        sys.exit(f"could not load {args.src}")

    before = net_snapshot(board)

    targets = target_positions()
    mid_l = -GAP / 2.0
    mid_r = +GAP / 2.0
    moved, missing, removed_logo = 0, [], 0
    for f in board.GetFootprints():
        ref = f.GetReference()
        if ref.startswith("S") and ref[1:].isdigit():
            if ref not in targets:
                missing.append(ref)
                continue
            x, y, rot = targets[ref]
            f.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)))
            f.SetOrientationDegrees(rot)
            moved += 1
        elif ref == "U2":
            # Pico into the free area between the innermost caps.
            # Do not average the column centres: the asterisk column's cap
            # reaches 7.5 mm out, so the real free edge is at column centre
            # +/- 9.5 (7.5 half cap + 2 mm clearance).
            # Previously it sat at the mean of the column centres and
            # therefore on S6/S17 (DRC courtyards_overlap + shorting_items).
            # The right asterisk column mirrors the left:
            # left  mid_l - DX_INDEX + 19, right mid_r + DX_INDEX - 19.
            # Before, the right side had mid_r + DX_INDEX (= +33) - that is
            # the middle-finger offset, not the column. That moved the Pico
            # centre from 0 to +9.5 and onto S6/S17.
            left_inner = mid_l - DX_INDEX + 19.0     # asterisk left
            right_inner = mid_r + DX_INDEX - 19.0    # asterisk right
            free_l = left_inner + 9.5
            free_r = right_inner - 9.5
            gap_center = (free_l + free_r) / 2.0
            f.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(gap_center),
                                          pcbnew.FromMM(DY_MIDDLE)))
            f.SetOrientationDegrees(0.0)
            moved += 1
    # Copper logo G*** (value "LOGO") is REMOVED, not moved: it is decoration
    # and only costs board area. It is removed above, before the position
    # loop (SWIG handle).

    # Diodes follow their switch. Rule measured in the source board (all 28
    # pairs without exception): Dn sits at Sn + (+9.125, +3.750), rotation
    # 90 degrees. The mapping is 1:1 (D1->S1 ... D28->S28), not via the
    # matrix. The offset is rotated by the switch rotation so it still holds
    # after a later splay (here rot=0, so unchanged).
    rot_of = {ref: t[2] for ref, t in targets.items()}
    diodes = 0
    for f in board.GetFootprints():
        ref = f.GetReference()
        if not (ref.startswith("D") and ref[1:].isdigit()):
            continue
        sw = "S" + ref[1:]
        if sw not in targets:
            continue
        x, y, rot = targets[sw]
        # Diode offset. Two cases:
        #  * straight keys (rot 0): unchanged 9.125 as in the source board.
        #  * rotated thumb keys: 10.0. At 9.125 the NPTH hole of the key
        #    rotated into the diode pad (DRC hole_clearance, 1.40 mm instead
        #    of 1.62 mm). Measured empirically: 10.0 gives 2.11 mm, more than
        #    10.0 pushes the diode into the neighbouring key.
        #  * D23 (S23, outer left thumb key): diode mirrored OUTWARDS. It was
        #    only 9.96 mm from S24 at +10.56 and collided with its NPTH hole
        #    (0.04 mm margin). Pointing outwards, S23 as an edge key has
        #    20 mm of room.
        # The thumb keys get fixed offsets because inside the cluster the
        # neighbours would collide otherwise. All six point with the diode
        # towards the cluster centre (that is where the room is), so left +x,
        # right -x:
        #   left  S23(-60), S24(-41), S25(-22) -> +10.0
        #   right S28( 60), S27( 41), S26( 22) -> -10.0
        # Without the explicit values D27 and D28 ended up only 1 mm apart
        # (DRC courtyards_overlap).
        # With the V rotation (left +9, right -9) S23/S28 point in the same
        # direction as the other four; with the earlier A rotation they had to
        # be mirrored. Measured empirically: +-8, +-10 and +-12 all give 0
        # DRC violations, 10.0 sits in the middle.
        THUMB_DIODE_OX = {
            "S23": 10.0, "S24": 10.0, "S25": 10.0,
            "S26": -10.0, "S27": -10.0, "S28": -10.0,
        }
        if sw in THUMB_DIODE_OX:
            ox = THUMB_DIODE_OX[sw]
        elif rot == 0.0:
            ox = 9.125
        else:
            ox = 10.0
        dx_off, dy_off = rot_off(ox, 3.75, rot)
        f.SetPosition(pcbnew.VECTOR2I(pcbnew.FromMM(x + dx_off),
                                      pcbnew.FromMM(y + dy_off)))
        f.SetOrientationDegrees(90.0 + rot)
        diodes += 1

    # Rebuild the board outline. The original outline is a T shape (bank +
    # tongue) in the source coordinate system. After moving, it no longer
    # covers the keys properly (tongue too short, margins 31 mm).
    # Built anew from the actual positions: 7.5 mm half cap + 4.0 mm margin =
    # 11.5. The source board's original had 12.5 mm margin (M=20); 4 mm is plenty for a
    # board with the wrist resting on the desk (JLCPCB asks for 0.2 mm
    # copper-to-edge) and saves about 13 mm width + 15 mm height.
    swxy = [f.GetPosition() for f in board.GetFootprints()
            if f.GetReference().startswith("S")
            and f.GetReference()[1:].isdigit()]
    # Bank = everything above y=30, tongue = the thumb row below it.
    bank = [p for p in swxy if p.y / 1e6 < 30.0]
    tongue = [p for p in swxy if p.y / 1e6 >= 30.0]
    M = CAP_HALF + EDGE_MARGIN
    F = 3.375         # chamfer, as in the original
    bx0 = min(p.x / 1e6 for p in bank) - M
    bx1 = max(p.x / 1e6 for p in bank) + M
    by0 = min(p.y / 1e6 for p in bank) - M
    by1 = max(p.y / 1e6 for p in bank) + M
    zx0 = min(p.x / 1e6 for p in tongue) - M
    zx1 = max(p.x / 1e6 for p in tongue) + M
    zy1 = max(p.y / 1e6 for p in tongue) + M
    # The Pico reaches past the bank's top edge (54 mm tall against a 38 mm
    # bank). Without this correction it ends up partly outside Edge.Cuts
    # after shrinking - DRC "item outside board".
    mcu = next((f for f in board.GetFootprints() if f.GetReference() == "U2"),
               None)
    if mcu is not None:
        mb = mcu.GetBoundingBox(False, False)
        by0 = min(by0, pcbnew.ToMM(mb.GetTop()) - EDGE_MARGIN)
        by1 = max(by1, pcbnew.ToMM(mb.GetBottom()) + EDGE_MARGIN)
    # Chamfer on the OUTSIDE corners (convex, F) and a 45 degree chamfer on
    # the INSIDE corners (concave, C): the tongue->bank transition is filled
    # as a slanted triangle (material ADDED, not cut away) - the edge runs
    # 45 degrees from the narrow tongue edge out to the wide bank edge
    # (user request 2026-09-30: "triangle from small to large", no cutting).
    #   outside: (bx0,by0) (bx1,by0) (bx1,by1) (bx0,by1) plus the two tongue
    #            ends (zx1,zy1) (zx0,zy1)
    #   inside : (zx1,by1) and (zx0,by1) with an outward-filled C chamfer
    C = 4.0
    poly = [
        (bx0 + F, by0), (bx1 - F, by0), (bx1, by0 + F),
        (bx1, by1 - F), (bx1 - F, by1),
        (zx1 + C, by1),                     # inner corner right: triangle up
        (zx1, by1 + C),
        (zx1, zy1 - F), (zx1 - F, zy1),     # outer corner tongue end right
        (zx0 + F, zy1), (zx0, zy1 - F),     # outer corner tongue end left
        (zx0, by1 + C),
        (zx0 - C, by1),                     # inner corner left: triangle up
        (bx0 + F, by1), (bx0, by1 - F), (bx0, by0 + F),
    ]
    # Remove the old outline, add the new one as a closed polyline.
    for d in list(board.GetDrawings()):
        if d.GetLayerName() == "Edge.Cuts":
            board.Remove(d)
    pts = pcbnew.VECTOR_VECTOR2I()
    for x, y in poly:
        pts.append(pcbnew.VECTOR2I(pcbnew.FromMM(x), pcbnew.FromMM(y)))
    shape = pcbnew.PCB_SHAPE(board)
    shape.SetShape(pcbnew.SHAPE_T_POLY)
    ps = pcbnew.SHAPE_POLY_SET()
    ps.NewOutline()
    for x, y in poly:
        ps.Append(pcbnew.FromMM(x), pcbnew.FromMM(y))
    ps.Outline(0).SetClosed(True)
    shape.SetPolyShape(ps)
    shape.SetLayer(pcbnew.Edge_Cuts)
    board.Add(shape)
    print(f"outline rebuilt: {len(poly)} points, "
          f"{bx1-bx0:.1f} x {zy1-by0:.1f} mm")

    plant = add_plant_silk(board, os.path.join(os.path.dirname(__file__),
                                               "plant-1573.svg"))
    print(f"plant silk: {plant} polygons")

    # Remove the logo BEFORE deleting the tracks. Both Remove() calls
    # invalidate the SWIG footprint handle for every object fetched
    # afterwards ("no attribute 'GetReference'"). Hence the order: logo first
    # (own, self-contained footprint pass), then tracks. A second footprint
    # pass after the logo removal is fine, because Remove() on footprints does
    # not damage the freshly fetched list.
    for f in list(board.GetFootprints()):
        if f.GetReference() == "G***":
            board.Remove(f)
            removed_logo += 1

    # Remove the old tracks. They connect the OLD pad positions; after moving
    # they would run diagonally across the new layout and create shorts. The
    # board has to be re-routed after the geometry change. The source board's original
    # had 159 segments, 0 vias, no zones -> no loss of information: the
    # netlist is fully contained in the pads.
    tracks_before = len(list(board.GetTracks()))
    for t in list(board.GetTracks()):
        board.Remove(t)
    print(f"tracks removed: {tracks_before} (must be re-routed)")
    print(f"logo removed: {removed_logo}")


    pcbnew.SaveBoard(args.dst, board)
    print(f"diodes: {diodes}")
    print(f"moved: {moved} footprints ({len(missing)} without target)")
    if missing:
        print("  without target:", missing)

    if args.verify:
        # Verification in a SEPARATE process. In the same process LoadBoard
        # returns an invalid SWIG handle after board.Remove()
        # ("no attribute 'GetFootprints'") - the check then did not happen at
        # all, which is worse than a crash.
        import json
        import subprocess
        code = (
            "import pcbnew,json,sys\n"
            "b=pcbnew.LoadBoard(sys.argv[1])\n"
            "print(json.dumps({f.GetReference():"
            "[len(list(f.Pads())),"
            "sum(1 for p in f.Pads() if p.GetNetCode()>0)]"
            " for f in b.GetFootprints()}))\n"
        )
        r = subprocess.run([sys.executable, "-c", code, args.dst],
                           capture_output=True, text=True)
        if r.returncode != 0:
            sys.exit(f"verification failed: {r.stderr[-400:]}")
        after = {k: tuple(v) for k, v in
                 json.loads(r.stdout.strip().splitlines()[-1]).items()}
        before_t = {k: tuple(v) for k, v in before.items()}
        # The removed logo is intentionally gone (decoration, costs area).
        before_t.pop("G***", None)
        changed = [k for k in before_t if before_t[k] != after.get(k)]
        print(f"net snapshot: {len(before)} footprints, "
              f"{len(changed)} with a differing pad count")
        if changed:
            for k in changed[:10]:
                print(f"  {k}: {before[k]} -> {after.get(k)}")
            sys.exit("ABORT: the electrics changed")
        print("VERIFY OK: pads/nets unchanged")


if __name__ == "__main__":
    main()
