import struct, sys

def decompress(data):
    assert data[:4] == b"LzS\x01", "no LzS magic"
    dsize, csize = struct.unpack_from("<II", data, 8)
    assert len(data) == csize + 0x10, "compressed size mismatch"
    buf = bytearray(4096)
    out = bytearray()
    w = 0xFEE
    i = 0x10
    n = len(data)
    while i < n:
        flags = data[i]; i += 1
        for _ in range(8):
            if flags & 1:
                b = data[i]; i += 1
                out.append(b); buf[w] = b; w = (w + 1) & 4095
            else:
                lo = data[i]; hi = data[i + 1]; i += 2
                r = lo | ((hi & 0xF0) << 4)
                for _ in range((hi & 0x0F) + 3):
                    b = buf[r]
                    out.append(b); buf[w] = b
                    r = (r + 1) & 4095; w = (w + 1) & 4095
            flags >>= 1
            if i >= n: break
    assert len(out) == dsize, f"size mismatch {len(out)} != {dsize}"
    return bytes(out)

if __name__ == "__main__":
    src, dst = sys.argv[1], sys.argv[2]
    open(dst, "wb").write(decompress(open(src, "rb").read()))
    print("ok", dst)
