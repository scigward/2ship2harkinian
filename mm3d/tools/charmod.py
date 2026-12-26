"""Write alt display lists for the limbs of N64 skeletons from fitted 3DS characters"""
import os, re, sys, json
import numpy as np
import n64, n64dl, skel, mm3d, cmb, build_mod as B, charbone as CB, flexskin as FX, charvariant as CV, face as FC, autovar as AV, charmatch as CM, autoface as AF

# 3DS models that also hold props the game draws as separate lists: body meshes, and N64 list -> 3DS meshes (matched by size)
PARTS = {'gTijoSkel': dict(body=[0, 12], parts={'gTijoDrumFrameDL': [11], 'gTijoBassDrumDL': [2], 'gTijoHiHatDL': [8], 'gTijoRideCymbalDL': [10],
                                                'gTijoCrashCymbalDL': [9], 'gTijoDrum1DL': [7], 'gTijoDrum2DL': [6], 'gTijoDrum3DL': [5],
                                                'gTijoDrum4DL': [4], 'gTijoDrum5DL': [3]})}


# 3DS meshes that are swappable copies of one part. The N64 game draws the same parts from separate lists (see charvariant.py).
# drop: copies the game never shows with this skeleton. swap: N64 list -> (limb, 3DS meshes). copy: N64 list -> limb whose
# 3DS part it gets, for N64 poses the 3DS model has no own mesh for. tint: mesh -> (twin mesh, [(segment, N64 color)])
VARIANTS = {
    'gBusinessScrubSkel': dict(swap={'gBusinessScrubEyesWideDL': (25, [9]), 'gBusinessScrubEyesSquintDL': (25, [10])}),
    'gGerudoWhiteSkel': dict(drop=[1], swap={'gGerudoWhiteHairstyleBobDL': (14, [4]), 'gGerudoWhiteHairstyleStraightFringeDL': (14, [3]),
                                             'gGerudoWhiteHairstyleSpikyDL': (14, [5])}),     # m1: a painted-eye copy over the blinking eyes
    'gFsnSkel': dict(drop=[1], swap={'gFsnGlassesFrameDL': (15, [4]), 'gFsnGlassesLensesDL': (15, [])}),   # the game draws the glasses on the head
    'gBombShopkeeperSkel': dict(swap={'gBombShopkeeperBombDL': (10, [2, 3, 4])}),      # drawn in his left hand only while he holds it
    'gMoonChildSkel': dict(drop=[],                         # a hooded face no N64 list draws
                           fit={'gMoonChildMajorasMaskDL': [0, 1, 4, 11], 'gMoonChildMajorasMaskEyesDL': [], 'gMoonChildOdolwasMaskDL': [2, 5, 12, 13],
                                'gMoonChildGohtsMaskDL': [3, 6, 14, 15, 16], 'gMoonChildGyorgsMaskDL': [7, 17, 18],
                                'gMoonChildTwinmoldsMaskDL': [8, 19, 20]}),
    'gSoldierSkel': dict(drop=[5, 1], fit={'gSoldierBottleDL': [8], 'gSoldierBottleContentsDL': [9]}),      # the open left hand: the N64 hand is a fist
    'gKoumeSkel': dict(fit={'gKoumeBottleDL': [8], 'gKoumePotionDL': [9]}),         # held only while she drinks
    'gBurlyGuySkel': dict(drop=[9], swap={'gTownShootingGalleryManHeadDL': (14, [6, 3]), 'gSwampGuideHeadDL': (14, [8, 5, 0])}),
}

