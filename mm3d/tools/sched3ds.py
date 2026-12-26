"""the notebook data of the 3DS game: 64 quests, 122 events, 28 people"""
import struct, mm3d, text3ds as T
def load():
    D = mm3d.Dump(); X = {p: (o, s) for p, o, s in D.r.walk()}; b = D.r.read(*X['/layout/schedule/schedule.scd'])
    nq, ne, nc = b[4:7]; E = 8 + 24 * nq; C = E + 92 * ne; assert C + 76 * nc == len(b)
    quests = [dict(n=b[a], big=b[a + 1], flag=b[a + 2:a + 4], events=[e for e in struct.unpack_from('<8H', b, a + 4) if e != 255], msg=struct.unpack_from('<I', b, a + 20)[0]) for a in range(8, E, 24)]
    people = [dict(icon=b[a], seal=b[a + 1], bit=b[a + 2], reg=b[a + 3], name=struct.unpack_from('<I', b, a + 4)[0], desc=struct.unpack_from('<I', b, a + 8)[0], slots=[tuple(b[x:x + 5]) for x in range(a + 12, a + 76, 8) if b[x] != 255]) for a in range(C, len(b), 76)]
    return quests, [b[a:a + 92] for a in range(E, C, 92)], people
