"""objects.json (the answers of upgrade.py: archive, model, parts, place) -> N64 lists with the 3DS models: objects.py out.o2r"""
import json, re, sys, zipfile, numpy as np
import mm3d, cmb, model3

if __name__ == '__main__':
    d = mm3d.Dump(); arch = {}; new = {}
    for name, (a, p, ids, M) in json.load(open('objects.json')).items():
        if a not in arch: arch[a] = d.archive(a)
        raw = arch[a][p]; c = cmb.load(raw); M = np.array(M); R = np.linalg.inv(M[:, :3]).T
        for m in ids:
            for v in c.mesh_data[m]['verts']: v['pos'] = (M[:, :3] @ np.array(v['pos'], float) + M[:, 3]).tolist(); v['nrm'] = (R @ np.nan_to_num(np.array(v['nrm'], float))).tolist()
        stem = re.sub(r'T?$', '', p.rsplit('/', 1)[-1][:-4]); loop = [t for f, b in arch[a].items() if f.endswith('.cmab') and f.rsplit('/', 1)[-1][:-5] == stem for t in model3.tracks(b) if t[2]]
        path = 'mm3d/' + name[4:]; new[path] = model3.model(c, raw, ids, loop, new)
        new[name] = ('<DisplayList Version="0">\n<PipeSync/>\n<SetGeometryMode G_FOG="1"/>\n<Model Path="%s"/>\n<EndDisplayList/>\n</DisplayList>\n' % path).encode()
    with zipfile.ZipFile(sys.argv[1], 'w', zipfile.ZIP_DEFLATED, compresslevel=6) as z:
        for n, b in new.items(): z.writestr(n, b)
    print(len(new), 'files')
