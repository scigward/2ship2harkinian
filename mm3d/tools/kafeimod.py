"""Kafei on his 3DS skeleton, like Link's forms in playermod.py. python kafeimod.py out.o2r"""
import sys, skel, n64, n64dl, mm3d, cmb, build_mod as B, flexskin as FX, face as FC, playerbones as Q
OD = 'objects/object_test3/'; BODY = [3, 4, 6, 7]; EYES = ['Open', 'Half', 'Closed', 'Right', 'Left', 'Down', 'Wincing']


def model(d, files=None):
    a = d.archive('zelda2_kerfay'); c = cmb.load(a['model/kafai.cmb'])
    if files is not None:
        FC.drive(c, a['misc/kafai_eye.cmab'], 0x08000000, ['gKafeiEyes%sTex' % n for n in EYES], OD, files)
        FC.drive(c, a['misc/kafai_mouth.cmab'], 0x09000000, ['gKafeiMouth%sTex' % n for n in FC.MOUTH], OD, files)
        files['alt/' + OD + 'gKafeiEyesUpTex'] = files['alt/' + OD + 'gKafeiEyesOpenTex']     # the 3DS game has no picture for a look up
    return c


def add(pack, d, files):
    import copy; full = model(d, files); body = copy.copy(full); body.mesh_data = [full.mesh_data[i] for i in BODY]; F = Q.Exact(body, skel.read_skeleton(pack, OD + 'gKafeiSkel'))
    X = FX.Flex(F, F.S, remap={**Q.LIST_OF, 15: 15, 18: 18}); X.remap = {}; skin = FX.Skin(OD + 'mm3d_gKafei_skin'); done = {}
    for l, q in enumerate(F.S['limbs']):
        if not q or not q.get('dl') or 'Empty' in q['dl']: continue
        out = X.limb_skin_xml(l, 'gKafei_' + skel.strip(q['dl']).split('/')[-1], OD, files, skin)[0] if l in X.owner else n64.dl_xml(['<EndDisplayList/>']); done[l] = len(X.owner.get(l, []))
        for p in (q['dl'], q['dl2']):
            if p: files['alt/' + skel.strip(p)] = out
    n = sum(len(m['tris']) for m in body.mesh_data); assert sum(done.values()) == n, (done, n, {l: len(t) for l, t in X.owner.items()})
    files['alt/' + OD + 'gKafeiPendantOfMemoriesDL'] = FX.skin_xml(F, full, {m: full.mesh_data[m]['tris'] for m in (0, 2)}, 'gKafei_pendant', OD, files, skin)[0]
    files['alt/' + OD + 'gKafeiSunMaskDL'] = B.convert(F.mesh_local(full, 1, 15), 'gKafei_sunmask', OD, files)[0]; files[skin.path] = skin.blob(); print('kafei', n, 'triangles per limb', done); return F, full


if __name__ == '__main__':
    files = {}; add(n64dl.Pack('../testbed/mm.o2r'), mm3d.Dump(), files); n64.write_o2r(sys.argv[1], files); print(len(files), 'files')
