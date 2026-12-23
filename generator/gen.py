import sys, os, uuid, copy, json, re
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from sexp import *
import importlib
import libs

PROJ = sys.argv[1]            # output dir
NAME = sys.argv[2]            # project name
design = importlib.import_module(sys.argv[3] if len(sys.argv) > 3 else 'design')   # design.py / design_ctl.py
for _lib in ():    # project-local symbol libraries
    libs.CUSTOM[_lib] = os.path.join(PROJ, _lib + '.kicad_sym')

G = 1.27
STUB = 2.54
def snap(v): return round(v / G) * G
def U(*k): return str(uuid.uuid5(uuid.NAMESPACE_URL, NAME + '/' + '/'.join(map(str, k))))
ROOT = U('root')

# ------------------------------------------------------------------ symbols
libids = sorted(set(c['lib'] for c in design.C) | {'power:' + n for n in design.POWER_NETS} | {'power:PWR_FLAG'})
SYMS = {lid: libs.get_symbol(lid) for lid in libids}
PINS = {lid: libs.pins(SYMS[lid]) for lid in libids}

def unit_pins(lid, unit):
    return [p for p in PINS[lid] if p['unit'] in (0, unit)]

def outward(ang):
    # lib pin angle points from connection point toward body; outward is opposite (sch coords, y down)
    return {0: (-1, 0), 180: (1, 0), 90: (0, 1), 270: (0, -1)}[int(ang) % 360]

def lab_len(t): return len(t) * 1.05 + 2.5

# ------------------------------------------------------------------ per-component geometry (relative to origin)
def geom(c):
    ps = unit_pins(c['lib'], c['unit'])
    ends = []
    xs, ys = [0], [0]
    for p in ps:
        if p['num'] not in c['pins']:
            continue
        net = c['pins'][p['num']]
        dx, dy = outward(p['ang'])
        px, py = p['x'], -p['y']
        ex, ey = px + dx * STUB, py + dy * STUB
        ends.append((p, net, (px, py), (ex, ey), (dx, dy)))
        xs += [px, ex]; ys += [py, ey]
        if net not in design.POWER_NETS + ('NC',):
            if dx < 0: xs.append(ex - lab_len(net))
            elif dx > 0: xs.append(ex + lab_len(net))
            else: xs.append(ex + lab_len(net))
        elif net in design.POWER_NETS:
            ys.append(ey + dy * 5)
    two = len(ps) == 2 and all(abs(p['x']) < 0.01 for p in ps)
    # text block
    texts = [c['ref'], c['value']] + ([c['note']] if c['note'] else [])
    if two:
        tw = max(len(t) for t in texts[:2]) * 1.1 + 3
        xs.append(2.54 + tw)
        if c['note']:
            ys.append(9.5)
    else:
        top = min(ys) - 3.5
        ys.append(top)
        bot = max(ys) + (6.5 if c['note'] else 3.5)
        ys.append(bot)
    nw = len(c['note']) * 0.95 + 3 if c['note'] else 0
    kind = c['lib'].split(':')[1]
    if two:
        x0, x1 = min(xs), max(max(xs), 2.54 + nw)
    elif kind.startswith('R_Potentiometer') or kind.startswith('SolderJumper'):
        tw = max(len(c['value']), len(c['ref'])) * 1.1 + 4
        xs.append(-tw); ys += [-9, 10.5]
        x0, x1 = min(xs), max(max(xs), -3 + nw)
    elif c['lib'].startswith('Amplifier') and c['unit'] == 5:
        x0, x1 = min(xs), max(xs) + 14
    else:
        x0, x1 = min(xs), max(max(xs), min(xs) + 2.5 + nw)
    return dict(ends=ends, bbox=(x0 - 1.5, min(ys) - 1.5, x1 + 1.5, max(ys) + 1.5), two=two)

# ------------------------------------------------------------------ layout
BLOCKS = design.SCH_BLOCKS
ROWS = design.SCH_ROWS

GEOM = {}
for c in design.C:
    GEOM[(c['ref'], c['unit'])] = geom(c)

