"""Claudecopter rev A: single-board brushed tiny whoop flight controller, netlist-as-code.

Every component lists pin -> net. 'GND'/'+3V3'
become power symbols, 'NC' a no-connect flag, anything else a local label. Blocks drive placement only.

Firmware: QuickSilver (BossHobby, MIT), brushed PWM output (profile: output protocol BRUSHED, 32 kHz).
The pin map copies the HappyModel CrazyBee F4 FrSky target (BossHobby/Targets
targets/hamo-crazybeef4_frsky.yaml): an STM32F411 + CC2500 board QuickSilver already runs on.
  gyro SPI1 PA5/PA6/PA7, CS PA4, INT PA1 | CC2500 SPI3 PB3/PB4/PB5, CS PA15, GDO0 PC14
  motors PB10, PB8, PA3, PB6 (no TIM1: stock QuickSilver leaves TIM1 outputs off) | vbat PB0 | LED PC13 (low = on) | USB PA11/PA12 | 8 MHz HSE
Radio: FrSky D8/D16 on the CC2500, which the Jumper T16's internal 4-in-1 module binds.
CC2500 RF network: TI SWRS040C Figure 3 and Table 15 (balun + LC filter), then a pi match for the
chip antenna (0R + two DNP shunts, tuned on the bench).
Sensor: BMI270 on the KiCad BMI160 symbol: same LGA-14 pinout (Bosch BMI270 datasheet Table 22, checked).
Power: 1S LiPo. Motors run straight off VBAT. VBAT and USB VBUS each go through a 1N5819WS (Basic C191023, was B5819WS) into VIN,
so USB never charges the LiPo, then XC6206 -> +3V3. Battery minus returns through Q5 (CSD13202Q2), a reverse-polarity guard.
"""

FP_R = 'Resistor_SMD:R_0402_1005Metric'
FP_C = 'Capacitor_SMD:C_0402_1005Metric'
FP_C6 = 'Capacitor_SMD:C_0603_1608Metric'
FP_C8 = 'Capacitor_SMD:C_0805_2012Metric'
FP_L = 'Inductor_SMD:L_0402_1005Metric'
FP_D = 'Diode_SMD:D_SOD-323'
FP_SOT23 = 'Package_TO_SOT_SMD:SOT-23'
FP_XTAL = 'Crystal:Crystal_SMD_3225-4Pin_3.2x2.5mm'
FP_TP = 'TestPoint:TestPoint_Pad_1.0x1.0mm'
FP_BATPAD = 'Connector_Wire:SolderWirePad_1x01_SMD_1.5x3mm'
FP_MOTOR = 'Claudecopter:BOOMELE_1.25T-2P_1x02_P1.25mm_Vertical'

C = []  # component list


def add(ref, lib, value, fp, pins, block, unit=1, mpn='', lcsc='', dnp=False, onboard=True, note=''):
    C.append(dict(ref=ref, lib=lib, value=value, fp=fp, pins=pins, block=block,
                  unit=unit, mpn=mpn, lcsc=lcsc, dnp=dnp, onboard=onboard, note=note))


def R(ref, val, a, b, block, lcsc='', fp=FP_R, dnp=False, note=''):
    add(ref, 'Device:R', val, fp, {'1': a, '2': b}, block, lcsc=lcsc, dnp=dnp, note=note)


def Cap(ref, val, a, b, block, lcsc='', fp=FP_C, dnp=False, note=''):
    add(ref, 'Device:C', val, fp, {'1': a, '2': b}, block, lcsc=lcsc, dnp=dnp, note=note)


def Ind(ref, val, a, b, block, lcsc='', note=''):
    add(ref, 'Device:L', val, FP_L, {'1': a, '2': b}, block, lcsc=lcsc, note=note)


def schottky(ref, anode, cathode, block, note=''):
    add(ref, 'Device:D_Schottky', '1N5819WS', FP_D, {'1': cathode, '2': anode}, block,
        mpn='1N5819WS', lcsc='C191023', note=note)


def tp(ref, net, block, fp=FP_TP, value=None, note=''):
    add(ref, 'Connector:TestPoint', value or net, fp, {'1': net}, block, note=note)


# LCSC numbers: JLC parts API, stock checked 2026-12-16 (see PLAN.md). Generic 0402 passives get theirs at BOM time.
C100N = 'C1525'   # 100 nF 0402 (JLC Basic) - not rechecked 12-16
C1U = 'C52923'    # 1 uF 0402 (JLC Basic) - not rechecked 12-16

