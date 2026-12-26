"""the 3DS portal, and the plate and beams at the temple entrances: python warpmod.py out.o2r"""
import sys, zipfile, numpy as np
import mm3d, cmb, model3
F = mm3d.Dump().archive('zelda2_warp1'); files = {}
def add(name, path, anim, meshes=None, bone=None):
    raw = F[path]; c = cmb.load(raw); meshes = range(len(c.mesh_data)) if meshes is None else meshes
    if bone is not None:       # the game places the bones itself
        inv = np.linalg.inv(c.world[bone])
        for m in meshes:
            assert {b for v in c.mesh_data[m]['verts'] for b, _ in v['w']} == {bone}, (name, m)
            for v in {id(v): v for v in c.mesh_data[m]['verts']}.values(): v['pos'] = (inv @ np.append(v['pos'], 1))[:3]
    files['mm3d/warp/' + name] = model3.model(c, raw, meshes, [(m, ch, 1, v) for m, ch, _, v in model3.tracks(F[anim])] if anim else [], files)   # the game lets them all repeat
for i in range(3): add('portal%d' % i, 'type1/model/warp_2_modelT.cmb', 'type1/misc/warp_2_modelT.cmab', [i], i + 1)
for i in range(1, 5):
    add('beam%d' % i, 'sekiban/model/boss_warp1_modelT.cmb', 'misc/boss_warp1_modelT_0%d.cmab' % i)
    add('shafts%d' % i, 'sekiban/model/boss_warp2_modelT.cmb', 'misc/boss_warp2_modelT_0%d.cmab' % i)
add('glow', 'sekiban/model/boss_warp3_model.cmb', 'misc/boss_warp3_model.cmab')
add('plate', 'sekiban/model/m2_BossWarp_model.cmb', None)
with zipfile.ZipFile(sys.argv[1], 'w', zipfile.ZIP_DEFLATED) as z:
    for n, d in files.items(): z.writestr(n, d); print(n, len(d))
