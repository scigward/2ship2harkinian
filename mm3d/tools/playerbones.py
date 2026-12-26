"""The 3DS skeleton in the pose table of the N64 game: 21 N64 limbs plus 4 bones that only the 3DS body has.
The 3DS bones have the axes of the N64 limbs (boneaxis.py), so a limb is its bone: same place, same angles, same mesh coordinates"""
import copy, numpy as np
SPINE, HAT2, CLAVL, CLAVR = 21, 22, 23, 24
#        limb: bone
BONE = {0: 1, 1: 2, 2: 2, 3: 6, 4: 7, 5: 8, 6: 3, 7: 4, 8: 5, 9: 9, 10: 11, 11: 12, 12: 10, 13: 15, 14: 16, 15: 17, 16: 19, 17: 20, 18: 21, 19: 22, 20: 9, SPINE: 10, HAT2: 13, CLAVL: 14, CLAVR: 18}
PAR = {0: None, 1: 0, 2: 1, 3: 2, 4: 3, 5: 4, 6: 2, 7: 6, 8: 7, 9: 0, 21: 9, 20: 9, 10: 21, 11: 10, 22: 11, 12: 21, 23: 21, 13: 23, 14: 13, 15: 14, 24: 21, 16: 24, 17: 16, 18: 17, 19: 21}
KIDS = {0: [1, 9], 1: [2], 2: [3, 6], 3: [4], 4: [5], 6: [7], 7: [8], 9: [21, 20], 21: [10, 12, 23, 24, 19], 10: [11], 11: [22], 23: [13], 13: [14], 14: [15], 24: [16], 16: [17], 17: [18]}
ORDER = [0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 21, 10, 11, 22, 12, 23, 13, 14, 15, 24, 16, 17, 18, 19, 20]
LIMB_OF = {0: 1, 1: 1, 2: 1, 3: 6, 4: 7, 5: 8, 6: 3, 7: 4, 8: 5, 9: 20, 10: SPINE, 11: 10, 12: 11, 13: HAT2, 14: CLAVL, 15: 13, 16: 14, 17: 15, 18: CLAVR, 19: 16, 20: 17, 21: 18, 22: 19}
LIST_OF = {2: 1, 9: 20, SPINE: 20, CLAVL: 20, CLAVR: 20, HAT2: 11, 15: 14, 18: 17, 19: 20, 12: 20, 0: 1}      # limbs without a list of their own, or whose list the game swaps


class Exact:
    """the rig that the skin builders use: limb frame = 3DS bone frame. c: 3DS model, S: N64 skeleton (for the names of its lists)"""
    map = BONE

    def __init__(self, c, S):
        self.c, self.S = c, S; self.rest = np.array(c.world); self.inv = np.linalg.inv(self.rest)
        self.pos = {l: np.round(c.bones[b]['pos']).astype(int) if l not in (0, 2, 12, 20) else np.zeros(3, int) for l, b in BONE.items()}
        for l, b in BONE.items(): assert l in (0, 2, 12, 20) or c.bones[b]['parent'] == BONE[PAR[l]], (l, b)

    def limb_of(self, b): return LIMB_OF.get(b)
    def local_pos(self, l, v): return (self.inv[BONE[l]] @ np.append(np.asarray(v['pos'], float), 1))[:3]
    def normal_local(self, l, n): return self.rest[BONE[l]][:3, :3].T @ np.asarray(n, float)

    def mesh_local(self, full, mi, l):
        md = full.mesh_data[mi]; out = copy.copy(full); out.mesh_data = [dict(md, verts=[dict(v, pos=self.local_pos(l, v), nrm=self.normal_local(l, v['nrm'])) for v in md['verts']])]; return out
