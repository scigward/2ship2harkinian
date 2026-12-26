"""Build a 2S2H mod archive from the user's MM3D dump.
usage: python build_mod.py manifest.json out.o2r
manifest: [{"dl": [n64 DL paths], "arch": "zelda_tsubo", "model": "model/tubo2_model.cmb",
            "mesh": null | int, "scale": 1.0, "cull": true}]"""
import sys, json, os, re, hashlib
import numpy as np
import cmb, n64, mm3d, n64dl, shine

FMT = 'rgba32'
TEXMAP = {}
TINT = bool(os.environ.get('TINT'))
COMB = ('<SetCombineLERP A0="G_CCMUX_TEXEL0" B0="G_CCMUX_0" C0="G_CCMUX_SHADE" D0="G_CCMUX_0" Aa0="G_ACMUX_%s" Ab0="G_ACMUX_0" Ac0="G_ACMUX_%s" Ad0="G_ACMUX_%s" '
        'A1="G_CCMUX_COMBINED" B1="G_CCMUX_0" C1="G_CCMUX_PRIMITIVE" D1="G_CCMUX_0" Aa1="G_ACMUX_0" Ab1="G_ACMUX_0" Ac1="G_ACMUX_0" Ad1="G_ACMUX_COMBINED"/>')


MAXERR = 6.0   # mean abs colour error (of 255) allowed for a 256 colour palette


def pick_texture(rgba):
    """-> ('ci8', idx, pal) when a 256 colour palette is close enough, else ('rgba32',)"""
    from PIL import Image
    h, w = rgba.shape[:2]
    a = rgba[..., 3]
    if ((a != 0) & (a != 255)).any():
        return ('rgba32',)
    opaque = a == 255
    clear = ~opaque
    keep = 255 if clear.any() else 256
    flat = rgba[..., :3].copy()
    if clear.any():
        flat[clear] = flat[opaque].mean(0) if opaque.any() else 0
    q = Image.fromarray(flat).quantize(colors=keep, method=Image.Quantize.MEDIANCUT, dither=Image.Dither.NONE)
    idx = np.asarray(q).astype(np.uint8).copy()
    pal = np.zeros((256, 4), np.uint8)
    p = np.array(q.getpalette()[:keep * 3], np.uint8).reshape(-1, 3)
    pal[:len(p), :3] = (np.round(p / 255 * 31) / 31 * 255).astype(np.uint8)
    pal[:len(p), 3] = 255
    if clear.any():
        idx[clear] = 255; pal[255] = (0, 0, 0, 0)
    err = np.abs(pal[idx][opaque, :3].astype(int) - rgba[opaque, :3].astype(int)).mean() if opaque.any() else 0
    return ('ci8', idx, pal) if err <= MAXERR else ('rgba32',)


def unit(n):
    n = np.nan_to_num(np.array(n, float))
    l = np.linalg.norm(n)
    return (n / l).tolist() if l > 1e-3 else [0.0, 1.0, 0.0]


V_SRC = 0x8577   # combiner source 'vertex color'


def uses_vcolor(c, mat):
    """does any stage multiply or add the vertex color into the rgb result"""
    for j in mat['stage_idx']:
        if j >= 0:
            st = c.combiner[j]
            if V_SRC in st['src_rgb'][:1 if st['comb'][0] == 0x1E01 else 2]:
                return True
    return False


def bake_scale(c, mesh, target):
    """factor that makes the mean of the baked vertex colors equal to target (the original model's mean),
    capped so the brightest vertex stays at 1"""
    cols = np.array([v['col'][:3] for i, md in enumerate(c.mesh_data) if mesh is None or i == mesh
                     if md['vcol'] and uses_vcolor(c, c.materials[md['mat']]) for v in md['verts']])
    if not len(cols) or cols.mean() < 1e-3:
        return None
    return min(target / cols.mean(), 1.0 / max(np.percentile(cols, 99), 1e-3))


