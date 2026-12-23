#!/usr/bin/env /usr/bin/python3
"""Claudecopter rev A: build claudecopter.kicad_pcb from the schematic's netlist and place the parts.

Board: 29 x 29 mm core plus four tapered lobes into the gaps between the ducts (plus shape, Greg 12-17),
42 x 42 mm overall, 4 layers, 0.8 mm. Origin = top-left of the bounding box, +y = rear (front tip is y = 0).
Mounting holes 1.5 mm on a 25.5 mm square (whoop pattern), parts on both sides (Greg, 2026-12-16).
ANCHORS fix the big parts (floorplan); everything else is placed greedily on its SIDE, at the free
spot nearest the pads it shares signal nets with. Routing is a later step.

    /usr/bin/python3 generator/place.py        (after bash generator/verify.sh)
"""
import math
import os
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import design  # noqa: E402

NAME = 'claudecopter'
SCH = os.path.join(ROOT, NAME + '.kicad_sch')
PCB = os.environ.get('CC_PCB') or os.path.join(ROOT, NAME + '.kicad_pcb')   # CC_PCB: trial boards
FPDIR = '/usr/share/kicad/footprints'
from shapely.geometry import Polygon, Point, box as sbox  # noqa: E402
import numpy as np  # noqa: E402

D = 6.5                               # lobe reach past the 29 mm core (duct gap allows it to +/-21 from centre)
CORE = 29.0
W = H = CORE + 2 * D                  # 42 x 42 bounding box
C = W / 2
LOBE_BASE, LOBE_TIP = 6.6, 5.0        # lobe half-widths at the core edge and the tip (6.6: 0.6 mm to the ducts, review 12-17)
R_TIP = 0.5                           # lobe tip corner radius (1.5 let the USB-C shell hang off the rear tip, review 12-17)
FRONT_EXT = 3.0                       # front lobe runs 3 mm further forward (to y = -3), straight-sided at the tip half-width, so Walsin's
                                      # 6 x 6 mm antenna clearance fits above the CC2500 (Greg, 12-18, 2 mm; 3 mm needed for the balun and its ground vias); 0.63 mm to the front ducts


def _shape():
    core = sbox(D, D, D + CORE, D + CORE).buffer(-1.5, join_style=1).buffer(1.5, join_style=1)   # round core corners
    k = (LOBE_BASE - LOBE_TIP) / D
    s = core
    for ang in range(4):                     # lobes run 1 mm into the core so only their tips get rounded
        pts = [(C - LOBE_BASE - k, D + 1), (C - LOBE_TIP, 0), (C + LOBE_TIP, 0), (C + LOBE_BASE + k, D + 1)]
        if ang == 0 and FRONT_EXT:
            pts = pts[:2] + [(C - LOBE_TIP, -FRONT_EXT), (C + LOBE_TIP, -FRONT_EXT)] + pts[2:]
        for _ in range(ang):
            pts = [(W - y, x) for x, y in pts]   # rotate 90 about the centre
        s = s.union(Polygon(pts).buffer(-R_TIP, join_style=1).buffer(R_TIP, join_style=1))
    s = s.buffer(0.8, join_style=1).buffer(-0.8, join_style=1)          # fillet where the lobes meet the core
    return s.simplify(0.01)


SHAPE = _shape()
_INNER = {}


def inside(x, y, margin):
    """Point (x, y) at least margin mm inside the board outline."""
    if margin not in _INNER:
        _INNER[margin] = SHAPE.buffer(-margin)
    return _INNER[margin].contains(Point(x, y))


HOLES = [(D + 1.75, D + 1.75), (D + 27.25, D + 1.75), (D + 1.75, D + 27.25), (D + 27.25, D + 27.25)]
HOLE_D = 1.5
HOLE_KEEP = 2.5                       # radius kept clear of parts (screw head / damper)
ANT_KEEP = (C - 8.0, -FRONT_EXT - 1, C + 0.9, 6.0 - FRONT_EXT)  # Walsin 6 x 6 mm empty area at the front-left corner of the front lobe, ground edge 0.36 mm past the feed neck (12-18). Was (C - 6.5, 0.0, C + 1.5, 3.6): antenna copper keep-out (x0, y0, x1, y1), all layers but the feed: front lobe tip (AE1 1.5 mm left; right edge 1 mm past its feed end so the match parts have plane under them, 12-17)
EDGE = 0.3
GAP = 0.0                             # mm between courtyards (0.15 and 0.45 both routed worse, 12-16)
OX, OY = 100.0, 60.0
mm = pcbnew.FromMM

