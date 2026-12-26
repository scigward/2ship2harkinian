"""the bottle in Link's hand from his 3DS model, in the frame of his N64 hand: python bottle.py out.o2r"""
import sys, zipfile, numpy as np, playerexact as X, playermod as PM, model3, mm3d, cmb
from parts import XML
C = X.Conv('human'); D = mm3d.Dump(); raw = D.archive('zelda2_link_child_new')['child/model/link_child.cmb']; new = {}
for mesh, name in ((91, 'objects/gameplay_keep/gBottleGlassDL'), (92, 'objects/gameplay_keep/gBottleContentsDL'), (32, 'extra/bottle_cork')):
    c = cmb.load(raw); m = c.mesh_data[mesh]; f = lambda p: np.array(C.E.local_pos(15, dict(v, pos=p)))
    for v in m['verts']:
        p = np.array(v['pos'], float); q = f(p); n = f(p + 100 * np.array(v['nrm'])) - q; v['pos'], v['nrm'] = list(q), list(n / np.linalg.norm(n))
    new['mm3d/' + name] = model3.model(c, raw, [mesh], [(m['mat'], 32, 4, [0.])] if mesh == 92 else [], new)     # the color of the content comes from the game
    if name[0] == 'o': new['alt/' + name] = (XML % ('<SetGeometryMode G_FOG="1"/>\n<Model Path="mm3d/%s"/>\n' % name)).encode()
with zipfile.ZipFile('../out/' + sys.argv[1], 'w', zipfile.ZIP_DEFLATED) as z: [z.writestr(k, v) for k, v in new.items()]
print({k: len(v) for k, v in new.items()})
