"""better turns between N64 limbs and 3DS bones: the most common turn over all matched frames, not the mean.
python native_turn.py part parts out.pkl  -> prints the joint error of the copied N64 motion with the old and the new turns"""
import os, sys, pickle
import numpy as np
import n64dl, skel, mm3d, cmb, csab5, native_match as NM
from native_pair import rots


def mode(R, wide=22.0):
    """the rotation with the most samples around it, and the share of samples within `wide` degrees"""
    if len(R) > 400: R = R[np.linspace(0, len(R) - 1, 400).astype(int)]
    A = np.degrees(np.arccos(np.clip((np.einsum('aij,bij->ab', R, R) - 1) / 2, -1, 1))); i = np.clip(1 - A / wide, 0, 1).sum(1).argmax(); near = A[i] < wide
    return NM.mean_rot(R[near]), near.mean()


def swing(a, b):
    """smallest rotation that turns a onto b"""
    a, b = a / np.linalg.norm(a), b / np.linalg.norm(b); v = np.cross(a, b); c = a @ b
    if c < -.999: return None
    K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]]); return np.eye(3) + K + K @ K / (1 + c)


def samples(pack, d, S, c, r, good):
    arcs = {}; out = []; limbs = sorted(r['bm']); bones = [r['bm'][l] for l in limbs]
    for n in good:
        ar, f = r['clips'][n][0][0].split(':'); arcs[ar] = arcs.get(ar) or d.archive(ar)
        W = csab5.world(c.bones, csab5.load(arcs[ar][f])); L = NM.n64_world(S, skel.read_anim(pack, n))
        out.append(np.einsum('fbji,fbjk->fbik', rots(np.asarray(W), None)[:, bones], rots(np.asarray(L), None)[:, limbs]))
    return limbs, np.concatenate(out)


def turns(pack, d, S, c, r, good):
    limbs, R = samples(pack, d, S, c, r, good); T, share = {}, {}
    for i, l in enumerate(limbs): T[l], share[l] = mode(R[:, i])
    return T, share


def aim(S, c, bm, T, share, sure=.6):
    """where the samples do not agree, turn the bone so that its child joint lies in the N64 direction"""
    kids = NM.limb_children(S); T = dict(T)
    for l, b in bm.items():
        ks = [k for k in kids.get(l, []) if k in bm and c.bones[bm[k]]['parent'] == b]
        if share[l] >= sure or len(ks) != 1: continue
        k = ks[0]; dl = np.asarray(S['limbs'][k]['pos'], float); db = np.linalg.inv(c.world[b])[:3, :3] @ (c.world[bm[k]][:3, 3] - c.world[b][:3, 3])
        if min(np.linalg.norm(dl), np.linalg.norm(db)) < 1: continue
        A = swing(T[l].T @ db, dl)
        if A is not None: T[l] = T[l] @ A.T
    return T


def poserr(c, bm, T, R, L, H):
    n = len(R); W = np.zeros((n, len(c.bones), 4, 4)); W[..., 3, 3] = 1
    for b, q in enumerate(c.bones):
        M = np.zeros((n, 4, 4)); M[:, :3, :3] = R[:, b]; M[:, :3, 3] = T[:, b]; M[:, 3, 3] = 1; W[:, b] = M if q['parent'] < 0 else W[:, q['parent']] @ M
    ls = sorted(bm); a = W[..., :3, 3][:, [bm[l] for l in ls]]; b = L[..., :3, 3][:, ls]; return np.linalg.norm((a - a.mean(1, keepdims=True)) - (b - b.mean(1, keepdims=True)), axis=-1).mean(1) / H


def quality(clips, r):
    """accepted pairs, the closest ones first"""
    import nativeall as A
    good = [n for n, v in clips.items() if A.accepted(v)]; raw = {n: next((q for q in r['clips'][n] if q[0] == clips[n][0][0]), r['clips'][n][0]) for n in good}
    good.sort(key=lambda n: raw[n][1] + raw[n][2] / 90); sure = [n for n in good if raw[n][1] < .13]; return sure[:max(3, len(sure) * 2 // 3)] or good[:3]


if __name__ == '__main__':
    import nativeall as A
    k, n, of = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]; R0 = pickle.load(open(os.environ.get('PAIRS', '../out/npair5.pkl'), 'rb')); pack = n64dl.Pack('../testbed/mm.o2r'); d = mm3d.Dump(); out = {}
    for key in [x for x in sorted(R0) if 'err' not in R0[x]][k::n]:
        r = R0[key]; clips = A.choose(r['clips']); q = dict(r, clips=clips)
        try:
            S = skel.read_skeleton(pack, 'objects/' + key); c = cmb.load(d.archive(r['arch'])[r['model']], tex=False); bm = r['bm']; good = quality(clips, r)
            use = good or [min(clips, key=lambda n: clips[n][0][1] % 9)]; T1, share = turns(pack, d, S, c, q, use); T2 = aim(S, c, bm, T1, share); T3 = aim(S, c, bm, T1, share, 2); T4 = aim(S, c, bm, r['turn'], share, 2)
            ar, f = clips[use[0]][0][0].split(':'); T, R, _ = csab5.locals_(c.bones, csab5.load(d.archive(ar)[f])); rest = (T[0], R[0], np.zeros(3))
            e = []
            for t, dls in ((r['turn'], ()), (r['turn'], r['dls']), (T1, r['dls']), (T2, r['dls']), (T3, r['dls']), (T4, r['dls'])):
                x = []
                for a in list(clips)[::max(1, len(clips) // 5)]: L = np.asarray(NM.n64_world(S, skel.read_anim(pack, a)))[::6]; x.append(poserr(c, bm, *A.retarget(c, bm, t, r['spread'], L, rest, dls), L, r['H']).mean())
                e.append(float(np.mean(x)))
            low = {l: round(s, 2) for l, s in share.items() if s < .5}; copied = sum(not A.accepted(v) for v in clips.values())
            out[key] = dict(turn=[T1, T2, T3, T4], share=share, err=e); print('%-28s old %.3f own %.3f mode %.3f aim %.3f all %.3f oldall %.3f copied %d of %d  unsure limbs %d of %d' % (key.split('/')[1][-28:], *e, copied, len(clips), len(low), len(share)), flush=True)
        except Exception as x: print('FAILED', key, type(x).__name__, x, flush=True)
        pickle.dump(out, open(of, 'wb'))
