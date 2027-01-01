"""The Sheikah Stone of the 3DS game for our mod: python hintconv.py out.o2r. Movies and stills as MPEG-1, the stone as a model"""
import glob, io, math, os, pickle, struct, sys, zipfile
from concurrent.futures import ThreadPoolExecutor
from fractions import Fraction
import av, numpy as np
import cmb, model3, n64
H = '../out/hint/'
blob = lambda b: n64.header(b'OBLB') + struct.pack('<I', len(b)) + b

def movie(p):
    """The packets of a moflex are the left and the right eye in turn. A still becomes a movie of one picture"""
    if p.endswith('moflex'): c = av.open(p); frames = (f for i, f in enumerate(c.decode(video=0)) if i % 2 == 0); q = 3
    else:
        b = open(p, 'rb').read(); b = b[b.index(b'ctxb'):]; w, h, f, t = struct.unpack_from('<4H', b, 0x2C); im = cmb.decode_tex(b[0x48:], w, h, cmb.FMT[t << 16 | f])[::-1]
        frames = [av.VideoFrame.from_ndarray(np.ascontiguousarray(im[:240, :400, :3], np.uint8), 'rgb24')]; q = 2
    b = io.BytesIO(); o = av.open(b, 'w', format='mpeg1video'); v = o.add_stream('mpeg1video', 30, {'mbd': 'rd', 'trellis': '2', 'g': '30'}, width=400, height=240, pix_fmt='yuv420p'); v.codec_context.qmin = v.codec_context.qmax = q; v.codec_context.bit_rate = 8000000
    for n, f in enumerate(frames): f = f.reformat(format='yuv420p'); f.pts, f.time_base = n, Fraction(1, 30); f.pict_type = 0; o.mux(v.encode(f))
    o.mux(v.encode(None)); o.close(); return os.path.basename(p).split('.')[0], b.getvalue()

def stone(files):
    F = pickle.load(open(H + 'stone.pkl', 'rb')); raw = F['model/hintstone.cmb']; c = cmb.load(raw); every = range(len(c.mesh_data)); mv = model3.tracks(F['misc/hintstone.cmab'])
    # With a new hint the marks pulse green, a half turn of the sine in 27.5 frames, and the lights in the opening show
    glow = [(0, 33, 1, [200 / 255 * abs(math.sin(math.pi * i / 55)) for i in range(56)]), (2, 51, 1, [1., 1.])]
    b = F['collision/hintstone_bgdatainfo.zsi'][16:]; poly = [struct.unpack_from('<4H4hf', b, 0x4C + 20 * i) for i in range(13)]        # 11 points and 13 triangles
    files['mm3d/hints/shape'] = blob(b[8:8 + 66] + bytes(2) + b''.join(struct.pack('<4H4h', *p[:7], round(p[8])) for p in poly))
    files['mm3d/hints/stone'] = model3.model(c, raw, every, mv + [(2, 51, 1, [0., 0.])], files); files['mm3d/hints/stone_new'] = model3.model(c, raw, every, mv + glow, files)

if __name__ == '__main__':
    files = {}; stone(files)
    with ThreadPoolExecutor(2) as ex:
        for n, b in ex.map(movie, sorted(glob.glob(H + '*.moflex') + glob.glob(H + '*.jslide'))): files['mm3d/hints/' + n] = blob(b)
    files['mm3d/ui/movie'] = n64.header(b'OTEX', 1) + struct.pack('<4I2fI', 1, 400, 240, 2, 1, 1, 400 * 240 * 4) + b'\0\0\0\xff' * 400 * 240
    with zipfile.ZipFile(sys.argv[1], 'w', zipfile.ZIP_DEFLATED) as z:
        for n, b in files.items(): z.writestr(n, b)
    print(len(files), 'files', round(os.path.getsize(sys.argv[1]) / 1e6, 1), 'MB')
