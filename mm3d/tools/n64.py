"""Writers for 2 Ship 2 Harkinian resources: vertex arrays, textures and XML display lists."""
import re, struct, math, zipfile
import numpy as np


def header(code, version=0):
    h = bytearray(0x40)
    h[1] = 1  # custom asset
    h[4:8] = code[::-1]
    struct.pack_into('<I', h, 8, version)
    struct.pack_into('<Q', h, 12, 0xDEADBEEFDEADBEEF)
    return bytes(h)


def to_s8(x):
    return max(-128, min(127, int(round(x * 127)))) & 0xFF


def ovtx(verts):
    """verts: list of dicts pos(3), uv_st(2) in s10.5, nrm(3) or col(4)"""
    out = bytearray(header(b'OARR'))
    out += struct.pack('<II', 0x19, len(verts))
    for v in verts:
        x, y, z = (max(-32768, min(32767, int(round(c)))) for c in v['pos'])
        s, t = (max(-32768, min(32767, int(round(c)))) for c in v['st'])
        if 'nrm' in v:
            r, g, b = (to_s8(c) for c in v['nrm']); a = 255
        else:
            r, g, b, a = (max(0, min(255, int(round(c * 255)))) for c in v['col'])
        out += struct.pack('<hhhHhhBBBB', x, y, z, 0, s, t, r, g, b, a)
    return bytes(out)


def otex(rgba, fmt='rgba32'):
    h, w = rgba.shape[:2]
    out = bytearray(header(b'OTEX'))
    if fmt == 'rgba32':
        data = rgba.astype(np.uint8).tobytes(); typ = 1
    else:
        r = rgba[..., 0].astype(np.uint16) >> 3; g = rgba[..., 1].astype(np.uint16) >> 3
        b = rgba[..., 2].astype(np.uint16) >> 3; a = (rgba[..., 3] >= 128).astype(np.uint16)
        v = (r << 11) | (g << 6) | (b << 1) | a
        data = v.astype('>u2').tobytes(); typ = 2
    out += struct.pack('<IIII', typ, w, h, len(data)) + data
    return bytes(out)


def otex_ci8(idx, h, w):
    out = bytearray(header(b'OTEX'))
    data = idx.astype(np.uint8).tobytes()
    out += struct.pack('<IIII', 4, w, h, len(data)) + data
    return bytes(out)


def otex_pal(pal):
    """pal: (n,4) uint8 rgba, stored as one row of RGBA16 texels"""
    r = pal[:, 0].astype(np.uint16) >> 3; g = pal[:, 1].astype(np.uint16) >> 3
    b = pal[:, 2].astype(np.uint16) >> 3; a = (pal[:, 3] >= 128).astype(np.uint16)
    data = ((r << 11) | (g << 6) | (b << 1) | a).astype('>u2').tobytes()
    return bytes(header(b'OTEX')) + struct.pack('<IIII', 2, len(pal), 1, len(data)) + data


def batch_tris(tris, limit=32):
    """split triangles into batches whose unique vertices stay under limit"""
    batches, cur, used = [], [], {}
    for t in tris:
        new = [v for v in t if v not in used]
        if len(used) + len(set(new)) > limit:
            batches.append((cur, used)); cur, used = [], {}
        for v in t:
            if v not in used: used[v] = len(used)
        cur.append(t)
    if cur: batches.append((cur, used))
    return batches


def log2i(n):
    return int(math.log2(n))


def one_sided(t):
    """a two-sided mesh must not change how the next one is drawn"""
    return re.sub(r'(<ClearGeometryMode G_CULL_BACK="1"/>)(.*?)(?=<(?:Set|Clear)GeometryMode G_LIGHTING|<EndDisplayList/>)', r'\1\2<SetGeometryMode G_CULL_BACK="1"/>', t, flags=re.S)


def dl_xml(parts):
    if any('<SphereTexel1 On="1"/>' in p for p in parts): parts = [p if p != '<EndDisplayList/>' else '<SphereTexel1 On="0"/>' + p for p in parts]      # the next list is a normal one
    return one_sided('<DisplayList Version="0">\n' + '\n'.join(parts) + '\n</DisplayList>\n').encode()


