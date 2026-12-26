"""variants from the game code: every list an actor draws on a limb (limbdl.json, read from its limb callbacks) is
matched one to one with the 3DS part meshes (meshes rigid on one bone) by shape in that limb's frame"""
import json
import numpy as np
import n64dl, charmatch as CM
from charbuild import cKDTree

LIMBDL = None


def lists(skelpath):
    global LIMBDL
    if LIMBDL is None: LIMBDL = json.load(open('../out/limbdl.json'))
    return {dl: e for dl, e in LIMBDL.get(skelpath, {}).items() if not DEAD.get(skelpath, lambda dl, e: False)(dl, e)}


# lists the game never draws: z_en_in.c swaps in its sp50 table only while unk23C != 0, and unk23C is only ever set to 0
DEAD = {'objects/object_in/object_in_Skel_014EA8': lambda dl, e: e['mode'] == 'replace'}


def rigid_parts(c, share=0.9):
    out = {}
    for mi, md in enumerate(c.mesh_data):
        top = [max(v['w'], key=lambda x: x[1])[0] for v in md['verts'] if v['w']]
        if md['tris'] and top:
            b = max(set(top), key=top.count)
            if top.count(b) >= share * len(top): out[mi] = b
    return out


def one_way(P, Q):
    """mean distance from P to Q over the size of P"""
    return cKDTree(Q).query(P)[0].mean() / max(np.ptp(P, 0).max(), 1.0)


def cost(P, Q): return 0.5 * (one_way(P, Q) + one_way(Q, P) * max(np.ptp(Q, 0).max(), 1.0) / max(np.ptp(P, 0).max(), 1.0))


def cost_free(P, Q, iters=8):
    """shape cost of P and Q with their placement and turn removed: both centered, Q turned onto P by its main axes
    (4 sign choices) and a few ICP steps; for parts whose limb frame is not yet trusted"""
    P = P - P.mean(0); Q = Q - Q.mean(0)
    def axes(X):
        _, V = np.linalg.eigh(np.cov(X.T)); V = V[:, ::-1]
        return V if np.linalg.det(V) > 0 else V * np.array([1, 1, -1])
    Vp, Vq = axes(P), axes(Q); tp = cKDTree(P); best = 9.0
    for s1 in (1, -1):
        for s2 in (1, -1):
            R = Vp @ np.diag([s1, s2, s1 * s2]) @ Vq.T; cur = Q @ R.T
            for _ in range(iters):
                j = tp.query(cur)[1]; U, _, Vt = np.linalg.svd(P[j].T @ cur)
                D = np.eye(3); D[2, 2] = np.sign(np.linalg.det(U @ Vt)); cur = cur @ (U @ D @ Vt).T
            best = min(best, cost(P, cur))
    return best


ADD_LIMIT = 0.07  # with near() the Gorman head no longer competes; his bucket fits at 0.063
COPY = 0.01      # same shape on another bone: below this the two meshes are the same model


def parent_of(S, l):
    for k, Lk in enumerate(S['limbs']):
        ch = Lk['child'] if Lk else 255
        while ch != 255 and ch < len(S['limbs']) and S['limbs'][ch]:
            if ch == l: return k
            ch = S['limbs'][ch]['sibling']
    return None


