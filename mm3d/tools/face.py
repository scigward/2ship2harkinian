"""blinking faces: a 3DS texture animation (cmab) drives the same N64 texture slot the game swaps for the eyes or the mouth"""
import struct
import numpy as np
import cmb, n64, build_mod as B


def read_cmab(b):
    """-> (material index, [rgba frames]) of a texture pattern animation"""
    m = b.find(b'mmad'); mat = struct.unpack_from('<I', b, m + 8)[0]
    o = b.find(b'txpt'); n = struct.unpack_from('<I', b, o + 4)[0]
    recs = [struct.unpack_from('<IIHHI', b, o + 8 + 24 * i) for i in range(n)]
    base = len(b) - sum(r[0] for r in recs); off = 0; frames = []
    for size, _, w, h, fm in recs:
        frames.append(cmb.decode_tex(b[base + off:base + off + size], w, h, cmb.FMT[fm])); off += size
    return mat, frames


def drive(c, cmab, seg, names, objdir, files):
    """the material's texture reads from segment seg; frame i of the animation replaces the N64 texture names[i]
    (None: a frame the game has no slot for)"""
    mat, frames = read_cmab(cmab)
    tex = c.textures[c.materials[mat]['maps'][0]['tex']]
    tex['rgba'] = frames[0]; tex['seg'] = seg
    for name, rgba in zip(names, frames):
        if name: files['alt/' + objdir + name] = n64.otex(rgba, B.FMT)
    return len(frames)


EYES = ['Open', 'Half', 'Closed', 'Right', 'Left', 'Up', 'Down', 'Wincing']
MOUTH = ['Closed', 'Half', 'Open', 'Smile']