# ---------------------------------------------------------------- POWER
tp('J1', 'VBAT', 'POWER', fp=FP_BATPAD, value='BAT+', note='1S LiPo lead, JST-PH 2.0 plug')
tp('J2', 'BAT_N', 'POWER', fp=FP_BATPAD, value='BAT-', note='through Q5 to GND')
# Reverse-polarity guard (12-23, Greg): low-side N-FET in the battery return, gate on BAT+. A right-way pack
# turns it on (body diode first); a reversed pack leaves it off. TI SLPS313A: 10.4 mOhm max at VGS 3 V,
# 11.6 at 2.5 V, so ~60 mV / 0.36 W at 6 A. 12 V VDS, +-8 V VGS (1S max 4.35 V). R12 feeds the gate from VBAT
# (and bridges over USB_DM on the bottom, so the gate needs no inner-layer hop).
add('Q5', 'Transistor_FET:CSD16301Q2', 'CSD13202Q2', 'Package_SON:Texas_DQK',
    {'1': 'BAT_N', '2': 'BAT_N', '5': 'BAT_N', '6': 'BAT_N', '8': 'BAT_N', '3': 'Q5_G', '4': 'GND', '7': 'GND'},
    'POWER', mpn='CSD13202Q2', lcsc='C187839', note='reverse-battery guard')
R('R12', '10k', 'VBAT', 'Q5_G', 'POWER', lcsc='C25744', note='Q5 gate')
Cap('C1', '22u 10V', 'VBAT', 'GND', 'POWER', fp=FP_C8, note='motor bulk', lcsc='C45783')
Cap('C2', '22u 10V', 'VBAT', 'GND', 'POWER', fp=FP_C8, lcsc='C45783')
schottky('D1', 'VBAT', 'VIN', 'POWER')
schottky('D2', 'VBUS', 'VIN', 'POWER', note='USB never reaches VBAT')
Cap('C3', '1u', 'VIN', 'GND', 'POWER', lcsc=C1U)
add('U1', 'Regulator_Linear:XC6206PxxxMR', 'XC6206P332MR-G', FP_SOT23,
    {'3': 'VIN', '2': '+3V3', '1': 'GND'}, 'POWER', mpn='XC6206P332MR-G', lcsc='C5446')
Cap('C4', '10u', '+3V3', 'GND', 'POWER', fp=FP_C6, lcsc='C19702')
R('R1', '10k 1%', 'VBAT', 'VBAT_SENSE', 'POWER', note='VBAT / 2 to PB0', lcsc='C25744')
R('R2', '10k 1%', 'VBAT_SENSE', 'GND', 'POWER', lcsc='C25744')
Cap('C5', '100n', 'VBAT_SENSE', 'GND', 'POWER', lcsc=C100N)

# ---------------------------------------------------------------- MCU
mcu = {
    '1': '+3V3', '9': '+3V3', '24': '+3V3', '36': '+3V3', '48': '+3V3',   # VBAT, VDDA, VDD x3
    '8': 'GND', '23': 'GND',                                             # VSSA, VSS (35/47/49 stacked)
    '22': 'VCAP1', '7': 'NRST', '44': 'BOOT0',
    '5': 'HSE_IN', '6': 'HSE_OUT',
    '2': 'LED_K', '3': 'RX_GDO0', '4': 'NC',
    '10': 'NC', '11': 'GYRO_INT', '12': 'NC', '13': 'MOT3_PWM',
    '14': 'GYRO_CS', '15': 'GYRO_SCK', '16': 'GYRO_MISO', '17': 'GYRO_MOSI',
    '18': 'VBAT_SENSE', '19': 'NC', '20': 'NC', '21': 'MOT1_PWM',
    '25': 'NC', '26': 'NC', '27': 'NC', '28': 'NC', '29': 'NC', '30': 'NC', '31': 'NC',
    '32': 'USB_DM', '33': 'USB_DP', '34': 'SWDIO', '37': 'SWCLK',
    '38': 'RX_CS', '39': 'RX_SCK', '40': 'RX_MISO', '41': 'RX_MOSI',
    '42': 'MOT4_PWM', '43': 'NC', '45': 'MOT2_PWM', '46': 'NC',   # 12-18: M1 on PB10 (pin 21), M3 on PA3 (pin 13); PB7 had no via room, PA8 is TIM1 (stock QuickSilver never enables it)
}
add('U2', 'MCU_ST_STM32F4:STM32F411CEUx', 'STM32F411CEU6', 'Package_DFN_QFN:QFN-48-1EP_7x7mm_P0.5mm_EP5.6x5.6mm',
    mcu, 'MCU', mpn='STM32F411CEU6', lcsc='C60420')
