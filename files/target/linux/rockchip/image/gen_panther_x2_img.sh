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

# Reserve the first 16 MiB (32768 sectors) for existing Rockchip idbloader + U-Boot.
layout=$(ptgen -o "$OUTPUT" -h 16 -s 63 -g -l 16384 -t ef -p "${BOOTFSSIZE}m" -t 83 -p "${ROOTFSSIZE}m")

# ptgen prints two whitespace-separated offset/length pairs in bytes.
set -f
# shellcheck disable=SC2086
set -- $layout
[ "$#" -eq 4 ]
[ "$1" -eq 16777216 ]
[ "$(wc -c < "$BOOTFS")" -le "$2" ]
[ "$(wc -c < "$ROOTFS")" -le "$4" ]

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

truncate -s "$(($3 + $4))" "$OUTPUT"
BOOTOFFSET="$(($1 / 512))"
ROOTFSOFFSET="$(($3 / 512))"

dd bs=512 if="$BOOTFS" of="$OUTPUT" seek="$BOOTOFFSET" conv=notrunc
dd bs=512 if="$checked" of="$OUTPUT" seek="$ROOTFSOFFSET" conv=notrunc