def opacity(c, mat, md):
    """how much of the texture's own alpha the material shows: diffuse alpha, vertex alpha and the constants the stages multiply in"""
    base = mat['cols'][2][3] / 255.0 * np.mean([v['col'][3] for v in md['verts']]); a = 1.0
    val = lambda x, st: base if x == V_SRC else mat['cols'][5 + st['const']][3] / 255.0 if x == 0x8576 else None
    for j in mat['stage_idx'][:mat['stages']]:
        st = c.combiner[j]; op = st['comb'][1]; src = st['src_a'][:OPS.get(op, 3)]; v = [val(x, st) for x in src]
        keep = a if 0x8578 in src else 1.0                 # a stage without the previous result starts again from its textures
        if op in (0x1E01, 0x2100): a = min(1.0, keep * np.prod([x for x in v if x is not None]) * st['scale'][1])
        else: a = keep
    return a


OPS = {0x1E01: 1, 0x2100: 2, 0x0104: 2, 0x8574: 2, 0x84E7: 2, 0x86AE: 2, 0x86AF: 2, 0x8575: 3, 0x6401: 3, 0x6402: 3}


def const_only(c, mat):
    """no stage reads a texture or the vertex color: a quad the 3DS game colors itself (glow cards), nothing to draw here"""
    return not any(x in (0x84C0, 0x84C1, 0x84C2, 0x84C3, V_SRC) for j in mat['stage_idx'] if j >= 0
                   for x in c.combiner[j]['src_rgb'][:OPS.get(c.combiner[j]['comb'][0], 3)])


def glow(rgba):
    """additive texture -> alpha blend: brightness becomes alpha, so black adds nothing and white adds the full color"""
    a = rgba[..., :3].max(-1).astype(np.float32) * rgba[..., 3] / 255.0
    rgb = rgba[..., :3].astype(np.float32) * 255.0 / np.maximum(rgba[..., :3].max(-1, keepdims=True), 1)
    return np.dstack([np.clip(rgb, 0, 255), a]).astype(np.uint8)


def mesh_texture(c, md, files):
    """write the texture of a mesh once; -> (material, texpath, kind, w, h) or None when it has no usable texture"""
    mat = c.materials[md['mat']]
    reflection(c, mat, md, files)
    tm = mat['maps'][0]['tex']
    if tm < 0 or c.textures[tm]['rgba'] is None:
        return None
    tex = c.textures[tm]
    if mat.get('add'): tex = dict(tex, rgba=glow(tex['rgba']))
    h, w = tex['rgba'].shape[:2]
    if tex.get('seg'):                                    # animated by the game through a segment (eyes, mouth): see face.py
        return mat, '>0x%08X' % tex['seg'], FMT, w, h
    th = hashlib.md5(tex['rgba'].tobytes() + bytes([tex['rgba'].shape[0] % 256, tex['rgba'].shape[1] % 256])).hexdigest()[:12]
    if th not in TEXMAP:
        kind = pick_texture(tex['rgba'])
        path = 'objects/mm3d_tex/' + th
        if kind[0] == 'ci8':
            files[path] = n64.otex_ci8(kind[1], h, w); files[path + '_pal'] = n64.otex_pal(kind[2])
        else:
            files[path] = n64.otex(tex['rgba'], FMT)
        TEXMAP[th] = (path, kind[0])
    texpath, tkind = TEXMAP[th]
    return mat, texpath, tkind, w, h


def reflection(c, mat, md, files):
    """write the reflection texture of a material and find its color rule, once"""
    if 'shine' in mat: return
    m = shine.sphere_map(mat); mat['shine'] = None; only = shine.bare(c, mat)
    if only: m = 0                                         # a plain color with a reflection on top (hearts, metal rims)
    if m is None or any(q['tex'] >= 0 and c.textures[q['tex']]['rgba'] is None for q in mat['maps']): return
    vc = np.mean([v['col'][:3] for v in md['verts']], 0) if md['vcol'] else None; r = shine.rule(c, mat, m, vc) if not only else ((('PRIMITIVE', '0', 'SHADE', 'TEXEL1'), ('0', '0', '0', 'COMBINED')), np.array(mat['cols'][2][:3]) / 255, 0, 99)
    if r is None or not any('TEXEL1' in x for x in r[0]) or r[2] > r[3] - 1: return
    a = c.textures[mat['maps'][m]['tex']]['rgba']; h, w = a.shape[:2]; path = 'objects/mm3d_tex/s' + hashlib.md5(a.tobytes() + bytes([h % 256, w % 256])).hexdigest()[:12]
    files[path] = n64.otex(a, 'rgba32'); mat['shine'] = n64.tex_cmds_shine(path, w, h, mat['maps'][m], mat['coords'][m]) + ['<SphereTexel1 On="1"/>'], r


