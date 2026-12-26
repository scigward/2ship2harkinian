"""Human Link: 3DS link_child body pieces -> N64 gLinkHumanSkel limbs"""
import copy, sys, pickle
import numpy as np
import n64dl, skel, mm3d, cmb, charbone as CB

BODY = [0, 4, 5, 6, 8, 19, 22, 34, 35, 36, 38, 40, 41]      # meshes 9/10 (with hand 24) are a stiff alternate arm: mesh 8 holds the bending one
# the torso limb 20 shares its origin with the upper body limb 9, which sits on the 3DS bone 9 (waist top), not on the chest bone 10
ANCHOR = {20: 9}
KIDS = {20: [10, 13, 16]}
OBJ, SKEL = 'object_link_child', 'objects/object_link_child/gLinkHumanSkel'


def load(body=BODY):
    d = mm3d.Dump(); c = cmb.load(d.archive('zelda2_link_child_new')['child/model/link_child.cmb'])
    c.mesh_data = [c.mesh_data[i] for i in body]
    return c


MAP = {0: 0, 1: 1, 2: 2, 9: 9, 20: 10, 10: 11, 11: 12, 13: 15, 14: 16, 15: 17, 16: 19, 17: 20, 18: 21,
       3: 6, 4: 7, 5: 8, 6: 3, 7: 4, 8: 5}      # N64 limb -> 3DS bone, set by anatomy and checked against the registered joints


