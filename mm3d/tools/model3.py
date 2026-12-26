"""3DS model -> the model file of the 2 Ship fork (gSPModel): the material rules stay as they are, as shader text"""
import struct, math, re, hashlib
import numpy as np
import n64, fresnel
T, FRAGP, FRAGS, K, PREV, BUF, V = (0x84C0, 0x84C1, 0x84C2), 0x6210, 0x6211, 0x8576, 0x8578, 0x8579, 0x8577
NAME = {T[0]: 't0', T[1]: 't1', T[2]: 't2', FRAGP: 'light', FRAGS: 'shine', PREV: 'c', BUF: 'last', V: 'i.color'}
CH = {0x8580: 'r', 0x8583: 'r', 0x8581: 'g', 0x8584: 'g', 0x8582: 'b', 0x8585: 'b', 0x302: 'a', 0x303: 'a'}; INV = (0x301, 0x303, 0x8583, 0x8584, 0x8585)
OPS = {0x1E01: (1, '{0}'), 0x2100: (2, '{0} * {1}'), 0x104: (2, '{0} + {1}'), 0x8574: (2, '{0} + {1} - 0.5'), 0x8575: (3, 'lerp({1}, {0}, {2})'), 0x84E7: (2, '{0} - {1}'), 0x6401: (3, '{0} * {1} + {2}'), 0x6402: (3, 'min({0} + {1}, 1.0) * {2}')}
BLEND = {0: 1, 1: 2, 0x300: 3, 0x301: 4, 0x302: 5, 0x303: 6, 0x306: 9, 0x307: 10}; WRAP = {33071: 1, 0x2900: 1, 33648: 2, 10497: 0}
VTX = np.dtype([('pos', '<f4', 3), ('n', 'i1', 4), ('c', 'u1', 4), ('uv', '<f4', 2)])


def stages(c, mat):
    """the color stages as shader lines; c is the color so far, last the color buffer"""
    out = []
    for j in mat['stage_idx'][:mat['stages']]:
        st = c.combiner[j]; b = [NAME[x] for x in st['buf']]; k = 'uConst[%d]' % st['const']
        if b != ['last', 'last']: out.append('last = float4(%s.rgb, %s.a);' % tuple(b))
        def arg(x, o, alpha):
            q = k if x == K else NAME[x]; q += '.' + (CH.get(o, 'a') if alpha else CH[o] + CH[o] + CH[o] if o in CH else 'rgb'); return '(1.0 - %s)' % q if o in INV else q
        r = []
        for part, (src, op, comb, scale) in enumerate(((st['src_rgb'], st['op_rgb'], st['comb'][0], st['scale'][0]), (st['src_a'], st['op_a'], st['comb'][1], st['scale'][1]))):
            n, rule = OPS[comb]; e = rule.format(*[arg(x, o, part) for x, o in zip(src[:n], op)]); r.append('saturate(%s)' % (e if scale == 1 else '(%s) * %d.0' % (e, scale)))
        out.append('c = float4(%s, %s);' % tuple(r))
    if mat.get('env_seg'): out.append('c.rgb *= uConst[1].rgb;')      # a gray texture of our own that takes the color of the game (charvariant.tint)
    return out


def game(c, mat):
    """(constant, segment, track) of a material whose color the game sets, see nativeall.tint. The 3DS file has one constant for that color"""
    if mat.get('env_seg'): return 1, mat['env_seg'], 4
    if not mat.get('tint'): return None
    k = next(int(m[1]) for x in stages(c, mat) for m in [re.search(r'uConst\[(\d)\]\.rgb', x)] if m and 'uConst[5]' not in x); seg, src, rgb = mat['tint'][:3]
    return k, seg, (4 if src == 'ENVIRONMENT' else 3) if rgb is None else [x / 255 for x in rgb]


def lists(c, by, path, files, frame=None, remap=None, anims=()):
    """display list lines that draw the triangles by[mesh] as model files, one for each color that the game picks in a list of its own"""
    group = {}; out = []
    for m, t in sorted(by.items()): group.setdefault((game(c, c.materials[c.mesh_data[m]['mat']]) or (0, 0))[1], {})[m] = t
    for i, (seg, part) in enumerate(sorted(group.items())):
        d = model(c, c.raw, part, anims, files, frame, remap)
        if d: p = path + ('_%d' % i if i else ''); files[p] = d; out += ['<CallDisplayList Path=">0x%08X"/>' % seg] * bool(seg) + ['<Model Path="%s"/>' % p]
    return out


