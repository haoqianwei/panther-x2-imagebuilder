#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
die() { echo "$*" >&2; exit 1; }
. config/versions.env
[[ ! -e openwrt && ! -e out ]] || die "Use a clean checkout"
git clone --depth 1 --branch "$IMMORTAL_TAG" https://github.com/immortalwrt/immortalwrt.git openwrt
test "$(git -C openwrt rev-parse HEAD)" = "$IMMORTAL_COMMIT" || die "ImmortalWrt commit mismatch for $IMMORTAL_TAG"
for patch in "$PWD"/patches/*.patch; do
    git -C openwrt apply "$patch"
done
cp config/versions.env openwrt/target/imagebuilder/files/
cp -R files/. openwrt/
loader=openwrt/target/linux/rockchip/image/ophub
mkdir "$loader"
for file in idbloader.img u-boot.itb; do
    curl -fsSL --retry 3 --retry-all-errors \
        "https://raw.githubusercontent.com/ophub/u-boot/$OPHUB_UBOOT_COMMIT/u-boot/rockchip/panther-x2/$file" \
        -o "$loader/$file"
done
printf '%s  idbloader.img\n%s  u-boot.itb\n' "$IDBLOADER_SHA256" "$UBOOT_ITB_SHA256" > "$loader/SHA256SUMS"
(cd "$loader" && sha256sum -c SHA256SUMS)
cp NOTICE "$loader/"
(
    cd openwrt
    if [[ ${GITHUB_ACTIONS:-} == true ]]; then
        mkdir -p "$HOME/.cache/panther-x2-dl" "$HOME/.cache/panther-x2-ccache"
        ln -s "$HOME/.cache/panther-x2-dl" dl
        ln -s "$HOME/.cache/panther-x2-ccache" .ccache
    fi
    ./scripts/feeds update -a
    ./scripts/feeds install -a
    cp ../config/panther-x2.config .config
    make defconfig
    kernel_series=${KERNEL_VERSION%.*}
    grep -Fx "LINUX_VERSION-${kernel_series} = .${KERNEL_VERSION##*.}" "target/linux/generic/kernel-${kernel_series}" || \
        die "Expected kernel $KERNEL_VERSION"
    for key in IB PER_FEED_REPO USE_APK SIGNATURE_CHECK CCACHE \
               TARGET_rockchip_armv8_DEVICE_panther_x2 TARGET_ROOTFS_EXT4FS \
               PACKAGE_kmod-tun PACKAGE_kmod-nft-tproxy PACKAGE_kmod-nft-socket \
               PACKAGE_kmod-tcp-bbr; do
        grep -Fx "CONFIG_$key=y" .config || die "Missing CONFIG_$key=y"
    done
    if grep -E '^CONFIG_(IB_STANDALONE|FEED_video|PACKAGE_(luci|luci-[a-z0-9-]+|dnsmasq-full|ip-full))=[ym]$' .config; then
        die 'Expected online builds with official userspace packages'
    fi
    make download -j8
    make -j"$(nproc)" || make -j1 V=s
)
bin=openwrt/bin/targets/rockchip/armv8
mkdir out
cp "$bin"/*-imagebuilder-*rockchip-armv8*.tar.zst out/imagebuilder.tar.zst

# Test two separate extractions. Never publish locally generated signing keys.
work=$(mktemp -d)
trap 'rm -rf "$work"' EXIT
tmp="$work/imagebuilder"
query="$work/query"
mkdir "$tmp" "$query"
tar --zstd -xf out/imagebuilder.tar.zst --strip-components=1 -C "$tmp"
cmp config/versions.env "$tmp/versions.env" || die "Embedded versions.env mismatch"
test -x "$tmp/target/linux/rockchip/image/gen_panther_x2_img.sh" || \
    die "Missing executable gen_panther_x2_img.sh in ImageBuilder"
test -s "$tmp/target/linux/rockchip/image/panther-x2.bootscript" || \
    die "Missing panther-x2.bootscript in ImageBuilder"
test -s "$tmp/build_dir/target-aarch64_generic_musl/linux-rockchip_armv8/image-rk3566-panther-x2.dtb" || \
    die "Missing image-rk3566-panther-x2.dtb in ImageBuilder"
if grep -E '^[^#].*/(targets/|video/packages[.]adb)' "$tmp/repositories"; then
    die 'Unexpected remote target or video repository'
