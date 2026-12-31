"""Any character on its own 3DS skeleton, for the 2 Ship fork (NativeSkeleton.cpp). Pairs come from native_pair.py (out/npair3.pkl).
python nativeall.py out_dir key ...   -> out_dir/<skeleton>.o2r and a sheet per character: N64 | what the game draws | 3DS clip"""
import struct, sys, os, json, pickle, re
from known import known
import numpy as np
from PIL import Image, ImageDraw
import n64dl, skel, mm3d, cmb, csab5, n64, rast, build_mod as B, flexskin as FX, face as FC, native_match as NM, charmod, charvariant as CV, charmatch as CM
import autovar as AV, autoface as AF, native_view as NV
from nativechar import BoneFrame, quat, pad

SPEC = json.load(open('native_spec.json')) if os.path.exists('native_spec.json') else {}      # per skeleton: what the rules below get wrong


class LimbFrame:
    """what charvariant and autovar ask of a fitted rig, answered from the bone pairs"""

    def __init__(self, S, c, bm, turn):
        self.map = bm; self.c = c; back = {b: l for l, b in sorted(bm.items(), reverse=True)}; self.back = back
        self.near = {}
        for b, q in enumerate(c.bones):
            x = b
            while x >= 0 and x not in back: x = c.bones[x]['parent']
            self.near[b] = back.get(x)
        self.inv = {}
        for l, b in bm.items(): m = np.eye(4); m[:3, :3] = turn[l]; self.inv[l] = np.linalg.inv(c.world[b] @ m)
    def limb_of(self, b): return self.near[b]
    def local_pos(self, l, v): return (self.inv[l] @ np.append(v['pos'], 1))[:3]


# the same motion in the N64 names (English) and in the 3DS file names (Japanese or English)
WORDS = [('walk', 'walk|aruk'), ('run(?!e)|flee', 'run|hasi|hash|nige'), ('idle|wait|stand', 'wait|mat[su]|kihon|stop|default'), ('swim', 'swim|oyog'), ('attack|slash|punch', 'at0|att?a?ck|kir[iu]|kougeki|punch'),
         ('damage|hit|pain', 'dam|dm0|yarare|hit|itai'), ('dead|death|die', 'dead|death|sin[iu]|shin|down'), ('fly|float', 'fly|tob'), ('talk|speak', 'talk|hana|kaiwa'), ('laugh', 'warau|laugh|chukle'),
         ('sit', 'suwa|sit'), ('sleep', 'neru|sleep|inemu'), ('jump|hop|leap', 'jump|jmp|tobi'), ('bow(?!l)', 'ojigi|hajime'), ('dance', 'dance|odor'), ('fall', 'fall|oti|ochi|taore|down'),
         ('plead|beg(?!in)', 'tanom|onegai'), ('shiver|trembl|cower', 'puru|samu|furue|henahena|bibiru'), ('surpris|shock', 'odorok|bikkuri|gaku'), ('cry|sob|tears|weep', 'naku|cry|naki'), ('angry|anger', 'oko|ikari|takaburu'), ('salute', 'keirei')]


def same_name(anim, clip):
    """-1 the names say the same motion, 1 a different one, 0 unknown"""
    a = anim.split('/')[-1].lower(); b = clip.split('/')[-1].lower()
    x = {i for i, w in enumerate(WORDS) if re.search(w[0], a)}; y = {i for i, w in enumerate(WORDS) if re.search(w[1], b)}
    return 0 if not x or not y else -1 if x & y else 1


def accepted(v):
    clip, pos, rot, n6, n3, score = v[0]
    return (pos < .13 or pos < .3 and rot < 45) if abs(n6 - n3) <= 2 else (pos < .06 and rot < 30 or pos < .13 and rot < 22)


EMPTY = set(open('../out/empty_clips.txt').read().split('\n')) if os.path.exists('../out/empty_clips.txt') else set()  # 3DS clips that move no bone


