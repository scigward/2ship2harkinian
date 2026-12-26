"""the 28 masks that Link wears, in the frame of the 3DS head bone (table 0x626630 in the 3DS program). python masks.py out.o2r
   The ears of the Bunny Hood and the hair of the Great Fairy Mask blend over their own joints"""
import sys, struct, copy, numpy as np, mm3d, cmb, n64dl, n64, csab5, build_mod as B, flexskin as FX
from maskfit import MASK
CODE = open('../out/code.bin', 'rb').read()
BENDS = ('rabbit', 'fairy')                            # drawn with the joints of Player_PushMaskJoints (limb 0 is the head)


class Joints:
    """what flexskin needs to blend a mask over its own bones: limb = bone"""
    def __init__(self, c, M): self.A = [M] + [np.linalg.inv(w) for w in c.world[1:]]
    def limb_of(self, b): return b
    def local_pos(self, l, v): return (self.A[l] @ np.append(v['pos'], 1.))[:3]
    def normal_local(self, l, n): return self.A[l][:3, :3] @ np.asarray(n, float)


def table(i):
    x, y, z, rx, ry, rz = struct.unpack_from('<6f', CODE, 0x526630 + 24 * i); M = np.eye(4); M[:3, :3] = csab5.rot(np.array([[rx, ry, rz]]))[0]; M[:3, 3] = x, y, z; return M


if __name__ == '__main__':
    d = mm3d.Dump(); a = d.archive('zelda2_keep'); pack = n64dl.Pack('../testbed/mm.o2r'); full = {n.split('/')[-1]: n for n in pack.names if n.startswith('objects/')}; files = {}
    for i, (k, n) in enumerate(MASK.items()):
        c = cmb.load(a['mask/model/mask_%s.cmb' % k]); od = full[n].rsplit('/', 1)[0] + '/'; M = table(i); key = 'mask_' + k
        if k in BENDS:
            skin = FX.Skin(od + 'mm3d_%s_skin' % key); files['alt/' + full[n]] = FX.skin_xml(Joints(c, M), c, {m: q['tris'] for m, q in enumerate(c.mesh_data)}, key, od, files, skin)[0]; files[skin.path] = skin.blob(); print(k, 'joints', len(c.world)); continue
        c = copy.copy(c); c.mesh_data = [dict(m, verts=[dict(v, pos=M[:3, :3] @ np.asarray(v['pos'], float) + M[:3, 3], nrm=M[:3, :3] @ np.asarray(v['nrm'], float)) for v in m['verts']]) for m in c.mesh_data]
        files['alt/' + full[n]], nv = B.convert(c, key, od, files); print(k, full[n], nv, 'vertices', [B.mesh_texture(c, m, {})[1:] is not None and c.materials[m['mat']]['blend'] for m in c.mesh_data])
    files['alt/objects/object_mask_bakuretu/object_mask_bakuretu_DL_000440'] = files['alt/' + full[MASK['bomb']]]      # the red-hot look after a blast is N64 only
    n64.write_o2r(sys.argv[1], files); print(len(files), 'files')
