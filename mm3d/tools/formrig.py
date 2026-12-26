"""Link forms: the 3DS Deku, Goron, Zora and Fierce Deity share the human bone tree and the N64 skeletons share the human limb tree,
so the human LinkRig (MAP, ANCHOR, KIDS, overlap, balls) is reused with a body mesh list per form"""
import sys, pickle, numpy as np
import n64dl, skel, mm3d, cmb, linkrig as LR

FORMS = {
    'deku':  dict(name='Deku', obj='object_link_nuts',  skel='gLinkDekuSkel',        arch='zelda2_link_nuts_new',  file='nuts/model/link_deknuts.cmb', body=[5, 8, 12, 0, 2, 13, 14, 19, 10], wait='link_normal_wait'),
    'goron': dict(name='Goron', obj='object_link_goron', skel='gLinkGoronSkel',       arch='zelda2_link_goron_new', file='goron/model/link_goron.cmb',  body=[3, 0, 1, 2, 6, 7, 9],                     wait='pg_wait'),
    'zora':  dict(name='Zora', obj='object_link_zora',  skel='gLinkZoraSkel',        arch='zelda2_link_zora_new',  file='zora/model/link_zora.cmb',    body=[3, 7, 4, 13, 14, 1, 2, 22, 24],  wait='pz_wait'),
    'fd':    dict(name='FierceDeity', obj='object_link_boy',   skel='gLinkFierceDeitySkel', arch='zelda2_link_boy_new',   file='boy/model/link_demon.cmb',    body=[0, 1, 2, 3, 4, 5, 6, 7, 8, 10, 11, 12, 13, 14, 16, 19, 21, 22, 23, 24], wait='link_normal_wait'),
}


def build(pack, d, key, anim=None):
    f = FORMS[key]; S = skel.read_skeleton(pack, 'objects/%s/%s' % (f['obj'], f['skel']))
    c = cmb.load(d.archive(f['arch'])[f['file']]); c.mesh_data = [c.mesh_data[i] for i in f['body']]
    cands = LR.player_cands(pack)
    F = LR.LinkRig(pack, S, c, f['obj'], anim=anim, cands=None if anim else cands)
    return F, f


if __name__ == '__main__':
    import rast, time
    from PIL import Image
    rast.CULL = False
    pack = n64dl.Pack('../testbed/mm.o2r'); d = mm3d.Dump()
    keys = sys.argv[1:] or list(FORMS)
    poses = {}
    try: poses = pickle.load(open('../out/form_rig_poses.pkl', 'rb'))
    except Exception: pass
    for key in keys:
        t = time.time(); F, f = build(pack, d, key, poses.get(key))
        poses[key] = F.pose_name; pickle.dump(poses, open('../out/form_rig_poses.pkl', 'wb'))
        errs = {l: F.limb_error(l) for l in F.piece if l in F.map and l in F.geo}
        print(key, 'pose', F.pose_name, 'reg %.3f' % F.chamfer, 'limb errors', {l: round(e, 2) for l, e in sorted(errs.items())}, '[%ds]' % (time.time() - t), flush=True)
        A = skel.read_anim(pack, 'objects/gameplay_keep/gPlayerAnim_' + f['wait']); M = skel.pose(F.S, A, 0)
        F.overlap()
        o = Image.new('RGB', (4 * 420, 520))
        for k, yw in enumerate((0.0, np.pi / 2)):
            o.paste(rast.render_n64(F, M, views=(yw,), size=(420, 520)), (k * 420, 0))
            o.paste(rast.render_rig(F, M, views=(yw,), size=(420, 520)), ((k + 2) * 420, 0))
        o.save('../out/formfit_%s.png' % key)
        pickle.dump(F, open('../out/formF_%s.pkl' % key, 'wb'))
