"""the 3DS get-item models at the places of the N64 lists, paired by the table in the 3DS program: python gimod.py out.o2r"""
import json, sys, re, n64, n64dl, mm3d, cmb, build_mod as BM
SLOT = dict(Opa0Xlu1=(0, 1), Compass=(0, 1), FairyContainer=(0, 1), Poes=(0, 1), FairyBottle=(0, 1), Seahorse=(0, 1), Potion=(1, 4), Rupee=(1, 3), SmallRupee=(1, 3), Upgrades=(1, 1), Wallet=(1, 1), MagicArrow=(1, 1), Xlu01=(1, 1))
KEEP = dict(FairyContainer=(2, 3), Poes=(2, 3), FairyBottle=(2,), SkullToken=(1,), MoonsTear=(1,))                    # turning glows that the N64 code animates
RUPEE = {66: 3, 79: 0, 80: 1, 81: 2, 83: 4, 84: 5}                                                                   # the part that the 3DS program shows: a solid mesh and its shine
OTHER = {31: None, 55: None, 56: None, 70: None, 76: None, 96: None, 97: None, 4: None, 5: None, 6: None, 7: None, 59: ('zelda2_gi_bottle_04', 'zelda_gi_fairybottle.cmb'), 111: ('zelda2_gi_magicmushroom', 'zelda2_gi_magicmushroom.cmb')}
def specs(): return [(i, r) for i, r in enumerate(json.load(open('../out/gitab3ds.json'))) if OTHER.get(i, 1)]
def build():
    d = mm3d.Dump(); pack = n64dl.Pack('../testbed/mm.o2r'); by = {}; files = {}; done = {}; EMPTY = n64.dl_xml(['<EndDisplayList/>'])
    for n in pack.names:
        if n.startswith('objects/'): by.setdefault(n.split('/')[-1], n)
    for i, r in specs():
        ar, m = OTHER.get(i) or (r['arch'], r['cmb']); fs = d.archive(ar); m = next(k for k in fs if k.endswith('/' + m) or k == m); c = cmb.load(fs[m]); kind = r['draw'][12:]; l = r['lists']
        o, x = SLOT.get(kind, (0, 0)); o = x = 1 if 'TitleDeed' in l[0] else o if o == x else o; x = x if 'TitleDeed' in l[0] else SLOT.get(kind, (0, 0))[1]
        ids = [k for k, q in enumerate(c.mesh_data) if q['tris'] and (i not in RUPEE or q['id'] == RUPEE[i])]; see = [k for k in ids if c.materials[c.mesh_data[k]['mat']]['blend']]; solid = [k for k in ids if k not in see]
        if i in RUPEE:                                     # the 3DS adds the same mesh a second time: one pass, twice as bright
            B = BM.mesh_texture(c, c.mesh_data[solid[0]], files)[0]; assert len(see) == len(solid) == 1; see = []
            B['shine'] = B['shine'][0], ((('TEXEL0', '0', 'SHADE', 'TEXEL1'), ('COMBINED', '0', 'PRIMITIVE', 'COMBINED')), BM.np.ones(3), 0, 99)
        lit = BM.original_mean(pack, [by[q] for q in l if q in by]); base = 'objects/' + by[l[0]].split('/')[1] + '/'; key = 'gi_%s_' % ar + re.sub(r'\W', '_', m.rsplit('/', 1)[-1][:-4])
        want = {o: solid, x: see} if o != x else {o: solid + see}
        for s, q in enumerate(l):
            if q not in by or s in KEEP.get(kind, ()): continue
            p = 'alt/' + by[q]; t = EMPTY
            if want.get(s):
                part = []
                for k in want[s]: part.append(re.search(r'<DisplayList[^>]*>(.*)</DisplayList>', BM.convert(c, key, base, files, 50.0 if 'Remains' in kind else 1.0, True, {k}, lit)[0].decode(), re.S).group(1).replace('<EndDisplayList/>', ''))
                t = n64.dl_xml(''.join(part).strip().split('\n') + ['<EndDisplayList/>'])
            if p in done and done[p] != t:
                if t == EMPTY: continue
                assert done[p] == EMPTY, ('two models want', p, i)
            done[p] = t
    files.update(done); return files
if __name__ == '__main__':
    f = build(); n64.write_o2r(sys.argv[1], f); print(len(f), 'files', sum(k.startswith('alt/') for k in f), 'lists')
