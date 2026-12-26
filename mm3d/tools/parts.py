"""N64 parts of parts.txt become the 3DS models with the exact materials: parts.py base.o2r out.o2r"""
import os, re, sys, json, struct, zipfile, collections, numpy as np
import mm3d, cmb, model3, n64dl, extcol
import face
NEW = os.environ.get('NEW')   # only what the base file does not have
XML = '<DisplayList Version="0">\n<PipeSync/>\n%s<EndDisplayList/>\n</DisplayList>\n'
def box(p): return np.array([p.min(0), p.max(0)])
class Bones:
    def __init__(self, c): self.inv = [np.linalg.inv(w) for w in c.world]
    def limb_of(self, b): return b
    def local_pos(self, b, v): return (self.inv[b] @ np.append(v['pos'], 1))[:3]
if __name__ == '__main__':
    d = mm3d.Dump(); pack = n64dl.Pack('../testbed/mm.o2r'); C = json.load(open('../out/cmbs.json')); have = set(zipfile.ZipFile(sys.argv[1]).namelist()); new = {}; log = []
    names = collections.defaultdict(list)
    for n in pack.z.namelist(): names[n.rsplit('/', 1)[-1]].append(n)
    text = open('parts.txt').read(); tint = {n: t for t, l in re.findall(r'^tint (\d): (.*)$', text, re.M) for n in l.split()}; const = {n: (int(ch), 3 + (k == 'env')) for ch, k, l in re.findall(r'^const (\d+) (prim|env): (.*)$', text, re.M) for n in l.split()}  # a material value that follows a color of the game
    for line in text.split('\n'):
        if not line.strip() or line[0] == '#' or line[:5] in ('tint ', 'const'): continue
        arc, rest = line.split(':', 1); al = [a for a in C if a.split('/')[-1].split('.')[0] == arc]; files = [(a, p, b) for a in al for p, b in d.archive(a).items()]
        for pair in rest.split():
            dl, want = pair.split('='); more = dl[-1] == '+'; dl = dl.rstrip('+'); dl, _, pick = dl.partition('@');  # name+=model: a second model in the same list
            full = ['extra/' + dl[1:]] if dl[0] == '+' else [n for n in names[dl] if n.startswith(('objects/', 'overlays/'))]  # +name: a model file for the code, no list
            if len(full) != 1: log.append((dl, 'NAME', full)); continue
            full = full[0]; out = 'alt/' + full; ext = [] if dl[0] == '+' else extcol.ext(pack, full); note = 'already' if out in have else ''
            if note and NEW and dl not in os.environ.get('REDO', '').split(): continue
            want, _, hold = want.partition('*'); turn = _ == '*'; want, _, size = want.partition('^')  # *: the texture animation runs, *9: it stands at picture 9, ^2: size, ^x,y,z: place
            want, _, kind = want.partition('!')  # !red: the motion file with this ending
            own = want.endswith('&'); want = want.rstrip('&')  # &: the code gives a matrix for every bone
            want, _, up = want.partition('|')  # |: a flat picture that stands up in the N64 game
            want, _, bone = want.partition('~'); want, _, only = want.partition(':')
            want, _, frame = want.partition('#')
            if want == '-': log.append((dl, 'empty', sorted(ext), note)); new[out] = (XML % '').encode(); continue
            hit = [(a, p, b) for a, p, b in files if p.endswith('/' + want + '.cmb')]
            if not hit: log.append((dl, 'NO MODEL', want, len(files))); continue
            a, p, raw = hit[0]; c = cmb.load(raw); ids = [i for i, m in enumerate(c.mesh_data) if m['tris'] and (not only or str(i) in only.split(','))]
            T = np.array([] if dl[0] == '+' else n64dl.geometry(pack, full)['tris'], float).reshape(-1, 3); T = box(T) if len(T) else None  # None: the game makes the points while it runs
            def three(): return box(np.array([v['pos'] for i in ids for v in c.mesh_data[i]['verts']], float))
            if 'Door' in dl and 'Frame' not in dl and np.ptp(T, 0)[2] > 9000:  # the N64 door stands on its hinge and lies on its back
                for i in ids:
                    for v in c.mesh_data[i]['verts']: x, y, z = v['pos']; v['pos'] = [x + 2700, -z, y]; x, y, z = v['nrm']; v['nrm'] = [x, -z, y]
            stem = re.sub(r'T?$', '', want); loop = [t for a2, f, b in files if f.endswith('.cmab') and re.match(re.escape(stem) + ('T?_' + kind if kind else 'T?(_01)?') + '$|' + re.escape(stem.removesuffix('_model')) + '$', f.rsplit('/', 1)[-1][:-5], re.I) for t in model3.tracks(b) if t[2] or turn or any(e[:4] == 'call' for e in ext)]
            loop = [(m, ch, 1, v) for m, ch, l, v in loop]  # lists run on the clock of the game, a motion that plays once stands still there
            if hold: loop = [(m, ch, l, v[int(hold):int(hold) + 1] * 2) for m, ch, l, v in loop]
            if bone == 'own':  # each part is drawn at its own bone
                for i in ids:
                    for v in c.mesh_data[i]['verts']: v['pos'] = v['loc']
            elif bone:  # the N64 part is drawn at this bone
                w = c.world[int(bone)]
                for i in ids:
                    for v in c.mesh_data[i]['verts']: v['pos'] = list(np.linalg.solve(w, np.append(v['pos'], 1))[:3]); n = w[:3, :3].T @ np.array(v['nrm']); v['nrm'] = list(n / (np.linalg.norm(n) + 1e-9))
            if frame:  # the picture of a texture animation
                b = next(b for a2, f, b in files if f.endswith('/' + want + '.cmab')); m, pics = face.read_cmab(b); c.textures[c.materials[m]['maps'][0]['tex']]['rgba'] = pics[int(frame)]
            if up == 'up':
                for i in ids:
                    for v in c.mesh_data[i]['verts']: x, y, z = v['pos']; v['pos'] = [x, z, y]
            if want == 'w2_ikn_katen_model': c.materials[0]['coords'][1] = dict(scale=[.4924, .9335], rot=0., trans=[-.205, .0225], how=[0, 0, 1, 0])  # the hole of the fire, thrown on the middle of the curtain: 200 units wide
            if size:
                if size.count(',') == 3:  # ^rx,ry,scale,y: how the 3DS code holds it, in this order from the model out
                    rx, ry, big, up = map(float, size.split(',')); rx, ry = rx * np.pi / 32768, ry * np.pi / 32768; turned = np.array([[np.cos(ry), 0, np.sin(ry)], [0, 1, 0], [-np.sin(ry), 0, np.cos(ry)]]) @ np.array([[1, 0, 0], [0, np.cos(rx), -np.sin(rx)], [0, np.sin(rx), np.cos(rx)]]); size = ''
                    for i in ids:
                        for v in c.mesh_data[i]['verts']: v['pos'] = list(turned @ np.array(v['pos']) * big + [0, up, 0]); v['nrm'] = list(turned @ np.array(v['nrm']))
                for i in ids if size else []:
                    for v in c.mesh_data[i]['verts']: v['pos'] = [x + float(t) for x, t in zip(v['pos'], size.split(','))] if ',' in size else [x * float(size) for x in v['pos']]
            S = three(); T = S if T is None else T; s = float(np.linalg.norm(np.ptp(T, 0)) / np.linalg.norm(np.ptp(S, 0))); off = float(abs(S - T).max() / np.ptp(T, 0).max())
            loop += [(m, *const[dl], [0.]) for m in {c.mesh_data[i]['mat'] for i in ids}] if dl in const else []
            data = model3.model(c, raw, ids, loop, new, Bones(c) if own else None); path = 'mm3d/' + full + '_b' * more; new[path + ('@' + pick if pick else '')] = data; new.setdefault(path, data)
            seat = None if 'yukimura' not in arc else next((c & ~1 for a_, c in struct.iter_unpack('<II', pack.read(full)[0x40:]) if a_ >> 24 == 0xDA and c >> 24 == 1), None)  # this smoke turns to the camera, the 3DS drops do not
            if more: new[out] = new[out].replace(b'<EndDisplayList/>', b'<Model Path="%s"/>\n<EndDisplayList/>' % path.encode())
            elif dl[0] != '+': new[out] = (XML % ('<SetGeometryMode G_FOG="1"/>\n<Model Path="%s"%s/>\n' % (path, (' Tint="%s"' % tint[dl] if dl in tint else '') + (' Segment="8"' if pick else ''))) if seat is None else XML % ('<SetGeometryMode G_FOG="1"/>\n<Matrix Path=">0x%08X" Param="G_MTX_PUSH"/>\n<Model Path="%s"%s/>\n<PopMatrix Param="G_MTX_MODELVIEW"/>\n' % (seat, path, (' Tint="%s"' % tint[dl] if dl in tint else '') + (' Segment="8"' if pick else '')))).encode()
            log.append((dl + ('@' + pick if pick else ''), 'ok', want, 'size %.2f off %.2f' % (s, off), 'loops %d' % len(loop), sorted(ext), note))
    json.dump(log, open('../out/parts.json', 'w'), indent=0); print(collections.Counter(x[1] for x in log))
    for x in log:
        if x[1] not in ('ok', 'empty') or x[-1] or x[1] == 'ok' and (x[5] or float(x[3].split()[3]) > .15): print(x)
    with zipfile.ZipFile(sys.argv[2], 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for n, b in new.items(): z.writestr(n, b)
