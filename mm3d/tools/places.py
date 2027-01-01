"""Places that moved on the 3DS: actors, start points, doors between rooms and walking paths -> places.py out.o2r. Only positions and directions change, the N64 game keeps its own types and settings"""
import sys, re, struct, zipfile, collections, json, numpy as np
out_ = sys.argv[1] if len(sys.argv) > 1 else '../out/places.o2r'; sys.argv = ['x', '0', '1']
import actorfloor as A, actorlists as L, roomfit as RF, rooms3ds as R3
import paths3ds as P3, cscams
from floors import KEEP
OWL = 0xFD, 0x176      # the objects of the owl and of the song stone
OWLS = {'Z2_10YUKIYAMANOMURA': 9, 'Z2_10YUKIYAMANOMURA2': 9, 'Z2_20SICHITAI': 11, 'Z2_20SICHITAI2': 11}  # start points beside the owl statues that the 3DS game moved
log = collections.Counter(); notes = []
def match(L64, best, M):
    """index in L64 -> 3DS entry with the same type and settings, the nearest ones first"""
    cand = sorted((sum((a - b) ** 2 for a, b in zip(e[1:4], q[1:4])), i, j) for i, e in enumerate(L64) for j, q in enumerate(best) if M.get(q[0] & 0xFFF) == e[0] & 0xFFF and (q[7] == e[7] or (e[0] & 0xFFF == 547 and q[7] & 15 == e[7] & 15))); I, J, out = set(), set(), {}
    for d, i, j in cand:
        if i not in I and j not in J: I.add(i); J.add(j); out[i] = best[j]
    return out
def place(e, q, floors, where):
    """one entry at its 3DS place, or moved with the floor under it"""
    if q:
        new = (e[0], *q[1:4], e[4], (q[5] & ~0x7F | e[5] & 0x7F) if (e[0] & 0xF000) == 0 else e[5], e[6], e[7]); log['moved' if new[1:4] != e[1:4] else 'same place'] += 1
        if new[1:4] != e[1:4]: notes.append((where, e[0] & 0xFFF, e[7], e[1:4], q[1:4]))
        return new
    if e[0] & 0xFFF == 51 and e[1:4] == (2432, 41, -185): e = (e[0], 2844, 41, -54, *e[4:])      # its island is gone, the 3DS plant grows here
    a, b = A.below(floors[0], *e[1:4]), A.below(floors[1], e[1], e[2] + 20, e[3])
    if a is None or abs(a - e[2]) > 12: log['no match, not on the ground'] += 1; return e
    if b is None or abs(a - b) > 60: log['no match, no ground near'] += 1; notes.append((where, e[0] & 0xFFF, e[7], e[1:4], 'floor %s -> %s' % (a, b))); return e
    log['no match, moved with the ground' if abs(a - b) > 1 else 'no match, same ground'] += 1; return (*e[:2], round(e[2] + b - a), *e[3:])
def pack(E): return b''.join(struct.pack('<h3h3hH', *e) for e in E)
def patch(b, at, new): return b[:at] + pack(new) + b[at + 16 * len(new):]
def starts(b, n):
    """offsets of the start point lists: command 0, count, entries of actor 0"""
    pat = struct.pack('<II', 0, n); at = 64; out = []
    while (at := b.find(pat, at)) >= 0:
        if at + 8 + 16 * n > len(b): break
        E = A.entries(b, at + 8, n)
        if all(e[0] & 0xFFF == 0 and e[4] == 7 and e[6] == 127 for e in E): out.append(at + 8); at += 8 + 16 * n
        else: at += 4
    return out
def scenefiles(s): return [n for n in RF.pack.names if re.match(r'scenes/nonmq/%s/%s(Set_\w+)?$' % (s, s), n)]
def doors(b, n):
    """offset of the list of doors between rooms: command 14, count, entries"""
    at = b.find(struct.pack('<II', 14, n), 64); return at + 8 if at >= 0 else None
def walk(P, Q, Q2):
    """the 3DS points for path P: the one with the same number, or another one when paths were inserted. Links and values stay"""
    d = lambda q: max(max(abs(a - b) for a, b in zip(x, y)) for x, y in zip(P[3], q[3])) if q[0] == P[0] else 1e6
    if d(Q) < 1500 or P[0] != Q[0] and max(abs(a - b) for x, y in ((P[3][0], Q[3][0]), (P[3][-1], Q[3][-1])) for a, b in zip(x, y)) < 1500: return Q[3]
    best = min(Q2, key=d); return best[3] if d(best) < 1500 else P[3]
def objects(b, more):
    """adds object numbers to the list of a room: command 11, count, numbers"""
    at = 64
    while True:
        at = b.index(struct.pack('<I', 11), at); n = struct.unpack_from('<I', b, at + 4)[0]
        if 0 < n < 33 and struct.unpack_from('<I', b, at + 8 + 2 * n)[0] in (1, 20): break
        at += 1
    O = struct.unpack_from('<%dH' % n, b, at + 8); O2 = O + tuple(o for o in more if o not in O); assert len(O2) <= 35
    return b[:at] + struct.pack('<II%dH' % len(O2), 11, len(O2), *O2) + b[at + 8 + 2 * n:], O, O2
