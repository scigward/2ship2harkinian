"""the wave of the turtle: five sheets on moving joints, stored as one block of points per game frame: python wavemod.py out.o2r"""
import sys, struct, zipfile
import numpy as np, mm3d, cmb, csab5, model3
A = mm3d.Dump().archive('zelda2_kamejima'); raw = A['model/efc_wave_model.cmb']; c = cmb.load(raw)
M = csab5.world(c.bones, csab5.load(A['anim/efc_wave_model.csab'])); track = model3.tracks(A['misc/efc_wave_model.cmab']); files = {}; H = 0x44
def pose(f):
    m = M[int(f)] + (M[min(int(f) + 1, len(M) - 1)] - M[int(f)]) * (f % 1)
    for md in c.mesh_data:
        for v in md['verts']: assert len(v['w']) == 1; b = m[v['w'][0][0]]; v['pos'] = b[:3, :3] @ np.asarray(v['loc'], float) + b[:3, 3]
    b = model3.model(c, raw, range(len(c.mesh_data)), track, files); mg, tex, mats, meshes, verts, *_ = struct.unpack_from('<4s8I', b, H); at = H + 36 + tex * 64 + mats * (320 + 1536) + meshes * 12
    return b[:at], b[at:at + 28 * verts], b[at + 28 * verts:], verts
P = [pose(1.5 * k) for k in range(40)]; assert all(p[0] == P[0][0] and p[2] == P[0][2] for p in P)
b = bytearray(P[0][0] + b''.join(p[1] for p in P) + P[0][2]); struct.pack_into('<I', b, H + 16, P[0][3] * 40); struct.pack_into('<I', b, 0x40, len(b) - H); files['mm3d/extra/turtle_wave'] = bytes(b)
with zipfile.ZipFile(sys.argv[1], 'w', zipfile.ZIP_DEFLATED) as z:
    for n, d in files.items(): z.writestr(n, d); print(n, len(d))
