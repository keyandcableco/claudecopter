"""Claudecopter camera board rev A: power board for a whoop AIO camera/VTX, stacked on the rev A flight controller.

Netlist-as-code, same generator as design.py (gen.py / verify.sh / bom.py):
    bash generator/verify.sh camera claudecopter_cam design_cam

Greg decided 2026-12-21: an all-in-one whoop camera+VTX module (bought separately), not discrete VTX parts;
rev A stays as carted, so the only link is battery + and - (two short wires from rev A's J1/J2 battery pads);
no OSD, channel set on the module's own button; kit budget about 4.5 g; the board sandwiches on rev A's four
corner screws; a 5 V boost so it takes 5 V-only AIOs too and the video holds up when the pack sags.

Power path: J1/J2 (wires from rev A BAT+/BAT-) -> Q1 AO3401A reverse-polarity P-FET -> L1/C1 LC filter
(brushed-motor noise off the video supply; R1/C2 damp the filter so it can't ring with the boost's input)
-> VBAT_F. VBAT_F feeds the 1S AIO pads J3/J4 directly, and the TPS61023 boost to 5.0 V -> FB1/C7 -> 5 V AIO pads J5/J6.
Solder the AIO's two leads to ONE pair: J5/J6 (5 V, takes 2.5-5.5 V modules and 5 V-only modules) or
J3/J4 (filtered battery, for a module that must not see 5 V).

TPS61023 (TI SLVSF14): pins 1 FB, 2 EN, 3 VIN, 4 GND, 5 SW, 6 VOUT. VREF 0.595 V (PWM). L 0.37-2.9 uH.
Cout 4-1000 uF effective; feed-forward cap suggested above 40 uF (C4 footprint left DNP for that).
"""
import os
import libs

libs.CUSTOM['Claudecopter_cam'] = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                                               'camera', 'claudecopter_cam.kicad_sym')

FP_R = 'Resistor_SMD:R_0402_1005Metric'
FP_R6 = 'Resistor_SMD:R_0603_1608Metric'
FP_C6 = 'Capacitor_SMD:C_0603_1608Metric'
FP_C8 = 'Capacitor_SMD:C_0805_2012Metric'
FP_C = 'Capacitor_SMD:C_0402_1005Metric'
FP_FB = 'Inductor_SMD:L_0603_1608Metric'
FP_LP = 'Inductor_SMD:L_Changjiang_FTC303015D'
FP_SOT23 = 'Package_TO_SOT_SMD:SOT-23'
FP_PAD = 'Connector_Wire:SolderWirePad_1x01_SMD_1x2mm'

C = []


def add(ref, lib, value, fp, pins, block, unit=1, mpn='', lcsc='', dnp=False, onboard=True, note=''):
    C.append(dict(ref=ref, lib=lib, value=value, fp=fp, pins=pins, block=block,
                  unit=unit, mpn=mpn, lcsc=lcsc, dnp=dnp, onboard=onboard, note=note))


def R(ref, val, a, b, block, lcsc='', fp=FP_R6, dnp=False, note=''):
    add(ref, 'Device:R', val, fp, {'1': a, '2': b}, block, lcsc=lcsc, dnp=dnp, note=note)


def Cap(ref, val, a, b, block, lcsc='', fp=FP_C8, dnp=False, note=''):
    add(ref, 'Device:C', val, fp, {'1': a, '2': b}, block, lcsc=lcsc, dnp=dnp, note=note)


def pad(ref, net, value, block, note=''):
    add(ref, 'Connector:TestPoint', value, FP_PAD, {'1': net}, block, note=note)


C22 = 'C45783'   # 22 uF 25 V X5R 0805 (Basic), same part as rev A's C1/C2

# ---------------------------------------------------------------- INPUT
pad('J1', 'VIN_RAW', 'BAT+', 'INPUT', note='wire to rev A J1 (BAT+, bottom pad)')
pad('J2', 'GND', 'BAT-', 'INPUT', note='wire to rev A J2 (BAT-, bottom pad)')
add('Q1', 'Transistor_FET:AO3401A', 'AO3401A', FP_SOT23, {'1': 'GND', '2': 'VBAT_P', '3': 'VIN_RAW'}, 'INPUT',
    mpn='AO3401A', lcsc='C15127', note='reverse-polarity guard: body diode then channel; G to GND')
add('L1', 'Device:L', '4.7u', FP_LP, {'1': 'VBAT_P', '2': 'VBAT_F'}, 'INPUT',
    mpn='FTC303015D4R7MBCA', lcsc='C48888325', note='LC filter, 87 mOhm, Isat 4 A')
