"""what the 2 Ship source says about each asset: which actor files use it, and the assets those files use with it"""
import os, re, pickle

SRC = os.path.join(os.path.dirname(__file__), '..', '2ship-src', 'mm')
CACHE = os.path.join(os.path.dirname(__file__), '..', 'out', 'codeidx.pkl')


def build():
    sym = {}                                             # asset symbol -> resource path
    for root, _, fs in os.walk(os.path.join(SRC, 'assets')):
        for f in fs:
            if f.endswith('.h'):
                for m in re.finditer(r'#define d(\w+) "__OTR__([^"]+)"', open(os.path.join(root, f), encoding='latin-1').read()):
                    sym[m.group(1)] = m.group(2)
    word = re.compile(r'\b[A-Za-z_]\w*\b')
    files = {}                                           # actor/code file -> resource paths it names
    for part in ('src/overlays', 'src/code'):
        for root, _, fs in os.walk(os.path.join(SRC, part)):
            for f in fs:
                if f.endswith('.c'):
                    p = os.path.join(root, f); txt = open(p, encoding='latin-1').read()
                    used = {sym[w] for w in set(word.findall(txt)) if w in sym}
                    if used: files[os.path.relpath(p, SRC).replace('\\', '/')] = used
    users = {}
    for f, used in files.items():
        for r in used: users.setdefault(r, set()).add(f)
    return dict(sym=sym, files=files, users=users)


def load():
    if os.path.exists(CACHE): return pickle.load(open(CACHE, 'rb'))
    idx = build(); pickle.dump(idx, open(CACHE, 'wb')); return idx


def companions(path):
    """resource paths named by the files that name `path` (path is 'objects/<obj>/<name>')"""
    idx = load()
    return set().union(*[idx['files'][f] for f in idx['users'].get(path, ())]) if path in idx['users'] else set()


if __name__ == '__main__':
    idx = load()
    print(len(idx['sym']), 'symbols,', len(idx['files']), 'files')
    print(sorted(idx['users'].get('objects/object_daiku/object_daiku_Skel_00A850', ())))
    print(sorted(p for p in companions('objects/object_bal/gTingleSkel') if 'Anim' in p)[:10])
