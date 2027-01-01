"""3DS rooms -> model files for the 2 Ship fork
usage: rooms.py k n [regex]   writes out/rooms_<k>.o2r"""
import math, os, re, struct, sys, zipfile
import numpy as np
import rooms3ds as R3, cmb, gar, lzs, model3, n64
from effsheet import ctxb


# where the 3DS game puts the water of a room (numbers from its program code)
WATER = {('z2_ikana', 0): (242.36, -520.04, 3301.08), ('z2_ikana', 2): (-2350.76, -520, 2745.4), ('z2_ikana', 4): (2682.68, -520, 4303.88),
         ('z2_pirate', 9): (2540, -290.4, -120), ('z2_pirate', 10): (2030.08, -400, -88), ('z2_pirate', 11): (1961, -400, -1682), ('z2_pirate', 12): (1529, -400, -18),
         ('z2_20sichitai', 0): (163.2, .04, 560.84), ('z2_20sichitai', 1): (-439.72, .04, 2937.4), ('z2_20sichitai', 3): (2839.36, 0, 3922.68),
         ('z2_20sichitai2', 0): (163.2, .04, 560.84), ('z2_20sichitai2', 1): (-439.72, .04, 2949.24), ('z2_20sichitai2', 3): (2839.36, 0, 3922.68),
         ('z2_lost_woods', 0): (2850.92, 524.8, 0), ('z2_lost_woods', 1): (-1569.52, 524.8, 0)}

# the 3DS game moves the whole room model in these scenes (measured against their floor and walls, see roomshift.py)
MOVE = {'z2_town': (-480, 0, 360), 'z2_ichiba': (400, 0, 0), 'z2_backtown': (20.5, 0, 653.05)}


def moved(c, at):
    for v in {id(v): v for m in c.mesh_data for v in m['verts']}.values(): v['pos'] = [p + o for p, o in zip(v['pos'], at)]
    return c


def archive(scene):
    """(name, data) of the files in a scene archive"""
    global GARS
    r = R3.dump().r; name = '%s_info.gar' % scene
    if 'GARS' not in globals(): GARS = {p.split('/')[-1]: (o, s) for p, o, s in r.walk() if p.lower().startswith('/scene') and p.endswith('.gar')}
    if name not in GARS: return []
    b = r.read(*GARS[name]); b = lzs.decompress(b) if b[:3] == b'LzS' else b
    return [(n, b[fo:fo + sz]) for n, fo, sz in gar.parse(b)[1]]


def extras(scene, room):
    """the files that the archive has for a room"""
    return [(n, d) for n, d in archive(scene) if n.replace('\\', '/').upper().startswith('ROOM%d/' % room)]


def anims(scene, room, water=False):
    """the texture and color animations of a room, or of its water"""
    # the "rewater" ones belong to the turned water of the Great Bay Temple; 7200 frames are the light of three days, and rooms have no start time for motions that play once
    return [(m, ch, 2 if len(v) == 7201 else loop or 1, v) for n, d in extras(scene, room) if n.endswith('.cmab') and 'rewater' not in n and n.endswith('_w.cmab') == water for m, ch, loop, v in model3.tracks(d)]


SURFACE = """float4 PSMain(V2P i) : SV_Target {
float4 t0 = uTex0.Sample(uSmp0, Uv(0, i.uv));
float4 t1 = uTex1.Sample(uSmp1, Uv(1, i.uv));
float3 e = normalize(uEye.xyz - i.world);
float3 n = Bump(normalize(i.normal), uTex2.Sample(uSmp2, Uv(2, i.uv)).xyz * 2.0 - 1.0, true);
float4 light = float4(uAmbient.rgb * uMatAmbient.rgb + Lamps(i.world, n) * uMatDiffuse.rgb, 1.0);
float4 shine = 0.0;
for (int k = 0; k < 2; k++) {
float3 l = uSunDir[k].xyz;
float at = dot(n, normalize(l + e));
light.rgb += uSunColor[k].rgb * uMatDiffuse.rgb * saturate(dot(n, l));
shine.rgb += (uShine[0].rgb * Curve(0.0, at) + uShine[1].rgb * Curve(1.0, at)) * uSunColor[k].rgb;
light.a = shine.a = Curve(2.0, at);
}
float4 c = saturate(t0 * t1 + uConst[0]) * saturate(light);
c = saturate(c * i.color * float4(2.0, 2.0, 2.0, 1.0));
c = saturate(c + saturate(shine)) * uConst[1];
return Finish(c, i.depth);
}
"""