def solid(c, mat):
    """the alpha of the first texture is no transparency here (a shine mask, for example): no stage reads it"""
    return not any(0x84C0 in c.combiner[j]['src_a'][:OPS.get(c.combiner[j]['comb'][1], 3)] for j in mat['stage_idx'][:mat['stages']])


def unlit(c, mat):
    """no stage uses the light or the vertex color: the part glows (eyes, flames)"""
    if mat.get('glow'): return True                        # lit in the 3DS file, but the N64 draws it without light
    live = False
    for j in mat['stage_idx'][:mat['stages']]:
        st = c.combiner[j]; src = st['src_rgb'][:OPS.get(st['comb'][0], 3)]
        live = live and 0x8578 in src or any(x in (V_SRC, 0x6210, 0x6211) for x in src)
    return not live


def light_run(c, mat, others, t):
    """the 3DS color stages with a gray first texture (t) in full light and no shine"""
    lit = np.array(mat['cols'][2]) / 255.0; lit[3] = 1; prev = buf = np.zeros(4)
    for j in mat['stage_idx'][:mat['stages']]:
        st = c.combiner[j]; op = st['comb'][0]; buf = prev if st['buf'][0] == 0x8578 else buf; v = []
        for x, o in zip(st['src_rgb'][:OPS.get(op, 3)], st['op_rgb']):
            w = {0x84C0: np.array([t, t, t, 1.]), V_SRC: lit, 0x8578: prev, 0x8579: buf, 0x6210: lit, 0x6211: np.array([0, 0, 0, 1.]), 0x8576: np.array(mat['cols'][5 + st['const']]) / 255.0}.get(x, np.full(4, others))
            w = w if o in (0x300, 0x301) else np.full(4, w[3]) if o in (0x302, 0x303) else np.full(4, w[{0x8580: 0, 0x8583: 0, 0x8581: 1, 0x8584: 1}.get(o, 2)])
            v.append(1 - w if o in (0x301, 0x303, 0x8583, 0x8584, 0x8585) else w)
        out = {0x1E01: lambda: v[0], 0x2100: lambda: v[0] * v[1], 0x0104: lambda: v[0] + v[1], 0x8574: lambda: v[0] + v[1] - .5, 0x8575: lambda: v[0] * v[2] + v[1] * (1 - v[2]), 0x84E7: lambda: v[0] - v[1],
               0x6401: lambda: v[0] * v[1] + v[2], 0x6402: lambda: np.minimum(v[0] + v[1], 1) * v[2]}.get(op, lambda: v[0])()
        prev = np.clip(out * st['scale'][0], 0, 1); prev[3] = 1
    return prev[:3]


def brightness(c, mat):
    """how much the light on the first texture counts (the other textures black, or white if they are multiplied in); 1 for most: half the light, doubled by a stage"""
    for others in (0., 1.):
        f = (light_run(c, mat, others, .15) - light_run(c, mat, others, .1)) / .05
        if f.max() > .05 and np.ptp(f) < .1: return f         # uneven: a placeholder color that the 3DS game overwrites
    f = np.array(mat['cols'][2][:3]) / 255.0
    for j in mat['stage_idx'][:mat['stages']]: f *= c.combiner[j]['scale'][0]
    return f


def added(c, mat): return light_run(c, mat, 0., 0.)          # a fixed color on top of the texture


