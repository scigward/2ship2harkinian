"""worn masks: how the 3DS model must move to lie on the N64 list (N64 = turn * 3DS * size + shift), best of the 24 quarter turns"""
import numpy as np, itertools, mm3d, cmb, n64dl, charmatch as CM
MASK = dict(truth='object_mask_truth_DL_0001A0', kafai='gKafeisMaskDL', nightwalk='object_mask_yofukasi_DL_000490', rabbit='object_mask_rabit_DL_000610', keaton='object_mask_ki_tan_DL_0004A0', garo='object_mask_json_DL_0004C0', romani='object_mask_romerny_DL_0007A0',
            chairman='object_mask_zacho_DL_000700', posthat='object_mask_posthat_DL_000290', couple='object_mask_meoto_DL_0005A0', fairy='object_mask_bigelf_DL_0016F0', gibudo='object_mask_gibudo_DL_000250', frog='gDonGeroMaskDL', camaro='object_mask_dancer_DL_000EF0', captain='object_mask_skj_DL_0009F0',
            stone='object_mask_stone_DL_000820', bremen='object_mask_bree_DL_0003C0', bomb='object_mask_bakuretu_DL_0005C0', pig='object_mask_bu_san_DL_000710', giant='object_mask_kyojin_DL_000380', demon='gFierceDeityMaskDL', goron='gGoronMaskDL', zora='gZoraMaskDL', deknuts='gDekuMaskDL',
            demon2='object_mask_boy_DL_000900', goron2='object_mask_goron_DL_0014A0', zora2='object_mask_zora_DL_000DB0', deknuts2='object_mask_nuts_DL_001D90')
if __name__ == '__main__':
    d = mm3d.Dump(); a = d.archive('zelda2_keep'); pack = n64dl.Pack('../testbed/mm.o2r'); full = {n.split('/')[-1]: n for n in pack.names if n.startswith('objects/')}
    for k, n in MASK.items():
        c = cmb.load(a['mask/model/mask_%s.cmb' % k]); W = np.array(c.world); Q = np.array([[c.mesh_data[i]['verts'][x]['pos'] for x in t] for i in range(len(c.mesh_data)) for t in c.mesh_data[i]['tris']], float); P = n64dl.geometry(pack, full[n])['tris']
        A, B = CM.sample(P, 700), CM.sample(Q, 700, 1)
        def icp(R):
            s, t = 1., A.mean(0) - (B @ R.T).mean(0)
            for _ in range(25):
                X = s * B @ R.T + t; D = np.linalg.norm(X[:, None] - A[None], axis=2); i = D.argmin(1); j = D.argmin(0); p = np.concatenate([B, B[j]]); q = np.concatenate([A[i], A]); pm, qm = p.mean(0), q.mean(0); u, z, vt = np.linalg.svd((q - qm).T @ (p - pm)); g = np.diag([1, 1, np.linalg.det(u @ vt)]); R = u @ g @ vt; s = (z * np.diag(g)).sum() / ((p - pm) ** 2).sum(); t = qm - s * R @ pm
            X = s * B @ R.T + t; D = np.linalg.norm(X[:, None] - A[None], axis=2); return (D.min(0).mean() + D.min(1).mean()) / 2, R, s, t
        e, R, s, t = icp(np.eye(3)); print('%-10s bones %d meshes %d  n64 %s..%s  3ds %s..%s  turn %3.0f size %.2f shift %s rest %3.0f' % (k, len(c.bones), len(c.mesh_data), P.reshape(-1, 3).min(0).astype(int), P.reshape(-1, 3).max(0).astype(int), Q.reshape(-1, 3).min(0).astype(int), Q.reshape(-1, 3).max(0).astype(int), np.degrees(np.arccos(np.clip((np.trace(R) - 1) / 2, -1, 1))), s, t.round().astype(int), e))
