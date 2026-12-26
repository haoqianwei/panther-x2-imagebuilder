#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
. config/versions.env
tree=$(mktemp -d)
trap 'rm -rf "$tree"' EXIT

for file in \
    include/feeds.mk \
    target/imagebuilder/Makefile \
    target/imagebuilder/files/Makefile \
    package/boot/uboot-rockchip/Makefile \
    target/linux/rockchip/armv8/base-files/etc/board.d/02_network \
    target/linux/rockchip/image/armv8.mk; do
    mkdir -p "$tree/$(dirname "$file")"
    curl -fsSL --retry 3 --retry-all-errors \
        "https://raw.githubusercontent.com/immortalwrt/immortalwrt/$IMMORTAL_COMMIT/$file" -o "$tree/$file"
done
git -C "$tree" apply "$PWD/patches/imagebuilder.patch"
git -C "$tree" apply "$PWD/patches/panther-x2.patch"
