#!/usr/bin/env /usr/bin/python3
"""Claudecopter: drop a via next to every SMD GND and +3V3 pad, tied to it by a short stub.

Freerouting 1.9 doesn't use the In1 (GND) and In2 (+3V3) planes on its own: it tries to wire power
pin to pin and runs out of room. With these vias in place (locked, so the router keeps them), the
planes carry all GND and +3V3 and the router only has the signals left. Called by route.py prep.
"""
import math

import pcbnew

import place

mm = pcbnew.FromMM
VIA_D, VIA_DRILL = 0.45, 0.25
CLR = 0.12                     # a little over the 0.1 mm rule
PLANES = ('GND', '+3V3')
BIG = 1.4                      # pads at least this size on both sides get vias inside the pad


def _mm(v):
    return pcbnew.ToMM(v)


def rect(pad):
    bb = pad.GetBoundingBox()
    return (_mm(bb.GetLeft()) - place.OX, _mm(bb.GetTop()) - place.OY,
            _mm(bb.GetRight()) - place.OX, _mm(bb.GetBottom()) - place.OY)


def d_pt_rect(x, y, r):
    dx = max(r[0] - x, 0, x - r[2])
    dy = max(r[1] - y, 0, y - r[3])
    return math.hypot(dx, dy)


def d_pt_seg(x, y, a, b):
    (ax, ay), (bx, by) = a, b
    L = (bx - ax) ** 2 + (by - ay) ** 2
    t = 0 if L == 0 else max(0, min(1, ((x - ax) * (bx - ax) + (y - ay) * (by - ay)) / L))
    return math.hypot(x - ax - t * (bx - ax), y - ay - t * (by - ay))


def samples(a, b, step=0.04):
    n = max(1, int(math.hypot(b[0] - a[0], b[1] - a[1]) / step))
    return [(a[0] + (b[0] - a[0]) * i / n, a[1] + (b[1] - a[1]) * i / n) for i in range(n + 1)]


