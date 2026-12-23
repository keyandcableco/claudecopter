#!/usr/bin/env /usr/bin/python3
"""Claudecopter camera board rev A: build camera/claudecopter_cam.kicad_pcb from the schematic.

    /usr/bin/python3 generator/cam_pcb.py        (after: bash generator/verify.sh camera claudecopter_cam design_cam)

Coordinates are mm from the centre of rev A's 25.5 mm screw square, front (rev A's antenna end) = -y,
the same frame as rev A. The board sits 2 mm above rev A's top on the same four M1.4 corner screws.

Shape (checked against rev A's claudecopter.kicad_pcb, 2026-12-21):
  - spine |x| <= 7: rev A's motor plugs J4-J7 start at |x| 8.78 (courtyard), so 1.78 mm clear;
  - rear edge y 11.4: rev A's USB-C courtyard starts at y 11.95 (|x| < 5.34);
  - arms to the holes at (+-12.75, +-12.75), 2.2 mm wide plus a 1.35 mm ring: 0.4 mm from the plug courtyards
    (which sit 0.87 mm beyond the plug bodies);
  - all parts on top, nothing on the bottom (it faces rev A's top parts, tallest ~0.9 mm under the spine).
Power nets are copper fills (zones) with their own priorities; the bottom is solid GND.
"""
import os
import subprocess
import sys
import tempfile
import xml.etree.ElementTree as ET

import pcbnew
from shapely.geometry import Point, Polygon, box
from shapely.ops import unary_union

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.join(os.path.dirname(HERE), 'camera')
NAME = 'claudecopter_cam'
SCH = os.path.join(ROOT, NAME + '.kicad_sch')
PCB = os.path.join(ROOT, NAME + '.kicad_pcb')
FPDIR = '/usr/share/kicad/footprints'
OX, OY = 100.0, 100.0
mm = pcbnew.FromMM

SPINE = 7.0
FRONT, REAR = -14.0, 11.4
HOLE = 12.75
ARM_HW = 1.1
RING_R = 1.35
HOLE_D = 1.6          # M1.4 passes freely; the self-tapper bites the frame post below rev A
CRADLE = [(-3.6, -12.4), (3.6, -12.4)]   # 2 x M1.4 for a printed camera cradle (cradle drawn once the AIO is chosen)
# JLC tooling holes (Economic PCBA must have them; JLC's rule, help article 2026-09-09: 1.152 mm round NPTH,
# 0.148 mm mask expansion, opposite corners, as far apart as practical). Our 1.6 mm holes don't qualify, and
# "Added by JLCPCB" would drill its own on this cross-shaped board, so the order says "Added by Customer".
# TH1 front-right in the top GND pour (took the stitch via at 5.5, -12.8); TH2 rear-left in the bare gap
# between the VBAT_F and VIN_RAW zones (bottom GND plane only). 22.5 mm apart; TH1's web to the edge is 0.62 mm.
TOOLING = [(5.7, -12.8), (-4.0, 7.5)]
TOOL_D, TOOL_MASK = 1.152, 0.148

# ref: (x, y, rotation). Spaced so no two courtyards overlap (DRC courtyards_overlap 0).
PLACE = {
    'J1': (-5.4, 10.0, 0), 'J2': (5.4, 10.0, 0),
    'Q1': (-2.6, 9.6, 180),                       # D (pad 3) toward J1, S toward L1, G to the GND pour
    'L1': (1.4, 7.0, 0),
    'C1': (4.6, 6.9, 270),                        # VBAT_F pad in the bus, GND pad toward J2
    'R1': (-5.45, 3.6, 90), 'C2': (-4.5, 1.0, 0),   # filter damper, in the left VBAT_F strip; C2's GND pad reaches the GND pour
    'U1': (0.0, 0.0, 0),
    'C3': (-0.3, 1.9, 0),                         # VIN cap: pad 1 under pin 3, pad 2 under pin 4
    'C5': (2.3, 0.0, 270),                        # HF output cap from pin 6 to pin 4's GND; SW runs between its pads
    'L2': (5.15, 0.0, 180),                       # SW pad toward U1
    'R2': (-0.2, -2.6, 270), 'R3': (-2.6, -1.8, 180), 'C4': (-1.6, -3.6, 270),
    'C6': (2.4, -2.9, 0),
    'FB1': (5.5, -3.4, 90),
    'C7': (4.9, -6.2, 180),
    'J3': (-5.6, -9.2, 0), 'J4': (-3.4, -9.2, 0), 'J6': (3.4, -9.2, 0), 'J5': (5.6, -9.2, 0),
}