def choose(clips):
    """best pair first, every 3DS clip once. An animation without a clip that fits gets a distance of 9 or more, so it uses the N64 motion"""
    cost = lambda a, q: q[5] + .25 * same_name(a, q[0]) + (0 if q[3] == q[4] else .05 if abs(q[3] - q[4]) <= 2 else .12)
    out = {}; used = set()
    for c, a, i in sorted((cost(a, q), a, i) for a, v in clips.items() for i, q in enumerate(v)):
        q = clips[a][i]
        if q[0] in EMPTY: continue
        if q[4] <= 2 and q[3] > 4 and q[5] > -5: continue                     # a single pose cannot stand for a motion
        if a in out or q[0] in used or q[5] > -5 and same_name(a, q[0]) == 1 and (abs(q[3] - q[4]) > 2 or q[1] > .26): continue
        if not accepted([q]):
            if same_name(a, q[0]) > -1 or not .5 < q[3] / q[4] < 2 or q[1] > .35: continue
            q = (q[0], min(q[1], .12), min(q[2], 20)) + q[3:]              # same name and length: the 3DS version of this motion is only posed differently
        out[a] = [q]; used.add(q[0])
    return {a: out.get(a) or [(v[0][0], v[0][1] + 9) + v[0][2:]] for a, v in clips.items()}


def retarget(c, bm, turn, spread, L, rest, dls=()):
    """the N64 motion on the 3DS skeleton: 3DS bone lengths, N64 turns. rest: local (T, R) of every bone for the ones without a limb"""
    n = len(L); W = np.zeros((n, len(c.bones), 3, 3)); T = np.tile(rest[0], (n, 1, 1)); R = np.zeros_like(W); own = {}
    for l, b in bm.items():
        if b not in own or (l not in dls, spread[l]) < (own[b] not in dls, spread[own[b]]): own[b] = l       # of two limbs in one joint, the one that carries the model moves
    for b, q in enumerate(c.bones):
        p = q['parent']; assert p < b
        if b in own: W[:, b] = NM.unit(L[:, own[b], :3, :3]) @ turn[own[b]].T
        else: W[:, b] = (W[:, p] if p >= 0 else np.eye(3)) @ rest[1][b]
        R[:, b] = W[:, b] if p < 0 else np.swapaxes(W[:, p], -1, -2) @ W[:, b]
    root = [l for l in sorted(bm) if L.shape[1] > l]; T[:, 0] = L[:, root[0], :3, 3]
    if rest[2] is None:                                          # no 3DS clip shows the place of the body: put the joints around the N64 joints
        M = np.zeros((n, len(c.bones), 3))
        for b, q in enumerate(c.bones): M[:, b] = T[:, b] if q['parent'] < 0 else M[:, q['parent']] + np.einsum('fij,fj->fi', W[:, q['parent']], T[:, b])
        T[:, 0] += np.median((L[:, root][:, :, :3, 3] - M[:, [bm[l] for l in root]]).mean(1), 0)
    else: T[:, 0] += rest[2]
    return T, R


FLOAT = {'gWartSkel', 'gGyorgSkel', 'object_ssh_Skel_006470', 'object_st_Skel_005298', 'gameplay_keep_Skel_02F028'}      # never stand on the ground


def ground(pack, S, c, N, T, R, ms):
    """how far the 3DS body has to move up in each frame so that its lowest point is where the N64 one is"""
    n = len(N)
    if not any(c.mesh_data[m]['tris'] for m in ms): return np.zeros(n)
    W = np.zeros((n, len(c.bones), 4, 4)); W[..., 3, 3] = 1; W[..., :3, :3] = R; W[..., :3, 3] = T; low = np.zeros(n)
    for b, q in enumerate(c.bones):
        if q['parent'] >= 0: W[:, b] = W[:, q['parent']] @ W[:, b]
    for f in range(n):
        a = n64_tris(pack, S, N[f]); low[f] = min(t[0][:, 1].min() for t in a) - min(t[0][:, 1].min() for t in NV.posed(c, W[f], ms)) if a else 0
    if n > 6: low = np.convolve(np.pad(low, 2, 'edge'), np.ones(5) / 5, 'valid')      # no jitter when another part becomes the lowest
    return low