def shader(c, mat, raw):
    """(pixel shader text, light curves (3, 256), curve scales)"""
    b, o = raw, mat['start']; body = stages(c, mat); used = '\n'.join(body); L = []; curves = np.ones((3, 256)); scale = [1., 1.]
    bump, mode, renorm = struct.unpack_from('<2HI', b, o + 0xDC); bump = bump - 0x84C0 if mode == 0x62C9 else None
    lit = b[o]; fres = fresnel.curve(b, mat); fres = fres if lit else None; need = {i for i in range(3) if re.search(r'\bt%d\b' % i, used)}; light = lit and re.search(r'\blight\b', used); shine = lit and re.search(r'\bshine\b', used)
    if (light or shine) and bump is not None: need.add(bump)
    for i in sorted(need):
        t = mat['maps'][i]['tex']; how = mat['coords'][i]['how'][2]
        if t < 0 or c.textures[t]['rgba'] is None: L.append('float4 t%d = float4(0.0, 0.0, 0.0, 1.0);' % i)
        elif how == 4: L.append('float4 t%d = float4(%s);' % (i, ', '.join('%.4f' % (x / 255) for x in c.textures[t]['rgba'][0, 0])))        # a shadow or light that an object throws: here only its border
        else: L.append('float4 t%d = uTex%d.Sample(uSmp%d, Uv(%d, %s));' % (i, i, i, i, 'Sphere(normalize(i.normal))' if how == 3 else 'i.uv'))
    if light or shine:
        L += ['float3 n = normalize(i.normal);', 'float3 e = normalize(uEye.xyz - i.world);']
        if any(mat['coords'][i]['how'][2] == 3 for i in need): L.sort(key=lambda x: not x.startswith('float3'))
        if bump is not None: L.append('n = Bump(n, t%d.xyz * 2.0 - 1.0, %s);' % (bump, 'true' if renorm & 255 else 'false'))
        L += ['float4 light = float4(uAmbient.rgb * uMatAmbient.rgb + Lamps(i.world, n) * uMatDiffuse.rgb, 1.0);', 'float4 shine = float4(0.0, 0.0, 0.0, 1.0);']
        clamp, d0, d1, g0, g1, refl = b[o + 0xEA:o + 0xF0]; cfg = struct.unpack_from('<I', b, o + 0xE4)[0] & 15; assert not refl; TAB = fresnel.tables(b); term = []
        for q, (on, ok, geo) in enumerate(((d0, cfg != 1, g0), (d1, cfg not in (0, 1, 5), g1))):
            ab, ix, inp, sc = struct.unpack_from('<BbHf', b, o + 0xF0 + 8 * q); at = '1.0'
            if on and ok and ix >= 0: ref = {0x62A0: 'n, normalize(h)', 0x62A1: 'e, normalize(h)', 0x62A2: 'n, e'}[inp]; pos, y = TAB[ix]; curves[q] = y if pos else y[256:]; scale[q] = sc; at = 'Curve(%d.0, dot(%s))' % (q, ref)
            term.append(' * '.join(['uShine[%d].rgb' % q] + ([at] if at != '1.0' else []) + (['geo'] if geo else [])))
        L += ['for (int k = 0; k < 2; k++) {', 'float3 l = uSunDir[k].xyz;', 'float direct = saturate(dot(n, l));', 'light.rgb += uSunColor[k].rgb * uMatDiffuse.rgb * direct;']
        if shine: L += ['float3 h = l + e;', 'float geo = min(direct / max(dot(h, h), 1e-6), 1.0);', 'shine.rgb += (%s) * uSunColor[k].rgb%s;' % (' + '.join(term), ' * sign(direct)' if clamp else '')]
        L += ['}', 'light = saturate(light);', 'shine = saturate(shine);']
        if fres:
            assert fres[2] == 0x62A2; curves[2] = fres[1]; L.append('float opacity = Curve(2.0, dot(n, e));')
            if fres[0] & 1: L.append('light.a = opacity;')
            if fres[0] & 2: L.append('shine.a = opacity;')
    else: L += ['float4 light = 0.0;', 'float4 shine = 0.0;'] if re.search(r'\b(light|shine)\b', used) else []
    L += ['float4 c = 0.0;', 'float4 last = uBuffer;'] + body
    if mat['atest']: L.append({0x204: 'clip(c.a - uMisc.x - 0.0001);', 0x206: 'clip(c.a - uMisc.x);', 0x201: 'clip(uMisc.x - c.a - 0.0001);'}[mat['afunc']])
    return 'float4 PSMain(V2P i) : SV_Target {\n%s\nreturn Finish(c, i.depth);\n}\n' % '\n'.join(L), curves, scale


def matrix(q):
    """texture coordinates: uv -> M @ uv + t"""
    s, t = q['scale']; th = q['rot']; si, co = math.sin(th), math.cos(th)
    return np.array([[s * co, -s * si], [t * si, t * co]]), np.array([s * (.5 * si - .5 * co + .5 - q['trans'][0]), t * (-.5 * si - .5 * co + .5 - q['trans'][1])])


