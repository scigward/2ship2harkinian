""".linkb: face and hands per frame of a 3DS player clip. 'lkb' 1, record count, then (frame u16, eye s8, mouth s8, right hand s8, left hand s8, 0 0), valid until the next record"""
import struct, numpy as np
def load(b, frames):
    assert b[:4] == b'lkb\x01'; n = min(struct.unpack_from('<I', b, 4)[0], (len(b) - 8) // 8); out = np.full((frames, 4), -1)
    for i in range(n):
        f, e, m, r, l = struct.unpack_from('<Hbbbb', b, 8 + 8 * i); out[f:] = e, m, l, r
    return out
def n64(a): a = np.asarray(a).astype(int) & 0xFFFF; return np.stack([(a & 15) - 1, (a >> 4 & 15) - 1, (a >> 12 & 15) - 1, (a >> 8 & 15) - 1], 1)
def word(v): v = np.asarray(v) + 1; return v[:, 0] | v[:, 1] << 4 | v[:, 3] << 8 | v[:, 2] << 12
if __name__ == '__main__':
    import playerexact as X, plbuild as PB, csab5, skel, re; from collections import Counter
    C = X.Conv('human'); same = 0; diff = []; vals = Counter(); v6 = Counter()
    for n in sorted(C.n64names):
        s = PB.source(C, n)
        if not s or re.match(PB.OTHER['human'], n): continue
        fr = csab5.load(C.A[s])[0]; L = load(C.A[s.replace('.csab', '.linkb')], fr); a = skel.read_anim(C.pack, C.n64names[n]); m = len(C.table(n))
        w = next((a[k] for k in ('app', 'face', 'extra') if k in a), None)
        if w is None: print(a.keys()); break
        E = n64(w); L2 = L[np.round(np.arange(m) * (fr - 1) / max(m - 1, 1)).astype(int)]; vals.update(map(tuple, L2)); v6.update(map(tuple, E)); d = (E != L2).any(1).mean()
        same += d == 0; d and diff.append((round(float(d), 2), n, Counter(map(tuple, E.tolist())).most_common(2), Counter(map(tuple, L2.tolist())).most_common(2)))
    print(same, 'same,', len(diff), 'different'); [print(x) for x in sorted(diff, reverse=True)[:40]]; print('3ds values per place', [sorted({k[i] for k in vals}) for i in range(4)], 'n64', [sorted({k[i] for k in v6}) for i in range(4)])