def tint(c, name):
    """materials whose color the game sets: spec "tint" {mesh: [segment or 0, "ENVIRONMENT" or "PRIMITIVE", fixed color or null, "gray" or "trim"?]}"""
    for m in SPEC.get(name, {}).get('glow', []): c.materials[m]['glow'] = True
    for m, (seg, src, rgb, *gray) in SPEC.get(name, {}).get('tint', {}).items():
        md = c.mesh_data[int(m)]; mat = dict(c.materials[md['mat']], tint=(seg << 24, src, rgb, *[g for g in gray if g == 'trim'])); c.materials.append(mat)
        if gray != ['gray']: md['mat'] = len(c.materials) - 1; continue
        T = c.textures[mat['maps'][0]['tex']]['rgba']; h, w = T.shape[:2]       # only the gray triangles take the color, the rest keeps its own
        def sat(t): return np.mean([np.ptp(T[int(v[1] % 1 * h) % h, int(v[0] % 1 * w) % w, :3].astype(int)) for v in [np.mean([md['verts'][x]['uv'] for x in t], 0)]])
        part = [t for t in md['tris'] if sat(t) < 25]; assert part and len(part) < len(md['tris']), name
        c.mesh_data.append(dict(md, tris=part, mat=len(c.materials) - 1)); c.meshes.append(dict(c.meshes[int(m)])); md['tris'] = [t for t in md['tris'] if t not in part]


def variants(pack, S, c, F, a, model, name, objdir, files, log):
    """-> (meshes always drawn, [(limb, N64 list, meshes)]); lists the actor draws by itself go to files"""
    skip = {m for m, md in enumerate(c.mesh_data) if not md['tris'] or B.const_only(c, c.materials[md['mat']])}
    skip |= charmod.KEEP.get(name, (set(), set()))[1]
    body = [m for m in range(len(c.mesh_data)) if m not in skip]; swaps = []
    rigid = lambda l, dl, ms: CV.write(F, c, {m: c.mesh_data[m]['tris'] for m in ms}, l, dl, '%s_%s' % (name, dl.split('/')[-1]), objdir, files)
    sp = SPEC.get(name, {}); body = [m for m in body if m not in sp.get('drop', [])]; var = charmod.VARIANTS.get(name) if 'groups' not in sp else None
    if 'groups' in sp or 'lists' in sp:
        for l, dl, ms in sp.get('groups', []): swaps.append((l, (objdir + dl) if dl and '/' not in dl else dl, ms))
        for dl, (l, ms) in sp.get('lists', {}).items(): rigid(l, objdir + dl if '/' not in dl else dl, ms)
        gone = {m for _, _, ms in swaps for m in ms} | {m for _, ms in sp.get('lists', {}).values() for m in ms}
        return [m for m in body if m not in gone], swaps
    if name in charmod.PARTS:
        ex = charmod.PARTS[name]; body = ex['body']
        for n, ids in ex['parts'].items(): files['alt/' + objdir + n] = B.convert(charmod.part_on(pack, c, ids, objdir + n, np.eye(3)), '%s_%s' % (name, n), objdir, files)[0]
        return body, swaps
    if var:
        gone = set(var.get('drop', ()))
        for dl, ms in var.get('fit', {}).items():
            gone |= set(ms)
            if ms: CV.fit(pack, c, ms, objdir + dl, '%s_%s' % (name, dl), objdir, files)
            else: CV.write(F, c, {}, None, objdir + dl, None, objdir, files)
        for dl, (l, ms) in var.get('swap', {}).items(): rigid(l, objdir + dl, ms); gone |= set(ms)
        for m, (twin, segs) in var.get('tint', {}).items(): body += CV.tint(c, m, twin, segs); gone.add(m)
        return [m for m in body if m not in gone], swaps
    if AV.lists(S['path']):
        props = [(fn, CM.sample(CM.m3_tris(cmb.load(a[fn], tex=False)), 600, 1)) for fn in a if fn.endswith('.cmb') and fn != model]
        P = known(('plan', S['path'], name), lambda: AV.plan(pack, F, c, S, props)); gone = set(P['drop'])
        for dl, (l, ms) in P['add'].items(): gone |= set(ms); dl.startswith(objdir) and rigid(l, dl, ms)
        for dl, fn in P['prop'].items():
            if dl.startswith(objdir): cp = cmb.load(a[fn]); CV.fit(pack, cp, [m for m in range(len(cp.mesh_data)) if cp.mesh_data[m]['tris']], dl, '%s_%s' % (name, dl.split('/')[-1]), objdir, files)
        for l in {l for l, _ in P['replace'].values()}:
            m0 = P['default'].get(l); alts = [(dl, m) for dl, (q, m) in P['replace'].items() if q == l and m is not None and m != m0]
            gone |= {m for _, m in alts}
            if m0 is None and alts: log('  limb %d: no own 3DS mesh for the default list, %s left out' % (l, [d.split('/')[-1] for d, _ in alts])); continue
            if alts: gone.add(m0); swaps.append((l, '', [m0])); swaps += [(l, dl, [m]) for dl, m in alts]
        log('  add %s replace %s drop %s N64 stays %s' % ({d.split('/')[-1]: v for d, v in P['add'].items()}, {d.split('/')[-1]: v for d, v in P['replace'].items()}, P['drop'], [d.split('/')[-1] for d in P['keep_n64']]))
        body = [m for m in body if m not in gone]
    return body, swaps