def layout_block(name, width):
    comps = [c for c in design.C if c['block'] == name]
    # big parts first, then two-pin parts in netlist order
    comps = [c for c in comps if not GEOM[(c['ref'], c['unit'])]['two']] + \
            [c for c in comps if GEOM[(c['ref'], c['unit'])]['two']]
    x, y, rowh = 0.0, 0.0, 0.0
    place = []
    for c in comps:
        bx0, by0, bx1, by1 = GEOM[(c['ref'], c['unit'])]['bbox']
        w, h = bx1 - bx0, by1 - by0
        if x > 0 and x + w > width:
            x, y, rowh = 0.0, y + rowh, 0.0
        place.append((c, x - bx0, y - by0))
        x += w; rowh = max(rowh, h)
    return place, y + rowh

MARGIN = 12.7
HEAD = 16.0
placed = []
blocks_drawn = []
Y = 12.7
for row in ROWS:
    X = 12.7
    rowh = 0
    res = []
    for bname in row:
        b = [bb for bb in BLOCKS if bb[0] == bname][0]
        width = b[3]
        pl, h = layout_block(bname, width)
        res.append((b, pl, h, width))
        rowh = max(rowh, h)
    for b, pl, h, width in res:
        nlines = b[2].count('\n') + 1
        head = 7 + nlines * 3.2
        for c, rx, ry in pl:
            placed.append((c, snap(X + MARGIN / 2 + rx), snap(Y + head + ry)))
        blocks_drawn.append((b, X, Y, width + MARGIN, rowh + head + 4))
        X += width + MARGIN + 5
    Y += rowh + 7 + 4 * 3.2 + 4 + 5
PAGE_W = max(x + w for _, x, _, w, _ in blocks_drawn) + 12.7
PAGE_H = Y + 40
paper = 'A2' if PAGE_W <= 594 and PAGE_H <= 420 else ('A1' if PAGE_W <= 841 and PAGE_H <= 594 else 'A0')
print('page needs %.0f x %.0f mm -> %s' % (PAGE_W, PAGE_H, paper))

# ------------------------------------------------------------------ emit
out = []
def S(*a): return list(a)
eff = lambda size=1.27, just=None, hide=False, bold=False: (
    [Sym('effects'), [Sym('font'), [Sym('size'), size, size]] + ([[Sym('bold'), Sym('yes')]] if bold else [])]
    + ([[Sym('justify')] + [Sym(j) for j in just.split()]] if just else [])
    + ([[Sym('hide'), Sym('yes')]] if hide else []))

def prop(name, val, x, y, size=1.27, just=None, hide=False, ang=0):
    return [Sym('property'), name, val, [Sym('at'), x, y, ang], eff(size, just, hide)]

lib_syms = [Sym('lib_symbols')]
for lid in libids:
    lib_syms.append(SYMS[lid])

items = []
pwr_n = [0]
def power_sym(net, x, y, d):
    pwr_n[0] += 1
    lid = 'power:' + net
    if net == 'GND':
        rot = {(0, 1): 0, (0, -1): 180, (1, 0): 90, (-1, 0): 270}[d]
    else:
        rot = {(0, -1): 0, (0, 1): 180, (-1, 0): 90, (1, 0): 270}[d]
    ref = '#PWR%03d' % pwr_n[0]
    u = U('pwr', pwr_n[0])
    items.append([Sym('symbol'), [Sym('lib_id'), lid], [Sym('at'), x, y, rot], [Sym('unit'), 1],
                  [Sym('exclude_from_sim'), Sym('no')], [Sym('in_bom'), Sym('yes')], [Sym('on_board'), Sym('yes')],
                  [Sym('dnp'), Sym('no')], [Sym('uuid'), u],
                  prop('Reference', ref, x, y + 6, hide=True), prop('Value', net, x + d[0] * 5, y + d[1] * 5, size=1.0),
                  prop('Footprint', '', x, y, hide=True), prop('Datasheet', '', x, y, hide=True),
                  [Sym('pin'), '1', [Sym('uuid'), U('pwrpin', pwr_n[0])]],
                  [Sym('instances'), [Sym('project'), NAME, [Sym('path'), '/' + ROOT, [Sym('reference'), ref], [Sym('unit'), 1]]]]])

def wire(a, b, *k):
    items.append([Sym('wire'), [Sym('pts'), [Sym('xy'), a[0], a[1]], [Sym('xy'), b[0], b[1]]],
                  [Sym('stroke'), [Sym('width'), 0], [Sym('type'), Sym('default')]], [Sym('uuid'), U('w', *k)]])