# blinking: (3DS texture animation, segment the game swaps, N64 texture for each animation frame in the game's order)
OPEN_HALF_CLOSED = ['EyeOpen', 'EyeHalf', 'EyeClosed']
OWL = ['gOwlEyeOpenTex', 'gOwlEyeHalfTex', 'gOwlEyeClosedTex']
SNAPPER = ['gSnapperEyeOpenTex', 'gSnapperEyeHalfTex', 'gSnapperEyeClosedTex']
ZELDA = ['gDmZl4Eye%sTex' % n for n in ('OpenNormal', 'Half', 'Closed', 'Wide', 'Happy', 'OpenLookingLeft', 'OpenLookingRight')]
FACES = {
    'gAniSkel': [('parttimeman_eye', 8, ['gAniOpenEyeTex', 'gAniClosingEyeTex', 'gAniClosedEyeTex'])],
    'gDinolfosSkel': [('dynafos_eye', 8, ['gDinolfos%sTex' % n for n in OPEN_HALF_CLOSED])],
    'gDekuPrincessSkel': [('dn_queen_eye', 8, ['gDekuPrincess%sTex' % n for n in OPEN_HALF_CLOSED + ['EyeAngry']])],
    'gFrogSkel': [('frog_eye', 8, ['gFrogIrisOpenTex', 'gFrogIrisClosedTex'])],
    'gFsnSkel': [('fishmaster_eye', 8, ['gFsn%sTex' % n for n in OPEN_HALF_CLOSED])],
    'gGerudoWhiteSkel': [('pirate_eye', 8, ['gGerudoWhite%sTex' % n for n in OPEN_HALF_CLOSED])],
    'gPamelasFatherHumanSkel': [('gibud_eye', 8, ['gPamelasFatherHuman%sTex' % n for n in OPEN_HALF_CLOSED])],
    'gTurtleSkel': [('turtle.cmab', 8, ['gTurtle%sTex' % n for n in ['EyeOpenLeft', 'EyeHalfLeft', 'EyeClosed', 'EyeOpenStraight', 'EyeHalfStraight', 'EyeOpenRight']])],
    'gHappyMaskSalesmanSkel': [('maskmaster_eye', 8, ['gHappyMaskSalesman%sTex' % n for n in ['EyeClosedHappy', 'EyeOpen', 'EyeClosedAngry']]),
                               ('maskmaster_mouth', 9, ['gHappyMaskSalesmanSmileTex', 'gHappyMaskSalesmanFrownTex'])],
    'gBurlyGuySkel': [('shotmaster_a', 8, ['gTownShootingGalleryManEyeOpenTex', 'gTownShootingGalleryManEyeClosedTex']),
                      ('shotmaster_b', 8, ['gSwampShootingGalleryManEyeOpenTex', 'gSwampShootingGalleryManEyeHalfTex', None])],
    'gBartenSkel': [('talon_eye', 8, ['gBartenEyeOpenTex', 'gBartenEyeHalfOpenTex', 'gBartenEyeClosedTex'])],
    'gZoraSkel': [('zora_people_eye', 8, ['gZora%sTex' % n for n in OPEN_HALF_CLOSED])],
    'gTijoSkel': [('zora_deijo_eye', 8, ['gTijoEyesOpenTex', 'gTijoEyesHalfOpenTex', 'gTijoEyesClosedTex'])],
    'gZoraBabySkel': [('zora_fry_eye', 8, ['gZoraBaby%sTex' % n for n in OPEN_HALF_CLOSED])],
    'gEvanSkel': [('zora_eban_eye', 8, ['gEvan%sTex' % n for n in OPEN_HALF_CLOSED])],
    'gLuluSkel': [('zora_ruru_eye', 8, ['gLulu%sTex' % n for n in OPEN_HALF_CLOSED] + [None, None]),
                  ('zora_ruru_mouth', 9, ['gLuluMouthClosedTex', 'gLuluMouthOpenTex'])],
    'gAnju1Skel': [('ange_eye', 8, ['gAnju1EyeOpenTex', 'gAnju1EyeHalfTex', 'gAnju1EyeClosedTex', 'gAnju1EyeComfortTex', 'gAnju1EyeSadTex', 'gAnju1EyeRelievedClosedTex', None, None]),
                   ('ange_mouth', 9, ['gAnju1MouthClosedTex', 'gAnju1MouthHappyTex', 'gAnju1MouthOpenTex'])],
    'gMamamuYanSkel': [('hyliawoman_eye', 10, ['gMamamuYanEyeOpenTex', 'gMamamuYanEyeHalfTex', 'gMamamuYanEyeClosedTex'])],
    'gGreatFairySkel': [('fairy_mouth', 9, ['gGreatFairyMouthClosedTex', 'gGreatFairyMouthOpenTex'])],
    'gNejironSkel': [('neziron_eye', 8, ['gNejironEyeOpenTex', 'gNejironEyeHalfTex', 'gNejironEyeClosedTex'])],
    'gGoronSkel': [('goron_people_eye', 8, ['gGoronEyeOpenTex', 'gGoronEyeHalfTex', 'gGoronEyeClosedTex', 'gGoronEyeClosed2Tex'])],
    'gOwlFlyingSkel': [('kaeporagaebora2_eye', 8, OWL)], 'gOwlPerchingSkel': [('kaeporagaebora1_eye', 8, OWL)],
    'gSnapperSkel': [('snapper_eye', 8, SNAPPER)], 'gSpikedSnapperSkel': [('snapper_toge_eye', 8, SNAPPER)],
    'gWolfosNormalSkel': [('wolfos_eye', 8, ['gWolfosNormalEyeOpenTex', 'gWolfosNormalEyeHalfTex', 'gWolfosNormalEyeNarrowTex'])],
    'gWolfosWhiteSkel': [('wolfos_white_eye', 8, ['gWolfosWhiteEyeOpenTex', 'gWolfosWhiteEyeHalfTex', 'gWolfosWhiteEyeNarrowTex'])],
    'gZl4Skel': [('zelda_child_eye_r', 8, ZELDA), ('zelda_child_eye_l', 9, ZELDA), ('zelda_child_mouth', 10, ['gZl4MouthNeutralTex', 'gZl4MouthOpenSmilingTex', 'gZl4MouthFrowningTex', 'gZl4MouthOpenTex'])],
    'object_zog_Skel_029170': [('zora_mikau_eye', 8, ['object_zog_Tex_024750', 'object_zog_Tex_024F50', 'object_zog_Tex_025750']), ('zora_mikau_mouth', 9, ['object_zog_Tex_025F50', 'object_zog_Tex_026750'])],
    'object_boj_Skel_00C240': [('tarminaman_eye', 10, ['object_boj_Tex_0062B0', 'object_boj_Tex_0063B0', 'object_boj_Tex_0064B0'])],
    'object_kbt_Skel_00DEE8': [('zubora_eye', 8, ['object_kbt_Tex_00B5B8', 'object_kbt_Tex_00BDB8', 'object_kbt_Tex_00C5B8', 'object_kbt_Tex_00CDB8', 'object_kbt_Tex_00D5B8']), ('zubora_mouth', 9, ['object_kbt_Tex_00A5B8', 'object_kbt_Tex_00ADB8'])],
    'gTreasureChestShopGalSkel': [('treasure_girl_eye', 8, ['gTreasureChestShopGalEyeOpenUpTex', 'gTreasureChestShopGalEyeHalfUpTex', 'gTreasureChestShopGalEyeClosedTex', 'gTreasureChestShopGalEyeOpenDownTex', 'gTreasureChestShopGalEyeHalfDownTex'])],
    'gPamelaSkel': [('pamela_eye.', 8, ['object_pamera_Tex_0066E8', 'object_pamera_Tex_006AE8', 'object_pamera_Tex_006EE8']), ('pamela_mouth', 9, ['object_pamera_Tex_0072E8', 'object_pamera_Tex_0073E8']), ('pamela_eyebrow', 10, ['object_pamera_Tex_0074E8', 'object_pamera_Tex_0078E8'])],
    'object_cs_Skel_00F82C': [('bombers_eye', 8, ['object_cs_Tex_00C520', 'object_cs_Tex_00CD20', 'object_cs_Tex_00D520']), ('bombers_number', 9, ['object_cs_Tex_00' + n for n in ('E620', 'EA20', 'EE20', 'DD20', 'F220', 'E220')])],
    'gBeaverYoungerBrotherSkel': [('beaver_otouto_eye', 8, ['gBeaverYoungerBrotherEye%dTex' % i for i in (1, 2, 3, 4)]), ('beaver_otouto_belt', 9, ['gBeaverYoungerBrotherBeltRedTex', 'gBeaverYoungerBrotherBeltGreenTex']), ('beaver_otouto_belt', 9, [None, 'gBeaverYoungerBrotherBeltBlueTex'])],
    'object_tite_Skel_003A20': [('pt_tectite', 8, ['object_tite_Tex_001300', 'object_tite_Tex_001B00'])],
}   # not the flying owl: the perching owl's N64 head reads the same eye textures


