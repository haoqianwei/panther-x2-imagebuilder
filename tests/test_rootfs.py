"""Check the Panther X2 disk assembly script using temporary files only."""
import hashlib
import os
import shutil
import struct
import subprocess
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
IMG_SCRIPT = ROOT / "files/target/linux/rockchip/image/gen_panther_x2_img.sh"
RESERVED_BYTES = 16 * 1024 * 1024  # 16 MiB (32768 sectors) for ophub U-Boot


class RootfsAssemblyTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.dir = Path(tmp.name)
        self.script = self.dir / IMG_SCRIPT.name
        shutil.copy(IMG_SCRIPT, self.script)
        self.loader = self.dir / "ophub"
        self.loader.mkdir()
        self.set_loader(b"idb", b"itb")
        self.boot = self.dir / "boot"
        self.boot.write_bytes(b"boot")
        self.root = self.dir / "rootfs"
        self.image = self.dir / "disk"
        self.stub("ptgen", f'echo "{RESERVED_BYTES} 65536 {RESERVED_BYTES + 65536} 16777216"')

    def set_loader(self, idb, itb):
        with (self.loader / "SHA256SUMS").open("w") as sums:
            for name, data in (("idbloader.img", idb), ("u-boot.itb", itb)):
                (self.loader / name).write_bytes(data)
                print(hashlib.sha256(data).hexdigest(), name, sep="  ", file=sums)

    def stub(self, name, body):
        path = self.dir / name
        path.write_text("#!/bin/sh -e\n" + body + "\n")
        path.chmod(0o755)

    def assemble(self):
        return subprocess.run(
            ["sh", str(self.script), str(self.image), str(self.boot), str(self.root), "1", "16"],
            env=dict(os.environ, PATH=f"{self.dir}:{os.environ['PATH']}", LC_ALL="C"),
            capture_output=True,
            text=True,
        )

    def test_bootloaders_corrected_copy_and_fatal_errors(self):
        self.root.write_bytes(b"original")
        self.stub("e2fsck", """
case "$1" in
    -fp) printf corrected > "$2"; exit 1 ;;
    -fn) test "$(cat "$2")" = corrected ;;
    *) exit 8 ;;
esac""")
        result = self.assemble()
        self.assertEqual(result.returncode, 0, result.stderr)

        with self.image.open("rb") as disk:
            # Only the two bootloader payloads occupy this region.
            disk.seek(64 * 512)
            gap = disk.read(RESERVED_BYTES - 64 * 512)
            expected = bytearray(len(gap))
            expected[:3] = b"idb"
            offset = (16384 - 64) * 512
            expected[offset:offset + 3] = b"itb"
            self.assertTrue(gap == expected)

            disk.seek(RESERVED_BYTES)
            self.assertEqual(disk.read(4), b"boot")

            disk.seek(RESERVED_BYTES + 65536)
            self.assertEqual(disk.read(9), b"corrected")

        for failure in ("-fp", "-fn"):
            self.stub("e2fsck", f'if [ "$1" = {failure} ]; then exit 4; fi')
            self.assertEqual(self.assemble().returncode, 4)

        self.assertEqual(self.root.read_bytes(), b"original")
        self.assertFalse(list(self.dir.glob("disk.rootfs.*")))

    def test_rejects_oversized_repaired_root(self):
        self.root.write_bytes(b"root")
        self.stub("e2fsck", 'if [ "$1" = -fp ]; then truncate -s 16777217 "$2"; fi')
        result = self.assemble()
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("exceeds partition size", result.stderr)
        self.assertEqual(self.root.read_bytes(), b"root")

    def test_bad_bootloaders(self):
        self.root.write_bytes(b"root")
        self.stub("e2fsck", "exit 0")
        (self.loader / "idbloader.img").write_bytes(b"changed")
        self.assertNotEqual(self.assemble().returncode, 0)
        self.set_loader(bytes(8 << 20), b"itb")
        self.assertNotEqual(self.assemble().returncode, 0)
        self.set_loader(b"idb", bytes((8 << 20) + 1))
        self.assertNotEqual(self.assemble().returncode, 0)

    def test_rejects_non_16mib_boot_offset(self):
        self.root.write_bytes(b"original")
        self.stub("ptgen", 'echo "4194304 65536 4259840 16777216"')
        self.stub("e2fsck", "exit 0")
        self.assertNotEqual(self.assemble().returncode, 0)

    @unittest.skipUnless(shutil.which("mke2fs") and shutil.which("e2fsck"),
                         "needs e2fsprogs on Linux")
    def test_real_inode_padding(self):
        subprocess.run(
            ["mke2fs", "-q", "-F", "-t", "ext4", "-b", "4096", "-N", "1024",
             "-O", "^metadata_csum", str(self.root), "16M"],
            check=True,
        )
        with self.root.open("r+b") as fs:
            fs.seek(4096 + 4)  # first group descriptor, bg_inode_bitmap_lo
            bitmap = struct.unpack("<I", fs.read(4))[0]
            fs.seek(bitmap * 4096 + 4095)
            fs.write(b"\x00")
        before = subprocess.run(
            ["e2fsck", "-fn", str(self.root)],
            capture_output=True,
            env=dict(os.environ, LC_ALL="C"),
        )
        self.assertEqual(before.returncode, 4, before.stdout)
        self.assertIn(b"Padding at end of inode bitmap", before.stdout)

        result = self.assemble()
        self.assertEqual(result.returncode, 0, result.stderr)

        clean = self.dir / "extracted"
        with self.image.open("rb") as disk, clean.open("wb") as dst:
            disk.seek(RESERVED_BYTES + 65536)
            shutil.copyfileobj(disk, dst)
        subprocess.run(["e2fsck", "-fn", str(clean)], check=True)


if __name__ == "__main__":
    unittest.main()