def store(rgba, files):
    rgba = np.clip(np.round(rgba), 0, 255).astype(np.uint8); h, w = rgba.shape[:2]; p = 'objects/mm3d_tex/r' + hashlib.md5(rgba.tobytes() + struct.pack('<HH', h, w)).hexdigest()[:14]
    if p not in files: files[p] = n64.otex(rgba, 'rgba32')
    return p


def track(d, at, frames):
    """one animation track -> its value on every 3DS frame"""
    kind, n = struct.unpack_from('<HH', d, at); key = [struct.unpack_from('<I%df' % (1 if kind != 2 else 3), d, at + 16 + (8 if kind != 2 else 16) * i) for i in range(n)]; assert kind in (1, 2, 3) and all(a[0] <= b[0] for a, b in zip(key, key[1:])), d[at:at + 40].hex()
    out = []
    for f in range(frames + 1):
        j = next((i for i, k in enumerate(key) if f < k[0]), n)
        if j in (0, n) or kind == 3: out.append(key[max(j - 1, 0)][1]); continue
        a, b = key[j - 1], key[j]; ln = b[0] - a[0]; s = (f - a[0]) / ln
        out.append(a[1] + (b[1] - a[1]) * s if kind == 1 else a[1] if ln == 1 else (2 * s**3 - 3 * s**2 + 1) * a[1] + (s**3 - 2 * s**2 + s) * ln * a[3] + (3 * s**2 - 2 * s**3) * b[1] + (s**3 - s**2) * ln * b[2])
    return out


COLOR = {3: 4, 7: 0, 8: 8, 9: 12}      # animation kind -> first float of the material values
def tracks(d):
    """[(material, channel, loops, values)] of a .cmab file"""
    frames, loop = struct.unpack_from('<2I', d, 0x24); out = []
    for m in re.finditer(b'mmad', d):
        m = m.start(); kind, mat, unit = struct.unpack_from('<3I', d, m + 4)
        if kind == 2: print('texture swap not supported, material', mat); continue
        if kind in (1, 5, 6): first, n, at = unit * 5 + {1: 0, 5: 2, 6: 3}[kind], 1 if kind == 5 else 2, 16
        elif kind == 4: first, n, at = 16 + 16 + 4 * unit, 4, 16
        else: first, n, at = 16 + COLOR[kind], 4, 12
        for i, o in enumerate(struct.unpack_from('<%dH' % n, d, m + at)):
            if o and struct.unpack_from('<H', d, m + o + 2)[0]:
                v = track(d, m + o, max(frames, 1)); out.append((mat, first + i, loop, v))
    return out


def rig(F, md, used, remap):
    """(bone, weight of 255) of every used vertex, up to four, and the frames of these bones"""
    W = np.zeros((len(used), 8), 'u1'); frames = {}
    for i, x in enumerate(used):
        acc = {}; v = md['verts'][x]
        for b, w in v['w']:
            l = F.limb_of(b); l = (remap or {}).get(l, l)
            if l is not None: acc[l] = acc.get(l, 0) + w
        top = sorted(acc.items(), key=lambda q: -q[1])[:4]; tot = sum(w for _, w in top)
        if not tot: continue
        q = [int(round(255 * w / tot)) for _, w in top]; q[0] += 255 - sum(q); W[i, :len(top)] = [l for l, _ in top]; W[i, 4:4 + len(top)] = q
        for l, _ in top:
            if l not in frames:
                p = lambda e: np.asarray(F.local_pos(l, dict(v, pos=np.asarray(e, float) * 100)), float); t = p((0, 0, 0)); frames[l] = np.column_stack([(p(e) - t) / 100 for e in np.eye(3)] + [t])
            assert np.abs(frames[l] @ np.append(v['pos'], 1) - F.local_pos(l, v)).max() < .01, ('no straight frame', l)
    return W, frames


