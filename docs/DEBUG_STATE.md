# Stenoboard Ergo — debugging log

As of 2026-10-18. Goal: 28 switches (S1–S28) recognised as a keyboard.
**Status: solved.** Hardware design and firmware config were verified correct from
the start; the failure was one mechanical detail (§16). Kept because it documents
every test that *cannot* prove anything — the expensive part of debugging a PCB.

---

## 1. Physical board = verified design file (proven)

Fabrication: JLCPCB, gerber date 2026-10-01.

Comparison against `keyboard/kicad/stenoboard_ergo.kicad_pcb`:

| Layer | physical | current file | identical coordinates |
|---|---:|---:|---:|
| Drill holes (Excellon) | 246 | 246 | **246 / 246** |
| F.Cu | 297 | 297 | **297 / 297** |
| B.Cu | 248 | 248 | **248 / 248** |
| Edge.Cuts | 16 | 16 | **16 / 16** |

Outline 236.5 × 87.1 mm in both. **No revision mismatch** — the board in hand is
exactly the file whose netlist was checked. (The git commit of the height change is
from 10 Oct, the gerbers from 01 Oct — content is identical anyway.)

---

## 2. Design netlist (parsed from the `.kicad_pcb`, not guessed)

MCU footprint: `U2 = "Library:RPi_PicoW_SMD_TH"` → **Raspberry Pi Pico W**
(important, see §7).

Pico pad → matrix net:

| Pad | Net | QMK pin |
|---:|---|---|
| 2 | Column 0 | GP1 |
| 4 | Column 1 | GP2 |
| 6 | Row 0 | GP4 |
| 12 | Row 1 | GP9 |
| 16 | Column 2 | GP12 |
| 17 | Column 3 | GP13 |
| 19 | Column 4 | GP14 |
| 20 | Row 2 | GP15 |
| 21 | Column 5 | GP16 |
| 22 | Column 6 | GP17 |
| 24 | Column 7 | GP18 |
| 31 | Column 8 | GP26 |
| 32 | Column 9 | GP27 |
| 34 | Column 10 | GP28 |

Example S1:

```
S1 pad1 = Column 0
S1 pad2 = Net-(D1-A)      (diode anode)
D1 pad1 = Row 0           (diode cathode)
D1 pad2 = Net-(D1-A)
```

So: `column → switch → anode → cathode → row`. Diode direction matches
**COL2ROW** (QMK drives the row LOW, reads the columns with pull-ups; current
flows column→row = anode→cathode). **Electrically correct.**

Diode bodies sit on **B.Cu (underside)**, with pad 1 as the cathode. The release placement CSV and final PCB both put D1–D28 on the bottom. S12/D12 follows the same current path.

More verified facts:
- `kicad-cli pcb drc --severity-error`: **0 errors, 0 unconnected pads**
- Matrix net check: 28/28 switches, 28/28 diodes, 14/14 Pico matrix pins PASS
- 28 switch footprints (`ScottoKeebs_Choc:Choc_V1_1.00u`, 5 pads), 28 diodes (`Diode_DO-35`)

---

## 3. Firmware config matches the netlist exactly

File: `~/qmk_firmware/keyboards/stenoboard/keyboard.json`

```
processor: RP2040
bootloader: rp2040
board: GENERIC_RP_RP2040
diode_direction: COL2ROW
matrix_pins.cols: GP1 GP2 GP12 GP13 GP14 GP16 GP17 GP18 GP26 GP27 GP28
matrix_pins.rows: GP4 GP9 GP15
usb: vid 0xFEED pid 0x0000
layout: 28 keys, matrix 3x11
```

All 14 pin assignments match the pad→net table in §2.

Known config flaws (probably not causal, but worth cleaning up):
- `config.h` contains `FORCE_NKRO` — **invalid** in this QMK version, has to be
  `host.default.nkro` in keyboard.json.
- `rules.mk` overrides `BOARD` from keyboard.json (QMK warning).
- `joystick` was set to `false` (backup: `keyboard.json.bak`) because the joystick
  driver produced an ADC/mcuconf build error.
