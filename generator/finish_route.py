#!/usr/bin/env /usr/bin/python3
"""Claudecopter: finish the links Freerouting leaves open, with a small grid maze router (F.Cu + B.Cu + vias).

    /usr/bin/python3 generator/finish_route.py [NET ...]    (after route.py finish; NETs are torn up and redone)

Reads build/drc.rpt (run DRC first): every track in a [clearance] error is ripped up, then each signal net
whose copper is in more than one piece is joined, piece by piece, along the cheapest grid path (0.025 mm
cells, 8 directions, vias between F and B). Obstacles are every other net's pads, tracks and vias, grown by
the larger of the two clearances plus half the track width (+ a small margin), the board edge, the holes
and the antenna keep-out. GND pours are ignored while routing and refilled at the end.
"""
import heapq
import math
import os
import re
import sys

import numpy as np
import pcbnew
from PIL import Image, ImageDraw
from shapely.geometry import Point, Polygon, LineString
from shapely.ops import unary_union

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import place  # noqa: E402

PCB = place.PCB
RPT = os.path.join(os.path.dirname(HERE), 'build', 'drc%s.rpt' % os.environ.get('CC_TAG', ''))
mm = pcbnew.FromMM
G = 0.025                         # grid (mm)
N = int(round(place.W / G)) + 1
FE = getattr(place, 'FRONT_EXT', 0.0)   # grid rows start at the front lobe tip (y = -FE)
NY = int(round((place.W + FE) / G)) + 1
TW = 0.127                        # track width (set per net in main)
OWN_CLR = 0.1


def netclass(net):
    import fnmatch
    if net == '/VBAT':
        return 0.8, 0.15
    if any(fnmatch.fnmatch(net, p) for p in ('/MOT*_N', '/VIN')):
        return 0.4, 0.15
    if net in ('+3V3', '/VBUS') or fnmatch.fnmatch(net, '/RF_*') or net in ('/ANT_FEED', '/RFN_B', '/RFP_B'):
        return 0.25, 0.1
    return 0.127, 0.1
def rf(net):
    import fnmatch
    return fnmatch.fnmatch(net, '/RF_*') or net in ('/ANT_FEED', '/RFN_B', '/RFP_B')   # top layer only, no vias (over In1 GND)


VIA_D, VIA_DRILL = 0.45, 0.30          # JLC's no-extra-charge via class (12-18; was 0.25)
HOLE_CLR = 0.2                         # JLC via hole to copper
MARGIN = 0.015
VIA_COST = 1.2 / G                # a via costs as much as 1.2 mm of track
LAYERS = (pcbnew.F_Cu, pcbnew.B_Cu)
POWER_NETS = ('GND', '+3V3')


def xy(v):
    return pcbnew.ToMM(v.x) - place.OX, pcbnew.ToMM(v.y) - place.OY


def poly(item, layer):
    ps = pcbnew.SHAPE_POLY_SET()
    item.TransformShapeToPolygon(ps, layer, 0, mm(0.005), pcbnew.ERROR_OUTSIDE)
    out = []
    for i in range(ps.OutlineCount()):
        o = ps.Outline(i)
        pts = [xy(o.CPoint(j)) for j in range(o.PointCount())]
        if len(pts) >= 3:
            out.append(Polygon(pts).buffer(0))
    return unary_union(out) if out else None


def raster(shapes):
    img = Image.new('1', (N, NY), 0)
    d = ImageDraw.Draw(img)
    for s in shapes:
        if s is None or s.is_empty:
            continue
        for g in getattr(s, 'geoms', [s]):
            d.polygon([(x / G, (y + FE) / G) for x, y in g.exterior.coords], fill=1)
    return np.array(img, dtype=bool)


def clearance(item):
    try:
        return max(0.1, pcbnew.ToMM(item.GetOwnClearance(pcbnew.F_Cu)))
    except Exception:
        return 0.1


