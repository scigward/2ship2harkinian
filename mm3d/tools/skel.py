"""N64 skeletons from mm.o2r: limbs, hierarchy, rest pose"""
import struct
import numpy as np
import n64dl


class Rd:
    def __init__(s, b, p=0x40): s.b, s.p = b, p
    def u(s, f):
        v = struct.unpack_from('<' + f, s.b, s.p); s.p += struct.calcsize('<' + f); return v if len(v) > 1 else v[0]
    def string(s):
        n = s.u('I'); t = s.b[s.p:s.p + n].decode('ascii', 'replace'); s.p += n; return t


def read_limb(b):
    r = Rd(b)
    L = {}
    L['type'] = r.u('b'); r.u('b'); r.string(); r.u('H')
    for _ in range(r.u('I')):
        r.u('H'); 
        for _ in range(r.u('i')): r.p += 2 + 2 + 2 + 1 + 1 + 1 + 1
        for _ in range(r.u('i')): r.p += 1 + 2 + 2 + 2 + 1
    r.string(); r.p += 12 + 6
    r.string(); r.string()
    L['dl'] = r.string(); L['dl2'] = r.string()
    L['pos'] = np.array(r.u('hhh'), float)
    L['child'] = r.u('B'); L['sibling'] = r.u('B')
    return L


def read_skeleton(pack, name):
    b = pack.read(name)
    r = Rd(b)
    S = dict(type=r.u('b'), limb_type=r.u('b'), count=r.u('I'), dcount=r.u('I'), table_type=r.u('b'), path=name)
    n = r.u('I')
    S['limbs'] = []
    for _ in range(n):
        p = r.string()
        if p in pack.z.NameToInfo:
            S['limbs'].append(dict(read_limb(pack.read(p)), path=p))
        else:
            S['limbs'].append(None)
    return S


def rest_pose(S):
    """world translation of every limb with all rotations zero"""
    n = len(S['limbs']); W = [None] * n

    def walk(i, parent):
        if i == 0xFF or i >= n or W[i] is not None or S['limbs'][i] is None: return
        W[i] = parent + S['limbs'][i]['pos']
        walk(S['limbs'][i]['child'], W[i])
        walk(S['limbs'][i]['sibling'], parent)
    walk(0, np.zeros(3))
    return W


def strip(p):
    return p[7:] if p.startswith('__OTR__') else p


SEGS = {}      # limb -> texture segment per triangle of the last limb_geometry call (8, 9: eye and mouth slots)


def limb_geometry(pack, S, W):
    """-> {limb index: (tris (N,3,3) in world space, local tris). W: joint positions (n,3) or 4x4 pose matrices"""
    out, mats = {}, None; SEGS.clear()
    for i, L in enumerate(S['limbs']):
        if L is None or W[i] is None or not L['dl']: continue
        dl = strip(L['dl'])
        if dl not in pack.z.NameToInfo: continue
        w = np.asarray(W[i])
        if w.shape == (4, 4):        # flex lists load some vertices in another limb's matrix (segment 0x0D)
            if mats is None:
                order = [l for l, Q in enumerate(S['limbs']) if Q and Q.get('dl')]
                mats = {k: np.asarray(W[l], float) for k, l in enumerate(order) if W[l] is not None}
            g = n64dl.geometry(pack, dl, mats=mats, start=w)
            if not len(g['tris']): continue
            inv = np.linalg.inv(w); out[i] = (g['tris'], g['tris'] @ inv[:3, :3].T + inv[:3, 3]); SEGS[i] = g['seg']
            continue
        g = n64dl.geometry(pack, dl)
        if not len(g['tris']): continue
        out[i] = (g['tris'] + w, g['tris']); SEGS[i] = g['seg']
    return out