# zones on F.Cu: net -> (priority, rectangles x0, y0, x1, y1); a higher priority carves the lower ones
ZONES = {
    'VIN_RAW': (6, [(-7.5, 8.6, -2.75, 11.4)]),
    'VBAT_P': (5, [(-2.55, 5.4, 1.0, 9.0)]),
    '5V_CAM': (4, [(4.9, -10.8, 7.5, -3.6)]),
    '5V_BST': (3, [(0.35, -1.65, 3.0, -0.33), (0.45, -2.2, 2.0, -1.6), (-2.1, -4.6, 2.0, -2.1)]),
    'VBAT_F': (2, [(-7.5, 2.95, 7.5, 6.9), (1.7, 5.4, 3.4, 8.9), (5.45, -1.6, 7.5, 6.9),
                   (-7.5, -10.8, -3.95, 6.9), (-1.6, -0.2, -0.3, 3.0)]),
}

# tracks on F.Cu: (net, width, [points])
TRACKS = [
    ('SW', 0.3, [(0.713, 0.0), (4.175, 0.0)]),
    ('5V_BST', 0.3, [(2.8, -1.2), (3.3, -1.84), (5.0, -1.84), (5.5, -2.34), (5.5, -2.613)]),   # to FB1, above L2
    ('FB', 0.2, [(-0.713, -0.5), (-0.713, -1.2), (-0.2, -1.825)]),
    ('FB', 0.2, [(-0.713, -1.2), (-1.825, -1.8)]),
    ('FB', 0.2, [(-1.825, -1.8), (-1.6, -3.12)]),
    ('VDAMP', 0.3, [(-5.45, 2.825), (-5.45, 1.0)]),
]

# GND vias (0.6 / 0.3): every top GND island and pad to the bottom plane
VIAS = [(1.3, 2.5), (2.4, 2.4), (3.3, 2.3),                 # boost island (pin 4, C3, C5)
        (3.35, -4.1), (2.9, -6.2), (-3.375, -2.9), (-2.8, 0.4), (-3.4, -6.6), (3.4, -6.6),
        (-0.3, 10.7), (3.6, 10.6), (3.6, 9.2), (6.3, 7.4),     # rear
        (0.0, -6.0), (-2.2, -6.0), (1.6, -7.6), (-1.0, -9.0), (1.0, -9.0), (-1.6, -11.2), (1.6, -11.2),
        (-5.5, -12.8), (-2.4, -8.2)]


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


def outline():
    parts = [box(-SPINE, FRONT, SPINE, REAR)]
    for sy in (-1, 1):
        for sx in (-1, 1):
            x0, x1 = sorted((sx * (SPINE - 1.0), sx * HOLE))
            parts.append(box(x0, sy * HOLE - ARM_HW, x1, sy * HOLE + ARM_HW))
            parts.append(Point(sx * HOLE, sy * HOLE).buffer(RING_R, 64))
    g = unary_union(parts)
    g = g.buffer(0.6, 32).buffer(-0.6, 32)      # fillet the inside corners
    g = g.buffer(-0.4, 32).buffer(0.4, 32)      # round the outside corners
    return g


def setup(b):
    b.SetCopperLayerCount(2)
    ds = b.GetDesignSettings()
    ds.SetBoardThickness(mm(0.8))
    nc = ds.m_NetSettings.GetDefaultNetclass()
    nc.SetClearance(mm(0.15))
    nc.SetTrackWidth(mm(0.2))
    nc.SetViaDiameter(mm(0.6))
    nc.SetViaDrill(mm(0.3))
    ds.m_MinClearance = mm(0.15)
    ds.m_TrackMinWidth = mm(0.15)
    ds.m_ViasMinSize = mm(0.5)
    ds.m_MinThroughDrill = mm(0.3)
    ds.m_CopperEdgeClearance = mm(0.3)
    ds.m_HoleClearance = mm(0.25)


