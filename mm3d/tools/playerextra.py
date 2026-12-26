"""parts that the player carries but that are not in his body lists: fins, guitar, drums, pipes, flowers, launch flower, spikes, bow string
   python playerextra.py out.o2r      (prints how far every part lies from its N64 list)"""
import os, sys, copy, numpy as np, n64, n64dl, mm3d, cmb, build_mod as B, playermod as PM, charmatch as CM, flexskin as FX, masks as MK
G, N, Z = 'zelda2_link_goron_new:goron/model/', 'zelda2_link_nuts_new:nuts/model/', 'zelda2_link_zora_new:zora/model/'
ZL, NL, GL = 'object_link_zora_DL_', 'object_link_nuts_DL_', 'object_link_goron_DL_'
# form, N64 list, model (None: the form's body), meshes, bone that carries them (None: same frame as the N64 list), limb that draws the list, shift, bones to keep
PARTS = [('human', 'object_link_child_DL_017818', None, [39], None, 18, None, None),
         ('zora', ZL + '00CC38', None, [9], 16, 14, None, None), ('zora', ZL + '00CDA0', None, [10], 20, 17, None, None), ('zora', ZL + '010868', None, [11], 16, 14, None, None), ('zora', ZL + '010978', None, [12], 20, 17, None, None),
         ('zora', ZL + '0110A8', None, [27], 'own', 17, None, None), ('zora', ZL + '00E088', None, [20, 26], 'own', 15, None, None), ('zora', ZL + '00E2A0', Z + 'link_zora_gakki.cmb', [0], None, 15, None, None),
         ('deku', NL + '00A348', None, [17], 'own', 10, None, None),
         # one model over its own joints, see Player_DrawInstrument
         ('goron', GL + '00FC18', G + 'link_goron_gakki.cmb', [0, 1, 2, 3, 4, 5], 'joints', 20, None, None), ('deku', NL + '007390', N + 'link_deknuts_gakki.cmb', [0], 'joints', 10, None, None),
         # the game moves the stem by (0, 150) and the flower by (2150, 150) before it draws them
         ('deku', NL + '008760', N + 'link_deknuts_hana.cmb', [0, 1], None, 15, (0, -150, 0), None), ('deku', NL + '008660', N + 'link_deknuts_hana.cmb', [0, 1], None, 18, (0, -150, 0), None),
         ('deku', 'gLinkDekuOpenFlowerDL', N + 'link_deknuts_hana.cmb', [2], None, 15, (-2150, -150, 0), None), ('deku', 'gLinkDekuClosedFlowerDL', N + 'link_deknuts_hana.cmb', [3], None, 15, (-2150, -150, 0), None),
         ('deku', NL + '009C48', N + 'link_deknuts_taiho.cmb', [0], None, None, None, [1, 3]), ('deku', NL + '009AB8', N + 'link_deknuts_taiho.cmb', [1], None, None, None, None), ('deku', NL + '009DB8', N + 'link_deknuts_taiho.cmb', [0], None, None, None, [2]),
         ('goron', GL + '00C540', G + 'lg_spike_model.cmb', [0], None, None, None, None), ('goron', 'gLinkGoronCurledDL', G + 'link_goron_iwa.cmb', [0, 1], None, None, None, None)]


def ch(A, C):
    A, C = CM.sample(A, 900), CM.sample(C, 900, 1); q = np.linalg.norm(A[:, None] - C[None], axis=2); return (q.min(1).mean() + q.min(0).mean()) / 2


def tri(c): return np.concatenate([np.array([v['pos'] for v in m['verts']], float)[np.array(m['tris'])] for m in c.mesh_data])


def keep(md, bones):
    """the triangles whose vertices hang on these bones; a triangle between two bones goes to the higher number"""
    own = [max(v['w'], key=lambda x: x[1])[0] for v in md['verts']]; t = [x for x in md['tris'] if max(own[i] for i in x) in bones]; u = sorted({i for x in t for i in x}); at = {i: k for k, i in enumerate(u)}
    return dict(md, verts=[md['verts'][i] for i in u], tris=[[at[i] for i in x] for x in t])