Cap('C1', '22u 25V', 'VBAT_F', 'GND', 'INPUT', lcsc=C22)
R('R1', '1R', 'VBAT_F', 'VDAMP', 'INPUT', lcsc='C22936', note='filter damping (Z0 ~0.5 ohm)')
Cap('C2', '22u 25V', 'VDAMP', 'GND', 'INPUT', lcsc=C22)
pad('J3', 'VBAT_F', 'BAT_F', 'INPUT', note='1S AIO +: filtered battery')
pad('J4', 'GND', 'GND', 'INPUT', note='1S AIO -')

# ---------------------------------------------------------------- BOOST
add('U1', 'Claudecopter_cam:TPS61023DRL', 'TPS61023DRLR', 'Package_TO_SOT_SMD:SOT-563',
    {'1': 'FB', '2': 'VBAT_F', '3': 'VBAT_F', '4': 'GND', '5': 'SW', '6': '5V_BST'}, 'BOOST',
    mpn='TPS61023DRLR', lcsc='C919459', note='EN tied to VIN: always on')
Cap('C3', '10u', 'VBAT_F', 'GND', 'BOOST', lcsc='C19702', fp=FP_C6, note='at VIN/GND pins')
add('L2', 'Device:L', '1.5u', FP_LP, {'1': 'VBAT_F', '2': 'SW'}, 'BOOST',
    mpn='FTC303015D1R5MBCA', lcsc='C53281631', note='26 mOhm, 6 A rated / 8 A sat per JLC listing (datasheet unchecked); TI range 0.37-2.9 uH; peak ~1.2 A here')
R('R2', '200k 1%', '5V_BST', 'FB', 'BOOST', lcsc='C25811', note='0.595 x (1 + 200/27) = 5.00 V')
R('R3', '27k 1%', 'FB', 'GND', 'BOOST', lcsc='C22967')
Cap('C4', '820p', '5V_BST', 'FB', 'BOOST', fp=FP_C, dnp=True, note='DNP: feed-forward, fz 1 kHz, only if the loop rings')
Cap('C5', '22u 25V', '5V_BST', 'GND', 'BOOST', lcsc=C22)
Cap('C6', '22u 25V', '5V_BST', 'GND', 'BOOST', lcsc=C22)
add('FB1', 'Device:FerriteBead_Small', 'BLM18PG121SN1D', FP_FB, {'1': '5V_BST', '2': '5V_CAM'}, 'BOOST',
    mpn='BLM18PG121SN1D', lcsc='C14709', note='120 ohm @ 100 MHz, 2 A, 50 mOhm')
Cap('C7', '22u 25V', '5V_CAM', 'GND', 'BOOST', lcsc=C22)
pad('J5', '5V_CAM', '5V', 'BOOST', note='AIO +: 5 V (default)')
pad('J6', 'GND', 'GND', 'BOOST', note='AIO -')

# ---------------------------------------------------------------- ERC
FLAGS = ['VIN_RAW', 'VBAT_F', 'GND']
POWER_NETS = ('GND',)

# ---------------------------------------------------------------- schematic sheet (gen.py)
SCH_BLOCKS = [
    ('INPUT', 'INPUT: REVERSE GUARD + LC FILTER',
     'J1/J2: two short wires from rev A battery pads J1 (BAT+) and J2 (BAT-).\n'
     'Q1 P-FET blocks a reversed lead. L1/C1 keep brushed-motor noise off the video; R1/C2 damp L1/C1.\n'
     'J3/J4: filtered battery for a 1S-only AIO.', 230),
    ('BOOST', 'TPS61023 5 V BOOST (TI SLVSF14)',
     '5.0 V for the AIO on J5/J6, steady while the pack sags to 3 V. EN tied to VIN.\n'
     'Vout = 0.595 x (1 + R2/R3). C4 DNP: feed-forward if the loop rings. FB1/C7 clean the 1 MHz ripple.', 260),
]
SCH_ROWS = [['INPUT', 'BOOST']]
SCH_TITLE = 'Claudecopter camera board'
SCH_REV = 'A'
SCH_DATE = '2026-12-21'
SCH_COMMENTS = ['Power board for a whoop AIO camera/VTX, sandwiched on the Claudecopter rev A FC. Draft: not ordered.',
                'Datasheets: TI TPS61023 SLVSF14; AOS AO3401A; Changjiang FTC303015D; Murata BLM18PG121SN1D']
SCH_NOTES = ('USE      Solder the AIO camera leads to J5/J6 (5 V) or J3/J4 (filtered battery), never both.\n'
             'LINK     Only battery + and - from rev A (no OSD, no VTX control); channel on the AIO button.\n'
             'BENCH    1) 3.7 V bench supply on J1/J2, no AIO: J5 reads 4.9-5.1 V.  2) Reverse J1/J2: nothing on J3/J5.')