def hidden_groups(c, F, key, body, swaps, log):
    """meshes that sit on limbs the actor can hide get a group of their own"""
    sp = SPEC.get(key.split('/')[-1], {}); out = [(int(l), '', ms) for l, ms in sp.get('hide', {}).items()]; body[:] = [m for m in body if m not in {x for _, _, ms in out for x in ms}]
    hid = {int(l) for l in charmod.HIDE.get(key, {})} - {l for l, _, _ in swaps} - set(sp.get('show', []))       # "show": the 3DS part there is no part of what the game hides
    for m in list(body):
        cnt = {}
        for v in c.mesh_data[m]['verts']:
            for b, w in v['w']: cnt[F.limb_of(b)] = cnt.get(F.limb_of(b), 0) + w
        tot = sum(cnt.values()); on = {l: w for l, w in cnt.items() if l in hid}
        if tot and sum(on.values()) > .6 * tot: body.remove(m); out.append((max(on, key=on.get), '', [m])); log('  mesh %d hides with limb %d' % (m, out[-1][0]))
    return body, out


def fades(pack, S):
    """most materials of the N64 character take the environment alpha: the game fades it in see-through render modes"""
    n = e = 0
    for q in {skel.strip(p) for l in S['limbs'] if l for p in (l.get('dl'), l.get('dl2')) if p}:
        try: b = pack.read(q)
        except KeyError: continue
        for a, c in struct.iter_unpack('<II', b[0x40:len(b) & ~7]):
            if a >> 24 == 0xFC: n += 1; e += 5 in [x & 7 for x in (a >> 12, a >> 9, c >> 12, c >> 9, c >> 21, c >> 3, c >> 18, c)]
    return e * 2 > n


