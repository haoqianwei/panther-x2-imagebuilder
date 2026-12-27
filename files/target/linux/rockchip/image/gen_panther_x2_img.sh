#!/bin/sh
# SPDX-License-Identifier: GPL-2.0-only
set -eu

[ $# -eq 5 ] || {
	echo "SYNTAX: $0 <file> <bootfs image> <rootfs image> <bootfs size MiB> <rootfs size MiB>" >&2
	exit 1
}

OUTPUT="$1"
BOOTFS="$2"
ROOTFS="$3"
BOOTFSSIZE="$4"
ROOTFSSIZE="$5"

rm -f "$OUTPUT"

# Repair make_ext4fs inode bitmap padding on a private copy before assembly.
checked=$(mktemp "${OUTPUT}.rootfs.XXXXXX")
trap 'rm -f "$checked"' EXIT
cp "$ROOTFS" "$checked"
rc=0
e2fsck -fp "$checked" || rc=$?
case "$rc" in
	0|1) ;;
	*) echo "Rootfs preen failed (e2fsck status $rc)" >&2; exit "$rc" ;;
esac
e2fsck -fn "$checked"

case "$OUTPUT" in
	*-sysupgrade.tar)
		# Standard sysupgrade tar, with a complete FAT partition as the kernel payload.
		sh "$TOPDIR/scripts/sysupgrade-tar.sh" --board panther_x2 \
			--kernel "$BOOTFS" --rootfs "$checked" "$OUTPUT"
		exit 0
		;;
esac

loader="$(dirname "$0")/ophub"
(cd "$loader" && sha256sum -c SHA256SUMS)
[ "$(wc -c < "$loader/idbloader.img")" -le "$(((16384 - 64) * 512))" ]
[ "$(wc -c < "$loader/u-boot.itb")" -le "$(((32768 - 16384) * 512))" ]

# Reserve the first 16 MiB (32768 sectors) for the Rockchip boot chain.
layout=$(ptgen -o "$OUTPUT" -h 16 -s 63 -g -D -d 0 -l 16384 -t ef -p "${BOOTFSSIZE}m" -t 83 -p "${ROOTFSSIZE}m")

# ptgen prints two whitespace-separated offset/length pairs in bytes.
set -f
# shellcheck disable=SC2086
set -- $layout
[ "$#" -eq 4 ]
[ "$1" -eq 16777216 ]
[ "$(wc -c < "$BOOTFS")" -le "$2" ]
[ "$(wc -c < "$checked")" -le "$4" ] || {
	echo "Checked root filesystem exceeds partition size" >&2
	exit 1
}

# ptgen -d 0 places the backup GPT after p2. Keep it intact.
dd bs=512 if="$loader/idbloader.img" of="$OUTPUT" seek=64 conv=notrunc
dd bs=512 if="$loader/u-boot.itb" of="$OUTPUT" seek=16384 conv=notrunc
BOOTOFFSET="$(($1 / 512))"
ROOTFSOFFSET="$(($3 / 512))"

dd bs=512 if="$BOOTFS" of="$OUTPUT" seek="$BOOTOFFSET" conv=notrunc
dd bs=512 if="$checked" of="$OUTPUT" seek="$ROOTFSOFFSET" conv=notrunc
