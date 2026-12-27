# Panther X2 ImageBuilder development

## Scope

- Build the Linux x86_64 ImmortalWrt ImageBuilder for Panther X2
  (Rockchip RK3566, ARM64 `aarch64_generic`, profile `panther_x2`).
- Use pinned ophub Panther X2 binaries in installation images only. Do not
  build `uboot-rockchip`. Keep raw disk sysupgrade blocked on `panther,x2`.
  Upgrades must preserve GPT, bootloaders and partition sizes.
- Keep application selection, OpenClash, mihomo, LAN settings and final
  firmware packaging in [haoqianwei/panther-x2-immortalwrt](https://github.com/haoqianwei/panther-x2-immortalwrt).
  Preserve the standard `make image` interface with `PROFILE`, `PACKAGES` and `FILES`.

## Source and compatibility

- Pin the ImmortalWrt tag, commit and kernel version plus the ophub commit
  and binary hashes in `config/versions.env`.
  Edit tracked sources. Full builds require a clean workspace without `openwrt/` or `out/`.
- Use `config/panther-x2.config` for the online ImageBuilder. Use official
  `aarch64_generic` feeds for userspace packages. Bundle the matching kernel,
  modules and dependencies missing from those feeds.
- Keep build and runtime APK feeds consistent through `FeedSourcesAppendAPK`
  in `patches/imagebuilder.patch`. Preserve signature verification.
- Keep `rk3566-panther-x2.dts`, `panther-x2.bootscript` and
  `gen_panther_x2_img.sh` under `files/target/linux/rockchip/`. Preserve the
  16 MiB bootloader area, 64 MiB FAT32 boot partition, 256 MiB ext4 root
  partition, `schedutil` governor and wired-only scope unless requested.

## Verification and release

- See [README.md](README.md) for local checks and [.github/workflows/ci.yml](.github/workflows/ci.yml)
  for lint commands. Run `bash scripts/check-patches.sh` after patch or version changes.
- Test `make package_list` and `make image PROFILE=panther_x2` in separate
  fresh extractions so neither can reuse the other's keys or indexes. Verify
  `idbloader.img` at sector 64 and `u-boot.itb` at sector 16384 in `emmc.img`.
  Check `sysupgrade.tar` payloads and metadata. Keep test images and private
  signing keys out of release assets.
- Pushes and pull requests run CI. Manual builds on `main` publish a public
  ImageBuilder release after verification. Dispatch only when requested.
