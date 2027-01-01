"""the pictures of a 3DS texture pack as an extra mod: python texpack.py mod.o2r pack_folder out.o2r [largest side]. Needs ../out/texmap.json of texmap.py"""
import sys, os, io, re, json, struct, zipfile, concurrent.futures as cf
import numpy as np
from PIL import Image
import cmb, n64
from city import names
Image.MAX_IMAGE_PIXELS = None

class Pack:
    """the pictures of a pack by number, found like the 3DS emulators do it: file names, pack.json, new and old numbers"""
    def __init__(self, folder):
        self.at, self.flip = {}, True; files = [os.path.join(d, f) for d, _, fs in os.walk(folder) for f in fs]; plain = {}; more = {}
        for p in files:
            f = os.path.basename(p)
            if f.lower() == 'pack.json': c = json.load(open(p, encoding='utf-8-sig')); self.flip = c.get('options', {}).get('flip_png_files', True); more.update(c.get('textures', {}))
            if not re.fullmatch(r'[^.]+\.(png|dds)', f, re.I) or 'BLOOM' in p: continue      # "name.norm.png" is no color picture, and the bloom one is a trick for the emulator
            plain[f] = p; m = re.match(r'tex1_\d+x\d+_([0-9A-F]+)_\d', f, re.I)
            if m: self.at[int(m[1], 16)] = p
        for n, fs in more.items(): self.at.update((int(n, 16), plain[os.path.basename(f)]) for f in ([fs] if isinstance(fs, str) else fs) if os.path.basename(f) in plain)
    def find(self, *raw): new, old = names(*raw); return self.at.get(new) or self.at.get(old)
    def open(self, p):
        """a picture upside down, as most packs store it"""
        im = Image.open(p).convert('RGBA'); return im if self.flip and p.lower().endswith('.png') else im.transpose(Image.FLIP_TOP_BOTTOM)

