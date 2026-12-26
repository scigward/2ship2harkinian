"""Read the messages (GMSG) and the letters (GZFX) of the 3DS game, and the N64 messages of mm.o2r."""
import struct, sys
import numpy as np

A16 = {0x11: 1, 0x15: 1, 0x1c: 1, 0x22: 1, 0x25: 1, 0x26: 1, 0x29: 1, 0x2a: 1, 0x2b: 1, 0x2d: 1, 0x2f: 1, 0x31: 1, 0x3a: 1}  # codes with one u16


def files():
    import mm3d
    r = mm3d.Dump().r
    return {p: r.read(o, s) for p, o, s in r.walk() if p in ('/message/ltn16.gzf', '/message/us/use.gmsg')}


def tokens(d):
    """a message -> [str | (code, args...)]; 7F starts a code, codes and arguments are aligned from the message start"""
    out, i, t = [], 0, b''
    while True:
        if d[i] != 0x7f:
            t += d[i:i + 1]; i += 1; continue
        if t: out.append(t.decode('utf8')); t = b''
        i = i + 2 & ~1
        op, = struct.unpack_from('<H', d, i); i += 2
        a = ()
        if op == 0x32:                                   # sound: u32
            i = i + 3 & ~3; a = struct.unpack_from('<I', d, i); i += 4
        elif op == 0x20:                                 # one word or its plural, for the number of code a[0]
            n, = struct.unpack_from('<H', d, i); i += 2
            e = d.index(0, i); i2 = e + 2 & ~1; f = d.index(0, i2); a = (n, d[i:e].decode('utf8'), d[i2:f].decode('utf8')); i = f + 2 & ~1
        elif op in A16:
            a = struct.unpack_from('<H', d, i); i += 2
        out.append((op,) + a)
        if op == 0:
            assert not any(d[i:]), d[i:]
            return out


def messages(b):
    """{id: (header, tokens)}, header = next id, price, 0x3fff, box, icon"""
    assert b[:4] == b'GMSG'
    n, = struct.unpack_from('<I', b, 8)
    E = [struct.unpack_from('<6H2I', b, 16 + i * 20) for i in range(n)]
    return {e[0]: (e[1:6], tokens(b[e[6]:e[6] + e[7]])) for e in E}


def letters(b):
    """{char: (18x16 pixels 0..15, width, left)} of the GZFX font: cells of 16x18 on 4 bit sheets in 8x8 Morton tiles"""
    assert b[:4] == b'GZFX', b[:4]
    q = np.arange(64); x = q & 1 | q >> 1 & 2 | q >> 2 & 4; y = q >> 1 & 1 | q >> 2 & 2 | q >> 3 & 4
    S = []
    for o, h in ((0x1680, 256), (0x9680, 256), (0x11680, 128)):
        d = np.frombuffer(b, np.uint8, 128 * h, o); im = np.zeros((h, 256), np.uint8)
        for i, t in enumerate(np.stack([d & 15, d >> 4], 1).reshape(-1, 64)): im[i // 32 * 8 + y, i % 32 * 8 + x] = t
        S.append(im)
    out = {}
    for i in range(struct.unpack_from('<I', b, 0x14)[0]):
        c, w, s, l, u, v = struct.unpack_from('<I3H2B', b, 0x48 + 12 * i)
        out[chr(c)] = S[s][v * 18:v * 18 + 18, u * 16:u * 16 + 16], w, l
    return out


def n64(b):
    """the TextMM resource -> [(header, bytes)], header = id, box, position, icon, next id, two prices"""
    n, = struct.unpack_from('<I', b, 0x40); p = 0x44; out = []
    for _ in range(n):
        h = struct.unpack_from('<HBB4H', b, p); l, = struct.unpack_from('<I', b, p + 12); p += 16
        out.append((h, b[p:p + l])); p += l
    assert p == len(b)
    return out


def flat(t):
    return ''.join(x if isinstance(x, str) else '<%s>' % ' '.join('%x' % y if isinstance(y, int) else y for y in x) for x in t)


if __name__ == '__main__':
    M = messages(files()['/message/us/use.gmsg'])
    for i in ([int(x, 16) for x in sys.argv[1:]] or sorted(M)):
        print('%04x' % i, [hex(x) for x in M[i][0]], flat(M[i][1]).replace('\n', '\\n'))
