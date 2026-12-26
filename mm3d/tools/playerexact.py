"""All motions of one form on the exact 3DS skeleton (playerbones.py) -> ../out/player3/<form>_<part>.pkl
   python playerexact.py form [part parts]        python playerexact.py pack out.o2r"""
import os, re, sys, struct, pickle, zipfile, numpy as np, plconv as P, csab5, linkb, skel, playerbones as Q
N = len(Q.BONE); COLS = 3 + 3 * N
SIZE3 = {'human': .64, 'kafei': .64}                                     # size row of the 3DS program (0x68d988), where it is not the N64 one
FREE = {'alink_ozigi_loop', 'demo_pikupiku', 'lost_horse_wait'}         # loops that are much longer on the 3DS: they run at their own length
KAFEI_OWN = 'kafai/anim/link_normal_wait_free.csab'                     # a short loop in his own size
TWICE = 'zora/anim/link_normal_waitF_typeA_20f.csab'                    # one round is half as long as on the N64


class Conv(P.Conv):
    def __init__(self, form, ctx=None):
        super().__init__(form, ctx); self.E = Q.Exact(self.c, self.S); self.size3 = SIZE3.get(form, self.size)

    def limbs(self, U):
        """(F, COLS) table -> world matrices of the 25 limbs"""
        n = len(U); M = np.zeros((n, N, 4, 4)); M[..., 3, 3] = 1; e = U[:, 3:].reshape(n, -1, 3) * np.pi / 32768
        for l in Q.ORDER:
            m = np.zeros((n, 4, 4)); m[:, 3, 3] = 1; m[:, :3, :3] = csab5.rot(e[:, l]); m[:, :3, 3] = U[:, :3] * self.size if l == 0 else self.E.pos[l]
            M[:, l] = m if l == 0 else M[:, Q.PAR[l]] @ m
        return M

    def drawn(self, M):
        out = np.zeros((len(M), len(self.c.bones), 4, 4)); out[:] = np.eye(4)
        for b, l in Q.LIMB_OF.items():
            if b < out.shape[1]: out[:, b] = M[:, l] @ self.inv[b]
        return out

    def hat_axes(self):
        """only the hat bone has its own axes: the turn that lays it on the N64 hat, over the shared motions"""
        if not hasattr(self, 'ha'):
            import plbuild as PB; a = np.zeros((3, 3))
            for n in sorted(self.n64names)[::9]:
                s = PB.source(self, n)
                if s and not re.match(PB.OTHER[self.form], n):
                    V = self.table(n); c = csab5.load(self.A[s]); t = np.unique(np.linspace(0, len(V) - 1, 4).round().astype(int)); G = P.orth(self.k3(c, t * (c[0] - 1) / max(len(V) - 1, 1))[:, :, :3, :3]) @ self.rest[:, :3, :3]
                    a += np.einsum('fji,flj,flm->im', csab5.rot(V[t, 36:39] * np.pi / 32768), G[:, 11], G[:, 12])
            self.ha = P.orth(a[None])[0]
        return self.ha

    def n64(self, V):
        """an N64 motion on the 3DS joints: same turns, same place of the hips"""
        U = np.zeros((len(V), COLS)); U[:, :66] = V; near = V[:, 36:39] * np.pi / 32768; U[:, 36:39] = P.s16(P.euler(csab5.rot(near) @ self.hat_axes(), near)); hip = lambda M: (M[:, 3, :3, 3] + M[:, 6, :3, 3]) / 2
        U[:, :3] += (hip(P.Conv.limbs(self, V)) - hip(self.limbs(U))) / self.size; return U

    def k3(self, clip, t=None):
        """rest pose -> posed, per bone, at the frames t; between two frames every bone turns on the short way"""
        T, R, s = csab5.locals_(self.c.bones, clip); T = T.copy(); T[:, 1] *= self.size3; T[:, 2:] = [b['pos'] for b in self.c.bones[2:]]
        if t is not None:
            i = np.minimum(np.asarray(t).astype(int), len(T) - 1); j = np.minimum(i + 1, len(T) - 1); w = np.asarray(t, float) - i
            T = T[i] * (1 - w)[:, None, None] + T[j] * w[:, None, None]; D = P.orth(np.einsum('fbji,fbjk->fbik', R[i], R[j])); a = np.arccos(np.clip((np.trace(D, axis1=2, axis2=3) - 1) / 2, -1, 1))
            v = np.stack([D[..., 2, 1] - D[..., 1, 2], D[..., 0, 2] - D[..., 2, 0], D[..., 1, 0] - D[..., 0, 1]], -1); ln = np.linalg.norm(v, axis=-1); assert not ((ln < 1e-6) & (a > 3)).any(), 'half turn'
            v /= np.maximum(ln, 1e-12)[..., None]; X = np.zeros(D.shape); X[..., 0, 1], X[..., 0, 2], X[..., 1, 2] = -v[..., 2], v[..., 1], -v[..., 0]; X -= np.swapaxes(X, -1, -2); q = (a * w[:, None])[..., None, None]
            R = R[i] @ (np.eye(3) + np.sin(q) * X + (1 - np.cos(q)) * X @ X)
        n, b = T.shape[:2]; M = np.zeros((n, b, 4, 4)); M[..., 3, 3] = 1; M[..., :3, :3] = R; M[..., :3, 3] = T
        for k, bn in enumerate(self.c.bones):
            if bn['parent'] >= 0: M[:, k] = M[:, bn['parent']] @ M[:, k]
        return M @ self.inv

    def time(self, n, m, rounds=1):
        t = np.arange(n) * rounds * (m - 1) / max(n - 1, 1); return np.where(t > m - 1, (t - 1e-9) % (m - 1), t) if rounds > 1 else t

    def convert(self, V, clip, rounds=1):
        n = len(V); m = clip[0]; t = self.time(n, m, rounds); K = self.k3(clip, t if m != n else None)
        near = V[:, 3:].reshape(n, 21, 3) * np.pi / 32768; G = P.orth(K[:, :, :3, :3]) @ self.rest[:, :3, :3]; U = np.zeros((n, COLS)); U[:, 3:6] = V[:, 3:6]; root = csab5.rot(near[:, 0])
        for l in Q.ORDER[1:]:
            if l in (2, 12, 20): continue
            up = root if Q.PAR[l] == 0 else G[:, Q.BONE[Q.PAR[l]]]; U[:, 3 + 3 * l:6 + 3 * l] = P.s16(P.euler(np.einsum('fji,fjk->fik', up, G[:, Q.BONE[l]]), near[:, l] if l < 21 else np.zeros((n, 3))))
        U[:, :3] = np.einsum('fij,j->fi', K[:, 1, :3], self.rest[1][:, 3]) / self.size; return U, K


