"""The notebook and the pause pages of the 3DS game for our mod -> nbconv.py out.o2r. Writes the 3DS sheets, a letter sheet, one data file and the C header with the group names"""
import os, re, struct, sys, zipfile, numpy as np
import pickle
from PIL import Image
import cmb, lzs, mfl, mm3d, model3, n64, sched3ds, text3ds as T, textmod
SHEETS = {3: 'icons', 4: 'numbers', 5: 'bg_low', 7: 'buttons', 8: 'menu', 9: 'day', 0xB: 'parts', 0x10: 'bg_up', 0x17: 'quests', 0x18: 'schedule', 17: 'masks', 19: 'gear', 20: 'items', 22: 'world', 21: 'dungeon', 10: 'popup', 15: 'hud', 14: 'touch', 35: 'hints', 36: 'got', 12: 'plate', 2: 'ascii', 37: 'files', 38: 'startup', 30: 'options', 29: 'volume', 1: 'saving'}
IDS = list(SHEETS)
# How an entry shows in the N64 save when it has no flag of its own: w = flag in weekEventReg, t = a text opens (in a scene, on a day),
# c = chest flag of a scene, g = color of a gossip stone
WHERE = '''22 w50.01 w51.80|32 t86|33 t5a3 t5a4|34 w23.02|35 t59f t5a0|36 t3b|37 t96|38 w17.80|39 w61.10|40 w61.80|41 w62.04|42 w62.20|43 w10.08|44 w59.08|45 w13.40
46 w59.20|47 w59.10|48 w32.02|49 w22.10|50 w22.20|51 w22.40|52 w22.80|53 t2b66,d1|54 t2b66,d2|55 t2b66,d3|56 w63.20|57 t0c,TAKARAYA|58 w14.10|59 w14.20|60 w14.40|61 w14.80
62 w79.80|63 g1|64 g3|65 g0|66 g2|67 w90.10|68 w52.40|69 w53.02|70 w87.04 w87.08|71 w34.40|72 t878|73 t8e|74 w22.04|75 td05|76 w37.10|77 t88|78 w18.80|79 w41.08|80 t38|81 t39
82 w33.02|83 w33.01|84 w32.40|85 w32.80|86 w35.80|87 w8.20|88 w56.02|89 cKINDAN2,0|90 t95 t6e|91 w32.01|92 t126f|93 w23.80|94 w25.01|95 t12be|96 t12ac t12ae|97 t122b|98 t120f|99 w39.20
100 w82.10|101 t1ba8|102 cHAKASHITA,0|103 cDANPEI2TEST,0|104 w54.40|105 cRANDOM,10|106 t2223,LAST_DEKU|107 t2223,LAST_GORON|108 t2223,LAST_ZORA|109 t2223,LAST_LINK|110 w84.20|113 w32.04|117 t1c|118 t5f|119 w23.20|120 t1d'''
# The N64 game gives these two prizes the other way round
SWAP = {72: ('empty bottle', 'Piece of Heart', 96), 103: ('Piece of Heart', 'empty bottle', 15)}
# The texts that name the N64 buttons, and the font with their signs
TEXTS, FONT = os.environ.get('TEXTS', '../out/text55.o2r'), '../testbed/mm.o2r'
BUTTONS = {0xB0: ('B0ButtonATex', (80, 90, 255)), 0xB1: ('B1ButtonBTex', (70, 255, 80)), 0xB2: ('B2ButtonCTex', (255, 255, 50)), 0xB4: ('B4ButtonRTex', (180, 180, 200)), 0xBB: ('BBControlStickTex', (180, 180, 200))}
# The 3DS buttons in the texts of the options: L, then the circle pad with an arrow or without
PADS = {5: 0xD0, 17: 0xD1, 18: 0xD2, 19: 0xD3, 20: 0xD4, 21: 0xD5}
SONGS = "Sonata of Awakening|Goron Lullaby|New Wave Bossa Nova|Elegy of Emptiness|Oath to Order|Saria's Song|Song of Time|Song of Healing|Epona's Song|Song of Soaring|Song of Storms|Sun's Song".split('|')
SRC = '../2ship-src/mm/include/tables/scene_table.h'

