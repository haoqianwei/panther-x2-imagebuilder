# SPDX-License-Identifier: GPL-2.0-only
# shellcheck shell=dash

panther_disk() {
	local root disk sys
	root="$(cmdline_get_var root)"
	case "$root" in
		/dev/mmcblk0p2|/dev/mmcblk1p2) disk=${root%p2} ;;
		*) return 1 ;;
	esac
	sys="/sys/class/block/${disk##*/}"
	[ -b "${disk}p1" ] && [ -b "$root" ] &&
		[ "$(cat "${sys}p1/start")" = 32768 ] &&
		[ "$(cat "${sys}p1/size")" = 131072 ] &&
		[ "$(cat "${sys}p2/start")" = 163840 ] || return 1
	echo "$disk"
}

# Extract only named payloads to private files. Never pass the input to disk dd.
panther_unpack() {
	local image="$1" dir="$2" disk="$3" size capacity
	local prefix=sysupgrade-panther_x2
	fwtool -q -i "$dir/meta" "$image" &&
		[ "$(jsonfilter -i "$dir/meta" -e '@.supported_devices[*]')" = "panther,x2" ] &&
		[ "$(tar -xOf "$image" "$prefix/CONTROL")" = "BOARD=panther_x2" ] &&
		tar -xOf "$image" "$prefix/kernel" > "$dir/boot" &&
		tar -xOf "$image" "$prefix/root" > "$dir/root" || return 1

	capacity="$(cat "/sys/class/block/${disk##*/}p2/size")" || return 1
	size="$(wc -c < "$dir/root")"
	[ "$(wc -c < "$dir/boot")" -eq 67108864 ] &&
		[ "$(dd if="$dir/boot" bs=1 skip=82 count=5 2>/dev/null)" = FAT32 ] &&
		[ "$size" -gt 0 ] && [ "$size" -le "$((capacity * 512))" ] &&
		e2fsck -fn "$dir/root" >/dev/null
}

panther_unmounted() {
	local dev
	dev="$(cat "/sys/class/block/${1##*/}/dev")" || return 1
	[ -n "$dev" ] || return 1
	awk -v dev="$dev" '$3 == dev { busy=1 } END { exit busy }' /proc/self/mountinfo
}

panther_check_root() {
	local disk="$1" dev
	dev="$(cat "/sys/class/block/${disk##*/}p2/dev")" || return 1
	if ! awk -v dev="$dev" '$5 == "/" && $3 == dev && / - ext4 / { ok=1 } END { exit !ok }' /proc/self/mountinfo; then
		echo "Expected the running ext4 root on ${disk}p2" >&2
		return 1
	fi
	panther_unmounted "${disk}p1" || {
		echo "Unmount the boot partition ${disk}p1 before upgrading" >&2
		return 1
	}
}

panther_image() (
	local action="$1" image="$2" disk tool dir
	disk="$(panther_disk)" || { echo "Unexpected Panther X2 partition layout" >&2; return 1; }
	case "$action" in
		check) panther_check_root "$disk" || return 1 ;;
		write) ;;
		*) return 1 ;;
	esac
	for tool in e2fsck resize2fs; do
		command -v "$tool" >/dev/null || { echo "Missing upgrade tool: $tool" >&2; return 1; }
	done
	dir="$(mktemp -d)" || return 1
	trap 'rm -rf "$dir"' EXIT
	panther_unpack "$image" "$dir" "$disk" || {
		echo "Expected a valid Panther X2 sysupgrade.tar fitting the current partitions" >&2
		return 1
	}
	[ "$action" = write ] || return 0

	# Recheck after pivot_root and extraction, immediately before the first write.
	if ! panther_unmounted "${disk}p1" || ! panther_unmounted "${disk}p2"; then
		echo "Cannot verify both Panther X2 partitions are unmounted" >&2
		return 1
	fi
	dd if="$dir/root" of="${disk}p2" bs=1M conv=fsync &&
		resize2fs "${disk}p2" &&
		dd if="$dir/boot" of="${disk}p1" bs=1M conv=fsync
)

# Native preinit restores /sysupgrade.tgz directly from the new ext4 root.
panther_copy_config() {
	local disk rc=0
	disk="$(panther_disk)" || return 1
	mount -t ext4 -o rw,noatime "${disk}p2" /mnt || return 1
	cp "$UPGRADE_BACKUP" "/mnt/$BACKUP_FILE" || rc=1
	umount /mnt || return 1
	return "$rc"
}