# ref: (x, y, rotation, side)
ANCHORS = {                           # plus-shape floorplan (12-17): radio forward into the front lobe, USB in the rear lobe
    # RF chain (12-18, Walsin layout): antenna in a 6 x 6 mm clearance at the front-left corner of the 3 mm longer front lobe;
    # balun + filter + L5 match hand-placed in the column right of it (build/rf_hand.json, checked by build/rf_hand.py).
    # RF_N climbs x = C to y 3.9, RF_P nests under it to y 4.92, so they never cross. Shunt GND vias: build/walsin_apply.py.
    'AE1': (C - 2.24, -FRONT_EXT + 1.74, 0, 'F'),   # Walsin land pattern, feed neck ends 0.36 mm short of the ground edge (C + 0.9), 12-18
    'L5': (C + 1.95, -1.26, 180, 'F'),
    'C124': (C + 3.50, -1.65, 90, 'F'),
    'L122': (C + 3.50, 0.35, 90, 'F'),
    'C123': (C + 1.95, 0.93, 180, 'F'),
    'C121': (C + 2.30, 4.92, 0, 'F'),
    'C122': (C + 4.22, 3.95, 0, 'F'),
    'C131': (C + 1.90, 3.90, 0, 'F'),
    'C132': (C + 3.00, 1.95, 0, 'F'),
    'L121': (C + 4.48, 2.45, 90, 'F'),
    'L131': (C + 1.45, 2.42, 90, 'F'),
    'U4': (C, 8.4, 90, 'F'),
    'Y2': (C + 5.2, 8.6, 0, 'F'),
    'U2': (D + 13.4, D + 13.6, 0, 'F'),
    'U3': (D + 13.4, D + 19.8, 0, 'F'),        # gyro below U2, facing its SPI pins (trial a, 12-17)
    'J3': (C, H - 3.75, 0, 'F'),
    'J4': (D + 25.7, D + 21.0, 90, 'F'),     # M1 rear-right
    'J5': (D + 25.7, D + 8.0, 90, 'F'),      # M2 front-right
    'J6': (D + 3.3, D + 21.0, 270, 'F'),     # M3 rear-left
    'J7': (D + 3.3, D + 8.0, 270, 'F'),      # M4 front-left
    'J1': (D + 7.6, D + 25.6, 0, 'B'),        # battery pads, rear underside
    'J2': (D + 21.4, D + 25.6, 0, 'B'),
}
import json  # noqa: E402
ANCHORS.update({k: tuple(v) for k, v in json.loads(os.environ.get('CC_ANCH', '{}')).items()})   # trial overrides
FRONT = {'C51', 'R171', 'C81', 'C101', 'C16', 'C17', 'C18', 'C19', 'C20', 'C121', 'C122', 'C123', 'C124',
         'C131', 'C132', 'L121', 'L122', 'L131', 'L5', 'C14', 'C15', 'D7', 'R4'}
POWER = {'GND', '+3V3'}
RING = (1.4, 0.9)                     # fanout band round U2/U3/U4 kept free on the bottom: out, in (mm)
RINGS = []


def P(x, y):
    return pcbnew.VECTOR2I(mm(OX + x), mm(OY + y))


def netlist():
    with tempfile.NamedTemporaryFile(suffix='.xml', delete=False) as f:
        out = f.name
    subprocess.run(['kicad-cli', 'sch', 'export', 'netlist', '--format', 'kicadxml', '-o', out, SCH],
                   check=True, capture_output=True)
    t = ET.parse(out)
    os.unlink(out)
    comps = {}
    for c in t.find('components'):
        props = {p.get('name') for p in c.findall('property')}
        comps[c.get('ref')] = (c.findtext('footprint'), c.findtext('value'), c.findtext('tstamps'), 'dnp' in props)
    pads = {}
    for n in t.find('nets'):
        for node in n.findall('node'):
            pads[(node.get('ref'), node.get('pin'))] = n.get('name')
    return comps, pads


