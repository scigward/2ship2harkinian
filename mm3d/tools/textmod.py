"""Make the text mod: the 3DS wording and the 3DS letters for 2 Ship.
textmod.py out.o2r          for the game as it is (N64 letter widths)
textmod.py out.o2r 3ds      for a game with the 3DS widths in sNESFontWidths; prints that table"""
import re, sys, zipfile, struct, collections, pathlib
import numpy as np
import n64, text3ds as T

PATH = 'text/message_data_static/message_data_static'
ACC = dict(zip('ÀÁÂÄÇÈÉÊËÌÍÎÏÑÒÓÔÖÙÚÛÜßàáâäçèéêëìíîïñòóôöùúûü¡¿ª', range(0x80, 0xb0)))
VAR = {3: 0x16, 4: 0xc4, 5: 0xc8, 6: 0xcb, 7: 0xcd, 8: 0xce, 9: 0x0c, 0xa: 0x0d, 0xb: 0xd4, 0xc: 0xd7, 0xd: 0xd8, 0xe: 0xd9, 0xf: 0xda, 0x10: 0xdb, 0x11: 0xdc, 0x12: 0xdd,
       0x13: 0xde, 0x14: 0xdf, 0x15: 0xe1, 0x16: 0xe7, 0x18: 0xe8, 0x19: 0xf6, 0x1b: 0xf9, 0x1c: 0xfa, 0x1d: 0x0b, 0x33: 0xcc, 0x34: 0xd0, 0x35: 0xd1, 0x36: 0xd5}     # numbers and names
BTN = {1: 0xb0, 2: 0xb1, 3: 0xb8, 4: 0xb7, 5: 0xb5, 6: 0xb4, 0xc: 0xb6, 0x11: 0xbb, 0x18: 0xb9, 0x1b: 0xb2}     # 3DS L is N64 Z
COL = {0xb: 0, **{i: i for i in range(9)}}                                                 # 0 and b are both the plain colour
VARS = set(VAR.values()) | set(range(0xe1, 0xe7)) | {0xfb, 0xfc}
TAIL = {0x19, 0xe0, 0x1a, 0x15, 0xd2, 0x1c, 0x1d}                                        # how a message ends
ARGS = {0x14: 1, 0x1b: 2, 0x1c: 2, 0x1d: 2, 0x1e: 2, 0x1f: 2}
LONG = {0x16: (8, 64), 0xce: (12, 75), 0xcd: (11, 70), 0xde: (11, 70), 0xcc: (12, 80), 0xd0: (9, 60), 0xe7: (8, 50), 0xd4: (16, 100), 0x0c: (4, 27), 0x0d: (4, 27)}  # letters, width
N64W, WIDTH, LINES, GLYPHS, BUF = 194, 225, 4, 115, 1280 - 11                            # the widest N64 line, the width of the box; the rest is the most that the N64 messages use; msgBuf without its header
CENTER, RIGHT = 0x40, 0x80                                                                # added to the number of a shift code: what the 3DS text box does with the line


STAY = {     # messages that keep the N64 wording: the 3DS wording is about other buttons, rules, places or prices
    '3DS buttons, stick or lower screen': '0050 00ff 05e6 2a00 033e 0201 1700 1b59 1b5a 271a 271b 271c 271d 271e 271f 2724 2725 3496',
    'notebook of the 3DS': '033f 0719 0737 2163 ' + ' '.join('%04x' % i for i in range(0x2198, 0x21d0)),
    'owl statues, saving and song of time': '0bfa 0bfc 0c01 0c03 0c04 1b8a 1b98 164a 1658 165a 165e',
    'Fishing Hole': '030a 091a 0d73 0d74 1138 113c 113d 1141 1142',
    'place, order or rule changed': '0026 0936 101a 1091 1092 10d6 1473 1474 1475 1476 147a 20b5 138c 138d 1391 1392 139e 20b7 070e 09db 09dd 09de 09df 09e1 17ae 28a8 28a9 28aa 28ab',
    'boss hints': '1928 192e 1932 1933 1934 195e 1963',
    'shop goods or price': '0664 06ba 06bb 06d7 06d8 0c8c',
    'id used for another message': '083c 0849 1234 1260',
    '2 Ship searches this number': '045c 045d',
    'day title with its hours': '1bb2 1bb3 1bb4 1bb5 1bb6',
}
STAY = {int(i, 16): k for k, v in STAY.items() for i in v.split()}


