"""The 3DS reflections: a second texture that lies on the view-space normal (SphereTexel1 in the 2 Ship fork).
rule(c, mat) finds the N64 color rule that gives the same colors as the 3DS stages, tried on the real texels of both textures."""
import numpy as np, n64
T0, T1, T2, FRAGP, FRAGS, K, PREV, BUF, V = 0x84C0, 0x84C1, 0x84C2, 0x6210, 0x6211, 0x8576, 0x8578, 0x8579, 0x8577
NARG = {0x1E01: 1, 0x2100: 2, 0x104: 2, 0x8574: 2, 0x84E7: 2}
OPS = {0x1E01: lambda v: v[0], 0x2100: lambda v: v[0] * v[1], 0x104: lambda v: v[0] + v[1], 0x8574: lambda v: v[0] + v[1] - .5, 0x8575: lambda v: v[0] * v[2] + v[1] * (1 - v[2]),
       0x84E7: lambda v: v[0] - v[1], 0x6401: lambda v: v[0] * v[1] + v[2], 0x6402: lambda v: np.minimum(v[0] + v[1], 1) * v[2]}


def stages(c, mat, tex, shade, vcol=None):
    """the 3DS color stages for many samples: tex = three (n, 4) arrays, shade = (n, 1) light"""
    n = len(shade); lit = np.concatenate([shade * np.array(mat['cols'][2][:3]) / 255, np.ones((n, 1))], 1); prev = np.zeros((n, 4)); buf = prev
    src = {T0: tex[0], T1: tex[1], T2: tex[2], FRAGP: lit, FRAGS: np.tile([0., 0, 0, 1], (n, 1)), V: lit if vcol is None else np.tile(np.append(vcol, 1.), (n, 1))}
    def pick(x, o, st):
        w = prev if x == PREV else buf if x == BUF else np.tile(np.array(mat['cols'][5 + st['const']]) / 255., (n, 1)) if x == K else src[x]
        a = o in (0x302, 0x303); ch = {0x8580: 0, 0x8583: 0, 0x8581: 1, 0x8584: 1, 0x8582: 2, 0x8585: 2}.get(o)
        r = w[:, 3:4] if a else w[:, ch:ch + 1] if ch is not None else w[:, :3]; r = np.broadcast_to(r, (n, 3))
        return 1 - r if o in (0x301, 0x303, 0x8583, 0x8584, 0x8585) else r
    def pick_a(x, o, st):
        w = prev if x == PREV else buf if x == BUF else np.tile(np.array(mat['cols'][5 + st['const']]) / 255., (n, 1)) if x == K else src[x]
        r = w[:, {0x300: 3, 0x301: 3, 0x302: 3, 0x303: 3, 0x8580: 0, 0x8583: 0, 0x8581: 1, 0x8584: 1, 0x8582: 2, 0x8585: 2}[o]]; return 1 - r if o in (0x301, 0x303, 0x8583, 0x8584, 0x8585) else r
    for j in mat['stage_idx'][:mat['stages']]:
        st = c.combiner[j]; buf = prev if st['buf'][0] == PREV else buf
        if st['comb'][0] == 0x6401 and list(st['src_rgb']) == [PREV, K, K] and st['op_rgb'][1] == 0x302: continue        # the hit flash: the game writes this color, the file holds a placeholder
        f = OPS.get(st['comb'][0]); g = OPS.get(st['comb'][1])
        if f is None or g is None: return None
        rgb = f([pick(x, o, st) for x, o in zip(st['src_rgb'][:NARG.get(st['comb'][0], 3)], st['op_rgb'])]); a = g([pick_a(x, o, st) for x, o in zip(st['src_a'][:NARG.get(st['comb'][1], 3)], st['op_a'])])
        prev = np.concatenate([np.clip(rgb * st['scale'][0], 0, 1), np.clip(a * st['scale'][1], 0, 1)[:, None]], 1)
    return prev[:, :3]


Z, ONE, C1 = '0', '1', 'COMBINED'
FIRST = [(a, Z, c, d) for a in ('TEXEL0', 'TEXEL1') for c in ('SHADE', 'PRIMITIVE', 'TEXEL0', 'TEXEL0_ALPHA', ONE) for d in (Z, 'TEXEL0', 'TEXEL1', 'SHADE') if d != a] + [('TEXEL1', 'TEXEL0', 'TEXEL0_ALPHA', 'TEXEL0')]
SECOND = [(a, Z, c, d) for a in (C1, 'TEXEL1', 'TEXEL0') for c in ('SHADE', 'PRIMITIVE', 'TEXEL0', 'TEXEL0_ALPHA', ONE) for d in (Z, C1, 'TEXEL0', 'TEXEL1', 'SHADE', 'PRIMITIVE') if d != a or a == C1]
PLAIN = (('TEXEL0', Z, 'SHADE', Z), (C1, Z, 'PRIMITIVE', Z))
FORMS = [PLAIN] + [(p, q) for p in FIRST for q in SECOND if sum('PRIMITIVE' == x for x in p + q) <= 1 and (C1 in q)]


