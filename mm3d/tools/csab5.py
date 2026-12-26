"""MM3D .csab clips (subversion 5): one quantized sample per frame per track"""
import struct
import numpy as np


def load(b):
    """-> (frames, {bone: {track 0..8: samples}}), tracks tx ty tz rx ry rz sx sy sz"""
    assert b[:4] == b'csab' and struct.unpack_from('<I', b, 8)[0] == 5
    frames = struct.unpack_from('<I', b, 0x34)[0] + 1
    n, nb = struct.unpack_from('<II', b, 0x3C)
    table = struct.unpack_from('<%dh' % nb, b, 0x44)
    ofs = struct.unpack_from('<%dI' % n, b, (0x44 + 2 * nb + 3) & ~3)
    out = {}
    for bone, k in enumerate(table):
        if k < 0: continue
        o = 0x24 + ofs[k]; assert b[o:o + 4] == b'anod'
        tr = {}
        for i, t in enumerate(struct.unpack_from('<9H', b, o + 8)):
            if not t: continue
            assert b[o + t + 1] == 1, 'track type'
            c = struct.unpack_from('<H', b, o + t + 2)[0]; sc, of = struct.unpack_from('<ff', b, o + t + 4)
            tr[i] = -of + sc * np.frombuffer(b, '<u2' if i < 3 else '<i2', c, o + t + 12).astype(float)      # places are unsigned, turns signed
        out[bone] = tr
    return frames, out


def rot(e):
    """(...,3) XYZ angles -> (...,3,3), Z @ Y @ X like cmb.euler_mat"""
    c, s = np.cos(e), np.sin(e); cx, cy, cz = np.moveaxis(c, -1, 0); sx, sy, sz = np.moveaxis(s, -1, 0)
    return np.stack([np.stack([cz * cy, cz * sy * sx - sz * cx, cz * sy * cx + sz * sx], -1),
                     np.stack([sz * cy, sz * sy * sx + cz * cx, sz * sy * cx - cz * sx], -1),
                     np.stack([-sy, cy * sx, cy * cx], -1)], -2)


def locals_(bones, clip):
    """-> translation (F,B,3), rotation (F,B,3,3), scale (F,B,3) of every bone in its parent"""
    F, an = clip; B = len(bones)
    v = np.zeros((F, B, 9))
    for i, bn in enumerate(bones):
        v[:, i] = [*bn['pos'], *bn['rot'], *bn['scale']]
        for t, s in an.get(i, {}).items(): v[:, i, t] = s[np.minimum(np.arange(F), len(s) - 1)]
    return v[..., :3], rot(v[..., 3:6]), v[..., 6:]


def world(bones, clip):
    """-> (F,B,4,4)"""
    T, R, S = locals_(bones, clip); F, B = T.shape[:2]
    M = np.zeros((F, B, 4, 4)); M[..., 3, 3] = 1; M[..., :3, :3] = R * S[..., None, :]; M[..., :3, 3] = T
    for i, bn in enumerate(bones):
        if bn['parent'] >= 0: M[:, i] = M[:, bn['parent']] @ M[:, i]
    return M
