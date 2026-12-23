#!/bin/bash
# Regenerate the schematic from design.py (or $3, e.g. design_ctl), run ERC, diff KiCad's netlist against design.py pin-by-pin, export PDF + BOM.
set -e
G=$(dirname "$(readlink -f "$0")"); B=${1:-$G/..}; N=${2:-claudecopter}; M=${3:-design}
/usr/bin/python3 "$G/gen.py" "$B" $N $M
cd "$B"
kicad-cli sch erc --severity-all -o erc.rpt $N.kicad_sch >/dev/null; grep -E 'ERC messages' erc.rpt
kicad-cli sch export netlist --format kicadxml -o /tmp/$N.net.xml $N.kicad_sch >/dev/null
/usr/bin/python3 - "$G" /tmp/$N.net.xml $M <<'PY'
import sys, importlib, xml.etree.ElementTree as ET
sys.path.insert(0, sys.argv[1]); design = importlib.import_module(sys.argv[3])
r = ET.parse(sys.argv[2]).getroot()
got = {(x.get('ref'), x.get('pin')): n.get('name').lstrip('/') for n in r.find('nets') for x in n}
bad = [(c['ref'], p, net, got.get((c['ref'], p))) for c in design.C for p, net in c['pins'].items()
       if (net != 'NC' and got.get((c['ref'], p)) != net) or (net == 'NC' and not str(got.get((c['ref'], p), 'unconnected')).startswith('unconnected'))]
print('netlist diff: %d pins checked, %d mismatches' % (sum(len(c['pins']) for c in design.C), len(bad)), bad[:5])
sys.exit(1 if bad else 0)
PY
kicad-cli sch export pdf -o $N.pdf $N.kicad_sch >/dev/null
/usr/bin/python3 "$G/bom.py" BOM.csv $M
echo "ok: $B/$N.kicad_sch, $N.pdf, BOM.csv"