def part_on(pack, c, ids, dlpath, R):
    """3DS meshes onto an N64 prop list: the model's own turn R (keeps the 3DS facing), size and center from the N64 list"""
    import copy
    T = n64dl.geometry(pack, dlpath)['tris'].reshape(-1, 3)
    P = np.array([R @ np.asarray(v['pos'], float) for i in ids for v in c.mesh_data[i]['verts']])
    k = np.median(np.sort(np.ptp(T, 0)) / np.maximum(np.sort(np.ptp(P, 0)), 1e-6))
    t = (T.min(0) + T.max(0)) / 2 - k * (P.min(0) + P.max(0)) / 2
    out = copy.copy(c)
    out.mesh_data = [dict(c.mesh_data[i], verts=[dict(v, pos=k * (R @ np.asarray(v['pos'], float)) + t, nrm=R @ np.asarray(v['nrm'], float)) for v in c.mesh_data[i]['verts']]) for i in ids]
    return out


# the round drummer fits about as well turned around or tipped over: fit him upright, facing forward
FACING = {'gTijoSkel': [0]}
# skeletons whose limbs land closer to the N64 ones with the fit before the bind pose (out/fit_old.json, from batchdiff numbers)
FIT_OLD = set(json.load(open(os.path.join(os.path.dirname(__file__), '../out/fit_old.json')))) if os.path.exists(os.path.join(os.path.dirname(__file__), '../out/fit_old.json')) else set()
if os.path.exists('../out/facing.json'):              # start turns where the feet point like the N64 feet (yawfix.py)
    FACING.update({k: [y] for k, y in json.load(open('../out/facing.json')).items() if y is not None})
