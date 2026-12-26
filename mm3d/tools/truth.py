"""which 3DS mesh groups the 3DS game shows for each player state, read from the tables in its program (code.bin, USA Rev 1)"""
import struct, functools
B = open('../out/code.bin', 'rb').read()
FORMS = ['fd', 'goron', 'zora', 'deku', 'human']
FILES = dict(fd=('zelda2_link_boy_new', 'boy/model/link_demon.cmb'), goron=('zelda2_link_goron_new', 'goron/model/link_goron.cmb'), zora=('zelda2_link_zora_new', 'zora/model/link_zora.cmb'),
             deku=('zelda2_link_nuts_new', 'nuts/model/link_deknuts.cmb'), human=('zelda2_link_child_new', 'child/model/link_child.cmb'))
s32 = lambda va, n: struct.unpack_from('<%di' % n, B, va - 0x100000)
pairs = lambda va, n=5: [a if a == b else (a, b) for a, b in zip(s32(va, 2 * n)[::2], s32(va, 2 * n)[1::2])]
base = {f: sorted({s32(0x626b7c, 25)[5 * r + i] for r in range(5)} - {-1}) for i, f in enumerate(FORMS)}
LEFT = dict(open=pairs(0x691250), closed=pairs(0x691280), sword=pairs(0x6912a8), sword2=pairs(0x6912d0), bottle=pairs(0x691320))
RIGHT = dict(open=pairs(0x69135c), closed=pairs(0x6913ac), bow=pairs(0x6913d4), instrument=pairs(0x6913fc), hookshot=pairs(0x691424), open_anim=pairs(0x691384))
SHIELD, BACKSHIELD, SHEATHED, SHEATH, SWORDS, SHEATH12 = pairs(0x691514, 2), pairs(0x6914c4, 2), pairs(0x6914d4, 4), pairs(0x6914f4, 4), pairs(0x68ee50, 3), pairs(0x69144c)
if __name__ == '__main__':
    import mm3d, cmb
    print('base', base); [print(k, v) for k, v in dict(left=LEFT, right=RIGHT, held_shield=SHIELD, back_shield=BACKSHIELD, sheathed=SHEATHED, sheath=SHEATH, swords=SWORDS, sheath12=SHEATH12).items()]
    d = mm3d.Dump()
    for f in FORMS:
        c = cmb.load(d.archive(FILES[f][0])[FILES[f][1]]); g = {}
        for i, m in enumerate(c.mesh_data): g.setdefault(m.get('id'), []).append(i)
        print(f, g)