def copper(board):
    """(net, layer set, shape per layer, item) for every pad, track and via."""
    items = []
    for fp in board.GetFootprints():
        for p in fp.Pads():
            if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
                continue
            ls = [l for l in LAYERS if p.IsOnLayer(l)]
            items.append((p.GetNetname(), ls, {l: poly(p, l) for l in ls}, p))
    for t in board.GetTracks():
        if t.GetClass() == 'PCB_VIA':
            items.append((t.GetNetname(), list(LAYERS), {l: poly(t, l) for l in LAYERS}, t))
        elif t.GetLayer() in LAYERS:
            items.append((t.GetNetname(), [t.GetLayer()], {t.GetLayer(): poly(t, t.GetLayer())}, t))
    return items


def islands(items, net):
    mine = [it for it in items if it[0] == net]
    parent = list(range(len(mine)))

    def find(i):
        while parent[i] != i:
            parent[i] = parent[parent[i]]
            i = parent[i]
        return i
    for i in range(len(mine)):
        for j in range(i + 1, len(mine)):
            for l in LAYERS:
                a, b = mine[i][2].get(l), mine[j][2].get(l)
                if a is not None and b is not None and a.intersects(b):
                    parent[find(i)] = find(j)
                    break
    groups = {}
    for i, it in enumerate(mine):
        groups.setdefault(find(i), []).append(it)
    return list(groups.values())


def obstacles(board, items, net):
    edge = ~raster([place.SHAPE.buffer(-(0.25 + TW / 2 + MARGIN))])
    tr = {l: [] for l in LAYERS}
    vi = []
    for n, ls, shapes, it in items:
        if n == net:
            continue
        c = max(clearance(it), OWN_CLR) + MARGIN
        hx = max(0.0, HOLE_CLR + VIA_DRILL / 2 - VIA_D / 2 - max(clearance(it), OWN_CLR)) if it.GetClass() == 'PCB_VIA' else 0.0
        for l in ls:
            tr[l].append(shapes[l].buffer(c + hx + TW / 2))                          # a via's hole wants 0.2 mm
            vi.append(shapes[l].buffer(max(c + VIA_D / 2, HOLE_CLR + VIA_DRILL / 2 + MARGIN)))
    npth = [(xy(p.GetPosition()), pcbnew.ToMM(p.GetDrillSize().x) / 2) for fp in board.GetFootprints() for p in fp.Pads()
            if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH]           # mounting holes and connector pegs
    for (hx, hy), hr in npth:
        h = Point(hx, hy).buffer(hr)
        for l in LAYERS:
            tr[l].append(h.buffer(0.25 + TW / 2 + MARGIN))
        vi.append(h.buffer(0.25 + VIA_D / 2 + MARGIN))
    x0, y0, x1, y1 = place.ANT_KEEP
    ant = Polygon([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])
    tr[pcbnew.B_Cu].append(ant.buffer(TW / 2 + MARGIN))
    if net != '/ANT_FEED':                         # only the feed may cross Walsin's clearance on top (12-18)
        tr[pcbnew.F_Cu].append(ant.buffer(TW / 2 + MARGIN))
    vi.append(ant.buffer(VIA_D / 2 + MARGIN))
    block = np.stack([raster(tr[l]) | edge for l in LAYERS])
    vblock = raster(vi) | edge | ~raster([place.SHAPE.buffer(-(0.25 + VIA_D / 2 + MARGIN))])
    if rf(net):
        block[1] = True
        vblock[:] = True
    return block, vblock


def cells(group):
    out = set()
    for l_i, l in enumerate(LAYERS):
        shapes = [it[2][l] for it in group if l in it[2]]
        if not shapes:
            continue
        m = raster([s.buffer(-0.01) if s.area > 0.01 else s for s in shapes])
        for y, x in zip(*np.nonzero(m)):
            out.add((l_i, int(y), int(x)))
    return out


