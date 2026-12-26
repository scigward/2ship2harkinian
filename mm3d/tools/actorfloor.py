"""Actors of the N64 rooms whose floor is at another height on the 3DS -> ../out/actorfloor.json"""
import sys, re, struct, json, zipfile, collections, numpy as np; sys.argv = ['x', '0', '1']
import roomfit as RF, rooms3ds as R3
def tris(V, T):
    P = V[(T['v'] & 0x1FFF).astype(int)]; up = T['n'][:, 1] > 0.3 * 32767; return P[up]
def heights(P, x, z):
    """every floor height at x, z"""
    a, b, c = P[:, 0], P[:, 1], P[:, 2]; d = (b[:, 2] - c[:, 2]) * (a[:, 0] - c[:, 0]) + (c[:, 0] - b[:, 0]) * (a[:, 2] - c[:, 2]); ok = np.abs(d) > 1e-6; d = np.where(ok, d, 1)
    u = ((b[:, 2] - c[:, 2]) * (x - c[:, 0]) + (c[:, 0] - b[:, 0]) * (z - c[:, 2])) / d; v = ((c[:, 2] - a[:, 2]) * (x - c[:, 0]) + (a[:, 0] - c[:, 0]) * (z - c[:, 2])) / d
    k = ok & (u >= -.001) & (v >= -.001) & (u + v <= 1.001); return (u * a[:, 1] + v * b[:, 1] + (1 - u - v) * c[:, 1])[k]
def below(P, x, y, z):
    h = heights(P, x, z); h = h[h <= y + 12]; return float(h.max()) if len(h) else None
def entries(b, at, n): return [struct.unpack_from('<h3h3hH', b, at + 16 * i) for i in range(n)]
def lists(b):
    """the actor lists in a room file: command 1, count, entries, then the next command"""
    at = 64
    while (at := b.find(b'\1\0\0\0', at)) >= 0:
        n = struct.unpack_from('<I', b, at + 4)[0] if at + 8 <= len(b) else 0; end = at + 8 + 16 * n
        if 0 < n < 256 and end + 4 <= len(b) and struct.unpack_from('<I', b, end)[0] < 0x20 and all((e[0] & 0xFFF) < 0x2B2 for e in entries(b, at + 8, n)): yield entries(b, at + 8, n); at = end
        else: at += 1
def actors64(s):
    out = {}
    for n in RF.pack.names:
        m = re.match(r'scenes/nonmq/%s/%s_room_(\d+)(Set_\w+)?$' % (s, s), n)
        if m:
            for i, L in enumerate(lists(RF.pack.read(n))): out[n.split('/')[-1], i] = (int(m[1]), L)
    return out
if __name__ == '__main__':
    F = R3.files(); rep = {}; tot = 0
    for s in sorted({x.split('/')[2] for x in RF.pack.names if x.startswith('scenes/nonmq/') and 'CollisionHeader_' in x}):
        if s.lower() + '_info.zsi' not in F: continue
        V, T, _, _ = RF.n64col(s); W, U, _ = R3.collision(R3.read(s.lower() + '_info.zsi')); A = tris(V, T); B = tris(W, U); seen = {}
        for name, (room, L) in actors64(s).items():
            for e in L:
                k = (e[0] & 0xFFF, *e[1:4], room)
                if k in seen: continue
                a, b = below(A, *e[1:4]), below(B, *e[1:4]); seen[k] = 1; tot += 1
                if (a is None) != (b is None) or (a is not None and abs(a - b) > 4): rep.setdefault(s, []).append((*k, a and round(a, 1), b and round(b, 1)))
    json.dump(rep, open('../out/actorfloor.json', 'w')); print(tot, 'places,', sum(map(len, rep.values())), 'with another floor in', len(rep), 'scenes')
    for s, r in sorted(rep.items(), key=lambda x: -len(x[1])): print(s, len(r), 'standing', sum(1 for q in r if q[5] is not None and abs(q[2] - q[5]) < 6), r[:5])