fi
for feed in base luci packages; do
    grep -Fx "https://downloads.immortalwrt.org/releases/${IMMORTAL_TAG#v}/packages/aarch64_generic/$feed/packages.adb" "$tmp/repositories" || \
        die "Missing official $feed APK repository"
done
test -d "$tmp/keys" || die "Missing ImageBuilder keys directory"
if find "$tmp" \( -name '*private*.pem' -o -name key-build -o -name '*.key' \) -print -quit | grep -q . ||
   grep -rEl -- '-----BEGIN .*PRIVATE KEY-----' "$tmp/keys"; then
    die 'Refusing to publish private keys'
fi

# Inventory the unmodified archive before make creates indexes or downloads APKs.
find "$tmp/packages" -type f -name '*.apk' -exec basename {} \; | LC_ALL=C sort > out/packages.txt
test -s out/packages.txt || die "No target APKs found in ImageBuilder"
for pkg in autocore automount libatomic1 libpthread librt; do
    grep -Eq "^${pkg}-" out/packages.txt || die "Missing $pkg in target feed"
done
if grep -E '^(luci-|dnsmasq-|ip-full-|parted-|uboot-rockchip-)' out/packages.txt; then
    die 'Unexpected userspace or U-Boot packages in the target feed'
fi

# Query a separate extraction so it cannot prepare keys or indexes for make image.
unset PACKAGES FILES PROFILE
tar --zstd -xf out/imagebuilder.tar.zst --strip-components=1 -C "$query"
make -C "$query" package_list > "$query/list"
grep -Fx 'Package: kernel' "$query/list" || die "package_list missing kernel"
grep -Fx 'Package: luci' "$query/list" || die "package_list missing luci"

make -C "$tmp" image PROFILE=panther_x2
images="$tmp/bin/targets/rockchip/armv8"
emmc_imgs=("$images"/*panther_x2*ext4-emmc.img)
[[ ${#emmc_imgs[@]} -eq 1 && -s ${emmc_imgs[0]} ]] || die "Missing test emmc.img"
upgrades=("$images"/*panther_x2*ext4-sysupgrade.tar)
[[ ${#upgrades[@]} -eq 1 && -s ${upgrades[0]} ]] || die "Missing test sysupgrade.tar"
diff -r "$loader" "$tmp/target/linux/rockchip/image/ophub"
"$tmp/staging_dir/host/bin/fwtool" -q -i "$work/meta.json" "${upgrades[0]}"
jq -e '.supported_devices == ["panther,x2"]' "$work/meta.json"
python3 scripts/check-images.py "${emmc_imgs[0]}" "${upgrades[0]}" "$loader"
cmp files/target/linux/rockchip/armv8/base-files/lib/upgrade/panther.sh \
    "$tmp"/build_dir/target-*/root-rockchip/lib/upgrade/panther.sh
grep '^resize2fs ' "$images"/*.manifest || die "Test image missing resize2fs"
test -s "$tmp"/build_dir/target-*/root-rockchip/etc/e2fsck.conf || die "Test image missing e2fsck.conf"
grep '^kernel ' "$images"/*.manifest || die "Test image manifest missing kernel"
cmp "$tmp/repositories" "$tmp"/build_dir/target-*/root-rockchip/etc/apk/repositories.d/distfeeds.list || \
    die "Runtime distfeeds.list differs from ImageBuilder repositories"

for name in config feeds version; do
    test -s "$bin/$name.buildinfo" || die "Missing $name.buildinfo"
    cp "$bin/$name.buildinfo" out/
done
cp config/versions.env out/
(cd out && sha256sum -- imagebuilder.tar.zst ./*.buildinfo packages.txt versions.env > sha256sums.txt)
