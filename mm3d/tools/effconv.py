"""3DS effect pictures as cards with the color rules of the 3DS effect code: python effconv.py out.o2r. The numbers come from the sprite tables behind 0x66bfb8 in code.bin"""
import sys, zipfile, numpy as np
import mm3d, cmb, model3, n64
from effsheet import ctxb
K = 'objects/gameplay_keep/'; ONE, SA, ISA = 1, 0x302, 0x303
P, E = 'uConst[0].rgb', 'uConst[1].rgb'; glow = lambda t: 'float4(saturate(%s * %s + %s * saturate(%s * 4.0)), 1.0)' % (P, t, E, t)
D = 'abs(%s - %s)' % (P, E); GLOW = 'float4(saturate(%s * t.rgb + %s * saturate(t.rgb * 4.0)), 1.0)'
RULE = dict(spark=(GLOW % (D, E), ONE), shock=(GLOW % ('1.0', E), ONE), foam=('float4(saturate(%s * t.a + %s), t.a)' % (D, E), ISA), glow=(glow('t.rgb'), ONE), glowa=(glow('t.aaa'), ONE), mist=('float4(saturate(%s * t.a + %s), t.a)' % (P, E), ISA), hit=('float4(saturate(t.rgb * %s * 2.0), 1.0)' % P, ONE), plain=('float4(t.rgb, 1.0)', ONE), light=('float4(t.rgb * %s, 1.0)' % E, ONE), rain=('float4(t.rgb * %s, 1.0)' % P, ONE), leaf=('t', ISA))
A = mm3d.Dump().archive('zelda2_keep'); find = lambda n: next(A[k] for k in A if k.endswith('/' + n)); files = {}; BASE = find('g_spark_model.cmb')


SHADER = model3.shader


def sheet(n):
    a = ctxb(find(n + '.ctxb'))[0]
    if n == 'soft_splash': a = np.dstack([np.full(a.shape[:2] + (3,), 255), a[..., 3]])
    return a[::-1]
def cell(a, i, cols, rows): h, w = a.shape[0] // rows, a.shape[1] // cols; r, c = divmod(i, cols); return a[r * h:r * h + h, c * w:c * w + w]


def card(path, rule, w, h, y=0., tex=None, uv=(1., 1.), steps=None, flat=False, colors=None, tip=False):
    """one rectangle, y: height of its middle. tex: a fixed picture, else the one of segment 8. steps: picture place on the sheet for each 3DS frame"""
    c = cmb.load(BASE); mat = c.materials[0]; text, dst = RULE[rule]; mat.update(blend=1, bsrc=SA, bdst=dst, dwrite=0); mat['maps'][0].update(wrap_s=33071, wrap_t=33071)
    c.textures[0].update(dict(rgba=tex) if tex is not None else dict(seg=0x08000000)); raw = bytearray(BASE); raw[mat['start']] = 0; raw[mat['start'] + 4] = 2      # unlit, seen from both sides
    for v in c.mesh_data[0]['verts']:
        s, t = v['uv']; s = .5 if tip and t else s; x, q = (s - .5) * w, (.5 - t) * h + y; v['pos'] = np.array([x, 0, -q] if flat else [x, q, 0]); v['uv'] = [s * uv[0], t * uv[1]]
    src = 'float4 PSMain(V2P i) : SV_Target {\nfloat4 t = uTex0.Sample(uSmp0, Uv(0, i.uv));\nreturn Finish(%s, i.depth);\n}\n' % text; model3.shader = lambda *a: (src, np.ones((3, 256)), [1., 1.])
    an = [(0, 32 + 4 * k + i, 1, [x[i], x[i]]) for k, x in enumerate(colors) for i in range(3)] if colors else [(0, 32, 3, [0.]), (0, 36, 4, [0.])]
    if steps: an += [(0, i, 0, [s[i] for s in steps] + [steps[-1][i]]) for i in (0, 1)]
    files[path] = model3.model(c, bytes(raw), [0], an, files)
def lst(name, *a, turn=False, tint=2, **k):
    """turn: the N64 list faces the camera by itself"""
    p = 'mm3d/effects/' + name; card(p, *a, **k); m = ['<Model Path="%s" Tint="%d"/>' % (p, tint)]
    if turn: m = ['<Matrix Path=">0x01000000" Param="G_MTX_PUSH"/>'] + m + ['<PopMatrix Param="G_MTX_MODELVIEW"/>']
    files['alt/%s%s%s' % (K, name, '' if '_DL_' in name else 'DL')] = n64.dl_xml(m + ['<EndDisplayList/>'])
def pics(fmt, n, s, cols, rows, pick):
    for i in range(n): files['alt/%s%s' % (K, fmt % (i + 1))] = n64.otex(cell(s, pick(i), cols, rows), 'rgba32')