# The meshes of the world map: always there, then with the Tingle map of each region, in the order of the N64 cloud bits
MAP = [(0, 1, 2), (3,), (4, 5, 6, 19, 20, 21), (7, 8, 18), (9,), (10, 11, 12, 15, 16), (13, 14, 17)]
# The region names on the map: place in the sheet and color of the edge
LABELS = [(0, 133, 144, 18, 255, 78, 76), (404, 63, 96, 20, 0, 90, 20), (404, 42, 96, 20, 20, 160, 196), (0, 38, 144, 18, 60, 150, 20), (404, 0, 96, 20, 15, 47, 220), (404, 21, 96, 20, 255, 87, 4)]

def scenes(): return {m[2] or m[3]: int(m[1], 16) for m in re.finditer(r'/\* 0x(\w+) \*/ DEFINE_SCENE(?:\(\w+, *SCENE_(\w+)|_UNSET\(SCENE_(\w+))', open(SRC).read())}
def rules():
    S = scenes(); out = []
    for part in WHERE.replace('\n', '|').split('|'):
        e, *R = part.split()
        for r in R:
            k, (a, *b) = r[0], r[1:].split(','); b = b[0] if b else ''
            if k == 'w': reg, bit = a.split('.'); q = (0, int(reg), int(bit, 16), 0, 0xFFFF)
            if k == 't': q = (1, int(b[1]) if re.match(r'd\d', b) else 0, 0, int(a, 16), 0xFFFF if not b or b[0] == 'd' and b[1:].isdigit() else S[b])
            if k == 'c': q = (2, int(b), 0, 0, S[a])
            if k == 'g': q = (3, int(a), 0, 0, 0xFFFF)
            out.append((int(e), *q))
    return out

class Text:
    """one byte for each letter: 1-0xEF letter, F0-F3 colors normal red blue pink, F4 the number, F5 new line, F6-F8 lottery numbers of a day, F9 the Bombers' code, FA-FD green yellow light blue orange, 0 end. D8-DF are pictures"""
    def __init__(s, M, L):
        s.M, s.L, s.pool, s.at, s.chars = M, L, bytearray(1), {}, {}
        for c in '0123456789\1': s.char(c)
    def add(s, i, swap=None):
        if (i, swap) in s.at: return s.at[i, swap]
        if i not in s.M: return 0
        out = bytearray()
        for t in s.M[i][1]:
            if isinstance(t, str):
                if swap: t = t.replace(*swap[:2])
                out += bytes(s.char(c) for c in t)
            elif t[0] == 1: out.append(0xF5)
            elif t[0] == 0x3A: out.append({1: 0xF1, 3: 0xF2, 6: 0xF3, 2: 0xFA, 4: 0xFB, 5: 0xFC, 8: 0xFD}.get(t[1], 0xF0))
            elif t[0] == 0x1E: out.append(0xF4)
            elif t[0] == 0x11: out.append(0xF5 + t[1])
            elif t[0] == 0x14: out.append(0xF9)
            elif t[0] == 0x25: out.append(PADS.get(t[1], 0xDF))
            elif t[0] not in (0, 0x31): NEW.add((t[0], i))
        at = len(s.pool); s.pool += out + b'\0'; s.at[i, swap] = at; return at
    def raw(s, b):
        at = len(s.pool); s.pool += b + b'\0'; return at
    def n64(s, b):
        """a text in the format of the N64 game"""
        out = bytearray()
        for c in b:
            if c == 0xBF: break
            if c <= 8: out.append((0xF0, 0xF1, 0xFA, 0xF2, 0xFB, 0xFC, 0xF3)[c])
            elif c in (0x10, 0x11, 0x12):
                if out[-1] != 0xF5: out.append(0xF5)
            elif c in BUTTONS: out.append(0xD8 + list(BUTTONS).index(c))
            elif c != 0x13: out.append(s.char(chr(c)))
        return s.raw(out) if out else 0
    def char(s, c):
        if c == '\n': return 0xF5
        assert c in s.L or c == '\1', repr(c)
        # fixed places, because the game writes numbers itself
        i = s.chars.setdefault(c, 0xDF if c == '\1' else 0xE0 + int(c) if c.isdigit() else len(s.chars) + 1)
        assert c == '\1' or c.isdigit() or i < 0xD0; return i
