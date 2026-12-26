"""Fit a 3DS character onto an N64 skeleton: global registration, nearest-limb assignment, per-limb refit"""
import copy
import numpy as np
import skel, charmatch as CM


class cKDTree:
    """nearest-neighbour search by chunked brute force (no scipy here)"""
    def __init__(self, P): self.P = np.asarray(P, float)
    def query(self, Q):
        Q = np.asarray(Q, float); d = np.empty(len(Q)); j = np.empty(len(Q), int)
        for a in range(0, len(Q), 400):
            D = ((Q[a:a + 400, None, :] - self.P[None]) ** 2).sum(2)
            j[a:a + 400] = D.argmin(1); d[a:a + 400] = np.sqrt(D[np.arange(len(D)), j[a:a + 400]])
        return d, j


def umeyama(A, B, scale=True):
    """similarity (s, R, t) with s*R@a + t ~ b"""
    ma, mb = A.mean(0), B.mean(0)
    X, Y = A - ma, B - mb
    U, D, Vt = np.linalg.svd(Y.T @ X / len(A))
    S = np.eye(3)
    if np.linalg.det(U) * np.linalg.det(Vt) < 0: S[2, 2] = -1
    R = U @ S @ Vt
    v = (X ** 2).sum() / len(A); s = (D * np.diag(S)).sum() / v if scale and v > 1e-9 else 1.0      # all points in one place have no size
    return s, R, mb - s * R @ ma


def yaw(a):
    c, s = np.cos(a), np.sin(a)
    return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def register(P6, P3, iters=20, yaws=range(4), upright=False):
    """3DS points -> N64 rest-pose space. returns (s, R, t, chamfer)"""
    tree6 = cKDTree(P6)
    best = None
    for k in yaws:
        R0 = yaw(k * np.pi / 2)
        Q = P3 @ R0.T
        s0 = np.ptp(P6, 0).max() / np.ptp(Q, 0).max()
        Q = Q * s0
        t0 = (P6.max(0) + P6.min(0)) / 2 - (Q.max(0) + Q.min(0)) / 2
        cur = Q + t0
        tot_s, tot_R, tot_t = s0, R0, t0
        for _ in range(iters):
            d, j = cKDTree(cur).query(P6)
            keep = d < np.percentile(d, 85)
            if upright:                                   # size and place only, the turn stays as started
                A, B = cur[j[keep]], P6[keep]; ma, mb = A.mean(0), B.mean(0)
                s, Rr = ((B - mb) * (A - ma)).sum() / ((A - ma) ** 2).sum(), np.eye(3); tt = mb - s * ma
            else:
                s, Rr, tt = umeyama(cur[j[keep]], P6[keep])
            cur = (s * (Rr @ cur.T)).T + tt
            tot_s, tot_R, tot_t = s * tot_s, Rr @ tot_R, s * (Rr @ tot_t) + tt
        ch = 0.5 * (cKDTree(cur).query(P6)[0].mean() + tree6.query(cur)[0].mean()) / np.ptp(P6, 0).max()
        if best is None or ch < best[3]: best = (tot_s, tot_R, tot_t, ch)
    return best


def kabsch(A, B):
    _, R, t = umeyama(A, B, scale=False)
    return R, t


class Fit:
    """per-limb pieces of one 3DS model on one N64 skeleton"""

    def __init__(self, pack, S, c):
        self.S, self.c = S, c
        self.W = skel.rest_pose(S)
        self.geo = skel.limb_geometry(pack, S, self.W)
        self.limbs = sorted(self.geo)
        tris6 = np.concatenate([self.geo[i][0] for i in self.limbs])
        self.P6 = CM.sample(tris6, 1500)
        self.P3 = CM.sample(CM.m3_tris(c), 1500, 1)
        self.s, self.R, self.t, self.chamfer = register(self.P6, self.P3)
        pts, lab = [], []
        for i in self.limbs:
            p = CM.sample(self.geo[i][0], 300, i)
            pts.append(p); lab.append(np.full(len(p), i))
        self.lpts, self.llab = np.concatenate(pts), np.concatenate(lab)
        self.tree = cKDTree(self.lpts)
        self.assign()

    def world(self, p):
        return (self.s * (self.R @ np.asarray(p, float).T)).T + self.t

    def assign(self):
        self.piece = {}
        for mi, md in enumerate(self.c.mesh_data):
            if not md['tris']: continue
            V = self.world([v['pos'] for v in md['verts']])
            cen = V[np.array(md['tris'])].mean(1)
            lab = self.llab[self.tree.query(cen)[1]]
            for ti, l in enumerate(lab):
                self.piece.setdefault(int(l), []).append((mi, ti))
        self.xf = {}
        for l, items in self.piece.items():
            A = np.concatenate([self.world([self.c.mesh_data[mi]['verts'][v]['pos'] for v in self.c.mesh_data[mi]['tris'][ti]]) for mi, ti in items])
            B = self.geo[l][0].reshape(-1, 3)
            if len(A) > 1500: A = A[np.random.RandomState(0).choice(len(A), 1500, replace=False)]
            if len(B) > 1500: B = B[np.random.RandomState(1).choice(len(B), 1500, replace=False)]
            Rl, tl, cur, tb = np.eye(3), np.zeros(3), A.copy(), cKDTree(B)
            for _ in range(10):
                j = tb.query(cur)[1]
                R2, t2 = kabsch(cur, B[j])
                cur = (R2 @ cur.T).T + t2
                Rl, tl = R2 @ Rl, R2 @ tl + t2
            ang = np.degrees(np.arccos(np.clip((np.trace(Rl) - 1) / 2, -1, 1)))
            if ang > 40: Rl, tl = np.eye(3), B.mean(0) - A.mean(0)
            self.xf[l] = (Rl, tl, ang)

    def limb_error(self, l):
        Rl, tl, _ = self.xf[l]
        A = np.concatenate([self.world([self.c.mesh_data[mi]['verts'][v]['pos'] for v in self.c.mesh_data[mi]['tris'][ti]]) for mi, ti in self.piece[l]])
        A = (Rl @ A.T).T + tl
        B = self.geo[l][0].reshape(-1, 3)
        if len(A) > 1200: A = A[np.random.RandomState(0).choice(len(A), 1200, replace=False)]
        if len(B) > 1200: B = B[np.random.RandomState(1).choice(len(B), 1200, replace=False)]
        size = max(np.ptp(self.geo[l][0].reshape(-1, 3), 0).max(), 1.0)
        return 0.5 * (cKDTree(B).query(A)[0].mean() + cKDTree(A).query(B)[0].mean()) / size

    def limb_cmb(self, l):
        """cmb-like object holding the piece of limb l in the limb's local frame"""
        Rl, tl, _ = self.xf[l]
        out = copy.copy(self.c)
        out.mesh_data = []
        by = {}
        for mi, ti in self.piece[l]: by.setdefault(mi, []).append(ti)
        Mw = self.s * self.R
        for mi, tis in sorted(by.items()):
            md = self.c.mesh_data[mi]
            vmap, verts, tris = {}, [], []
            for ti in tis:
                t = []
                for v in md['tris'][ti]:
                    if v not in vmap:
                        o = md['verts'][v]
                        p = Rl @ (Mw @ np.asarray(o['pos'], float) + self.t) + tl - self.W[l]
                        n = Rl @ (self.R @ np.asarray(o['nrm'], float))
                        vmap[v] = len(verts); verts.append(dict(o, pos=p, nrm=n))
                    t.append(vmap[v])
                tris.append(t)
            out.mesh_data.append(dict(md, verts=verts, tris=tris))
        return out
