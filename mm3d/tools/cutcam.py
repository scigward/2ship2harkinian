"""cameras and places of the actors in the cutscenes as in the 3DS game. They go into the N64 scripts, which keep their times. python cutcam.py out.o2r"""
import sys, struct, zipfile, re, difflib
out = sys.argv[1]; sys.argv = ['x', 'S']
import cs3ds as C
R3, RF, L = C.R3, C.RF, C.L; T = 1.5   # 30 frames against 20
def lists64(scene):
    """the scripts of each scene header in order"""
    base = 'scenes/nonmq/%s/%s' % (scene, scene); b = RF.pack.read(base)
    return [[base + m[0].decode() for m in re.finditer(rb'CutsceneData_[0-9A-F]{6}', h)] for h in [b] + [RF.pack.read(m[0].decode()) for m in re.finditer(rb'[\w/]+Set_[0-9A-F]{6}', b)]]
def lists3(b):
    D = []
    for at in L.headers3(b):
        D.append([])
        for c, n, w in L.cmds(b, at) if at is not None else ():
            if c == 0x17:
                for i in range(n): q = struct.unpack_from('<I', b, w + 0x10 + 8 * i)[0] + 0x10; D[-1].append((b[q + 12:q + 44].split(b'\0')[0].decode(), q + 48))
    return D
def walk(b, o):
    """command, place of its data and count of each part of a script"""
    n = struct.unpack_from('<I', b, o)[0]; o += 8
    for _ in range(n):
        c, k = struct.unpack_from('<2I', b, o); o += 8
        if c == 0xFFFFFFFF: break
        yield c, o, k
        o += k * (1 if c == 0x5A else 48 if c in (200, 201) or 100 <= c <= 149 or 450 <= c < 600 else 12 if c in (10, 0x9B, 0x9C, 0x9D, 400) else 8)
def find(b, o, W):
    """frames of the script, start and size of its camera command, and count, time and place of each spline"""
    frames = struct.unpack_from('<I', b, o + 4)[0]; R = []
    for c, e, k in walk(b, o):
        if c == 0x5A:
            o = e
            while struct.unpack_from('<H', b, e)[0] != 0xFFFF: m, _, _, t = struct.unpack_from('<4H', b, e); R.append((m, t, e + 8)); e += 8 + (24 + W) * m
            return frames, o, k, R
    return frames, 0, 0, R
def cues(b, at, d):
    """directions and places of the actors, where both games have the same list of cues"""
    A = lambda b, o: {c: [struct.unpack_from('<6H6i', b, q + 48 * i) + (q + 48 * i,) for i in range(k)] for c, q, k in walk(b, o) if c in (200, 201) or 100 <= c <= 149 or 450 <= c < 600}
    P, Q = A(b, at), A(d, 68); n = 0
    for c in P.keys() & Q.keys():
        if len(P[c]) == len(Q[c]) and ([e[0] for e in P[c]] == [e[0] for e in Q[c]] or all(abs(e[i] / T - f[i]) < 2 for e, f in zip(P[c], Q[c]) for i in (1, 2))):
            for e, f in zip(P[c], Q[c]): n += e[6:12] != f[6:12]; d[f[12] + 6:f[12] + 36] = b[e[12] + 6:e[12] + 36]
    return n
def block(b, P, T):
    """the camera command of a 3DS script in the N64 layout, T times as fast"""
    s = b''
    for n, t, p in P:
        s += struct.pack('<4H', n, 8 + 32 * n, 0, round(t / T) - 1)
        left = 0
        for i in range(2 * n):
            a, w, d, *r = struct.unpack_from('<2BH4h', b, p + 12 * i); left = 0 if i == n else left
            # the first point of a curve (types 4 and 5) holds the count of its points and no time
            if a in (4, 5) and not left: left = d
            else: d = max(1, round(d / T))
            left = max(0, left - 1); s += struct.pack('<2BH4h', a, w, d, *r)
        for i in range(n): s += b[p + 24 * n + 12 * i:p + 24 * n + 12 * i + 8]
    return s + b'\xff\xff\x04\0'
def patch(b, at, scene, d):
    """the N64 script d with the camera of the 3DS script at that place, and how it was made"""
    f3, _, _, P = find(b, at, 12); f, o, k, Q = find(d, 68, 8); d = bytearray(d)
    if 'YOUSEI' not in scene: cues(b, at, d)       # the N64 fairy adds the place of her fountain herself
    if not P or not Q: return bytes(d), 'none'
    S, U = [[b[p + 12 * i] for i in range(n)] for n, _, p in P], [[d[q + 12 * i] for i in range(n)] for n, _, q in Q if n]   # types of the points
    M = [(m.a + i, m.b + i) for m in difflib.SequenceMatcher(None, [*map(bytes, S)], [*map(bytes, U)], False).get_matching_blocks() for i in range(m.size)]
    if len(M) < len(U) and abs(f3 / T / f - 1) < 0.15:
        s = block(b, P, f3 / f); d[o:o + k] = s; struct.pack_into('<I', d, o - 4, len(s)); struct.pack_into('<I', d, 64, (len(d) - 68) // 4); return bytes(d), 'whole'
    if len(M) < len(U): return bytes(d), 'other script'
    for i, j in M:
        (n, _, p), (_, _, r) = P[i], Q[j]
        same = all(b[p + 12 * i + 10] == d[r + 12 * i + 10] for i in range(2 * n))
        for i in range(2 * n if same else 0): d[r + 12 * i + 4:r + 12 * i + 10] = b[p + 12 * i + 4:p + 12 * i + 10]
        for i in range(n): d[r + 24 * n + 8 * i + 2:r + 24 * n + 8 * i + 6] = b[p + 24 * n + 12 * i + 2:p + 24 * n + 12 * i + 6]
    return bytes(d), 'values' if len(S) == len(U) else 'part'
def scripts():
    """N64 file, 3DS name, new data, how: each script once"""
    seen = set()
    for s in sorted({m[1] for n in RF.pack.names for m in [re.match(r'scenes/nonmq/(\w+)/\1CutsceneData_', n)] if m}):
        try: b = R3.read(s.lower() + '_info.zsi')
        except KeyError: continue
        for A, B in zip(lists3(b), lists64(s)):
            for (name, at), q in zip(A, B):
                if q not in seen: seen.add(q); yield (q, name) + patch(b, at, s, RF.pack.read(q))
if __name__ == '__main__':
    n = 0
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        for q, name, d, how in scripts():
            if d != RF.pack.read(q): z.writestr('alt/' + q, d); n += 1
            if how not in ('values', 'none'): print(q[-30:], name, how)
    print(n, 'scripts')
