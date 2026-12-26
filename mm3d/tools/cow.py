"""python cow.py out_dir: the 3DS cow is one skin with its tail, the N64 game moves the tail as an actor of its own. So the skin is cut in two"""
import os, sys, pickle, numpy as np, nativeall as N, charmod, mm3d, n64dl, n64, csab5

TAIL = range(5, 10)
A = 'objects/object_cow/gCow%sAnim'
CLIPS = {'Chew': 'usi_mogmog', 'Moo': 'usi_mooo', 'TailIdle': 'ust_daran', 'TailSwish': 'ust_furifuri'}


def cut(tail):
    def prep(c, d, files):
        for md in c.mesh_data:
            main = [max(v['w'], key=lambda q: q[1])[0] in TAIL for v in md['verts']]
            md['tris'] = [t for t in md['tris'] if (sum(main[i] for i in t) > 1) == tail]
        if tail: c.bones[0]['pos'] = np.array([0., -5700., 3600.])      # EnCow_SetTailPos already moved the actor
        return c, ()
    return prep


if __name__ == '__main__':
    R = pickle.load(open('../out/npair3.pkl', 'rb')); pack = n64dl.Pack('../testbed/mm.o2r'); d = mm3d.Dump(); files = {}
    for name, tail in (('gCowSkel', False), ('gCowTailSkel', True)):
        r = R['object_cow/' + name]; old = r['clips']; r['model'] = 'Model/cow.cmb'; charmod.PREP[name] = cut(tail)
        if tail: r['bm'] = {i: i + 5 for i in range(5)}; r['turn'] = {i: np.eye(3) for i in range(5)}; r['off'] = np.zeros(3)
        r['clips'] = {A % n: [('zelda_cow:Anim/%s.csab' % f, .01, 5, 30, 30, 0)] for n, f in CLIPS.items() if n.startswith('Tail') == tail}
        res = N.build(pack, d, r, 'object_cow/' + name, files); print(res['info']); os.environ.get('NOSHEET') or N.sheet(pack, res, '%s/%s.png' % (sys.argv[1], name))
    n64.write_o2r(sys.argv[1] + '/cow.o2r', files)
