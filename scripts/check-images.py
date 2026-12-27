"""Check Panther X2 install and upgrade artifacts without mounting them."""
import struct
import subprocess
import sys
import tarfile
import tempfile
import zlib
from pathlib import Path


BOOT_START = 16 * 2048
ROOT_START = BOOT_START + 64 * 2048
BOOT_BYTES = (ROOT_START - BOOT_START) * 512


def check_gpt(disk, sector, other):
    disk.seek(sector * 512)
    header = bytearray(disk.read(92))
    assert header[:8] == b"EFI PART"
    assert struct.unpack_from("<QQ", header, 24) == (sector, other)
    crc, = struct.unpack_from("<I", header, 16)
    header[16:20] = bytes(4)
    assert zlib.crc32(header) == crc, f"Bad GPT header CRC at sector {sector}"
    start, count, size, crc = struct.unpack_from("<QIII", header, 72)
    assert (count, size) == (128, 128)
    assert start == (2 if sector == 1 else sector - 32)
    disk.seek(start * 512)
    entries = disk.read(count * size)
    assert zlib.crc32(entries) == crc, f"Bad GPT entries CRC at sector {start}"
    assert not any(entries[2 * size:]), "Unexpected extra GPT partition"
    return entries


def check_boot(path, source):
    path.write_bytes(source.read(BOOT_BYTES))
    subprocess.run(["fsck.fat", "-n", str(path)], check=True)
    for name in ("boot.scr", "Image", "rk3566-panther-x2.dtb"):
        subprocess.run(["mdir", "-i", str(path), "::" + name], check=True)


def main(image, upgrade, loader):
    if not __debug__:
        sys.exit("Image verification requires Python assertions")
    last = image.stat().st_size // 512 - 1
    with image.open("rb") as disk, tempfile.TemporaryDirectory() as tmp:
        entries = check_gpt(disk, 1, last)
        assert check_gpt(disk, last, 1) == entries
        assert struct.unpack_from("<QQ", entries, 32) == (BOOT_START, ROOT_START - 1)
        assert struct.unpack_from("<QQ", entries, 160) == (ROOT_START, last - 33)
        disk.seek(34 * 512)
        for sector, name in [(64, "idbloader.img"), (16384, "u-boot.itb")]:
            assert not any(disk.read(sector * 512 - disk.tell()))
            data = (loader / name).read_bytes()
            assert disk.read(len(data)) == data, name
        assert not any(disk.read(BOOT_START * 512 - disk.tell()))
        boot = Path(tmp) / "boot"
        check_boot(boot, disk)
        with tarfile.open(upgrade) as archive:
            prefix = "sysupgrade-panther_x2/"
            assert sorted(m.name for m in archive if not m.isdir()) == [
                prefix + name for name in ("CONTROL", "kernel", "root")]
            assert archive.extractfile(prefix + "CONTROL").read() == b"BOARD=panther_x2\n"
            assert archive.getmember(prefix + "kernel").size == BOOT_BYTES
            check_boot(boot, archive.extractfile(prefix + "kernel"))
            assert archive.getmember(prefix + "root").size == (last - 32 - ROOT_START) * 512


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
