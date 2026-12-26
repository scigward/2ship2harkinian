import sys, pickle, re, collections
import numpy as np
import n64dl, skel, mm3d, cmb, match as M

def sample(tris, n=600, seed=0):
    t = np.asarray(tris, float)
    a = np.linalg.norm(np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0]), axis=1) + 1e-9
    rs = np.random.RandomState(seed)
    i = rs.choice(len(t), n, p=a / a.sum())
    u = rs.rand(n, 2); f = u.sum(1) > 1; u[f] = 1 - u[f]
    return t[i, 0] + u[:, :1] * (t[i, 1] - t[i, 0]) + u[:, 1:] * (t[i, 2] - t[i, 0])

def m3_tris(c):
    out = []
    for md in c.mesh_data:
        if not md['tris']: continue
        P = np.array([v['pos'] for v in md['verts']])
        out.append(P[np.array(md['tris'])])
    return np.concatenate(out) if out else None

if __name__ == '__main__':
    pack = n64dl.Pack('../testbed/mm.o2r'); d = mm3d.Dump()
    res = []
    for o in sorted(pickle.load(open('../out/skel_objs.pkl', 'rb'))):
        arch = M.archive_for(o)
        if not arch: continue
        try: files = d.archive(arch)
        except Exception: continue
        for n in pack.names:
            if n.startswith('objects/%s/' % o) and n.endswith('Skel') and pack.read(n)[4:8] == b'LKSO':
                try:
                    S = skel.read_skeleton(pack, n); W = skel.rest_pose(S); g = skel.limb_geometry(pack, S, W)
                except Exception: continue
                if not g: continue
                tris = np.concatenate([v[0] for v in g.values()]); P6 = sample(tris)
                best = None
                for fn, b in files.items():
                    if not fn.endswith('.cmb'): continue
                    try: c = cmb.load(b, tex=False)
                    except Exception: continue
                    T = m3_tris(c)
                    if T is None or not len(T): continue
                    ch = M.chamfer(P6, sample(T, 600, 1))
                    if best is None or ch < best[0]: best = (ch, fn, len(c.bones))
                if best: res.append((best[0], o, n.split('/')[-1], arch, best[1], best[2], len(S['limbs'])))
                print('%.3f' % best[0] if best else '-', o, n.split('/')[-1], best[1:] if best else '', flush=True)
    pickle.dump(res, open('../out/char_matches.pkl', 'wb'))
