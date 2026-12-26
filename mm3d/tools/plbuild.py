"""All player clips of one form in the N64 frame layout, from the 3DS clips -> ../out/player/<form>.pkl
   python plbuild.py human [part parts]"""
import os, re, sys, pickle, numpy as np, plconv as P, csab5
OTHER = {'human': 'pg_|pz_|pn_|kf_', 'kafei': 'pg_|pz_|pn_', 'goron': 'pz_|pn_|kf_', 'deku': 'pz_|pg_|kf_', 'zora': 'pg_|pn_|kf_', 'fd': 'pg_|pz_|pn_|kf_'}
# clips that the game plays with ANIM_FLAG_4: the place is stored in the form's own size
OWN = re.compile('clink_|cl_(dakisime|furafura|hoo|jibun|nigeru|ononoki|tewofuru|tobikakaru)|dl_|kf_|nw_|om_|okiagaru|okarinatori|sirimochi|spotlight|rakuba|lost_horse|demo_suwari|demo_pikupiku|urusai|vs_yousei|link_child_tunnel|kolink|link_okiru|p[gn]_(door|climb|Tbox)')
RIDE = re.compile('link_uma_|cl_uma|cl_wakare|bajyo')
# the 3DS file has another name for the same clip, or the N64 has the same clip twice
TWIN = {'link_normal_' + a: 'link_normal_' + b for a, b in (('check', 'check_free'), ('check_end', 'check_end_free'), ('check_wait', 'check_wait_free'), ('climb_startA', 'Fclimb_startA'),
        ('climb_upL', 'Fclimb_upL'), ('climb_upR', 'Fclimb_upR'), ('normal2fighter', 'fighter2free'), ('normal2fighter_free', 'free2fighter_free'), ('throw', 'throw_free'))}
TWIN.update({'link_bow_' + a: 'cl_bow_' + a for a in ('bow_ready', 'bow_shoot_end', 'bow_shoot_next', 'bow_wait', 'side_walk', 'walk2ready')}, link_hook_wait='cl_hook_wait')
AIM = re.compile('$^')
IDLE = 'link_normal_wait_free'
Z = P.SIZE


def soles(form, D6):
    """how far the 3DS clips must move so that the soles stand where the N64 ones do: standard clips, own-size clips"""
    r = {False: [], True: []}
    for n, d in D6.items():
        if d['y3'] is None: continue
        own = Z[form] != 1 and bool(OWN.match(n)); k = 1 if own else Z[form]; n6 = (d['lo'] + k * d['y']).min()
        if abs(n6 + 30) < 120: r[own].append(n6 - (d['lo3'] + k * d['y3']).min())
    return {o: float(np.median(v)) if v else 0. for o, v in r.items()}


def source(C, name):
    for n in [] if AIM.match(name) else [name, TWIN.get(name)]:
        for d in P.DIRS[C.form]:
            if d == 'goron' and n == 'link_normal_jump_climb_up_free': continue      # starts from a hanging place that no other clip has
            if n and '%s/anim/%s.csab' % (d, n) in C.A: return '%s/anim/%s.csab' % (d, n)


def build(C, names, D6):
    out = {}; size = C.size; floor = C.low
    V = C.table(IDLE); U, K = C.convert(V, csab5.load(C.A[source(C, IDLE)])); f6 = np.mean(D6[IDLE]['lo'] + size * D6[IDLE]['y'])
    sole = f6 - floor(K).mean(); lift = size * U[:, 1].mean() + sole - size * V[:, 1].mean(); old = f6 - floor(C.drawn(C.limbs(V))).mean()
    idle, move = sole, soles(C.form, D6)
    print('%s: 3DS sole moves %s, the drawn body is lifted by %.0f, N64 clips by %.0f' % (C.form, move, lift, old), flush=True)
    for name in names:
        V = C.table(name); src = source(C, name); C.size = k = 1.0 if size != 1 and OWN.match(name) else size; r = dict(src=src, own=k != size, frames=len(V))
        if src:
            U, K = C.convert(V, csab5.load(C.A[src])); r['loss'] = np.linalg.norm(C.skin(C.drawn(C.limbs(U))) - C.skin(K), axis=-1).mean(1)
            sole = idle if name == IDLE else move[k != size]
            U = U.astype(float); U[:, 1] += (sole - lift) / k
            if RIDE.match(name) or name == 'rakuba':                       # another origin on the 3DS: he sits where the N64 has him
                part = slice(-1, None) if re.search('up$|noru$', name) else slice(0, 1) if re.search('down$|rakuba', name) else slice(None); U[:, :3] += (V[part, :3] - U[part, :3]).mean(0)
            low = (floor(K) + sole).min(); n6 = (D6[name]['lo'] + k * D6[name]['y']).min(); r['floor'] = (n6, low)
        else: U = V.copy(); U[:, 1] += (old - lift) / k
        r.update(U=U, V=V); out[name] = r
    C.size = size; return out, lift


if __name__ == '__main__':
    form = sys.argv[1]; i, n = map(int, sys.argv[2:4]) if len(sys.argv) > 2 else (0, 1); D6 = {k: v for q in '01' for k, v in pickle.load(open('../out/plown_%s%s.pkl' % (form, q), 'rb')).items()}
    C = P.Conv(form); names = [x for x in sorted(C.n64names) if x in D6 and not re.match(OTHER[form], x)]
    os.makedirs('../out/player', exist_ok=True); pickle.dump(build(C, names[i::n], D6), open('../out/player/%s_%d.pkl' % (form, i), 'wb'))
