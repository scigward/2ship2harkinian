"""Build the whole mod from the two ROMs: python make_mod.py game.3ds mm.o2r out.o2r
With a texture folder and the finished mod: python make_mod.py folder mm.o2r out.o2r mod.o2r
"done/total" lines are for the window of the game, a line with "error: " is a text for the player"""
import hashlib, os, shutil, subprocess, sys, threading, time, zipfile
from concurrent.futures import ThreadPoolExecutor, as_completed

GAME, N64, OUT, *MOD = map(os.path.abspath, sys.argv[1:]); MOD = ''.join(MOD); os.chdir(os.path.dirname(os.path.abspath(__file__)))
CODE = 'af6b57b417c6d164a83361d00bafee92123368ef'  # the program of USA revision 1, the converters read tables in it
W = '../work/'                                  # one file per step
CHARS = open('characters.txt').read().split()
DROP = {'alt/objects/object_slime/gChuchuBodyDL', 'alt/objects/object_slime/gChuchuEyesDL'}  # these stay N64, and so does that scene
# (name, command, extra environment), slow ones first
STEPS = [('rooms_%d' % i, ['rooms.py', str(i), '4'], {'ROOMS': W}) for i in range(4)]
STEPS += [('hints', ['hintconv.py'], {}), ('parts', ['parts.py', W + 'none.zip'], {})]
STEPS += [('nat_%02d' % i, ['nativeall.py', W + 'nat_%02d' % i, *CHARS[i::24]], {'NOSHEET': '1'}) for i in range(24)]
STEPS += [('gi', ['gimod.py'], {}), ('places', ['places.py'], {}), ('lights', ['lights3ds.py'], {}), ('objects', ['objects.py'], {})]
STEPS += [('extra', ['playerextra.py'], {}), ('player', ['playermod.py'], {}), ('kafei', ['kafeimod.py'], {}), ('eff', ['effconv.py'], {}), ('sky', ['skymod.py'], {}), ('warp', ['warpmod.py'], {})]
STEPS += [('wave', ['wavemod.py'], {}), ('floors', ['floors.py'], {}), ('masks', ['masks.py'], {}), ('solo', ['solo.py'], {}), ('flames', ['flamemod.py'], {}), ('fairies', ['fairy.py'], {})]
STEPS += [('cow', ['cow.py', W + 'cow'], {'NOSHEET': '1'}), ('guard', ['nativeall.py', W + 'guard', 'object_link_goron/gLinkGoronShieldingSkel'], {'NOSHEET': '1', 'PAIRS': '../out/npair_guard.pkl'})]
STEPS += [('bottle', ['bottle.py'], {}), ('cutcam', ['cutcam.py'], {})]
FORMS = ['human', 'zora', 'goron', 'deku', 'kafei', 'fd']
STEPS = [('size_%s%s' % (f, i), ['plown.py', f, i], {}) for f in FORMS for i in '01'] + STEPS
FOLDERS = ('rooms_', 'nat_', 'cow', 'guard', 'size_', 'form_')    # these name their files themselves
LATE = [[('form_' + f, ['playerexact.py', f], {}) for f in FORMS], [('exact', ['playerexact.py', 'pack'], {}), ('text', ['textmod.py'], {})], [('nb', ['nbconv.py'], {'TEXTS': W + 'text.o2r'})]]
# a later part wins
ORDER = ['rooms_', 'gi', 'objects', 'nat_', 'cow', 'guard', 'fairies', 'player', 'exact', 'kafei', 'extra', 'masks', 'sky', 'eff', 'warp', 'wave', 'lights', 'floors', 'places', 'cutcam', 'solo', 'flames', 'parts', 'bottle', 'text', 'nb', 'hints', 'actorlight']