def astar(block, vblock, src, dst):
    goal = dst
    gx = [c[2] for c in goal]; gy = [c[1] for c in goal]
    bx0, bx1, by0, by1 = min(gx), max(gx), min(gy), max(gy)

    def h(y, x):
        dx = max(bx0 - x, 0, x - bx1); dy = max(by0 - y, 0, y - by1)
        return max(dx, dy) + 0.414 * min(dx, dy)
    g = {}
    prev = {}
    pq = []
    for c in src:
        g[c] = 0
        heapq.heappush(pq, (h(c[1], c[2]), 0, c))
    moves = [(0, 1, 1), (1, 0, 1), (0, -1, 1), (-1, 0, 1), (1, 1, 1.414), (1, -1, 1.414), (-1, 1, 1.414), (-1, -1, 1.414)]
    while pq:
        f, gc, c = heapq.heappop(pq)
        if gc > g.get(c, 1e18):
            continue
        if c in goal:
            path = [c]
            while path[-1] in prev:
                path.append(prev[path[-1]])
            return path[::-1]
        l, y, x = c
        nbrs = []
        for dy, dx, w in moves:
            ny, nx = y + dy, x + dx
            if 0 <= ny < NY and 0 <= nx < N and not block[l, ny, nx]:
                if dy and dx and (block[l, y, nx] or block[l, ny, x]):
                    continue
                nbrs.append(((l, ny, nx), w))
        if not vblock[y, x] and not block[1 - l, y, x]:
            nbrs.append(((1 - l, y, x), VIA_COST))
        for nc, w in nbrs:
            ng = gc + w
            if ng < g.get(nc, 1e18):
                g[nc] = ng
                prev[nc] = c
                heapq.heappush(pq, (ng + h(nc[1], nc[2]), ng, nc))
    return None


def clear_line(block, l, a, b):
    n = int(max(abs(b[1] - a[1]), abs(b[2] - a[2])) * 2) + 1
    for i in range(n + 1):
        y = a[1] + (b[1] - a[1]) * i / n; x = a[2] + (b[2] - a[2]) * i / n
        for yy in (math.floor(y), math.ceil(y)):
            for xx in (math.floor(x), math.ceil(x)):
                if block[l, yy, xx]:
                    return False
    return True


def smooth(block, path):
    out = [path[0]]
    i = 0
    while i < len(path) - 1:
        if path[i + 1][0] != path[i][0]:          # via: keep both ends
            out.append(path[i + 1]); i += 1; continue
        j = i + 1
        k = i + 2
        while k < len(path) and path[k][0] == path[i][0] and clear_line(block, path[i][0], path[i], path[k]):
            j = k; k += 1
        out.append(path[j]); i = j
    return out


def lay(board, net, path):
    ni = board.FindNet(net)
    P = lambda y, x: pcbnew.VECTOR2I(mm(place.OX + x * G), mm(place.OY + y * G - FE))
    runs = []
    start = path[0]
    for i in range(1, len(path)):
        a, b = path[i - 1], path[i]
        if a[0] != b[0]:
            runs.append(('seg', start, a)); runs.append(('via', a, b)); start = b
            continue
        runs.append(('seg', start, b)); start = b
    n = 0
    for kind, a, b in runs:
        if kind == 'via':
            v = pcbnew.PCB_VIA(board)
            v.SetPosition(P(a[1], a[2])); v.SetWidth(mm(VIA_D)); v.SetDrill(mm(VIA_DRILL)); v.SetNet(ni)
            board.Add(v); n += 1
        elif (a[1], a[2]) != (b[1], b[2]):
            t = pcbnew.PCB_TRACK(board)
            t.SetStart(P(a[1], a[2])); t.SetEnd(P(b[1], b[2])); t.SetWidth(mm(TW))
            t.SetLayer(LAYERS[a[0]]); t.SetNet(ni)
            board.Add(t); n += 1
    return n


def rip_clearance(board):
    txt = open(RPT).read()
    segs = []
    for t in board.GetTracks():
        if t.GetClass() == 'PCB_TRACK':
            (ax, ay), (bx, by) = xy(t.GetStart()), xy(t.GetEnd())
            segs.append((t, t.GetNetname(), board.GetLayerName(t.GetLayer()), LineString([(ax, ay), (bx, by)])))
    gone, nets = set(), set()
    for block in re.findall(r'\[clearance\].*?(?=\n\[|\Z)', txt, re.S):
        for x, y, net, layer in re.findall(r'@\(([\d.]+) mm, ([\d.]+) mm\): Track \[([^\]]+)\] on ([\w.]+)', block):
            pt = Point(float(x) - place.OX, float(y) - place.OY)
            for i, (t, n, l, seg) in enumerate(segs):
                if i not in gone and n == net and l == layer and seg.distance(pt) < 0.01:
                    gone.add(i); nets.add(net)           # every segment touching the point (a corner has two)
                    print('ripped', net, layer, round(seg.length, 3))
    for i in gone:
        board.Delete(segs[i][0])
    return nets


