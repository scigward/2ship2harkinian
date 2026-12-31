"""cameras of the title scenes as in the 3DS game: positions, roll and field of view go into the N64 scripts. python cutcam.py out.o2r"""
import sys, struct, zipfile
out = sys.argv[1]; sys.argv = ['x', 'S']
import cs3ds as C
TITLE = dict(SPOT00='v_l_mujyura', Z2_CLOCKTOWER='v_l_clocktower', Z2_YADOYA='v_l_yadoya', Z2_TOWN='v_l_town', Z2_F01='v_l_f01', Z2_BOTI='v_l_boti', Z2_KAIZOKU='v_l_kaizoku')
def cam(b, o, k, W):
    """places of the at points, eye points and view rows of each spline"""
    R = []
    while struct.unpack_from('<H', b, o)[0] != 0xFFFF:
        n = struct.unpack_from('<H', b, o)[0]; R.append((n, o + 8, o + 8 + 24 * n)); o += 8 + (24 + W) * n
    return R
def patch(scene, name):
    A = C.scripts3(scene)[name + '.jdb']; q = None
    for n in sorted(C.RF.pack.names):
        if n.startswith('scenes/nonmq/%s/%sCutsceneData_' % (scene, scene)):
            d = bytearray(C.RF.pack.read(n))
            if struct.unpack_from('<I', d, 72)[0] == round(A[3][0] / 1.5): q = n; break
    b = C.R3.read(scene.lower() + '_info.zsi'); s3 = b.index(name.encode() + b'.jdb') - 12 + 48
    def find(b, o, W):
        n = struct.unpack_from('<I', b, o)[0]; o += 8
        for _ in range(n):
            c, k = struct.unpack_from('<2I', b, o)
            if c == 0x5A: return cam(b, o + 8, k, W)
            o += 8 + k * (48 if c in (200, 201) or 100 <= c <= 149 or 450 <= c <= 600 else 12 if c in (10, 0x9B, 0x9C, 0x9D, 400) else 8)
    P, Q = find(b, s3, 12), find(d, 68, 8); assert [p[0] for p in P] == [q[0] for q in Q], (scene, [p[0] for p in P], [q[0] for q in Q])
    for (n, p, v), (_, r, w) in zip(P, Q):
        for i in range(2 * n): d[r + 12 * i + 4:r + 12 * i + 10] = b[p + 12 * i + 4:p + 12 * i + 10]
        for i in range(n): d[w + 8 * i + 2:w + 8 * i + 6] = b[v + 12 * i + 2:v + 12 * i + 6]
    return q, bytes(d)
if __name__ == '__main__':
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        for s, n in TITLE.items(): q, d = patch(s, n); z.writestr('alt/' + q, d); print(q, len(d))
