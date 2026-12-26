"""N64 lists whose colors come from the game code: the list reads PRIMITIVE or ENVIRONMENT without setting it, or calls a list of the game"""
import json, sys, n64dl
def ext(pack, name, st=None, depth=0):
    """-> set of 'prim' 'env' 'call:seg' 'tex:seg' that the list takes from outside"""
    st = st if st is not None else dict(prim=False, env=False); out = set(); use = set()
    for op, w0, w1, x in n64dl.commands(pack.read(name)):
        if op == 0xFA: st['prim'] = True
        elif op == 0xFB: st['env'] = True
        elif op == 0xFC:
            c = [(w0 >> 20) & 15, (w1 >> 28) & 15, (w0 >> 15) & 31, (w1 >> 15) & 7, (w0 >> 5) & 15, (w1 >> 24) & 15, w0 & 31, (w1 >> 6) & 7]; a = [(w0 >> 12) & 7, (w1 >> 12) & 7, (w0 >> 9) & 7, (w1 >> 9) & 7, (w1 >> 21) & 7, (w1 >> 3) & 7, (w1 >> 18) & 7, w1 & 7]
            use = set()
            for i, v in enumerate(c):
                if v == 3 or (i % 4 == 2 and v == 10): use.add('prim')
                if v == 5 or (i % 4 == 2 and v == 12): use.add('env')
            for i, v in enumerate(a):
                if v == 3 and i % 4 != 9: use.add('prim')
                if v == 5: use.add('env')
        elif op in (0x05, 0x06, 0x07): out |= {u for u in use if not st[u]}
        elif op == 0xFD and 8 <= (w1 >> 24) <= 13: out.add('tex:%X' % (w1 >> 24))
        elif op == 0xDE and 8 <= (w1 >> 24) <= 13: out.add('call:%X' % (w1 >> 24))
        elif op == 0x31 and depth < 6:
            f = pack.byhash.get(n64dl.hashof(x))
            if f in pack.z.NameToInfo: out |= ext(pack, f, st, depth + 1)
    return out
if __name__ == '__main__':
    pack = n64dl.Pack('../testbed/mm.o2r'); n = 0
    for a, v, s, e in json.load(open('../out/statdl.json')):
        p = a[4:]
        if p not in pack.z.NameToInfo: print('?', p); continue
        x = ext(pack, p)
        if x: n += 1; print(p[8:], sorted(x))
    print(n)