def main():
    global TW, OWN_CLR
    board = pcbnew.LoadBoard(PCB)
    place.setup(board)
    board.SetLayerType(pcbnew.In2_Cu, pcbnew.LT_POWER)
    txt = open(RPT).read()
    nets = set(re.findall(r'Missing connection[^\n]*\n[^\n]*\n\s+@\([^)]*\): [^\[\n]*\[([^\]]+)\]', txt))
    nets |= rip_clearance(board)
    redo = list(sys.argv[1:])
    for t in board.GetTracks():                     # RF nets must stay on top: redo any that dropped to B.Cu
        n = t.GetNetname()
        if rf(n) and n not in redo and (t.GetClass() == 'PCB_VIA' or t.GetLayer() != pcbnew.F_Cu):
            redo.append(n); print('RF net off the top layer, redoing', n)
    for net in redo:                               # nets to tear up completely and route again
        for t in list(board.GetTracks()):
            if t.GetNetname() == net and not t.IsLocked():
                board.Delete(t)
        nets.add(net)
    order = redo + sorted(nets - set(redo))        # argv order first
    left = []
    for net in order:
        if net in POWER_NETS:
            continue
        TW, OWN_CLR = netclass(net)
        while True:
            items = copper(board)
            groups = islands(items, net)
            if len(groups) < 2:
                print(net, 'joined')
                break
            groups.sort(key=len)
            block, vblock = obstacles(board, items, net)
            gc = [cells(gp) for gp in groups]
            for cs in gc:                          # own copper is never in the way
                for c in cs:
                    block[c[0], c[1], c[2]] = False
            path = None
            for k in range(len(gc)):               # any piece that can reach another one
                path = astar(block, vblock, gc[k], set().union(*(gc[:k] + gc[k + 1:])))
                if path:
                    break
            if not path:
                print(net, 'NO PATH (%d pieces)' % len(groups))
                left.append(net)
                break
            sp = smooth(block, path)
            print(net, 'path %.1f mm,' % (len(path) * G), lay(board, net, sp), 'items')
    # power pads fanout found no via room for: run a track to the nearest island that has a via (via = plane)
    for num, net, ref in sorted(set(re.findall(r'Pad (\S+) \[(GND|\+3V3)\] of (\S+)', txt))):
        TW, OWN_CLR = netclass(net)
        items = copper(board)
        groups = islands(items, net)
        mine = [gp for gp in groups if any(it[3].GetClass() == 'PAD' and it[3].GetParentFootprint().GetReference() == ref
                                           and it[3].GetNumber() == num for it in gp)]
        if not mine or any(it[3].GetClass() == 'PCB_VIA' for it in mine[0]):
            continue
        tgt = [gp for gp in groups if gp is not mine[0] and any(it[3].GetClass() == 'PCB_VIA' for it in gp)]
        block, vblock = obstacles(board, items, net)
        src = cells(mine[0])
        dst = set().union(*(cells(gp) for gp in tgt)) if tgt else set()
        for c in src | dst:
            block[c[0], c[1], c[2]] = False
        path = astar(block, vblock, src, dst) if dst else None
        if not path:
            print(net, ref, num, 'NO PATH to the plane'); left.append('%s %s.%s' % (net, ref, num)); continue
        print(net, ref, num, 'to plane %.1f mm,' % (len(path) * G), lay(board, net, smooth(block, path)), 'items')
    filler = pcbnew.ZONE_FILLER(board)
    filler.Fill(board.Zones())
    pcbnew.SaveBoard(PCB, board)
    print('saved', PCB, '; not joined:', left or 'none')


if __name__ == '__main__':
    main()