def add_zone(b, net, layer, prio, polys, thermal=False):
    z = pcbnew.ZONE(b)
    z.SetLayer(layer)
    z.SetNet(b.FindNet(net) or b.FindNet('/' + net))
    z.SetAssignedPriority(prio)
    z.SetLocalClearance(mm(0.15))
    z.SetMinThickness(mm(0.2))
    if thermal:
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
        z.SetThermalReliefGap(mm(0.2))
        z.SetThermalReliefSpokeWidth(mm(0.3))
    else:
        z.SetPadConnection(pcbnew.ZONE_CONNECTION_FULL)
    ol = z.Outline()
    for poly in polys:
        ol.NewOutline()
        for x, y in list(poly.exterior.coords)[:-1]:
            ol.Append(mm(OX + x), mm(OY + y))
    b.Add(z)


def text(b, s, x, y, size=0.8, layer=pcbnew.F_SilkS, ang=0):
    t = pcbnew.PCB_TEXT(b)
    t.SetText(s)
    t.SetPosition(pcbnew.VECTOR2I(mm(OX + x), mm(OY + y)))
    t.SetLayer(layer)
    t.SetTextSize(pcbnew.VECTOR2I(mm(size), mm(size)))
    t.SetTextThickness(mm(0.15 if size >= 0.8 else 0.12))
    t.SetTextAngleDegrees(ang)
    b.Add(t)


def hole(b, ref, x, y, d=HOLE_D, value='M1.4', mask=None):
    fp = pcbnew.FOOTPRINT(b)
    fp.SetReference(ref)
    fp.SetValue(value)
    fp.Reference().SetVisible(False)
    fp.Value().SetVisible(False)
    p = pcbnew.PAD(fp)
    p.SetAttribute(pcbnew.PAD_ATTRIB_NPTH)
    p.SetShape(pcbnew.PAD_SHAPE_CIRCLE)
    p.SetSize(pcbnew.VECTOR2I(mm(d), mm(d)))
    p.SetDrillSize(pcbnew.VECTOR2I(mm(d), mm(d)))
    p.SetLayerSet(pcbnew.PAD.UnplatedHoleMask())
    if mask is not None:
        p.SetLocalSolderMaskMargin(mm(mask))
    fp.Add(p)
    fp.SetAttributes(pcbnew.FP_EXCLUDE_FROM_BOM | pcbnew.FP_EXCLUDE_FROM_POS_FILES | pcbnew.FP_BOARD_ONLY)
    fp.SetPosition(pcbnew.VECTOR2I(mm(OX + x), mm(OY + y)))
    b.Add(fp)


