"""3DS player clips -> N64 pose tables (22 places/turns per frame) for one form of Link, resampled to the N64 frame count"""
import os, sys, pickle
os.environ['OMP_NUM_THREADS'] = '1'
import numpy as np, flexskin as FX, linkrig as LR, formrig as FR, plcmp, plpose, csab5, skel, native_match as NM, native_view as NV
SIZE = {'human': 11 / 17, 'fd': 1.0, 'goron': 0.74, 'zora': 1.0, 'deku': 0.3, 'kafei': 11 / 17}      # unk_08 of the game's size table; the Fierce Deity is drawn unscaled
DIRS = {'human': ('child', 'boy'), 'fd': ('boy', 'child'), 'goron': ('goron', 'boy', 'child'), 'zora': ('zora', 'boy', 'child'), 'deku': ('nuts', 'boy', 'child'), 'kafei': ('kafai', 'child', 'boy')}
MAP = plcmp.MAP
s16 = lambda v: np.asarray(v).astype(np.uint16).astype(np.int16).astype(float)
unit = NM.unit


def orth(R):
    u, _, vt = np.linalg.svd(R); d = np.sign(np.linalg.det(u @ vt)); u = u.copy(); u[..., :, 2] *= d[..., None]; return u @ vt


def euler(R, near):
    """(F,3,3) = Z@Y@X -> (F,3) s16 angles, on the branch nearest to the N64 ones"""
    y = np.arcsin(np.clip(-R[:, 2, 0], -1, 1)); x = np.arctan2(R[:, 2, 1], R[:, 2, 2]); z = np.arctan2(R[:, 1, 0], R[:, 0, 0])
    lock = np.abs(R[:, 2, 0]) > .9999995                                   # x and z turn about the same line: keep the N64 x
    if lock.any():
        x[lock] = near[lock, 0]; s = -np.sign(R[lock, 2, 0]); z[lock] = np.arctan2(-R[lock, 0, 1], R[lock, 1, 1]) + s * near[lock, 0]
    a = np.stack([x, y, z], 1); b = np.stack([x + np.pi, np.pi - y, z + np.pi], 1)
    w = lambda q: np.abs((q - near + np.pi) % (2 * np.pi) - np.pi).sum(1)
    e = np.where((w(a) <= w(b))[:, None], a, b)
    return np.round(e * 32768 / np.pi).astype(int) & 0xFFFF