def build(pack, d, r, key, files, log=print):
    obj, name = key.split('/'); objdir = 'objects/%s/' % obj; path = objdir + name
    S = skel.read_skeleton(pack, path); a = d.archive(r['arch']); c = cmb.load(a[r['model']]); r['bm'].update({int(l): b for l, b in SPEC.get(name, {}).get('bones', {}).items()}); r['bm'] = {l: b for l, b in r['bm'].items() if b >= 0}; bm, turn = r['bm'], r['turn']
    for n in r['clips']:                                         # pairs set by hand
        f = SPEC.get(name, {}).get('clips', {}).get(n.split('/')[-1]); v = r['clips'][n][0]
        if f: r['clips'][n] = [(f, .05, 5, v[3], csab5.load(d.archive(f.split(':')[0])[f.split(':')[1]])[0], 0)]
        if n.split('/')[-1] in SPEC.get(name, {}).get('ban', []): r['clips'][n] = [(v[0], v[1] + 9) + v[2:]]
    if SPEC.get(name, {}).get('refit'):                          # the stored turns came from wrong pairs
        from native_turn import turns
        turn = {**turn, **turns(pack, d, S, c, r, [n for n in r['clips'] if accepted(r['clips'][n])])[0]}
    elif SPEC.get(name, {}).get('bones'):
        from native_turn import turns
        new = turns(pack, d, S, c, r, [n for n in r['clips'] if accepted(r['clips'][n])])[0]; turn = {**turn, **{l: new[l] for l in map(int, SPEC[name]['bones']) if l in new}}
    if name in charmod.PREP: c = charmod.PREP[name](c, d, files)[0]
    F = LimbFrame(S, c, bm, turn); model = r['model']
    tint(c, name)
    body, swaps = variants(pack, S, c, F, a, model, name, objdir, files, log)
    body, hid = hidden_groups(c, F, path, body, swaps, log); groups = [(-1, '', body)] + hid + swaps
    during = {}                                                  # group -> the clips that show it, for parts that the 3DS code switches with the animation
    for ms, rx in SPEC.get(name, {}).get('during', []):
        body[:] = [m for m in body if m not in ms]; during[len(groups)] = rx; groups.append((-1, '', ms))
        assert any(re.search(rx, n) for n in r['clips']) and not all(re.search(rx, n) for n in r['clips']), rx
    for dl in SPEC.get(name, {}).get('empty', []): CV.write(F, c, {}, None, objdir + dl, None, objdir, files)      # the actor draws these N64 parts itself, the 3DS body has its own
    if name not in charmod.FACES: AF.drive(pack, c, a, path, objdir, files, log=lambda *x: None)
    for q, seg, names in charmod.FACES.get(name, []): FC.drive(c, a[next(f for f in a if f.endswith('.cmab') and q in f)], seg << 24, names, objdir, files)
    for dl_l in charmod.outside(S, path):                        # the actor also draws this limb list with a matrix of its own
        if skel.strip(S['limbs'][dl_l]['dl']).split('/')[-1] in SPEC.get(name, {}).get('empty', []): continue
        tb = {}
        for m in body if dl_l not in SPEC.get(name, {}).get('show', []) else []:      # shown in the skeleton already
            for t in c.mesh_data[m]['tris']:
                ls = [F.limb_of(max(c.mesh_data[m]['verts'][x]['w'], key=lambda q: q[1])[0]) for x in t]
                if max(set(ls), key=ls.count) == dl_l: tb.setdefault(m, []).append(t)
        if tb or dl_l in SPEC.get(name, {}).get('show', []): CV.write(F, c, tb, dl_l if tb else None, skel.strip(S['limbs'][dl_l]['dl']), '%s_%s' % (name, skel.strip(S['limbs'][dl_l]['dl']).split('/')[-1]), objdir, files)
    BF = BoneFrame(c); skin = FX.Skin('mm3d/%s_skin' % path); gp = []; dye = None
    if name == 'gGreatFairySkel': import fairy; fairy.great(c, a, files)
    if name == 'gStrayFairySkel': import fairy; groups, dye = fairy.groups(c, a, files), fairy.dye
    for i, (l, dl, ms) in enumerate(groups):
        p = 'mm3d/%s_g%d' % (path, i); gp.append((l, ('__OTR__' + dl) if dl else '', '__OTR__' + p))
        files[p] = FX.skin_xml(BF, c, {m: c.mesh_data[m]['tris'] for m in ms}, 'g%d' % i, objdir, files, skin, anims=dye(c, a, i) if dye else ())[0]
    files[skin.path] = skin.blob()
    if fades(pack, S):
        for _, _, p in gp: files[p[7:]] = files[p[7:]].replace(b'<Model ', b'<Model Tint="3" ')

    arcs = {r['arch']: a}; good = {n: v for n, v in r['clips'].items() if accepted(v)}
    def clip(q):
        ar, f = q.split(':'); arcs.setdefault(ar, None); arcs[ar] = arcs[ar] or d.archive(ar); return csab5.load(arcs[ar][f])
    ref = min(good or r['clips'], key=lambda n: r['clips'][n][0][1]); T, R, Sc = csab5.locals_(c.bones, clip(r['clips'][ref][0][0])); gone = abs(Sc[0]).max(-1) < .05      # parts that the 3DS motions hide
    L = NM.n64_world(S, skel.read_anim(pack, ref)); k = min(len(T), len(L)); root = min(bm)
    shift = r.get('off', np.zeros(3)); shift = shift if np.linalg.norm(shift) > .1 * r['H'] else np.zeros(3)   # the 3DS code puts some bodies elsewhere
    if SPEC.get(name, {}).get('place') == 'mesh':                 # no joint pairs to trust: compare the middle of the drawn bodies
        W = csab5.world(c.bones, clip(r['clips'][ref][0][0])); mid = lambda t: np.mean([x[0].mean(0) for x in t], 0); fs = range(0, k, max(1, k // 6))
        shift = np.median([mid(n64_tris(pack, S, L[i])) - mid(NV.posed(c, W[i], body or [m for _, dl, ms in groups if not dl for m in ms])) for i in fs], 0)
    rest = (T[0], R[0], np.median(T[:k, 0] - L[:k, root, :3, 3], 0) + shift if good else None)
    nb, nl = len(c.bones), len(S['limbs']); parent = {k: l for l, ks in NM.limb_children(S).items() for k in ks}
    head = struct.pack('<%di' % nb, *(b['parent'] for b in c.bones))
    for l in range(nl): head += struct.pack('<2i9f', bm.get(l, -1), parent.get(l, -1), *turn.get(l, np.eye(3)).ravel())
    for l, dl, p in gp: head += struct.pack('<i', l) + pad(dl) + pad(p)
    data = b''; recs = []; info = {}
    for n, f in SPEC.get(name, {}).get('blend', {}).items():     # "motion@frames": another 3DS motion when the game starts it with this blend
        good[next((x for x in r['clips'] if x.split('/')[-1] == n.split('@')[0]), '') + '@' + n.split('@')[1]] = [(f, 0, 0)]
    for n in [*r['clips'], *(x for x in good if '@' in x)]:
        real = n in good; T = None; size = b''
        if real:
            T, R, Sc = csab5.locals_(c.bones, clip(good[n][0][0]))
            T[:, 0] += shift
            if not np.allclose(Sc, 1, atol=.02): log('  scaled bones in', good[n][0][0]); size = np.rint(Sc * 4096).astype('<i2').tobytes(); assert abs(Sc).max() < 8
            real = abs(T).max() < 32767                          # one princess clip starts too far away to store
        if not real:
            N = NM.n64_world(S, skel.read_anim(pack, n)); size = np.tile(np.where(gone, 0, 4096)[:, None], (len(N), 1, 3)).astype('<i2').tobytes() if gone.any() else b''; T, R = retarget(c, bm, r.get('copyturn', turn), r['spread'], N, rest, r['dls']); T[:, 0, 1] += ground(pack, S, c, N, T, R, body) if name not in FLOAT else 0
        assert abs(T).max() < 32767, n
        recs.append((n, len(T), sum(1 << g for g in range(len(gp)) if re.search(during.get(g, ''), n)) | (1 << 31 if size else 0), len(data)))
        if '@' not in n: info[n] = (good[n][0][0] if real else None)
        data += np.concatenate([np.rint(quat(R) * 32767), np.rint(T)], -1).astype('<i2').tobytes() + size
    base = 24 + len(head) + 140 * len(recs)
    for n, f, m, o in recs: head += pad('__OTR__' + n) + struct.pack('<3I', f, m, base + o)
    blob = b'SK3D' + struct.pack('<5I', nb, nl, len(gp), len(recs), 0) + head + data
    files['mm3d/' + path] = n64.header(b'OBLB') + struct.pack('<I', len(blob)) + blob
    log('%s: %d bones, %d groups, %d of %d clips are 3DS, %d KB' % (name, nb, len(gp), sum(v is not None for v in info.values()), len(info), len(blob) >> 10))
    return dict(S=S, c=c, groups=groups, blob=blob, info=info, clips=r['clips'], clip=clip)


def read_clip(b, i):
    nb, nl, ng, nc, _ = struct.unpack_from('<5I', b, 4); o = 24 + 4 * nb + 44 * nl + 260 * ng; f, _, at = struct.unpack_from('<3I', b, o + 140 * i + 128)
    v = np.frombuffer(b, '<i2', f * nb * 7, at).reshape(f, nb, 7).astype(float); q = v[..., :4] / np.linalg.norm(v[..., :4], axis=-1, keepdims=True)
    x, y, z, w = np.moveaxis(q, -1, 0); M = np.zeros((f, nb, 4, 4)); M[..., 3, 3] = 1; M[..., :3, 3] = v[..., 4:]
    size = np.frombuffer(b, '<i2', f * nb * 3, at + f * nb * 14).reshape(f, nb, 1, 3) / 4096 if _ >> 31 else 1
    M[..., :3, :3] = size * np.stack([np.stack([1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], -1), np.stack([2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)], -1),
                               np.stack([2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)], -1)], -2)
    for j, p in enumerate(struct.unpack_from('<%di' % nb, b, 24)):
        if p >= 0: M[:, j] = M[:, p] @ M[:, j]
    return M


