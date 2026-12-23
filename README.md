# Claudecopter

> **Untested. Nothing here has been built.** No board has been manufactured, nothing has been powered up, the frame has not been printed and the firmware target has never run on hardware. It has not flown. The design passes KiCad's ERC and DRC, which says nothing about whether it works. If you build it, expect to find mistakes, and treat the LiPo battery and props with care.

A single-board brushed tiny whoop flight controller (65 mm class), inspired by the discontinued Eachine E010 board (not a drop-in replacement: it was designed around the frame in `frame/` and has not been checked against an E010), with an optional camera board and a printed frame. Designed by The Key & Cable Company with Claude.

![Board, top](images/board_top.png)

## What it is

- STM32F411CEU6, BMI270 gyro, CC2500 receiver (FrSky D8/D16), USB-C
- Four brushed motor outputs (AO3400A FETs, JST 1.25 mm plugs), 1S LiPo
- Reverse-polarity guard: N-channel MOSFET (CSD13202Q2) in the battery return
- Plus-shaped 4-layer board, 0.8 mm, 42 x 45 mm, parts on both sides, 25.5 mm whoop mounting holes
- Firmware: [QuickSilver](https://github.com/BossHobby/QUICKSILVER), with the target in `firmware/claudecopter.yaml`
- Camera board: 2 layers, takes a bought all-in-one analog whoop camera/VTX, sits on the same screws, has a 5 V boost

## Files

| Path | Contents |
|---|---|
| `claudecopter.kicad_*`, `claudecopter.pdf`, `BOM.csv` | Flight controller (KiCad 9) |
| `camera/` | Camera board |
| `fab/`, `camera/fab/` | Gerbers, BOM and placement files in JLCPCB's format (part rotations already corrected for JLC) |
| `frame/` | OpenSCAD source and STLs: frame, light frame, motor clamp fit coupon |
| `generator/` | Scripts that drew the schematics and laid out the boards |
| `firmware/` | QuickSilver target |

The `.kicad_pcb` files are the source of truth. Some finishing work on the flight controller was done by hand after routing, so rerunning the scripts in `generator/` will not reproduce it exactly. Rerunning them also overwrites the boards and fab files.

## Not verified

Check these before ordering:

- **Motor current** was assumed at 6 A peak (about 1.5 A per motor), with no published figure to back it. The reverse-polarity MOSFET (Q5) was sized on that.
- **Reverse-polarity protection** is untested. It also has a limit: swap a good pack for a reversed one within a moment and Q5 can still be on, conducting briefly.
- **Motor plug polarity** (J4-J7, C43462) against a real motor lead. The footprint follows the maker's drawing, which has no pin numbers.
- **RF.** The balun and filter are hand laid out, not copied from TI's CC2500 reference layout. The antenna match (L5, 6.8 nH) comes from Walsin's numbers for their own test board and has not been tuned on this one.
- **Radio binding.** Never tried with any transmitter.
- **Firmware target.** Not schema-checked. Gyro orientation and battery voltage scale need setting on the bench. QuickSilver has no Bayang support.
- **Vias in U2's thermal pad** are plugged in the quoted build, not filled and capped.
- **3.3 V rail** (XC6206) sag on a tired battery.
- **Camera board:** the TPS61023 and inductor land patterns are KiCad stock footprints not checked against the datasheets; boost stability, filtering and current draw are unmeasured; its mechanical fit comes from CAD only. Stacking it needs four 2 mm spacers and M1.4 x 6 screws (not yet chosen), and no camera cradle has been drawn.
- **Frame:** motor clamp fit, prop height, USB-C plug clearance and battery fit are all unchecked. Print the coupon first. Motors assumed: 7 x 16 mm brushed with 31 mm props.

## License

- Hardware (boards, frame, fabrication files): CERN-OHL-S-2.0, see `LICENSE-HARDWARE`.
- Code (`generator/`): GPL-3.0, see `LICENSE`.
- `firmware/claudecopter.yaml`: the pin map is cut down from the CrazyBee F4 FrSky target in [BossHobby/Targets](https://github.com/BossHobby/Targets), which states no license, so it is not covered by the licenses here.

Copyright © 2026 Greg Miller / The Key & Cable Company.
Source location: https://github.com/keyandcableco/claudecopter

The Key & Cable name and logo are not covered by these licenses. Footprints and symbols from KiCad's standard libraries remain under KiCad's library license.
