"""the 3DS sky: dome, clouds and stars with one block of points per color set, and the table of hours: python skymod.py out.o2r"""
import sys, struct, zipfile
import cmb, model3, sky3ds
from dis3ds import B, BASE
SETS = 26; files = {}
def colors(b): n = struct.unpack_from('<I', b, 8)[0]; assert b[:4] == b'colb' and len(b) >= 16 + 4 * n; return b[16:16 + 4 * n]
def build(i, table, anim):
    raw = sky3ds.cmb[i][1]; c = cmb.load(raw)
    for m in c.materials:     # the sky never hides anything, and the game sets the last two factors to white
        m['dwrite'] = 0
        for k in (4, 5): m['cols'][5 + k] = [255, 255, 255, 255]
    b = bytearray(model3.model(c, raw, range(len(c.mesh_data)), anim, files)); h = 0x44
    mg, tex, mats, meshes, verts, *_ = struct.unpack_from('<4s8I', b, h); at = h + 36 + tex * 64 + mats * (320 + 1536) + meshes * 12; own = bytes(b[at:at + 28 * verts])
    if table is None: return bytes(b)
    # the color files go by the raw point list, where the last part of the dark clouds comes first
    first = [raw.find(bytes(int(round(x * 255)) for v in m['verts'] for x in v['col'])) for m in c.mesh_data]; assert min(first) > 0
    order = [(f - min(first)) // 4 + v for f, m in zip(first, c.mesh_data) for v in range(len(m['verts']))]; assert sorted(order) == list(range(verts))
    out = b''
    for s in range(SETS * 4):
        col = colors(sky3ds.colb[table + s // 4 * 12 + s % 4][1]); assert len(col) == 4 * verts, (len(col) // 4, verts)
        out += b''.join(own[28 * v:28 * v + 16] + col[4 * q:4 * q + 4] + own[28 * v + 20:28 * v + 28] for v, q in enumerate(order))
    b[at:at + 28 * verts] = out; struct.pack_into('<I', b, h + 16, verts * SETS * 4); struct.pack_into('<I', b, 0x40, len(b) - 0x44); return bytes(b)
hours = B[0x688880 - BASE:0x688880 - BASE + 28 * 72]
for c in range(28):       # every moment of the day has exactly one slot, and only known color sets
    s = [struct.unpack_from('<4H', hours, c * 72 + i * 8) for i in range(9)]; assert s[0][0] == 0 and s[8][1] == 0xFFFF and all(a[1] == b[0] for a, b in zip(s, s[1:])), (c, s); assert all(x < SETS * 24 and x % 24 < 4 for a in s for x in a[2:]), (c, s)
import n64
files['mm3d/sky/hours'] = n64.header(b'OBLB') + struct.pack('<I', len(hours)) + hours
files['mm3d/sky/stars'] = build(9, None, [])
for w, n in enumerate(('', '1', '2')):       # fine, cloudy, dark: 4 of the 12 color files of each sky
    files['mm3d/sky/dome' + n] = build(w, 4 * w, []); files['mm3d/sky/clouds' + n] = build(3 + w, 312 + 4 * w, model3.tracks(sky3ds.cmab[w][1]))
with zipfile.ZipFile(sys.argv[1], 'w', zipfile.ZIP_DEFLATED) as z:
    for n, d in files.items(): z.writestr(n, d); print(n, len(d))
