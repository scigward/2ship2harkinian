"""Read the user's MM3D dump: iterate actor archives and their models."""
import n3ds, gar, lzs


class Dump:
    def __init__(self):
        self.f, self.r = n3ds.open_romfs()
        self.actors = {}
        for p, o, s in self.r.walk():
            if p.startswith('/actors/') and '.gar' in p:
                self.actors[p.split('/')[-1].split('.gar')[0]] = (o, s)

    def archive(self, name):
        """returns {file name: bytes} of one actor archive"""
        o, s = self.actors[name]
        b = self.r.read(o, s)
        if b[:3] == b'LzS':
            b = lzs.decompress(b)
        _, files = gar.parse(b)
        return {n.replace('\\', '/'): b[off:off + sz] for n, off, sz in files}