def load_fp(fpid):
    lib, name = fpid.split(':')
    fp = pcbnew.FootprintLoad(os.path.join(FPDIR, lib + '.pretty'), name)
    if fp is None:
        raise SystemExit('footprint not found: ' + fpid)
    fp.SetFPID(pcbnew.LIB_ID(lib, name))
    return fp


def setup(board):
    board.SetCopperLayerCount(4)
    ds = board.GetDesignSettings()
    ds.SetBoardThickness(mm(0.8))
    nc = ds.m_NetSettings.GetDefaultNetclass()
    nc.SetClearance(mm(0.1))
    nc.SetTrackWidth(mm(0.127))
    nc.SetViaDiameter(mm(0.45))
    nc.SetViaDrill(mm(0.25))
    ds.m_MinClearance = mm(0.09)
    ds.m_TrackMinWidth = mm(0.09)
    ds.m_ViasMinSize = mm(0.4)
    ds.m_MinThroughDrill = mm(0.2)
    ds.m_CopperEdgeClearance = mm(0.25)
    ds.m_HoleClearance = mm(0.2)                    # 0.45/0.25 via + 0.1 gap = 0.2 (JLC 4-layer: confirm)
    ds.m_NetSettings.ClearNetclassPatternAssignments()
    for name, width, clr, pats in [('Battery', 0.8, 0.15, ['/VBAT']),             # all four motors, ~4 A (review 12-17)
                                   ('Power', 0.4, 0.15, ['/MOT*_N', '/VIN']),
                                   ('Supply', 0.25, 0.1, ['+3V3', '/VBUS']),     # VBUS: USB power for setup only, ~100 mA
                                   ('RF', 0.25, 0.1, ['/RF_*', '/ANT_FEED', '/RFN_B', '/RFP_B'])]:
        c = pcbnew.NETCLASS(name)
        c.SetClearance(mm(clr))
        c.SetTrackWidth(mm(width))
        c.SetViaDiameter(mm(0.45))
        c.SetViaDrill(mm(0.25))
        ds.m_NetSettings.SetNetclass(name, c)
        for pat in pats:
            ds.m_NetSettings.SetNetclassPatternAssignment(pat, name)
    board.SetLayerType(pcbnew.In1_Cu, pcbnew.LT_POWER)     # solid GND under everything (RF reference)


def outline(board):
    pts = list(SHAPE.exterior.coords)
    for (ax, ay), (bx, by) in zip(pts, pts[1:]):
        sh = pcbnew.PCB_SHAPE(board, pcbnew.SHAPE_T_SEGMENT)
        sh.SetStart(P(ax, ay)); sh.SetEnd(P(bx, by)); sh.SetLayer(pcbnew.Edge_Cuts); sh.SetWidth(mm(0.1))
        board.Add(sh)


def holes(board):
    for i, (x, y) in enumerate(HOLES, 1):
        fp = pcbnew.FOOTPRINT(board)
        fp.SetReference('H%d' % i)
        fp.SetFPID(pcbnew.LIB_ID('Claudecopter', 'MountingHole_1.5mm_NPTH'))
        fp.SetValue('M1.4')
        fp.Reference().SetVisible(False)
        fp.SetAttributes(pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES | pcbnew.FP_BOARD_ONLY)
        pad = pcbnew.PAD(fp)
        pad.SetAttribute(pcbnew.PAD_ATTRIB_NPTH)
        pad.SetShape(pcbnew.F_Cu, pcbnew.PAD_SHAPE_CIRCLE)
        pad.SetSize(pcbnew.F_Cu, pcbnew.VECTOR2I(mm(HOLE_D), mm(HOLE_D)))
        pad.SetDrillSize(pcbnew.VECTOR2I(mm(HOLE_D), mm(HOLE_D)))
        pad.SetLayerSet(pcbnew.LSET.AllCuMask())
        fp.Add(pad)
        fp.SetPosition(P(x, y))
        board.Add(fp)


