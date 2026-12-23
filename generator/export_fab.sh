#!/usr/bin/env bash
# Export JLCPCB fabrication + assembly files into fab/ (Claudecopter):
#   gerbers.zip   - upload as the PCB (main board: 4 layers, 0.8 mm)
#   bom_jlc.csv   - Comment, Designator, Footprint, MPN, LCSC
#   cpl_jlc.csv   - Designator, Mid X, Mid Y, Layer, Rotation
# Not placed: J1/J2 battery wire pads, mounting holes, test pads, the BOOT solder jumper.
#   generator/export_fab.sh
set -euo pipefail
cd "$(dirname "$0")/.."
cd "${1:-.}"
P=${2:-claudecopter}
OUT=fab
# A stopped run must not leave a BOM or CPL behind that looks orderable.
trap 'rm -f "$OUT"/bom_all.csv "$OUT"/pos.csv "$OUT"/bom_jlc.csv "$OUT"/cpl_jlc.csv' ERR
CU=F.Cu,In1.Cu,In2.Cu,B.Cu
grep -q '"In1.Cu"' "$P.kicad_pcb" || CU=F.Cu,B.Cu
rm -rf "$OUT" && mkdir -p "$OUT/gerbers"

kicad-cli pcb drc --severity-error --exit-code-violations --schematic-parity -o "$OUT/drc.rpt" "$P.kicad_pcb"

kicad-cli pcb export gerbers --no-protel-ext -o "$OUT/gerbers/" \
  --layers $CU,F.Paste,B.Paste,F.SilkS,B.SilkS,F.Mask,B.Mask,Edge.Cuts \
  "$P.kicad_pcb" >/dev/null
kicad-cli pcb export drill --format excellon --excellon-separate-th \
  --generate-map --map-format gerberx2 -o "$OUT/gerbers/" "$P.kicad_pcb" >/dev/null
