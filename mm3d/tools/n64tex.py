"""N64 texture resources of the o2r, decoded for review sheets (color-indexed ones as gray indices)"""
import struct, numpy as np


def decode(b):
    fmt, w, h, n = struct.unpack_from('<IIII', b, 0x40); p = np.frombuffer(b, np.uint8, n, 0x50)
    if fmt == 1: return p.reshape(h, w, 4)
    if fmt == 2:
        v = p.view('>u2').reshape(h, w).astype(np.uint32)
        return np.dstack([(v >> 11 & 31) * 255 // 31, (v >> 6 & 31) * 255 // 31, (v >> 1 & 31) * 255 // 31, (v & 1) * 255]).astype(np.uint8)
    if fmt in (3, 5, 7):                                    # 4 bits a texel
        q = np.dstack([p >> 4, p & 15]).reshape(h, w) * 17
    else: q = p[:w * h].reshape(h, w)
    if fmt == 8: return np.dstack([p[0::2].reshape(h, w)] * 3 + [p[1::2].reshape(h, w)]) if n == 2 * w * h else np.dstack([q] * 3 + [np.full_like(q, 255)])
    return np.dstack([q, q, q, np.full_like(q, 255)]).astype(np.uint8)