def mesh_state(c, mat, md, texpath, tkind, w, h, baked):
    """texture and material commands of one mesh"""
    p = ['<ClearGeometryMode G_CULL_BACK="1"/>'] if mat['two'] else []
    if tkind == 'ci8':
        p += n64.tex_cmds_ci8(texpath, texpath + '_pal', w, h, mat['maps'][0]['wrap_s'], mat['maps'][0]['wrap_t'])
    else:
        p.append('<SetTextureLUT Mode="G_TT_NONE"/>')
        p += n64.tex_cmds(texpath, w, h, FMT, mat['maps'][0]['wrap_s'], mat['maps'][0]['wrap_t'])
    if mat.get('tint') or mat.get('env_seg'):              # the game sets the color, in a segment or before the actor draws (see nativeall.tint)
        seg, src, rgb, *trim = mat.get('tint') or (mat['env_seg'], 'ENVIRONMENT', None)
        if seg: p.append('<CallDisplayList Path=">0x%08X"/>' % seg)
        if rgb: p.append('<SetPrimColor M="0" L="0" R="%d" G="%d" B="%d" A="255"/>' % tuple(rgb))
        if trim:               # the color shows where the texture is see-through, the rest keeps its own
            p.append('<SetPrimColor M="0" L="0" R="255" G="255" B="255" A="255"/>' + COMB.replace('B0="G_CCMUX_0" C0="G_CCMUX_SHADE" D0="G_CCMUX_0"', 'B0="G_CCMUX_%s" C0="G_CCMUX_TEXEL0_ALPHA" D0="G_CCMUX_%s"' % (src, src))
                     .replace('C1="G_CCMUX_PRIMITIVE"', 'C1="G_CCMUX_SHADE"') % ('0', '0', '1'))
        elif mat.get('shine'):     # armor: (texture x color + reflection) x light. The 3DS also dims the reflection by the texture alpha, there is no step left for that
            p += mat['shine'][0] + [COMB.replace('C0="G_CCMUX_SHADE" D0="G_CCMUX_0"', 'C0="G_CCMUX_%s" D0="G_CCMUX_TEXEL1"' % src).replace('C1="G_CCMUX_PRIMITIVE"', 'C1="G_CCMUX_SHADE"') % ('0', '0', '1')]
        else: p.append(COMB.replace('C1="G_CCMUX_PRIMITIVE"', 'C1="G_CCMUX_%s"' % src) % ('0', '0', '1'))
        p.append('<SetRenderMode Mode1="G_RM_FOG_SHADE_A" Mode2="G_RM_AA_ZB_OPA_SURF2"/>')
        return p
    first = len(p)
    p.append('<SetPrimColor M="0" L="0" R="255" G="255" B="255" A="255"/>')
    if TINT:
        p.append('<SetPrimColor M="0" L="0" R="255" G="0" B="255" A="255"/>')
        p.append(COMB.replace('TEXEL0" B0','PRIMITIVE" B0') % ('0', '0', '1'))
        p.append('<SetRenderMode Mode1="G_RM_FOG_SHADE_A" Mode2="G_RM_AA_ZB_OPA_SURF2"/>')
    elif mat['blend'] and not mat['atest']:
        p.append('<SetPrimColor M="0" L="0" R="255" G="255" B="255" A="%d"/>' % round(255 * opacity(c, mat, md)))
        p.append(COMB % (('0', '0', 'PRIMITIVE') if solid(c, mat) else ('TEXEL0', 'SHADE' if baked else 'PRIMITIVE', '0')))
        p.append('<SetRenderMode Mode1="G_RM_FOG_SHADE_A" Mode2="G_RM_AA_ZB_XLU_SURF2"/>')
    elif mat['atest'] and not solid(c, mat):
        p.append(COMB % ('TEXEL0', 'TEXEL0', '0'))
        p.append('<SetRenderMode Mode1="G_RM_FOG_SHADE_A" Mode2="G_RM_AA_ZB_TEX_EDGE2"/>')
        p.append('<SetBlendColor R="0" G="0" B="0" A="127"/>')
    else:
        p.append(COMB % ('0', '0', '1'))
        p.append('<SetRenderMode Mode1="G_RM_FOG_SHADE_A" Mode2="G_RM_AA_ZB_OPA_SURF2"/>')
    f = np.ones(3) if baked or md['vcol'] or unlit(c, mat) else brightness(c, mat); more = f.max() > 1.05
    if more: p[first:] = [x.replace('D1="G_CCMUX_0"', 'D1="G_CCMUX_COMBINED"') for x in p[first:]]
    if abs(f - 1).max() > .05 and f.max() > 0: p[first:] = [x.replace('R="255" G="255" B="255"', 'R="%d" G="%d" B="%d"' % tuple((255 * np.clip(f - 1 if more else f, 0, 1)).round().astype(int))) for x in p[first:]]
    plus = added(c, mat) if not (baked or md['vcol'] or unlit(c, mat)) and abs(f - 1).max() < .05 else np.zeros(3)
    if .04 < plus.max() and plus.min() < .9: p[first:] = [x.replace('A1="G_CCMUX_COMBINED" B1="G_CCMUX_0" C1="G_CCMUX_PRIMITIVE" D1="G_CCMUX_0"', 'A1="G_CCMUX_1" B1="G_CCMUX_0" C1="G_CCMUX_PRIMITIVE" D1="G_CCMUX_COMBINED"').replace('R="255" G="255" B="255"', 'R="%d" G="%d" B="%d"' % tuple((255 * plus).round().astype(int))) for x in p[first:]]
    if mat.get('shine') and not baked and not mat.get('glow') and not TINT:
        cmds, (rule, prim, _, _) = mat['shine']; rule = rule[0], [x.replace('TEXEL0', 'TEXEL2').replace('TEXEL1', 'TEXEL0').replace('TEXEL2', 'TEXEL1') for x in rule[1]]      # the N64 swaps both textures in cycle 2
        col = ' '.join('%s%d="G_CCMUX_%s"' % (n, i, x) for i, r in enumerate(rule) for n, x in zip('ABCD', r)); a = re.search(r'A="(\d+)"/>', ''.join(x for x in p[first:] if 'SetPrimColor' in x)[-12:]).group(1)
        alpha = ' '.join(re.findall(r'A[abcd]\d="\w+"', next(x for x in p[first:] if 'SetCombineLERP' in x)))
        if shine.bare(c, mat): alpha = alpha.replace('TEXEL0', 'TEXEL1')
        p[first:] = [x for x in p[first:] if 'SetCombineLERP' not in x and 'SetPrimColor' not in x]; return p + cmds + ['<SetPrimColor M="0" L="0" R="%d" G="%d" B="%d" A="%s"/>' % (*(255 * prim).round().astype(int), a), '<SetCombineLERP %s %s/>' % (col, alpha)]
    if unlit(c, mat): p[first:] = [x.replace('C0="G_CCMUX_SHADE" D0="G_CCMUX_0"', 'C0="G_CCMUX_0" D0="G_CCMUX_TEXEL0"') for x in p[first:]]
    return p


