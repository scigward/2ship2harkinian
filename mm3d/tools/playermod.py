"""human Link and the four forms: every part is the mesh group that the 3DS program shows in that state (truth.py)
   python playermod.py out.o2r [form ...]"""
import os, sys, copy, numpy as np
import n64, n64dl, skel, mm3d, cmb, build_mod as B, linkrig as LR, flexskin as FX, face as FC, truth as T, formrig as FR, playerbones as Q
NAME = dict(human='Human', fd='FierceDeity', goron='Goron', zora='Zora', deku='Deku')
OBJ = dict(human='object_link_child', fd='object_link_boy', goron='object_link_goron', zora='object_link_zora', deku='object_link_nuts')
FACE = dict(human=[('link_child_eye.cmab', 0x08000000, 'Eyes', FC.EYES), ('link_child_mouth.cmab', 0x09000000, 'Mouth', FC.MOUTH)],
            zora=[('link_zora_eye.cmab', 0x08000000, 'Eyes', FC.EYES), ('link_zora_mouth.cmab', 0x09000000, 'Mouth', FC.MOUTH)],
            goron=[('link_goron_eye.cmab', 0x08000000, 'Eyes', ['Open', 'Half', 'Closed', 'Surprised'])], fd=[], deku=[])
L, R = T.LEFT, T.RIGHT
# N64 list -> 3DS mesh groups, blended over the limbs. The game draws the bottle itself, so a bottle hand is only the hand
def hands(f):
    i = T.FORMS.index(f); l = {k: [v[i]] for k, v in L.items()}; r = {k: [v[i]] for k, v in R.items()}
    if f == 'human':
        out = dict(LeftHandOpen=l['open'], LeftHandClosed=l['closed'], LeftHandHoldBottle=l['bottle'], LeftHandHoldingGreatFairysSword=l['sword2'],
                   RightHandOpen=r['open'], RightHandClosed=r['closed'], RightHandHoldingBow=r['bow'], RightHandHoldingOcarina=r['instrument'], RightHandHoldingHookshot=r['hookshot'])
        for n, s in zip(('Kokiri', 'Razor', 'Gilded'), T.SWORDS): out['LeftHandHolding%sSword' % n] = [s]
        for n, s in zip(('Heros', 'Mirror'), T.SHIELD): out['RightHandHolding%sShield' % n] = [s]
        return out
    if f in ('goron', 'zora'):
        return dict(LeftHandOpen=l['open'], LeftHandClosed=l['closed'], LeftHandHoldBottle=l['bottle'], RightHandOpen=r['open'], RightHandClosed=r['closed'])
    if f == 'deku': return dict(LeftHand=l['open'], RightHand=r['open'])
    return dict(LeftHand=l['open'], RightHand=r['open'], LeftHandHoldingSword=l['sword'] + l['closed'])
# shapes that the N64 game has no list for; PlayerClips.cpp picks them. first_*: the arms of the first person view
ARMS = dict(first_left=[0], first_right=[3], first_hookshot=[3])
EXTRA = dict(fd=dict(ARMS, left_closed=[1], left_bottle=[6], right_closed=[4]), goron=ARMS, zora=ARMS, deku=dict(first_left=[0], first_right=[2], first_hookshot=[2], left_bottle=[6], right_open=[4]),
             human=dict(first_left=[19], first_right=[1], first_hookshot=[8]))
BOTTLE = {('human', 0): [11], ('fd', 6): [7, 18], ('deku', 6): [6, 16], ('goron', 8): [11], ('zora', 8): [19, 25]}
# parts that sit rigidly in the frame of one limb: N64 list, limb, mesh groups
RIGID = dict(human=[('Sheathed%sSwordDL' % n, 19, [a]) for n, a in zip(('Kokiri', 'Razor', 'Gilded'), T.SHEATHED[1:])] + [('%sSwordSheathDL' % n, 19, [a]) for n, a in zip(('Kokiri', 'Razor', 'Gilded'), T.SHEATH[1:])] +
             [('%sShieldWithMtxDL' % n, 19, [a]) for n, a in zip(('Heros', 'Mirror'), T.BACKSHIELD)], deku=[('SheathDL', 19, [8])])


def rig(pack, d, form):
    return Q.Exact(cmb.load(d.archive(T.FILES[form][0])[T.FILES[form][1]]), skel.read_skeleton(pack, LR.SKEL if form == 'human' else 'objects/%s/%s' % (FR.FORMS[form]['obj'], FR.FORMS[form]['skel'])))


def groups(c):
    g = {}
    for i, m in enumerate(c.mesh_data): g.setdefault(m['id'], []).append(i)
    return g


def model(d, form, od=None, files=None):
    """the whole 3DS model with the face textures bound to the slots that the game animates"""
    a = d.archive(T.FILES[form][0]); c = cmb.load(a[T.FILES[form][1]])
    if files is not None:
        for f, seg, part, names in FACE[form]: FC.drive(c, a[next(n for n in a if n.endswith(f))], seg, ['gLink%s%s%sTex' % (NAME[form], part, n) for n in names], od, files)
    return c


