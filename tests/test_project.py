"""Validate Panther X2 ImageBuilder configs, DTS, bootscript, and patches."""
import os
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

        self.assertRegex(entries["OPHUB_UBOOT_COMMIT"], r"^[0-9a-f]{40}$")
        for key in ("IDBLOADER_SHA256", "UBOOT_ITB_SHA256"):
            self.assertRegex(entries[key], r"^[0-9a-f]{64}$")

    def test_config_invariants(self):
        lines = set((ROOT / "config/panther-x2.config").read_text().splitlines())
        for required in (
            "CONFIG_TARGET_rockchip=y",
            "CONFIG_TARGET_rockchip_armv8=y",
            "CONFIG_TARGET_rockchip_armv8_DEVICE_panther_x2=y",
            "CONFIG_TARGET_ROOTFS_EXT4FS=y",
            "# CONFIG_TARGET_IMAGES_GZIP is not set",
            "CONFIG_IB=y",
            "# CONFIG_IB_STANDALONE is not set",
            "CONFIG_PER_FEED_REPO=y",
            "# CONFIG_FEED_video is not set",
            "CONFIG_USE_APK=y",
            "CONFIG_PACKAGE_autocore=m",
            "CONFIG_PACKAGE_automount=m",
            "CONFIG_PACKAGE_kmod-tun=y",
            "CONFIG_PACKAGE_kmod-nft-tproxy=y",
            "CONFIG_PACKAGE_kmod-nft-socket=y",
            "CONFIG_PACKAGE_kmod-tcp-bbr=y",
        ):
            self.assertIn(required, lines)
        for line in lines:
            self.assertFalse(re.match(r"^CONFIG_PACKAGE_(luci|luci-[a-z0-9-]+|dnsmasq-full|brcmfmac|wpad)[=]", line),
                             f"Unexpected userspace or Wi-Fi package enabled: {line}")

    def test_dts_bootscript_and_patch_consistency(self):
        panther_patch = (ROOT / "patches/panther-x2.patch").read_text()
        dts_match = re.search(r"^\+\s*DEVICE_DTS\s*:=\s*(\S+)$", panther_patch, re.M)
        self.assertIsNotNone(dts_match)
        dts_name = dts_match.group(1)

        self.assertNotIn("uboot-rockchip", panther_patch)
        self.assertIn("+  UBOOT_DEVICE_NAME :=", panther_patch)
        self.assertIn("+  IMAGES := emmc.img sysupgrade.tar", panther_patch.splitlines())
        self.assertIn("IMAGE/sysupgrade.tar := panther-x2-img | append-metadata", panther_patch)

        dts_path = ROOT / f"files/target/linux/rockchip/files/arch/arm64/boot/dts/rockchip/{dts_name}.dts"
        bootscript_path = ROOT / "files/target/linux/rockchip/image/panther-x2.bootscript"
        img_script_path = ROOT / "files/target/linux/rockchip/image/gen_panther_x2_img.sh"
        for path in (dts_path, bootscript_path, img_script_path):
            self.assertTrue(path.is_file(), f"Missing expected file: {path}")
        self.assertTrue(os.access(img_script_path, os.X_OK), f"Script must be executable: {img_script_path}")

        dts = dts_path.read_text()
        self.assertNotIn("\r", dts)
        for snippet in (
            'compatible = "panther,x2", "rockchip,rk3566";',
            "ethernet0 = &gmac1;",
            "mmc0 = &sdhci;",
            "mmc1 = &sdmmc0;",
            'stdout-path = "serial2:1500000n8";',
        ):
            self.assertIn(snippet, dts)

        bootscript = bootscript_path.read_text()
        self.assertNotIn("\r", bootscript)
        for snippet in (
            f"{dts_name}.dtb",
            'setenv rootdev "/dev/mmcblk0p2"',
            'setenv rootdev "/dev/mmcblk1p2"',
            "booti ${kernel_addr_r} - ${fdt_addr_r}",
        ):
            self.assertIn(snippet, bootscript)

    def test_patches_line_endings_and_headers(self):
        patches = sorted((ROOT / "patches").glob("*.patch"))
        self.assertTrue(patches)
        for path in patches:
            text = path.read_text()
            self.assertNotIn("\r", text)
            self.assertIn("--- a/", text)
            self.assertIn("+++ b/", text)


if __name__ == "__main__":
    unittest.main()
