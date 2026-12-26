"""walking paths of both versions: load(scene) -> [(file, [(count, link, value, points)] N64, the same from the 3DS)]"""
import sys, re, struct, collections
if __name__ == '__main__': sys.argv = ['x', '0', '1']
import actorlists as L, roomfit as RF, rooms3ds as R3
def read64(n):
    q = RF.pack.read(n); k = struct.unpack_from('<I', q, 64)[0]; o = 68; out = []
    for i in range(k): c, a, v = struct.unpack_from('<IBh', q, o); o += 7; out.append((c, a, v, [struct.unpack_from('<3h', q, o + 6 * j) for j in range(c)])); o += 6 * c
    return out
def read3(b, w, k):
    out = []
    for i in range(k):
        c, a, v, p = struct.unpack_from('<BBhI', b, w + 0x10 + 8 * i)
        if p + 0x10 + 6 * c > len(b): break
        out.append((c, a, v, [struct.unpack_from('<3h', b, p + 0x10 + 6 * j) for j in range(c)]))
    return out
def load(s):
    """one entry per path file of the scene and its other headers"""
    b3 = R3.read(s.lower() + '_info.zsi'); ws = sorted({w for h in L.headers3(b3) if h for c, n, w in L.cmds(b3, h) if c == 0x0D}); names = sorted(n for n in RF.pack.names if re.match(r'scenes/nonmq/%s/%sPathwayList_' % (s, s), n)); out = []
    for n in names:
        A = read64(n)
        if not A: continue
        c = [read3(b3, w, len(A)) for w in ws]; c = [x for x in c if len(x) == len(A)]
        out.append((n, A, max(c, key=lambda x: sum(p[3] == q[3] for p, q in zip(A, x)) + .5 * sum(p[0] == q[0] for p, q in zip(A, x)), default=None)))
    return out
if __name__ == '__main__':
    C = collections.Counter()
    for s in L.scenes():
        for n, A, B in load(s):
            if B is None: print(n, len(A), 'nothing on the 3DS'); C['none'] += len(A); continue
            C['paths'] += len(A); C['same'] += sum(x[3] == y[3] for x, y in zip(A, B)); C['same count'] += sum(x[0] == y[0] for x, y in zip(A, B)); C['same link'] += sum(x[1:3] == y[1:3] for x, y in zip(A, B))
            d = [(i, x[0], y[0], round(max(max(abs(a - b) for a, b in zip(p, q)) for p, q in zip(x[3], y[3])))) for i, (x, y) in enumerate(zip(A, B)) if x[3] != y[3]]
            if d: print(n.split('/')[-1], len(A), 'changed', len(d), 'other length', [x[:3] for x in d if x[1] != x[2]][:8], 'far', [x for x in d if x[3] > 400][:6])
    print(C)
