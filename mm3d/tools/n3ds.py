import struct, sys, os

ROM = open("rom.txt", encoding="utf-8").read()
MEDIA = 0x200


def u32(b, o): return struct.unpack_from("<I", b, o)[0]
def u64(b, o): return struct.unpack_from("<Q", b, o)[0]
def align(v, a): return (v + a - 1) // a * a


class Romfs:
    def __init__(self, f, base):
        self.f, self.base = f, base
        f.seek(base)
        h = f.read(0x60)
        assert h[:4] == b"IVFC", "no IVFC"
        master = u32(h, 8)
        self.l3 = base + align(0x60 + master, 0x1000)
        f.seek(self.l3)
        hd = f.read(0x28)
        self.dir_meta, self.dir_meta_len = u32(hd, 0xC), u32(hd, 0x10)
        self.file_meta, self.file_meta_len = u32(hd, 0x1C), u32(hd, 0x20)
        self.data = u32(hd, 0x24)
        f.seek(self.l3 + self.dir_meta); self.dm = f.read(self.dir_meta_len)
        f.seek(self.l3 + self.file_meta); self.fm = f.read(self.file_meta_len)

    def walk(self, off=0, path=""):
        # dir entry: parent, sibling, child dir, child file, hash next, name len, name
        dm, fm = self.dm, self.fm
        child_dir, child_file = u32(dm, off + 8), u32(dm, off + 12)
        fo = child_file
        while fo != 0xFFFFFFFF:
            sib, dataoff, size, _, nlen = u32(fm, fo + 4), u64(fm, fo + 8), u64(fm, fo + 16), u32(fm, fo + 24), u32(fm, fo + 28)
            name = fm[fo + 32: fo + 32 + nlen].decode("utf-16le")
            yield path + "/" + name, dataoff, size
            fo = sib
        do = child_dir
        while do != 0xFFFFFFFF:
            sib, cd, cf, _, nlen = u32(dm, do + 4), u32(dm, do + 8), u32(dm, do + 12), u32(dm, do + 16), u32(dm, do + 20)
            name = dm[do + 24: do + 24 + nlen].decode("utf-16le")
            yield from self.walk(do, path + "/" + name)
            do = sib

    def read(self, dataoff, size):
        self.f.seek(self.l3 + self.data + dataoff)
        return self.f.read(size)


def game(f):
    """where the game itself starts: the first partition of a cartridge (.3ds, .cci) or the first content of a .cia"""
    f.seek(0); h = f.read(0x200)
    if h[0x100:0x104] == b"NCSD": return u32(h, 0x120) * MEDIA
    return sum(align(n, 64) for n in (u32(h, 0), u32(h, 8), u32(h, 12), u32(h, 16)))


def open_romfs(path=ROM):
    f = open(path, "rb")
    p0 = game(f)
    f.seek(p0)
    n = f.read(0x200)
    assert n[0x100:0x104] == b"NCCH", "not NCCH"
    flags = n[0x188:0x190]
    print("ncch flags", flags.hex(), "(noCrypto bit 0x4 of flags[7]:", bool(flags[7] & 4), ")", file=sys.stderr)
    romfs_off, romfs_len = u32(n, 0x1B0) * MEDIA, u32(n, 0x1B4) * MEDIA
    return f, Romfs(f, p0 + romfs_off)


if __name__ == "__main__":
    f, r = open_romfs()
    for p, o, s in r.walk():
        print(f"{s:>10}  {p}")