def convert(c, key, objdir, files, scale=1.0, cull=True, mesh=None, target=None):
    """one cmb -> one XML display list. Textures and vertices go into files under objdir."""
    if scale == 1.0 and cull and mesh is None and target is None:      # with the exact 3DS materials
        import model3
        by = {i: m['tris'] for i, m in enumerate(c.mesh_data)}
        return n64.dl_xml(model3.lists(c, by, 'mm3d/%s%s' % (objdir, key), files) + ['<EndDisplayList/>']), sum(len(m['verts']) for m in c.mesh_data if m['tris'])
    p = ['<PipeSync/>', '<Texture S="65535" T="65535" Level="0" Tile="0" On="1"/>']
    p.append('<ClearGeometryMode G_TEXTURE_GEN="1" G_TEXTURE_GEN_LINEAR="1"/>')
    p.append('<ClearGeometryMode G_CULL_BACK="1" G_CULL_FRONT="1"/>' if not cull else '<SetGeometryMode G_CULL_BACK="1"/>')
    p.append('<SetGeometryMode G_FOG="1"/>')
    k = None if target is None else bake_scale(c, mesh, target)
    p.append('<SetPrimColor M="0" L="0" R="255" G="255" B="255" A="255"/>')
    nv = 0
    for mi, md in enumerate(c.mesh_data):
        if mesh is not None and (mi not in mesh if isinstance(mesh, (set, list)) else mi != mesh):
            continue
        if not md['tris']:
            continue
        got = mesh_texture(c, md, files)
        if got is None:
            continue
        mat, texpath, tkind, w, h = got
        baked = k is not None and md['vcol'] and uses_vcolor(c, mat)
        p.append('<ClearGeometryMode G_LIGHTING="1"/>' if baked else '<SetGeometryMode G_LIGHTING="1"/>')
        verts, groups = [], []
        for tris, used in n64.batch_tris(md['tris']):
            base = len(verts)
            order = sorted(used, key=lambda k: used[k])
            for vi in order:
                v = md['verts'][vi]
                q = dict(pos=[x * scale for x in v['pos']], st=(v['uv'][0] * w * 32, v['uv'][1] * h * 32))
                if baked:
                    q['col'] = [min(x * k, 1.0) for x in v['col'][:3]] + [v['col'][3] if mat['blend'] else 1.0]
                else:
                    q['nrm'] = unit(v['nrm'])
                verts.append(q)
            groups.append((base, len(order), [[used[x] for x in t] for t in tris]))
        vpath = '%smm3d_%s_v%d' % (objdir, key, mi)
        files[vpath] = n64.ovtx(verts)
        nv += len(verts)
        p += mesh_state(c, mat, md, texpath, tkind, w, h, baked)
        for base, n, tris in groups:
            p.append('<LoadVertices Path="%s" Count="%d" VertexBufferIndex="0" VertexOffset="%d"/>' % (vpath, n, base))
            i = 0
            while i + 1 < len(tris):
                a, b = tris[i], tris[i + 1]
                p.append('<Triangles2 V00="%d" V01="%d" V02="%d" Flag0="0" V10="%d" V11="%d" V12="%d" Flag1="0"/>' % (*a, *b))
                i += 2
            if i < len(tris):
                p.append('<Triangle1 V00="%d" V01="%d" V02="%d" Flag0="0"/>' % tuple(tris[i]))
    p.append('<EndDisplayList/>')
    return n64.dl_xml(p), nv


