# Build Stenoboard Ergo

Build the 28-key board from the v1.0.0 release, solder the through-hole components and connect it to Plover over USB. The finished PCB measures 236.5 × 87.1 mm.

[Download v1.0.0](https://github.com/liamlangedev/stenoboard-ergo/releases/tag/v1.0.0) · [Canonical BOM](../keyboard/production/bom.csv) · [Firmware source and build instructions](../firmware/readme.md)

## Get the parts and files

The [canonical BOM](../keyboard/production/bom.csv) specifies quantities, part numbers, pack sizes and sources. It uses a Pico H, Choc v1 Pro Red switches, narrow ChocFox CFX 1u caps and axial 1N4148 diodes. A build using this exact set of parts has not yet been tested on the bench.

Download these assets from the release into one directory.

| File | Use |
|---|---|
| `gerber_ergo.zip` | Upload to the PCB manufacturer |
| `bom.csv` | Order the parts |
| `stenoboard_plover.uf2` | Run Plover with Gemini PR |
| `stenoboard_steno.uf2` | Check each switch using ordinary keyboard input |
| `stenoboard-ergo-v1-kicad.zip` | Open the editable hardware project |
| `stenoboard-ergo-v1-drc.rpt` | Review the design-rule checks and silkscreen warnings |
| `SHA256SUMS` | Check the downloaded files |

On Linux, run this in the download directory. Download every file listed in the checksum file before checking it.

```sh
sha256sum -c SHA256SUMS
```

Order one FR4 PCB from `gerber_ergo.zip`, with **2 copper layers and 1.6 mm thickness**. Check that the manufacturer's preview shows the thumb-key extension, all plated switch/diode/controller holes and the 236.5 × 87.1 mm outline. Solder mask colour and surface finish can follow your manufacturer's normal options. The supplied placement CSV is a reference for hand assembly.

Have a soldering iron, electronics solder, flux, flush cutters, tweezers and a multimeter ready. Use a nonconductive work surface. Disconnect USB while fitting, soldering or measuring continuity.

## Orient the board

Hold the board with the six thumb keys closest to you. The switches and controller go on the top. The diode bodies go on the underside. Each diode's black band goes to **square pad 1**, the cathode connected to a matrix row. Follow the pad shape at each footprint, including the rotated thumb diodes.

The Pico's components and BOOTSEL button face up. Its USB connector faces the straight rear edge, away from the thumb keys. From the top in this orientation, Pico pin 1 (`GP0`) is at the upper left and pin 40 (`VBUS`) is at the upper right.

[Front copper and pad view](board_front.png) · [Underside copper and pad view](board_back.png) · [Component placement](../keyboard/production/ergo/positions.csv)

## Assembly order

### Check the controller over USB

Before soldering it into the carrier, hold BOOTSEL on the Pico H while connecting its Micro-B data cable. The `RPI-RP2` drive should appear. Copy `stenoboard_steno.uf2` onto that drive. It restarts as a USB keyboard. Disconnect it before assembly.

### Fit D1–D28

Bend the axial diode leads to the 7.62 mm footprint pitch. Insert each body on the underside, with its band at square pad 1. Slightly splay the leads to retain the diode, solder from the top and trim the protruding leads. Check all 28 polarities before fitting the switches.

In diode-test mode, red on the anode at pad 2 and black on the cathode at pad 1 should give a forward reading. Reverse the probes for an open reading. The prototype log records a forward display of `659` and reverse `OL` for D1. Meter display units and in-circuit parallel paths affect the reading.

### Solder U2

Dry-fit the Pico H's two rows of 20 factory-fitted male header pins into U2. Check both rows sit straight and the USB plug clears the PCB edge. Tack two diagonally opposite header pins, recheck alignment, then solder the remaining header tails to the carrier PCB. The separate SWD debug connector is unused.

The 14 matrix GPIOs need a continuous electrical connection through both the module/header joint and the header/carrier joint. Check from the actual metal controller pin to the destination pad with USB unplugged. The first prototype started registering keys after these joints were soldered.

| Matrix signal | Pico GPIO | Pico physical pin |
|---|---|---|
| Row 0 | GP4 | 6 |
| Row 1 | GP9 | 12 |
| Row 2 | GP15 | 20 |
| Column 0 | GP1 | 2 |
| Column 1 | GP2 | 4 |
| Column 2 | GP12 | 16 |
| Column 3 | GP13 | 17 |
| Column 4 | GP14 | 19 |
| Column 5 | GP16 | 21 |
| Column 6 | GP17 | 22 |
| Column 7 | GP18 | 24 |
| Column 8 | GP26 | 31 |
| Column 9 | GP27 | 32 |
| Column 10 | GP28 | 34 |

### Fit S1–S28

Seat each Choc v1 switch on the top. Each switch has **two electrical contacts** and three plastic locating legs. Solder the two plated electrical pads per switch.

Tack one electrical pin, check the switch sits flat, then solder its second pin. Work across the two main rows and then the thumbs. Press on the caps and check travel. The straight rightmost pairs (S10/S11 and S21/S22) have 17.5 mm centre spacing. The 16.5 mm caps in the BOM leave a nominal 1 mm gap there. Check that each cap moves independently at both outer pairs and across the angled thumb clusters.

### Inspect and support the underside

Check diode polarity, solder bridges and unsoldered pins under magnification. Trim sharp or long leads. Fit the six insulating feet on clear underside areas, with support under both key banks and near the thumb extension. Check that diode bodies and solder joints clear the desk and that the PCB stays supported when pressing the outer keys.

## Check all 28 switches

Connect the board with `stenoboard_steno.uf2` installed. Open an empty text editor and press each physical switch once in order. This keymap produces ordinary keyboard input.

| Physical keys | Expected output with a US host layout |
|---|---|
| S1–S11, top row from left | `abcdefghijk` |
| S12–S22, lower row from left | `lmnopqrstuv` |
| S23–S28, thumbs from left | `wxyz12` |

Host keyboard layout affects the printed characters. Compare physical key events or temporarily select a US layout when checking this table. Press and release neighbouring keys together too, and check that both releases register.

For a numbered live view on Linux, run the existing viewer from a repository checkout and open its local address. It needs read access to the keyboard's `hidraw` device.

```sh
python3 tools/steno_keys.py
```

Open `http://127.0.0.1:8766/`. Check that S1–S28 each light on press and clear on release.

### If a switch fails

| Symptom | Check |
|---|---|
| USB drive never appears | Hold BOOTSEL while reconnecting, then check the data cable and USB port |
| Keyboard enumerates but every switch is silent | Check the controller header solder joints from actual module metal to carrier pads |
| One key fails | Check its switch contacts, diode polarity and both solder joints |
| A whole row or column fails | Check the corresponding Pico joint using the pin table above |
| A cap catches its neighbour | Recheck cap dimensions and seating, especially the right edge and thumbs |

For S8, the two electrical pads are above the row of three plastic locating holes. The board log records that bridging the plastic holes initially produced a misleading result. Use the numbered plated pads when tracing a switch. The matrix current path is column → switch → diode anode → diode cathode → row.

[Read the prototype's continuity measurements and debugging record](DEBUG_STATE.md).

## Install Plover firmware

1. Disconnect USB, hold BOOTSEL and reconnect.
2. Copy `stenoboard_plover.uf2` onto `RPI-RP2`. The drive disappears during restart.
3. Open Plover and select **Gemini PR** as the machine.
4. Select the board's serial port. On Linux it normally appears as `/dev/ttyACM*`. On Windows it appears as a COM port, and on macOS as `/dev/cu.usbmodem*`.
5. Enable Plover output and open its paper tape.
6. Press S13 (`K`), S24 (`A`) and S10 (right `T`) together, then release them. The paper tape should show `KAT`. With the matching English dictionary enabled, the text output is `cat`.

If `KAT` reaches the paper tape, the complete keyboard-to-Plover stroke has arrived. Text translation follows the active Plover dictionaries. Select a serial device you can access and close other applications holding that port if Plover cannot connect.

The Linux helper `bash firmware/flash.sh` performs the UF2 copy from a checkout. Its optional first argument selects the diagnostic UF2.

```sh
bash firmware/flash.sh firmware/stenoboard_steno.uf2
bash firmware/flash.sh firmware/stenoboard_plover.uf2
```

Enter BOOTSEL separately before each invocation. Complete the individual-key check before restoring the Plover image.

## Prototype and design evidence

![Real assembled prototype below a bare Stenoboard Ergo PCB, showing the keycaps and controller orientation.](it-works.jpg)

The prototype logged 28/28 working keys. Its Pico-format RP2040 module uses USB-C. The BOM's official Pico H uses Micro-B and comes with factory-fitted headers. The same photograph shows both the bare PCB and the assembled prototype.

The layout came from fingertip measurements from multiple hands and positions on a touch screen. Keycap clearance, switch placement and controller clearance determined the final spacing. The 3° thumb angles and 120 mm middle-finger spacing are documented in the project drawings.

[Dimensioned layout](layout_light.png) · [Pitch comparison](pitch_light.png) · [Layout measurements](ergebnis.html) · [Thumb-angle study](daumen_winkel.html)

## Edit the hardware

Extract `stenoboard-ergo-v1-kicad.zip` and open `stenoboard_ergo.kicad_pro` in KiCad 10 or newer. The package includes the PCB, matching electrical schematic, local libraries and design-rule report. Order boards from the release's Gerber ZIP. KiCad 10.0.8 found no errors, unconnected items or schematic parity issues. The remaining 22 warnings concern silkscreen overlaps or clipping.

For geometry regeneration, the root README documents the existing transform and routing tools. Those tools overwrite the routed Ergo board, so save manual board edits before running them.