def soles(C, D6):
    """how far the 3DS clips must move so that the soles stand where the N64 ones do: standard clips, own-size clips"""
    import plbuild as PB; r = {False: [], True: []}
    for n, d in D6.items():
        s = PB.source(C, n)
        if d['y3'] is None or not s or s == KAFEI_OWN: continue
        own = C.size != 1 and bool(PB.OWN.match(n)); k, k3 = (1, 1) if own else (C.size, C.size3); n6 = (d['lo'] + k * d['y']).min()
        if abs(n6 + 30) < 120: r[own].append(n6 - (d['lo3'] + k3 * d['y3']).min())
    return {o: float(np.median(v)) if v else 0. for o, v in r.items()}


def build(C, names, D6):
    import plbuild as PB
    out = {}; size, size3 = C.size, C.size3; floor = C.low; hat = PB.IDLE; V = C.table(hat); C.size3 = 1. if PB.source(C, hat) == KAFEI_OWN else size3; U, K = C.convert(V, csab5.load(C.A[PB.source(C, hat)])); C.size3 = size3; f6 = np.mean(D6[hat]['lo'] + size * D6[hat]['y'])
    idle = f6 - floor(K).mean(); old = f6 - floor(C.drawn(C.limbs(C.n64(V)))).mean(); lift = size * U[:, 1].mean() + idle - size * V[:, 1].mean(); move = soles(C, D6)
    print('%s: 3DS sole moves %.0f idle, %s, the drawn body is lifted by %.0f, N64 clips by %.0f' % (C.form, idle, move, lift, old), flush=True)
    for name in names:
        V = C.table(name); src = PB.source(C, name); own = size != 1 and bool(PB.OWN.match(name)); C.size = k = 1.0 if own else size; C.size3 = 1.0 if own or src == KAFEI_OWN else size3; face = skel.read_anim(C.pack, C.n64names[name])['face']; r = dict(src=src, own=k != size, frames=len(V)); V6 = C.n64(V)
        if src:
            clip = csab5.load(C.A[src]); m = clip[0]; rounds = 2 if src == TWICE else 1; free = name in FREE or src == KAFEI_OWN
            if free: V = V[np.arange(m) % len(V)]; V6 = C.n64(V)
            U, K = C.convert(V, clip, rounds); r['free'] = free; face = linkb.word(linkb.load(C.A[src.replace('.csab', '.linkb')], m))[np.minimum(C.time(len(V), m, rounds) + 1e-6, m - 1).astype(int)]; r['loss'] = np.linalg.norm(C.skin(C.drawn(C.limbs(U))) - C.skin(K), axis=-1).max(1); U[:, 1] += ((idle if name == hat else move[k != size]) - lift) / k
            if PB.RIDE.match(name) or name == 'rakuba':
                part = slice(-1, None) if re.search('up$|noru$', name) else slice(0, 1) if re.search('down$|rakuba', name) else slice(None); g = V6[part, :3] - U[part, :3]; g[:, 1] += (old - lift) / k; U[:, :3] += g.mean(0)
        else: U = V6; U[:, 1] += (old - lift) / k
        r.update(U=U, V=V, face=face); out[name] = r
    C.size, C.size3 = size, size3; return out, lift, move[False]