Cap('C6', '100n', '+3V3', 'GND', 'MCU', lcsc=C100N, note='one per VDD pin')
Cap('C7', '100n', '+3V3', 'GND', 'MCU', lcsc=C100N)
Cap('C8', '100n', '+3V3', 'GND', 'MCU', lcsc=C100N)
Cap('C9', '1u', '+3V3', 'GND', 'MCU', lcsc=C1U, note='VDDA')
Cap('C10', '4.7u', 'VCAP1', 'GND', 'MCU', fp=FP_C6, note='VCAP1, low ESR', lcsc='C19666')
Cap('C11', '100n', 'NRST', 'GND', 'MCU', lcsc=C100N)
R('R3', '10k', 'BOOT0', 'GND', 'MCU', lcsc='C25744')
add('JP1', 'Jumper:SolderJumper_2_Open', 'BOOT', 'Jumper:SolderJumper-2_P1.3mm_Open_RoundedPad1.0x1.5mm',
    {'1': 'BOOT0', '2': '+3V3'}, 'MCU', note='bridge with tweezers at plug-in = USB DFU')
add('Y1', 'Device:Crystal_GND24', '8MHz', FP_XTAL, {'1': 'HSE_IN', '3': 'HSE_OUT', '2': 'GND'}, 'MCU',
    mpn='1C208000BC0R', lcsc='C57131', note='QuickSilver F411 expects 8 MHz HSE')
Cap('C12', '15p', 'HSE_IN', 'GND', 'MCU', lcsc='C1548', note='Y1 KDS 1C208000BC0R CL 12 pF: 2*(12-4.5) = 15 pF')
Cap('C13', '15p', 'HSE_OUT', 'GND', 'MCU', lcsc='C1548')
R('R4', '1k', '+3V3', 'LED_A', 'MCU', lcsc='C11702')
add('D7', 'Device:LED', 'LED', 'LED_SMD:LED_0402_1005Metric', {'1': 'LED_K', '2': 'LED_A'}, 'MCU',
    lcsc='C71911', note='status, PC13 low = on')
tp('TP1', '+3V3', 'MCU', value='3V3')
tp('TP2', 'SWDIO', 'MCU')
tp('TP3', 'SWCLK', 'MCU')
tp('TP4', 'NRST', 'MCU')
tp('TP5', 'GND', 'MCU', value='GND')

# ---------------------------------------------------------------- GYRO
add('U3', 'Sensor_Motion:BMI160', 'BMI270', 'Package_LGA:Bosch_LGA-14_3x2.5mm_P0.5mm',
    {'1': 'GYRO_MISO', '2': 'NC', '3': 'NC', '4': 'GYRO_INT', '5': '+3V3', '6': 'GND', '7': 'GND',
     '8': '+3V3', '9': 'NC', '10': 'NC', '11': 'NC', '12': 'GYRO_CS', '13': 'GYRO_SCK', '14': 'GYRO_MOSI'},
    'GYRO', mpn='BMI270', lcsc='C2836813', note='BMI270 on the BMI160 symbol (same pinout)')
Cap('C14', '100n', '+3V3', 'GND', 'GYRO', lcsc=C100N, note='VDD')
Cap('C15', '100n', '+3V3', 'GND', 'GYRO', lcsc=C100N, note='VDDIO')

# ---------------------------------------------------------------- RADIO (TI SWRS040C Fig. 3 refs)
add('U4', 'RF:CC2500', 'CC2500RGPR', 'Package_DFN_QFN:Texas_RGP0020H_VQFN-20-1EP_4x4mm_P0.5mm_EP2.4x2.4mm',
    {'1': 'RX_SCK', '2': 'RX_MISO', '3': 'NC', '4': '+3V3', '5': 'RX_DCOUPL', '6': 'RX_GDO0', '7': 'RX_CS',
     '8': 'RX_XQ1', '9': '+3V3', '10': 'RX_XQ2', '12': 'RF_P', '13': 'RF_N', '16': 'GND',
     '17': 'RX_RBIAS', '18': '+3V3', '20': 'RX_MOSI'},
    'RADIO', mpn='CC2500RGPR', lcsc='C57494', note='AVDD 11/14/15 and GND 19/EP stacked on 9 and 16')
