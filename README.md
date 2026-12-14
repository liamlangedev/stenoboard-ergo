<picture>
  <source media="(prefers-reduced-motion: no-preference)" srcset="docs/assembly.webp">
  <img src="docs/stenoboard.webp" width="100%" alt="Stenoboard Ergo. A 3D illustration of the 28-key board with four orange asterisk keys flanking a Raspberry Pi Pico.">
</picture>

**Stenoboard Ergo** is a 28-key stenotype keyboard for [Plover](https://www.openstenoproject.org/plover/). I used measurements from 12 hands to place the keys. The first snag was that two fingers can sit closer together than two keycaps can.

[Gerber ZIP](keyboard/production/gerber_ergo.zip) &nbsp;·&nbsp; [KiCad board](keyboard/kicad/stenoboard_ergo.kicad_pcb) &nbsp;·&nbsp; [Firmware UF2](firmware/stenoboard_plover.uf2) &nbsp;·&nbsp; [Parts list](#parts-list) &nbsp;·&nbsp; [Plover setup](#plover-setup)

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

![A bare PCB and the taped-up working prototype with black keycaps. The sticker says “it works”. Caption: “dont mind the aesthetic assembly”.](docs/prototype.webp)

I got a perfect continuity reading across a Pico mounting hole. The Pico wasn't soldered to it. I'd tested the plating inside the hole.

Once the 14 matrix pins were soldered, 27 keys worked. The last one, `S8`, registered when I bridged its two electrical contacts. The other three holes in a Choc footprint just hold the switch in place. The [bench log](docs/DEBUG_STATE.md) has the measurements and the false starts.

## Parts list

| Qty | Part |
|---:|---|
| 1 | [Ergo PCB](keyboard/production/gerber_ergo.zip), 2 layers, 1.6 mm thick |
| 1 | Raspberry Pi Pico or Pico W (RP2040) |
| 28 | Kailh Choc v1 switches |
| 28 | Choc 1u keycaps, 17.5 × 16.5 mm |
| 28 | 1N4148 diodes, DO-35 |

Use `gerber_ergo.zip` for this layout. The adjacent `gerber.zip` is for the original board. The [placement file](keyboard/production/ergo/positions.csv) puts the diodes on the back and the switches and Pico on the front.

## Plover setup

1. Download [stenoboard_plover.uf2](firmware/stenoboard_plover.uf2). Hold **BOOTSEL** on the Pico while plugging in the USB cable.
2. Copy the UF2 to `RPI-RP2`. The drive disappears when the Pico restarts. On Linux, `bash firmware/flash.sh` can handle the copy from a local checkout.
3. In Plover, choose **Gemini PR** as the machine, select the board's serial port and enable output.
4. Open Plover's paper tape and try [the first stroke](#writing-cat-in-one-stroke). If the tape shows `KAT` but the text differs, check which dictionaries are active.

<details>
<summary>Build the firmware from source</summary>

With [QMK set up](https://docs.qmk.fm/newbs_getting_started), copy this repo's [firmware directory](firmware/) to `~/qmk_firmware/keyboards/stenoboard/`. From the QMK checkout, run:

```sh
qmk compile -kb stenoboard -km plover
qmk flash -kb stenoboard -km plover
```

When QMK asks for the bootloader, hold BOOTSEL while reconnecting USB. With this firmware installed you can also double-tap reset if your controller has a reset button.

</details>

<details>
<summary>Test the switches without Plover</summary>

The [steno test keymap](firmware/keymaps/steno/keymap.c) gives each switch a distinct character. Flash it from the QMK checkout with `qmk flash -kb stenoboard -km steno`.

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