def ring(n):
    """the whole picture of a quarter, or of the half in soft_ripple"""
    q = sheet(n)[::-1]; q = np.concatenate([q, q[::-1]]); return q if q.shape[0] == q.shape[1] else np.concatenate([q, q[:, ::-1]], 1)


odd = lambda i: 2 * i + 1      # 16 pictures at 30 steps a second, the N64 code counts 8 at 20
gray = lambda a: np.dstack([a[..., :3], a[..., :1]])      # the N64 lists that also use these pictures read the brightness as alpha
pics('gEffDust%dTex', 8, sheet('soft_smoke'), 4, 4, odd); lst('gEffDust', 'mist', 40, 40)
pics('gEffWaterSplash%dTex', 8, sheet('soft_splash'), 8, 2, odd); lst('gEffWaterSplash', 'glowa', 32, 32, 16)
pics('gEffEnemyDeathFlame%dTex', 10, gray(sheet('soft_vanish')), 8, 2, lambda i: round(i * 15 / 9)); lst('gEffEnemyDeathFlame', 'glow', 32, 64, turn=True)
pics('gElectricSpark%dTex', 4, gray(sheet('soft_spark')), 4, 1, int); lst('gEffSpark', 'glow', 30, 30)
pics('gEffFireFootprint%dTex', 8, sheet('soft_magma_fire'), 4, 2, int); lst('gEffFireFootprint', 'mist', 32, 32)
pics('gEffLightning%dTex', 8, gray(sheet('soft_thunder')), 8, 1, int); lst('gEffLightning', 'glow', 32, 96, -48, colors=((1, 1, 1), (200 / 255, 1, 1)))
pics('gEffBubble%dTex', 2, gray(sheet('soft_w_bubble')), 2, 1, int); lst('gEffBubble', 'glow', 16, 16, turn=True)
lst('gEffShockwave', 'glow', 64, 64, tex=ring('soft_blast'), flat=True); lst('gEffWaterRipple', 'glow', 64, 64, tex=ring('soft_ripple'), flat=True)
# lists of other actors that keep their N64 shape and only need the 3DS picture
OT = mm3d.Dump(); load = lambda o, k: ctxb(OT.archive(o)[k])[0][::-1]; puff = lambda a: np.dstack([a] * 4); cloud = gray(load('zelda2_tru', 'tex/tru_smoke.ctxb')); blob = puff(cell(sheet('soft_smoke'), 1, 4, 4)[..., 3]); drop = gray(cell(sheet('soft_w_bubble'), 0, 2, 1))
water = puff(cmb.load(OT.archive('zelda_fishing')['Model/fs_smoke_modelT.cmb']).textures[0]['rgba'][::-1, :, 3])
for n, a in {'gameplay_keep/gEffShockwave': gray(ring('soft_ripple')), 'object_zo/gZoraBubble': drop, 'object_fish/gFishingBubble': drop, 'object_zo/gZoraSplash': blob, 'object_fish/gFishingDustSplash': blob, 'object_fish/gFishingWaterDust': water,
             'object_fish/gFishingRainSplash': gray(load('zelda_fishing', 'tex/fs_rain_sibuki_txt.ctxb')), 'object_boss07/gMajorasMaskFireMask': cloud, 'object_boss02/gTwinmoldDustMask': cloud, 'object_oF1d_map/gGoronSteam': cloud, 'object_boss04/gWartShadow': sheet('shadow_txt')}.items():
    files['alt/objects/%sTex' % n] = n64.otex(np.ascontiguousarray(a), 'rgba32')
