# Panther X2 (RK3566) 专用 ImageBuilder

为 [Panther X2 固件项目](https://github.com/haoqianwei/panther-x2-immortalwrt) 提供 Linux x86_64 打包工具、RK3566 内核、设备树、启动脚本和板级 APK 软件包。内置 [ophub 的 Panther X2 引导文件](https://github.com/ophub/u-boot/tree/main/u-boot/rockchip/panther-x2)。**工具包不能直接刷机。**

## 生成工具包

1. 在 Actions 中打开 **Build Panther X2 ImageBuilder**，选择 **Run workflow**，使用 `main`。
2. 构建完成后，工作流会解压两份独立的工具包，分别运行 `make package_list` 和 `make image PROFILE=panther_x2` 生成并校验两种临时镜像。检查通过后才会发布 Release，临时镜像不上传。
3. 在 Release 中找到标签（例如 `ib-1.1`）和 `sha256sums.txt` 中 `imagebuilder.tar.zst` 对应的校验值，供下游固件项目锁定使用。

普通推送和 PR 只运行检查。网络配置、OpenClash 和应用软件由下游固件项目管理。升级内核、修改设备树、调整分区布局或补充板级 kmod 时，才需要重新生成工具包。

## 安装和升级

| 文件 | 用途 | 写入范围 |
| --- | --- | --- |
| `*-panther_x2-ext4-emmc.img` | 首次安装，建议先验证备用 TF 卡 | 整盘镜像，包含 GPT、引导程序、p1、p2 |
| `*-panther_x2-ext4-sysupgrade.tar` | 从支持本升级格式的 Panther X2 系统升级 | 仅更新当前启动介质的 p2 和 p1，保留 GPT、U-Boot 和分区大小 |

### 首次安装

1. 备份数据，将校验过的 `emmc.img` 写入备用 TF 卡，断电插卡后启动。通过 `cat /proc/cmdline` 和 `cat /proc/self/mountinfo` 确认根分区为 TF 卡的 `mmcblk1p2`。已有引导程序可能优先启动 eMMC，若仍进入旧系统，请先通过串口确认启动顺序，勿清空 eMMC。
2. **整盘安装会覆盖原有引导程序、分区表和数据。** 仅在 TF 卡冷启动验证通过后，核对 `/sys/block/mmcblk0/device/type` 为 `MMC`，确认 eMMC 各分区均未挂载、未用作交换分区，再从 TF 系统将完整安装镜像写入 eMMC。写入完成并同步后，关机拔卡，验证独立启动。

镜像在扇区 64 和 16384 分别写入 `idbloader.img` 和 `u-boot.itb`。从 16 MiB 处开始依次为 64 MiB FAT32 启动分区和默认 256 MiB ext4 根分区。打包时可设置 `ROOTFS_PARTSIZE`。在更大介质上扩充分区前应将备份 GPT 移到设备末尾。

### 系统升级

仅适用于本项目支持升级的系统，要求当前 ext4 根分区为 `mmcblk0p2` 或 `mmcblk1p2`，布局符合上述要求。旧版禁用升级的系统和 ophub Btrfs 系统需先完成首次安装。

默认保留 `automount`。若预检提示启动分区已挂载，请先卸载提示中的 p1，再重试。升级脚本不会自动卸载启动分区。可通过 LuCI「系统 → 备份与升级」上传完整的 `sysupgrade.tar`，或用以下命令检查并升级。

```sh
sysupgrade -T /tmp/sysupgrade.tar && sysupgrade /tmp/sysupgrade.tar
```

默认保留配置，使用 `-n` 可清除配置。升级后 ext4 会恢复至现有 p2 容量。默认升级包及解出的镜像约需 640 MiB 临时空间。单根分区没有自动回滚能力，升级过程中不要断电。

## 源码与验证

- `config/versions.env` 锁定 ImmortalWrt 标签、提交、内核版本及 ophub 提交和两个引导文件的 SHA256。构建工具包时下载并校验，打包固件时从工具包读取。
- `config/panther-x2.config` 选择有线旁路由所需的内核模块和运行库。
- `files/target/linux/rockchip/` 提供设备树、启动脚本、镜像组装和分区升级逻辑。
- `patches/panther-x2.patch` 注册板型和镜像格式，通过 eMMC CID 生成固定 MAC 地址，并接入原生 sysupgrade。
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
