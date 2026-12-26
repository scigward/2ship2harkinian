"""the scenes of the 3DS dump: files() -> {name: bytes}, header(b) -> [(command, count, word)], models(b) -> [(offset, cmb)], collision(b) -> (vertices, triangles, types)"""
import struct, re, functools, numpy as np, mm3d, lzs, cmb
_D = None
def dump():
    global _D
    _D = _D or mm3d.Dump(); return _D
def files(): return {p.split('/')[-1]: (o, s) for p, o, s in dump().r.walk() if p.lower().startswith('/scene') and p.endswith('.zsi')}
F = None
@functools.lru_cache(None)
def read(name):
    global F
    F = F or files(); o, s = F[name]; b = dump().r.read(o, s); return lzs.decompress(b) if b[:3] == b'LzS' else b
def header(b):
    out = []; at = 0x10
    while at < len(b) - 8:
        c, n, _, w = struct.unpack_from('<BBHI', b, at); out.append((c, n, w)); at += 8
        if c == 0x14: return out
def models(b): return [(m.start(), b[m.start():m.start() + struct.unpack_from('<I', b, m.start() + 4)[0]]) for m in re.finditer(b'cmb ', b)]
def collision(b):
    w = next(w for c, n, w in header(b) if c == 3) + 0x10; nv, nt = struct.unpack_from('<HH', b, w + 0x0E); pv, pt, ps, pc = struct.unpack_from('<4I', b, w + 0x18)
    V = np.frombuffer(b, '<i2', nv * 3, pv + 0x10).reshape(-1, 3).astype(float); T = np.frombuffer(b, np.dtype([('type', '<u2'), ('v', '<u2', 3), ('n', '<i2', 3), ('z', '<u2'), ('d', '<f4')]), nt, pt + 0x10); return V, T, (w, ps, pc)
if __name__ == '__main__':
    F = files(); print(len(F), sorted(F)[:6]); s = read('z2_clocktower_info.zsi'); print([(hex(c), n, hex(w)) for c, n, w in header(s)]); V, T, x = collision(s); print(len(V), len(T), V.min(0), V.max(0), T[:2], x, np.unique(T['v'][:, 0] >> 13, return_counts=True))
    r = read('z2_clocktower_0_info.zsi'); print([(hex(c), n, hex(w)) for c, n, w in header(r)]); M = models(r); print([(hex(o), len(m)) for o, m in M])
    for o, m in M:
        c = cmb.load(m); print(len(c.mesh_data), 'meshes', sum(len(q['tris']) for q in c.mesh_data), 'triangles', len(c.materials), 'materials', len(c.bones), 'bones', len(c.textures), 'textures', [t['rgba'] is None for t in c.textures].count(True))
        P = np.array([v['pos'] for q in c.mesh_data for v in q['verts']], float); print(P.min(0), P.max(0), 'blend', sum(c.materials[q['mat']]['blend'] for q in c.mesh_data), 'vcol', sum(q['vcol'] for q in c.mesh_data), {tuple(m['cols'][2]) for m in c.materials}, {len(m['maps']) for m in c.materials}, {tuple(k['how'][2] for k in m['coords']) for m in c.materials})