NEW = set()

def groups():
    """name -> pictures from back to front, with places as in the 3DS layout"""
    F = lambda n: [q for q in mfl.flat(mfl.find(n), hide=lambda a, b: False) if q[1] != 3][::-1]
    pick = lambda n, *w: [q for q in F(n) if any(re.search(x, q[0]) for x in w)]
    G = {}
    G['TITLE'] = pick('SubMenuTitle', 'menu_title_base', 'ber_shadow'); G['CLOCK'] = pick('SubMenuTitle', 'bb0')
    G['SLIDE_PAD'] = pick('UpQuestlist', 'slide_pad_g'); G['CATEGORY'] = pick('QuestCategoryPlate', 'category_plate_pane'); G['CATEGORY_LIGHT'] = pick('QuestCategoryPlate', 'light_frame')
    G['PLATE'] = pick('QuestPlate', 'plate_def'); G['PLATE_SELECTED'] = pick('QuestPlate', 'plate_sel'); G['PLATE_NEW'] = pick('QuestPlate', 'text_new/'); G['PLATE_CURSOR'] = pick('CursorQuestPlate', 'base_g')
    G['PAPER'] = pick('MenuQuestlist', 'qld_pane', 'place_name_local'); G['RETURN'] = pick('BtnReturn', '.'); G['LINE'] = pick('MenuQuestlist', 'line_base')
    G['BUTTON_SCHEDULE'] = pick('MenuQuestlist', 'btn_schedule'); G['BUTTON_EVENTS'] = pick('MenuSchedule', 'ev_list', 'eve_list')
    G['EVENT_CURSOR'] = pick('CursorEventCharSeal', 'cursor_event/'); G['EVENT_LEFT'] = pick('CursorEventCharSeal', 'direct_left'); G['EVENT_RIGHT'] = pick('CursorEventCharSeal', 'direct_right')
    G['DAYS'] = pick('UpSchedule', 'title_g'); G['RULER'] = pick('UpSchedule', 'line_decoration', 'disp6', 'bb_for_icon')
    G['ROW'] = pick('ScheBaseUp', 'day123'); G['ROW_CURSOR'] = pick('CursorScheFrame', 'frame_def'); G['ROW_NEW'] = pick('TextNew', '.'); G['HAPPY'] = pick('HappySeal', '.')
    for i in range(3): G['PANEL%d' % i] = pick('ScheBaseBottom', 'sche_base%d' % i)
    G['TIME'] = pick('MenuSchedule', 'bb_event_time'); G['PORTRAIT'] = pick('MenuSchedule', 'char_seal_g/char_seal_pane')
    for k, b in ('DAYS', 'btn_3days_g'), ('DAYS_SMALL', 'btn_3days01_g'), ('MOON', 'btn_moon_g'), ('HEARTS', 'btn_kakera_g'), ('FAIRIES', 'btn_hagure_g'): G['HINT_%s_BASE' % k] = pick('MenuHintMovie', b + '/bb'); G['HINT_' + k] = pick('MenuHintMovie', b + '/btn_')
    G['HINT_REGION_BASE'] = pick('MenuHintMovie', 'btn_swamp_l/.*/bb$'); G['HINT_REGION'] = pick('MenuHintMovie', 'btn_swamp_l/.*btn_category_g')
    G['HINT_PLATE_BASE'] = pick('HintPlate', '/bb_'); G['HINT_PLATE'] = pick('HintPlate', 'hint_plate/'); G['HINT_SEEN'] = pick('HintPlate', 'check_mark'); G['HINT_CLEAR'] = pick('HintPlate', 'clear_text'); G['HINT_GOT'] = pick('HintPlate', 'get_text')
    G['HINT_NEW'] = pick('HintUpdateIcon', 'icon_update'); G['HINT_COMPLETE'] = pick('HintCompIcon', '.'); G['HINT_PAGE'] = pick('MenuHintMovieHint', 'page_g/bb'); G['HINT_FRAME'] = pick('UpHintMenu', 'center_g/frame_c')
    for k in 'UP', 'DOWN': G['HINT_' + k + '_BASE'] = pick('MenuHintMovieHint', 'btn_direct_%s_g/bb' % k.lower()); G['HINT_' + k] = pick('MenuHintMovieHint', 'btn_direct_%s_g/btn' % k.lower())
    G['FILE_DETAIL'] = pick('UpPlateDetail', 'plate_base_g'); G['FILE_PLATE'] = pick('FilePlate', 'bb_file_plate', 'btn_file_plate'); G['FILE_MESSAGE'] = pick('MenuFileSelect', 'bb_message_g')
    G['FILE_DETAIL'] = [(*q[:4], 95.5, *q[5:8], 95.5 / 512, *q[9:]) if 'bb_note' in q[0] else q for q in G['FILE_DETAIL']]   # the bright note of a texture pack begins in the last pixel
    for k in 'START', 'COPY', 'DELETE', 'OPTION': G['FILE_' + k] = pick('MenuFileSelect', 'start_g/.*btn_%s_g' % k.lower())
    G['WINDOW'] = pick('PopupWindow', 'window_g/')
    for k in 'YES', 'NO', 'CANCEL', 'DELETE', 'QUIT', 'OVERWRITE': G['WINDOW_' + k] = pick('PopupWindow', 'btn_%s_g' % k.lower())
    for n, g in G.items(): assert g and all(q[1] == 4 or q[10] in IDS for q in g), (n, g)
    return G