def pack(path):
    code = open('../out/code.bin', 'rb').read(); f = lambda a: struct.unpack_from('<f', code, a - 0x100000)[0]; from nativechar import n64
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as o:
        for i, form in enumerate(('fd', 'goron', 'zora', 'deku', 'human', 'kafei')):
            R = {}; import glob
            for x in sorted(glob.glob('../out/player3/%s_*.pkl' % form)): r, lift, sole, pos = pickle.load(open(x, 'rb')); R.update(r)
            j = min(i, 4); limbs = b''
            for l in range(N):
                sib = Q.KIDS[Q.PAR[l]] if l else [0]; q = sib.index(l) + 1; limbs += struct.pack('<3hBB', *pos[l], Q.KIDS[l][0] if l in Q.KIDS else 255, sib[q] if q < len(sib) else 255)
            hd = b'LK3E' + struct.pack('<ffffI', lift, f(0x691ef4 + 12 * j), f(0x691f30 + 4 * j), f(0x691f6c + 4 * j) + sole * .01, len(R)) + limbs; assert len(hd) == 224
            head, data, at = b'', b'', len(hd) + 64 * len(R)
            for name in sorted(R):
                U = np.round(R[name]['U']).astype(int); assert np.abs(U).max() < 32769 and len(name) < 52 and U.shape == (len(R[name]['V']), COLS), name
                head += struct.pack('<52sIII', name.encode(), bool(R[name].get('free')), len(U), at + len(data)); data += np.column_stack([U, R[name]['face']]).astype(int).astype('<i8').astype('<u2').tobytes()
            blob = hd + head + data; o.writestr('mm3d/player/' + form, n64.header(b'OBLB') + struct.pack('<I', len(blob)) + blob); L = [r['loss'].max() for r in R.values() if r['src']]
            print(form, len(R), 'clips', sum(not r['src'] for r in R.values()), 'with N64 motion, lift %.0f, %.1f MB, worst vertex distance to the 3DS %.0f units, median clip %.1f' % (lift, len(blob) / 1e6, max(L), np.median(L)), sorted(((round(float(r['loss'].max())), k) for k, r in R.items() if r['src']), reverse=True)[:6])


if __name__ == '__main__':
    if sys.argv[1] == 'pack': pack(sys.argv[2]); sys.exit()
    import plbuild as PB
    form = sys.argv[1]; i, n = map(int, sys.argv[2:4]) if len(sys.argv) > 2 else (0, 1); D6 = {k: v for q in '01' for k, v in pickle.load(open('../out/plown_%s%s.pkl' % (form, q), 'rb')).items()}
    C = Conv(form); names = [x for x in sorted(C.n64names) if x in D6 and not re.match(PB.OTHER[form], x)]; os.makedirs('../out/player3', exist_ok=True)
    r = build(C, names[i::n], D6); pickle.dump(r + ({l: [int(x) for x in p] for l, p in C.E.pos.items()},), open('../out/player3/%s_%d.pkl' % (form, i), 'wb'))
