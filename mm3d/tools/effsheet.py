"""the 3DS effect pictures (color left, alpha right) and the N64 ones under them -> out/eff3ds.png, out/effn64.png"""
import struct, re, sys, numpy as np, mm3d, cmb, n64dl
from PIL import Image, ImageDraw
def ctxb(b):
    w, h, f, t = struct.unpack_from('<4H', b, 0x2C); return np.asarray(cmb.decode_tex(b[0x48:], w, h, cmb.FMT[t << 16 | f])), cmb.FMT[t << 16 | f]
if __name__ == '__main__':
    A = mm3d.Dump().archive('zelda2_keep'); K = [k for k in A if k.endswith('.ctxb') and re.search(r'soft|dustA|lens|bomb|kank|efc_flash|point|vanish|shadow', k)]
    W = 6; o = Image.new('RGB', (W * 270, 290 * ((len(K) + W - 1) // W)), (60, 0, 60)); d = ImageDraw.Draw(o)
    for i, k in enumerate(K):
        a, f = ctxb(A[k]); h, w = a.shape[:2]; s = min(128 / w, 256 / h); q = (int(w * s), int(h * s)); x, y = i % W * 270, i // W * 290
        o.paste(Image.fromarray(a[..., :3].astype(np.uint8)).resize(q), (x, y + 14)); o.paste(Image.fromarray(a[..., 3].astype(np.uint8)).resize(q), (x + 132, y + 14)); d.text((x, y + 1), '%s %dx%d %s' % (k.split('/')[-1][:-5], w, h, f), fill=(255, 255, 0))
    o.save('../out/eff3ds.png'); print(o.size, len(K))