def place(F, full, md, bone, limb):
    """a mesh in the frame of one 3DS bone -> the frame of the N64 limb"""
    W = np.array(full.world[bone]); w = [(bone, 1.0)]; V = [dict(v, pos=W[:3, :3] @ np.asarray(v['pos'], float) + W[:3, 3], nrm=W[:3, :3] @ np.asarray(v['nrm'], float), w=w) for v in md['verts']]
    return dict(md, verts=[dict(v, pos=F.local_pos(limb, v), nrm=F.normal_local(limb, v['nrm'])) for v in V])


def build(pack, d, files, pic=None):
    rigs = {f: (PM.rig(pack, d, f), PM.model(d, f)) for f in ('human', 'zora', 'deku', 'goron')}; got = []
    for form, dl, src, ms, bone, limb, shift, bones in PARTS:
        F, full = rigs[form]; od = 'objects/%s/' % PM.OBJ[form]
        c = full if src is None else cmb.load(d.archive(src.split(':')[0])[src.split(':')[1]]); out = copy.copy(c); out.mesh_data = []
        for m in ms:
            md = c.mesh_data[m]; md = keep(md, bones) if bones else md
            if bone == 'own': md = F.mesh_local(full, m, limb).mesh_data[0]
            elif bone not in (None, 'joints'): md = place(F, full, md, bone, limb)
            elif isinstance(shift, tuple): md = dict(md, verts=[dict(v, pos=np.asarray(v['pos'], float) + shift) for v in md['verts']])
            out.mesh_data.append(md)
        P = n64dl.geometry(pack, od + dl)['tris']; Q = tri(out)
        lo = lambda X: [int(v) for k in range(3) for v in (X[..., k].min(), X[..., k].max())]
        print('%-6s %-28s tris %4d  distance %4.0f of %5d   n64 %s  3ds %s' % (form, dl, len(Q), ch(P, Q), np.ptp(P.reshape(-1, 3), 0).max(), lo(P), lo(Q)))
        if bone == 'joints':
            skin = FX.Skin(od + 'mm3d_gx_%s_skin' % dl); files['alt/' + od + dl] = FX.skin_xml(MK.Joints(c, np.eye(4)), c, {m: c.mesh_data[m]['tris'] for m in ms}, 'gx_' + dl, od, files, skin)[0]; files[skin.path] = skin.blob(); got.append((form, dl, P, out)); continue
        files['alt/' + od + dl] = B.convert(out, 'gx_' + dl, od, files)[0]; got.append((form, dl, P, out))
    return got


if __name__ == '__main__':
    pack = n64dl.Pack('../testbed/mm.o2r'); d = mm3d.Dump(); files = {}; got = build(pack, d, files); n64.write_o2r(sys.argv[1], files)
    import cmbsheet as CS, rast; from PIL import Image, ImageDraw
    rast.CULL = False; S = 190; ims = []
    for form, dl, P, c in got:
        a = [(p, np.zeros((3, 2)), np.full((2, 2, 4), 200, np.uint8), (lambda n: n / (np.linalg.norm(n) + 1e-9))(np.cross(p[1] - p[0], p[2] - p[0]))) for p in P]; b = CS.world(c, range(len(c.mesh_data))); im = Image.new('RGB', (2 * S, S + 14))
        for k, w in enumerate((a, b)): im.paste(FX.draw(w, (.4,), (S, S), fit=a + b), (k * S, 14))
        ImageDraw.Draw(im).text((2, 1), form + ' ' + dl[-24:], fill=(255, 255, 0)); ims.append(im)
    n = 5; o = Image.new('RGB', (n * 2 * S, -(-len(ims) // n) * (S + 14))); [o.paste(im, (i % n * 2 * S, i // n * (S + 14))) for i, im in enumerate(ims)]; o.save('../out/playerextra.png')