class Conv:
    def __init__(self, form, ctx=None):
        self.d, self.A, self.pack, S0, _, self.n64names = ctx or plcmp.load(); self.form = form
        if form == 'human': self.F = plpose.rig(self.pack, S0, self.d)
        elif form == 'kafei':
            FR.FORMS['kafei'] = dict(name='Kafei', obj='object_test3', skel='gKafeiSkel', arch='zelda2_kerfay', file='model/kafai.cmb', body=[3, 4, 6, 7], wait='link_normal_wait_free')
            self.F = FR.build(self.pack, self.d, 'kafei', pickle.load(open('../out/kafei_pose.pkl', 'rb')) if os.path.exists('../out/kafei_pose.pkl') else None)[0]
            pickle.dump(self.F.pose_name, open('../out/kafei_pose.pkl', 'wb')); self.F.refine_head()
        else: self.F = FR.build(self.pack, self.d, form, pickle.load(open('../out/form_rig_poses.pkl', 'rb'))[form])[0]
        F = self.F; F.inv = {b: l for l, b in F.map.items()}; self.S = F.S; self.par = FX.n64_parent(F.S); self.c = F.c; self.B = plpose.affine(F); self.size = SIZE[form]
        self.rest = np.array(self.c.world); self.inv = np.linalg.inv(self.rest)
        self.pos = {l: np.asarray(L['pos'], float) for l, L in enumerate(self.S['limbs']) if L}
        W0 = np.eye(4); W0[:3, :3] = F.s * F.R; W0[:3, 3] = F.t; R20, _ = F._xf(20)
        self.chest = unit(F.R.T @ R20.T)                                 # torso fit: limb turn = K @ chest @ bind turn
        self.verts()

    def verts(self):
        P, L, W, Bn = [], [], [], []
        for md in self.c.mesh_data:
            for v in md['verts'][::3]:
                w = np.zeros(len(self.c.bones)); t = sum(x for _, x in v['w'])
                for b, x in v['w']: w[b] += x / t
                P.append(np.append(v['pos'], 1.)); W.append(w)
        self.P, self.W = np.array(P), np.array(W)
        self.lim = [plpose.REMAP.get(l, l) for l in (self.F.limb_of(b) for b in range(len(self.c.bones)))]
        hat = [i for i in range(len(P)) if self.W[i, 12:14].sum() > .6]; self.hat = np.array(hat[::2], int)

    def skin(self, K): return np.einsum('fbij,vb,vj->fvi', K[..., :3, :], self.W, self.P)

    def low(self, K):
        """lowest point without the hat"""
        return self.skin(K)[:, self.W[:, 12:14].sum(1) < .3, 1].min(1)

    def k3(self, clip):
        """rest pose -> posed, per bone, in the size the game draws this form"""
        T, R, s = csab5.locals_(self.c.bones, clip); T = T.copy(); T[:, 1] *= self.size; n, b = T.shape[:2]
        T[:, 2:] = [bn['pos'] for bn in self.c.bones[2:]]                 # a few clips carry the bone lengths of an adult
        M = np.zeros((n, b, 4, 4)); M[..., 3, 3] = 1; M[..., :3, :3] = R * s[..., None, :]; M[..., :3, 3] = T
        for i, bn in enumerate(self.c.bones):
            if bn['parent'] >= 0: M[:, i] = M[:, bn['parent']] @ M[:, i]
        return M @ self.inv

    def limbs(self, V):
        """(F,66) table -> (F,22 limbs) world matrices as drawn"""
        n = len(V); M = np.zeros((n, 21, 4, 4)); M[..., 3, 3] = 1; e = V[:, 3:].reshape(n, -1, 3) * np.pi / 32768
        for l in sorted(self.par, key=self.depth):
            m = np.zeros((n, 4, 4)); m[:, 3, 3] = 1; m[:, :3, :3] = csab5.rot(e[:, l]); m[:, :3, 3] = V[:, :3] * self.size if l == 0 else self.pos[l]
            M[:, l] = m if l == 0 else M[:, self.par[l]] @ m
        return M

    def depth(self, l): return 0 if self.par[l] is None else 1 + self.depth(self.par[l])

    def drawn(self, M):
        """limb matrices -> rest pose to posed, per 3DS bone, as the mod's skin moves"""
        out = np.zeros((len(M), len(self.c.bones), 4, 4)); out[:] = np.eye(4)
        for b, l in enumerate(self.lim):
            if l in self.B: out[:, b] = M[:, l] @ self.B[l]
        return out

    def table(self, name):
        a = skel.read_anim(self.pack, self.n64names[name]); return s16(a['vals']).reshape(66, a['frames']).T

    def convert(self, V, clip):
        """V: N64 table (n,66). -> (n,66) table of the 3DS clip"""
        n = len(V); K = self.k3(clip); m = len(K)
        if m != n:                                                        # same time span on fewer or more frames
            t = np.arange(n) * (m - 1) / max(n - 1, 1); i = np.minimum(t.astype(int), m - 1); j = np.minimum(i + 1, m - 1); w = (t - i)[:, None, None, None]
            K = K[i] * (1 - w) + K[j] * w
        F = self.F; Kr = orth(K[..., :3, :3]); N = V[:, 3:].reshape(n, -1, 3) * np.pi / 32768
        G = np.zeros((n, 21, 3, 3)); G[:] = np.eye(3); G[:, 0] = csab5.rot(N[:, 0])     # the root turn stays: the game reads it
        turn = {l: unit(self.B[l][:3, :3]).T for l in self.B}
        for l in self.B: G[:, l] = Kr[:, 2 if l == 1 else MAP[l]] @ turn[l] if l in MAP else np.eye(3)
        bind = lambda l: F.M[l][:3, :3]
        G[:, 2] = G[:, 1] @ (bind(1).T @ bind(2))
        # waist to shoulders and neck: the turn that best carries those joints, as the 3DS has its own bones for the shoulders
        o = self.rest[9][:3, 3]; J = [11, 15, 19]; r = np.array([self.rest[b][:3, 3] - o for b in J]); at = lambda b, p: np.einsum('fij,j->fi', K[:, b, :3], np.append(p, 1))
        q = np.stack([at(b, self.rest[b][:3, 3]) - at(9, o) for b in J], 1); Q = orth(np.einsum('fki,kj->fij', q, r))
        G[:, 9] = Q @ self.chest @ bind(9); G[:, 19] = Kr[:, 22] @ self.chest @ bind(19); G[:, 12] = Kr[:, 11] @ turn[10] @ (bind(10).T @ bind(12))
        if len(self.hat) > 5 and 11 in self.B:                              # one hat limb for two hat bones
            h = self.P[self.hat]; j0 = self.rest[12][:3, 3]; p = np.einsum('fbij,vb,vj->fvi', K[..., :3, :], self.W[self.hat], h) - at(12, j0)[:, None]
            G[:, 11] = orth(np.einsum('fvi,vj->fij', p, h[:, :3] - j0)) @ turn[11]
        out = np.zeros((n, 66), int); out[:, 3:6] = V[:, 3:6]
        for l in range(1, 21):
            if l in self.par: out[:, 3 + 3 * l:6 + 3 * l] = euler(np.einsum('fji,fjk->fik', G[:, self.par[l]], G[:, l]), N[:, l])
        out[:, 63:] = V[:, 63:]
        U = s16(out); U[:, :3] = 0
        # place: the pelvis where the 3DS has it, then the lowest point of the body on the same height
        hip = lambda k: np.einsum('fij,j->fi', k[:, 2, :3], np.append((self.rest[3] + self.rest[6])[:3, 3] / 2, 1))
        A = self.drawn(self.limbs(U)); p = hip(K) - hip(A); p[:, 1] = self.low(K) - self.low(A)
        U[:, :3] = np.round(p / self.size); return U, K


if __name__ == '__main__':
    form, path = sys.argv[1:3]; C = Conv(form); items = []
    for k in sys.argv[3:]:
        name = k; f = next(x for x in DIRS[form] if '%s/anim/%s.csab' % (x, name) in C.A); clip = csab5.load(C.A['%s/anim/%s.csab' % (f, name)])
        V = C.table(name); U, K = C.convert(V, clip); D = C.drawn(C.limbs(U)); D0 = C.drawn(C.limbs(V)); err = lambda X: np.linalg.norm(C.skin(X) - C.skin(K), axis=-1).mean()
        print('%-34s %-5s %3d->%3d  mean distance to the 3DS body: now %5.0f converted %4.0f, floor now %5.0f 3DS %5.0f' % (name, f, len(K), len(V), err(D0), err(D), C.skin(D0)[..., 1].min(1)[0], C.skin(K)[..., 1].min(1)[0]))
        t = np.unique(np.linspace(0, len(V) - 1, 7).astype(int)); pic = lambda X: [NV.posed(C.c, X[i] @ C.rest) for i in t]
        if path != '-': items += [(name + ' now', pic(D0)), (name + ' 3DS', pic(K)), (name + ' converted', pic(D))]
    if items: plpose.strip(items, path)
