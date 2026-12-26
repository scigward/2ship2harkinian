"""Reader for MM3D .cmb models (version 10). Written from the public format notes."""
import struct, math
import numpy as np

DT = {0x1400: ('b', 1), 0x1401: ('B', 1), 0x1402: ('h', 2), 0x1403: ('H', 2), 0x1404: ('i', 4), 0x1405: ('I', 4), 0x1406: ('f', 4)}

SWIZ = (0, 1, 8, 9, 2, 3, 10, 11, 16, 17, 24, 25, 18, 19, 26, 27, 4, 5, 12, 13, 6, 7, 14, 15, 20, 21, 28, 29, 22, 23, 30, 31,
        32, 33, 40, 41, 34, 35, 42, 43, 48, 49, 56, 57, 50, 51, 58, 59, 36, 37, 44, 45, 38, 39, 46, 47, 52, 53, 60, 61, 54, 55, 62, 63)
ETC = ((2, 8), (5, 17), (9, 29), (13, 42), (18, 60), (24, 80), (33, 106), (47, 183))

FMT = {0x14016754: 'RGB8', 0x14016752: 'RGBA8', 0x80346752: 'RGBA5551', 0x83636754: 'RGB565', 0x80336752: 'RGBA4444',
       0x14016758: 'LA8', 0x14016757: 'L8', 0x14016756: 'A8', 0x67606758: 'LA4', 0x67616757: 'L4', 0x67616756: 'A4',
       0x0000675A: 'ETC1', 0x1401675A: 'ETC1', 0x0000675B: 'ETC1a4', 0x1401675B: 'ETC1a4'}


class R:
    def __init__(s, b, p=0): s.b, s.p = b, p
    def u(s, f, n):
        v = struct.unpack_from('<' + f, s.b, s.p); s.p += n; return v[0] if len(v) == 1 else v
    def u8(s): return s.u('B', 1)
    def u16(s): return s.u('H', 2)
    def i16(s): return s.u('h', 2)
    def u32(s): return s.u('I', 4)
    def f32(s): return s.u('f', 4)
    def fl(s, n): return list(s.u('%df' % n, 4 * n)) if n > 1 else [s.f32()]
    def align(s): s.p = (s.p + 3) & ~3


class Attr:
    def __init__(s, r):
        s.start = r.u32(); s.scale = r.f32(); s.dt = r.u16(); s.mode = r.u16(); s.const = r.fl(4)


class Cmb:
    pass


def etc1_block(blk):
    b = blk[::-1]  # 3DS stores each 8 byte block reversed
    diff = (b[3] >> 1) & 1
    flip = b[3] & 1
    if diff:
        c1 = [b[0] >> 3, b[1] >> 3, b[2] >> 3]
        d = [(b[i] & 7) - 8 if (b[i] & 4) else (b[i] & 7) for i in range(3)]
        c2 = [c1[i] + d[i] for i in range(3)]
        c1 = [(c << 3) | (c >> 2) for c in c1]
        c2 = [(max(0, min(31, c)) << 3) | (max(0, min(31, c)) >> 2) for c in c2]
    else:
        c1 = [(b[i] >> 4) * 17 for i in range(3)]
        c2 = [(b[i] & 15) * 17 for i in range(3)]
    t1, t2 = (b[3] >> 5) & 7, (b[3] >> 2) & 7
    msb = (b[4] << 8) | b[5]
    lsb = (b[6] << 8) | b[7]
    out = np.zeros((4, 4, 3), np.uint8)
    for x in range(4):
        for y in range(4):
            i = x * 4 + y
            idx = (((msb >> i) & 1) << 1) | ((lsb >> i) & 1)
            first = (y < 2) if flip else (x < 2)
            base, tab = (c1, t1) if first else (c2, t2)
            m = ETC[tab][idx & 1] * (-1 if idx & 2 else 1)
            out[y, x] = [max(0, min(255, base[k] + m)) for k in range(3)]
    return out


