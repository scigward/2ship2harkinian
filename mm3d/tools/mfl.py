"""3DS menu layouts (.mfl) with their texture lists: python mfl.py folder layout prints the tree"""
import struct, sys, os
U = '../out/ui/'
def load(p):
    b = open(p, 'rb').read(); assert b[:4] == b'MFL '
    nn, _, np_, _, na = struct.unpack_from('<5H', b, 0x0A); op, oa, os_ = struct.unpack_from('<3I', b, 0x14)
    S = b[os_:].split(b'\0'); P = []; o = op
    for i in range(np_):
        t, n = struct.unpack_from('<2H', b, o); P.append((t, struct.unpack_from('<%dI' % (n // 4), b, o + 4), b[o + 4:o + 4 + n])); o += 4 + n
    N = [struct.unpack_from('<2I6f5f2fI4B', b, 0x20 + 0x44 * i) for i in range(nn)]
    return dict(name=S[0].decode(), nodes=N, names=[s.decode('latin1') for s in S[1 + np_:1 + np_ + nn]], rest=[s.decode('latin1') for s in S[1 + np_ + nn:]], pieces=P, end=(o, oa, os_), b=b, na=na)
def tree(L):
    def go(i, d):
        n = L['nodes'][i]; k = n[0]; out.append((i, d)); j = i + 1
        for _ in range(0 if k & 0x30 == 0x30 else n[1] >> 16 if k & 0x10 else n[1] & 0xFFFF): j = go(j, d + 1)
        return j
    out = []; i = 0
    while i < len(L['nodes']): i = go(i, 0)
    return out
def ids():
    b = open(U + 'Joker.mfpj', 'rb').read()[0x30:].split(b'\0'); s = [x.decode() for x in b if x.startswith(b'Joker.') and not x.endswith(b'.gar')]
    return [x.split('.')[-1] for x in s]
def textures():
    import glob, cmb; T = {}
    for p in sorted(glob.glob(U + '**/*.mfpk', recursive=True)):
        b = open(p, 'rb').read(); o = 16; k = struct.unpack_from('<H', b, 8)[0]
        for _ in range(k):
            i = struct.unpack_from('<H', b, o + 2)[0]; e = b.index(b'\0', o + 4); T[i & 0x7FFF] = b[o + 4:e].decode(); o = (e + 4) & ~3
    return T
def texture(name):
    import glob, cmb
    b = open(max(sorted(glob.glob(U + '**/' + name, recursive=True)), key=lambda p: '_en' in p), 'rb').read(); w, h, f, t = struct.unpack_from('<4H', b, 0x2C)
    return cmb.decode_tex(b[0x48:], w, h, cmb.FMT[t << 16 | f])[::-1]
def find(name):
    import glob; return load(min(glob.glob(U + '**/' + name + '.mfl', recursive=True)))
def flat(L, x=0, y=0, sx=1, sy=1, col=(255,) * 4, hide=lambda name, node: node[0] & 1 == 0, path=''):
    """the pictures of a layout in drawing order: (path, type, x, y, w, h, u, v, du, dv, texture, color)"""
    out = []; N = L['nodes']; I = ids()
    def go(i, x, y, sx, sy, col, show, path):
        n = N[i]; k = n[0]; x += n[2] * sx; y += n[3] * sy; sx *= n[5]; sy *= n[6]; col = tuple(a * b // 255 for a, b in zip(col, n[16:20])); name = path + '/' + L['names'][i]; show = show and not hide(name, n)
        if k & 0x3F == 0x3F:
            t, w, r = L['pieces'][n[1]]; f = fl4(r)
            if show and t in (3, 4, 6): out.append((name, t, x + f[0] * sx, y + f[1] * sy, f[3] * sx, f[4] * sy) + ((*f[5:9], w[9] >> 16, tuple(a * b // 255 for a, b in zip(col, r[40:44]))) if t == 6 else (0, 0, 0, 0, -1, tuple(a * b // 255 for a, b in zip(col, r[20:24])) if t == 4 else col)))
            return i + 1
        kids = 0 if k & 0x30 == 0x30 else n[1] >> 16 if k & 0x10 else n[1] & 0xFFFF
        if k & 0x10 and not kids and show and I[n[1]] != 'Null': out.extend(flat(find(I[n[1]]), x, y, sx, sy, col, hide, name))
        j = i + 1
        for q in range(kids): j = go(j, x, y, sx, sy, col, show and not (k & 0x10 and q), name)
        return j
    go(0, x, y, sx, sy, col, True, path); return out
def fl4(b): return struct.unpack('<%df' % (len(b) // 4), b)
def draw(items, w=400, h=240, k=2):
    """ponytail: PIL picture for looking, the game draws the same list"""
    from PIL import Image
    im = Image.new('RGBA', (w * k, h * k), (60, 60, 60, 255)); T = textures(); C = {}
    for p, t, x, y, pw, ph, u, v, du, dv, tex, c in reversed(items):
        W, H = max(1, round(abs(pw) * k)), max(1, round(abs(ph) * k))
        if t == 6:
            if tex not in C: C[tex] = Image.fromarray(texture(T[tex]))
            a = C[tex]; tw, th = a.size; box = [u * tw, v * th, (u + du) * tw, (v + dv) * th]; fx, fy = du < 0, dv < 0
            if fx: box[0], box[2] = box[2], box[0]
            if fy: box[1], box[3] = box[3], box[1]
            if box[2] - box[0] < .01: box[2] = box[0] + .01
            if box[3] - box[1] < .01: box[3] = box[1] + .01
            q = a.resize((W, H), Image.BILINEAR, [min(max(b, 0), s) for b, s in zip(box, (tw, th, tw, th))])
            if fx: q = q.transpose(0)
            if fy: q = q.transpose(1)
            q = Image.merge('RGBA', [z.point(lambda s, m=m: s * m // 255) for z, m in zip(q.split(), c)])
        else: q = Image.new('RGBA', (W, H), c if t == 4 else (0, 255, 255, 60))
        o = Image.new('RGBA', im.size); o.paste(q, (round(x * k), round(y * k))); im = Image.alpha_composite(im, o)
    return im
def fl(b): return [round(x, 2) for x in struct.unpack('<%df' % (len(b) // 4), b)]
if __name__ == '__main__':
    L = load(U + sys.argv[1] + '/' + sys.argv[2] + '.mfl'); print(L['name'], len(L['nodes']), 'nodes', len(L['pieces']), 'pieces', L['na'], 'anims', [hex(x) for x in L['end']], L['rest'][:30])
    for i, d in tree(L):
        n = L['nodes'][i]; print('  ' * d, i, hex(n[0]), n[1], L['names'][i] if i < len(L['names']) else '', [round(x, 1) for x in n[2:5]], [round(x, 2) for x in n[5:8]] if n[5:8] != (1, 1, 1) else '', '%02x%02x%02x%02x' % n[16:20] if n[16:20] != (255,) * 4 else '', end=' ')
        if n[0] == 0x3F and n[1] < len(L['pieces']): t, w, r = L['pieces'][n[1]]; print('T%d' % t, fl(r[:36]) + [hex(x) for x in w[9:]])
        else: print()
