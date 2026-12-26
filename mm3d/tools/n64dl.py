"""Read the game's binary display lists (OTR format, F3DEX2) and extract geometry."""
import struct, zipfile
import numpy as np
from crc64 import crc64

EXP = {0x20, 0x31, 0x32, 0x35, 0x36, 0x33, 0x42}


class Pack:
    """all files of mm.o2r, with a hash -> path map"""
    def __init__(self, path):
        self.z = zipfile.ZipFile(path)
        self.names = self.z.namelist()
        self.byhash = {crc64(n): n for n in self.names}
        self.cache = {}

    def read(self, n):
        if n not in self.cache:
            self.cache[n] = self.z.read(n)
        return self.cache[n]

    def vtx(self, n):
        b = self.read(n)
        cnt = struct.unpack_from('<I', b, 0x44)[0]
        a = np.frombuffer(b, dtype='<i2', count=cnt * 8, offset=0x48).reshape(-1, 8)
        return a[:, :3].astype(float), a  # positions, raw


def commands(b):
    p = 0x41
    while p % 8:
        p += 1
    while p < len(b):
        w0, w1 = struct.unpack_from('<II', b, p); p += 8
        op = w0 >> 24
        x = None
        if op in EXP:
            x = struct.unpack_from('<II', b, p); p += 8
        yield op, w0, w1, x
        if op == 0xDF:
            return


def hashof(x):
    return (x[0] << 32) | x[1]


def geometry(pack, name, depth=0, mats=None, start=None):
    """-> dict(tris=(N,3,3) array, tex=[names], calls=[names], mtx=bool). Follows child display lists.
    mats: {index: 4x4} of the flex matrices in segment 0x0D, start: the limb's own matrix; given both, the tris come
    out in world space with every vertex in the matrix the list loads for it"""
    out = dict(tris=[], tex=[], calls=[], mtx=False, seg=[])
    vb = {}; tseg = 0                                    # segment of the bound texture (8, 9: eye and mouth slots)
    stack = [np.eye(4) if start is None else np.asarray(start, float)]
    cur = None
    for op, w0, w1, x in commands(pack.read(name)):
        if op == 0x32:
            n = (w0 >> 12) & 0xFF; v0 = ((w0 >> 1) & 0x7F) - n
            f = pack.byhash.get(hashof(x))
            if f:
                pos, _ = pack.vtx(f)
                s = w1 // 16
                for i in range(n):
                    vb[v0 + i] = (stack[-1] @ np.append(pos[s + i], 1))[:3]
                cur = f
        elif op == 0x05:
            t = [(w0 >> 16) & 0xFF, (w0 >> 8) & 0xFF, w0 & 0xFF]
            out['tris'].append([vb[i // 2] for i in t if i // 2 in vb] if all(i // 2 in vb for i in t) else None); out['seg'].append(tseg)
        elif op == 0x06:
            for w in (w0, w1):
                t = [(w >> 16) & 0xFF, (w >> 8) & 0xFF, w & 0xFF]
                out['tris'].append([vb[i // 2] for i in t] if all(i // 2 in vb for i in t) else None); out['seg'].append(tseg)
        elif op == 0xFD:
            tseg = w1 >> 24
        elif op == 0x20:
            tseg = 0
            f = pack.byhash.get(hashof(x))
            if f:
                out['tex'].append(f)
        elif op == 0x31:
            f = pack.byhash.get(hashof(x))
            if f:
                out['calls'].append(f)
                if depth < 6 and f in pack.z.NameToInfo:
                    g = geometry(pack, f, depth + 1, mats, stack[-1])
                    out['tris'].extend(list(g['tris'])); out['seg'] += list(g['seg']); out['tex'] += g['tex']; out['calls'] += g['calls']; out['mtx'] |= g['mtx']
        elif op == 0x36:
            out['mtx'] = True
        elif op == 0xDA and (w1 >> 24) == 0x0D:
            out['mtx'] = True
            if mats is not None: stack[-1] = np.asarray(mats.get((w1 & 0xFFFFFF) // 0x40, stack[-1]), float)
    keep = [i for i, x in enumerate(out['tris']) if x is not None]
    out['seg'] = np.array([out['seg'][i] for i in keep], int)
    out['tris'] = np.array([out['tris'][i] for i in keep]) if keep else np.zeros((0, 3, 3))
    return out


def vertex_bytes(pack, name, depth=0):
    """rgb bytes (N,3) of every vertex loaded by this display list and its children"""
    out = []
    for op, w0, w1, x in commands(pack.read(name)):
        if op == 0x32:
            n = (w0 >> 12) & 0xFF
            f = pack.byhash.get(hashof(x))
            if f:
                _, a = pack.vtx(f)
                s = w1 // 16
                out.append(a[s:s + n, 6:8].astype('<i2').tobytes())
        elif op == 0x31 and depth < 6:
            f = pack.byhash.get(hashof(x))
            if f and f in pack.z.NameToInfo:
                out.append(vertex_bytes(pack, f, depth + 1))
    if depth:
        return b''.join(out)
    b = np.frombuffer(b''.join(out), np.uint8).reshape(-1, 4)[:, :3] if out else np.zeros((0, 3), np.uint8)
    return b


def is_lit(rgb):
    """lit vertices hold a unit normal scaled to 127 in their rgb bytes"""
    if not len(rgb):
        return None
    n = np.linalg.norm(rgb.astype(np.int8).astype(float), axis=1)
    return bool(np.mean((n > 105) & (n < 135)) > 0.8)
