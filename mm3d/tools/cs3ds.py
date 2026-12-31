"""cutscene scripts of both games as command lists: python cs3ds.py scene [name of the 3DS script]"""
import sys, struct, re
want = sys.argv[1:]; sys.argv = ['x', '0', '1']
import rooms3ds as R3, roomfit as RF, actorlists as L
def cams(b, o, end, W):
    """the splines of command 0x5A: points of at, points of eye, then roll and field of view, all of 12, 12 and 8 bytes"""
    out = []
    while struct.unpack_from('<H', b, o)[0] != 0xFFFF:
        n, size, f, dur = struct.unpack_from('<4H', b, o); o += 8; P = [struct.unpack_from('<2BH4h', b, o + 12 * i) for i in range(2 * n)]; o += 24 * n; V = [struct.unpack_from('<4hf' if W == 12 else '<4h', b, o + W * i) for i in range(n)]; o += W * n
        out.append((n, f, dur, P[:n], P[n:], V))
    return out
def parse(b, o, W=8):
    n, frames = struct.unpack_from('<2I', b, o); o += 8; out = []
    for _ in range(n):
        c, k = struct.unpack_from('<2I', b, o); o += 8
        if c == 0xFFFFFFFF: break
        if c == 0x5A: out.append((c, cams(b, o, o + k, W))); o += k; continue
        s = 48 if c in (200, 201) or 100 <= c <= 149 or 450 <= c <= 600 else 12 if c in (10, 0x9B, 0x9C, 0x9D, 400) else 8
        out.append((c, [b[o + s * i:o + s * (i + 1)] for i in range(k)])); o += s * k
    return frames, out, o
def scripts3(scene):
    b = R3.read(scene.lower() + '_info.zsi'); D = {}
    for h, at in enumerate(L.headers3(b)):
        if at is None: continue
        for c, n, w in L.cmds(b, at):
            if c == 0x17:
                for i in range(n):
                    p, f = struct.unpack_from('<IH', b, w + 0x10 + 8 * i); q = p + 0x10; name = b[q + 12:q + 44].split(b'\0')[0].decode(); D[name] = (h, i, f, parse(b, q + 48, 12))
    return D
def scripts64(scene):
    return {n.split('_')[-1]: parse(RF.pack.read(n), 68) for n in sorted(RF.pack.names) if re.search('/%s/%sCutsceneData_' % (scene, scene), n)}
def show(S, t=1): 
    print('  frames', S[0], round(S[0] / t, 1))
    for c, E in S[1]:
        if c == 0x5A:
            for n, f, d, a, e, v in E: print('   cam', n, f, d, 'at', [p[1:6] for p in a][:3], 'eye', [p[1:6] for p in e][:3], 'fov', [x[1:3] for x in v][:3])
        else: print('   %s' % hex(c), [struct.unpack('<%dH' % min(8, len(e) // 2), e[:16]) for e in E][:40])
if __name__ == '__main__':
    A = scripts3(want[0]); B = scripts64(want[0])
    if len(want) == 1:
        print([(n, x[0], x[1], hex(x[2]), x[3][0], round(x[3][0] / 1.5, 1), len(x[3][1])) for n, x in A.items()]); print([(n, x[0], len(x[1])) for n, x in B.items()])
    else: print(want[1]); show(A[want[1]][3], 1.5); [(print(n), show(B[n])) for n in want[2:]]