# skeleton -> fn(cmb, dump, files) -> (cmb, meshes left out), for models that need work before the fit (twinmold.py)
PREP = {}
# N64 limb lists the game colors itself (per-area glow) stay, and the 3DS mesh that plays that part goes
# N64 limbs the 3DS model has no bones for: they get no 3DS triangles and an empty list (Mamamu Yan's 3DS dress has no leg
# chain, only 4-vertex stubs under a skirt hub, so the matcher put her thighs on the skirt and the dress swung with a leg)
NOLIMB = {'gMamamuYanSkel': {1, 2, 3, 4, 5, 6}}
KEEP = {'gStrayFairySkel': ({'gStrayFairyGlowDL'}, {1}),
        'gameplay_keep_Skel_02AF58': ({'gameplay_keep_DL_029D10'}, set())}      # fairy glow ball, colored per fairy through segment 8


HIDE = json.load(open('../out/limbhide.json'))      # limbs whose list the actor code sets to NULL (limbdl.py)
OUTSIDE = json.load(open('../out/limboutside.json'))      # limb lists the actor code also draws itself (limbdl.py)


def outside(S, key):
    """limbs whose list the actor code draws with its own matrix: they get a rigid 3DS list, not a skinned one"""
    names = set(OUTSIDE.get(key, ()))
    return {l for l, L in enumerate(S['limbs']) if L and L.get('dl') and skel.strip(L['dl']).split('/')[-1] in names}


ALT = {'objects/gameplay_keep/gStrayFairySkel': [(0, 8)]}      # right- and left-facing head: the game draws one by facing


def fix_hidden(pack, S, F, X, key):
    """a hidden limb's list keeps a 3DS mesh only if the mesh sits mostly on hidden limbs (the 3DS hides whole meshes)
    and lies on this limb's own N64 part; all other triangles move to a list that always draws"""
    for a, b in ALT.get(key, ()):
        X.owner[a] = X.owner[b] = X.owner.get(a, []) + X.owner.get(b, [])
    alt = {l for ab in ALT.get(key, ()) for l in ab}
    hid = ({int(l) for l in HIDE.get(key, {})} - alt - outside(S, key)) & set(X.owner)
    if not hid: return
    tot = {}
    for l, tl in X.owner.items():
        if l in alt and l != ALT[key][0][0]: continue
        for mi, ti in tl: tot[mi] = tot.get(mi, 0) + 1
    md = F.c.mesh_data
    onhid = {}
    for l in hid:
        for mi, ti in X.owner[l]: onhid[mi] = onhid.get(mi, 0) + 1
    g = skel.limb_geometry(pack, S, F.M)
    pts = {l: CM.sample(g[l][0], 300) for l in hid if l in g}
    near = lambda l, mi, ti: l in pts and np.linalg.norm(pts[l] - np.mean([F.fit_world(md[mi]['verts'][x]) for x in md[mi]['tris'][ti]], 0), axis=1).min() < 0.05 * F.H
    for l in sorted(hid):
        own = {}
        for mi, ti in X.owner[l]: own.setdefault(mi, []).append(near(l, mi, ti))
        stay = []
        for mi, ti in X.owner.pop(l):
            if onhid[mi] >= 0.5 * tot[mi] and np.mean(own[mi]) >= 0.5: stay.append((mi, ti)); continue      # a hideable 3DS part on its own N64 part
            t = md[mi]['tris'][ti]
            vis = [X.vl[mi][x] for x in t if X.vl[mi][x] is not None and X.vl[mi][x] not in hid]
            to = max(set(vis), key=vis.count) if vis else next((q for q in up(S, l) if q in X.idx and q not in hid), None)
            if to is not None: X.owner.setdefault(to, []).append((mi, ti))
        if stay: X.owner[l] = stay