def half(im, cover):
    """half the size. The color comes from the seen points, and a cut-out shape keeps its covered area, else thin grass vanishes far away"""
    w, h = max(im.width // 2, 1), max(im.height // 2, 1); a = np.asarray(im).astype(np.float32); k = a[..., 3:] + 1
    small = lambda x: np.asarray(Image.fromarray(x, 'F').resize((w, h), Image.BOX)); a[..., :3] *= k; a = np.stack([small(a[..., i]) for i in range(4)] + [small(k[..., 0])], 2)
    rgb = a[..., :3] / a[..., 4:]; alpha = a[..., 3]
    if cover: alpha = alpha * np.clip(140 / max(np.quantile(alpha, 1 - cover), 1), 1, 4)
    return Image.fromarray(np.clip(np.concatenate([rgb, alpha[..., None]], 2) + .5, 0, 255).astype(np.uint8), 'RGBA')

def dds(im, kind):
    """a DDS file with all smaller sizes, 4 or 8 bits for each pixel"""
    out = b''; n = 0; head = None; H = np.asarray(im.getchannel('A')); cover = (H > 127).mean() if ((H < 32) | (H > 223)).mean() > .8 else None      # a cut-out shape
    while True:
        b = io.BytesIO(); im.save(b, 'DDS', pixel_format=kind); b = b.getvalue(); head = head or bytearray(b[:128]); w, h = im.size
        size = (w + 3) // 4 * ((h + 3) // 4) * (8 if kind == 'DXT1' else 16); assert len(b) == 128 + size, (len(b), w, h, kind); out += b[128:]; n += 1
        if w == h == 1: break
        im = half(im, cover) if kind == 'DXT5' else im.resize((max(w // 2, 1), max(h // 2, 1)), Image.BOX)
    struct.pack_into('<I', head, 28, n); return bytes(head) + out

def plain_file(im):
    d = im.tobytes(); head = bytearray(n64.header(b'OTEX')); struct.pack_into('<I', head, 8, 1); return bytes(head) + struct.pack('<IIIIffI', 1, *im.size, 2, 1, 1, len(d)) + d      # 2: use it as it is

def sheets(pack):
    """the screens that nbconv.py puts together, 4 times larger"""
    import glob, mfl, nbconv
    hits = []
    def big(b, w, h, fmt, old):      # the raw 3DS picture -> its larger one, or the old one stretched
        p = pack.find(b, w, h, fmt); hits.append(p); im = pack.open(p) if p else Image.fromarray(np.ascontiguousarray(old)); return np.asarray(im.resize((w * 4, h * 4), Image.BOX if p else Image.BICUBIC))
    def get(name):
        b = open(max(glob.glob(mfl.U + '**/' + name, recursive=True), key=lambda p: '_en' in p), 'rb').read(); a = mfl.texture(name); n = struct.unpack_from('<I', b, 0x24)[0]; f, t = struct.unpack_from('<2H', b, 0x30); return big(b[0x48:0x48 + n], a.shape[1], a.shape[0], cmb.FMT[t << 16 | f], a)
    out = {}
    for i in (15, 19, 20, 22):
        hits.clear(); a = nbconv.sheet(i, get)
        if any(hits): out[nbconv.SHEETS[i]] = a
    if 'hud' in out: out['hud'] = whole_hud(out['hud'], nbconv.sheet(15))
    hits.clear(); a = nbconv.boss_names(4, lambda b, w: big(b[72:], w, 64, 'ETC1a4', cmb.decode_tex(b[72:], w, 64, 'ETC1a4')[::-1]))
    if any(hits): out['boss_names'] = a
    hits.clear(); a = nbconv.dawns(4, lambda b, w, h: big(b[72:], w, h, 'ETC1', cmb.decode_tex(b[72:], w, h, 'ETC1')[::-1]))
    if any(hits): out['dawns'] = a
    return out

def whole_hud(a, old):
    """some packs leave symbols of the buttons out"""
    hud = Image.fromarray(a); old = Image.fromarray(old.astype(np.uint8))
    for x, y, w, h in (88, 28, 18, 17), (111, 28, 18, 17), (176, 56, 16, 23):
        if np.asarray(hud.crop((x * 4, y * 4, (x + w) * 4, (y + h) * 4)))[..., 3].mean() < 8: hud.paste(old.crop((x, y, x + w, y + h)).resize((w * 4, h * 4), Image.BICUBIC), (x * 4, y * 4))
    b = np.array(hud.crop((25, 526, 65, 582))); b[..., 2] = 0      # the B of "Barrier" in yellow, for a button without its letter
    q = np.asarray(hud.crop((250, 4, 282, 28))).astype(int)
    ink = q[..., :3].mean(2)[q[..., 3] > 200]
    if not (ink.size and ink.min() < 50 and ink.max() > 130): b = Image.fromarray(b).crop(Image.fromarray(b).getbbox()); b = b.resize((round(b.width * 38 / b.height), 38), Image.LANCZOS); hud.alpha_composite(b, (265 - b.width // 2, 0))
    return np.asarray(hud)

def letters(pack):
    """the letters of the message box and of the menus"""
    import tempfile, mfl, nbconv, textmod, text3ds as T
    F = T.files()['/message/ltn16.gzf']; p = pack.find(bytes(F[0x1680:0x9680]), 256, 256, 'A4')
    if not p: return {}
    P = pack.open(p).getchannel('A'); at = {}
    for i in range(struct.unpack_from('<I', F, 0x14)[0]):
        c, _, s, _, u, v = struct.unpack_from('<I3H2B', F, 0x48 + 12 * i)
        if s == 0: at[chr(c)] = u, v      # only the first sheet is in the pack
    def cell(c, a, K=4):
        if c not in at: return np.asarray(Image.fromarray((a * 17).astype(np.uint8)).resize((16 * K, 18 * K), Image.BICUBIC))
        (u, v), k = at[c], P.width // 256; return np.asarray(P.crop((u * 16 * k, v * 18 * k, (u + 1) * 16 * k, (v + 1) * 18 * k)).resize((16 * K, 18 * K), Image.BOX))
    parts = lambda n: np.asarray(Image.fromarray(np.ascontiguousarray(mfl.texture(n))).resize((1024, 512), Image.BICUBIC))
    with tempfile.TemporaryDirectory() as d: t = nbconv.main(d + '/nb.o2r')
    out = {'mm3d/ui/letters': nbconv.letters(t, 4, cell, parts)[0]}; W = textmod.width_table(); L = t.L; names = {int(m[1], 16): n for n in zipfile.ZipFile('../testbed/mm.o2r').namelist() if (m := re.fullmatch(r'nes_font_static/gMsgChar(..)\w+Tex', n))}
    for k, c in textmod.CHARS.items():      # the same places as in textmod.texture, with a border for the wider letters of the pack
        a = L[c][0]; x = np.flatnonzero(a.any(0)); o = max(0, int(W[k - 32] - (x[-1] + 1 - x[0])) // 2); l = min(1, o, x[0]); r = min(x[-1] + 2, 16, x[0] - o + 16)
        q = np.full((128, 128, 4), 255, np.uint8); q[..., 3] = 0; b = cell(c, a, 8)[8:136, (x[0] - l) * 8:r * 8]; q[:, (o - l) * 8:(o - l) * 8 + b.shape[1], 3] = b
        if k in names: out[names[k]] = q
    return out

def convert(job):
    path, old, pack, src, flip, side = job; v = old[8]; w, h = struct.unpack_from('<II', old, 68); a = np.frombuffer(old, np.uint8, offset=92 if v else 80)
    if v: hs, vs = struct.unpack_from('<ff', old, 80); a = a[:round(w * hs) * round(h * vs) * 4].reshape(round(h * vs), round(w * hs), 4)
    else: a = a[:w * h * 4].reshape(h, w, 4)
    im = pack.open(src); plain = a[..., 3].min() == 255
    if plain: im.putalpha(255)
    if not flip: im = im.transpose(Image.FLIP_TOP_BOTTOM)
    s = max(max(im.size) / side, im.width / a.shape[1] / (2 if 'minimap' in path else 4) if path.startswith('mm3d/ui/') else 0)      # the screens have no smaller sizes, more than 4 times gets rough. The small maps are seen smaller
    if s > 1: im = im.resize((round(im.width / s), round(im.height / s)), Image.BOX)
    if path.startswith('objects/mm3d_tex/r'): body = dds(im, 'DXT1' if plain else 'DXT5'); data = n64.header(b'OTEX') + struct.pack('<IIII', 1, a.shape[1], a.shape[0], len(body)) + body
    else: data = plain_file(im)      # also read by the N64 drawing code, so not compressed
    return path, data

if __name__ == '__main__':
    mod, pack, out = sys.argv[1:4]; side = int(sys.argv[4]) if len(sys.argv) > 4 else 4096; pack = Pack(pack); z = zipfile.ZipFile(mod); M = {}
    for k, v in json.load(open('../out/texmap.json')).items():
        for new, old, flip in v:
            p = pack.at.get(int(new, 16)) or pack.at.get(int(old, 16))
            if p: M[k] = p, flip; break
    if not M: sys.exit(3)
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_STORED) as o, cf.ThreadPoolExecutor(6) as E:
        jobs = sorted(M)
        for at in range(0, len(jobs), 48):      # a few at a time, the pictures are large
            for path, data in E.map(convert, [(k, z.read(k), pack, *M[k], side) for k in jobs[at:at + 48]]):
                o.writestr(path if path.startswith('alt/') else 'alt/' + path, data)
            print('%d/%d' % (min(at + 48, len(jobs)), len(jobs) + 1), flush=True)
        for n, a in letters(pack).items(): o.writestr('alt/' + n, plain_file(Image.fromarray(a)))
        for n, a in sheets(pack).items(): o.writestr('alt/mm3d/ui/' + n, plain_file(Image.fromarray(a)))
    print(len(M), 'pictures', os.path.getsize(out) >> 20, 'MB')