def picture(p):
    """a texture that the renderer takes as one image of any size"""
    return n64.header(b'OTEX', 1) + struct.pack('<4I2fI', 1, p.shape[1], p.shape[0], 2, 1, 1, p.size) + p.astype(np.uint8).tobytes()
def letters(t, K=1, cell=lambda c, a: a * 17, get=mfl.texture):
    """a sheet of 16x16 cells of 20x20: white letters with their alpha, the flag in its own colors. cell: letter, its small picture -> its picture at K times the size"""
    im = np.zeros((320 * K, 320 * K, 4), np.uint8); im[..., :3] = 255; W = bytearray(256)
    parts = get(mfl.textures()[0xB]); flag = parts[80 * K:96 * K, 96 * K:112 * K]
    for n, i in PADS.items():
        y, x = i // 16 * 20 + 2, i % 16 * 20 + 1; v, u_ = n // 10 * 16, 96 + n % 10 * 16
        im[y * K:(y + 16) * K, x * K:(x + 16) * K] = parts[v * K:(v + 16) * K, u_ * K:(u_ + 16) * K]; W[i] = 16
    for c, i in t.chars.items():
        y, x = i // 16 * 20 + 1, i % 16 * 20 + 1
        if c == '\1': im[(y + 1) * K:(y + 17) * K, x * K:(x + 16) * K] = flag; W[i] = 16; continue
        a, w, l = t.L[c]; a = cell(c, a)[:, l * K:]; im[y * K:y * K + a.shape[0], x * K:x * K + a.shape[1], 3] = a; W[i] = w
    with zipfile.ZipFile(FONT) as z:
        for i, (n, color) in enumerate(BUTTONS.values(), 0xD8):
            b = np.frombuffer(z.read('nes_font_static/gMsgChar' + n), np.uint8)[-128:]; y, x = i // 16 * 20 + 1, i % 16 * 20 + 1
            a = np.stack([b >> 4, b & 15], 1).reshape(16, 16) * 17; s = slice(y * K, (y + 16) * K), slice(x * K, (x + 16) * K); im[(*s, slice(3))] = color; im[(*s, 3)] = np.asarray(Image.fromarray(a.astype(np.uint8)).resize((16 * K, 16 * K), Image.BICUBIC)); W[i] = 16
    return im, bytes(W)

