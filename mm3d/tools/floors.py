"""3DS floors -> alt/scenes/nonmq/<SCENE>/<SCENE>CollisionHeader_*: floors.py out.o2r [regex of scenes]. Cameras, water and floor types also come from the 3DS file"""
import sys, re, struct, zipfile, numpy as np
import n64, rooms3ds as R3, n64dl
KEEP = {'Z2_LAST_ZORA': 'another dungeon on the 3DS', 'SPOT00': 'no rooms on the 3DS', 'Z2_MITURIN_BS': 'arena differs'}
CAMERAS = 0x5B                                             # the N64 game knows camera settings below this one


def corners(V, t): return tuple(sorted(map(tuple, V[t['v'] & 0x1FFF].astype(int).tolist())))


def header(b, exits, old, keep=()):
    """the 3DS collision as a 2 Ship file. exits: the highest exit of the N64 scene, old: (vertices, triangles, types, cameras) of the N64 floor, keep: N64 triangles that the 3DS game has in an object"""
    V, T, _ = R3.collision(b); add = np.zeros(len(keep), T.dtype)
    for k in ('type', 'v', 'n', 'd') if len(add) else (): add[k] = keep[k]
    add['v'] += len(V); V = np.concatenate([V, old[0]]) if len(add) else V; T = np.concatenate([T, add]); w = next(w for c, n, w in R3.header(b) if c == 3) + 0x10
    lo = V.min(0); hi = V.max(0); ns, nc, nw = struct.unpack_from('<3H', b, w + 0x12); ps, pc, pw = struct.unpack_from('<3I', b, w + 0x20); box = struct.unpack_from('<6h', b, w + 2)
    out = struct.pack('<6hi', *box, len(V)) + V.astype('<i2').tobytes() + struct.pack('<I', len(T))
    v0 = V[T['v'][:, 0] & 0x1FFF]; dist = np.round(-(T['n'] / 32767. * v0).sum(1)).astype(int); assert abs(dist).max() < 32768; n3 = len(T) - len(add); assert abs(dist - T['d'])[:n3].max() < 40, abs(dist - T['d'])[:n3].max()
    cam3 = [struct.unpack_from('<Hh', b, pc + 0x10 + 8 * i) for i in range(nc)]; mine = {}      # triangles that both games have keep the N64 floor type, with the 3DS light number
    if cam3 == [x[:2] for x in old[3]]: mine = {corners(old[0], t): int(t['type']) for t in old[1]}
    T = T.copy(); more = {}; put = lambda c, a: more.setdefault((c, a), ns + len(more))
    for n, t in enumerate(T):
        i = mine.get(corners(V, t)) if n < n3 else int(t['type'])
        if i is not None: c, a = map(int, old[2][i]); t['type'] = put(c & ~0x7C0 | struct.unpack_from('<I', b, ps + 0x14 + 8 * int(t['type']))[0] & 0x7C0 if n < n3 else c, a)
    for t, d in zip(T, dist): out += struct.pack('<4H3hh', t['type'], *t['v'], *t['n'], d)
    out += struct.pack('<I', ns + len(more))
    for i in range(ns):
        a, c = struct.unpack_from('<2I', b, ps + 0x10 + 8 * i)
        if a >> 8 & 0x1F > exits: a &= ~0x1F00                # an exit to a place that only the 3DS game has
        out += struct.pack('<2I', c, a)
    out += b''.join(struct.pack('<2I', *k) for k in more)
    cams, pos = [], []
    for i in range(nc):
        kind, n, p = struct.unpack_from('<HhI', b, pc + 0x10 + 8 * i); cams.append(struct.pack('<Hhi', kind if kind < CAMERAS else 1, n, len(pos) if p else 0)); pos += [b[p + 0x10 + 6 * k:p + 0x16 + 6 * k] for k in range(abs(n))] if p else []
    out += struct.pack('<I', nc) + b''.join(cams) + struct.pack('<i', len(pos)) + b''.join(pos) + struct.pack('<i', nw)
    for i in range(nw): x = struct.unpack_from('<5hHI', b, pw + 0x10 + 16 * i); out += struct.pack('<5hI', *x[:5], x[6])
    return out


if __name__ == '__main__':
    out = sys.argv[1]; pat = re.compile(sys.argv[2] if len(sys.argv) > 2 else '.'); sys.argv = ['x', '0', '1']
    import colcmp as X, roomfit as RF
    F = R3.files(); done = []
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        for s in X.names:
            if s in KEEP or not pat.search(s) or s.lower() + '_info.zsi' not in F: continue
            V, T, b, o = RF.n64col(s); S, cams, _, _ = X.n64tail(b, o); path = next(x for x in RF.pack.names if x.startswith('scenes/nonmq/%s/%sCollisionHeader_' % (s, s)) and x.count('/') == 3)
            P = V[T['v'] & 0x1FFF]; keep = T[((abs(P[..., [0, 2]]) < 361).all((1, 2))) & ((P[..., 1] >= 0) & (P[..., 1] <= 440)).all(1)] if s == 'Z2_SEA_BS' else ()     # the platform of Gyorg
            d = header(R3.read(s.lower() + '_info.zsi'), max(int(x) >> 8 & 0x1F for x in S[:, 1]), (V, T, S, cams), keep); z.writestr('alt/' + path, b[:64] + d); z.writestr('mm3d/scenes/%s/floor' % s, n64.header(b'OBLB') + struct.pack('<I', 4) + b'RMF1'); done.append(s)
    print(len(done), 'floors')
