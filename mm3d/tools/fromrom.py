"""The files that the converters read as they are, out of the 3DS ROM: the program, the pages, the hints, the map"""
import os, pickle, struct
import blz, gar, lzs, mm3d, n3ds


def program(f):
    at = n3ds.game(f); f.seek(at); h = f.read(0x200); packed = f.seek(at + 0x200) and f.read(0x10)[0xD] & 1
    exefs = at + n3ds.u32(h, 0x1A0) * n3ds.MEDIA
    f.seek(exefs); name, off, size = struct.unpack('<8sII', f.read(16)); assert name.rstrip(b'\0') == b'.code'
    f.seek(exefs + 0x200 + off); b = f.read(size)
    return bytes(blz.decompress(b)) if packed else b


def save(path, b):
    os.makedirs(os.path.dirname('../out/' + path), exist_ok=True); open('../out/' + path, 'wb').write(b)


if __name__ == '__main__':
    D = mm3d.Dump(); save('code.bin', program(D.f)); save('hint/stone.pkl', pickle.dumps(D.archive('zelda2_hintstone')))
    for p, o, s in D.r.walk():
        name = p.split('/')[-1]
        if p.startswith('/layout/') and p.endswith('.gar') and ('US_' not in p or 'US_English' in p):
            b = D.r.read(o, s)
            for n, a, z in gar.parse(b)[1]: save('ui/' + name[6:-4] + ('_en' if 'US_' in p else '') + '/' + n.replace('\\', '/').split('/')[-1], b[a:a + z])
        elif p.endswith(('.scd', '.mfpj', '.gzf')): save('ui/' + name, D.r.read(o, s))
        elif p.startswith('/hint'): save('hint/' + name, D.r.read(o, s))
        elif p.endswith('world_map.gar.lzs'):
            b = lzs.decompress(D.r.read(o, s)); save('wmap/f.pkl', pickle.dumps({n.replace('\\', '/'): b[a:a + z] for n, a, z in gar.parse(b)[1]}))