def owl(files, M):
    """the owl, the song stone and their trigger stand in another room of the swamp"""
    for s in ('Z2_20SICHITAI', 'Z2_20SICHITAI2'):
        A0, A1 = ('alt/scenes/nonmq/%s/%s_room_0%d' % (s, s, i) for i in (0, 1)); get = lambda n: files.get(n) or RF.pack.read(n[4:]); gone = lambda e: (e[0] & 0xFFF, e[7]) in ((0xAF, 0xF18B), (0x15C, 3), (0x1AB, 0x200B))
        b = get(A1); E = next(A.lists(b)); at = b.index(struct.pack('<II', 1, len(E)) + pack(E)); keep = [e for e in E if not gone(e)]; take = [e for e in E if gone(e)]; assert len(take) == 3; files[A1] = b[:at] + struct.pack('<II', 1, len(keep)) + pack(keep) + b[at + 8 + 16 * len(E):]
        Q = {(M.get(q[0] & 0xFFF), q[7]): q for x in L.lists3(s, 0) for q in x}; take = [(e[0], *Q[e[0] & 0xFFF, e[7]][1:4], e[4], Q[e[0] & 0xFFF, e[7]][5] & ~0x7F | e[5] & 0x7F, *e[6:]) for e in take]
        b = get(A0); E = next(A.lists(b)); at = b.index(struct.pack('<II', 1, len(E)) + pack(E)); files[A0], O, O2 = objects(b[:at] + struct.pack('<II', 1, len(E) + 3) + pack(E + take) + b[at + 8 + 16 * len(E):], OWL); print('owl moved', take, O, '->', O2)
def aligned(C, C3):
    """the 3DS cameras in the order of the N64 ones. The towers have them in another order, so a changed camera needs the only partner of its kind"""
    rest = [c for c in C3 if c not in C]; kind = lambda c: (c[0], c[1], c[2][2][1:]); R = [kind(c) for c in rest]
    return [c if c in C3 or R.count(kind(c)) != 1 else rest[R.index(kind(c))] for c in C]
def cameras(b, C3):
    """the points of the fixed cameras, for each camera with the same setting"""
    for at, C in cscams.cams64(b):
        q = min((x for x in C3 if len(x) >= len(C)), key=lambda x: sum(i != j for i, j in zip(x, C)), default=None); at += 8
        for i, (s, k, P) in enumerate(C):
            if q and q[i] != C[i] and q[i][:2] == (s, k): b = b[:at + 4] + b''.join(struct.pack('<3h', *v) for v in q[i][2]) + b[at + 4 + 6 * k:]; log['cameras moved'] += 1
            at += 4 + 6 * k
    return b
def bank(files):
    """moves the bank teller, his statue and the target point, and drops the stairs that the 3DS room already has and the copy of the owl statue, which has another place on the 3DS"""
    W = 'alt/scenes/nonmq/Z2_ICHIBA/Z2_ICHIBA_room_00'; S = 'alt/scenes/nonmq/Z2_CLOCKTOWER/Z2_CLOCKTOWER_room_00'; get = lambda n: files.get(n) or RF.pack.read(n[4:]); gone = lambda e: e[0] & 0xFFF in (375, 522, 337, 460, 547) or e[0] & 0xFFF == 609 and e[7] == 65044; take = []
    for n in (W, W + 'Set_000370'):
        b = get(n); E = next(A.lists(b)); at = b.index(struct.pack('<II', 1, len(E)) + pack(E)); keep = [e for e in E if not gone(e)]; take += [e for e in E if gone(e) and e[0] & 0xFFF not in (337, 460, 547)]; files[n] = b[:at] + struct.pack('<II', 1, len(keep)) + pack(keep) + b[at + 8 + 16 * len(E):]
    spot = {522: (-244, 135, -1283, 23167), 375: (-277, 126, -1273, 23167), 609: (-280, 228, -1281, 127)}
    take = [(e[0], *spot[e[0] & 0xFFF][:3], e[4], spot[e[0] & 0xFFF][3], *e[6:]) for e in take]; assert len(take) == 3
    b = get(S); E = next(A.lists(b)); at = b.index(struct.pack('<II', 1, len(E)) + pack(E)); b = b[:at] + struct.pack('<II', 1, len(E) + 3) + pack(E + take) + b[at + 8 + 16 * len(E):]
    files[S], O, O2 = objects(b, (227, 498))
    print('bank moved, objects', O, '->', O2)
