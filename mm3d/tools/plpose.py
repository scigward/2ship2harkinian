"""Link as the game draws him (3DS skin on the N64 limbs) beside the true 3DS clip, frame by frame"""
import os, sys, pickle
os.environ['OMP_NUM_THREADS'] = '1'
import numpy as np, linkrig as LR, native_view as NV, native_match as NM, csab5, skel, plcmp, rast
from PIL import Image, ImageDraw
REMAP = {0: 1, 2: 1, 9: 20}

def rig(pack, S, d):
    c = LR.load(); LR.smooth_face(c)
    F = LR.LinkRig(pack, S, c, LR.OBJ, anim=pickle.load(open('../out/link_rig.pkl', 'rb'))['pose']); F.refine_head(); return F

def affine(F):
    """limb -> 4x4 from the 3DS rest pose into the limb's own frame, as the skin is stored in the mod"""
    W0 = np.eye(4); W0[:3, :3] = F.s * F.R; W0[:3, 3] = F.t; out = {}
    for l in F.Rx:
        if l in REMAP or l not in F.map: continue
        R, sc = F._xf(l); T = np.eye(4); T[:3, :3] = sc * R; T[:3, 3] = F.M[l][:3, 3] - sc * R @ F.J[F.anchor(l)]
        out[l] = np.linalg.inv(F.M[l]) @ T @ W0
    return out

def bones(F, B, M):
    """limb matrices -> matrix per 3DS bone that moves a rest pose point like the game does"""
    out = np.tile(np.eye(4), (len(F.c.bones), 1, 1))
    for b in range(len(out)):
        l = F.limb_of(b); l = REMAP.get(l, l)
        if l in B: out[b] = M[l] @ B[l]
    return out @ np.array(F.c.world)          # posed() multiplies with the inverse again

def strip(items, path, size=(170, 200), views=(.6,)):
    """items: (title, [list of triangle worlds])"""
    ims = []
    for t, ws in items:
        box = [x for w in ws for x in w]
        for w in ws: pass
        im = Image.new('RGB', (size[0] * len(ws) * len(views), size[1] + 14))
        for i, w in enumerate(ws): im.paste(NV.draw(w, views, size, box), (i * size[0] * len(views), 14))
        ImageDraw.Draw(im).text((4, 1), t, fill=(255, 255, 0)); ims.append(im)
    o = Image.new('RGB', (max(i.width for i in ims), sum(i.height for i in ims))); y = 0
    for i in ims: o.paste(i, (0, y)); y += i.height
    o.save(path)

if __name__ == '__main__':
    d, A, pack, S, c, n64 = plcmp.load(); F = rig(pack, S, d); B = affine(F); items = []
    for k in sys.argv[2:]:
        form, name = k.split('/'); L = NM.n64_world(S, skel.read_anim(pack, n64[name])); W = csab5.world(c.bones, csab5.load(A['%s/anim/%s.csab' % (form, name)]))
        t = np.linspace(0, 1, 7)
        items.append((k + '  now (N64 motion, %d)' % len(L), [NV.posed(F.c, bones(F, B, L[int(round(x * (len(L) - 1)))])) for x in t]))
        items.append((k + '  3DS motion (%d)' % len(W), [NV.posed(F.c, W[int(round(x * (len(W) - 1)))]) for x in t]))
    strip(items, sys.argv[1])