class LinkRig(CB.Rig):
    STRETCH = False       # Link keeps the fit that was tested in the game
    lbs = True

    def anchor(self, l):
        return ANCHOR.get(l, self.map[l])

    def first_mapped(self, k):
        inv = {bb: ll for ll, bb in self.map.items()}
        q = self.c.bones[k]['parent']
        while q >= 0 and q not in inv: q = self.c.bones[q]['parent']
        return q

    def _xf(self, l):
        """transform of limb l: rotation and scale fitted so the joints of the 3DS bone and its children land on the N64 joints"""
        if not hasattr(self, "_cache"): self._cache = {}
        if l in self._cache: return self._cache[l]
        b = self.anchor(l); inv = {bb: ll for ll, bb in self.map.items()}
        Mr = self.M[l][:3, :3]; R0 = Mr @ self.Rx[l] @ Mr.T @ self.Rf[l]
        S, D = [self.J[b]], [self.M[l][:3, 3]]
        for lk in KIDS.get(l) or [ll for k, ll in inv.items() if self.first_mapped(k) == b]:
            k = self.map[lk]
            if np.linalg.norm(self.J[k] - self.J[b]) > 1e-3: S.append(self.J[k]); D.append(self.M[lk][:3, 3])
        S, D = np.array(S), np.array(D); R, sc = R0, 1.0
        if len(S) == 2:
            a, d = R0 @ (S[1] - S[0]), D[1] - D[0]
            R = CB.rot_between(a, d) @ R0; sc = np.linalg.norm(d) / np.linalg.norm(S[1] - S[0])
        elif len(S) > 2:
            cs, cd = S.mean(0), D.mean(0); X, Y = S - cs, D - cd
            if np.linalg.matrix_rank(X, tol=1e-6 * max(1.0, np.abs(X).max())) >= 2 and np.linalg.matrix_rank(Y, tol=1e-6 * max(1.0, np.abs(Y).max())) >= 2:
                U, sig, Vt = np.linalg.svd(Y.T @ X); E = np.diag([1, 1, np.sign(np.linalg.det(U @ Vt))])
                R = U @ E @ Vt; sc = (sig * np.diag(E)).sum() / (X ** 2).sum()
        sc = float(np.clip(sc, 0.8, 1.25))
        if l in self.RFIX: R = self.RFIX[l] @ R
        self._cache[l] = (R, sc); return R, sc

    RFIX = {}

    def refine_head(self, l=10):
        """The 3DS hat bone does not point along the head's own up axis, so aligning bone to bone leaves the head rolled and turned.
        Align the ear line to the N64 one."""
        import linkrefine as LF
        self.RFIX = {}; self._cache = {}
        J = self.M[l][:3, 3]; lat = self.M[l][:3, 2]                      # limb local z is the ear axis of the N64 head
        A = LF.pts_ours(self, l) - J; B = LF.pts_n64(self, l) - J
        tip = lambda P: (P[(P @ lat).argmin()], P[(P @ lat).argmax()])
        (a0, a1), (b0, b1) = tip(A), tip(B)
        Q1 = CB.rot_between(a1 - a0, b1 - b0)
        Q = Q1                                                       # the pitch stays as registered (a shape search tipped the head forward)
        self.RFIX = {l: Q}; self._cache = {}
        return np.degrees(np.arccos(np.clip((np.trace(Q1) - 1) / 2, -1, 1)))

    def fit_world(self, v):
        if not hasattr(self, '_cache'): self._cache = {}
        q = self.world(v['pos']); acc = np.zeros(3); tot = 0.0
        for b, w in v['w']:
            l = self.limb_of(b)
            if l is None or l not in self.Rx: continue
            if l in (0, 2, 9): l = {0: 1, 2: 1, 9: 20}[l]
            R, sc = self._xf(l)
            acc += w * (sc * (R @ (q - self.J[self.anchor(l)])) + self.M[l][:3, 3]); tot += w
        return acc / tot if tot > 0 else self.M[0][:3, 3]

    def normal_local(self, l, n):
        return self.M[l][:3, :3].T @ (self._xf(l if l in self.map else 20)[0] @ (self.R @ np.asarray(n, float)))   # the sheath limb 19 sits on the torso

    def limb_cmb(self, l):
        """the pieces of limb l with positions and normals in the limb frame"""
        out = copy.copy(self.c); out.mesh_data = []
        by = {}
        for mi, ti in self.piece[l]: by.setdefault(mi, []).append(ti)
        for mi, tis in sorted(by.items()):
            md = self.c.mesh_data[mi]; vmap, verts, tris = {}, [], []
            for ti in tis:
                t = []
                for v in md['tris'][ti]:
                    if v not in vmap:
                        o = md['verts'][v]; vmap[v] = len(verts)
                        verts.append(dict(o, pos=self.local_pos(l, o), nrm=self.normal_local(l, o['nrm'])))
                    t.append(vmap[v])
                tris.append(t)
            out.mesh_data.append(dict(md, verts=verts, tris=tris))
        bm = self.ball_mesh(l) if l in self.BALLS else None
        if bm is not None: out.mesh_data.append(bm)
        return out

    # limbs whose origin is a joint: a ball of skin or cloth sits there, so the open ends of the two rigid pieces never show a hole when the joint turns
    BALLS = (3, 6, 4, 7, 5, 8, 13, 16, 14, 17, 15, 18)

    def ball(self, l):
        """-> (mesh index, reference vertex dict, radius) or None"""
        if hasattr(self, '_ball') and l in self._ball: return self._ball[l]
        if not hasattr(self, '_ball'): self._ball = {}
        par = self.parent_map()[l]; kids = [k for k, p in self.parent_map().items() if p == l and k in self.piece and k != 19]
        J = self.M[l][:3, 3]
        end = self.M[kids[0]][:3, 3] if kids else J + (J - self.M[par][:3, 3])
        a = end - J; L = np.linalg.norm(a); a = a / L
        pts = []
        for ll in (l, par):
            for mi, ti in self.piece.get(ll, []):
                md = self.c.mesh_data[mi]
                for x in md['tris'][ti]:
                    v = md['verts'][x]; p = self.fit_world(v); t = (p - J) @ a
                    if abs(t) < 0.2 * L: pts.append((np.linalg.norm(p - J - t * a), mi, v, np.linalg.norm(p - J)))
        if len(pts) < 8: self._ball[l] = None; return None
        r = 0.85 * float(np.percentile([x[0] for x in pts], 25))
        near = sorted(pts, key=lambda x: x[3])[:12]                      # the vertices closest to the joint carry the right material
        mi = max({x[1] for x in near}, key=lambda m: sum(1 for x in near if x[1] == m))
        ref = [x[2] for x in near if x[1] == mi]
        tex = self.c.textures[self.c.materials[self.c.mesh_data[mi]['mat']]['maps'][0]['tex']]['rgba']; h, w = tex.shape[:2]
        col = lambda v: tex[int(np.clip(v['uv'][1] % 1 * h, 0, h - 1)), int(np.clip(v['uv'][0] % 1 * w, 0, w - 1)), :3].astype(float)
        cs = np.array([col(v) for v in ref]); med = np.median(cs, axis=0)
        ref = ref[int(np.argmin(np.linalg.norm(cs - med, axis=1)))]
        self._ball[l] = (mi, ref, r); return self._ball[l]

    def ball_mesh(self, l):
        b = self.ball(l)
        if b is None or self.ball_off: return None
        mi, ref, r = b
        t = (1 + 5 ** 0.5) / 2; V = np.array([[-1, t, 0], [1, t, 0], [-1, -t, 0], [1, -t, 0], [0, -1, t], [0, 1, t], [0, -1, -t], [0, 1, -t], [t, 0, -1], [t, 0, 1], [-t, 0, -1], [-t, 0, 1]], float)
        F = [[0, 11, 5], [0, 5, 1], [0, 1, 7], [0, 7, 10], [0, 10, 11], [1, 5, 9], [5, 11, 4], [11, 10, 2], [10, 7, 6], [7, 1, 8], [3, 9, 4], [3, 4, 2], [3, 2, 6], [3, 6, 8], [3, 8, 9], [4, 9, 5], [2, 4, 11], [6, 2, 10], [8, 6, 7], [9, 8, 1]]
        for _ in range(2):                                               # two subdivisions: 320 triangles
            V = [list(v / np.linalg.norm(v)) for v in V]; cache = {}; nf = []
            def mid(i, j):
                k = (min(i, j), max(i, j))
                if k not in cache:
                    m = (np.array(V[i]) + np.array(V[j])) / 2; V.append(list(m / np.linalg.norm(m))); cache[k] = len(V) - 1
                return cache[k]
            for a, b_, c_ in F:
                ab, bc, ca = mid(a, b_), mid(b_, c_), mid(c_, a); nf += [[a, ab, ca], [b_, bc, ab], [c_, ca, bc], [ab, bc, ca]]
            F = nf; V = np.array(V)
        V = np.array([v / np.linalg.norm(v) for v in V])
        verts = [dict(ref, pos=r * v, nrm=v, w=[(0, 1.0)]) for v in V]
        return dict(self.c.mesh_data[mi], verts=verts, tris=[list(f) for f in F])

    ball_off = False

    def mesh_local(self, full, mi, l):
        """a whole mesh of the full 3DS model placed in the frame of limb l: -> a cmb holding just that mesh"""
        md = full.mesh_data[mi]; out = copy.copy(full)
        verts = [dict(o, pos=self.local_pos(l, o), nrm=self.normal_local(l, o['nrm'])) for o in md['verts']]
        out.mesh_data = [dict(md, verts=verts)]
        return out

    def parent_map(self):
        par = {0: None}
        for i, L in enumerate(self.S['limbs']):
            if not L: continue
            c = L['child']
            while c < len(self.S['limbs']) and c != 255:
                par[c] = i; c = self.S['limbs'][c]['sibling']
        return par

    def joint(self, a, b):
        """the limb whose origin is the joint where limbs a and b meet"""
        par = self.parent_map()
        def up(l):
            r = [l]
            while par.get(r[-1]) is not None: r.append(par[r[-1]])
            return r
        A, B = up(a), up(b)
        if a in B: return B[B.index(a) - 1]
        if b in A: return A[A.index(b) - 1]
        return min((x for x in A if x in B), key=A.index)

    def overlap(self, thr=0.5, maxd=380.0):
        """a rigid piece opens a gap when its joint bends: also give each limb the triangles that its 3DS bones pull on, so the gap stays covered.
        Only triangles close to the joint are copied, a far copy would hang in the air as a second piece of body when the joint turns."""
        own = {l: set(t) for l, t in self.piece.items()}
        for l0, tris in list(self.piece.items()):
            for mi, ti in tris:
                md = self.c.mesh_data[mi]; best = {}
                for x in md['tris'][ti]:
                    for b, w in md['verts'][x]['w']:
                        lb = self.limb_of(b)
                        lb = 1 if lb in (0, 2) else lb
                        if lb is not None and lb != 9: best[lb] = max(best.get(lb, 0), w)
                for lb, w in best.items():
                    if lb == l0 or w < thr or lb not in self.geo or (mi, ti) in own.setdefault(lb, set()): continue
                    J = self.M[self.joint(l0, lb)][:3, 3]
                    if max(np.linalg.norm(self.fit_world(md['verts'][x]) - J) for x in md['tris'][ti]) > maxd: continue
                    self.piece.setdefault(lb, []).append((mi, ti)); own[lb].add((mi, ti))

    def solve(self):
        self.map = dict(MAP); self.cost = 0.0; self.inv = {b: l for l, b in self.map.items()}

    def pieces(self):
        super().pieces()
        for l in (0, 2, 9):                      # limbs without a display list: their pieces move with the waist
            if l in self.piece: self.piece.setdefault(1, []).extend(self.piece.pop(l))


