"""opacity by viewing angle in a 3DS model. curve(b, c, mat) -> 256 values for N.V from 0 to 1, or None. python fresnel.py: which room materials use it"""
import struct, numpy as np
def tables(b):
    o = struct.unpack_from('<10I', b, 0x24)[5]; assert b[o:o + 4] == b'luts', b[o:o + 4]
    out = []
    for i in range(struct.unpack_from('<I', b, o + 8)[0]):
        p = o + struct.unpack_from('<I', b, o + 16 + 4 * i)[0]; n, t0, t1 = struct.unpack_from('<3h', b, p + 2); k = [struct.unpack_from('<i3f', b, p + 16 + 16 * j) for j in range(n)]; x = np.arange(256.) if t0 >= 0 else np.arange(-256., 256); y = np.zeros(len(x))
        for j, t in enumerate(x):
            a = [q for q in k if q[0] <= t]; z = [q for q in k if q[0] > t]
            if not a: y[j] = z[0][1]; continue
            if not z: y[j] = a[-1][1]; continue
            a, z = a[-1], z[0]; d = z[0] - a[0]; s = (t - a[0]) / d
            y[j] = (2 * s**3 - 3 * s**2 + 1) * a[1] + (s**3 - 2 * s**2 + s) * d * a[3] + (3 * s**2 - 2 * s**3) * z[1] + (s**3 - s**2) * d * z[2]
        out.append((t0 >= 0, np.clip(y, 0, 1)))
    return out
def info(b, mat):
    o = mat['start']; cfg, sel = struct.unpack_from('<IH', b, o + 0xE4); ab, ix, inp, sc = struct.unpack_from('<BbHf', b, o + 0x118)
    return dict(lit=b[o], cfg=cfg & 15, sel=sel & 3, abs=ab, ix=ix, inp=inp, scale=sc)
def curve(b, mat):
    """(applies to 1 = light color alpha, 2 = shine alpha, 3 = both; values)"""
    q = info(b, mat)
    if not q['lit'] or not q['sel'] or q['cfg'] in (0, 2, 4) or q['ix'] < 0: return None
    pos, y = tables(b)[q['ix']]; y = y if pos else y[256:]; return q['sel'], np.clip(y * q['scale'], 0, 1), q['inp']
def shine(b, mat):
    """the shine color of a lit material for the renderer: facing[2], spread[2], clamp, colors, curves. None when it is unlit"""
    q = info(b, mat); o = mat['start']; cl, d0, d1, g0, g1, refl = b[o + 0xEA:o + 0xF0]
    if not q['lit']: return None
    assert not refl; T = tables(b); face = []; col = []; cur = []
    for k, (on, ok, geo) in enumerate(((d0, q['cfg'] != 1, g0), (d1, q['cfg'] not in (0, 1, 5), g1))):
        ab, ix, inp, sc = struct.unpack_from('<BbHf', b, o + 0xF0 + 8 * k); y = np.ones(256)
        if on and ok and ix >= 0: assert inp in (0x62A0, 0x62A2), hex(inp); pos, y = T[ix]; y = y if pos else y[256:]
        else: sc = 1.; inp = 0x62A0
        face.append(inp == 0x62A2); col += [x / 255 * sc for x in mat['cols'][3 + k][:3]]; cur.append(np.round(y * 255).astype(np.uint8).tobytes())
    return struct.pack('<4BI6f', *face, bool(g0), bool(g1), bool(cl), *col) + b''.join(cur)
if __name__ == '__main__':
    import re, collections, rooms3ds as R3, cmb
    C = collections.Counter()
    for f in sorted(R3.files()):
        if not re.search(r'_\d+_info\.zsi$', f): continue
        for name, b in R3.models(R3.read(f)):
            c = cmb.load(b, tex=False)
            for i, m in enumerate(c.materials):
                S = [c.combiner[j] for j in m['stage_idx'][:m['stages']]]; na = lambda s, k: {0x1E01: 1, 0x2100: 2}.get(s['comb'][k], 3)
                a = {x for s in S for x in s['src_a'][:na(s, 1)] if x in (0x6210, 0x6211)} | {x for s in S for x, op in zip(s['src_rgb'][:na(s, 0)], s['op_rgb']) if x in (0x6210, 0x6211) and op in (0x302, 0x303)}
                if not a: continue
                q = info(b, m); k = curve(b, m); C[tuple(map(hex, sorted(a))), m['bsrc'], m['bdst'], m['blend'], q['sel'], q['cfg'], q['inp'] & 15 if q['ix'] >= 0 else None, k is not None and k[0]] += 1
                if k and k[0] and 'z2_sonchonoie' in f: print(f, i, q, [round(float(v), 2) for v in k[1][::32]], round(float(k[1][-1]), 2))
    for k, v in C.most_common(): print(v, k)
