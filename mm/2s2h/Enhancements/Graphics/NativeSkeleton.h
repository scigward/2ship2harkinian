#ifndef NATIVE_SKELETON_H
#define NATIVE_SKELETON_H

#ifdef __cplusplus
extern "C" {
#endif
#include "z64.h"
#include "z64skin.h"

// mm3d: characters drawn on their own 3DS skeleton and clips. The N64 limbs are still walked for the actor's callbacks.
void NativeSkel_Register(SkelAnime* skelAnime, const char* skeletonPath);
void NativeSkel_RegisterFairy(SkelAnime* skelAnime, s32 kind); // 0 Tatl, 1 Tael, 2 any other fairy
// Plays a 3DS motion that the N64 game does not have: start once, then loop. NULL goes back to the actor's own one
s32 NativeSkel_SetMotion(SkelAnime* skelAnime, const char* start, const char* loop);
void NativeSkel_Begin(PlayState* play, void** skeleton, Vec3s* jointTable);
void NativeSkel_PreLimb(s32 limbIndex, Gfx* dList, Vec3f* pos, Vec3s* rot);
Gfx* NativeSkel_Limb(s32 limbIndex, Gfx* dList);
void NativeSkel_PreTransform(s32 limbIndex);
void NativeSkel_Transform(s32 limbIndex);
void NativeSkel_PushLimb(PlayState* play, s32 limbIndex, Gfx** dList, Gfx** gfx);
void NativeSkel_PopLimb(void);
s32 NativeSkel_IsActive(void);
s32 NativeSkel_GetBone(s32 bone, MtxF* out); // in the world, false without the 3DS model
void NativeSkel_DrawLast(PlayState* play, const char* list);
s32 NativeSkel_DrawPart(s32 limbIndex, Gfx* dList, s32 withChildren);
void NativeSkel_End(PlayState* play, Gfx** gfx);

// Bones that the actor places itself, and one bit per group: drawn at all, drawn in red
typedef struct {
    s32 first, count;
    MtxF bones[44];
    u32 shown, red;
} NativeChain;
// For actors without an N64 skeleton. The frame has to be inside the clip, false without the 3DS model
s32 NativeSkel_DrawPose(PlayState* play, const char* path, s32 clip, f32 frame, const NativeChain* chain, Gfx** gfx);
s32 NativeSkel_BeginSkin(PlayState* play, Skin* skin, s32 setTranslation);
void NativeSkel_EndSkin(PlayState* play, Gfx** gfx);

// The shortest turn between two ZYX rotations. Blending angle by angle can swing the long way around
void NativeSkel_BlendRot(Vec3s* out, const Vec3s* from, const Vec3s* to, f32 weight);

// mm3d: the 3DS animations of Link, his forms and Kafei
typedef struct {
    f32 thigh, shin, floorOffset;
} PlayerLegs;
void PlayerClips_LoadFrame(PlayState* play, const char* animation, const Vec3s* n64Data, s32 frame, Vec3s* frameTable);
s32 PlayerClips_Blend(s32 count, Vec3s* out, const Vec3s* from, const Vec3s* to, f32 weight);
f32 PlayerClips_GetLift(Actor* actor); // how much higher the 3DS body stands
const PlayerLegs* PlayerClips_GetLegs(Actor* actor);
void** PlayerClips_GetSkeleton(Actor* actor, void** skeleton); // the same limbs on the joints of the 3DS body
Gfx* PlayerParts_Hand(Player* player, Gfx** lists, Gfx* dList, s32 fromAnimation);
Gfx* PlayerParts_FirstPersonArm(Player* player, s32 limbIndex, Gfx* dList);
const MtxF* PlayerParts_GetBowString(Player* player); // from the right hand to the string

#ifdef __cplusplus
}
#endif

#endif
