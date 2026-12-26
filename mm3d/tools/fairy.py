"""The stray fairy: one body and one glow for each of the five areas (order of StrayFairyArea). Used by nativeall.py"""
import numpy as np, build_mod, cmb, face, model3, n64
COLORS = [0, 2, 1, 3, 4]      # area -> color file, table at 0x6246cc of the 3DS code
BODY, GLOW, DIR = 0, 1, 'elf_org/misc/'
def groups(c, a, files):
    """the glow is a model of its own, because it turns to the camera"""
    flies = sorted(f for f in a if f.startswith(DIR + 'ys_fly_')); assert len(flies) == 5
    for v in c.mesh_data[GLOW]['verts']: v['pos'] = [x - y for x, y in zip(v['pos'], c.world[1][:3, 3])]
    for i, k in enumerate(COLORS): files['mm3d/extra/fairy_%d' % i] = model3.model(c, c.raw, [GLOW], [(m, ch, 1, v) for m, ch, l, v in model3.tracks(a[flies[k]])], files)
    return [(3, 'mm3d/extra/fairy_%d' % i, [BODY]) for i in range(5)]
def dye(c, a, i):
    """picture and tint of the body, frame COLORS[i] of the color file"""
    k = COLORS[i]; b = a[DIR + 'strayfairy.cmab']; m, pics = face.read_cmab(b); c.textures[c.materials[m]['maps'][0]['tex']]['rgba'] = pics[k]
    return [(m, ch, 1, [v[k]] * 2) for m, ch, l, v in model3.tracks(b)]



def great(c, a, files):
    """the five Great Fairies differ in the picture of the body and in the eyes. The actor puts them on segments 11 and 8"""
    for i, k in enumerate(('orange', 'green', 'red', 'purple', 'yellow')):      # table at 0x4733bc of the 3DS code
        m, eyes = face.read_cmab(a['misc/fairy_%s_eye.cmab' % k]); o = cmb.load(a['model/fairy_%s.cmb' % k])
        for j, t in enumerate([o.textures[0]['rgba']] + eyes): files['mm3d/extra/great_fairy_%d_%d' % (i, j)] = n64.otex(t, build_mod.FMT)
        raw = a['model/efc_g_fairly_modelT.cmb']; b = cmb.load(raw); twice = lambda v: list(np.interp(np.linspace(0, len(v) - 1, max(2, (len(v) + 1) // 2)), range(len(v)), v))      # the 3DS code runs the beam at double speed
        files['mm3d/extra/great_beam_%d' % i] = model3.model(b, raw, range(len(b.mesh_data)), [(mt, ch, 1, twice(v)) for mt, ch, _, v in model3.tracks(a['misc/efc_g_fairly_modelT_%s.cmab' % ('orange', 'green', 'pink', 'blue', 'yellow')[i]])], files)
    c.textures[0]['seg'] = 11 << 24; c.textures[c.materials[m]['maps'][0]['tex']]['seg'] = 8 << 24

# Tatl, Tael and the small fairies: one N64 skeleton, three 3DS wing models. The files differ from the N64 name in the last letters only
WINGS = {'fly': ('zelda2_keep', 'elf_new/model/elf_new_fly.cmb'), 'tat': ('zelda2_keep', 'elf_new/model/chat.cmb'), 'tae': ('zelda2_delf', 'model/trail.cmb')}
KEY = 'gameplay_keep/gameplay_keep_Skel_02AF58'
SHADER = """float4 PSMain(V2P i) : SV_Target {
float4 t0 = uTex0.Sample(uSmp0, Uv(0, i.uv));
return Finish(float4(uConst[0].rgb * t0.rgb, t0.a), i.depth);
}
"""
def disc(files, keep, name, quarter, size, add, tracks):
    """a camera picture out of one quarter of it"""
    c = cmb.load(keep['elf_new/model/point_light_model.cmb']); q = np.concatenate([quarter, quarter[:, ::-1]], 1); c.textures[0]['rgba'] = np.concatenate([q, q[::-1]])
    m = c.materials[0]; m.update(blend=1, bsrc=770, bdst=1 if add else 771, dwrite=0); m['maps'][0].update(wrap_s=33071, wrap_t=33071); m['cols'][5] = [255] * 4
    for v in c.mesh_data[0]['verts']: x, y = np.sign(v['pos'][:2]); v.update(pos=[x * size, y * size, 0], uv=[(1 + x) / 2, (1 - y) / 2])
    old = model3.shader; model3.shader = lambda *_: (SHADER, np.ones((3, 256)), [1., 1.])
    try: files['mm3d/extra/fairy_glow_' + name] = model3.model(c, c.raw, [0], tracks, files)
    finally: model3.shader = old
def glow(files, keep):
    """sprites of 0x4e9c44: the halo adds the environment color, the core half as large in the primitive color. The N64 matrix is 0.012 at a halo of 15.6 units"""
    tex = lambda f, n, k: np.asarray(cmb.decode_tex(keep['elf_new/tex/%s.ctxb' % f][0x48:], n, n, k))
    disc(files, keep, 'halo', tex('point_light', 64, 'L8'), 650, True, [(0, 32, 4, [1., 1.])]); disc(files, keep, 'core', tex('point_light2', 32, 'LA8'), 325, False, [])
    files['mm3d/extra/fairy_glow'] = n64.dl_xml(['<Matrix Path=">0x01000000" Param="G_MTX_PUSH"/>', '<CallDisplayList Path=">0x08000000"/>', '<Model Path="mm3d/extra/fairy_glow_halo" Tint="3"/>', '<Model Path="mm3d/extra/fairy_glow_core" Tint="1"/>', '<PopMatrix Param="G_MTX_MODELVIEW"/>', '<EndDisplayList/>'])
if __name__ == '__main__':
    import copy, pickle, sys, mm3d, n64dl, nativeall as N
    R = pickle.load(open('../out/npair3.pkl', 'rb'))[KEY]; R['clips'] = N.choose(R['clips']); pack = n64dl.Pack('../testbed/mm.o2r'); d = mm3d.Dump(); files = {}
    R.update(bm={0: 0, 1: 1, 2: 2, 3: 3, 4: 4}, turn={i: np.eye(3) for i in range(5)})
    for q, (arch, model) in WINGS.items():
        N.SPEC[KEY.split('/')[1]] = dict(groups=[], show=[0, 1, 2, 3, 4], drop=[0, 1] if q == 'fly' else [])      # 0 and 1 of the small fairy: a glow that does not face the camera
        f = {}; N.build(pack, d, dict(copy.deepcopy(R), arch=arch, model=model), KEY, f)
        files.update({k.replace('02AF58', '02A' + q): v.replace(b'02AF58', b'02A' + q.encode()) if not k.startswith('alt/') else v for k, v in f.items()})
    glow(files, d.archive('zelda2_keep')); n64.write_o2r(sys.argv[1], files); print(len(files), sorted(files)[:40])
