"""Pair N64 limbs with 3DS bones by their joint offsets, and N64 animations with 3DS clips by their motion"""
import sys, itertools, numpy as np
import n64dl, skel, mm3d, cmb, csab5
from functools import lru_cache


def unit(R): return R / np.maximum(np.linalg.norm(R, axis=-2, keepdims=True), 1e-9)


def angle(R): return np.degrees(np.arccos(np.clip((np.trace(R, axis1=-2, axis2=-1) - 1) / 2, -1, 1)))


def mean_rot(R):
    u, _, vt = np.linalg.svd(R.sum(0)); return u @ np.diag([1, 1, np.sign(np.linalg.det(u @ vt))]) @ vt


def n64_world(S, A):
    return np.array([[np.eye(4) if m is None else m for m in skel.pose(S, A, f)] for f in range(A['frames'])])


def limb_children(S):
    kids = {}
    def walk(i, p):
        while i != 0xFF and i < len(S['limbs']) and S['limbs'][i]:
            if p is not None: kids.setdefault(p, []).append(i)
            walk(S['limbs'][i]['child'], i); i = S['limbs'][i]['sibling']
    walk(0, None); return kids


def bone_map(S, c, depth=2):
    """limb -> bone with the least total joint offset difference. A bone up to `depth` levels below can stand for a limb (the 3DS
    adds shoulders); a limb with no partner costs its own distance and gets None"""
    lk = limb_children(S); bk = {}
    for i, b in enumerate(c.bones): bk.setdefault(b['parent'], []).append(i)

    def below(b, dep):
        out = list(bk.get(b, []))
        if dep > 1:
            for k in bk.get(b, []): out += below(k, dep - 1)
        return out

    def anc(b):
        s = set()
        while b >= 0: s.add(b); b = c.bones[b]['parent']
        return s

    @lru_cache(None)
    def solve(l, b):
        kids = lk.get(l, []); cand = below(b, depth); inv = np.linalg.inv(c.world[b])
        opts = []
        for k in kids:
            o = []
            for j in cand:
                off = (inv @ c.world[j])[:3, 3]; sub, mp = solve(k, j)
                o.append((np.linalg.norm(off - S['limbs'][k]['pos']) + sub, j, mp))
            o.sort(key=lambda t: t[0]); opts.append(o[:6] + [(3000.0, None, ())])
        best = (1e18, ())
        for pick in itertools.product(*opts):
            js = [p[1] for p in pick if p[1] is not None]
            if len(set(js)) < len(js) or any(a != b2 and a in anc(b2) for a in js for b2 in js): continue
            t = sum(p[0] for p in pick)
            if t < best[0]: best = (t, sum((((k, p[1]),) + p[2] for k, p in zip(kids, pick) if p[1] is not None), ()))
        return best
    cost, mp = solve(0, 0)
    return cost, {0: 0, **dict(mp)}


def compare(L, B, bm, w):
    """mean and per-limb rotation difference in degrees over the whole clip, with the 3DS clip stretched to the N64 length"""
    f = np.arange(len(L)); g = np.rint(f * (len(B) - 1) / max(len(L) - 1, 1)).astype(int)
    e = np.array([angle(np.swapaxes(unit(B[g, b, :3, :3]), -1, -2) @ L[f, l, :3, :3]).mean() for l, b in bm.items()])
    return (e * w).sum() / w.sum(), e


def pairs(S, bm, clips, anims):
    w = np.array([1.0 if S['limbs'][l].get('dl') else 0.0 for l in bm]); out = {}
    for n, L in anims.items():
        r = sorted((compare(L, B, bm, w)[0] + 2 * (len(B) != len(L)), k) for k, B in clips.items())
        out[n] = r[:3]
    return out


def study(obj, sk, arch, model):
    pack = n64dl.Pack('../testbed/mm.o2r'); a = mm3d.Dump().archive(arch)
    S = skel.read_skeleton(pack, 'objects/%s/%s' % (obj, sk)); c = cmb.load(a[model], tex=False)
    clips = {}
    for n, b in a.items():
        if n.endswith('.csab'):
            cl = csab5.load(b)
            if max(cl[1], default=0) < len(c.bones): clips[n] = csab5.world(c.bones, cl)
    return pack, S, c, a, clips, {n: n64_world(S, A) for n, A in skel.anims_for(pack, obj, len(S['limbs']))}


if __name__ == '__main__':
    pack, S, c, a, clips, anims = study(*sys.argv[1:5])
    cost, bm = bone_map(S, c)
    print('offset cost %.0f' % cost, bm)
    for n, r in pairs(S, bm, clips, anims).items():
        print('%-42s %3d ->' % (n.split('/')[-1], len(anims[n])), ['%s(%d) %.1f' % (k.split('/')[-1][:-5], len(clips[k]), e) for e, k in r])
