# stenoboard — QMK keyboard definition

28-key stenotype board for the RP2040 (Raspberry Pi Pico / Pico W).
Hardware: [stenoboard-ergo](../README.md).

Copy this directory to `~/qmk_firmware/keyboards/stenoboard/` and build:

```bash
qmk compile -kb stenoboard -km plover    # Plover steno, Gemini PR
qmk flash   -kb stenoboard -km plover
```

Other keymaps: `steno` (28 keys → a…v, w x y z 1 2, for wiring tests),
`stuck` (reports GPIOs shorted to ground).

`firmware/flash.sh` is the no-QMK way: it waits for the `RPI-RP2` drive, copies
`stenoboard_plover.uf2` and waits for the board to come back as `/dev/ttyACM*`.

## Bootloader

1. **Double-tap reset** on the board (`RP2040_BOOTLOADER_DOUBLE_TAP_RESET`)
2. **Hold BOOTSEL** while plugging in USB
3. **`QK_BOOT` keycode** in the keymap, if present

See [QMK flashing](https://docs.qmk.fm/newbs_flashing) for the general workflow.