Cap('C51', '100n', 'RX_DCOUPL', 'GND', 'RADIO', lcsc=C100N)
R('R171', '56k 1%', 'RX_RBIAS', 'GND', 'RADIO', lcsc='C23206', fp='Resistor_SMD:R_0603_1608Metric')   # 0603: the Basic 56k (12-18)
add('Y2', 'Device:Crystal_GND24', '26MHz', FP_XTAL, {'1': 'RX_XQ1', '3': 'RX_XQ2', '2': 'GND'}, 'RADIO',
    mpn='NX3225GA-26MHZ', lcsc='C485372')
Cap('C81', '15p', 'RX_XQ1', 'GND', 'RADIO', lcsc='C1548', note='Y2 NX3225GA CL 10 pF; TI CC2500 table gives 15 pF')
Cap('C101', '15p', 'RX_XQ2', 'GND', 'RADIO', lcsc='C1548')
Cap('C16', '100n', '+3V3', 'GND', 'RADIO', lcsc=C100N, note='one at each AVDD/DVDD pin, close')
Cap('C17', '100n', '+3V3', 'GND', 'RADIO', lcsc=C100N)
Cap('C18', '100n', '+3V3', 'GND', 'RADIO', lcsc=C100N)
Cap('C19', '100n', '+3V3', 'GND', 'RADIO', lcsc=C100N)
Cap('C20', '1u', '+3V3', 'GND', 'RADIO', lcsc=C1U)
# balun + LC filter
Cap('C131', '100p', 'RF_N', 'RFN_B', 'RADIO', note='DC block', lcsc='C1546')
Ind('L131', '1.2n', 'RFN_B', 'GND', 'RADIO', lcsc='C77105')
Cap('C132', '1.0p', 'RFN_B', 'RF_BAL', 'RADIO', lcsc='C1550')
Cap('C121', '100p', 'RF_P', 'RFP_B', 'RADIO', note='DC block', lcsc='C1546')
Cap('C122', '1.0p', 'RFP_B', 'GND', 'RADIO', lcsc='C1550')
Ind('L121', '1.2n', 'RFP_B', 'RF_BAL', 'RADIO', lcsc='C77105')
Cap('C123', '1.8p', 'RF_BAL', 'GND', 'RADIO', lcsc='C1553')
Ind('L122', '1.2n', 'RF_BAL', 'RF_FILT', 'RADIO', lcsc='C77105')
Cap('C124', '1.5p', 'RF_FILT', 'GND', 'RADIO', lcsc='C1552')
# antenna pi match (0R through until tuned)
# C21 (RF_FILT spare shunt) dropped 12-18: no room beside Walsin's clearance; L5 is the tuning part
Ind('L5', '6.8n', 'RF_FILT', 'ANT_FEED', 'RADIO', lcsc='C77110', note='Walsin Series 1 match (6.8 nH, LQG15HS6N8J02D); retune on the bench')
# C22 (ANT_FEED shunt) dropped 12-18: Walsin's layout has no shunt and the feed is a 1 mm neck in the clearance
add('AE1', 'Device:Antenna_Chip', 'RFANT3216120A5T', 'Claudecopter:Walsin_RFANT3216120A5T',
    {'1': 'ANT_FEED', '2': 'NC'}, 'RADIO', mpn='RFANT3216120A5T', lcsc='C127629',
    note='2.4 GHz chip antenna; pad 2 and keep-out per Walsin layout')

# ---------------------------------------------------------------- USB-C
add('J3', 'Connector:USB_C_Receptacle_USB2.0_16P', 'USB-C', 'Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12',
    {'A1': 'GND', 'S1': 'GND', 'A4': 'VBUS', 'A5': 'USB_CC1', 'B5': 'USB_CC2',
     'A6': 'USB_DP', 'B6': 'USB_DP', 'A7': 'USB_DM', 'B7': 'USB_DM', 'A8': 'NC', 'B8': 'NC'},
    'USB', mpn='TYPE-C-31-M-12', lcsc='C165948', note='Configurator + DFU; powers the logic, not the motors')
R('R6', '5.1k', 'USB_CC1', 'GND', 'USB', lcsc='C25905')
R('R7', '5.1k', 'USB_CC2', 'GND', 'USB', lcsc='C25905')
add('U5', 'Power_Protection:USBLC6-2SC6', 'USBLC6-2SC6', 'Package_TO_SOT_SMD:SOT-23-6',
    {'1': 'USB_DP', '6': 'USB_DP', '3': 'USB_DM', '4': 'USB_DM', '5': 'VBUS', '2': 'GND'}, 'USB',
    mpn='USBLC6-2SC6', lcsc='C7519')