def n64_rule(form, t0, t1, shade, prim):
    val = {'TEXEL0': t0[:, :3], 'TEXEL1': t1[:, :3], 'TEXEL0_ALPHA': t0[:, 3:4], 'SHADE': shade, 'PRIMITIVE': prim, Z: 0., ONE: 1.}; out = 0.
    for a, b, c, d in form: val[C1] = out; out = np.clip((val[a] - val[b]) * val[c] + val[d], 0, 1)
    return np.broadcast_to(out, (len(t0), 3))


def fit(f, t0, t1, s, want, grid):
    prim = np.ones(3)
    if any('PRIMITIVE' in x for x in f): prim = grid[np.array([np.square(n64_rule(f, t0, t1, s, q) - want).mean(0) for q in grid]).argmin(0)]
    return float(np.sqrt(np.square(n64_rule(f, t0, t1, s, prim) - want).mean()) * 255), f, prim


def rule(c, mat, m, vcol=None, seed=0):
    """-> (form, prim rgb 0..1, error, error without the reflection), errors in 1/255 of a color"""
    r = np.random.default_rng(seed); N = 1200; tex = []
    for i in range(3):
        t = mat['maps'][i]['tex'] if i < len(mat['maps']) else -1
        if t < 0: tex.append(np.tile([0., 0, 0, 1], (N, 1))); continue
        p = np.asarray(c.textures[t]['rgba'], float).reshape(-1, 4) / 255; tex.append(p[r.integers(0, len(p), N)])
    s = r.uniform(.35, 1, (N, 1)); want = stages(c, mat, tex, s, vcol)
    if want is None: return None
    few = slice(0, 150); q = sorted((fit(f, tex[0][few], tex[m][few], s[few], want[few], np.linspace(0, 1, 6)) + (i,) for i, f in enumerate(FORMS)), key=lambda x: (x[0], x[3]))[:25]
    best = [fit(f, tex[0], tex[m], s, want, np.linspace(0, 1, 52)) for _, f, _, _ in q]; low = min(b[0] for b in best)
    b = next(x for x in sorted(best, key=lambda x: FORMS.index(x[1])) if x[0] < low + .7); return b[1], b[2], b[0], fit(PLAIN, tex[0], tex[m], s, want, np.linspace(0, 1, 52))[0]


def sphere_map(mat):
    """the index of the reflection texture, or None"""
    for i, (q, m) in enumerate(zip(mat['coords'], mat['maps'])):
        if i and m['tex'] >= 0 and q['how'][2] == 3: return i


def bare(c, mat):
    """the first texture is the reflection, added to the light on the plain color"""
    st = [c.combiner[j] for j in mat['stage_idx'][:mat['stages']]]
    return bool(mat['maps'][0]['tex'] >= 0 and mat['coords'][0]['how'][2] == 3 and st and st[0]['comb'][0] == 0x104 and list(st[0]['src_rgb'][:2]) == [V, T0] and all(x['comb'][0] == 0x1E01 and x['src_rgb'][0] == PREV for x in st[1:]))


if __name__ == '__main__':
    import json, mm3d, cmb, collections
    d = mm3d.Dump(); K_ = json.load(open('../out/shine.json')); R = []; last = None; k, n = map(int, __import__('sys').argv[1:3])
    for f, i in sorted({(f, i) for v in K_.values() for f, i in v})[k::n]:
        ar, p = f.split('/', 1)
        if f != last: c = cmb.load(d.archive(ar)[p]); last = f
        x = c.materials[i]; m = sphere_map(x)
        if m is None: R.append((f, i, None, None, None)); continue
        vc = [v['col'][:3] for md in c.mesh_data if md['mat'] == i and md['vcol'] for v in md['verts']]; q = rule(c, x, m, np.mean(vc, 0) if vc else None); R.append((f, i, q and ' ; '.join('(%s-%s)*%s+%s' % z for z in q[0]), q and round(q[2], 1), q and round(q[3], 1)))
    json.dump(R, open('../out/shinefit_%d.json' % k, 'w'))