class Keep(Exception):
    """this message keeps the N64 wording"""


def width_table():
    s = open(pathlib.Path(__file__).resolve().parents[1] / '2ship-src/mm/src/code/z_message_nes.c').read()
    s = s[s.index('sNESFontWidths[160]'):]
    return [float(x) for x in re.findall(r'([\d.]+)f', s[:s.index('};')])]


def codes(b):
    """N64 message -> [bytes], one per letter or code"""
    out, i = [], 0
    while i < len(b):
        n = 1 + ARGS.get(b[i], 0); out.append(b[i:i + n]); i += n
    return out


def size(line, W):
    """(width, letters) of one line"""
    w = g = 0
    for c in line:
        k = c[0]
        if k == 0x20: w += 6
        elif k == 0x14: w += 6 * (c[1] & 63)
        elif k in VARS or 0xf0 <= k: a, b = LONG.get(k, (8, 50)); g += a; w += b
        elif 0x20 < k < 0xbc: w += int(W[k - 32] * .75); g += 1
    return w, g


def pages(cs):
    """[(lines, break code)]"""
    out, lines, cur = [], [], []
    for c in cs:
        if c[0] in (0x10, 0x12, 0x1b): lines.append(cur); out.append((lines, c)); lines, cur = [], []
        elif c[0] == 0x11: lines.append(cur); cur = []
        elif c[0] != 0x13: cur.append(c)
    lines.append(cur); out.append((lines, b''))
    return out


def text(b, opts=False):
    """plain words with numbers and buttons as {xx}"""
    s = ''
    for c in codes(b):
        k = c[0]
        if k in (0x10, 0x11, 0x12, 0x13, 0x14): s += '\n' if opts and k == 0x11 else ' '
        elif 32 <= k < 127: s += chr(k)
        elif 0x80 <= k < 0xb0: s += next(a for a, v in ACC.items() if v == k)
        elif k in VARS or 0xb0 <= k < 0xbc or k >= 0xf0 or k == 0xc1: s += '{%02x}' % k
        elif opts and k in (0xc2, 0xc3): s += '\x01'
    return s if opts else re.sub(r'\s+', ' ', s).strip()


def translate(t):
    """3DS tokens -> N64 codes without the end"""
    out, i = [], 0
    t = [x for x in t if isinstance(x, str) or x[0] not in (0x37, 0x31, 0x22, 0x2a)]
    put = lambda *b: out.append(bytes(b))
    for i, x in enumerate(t):
        if isinstance(x, str):
            for ch in x:
                k = ACC.get(ch, ord(ch))
                if ch not in ACC and not 32 <= k < 127: raise Keep('letter ' + hex(k))
                put(k)
            continue
        op, nxt = x[0], t[i + 1] if i + 1 < len(t) else (0,)
        if op == 0: break
        if op == 1: put(0x11)
        elif op == 2: put(0x10)
        elif op == 0x27: put(0x17)
        elif op == 0x28: put(0x18)
        elif op == 0x3a: put(COL[x[1]])
        elif op == 0x32: put(0x1e, 0, 0)                 # the sound numbers differ, see convert
        elif op == 0x29:
            n = x[1] & 0x7fff
            if nxt[0] == 0 and not isinstance(nxt, str): put(0x1d if x[1] >> 15 else 0x1c, n >> 8, n & 255)
            else: put(0x1f, n >> 8, n & 255)
        elif op == 0x2b: put(0x19 if x[1] else 0xe0)
        elif op == 0x2c: put(0x1a)
        elif op == 0x2f: put(0xc0 + x[1])
        elif op == 0x25 and x[1] in BTN: put(BTN[x[1]])
        elif op == 0x20:                                 # the N64 codes of Rupees and hours hold the word
            if x[1] in (7, 8) or x[1] == 0x16 and 'our' in x[2]:
                while out[-1] == b' ' or out[-1][0] < 9: out.pop()
                if x[1] == 0x16 and x[2].strip(' ') not in ('hour', 'Hour'): raise Keep('hours')
            else: out.extend(bytes([ord(c)]) for c in x[3].rstrip())
        elif op in VAR: put(VAR[op] + (x[1] if op in (0x15, 0x1c) else 0))
        elif op in (0x38, 0x39): put(0x14, op - 0x38)    # a line in the middle or at the right, see convert
        else: raise Keep('code %x' % op)
    return out


