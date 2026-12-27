"""Run Panther upgrade hooks with disposable devices, sysfs and mount state."""
import io
import os
from pathlib import Path
import shutil
import subprocess
import tarfile
import tempfile
import unittest

HOOK = Path(__file__).resolve().parents[1] / "files/target/linux/rockchip/armv8/base-files/lib/upgrade/panther.sh"


class UpgradeTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.work = Path(tmp.name)
        script = HOOK.read_text().replace("/sys/class/block/", "sys/").replace("/dev/mmcblk", "dev/mmcblk")
        script = script.replace("/proc/self/mountinfo", "mountinfo").replace("-b ", "-f ").replace("/mnt", "mnt")
        (self.work / "hooks").write_text(script + """
cmdline_get_var() { echo "$ROOTDEV"; }
fwtool() { echo "$BOARD" > "$3"; }
jsonfilter() { cat "$2"; }
e2fsck() { grep -q '^rootfs$' "$2"; }
resize2fs() { echo "$1" > resized; }
mount() { echo "$5" > mounted; }
umount() { echo "$@" >> unmounted; }
dd() {
    if [ -f fail-root-write ] && [ "$2" = "of=$ROOTDEV" ]; then
        echo "Root write failed" >&2
        return 1
    fi
    command dd "$@"
}
if [ -n "$MISSING" ]; then
    unset -f "$MISSING"
    PATH="$PWD/bin"
fi
UPGRADE_BACKUP=backup
BACKUP_FILE=sysupgrade.tgz
case "$1" in
    copy_config) panther_copy_config ;;
    *) panther_image "$1" upgrade.tar ;;
esac
""")
        (self.work / "dev").mkdir()
        (self.work / "mnt").mkdir()
        (self.work / "backup").write_text("settings")
        for i in (0, 1):
            (self.work / f"dev/mmcblk{i}").write_text("protected")
            for part, start, size in ((1, 32768, 131072), (2, 163840, 2000000)):
                name = f"mmcblk{i}p{part}"
                (self.work / "dev" / name).write_text("old")
                sys = self.work / "sys" / name
                sys.mkdir(parents=True)
                (sys / "start").write_text(str(start))
                (sys / "size").write_text(str(size))
                (sys / "dev").write_text(f"179:{i*32+part}")
        (self.work / "mountinfo").write_text("1 0 179:34 / / rw - ext4 /dev/root rw\n")
        with tarfile.open(self.work / "upgrade.tar", "w") as archive:
            for name, data in (("CONTROL", b"BOARD=panther_x2"), ("root", b"rootfs"),
                               ("kernel", (bytes(82) + b"FAT32").ljust(64 << 20, b"\0"))):
                info = tarfile.TarInfo("sysupgrade-panther_x2/" + name)
                info.size = len(data)
                archive.addfile(info, io.BytesIO(data))

    def invoke(self, action, *, board="panther,x2", root="dev/mmcblk1p2", missing="", ok=True):
        result = subprocess.run(["sh", "hooks", action], cwd=self.work,
                                env=dict(os.environ, ROOTDEV=root, BOARD=board, MISSING=missing, TMPDIR=str(self.work)),
                                capture_output=True, text=True)
        self.assertEqual(result.returncode == 0, ok, result.stderr)
        return result.stderr

    def test_preflight_rejects_only_own_mounted_boot_and_never_unmounts(self):
        mounts = self.work / "mountinfo"
        for i in (0, 1):
            root = f"dev/mmcblk{i}p2"
            running = f"1 0 179:{32*i+2} / / rw - ext4 /dev/root rw\n"
            boots = [f"2 1 179:{32*j+1} / /mnt/mmcblk{j}p1 rw - vfat /dev/mmcblk{j}p1 rw\n"
                     for j in (0, 1)]
            mounts.write_text(running + "".join(boots))
            self.assertIn(f"mmcblk{i}p1", self.invoke("check", root=root, ok=False))
            mounts.write_text(running + boots[1-i])
            self.invoke("check", root=root)
        self.assertFalse((self.work / "unmounted").exists())

    def test_remount_after_preflight_prevents_writes(self):
        self.invoke("check")
        (self.work / "mountinfo").write_text("2 1 179:33 / /boot rw - vfat /dev/mmcblk1p1 rw\n")
        self.invoke("write", ok=False)
        for part in ("p1", "p2"):
            self.assertEqual((self.work / ("dev/mmcblk1" + part)).read_bytes(), b"old")
        self.assertFalse((self.work / "unmounted").exists())

    def test_missing_filesystem_tools(self):
        (self.work / "bin").mkdir()
        for tool in ("cat", "awk"):
            (self.work / "bin" / tool).symlink_to(shutil.which(tool))
        for action in ("check", "write"):
            for tool in ("e2fsck", "resize2fs"):
                with self.subTest(action=action, tool=tool):
                    self.assertIn(tool, self.invoke(action, missing=tool, ok=False))
            (self.work / "mountinfo").write_text("")

    def test_failed_root_write_stops_before_resize_and_boot_write(self):
        (self.work / "mountinfo").write_text("")
        (self.work / "fail-root-write").touch()
        self.assertIn("Root write failed", self.invoke("write", ok=False))
        self.assertFalse((self.work / "resized").exists())
        self.assertEqual((self.work / "dev/mmcblk1p1").read_bytes(), b"old")

    def test_preflight_and_partition_only_upgrade(self):
        self.invoke("check")
        self.assertFalse((self.work / "resized").exists())
        self.invoke("check", root="dev/mmcblk0p2", ok=False)
        self.invoke("write", ok=False)  # still mounted
        (self.work / "mountinfo").write_text("1 0 0:1 / / rw - tmpfs tmpfs rw\n")
        for i in (1, 0):
            disk = f"dev/mmcblk{i}"
            self.invoke("write", root=disk + "p2")
            self.assertEqual((self.work / disk).read_text(), "protected")
            self.assertEqual((self.work / (disk + "p2")).read_text(), "rootfs")
            self.assertEqual((self.work / (disk + "p1")).stat().st_size, 64 << 20)
            self.assertEqual((self.work / "resized").read_text().strip(), disk + "p2")
            if i == 1:
                self.assertEqual((self.work / "dev/mmcblk0p2").read_text(), "old")
        self.invoke("copy_config")
        self.assertEqual((self.work / "mounted").read_text().strip(), "dev/mmcblk1p2")
        self.assertEqual((self.work / "mnt/sysupgrade.tgz").read_text(), "settings")

    def test_reject_wrong_board_disk_layout_and_raw_image(self):
        (self.work / "mountinfo").write_text("")
        self.invoke("write", board="other,board", ok=False)
        self.invoke("write", root="dev/mmcblk1p1", ok=False)
        size = self.work / "sys/mmcblk1p2/size"
        size.write_text("0")
        self.invoke("write", ok=False)
        size.write_text("2000000")
        (self.work / "sys/mmcblk1p1/start").write_text("64")
        self.invoke("write", ok=False)
        (self.work / "sys/mmcblk1p1/start").write_text("32768")
        (self.work / "upgrade.tar").write_bytes(b"raw disk")
        self.invoke("write", ok=False)
        for path in (self.work / "dev").iterdir():
            self.assertIn(path.read_text(), ("old", "protected"))
