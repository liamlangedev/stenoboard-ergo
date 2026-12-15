# stenoboard — QMK keyboard definition

28-key stenotype board for the RP2040 (Raspberry Pi Pico / Pico W).
Hardware: [stenoboard-ergo](../README.md).

## Keymaps

`plover` is the release map. It emits Gemini PR packets and places `FN` at
the lower-left thumb position. `STN_FN` is QMK's Gemini slot 0 key. It is
sent in the same six-byte stroke as the other keys, so host software can use
it as a command key. The two `#` keys remain at the upper-left and
lower-right positions.

`steno` emits `a` through `v`, then `w x y z 1 2`, one value per switch. Use
it to check every switch without Plover. `stuck` reports GPIOs that remain
shorted to ground and is intended for electrical diagnosis.

## Reproducible build

The release UF2s were built from [QMK commit `180f394b`](https://github.com/qmk/qmk_firmware/tree/180f394b489c238cb231c2bf8b080262155e03c0)
with the keyboard sources in this directory and the following QMK submodule revisions.
See [QMK's GPLv2 license](https://github.com/qmk/qmk_firmware/blob/180f394b489c238cb231c2bf8b080262155e03c0/license_GPLv2.md).

```text
ChibiOS       6170ddf92d55be54c89b708d1882eea229edeb2c
ChibiOS-Contrib 5a9ad82b6ba4f649cdb800e8c2bbc9be2d3ce767
pico-sdk      d0c5cac430cc955b65efa0e899748853d9a80928
LUFA          549b97320d515bfca2f95c145a67bd13be968faa
printf        c2e3b4e10d281e7f0f694d3ecbd9f320977288cc
```

The compiler was Arm GNU Toolchain 13.3.Rel1 for x86_64 Linux. Its archive
SHA-256 is
`95c011cee430e64dd6087c75c800f04b9c49832cc1000127a92a97f9c8d83af4`.
Install QMK's Python requirements from the pinned checkout, then copy this
directory to `~/qmk_firmware/keyboards/stenoboard/`:

```bash
git clone https://github.com/qmk/qmk_firmware.git ~/qmk_firmware
cd ~/qmk_firmware
git checkout 180f394b489c238cb231c2bf8b080262155e03c0
git submodule update --init
python3 -m pip install -r requirements.txt
cp -a /path/to/stenoboard-ergo/firmware ./keyboards/stenoboard
```

Build with the ARM toolchain directory first on `PATH`. `SKIP_VERSION=yes`
removes the build date and Git working-tree metadata, making the UF2 bytes
stable across clean checkouts:

```bash
PATH="$HOME/.local/arm-gnu-toolchain-13.3.rel1-x86_64-arm-none-eabi/bin:$PATH" \
  make -j8 stenoboard:plover stenoboard:steno SKIP_VERSION=yes
```

The resulting files are `.build/stenoboard_plover.uf2` and
`.build/stenoboard_steno.uf2`. The release copies are
`stenoboard_plover.uf2` and `stenoboard_steno.uf2` in this directory.
Their hashes are recorded in the [release checksums](../keyboard/production/SHA256SUMS).

## Flashing

The UF2 bootloader is entered by holding **BOOTSEL** while connecting USB,
or by double-tapping reset when the running firmware has
`RP2040_BOOTLOADER_DOUBLE_TAP_RESET`. Copy the selected UF2 to the root of
the mounted `RPI-RP2` drive. The drive disappears when the Pico restarts.

The released keymaps do not assign a `QK_BOOT` key.

On Linux, `firmware/flash.sh` waits for a mounted `RPI-RP2`, checks
`INFO_UF2.TXT`, copies the chosen image, and returns after the copy and
`sync` complete. It does not wait for `/dev/ttyACM*`, because the diagnostic
image has no serial interface and the Plover image's interface can take a
different device name.

```bash
bash firmware/flash.sh firmware/stenoboard_steno.uf2
bash firmware/flash.sh firmware/stenoboard_plover.uf2
```

Run the diagnostic image first when checking assembly, then flash the Plover
image for normal use. The Plover host should select **Gemini PR** and the
board's serial port.

See [QMK flashing](https://docs.qmk.fm/newbs_flashing) for the general
workflow.
