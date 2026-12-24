#ifndef NATIVE_SKELETON_H
#define NATIVE_SKELETON_H

#ifdef __cplusplus
extern "C" {
#endif
#include "z64.h"
#include "z64skin.h"

// mm3d: characters drawn on their own 3DS skeleton and clips. The N64 limbs are still walked for the actor's callbacks.
void NativeSkel_Register(SkelAnime* skelAnime, const char* skeletonPath);
void NativeSkel_Begin(PlayState* play, void** skeleton, Vec3s* jointTable);
void NativeSkel_PreLimb(s32 limbIndex, Gfx* dList, Vec3f* pos, Vec3s* rot);
Gfx* NativeSkel_Limb(s32 limbIndex, Gfx* dList);
void NativeSkel_Transform(s32 limbIndex);
void NativeSkel_PushLimb(PlayState* play, s32 limbIndex, Gfx** dList, Gfx** gfx);
void NativeSkel_PopLimb(void);
s32 NativeSkel_IsActive(void);
s32 NativeSkel_DrawPart(s32 limbIndex, Gfx* dList, s32 withChildren);
void NativeSkel_End(PlayState* play, Gfx** gfx);
s32 NativeSkel_BeginSkin(PlayState* play, Skin* skin, s32 setTranslation);
void NativeSkel_EndSkin(PlayState* play, Gfx** gfx);

#ifdef __cplusplus
}
#endif

#endif