def smooth_face(c, ring=BODY.index(35), face=BODY.index(34), keep_x=420):
    """the eye and mouth ring layer (mesh 35) is drawn under the animated eyes on the 3DS. Without them it shows grey texture spots,
    so its vertices take the texture coordinates and normals of the nearest face vertex. The ears (far from the middle) stay."""
    fv = c.mesh_data[face]['verts']; P = np.array([v['pos'] for v in fv]); mid = np.median(P[:, 0])
    for v in c.mesh_data[ring]['verts']:
        if abs(v['pos'][0] - mid) < keep_x:
            n = fv[int(np.argmin(np.linalg.norm(P - np.asarray(v['pos']), axis=1)))]
            v['uv'] = n['uv']; v['nrm'] = n['nrm']


def player_cands(pack):
    out = []
    for n in pack.names:
        if n.startswith('objects/gameplay_keep/gPlayerAnim_'):
            A = skel.read_anim(pack, n)
            if A is not None: out.append((n, A))
    return out


if __name__ == '__main__':
    pack = n64dl.Pack('../testbed/mm.o2r'); S = skel.read_skeleton(pack, SKEL); c = load()
    cands = player_cands(pack)
    rig = LinkRig(pack, S, c, OBJ, cands=cands)
    print('pose', rig.pose_name, 'reg chamfer %.3f' % rig.chamfer, 'matched', len(rig.map), 'of', len(S['limbs']))
    print('map limb->bone', dict(sorted(rig.map.items())))
    pickle.dump(dict(pose=rig.pose_name, map=rig.map), open('../out/link_rig.pkl', 'wb'))