def tex_cmds(path, w, h, fmt, wrap_s, wrap_t, tile=0):
    """texture load commands for a texture resource at path"""
    size = 'G_IM_SIZ_32b' if fmt == 'rgba32' else 'G_IM_SIZ_16b'
    bpp = 4 if fmt == 'rgba32' else 2
    line = (w * bpp + 7) // 8
    texels = w * h
    ms, mt = log2i(w), log2i(h)
    cs = 'G_TX_CLAMP' if wrap_s == 33071 else 'G_TX_WRAP'
    ct = 'G_TX_CLAMP' if wrap_t == 33071 else 'G_TX_WRAP'
    c = []
    c.append('<SetTextureImage Path="%s" Format="G_IM_FMT_RGBA" Size="%s" Width="%d"/>' % (path, size, w))
    c.append('<SetTile Format="G_IM_FMT_RGBA" Size="%s" Line="0" TMem="0" Tile="7" Palette="0" Cms0="" Cms1="" Cmt0="" Cmt1="" MaskS="0" MaskT="0" ShiftS="0" ShiftT="0"/>' % size)
    c.append('<LoadSync/>')
    c.append('<LoadBlockWide Tile="7" Uls="0" Ult="0" Lrs="%d" Dxt="0"/>' % (texels - 1))
    c.append('<PipeSync/>')
    c.append('<SetTile Format="G_IM_FMT_RGBA" Size="%s" Line="%d" TMem="0" Tile="%d" Palette="0" Cms0="%s" Cms1="" Cmt0="%s" Cmt1="" MaskS="%d" MaskT="%d" ShiftS="0" ShiftT="0"/>'
             % (size, line, tile, cs if cs != 'G_TX_WRAP' else '', ct if ct != 'G_TX_WRAP' else '', ms, mt))
    c.append('<SetTileSize T="%d" Uls="0" Ult="0" Lrs="%d" Lrt="%d"/>' % (tile, (w - 1) << 2, (h - 1) << 2))
    return c


def tex_cmds_shine(path, w, h, m, q):
    """the reflection texture as TEXEL1 (always rgba32), with the 3DS repeat and scale"""
    wrap = lambda x: {33071: 'G_TX_CLAMP', 33648: 'G_TX_MIRROR'}.get(x, ''); sh = lambda x: (16 - round(math.log2(max(x, 1)))) % 16
    c = tex_cmds(path, w, h, 'rgba32', m['wrap_s'], m['wrap_t'], 1); c = [x.replace('TMem="0"', 'TMem="256"') for x in c]
    c[-2] = '<SetTile Format="G_IM_FMT_RGBA" Size="G_IM_SIZ_32b" Line="%d" TMem="256" Tile="1" Palette="0" Cms0="%s" Cms1="" Cmt0="%s" Cmt1="" MaskS="%d" MaskT="%d" ShiftS="%d" ShiftT="%d"/>' % ((w * 4 + 7) // 8, wrap(m['wrap_s']), wrap(m['wrap_t']), log2i(w), log2i(h), sh(q['scale'][0]), sh(q['scale'][1]))
    u, v = (round(-t % 1 * n * 4) for t, n in zip(q['trans'], (w, h))); c[-1] = '<SetTileSize T="1" Uls="%d" Ult="%d" Lrs="%d" Lrt="%d"/>' % (u, v, u + (w - 1 << 2), v + (h - 1 << 2))
    return c


def tex_cmds_ci8(path, pal_path, w, h, wrap_s, wrap_t, tile=0):
    """256-colour palette texture: load the palette, then the 8-bit indices"""
    ms, mt = log2i(w), log2i(h)
    cs = 'G_TX_CLAMP' if wrap_s == 33071 else ''
    ct = 'G_TX_CLAMP' if wrap_t == 33071 else ''
    c = ['<SetTextureLUT Mode="G_TT_RGBA16"/>',
         '<SetTextureImage Path="%s" Format="G_IM_FMT_RGBA" Size="G_IM_SIZ_16b" Width="1"/>' % pal_path,
         '<SetTile Format="G_IM_FMT_RGBA" Size="G_IM_SIZ_4b" Line="0" TMem="256" Tile="7" Palette="0" Cms0="" Cms1="" Cmt0="" Cmt1="" MaskS="0" MaskT="0" ShiftS="0" ShiftT="0"/>',
         '<LoadSync/>', '<LoadTLUTCmd Tile="7" Count="255"/>', '<PipeSync/>',
         '<SetTextureImage Path="%s" Format="G_IM_FMT_CI" Size="G_IM_SIZ_8b" Width="%d"/>' % (path, w),
         '<SetTile Format="G_IM_FMT_CI" Size="G_IM_SIZ_8b" Line="0" TMem="0" Tile="7" Palette="0" Cms0="" Cms1="" Cmt0="" Cmt1="" MaskS="0" MaskT="0" ShiftS="0" ShiftT="0"/>',
         '<LoadSync/>', '<LoadBlockWide Tile="7" Uls="0" Ult="0" Lrs="%d" Dxt="0"/>' % (w * h - 1), '<PipeSync/>',
         '<SetTile Format="G_IM_FMT_CI" Size="G_IM_SIZ_8b" Line="%d" TMem="0" Tile="%d" Palette="0" Cms0="%s" Cms1="" Cmt0="%s" Cmt1="" MaskS="%d" MaskT="%d" ShiftS="0" ShiftT="0"/>'
         % ((w + 7) // 8, tile, cs, ct, ms, mt),
         '<SetTileSize T="%d" Uls="0" Ult="0" Lrs="%d" Lrt="%d"/>' % (tile, (w - 1) << 2, (h - 1) << 2)]
    return c


def write_o2r(path, files):
    with zipfile.ZipFile(path, 'w', zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for n, d in files.items():
            z.writestr(n, d)
