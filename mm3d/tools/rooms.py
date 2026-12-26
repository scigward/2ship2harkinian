"""3DS rooms -> model files for the 2 Ship fork
usage: rooms.py k n [regex]   writes out/rooms_<k>.o2r"""
import os, re, sys, zipfile
import rooms3ds as R3, cmb, gar, lzs, model3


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


def extras(scene, room):
    """(name, data) of the files that a scene archive has for a room"""
    global GARS
    r = R3.dump().r; name = '%s_info.gar' % scene
    if 'GARS' not in globals(): GARS = {p.split('/')[-1]: (o, s) for p, o, s in r.walk() if p.lower().startswith('/scene') and p.endswith('.gar')}
    if name not in GARS: return []
    b = r.read(*GARS[name]); b = lzs.decompress(b) if b[:3] == b'LzS' else b
    return [(n, b[fo:fo + sz]) for n, fo, sz in gar.parse(b)[1] if n.replace('\\', '/').upper().startswith('ROOM%d/' % room)]


def anims(scene, room, water=False):
    """the texture and color animations of a room, or of its water"""
    # the "rewater" ones belong to the turned water of the Great Bay Temple; 7200 frames are the light of three days, and rooms have no start time for motions that play once
    return [(m, ch, 2 if len(v) == 7201 else loop or 1, v) for n, d in extras(scene, room) if n.endswith('.cmab') and 'rewater' not in n and n.endswith('_w.cmab') == water for m, ch, loop, v in model3.tracks(d)]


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
            A = R3.dump().archive('zelda2_sea_bs_object'); at = 0, 0, 0; raw = A['model/seaboss_base_01.cmb']; mv = model3.tracks(A['misc/seaboss_base_01.cmab'])
        if raw:
            c = moved(cmb.load(raw), at)
            files['mm3d/scenes/%s/%s_more' % (scene.upper(), room)] = model3.model(c, raw, range(len(c.mesh_data)), mv, files)
    with zipfile.ZipFile(os.environ.get('ROOMS', '../out') + '/rooms_%d.o2r' % k, 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for a, d in files.items(): z.writestr(a, d)
    print(len(names), 'rooms', len(files), 'files')