def plan(pack, F, c, S, props=(), limit=0.08, prop_limit=0.03):
    """F: a first fit of all meshes (for scale only: the costs ignore placement and turn). props: [(name, cmb)] other
    models of the archive. -> dict(add={dl: (limb, [mesh])}, prop={dl: name}, replace={dl: (limb, mesh)},
    default={limb: mesh}, fit_geo={limb: [dl]}, skip=set, drop=set, keep_n64=[dl])"""
    L = lists(S['path']); parts = rigid_parts(c); own_dir = S['path'].rsplit('/', 1)[0] + '/'
    rows = []                                            # (dl, limb, mode)
    for dl, e in L.items():
        for l in e['limbs']:
            if l in F.map: rows.append((dl, l, e['mode']))
    for l in sorted({l for _, l, m in rows if m == 'replace'}):
        own = S['limbs'][l] and S['limbs'][l].get('dl')
        if own: rows.append((own.replace('__OTR__', ''), l, 'default'))
    rows = [r for i, r in enumerate(rows) if r not in rows[:i] and not (r[2] == 'replace' and (r[0], r[1], 'default') in rows)]
    geo = []
    for dl, l, _ in rows:
        try: T = n64dl.geometry(pack, dl)['tris']
        except Exception: T = np.zeros((0, 3, 3))
        geo.append(CM.sample(T, 600) if len(T) >= 2 else None)
    tris = lambda ms: np.array([[F.local_pos(0, c.mesh_data[m]['verts'][x]) for x in t] for m in ms for t in c.mesh_data[m]['tris']])
    pts = {m: CM.sample(tris([m]), 600, 1) for m in parts}
    # a 3DS prop can be two meshes on one bone (pitchfork tines + handle): such pairs may stand for one added list
    def near(l, bone):          # the bone's limb is l, its parent or a child (a prop drawn on a hand may hang on the forearm)
        lb = F.limb_of(bone)
        return lb is None or lb == l or parent_of(S, lb) == l or parent_of(S, l) == lb
    pair = [(a, b) for a in sorted(parts) for b in sorted(parts) if a < b and parts[a] == parts[b]]
    cand = [(m,) for m in sorted(parts)] + pair
    gpts = {g: pts[g[0]] if len(g) == 1 else CM.sample(tris(g), 600, 1) for g in cand}
    C = np.full((len(rows), len(cand)), 9.0)
    for i, P in enumerate(geo):
        if P is not None:
            for j, g in enumerate(cand):
                if len(g) == 1 or rows[i][2] == 'add': C[i, j] = cost_free(P, gpts[g])
                if len(g) == 2 and C[i, j] >= prop_limit: C[i, j] = 9.0     # a pair only when it fits as closely as a prop
                if rows[i][2] == 'add' and C[i, j] >= (ADD_LIMIT if rows[i][0].startswith(own_dir) else 0.08): C[i, j] = 9.0  # Gorman mug took his face at 0.07; the Mask of Truth of another object fits Sth at 0.074
                if rows[i][2] == 'add' and not near(rows[i][1], parts[g[0]]): C[i, j] = 9.0     # a prop moves with its limb
    got, D = {}, C.copy()                               # greedy one to one pairing, lowest cost first
    while D.size and D.min() < limit:
        i, j = np.unravel_index(D.argmin(), D.shape); got[i] = (cand[j], C[i, j]); D[i, :] = 9
        D[:, [k for k, g in enumerate(cand) if set(g) & set(cand[j])]] = 9
    out = dict(add={}, prop={}, replace={}, default={}, fit_geo={}, skip=set(), drop=set(), keep_n64=[], costs=(rows, cand, C))
    used = {m for g, _ in got.values() for m in g}
    for i, (dl, l, mode) in enumerate(rows):
        g = got.get(i, (None,))[0]; m = None if g is None else g[0]
        if mode == 'add':
            if g is not None: out['add'][dl] = (l, list(g))
            elif geo[i] is not None:
                best = min(((cost_free(geo[i], Q * (np.ptp(geo[i], 0).max() / np.ptp(Q, 0).max())), n) for n, Q in props), default=(9, None))
                if best[0] < prop_limit: out['prop'][dl] = best[1]
                else: out['keep_n64'].append(dl)
        elif mode == 'replace': out['replace'][dl] = (l, m)
        else: out['default'][l] = m
    for i, (dl, l, mode) in enumerate(rows):            # two actors swap in their own head on one limb: both get the matched part
        if mode == 'replace' and out['replace'].get(dl, (l, 0))[1] is None:
            for dl2, (l2, m2) in out['replace'].items():
                if l2 == l and m2 is not None and (m2,) in cand and C[i, cand.index((m2,))] < limit: out['replace'][dl] = (l, m2); break
    for l in {l for _, l, _ in rows}:                    # the fit sees each limb as the game draws it by default
        adds = [(got[i][1], i) for i, (dl, ll, mode) in enumerate(rows) if ll == l and mode == 'add' and i in got and out['add'].get(dl, (None,))[0] == l]
        if adds:
            i = min(adds)[1]; out['fit_geo'][l] = [rows[i][0]]
            out['skip'] |= {m for c_, k in adds if k != i for m in got[k][0]}
    out['skip'] |= {m for dl, (l, m) in out['replace'].items() if m is not None}
    props_used = {m for dl, (l, ms) in out['add'].items() for m in ms}       # only added props: a mirrored hand is no copy
    used = props_used | {m for _, m in out['replace'].values() if m is not None} | {m for m in out['default'].values() if m is not None}
    # one list drawn on two limbs (Gorman's pitchfork on 11 or 14) keeps one 3DS copy: the other row's match is a copy
    for m in sorted(parts):                             # copies of a matched part: on its own bone, or the same prop in the other hand
        if m not in used and any(cost_free(pts[u], pts[m]) < (limit if parts[u] == parts[m] else COPY if u in props_used else -1) for u in used): out['drop'].add(m)
    out['skip'] |= out['drop']
    return out