at = lambda i: (i % 4 * -.25, i // 4 * -.25)      # a texture matrix moves the picture, not the window
for i in (1, 2, 3): card('mm3d/effects/hit%d' % i, 'hit', 17, 17, tex=sheet('soft_hit%d' % i), uv=(.25, .25), steps=[at(i) for i in range(16)])
card('mm3d/effects/bomb', 'plain', 64, 64, 16, tex=sheet('soft_bomb'), uv=(.25, .125), steps=[at(i) for i in range(16)])      # the 3DS code skips every second row
card('mm3d/effects/rain', 'rain', 4, 64, tex=sheet('g_rain_txt')[::-1], tip=True); card('mm3d/effects/rainring', 'glow', 64, 64, tex=ring('kank_rain_ripple01'), flat=True)      # a drop is a triangle, its point is up after the turn of the game
for i, l in enumerate('abcd'): card('mm3d/effects/storm%d' % i, 'rain', 31, 120, -60, tex=sheet('g_thunder_' + l), uv=(.25, 1.), steps=[(-.25 * k, 0) for k in range(4)])
card('mm3d/effects/glow', 'rain', 1000, 1000, tex=ring('point_light'))
files['alt/%sgameplay_keep_DL_029CF0' % K] = n64.dl_xml(['<Model Path="mm3d/effects/glow" Tint="2"/>', '<EndDisplayList/>'])      # the glow of the seahorse, the egg and the aliens
lst('gLightOrbModel', 'glow', 34, 34, tex=sheet('efc_flash2_modelT_02'))
star = cmb.load(find('mononoke_polygon_model.cmb')).textures[0]['rgba']; star = np.concatenate([star, star[::-1]]); star = np.concatenate([star, star[:, ::-1]], 1)
lst('gSunSparkleModel', 'glow', 30, 30, tex=star); lst('gForestSparkle', 'spark', 32, 32, tex=sheet('acto_huyuchu1')); lst('gSearchLight', 'light', 28, 28, tex=star, tint=3)      # fireworks, sparkles of the woods, lights of the balloon and the guards
lst('gKakeraLeafMiddle', 'leaf', 28, 20, tex=sheet('obj_ha_down_01')); lst('gKakeraLeafTip', 'leaf', 28, 20, tex=sheet('obj_ha_up_01'))      # table at 0x61d3e4
lst('gEffSparkles', 'spark', 28, 28, tex=ring('soft_flash')); lst('gameplay_keep_DL_06A800', 'spark', 123.5, 123.5, tex=ring('soft_pn_kona'))
card('mm3d/effects/icesmoke', 'glow', 3904, 3904, tex=sheet('soft_icesmoke'), uv=(.25, .25), steps=[at(i) for i in range(16)], colors=((60 / 255, 20 / 255, 20 / 255), (1, 1, 1)))
card('mm3d/effects/shock', 'shock', 20, 20, tex=sheet('soft_fg_thunder2'), uv=(.25, .5), steps=[(i % 4 * -.25, i // 4 * -.5) for i in range(8)])
for n in '12': lst('gEffFlash' + n, 'glow', 1000, 1000, tex=sheet('efc_flash_modelT_01'))
for i in (0, 1): lst('gEffEnemyBubble%d' % i, 'foam', 16, 16, tex=cell(sheet('soft_enemy_bubble'), i, 2, 1), turn=True)
import sky3ds
SKY = dict(sky3ds.FILES)
for d, w in (('', 'fine'), ('_dull', 'cloud')):      # the dark weather has the pictures of the cloudy one
    sun = ctxb(SKY[w + '_sun.ctxb'])[0]; flare = ctxb(SKY[w + '_lensflare.ctxb'])[0]
    card('mm3d/effects/sun' + d, 'plain', 100, 100, tex=sun[::-1])
    for i, (x, y, n) in enumerate(((0, 0, 64), (96, 32, 32), (96, 0, 32), (64, 0, 32), (64, 32, 32))): card('mm3d/effects/flare%d' % i + d, 'plain', 100, 100, tex=flare[y:y + n, x:x + n][::-1])
    card('mm3d/effects/flare5' + d, 'plain', 100, 100, tex=np.concatenate([flare[:63:-1], flare[64:]]))      # the ring is one half and its mirror
for i, n in enumerate('kokirisword feathersword kongousword daiyouseisword demonsword dekustick kokirisword arrow dodongo ironnuck garo bossgaro geld hiprope staltula rezsulfos firearrow icearrow ligntarrow bombchu gomes kafai gr gr ikana_king ikana_aide'.split()): files['mm3d/trails/%d' % (i + 1)] = n64.otex(ctxb(find('comm_%s_blure.ctxb' % n if n != 'gr' else 'gr_blure.ctxb'))[0], 'rgba32')      # weapon trails, numbers of the 3DS table
for d, w in (('', 'fn'), ('_dull', 'cl')): raw = SKY['t00_%s_sun.cmb' % w]; c = cmb.load(raw); c.materials[0]['cols'][5] = [255] * 4; model3.shader = SHADER; files['mm3d/effects/suncap' + d] = model3.model(c, raw, range(len(c.mesh_data)), [], files)

N = 'objects/gameplay_keep/gameplay_keep_Tex_014570'; old = zipfile.ZipFile('../testbed/mm.o2r').read(N); files['alt/' + N] = old[:-2048] + sheet('comm_tire_mark')[..., 0].astype('uint8').tobytes()      # track of a rolling Goron, 64 x 32 bytes of brightness

if __name__ == '__main__':
    with zipfile.ZipFile(sys.argv[1], 'w', zipfile.ZIP_DEFLATED) as z:
        for n, b in files.items(): z.writestr(n, b)
    print(len(files), 'files')