# ---------------------------------------------------------------- MOTORS (x4, low-side)
for n in range(1, 5):
    blk = 'MOTORS'
    add('J%d' % (n + 3), 'Connector_Generic:Conn_01x02', 'M%d' % n, FP_MOTOR,
        {'1': 'VBAT', '2': 'MOT%d_N' % n}, blk, mpn='1.25mm 2P SMD vertical', lcsc='C43462',
        note='7x16 mm brushed motor' if n == 1 else '')
    add('Q%d' % n, 'Transistor_FET:AO3400A', 'AO3400A', FP_SOT23,
        {'1': 'MOT%d_PWM' % n, '2': 'GND', '3': 'MOT%d_N' % n}, blk, mpn='AO3400A', lcsc='C20917')
    R('R%d' % (7 + n), '100k', 'MOT%d_PWM' % n, 'GND', blk, note='off while booting' if n == 1 else '', lcsc='C25741')
    schottky('D%d' % (n + 2), 'MOT%d_N' % n, 'VBAT', blk, note='flyback' if n == 1 else '')

# ---------------------------------------------------------------- ERC
FLAGS = ['VBAT', 'VBUS', 'VIN', 'GND', 'BAT_N']
POWER_NETS = ('GND', '+3V3')

# ---------------------------------------------------------------- schematic sheet (gen.py)
SCH_BLOCKS = [
    ('POWER', 'POWER',
     '1S LiPo on J1/J2 -> motors direct; Q5 in the BAT- return blocks a reversed pack. D1 (VBAT) and D2 (USB VBUS) OR into VIN -> XC6206 -> +3V3.\n'
     'VBAT / 2 to PB0 for the battery reading.', 170),
    ('MCU', 'STM32F411CEU6',
     'QuickSilver. Pin map = CrazyBee F4 FrSky target. 8 MHz HSE (QuickSilver F411 default).\n'
     'JP1 bridged at plug-in = DFU. SWD on TP1-TP5. LED on PC13, low = on.', 230),
    ('GYRO', 'BMI270 (SPI1)',
     'SPI1 PA5/PA6/PA7, CS PA4, INT1 PA1. Aux and OIS pins left open (Bosch: DNC).', 110),
    ('RADIO', 'CC2500 FrSky RECEIVER (SPI3)',
     'TI SWRS040C Fig. 3 / Table 15 values and refs. SPI3 PB3/PB4/PB5, CS PA15, GDO0 PC14.\n'
     'L5 6.8 nH: Walsin series match, the part to change when tuning. Antenna in Walsin 6x6 mm clearance.', 260),
    ('USB', 'USB-C',
     '5.1k CC pull-downs (sink). USBLC6 ESD. D+ PA12, D- PA11.', 130),
    ('MOTORS', 'BRUSHED MOTOR SWITCHES x4',
     'AO3400A low side driven straight from the MCU, 100k pull-down, 1N5819WS flyback. M1 PB10, M2 PB8, M3 PA3, M4 PB6 (12-18: no TIM1 pins, stock QuickSilver never enables TIM1 outputs).\n'
     'QuickSilver output protocol BRUSHED (32 kHz PWM).', 260),
]
SCH_ROWS = [['POWER', 'MCU', 'GYRO'], ['RADIO', 'USB'], ['MOTORS']]
SCH_TITLE = 'Claudecopter'
SCH_REV = 'A'
SCH_DATE = '2026-12-16'
SCH_COMMENTS = ['Single-board brushed tiny whoop flight controller, inspired by the Eachine E010. Rev A: laid out, never built or tested.',
                'Datasheets: TI CC2500 SWRS040C; Bosch BMI270; ST STM32F411; QuickSilver target hamo-crazybeef4_frsky']
SCH_NOTES = ('RADIO    T16 internal 4-in-1 -> FrSky D16 (or D8) -> CC2500 -> SPI3 -> QuickSilver\n'
             'POWER    1S LiPo 3.0-4.35 V. Motors on VBAT. Logic on VIN (diode-OR with USB) -> 3.3 V.\n'
             'BENCH    1) USB only: Configurator sees it.  2) Bind T16.  3) Props off: motor order and direction.')
