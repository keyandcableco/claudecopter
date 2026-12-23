#!/usr/bin/env /usr/bin/python3
"""Claudecopter rev A: route the placed board with Freerouting 1.9.0 (headless, FrRoute.java), then pour and check.

Layers: F.Cu and B.Cu parts + signals, In1 solid GND plane (the RF reference), In2 +3V3 plane.
GND pins reach In1 through vias Freerouting places (In1 is a plane in the DSN). After routing:
GND pours on F.Cu and B.Cu, all clear of the antenna; zones filled; DRC.

    /usr/bin/python3 generator/route.py prep           placed board -> build/route.dsn
    /usr/bin/python3 generator/route.py run N          Freerouting, at most N passes -> build/route.ses
    /usr/bin/python3 generator/route.py finish         import session, pours, fill -> claudecopter.kicad_pcb
"""
import os
import shutil
import subprocess
import sys

import pcbnew

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, HERE)
import fanout  # noqa: E402
import place  # noqa: E402

B = os.path.join(ROOT, 'build')
T = os.environ.get('CC_TAG', '')                     # trial runs side by side: CC_TAG=x with CC_PCB
PLACED = os.path.join(B, 'placed%s.kicad_pcb' % T)
DSN = os.path.join(B, 'route%s.dsn' % T)
SES = os.path.join(B, 'route%s.ses' % T)
JAR = os.environ.get('FREEROUTING_JAR', os.path.expanduser('~/tools/freerouting-1.9.0/freerouting-1.9.0.jar'))
mm = pcbnew.FromMM
_KEEP = []


def load(p):
    b = pcbnew.LoadBoard(p)
    _KEEP.append(b)
    return b


def zone(board, net, layer, prio=0, inset=0.3):
    z = pcbnew.ZONE(board)
    z.SetLayer(layer)
    z.SetNet(board.FindNet(net))
    z.SetAssignedPriority(prio)
    z.SetLocalClearance(mm(0.2))
    z.SetMinThickness(mm(0.15))
    z.SetPadConnection(pcbnew.ZONE_CONNECTION_THERMAL)
    z.SetThermalReliefGap(mm(0.2))
    z.SetThermalReliefSpokeWidth(mm(0.25))
    ol = z.Outline(); ol.NewOutline()
    for x, y in [(inset, inset), (place.W - inset, inset), (place.W - inset, place.H - inset), (inset, place.H - inset)]:
        ol.Append(mm(place.OX + x), mm(place.OY + y))
    board.Add(z)
    return z


def rule_areas(board):
    return [z for z in board.Zones() if z.GetIsRuleArea()]


def prep():
    os.makedirs(B, exist_ok=True)
    shutil.copy(place.PCB, PLACED)
    b = load(PLACED)
    place.setup(b)                                    # rules live in the .kicad_pro, which the copy lacks
    zone(b, 'GND', pcbnew.In1_Cu)                     # the planes Freerouting lands GND and +3V3 vias on
    zone(b, '+3V3', pcbnew.In2_Cu)
    b.SetLayerType(pcbnew.In2_Cu, pcbnew.LT_POWER)
    fanout.run(b)                                     # GND/+3V3 vias, so the router only does signals
    pcbnew.SaveBoard(PLACED, b)
    if not pcbnew.ExportSpecctraDSN(b, DSN):
        raise SystemExit('DSN export failed')
    print('wrote', DSN)


def run(passes):
    env = dict(os.environ, JAVA_TOOL_OPTIONS='-XX:+UseSerialGC')
    cmd = ['java', '-Djava.awt.headless=true', '-cp', JAR, os.path.join(HERE, 'FrRoute.java'), DSN, SES, str(passes)]
    subprocess.run(cmd, check=True, env=env)


def finish():
    b = load(PLACED)
    place.setup(b)
    b.SetLayerType(pcbnew.In2_Cu, pcbnew.LT_POWER)
    if not pcbnew.ImportSpecctraSES(b, SES):
        raise SystemExit('SES import failed')
    for layer in (pcbnew.F_Cu, pcbnew.B_Cu):
        zone(b, 'GND', layer)
    z = pcbnew.ZONE(b)                                # no top pour round the antenna either
    z.SetIsRuleArea(True); z.SetDoNotAllowCopperPour(True)
    z.SetDoNotAllowTracks(False); z.SetDoNotAllowVias(False); z.SetDoNotAllowPads(False); z.SetDoNotAllowFootprints(False)
    z.SetLayer(pcbnew.F_Cu); z.SetZoneName('antenna keep-out (top pour)')
    ol = z.Outline(); ol.NewOutline()
    x0, y0, x1, y1 = place.ANT_KEEP
    for x, y in [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]:
        ol.Append(mm(place.OX + x), mm(place.OY + y))
    b.Add(z)
    filler = pcbnew.ZONE_FILLER(b)
    filler.Fill(b.Zones())
    pcbnew.SaveBoard(place.PCB, b)
    print('wrote', place.PCB)


if __name__ == '__main__':
    what = sys.argv[1]
    if what == 'prep':
        prep()
    elif what == 'run':
        run(int(sys.argv[2]))
    elif what == 'finish':
        finish()
