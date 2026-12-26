"""the 16 flames of En_Light, from the table in the 3DS program: python flamemod.py out.o2r"""
import sys, struct, zipfile, mm3d, cmb, model3
d = mm3d.Dump(); F = d.archive(next(a for a in d.actors if a.split('/')[-1].split('.')[0] == 'zelda2_keep')); M = [f for f in F if f.endswith('.cmb')]; A = [f for f in F if f.endswith('.cmab')]
code = open('../out/code.bin', 'rb').read(); new = {}
for t in range(16):
    m, a = struct.unpack_from('<2I', code, 0x67C6EC - 0x100000 + 16 * t + 8); raw = F[M[m]]; c = cmb.load(raw)
    ids = [i for i, x in enumerate(c.mesh_data) if x['tris']]; new['mm3d/objects/gameplay_keep/flame_%d' % t] = model3.model(c, raw, ids, [(m2, ch, 1, v) for m2, ch, l, v in model3.tracks(F[A[a]])], new); print(t, M[m], A[a])
with zipfile.ZipFile(sys.argv[1], 'w', zipfile.ZIP_DEFLATED) as z:
    for n, b in new.items(): z.writestr(n, b)