- Duplicate feature definitions in keyboard.json and rules.mk (nkro, console, steno).
- `STENO_ENABLE` + `STENO_PROTOCOL = geminipr` + `VIRTSER_ENABLE` were active although
  irrelevant for this test. Better switched off for diagnostics.

---

## 4. User measurements (ground truth)

Multimeter, continuity mode, board unpowered:

| Measurement | Result |
|---|---|
| S1 pad1 → Pico pad 2 (GP1) | continuity ✓ |
| S1 pad2 → D1 pad2 (anode) | continuity ✓ |
| D1 pad1 (cathode) → Pico pad 6 (GP4) | continuity ✓ |
| Diode D1 forward (top→bottom) | 659 |
| Diode D1 reverse | OL |

→ Anode on top (switch side), cathode at the bottom (row side). Consistent with §2.

**Limitation:** these continuity checks test the copper trace on the PCB. They do
**not** prove that the metal pin of the Pico module is soldered into the holes —
plated through-holes conduct even without a Pico.

---

## 5. USB / host side works

- BOOTSEL: `2e8a:0003`, mount `/dev/sda1`, label `RPI-RP2`
- Firmware runs as `feed:0000 stenoboard stenoboard`
- HID interfaces bind cleanly: `event4` = keyboard, `event6` = mouse,
  `event7` = system control, `event8` = consumer control, `event9` = keyboard
- **HID output is proven**: a test keymap typed letter pairs that arrived on the host
- CDC interface `/dev/ttyACM0` appears (console interface)

---

## 6. What did not work

**Not a single keypress was ever seen as a matrix event.** Not via `matrix_test`
(`S<n> DOWN`), not via raw matrix dumps, not via HID letters.

---

## 7. Invalid tests — do not repeat

1. **LED on GP25.** The footprint is `RPi_PicoW_SMD_TH` → **Pico W**. On the Pico W
   the LED hangs off the CYW43 (`WL_GPIO0`), **GP25 is not the LED**. Every
   LED-based diagnosis (blink codes, steady light) is worthless. User confirms:
   "I don't see anything blinking".
2. **Passive GPIO reader.** All pins as `INPUT_PULLUP`, read only: methodically
   impossible — a keypress cannot change anything because no pin pulls LOW.
3. **Pair scanner with 150 µs settle and `tap_code` inside the scan loop.** Result was
   a dense false-positive net between GP1..22, GP26/27/28 were missing entirely, and
   the GP1↔GP4 connection confirmed by multimeter was **not** found. Cause: `tap_code`
   blocks in the scan loop while the driver pin stays LOW → every later measurement of
   the same pass is corrupted; plus a settle time that was far too short.
   **That result is an artefact of the scanner, not a statement about the PCB.**
4. **`qmk console` / `uprintf`.** Connects but produces no output. Not usable as proof
   (neither positive nor negative).

---

## 8. Environment

```
QMK:      ~/qmk_firmware   (commit 180f394b, 2026-10-16)
toolchain: ~/.local/arm-none-eabi/usr/bin   (unpacked from RPM, no root)
keyboard: ~/qmk_firmware/keyboards/stenoboard/
keymaps:  matrix_test, pin_scan, plover
project:  ~/Projects/stenoboard-ergo/
```

Build:

```bash
cd ~/qmk_firmware
PATH="$HOME/.local/arm-none-eabi/usr/bin:$PATH" make stenoboard:<keymap>
```

Flash:

```bash
# BOOTSEL: unplug USB, hold BOOTSEL, plug in
udisksctl mount -b /dev/sda1
cp ~/qmk_firmware/.build/stenoboard_<keymap>.uf2 /run/media/$USER/RPI-RP2/
```

Notes: the mount sometimes needs several attempts; `cp` only once the directory
exists. The UF2 has to go to the root of the mount.

---

## 9. Systematic plan that was followed

1. **Bare-metal test without QMK** (highest priority): own Pico-SDK firmware, output
   via USB-CDC `stdio` (not the QMK console), no keyboard output in the measurement
   path.
2. **Voltage measurement while running** (strongest multimeter test): row 0 (GP4) has
   to cycle to ~0 V, column 0 (GP1) sits at ~3.3 V and drops to ~0.6–1.5 V when S1 is
   pressed. (Not continuity mode — that says nothing on a powered circuit.)