def icon(i):
    """the 3DS icon of an N64 item"""
    for a, b, d in (0, 4, 0), (6, 0xA, 1), (0xC, 0x10, 2), (0x12, 0x1B, 3), (0x1D, 0x25, 4), (0x28, 0x2C, 6), (0x2D, 0x30, 6), (0x32, 0x4F, 2), (0x51, 0x58, 2), (0x5A, 0x5B, 3), (0x5D, 0x60, 4), (0x6D, 0x6F, 16), (0x70, 0x70, 16):
        if a <= i <= b: return i - d
    return 15
def items(t):
    """icon and description by N64 item"""
    M = {h[0]: b for h, b in T.n64(zipfile.ZipFile(TEXTS).read('alt/text/message_data_static/message_data_static'))}; out = b''
    for i in range(0x74):
        k = 0x1700 + i if i < 0x4A else 0x1737 + i if i < 0x5D else 0x173B + i
        if 0x61 <= i <= 0x6C: at = t.n64(b'\x01' + SONGS[i - 0x61].encode())
        elif i in (0x6D, 0x6E, 0x73): at = t.n64({0x6D: b"\x01Bombers' Notebook", 0x6E: b'\x01Spirits of Gold Skulltulas', 0x73: b'\x01Goron Lullaby Intro'}[i])
        else: at = t.n64(M[k]) if k in M else 0
        out += struct.pack('<2H', icon(i), at)
    return out
def sheet(i, get=mfl.texture):
    """a 3DS sheet, changed where the N64 page needs other places. get: name -> picture, for the larger ones of a texture pack"""
    names = mfl.textures(); p = get(names[i]).copy(); K = p.shape[0] // mfl.texture(names[i]).shape[0]; at = lambda y, y2, x, x2: (slice(y * K, y2 * K), slice(x * K, x2 * K)); grow = lambda a: a if K == 1 else np.asarray(Image.fromarray(a).resize((a.shape[1] * K, a.shape[0] * K), Image.BICUBIC))
    if i == 15:
        p[at(40, 66, 53, 66)] = p[at(40, 66, 40, 53)][:, ::-1]  # The red mark on the cross is for a function of the 3DS game
        # The yellow arrow points down only. The empty C buttons need it to the left, down and to the right
        arrow = p[at(78, 90, 238, 250)].copy()
        for k, turn in enumerate((3, 0, 1)): p[at(0, 12, 288 + 12 * k, 300 + 12 * k)] = np.rot90(arrow, turn)
    if i == 20:
        # The 3DS item page has five columns, so the panel with six columns of the masks takes its colors
        m = get(names[17])[at(0, 200, 0, 128)].astype(float); q = p[at(0, 200, 0, 124)].astype(float)
        a, b = m[..., :3].reshape(-1, 3), q[..., :3].reshape(-1, 3)
        m[..., :3] = np.clip((m[..., :3] - a.mean(0)) / a.std(0) * b.std(0) + b.mean(0), 0, 255)
        p[at(0, 200, 0, 128)] = m
    if i == 19:
        # Two song bars without the four marks
        bar = p[at(155, 181, 13, 145)].copy()
        for x in 24, 58, 92, 126: bar[at(7, 18, x - 13, x - 5)] = bar[at(7, 18, x + 7 - 13, x + 15 - 13)]
        p[at(142, 168, 13, 145)] = bar; p[at(170, 196, 13, 145)] = bar; p[at(168, 170, 13, 145)] = p[at(140, 142, 13, 145)]
        # The song note and the ocarina buttons of the N64 game, 24 apart
        with zipfile.ZipFile(FONT) as z:
            for k, (n, h) in enumerate([('icon_item_static_yar/gItemIconSongNoteTex', 24)] + [('parameter_static/gOcarina%sTex' % b, 16) for b in ('A', 'CDown', 'CRight', 'CLeft', 'CUp')]):
                b = np.frombuffer(z.read(n), np.uint8)[-16 * h:].reshape(h, 16); x = 340 + 24 * k; q = p[at(152, 152 + h, x, x + 16)]; q[..., :3] = grow((b >> 4) * 17)[..., None]; q[..., 3] = grow((b & 15) * 17)
    if i == 22:
        for x, y, w, h, *color in LABELS: q = p[at(y, y + h, x, x + w)][..., :3]; q[:] = color + (255. - np.array(color)) * (q / 255)
    return p
