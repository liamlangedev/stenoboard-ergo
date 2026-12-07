#!/usr/bin/env bash
# Waits for the RP2040 bootloader drive and copies the firmware.
#
# The board only enters the bootloader by a double reset (the RP2040 has no
# software path out of the running firmware). This script waits for the drive
# to appear, copies the UF2 and checks that the board comes back as a serial
# port.
#
# Usage: firmware/flash.sh [path/to.uf2]
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
UF2="${1:-$ROOT/stenoboard_plover.uf2}"
TIMEOUT="${FLASH_TIMEOUT:-180}"

[[ -f "$UF2" ]] || { echo "UF2 missing: $UF2" >&2; exit 1; }

echo "UF2: $UF2 ($(stat -c%s "$UF2") Bytes)"
echo "Waiting up to ${TIMEOUT}s for the bootloader drive ..."
echo "  -> Board: double-tap reset (or hold BOOT, then tap reset)."

deadline=$((SECONDS + TIMEOUT))
mount=""
while (( SECONDS < deadline )); do
    for candidate in /run/media/"$USER"/RPI-RP2 /media/"$USER"/RPI-RP2 /mnt/RPI-RP2; do
        if [[ -d "$candidate" ]]; then mount="$candidate"; break 2; fi
    done
    sleep 1
done

if [[ -z "$mount" ]]; then
    echo "No bootloader drive found. Nothing flashed." >&2
    exit 1
fi

echo "Drive: $mount"
# Check before copying that this really is the RP2040 bootloader.
if [[ ! -f "$mount/INFO_UF2.TXT" ]]; then
    echo "$mount does not look like an RP2040 bootloader (INFO_UF2.TXT missing)." >&2
    exit 1
fi

echo "Copying ..."
cp "$UF2" "$mount/"
sync

echo "Copied. Waiting for the serial port ..."
deadline=$((SECONDS + 30))
while (( SECONDS < deadline )); do
    if compgen -G "/dev/ttyACM*" > /dev/null; then
        echo "Board is back: $(ls /dev/ttyACM* | tr '\n' ' ')"
        exit 0
    fi
    sleep 1
done

echo "Copied, but no /dev/ttyACM* — replug the board and check." >&2
exit 1
