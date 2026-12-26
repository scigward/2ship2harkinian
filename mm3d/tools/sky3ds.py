"""files of the 3DS sky: SKY.cmb / .colb / .cmab are lists of (name, bytes) in the order the game numbers them"""
import mm3d, lzs, gar
def load(path='sky.gar.lzs'):
    d = mm3d.Dump(); o, s = next((o, s) for p, o, s in d.r.walk() if p.endswith(path))
    raw = lzs.decompress(d.r.read(o, s)); return [(n.split('/')[-1], raw[a:a + z]) for n, a, z in gar.parse(raw)[1]]
FILES = load(); cmb, colb, cmab = ([f for f in FILES if f[0].endswith(e)] for e in ('.cmb', '.colb', '.cmab'))
if __name__ == '__main__':
    import cmb as C, struct
    print('cmb', [n for n, _ in cmb]); print('cmab', [n for n, _ in cmab])
    print('colb', len(colb), [colb[i][0] for i in (0, 1, 4, 12, 311, 312, 316, 324, 623)], [n for n, _ in colb[624:]])
    for i in (0, 3, 9, 10, 11):
        c = C.load(cmb[i][1]); m = c.mesh_data[0]; print(cmb[i][0], type(m).__name__, [(k, getattr(v, 'shape', v if isinstance(v, (int, str)) else type(v).__name__)) for k, v in (m.items() if isinstance(m, dict) else vars(m).items())])
    for i in (0, 1, 312, 624, 628): b = colb[i][1]; print(colb[i][0], len(b), b[:48].hex(' ', 4))