def run(board):
    pads = []
    npth = []                  # connector pegs and the like: keep vias 0.2 mm off the hole (hole clearance)
    for fp in board.GetFootprints():
        for p in fp.Pads():
            if p.GetAttribute() == pcbnew.PAD_ATTRIB_NPTH:
                npth.append((_mm(p.GetPosition().x) - place.OX, _mm(p.GetPosition().y) - place.OY,
                             _mm(max(p.GetDrillSize().x, p.GetDrillSize().y)) / 2))
                continue
            pads.append((p, fp, rect(p), p.GetNetname()))
    vias, segs = [], []        # (x, y, net), (a, b, width, layer, net)
    ax0, ay0, ax1, ay1 = place.ANT_KEEP

    def via_ok(x, y, net, own):
        r = VIA_D / 2
        if not place.inside(x, y, r + 0.3):
            return False
        if ax0 - r <= x <= ax1 + r and ay0 - r <= y <= ay1 + r:
            return False
        for hx, hy in place.HOLES:
            if math.hypot(x - hx, y - hy) < place.HOLE_D / 2 + r + 0.3:
                return False
        for hx, hy, hr in npth:
            if math.hypot(x - hx, y - hy) < hr + VIA_D / 2 + 0.2:
                return False
        for p, fp, rr, n in pads:            # vias go through every layer
            if p is own:
                continue
            if n != net and d_pt_rect(x, y, rr) < r + CLR:
                return False
            if n == net and p.GetAttribute() != pcbnew.PAD_ATTRIB_SMD and d_pt_rect(x, y, rr) < r + CLR:
                return False
        for vx, vy, n in vias:
            if math.hypot(x - vx, y - vy) < VIA_D + (CLR if n != net else 0.1):
                return False
        for a, b, w, l, n in segs:
            if n != net and d_pt_seg(x, y, a, b) < r + w / 2 + CLR:
                return False
        return True

    def seg_ok(a, b, w, layer, net, own):
        for x, y in samples(a, b):
            for p, fp, rr, n in pads:
                if n != net and p is not own and p.IsOnLayer(layer) and d_pt_rect(x, y, rr) < w / 2 + CLR:
                    return False
            for vx, vy, n in vias:
                if n != net and math.hypot(x - vx, y - vy) < VIA_D / 2 + w / 2 + CLR:
                    return False
            for sa, sb, sw, sl, n in segs:
                if n != net and sl == layer and d_pt_seg(x, y, sa, sb) < w / 2 + sw / 2 + CLR:
                    return False
        return True

    def add_via(x, y, net):
        v = pcbnew.PCB_VIA(board)
        v.SetPosition(pcbnew.VECTOR2I(mm(place.OX + x), mm(place.OY + y)))
        v.SetWidth(mm(VIA_D)); v.SetDrill(mm(VIA_DRILL))
        v.SetNet(board.FindNet(net)); v.SetLocked(True)
        board.Add(v)
        vias.append((x, y, net))

    def add_seg(a, b, w, layer, net):
        t = pcbnew.PCB_TRACK(board)
        t.SetStart(pcbnew.VECTOR2I(mm(place.OX + a[0]), mm(place.OY + a[1])))
        t.SetEnd(pcbnew.VECTOR2I(mm(place.OX + b[0]), mm(place.OY + b[1])))
        t.SetWidth(mm(w)); t.SetLayer(layer); t.SetNet(board.FindNet(net)); t.SetLocked(True)
        board.Add(t)
        segs.append((a, b, w, layer, net))

    missed = []
    # big pads first (exposed pads, battery pads), then the rest
    todo = [t for t in pads if t[3] in PLANES and t[0].GetAttribute() == pcbnew.PAD_ATTRIB_SMD]
    todo.sort(key=lambda t: -((t[2][2] - t[2][0]) * (t[2][3] - t[2][1])))
    for p, fp, rr, net in todo:
        layer = pcbnew.B_Cu if fp.IsFlipped() else pcbnew.F_Cu
        w = (rr[2] - rr[0], rr[3] - rr[1])
        cx, cy = (rr[0] + rr[2]) / 2, (rr[1] + rr[3]) / 2
        if min(w) >= BIG:                                   # vias in the pad, on a grid
            nx = max(1, int((w[0] - 0.3) / 1.5)); ny = max(1, int((w[1] - 0.3) / 1.5))
            for i in range(nx):
                for j in range(ny):
                    x = rr[0] + w[0] * (i + 0.5) / nx; y = rr[1] + w[1] * (j + 0.5) / ny
                    if via_ok(x, y, net, p):
                        add_via(x, y, net)
            continue
        want = 2 if (fp.GetReference().startswith('Q') and net == 'GND') else 1
        fc = fp.GetPosition()
        fx, fy = _mm(fc.x) - place.OX, _mm(fc.y) - place.OY
        out = math.atan2(cy - fy, cx - fx) if math.hypot(cy - fy, cx - fx) > 0.05 else None
        tw = 0.25 if net == '+3V3' or want == 2 else 0.2
        cands = []
        for k in range(16):
            ang = k * math.pi / 8
            ux, uy = math.cos(ang), math.sin(ang)
            reach = abs(ux) * w[0] / 2 + abs(uy) * w[1] / 2   # pad edge along this direction (box)
            pen = 0 if out is None else (1 - math.cos(ang - out)) * 0.3
            for s in range(12):
                d = reach + VIA_D / 2 + 0.05 + s * 0.1
                cands.append((d + pen, cx + ux * d, cy + uy * d))
        cands.sort()
        got = 0
        for c, x, y in cands:
            if got >= want:
                break
            if via_ok(x, y, net, p) and seg_ok((cx, cy), (x, y), tw, layer, net, p):
                add_seg((cx, cy), (x, y), tw, layer, net)
                add_via(x, y, net)
                got += 1
        if not got:
            missed.append('%s.%s' % (fp.GetReference(), p.GetNumber()))
    print('fanout: %d vias; no room at %s' % (len(vias), ', '.join(missed) or 'none'))
    return missed
