#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
. config/versions.env
tree=$(mktemp -d)
trap 'rm -rf "$tree"' EXIT

found=0
while IFS= read -r file; do
    [[ -n $file ]] || continue
    found=1
    mkdir -p "$tree/$(dirname "$file")"
    curl -fsSL --retry 3 --retry-all-errors \
        "https://raw.githubusercontent.com/immortalwrt/immortalwrt/$IMMORTAL_COMMIT/$file" -o "$tree/$file"
done < <(awk '/^--- a\// { sub(/^a\//, "", $2); print $2 }' patches/*.patch | LC_ALL=C sort -u)
(( found )) || { echo "No patched upstream files found" >&2; exit 1; }

for patch in patches/*.patch; do
    git -C "$tree" apply "$PWD/$patch"
done

# Check the host tool patch against the revision selected by ImmortalWrt.
ext4_rev=$(curl -fsSL --retry 3 --retry-all-errors \
    "https://raw.githubusercontent.com/immortalwrt/immortalwrt/$IMMORTAL_COMMIT/tools/make-ext4fs/Makefile" |
    sed -n 's/^PKG_SOURCE_VERSION:=//p')
[[ $ext4_rev =~ ^[0-9a-f]{40}$ ]] || { echo "Missing make_ext4fs revision" >&2; exit 1; }
curl -fsSL --retry 3 --retry-all-errors \
    "https://raw.githubusercontent.com/openwrt/make_ext4fs/$ext4_rev/indirect.c" -o "$tree/indirect.c"
git -C "$tree" apply --check "$PWD"/files/tools/make-ext4fs/patches/*.patch