3. **Clarify the Pico ↔ PCB solder joints.** Check the metal pin of the Pico module,
   not the plated hole. Directly soldered or in a socket? A socket contact is a
   frequent cause of exactly this failure mode.
4. **Switch on S1.** Is a Choc switch actually seated? Hotswap contacts are a common
   culprit.
5. **Only then continue with firmware.**

---

## 10. Open questions that remained (all answered in §16)

1. Are all 14 Pico matrix pins soldered, or only some?
2. Pico soldered directly, or in sockets/headers?
3. Is a switch installed in S1, and is it seated?
4. Is it a **Pico W** or a normal Pico? (Footprint says Pico W)

---

## 11. Already ruled out before the decisive test

- Wrong diode direction (measured electrically and checked against COL2ROW)
- Wrong pin assignment in the firmware (14/14 checked against the netlist)
- PCB design error (DRC 0 errors, 0 unconnected, net topology 28/28 PASS)
- Different board revision (246/246 drill hits, all copper coordinates identical)
- USB/HID defect (HID interfaces bind, output provably arrived)

---

## 12. 2026-10-18, ~07:33 — heartbeat proven

Firmware `stenoboard_diag` (own GPIO scan, `CUSTOM_MATRIX=lite`, bypassing QMK's
`matrix.c`) typed three keys by itself 2 s after boot.

Measured on the host (`/dev/input/by-id/*stenoboard*-event-kbd`):

```
07:32:58 KEY KEY_0     value=1   raw 00 00 27 00 00 00 00 00
07:32:59 KEY KEY_ENTER value=1   raw 00 00 28 00 00 00 00 00
07:33:00 KEY KEY_ESC   value=1   raw 00 00 29 00 00 00 00 00
```

This proves: USB enumeration, HID report descriptor, keymap, main loop, debounce and
the whole QMK stack work. (`KC_0+1` = `KC_ENTER`, `KC_0+2` = `KC_ESCAPE`, hence the
codes 0x27/0x28/0x29.)

**Not** proven: the matrix. S1 produced not a single event under `steno`,
`matrix_test` or `diag`.

---

## 13. Remaining cause and decisive test

Only two mechanical causes are left:

1. The Pico pin is not soldered (or cold) / sits in a header without contact.
2. No Choc switch is seated on S1, or the hotswap contact does not close.

The continuity test in §11 only proves the PCB copper — the plated through-holes
conduct even without a Pico.

**Decisive test (10 s, no soldering):** with the Pico seated and powered, short the
two Pico pins **GP4 and GP1 directly with tweezers** (switch and diode fully
bypassed).

- An `a` appears → the pins are connected; the fault is the switch/diode/hotswap.
- Nothing appears → the Pico pin is not connected (solder joint or header).

Cross-check with the multimeter while powered (not continuity): GP4 has to cycle to
~0 V, GP1 has to drop from 3.3 V to ~0.6–1.5 V when S1 is pressed.

---

## 14. Firmware that works

`keymaps/steno` — 28 keys, no joystick/steno/console output:

```
row 0: a b c d e   f g h i j k
row 1: l m n o p   q r s t u v
row 2:       w x y   z 1 2
```

Build: `qmk compile -kb stenoboard -km steno` (toolchain: ARM GNU 13.3.rel1 in
`~/.local/opt/arm-gnu-toolchain-13.3.rel1-x86_64-arm-none-eabi/bin`).

---

## 15. Final diagnosis 2026-10-18, 07:47 — hardware, not firmware

Test setup: `keymaps/diag4`, own GPIO scan without QMK `matrix.c`, **both diode
polarities** (COL2ROW *and* ROW2COL), all 3 rows × 11 columns.

Proof that the test was valid:

```
07:47:00 KEY F13  raw=0000680000000000   <- boot marker of the firmware
07:47:00 KEY F14  raw=0000690000000000
07:47:01 KEY F15  raw=00006a0000000000
```

Then S1 pressed → **not a single event**.

Ruled out by this:

