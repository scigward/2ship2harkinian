"""how well the 3DS rooms lie on the N64 floors: python roomfit.py k n -> ../out/roomfit_k.json. For points on every N64 floor: distance to the nearest drawn 3DS surface and to the 3DS collision"""
import sys, re, json, struct, numpy as np, n64dl, cmb, rooms3ds as R3
pack = n64dl.Pack('../testbed/mm.o2r'); k, n = map(int, sys.argv[1:3]); F = R3.files(); OUT = {}
def n64col(name):
    p = next(x for x in pack.names if x.startswith('scenes/nonmq/%s/%sCollisionHeader_' % (name, name)) and x.count('/') == 3); b = pack.read(p); o = b.find(b'\xef\xbe\xad\xde'); o = 64
    nv = struct.unpack_from('<i', b, o + 12)[0]; V = np.frombuffer(b, '<i2', nv * 3, o + 16).reshape(-1, 3).astype(float); o += 16 + nv * 6; nt = struct.unpack_from('<I', b, o)[0]
    T = np.frombuffer(b, np.dtype([('type', '<u2'), ('v', '<u2', 3), ('n', '<i2', 3), ('d', '<i2')]), nt, o + 4); return V, T, b, o + 4 + nt * 16
def floors(V, T):
    P = V[T['v'] & 0x1FFF]; return P[T['n'][:, 1] / 32767. > .5]
def heights(P, q):
    """for points q (x, y, z): distance from y to the nearest height of the triangles P above or below that point"""
    a, b, c = P[:, 0], P[:, 1], P[:, 2]; d = (b[:, 2] - c[:, 2]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 2] - c[:, 2]); ok = abs(d) > 1e-6; a, b, c, d = a[ok], b[ok], c[ok], d[ok]; out = np.full(len(q), np.nan)
    for i in range(0, len(q), 256):
        x, y, z = q[i:i + 256].T[..., None]; u = ((b[:, 2] - c[:, 2]) * (x - c[:, 0]) + (c[:, 0] - b[:, 0]) * (z - c[:, 2])) / d; v = ((c[:, 2] - a[:, 2]) * (x - c[:, 0]) + (a[:, 0] - c[:, 0]) * (z - c[:, 2])) / d
        h = np.where((u > -1e-3) & (v > -1e-3) & (u + v < 1.001), u * a[:, 1] + v * b[:, 1] + (1 - u - v) * c[:, 1] - y, np.inf); j = abs(h).argmin(1); h = h[np.arange(len(h)), j]; out[i:i + 256] = np.where(np.isfinite(h), h, np.nan)
    return out
if __name__ == '__main__':
    S = sorted({x.split('/')[2] for x in pack.names if x.startswith('scenes/nonmq/') and 'CollisionHeader_' in x})
    for s in S[k::n]:
        l = s.lower()
        if l + '_info.zsi' not in F: OUT[s] = 'no 3DS scene'; continue
        try:
            V, T, _, _ = n64col(s); A = floors(V, T); r = np.random.default_rng(0); ar = np.linalg.norm(np.cross(A[:, 1] - A[:, 0], A[:, 2] - A[:, 0]), axis=1); i = r.choice(len(A), 1500, p=ar / ar.sum()); w = r.dirichlet((1, 1, 1), 1500); q = np.einsum('nk,nkj->nj', w, A[i])
            W, U, _ = R3.collision(R3.read(l + '_info.zsi')); D = []; tri = 0; ro = sorted((f for f in F if re.fullmatch(re.escape(l) + r'_\d+_info\.zsi', f)), key=lambda f: int(f.split('_')[-2]))
            for f in ro:
                for _, m in R3.models(R3.read(f)):
                    c = cmb.load(m)
                    for md in c.mesh_data:
                        if md['tris']: X = np.array([v['pos'] for v in md['verts']], float); D.append(X[np.array(md['tris'])]); tri += len(md['tris'])
            h = heights(np.concatenate(D), q); g = heights(floors(W, U), q); st = lambda x: dict(none=round(float(np.isnan(x).mean()), 3), within1=round(float((abs(x) < 1).mean()), 3), within5=round(float((abs(x) < 5).mean()), 3), p95=round(float(np.nanpercentile(abs(x), 95)), 1) if not np.isnan(x).all() else None)
            OUT[s] = dict(rooms=len(ro), tris=tri, n64col=len(T), col3=len(U), drawn=st(h), col=st(g))
        except Exception as e: OUT[s] = 'ERR ' + repr(e)[:200]
    json.dump(OUT, open('../out/roomfit_%d.json' % k, 'w'))
