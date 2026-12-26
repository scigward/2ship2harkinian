"""3DS skeletons with clips for actors that have none on the N64 (NativeSkel_DrawPose): python solo.py out.o2r"""
import struct, sys, numpy as np, mm3d, cmb, csab5, n64
from nativeall import FX, BoneFrame, pad, quat
BOSS = [[i] for i in range(12)] + [[15], [12, 13], [14]]      # the segments, the tail, the head, the neck
# path: archive, model, clips in the order of the code, fades with the environment alpha, part numbers of each group (all in one without it)
SOLO = {'mm3d/extra/bat': ('zelda2_bat', 'badbat', 'badbat_fly badbat_wait badbat_die', True, None),
        'mm3d/extra/twinmold_red': ('zelda2_boss02_red', 'twinmold_r', 'zelda2_boss02_anim:wam_body_wait', False, BOSS),
        'mm3d/extra/twinmold_blue': ('zelda2_boss02_blue', 'twinmold_b', 'zelda2_boss02_anim:wam_body_wait', False, BOSS),
        'mm3d/extra/majora_tentacle': ('zelda2_boss07', 'majora_mask_hair', '', False, None),      # no clip, the boss places every joint
        'mm3d/extra/majora_whip': ('zelda2_boss07', 'majora_demon', '', False, [range(66, 110), range(17, 61)])}      # joints of the right and the left whip


def solo(d, path, files):
    ar, model, clips, fade, parts = SOLO[path]; a = d.archive(ar); c = cmb.load(a['model/%s.cmb' % model])
    if model == 'twinmold_r': c.materials[1]['cols'][6] = [0, 0, 0, 255]      # the 3DS game sets this to black in the fight, then the crystals only mirror
    skin = FX.Skin(path + '_skin'); nb = len(c.bones); BF = BoneFrame(c); gp = b''
    if path.endswith('whip'):
        for v in c.mesh_data[5]['verts']: v['w'] = [({15: 17, 64: 66}.get(b, b), w) for b, w in v['w']]      # the grip follows the first joint
    for g, ids in enumerate(parts or [None]):
        own = lambda t: all(b in ids for i in t for b, _ in c.mesh_data[5]['verts'][i]['w'])
        x = FX.skin_xml(BF, c, {5: [t for t in c.mesh_data[5]['tris'] if own(t)]} if path.endswith('whip') else {m: md['tris'] for m, md in enumerate(c.mesh_data) if ids is None or md['id'] in ids}, 'g%d' % g, 'extra/', files, skin)[0]
        p = '%s_g%d' % (path, g); files[p] = x.replace(b'<Model ', b'<Model Tint="3" ') if fade else x; gp += struct.pack('<i', -1) + pad('') + pad('__OTR__' + p)
    files[skin.path] = skin.blob(); ng = g + 1
    head = struct.pack('<%di' % nb, *(b['parent'] for b in c.bones)) + gp; data = b''; base = 24 + len(head) + 140 * max(1, len(clips.split()))
    for n in clips.split() or ['']:
        T, R, S = csab5.locals_(c.bones, (1, {}) if not n else csab5.load(d.archive(n.split(':')[0])['anim/%s.csab' % n.split(':')[1]] if ':' in n else a['anim/%s.csab' % n])); assert np.allclose(S, 1, atol=.02), ('scaled bones', n)
        head += pad(n) + struct.pack('<3I', len(T), (1 << ng) - 1, base + len(data)); data += np.concatenate([np.rint(quat(R) * 32767), np.rint(T)], -1).astype('<i2').tobytes(); print(path, n, len(T), 'frames', ng, 'groups')
    blob = b'SK3D' + struct.pack('<5I', nb, 0, ng, max(1, len(clips.split())), 0) + head + data; files[path] = n64.header(b'OBLB') + struct.pack('<I', len(blob)) + blob


if __name__ == '__main__':
    files = {}; d = mm3d.Dump(); [solo(d, p, files) for p in SOLO]; n64.write_o2r(sys.argv[1], files); print(sorted(files))
