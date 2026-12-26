"""Pair N64 limbs with 3DS bones and N64 animations with 3DS clips. Joint positions over time are compared first, because they do not
depend on how either skeleton turns its bones; the turn from bone frame to limb frame must then stay the same in every clip.
python native_pair.py part parts out.pkl"""
import os, sys, json, pickle, time
import numpy as np
import n64dl, skel, mm3d, cmb, native_match as NM
from native_survey import n64_anims, clips_of

SAMPLES = 12
EMPTY = set(open('../out/empty_clips.txt').read().split('\n'))                 # 3DS clips that move no bone
CENTER = bool(os.environ.get('CENTER'))


def at(W, n=SAMPLES):
    f = np.linspace(0, len(W) - 1, n); a = np.floor(f).astype(int); b = np.minimum(a + 1, len(W) - 1); return a, b, (f - a)


def joints(W):
    a, b, t = at(W); return W[a, :, :3, 3] * (1 - t)[:, None, None] + W[b, :, :3, 3] * t[:, None, None]


def rots(W, idx=None):
    a, b, t = at(W); n = np.where(t < .5, a, b); return NM.unit(W[n][..., :3, :3])


def assign(C):
    """rows to columns, one to one, least total cost (Hungarian method); needs rows <= columns"""
    n, m = C.shape; u, v, p, way = np.zeros(n + 1), np.zeros(m + 1), np.zeros(m + 1, int), np.zeros(m + 1, int)
    for i in range(1, n + 1):
        p[0] = i; j0 = 0; lo = np.full(m + 1, np.inf); used = np.zeros(m + 1, bool)
        while True:
            used[j0] = True; i0 = p[j0]; cur = C[i0 - 1] - u[i0] - v[1:]; free = ~used[1:]
            up = free & (cur < lo[1:]); lo[1:][up] = cur[up]; way[1:][up] = j0
            j1 = 1 + int(np.where(free, lo[1:], np.inf).argmin()); dl = lo[j1]
            u[p[used]] += dl; v[used] -= dl; lo[~used] -= dl; j0 = j1
            if p[j0] == 0: break
        while j0: p[j0] = p[way[j0]]; j0 = way[j0]
    out = np.zeros(n, int)
    for j in range(1, m + 1):
        if p[j]: out[p[j] - 1] = j - 1
    return out


