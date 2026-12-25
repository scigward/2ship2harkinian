#ifndef GRAPHICS_H
#define GRAPHICS_H

void MotionBlur_RenderMenuOptions();

#ifdef __cplusplus

extern "C" {
#endif

void MotionBlur_Override(u8* status, s32* alpha);
void ContactShadows_Start(PlayState* play);
void ContactShadows_Draw(PlayState* play);
void DepthOfField_Draw(PlayState* play);
void Glow_Start(PlayState* play);
void Glow_Draw(PlayState* play);
void RoomMesh_SceneStart(PlayState* play);
s32 RoomMesh_HasModel(const char* path);
s32 RoomMesh_HasOwnFloor(void);
s32 SongEffect_Draw(PlayState* play, const char* path, s32 counter);
void RoomMesh_UpdateLights(PlayState* play);
void RoomMesh_ApplyLights(PlayState* play);
void RoomMesh_DrawBloom(PlayState* play);
Gfx* RoomMesh_SetFog(PlayState* play, Gfx* gfx);
s32 RoomMesh_Draw(PlayState* play, Room* room, u32 flags);
s32 RoomMesh_BindActorLights(PlayState* play, Actor* actor);
void RoomMesh_UpdateSky(EnvironmentContext* envCtx);
s32 RoomMesh_DrawSky(Gfx** gfx);
bool Notebook3DS_Draw(GraphicsContext* gfxCtx);
bool Notebook3DS_Update(Input* input);
bool PausePages3DS_IsOn(PauseContext* pauseCtx);
bool PausePages3DS_IsMap(PauseContext* pauseCtx);
void PausePages3DS_Draw(PlayState* play);

#ifdef __cplusplus
};
#endif

#endif // GRAPHICS_H