def world():
    F = pickle.load(open('../out/wmap/f.pkl', 'rb')); raw = F['model/world.cmb']; c = cmb.load(raw); files = {}
    for i, ids in enumerate(MAP):
        files['mm3d/ui/map_%d' % i] = model3.model(c, raw, [k for k, m in enumerate(c.mesh_data) if m['id'] in ids], model3.tracks(F['misc/world.cmab']), files)
    return files

def logo():
    """the title logo: it comes in once, while its glow never stops"""
    import mm3d
    A = mm3d.Dump().archive('zelda2_mag'); raw = A['Model/title_logo.cmb']; c = cmb.load(raw); files = {}
    files['mm3d/ui/title_logo'] = model3.model(c, raw, range(len(c.mesh_data)), model3.tracks(A['Misc/title_logo_in.cmab']) + model3.tracks(A['Misc/title_logo_loop.cmab']), files); return files
# The texts of the file menu in the order of FileMenu3DS.cpp, then the owl statues
MENU_TEXTS = [22300, 22301, 22362, 22302, 22303, 22307, 22304, 22305, 22306, 22336, 22308, 22334, 22309, 22310, 22327, *range(22341, 22349), *range(22353, 22357), *range(20000, 20010)]
def menu(t):
    """the code of each letter from the space on, then the texts, then the names of the places by the number of their title"""
    codes = bytes(t.char(chr(c) if chr(c) in t.L else '?') for c in range(32, 128)); places = [t.add(i) for i in range(0x100, 0x180)]
    return codes + struct.pack('<%dH' % (len(MENU_TEXTS) + 128), *(t.add(i, ('Nintendo 3DS system', 'controller')) for i in MENU_TEXTS), *places)

def hints(t):
    """the Sheikah Stone: 200 hints of 16 bytes and the texts of the 12 regions"""
    b = open('../out/hint/list.jhm', 'rb').read(); out = b''
    for i in range(200):
        c, movie, order, _, title, start, end = struct.unpack_from('<4H3I', b, 16 + 20 * i); assert c < 12
        out += struct.pack('<2B3H2I', c, order, movie, t.add(title), 0, start, end)
    names = [0x5FB7, 0x5FC9, 0x5FCA, *range(0x5FB8, 0x5FC0), 0x5FCC]; infos = [0x5FC0, 0x5FC9, 0x5FCA, *range(0x5FC1, 0x5FC9), 0x5FCB]
    return out, struct.pack('<24H', *map(t.add, names + infos))
STONE = {0x3FB4: 0x5FB4, 0x3FB5: 0x5FB5, 0x3FB6: 0x5FB6}
def stone_texts(M):
    """the N64 message file with the three texts of the stone under free numbers"""
    import textmod as X
    n = 'alt/' + X.PATH; old = zipfile.ZipFile(TEXTS).read(n); R = [m for m in T.n64(old) if m[0][0] not in STONE]
    for a, b in STONE.items():
        t = b''.join(X.translate(M[b][1])).replace(b'\x10\x00', b'\x10')
        if b'\xc2' in t: t = t.replace(b'?\x11\xc2', b'?\x11 \x11\x02\xc2').replace(b'\xc2\x02', b'\xc2')
        R.append(((a, 0, 0, 0xFE, 0xFFFF, 0xFFFF, 0xFFFF), t + b'\xbf'))
    R.sort(key=lambda r: r[0][0]); return n, old[:0x40] + struct.pack('<I', len(R)) + b''.join(struct.pack('<HBB4HI', *h, len(b)) + b for h, b in R)