INPUT = {0xc1, 0xc2, 0xc3, 0xcc, 0xd0, 0xd1, 0xd5}


def shape(b):
    """what the game reads from a message: choices and inputs in their order, shown numbers and buttons"""
    k = [c[0] for c in codes(b)]
    return [x for x in k if x in INPUT], {x for x in k if x in VARS - INPUT or 0xb0 <= x < 0xbc or x >= 0xf0}


def fits(new, old):
    """same choices, and no number that the N64 message does not have (name and hours always work)"""
    (a, b), (c, d) = shape(new), shape(old)
    return a == c and {x for x in b if not 0xb0 <= x < 0xbc} <= d | {0x16, 0xe7}


def flow(lines, W):
    """push the words that do not fit to the next line"""
    out, cur = [], []
    for n, line in enumerate(lines):
        cur = cur + ([b' '] if cur and line else []) + line
        while size(cur, W)[0] > WIDTH:
            s = [i for i, c in enumerate(cur) if c == b' ' and size(cur[:i], W)[0] <= WIDTH]
            if not s: raise Keep('long word')
            out.append(cur[:s[-1]]); cur = cur[s[-1] + 1:]
            if n + 1 < len(lines): break
        else: out.append(cur); cur = []
    if cur: out.append(cur)
    return out


