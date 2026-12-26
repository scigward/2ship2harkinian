"""how well every character pairs with its 3DS model for nativechar.py: bones, joint offsets, clips. python native_survey.py part parts out"""
import sys, json, pickle, time, numpy as np
import n64dl, skel, mm3d, cmb, csab5, codeidx, native_match as NM
from n3ds import *


# townsfolk play the shared list of z_en_hy_code.c, their own files name no actor
HY = ('object_ahg/gAhgSkel', 'object_sth/gSthSkel', 'object_cne/gHylianYoungWomanSkel')


def n64_anims(pack, S, path):
    """animations the game can play on this skeleton: named by an actor that uses it, else the ones of its object with the same limb count"""
    nl = len(S['limbs']); obj = path.split('/')[1]; out = {}; near = set(codeidx.companions(path)); more = 5 if 'object_giant/' in path else 2
    if path[8:] in HY: near |= codeidx.load()['files']['src/code/z_en_hy_code.c'] | {n for n in pack.names if n.startswith('objects/object_os_anime/') and 'Anim' in n}
    for n in pack.names:
        if 'Anim' in n and n.startswith('objects/') and (n in near or n.startswith('objects/%s/' % obj)):
            A = skel.read_anim(pack, n)
            if A is not None and (len(A['idx']) == nl + 1 or ((n in near or more > 2) and nl + 1 <= len(A['idx']) <= nl + more)): out[n] = NM.n64_world(S, A)
    return out


def clips_of(d, c, archs):
    out = {}
    for ar in archs:
        if ar not in d.actors: continue
        for n, b in d.archive(ar).items():
            if n.endswith('.csab'):
                try: cl = csab5.load(b)
                except Exception: continue
                if max(cl[1], default=0) < len(c.bones): out[ar + ':' + n] = csab5.world(c.bones, cl)
    return out


if __name__ == '__main__':
    k, n, of = int(sys.argv[1]), int(sys.argv[2]), sys.argv[3]
    keys = json.load(open('../out/all_keys.json')); rigs = pickle.load(open('../out/char_rigs.pkl', 'rb')); omap = json.load(open('../out/objmap3ds.json'))
    pack = n64dl.Pack('../testbed/mm.o2r'); d = mm3d.Dump(); res = {}
    for key in keys[k::n]:
        t = time.time(); obj, sk = key.split('/')
        try:
            r = rigs.get((obj, sk)); good = [x for x in r['tries']] if r and 'tries' in r else []
            if not good: res[key] = dict(err='no 3DS model'); continue
            S = skel.read_skeleton(pack, 'objects/' + key); arch = r['arch']; best = None
            for x in good[:3]:
                c = cmb.load(d.archive(arch)[x['model']], tex=False); cost, bm = NM.bone_map(S, c, 2)
                if best is None or cost < best[0]: best = (cost, bm, c, x['model'])
            cost, bm, c, model = best
            an = n64_anims(pack, S, 'objects/' + key)
            objs = {a.split('/')[1] for a in an}; archs = [arch] + [q for o in objs for q in (omap.get(o) if isinstance(omap.get(o), list) else [omap.get(o)]) if q and q != arch] + ['zelda2_' + o[7:] for o in objs]
            cl = clips_of(d, c, dict.fromkeys(archs))
            P = NM.pairs(S, bm, cl, an) if cl and an else {}
            res[key] = dict(arch=arch, model=model, cost=cost, limbs=sum(1 for l in S['limbs'] if l), dls=[l for l, L in enumerate(S['limbs']) if L and L.get('dl')], bones=len(c.bones), bm=bm,
                            clips={q: len(v) for q, v in cl.items()}, anims={a: (len(L), P.get(a)) for a, L in an.items()}, height=float(np.ptp(np.array([w[:3, 3] for w in c.world]), 0).max()))
        except Exception as e: res[key] = dict(err=repr(e)[:200])
        print(key, round(time.time() - t, 1), flush=True)
        json.dump(res, open(of, 'w'))