def keepout(board, box, layers, name):
    z = pcbnew.ZONE(board)
    z.SetIsRuleArea(True)
    z.SetDoNotAllowTracks(True); z.SetDoNotAllowVias(True); z.SetDoNotAllowCopperPour(True)
    z.SetDoNotAllowPads(False); z.SetDoNotAllowFootprints(False)
    ls = pcbnew.LSET()
    for l in layers:
        ls.AddLayer(l)
    z.SetLayerSet(ls)
    z.SetZoneName(name)
    ol = z.Outline(); ol.NewOutline()
    x0, y0, x1, y1 = box
    for x, y in [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]:
        ol.Append(mm(OX + x), mm(OY + y))
    board.Add(z)


# ------------------------------------------------------------------ placement
def crtyd(fp, side):
    cy = fp.GetCourtyard(pcbnew.B_CrtYd if side == 'B' else pcbnew.F_CrtYd)
    bb = cy.BBox() if cy.OutlineCount() else fp.GetBoundingBox(False)
    return (pcbnew.ToMM(bb.GetLeft()) - OX, pcbnew.ToMM(bb.GetTop()) - OY,
            pcbnew.ToMM(bb.GetRight()) - OX, pcbnew.ToMM(bb.GetBottom()) - OY)


def put(fp, x, y, rot, side):
    if fp.IsFlipped():
        fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
    fp.SetPosition(P(x, y))
    fp.SetOrientationDegrees(rot)
    if side == 'B':
        fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)


def overlaps(a, b, gap=0.0):
    return not (a[2] + gap <= b[0] or b[2] + gap <= a[0] or a[3] + gap <= b[1] or b[3] + gap <= a[1])


MG = 0.05                                     # inside-mask grid (mm)
_NM = int(round(W / MG)) + 1
_Y0 = -FRONT_EXT                              # mask rows start at the front lobe tip
_NY = int(round((W - _Y0) / MG)) + 1
_xs = np.arange(_NM) * MG
_ys = np.arange(_NY) * MG + _Y0
_inner = SHAPE.buffer(-EDGE)
from shapely import vectorized  # noqa: E402
_mask = vectorized.contains(_inner, *np.meshgrid(_xs, _ys))          # [iy, ix]
_bad = np.pad((~_mask).astype(np.int32).cumsum(0).cumsum(1), ((1, 0), (1, 0)))


def in_board(x0, y0, x1, y1):
    i0, j0 = int(math.floor((y0 - _Y0) / MG)), int(math.floor(x0 / MG))
    i1, j1 = int(math.ceil((y1 - _Y0) / MG)) + 1, int(math.ceil(x1 / MG)) + 1
    if i0 < 0 or j0 < 0 or i1 > _NY or j1 > _NM:
        return False
    return _bad[i1, j1] - _bad[i0, j1] - _bad[i1, j0] + _bad[i0, j0] == 0


def legal(box, side, taken):
    x0, y0, x1, y1 = box
    if not in_board(x0, y0, x1, y1):
        return False
    for hx, hy in HOLES:
        cx, cy = min(max(hx, x0), x1), min(max(hy, y0), y1)
        if math.hypot(cx - hx, cy - hy) < HOLE_KEEP:
            return False
    if overlaps(box, ANT_KEEP):                   # both sides since 12-18 (AE1 and the RF chain are anchored, not placed here)
        return False
    if side == 'B':                                   # leave the via ring round the top chips' pins
        for o, i in RINGS:
            if overlaps(box, o) and not (box[0] >= i[0] and box[1] >= i[1] and box[2] <= i[2] and box[3] <= i[3]):
                return False
    return not any(overlaps(box, t, GAP) for t in taken[side])


