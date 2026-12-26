"""stitched limbs like the original game: every 3DS vertex belongs to one N64 limb, and a triangle whose vertices sit on
different limbs is drawn with each vertex loaded under its own limb matrix (segment 0x0D holds one matrix per limb with a
display list, in limb order). No copies and no joint balls: the skin stretches across the joint."""
import struct
import numpy as np
import n64, build_mod as B, model3
import rast


def dl_order(S):
    """limb -> index of its matrix in segment 0x0D (limbs with a display list, in limb order)"""
    return {l: i for i, l in enumerate(l for l, L in enumerate(S['limbs']) if L and L.get('dl'))}


def n64_parent(S):
    par = {0: None}
    for i, L in enumerate(S['limbs']):
        if not L: continue
        c = L['child']
        while c < len(S['limbs']) and c != 255:
            par[c] = i; c = S['limbs'][c]['sibling']
    return par


def normal_local(F, l, n):
    if hasattr(F, 'normal_local'): return F.normal_local(l, n)
    return F.Rx[l] @ (F.M[l][:3, :3].T @ (F.Rf[l] @ (F.R @ np.asarray(n, float))))


class Flex:
    """vertex and triangle owners of a fitted rig F on skeleton S. remap: limb -> limb for limbs whose matrix must not be used.
    lists: limb -> limb that draws its triangles, for the hands: the game swaps their lists, so nothing of the arm may sit there"""

    def __init__(self, F, S, remap=None, meshes=None, frames=None, lists=None):
        self.F, self.S = F, S; self.idx = dl_order(S); par = n64_parent(S); remap = remap or {}; self.remap = remap
        kids = {}
        for k, q in par.items(): kids.setdefault(q, []).append(k)
        def to_dl(l):
            """the drawn limb whose display list holds the triangle: up the tree, else the first drawn limb below
            (joint-only limbs); the fork blends with every limb's matrix, so this only picks the list"""
            l = remap.get(l, l); u = l
            ok = lambda q: q in self.idx and (q in F.map or q in remap.values())      # a drawn limb the fit placed
            while u is not None and not ok(u): u = par.get(u)
            if u is not None or l is None: return u
            todo = list(kids.get(l, ()))
            while todo:
                k = todo.pop(0)
                if ok(k): return k
                todo += kids.get(k, ())
            return None
        self.vl, self.owner, self._adj, self._pos = {}, {}, {}, {}
        for mi, md in enumerate(F.c.mesh_data):
            if not md['tris'] or (meshes is not None and mi not in meshes): continue
            vl = []
            for v in md['verts']:
                acc = {}
                for b, w in v['w']:
                    l = F.limb_of(b)
                    if l is None: continue
                    l = to_dl(l)
                    if l is not None: acc[l] = acc.get(l, 0) + w
                vl.append(self.best(mi, len(vl), v, acc, frames) if len(acc) > 1 and frames else (max(acc, key=acc.get) if acc else None))
            self.vl[mi] = vl
            for ti, t in enumerate(md['tris']):
                ls = [vl[x] for x in t if vl[x] is not None]
                if len(ls) < 3: continue                     # a vertex without a limb: leave the triangle out
                o = max(set(ls), key=lambda q: (ls.count(q), -ls.index(q))); self.owner.setdefault((lists or {}).get(o, o), []).append((mi, ti))

    def best(self, mi, x, v, acc, frames):
        """the one limb (and its local spot) that best follows the 3DS blended vertex over the sample frames"""
        tot = sum(acc.values()); q = {l: np.asarray(self.F.local_pos(l, v), float) for l in acc}
        blend = np.array([sum(w / tot * (M[l][:3, :3] @ q[l] + M[l][:3, 3]) for l, w in acc.items()) for M in frames])
        err = {}
        for c in acc:
            loc = np.array([M[c][:3, :3].T @ (b - M[c][:3, 3]) for M, b in zip(frames, blend)])
            p = loc.mean(0); err[c] = (((loc - p) ** 2).sum(1).mean(), p)
        c = min(err, key=lambda l: err[l][0])
        self._adj[(mi, x)] = err[c][1]
        return c

    def local(self, mi, x):
        k = (mi, x)
        if k not in self._pos:
            v = self.F.c.mesh_data[mi]['verts'][x]; l = self.vl[mi][x]
            pos = self._adj[k] if k in self._adj else self.F.local_pos(l, v)
            self._pos[k] = (l, pos, normal_local(self.F, l, v['nrm']))
        return self._pos[k]

    def limb_xml(self, l, key, objdir, files, target=None):
        """display list of limb l: its triangles, each vertex loaded under the matrix of its own limb"""
        c = self.F.c; own = self.idx[l]; mtx = lambda i: '<Matrix Path=">0x%08X" Param="G_MTX_LOAD"/>' % (0x0D000000 + 0x40 * i)
        p = ['<PipeSync/>', '<Texture S="65535" T="65535" Level="0" Tile="0" On="1"/>',
             '<ClearGeometryMode G_TEXTURE_GEN="1" G_TEXTURE_GEN_LINEAR="1"/>', '<SetGeometryMode G_CULL_BACK="1"/>',
             '<SetGeometryMode G_FOG="1"/>', '<SetPrimColor M="0" L="0" R="255" G="255" B="255" A="255"/>']
        k = None if target is None else B.bake_scale(c, None, target)
        by = {}
        for mi, ti in self.owner.get(l, []): by.setdefault(mi, []).append(c.mesh_data[mi]['tris'][ti])
        nv = 0
        for mi, tris in sorted(by.items()):
            md = c.mesh_data[mi]; got = B.mesh_texture(c, md, files)
            if got is None: continue
            mat, texpath, tkind, w, h = got
            baked = k is not None and md['vcol'] and B.uses_vcolor(c, mat)
            p.append('<ClearGeometryMode G_LIGHTING="1"/>' if baked else '<SetGeometryMode G_LIGHTING="1"/>')
            p += B.mesh_state(c, mat, md, texpath, tkind, w, h, baked)
            verts, cmds = [], []
            for btris, used in n64.batch_tris(tris):
                # slots grouped by limb so each group is one load under one matrix
                order = sorted(used, key=lambda x: (self.idx[self.vl[mi][x]], used[x]))
                slot = {x: i for i, x in enumerate(order)}
                base = len(verts); i = 0
                while i < len(order):
                    lv = self.vl[mi][order[i]]; j = i
                    while j < len(order) and self.vl[mi][order[j]] == lv: j += 1
                    cmds.append(mtx(self.idx[lv]))
                    cmds.append(('LOAD', j - i, i, base + i))
                    i = j
                for x in order:
                    v = md['verts'][x]; _, pos, nrm = self.local(mi, x)
                    q = dict(pos=list(pos), st=(v['uv'][0] * w * 32, v['uv'][1] * h * 32))
                    if baked: q['col'] = [min(y * k, 1.0) for y in v['col'][:3]] + [v['col'][3] if mat['blend'] else 1.0]
                    else: q['nrm'] = B.unit(nrm)
                    verts.append(q)
                tt = [[slot[x] for x in t] for t in btris]
                for a in range(0, len(tt) - 1, 2):
                    cmds.append('<Triangles2 V00="%d" V01="%d" V02="%d" Flag0="0" V10="%d" V11="%d" V12="%d" Flag1="0"/>' % (*tt[a], *tt[a + 1]))
                if len(tt) % 2: cmds.append('<Triangle1 V00="%d" V01="%d" V02="%d" Flag0="0"/>' % tuple(tt[-1]))
            vpath = '%smm3d_%s_v%d' % (objdir, key, mi)
            files[vpath] = n64.ovtx(verts); nv += len(verts)
            for cm in cmds:
                p.append('<LoadVertices Path="%s" Count="%d" VertexBufferIndex="%d" VertexOffset="%d"/>' % (vpath, cm[1], cm[2], cm[3]) if isinstance(cm, tuple) else cm)
        p.append(mtx(own))                                   # leave the limb's own matrix loaded, as the original lists do
        p.append('<EndDisplayList/>')
        return n64.dl_xml(p), nv

    def limb_skin_xml(self, l, key, objdir, files, skin, target=None):
        """display list of limb l: its triangles, every vertex blended over its limbs (needs the 2 Ship fork)"""
        by = {}
        for mi, ti in self.owner.get(l, []): by.setdefault(mi, []).append(self.F.c.mesh_data[mi]['tris'][ti])
        return skin_xml(self.F, self.F.c, by, key, objdir, files, skin, self.remap, target)

    def skin_world(self, M, limbs=None):
        """what the 2 Ship fork draws in pose M: every vertex blended over its limbs with the quantized skin data"""
        world, cache = [], {}
        for l, tl in self.owner.items():
            if limbs is not None and l not in limbs: continue
            for mi, ti in tl:
                md = self.F.c.mesh_data[mi]; t = md['tris'][ti]; P = []
                for x in t:
                    if (mi, x) not in cache: cache[(mi, x)] = [(q, w / 255.0, np.round(np.asarray(p, float))) for q, w, p, _ in skin_infl(self.F, md['verts'][x], self.remap)]
                    P.append(sum(w * (M[q][:3, :3] @ p + M[q][:3, 3]) for q, w, p in cache[(mi, x)]))
                P = np.array(P); N = np.cross(P[1] - P[0], P[2] - P[0])
                world.append((P, np.array([md['verts'][x]['uv'][:2] for x in t]), rast.tex_of(self.F.c, md), N / (np.linalg.norm(N) + 1e-9)))
        return world

    def render(self, M, views=(0, np.pi / 2, np.pi), size=(420, 520), limbs=None):
        """what the game draws in pose M: each vertex moved by the matrix of its own limb"""
        c = self.F.c; world = []
        for l, tl in self.owner.items():
            if limbs is not None and l not in limbs: continue
            for mi, ti in tl:
                md = c.mesh_data[mi]; tex = rast.tex_of(c, md); t = md['tris'][ti]
                P, N = [], []
                for x in t:
                    lv, pos, nrm = self.local(mi, x); R = M[lv][:3, :3]
                    P.append(R @ pos + M[lv][:3, 3]); N.append(R @ nrm)
                N = np.mean(N, 0); UV = np.array([md['verts'][x]['uv'][:2] for x in t])
                world.append((np.array(P), UV, tex, N / (np.linalg.norm(N) + 1e-9)))
        return draw(world, views, size)

    def blend_world(self, M):
        """the 3DS look in pose M: every vertex blended over its limbs by its weights"""
        world, cache = [], {}
        par = n64_parent(self.S)
        def wts(mi, x):
            if (mi, x) not in cache:
                v = self.F.c.mesh_data[mi]['verts'][x]; acc = {}
                for b, w in v['w']:
                    q = self.F.limb_of(b)
                    if q is None: continue
                    q = self.remap.get(q, q)
                    while q is not None and q not in self.idx: q = par.get(q)
                    if q is not None: acc[q] = acc.get(q, 0) + w
                if not acc:       # weights only on bones with no drawn limb: the vertex rides with the limb the game puts it on
                    lv, pos, _ = self.local(mi, x); cache[(mi, x)] = [(lv, 1.0, np.asarray(pos, float))]; return cache[(mi, x)]
                tot = sum(acc.values()); cache[(mi, x)] = [(q, w / tot, np.asarray(self.F.local_pos(q, v), float)) for q, w in acc.items()]
            return cache[(mi, x)]
        for l, tl in self.owner.items():
            for mi, ti in tl:
                md = self.F.c.mesh_data[mi]; t = md['tris'][ti]
                P = np.array([sum(w * (M[q][:3, :3] @ p + M[q][:3, 3]) for q, w, p in wts(mi, x)) for x in t])
                N = np.cross(P[1] - P[0], P[2] - P[0])
                world.append((P, np.array([md['verts'][x]['uv'][:2] for x in t]), rast.tex_of(self.F.c, md), N / (np.linalg.norm(N) + 1e-9)))
        return world

    def game_world(self, M):
        world = []
        for l, tl in self.owner.items():
            for mi, ti in tl:
                md = self.F.c.mesh_data[mi]; t = md['tris'][ti]; P, N = [], []
                for x in t:
                    lv, pos, nrm = self.local(mi, x); R = M[lv][:3, :3]
                    P.append(R @ pos + M[lv][:3, 3]); N.append(R @ nrm)
                N = np.mean(N, 0)
                world.append((np.array(P), np.array([md['verts'][x]['uv'][:2] for x in t]), rast.tex_of(self.F.c, md), N / (np.linalg.norm(N) + 1e-9)))
        return world