def carried(F, full, bone, limb):
    """the frame of a 3DS bone seen from the N64 limb that draws the thing"""
    p = lambda x: F.local_pos(limb, dict(pos=np.array(full.world[bone])[:3, :3] @ x + np.array(full.world[bone])[:3, 3], w=[(bone, 1.0)]))
    M = np.eye(4); M[:3, 3] = p(np.zeros(3)); M[:3, :3] = np.stack([p(e) - M[:3, 3] for e in np.eye(3)], 1); return M


def bowstring(F, full):
    """0x201950 in the 3DS program: the right hand, then this offset and this turn, then the stretch"""
    import struct; b = open('../out/code.bin', 'rb').read(); t = struct.unpack_from('<3f', b, 0x591614); x, y, z = (np.array(struct.unpack_from('<3h', b, 0x591620)) * np.pi / 0x8000)
    r = lambda a, i, j: (lambda m: (m.__setitem__((i, i), np.cos(a)), m.__setitem__((j, j), np.cos(a)), m.__setitem__((i, j), -np.sin(a)), m.__setitem__((j, i), np.sin(a)), m)[-1])(np.eye(4))
    T = np.eye(4); T[:3, 3] = t; return carried(F, full, 21, 18) @ T @ r(z, 0, 1) @ r(y, 2, 0) @ r(x, 1, 2)


def meshes(form, g, part): return BOTTLE.get((form, part)) or g[part]


def add(pack, d, files, form, log=print):
    od = 'objects/%s/' % OBJ[form]; pre = 'gLink' + NAME[form]; F = rig(pack, d, form); full = model(d, form, od, files); g = groups(full)
    assert all(np.allclose(a['pos'], b['pos']) and a['parent'] == b['parent'] for a, b in zip(F.c.bones, full.bones))
    body = copy.copy(full); base = sorted(i for p in T.base[form] for i in g[p]); body.mesh_data = [full.mesh_data[i] for i in base]; F.c = body
    X = FX.Flex(F, F.S, remap=Q.LIST_OF); X.remap = {}; skin = FX.Skin(od + 'mm3d_%s_skin' % pre); done = {}
    for l, q in enumerate(F.S['limbs']):
        if not q or not q.get('dl') or l in (15, 18, 19): continue
        out = X.limb_skin_xml(l, '%s_%s' % (pre, skel.strip(q['dl']).split('/')[-1]), od, files, skin)[0] if l in X.owner else n64.dl_xml(['<EndDisplayList/>'])
        done[l] = len(X.owner.get(l, []))
        for p in (q['dl'], q['dl2']):
            if p: files['alt/' + skel.strip(p)] = out
    n = sum(len(m['tris']) for m in body.mesh_data); assert sum(done.values()) == n, (done, n)
    def part(name, ps):
        ms = [m for p in ps for m in meshes(form, g, p)]
        files[name] = FX.skin_xml(F, full, {m: full.mesh_data[m]['tris'] for m in ms}, '%s_%s' % (pre, name.split('/')[-1]), od, files, skin)[0]; return ms
    H = {k: part('alt/%s%s%sDL' % (od, pre, k), v) for k, v in hands(form).items()}
    E = {k: part(od + 'mm3d_' + k, v) for k, v in EXTRA.get(form, {}).items()}
    for name, l, ps in RIGID.get(form, []):
        ms = [m for p in ps for m in g[p]]; cm = copy.copy(full); cm.mesh_data = [F.mesh_local(full, m, l).mesh_data[0] for m in ms]
        files['alt/%s%s%s' % (od, pre, name)] = B.convert(cm, '%s_%s' % (pre, name), od, files)[0]; H[name] = ms
    files[skin.path] = skin.blob()
    if form == 'human': files['mm3d/player/bowstring'] = n64.header(b'OBLB') + (64).to_bytes(4, 'little') + bowstring(F, full).T.astype('<f4').tobytes()
    log('%s: base meshes %s, triangles per limb %s\n   hands %s\n   extra %s' % (form, base, done, H, E)); return F


if __name__ == '__main__':
    pack = n64dl.Pack('../testbed/mm.o2r'); d = mm3d.Dump(); files = {}
    for form in sys.argv[2:] or T.FORMS: add(pack, d, files, form)
    for f in ('goron/gLinkGoron', 'zora/gLinkZora'): files['alt/objects/object_link_%sSheathDL' % f] = b'<DisplayList Version="0">\n<EndDisplayList/>\n</DisplayList>\n'      # these two carry no sheath
    n64.write_o2r(sys.argv[1], files); print(sys.argv[1], os.path.getsize(sys.argv[1]), 'bytes', len(files), 'files')
