"""Offline picture of a 3DS character in one of its own clips"""
import sys, numpy as np
import mm3d, cmb, csab5, rast
from PIL import Image, ImageDraw


def posed(c, W, meshes=None):
    """triangles of the 3DS model skinned with the bone world matrices W"""
    K = W @ np.linalg.inv(np.array(c.world)); out = []
    for mi, md in enumerate(c.mesh_data):
        if (meshes is not None and mi not in meshes) or not md['tris']: continue
        P, N = [], []
        for v in md['verts']:
            m = sum(w * K[b] for b, w in v['w']) / sum(w for _, w in v['w'])
            P.append((m @ np.append(v['pos'], 1))[:3]); N.append(m[:3, :3] @ np.asarray(v['nrm'], float))
        tex = rast.tex_of(c, md)
        for t in md['tris']:
            n = np.mean([N[i] for i in t], 0)
            out.append((np.array([P[i] for i in t]), np.array([md['verts'][i]['uv'] for i in t]), tex, n / (np.linalg.norm(n) + 1e-9)))
    return out


def draw(world, views=(0,), size=(300, 380), box=None):
    pts = np.concatenate([w[0] for w in (box or world)]); lo, hi = pts.min(0), pts.max(0); ctr = (lo + hi) / 2
    im = Image.new('RGB', (size[0] * len(views), size[1]))
    sc = min((size[1] - 16) / (hi[1] - lo[1]), (size[0] - 16) / max(np.hypot(hi[0] - lo[0], hi[2] - lo[2]), 1))
    for i, a in enumerate(views):
        R = rast.yaw(a)
        tr = [((P - ctr) @ R.T, UV, t, .45 + .55 * max(0., float((R @ n)[2] * .7 + (R @ n)[1] * .4 + .3))) for P, UV, t, n in world]
        im.paste(rast.raster(tr, size, (-size[0] / 2 / sc, -size[1] / 2 / sc, sc)), (i * size[0], 0))
    return im


def sheet(items, cols, path):
    w, h = items[0][1].size; o = Image.new('RGB', (w * cols, (h + 16) * -(-len(items) // cols)))
    for i, (t, im) in enumerate(items):
        x, y = i % cols * w, i // cols * (h + 16); o.paste(im, (x, y + 16)); ImageDraw.Draw(o).text((x + 4, y + 2), t, fill=(255, 255, 0))
    o.save(path)
