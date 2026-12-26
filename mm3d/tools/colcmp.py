"""3DS and N64 collision side by side: cameras, exits, water boxes, sizes -> ../out/colcmp.json"""
import sys, struct, json, collections, numpy as np; sys.argv = ['x', '0', '1']
import roomfit as RF, rooms3ds as R3
F = R3.files(); names = sorted({x.split('/')[2] for x in RF.pack.names if x.startswith('scenes/nonmq/') and 'CollisionHeader_' in x})
def n64tail(b, o):
    nt = struct.unpack_from('<I', b, o)[0]; o += 4; S = np.frombuffer(b, '<u4', nt * 2, o).reshape(-1, 2); o += nt * 8; nc = struct.unpack_from('<I', b, o)[0]; o += 4; cams = [struct.unpack_from('<Hhi', b, o + 8 * i) for i in range(nc)]; o += 8 * nc
    np_ = struct.unpack_from('<i', b, o)[0]; o += 4; pos = np.frombuffer(b, '<i2', np_ * 3, o).reshape(-1, 3); o += np_ * 6; nw = struct.unpack_from('<i', b, o)[0]; o += 4; return S, cams, pos, [struct.unpack_from('<5hi', b, o + 14 * i) for i in range(nw)]
def tail3(b, w, T):
    """header after the triangles: surface types, cameras, water boxes"""
    nv, nt = struct.unpack_from('<HH', b, w + 0x0E); v, t, s, c, wb = struct.unpack_from('<5I', b, w + 0x18); return b[w:w + 0x2C].hex(' ', 2), s, c, wb
if __name__ == '__main__':
    for s in ('Z2_CLOCKTOWER', 'Z2_YADOYA', 'Z2_SEA', 'Z2_30GYOSON'):
        V, T, b, o = RF.n64col(s); S, cams, pos, water = n64tail(b, o); b3 = R3.read(s.lower() + '_info.zsi'); W, U, (w, ps, pc) = R3.collision(b3)
        print(s, 'N64 verts', len(V), 'tris', len(T), 'types', len(S), 'cams', len(cams), 'pos', len(pos), 'water', water[:4]); h, st, cm, wb = tail3(b3, w, U); print(' 3DS', len(W), len(U), h); mx = int(U['type'].max()) + 1
        print('  types', mx, 'offsets', hex(st), hex(cm), hex(wb)); print('  N64 cams', cams[:10]); print('  3DS cams', [struct.unpack_from('<HhI', b3, cm + 0x10 + 8 * i) for i in range(10)]); print('  3DS water', b3[wb + 0x10:wb + 0x10 + 64].hex(' ', 2)); print('  exits3', [(hex(q), hex(x)) for q, n, x in R3.header(b3) if q == 0x13])
