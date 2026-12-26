# Panther X2 ImageBuilder development

## Scope

- Build the Linux x86_64 ImmortalWrt ImageBuilder for Panther X2
  (Rockchip RK3566, ARM64 `aarch64_generic`, profile `panther_x2`).
- Keep application selection, OpenClash, mihomo, LAN settings and final
  firmware packaging in [haoqianwei/panther-x2-immortalwrt](https://github.com/haoqianwei/panther-x2-immortalwrt).
  Preserve the standard `make image` interface with `PROFILE`, `PACKAGES` and `FILES`.

## Source and compatibility

- Pin the ImmortalWrt tag, commit and kernel version in `config/versions.env`.
  Edit tracked sources. Full builds require a clean workspace without `openwrt/` or `out/`.
- Use `config/panther-x2.config` for the online ImageBuilder. Use official
  `aarch64_generic` feeds for userspace packages. Bundle the matching kernel,
  U-Boot, modules and dependencies missing from those feeds.
- Keep build and runtime APK feeds consistent through `FeedSourcesAppendAPK`
  in `patches/imagebuilder.patch`. Preserve signature verification.
- Keep `rk3566-panther-x2.dts` single-sourced under
  `files/target/linux/rockchip/files/arch/arm64/boot/dts/rockchip/` and reuse
  it for U-Boot during build. Keep `schedutil` as the default CPU governor and
  keep wired-only scope unless Wi-Fi packages are explicitly requested.

## Verification and release

- See [README.md](README.md) for local checks and [.github/workflows/ci.yml](.github/workflows/ci.yml)
  for lint commands. Run `bash scripts/check-patches.sh` after patch or version changes.
- Test `make package_list` and `make image PROFILE=panther_x2` in separate
  fresh extractions so neither can reuse the other's keys or indexes. Keep test
  images and private signing keys out of release assets.
- Pushes and pull requests run CI. Manual builds on `main` publish a public
  ImageBuilder release after verification. Dispatch only when requested.
