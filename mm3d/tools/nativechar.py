"""3DS characters on their own skeleton and clips for the 2 Ship fork (mm/2s2h/Enhancements/Graphics/NativeSkeleton.cpp).
python nativechar.py out.o2r"""
import struct, sys, itertools
import numpy as np
import n64dl, skel, mm3d, cmb, csab5, n64, flexskin as FX, face as FC, native_match as NM, charmod

# groups: name -> (3DS meshes, N64 limb whose missing list hides the group or -1). clips: N64 animation -> 3DS clip, or (clip, groups not drawn in it)
SALESMAN = dict(
    obj='object_osn', skel='gHappyMaskSalesmanSkel', arch='zelda2_osn', model='Model/maskmaster.cmb', prefix='gHappyMaskSalesman',
    groups={'body': ([0, 1, 5, 6, 7], -1), 'backpack': ([4] + list(range(8, 18)), 9), 'hands': ([2], -1), 'grip': ([3], -1)},
    lists={'gHappyMaskSalesmanMajorasMaskDL': [18]},      # the actor draws this one itself, it follows the 3DS hand here
    hide=['grip'],
    clips={'ArmsOut': 'om_gozonji', 'Believe': 'om_sinjina', 'Bowing': 'om_hajime', 'Choke': 'om_kubisime_loop', 'Despair': 'om_noo_loop',
           'FastBows': 'om_onegai_loop', 'HandOut': 'om_tewodasu_loop', 'HandsClasped': 'om_niginigi', 'Idle': 'osn_wait', 'LyingDown': 'om_downpose',
           'MaskLookAt': ('om_ommotu_loop', ['hands']), 'MaskLookFromLoop': ('om_omfurim_loop', ['hands']), 'MaskLookFromStart': ('om_omfurim', ['hands']),
           'OrganPlay': 'om_ensou', 'OrganTalk': 'om_ensou_taiki', 'Reminisce': 'om_nanto', 'Shake': 'om_yusaburu', 'ShakeHead': 'om_watasi',
           'Think': 'om_souieba', 'TurnAroundLoop': 'om_furimuki_loop', 'TurnAroundStart': 'om_furimuki', 'WalkAway': 'om_saru'})


class BoneFrame:
    """what flexskin.skin_infl asks of a rig, with 3DS bones in place of N64 limbs"""

    def __init__(self, c): self.c = c; self.inv = [np.linalg.inv(w) for w in c.world]
    def limb_of(self, b): return b
    def local_pos(self, b, v): return (self.inv[b] @ np.append(v['pos'], 1))[:3]
    def normal_local(self, b, n): return self.inv[b][:3, :3] @ np.asarray(n, float)


CUBE = [np.array(m) for p in itertools.permutations(np.eye(3).tolist()) for m in
        (np.diag(s) @ np.array(p) for s in itertools.product((1, -1), repeat=3)) if np.linalg.det(m) > 0]


def quat(R):
    """(...,3,3) -> (...,4) xyzw"""
    m = R; t = np.stack([1 + m[..., 0, 0] - m[..., 1, 1] - m[..., 2, 2], 1 - m[..., 0, 0] + m[..., 1, 1] - m[..., 2, 2],
                         1 - m[..., 0, 0] - m[..., 1, 1] + m[..., 2, 2], 1 + m[..., 0, 0] + m[..., 1, 1] + m[..., 2, 2]], -1)
    a, b, c = m[..., 2, 1] - m[..., 1, 2], m[..., 0, 2] - m[..., 2, 0], m[..., 1, 0] - m[..., 0, 1]
    d, e, f = m[..., 1, 0] + m[..., 0, 1], m[..., 0, 2] + m[..., 2, 0], m[..., 2, 1] + m[..., 1, 2]
    rows = np.stack([np.stack([t[..., 0], d, e, a], -1), np.stack([d, t[..., 1], f, b], -1),
                     np.stack([e, f, t[..., 2], c], -1), np.stack([a, b, c, t[..., 3]], -1)], -2)
    q = np.take_along_axis(rows, t.argmax(-1)[..., None, None], -2)[..., 0, :]
    return q / np.linalg.norm(q, axis=-1, keepdims=True)


def limb_turns(S, pack, bm, c, a, spec):
    """limb -> turn from the bone frame to the limb frame: the mean over all clips, snapped to a multiple of 90 degrees"""
    acc = {l: [] for l in bm}
    for an, cl in spec['clips'].items():
        L = NM.n64_world(S, skel.read_anim(pack, 'objects/%s/%s%sAnim' % (spec['obj'], spec['prefix'], an)))
        W = csab5.world(c.bones, csab5.load(a['Anim/%s.csab' % (cl if isinstance(cl, str) else cl[0])]))
        g = np.rint(np.arange(len(L)) * (len(W) - 1) / max(len(L) - 1, 1)).astype(int)
        for l, b in bm.items(): acc[l].append(np.swapaxes(NM.unit(W[g, b, :3, :3]), -1, -2) @ L[:, l, :3, :3])
    out = {}
    for l, r in acc.items():
        m = NM.mean_rot(np.concatenate(r)); out[l] = max(CUBE, key=lambda k: np.trace(k.T @ m))
        print('limb %2d bone %2d  mean turn %5.1f off the snapped one' % (l, bm[l], NM.angle(out[l].T @ m)))
    return out