def model(c, raw, meshes, anims, files, frame=None, remap=None):
    """the model file of some meshes of a 3DS model. meshes: numbers, or {number: triangles}. frame: what tells the bone of a vertex and its place there"""
    ws = []; bones = {}
    tex = []; text = b''; mats = b''; curves = []; seen = {}; where = {}; scales = {}; first = 0; vs = []; ix = []; ms = []; base = 0; shift = 0
    for mi in meshes:
        md = c.mesh_data[mi]; k = md['mat']; mat = c.materials[k]
        if isinstance(meshes, dict): md = dict(md, tris=meshes[mi])
        if not md['tris']: continue
        if k not in where:
            src, cur, scale = shader(c, mat, raw); src = src.encode(); where[k] = len(where); scales[k] = scale; col = lambda i, s=1.: [x / 255 * s for x in mat['cols'][i][:3]] + [mat['cols'][i][3] / 255]
            if src not in seen: seen[src] = len(text), len(src); text += src
            cb = col(1) + col(2) + col(3, scale[0]) + col(4, scale[1]) + sum((col(5 + i) for i in range(6)), []) + [float(np.clip(x, 0, 1)) for x in struct.unpack_from('<4f', raw, mat['start'] + 0xCC)]; use = []; wrap = b''
            for i in range(3):
                m, q = mat['maps'][i], mat['coords'][i]; M, t = matrix(q); cb += [M[0, 0], M[0, 1], 0, t[0], M[1, 0], M[1, 1], 0, t[1]]; wrap += bytes((WRAP.get(m['wrap_s'], 0), WRAP.get(m['wrap_t'], 0)))
                if m['tex'] >= 0 and b'uTex%d' % i in src:
                    seg = c.textures[m['tex']].get('seg'); p = '>%d' % (seg >> 24) if seg else store(np.asarray(c.textures[m['tex']]['rgba'], float), files)
                    if p not in tex: tex.append(p)
                    use.append(tex.index(p))
                else: use.append(-1)
            off = struct.unpack_from('<b', raw, mat['start'] + 7)[0] if raw[mat['start'] + 5] else 0
            for i in range(6):     # a black factor is a color that the game sets while it runs
                hit = re.search(r'(?:c\.rgb \* uConst\[%d\]\.rgb|\(uConst\[%d\]\.rgb \* \w+\.rgb)\)(?: \* (\d)\.0)?' % (i, i), src.decode())
                if hit and max(cb[16 + 4 * i:19 + 4 * i]) == 0: cb[16 + 4 * i:19 + 4 * i] = [1 / float(hit[1] or 1)] * 3
            cb += [mat['aref'] / 255, 3 * where[k], float(raw[mat['start'] + 2] != 0), off / 65534]; assert len(cb) == 72
            blend = 0 if not mat['blend'] else BLEND[mat['bsrc']] | BLEND[mat['bdst']] << 4 | (struct.unpack_from('<H', raw, mat['start'] + 0x140)[0] == 0x800B) << 8
            mats += struct.pack('<72f3i6s2B3I', *cb, *use, wrap, raw[mat['start'] + 4] in (0, 3), mat['dwrite'], blend, *seen[src]); curves.append(cur)
        used, tri = np.unique(np.array(md['tris']), return_inverse=True); v = [md['verts'][x] for x in used]; o = np.zeros(len(v), VTX); o['pos'] = [x['pos'] for x in v]; nr = np.nan_to_num(np.array([x['nrm'] for x in v], float)); nr /= np.maximum(np.linalg.norm(nr, axis=1, keepdims=True), 1e-6); o['n'][:, :3] = np.round(nr * 127)
        o['c'] = np.clip(np.round(np.array([x['col'] for x in v] if md['vcol'] else [[x / 255 for x in mat['cols'][2]]] * len(v), float) * 255), 0, 255); o['uv'] = [x['uv'] for x in v]
        t = tri.astype('<u4').reshape(-1) + base; ms.append((where[k], shift, t.size)); vs.append(o); ix.append(t); base += len(v); shift += t.size
        if frame: w, fr = rig(frame, md, used, remap); ws.append(w); bones.update(fr)
    if not ms: return None
    tr = b''; val = []
    anims = list(anims)
    for k in where:
        g = game(c, c.materials[k])
        if g: anims += [(k, 32 + 4 * g[0], g[2], [0.])] if isinstance(g[2], int) else [(k, 32 + 4 * g[0] + i, 1, [x, x]) for i, x in enumerate(g[2])]
    for k, ch, loop, v in anims:
        if k in where and 24 <= ch < 32 and loop < 3: v = [x * scales[k][(ch - 24) // 4] for x in v] if ch % 4 != 3 else v     # shine colors
        if k in where: tr += struct.pack('<5I', where[k], ch, len(v), len(val), loop); val += v
    text += b' ' * (-len(text) % 4)
    d = struct.pack('<4s8I', b'M3S2' if frame else b'M3D2', len(tex), len(where), len(ms), base, shift, len(tr) // 20, len(val), len(text)) + b''.join(p.encode().ljust(64, b'\0') for p in tex) + mats + np.array(curves, '<f2').tobytes() + b''.join(struct.pack('<3I', *m) for m in ms) + np.concatenate(vs).tobytes() + np.concatenate(ix).tobytes() + tr + np.array(val, '<f4').tobytes() + text
    if frame: n = max(bones) + 1; d += struct.pack('<I', n) + np.array([bones.get(i, np.zeros((3, 4))) for i in range(n)], '<f4').tobytes() + np.concatenate(ws).tobytes()
    return n64.header(b'OBLB') + struct.pack('<I', len(d)) + d
