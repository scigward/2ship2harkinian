"""per-limb rotation correction: turn a fitted 3DS limb piece about its joint until it best sits on the N64 limb shape"""
import numpy as np


def rotvec(w):
    t = np.linalg.norm(w)
    if t < 1e-12: return np.eye(3)
    k = w / t; K = np.array([[0, -k[2], k[1]], [k[2], 0, -k[0]], [-k[1], k[0], 0]])
    return np.eye(3) + np.sin(t) * K + (1 - np.cos(t)) * K @ K


def pts_ours(F, l):
    seen = {}
    for mi, ti in F.piece.get(l, []):
        md = F.c.mesh_data[mi]
        for i in md['tris'][ti]:
            if (mi, i) not in seen: seen[(mi, i)] = F.fit_world(md['verts'][i])
    return np.array(list(seen.values()))


def pts_n64(F, l):
    wt = F.geo[l][0]; return np.concatenate([np.asarray(t) for t in wt]) if len(wt) else np.zeros((0, 3))


def chamfer(A, B, trim=0.85):
    d = np.sqrt(((A[:, None, :] - B[None, :, :]) ** 2).sum(-1))
    a = np.sort(d.min(1)); b = np.sort(d.min(0))
    return (a[:int(len(a) * trim)].mean() + b[:int(len(b) * trim)].mean()) / 2


def refine(F, l, span=np.radians(30), step=np.radians(2), rounds=3):
    """-> (rotation matrix about the joint of limb l, chamfer before, after)"""
    A = pts_ours(F, l); B = pts_n64(F, l)
    if len(A) < 20 or len(B) < 20: return np.eye(3), None, None
    rng = np.random.default_rng(1)
    if len(A) > 500: A = A[rng.choice(len(A), 500, replace=False)]
    if len(B) > 500: B = B[rng.choice(len(B), 500, replace=False)]
    J = F.M[l][:3, 3]; a0 = A - J; b0 = B - J
    cost = lambda w: chamfer(a0 @ rotvec(w).T, b0)
    w = np.zeros(3); best = cost(w); base = best; s = step
    for _ in range(rounds):
        improved = True
        while improved:
            improved = False
            for ax in range(3):
                for sg in (1, -1):
                    w2 = w.copy(); w2[ax] += sg * s
                    if np.linalg.norm(w2) > span: continue
                    c = cost(w2)
                    if c < best - 1e-9: best, w, improved = c, w2, True
        s /= 2
    return rotvec(w), base, best, np.degrees(np.linalg.norm(w))