def run(step):
    name, cmd, env = step
    out = [] if name.startswith(FOLDERS) else [W + name + '.o2r']
    if name.startswith(FOLDERS[1:]): os.makedirs(W + name, exist_ok=True)
    with open(W + name + '.log', 'w') as log:
        code = subprocess.call([sys.executable, *cmd, *out], stdout=log, stderr=log, env=dict(os.environ, OPENBLAS_NUM_THREADS='1', **env))
    if code: raise RuntimeError(name)


def join(out):
    names = sorted(p for p in (os.path.join(r, f) for r, _, fs in os.walk(W) for f in fs if f.endswith('.o2r')))
    src = {}
    for o in ORDER:
        for p in names:
            if os.path.relpath(p, W).startswith(o):
                z = zipfile.ZipFile(p); src.update((n, z) for n in z.namelist())
    with zipfile.ZipFile(out + '.tmp', 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        [z.writestr(n, src[n].read(n)) for n in sorted(src) if n not in DROP and 'Z2_LAST_ZORA' not in n]
    os.replace(out + '.tmp', out)
    return len(src)


def fail(text): print('error: ' + text, flush=True); sys.exit(1)


def stop_with(game):
    while os.getppid() == game: time.sleep(1)
    os.killpg(0, 9)


def clean():
    """only in the player's folder, where the lists of the converters are in recipe"""
    if os.path.exists('../recipe'): [shutil.rmtree(d, ignore_errors=True) for d in ('../out', '../testbed', W)]


def textures():
    """a folder with the pictures of a 3DS texture pack, and the finished mod"""
    if not os.path.exists('rom.txt'): fail('This step needs the 3DS game again. Delete mods/mm3d_all.o2r and start the game to select it.')
    rom = open('rom.txt', encoding='utf-8').read()
    if not os.path.exists(rom): fail('This step needs the 3DS game again. Put it back to ' + rom)
    os.makedirs(W, exist_ok=True); run(('fromrom', ['fromrom.py'], {}))
    with open(W + 'textures.log', 'w') as log: code = subprocess.call([sys.executable, 'texpack.py', MOD, GAME, OUT + '.tmp'], stderr=log, env=dict(os.environ, TEXTS=MOD))
    if code == 3: fail('This folder has no textures for Majora\'s Mask 3D.')
    if code: raise RuntimeError('textures')
    os.replace(OUT + '.tmp', OUT)


def graphics():
    open('rom.txt', 'w', encoding='utf-8').write(GAME)      # n3ds.py reads it, also in a later texture step
    shutil.rmtree(W, ignore_errors=True); os.makedirs(W); zipfile.ZipFile(W + 'none.zip', 'w').close(); shutil.copy('actorlight.o2r', W)
    try: run(('fromrom', ['fromrom.py'], {}))
    except RuntimeError: fail('This is not a decrypted 3DS game file.')
    if hashlib.sha1(open('../out/code.bin', 'rb').read()).hexdigest() != CODE: fail('This is not the USA version (revision 1) of Majora\'s Mask 3D.')
    total = len(STEPS) + sum(map(len, LATE)) + 1; done = 0
    with ThreadPoolExecutor(max(1, min(8, os.cpu_count() - 2))) as pool:
        for group in [STEPS, *LATE]:
            for f in as_completed([pool.submit(run, s) for s in group]):
                if f.exception(): pool.shutdown(cancel_futures=True); raise f.exception()
                done += 1; print('%d/%d' % (done, total), flush=True)
    print(join(OUT), 'files', flush=True)


if __name__ == '__main__':
    sys.stdout.reconfigure(encoding='utf-8')
    if os.name == 'posix': os.setpgrp(); os.nice(10); threading.Thread(target=stop_with, args=(os.getppid(),), daemon=True).start()
    clean()
    if os.path.exists('../recipe'): shutil.copytree('../recipe', '../out')
    os.makedirs('../testbed', exist_ok=True); shutil.copyfile(N64, '../testbed/mm.o2r')
    try: textures() if MOD else graphics()
    except RuntimeError as e: fail('The step "%s" stopped. See mm3d/work/%s.log.' % (e, e))
    clean()