def pad(s): b = s.encode(); assert len(b) < 128; return b.ljust(128, b'\0')


def build(pack, d, files, spec):
    objdir = 'objects/%s/' % spec['obj']; path = objdir + spec['skel']
    S = skel.read_skeleton(pack, path); a = d.archive(spec['arch']); c = cmb.load(a[spec['model']])
    cost, bm = NM.bone_map(S, c); C = limb_turns(S, pack, bm, c, a, spec)
    for key, seg, names in charmod.FACES.get(spec['skel'], []):
        FC.drive(c, a[next(f for f in a if f.endswith('.cmab') and key in f)], seg << 24, names, objdir, files)
    F = BoneFrame(c); skin = FX.Skin('mm3d/%s_skin' % path)
    tris = lambda ms: {m: c.mesh_data[m]['tris'] for m in ms}
    paths = []
    for g, (ms, _) in spec['groups'].items():
        p = 'mm3d/%s_%s' % (path, g); paths.append(p); files[p] = FX.skin_xml(F, c, tris(ms), g, objdir, files, skin)[0]
    for dl, ms in spec['lists'].items():
        assert objdir + dl in pack.names; files['alt/' + objdir + dl] = FX.skin_xml(F, c, tris(ms), dl, objdir, files, skin)[0]
    files[skin.path] = skin.blob()

    names = list(spec['groups']); nl = len(S['limbs']); nb = len(c.bones)
    head = struct.pack('<%di' % nb, *(b['parent'] for b in c.bones))
    parent = {k: l for l, ks in NM.limb_children(S).items() for k in ks}
    for l in range(nl): head += struct.pack('<2i9f', bm.get(l, -1), parent.get(l, -1), *C.get(l, np.eye(3)).ravel())
    for g, p in zip(spec['groups'].values(), paths): head += struct.pack('<i', g[1]) + pad('__OTR__' + p)
    data = b''; recs = []
    for an, cl in spec['clips'].items():
        cl, off = (cl, spec['hide']) if isinstance(cl, str) else cl
        n64name = objdir + spec['prefix'] + an + 'Anim'; assert n64name in pack.names, n64name
        T, R, Sc = csab5.locals_(c.bones, csab5.load(a['Anim/%s.csab' % cl])); assert np.allclose(Sc, 1), 'scaled bones: ' + cl
        assert abs(T).max() < 32767
        recs.append((n64name, len(T), sum(1 << i for i, n in enumerate(names) if n not in off), len(data)))
        data += np.concatenate([np.rint(quat(R) * 32767), np.rint(T)], -1).astype('<i2').tobytes()
    base = 24 + len(head) + 140 * len(recs)
    for n, f, m, o in recs: head += pad('__OTR__' + n) + struct.pack('<3I', f, m, base + o)
    blob = b'SK3D' + struct.pack('<5I', nb, nl, len(names), len(recs), 0) + head + data
    files['mm3d/' + path] = n64.header(b'OBLB') + struct.pack('<I', len(blob)) + blob
    check(blob, c, a, spec)


def check(b, c, a, spec):
    """read the file back like the game does and compare every pose with the 3DS clip"""
    nb, nl, ng, nc, _ = struct.unpack_from('<5I', b, 4); o = 24 + 4 * nb + 44 * nl + 132 * ng; worst = 0
    par = struct.unpack_from('<%di' % nb, b, 24)
    for k, cl in enumerate(spec['clips'].values()):
        f, _, at = struct.unpack_from('<3I', b, o + 140 * k + 128)
        v = np.frombuffer(b, '<i2', f * nb * 7, at).reshape(f, nb, 7).astype(float); q = v[..., :4] / np.linalg.norm(v[..., :4], axis=-1, keepdims=True)
        x, y, z, w = np.moveaxis(q, -1, 0); M = np.zeros((f, nb, 4, 4)); M[..., 3, 3] = 1; M[..., :3, 3] = v[..., 4:]
        M[..., :3, :3] = np.stack([np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], -1),
                                   np.stack([2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], -1),
                                   np.stack([2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)], -1)], -2)
        for i in range(nb):
            if par[i] >= 0: M[:, i] = M[:, par[i]] @ M[:, i]
        worst = max(worst, abs(M - csab5.world(c.bones, csab5.load(a['Anim/%s.csab' % (cl if isinstance(cl, str) else cl[0])])))[..., :3, 3].max())
    print('%s: %d clips, joints at most %.2f units off the 3DS pose' % (spec['skel'], nc, worst)); assert worst < 5


if __name__ == '__main__':
    pack = n64dl.Pack('../testbed/mm.o2r'); d = mm3d.Dump(); files = {}
    build(pack, d, files, SALESMAN)
    n64.write_o2r(sys.argv[1], files); print(sys.argv[1], sum(map(len, files.values())), 'bytes unpacked', len(files), 'files')
    for n in files: print('  ', n, len(files[n]))
