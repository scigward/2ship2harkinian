"""world turns of the N64 limbs against the 3DS bones for every player motion with the same name -> out/plcmp.pkl"""
import os, sys, pickle, collections
os.environ['OMP_NUM_THREADS'] = '1'
import numpy as np, mm3d, cmb, csab5, n64dl, skel, native_match as NM
MAP = {0: 0, 1: 1, 2: 2, 9: 9, 20: 10, 10: 11, 11: 12, 13: 15, 14: 16, 15: 17, 16: 19, 17: 20, 18: 21, 3: 6, 4: 7, 5: 8, 6: 3, 7: 4, 8: 5}

def load():
    d = mm3d.Dump(); A = d.archive('zelda2_link_new'); pack = n64dl.Pack('../testbed/mm.o2r')
    S = skel.read_skeleton(pack, 'objects/object_link_child/gLinkHumanSkel')
    c = cmb.load(d.archive('zelda2_link_child_new')['child/model/link_child.cmb'])
    n64 = {n.split('/')[-1][12:]: n for n in pack.names if n.startswith('objects/gameplay_keep/gPlayerAnim_')}
    return d, A, pack, S, c, n64

if __name__ == '__main__':
    d, A, pack, S, c, n64 = load(); out = {}
    for k in sorted(A):
        if not k.endswith('.csab'): continue
        form, name = k.split('/')[0], k.split('/')[-1][:-5]
        if name not in n64: continue
        a = skel.read_anim(pack, n64[name])
        if a is None: continue
        W = csab5.world(c.bones, csab5.load(A[k])); L = NM.n64_world(S, a)
        t = np.linspace(0, 1, 12); fi = np.round(t * (len(W) - 1)).astype(int); gi = np.round(t * (len(L) - 1)).astype(int)
        out[form, name] = (len(L), len(W), L[gi], W[fi])
    pickle.dump((MAP, out), open('../out/plcmp.pkl', 'wb')); print(len(out))