def shift(w, right):
    """the code that puts a line of this width in the middle or at the right"""
    return bytes([0x14, max(0, (N64W - w) // (6 if right else 12)) | (RIGHT if right else CENTER)])


def mark(b, W):
    """the same for a message with the N64 wording, where the spaces were counted by hand"""
    out = []
    for lines, br in pages(codes(b)):
        for l in lines:
            if l and any(c[0] == 0x14 for c in l):
                w = size([c for c in l if c[0] != 0x14], W)[0]; n = sum(c[1] * 6 for c in l if c[0] == 0x14)
                i = next(i for i, c in enumerate(l) if c[0] == 0x14); l[i] = bytes([0x14, l[i][1] | (CENTER if abs(2 * n + w - N64W) <= abs(n + w - N64W) else RIGHT)])
        out.append(b'\x11'.join(b''.join(l) for l in lines) + br)
    return b''.join(out)


BOX = {(2, 0): 0, (1, 0): 0, (0, 2): 2}                                                  # N64 and 3DS box type: where the 3DS game took another box


def convert(tok, head, b, W):
    """the 3DS wording of one message in the N64 codes; raises Keep"""
    tok = [re.sub(r'\bL-(?=Target|$)', 'Z-', x) if isinstance(x, str) else x for x in tok]
    for i, x in enumerate(tok[1:], 1):                   # these N64 codes print the word Rupees themselves
        if isinstance(x, str) and tok[i - 1][0] in (7, 8, 0x13, 0x33): tok[i] = re.sub(r'^ Rupee(\(s\)|s)?', '', x)
    many = b'\xb8' in b and b'\xb9' in b                 # 3DS: four item buttons, N64: three; name them or only C
    for i in reversed([i for i, x in enumerate(tok) if x == (0x25, 3)]):
        k = i
        while tok[k] in ((0x25, 3), (0x25, 4), (0x25, 0x18), (1,), ', ', ' or ', ', or ', ' or', 'or ', ','): k += 1
        if tok[k] == (0x25, 0x1b): tok[i:k + 1] = ([(0x25, 3), ', ', (0x25, 4), ' or ', (0x25, 0x18)] if many else [(0x25, 0x1b)]) + [(1,)] * tok[i:k].count((1,))
    old = codes(b); new = translate(tok)
    if not old or old[-1] != b'\xbf': raise Keep('N64 end')
    end = lambda c: c[-1:] if c and c[-1][0] in TAIL else []
    while new and new[-1][0] in (*range(9), 0x18, 0x20) and any(c[0] in TAIL for c in new): new.pop()
    te, tn = end(old[:-1]), end(new)
    new = new[:len(new) - len(tn)]
    if any(c[0] in TAIL - {0x1c, 0x1d} for c in new) or any(c[0] in TAIL for c in old[:-1 - len(te)]): raise Keep('end in the middle')
    if not fits(b''.join(new), b): raise Keep('buttons or numbers')
    # sounds: the N64 numbers in their order
    so = [c for c in old if c[0] == 0x1e]; sn = [i for i, c in enumerate(new) if c[0] == 0x1e]
    if len(so) == len(sn):
        for i, c in zip(sn, so): new[i] = c
    elif so and sn: new = [so[0] if i == sn[0] else c for i, c in enumerate(new) if i not in sn[1:]]
    else:
        new = [c for c in new if c[0] != 0x1e]
        if so and old[0][0] == 0x1e: new = so[:1] + new
    P, O = pages(new), pages(old)
    out = []
    for n, (lines, br) in enumerate(P):
        while len(lines) > 1 and not size(lines[-1], W)[1]: lines[-2] = lines[-2] + [c for c in lines[-1] if c != b' ']; lines.pop()
        last = n == len(P) - 1
        ch = [i for i, l in enumerate(lines) if any(c[0] in (0xc2, 0xc3) for c in l)]
        if ch:                                           # the options stay on their N64 lines
            ol = O[-1][0]; oc = [i for i, l in enumerate(ol) if any(c[0] in (0xc2, 0xc3) for c in l)]
            if not last or not oc: raise Keep('choice page')
            q = lines[:ch[0]]; op = lines[ch[0]:]
            while q and not size(q[-1], W)[1]: x = q.pop(); op[0] = [c for c in x if c != b' '] + op[0]
            q = flow(q, W)
            if len(op) != len(ol) - oc[0]: raise Keep('options')
            if len(q) > oc[0]:                           # the question goes to its own page
                out.append((q[:len(q) - oc[0]], b'\x10')); q = q[len(q) - oc[0]:]
            lines = q + [[b' ']] * (oc[0] - len(q)) + op
            if any(size(l, W)[0] > WIDTH - 10 for l in op): raise Keep('option width')
            out.append((lines, br)); continue
        lines = flow(lines, W) if any(size(l, W)[0] > WIDTH for l in lines) else lines
        if head[1] >> 4 == 0 and any(c[0] == 0x14 for l in lines for c in l):       # signs: middle the lines with spaces
            for l in lines:
                k = [i for i, c in enumerate(l) if c[0] == 0x14]
                if k: l[k[0]] = shift(size([c for c in l if c[0] != 0x14], W)[0], l[k[0]][1])
        else: lines = [[c for c in l if c[0] != 0x14] for l in lines]
        while len(lines) > LINES or sum(size(l, W)[1] for l in lines) > GLYPHS:
            k = min(LINES, (len(lines) + 1) // 2); out.append((lines[:k], b'\x10')); lines = lines[k:]
        out.append((lines, br))
    r = b''.join(b'\x11'.join(b''.join(l) for l in lines) + br for lines, br in out) + b''.join(te) + b'\xbf'
    return r


def check(r, b, W):
    """read the message again as the game does"""
    cs = codes(r); old = codes(b)
    assert cs[-1] == b'\xbf' and b'\xbf' not in cs[:-1] and len(r) <= BUF, 'end'
    t = lambda c: c[-2] if len(c) > 1 and c[-2][0] in TAIL else b''
    assert t(cs) == t(old), 'tail'
    assert fits(r, b), 'shape'
    P = pages(cs)
    for lines, br in P:
        z = [size(l, W) for l in lines]
        assert len(lines) <= LINES and max(w for w, _ in z) <= WIDTH and sum(g for _, g in z) <= GLYPHS, z
        assert sum(sum(c[1] & 63 if c[0] == 0x14 else len(c) for c in l) for l in lines) + sum(g for _, g in z) // 3 < 200, 'decoded'
        f = [c[0] for l in lines for c in l]             # instant text must have an end on its page
        if 0x17 in f: assert br or 0x18 in f[len(f) - f[::-1].index(0x17):] or t(cs)[:1] in (b'\x19', b'\xe0', b'\x1a'), 'instant text'
    a, o = pages(cs)[-1][0], pages(old)[-1][0]
    c = lambda p: [i for i, l in enumerate(p) if any(x[0] in (0xc2, 0xc3) for x in l)]
    assert c(a) == c(o) and (not c(a) or len(a) == len(o)), 'choice line'


def build(z, M, W):
    """[(header, new bytes, reason or None, N64 bytes)]"""
    out = []
    for h, b in T.n64(z.read(PATH)):
        r, why = b, None
        try:
            if h[0] not in M: raise Keep('not on the 3DS')
            if h[0] in STAY: raise Keep(STAY[h[0]])
            if len(b) < 2: raise Keep('empty on the N64')
            r = convert(M[h[0]][1], h, b, W)
            if b[-2] == 0x1a and len(pages(codes(r))) > len(pages(codes(b))): raise Keep('box without a next page')
            try: check(r, b, W)
            except AssertionError as e: raise Keep('check %s' % e)
            k = M[h[0]][0][3]; ty = k >> 4 & 15; pl = k >> 8 & 15
            h = (h[0], BOX.get((h[1], ty), h[1]), h[2] & 15 | (pl if h[2] >> 4 != 7 else 7) << 4, *h[3:])
        except Keep as e: r, why = mark(b, W) if h[1] in (0, 1, 2, 6, 8) and b'\x14' in b else b, str(e)
        out.append((h, r, why, b))
    return out


CHARS = {**{k: chr(k) for k in range(33, 127)}, **{v: k for k, v in ACC.items()}}         # not the button pictures B0-BB


def texture(L, ch, w):
    """one letter as I4 16x16, in the middle of its width; both games have the base line on row 11 then"""
    c = L[ch][0]; x = np.flatnonzero(c.any(0)); c = c[1:17, x[0]:x[-1] + 1]
    t = np.zeros((16, 16), np.uint8); o = max(0, int(w - c.shape[1]) // 2); t[:, o:o + c.shape[1]] = c
    return (t[:, ::2] << 4 | t[:, 1::2]).tobytes()


if __name__ == '__main__':
    z = zipfile.ZipFile('../testbed/mm.o2r'); F = T.files(); W = width_table()
    M = T.messages(F['/message/us/use.gmsg']); L = T.letters(F['/message/ltn16.gzf'])
    if '3ds' in sys.argv[2:]:
        for k, ch in CHARS.items(): W[k - 32] = float(L[ch][1])
        print('f32 sNESFontWidths[160] = {', ', '.join('%.1ff' % w for w in W), '};')
    R = build(z, M, W)
    old = z.read(PATH)
    new = old[:0x44] + b''.join(struct.pack('<HBB4HI', *h[:7], len(r)) + r for h, r, _, _ in R)
    files = {'alt/' + PATH: new}
    for n in z.namelist():
        m = re.fullmatch(r'nes_font_static/gMsgChar(..)\w+Tex', n)
        if m and int(m[1], 16) in CHARS: k = int(m[1], 16); files['alt/' + n] = z.read(n)[:-128] + texture(L, CHARS[k], W[k - 32])
    n64.write_o2r(sys.argv[1], files)
    # read the file again
    y = zipfile.ZipFile(sys.argv[1]); N = T.n64(z.read(PATH)); Q = T.n64(y.read('alt/' + PATH))
    assert [(h[0], *h[3:]) for h, _ in N] == [(h[0], *h[3:]) for h, _ in Q] and len(y.namelist()) == len(CHARS) + 1
    for (h, b), (_, q), (_, _, why, _) in zip(N, Q, R):
        assert b''.join(codes(q)) == q and len(q) <= BUF
        assert (q == b or b'\x14' in b) if why else check(q, b, W) is None
    for n in y.namelist()[1:]: assert len(y.read(n)) == len(z.read(n[4:])) and y.read(n)[:-128] == z.read(n[4:])[:-128]
    print(collections.Counter(w or '3DS wording' for _, _, w, _ in R).most_common())
    print('read again: %d messages and %d letters, longest message %d of %d bytes' % (len(Q), len(CHARS), max(len(q) for _, q in Q), BUF))