| Cause | Why ruled out |
|---|---|
| Firmware / QMK config | scan runs directly on GPIO, without `matrix.c` |
| USB / HID | F13–F15 arrived on the host |
| Keymap / main loop | the marker was typed |
| Diode direction | both polarities scanned |
| Row/column pin assignment | all 33 combinations scanned |
| Short to GND/VCC | would have produced permanent keypresses, did not |

**Remaining cause: no electrical connection between Pico pins and PCB.**

### Decisive test (multimeter, 30 s)

Continuity between the **Pico metal pin GP1 (pin 2)** and the **PCB pad/eyelet right
next to it** (or the S1 pad).

- Beeps → the Pico is connected, the fault is the switch/hotswap contact.
- Does not beep → solder joint/header. That is the fault.

Same for **GP4 (pin 6)**.

---

## 16. SOLVED 2026-10-18, 10:20 — the board is a keyboard

**Cause: the Pico was not connected to the PCB.** After soldering the 14 matrix pins
the board works as an HID keyboard.

Firmware `keymaps/steno` flashed, device enumerates as `feed:0000 stenoboard
stenoboard`. The user typed on the board; the GUI (`tools/steno_keys.py`, port 8766)
logged real matrix events:

```
10:20:52 down 1   (S1  -> a)
10:20:52 down 12  (S12 -> l)
```

99 keypresses, S1 ×49 and S12 ×50 — the output appeared as text in the chat. The whole
chain is proven: switch → diode → GPIO → QMK → USB HID → host.

### Result: 27 of 28 keys

Missing: **S8** (key `H`). Per the netlist S8 is on
`Column 7 (GP18) — S8 — D8 — Row 0 (GP4)`. Column 7 and row 0 are proven healthy by
S19/S28 and S1–S7/S9–S11. So the fault is local: switch S8, diode D8, or one of the
two solder joints.

---

## 17. End state 2026-10-18, 11:31 — 28/28, board finished

After soldering the 14 matrix pins and reseating the Pico: **27 of 28 keys work.**
Only S8 (key `H`) failed.

### S8 — switch defective, proven electrically

| Test | Result | Conclusion |
|---|---|---|
| S8 pad 2 → D8 → row 0 | continuity ok | trace + diode healthy |
| S8 switch pins bridged | `H` arrives | the whole copper path is healthy |
| S8 switch pressed | nothing | contact inside the switch does not close |

**Cause: bridged at the wrong place.** The S8 footprint has five holes, only two
conduct:

| Hole | Position (rel. S8) | Net |
|---|---|---|
| pad 1 | (0, −5.9) | Column 7 |
| pad 2 | (5, −3.8) | D8 anode |
| leg ×3 | (−5.5,0) (0,0) (5.5,0) | no copper (np_thru_hole) |

The three legs in the horizontal row are non-plated plastic legs. Bridging there
bridges nothing. After bridging **pad 1 to the D8 anode** (the path that already
worked) `H` arrived: S8 registers, 28/28.

### Two false leads, both refuted

**"a" and "l" at the same time (46×) at 10:33 and 10:52.**
Both share `Column 0 = GP1`. Looked like a short to ground, but was none: the `stuck`
firmware reads all 26 GPIOs with pull-up and finds **no** LOW — the board is
electrically clean at rest. No permanent short.

**Diode test from GND to GP0/GP1.** Shows continuity in one direction for *every*
GPIO — that is the internal ESD diode of the RP2040, not a solder bridge. This test
can never prove a bridge.

**Consequence:** search for ground faults with the `stuck` firmware, not with the
multimeter's diode test.

### Important board finding

All GND pads of the Pico carry the net name `unconnected-(U2-GND-PadX)`.
There is **no GND copper** on the board — the matrix runs exclusively over GPIOs
(GPIO → diode → switch → GPIO). A ground fault can therefore only occur directly
between two Pico pins, never through the board.

### Tools (kept in the repo)

| File | Purpose |
|---|---|
| `keymaps/steno` | production firmware, 28 keys |
| `keymaps/stuck` | finds GPIOs shorted to ground, no multimeter needed |
| `tools/steno_keys.py` | live GUI, 28 keys, port 8766, understands boot and NKRO reports |
| `tools/steno_live.py` | pin/self-test GUI, port 8765 |