def draw(world, views, size, fit=None):
    allp = np.concatenate([w[0] for w in (fit or world)]); lo, hi = allp.min(0), allp.max(0); ctr = (lo + hi) / 2; imgs = []
    wide = max(np.ptp((allp - ctr) @ rast.yaw(a)[0], 0) for a in views)
    h = hi[1] - lo[1]; sc = min((size[1] - 20) / h, (size[0] - 20) / wide)
    for a in views:
        R = rast.yaw(a); tr = []
        for P, UV, tex, N in world:
            n = R @ N; tr.append(((P - ctr) @ R.T, UV, tex, 0.45 + 0.55 * max(0.0, float(n[2] * 0.7 + n[1] * 0.4 + 0.3))))
        imgs.append(rast.raster(tr, size, (-size[0] / 2 / sc, -(size[1] / 2) / sc, sc)))
    from PIL import Image
    out = Image.new('RGB', (size[0] * len(imgs), size[1]))
    for i, im in enumerate(imgs): out.paste(im, (i * size[0], 0))
    return out


def frames_for(pack, S, names, per=6):
    """sample poses from these animations (names of MNAO resources) for the vertex fit"""
    import skel
    out = []
    for n in names:
        A = skel.read_anim(pack, n) if n in pack.z.NameToInfo else None
        if A is None: continue
        for k in range(per): out.append(skel.pose(S, A, (A['frames'] - 1) * k // max(per - 1, 1)))
    return out


def player_frames(pack, S, n=40, per=4):
    names = sorted(x for x in pack.names if x.startswith('objects/gameplay_keep/gPlayerAnim_'))
    return frames_for(pack, S, names[::max(len(names) // n, 1)], per)


def own_frames(pack, S, obj, n=30, per=4):
    import skel
    an = skel.anims_for(pack, obj, len(S['limbs']))
    an = an[::max(len(an) // n, 1)]
    return [skel.pose(S, A, (A['frames'] - 1) * k // max(per - 1, 1)) for _, A in an for k in range(per)]


class Skin:
    """the skinned vertices of one skeleton, one blob file (GfxSpSkinVertex in the 2 Ship fork): 52 byte records with
    s16 st, u8 color, u8 limb[4], u8 weight[4], s16 pos[4][3] and s8 normal[4][3] in the frame of each limb"""

    def __init__(self, path):
        self.path, self.recs = path, []

    def add(self, st, col, infl):
        limbs = [l for l, _, _, _ in infl] + [0] * (4 - len(infl)); wts = [w for _, w, _, _ in infl] + [0] * (4 - len(infl))
        pos = [p for _, _, p, _ in infl] + [(0, 0, 0)] * (4 - len(infl)); nrm = [n for _, _, _, n in infl] + [(0, 0, 0)] * (4 - len(infl))
        s16 = lambda x: max(-32768, min(32767, int(round(x))))
        r = struct.pack('<2h4B4B4B', *(s16(x) for x in st), *col, *limbs, *wts)
        r += struct.pack('<12h', *(s16(x) for q in pos for x in q))
        r += struct.pack('<12B', *(n64.to_s8(x) for q in nrm for x in B.unit(q)))
        self.recs.append(r)
        return len(self.recs) - 1

    def blob(self):
        data = b'SKV2' + struct.pack('<III', len(self.recs), 0, 0) + b''.join(self.recs)
        return n64.header(b'OBLB') + struct.pack('<I', len(data)) + data


def skin_infl(F, v, remap=None):
    """up to 4 (limb, weight of 255, position, normal) of a 3DS vertex, positions and normals in the frame of each limb"""
    acc = {}
    for b, w in v['w']:
        l = F.limb_of(b)
        if l is None: continue
        l = (remap or {}).get(l, l)
        acc[l] = acc.get(l, 0) + w
    top = sorted(acc.items(), key=lambda kv: -kv[1])[:4]
    tot = sum(w for _, w in top)
    if not tot: return []
    q = [int(round(255 * w / tot)) for _, w in top]; q[0] += 255 - sum(q)
    return [(l, wq, F.local_pos(l, v), normal_local(F, l, v['nrm'])) for (l, _), wq in zip(top, q) if wq > 0]


def skin_xml(F, c, by, key, objdir, files, skin, remap=None, target=None, anims=()):
    """display list of the triangles by[mesh] of cmb c, every vertex blended over its limbs like the 3DS model"""
    p = model3.lists(c, by, '%s_%s_model' % (skin.path[:-5], key), files, F, remap, anims)
    return n64.dl_xml(p + ['<EndDisplayList/>']), sum(len({x for t in ts for x in t}) for ts in by.values())