def build():
    comps, pads = netlist()
    b = pcbnew.BOARD()
    setup(b)
    nets = {}
    for n in sorted(set(pads.values())):
        ni = pcbnew.NETINFO_ITEM(b, n)
        b.Add(ni)
        nets[n.lstrip('/')] = ni
    for ref, (fpid, val, tstamp, dnp) in comps.items():
        lib, name = fpid.split(':')
        fp = pcbnew.FootprintLoad(os.path.join(FPDIR, lib + '.pretty'), name)
        if fp is None:
            raise SystemExit('footprint not found: ' + fpid)
        fp.SetFPID(pcbnew.LIB_ID(lib, name))
        fp.SetReference(ref)
        fp.SetValue(val)
        fp.SetPath(pcbnew.KIID_PATH('/' + tstamp))
        fp.SetDNP(dnp)
        if ref.startswith('J'):                   # wire pads: footprint is off the BOM, the symbol isn't: match the symbol
            fp.SetAttributes(fp.GetAttributes() & ~pcbnew.FP_EXCLUDE_FROM_BOM)
        for p in fp.Pads():
            n = pads.get((ref, p.GetNumber()))
            if n:
                p.SetNet(nets[n.lstrip('/')])
        x, y, rot = PLACE[ref]
        fp.SetPosition(pcbnew.VECTOR2I(mm(OX + x), mm(OY + y)))
        fp.SetOrientationDegrees(rot)
        fp.Reference().SetTextSize(pcbnew.VECTOR2I(mm(0.6), mm(0.6)))
        fp.Reference().SetTextThickness(mm(0.1))
        fp.Reference().SetVisible(False)          # too small a board for refs; the fab layer keeps them
        b.Add(fp)
    for i, (x, y) in enumerate([(-HOLE, -HOLE), (HOLE, -HOLE), (-HOLE, HOLE), (HOLE, HOLE)] + CRADLE):
        hole(b, 'H%d' % (i + 1), x, y)
    for i, (x, y) in enumerate(TOOLING):
        hole(b, 'TH%d' % (i + 1), x, y, TOOL_D, 'TOOLING', TOOL_MASK)

    g = outline()
    edge = pcbnew.PCB_SHAPE(b)
    edge.SetShape(pcbnew.SHAPE_T_POLY)
    edge.SetLayer(pcbnew.Edge_Cuts)
    edge.SetWidth(mm(0.1))
    edge.SetFilled(False)
    pts = [pcbnew.VECTOR2I(mm(OX + x), mm(OY + y)) for x, y in list(g.exterior.coords)[:-1]]
    edge.SetPolyPoints(pts)
    b.Add(edge)

    full = Polygon(g.exterior.coords)
    for net, (prio, rects) in ZONES.items():
        polys = unary_union([box(*r) for r in rects]).intersection(full)
        polys = [polys] if polys.geom_type == 'Polygon' else list(polys.geoms)
        add_zone(b, net, pcbnew.F_Cu, prio, polys)
    add_zone(b, 'GND', pcbnew.F_Cu, 0, [full], thermal=True)
    add_zone(b, 'GND', pcbnew.B_Cu, 0, [full], thermal=True)

    for net, w, ptsl in TRACKS:
        for (x0, y0), (x1, y1) in zip(ptsl, ptsl[1:]):
            t = pcbnew.PCB_TRACK(b)
            t.SetStart(pcbnew.VECTOR2I(mm(OX + x0), mm(OY + y0)))
            t.SetEnd(pcbnew.VECTOR2I(mm(OX + x1), mm(OY + y1)))
            t.SetWidth(mm(w))
            t.SetLayer(pcbnew.F_Cu)
            t.SetNet(nets[net])
            b.Add(t)
    for x, y in VIAS:
        v = pcbnew.PCB_VIA(b)
        v.SetPosition(pcbnew.VECTOR2I(mm(OX + x), mm(OY + y)))
        v.SetWidth(mm(0.6))
        v.SetDrill(mm(0.3))
        v.SetNet(nets['GND'])
        b.Add(v)

    text(b, 'FRONT', 0.0, -12.9, 0.8)
    text(b, '+', -5.6, -7.6, 0.8); text(b, '1S', -4.5, -7.6, 0.8); text(b, '-', -3.4, -7.6, 0.8)
    text(b, '-', 3.4, -7.6, 0.8); text(b, '5V', 4.5, -7.6, 0.8); text(b, '+', 5.6, -7.6, 0.8)
    text(b, '+', -5.4, 8.2, 0.8); text(b, '-', 6.3, 8.6, 0.8)
    text(b, 'BAT', 1.6, 10.6, 0.8)
    for i, s_ in enumerate(['CLAUDECOPTER', 'CAM REV A', 'AIO ON 5V OR 1S', 'NOT BOTH']):
        t = pcbnew.PCB_TEXT(b); t.SetText(s_); t.SetLayer(pcbnew.B_SilkS); t.SetMirrored(True)
        t.SetPosition(pcbnew.VECTOR2I(mm(OX), mm(OY - 7.0 + i * 1.3)))
        t.SetTextSize(pcbnew.VECTOR2I(mm(0.8), mm(0.8))); t.SetTextThickness(mm(0.15)); b.Add(t)

    pcbnew.SaveBoard(PCB, b)                      # filling an in-memory BOARD() segfaults: save, reload, fill
    b2 = pcbnew.LoadBoard(PCB)
    pcbnew.ZONE_FILLER(b2).Fill(b2.Zones())
    pcbnew.SaveBoard(PCB, b2)
    a = g.area
    print('wrote %s: outline %.1f x %.1f mm, %.0f mm2, ~%.2f g at 0.8 mm FR4' % (
        PCB, g.bounds[2] - g.bounds[0], g.bounds[3] - g.bounds[1], a, a * 0.08 * 1.85 / 100))


if __name__ == '__main__':
    build()