def once(C, again):
    """like assign, but a column can serve another row for the extra cost `again`"""
    return assign(np.concatenate([C] + [C + again * k for k in range(1, 1 + -(-len(C) // C.shape[1]) + 1)], 1)) % C.shape[1]


def pair(S, c, anims, clips):
    """-> dict(clip: anim -> (clip, error), bm, turn, stats)"""
    limbs = [l for l, L in enumerate(S['limbs']) if L]; an, cn = list(anims), list(clips)
    J = {a: joints(anims[a])[:, limbs] for a in an}; K = {k: joints(clips[k]) for k in cn}
    hasroot = len(limbs) > 1 and len(c.bones) > 1; root = {x: (v[:, :1].copy() if hasroot else 0 * v[:, :1]) for x, v in {**J, **K}.items()}
    J = {a: v - root[a] for a, v in J.items()}; K = {k: v - root[k] for k, v in K.items()}      # the 3DS sometimes moves the whole body differently
    H = max(np.median([np.ptp(j, 1).max() for j in J.values()]), np.ptp([w[:3, 3] for w in c.world], 0).max() * .3, 1.0)
    LR = {a: rots(anims[a])[:, limbs] for a in an}; BR = {k: rots(clips[k]) for k in cn}
    D = {(a, k): np.linalg.norm(J[a][:, :, None] - K[k][:, None], axis=-1).mean(0) / H for a in an for k in cn}        # limb x bone
    flen = lambda a, k: (0.0 if len(anims[a]) == len(clips[k]) else 0.06 + 0.1 * min(abs(len(anims[a]) - len(clips[k])) / len(anims[a]), 1)) + .3 * min(np.linalg.norm(root[a] - root[k], axis=-1).mean() / H, .5)
    par = {k: l for l, ks in NM.limb_children(S).items() for k in ks}; dl = np.array([bool(S['limbs'][l].get('dl')) for l in limbs])
    off = np.array([[abs(np.linalg.norm(S['limbs'][l]['pos']) - np.linalg.norm(np.linalg.inv(c.world[b['parent']])[:3, :3] @ (c.world[i][:3, 3] - c.world[b['parent']][:3, 3]) if b['parent'] >= 0 else 0)) / H if l else 0
                     for i, b in enumerate(c.bones)] for l in limbs]).clip(0, .5)
    bm = None
    for it in range(8 if CENTER else 4):
        sc = np.array([[(D[a, k].min(1).mean() if bm is None else D[a, k][np.arange(len(limbs)), bm].mean() + turnerr(LR[a], BR[k], bm, C) / 60) + flen(a, k) for k in cn] for a in an])
        pick = once(sc, .12); best = {a: cn[pick[i]] for i, a in enumerate(an)}; order = np.argsort(sc.min(1)); use = [an[i] for i in order[:max(1, int(len(an) * .7))]]
        if CENTER and bm is not None:                                       # the root bone sits somewhere else: compare around the middle of the paired joints
            Jc = {a: v - v.mean(1, keepdims=True) for a, v in J.items()}; Kc = {k: v - v[:, bm].mean(1, keepdims=True) for k, v in K.items()}
            D = {(a, k): np.linalg.norm(Jc[a][:, :, None] - Kc[k][:, None], axis=-1).mean(0) / H for a in an for k in cn}
        P = sum(D[a, best[a]] for a in use) / len(use)
        # how constant the turn limb<-bone is over all used frames; joints at the same place differ only in this
        R = np.concatenate([np.einsum('fbji,fljk->flbik', BR[best[a]], LR[a]) for a in use])            # frames, limb, bone, 3, 3
        M = R.mean(0); u, s, vt = np.linalg.svd(M); sg = np.sign(np.linalg.det(u @ vt)); s[..., 2] *= sg; spread = np.degrees(np.arccos(np.clip((s.sum(-1) - 1) / 2, -1, 1)))
        T = P + spread / 90 + off * .5; new = once(np.where(dl[:, None], T, T * .5), .3); C = np.array([NM.mean_rot(R[:, i, b]) for i, b in enumerate(new)])
        same = bm is not None and (new == bm).all(); bm = new
        if same and it > 2: break
    i = np.arange(len(limbs)); e = {}
    for r, a in enumerate(an):
        o = [pick[r]] + [j for j in np.argsort(sc[r])[:3] if j != pick[r]]
        e[a] = [(cn[j], float(D[a, cn[j]][i, bm].mean()), float(turnerr(LR[a], BR[cn[j]], bm, C)), len(anims[a]), len(clips[cn[j]]), float(sc[r, j])) for j in o]
    return dict(clips=e, bm={l: int(b) for l, b in zip(limbs, bm)}, turn={l: C[n] for n, l in enumerate(limbs)}, pos={l: float(P[n, bm[n]]) for n, l in enumerate(limbs)},
                spread={l: float(spread[n, bm[n]]) for n, l in enumerate(limbs)}, H=float(H), used=use,
                off=np.median([((J[a] + root[a]).mean(1) - (K[best[a]] + root[best[a]])[:, bm].mean(1)).mean(0) for a in use], 0))


def turnerr(L, B, bm, C): return NM.angle(np.einsum('fbji,fbjk->fbik', B[:, bm] @ C, L)).mean()


# the first guess of the model was wrong for these
MODEL = {'object_knight/gIgosSkel': 'king/model/ikana_king.cmb', 'object_cow/gCowTailSkel': 'Model/cow2.cmb', 'object_jg/gGoronElderDrumSkel': 'model/jg_gakki_model.cmb', 'object_osn/gDekuMaskSkel': 'Model/mask_deknuts_event.cmb',
         'object_bg/gTreasureChestShopGalSkel': 'treasure_girl', 'object_jso/gGaroMasterSkel': 'boss_garo', 'object_ha/gHorseBanditSkel': 'horse_goman', 'object_snowman/gEenoSnowPileSkel': 'snowman_dome',
         'object_wf/gWolfosWhiteSkel': 'wolfos_white', 'object_rd/gGibdoSkel': 'gibud', 'object_mnk/gMonkeyHangingRopeSkel': 'monkey_rope', 'object_ikn_demo/object_ikn_demo_Skel_007B48': 'ikana_aide1_head'}

if __name__ == '__main__':
    if len(sys.argv) > 4: k, n, of, keys = 0, 1, sys.argv[3], sys.argv[4:]
    else: k, n, of = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]; keys = json.load(open('../out/all_keys.json'))
    rigs = pickle.load(open('../out/char_rigs.pkl', 'rb')); omap = json.load(open('../out/objmap3ds.json'))
    pack = n64dl.Pack('../testbed/mm.o2r'); d = mm3d.Dump(); res = {}
    for key in keys[k::n]:
        t = time.time(); obj, sk = key.split('/'); r = rigs.get((obj, sk)) or {}
        try:
            if not r.get('tries'): res[key] = dict(err='no 3DS model'); continue
            S = skel.read_skeleton(pack, 'objects/' + key); an = n64_anims(pack, S, 'objects/' + key)
            objs = {a.split('/')[1] for a in an}; archs = [r['arch']] + [omap[o] for o in objs if omap.get(o)]; best = None
            if not an: res[key] = dict(err='no N64 animation'); continue
            for m in [next(f for f in d.archive(r['arch']) if f.endswith(MODEL[key].split('/')[-1].replace('.cmb', '') + '.cmb'))] if key in MODEL else dict.fromkeys(x['model'] for x in r['tries'][:3]):
                c = cmb.load(d.archive(r['arch'])[m], tex=False); cl = {k: v for k, v in clips_of(d, c, dict.fromkeys(archs)).items() if k not in EMPTY}
                if not cl: continue
                p = pair(S, c, an, cl); q = np.median([v[0][1] + v[0][2] / 60 for v in p['clips'].values()])
                if best is None or q < best[0]: best = (q, dict(p, arch=r['arch'], model=m, q=float(q), nclips=len(cl), bones=len(c.bones), dls=[l for l, L in enumerate(S['limbs']) if L and L.get('dl')]))
            res[key] = best[1] if best else dict(err='no 3DS clip')
        except Exception as e: res[key] = dict(err=type(e).__name__ + ' ' + str(e)[:150])
        print(key, round(time.time() - t, 1), res[key].get('q'), res[key].get('err', ''), flush=True); pickle.dump(res, open(of, 'wb'))
