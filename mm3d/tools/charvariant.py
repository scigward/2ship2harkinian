"""3DS models keep a character's swappable parts (eye sets, hands, heads, hair) as meshes on top of each other.
The N64 game keeps them as separate display lists and swaps them in code. charmod.VARIANTS says, per skeleton,
which 3DS meshes go onto which N64 list; this module writes those lists."""
import copy, itertools
from known import known
import numpy as np
import n64, n64dl, build_mod as B, charmatch as CM
from charbuild import cKDTree, umeyama


def place(F, c, tris_by_mesh, l):
    """meshes cut to the given triangles, set rigidly in the frame of limb l"""
    out = copy.copy(c); out.mesh_data = []
    for mi, ts in tris_by_mesh.items():
        md = c.mesh_data[mi]; used = sorted({x for t in ts for x in t}); re = {x: k for k, x in enumerate(used)}
        verts = []
        for x in used:
            v = md['verts'][x]; p = F.local_pos(l, v)
            q = F.local_pos(l, dict(v, pos=np.asarray(v['pos'], float) + 20.0 * np.asarray(v['nrm'], float)))
            n = q - p; verts.append(dict(v, pos=p, nrm=n / (np.linalg.norm(n) + 1e-9)))
        out.mesh_data.append(dict(md, verts=verts, tris=[[re[x] for x in t] for t in ts]))
    return out


def write(F, c, tris_by_mesh, l, dlpath, key, objdir, files):
    if not any(tris_by_mesh.values()):                  # its part is drawn by another list
        files['alt/' + dlpath] = n64.dl_xml(['<EndDisplayList/>']); return
    files['alt/' + dlpath] = B.convert(place(F, c, tris_by_mesh, l), key, objdir, files)[0]


ROTS = [np.array(R) for R in itertools.product(*[[(1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)]] * 3)
        if abs(np.linalg.det(np.array(R))) == 1 and np.linalg.det(np.array(R)) > 0]


def fit(pack, c, ms, dlpath, key, objdir, files):
    """meshes ms set onto the N64 list dlpath by shape (scale, turn, offset), for parts the game draws through
    its own extra transform"""
    P6 = CM.sample(n64dl.geometry(pack, dlpath)['tris'], 1500)
    P3 = CM.sample(np.concatenate([np.array([[c.mesh_data[m]['verts'][x]['pos'] for x in t] for t in c.mesh_data[m]['tris']]) for m in ms]), 1500)
    ch, S, R, t = known(('fit', key, dlpath, tuple(map(int, ms))), lambda: register(P3, P6))
    out = copy.copy(c); out.mesh_data = []
    for m in ms:
        md = c.mesh_data[m]
        out.mesh_data.append(dict(md, verts=[dict(v, pos=S * R @ np.asarray(v['pos'], float) + t, nrm=R @ np.asarray(v['nrm'], float)) for v in md['verts']]))
    files['alt/' + dlpath] = B.convert(out, key, objdir, files)[0]
    return ch, out


def register(P3, P6, rots=ROTS):
    """scale, turn and offset that lay the point set P3 onto P6 -> (chamfer / size, S, R, t)"""
    if np.ptp(P3, 0).max() < 1e-6 or np.ptp(P6, 0).max() < 1e-6: return 9.0, 1.0, np.eye(3), np.zeros(3)      # a part without a size fits nothing
    t6 = cKDTree(P6); best = None
    for R0 in rots:
        Q = P3 @ R0.T; s0 = np.ptp(P6, 0).max() / np.ptp(Q, 0).max(); t0 = (P6.max(0) + P6.min(0)) / 2 - s0 * (Q.max(0) + Q.min(0)) / 2
        S, R, t = s0, R0, t0; cur = s0 * Q + t0
        for _ in range(25):
            d, j = cKDTree(cur).query(P6); keep = d <= np.percentile(d, 85)
            s, Rr, tt = umeyama(cur[j[keep]], P6[keep]); cur = s * cur @ Rr.T + tt
            S, R, t = s * S, Rr @ R, s * Rr @ t + tt
        ch = 0.5 * (cKDTree(cur).query(P6)[0].mean() + t6.query(cur)[0].mean()) / np.ptp(P6, 0).max()
        if best is None or ch < best[0]: best = (ch, S, R, t)
    return best


def tint(c, mi, twin, segs):
    """one body for two looks that the game colors itself (segs: [(segment, rgb)]): triangles that look the same in
    mesh mi and its twin keep their texture, the others take a gray texture times the game color of the closest hue.
    -> the indices of the new meshes that replace mi"""
    md = c.mesh_data[mi]; mat = c.materials[md['mat']]
    T = c.textures[mat['maps'][0]['tex']]['rgba'].astype(float); U = c.textures[c.materials[c.mesh_data[twin]['mat']]['maps'][0]['tex']]['rgba'].astype(float)
    h, w = T.shape[:2]
    def sample(X, uv):
        return X[min(h - 1, int(uv[1] % 1 * h)), min(w - 1, int(uv[0] % 1 * w)), :3]
    def hue(x): return x / (np.linalg.norm(x) + 1e-6)
    cls = []
    for t in md['tris']:
        uvs = [md['verts'][x]['uv'] for x in t]; uvs.append(np.mean(uvs, 0))
        s = np.mean([sample(T, u) for u in uvs], 0); f = np.mean([sample(U, u) for u in uvs], 0)
        cls.append(-1 if np.abs(s - f).mean() < 20 else int(np.argmax([hue(s) @ hue(np.array(col, float)) for _, col in segs])))
    out = []
    for k in [-1] + list(range(len(segs))):
        ts = [t for t, q in zip(md['tris'], cls) if q == k]
        if not ts: continue
        nm = dict(md, tris=ts)
        if k >= 0:
            seg, col = segs[k]; col = np.array(col, float) / 255
            gray = T[..., :3].max(-1)                                   # value: the shading of the cloth without its hue
            sel = [sample(T, md['verts'][x]['uv']) for t in ts for x in t]
            want = np.mean(sel); got = np.mean([g.max() for g in sel]) * col.mean()
            g = np.clip(gray * (want / max(got, 1e-6)), 0, 255).astype(np.uint8)
            tex = dict(c.textures[mat['maps'][0]['tex']], rgba=np.dstack([g, g, g, T[..., 3].astype(np.uint8)]))
            c.textures.append(tex)
            nmat = copy.deepcopy(mat); nmat['maps'][0]['tex'] = len(c.textures) - 1; nmat['env_seg'] = seg
            c.materials.append(nmat); nm['mat'] = len(c.materials) - 1
        c.mesh_data.append(nm); c.meshes.append(dict(c.meshes[mi])); out.append(len(c.mesh_data) - 1)
    return out