def decode_tex(data, w, h, fmt):
    """returns RGBA uint8 array (h, w, 4), top row first"""
    out = np.zeros((h, w, 4), np.uint8)
    if fmt in ('ETC1', 'ETC1a4'):
        alpha = fmt == 'ETC1a4'
        o = 0
        for ty in range(0, h, 8):
            for tx in range(0, w, 8):
                for t, (xo, yo) in enumerate(((0, 0), (4, 0), (0, 4), (4, 4))):
                    a = None
                    if alpha:
                        a = struct.unpack_from('<Q', data, o)[0]; o += 8
                    px = etc1_block(data[o:o + 8]); o += 8
                    for y in range(4):
                        for x in range(4):
                            al = 255
                            if alpha:
                                v = (a >> (((x & 3) * 4 + (y & 3)) << 2)) & 15
                                al = (v << 4) | v
                            out[ty + yo + y, tx + xo + x] = (*px[y, x], al)
        return out[::-1]  # stored bottom-up
    bpp = {'RGBA8': 4, 'RGB8': 3, 'RGBA5551': 2, 'RGB565': 2, 'RGBA4444': 2, 'LA8': 2, 'L8': 1, 'A8': 1, 'LA4': 1, 'L4': .5, 'A4': .5}[fmt]
    o = 0
    for ty in range(0, h, 8):
        for tx in range(0, w, 8):
            for p in range(64):
                s = SWIZ[p]; x = s & 7; y = s >> 3
                if bpp >= 1: px = data[int(o):int(o) + int(bpp)]
                if fmt == 'RGBA8': c = (px[3], px[2], px[1], px[0])
                elif fmt == 'RGB8': c = (px[2], px[1], px[0], 255)
                elif fmt in ('RGBA5551', 'RGB565', 'RGBA4444'):
                    v = px[0] | (px[1] << 8)
                    if fmt == 'RGBA5551':
                        r, g, b = ((v >> 11) & 31) << 3, ((v >> 6) & 31) << 3, ((v >> 1) & 31) << 3
                        c = (r | r >> 5, g | g >> 5, b | b >> 5, (v & 1) * 255)
                    elif fmt == 'RGB565':
                        r, g, b = ((v >> 11) & 31) << 3, ((v >> 5) & 63) << 2, (v & 31) << 3
                        c = (r | r >> 5, g | g >> 6, b | b >> 5, 255)
                    else:
                        r, g, b, a = (v >> 12) & 15, (v >> 8) & 15, (v >> 4) & 15, v & 15
                        c = (r * 17, g * 17, b * 17, a * 17)
                elif fmt == 'LA8': c = (px[1], px[1], px[1], px[0])
                elif fmt == 'L8': c = (px[0], px[0], px[0], 255)
                elif fmt == 'A8': c = (0, 0, 0, px[0])  # the 3DS chip gives black here
                elif fmt == 'LA4':
                    l = (px[0] >> 4) | (px[0] & 0xF0); c = (l, l, l, (px[0] << 4 & 0xF0) | (px[0] & 15))
                elif fmt in ('L4', 'A4'):
                    n = (data[int(o)] >> ((int(p * 2) & 1) * 4 if False else (0 if (int(o * 2) & 1) == 0 else 4))) & 15
                    n = (n << 4) | n
                    c = (n, n, n, 255) if fmt == 'L4' else (0, 0, 0, n)
                out[ty + y, tx + x] = c
                o += bpp
    return out[::-1]


def euler_mat(rx, ry, rz):
    cx, sx, cy, sy, cz, sz = math.cos(rx), math.sin(rx), math.cos(ry), math.sin(ry), math.cos(rz), math.sin(rz)
    X = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    Y = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    Z = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    return Z @ Y @ X  # column-vector form, XYZ order


