"""light settings of the 3DS scenes for their rooms -> lights3ds.py out.o2r: mm3d/scenes/<SCENE>/light<story state>, in the N64 layout: first with the ambient light of rooms, then with that of actors. zFar is the end of the fog / 8 in the first list and the far plane / 8 in the second"""
import sys, struct, zipfile, re; out = sys.argv[1]; sys.argv = ['x', '0', '1']
import rooms3ds as R3, actorlists as L, n64
if __name__ == '__main__':
    k = dark = 0
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        for s in L.scenes():
            b = R3.read(s.lower() + '_info.zsi'); seen = set()
            H = L.headers3(b); sky = [None if h is None else next((b[h + 8 * i + 2:h + 8 * i + 4] for i, (c, _, _) in enumerate(L.cmds(b, h)) if c == 0x11), None) for h in H]     # limit and strength of the glow
            if any(x and x[1] for x in sky): d = b''.join(x or sky[0] for x in sky); z.writestr('mm3d/scenes/%s/bloom' % s, n64.header(b'OBLB') + struct.pack('<I', len(d)) + d); print(s, [tuple(x) if x else None for x in sky])
            for i, h in enumerate(H):
                q = next(((n, w) for c, n, w in L.cmds(b, h) if c == 0x0F), None) if h else None
                if not q: continue
                E = [b[q[1] + 0x10 + 32 * j:q[1] + 0x30 + 32 * j] for j in range(q[0])]
                d = b''.join(e[k:k + 3] + e[6:0x15] + e[0x16:0x18] + struct.pack('<h', round(struct.unpack_from('<f', e, 0x18 if k else 0x1C)[0] / 8)) for k in (3, 0) for e in E)
                if i == 0: first = d
                elif d == first: continue
                assert len(d) == 44 * q[0]; z.writestr('mm3d/scenes/%s/light%d' % (s, i), n64.header(b'OBLB') + struct.pack('<I', len(d)) + d); k += 1
        for n in R3.files():       # rooms that get no light from the sun
            q = re.match(r'(.+)_(\d+)_info', n)
            if not q or q[1].upper() not in L.scenes(): continue
            b = R3.read(n); H = L.headers3(b); at = [None if h is None else next((b[h + 8 * i + 7] for i, (c, _, _) in enumerate(L.cmds(b, h)) if c == 0x12), 0) for h in H]
            for i, v in enumerate(at):
                if at[0] if v is None else v: z.writestr('mm3d/scenes/%s/%s_inside%d' % (q[1].upper(), q[2], i), n64.header(b'OBLB') + bytes(4)); dark += 1
    print(k, 'light files', dark, 'room states without sun')
