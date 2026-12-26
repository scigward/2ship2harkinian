"""blinking from the source: the texture arrays an actor binds to segments 8 and 9, matched to the frames of the
3DS texture animations (cmab) of the same character by picture"""
import os, re
import numpy as np
from PIL import Image
import n64tex, face as FC, n64, build_mod as B, codeidx as CI, known as KN

ARR = re.compile(r'TexturePtr\s+(\w+)\s*\[\s*\w*\s*\]\s*=\s*\{([^}]*)\}', re.S)
ELEM = re.compile(r'\b(\w+)\[(\d+)\]\s*=\s*&?(\w+)\s*;')
BIND = re.compile(r'gSPSegment\(\s*[\w\->+]+\s*,\s*(0x0[0-9A-Fa-f])\s*,([^;]*);')
WORD = re.compile(r'\b[A-Za-z_]\w*\b')


def arrays(skelpath):
    """segment -> [texture arrays the actor code binds to it]; each array is the list of distinct N64 texture paths of
    the skeleton's own object, in the order the code indexes them (the 3DS frames follow the same order)"""
    idx = CI.load(); out = {}; obj = skelpath.rsplit('/', 1)[0] + '/'
    for f in sorted(idx['users'].get(skelpath, ())):
        txt = open(os.path.join(CI.SRC, f), encoding='latin-1').read()
        arrs = {m.group(1): [w.strip().lstrip('&').strip() for w in m.group(2).split(',') if w.strip()] for m in ARR.finditer(txt)}
        for m in ELEM.finditer(txt):
            a = arrs.setdefault(m.group(1), []); k = int(m.group(2))
            a.extend([None] * (k + 1 - len(a)))
            if a[k] is None: a[k] = m.group(3)
        for m in BIND.finditer(txt):
            seg = int(m.group(1), 16)
            if seg not in (8, 9): continue
            for w in WORD.findall(m.group(2)):
                if w not in arrs: continue
                paths = []
                for n in arrs[w]:
                    p = idx['sym'].get(n or '')
                    if p and p.startswith(obj) and p not in paths: paths.append(p)
                if len(paths) > 1 and paths not in out.setdefault(seg, []): out[seg].append(paths)
    return {k: v for k, v in out.items() if v}


def drive(pack, c, archive, skelpath, objdir, files, log=print):
    """bind each eye or mouth material to the segment the game swaps, frame k = the k-th distinct texture of the
    actor's array (checked against 12 hand-verified faces); skipped when the pairing is not one to one"""
    segs = KN.known(('faces', skelpath), lambda: arrays(skelpath)); done = {}
    cmabs = {}
    for n, b in archive.items():
        if n.endswith('.cmab'):
            try: cmabs[n] = FC.read_cmab(b)
            except Exception: pass                       # not a texture pattern animation
    used = set()
    for seg, arrs in sorted(segs.items()):
        pairs = []
        for paths in arrs:
            names = [p.split('/')[-1] for p in paths]
            part = 'mouth' if all('Mouth' in n for n in names) else 'eye' if all('Eye' in n for n in names) else ('eye' if seg == 8 else None)
            hits = [n for n, (m, fr) in cmabs.items() if n not in used and len(fr) >= len(paths) and m < len(c.materials)
                    and c.textures[c.materials[m]['maps'][0]['tex']]['rgba'] is not None
                    and c.textures[c.materials[m]['maps'][0]['tex']]['rgba'].shape[:2] == fr[0].shape[:2]]      # an animation of this model
            for keep in (lambda n: len(cmabs[n][1]) == len(paths), lambda n: part is not None and part in n.lower().split('/')[-1]):
                if len(hits) > 1 and any(keep(n) for n in hits): hits = [n for n in hits if keep(n)]
            if len(hits) == 1: pairs.append((paths, hits[0]))
        if len(pairs) != 1:
            log('faces %s: segment %d, %d arrays paired, skipped' % (skelpath.split('/')[-1], seg, len(pairs))); continue
        paths, hit = pairs[0]; used.add(hit)
        mat, frames = cmabs[hit]
        tex = c.textures[c.materials[mat]['maps'][0]['tex']]; tex['rgba'] = frames[0]; tex['seg'] = seg << 24
        for p, rgba in zip(paths, frames): files['alt/' + p] = n64.otex(rgba, B.FMT)
        done[seg] = (hit.split('/')[-1], [p.split('/')[-1] for p in paths])
    if done: log('faces %s: %s' % (skelpath.split('/')[-1], done))
    return done
