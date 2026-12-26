#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-2.0-only
set -euo pipefail
. config/versions.env
[[ ! -e openwrt && ! -e out ]] || { echo "Use a clean checkout" >&2; exit 1; }
git clone --depth 1 --branch "$IMMORTAL_TAG" https://github.com/immortalwrt/immortalwrt.git openwrt
test "$(git -C openwrt rev-parse HEAD)" = "$IMMORTAL_COMMIT"
git -C openwrt apply "$PWD/patches/imagebuilder.patch"
git -C openwrt apply "$PWD/patches/panther-x2.patch"
cp config/versions.env openwrt/target/imagebuilder/files/
cp -R files/. openwrt/
mkdir -p openwrt/package/boot/uboot-rockchip/src/dts/upstream/src/arm64/rockchip
cp files/target/linux/rockchip/files/arch/arm64/boot/dts/rockchip/rk3566-panther-x2.dts \
    openwrt/package/boot/uboot-rockchip/src/dts/upstream/src/arm64/rockchip/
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
    grep -Fx "LINUX_VERSION-6.12 = .${KERNEL_VERSION##*.}" target/linux/generic/kernel-6.12
    for key in IB PER_FEED_REPO USE_APK SIGNATURE_CHECK CCACHE \
               TARGET_rockchip_armv8_DEVICE_panther_x2 TARGET_ROOTFS_EXT4FS \
               PACKAGE_kmod-tun PACKAGE_kmod-nft-tproxy PACKAGE_kmod-nft-socket \
               PACKAGE_kmod-tcp-bbr; do
        grep -Fx "CONFIG_$key=y" .config || { echo "Missing $key" >&2; exit 1; }
    done
    if grep -E '^CONFIG_(IB_STANDALONE|FEED_video|PACKAGE_(luci|luci-[a-z0-9-]+|dnsmasq-full|ip-full))=[ym]$' .config; then
        echo 'Expected online builds with official userspace packages' >&2
        exit 1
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
cmp config/versions.env "$tmp/versions.env"
test -s "$tmp/build_dir/target-aarch64_generic_musl/linux-rockchip_armv8/panther-x2-rk3566-u-boot-rockchip.bin" || \
    test -s "$tmp/staging_dir/target-aarch64_generic_musl/image/panther-x2-rk3566-u-boot-rockchip.bin"
if grep -E '^[^#].*/(targets/|video/packages[.]adb)' "$tmp/repositories"; then
    echo 'Unexpected remote target or video repository' >&2
    exit 1
fi
for feed in base luci packages; do
    grep -Fx "https://downloads.immortalwrt.org/releases/${IMMORTAL_TAG#v}/packages/aarch64_generic/$feed/packages.adb" "$tmp/repositories"
done
if find "$tmp" \( -name '*private*.pem' -o -name key-build -o -name '*.key' \) -print -quit | grep -q . ||
   grep -rEl -- '-----BEGIN .*PRIVATE KEY-----' "$tmp/keys"; then
    echo 'Refusing to publish private keys' >&2
    exit 1
fi

# Inventory the unmodified archive before make creates indexes or downloads APKs.
find "$tmp/packages" -type f -name '*.apk' -exec basename {} \; | LC_ALL=C sort > out/packages.txt
test -s out/packages.txt
if grep -E '^(luci-|dnsmasq-|ip-full-|parted-)' out/packages.txt; then
    echo 'Unexpected userspace packages in the target feed' >&2
    exit 1
fi

# Query a separate extraction so it cannot prepare keys or indexes for make image.
unset PACKAGES FILES PROFILE
tar --zstd -xf out/imagebuilder.tar.zst --strip-components=1 -C "$query"
make -C "$query" package_list > "$query/list"
grep -Fx 'Package: kernel' "$query/list"
grep -Fx 'Package: luci' "$query/list"

make -C "$tmp" image PROFILE=panther_x2
images="$tmp/bin/targets/rockchip/armv8"
test -s "$images"/*panther_x2*ext4-sysupgrade.img.gz
grep '^kernel ' "$images"/*.manifest
grep '^luci ' "$images"/*.manifest
cmp "$tmp/repositories" "$tmp"/build_dir/target-*/root-rockchip/etc/apk/repositories.d/distfeeds.list

for name in config feeds version; do
    test -s "$bin/$name.buildinfo"
    cp "$bin/$name.buildinfo" out/
done
cp config/versions.env out/
(cd out && sha256sum -- imagebuilder.tar.zst ./*.buildinfo packages.txt versions.env > sha256sums.txt)
