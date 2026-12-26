"""N64 and 3DS actor lists side by side -> ../out/actorlists.json"""
import sys, re, struct, json, collections, numpy as np; sys.argv = ['x', '0', '1']
import actorfloor as A, rooms3ds as R3
def headers3(b):
    """offsets of the main header and the alternate ones"""
    out = [0x10]
    for c, n, w in R3.header(b):
        if c == 0x18: out += [x + 0x10 if x else None for x in struct.unpack_from('<%dI' % n, b, w + 0x10)]
    return out
def cmds(b, at):
    out = []
    while True:
        c, n, _, w = struct.unpack_from('<BBHI', b, at); out.append((c, n, w)); at += 8
        if c == 0x14 or len(out) > 40: return out
def lists3(s, room):
    b = R3.read('%s_%d_info.zsi' % (s.lower(), room)); return [None if h is None else next((A.entries(b, w + 0x10, n) for c, n, w in cmds(b, h) if c == 1), []) for h in headers3(b)]
def scenes(): F = R3.files(); return [s for s in sorted({x.split('/')[2] for x in A.RF.pack.names if x.startswith('scenes/nonmq/') and 'CollisionHeader_' in x}) if s.lower() + '_info.zsi' in F]
def pairs():
    """(room file, N64 lists by name, 3DS lists) of every room"""
    F = R3.files()
    for s in scenes():
        by = collections.defaultdict(list)
        for (name, i), (room, L) in A.actors64(s).items(): by[room].append((name, L))
        for room, LL in sorted(by.items()):
            if '%s_%d_info.zsi' % (s.lower(), room) in F: yield s, room, LL, [x for x in lists3(s, room) if x]
def idmap():
    """3DS actor number -> N64 actor number, by votes of entries with the same place and settings"""
    V = collections.defaultdict(collections.Counter)
    for s, room, LL, L3 in pairs():
        P = collections.defaultdict(set)
        for L in L3:
            for e in L: P[e[1:4], e[7]].add(e[0] & 0xFFF)
        for n, L in LL:
            for e in L:
                for q in P.get((e[1:4], e[7]), ()): V[q][e[0] & 0xFFF] += 1
    return V
def numbers():
    """3DS actor number -> N64 actor number: the N64 order without the unused slots, and one new 3DS actor before 0x3E"""
    o = [int(n, 16) for n, u in re.findall(r'/\* 0x(\w+) \*/ DEFINE_ACTOR(\w*)', open('../2ship-src/mm/include/tables/actor_table.h').read()) if u != '_UNSET']
    return {i + (i > 0x3C): n for i, n in enumerate(o)}
if __name__ == '__main__':
    V = idmap(); M = {q: c.most_common(1)[0][0] for q, c in V.items()}; bad = {q: c.most_common(3) for q, c in V.items() if len(c) > 1 and c.most_common(2)[1][1] * 4 > c.most_common(1)[0][1]}
    o = sorted(M.items()); print(len(M), 'numbers, not rising:', [(a, b) for a, b in zip(o, o[1:]) if a[1] >= b[1]][:12]); print('unclear', bad)
    C = collections.Counter(); diff = {}; moved = {}
    for s, room, LL, L3 in pairs():
        L3 = [[(M.get(e[0] & 0xFFF, -(e[0] & 0xFFF)), *e[1:]) for e in L] for L in L3]
        for name, L in LL:
            L = [(e[0] & 0xFFF, *e[1:]) for e in L]; key = lambda e: (e[0], e[7]); a = collections.Counter(map(key, L)); best = max(L3, key=lambda x: (sum((collections.Counter(map(key, x)) & a).values()), -len(x)), default=[]); b = collections.Counter(map(key, best))
            C['actors'] += len(L); C['identical'] += sum((collections.Counter(best) & collections.Counter(L)).values()); C['same id and params'] += sum((a & b).values()); gone, new = a - b, b - a
            if gone or new: diff[name] = dict(gone=[(*k, n) for k, n in gone.items()], new=[(*k, n) for k, n in new.items()])
    print(C, len(diff)); json.dump(dict(map=M, diff=diff), open('../out/actorlists.json', 'w'))
    for n, d in diff.items(): print(n, 'N64', d['gone'][:9], '3DS', d['new'][:9])