def label(net, x, y, d, *k):
    ang = 180 if d == (-1, 0) else 0
    just = 'right bottom' if ang == 180 else 'left bottom'
    items.append([Sym('label'), net, [Sym('at'), x, y, ang], eff(1.27, just), [Sym('uuid'), U('l', *k)]])

def text(t, x, y, size=1.5, bold=False, *k):
    items.append([Sym('text'), t, [Sym('exclude_from_sim'), Sym('no')], [Sym('at'), x, y, 0],
                  eff(size, 'left top', bold=bold), [Sym('uuid'), U('t', t[:30], x, y)]])

for c, X0, Y0 in placed:
    g = GEOM[(c['ref'], c['unit'])]
    lid = c['lib']
    k = (c['ref'], c['unit'])
    bx0, by0, bx1, by1 = g['bbox']
    if g['two']:
        rp = (X0 + 2.54, Y0 - 1.27); vp = (X0 + 2.54, Y0 + 1.27); just = 'left'
        np_ = (X0 + 2.54, Y0 + 3.6)
    else:
        top = min(e[3][1] for e in g['ends']) if g['ends'] else -5
        bot = max(e[3][1] for e in g['ends']) if g['ends'] else 5
        side_top = min([e[2][1] for e in g['ends'] if e[4][0] != 0] or [top])
        rp = (X0 + bx0 + 2.5, Y0 + min(side_top, -2.54) - 3.2)
        vp = (X0 + bx0 + 2.5, Y0 + max([e[2][1] for e in g['ends'] if e[4][0] != 0] or [bot]) + 3.2)
        np_ = (vp[0], vp[1] + 2.4)
        just = 'left'
        kind = lid.split(':')[1]
        if kind.startswith('R_Potentiometer'):
            rp = (X0 - 2.54, Y0 - 1.27); vp = (X0 - 2.54, Y0 + 1.27); np_ = (X0 - 3, Y0 + 9.6); just = 'right'
        if kind.startswith('SolderJumper'):
            rp = (X0 - 7, Y0 - 3.4); vp = (X0 + 1.5, Y0 - 3.4); np_ = (X0 - 3, Y0 + 9.6)
        if lid.startswith('Amplifier'):
            rp = (X0 - 2.54, Y0 - 5.6); vp = (X0 - 2.54, Y0 + 6.2); np_ = (X0 - 6, Y0 + 8.6)
            if c['unit'] == 5:
                rp = (X0 + 1.27, Y0 - 1.27); vp = (X0 + 1.27, Y0 + 1.27); np_ = (X0 + 1.27, Y0 + 3.6)
    symu = U('sym', *k)
    fields = [prop('Reference', c['ref'], snap(rp[0]), snap(rp[1]), just=just),
              prop('Value', c['value'], snap(vp[0]), snap(vp[1]), just=just),
              prop('Footprint', c['fp'], X0, Y0, hide=True),
              prop('Datasheet', '', X0, Y0, hide=True),
              prop('Description', '', X0, Y0, hide=True)]
    if c['mpn']:
        fields.append(prop('MPN', c['mpn'], X0, Y0, hide=True))
    if c.get('lcsc'):
        fields.append(prop('LCSC', c['lcsc'], X0, Y0, hide=True))
    if c['note']:
        fields.append(prop('Note', c['note'], snap(np_[0]), np_[1], size=1.0, just='left'))
        # pot notes go left-aligned below the part regardless of ref justification
    pins_all = [p for p in unit_pins(lid, c['unit'])]
    pinlist = [[Sym('pin'), p['num'], [Sym('uuid'), U('pin', c['ref'], c['unit'], p['num'])]] for p in pins_all]
    items.append([Sym('symbol'), [Sym('lib_id'), lid], [Sym('at'), X0, Y0, 0], [Sym('unit'), c['unit']],
                  [Sym('exclude_from_sim'), Sym('no')],
                  [Sym('in_bom'), Sym('no' if c['ref'].startswith(('H', 'JP', 'TP')) else 'yes')],
                  [Sym('on_board'), Sym('yes' if c['onboard'] else 'no')], [Sym('dnp'), Sym('yes' if c['dnp'] else 'no')],
                  [Sym('uuid'), symu]] + fields + pinlist +
                 [[Sym('instances'), [Sym('project'), NAME, [Sym('path'), '/' + ROOT, [Sym('reference'), c['ref']], [Sym('unit'), c['unit']]]]]])
    for p, net, (px, py), (ex, ey), d in g['ends']:
        a = (snap(X0 + px), snap(Y0 + py)); b = (snap(X0 + ex), snap(Y0 + ey))
        if net == 'NC':
            items.append([Sym('no_connect'), [Sym('at'), a[0], a[1]], [Sym('uuid'), U('nc', *k, p['num'])]])
            continue
        wire(a, b, *k, p['num'])
        if net in design.POWER_NETS:
            power_sym(net, b[0], b[1], d)
        else:
            label(net, b[0], b[1], d, *k, p['num'])
    # hidden pins (unused) are none in these libs

