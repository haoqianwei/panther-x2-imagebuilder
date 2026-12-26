# Panther X2 (RK3566) 专用 ImageBuilder

为 [Panther X2 固件项目](https://github.com/haoqianwei/panther-x2-immortalwrt) 提供 Linux x86_64 打包工具、RK3566 内核、设备树、U-Boot 2025.10 和板级 APK 软件包。**工具包不能直接刷机。**

## 生成工具包

1. 在 Actions 中打开 **Build Panther X2 ImageBuilder**，选择 **Run workflow**，使用 `main`。
2. 构建完成后，工作流会解压两份独立的工具包，分别运行 `make package_list` 和 `make image PROFILE=panther_x2` 试做临时镜像。检查通过后才会发布 Release，临时镜像不上传。
3. 在 Release 中找到标签（例如 `ib-1.1`）和 `sha256sums.txt` 中 `imagebuilder.tar.zst` 对应的校验值，供下游固件项目锁定使用。

普通推送和 PR 只运行检查。网络配置、OpenClash 和应用软件由下游固件项目管理。升级内核、修改设备树、调整 U-Boot 或补充板级 kmod 时，才需要重新生成工具包。

## 源码与验证

- `config/versions.env` 锁定 ImmortalWrt `v25.12.2` 源码提交与 Linux `6.12.103` 内核版本。
- `config/panther-x2.config` 基于上游 `rockchip/armv8` 目标，只额外选择 Panther X2 有线旁路由所需的内核模块、运行库与 `autocore`（不包含板载 Wi-Fi 固件包）。默认分区为 64 MiB 启动分区与 256 MiB ext4 根分区，输出原生 `pine64-img` 格式 `*-panther_x2-ext4-sysupgrade.img.gz`。
- `files/` 提供 Panther X2 设备树（`rk3566-panther-x2.dts`，同时复用于内核与 U-Boot）、`rk3566-panther-x2-u-boot.dtsi` 和 `panther-x2-rk3566_defconfig`。
- `patches/panther-x2.patch` 在上游 `rockchip/armv8` 中注册 `panther_x2` 设备、`panther-x2-rk3566` U-Boot 目标，并在 `02_network` 中通过 `mmcblk0` eMMC CID 为单网口 `eth0` 生成固定 MAC 地址。
- `patches/imagebuilder.patch` 在 `FeedSourcesAppendAPK` 中排除上游 `targets/rockchip/armv8` 远端包与 kmod 源，使构建期与运行期仅使用本工具包内置的匹配内核模块；用户态软件（LuCI、中文语言包、`dnsmasq-full`、`ip-full` 等）从官方 `aarch64_generic` 软件源联网获取。当前版本的 `aarch64_generic` 源没有 `video` 索引，因此在配置中禁用该源。
- Release 附件 `packages.txt` 按文件名列出工具包内置的 APK 及版本，不包含试做镜像时在线下载的软件。
- Release 附带上游生成的 `config.buildinfo`、`feeds.buildinfo`、`version.buildinfo`、`packages.txt`、`versions.env` 和 `sha256sums.txt`。试做镜像仅验证打包流程，启动和刷写仍需实机验证。

在干净的 Ubuntu 24.04 x86_64 工作目录中运行以下命令（仅安装依赖需要 sudo）：

```bash
bash scripts/dependencies.sh
python3 -m unittest discover -s tests -v
bash scripts/check-patches.sh
bash scripts/build.sh
```

[许可证](LICENSE) · [来源与致谢](NOTICE)