def build():
    comps, pads = netlist()
    board = pcbnew.BOARD()
    setup(board)
    nets = {}
    for n in sorted(set(pads.values())):
        ni = pcbnew.NETINFO_ITEM(board, n)
        board.Add(ni)
        nets[n] = ni
    fps = {}
    for ref, (fpid, val, tstamp, dnp) in comps.items():
        fp = load_fp(fpid)
        fp.SetReference(ref)
        fp.SetValue(val)
        fp.SetPath(pcbnew.KIID_PATH('/' + tstamp))
        fp.SetDNP(dnp)
        if ref in ('J1', 'J2'):                       # battery solder pads: the pad footprint is off the BOM, the symbol isn't: match the symbol
            fp.SetAttributes(fp.GetAttributes() & ~pcbnew.FP_EXCLUDE_FROM_BOM)
        for p in fp.Pads():
            n = pads.get((ref, p.GetNumber()))
            if n:
                p.SetNet(nets[n])
        board.Add(fp)
        fps[ref] = fp
    outline(board)
    holes(board)
    keepout(board, ANT_KEEP, [pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu], 'antenna keep-out')   # F.Cu: pour-only, added after routing

    taken = {'F': [], 'B': []}
    netpts = {}

    def commit(ref, x, y, rot, side):
        fp = fps[ref]
        put(fp, x, y, rot, side)
        taken[side].append(crtyd(fp, side))
        for p in fp.Pads():
            n = p.GetNetname()
            if n and n not in POWER and not n.startswith('unconnected'):
                netpts.setdefault(n, []).append((pcbnew.ToMM(p.GetPosition().x) - OX, pcbnew.ToMM(p.GetPosition().y) - OY))

    for ref, (x, y, rot, side) in ANCHORS.items():
        commit(ref, x, y, rot, side)
        if ref in ('U2', 'U3', 'U4'):
            c = crtyd(fps[ref], side)
            RINGS.append(((c[0] - RING[0], c[1] - RING[0], c[2] + RING[0], c[3] + RING[0]),
                          (c[0] + RING[1], c[1] + RING[1], c[2] - RING[1], c[3] - RING[1])))
        for p in fps[ref].Pads():                    # through-hole legs block the other side too
            if p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH):
                bb = p.GetBoundingBox()
                box = (pcbnew.ToMM(bb.GetLeft()) - OX - 0.4, pcbnew.ToMM(bb.GetTop()) - OY - 0.4,
                       pcbnew.ToMM(bb.GetRight()) - OX + 0.4, pcbnew.ToMM(bb.GetBottom()) - OY + 0.4)
                taken['B' if side == 'F' else 'F'].append(box)

    order = [c['ref'] for c in design.C if c['ref'] in fps and c['ref'] not in ANCHORS]
    # parts tied to already-placed signal nets first
    done = set(ANCHORS)
    while order:
        def score(r):
            ns = [p.GetNetname() for p in fps[r].Pads()]
            return -sum(1 for n in ns if n in netpts)
        order.sort(key=score)
        ref = order.pop(0)
        side = 'F' if ref in FRONT else 'B'
        fp = fps[ref]
        sig = [p.GetNetname() for p in fp.Pads() if p.GetNetname() in netpts]
        if sig:
            pts = [pt for n in sig for pt in netpts[n]]
            tx, ty = sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)
        else:
            tx, ty = W / 2, H / 2
        best = None
        for rot in (0, 90, 180, 270):
            put(fp, 0, 0, rot, side)
            bx = crtyd(fp, side)
            pp = [(p.GetNetname(), pcbnew.ToMM(p.GetPosition().x) - OX, pcbnew.ToMM(p.GetPosition().y) - OY) for p in fp.Pads()]
            step = 0.25
            for i in range(int(W / step) + 1):
                for j in range(int(H / step) + 1):
                    x, y = i * step, j * step
                    box = (bx[0] + x, bx[1] + y, bx[2] + x, bx[3] + y)
                    if not legal(box, side, taken):
                        continue
                    cost = 0.0
                    for n, px, py in pp:
                        if n in netpts:
                            cost += min(math.hypot(px + x - qx, py + y - qy) for qx, qy in netpts[n])
                    if not any(n in netpts for n, _, _ in pp):
                        cost = math.hypot(x - tx, y - ty)
                    if best is None or cost < best[0]:
                        best = (cost, x, y, rot)
        if best is None:
            print('NO ROOM for', ref, side)
            continue
        commit(ref, best[1], best[2], best[3], side)
        done.add(ref)
    for ref, fp in fps.items():                      # no room for reference text on a whoop board:
        if not ref.startswith(('J', 'U', 'TP', 'JP', 'AE')):   # keep connectors, chips, pads; the rest on Fab
            fp.Reference().SetVisible(False)
        fp.Reference().SetTextSize(pcbnew.VECTOR2I(mm(0.8), mm(0.8)))
        fp.Reference().SetTextThickness(mm(0.13))
    pcbnew.SaveBoard(PCB, board)
    print('placed', len(done), 'of', len(fps), '->', PCB)


if __name__ == '__main__':
    build()