# power flags
fx, fy = 12.7, PAGE_H - 30
for i, net in enumerate(design.FLAGS):
    x = snap(fx + 5 + i * 22); y = snap(fy)
    u = U('flag', net)
    ref = '#FLG%02d' % (i + 1)
    items.append([Sym('symbol'), [Sym('lib_id'), 'power:PWR_FLAG'], [Sym('at'), x, y, 0], [Sym('unit'), 1],
                  [Sym('exclude_from_sim'), Sym('no')], [Sym('in_bom'), Sym('yes')], [Sym('on_board'), Sym('yes')],
                  [Sym('dnp'), Sym('no')], [Sym('uuid'), u],
                  prop('Reference', ref, x, y - 6, hide=True), prop('Value', 'PWR_FLAG', x, y - 4, size=1.0),
                  prop('Footprint', '', x, y, hide=True), prop('Datasheet', '', x, y, hide=True),
                  [Sym('pin'), '1', [Sym('uuid'), U('flagpin', net)]],
                  [Sym('instances'), [Sym('project'), NAME, [Sym('path'), '/' + ROOT, [Sym('reference'), ref], [Sym('unit'), 1]]]]])
    b = (x, snap(y + 5.08))
    wire((x, y), b, 'flag', net)
    if net in design.POWER_NETS:
        power_sym(net, b[0], b[1], (0, 1))
    else:
        label(net, b[0], b[1], (1, 0), 'flag', net)
text('ERC power flags', snap(fx), snap(fy - 10), 1.27, True)

# blocks
for (bname, title, desc, w), x, y, bw, bh in blocks_drawn:
    items.append([Sym('rectangle'), [Sym('start'), snap(x), snap(y)], [Sym('end'), snap(x + bw), snap(y + bh)],
                  [Sym('stroke'), [Sym('width'), 0.25], [Sym('type'), Sym('dash')]], [Sym('fill'), [Sym('type'), Sym('none')]],
                  [Sym('uuid'), U('rect', bname)]])
    text(title, snap(x + 2.54), snap(y + 2.54), 2.2, True)
    text(desc, snap(x + 2.54), snap(y + 6.6), 1.4, False)

text(design.SCH_NOTES, snap(150), snap(PAGE_H - 36), 1.6, False)

paper_dims = {'A2': (594, 420), 'A1': (841, 594), 'A0': (1189, 841)}
sch = [Sym('kicad_sch'), [Sym('version'), 20250114], [Sym('generator'), 'eeschema'], [Sym('generator_version'), '9.0'],
       [Sym('uuid'), ROOT], [Sym('paper'), paper],
       [Sym('title_block'), [Sym('title'), design.SCH_TITLE], [Sym('date'), design.SCH_DATE],
        [Sym('rev'), design.SCH_REV], [Sym('company'), 'Key & Cable']] +
       [[Sym('comment'), i + 1, t] for i, t in enumerate(design.SCH_COMMENTS)],
       lib_syms] + items + [[Sym('sheet_instances'), [Sym('path'), '/', [Sym('page'), '1']]], [Sym('embedded_fonts'), Sym('no')]]
open(os.path.join(PROJ, NAME + '.kicad_sch'), 'w').write(dump(sch) + '\n')
print('wrote', len(placed), 'symbols,', pwr_n[0], 'power symbols')