if __name__ == '__main__':
    M = L.numbers(); files = {}; F = R3.files()
    for s in L.scenes():
        if s in KEEP: continue
        b3 = R3.read(s.lower() + '_info.zsi'); H, T, _, _ = RF.n64col(s); W, U, _ = R3.collision(b3); floors = A.tris(H, T), A.tris(W, U)
        # actors
        for n in RF.pack.names:
            m = re.match(r'scenes/nonmq/%s/%s_room_(\d+)(Set_\w+)?$' % (s, s), n)
            if not m or '%s_%d_info.zsi' % (s.lower(), int(m[1])) not in F: continue
            b = RF.pack.read(n); L3 = [x for x in L.lists3(s, int(m[1])) if x]; at = 64; nb = b
            for E in A.lists(b):
                at = b.index(pack(E), at); best = max((match(E, x, M) for x in L3), key=lambda x: (len(x), sum(E[i][1:4] == q[1:4] for i, q in x.items())), default={}); nb = patch(nb, at, [place(e, best.get(i), floors, n.split('/')[-1]) for i, e in enumerate(E)]); at += 16 * len(E)
            if nb != b: files['alt/' + n] = nb
        # start points, matched by their number
        heads = [h for h in L.headers3(b3) if h]; S3 = [A.entries(b3, w + 0x10, n) for h in heads for c, n, w in L.cmds(b3, h) if c == 0]
        for n in scenefiles(s):
            b = nb = RF.pack.read(n)
            for k in range(1, 33):                         # the 3DS lists can be longer, its save statues come last
                for at in starts(b, k):
                    E = A.entries(b, at, k); q = min((x for x in S3 if len(x) >= k), key=lambda x: sum(abs(i - j) for e, f in zip(E, x) for i, j in zip(e[1:4], f[1:4])), default=None)
                    if not q: log['start lists longer than on the 3DS'] += 1; notes.append((n, 'start list', k, E[0][1:4], '%d on the 3DS' % max(map(len, S3)))); continue
                    q = [q[OWLS[s]] if s in OWLS and e[7] == 0x6FF else x for e, x in zip(E, q)]
                    new = [(e[0], *f[1:4], e[4], f[5] & ~0x7F | e[5] & 0x7F, e[6], f[7] if f[7] & 0xFF == 0xFF else e[7]) for e, f in zip(E, q)]; log['start points'] += k; log['start points moved'] += sum(x[1:4] != y[1:4] for x, y in zip(new, E)); log['start cameras gone'] += sum(x[7] != y[7] for x, y in zip(new, E)); log['start points turned'] += sum(x[5] != y[5] for x, y in zip(new, E)); nb = patch(nb, at, new)
            for h in heads:
                D3 = next(((k, w) for c, k, w in L.cmds(b3, h) if c == 14), None); at = D3 and doors(nb, D3[0])
                if at:
                    for i in range(D3[0]):
                        e, q = struct.unpack_from('<4Bh4hH', nb, at + 16 * i), struct.unpack_from('<4Bh4hH', b3, D3[1] + 0x10 + 16 * i); log['room doors'] += 1
                        if (e[0], e[2]) == (q[2], q[0]): q = (*e[:5], *q[5:8], e[8], e[9])      # the same door, written from its other side
                        if (e[0], e[2]) != (q[0], q[2]): log['room doors differ'] += 1; notes.append((n, 'door', i, e, q)); continue
                        if e[5:9] != q[5:9]: log['room doors moved'] += 1; nb = nb[:at + 16 * i + 6] + struct.pack('<4h', *q[5:9]) + nb[at + 16 * i + 14:]
                    break
            C3 = [x for h in heads for x in cscams.cams3(b3, h)]; nb = cameras(nb, [aligned(C, C3[0]) for _, C in cscams.cams64(nb)[:1]] if s.startswith('Z2_INISIE') else C3)
            files['alt/' + n] = nb                         # always there, so that scene and floor switch together
            if not S3: log['no start list'] += 1
        # walking paths
        more = [q for w in sorted({w for h in heads for c, n, w in L.cmds(b3, h) if c == 0x0D}) for q in P3.read3(b3, w, 64) if q[0]]
        for n, P, Q in P3.load(s):
            if Q is None: log['no 3DS paths'] += 1; continue
            new = [walk(p, q, more) if p[0] else p[3] for p, q in zip(P, Q)]; log['paths'] += len(P); log['paths moved'] += sum(x != p[3] for x, p in zip(new, P)); log['paths kept, no 3DS match'] += sum(x == p[3] != q[3] for x, p, q in zip(new, P, Q))
            files['alt/' + n] = RF.pack.read(n)[:68] + b''.join(struct.pack('<IBh', len(x), p[1], p[2]) + b''.join(struct.pack('<3h', *v) for v in x) for x, p in zip(new, P))
    bank(files); owl(files, M)
    with zipfile.ZipFile(out_, 'w', zipfile.ZIP_DEFLATED) as z:
        for n, b in files.items(): z.writestr(n, b)
    print(len(files), 'files', dict(log)); json.dump(notes, open('../out/places.json', 'w'))
    far = [x for x in notes if isinstance(x[4], str) or max(abs(i - j) for i, j in zip(x[3], x[4])) > 150]; print(len(notes), 'notes, far', len(far))
    for x in far: print(x)
