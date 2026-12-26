"""Validate Panther X2 ImageBuilder configs, DTS, U-Boot defconfig, and patches."""
import re
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


class PantherImageBuilderTests(unittest.TestCase):
    def test_versions_env(self):
        text = (ROOT / "config/versions.env").read_text()
        entries = dict(line.split("=", 1) for line in text.splitlines() if line.strip() and not line.startswith("#"))
        self.assertRegex(entries["IMMORTAL_TAG"], r"^v\d+\.\d+\.\d+$")
        self.assertRegex(entries["IMMORTAL_COMMIT"], r"^[0-9a-f]{40}$")
        self.assertRegex(entries["KERNEL_VERSION"], r"^\d+\.\d+\.\d+$")

    def test_config_invariants(self):
        lines = set((ROOT / "config/panther-x2.config").read_text().splitlines())
        for required in (
            "CONFIG_TARGET_rockchip=y",
            "CONFIG_TARGET_rockchip_armv8=y",
            "CONFIG_TARGET_rockchip_armv8_DEVICE_panther_x2=y",
            "CONFIG_TARGET_ROOTFS_EXT4FS=y",
            "CONFIG_IB=y",
            "# CONFIG_IB_STANDALONE is not set",
            "CONFIG_PER_FEED_REPO=y",
            "# CONFIG_FEED_video is not set",
            "CONFIG_USE_APK=y",
            "CONFIG_PACKAGE_autocore=m",
            "CONFIG_PACKAGE_kmod-tun=y",
            "CONFIG_PACKAGE_kmod-nft-tproxy=y",
            "CONFIG_PACKAGE_kmod-nft-socket=y",
            "CONFIG_PACKAGE_kmod-tcp-bbr=y",
        ):
            self.assertIn(required, lines)
        for line in lines:
            self.assertFalse(re.match(r"^CONFIG_PACKAGE_(luci|luci-[a-z0-9-]+|dnsmasq-full|brcmfmac|wpad)[=]", line),
                             f"Unexpected userspace or Wi-Fi package enabled: {line}")

    def test_dts_and_uboot_consistency(self):
        dts = (ROOT / "files/target/linux/rockchip/files/arch/arm64/boot/dts/rockchip/rk3566-panther-x2.dts").read_text()
        self.assertNotIn("\r", dts)
        for snippet in (
            'model = "Panther X2";',
            'compatible = "panther,x2", "rockchip,rk3566";',
            "ethernet0 = &gmac1;",
            "mmc0 = &sdhci;",
            "mmc1 = &sdmmc0;",
            'stdout-path = "serial2:1500000n8";',
            'compatible = "tcs,tcs4525";',
            'compatible = "rockchip,rk809";',
            "system-power-controller;",
            "&gmac1 {",
            "&sdhci {",
            "&sdmmc0 {",
            "&tsadc {",
        ):
            self.assertIn(snippet, dts)

        dtsi = (ROOT / "files/package/boot/uboot-rockchip/src/arch/arm/dts/rk3566-panther-x2-u-boot.dtsi").read_text()
        self.assertIn('#include "rk356x-u-boot.dtsi"', dtsi)

        defconfig = (ROOT / "files/package/boot/uboot-rockchip/src/configs/panther-x2-rk3566_defconfig").read_text()
        for line in (
            'CONFIG_DEFAULT_DEVICE_TREE="rockchip/rk3566-panther-x2"',
            'CONFIG_DEFAULT_FDT_FILE="rockchip/rk3566-panther-x2.dtb"',
            "CONFIG_ROCKCHIP_RK3568=y",
            "CONFIG_MMC_DW_ROCKCHIP=y",
            "CONFIG_MMC_SDHCI_ROCKCHIP=y",
            "CONFIG_DWC_ETH_QOS_ROCKCHIP=y",
            "CONFIG_PMIC_RK8XX=y",
            "CONFIG_BAUDRATE=1500000",
        ):
            self.assertIn(line, defconfig.splitlines())

    def test_patches_present_and_well_formed(self):
        for name in ("imagebuilder.patch", "panther-x2.patch"):
            text = (ROOT / "patches" / name).read_text()
            self.assertNotIn("\r", text)
            self.assertIn("--- a/", text)
            self.assertIn("+++ b/", text)

        panther_patch = (ROOT / "patches/panther-x2.patch").read_text()
        for expected in (
            "define Device/panther_x2",
            "UBOOT_DEVICE_NAME := panther-x2-rk3566",
            "define U-Boot/panther-x2-rk3566",
            "panther,x2)",
            "macaddr_generate_from_mmc_cid mmcblk0",
        ):
            self.assertIn(expected, panther_patch)

        ib_patch = (ROOT / "patches/imagebuilder.patch").read_text()
        self.assertIn("CONFIG_TARGET_rockchip_armv8", ib_patch)
        self.assertIn("OPENSSL_CONF=/dev/null", ib_patch)


if __name__ == "__main__":
    unittest.main()
