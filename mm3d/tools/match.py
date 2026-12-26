"""Match N64 display lists to 3DS models by object name and bounding box."""
import os, pickle, re, collections
import numpy as np

# only the survey tools need these
I64, I3 = (pickle.load(open(p, 'rb')) if os.path.exists(p) else {} for p in ('../out/idx64.pkl', '../out/idx3ds.pkl'))


def ext(lo, hi):
    return np.array(hi) - np.array(lo)


def err(a, b):
    """relative size difference of two extents, best over axis order"""
    best = 9
    for perm in __import__('itertools').permutations(range(3)):
        bb = b[list(perm)]
        d = np.abs(a - bb) / np.maximum(np.maximum(a, bb), 8)
        best = min(best, d.max())
    return best


def objects():
    o = collections.defaultdict(list)
    for n in I64:
        m = re.match(r'objects/([^/]+)/', n)
        o[m.group(1)].append(n)
    return o


def archive_for(obj):
    base = re.sub(r'^object_', '', obj)
    for pre in ('zelda2_', 'zelda_'):
        if pre + base in I3:
            return pre + base
    return None


def models(arch):
    """3DS candidates: (cmb name, mesh index or None, extents)"""
    out = []
    for fn, e in I3[arch].items():
        if 'error' in e or not e['meshes']:
            continue
        ms = [m for m in e['meshes'] if m['lo'] is not None]
        if not ms:
            continue
        lo = np.min([m['lo'] for m in ms], 0); hi = np.max([m['hi'] for m in ms], 0)
        out.append((fn, None, ext(lo, hi), e['bones']))
        if len(ms) > 1:
            for i, m in enumerate(e['meshes']):
                if m['lo'] is not None:
                    out.append((fn, i, ext(m['lo'], m['hi']), e['bones']))
    return out


if __name__ == '__main__':
    objs = objects()
    tot = ok = noarch = 0
    for o, dls in sorted(objs.items()):
        arch = archive_for(o)
        if arch is None:
            noarch += 1; continue
        cands = models(arch)
        for n in dls:
            v = I64[n]
            if not v.get('nt'):
                continue
            tot += 1
            e = ext(v['lo'], v['hi'])
            sc = sorted(((err(e, c[2]), i, c) for i, c in enumerate(cands)))
            if sc and sc[0][0] < 0.12:
                ok += 1
    print('objects without archive', noarch, ' dls', tot, ' matched <12%', ok)


def chamfer(p, q):
    """mean nearest-point distance both ways, divided by the size of p"""
    d = np.linalg.norm(p[:, None, :] - q[None, :, :], axis=2)
    s = max(np.ptp(p, axis=0).max(), 1.0)
    return 0.5 * (d.min(1).mean() + d.min(0).mean()) / s


def cands_pts(arch):
    out = []
    for fn, e in I3[arch].items():
        if 'error' in e:
            continue
        ps = [m['pts'] for m in e['meshes'] if m.get('pts') is not None]
        if not ps:
            continue
        out.append((fn, None, np.concatenate(ps), e['bones']))
        if len(ps) > 1:
            for i, m in enumerate(e['meshes']):
                if m.get('pts') is not None:
                    out.append((fn, i, m['pts'], e['bones']))
    return out
