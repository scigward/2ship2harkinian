import struct, sys, os

def cstr(b, o):
    e = b.index(0, o)
    return b[o:e].decode("ascii", "replace")

def parse(b):
    assert b[:4] == b"GAR\x02", "not GAR2"
    size, ntypes, nfiles, hsize, np_, fp = struct.unpack_from("<IHHIII", b, 4)
    types = []
    for t in range(ntypes):
        cnt, lst, nm, _ = struct.unpack_from("<IIII", b, 0x20 + t * 0x10)
        idx = [] if lst == 0xFFFFFFFF else list(struct.unpack_from(f"<{cnt}I", b, lst))
        types.append((cstr(b, nm), idx))
    files = []
    for i in range(nfiles):
        fsz, sn, fn = struct.unpack_from("<III", b, np_ + i * 12)
        off = struct.unpack_from("<I", b, fp + i * 4)[0]
        files.append((cstr(b, fn), off, fsz))
    return types, files

if __name__ == "__main__":
    b = open(sys.argv[1], "rb").read()
    if b[:4] == b"LzS":
        import lzs
        b = lzs.decompress(b)
    types, files = parse(b)
    for name, idx in types:
        print(f"type {name}: {len(idx)} files")
    if len(sys.argv) > 2:
        out = sys.argv[2]
        for name, off, sz in files:
            p = os.path.join(out, name.replace("\\", "/"))
            os.makedirs(os.path.dirname(p), exist_ok=True)
            open(p, "wb").write(b[off:off + sz])
        print("wrote", len(files), "files to", out)
    else:
        for name, off, sz in files[:60]:
            print(f"{sz:>9} {name}")