def font(L):
    """width and shift of each letter from code 0x20 on, for the letter pictures of textmod.py"""
    W = textmod.width_table(); out = bytearray(b'\x0e\0' * 224); out[0] = L[' '][1]
    for k, c in textmod.CHARS.items():
        a, w, left = L[c]; x = np.flatnonzero(a.any(0)); ink = int(x[-1] - x[0] + 1)
        out[2 * (k - 32)] = w; out[2 * (k - 32) + 1] = int(x[0]) - left - max(0, int(W[k - 32] - ink) // 2) & 255
    return bytes(out)
def boss_names(K=1, get=lambda b, w: np.asarray(cmb.decode_tex(b[72:], w, 64, 'ETC1a4'))[::-1]):
    """the seven title cards, one row of 64 each, in the order of Hud3DS_DrawBossName"""
    import mm3d
    d = mm3d.Dump(); im = np.zeros((448 * K, 512 * K, 4), np.uint8)
    for i, (a, k) in enumerate((('boss01', 'odoruwa'), ('boss_hakugin', 'goat'), ('boss03', 'gujorg'), ('boss02', 'twinmold'), ('boss07', 'majora_mask'), ('boss07', 'majora_avatar'), ('boss07', 'majora_demon'))):
        b = d.archive('zelda2_' + a)['tex/boss_name_%s_usen.ctxb' % k]; w = (len(b) - 72) // 64; im[64 * i * K:64 * (i + 1) * K, (256 - w // 2) * K:(256 + w // 2) * K] = get(b, w)
    return im
def dawns(K=1, get=lambda b, w, h: np.asarray(cmb.decode_tex(b[72:], w, h, 'ETC1'))[::-1]):
    """the words of the day screen: four days of 64 rows, then three counts of hours of 32"""
    import mm3d
    r = mm3d.Dump().r; F = {p[len('/menu/daytelop/us-en/daytelop_'):-5]: r.read(o, s) for p, o, s in r.walk() if p.startswith('/menu/daytelop/us-en/')}
    return np.concatenate([get(F[n], 256, h) for n, h in (('first', 64), ('scound', 64), ('last', 64), ('new', 64), ('72', 32), ('48', 32), ('24', 32))])
def maps():
    """the small maps: a record for each picture of a floor of a room, with its place in the scene, and one sheet for each scene"""
    S = scenes(); r = mm3d.Dump().r; at = {p: q for p, *q in r.walk()}; unpack = lambda b: lzs.decompress(b) if b[:3] == b'LzS' else b; read = lambda p: unpack(r.read(*at[p])); files = {}; out = b''
    pic = lambda b: np.asarray(cmb.decode_tex(b[72:], *struct.unpack_from('<2H', b, 44), cmb.FMT[struct.unpack_from('<I', b, 48)[0]]))[::-1]
    for n, i in S.items():
        p = '/scenes/z2_%s_info' % n.lower()
        if p + '.zsi' not in at: continue
        b = read(p + '.zsi'); o = 16
        while b[o] not in (0x1C, 0x14): o += 8
        if b[o] == 0x14: continue
        h = struct.unpack_from('<I', b, o + 4)[0] + 16; rooms = struct.unpack_from('<I', b, h)[0] + 16; size = struct.unpack_from('<f', b, h + 20)[0]; recs = b''
        if rooms <= 16: continue
        im = pic(read(p + '.ctxb')); H, W = im.shape[:2]
        for room in range(b[h + 4]):
            for f in range(8):
                q = rooms + room * 1832 + 8 + f * 228; y = struct.unpack_from('<f', b, q)[0]
                for l in range(8):
                    x, z, _, _, u, v, w, k = struct.unpack_from('<8h', b, q + 4 + l * 28)
                    # A floor without a picture has a record too, because it ends the floor below
                    if w > 0 or l == 0 and 0 != y < 1e30: recs += struct.pack('<4B5f6H', i, room, f, l, y, x, z, w * size, k * size, u, v, w, k, W, H)
        if any(recs[j + 28] or recs[j + 29] for j in range(0, len(recs), 36)): out += recs; files['mm3d/ui/minimap_%02x' % i] = picture(im)
    files['mm3d/ui/radar'] = picture(pic(read('/menu/map/radar_icon.ctxb')))
    return out + b'\xff' * 36, files
def main(out):
    F = T.files(); t = Text(T.messages(F['/message/us/use.gmsg']), T.letters(F['/message/ltn16.gzf'])); Q, E, P = sched3ds.load(); G = groups()
    u = lambda b, o: struct.unpack_from('<I', b, o)[0]
    pics = b''; span = b''; n = 0
    for g in G.values():
        span += struct.pack('<2H', n, len(g)); n += len(g)
        for p, ty, x, y, w, h, tu, tv, du, dv, tex, c in g: pics += struct.pack('<8fI4B', x, y, w, h, tu, tv, du, dv, IDS.index(tex) if ty == 6 else 255, *c)
    face = lambda i: i - 0x6C
    quests = b''.join(struct.pack('<2B8BH', q['flag'][0], len(q['events']), *(q['events'] + [255] * 8)[:8], t.add(q['msg'])) for q in Q)
    flag = lambda e, o: (e[o + 1], e[o]) if e[o + 1] < 100 else (0, 0)
    ev = b''
    for i, e in enumerate(E):
        s = SWAP.get(i); assert not s or s[0] in T.flat(t.M[u(e, 40)][1])
        ev += struct.pack('<2B', face(e[0]) if e[0] else 0x46, e[20]) + e[22:40] + bytes([s[2] if s else e[50], e[51], *flag(e, 72), *flag(e, 74), e[44] & 1, 0]) + struct.pack('<3H', t.add(u(e, 4)), t.add(u(e, 16)), t.add(u(e, 40), s))
    pp = b''.join(struct.pack('<4B', face(p['seal']), *(p['reg'], p['bit']) if p['reg'] < 100 else (0, 0), len(p['slots'])) + bytes(x for q in (p['slots'] + [(255,) * 5] * 6)[:6] for x in (q[0], q[3], q[4])) + struct.pack('<2H', t.add(p['name']), t.add(p['desc'])) for p in P)
    R = rules(); rr = b''.join(struct.pack('<4B2H', *r) for r in R); cat = struct.pack('<10H', t.add(20994), t.add(20996), t.add(20999), len(R), *map(t.add, (287, 299, 317, 324)), t.n64(b'Do you want to \x01save\x00?'), t.add(22313))
    items_ = items(t); hint, hintwords = hints(t); menu_ = menu(t); mapinfo, mapfiles = maps(); im, W = letters(t); parts = [span, pics, quests, ev, pp, rr, cat, W, bytes(t.pool), items_, hint, hintwords, font(t.L), menu_, mapinfo]; o = 4 * len(parts); head = b''; body = b''
    for p in parts: body += b'\0' * (-len(body) % 4); head += struct.pack('<I', o + len(body)); body += p
    with zipfile.ZipFile(out, 'w', zipfile.ZIP_DEFLATED) as z:
        for i, s in SHEETS.items(): z.writestr('mm3d/ui/' + s, picture(sheet(i)))
        for p, b in {**world(), **logo(), **mapfiles}.items(): z.writestr(p, b)
        z.writestr(*stone_texts(t.M)); z.writestr('mm3d/ui/letters', picture(im)); z.writestr('mm3d/ui/boss_names', picture(boss_names())); z.writestr('mm3d/ui/dawns', picture(dawns())); z.writestr('mm3d/ui/notebook', n64.header(b'OBLB') + struct.pack('<I', len(head + body)) + head + body)
    H = '../2ship-src/mm/2s2h/Enhancements/Graphics/NotebookGroups.h'
    if os.path.exists(H): open(H, 'w', newline='\n').write('// Written by nbconv.py: the picture groups of mm3d/ui/notebook, in file order\nenum NotebookGroup {\n' + ''.join('    NB_%s,\n' % k for k in G) + '};\n')
    print(len(G), 'groups', n, 'pictures', len(t.chars), 'letters', len(t.pool), 'text bytes', len(R), 'rules; codes not used:', sorted({hex(a) for a, b in NEW}))
    have = {r[0] for r in R}; print('no rule:', [i for i, e in enumerate(E) if e[72] and e[73] >= 100 and i not in have]); return t
if __name__ == '__main__': main(sys.argv[1])
