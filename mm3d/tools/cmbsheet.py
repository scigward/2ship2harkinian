"""pictures of 3DS models, whole and mesh by mesh: python cmbsheet.py out.png archive:file ..."""
import sys, numpy as np, mm3d, cmb, rast, flexskin as FX
from PIL import Image, ImageDraw
rast.CULL = False
def world(c, ids):
    out = []
    for i in ids:
        md = c.mesh_data[i]; V = np.array([v['pos'] for v in md['verts']], float); UV = np.array([v['uv'][:2] for v in md['verts']], float); tex = rast.tex_of(c, md)
        for t in md['tris']: P = V[t]; N = np.cross(P[1] - P[0], P[2] - P[0]); out.append((P, UV[t], tex, N / (np.linalg.norm(N) + 1e-9)))
    return out
if __name__ == '__main__':
    d = mm3d.Dump(); ims = []; S = 200
    for a in sys.argv[2:]:
        ar, f = a.split(':'); c = cmb.load(d.archive(ar)[f]); al = list(range(len(c.mesh_data)))
        for ids in [al] + ([[i] for i in al] if len(al) > 1 else []):
            P = np.array([v['pos'] for i in ids for v in c.mesh_data[i]['verts']]); im = Image.new('RGB', (2 * S, S + 14)); im.paste(FX.draw(world(c, ids), (.3, np.pi + .3), (S, S)), (0, 14))
            ImageDraw.Draw(im).text((2, 1), ('%s %s x %d..%d y %d..%d z %d..%d' % (f.split('/')[-1][:-4], 'all' if ids == al else ids[0], *[int(v) for k in range(3) for v in (P[:, k].min(), P[:, k].max())]))[-66:], fill=(255, 255, 0)); ims.append(im)
    n = 4; o = Image.new('RGB', (n * 2 * S, -(-len(ims) // n) * (S + 14)))
    for i, im in enumerate(ims): o.paste(im, (i % n * 2 * S, i // n * (S + 14)))
    o.save(sys.argv[1])