def read_anim(pack, name):
    """Normal animation -> dict(frames, vals, idx (n,3), smax) or None"""
    b = pack.read(name)
    if len(b) < 0x50 or b[4:8] != b'MNAO': return None
    r = Rd(b)
    t = r.u('I')
    if t == 1: return read_player_anim(pack, b, r)
    if t != 0: return None
    A = dict(frames=r.u('h'))
    n = r.u('I'); A['vals'] = np.array(struct.unpack_from('<%dH' % n, b, r.p), np.uint16); r.p += 2 * n
    m = r.u('I'); A['idx'] = np.array(struct.unpack_from('<%dH' % (3 * m), b, r.p), int).reshape(m, 3); r.p += 6 * m
    if name.endswith('object_kbt_Anim_004274'): A['idx'] = np.vstack([A['idx'], np.zeros((3, 3), int)])     # too short in the game, 2 Ship fills it with zeros too
    A['smax'] = r.u('h')
    return A


def read_player_anim(pack, b, r):
    """Link animation header -> same dict as a Normal animation (66 joint values then one face value per frame)"""
    frames = r.u('h'); path = r.string()
    d = pack.read(strip(path)); n = struct.unpack_from('<I', d, 0x40)[0]
    raw = np.array(struct.unpack_from('<%dH' % n, d, 0x44), np.uint16)
    if n != frames * 67: return None
    fr = raw.reshape(frames, 67)[:, :66]
    A = dict(frames=frames, smax=0, face=raw.reshape(frames, 67)[:, 66])
    A['vals'] = fr.T.reshape(-1).astype(np.uint16)
    A['idx'] = (np.arange(66).reshape(22, 3)) * frames
    return A


def _rot(x, y, z):
    cx, sx, cy, sy, cz, sz = np.cos(x), np.sin(x), np.cos(y), np.sin(y), np.cos(z), np.sin(z)
    X = np.array([[1, 0, 0], [0, cx, -sx], [0, sx, cx]])
    Y = np.array([[cy, 0, sy], [0, 1, 0], [-sy, 0, cy]])
    Z = np.array([[cz, -sz, 0], [sz, cz, 0], [0, 0, 1]])
    return Z @ Y @ X


def pose(S, A, frame=0):
    """forward kinematics: list of 4x4 world matrices per limb (None where the limb is missing)"""
    n = len(S['limbs']); M = [None] * n
    def val(j, a):
        i = int(A['idx'][j][a])
        return int(A['vals'][i + frame]) if i >= A['smax'] else int(A['vals'][i])
    def s16(v): return v - 65536 if v >= 32768 else v
    def walk(i, parent):
        if i == 0xFF or i >= n or M[i] is not None or S['limbs'][i] is None: return
        L = S['limbs'][i]
        pos = L['pos'] if i else np.array([s16(val(0, a)) for a in range(3)], float)
        ang = [s16(val(i + 1, a)) * np.pi / 32768 for a in range(3)]
        m = np.eye(4); m[:3, :3] = _rot(*ang); m[:3, 3] = pos
        M[i] = parent @ m
        walk(L['child'], M[i]); walk(L['sibling'], parent)
    walk(0, np.eye(4))
    return M


def anims_for(pack, obj, nlimbs, skelpath=None):
    """animations of the object that fit the skeleton; with none, the ones the actor code plays with this skeleton"""
    out = []
    for n in pack.names:
        if n.startswith('objects/%s/' % obj) and (n.endswith('Anim') or '_Anim_' in n.split('/')[-1]):
            A = read_anim(pack, n)
            if A is not None and len(A['idx']) >= nlimbs + 1: out.append((n, A))     # the game reads only the first limbs + 1 entries
    if not out and skelpath:
        import codeidx
        for n in sorted(codeidx.companions(skelpath)):
            if ('Anim' in n.split('/')[-1]) and n in pack.z.NameToInfo:
                A = read_anim(pack, n)
                if A is not None and len(A['idx']) == nlimbs + 1: out.append((n, A))
    if not out and skelpath:      # Hylian townsfolk play the shared EnHy animations of object_os_anime
        for n in pack.names:
            if n.startswith('objects/object_os_anime/') and 'Anim' in n:
                A = read_anim(pack, n)
                if A is not None and len(A['idx']) == nlimbs + 1: out.append((n, A))
    return out
