<h1 align="center">stenoboard ergo</h1>

<picture>
  <source media="(prefers-reduced-motion: no-preference)" srcset="docs/spin.gif">
  <img src="docs/stenoboard.webp" width="100%" alt="The bare PCB with a Raspberry Pi Pico mounted between the two banks of switch footprints.">
</picture>

I built this stenotype keyboard for [Plover](https://www.openstenoproject.org/plover/). I used measurements from multiple hands and positions with a touch screen to place the keys. The first problem was that two fingers can sit closer together than two keycaps can.

[Build this keyboard](docs/build.md) &nbsp;·&nbsp; [v1.0.0 release](https://github.com/liamlangedev/stenoboard-ergo/releases/tag/v1.0.0) &nbsp;·&nbsp; [BOM](keyboard/production/bom.csv) &nbsp;·&nbsp; [Gerber ZIP](keyboard/production/gerber_ergo.zip) &nbsp;·&nbsp; [Firmware UF2](firmware/stenoboard_plover.uf2)

## Writing cat in one stroke

Press the left `K`, the thumb key `A` and the **right** `T` together. Release all three. The Pico sends one stroke, `KAT`, over USB. Plover looks it up in your dictionary and types *cat*.

![Plover layout with K (S13), A (S24) and right T (S10) highlighted. The thumb keys are FN, A, O on the left and E, U, # on the right.](docs/kat.svg)

The small labels match the switch numbers on the PCB. The [QMK keymap](firmware/keymaps/plover/keymap.c) follows The Uni, with `#` in the top left and `FN` under the left thumb. `FN` has its own bit in the Gemini PR packet, so a command can travel with a stroke. There's a second `#` under the right thumb.

## Why the rows bend

The ring and middle fingertips were 15.5 mm apart. A Choc keycap is 17.5 mm wide. If I'd put the switches exactly under those fingertips, the caps would have overlapped by 2 mm.

![Left: the T and P caps overlap at 15.5 mm centre spacing. Right: the 19 mm switch spacing leaves 1.5 mm between the caps.](docs/spacing.webp)

I kept the vertical offsets. The ring finger sits 1.1 mm ahead of the middle finger, while the index and little fingers sit 8.8 mm behind it. Most columns are 19 mm apart. The last two on the right are closer, so check that the `T` and `D` caps can move independently.

The Pico set the distance between the hands. At 96 mm between the middle fingers, the controller ran into the right asterisk column. Moving the middle fingers to 120 mm apart left 44 mm between the asterisk columns for the Pico and the nearby diodes.

<details>
<summary>Thumb angles, board dimensions and copper layers</summary>

Each bank of three thumb keys turns 3° inward. At 6°, the clearance estimate for `S23` and `S24` fell to 0.13 mm. KiCad's electrical checks won't tell you when the caps rub, so check the [physical layout](docs/layout_light.png) before changing the angle.

The two main rows are 18 mm apart. Trimming the outline around the thumb keys brought the board down from 253.6 × 114.2 mm to 236.5 × 87.1 mm. The PCB has two copper layers, three vias and no ground pour.

[Front copper](docs/board_front.png) · [Back copper](docs/board_back.png) · [Switch and diode positions](keyboard/production/ergo/positions.csv)

</details>

## The prototype

<p align="center">
  <img src="docs/it-works.jpg" width="420" alt="The taped-up prototype below a bare PCB, with an “it works” sticker."><br>
  <sub>dont mind the aesthetic assembly</sub>
</p>

All 28 keys work.

## Build this keyboard

The build guide covers PCB ordering, diode polarity, controller orientation, soldering order, all 28 individual-key checks and the first Plover stroke. It includes the real prototype photograph, pad views and the matrix pin table.

[Follow the build guide](docs/build.md).

## Parts list

Use the canonical CSV for quantities, manufacturer part numbers, supplier links and pack sizes.

[Download the BOM](keyboard/production/bom.csv).

## v1.0.0 files

| File | Purpose |
|---|---|
| [Gerber ZIP](keyboard/production/gerber_ergo.zip) | Order the two-layer, 1.6 mm Ergo PCB |
| [Plover UF2](firmware/stenoboard_plover.uf2) | Flash the ready-to-use Gemini PR firmware |
| [Switch-test UF2](firmware/stenoboard_steno.uf2) | Check S1–S28 as ordinary keyboard input |
| [KiCad project ZIP](keyboard/production/stenoboard-ergo-v1-kicad.zip) | Edit the release hardware with KiCad 10 or newer |
| [KiCad DRC report](keyboard/production/stenoboard-ergo-v1-drc.rpt) | Inspect the electrical checks and silkscreen warnings |
| [SHA256 checksums](keyboard/production/SHA256SUMS) | Verify the downloaded release assets |

The release page attaches these files and the BOM for direct download. Diode bodies go on the underside, with the cathode band at square pad 1. Switches and the Pico go on the top.

[Open the release](https://github.com/liamlangedev/stenoboard-ergo/releases/tag/v1.0.0).

## Plover setup

1. Download [stenoboard_plover.uf2](firmware/stenoboard_plover.uf2). Hold **BOOTSEL** on the Pico while plugging in the USB cable.
2. Copy the UF2 to `RPI-RP2`. The drive disappears when the Pico restarts. On Linux, `bash firmware/flash.sh` can handle the copy from a local checkout.
3. In Plover, choose **Gemini PR** as the machine, select the board's serial port and enable output.
4. Open Plover's paper tape and try [the first stroke](#writing-cat-in-one-stroke). If the tape shows `KAT` but the text differs, check which dictionaries are active.

<details>
<summary>Build the firmware from source</summary>

The firmware README records the QMK source, toolchain and commands used for the release images.

[Build the firmware from source](firmware/readme.md).

</details>

<details>
<summary>Test the switches without Plover</summary>

Flash the [switch-test UF2](firmware/stenoboard_steno.uf2) through BOOTSEL. The [steno test keymap](firmware/keymaps/steno/keymap.c) gives each switch a distinct character. The [build guide](docs/build.md#check-all-28-switches) lists the expected output.

On Linux, run `python3 tools/steno_keys.py` from this repository and open `http://127.0.0.1:8766/`. The [switch viewer](tools/steno_keys.py) needs read access to the board's `hidraw` device. The [Tk viewer](tools/stenotest.py) uses input events instead.

If a pin appears stuck low, flash the [stuck keymap](firmware/keymaps/stuck/keymap.c) and run `python3 tools/steno_live.py` for the [GPIO dashboard](tools/steno_live.py) on port 8765. A one-way diode reading between a GPIO and ground can come from the RP2040's internal protection diode.

Restore the `plover` UF2 when you're done.

</details>

<details>
<summary>Matrix pins and PCB regeneration</summary>

The [matrix](firmware/keyboard.json) uses 28 of 33 positions, with `COL2ROW` diodes. Rows run to `GP4`, `GP9`, `GP15`. Columns run to `GP1`, `GP2`, `GP12`, `GP13`, `GP14`, `GP16`, `GP17`, `GP18`, `GP26`, `GP27`, `GP28`, in that order.

Edit the [geometry parameters](tools/ergo_transform.py) to change the stagger, spacing or thumb angles. The [routing script](tools/route.sh) starts from [the original PCB](keyboard/kicad/steno.kicad_pcb) and **overwrites the routed Ergo board**. Save any manual edits first.

The script needs KiCad's `pcbnew` Python module, `kicad-cli`, Java and [freerouting](https://github.com/freerouting/freerouting) at `~/.cache/lapwing/freerouting-2.2.4.jar`.

```sh
bash tools/route.sh
```

Review `/tmp/ergo_route/drc.rpt` before exporting new Gerbers. [render_board.py](tools/render_board.py) redraws the copper views and [layout_map.py](tools/layout_map.py) generates the dimensioned layout and pitch comparisons.

</details>