(cd "$OUT/gerbers" && zip -q ../gerbers.zip ./*)

HAND='^(J1|J2|H[0-9]+|TP[0-9]+|JP[0-9]+)$'   # battery wire pads, holes, test pads, solder jumper (motor plugs J4-J7 placed by JLC again, Greg 12-21)
if [ "$CU" = F.Cu,B.Cu ]; then
  echo "wrote $OUT/: gerbers.zip drc.rpt (through-hole board: no assembly files)"; exit 0
fi

# Group by DNP too: otherwise one DNP part (R9) marks its whole value group DNP and the
# other sixteen 10k resistors drop out of the BOM while staying in the CPL (2026-11-08).
kicad-cli sch export bom --fields 'Value,Reference,Footprint,MPN,LCSC,${DNP}' \
  --labels 'Comment,Designator,Footprint,MPN,LCSC,DNP' --group-by 'Value,Footprint,MPN,LCSC,${DNP}' \
  --ref-range-delimiter '' -o "$OUT/bom_all.csv" "$P.kicad_sch" >/dev/null
/usr/bin/python3 - "$OUT" "$HAND" <<'EOF'
import csv, re, sys
out, hand = sys.argv[1], re.compile(sys.argv[2])
rows = list(csv.DictReader(open(f'{out}/bom_all.csv')))
# One line per LCSC part: JLC leaves a part unticked (unplaced) when it's on two BOM lines (2026-11-08).
lines = {}
missing = []
for r in rows:
    if r.get('DNP', '').strip():
        continue
    refs = [x for x in r['Designator'].split(',') if not hand.match(x)]
    if not (refs and r['Footprint']):
        continue
    fp, part = r['Footprint'].split(':')[-1], r['LCSC'].strip().upper()
    key = part or ','.join(refs)
    if key in lines:
        if (lines[key][2], lines[key][3]) != (fp, r['MPN']):
            sys.exit(f"{part} on two footprints or MPNs: {lines[key][2]} {lines[key][3]}, {fp} {r['MPN']}")
        print(f"merged {','.join(refs)} \"{r['Comment']}\" into {','.join(lines[key][1])} \"{lines[key][0]}\" ({part})")
        lines[key][1] += refs
    else:
        lines[key] = [r['Comment'], refs, fp, r['MPN'], part]
    if not part:
        missing.append(','.join(refs))
with open(f'{out}/bom_jlc.csv', 'w', newline='') as f:
    w = csv.writer(f)
    w.writerow(['Comment', 'Designator', 'Footprint', 'MPN', 'LCSC'])
    for comment, refs, fp, mpn, lcsc in lines.values():
        w.writerow([comment, ','.join(refs), fp, mpn, lcsc])
print('WARNING: no LCSC number for ' + '; '.join(missing) if missing else 'LCSC numbers: all assembled parts covered')
EOF

kicad-cli pcb export pos --format csv --units mm --side both --use-drill-file-origin --exclude-dnp \
  -o "$OUT/pos.csv" "$P.kicad_pcb" >/dev/null
/usr/bin/python3 - "$OUT" "$HAND" <<'EOF'
import csv, re, sys
out, hand = sys.argv[1], re.compile(sys.argv[2])
# Rotation corrections per LCSC part (JLC's 3D model, not the package), from JLC's placement
# preview: the pink pin-1 dot must sit on pad 1.
ROT_FIX = {'C2836813': 180,   # BMI270 U3 (LGA-14): JLC's dot sits in the corner opposite pad 1
           'C60420': 270,     # STM32F411 U2 (UFQFPN-48): JLC's dot bottom-left, pad 1 top-left (12-18; pin1check had matched the LED's mark)
           'C127629': 180}    # Walsin antenna AE1: JLC's model has its feed stripe on the open pad
# Bottom side: JLC reads bottom angles mirrored, so a turn that is right at 0/180 is 180 off at 90/270
# (Q1/Q3 vs Q2/Q4, 12-18). Bottom parts get (BOT_C - rot); BOT_C is the part's own offset, 0 if not listed.
BOT_C = {'C191023': 180,  # 1N5819WS D1-D6 (SOD-323); B5819WS C22624 needed 180, this model to be checked
         'C57131': 180,   # 8 MHz crystal Y1 (3225)
         'C7519': 90,     # USBLC6-2SC6 U5 (SOT-23-6): JLC's model sits 90 off the pads
         'C187839': 90}   # CSD13202Q2 Q5 (DQK WSON-6, 12-23): KiCad 270 gives CPL 180, dot on pad 1 in JLC's preview
lcsc = {ref: r['LCSC'].strip().upper() for r in csv.DictReader(open(f'{out}/bom_all.csv'))
        for ref in r['Designator'].split(',')}
# Checked before the file is written, so a stop never leaves a part-written CPL beside the zip.
cpl, used = [], set()
for r in csv.DictReader(open(f'{out}/pos.csv')):
    if hand.match(r['Ref']):
        continue
    part = lcsc.get(r['Ref'])
    if part in ROT_FIX:
        used.add(part)
        if r['Side'] != 'top':
            sys.exit(f"{r['Ref']}: rotation fix only checked for the top side")
    if r['Side'] == 'top':
        rot = (float(r['Rot']) + ROT_FIX.get(part, 0)) % 360
    else:
        used.add(part) if part in BOT_C else None
        rot = (BOT_C.get(part, 0) - float(r['Rot'])) % 360
    cpl.append([r['Ref'], r['PosX'] + 'mm', r['PosY'] + 'mm',
                'Top' if r['Side'] == 'top' else 'Bottom', f'{rot:g}'])
if (set(ROT_FIX) | set(BOT_C)) - used:
    sys.exit(f"rotation-fix parts not on the board (LCSC changed?): {sorted((set(ROT_FIX) | set(BOT_C)) - used)}")
bom_list = [x for r in csv.DictReader(open(f'{out}/bom_jlc.csv')) for x in r['Designator'].split(',')]
bom_refs, cpl_refs = set(bom_list), {row[0] for row in cpl}
if len(bom_list) != len(bom_refs) or len(cpl) != len(cpl_refs):
    sys.exit('a designator appears twice in the BOM or the CPL')
if bom_refs != cpl_refs:
    sys.exit(f"BOM and CPL disagree: only in CPL {sorted(cpl_refs - bom_refs)}, only in BOM {sorted(bom_refs - cpl_refs)}")
with open(f'{out}/cpl_jlc.csv', 'w', newline='') as f:
    w = csv.writer(f)
    w.writerow(['Designator', 'Mid X', 'Mid Y', 'Layer', 'Rotation'])
    w.writerows(cpl)
EOF
rm -f "$OUT/bom_all.csv" "$OUT/pos.csv"
echo "wrote $OUT/: gerbers.zip bom_jlc.csv cpl_jlc.csv drc.rpt"
echo "Check part rotations in JLC's placement preview before ordering."
