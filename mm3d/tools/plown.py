"""which clips are stored in the form's own size: the sole height of the N64 body and of the 3DS body, with the place scaled or not"""
import sys, pickle, numpy as np, plconv as P, skel
C = P.Conv(sys.argv[1]); z = C.size; out = {}
other = {'human': ('pg_', 'pz_', 'pn_', 'kf_'), 'kafei': ('pg_', 'pz_', 'pn_'), 'goron': ('pz_', 'pn_', 'kf_'), 'deku': ('pz_', 'pg_', 'kf_'), 'zora': ('pg_', 'pn_', 'kf_'), 'fd': ('pg_', 'pz_', 'pn_', 'kf_')}[C.form]
for name in sorted(C.n64names)[int(sys.argv[2])::2]:
    if name.startswith(other): continue
    try: V = C.table(name)
    except Exception as e: continue
    i = np.unique(np.linspace(0, len(V) - 1, 9).astype(int)); W = V[i].copy(); W[:, :3] = 0; M = C.limbs(W)
    lo = np.array([min(t[0][..., 1].min() for t in skel.limb_geometry(C.pack, C.S, [M[k, l] if l < 21 else None for l in range(len(C.S['limbs']))]).values()) for k in range(len(i))])
    f = next((x for x in P.DIRS[C.form] if '%s/anim/%s.csab' % (x, name) in C.A), None); lo3 = y3 = None
    if f:
        clip = P.csab5.load(C.A['%s/anim/%s.csab' % (f, name)]); T, _, _ = P.csab5.locals_(C.c.bones, clip); j = np.linspace(0, len(T) - 1, len(i)).round().astype(int); y3 = T[j, 1, 1]
        lo3 = C.low(C.k3(clip)[j]) - z * y3
    out[name] = dict(f=f, y=V[i, 1], lo=lo, y3=y3, lo3=lo3)
pickle.dump(out, open('../out/plown_%s%s.pkl' % (C.form, sys.argv[2]), 'wb')); print(C.form, len(out))
