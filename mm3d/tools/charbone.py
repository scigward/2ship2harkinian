import os
"""Map 3DS bones onto N64 limbs by tree matching, then carry each bone's geometry into its limb's frame"""
import copy, itertools
import numpy as np
import skel, n64dl, charmatch as CM
from charbuild import register, cKDTree, kabsch, umeyama


def n64_children(S):
    n = len(S['limbs']); ch = {i: [] for i in range(n)}
    def walk(i):
        c = S['limbs'][i]['child'] if S['limbs'][i] else 0xFF
        while c != 0xFF and c < n and S['limbs'][c]:
            ch[i].append(c); walk(c); c = S['limbs'][c]['sibling']
    walk(0)
    return ch


def rot_between(a, b):
    a = a / (np.linalg.norm(a) + 1e-12); b = b / (np.linalg.norm(b) + 1e-12)
    v = np.cross(a, b); c = float(a @ b)
    if np.linalg.norm(v) < 1e-9:
        if c > 0: return np.eye(3)
        k = np.eye(3)[np.abs(a).argmin()]; v = np.cross(a, k); v /= np.linalg.norm(v)
        return 2 * np.outer(v, v) - np.eye(3)
    K = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + K + K @ K / (1 + c)


def pick_pose(pack, S, obj, P3, cands=None):
    """animation frame whose posed N64 body looks most like the 3DS model (bbox-aligned chamfer, 4 yaws)"""
    from charbuild import yaw
    cands = skel.anims_for(pack, obj, len(S['limbs']), S.get('path')) if cands is None else cands
    best = None
    for name, A in cands:
        for fr in sorted({0, A['frames'] // 2}):
            if fr >= A['frames']: continue
            M = skel.pose(S, A, fr)
            if any(m is None for m, l in zip(M, S['limbs']) if l is not None): continue
            g = skel.limb_geometry(pack, S, M)
            if not g: continue
            P6 = CM.sample(np.concatenate([v[0] for v in g.values()]), 300)
            for k in range(4):
                Q = P3 @ yaw(k * np.pi / 2).T
                Q = Q * (np.ptp(P6, 0).max() / np.ptp(Q, 0).max()); Q = Q - (Q.max(0) + Q.min(0)) / 2 + (P6.max(0) + P6.min(0)) / 2
                ch = CM.M.chamfer(P6, Q)
                if best is None or ch < best[0]: best = (ch, name, fr)
    return best


def fix_weights(c):
    """a few 3DS vertices carry no weight at all: give them the weights of a weighted vertex of one of their triangles"""
    for md in c.mesh_data:
        V = md['verts']
        for t in md['tris']:
            ok = [x for x in t if V[x]['w']]
            if ok:
                for x in t:
                    if not V[x]['w']: V[x]['w'] = list(V[ok[0]]['w'])


class Rig:
    STRETCH = True
    def __init__(self, pack, S, c, obj, anim=None, cands=None, yaws=None, skip=(), add_geo=None, pair=True, ignore=()):
        """skip: meshes left out of the fit (variants the game does not draw by default); add_geo: {limb: [N64 list]}
        that the game draws on that limb by default, fitted together with the limb's own list"""
        self.S, self.c, self.skip, self.pair, self.pack, self.obj = S, c, set(skip), pair, pack, obj
        fix_weights(c)
        cf = copy.copy(c); cf.mesh_data = [dict(md, tris=[]) if i in self.skip else md for i, md in enumerate(c.mesh_data)]
        P3 = CM.sample(CM.m3_tris(cf), 300, 1)
        pk = pick_pose(pack, S, obj, P3, cands) if anim is None else anim
        self.pose_name = pk
        A = skel.read_anim(pack, pk[1])
        self.M = skel.pose(S, A, pk[2])
        self.W = np.array([m[:3, 3] if m is not None else np.zeros(3) for m in self.M])
        self.geo = skel.limb_geometry(pack, S, self.M)
        for l, paths in (add_geo or {}).items():
            if self.M[l] is None: continue
            T = np.concatenate([n64dl.geometry(pack, p)['tris'] for p in paths])
            W = T @ self.M[l][:3, :3].T + self.M[l][:3, 3]
            self.geo[l] = (np.concatenate([self.geo[l][0], W]), np.concatenate([self.geo[l][1], T])) if l in self.geo else (W, T)
        self.nch = {l: [k for k in ks if k not in ignore] for l, ks in n64_children(S).items()}      # ignore: limbs the N64 list keeps
        tris6 = np.concatenate([self.geo[i][0] for i in sorted(self.geo)])
        self.P6 = CM.sample(tris6, 1500)
        self.H = float(np.ptp(self.P6, 0).max())
        self.s, self.R, self.t, self.chamfer = register(self.P6, CM.sample(CM.m3_tris(cf), 1500, 1), yaws=yaws or range(4), upright=yaws is not None)
        nb = len(c.bones)
        self.J = self.world(np.array([c.world[b][:3, 3] for b in range(nb)]))
        self.bch = {b: [] for b in range(nb)}
        self.root3 = [b for b in range(nb) if c.bones[b]['parent'] < 0]
        for b in range(nb):
            if c.bones[b]['parent'] >= 0: self.bch[c.bones[b]['parent']].append(b)
        self.size = {}
        self.map = {}
        self.side_pen = None
        self.solve()
        conv, mixed = self.sides()
        if mixed:                                        # a Left limb on a right-side bone next to correct ones: solve with sides
            self.side_pen = conv; self.size = {}; self.solve()
        self.joint_refit()
        self.fixed = yaws is not None
        if self.BIND: self.bind_pose()
        self.pieces()
        if yaws is None and not self.BIND: self.refine()
        else: self.Rx = {l: np.eye(3) for l in self.map}     # a set facing keeps the 3DS shape of each piece

    BIND = True
    ENDTWIST = True

    def joint_refit(self):
        """move the 3DS body by its matched joints and match again, while that brings the joints closer: the first place
        comes from the surfaces and can sit to one side (Kafei's T-pose arms pulled his legs onto the wrong N64 legs)"""
        def gap(): return np.mean([np.linalg.norm(self.J[b] - self.W[l]) for l, b in self.map.items()]) / self.H
        for _ in range(3):
            if len(self.map) < 4: return
            before = (gap(), self.s, self.R, self.t, dict(self.map), self.side_pen, dict(self.inv))
            ls = sorted(self.map); A = np.array([self.J[self.map[l]] for l in ls]); B = self.W[ls]
            s2, R2, t2 = 1.0, np.eye(3), np.median(B - A, 0)      # a move only: size and turn come from the surfaces
            self.s, self.R, self.t = s2 * self.s, R2 @ self.R, s2 * (R2 @ self.t) + t2
            nb = len(self.c.bones); self.J = self.world(np.array([self.c.world[b][:3, 3] for b in range(nb)]))
            self.side_pen = None; self.size = {}; self.solve()
            conv, mixed = self.sides()
            if mixed: self.side_pen = conv; self.size = {}; self.solve()
            if gap() >= before[0] - 0.002:
                _, self.s, self.R, self.t, self.map, self.side_pen, self.inv = before; self.size = {}
                self.J = self.world(np.array([self.c.world[b][:3, 3] for b in range(nb)]))
                return

    noswing = frozenset()

    def bind_pose(self):
        """turn each N64 limb so its bones point like the 3DS bones: the 3DS body is bound in its own shape, not bent into an N64 frame"""
        ch = n64_children(self.S); M = self.M; out = [None if m is None else m.copy() for m in M]; self.noswing = set()
        def go(l, Rp):
            R = M[l][:3, :3].copy() if Rp is None else Rp @ (M[self.par[l]][:3, :3].T @ M[l][:3, :3])
            kids = [k for k in ch[l] if k in self.map and l in self.map and M[k] is not None]
            A = [(R @ (M[l][:3, :3].T @ (M[k][:3, 3] - M[l][:3, 3])), self.J[self.map[k]] - self.J[self.map[l]]) for k in kids]
            if l in self.map and self.loose(l): A = []; self.noswing.add(l)
            A = [(a, b) for a, b in A if min(np.linalg.norm(a), np.linalg.norm(b)) > 0.04 * self.H]
            if len(A) == 1 and len(kids) == 1: R = rot_between(*A[0]) @ R
            if self.ENDTWIST and not kids and l in self.map and l in self.geo and l in pts and Rp is not None and self.map.get(self.par[l]) is not None:
                R = self.end_twist(l, R, out[l][:3, 3], self.geo[l][1].reshape(-1, 3), pts[l],
                                   out[l][:3, 3] - out[self.par[l]][:3, 3])
            # a hub (torso, hip root) keeps its N64 turn: its joint sits elsewhere on each model (the Goron leg root is under the hips
            # on the N64, at them on the 3DS), so the directions to its children say nothing about its own turn
            out[l][:3, :3] = R
            for k in ch[l]:
                if M[k] is None: continue
                out[k][:3, 3] = out[l][:3, 3] + R @ (M[l][:3, :3].T @ (M[k][:3, 3] - M[l][:3, 3]))
                go(k, R)
        self.par = {k: l for l, ks in ch.items() for k in ks}
        inv = {b: l for l, b in self.map.items()}
        def limb_of(b):
            while b >= 0:
                if b in inv: return inv[b]
                b = self.c.bones[b]['parent']
        pts = {}
        for mi, md in enumerate(self.c.mesh_data):
            if mi in self.skip: continue
            for v in md['verts']:
                if v['w'] and (l := limb_of(max(v['w'], key=lambda x: x[1])[0])) is not None: pts.setdefault(l, []).append(v['pos'])
        pts = {l: self.world(np.array(P, float)) for l, P in pts.items() if len(P) >= 8}
        go(0, None)
        self.M = out; self.W = np.array([m[:3, 3] if m is not None else np.zeros(3) for m in out])

    def end_twist(self, l, R, t, local, P3, axis):
        """turn an end limb about its parent bone so its N64 mesh points like the 3DS piece (a Goron foot points out on the N64 and
        ahead on the 3DS); only when both point clearly off the bone, so a hand or a head along its bone keeps its turn"""
        if np.linalg.norm(axis) < 1e-6: return R
        u = axis / np.linalg.norm(axis)
        a, b = R @ local.mean(0), P3.mean(0) - t
        a, b = a - (a @ u) * u, b - (b @ u) * u
        size = max(np.ptp(P3, 0).max(), 1.0)
        ok = min(np.linalg.norm(a), np.linalg.norm(b)) >= 0.1 * size
        if os.environ.get('DBG'): print('end_twist', l, 'n64', np.round(a).astype(int), '3ds', np.round(b).astype(int), 'size', round(size), 'used' if ok else 'skipped')
        return rot_between(a, b) @ R if ok else R

    def world(self, p):
        return (self.s * (self.R @ np.asarray(p, float).T)).T + self.t

    def sz(self, l):
        if l not in self.size: self.size[l] = 1 + sum(self.sz(k) for k in self.nch[l])
        return self.size[l]

    def desc(self, b, depth=2):
        out, fr = [], [b]
        for d in range(depth):
            fr = [k for x in fr for k in self.bch[x]]
            out += [(k, d) for k in fr]
        return out

    def solve(self):
        memo = {}
        UN = lambda l: 0.5 * self.sz(l)
        dist = lambda l, b: np.linalg.norm(self.W[l] - self.J[b]) / self.H + (0.3 if self.side_pen and self.lside(l) and self.bside(b) and self.lside(l) * self.side_pen != self.bside(b) else 0) \
            + (0.3 if self.lside(l) and not self.cside(b) else 0)      # a skirt or both-boots bone on the center line is no left or right limb

        def f(l, b):
            if (l, b) in memo: return memo[(l, b)]
            cost, mp = assign(self.nch[l], b, l)
            memo[(l, b)] = res = (dist(l, b) + cost, {**mp, l: b})
            return res

        def assign(kids, b, l):
            """best bones under b for these child limbs: each takes a bone, takes none, or passes its bone choice on to its own
            children (an in-between limb such as the N64 hip root, which the 3DS skeleton does not have)"""
            if ('a', tuple(kids), b) in memo: return memo[('a', tuple(kids), b)]
            cands = []
            for lc in kids:
                opts = []
                same = [(b, 0)] if self.pair and np.linalg.norm(self.W[lc] - self.W[l]) < 0.02 * self.H else []      # joint limb + drawn limb at one spot share a bone
                for bc, d in same + self.desc(b):
                    if dist(lc, bc) > 0.35: continue
                    cost, mp = f(lc, bc)
                    opts.append((cost + 0.04 * d, frozenset([bc]), mp))
                if self.nch[lc]:
                    cost, mp = assign(self.nch[lc], b, lc)
                    if mp: opts.append((cost + 0.5, frozenset(v for k, v in mp.items() if k in self.nch[lc]), mp))
                opts.sort(key=lambda x: x[0])
                cands.append(opts[:4])
            best = (sum(UN(k) for k in kids), {})
            def rec(i, used, cost, mp):
                nonlocal best
                if i == len(kids):
                    if cost < best[0]: best = (cost, dict(mp))
                    return
                lc = kids[i]
                rec(i + 1, used, cost + UN(lc), mp)
                for c0, top, sub in cands[i]:
                    if any(bc in used or any(bc in self.sub(u) for u in used) or any(u in self.sub(bc) for u in used) for bc in top): continue
                    m2 = dict(mp); m2.update(sub)
                    rec(i + 1, used | top, cost + c0, m2)
            rec(0, frozenset(), 0.0, {})
            memo[('a', tuple(kids), b)] = best
            return best

        self.sub_cache = {}
        top = None
        for b0 in self.bch:
            if len(self.desc(b0, 6)) + 1 < 0.4 * len(self.bch) and b0 not in self.root3: continue
            cost, mp = f(0, b0)
            cost += 0.08 * self.depth(b0)
            if top is None or cost < top[0]: top = (cost, mp)
        self.cost, self.map = top
        self.cover = len(self.map) / max(len(self.geo), 1)
        par = {k: l for l, ks in self.nch.items() for k in ks}
        ld = lambda l: 0 if l not in par else 1 + ld(par[l])
        self.inv = {b: l for l, b in sorted(self.map.items(), key=lambda x: ld(x[0]))}      # a shared bone goes to the deeper limb

    def lside(self, l):
        n = (self.S['limbs'][l].get('dl') or '').split('/')[-1] if self.S['limbs'][l] else ''
        return 1 if 'Left' in n else -1 if 'Right' in n else 0

    def bside(self, b):
        x = self.c.world[b][0, 3]; ext = max(np.ptp([w[0][3] for w in self.c.world]), 1e-6)
        return 0 if abs(x) < 0.02 * ext else (1 if x > 0 else -1)      # 3DS models face +z: the model's left is +x

    def turn_range(self):
        """per limb: mean 2 sin(a/2) of its turn against its parent away from the bind pose, over the skeleton's own animations
        (the gap a piece placed off its N64 joint opens, per unit of offset)"""
        an = skel.anims_for(self.pack, self.obj, len(self.S['limbs']), self.S['path'])
        frames = [(A, f) for _, A in an for f in np.linspace(0, A['frames'] - 1, min(8, A['frames'])).astype(int)][:80]
        if not frames: return {}
        par = {k: l for l, ks in n64_children(self.S).items() for k in ks}
        acc = {}
        for A, f in frames:
            M = skel.pose(self.S, A, f)
            for k, l in par.items():
                if M[k] is None or M[l] is None or self.M[k] is None or self.M[l] is None: continue
                Rd = (self.M[l][:3, :3].T @ self.M[k][:3, :3]).T @ (M[l][:3, :3].T @ M[k][:3, :3])
                a = np.arccos(np.clip((np.trace(Rd) - 1) / 2, -1, 1)); acc.setdefault(k, []).append(2 * np.sin(a / 2))
        return {k: float(np.mean(v)) for k, v in acc.items()}

    def loose(self, l):
        """True when most 3DS geometry under l's bone sits in side chains no mapped bone continues (Zelda's skirt root:
        back panels, boots and sides ride on it, only the front panel goes on): turning l to that one panel would turn them all"""
        b0 = self.map[l]; mapped = set(self.map.values()) - {b0}
        n = {}
        for md in self.c.mesh_data:
            for v in md['verts']:
                for b, w in v['w']:
                    if w > 0.2: n[b] = n.get(b, 0) + 1
        def sub(b): return [b] + [q for k in self.bch[b] for q in sub(k)]
        free = used = 0
        for k in self.bch[b0]:
            s_ = sub(k); cnt = sum(n.get(q, 0) for q in s_)
            if mapped & set(s_): used += cnt
            else: free += cnt
        return free > used

    def cside(self, b):
        """side of a bone with its chain: a leg that starts on the center line still has its knee and foot to one side"""
        x = np.mean([self.c.world[q][0, 3] for q in [b] + [k for k, _ in self.desc(b, 3)]]); ext = max(np.ptp([w[0][3] for w in self.c.world]), 1e-6)
        return 0 if abs(x) < 0.02 * ext else (1 if x > 0 else -1)

    def sides(self):
        """-> (convention +1/-1 that most named limbs follow, True if some limbs break it)"""
        v = [self.lside(l) * self.bside(b) for l, b in self.map.items() if self.lside(l) and self.bside(b)]
        ok, bad = v.count(1), v.count(-1)
        return (1 if ok >= bad else -1), bool(ok and bad)

    def depth(self, b):
        d = 0
        while self.c.bones[b]['parent'] >= 0: b = self.c.bones[b]['parent']; d += 1
        return d

    def sub(self, b):
        if b not in self.sub_cache:
            s = {b}
            for k in self.bch[b]: s |= self.sub(k)
            self.sub_cache[b] = s
        return self.sub_cache[b]

    lbs = False

    def limb_of(self, b):
        inv = self.inv
        while b >= 0:
            if b in inv: return inv[b]
            b = self.c.bones[b]['parent']
        return None

    def fit_world(self, v):
        """vertex position in the fitting pose: the limb transforms blended with the 3DS skin weights"""
        q = self.world(v['pos']); acc = np.zeros(3); tot = 0.0
        for b, w in v['w']:
            l = self.limb_of(b)
            if l is None or l not in self.Rx: continue
            Mr = self.M[l][:3, :3]
            acc += w * (Mr @ (self.Rx[l] @ (Mr.T @ self.stretch(l, self.Rf[l] @ (q - self.J[self.map[l]])))) + self.P.get(l, self.M[l][:3, 3])); tot += w
        return acc / tot if tot > 0 else self.M[0][:3, 3]

    def local_pos(self, l, v):
        if not self.lbs: return self.to_limb(l, v['pos'])
        return self.M[l][:3, :3].T @ (self.fit_world(v) - self.M[l][:3, 3])

    def pieces(self):
        c = self.c; inv = self.inv
        def limb_of_bone(b):
            while b >= 0:
                if b in inv: return inv[b]
                b = c.bones[b]['parent']
            return None
        self.Rf = {}; self.St = {}; tgt = {}
        def rot(l, parent_R):
            Rr = parent_R
            kids = [k for k in self.nch[l] if k in self.map]
            if kids and l in self.map:
                k = max(kids, key=lambda k: self.sz(k))
                a = self.J[self.map[k]] - self.J[self.map[l]]; bdir = self.W[k] - self.W[l]
                if min(np.linalg.norm(a), np.linalg.norm(bdir)) > 0.04 * self.H and not self.fixed and l not in self.noswing:
                    if not self.BIND: Rr = rot_between(parent_R @ a, bdir) @ parent_R     # the bind pose already points the N64 bones like the 3DS ones
                    if self.STRETCH and len(kids) == 1:      # a chain piece reaches the N64 child joint; a torso is not stretched toward one arm
                        L3 = np.linalg.norm(a); self.St[l] = (bdir / np.linalg.norm(bdir), L3, float(np.clip(np.linalg.norm(bdir) / L3, 1 / 3, 3))); tgt[l] = k
            if l in self.map: self.Rf[l] = Rr
            for k in self.nch[l]: rot(k, Rr)
        rot(0, np.eye(3))
        turn = self.turn_range()
        self.P = {}       # a piece turns about its N64 joint; one that barely turns (a head) keeps its 3DS place, so the neck keeps its length
        def place(l, off):
            if l in self.map: self.P[l] = self.W[l] + off
            for k in self.nch[l]:
                if k not in self.map: place(k, np.zeros(3)); continue
                if tgt.get(l) == k: place(k, off)
                elif turn.get(k, 9) < 1.0:       # only along the bone: a sideways offset would swing the piece about a far pivot
                    u = self.W[k] - self.W[l]; n_ = np.linalg.norm(u)
                    place(k, (self.J[self.map[k]] - self.W[k]) @ (u / n_) * (u / n_) if n_ > 1e-6 else np.zeros(3))
                else: place(k, np.zeros(3))
        place(0, np.zeros(3))
        self.piece = {}
        for mi, md in enumerate(c.mesh_data):
            if not md['tris'] or mi in self.skip: continue
            vl = []
            for v in md['verts']:
                b = max(v['w'], key=lambda x: x[1])[0]
                vl.append(limb_of_bone(b))
            for ti, t in enumerate(md['tris']):
                ls = [vl[x] for x in t if vl[x] is not None]
                if not ls: continue
                l = max(set(ls), key=ls.count)
                self.piece.setdefault(l, []).append((mi, ti))

    def stretch(self, l, p):
        """p (joint-relative, turned onto the N64 bone) scaled along the bone between the joint and the child joint"""
        if l not in self.St: return p
        d, L3, k = self.St[l]
        return p + (k - 1) * np.clip(p @ d, 0, L3) * d

    def raw_local(self, l, p):
        return self.M[l][:3, :3].T @ (self.stretch(l, self.Rf[l] @ (self.world(p) - self.J[self.map[l]])) + self.P.get(l, self.M[l][:3, 3]) - self.M[l][:3, 3])

    def to_limb(self, l, p):
        if l not in self.map: return self.M[l][:3, :3].T @ (self.world(p) - self.M[l][:3, 3])      # no 3DS bone: the whole-model fit
        return self.Rx[l] @ self.raw_local(l, p)

    def refine(self):
        """extra rotation about the joint (limb-local) by ICP against the N64 limb mesh; kept only when the error drops"""
        self.Rx = {l: np.eye(3) for l in self.map}
        for l in self.map:
            if l not in self.piece or l not in self.geo: continue
            A = np.array([self.raw_local(l, self.c.mesh_data[mi]['verts'][v]['pos']) for mi, ti in self.piece[l] for v in self.c.mesh_data[mi]['tris'][ti]])
            B = self.geo[l][1].reshape(-1, 3)
            if len(A) > 1200: A = A[np.random.RandomState(0).choice(len(A), 1200, replace=False)]
            if len(B) > 1200: B = B[np.random.RandomState(1).choice(len(B), 1200, replace=False)]
            size = max(np.ptp(self.geo[l][1].reshape(-1, 3), 0).max(), 1.0)
            def err(P): return 0.5 * (cKDTree(B).query(P)[0].mean() + cKDTree(P).query(B)[0].mean()) / size
            e0 = err(A)
            def axes(P):
                _, V = np.linalg.eigh(np.cov((P - P.mean(0)).T)); return V[:, ::-1]
            Va, Vb = axes(A), axes(B)
            starts = [np.eye(3)]
            for s1 in (1, -1):
                for s2 in (1, -1):
                    D = np.diag([s1, s2, s1 * s2]); starts.append(Vb @ D @ Va.T)
            best = (e0, np.eye(3))
            for R0 in starts:
                if np.linalg.det(R0) < 0: continue
                R, cur, tb = R0, (R0 @ A.T).T, cKDTree(B)
                for _ in range(10):
                    j = tb.query(cur)[1]
                    U, _, Vt = np.linalg.svd(B[j].T @ cur)
                    S = np.eye(3)
                    if np.linalg.det(U @ Vt) < 0: S[2, 2] = -1
                    R2 = U @ S @ Vt
                    cur = (R2 @ cur.T).T; R = R2 @ R
                e = err(cur)
                if e < best[0]: best = (e, R)
            R = best[1]; cur = (R @ A.T).T
            ang = np.degrees(np.arccos(np.clip((np.trace(R) - 1) / 2, -1, 1)))
            if best[0] < 0.7 * e0 and (ang < 75 or best[0] < 0.4 * e0): self.Rx[l] = R

    def limb_error(self, l):
        pts = np.concatenate([np.array([self.local_pos(l, self.c.mesh_data[mi]['verts'][v]) for v in self.c.mesh_data[mi]['tris'][ti]]) for mi, ti in self.piece[l]])
        B = self.geo[l][1].reshape(-1, 3)
        if len(pts) > 1200: pts = pts[np.random.RandomState(0).choice(len(pts), 1200, replace=False)]
        if len(B) > 1200: B = B[np.random.RandomState(1).choice(len(B), 1200, replace=False)]
        size = max(np.ptp(self.geo[l][1].reshape(-1, 3), 0).max(), 1.0)
        return 0.5 * (cKDTree(B).query(pts)[0].mean() + cKDTree(pts).query(B)[0].mean()) / size

    def limb_cmb(self, l):
        out = copy.copy(self.c); out.mesh_data = []
        by = {}
        for mi, ti in self.piece[l]: by.setdefault(mi, []).append(ti)
        for mi, tis in sorted(by.items()):
            md = self.c.mesh_data[mi]; vmap, verts, tris = {}, [], []
            for ti in tis:
                t = []
                for v in md['tris'][ti]:
                    if v not in vmap:
                        o = md['verts'][v]
                        vmap[v] = len(verts)
                        verts.append(dict(o, pos=self.local_pos(l, o), nrm=self.Rx[l] @ (self.M[l][:3, :3].T @ (self.Rf[l] @ (self.R @ np.asarray(o['nrm'], float))))))
                    t.append(vmap[v])
                tris.append(t)
            out.mesh_data.append(dict(md, verts=verts, tris=tris))
        return out
