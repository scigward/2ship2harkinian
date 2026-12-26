"""fixed cameras of scene cutscenes (command 2 and 0x1B of a scene): N64 against 3DS"""
import sys; sys.argv = sys.argv[:1]
import re, struct, collections, actorlists as L, roomfit as RF, rooms3ds as R3
def cams3(b, h):
    for c, n, w in L.cmds(b, h):
        if c == 2: yield [(s, k, [struct.unpack_from('<3h', b, (p & 0xFFFFFF) + 0x10 + 6 * j) for j in range(k)] if p else []) for s, k, p in (struct.unpack_from('<hhI', b, w + 0x10 + 8 * i) for i in range(n))]
def cams64(b):
    """command 2: count, then setting, count and points of each camera"""
    at = 64; out = []
    for m in re.finditer(re.escape(struct.pack('<I', 2)), b):
        at = m.start() + 4; n = struct.unpack_from('<I', b, at)[0] if at + 4 <= len(b) else 0
        if not 0 < n < 80: continue
        at += 4; L_ = []
        try:
            for i in range(n):
                s, k = struct.unpack_from('<Hh', b, at); at += 4
                if not (0 < s < 100 and 0 <= k < 60): raise ValueError
                L_.append((s, k, [struct.unpack_from('<3h', b, at + 6 * j) for j in range(k)])); at += 6 * k
            out.append((m.start(), L_))
        except (ValueError, struct.error): pass
    return out
if __name__ == '__main__':
    tot = collections.Counter()
    for s in L.scenes():
        b3 = R3.read(s.lower() + '_info.zsi'); C3 = [x for h in L.headers3(b3) if h for x in cams3(b3, h)]
        for n in [n for n in RF.pack.names if re.match(r'scenes/nonmq/%s/%s(Set_\w+)?$' % (s, s), n)]:
            for at, C in cams64(RF.pack.read(n)):
                q = min((x for x in C3), key=lambda x: (abs(len(x) - len(C)), sum(a != b for a, b in zip(x, C))), default=None)
                if q is None: print(n, len(C), 'cameras, none on the 3DS'); continue
                d = [i for i, (a, b) in enumerate(zip(C, q)) if a != b]; tot['cameras'] += len(C); tot['differ'] += len(d); print(n.split('/')[-1], 'n64', len(C), '3ds', len(q), 'differ', len(d), d[:12], [(C[i], q[i]) for i in d[:1]])
    print(tot)