def n64_tris(pack, S, M):
    out = []
    for l, L in enumerate(S['limbs']):
        if L and L.get('dl') and M[l] is not None:
            try: T = n64dl.geometry(pack, skel.strip(L['dl']))
            except Exception: continue
            P = np.asarray(T['tris'], float).reshape(-1, 3); P = P @ M[l][:3, :3].T + M[l][:3, 3]; col = T.get('col')
            for i, t in enumerate(P.reshape(-1, 3, 3)):
                n = np.cross(t[1] - t[0], t[2] - t[0]); out.append((t, np.zeros((3, 2)), GRAY, n / (np.linalg.norm(n) + 1e-9)))
    return out


GRAY = np.full((1, 1, 4), 170, np.uint8)


def sheet(pack, res, path, most=9, size=(190, 230), pick=None):
    S, c = res['S'], res['c']; shown = [m for l, dl, ms in res['groups'] if not dl for m in ms]; names = list(res['info'])
    use = pick or [names[i] for i in np.unique(np.linspace(0, len(names) - 1, most).astype(int))]; items = []
    for n in use:
        i = names.index(n); W = read_clip(res['blob'], i); A = skel.read_anim(pack, n); f = .35; q = lambda k: int(f * (k - 1))
        w6 = n64_tris(pack, S, skel.pose(S, A, q(A['frames']))); w3 = NV.posed(c, W[q(len(W))], shown); ims = [NV.draw(w6, (0.5,), size, w3), NV.draw(w3, (0.5,), size, w3)]
        v = res['clips'][n][0]; cl = csab5.world(c.bones, res['clip'](v[0])); w9 = NV.posed(c, cl[q(len(cl))], shown); ims.append(NV.draw(w9, (0.5,), size, w9))
        o = Image.new('RGB', (size[0] * 3, size[1])); [o.paste(im, (k * size[0], 0)) for k, im in enumerate(ims)]
        items.append(('%s %s %s %.2f/%.0f' % ('3DS' if res['info'][n] else 'N64 MOTION', re.sub(r'^g|Anim$', '', n.split('/')[-1])[-34:], v[0].split('/')[-1][:-5], v[1], v[2]), o))
    NV.sheet(items, 3, path)


if __name__ == '__main__':
    out = sys.argv[1]; os.makedirs(out, exist_ok=True); R = pickle.load(open(os.environ.get('PAIRS', '../out/npair16.pkl'), 'rb')); [r.update(clips=choose(r['clips'])) for r in R.values() if 'err' not in r]; pack = n64dl.Pack('../testbed/mm.o2r'); d = mm3d.Dump()
    for key in sys.argv[2:]:
        name = key.split('/')[1]; files = {}
        try:
            res = build(pack, d, R[key], key, files); n64.write_o2r('%s/%s.o2r' % (out, name), files)
            pk = json.load(open(os.environ['PICKS']))[name] if os.environ.get('PICKS') else None
            if not os.environ.get('NOSHEET'): sheet(pack, res, '%s/%s.png' % (out, name), pick=pk and [n for n in res['info'] if n.split('/')[-1] in pk])
        except Exception as e:
            import traceback; print('FAILED', key, traceback.format_exc()[-700:], flush=True)