def bone_local(bone):
    m = np.eye(4)
    m[:3, :3] = euler_mat(*bone['rot']) @ np.diag(bone['scale'])
    m[:3, 3] = bone['pos']
    return m


def load(b, tex=True):
    assert b[:4] == b'cmb ', 'not a cmb'
    c = Cmb(); c.raw = b
    r = R(b)
    r.p = 4
    c.size = r.u32(); c.version = r.u32(); r.u32()
    c.name = b[r.p:r.p + 16].split(b'\0')[0].decode('ascii', 'replace'); r.p += 16
    r.u32()  # face index count
    sklO, qtrsO, matsO, texO, sklmO, lutsO, vatrO, idxO, texdO, _ = [r.u32() for _ in range(10)]
    # skeleton
    r.p = sklO + 4 + 4
    n = r.u32(); r.u32()
    c.bones = []
    for _ in range(n):
        idv = r.u16(); par = r.i16()
        sc = r.fl(3); rot = r.fl(3); pos = r.fl(3); r.u32()
        c.bones.append(dict(id=idv & 0xFFF, parent=par, scale=sc, rot=rot, pos=pos))
    world = []
    for bn in c.bones:
        m = bone_local(bn)
        if bn['parent'] >= 0: m = world[bn['parent']] @ m
        world.append(m)
    c.world = world
    # textures
    r.p = texO + 8
    n = r.u32()
    c.textures = []
    for _ in range(n):
        ln = r.u32(); mips = r.u16(); etc = r.u8(); cube = r.u8(); w = r.u16(); h = r.u16(); fm = r.u32(); off = r.u32()
        nm = b[r.p:r.p + 16].split(b'\0')[0].decode('ascii', 'replace'); r.p += 16
        c.textures.append(dict(len=ln, w=w, h=h, fmt=FMT.get(fm, hex(fm)), off=off, name=nm, mips=mips))
    for t in c.textures:
        try:
            t['rgba'] = decode_tex(b[texdO + t['off']:texdO + t['off'] + t['len']], t['w'], t['h'], t['fmt']) if tex else None
        except Exception as e:
            t['rgba'] = None; t['err'] = str(e)
    # materials (version 10 layout)
    r.p = matsO + 8
    n = r.u32()
    c.materials = []
    stage_counts = []
    for _ in range(n):
        st = r.p
        two = b[st + 4] == 3  # both sides are visible
        r.p += 6 + 2  # flags and polygon offset
        r.u32(); r.u32()  # mappers used, coords used
        maps = []
        for _ in range(3):
            tid = r.i16(); r.i16(); r.u16(); r.u16(); wr_s = r.u16(); wr_t = r.u16(); r.fl(2); r.p += 4
            maps.append(dict(tex=tid, wrap_s=wr_s, wrap_t=wr_t))
        coords = []
        for _ in range(3):
            how = list(b[r.p:r.p + 4]); r.p += 4                  # matrix mode, camera, 1 uv / 3 sphere, which uv
            sc = r.fl(2); tr = r.fl(2); rot = r.f32()
            coords.append(dict(scale=sc, rot=rot, trans=tr, how=how))
        cols = [list(struct.unpack_from('4B', b, r.p + 4 * i)) for i in range(5 + 6)]; r.p += 44
        r.p += 16
        r.p += 2 + 2 + 4 + 4 + 2 + 6 + 6 * 8  # bump..samplers
        cnt = r.u32(); idx = [r.i16() for _ in range(6)]
        atest = r.u8(); aref = r.u8(); afunc = r.u16(); dtest = r.u8(); dwrite = r.u8(); dfunc = r.u16(); bm = r.u8(); r.align()
        bsrc = r.u16(); bdst = r.u16(); r.p += 4 + 2 + 2 + 4 + 16
        r.p += 1 + 1 + 1 + 1 + 2 + 2 + 2 + 2 + 4
        c.materials.append(dict(maps=maps, coords=coords, cols=cols, stages=cnt, stage_idx=idx, atest=atest, aref=aref, afunc=afunc,
                                dtest=dtest, dwrite=dwrite, dfunc=dfunc, blend=bm, bsrc=bsrc, bdst=bdst, start=st, two=two, decal=b[st + 5] == 1, add=bool(bm) and bdst == 1))      # GL_ONE destination: additive glow
    # combiner stages (40 bytes each, right after the material list)
    ts = matsO + 12 + n * 364
    c.combiner = []
    for i in range((texO - ts) // 40):
        v = struct.unpack_from('<20H', b, ts + 40 * i)
        c.combiner.append(dict(comb=(v[0], v[1]), scale=(v[2], v[3]), buf=(v[4], v[5]), src_rgb=v[6:9], op_rgb=v[9:12],
                               src_a=v[12:15], op_a=v[15:18], const=v[18]))
    # shapes and meshes
    r.p = sklmO + 8
    mshO, shpO = r.u32(), r.u32()
    r.p = sklmO + mshO
    r.p += 8
    nmesh = r.u32(); r.u16(); r.u16()
    meshes = []
    for _ in range(nmesh):
        si = r.u16(); mi = r.u8(); mid = r.u8(); r.p += 8
        meshes.append(dict(shape=si, mat=mi, id=mid))
    c.meshes = meshes
    shp = sklmO + shpO
    r.p = shp + 8
    nsh = r.u32(); r.u32()
    offs = [r.u16() for _ in range(nsh)]
    r.align()
    shapes = []
    r.p = shp + 16 + 2 * nsh
    r.align()
    # vatr slices
    r.p = vatrO + 8
    maxidx = r.u32()
    sl = [(r.u32(), r.u32()) for _ in range(9)]  # pos, nrm, tan, col, uv0, uv1, uv2, bidx, bw
    c.vatr_slices = sl
    r.p = shp + 16 + 2 * nsh
    r.align()
    for _ in range(nsh):
        s0 = r.p
        r.p += 8
        npset = r.u16(); flags = r.u16()
        center = r.fl(3); posoff = r.fl(3)
        at = [Attr(r) for _ in range(9)]  # pos nrm tan col uv0 uv1 uv2 bidx bw
        bdim = r.u16(); cflags = r.u16()
        [r.u16() for _ in range(npset)]
        r.align()
        psets = []
        for _ in range(npset):
            ps = r.p
            r.p += 8
            pcnt = r.u32(); skin = r.u16(); btc = r.u16(); bto = r.u32(); po = r.u32()
            bt = [r.i16() for _ in range(btc)]
            r.align()
            r.p += 8
            vis = r.u32(); mode = r.u32(); dtp = r.u32() & 0xFFFF; icount = r.u16(); ioff = r.u16()
            sz = DT[dtp][1]
            idxs = list(struct.unpack_from('<%d%s' % (icount, DT[dtp][0]), b, idxO + ioff * 2))
            psets.append(dict(skin=skin, bones=bt, idx=idxs, mode=mode))
        shapes.append(dict(flags=flags, cflags=cflags, at=at, bdim=bdim, psets=psets, posoff=posoff))
    c.shapes = shapes
    # vertices
    def attr(sh, k, i, n):
        a = sh['at'][k]
        if a.mode: return list(a.const[:n])   # one value for the whole shape
        fmt, sz = DT[a.dt]
        base = vatrO + sl[k][1] + a.start + i * n * sz
        return [v * a.scale for v in struct.unpack_from('<%d%s' % (n, fmt), b, base)]
    c.mesh_data = []
    for m in meshes:
        sh = shapes[m['shape']]
        flags = sh['flags']
        hasN = flags & 2; hasC = flags & 8
        hasU = bool(flags & 16) and sh['at'][4].mode == 0 and sl[4][0] > 0      # bit 16 = uv0 present (bit 8 is not)
        tris, verts, vmap = [], [], {}
        for ps in sh['psets']:
            idx = ps['idx']
            for ii in range(0, len(idx) - 2, 3):
                t = []
                for vi in idx[ii:ii + 3]:
                    key = (vi, ps['skin'])
                    if key not in vmap:
                        pos = np.array(attr(sh, 0, vi, 3))
                        if sh['at'][0].mode == 0 or True:
                            pos = pos + np.array(sh['posoff'])
                        loc = pos
                        bi = ps['bones'][0] if ps['bones'] else 0
                        nrm = attr(sh, 1, vi, 3) if hasN else [0, 0, 1]
                        uv = attr(sh, 4, vi, 2) if hasU else list(sh['at'][4].const[:2]) if flags & 16 and sh['at'][4].mode else [0, 0]
                        a3 = sh['at'][3]
                        col = [1.0] * 4 if not hasC else attr(sh, 3, vi, 4) if a3.mode == 0 else list(a3.const)
                        w = None
                        if ps['skin'] == 2:
                            bd = sh['bdim']
                            a7, a8 = sh['at'][7], sh['at'][8]        # either attribute can be one constant for the whole shape
                            bidx = [int(round(x / a7.scale)) for x in attr(sh, 7, vi, bd)] if a7.mode == 0 else [int(x) for x in a7.const[:bd]]
                            wts = attr(sh, 8, vi, bd) if a8.mode == 0 else [x * a8.scale for x in a8.const[:bd]]
                            w = [(ps['bones'][bidx[k]], wts[k]) for k in range(bd) if wts[k] > 0]
                        else:                   # positions and normals local to one bone: skin 1 picks it per vertex
                            a7 = sh['at'][7]
                            if ps['skin'] == 1 and len(ps['bones']) > 1:
                                k7 = attr(sh, 7, vi * sh['bdim'], 1)[0] / a7.scale if a7.mode == 0 and sl[7][0] else a7.const[0]
                                bi = ps['bones'][int(round(k7))]
                            if len(c.bones):
                                pos = (c.world[bi] @ np.append(pos, 1))[:3]
                                n3 = c.world[bi][:3, :3] @ np.asarray(nrm, float); nrm = list(n3 / (np.linalg.norm(n3) + 1e-9))
                            w = [(bi, 1.0)]
                        vmap[key] = len(verts)
                        verts.append(dict(pos=pos, nrm=nrm, uv=uv, col=col, w=w, loc=loc))
                    t.append(vmap[key])
                tris.append(t)
        c.mesh_data.append(dict(mat=m['mat'], verts=verts, tris=tris, id=m['id'], vcol=bool(hasC)))
    weld(c)
    return c


def weld(c):
    """meshes store the same point with their own scale; copies that differ by a hair would round apart and leave a crack"""
    vs = [v for m in c.mesh_data for v in m['verts']]
    if not vs: return
    P = np.array([v['pos'] for v in vs], float); tol = 2e-5 * np.ptp(P, axis=0).max() + 1e-9; first = {}
    for v, p, k in zip(vs, P, np.floor(P / tol).astype(int)):
        w = tuple(sorted((b, round(x, 3)) for b, x in v['w']))
        q = next((q for d in np.ndindex(3, 3, 3) for q in first.get((*(k + d - 1), w), ()) if np.abs(q - p).max() <= tol), None)
        if q is None: first.setdefault((*k, w), []).append(p)
        else: v['pos'] = q.copy()


if __name__ == '__main__':
    import sys
    c = load(open(sys.argv[1], 'rb').read())
    print(c.name, 'bones', len(c.bones), 'mats', len(c.materials), 'tex', [(t['name'], t['w'], t['h'], t['fmt']) for t in c.textures])
    for i, m in enumerate(c.mesh_data):
        print('mesh', i, 'mat', m['mat'], 'verts', len(m['verts']), 'tris', len(m['tris']))
