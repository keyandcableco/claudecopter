import sys, os, csv, re, collections, importlib
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
design = importlib.import_module(sys.argv[2] if len(sys.argv) > 2 else 'design')
out = sys.argv[1]
rows = collections.OrderedDict(); seen = set()
for c in design.C:
    if c['ref'] in seen or c['dnp']: seen.add(c['ref']); continue
    seen.add(c['ref'])
    rows.setdefault((c['value'], c['fp'], c['mpn'], c['onboard'], c.get('lcsc', '')), []).append(c['ref'])
sk = lambda r: (re.match(r'([A-Z]+)', r).group(1), int(re.search(r'\d+', r).group()))
def place(refs, v, ob, fp=''):
    r = refs[0]
    if not ob: return 'Off-board panel part'
    if v.startswith('SSI21'): return 'Hand-place (SSI exclusive: JLC has none)'
    if r.startswith('JP'): return 'PCB solder jumper'
    if r.startswith('TP'): return 'PCB test pad'
    if 'Wire' in fp: return 'Wire pads: the part mounts on the enclosure'
    if r.startswith('J'): return 'Hand-fit header'
    if '_THT' in fp: return 'Hand-solder (through-hole)'
    return 'SMT'
with open(out, 'w', newline='') as f:
    w = csv.writer(f); w.writerow(['Qty', 'Refs', 'Value', 'Footprint', 'MPN', 'LCSC', 'Placement'])
    for (v, fp, mpn, ob, lcsc), refs in sorted(rows.items(), key=lambda kv: sk(sorted(kv[1], key=sk)[0])):
        refs = sorted(refs, key=sk)
        w.writerow([len(refs), ' '.join(refs), v, fp.split(':')[-1], mpn, lcsc, place(refs, v, ob, fp)])