def surface(info, files, box=(-2080, 430, -3600, 4160, 5080), cells=15):
    """the water of Gyorg's room. The 3DS game makes it in its program (0x493ab8), only the pictures and the corner colors are files"""
    V = np.zeros((cells + 1) ** 2, model3.VTX); r = np.arange(cells + 1) / cells; x, z = np.meshgrid(r, r); x, z = x.ravel(), z.ravel()
    V['pos'] = np.stack([box[0] + x * box[3], x * 0 + box[1], box[2] + z * box[4]], 1); V['n'][:, 1] = 127; V['uv'] = np.stack([x, z], 1)
    V['c'] = np.round(np.frombuffer(info['water.vwx'], '<f4', len(V) * 4, 16).reshape(-1, 4) * 255)
    a = (np.arange(cells)[:, None] * (cells + 1) + np.arange(cells)).ravel(); w = cells + 1; I = np.stack([a, a + w, a + 1, a + 1, a + w, a + w + 1], 1).astype('<u4')
    tex = [model3.store(ctxb(info[n + '.ctxb'])[0], files) for n in ('water_surface', 'water_bump')]
    cb = [.57255, .7098, .7098, 1, 1, 1, 1, 1, .38039, .49412, .47059, 0, .49412, .60392, .68628, 0, .094118, .098039, .062745, 0, .86667, .93333, 1, .70588] + [0.] * 20
    for turn, s in (math.radians(100), 6), (-.33161, 12), (0, 9): co, si = s * math.cos(turn), s * math.sin(turn); cb += [co, si, 0, 0, -si, co, 0, 0]
    cb += [0, 0, 1, 0]; at = np.maximum(np.arange(256) / 128, 1e-3)
    # the tables end at half way, so the shine stops with a hard edge
    shine = lambda m: (at < 1) * np.exp((1 - at ** -2) / m ** 2) / (4 * m * m * at ** 4)
    curves = np.array([np.minimum(.85 * shine(.43), 1), shine(1.45), .66 + .22 * (.04 + .96 * np.maximum(1 - at, 0) ** 10)], '<f2')
    steps = 5001; move = [(63, .0026), (71, .0058), (79, .0032)]                     # all three layers are back at the start after 5000 steps
    text = SURFACE.encode(); text += b' ' * (-len(text) % 4)
    d = struct.pack('<4s8I', b'M3D2', 2, 1, 1, len(V), I.size, 3, 3 * steps, len(text)) + b''.join(p.encode().ljust(64, b'\0') for p in tex)
    d += struct.pack('<72f3i6s2B3I', *cb, 0, 0, 1, bytes(6), 1, 0, 5 | 6 << 4, 0, len(text)) + curves.tobytes() + struct.pack('<3I', 0, 0, I.size) + V.tobytes() + I.tobytes()
    d += b''.join(struct.pack('<5I', 0, ch, steps, i * steps, 1) for i, (ch, _) in enumerate(move)) + np.concatenate([np.arange(steps) * v for _, v in move]).astype('<f4').tobytes() + text
    return n64.header(b'OBLB') + struct.pack('<I', len(d)) + d


if __name__ == '__main__':
    k, n = map(int, sys.argv[1:3]); pat = re.compile(sys.argv[3] if len(sys.argv) > 3 else '.'); files = {}
    names = sorted(f for f in R3.files() if re.search(r'_\d+_info\.zsi$', f) and pat.search(f))[k::n]
    for f in names:
        scene, room = re.match(r'(.*)_(\d+)_info', f).groups(); M = R3.models(R3.read(f))
        if len(M) != 1: print(f, len(M), 'models')
        if not M: continue
        raw = M[0][1]; c = moved(cmb.load(raw), MOVE.get(scene.lower(), (0, 0, 0))); mv = anims(scene, int(room)); see = lambda m: bool(c.materials[m['mat']]['blend'])
        for kind in 0, 1:
            d = model3.model(c, raw, [i for i, m in enumerate(c.mesh_data) if see(m) == kind], mv, files)
            if d: files['mm3d/scenes/%s/%s_%s' % (scene.upper(), room, ('opa', 'xlu')[kind])] = d
        at = WATER.get((scene.lower(), int(room))); raw = next((d for n, d in extras(scene, int(room)) if n.endswith('_w.cmb')), None); mv = anims(scene, int(room), True); assert (at is None) == (raw is None), f
        if scene.lower() == 'z2_sea_bs':                      # the platform of Gyorg
            files['mm3d/scenes/%s/0_water' % scene.upper()] = surface({n.split('\\')[-1]: d for n, d in archive(scene)}, files)
            A = R3.dump().archive('zelda2_sea_bs_object'); at = 0, 0, 0; raw = A['model/seaboss_base_01.cmb']; mv = model3.tracks(A['misc/seaboss_base_01.cmab'])
        if raw:
            c = moved(cmb.load(raw), at)
            files['mm3d/scenes/%s/%s_more' % (scene.upper(), room)] = model3.model(c, raw, range(len(c.mesh_data)), mv, files)
    with zipfile.ZipFile(os.environ.get('ROOMS', '../out') + '/rooms_%d.o2r' % k, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for a, d in files.items(): z.writestr(a, d)
    print(len(names), 'rooms', len(files), 'files')