def up(S, l):
    """the parent chain of limb l"""
    par = {k: q for q, ks in CB.n64_children(S).items() for k in ks}
    while l in par: l = par[l]; yield l


def rig(pack, d, obj, skelname, arch, model, pose=None, files=None, pair=True):
    """the fitted character with its variants applied -> (S, c, F, X).
    files gets the swap lists of VARIANTS and the separate PARTS"""
    files = {} if files is None else files
    S = skel.read_skeleton(pack, 'objects/%s/%s' % (obj, skelname))
    c = cmb.load(d.archive(arch)[model])
    a = d.archive(arch)
    c, skip = PREP[skelname](c, d, files) if skelname in PREP else (c, ())
    skip = set(skip) | KEEP.get(skelname, (set(), set()))[1] | {m for m, md in enumerate(c.mesh_data) if md['tris'] and B.const_only(c, c.materials[md['mat']])}
    pk = None if pose is None else (0,) + tuple(pose)
    keep = {l for l, L in enumerate(S['limbs']) if L and L.get('dl') and skel.strip(L['dl']).split('/')[-1] in KEEP.get(skelname, ((),))[0]}
    keep |= NOLIMB.get(skelname, set())
    Rig = __import__('charbone_old').Rig if '%s/%s' % (obj, skelname) in FIT_OLD else CB.Rig
    F = Rig(pack, S, c, obj, pk, yaws=FACING.get(skelname), skip=skip, pair=pair, ignore=keep)
    objdir = 'objects/%s/' % obj
    extra = PARTS.get(skelname, {})
    body = extra.get('body') or [m for m in range(len(c.mesh_data)) if c.mesh_data[m]['tris'] and m not in skip]
    auto = None
    if skelname not in VARIANTS and skelname not in PARTS and AV.lists(S['path']):      # variants from the actor code
        props = [(fn, CM.sample(CM.m3_tris(cmb.load(a[fn], tex=False)), 600, 1)) for fn in a if fn.endswith('.cmb') and fn != model]
        auto = AV.plan(pack, F, c, S, props)
        F = Rig(pack, S, c, obj, pk, yaws=FACING.get(skelname), skip=set(auto['skip']) | set(skip), add_geo=auto['fit_geo'], pair=pair, ignore=keep)
        again = AV.plan(pack, F, c, S, props)          # the first fit saw the props too and can swap the hands: plan once more
        if (again['add'], again['replace'], again['drop']) != (auto['add'], auto['replace'], auto['drop']):
            auto = again
            F = Rig(pack, S, c, obj, pk, yaws=FACING.get(skelname), skip=set(auto['skip']) | set(skip), add_geo=auto['fit_geo'], pair=pair, ignore=keep)
        moved = {m for _, ms in auto['add'].values() for m in ms} | auto['drop'] | {m for _, m in auto['replace'].values() if m is not None}
        body = [m for m in body if m not in moved]
        for dl, (l, ms) in auto['add'].items():
            if not dl.startswith(objdir): continue        # another object's list (Anju's moon mask): the 3DS copy only leaves the body
            lb = F.limb_of(AV.rigid_parts(c)[ms[0]])
            if lb not in (None, l) and AV.parent_of(S, lb) != l and AV.parent_of(S, l) != lb:     # the refit put its bone on another limb
                auto.setdefault('fitted', {})[dl] = CV.fit(pack, c, ms, dl, '%s_%s' % (skelname, dl.split('/')[-1]), objdir, files)[1]
                continue                                  # laid on the N64 prop by shape
            CV.write(F, c, {m: c.mesh_data[m]['tris'] for m in ms}, l, dl, '%s_%s' % (skelname, dl.split('/')[-1]), objdir, files)
        for dl, fn in auto['prop'].items():
            if not dl.startswith(objdir): continue
            cp = cmb.load(a[fn]); CV.fit(pack, cp, [m for m in range(len(cp.mesh_data)) if cp.mesh_data[m]['tris']], dl, '%s_%s' % (skelname, dl.split('/')[-1]), objdir, files)
    if skelname not in FACES: AF.drive(pack, c, a, S['path'], objdir, files, log=lambda *x: None)      # blinking from the actor's texture array
    for key, seg, names in FACES.get(skelname, []):
        for n in names:
            if n: assert objdir + n in pack.names, objdir + n
        FC.drive(c, a[next(f for f in a if f.endswith('.cmab') and key in f)], seg << 24, names, objdir, files)
    var = VARIANTS.get(skelname, {})
    for dl, ms in var.get('fit', {}).items():
        if ms: CV.fit(pack, c, ms, objdir + dl, '%s_%s' % (skelname, dl), objdir, files)
        else: CV.write(F, c, {}, None, objdir + dl, None, objdir, files)
    for dl, (l, ms) in var.get('swap', {}).items():
        CV.write(F, c, {m: c.mesh_data[m]['tris'] for m in ms}, l, objdir + dl, '%s_%s' % (skelname, dl), objdir, files)
    out = {m for _, ms in var.get('swap', {}).values() for m in ms} | set(var.get('drop', ())) | {m for ms in var.get('fit', {}).values() for m in ms}
    for m, (twin, segs) in var.get('tint', {}).items():
        body += CV.tint(c, m, twin, segs); out.add(m)
    body = [m for m in body if m not in out]
    X = FX.Flex(F, S, meshes=body); X.auto, X.body = auto, body
    fix_hidden(pack, S, F, X, 'objects/%s/%s' % (obj, skelname))
    for n, ids in extra.get('parts', {}).items():
        files['alt/' + objdir + n] = B.convert(part_on(pack, c, ids, objdir + n, F.R), '%s_%s' % (skelname, n), objdir, files)[0]
    for dl, l in var.get('copy', {}).items():
        tbm = {}
        for mi, ti in X.owner.get(l, []): tbm.setdefault(mi, []).append(c.mesh_data[mi]['tris'][ti])
        CV.write(F, c, tbm, l, objdir + dl, '%s_%s' % (skelname, dl), objdir, files)
    return S, c, F, X


