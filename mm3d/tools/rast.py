"""tiny textured software renderer (orthographic, z-buffer) to look at fitted characters"""
import numpy as np
from PIL import Image


def yaw(a):
    c, s = np.cos(a), np.sin(a); return np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]])


def tex_of(cm, md):
    import build_mod
    mat = cm.materials[md['mat']]; tm = mat['maps'][0]['tex']
    if tm < 0 or cm.textures[tm]['rgba'] is None: return None
    t = cm.textures[tm]['rgba']
    if mat.get('add'): return build_mod.glow(t)
    if (mat['blend'] or mat['atest']) and not build_mod.solid(cm, mat): return t
    if 'opa' not in cm.textures[tm]: cm.textures[tm]['opa'] = np.concatenate([t[..., :3], np.full(t.shape[:2] + (1,), 255, t.dtype)], 2)
    return cm.textures[tm]['opa']      # the game draws these opaque (build_mod.mesh_state), so their alpha is unused


FLIPV = False
CULL = False      # drop back faces like the console does (the 3DS pieces were built front-face-out)


def raster(tris, size, box):
    """tris: list of (P(3,3) camera space, UV(3,2), tex or None, shade(3,))"""
    W, H = size; img = np.zeros((H, W, 3), np.float32); img[:] = (24, 24, 28); zb = np.full((H, W), -1e18)
    x0, y0, sc = box
    seen = {}
    see = lambda t: seen.setdefault(id(t), t is not None and t[..., 3].min() < 255)
    for P, UV, tex, sh in sorted(tris, key=lambda t: see(t[2])):        # see-through ones last, over what they cover
        pts = np.stack([(P[:, 0] - x0) * sc, H - 1 - (P[:, 1] - y0) * sc], 1)
        mn = np.floor(pts.min(0)).astype(int); mx = np.ceil(pts.max(0)).astype(int)
        mn = np.maximum(mn, 0); mx = np.minimum(mx, [W - 1, H - 1])
        if mx[0] < mn[0] or mx[1] < mn[1]: continue
        xs, ys = np.meshgrid(np.arange(mn[0], mx[0] + 1), np.arange(mn[1], mx[1] + 1))
        a, b, c = pts; d = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(d) < 1e-9 or (CULL and d > 0): continue
        l1 = ((b[1] - c[1]) * (xs - c[0]) + (c[0] - b[0]) * (ys - c[1])) / d
        l2 = ((c[1] - a[1]) * (xs - c[0]) + (a[0] - c[0]) * (ys - c[1])) / d
        l3 = 1 - l1 - l2; m = (l1 >= -1e-4) & (l2 >= -1e-4) & (l3 >= -1e-4)
        if not m.any(): continue
        z = l1 * P[0, 2] + l2 * P[1, 2] + l3 * P[2, 2]; m &= z > zb[ys, xs]
        if not m.any(): continue
        if tex is None: col = np.full(m.shape + (3,), 160.0)
        else:
            u = l1 * UV[0, 0] + l2 * UV[1, 0] + l3 * UV[2, 0]; v = l1 * UV[0, 1] + l2 * UV[1, 1] + l3 * UV[2, 1]
            th, tw = tex.shape[:2]
            tx = np.clip((u % 1.0) * tw, 0, tw - 1).astype(int); ty = np.clip(((1 - v if FLIPV else v) % 1.0) * th, 0, th - 1).astype(int)
            col = tex[ty, tx, :3].astype(np.float32); al = tex[ty, tx, 3] / 255.0
            m &= al > 0.02
            img[ys[m], xs[m]] = img[ys[m], xs[m]] * (1 - al[m, None]) + col[m] * sh * al[m, None]
            m &= al > 0.5; zb[ys[m], xs[m]] = z[m]; continue
        img[ys[m], xs[m]] = col[m] * sh; zb[ys[m], xs[m]] = z[m]
    return Image.fromarray(np.clip(img, 0, 255).astype(np.uint8))


def render_rig(rig, M, views=(0, np.pi / 2, np.pi), size=(420, 520), limbs=None):
    """fitted 3DS pieces in the pose M (list of limb matrices); one picture per yaw"""
    world = []
    for l in sorted(rig.piece):
        if l not in rig.map or (limbs is not None and l not in limbs): continue
        cm = rig.limb_cmb(l)
        for md in cm.mesh_data:
            tex = tex_of(cm, md)
            for t in md['tris']:
                P = np.array([M[l][:3, :3] @ md['verts'][i]['pos'] + M[l][:3, 3] for i in t])
                N = np.array([M[l][:3, :3] @ np.asarray(md['verts'][i]['nrm'], float) for i in t]).mean(0)
                UV = np.array([[md['verts'][i]['uv'][0], md['verts'][i]['uv'][1]] for i in t])
                world.append((P, UV, tex, N / (np.linalg.norm(N) + 1e-9)))
    allp = np.concatenate([w[0] for w in world]); lo, hi = allp.min(0), allp.max(0)
    ctr = (lo + hi) / 2; imgs = []
    for a in views:
        R = yaw(a); tr = []
        for P, UV, tex, N in world:
            Q = (P - ctr) @ R.T; n = R @ N
            tr.append((Q, UV, tex, 0.45 + 0.55 * max(0.0, float(n[2] * 0.7 + n[1] * 0.4 + 0.3))))
        h = hi[1] - lo[1]; sc = (size[1] - 20) / h
        imgs.append(raster(tr, size, (-size[0] / 2 / sc, -h / 2, sc)))
    out = Image.new('RGB', (size[0] * len(imgs), size[1]))
    for i, im in enumerate(imgs): out.paste(im, (i * size[0], 0))
    return out


def render_n64(rig, M, views=(0, np.pi / 2, np.pi), size=(420, 520), pack=None):
    """the original N64 limb geometry in the pose M, flat shaded, same framing as render_rig.
    With pack, flex lists put each vertex in the matrix it loads (skel.limb_geometry)"""
    world = []
    import skel
    geo = skel.limb_geometry(pack, rig.S, M) if pack is not None else None
    for l, (wt, lt) in (geo or rig.geo).items():
        for t in (wt if geo is not None else lt):
            P = t if geo is not None else (M[l][:3, :3] @ t.T).T + M[l][:3, 3]
            n = np.cross(P[1] - P[0], P[2] - P[0]); world.append((P, n / (np.linalg.norm(n) + 1e-9)))
    allp = np.concatenate([w[0] for w in world]); lo, hi = allp.min(0), allp.max(0); ctr = (lo + hi) / 2; imgs = []
    for a in views:
        R = yaw(a); tr = []
        for P, N in world:
            Q = (P - ctr) @ R.T; n = R @ N
            tr.append((Q, np.zeros((3, 2)), None, 0.45 + 0.55 * abs(float(n[2] * 0.7 + n[1] * 0.4 + 0.3))))
        h = hi[1] - lo[1]; sc = (size[1] - 20) / h; imgs.append(raster(tr, size, (-size[0] / 2 / sc, -h / 2, sc)))
    out = Image.new('RGB', (size[0] * len(imgs), size[1]))
    for i, im in enumerate(imgs): out.paste(im, (i * size[0], 0))
    return out