def original_mean(pack, paths):
    """mean vertex-color brightness (0..1) of the original models when they are drawn unlit, else None"""
    rgbs = [n64dl.vertex_bytes(pack, p) for p in paths if p in pack.z.NameToInfo]
    if not rgbs or any(n64dl.is_lit(r) is not False for r in rgbs):
        return None
    return float(np.concatenate(rgbs).mean() / 255)


def build_files(manifest, mm='testbed/mm.o2r', pack=None):
    d = mm3d.Dump()
    pack = pack or n64dl.Pack(mm)
    files, cache, total = {}, {}, 0
    for e in manifest:
        k = (e['arch'], e['model'])
        if k not in cache:
            cache[k] = cmb.load(d.archive(e['arch'])[e['model']])
        first = e['dl'][0]
        objdir = re.match(r'(objects/[^/]+/)', first).group(1)
        key = re.sub(r'\W', '_', e['model'].rsplit('/', 1)[-1][:-4]) + ('' if e.get('mesh') is None else '_m%d' % e['mesh'])
        dl, nv = convert(cache[k], key, objdir, files, e.get('scale', 1.0), e.get('cull', True), e.get('mesh'), original_mean(pack, e['dl']))
        for path in e['dl']:
            files['alt/' + path] = dl
        total += nv
    return files, total


def build(manifest, out, mm='testbed/mm.o2r'):
    files, total = build_files(manifest, mm)
    n64.write_o2r(out, files)
    print(out, os.path.getsize(out), 'bytes,', len(manifest), 'models,', total, 'vertices')


if __name__ == '__main__':
    build(json.load(open(sys.argv[1])), sys.argv[2], *sys.argv[3:4])