def add_character(pack, d, files, obj, skelname, arch, model, pose=None, log=print, pair=True):
    S, c, F, X = rig(pack, d, obj, skelname, arch, model, pose, files, pair)
    objdir = 'objects/%s/' % obj; empty = n64.dl_xml(['<EndDisplayList/>'])
    skin = FX.Skin(objdir + 'mm3d_%s_skin' % skelname)
    done = 0; rigid = outside(S, objdir + skelname)
    for l, L in enumerate(S['limbs']):
        if not L or not L.get('dl') or skel.strip(L['dl']).split('/')[-1] in KEEP.get(skelname, ((),))[0]: continue
        key = '%s_%s' % (skelname, skel.strip(L['dl']).split('/')[-1])
        if l in rigid:
            if not X.owner.get(l): continue                 # no 3DS part here (a separate 3DS model): the N64 list stays
            tbm = {}
            for mi, ti in X.owner.get(l, []): tbm.setdefault(mi, []).append(c.mesh_data[mi]['tris'][ti])
            for p in (L['dl'], L['dl2']):
                if p: CV.write(F, c, tbm, l, skel.strip(p), key, objdir, files)
            done += 1; continue
        dl = X.limb_skin_xml(l, key, objdir, files, skin)[0] if l in X.owner else empty    # one body: no N64 piece next to the 3DS one
        for p in (L['dl'], L['dl2']):
            if p: files['alt/' + skel.strip(p)] = dl
        done += 1
    for dl, (l, m) in (X.auto or {}).get('replace', {}).items():      # the game swaps this list in for the limb's own
        dm = X.auto['default'].get(l)
        Y = X if m is None else FX.Flex(F, S, meshes=[k for k in X.body if k != dm] + [m])
        key = '%s_%s' % (skelname, dl.split('/')[-1])
        if 'alt/' + dl in files and not dl.startswith(objdir): continue      # an overlay list two skeletons share: first one wins
        files['alt/' + dl] = Y.limb_skin_xml(l, key, objdir, files, skin)[0] if l in Y.owner else empty
    files[skin.path] = skin.blob()
    log('%s: skinned, %d limbs written' % (skelname, done))
    return F


if __name__ == '__main__':
    pack = n64dl.Pack('../testbed/mm.o2r'); d = mm3d.Dump()
    files = {}
    for spec in json.load(open(sys.argv[1])):
        add_character(pack, d, files, *spec)
    n64.write_o2r(sys.argv[2], files)
    import os; print(sys.argv[2], os.path.getsize(sys.argv[2]), 'bytes', len(files), 'files')
