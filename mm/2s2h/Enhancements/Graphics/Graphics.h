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
// True while the player has the 3DS files but switched the mods off (Tab)
s32 RoomMesh_IsModOff(void);
// Brings the menus and the place to the state of that switch
void RoomMesh_FollowSwitch(PlayState* play);
s32 RoomMesh_HasModel(const char* path);
Gfx* RoomMesh_Sparkle(const char* list);
s32 HookshotPointer_Draw(PlayState* play, Player* player, Vec3f* start, Vec3f* end);
s32 RoomMesh_HasOwnFloor(void);
s32 SongEffect_Draw(PlayState* play, const char* path, s32 counter);
void RoomMesh_UpdateLights(PlayState* play);
void RoomMesh_ApplyLights(PlayState* play);
void RoomMesh_DrawBloom(PlayState* play);
Gfx* RoomMesh_SetFog(PlayState* play, Gfx* gfx);
s32 RoomMesh_Draw(PlayState* play, Room* room, u32 flags);
s32 RoomMesh_BindActorLights(PlayState* play, Actor* actor);
void RoomMesh_BindLightsAt(PlayState* play, Vec3f* pos);
// The leaf of a cut bush, or the given N64 one
Gfx* RoomMesh_BushLeaf(Gfx* leaf);
void RoomMesh_UpdateSky(EnvironmentContext* envCtx);
s32 RoomMesh_DrawSky(Gfx** gfx);
void RoomMesh_DrawSunFlare(PlayState* play, s32 isCovered);
bool Notebook3DS_Draw(GraphicsContext* gfxCtx);
bool Notebook3DS_Update(Input* input);
// The page of the Sheikah Stone. False while it is closed
bool HintPage3DS_Draw(GraphicsContext* gfxCtx);
bool HintPage3DS_Update(PlayState* play);
bool PausePages3DS_IsOn(PauseContext* pauseCtx);
bool PausePages3DS_IsMap(PauseContext* pauseCtx);
void PausePages3DS_Draw(PlayState* play);
// Each part of the 3DS HUD returns false when the N64 game draws its own
bool Hud3DS_DrawHearts(PlayState* play);
bool Hud3DS_DrawMagic(PlayState* play);
bool Hud3DS_DrawCounters(PlayState* play);
bool Hud3DS_DrawButtons(PlayState* play);
bool Hud3DS_DrawIcon(PlayState* play, s32 button);
bool Hud3DS_DrawAmmo(PlayState* play, s32 button);
bool Hud3DS_DrawBAction(PlayState* play);
bool Hud3DS_DrawAButton(PlayState* play);
bool Hud3DS_DrawClock(PlayState* play, s32 alpha);
bool Hud3DS_DrawMinigame(PlayState* play);
// What the small map shows. A room is -1 for none
typedef struct {
    s32 room;
    s32 prevRoom;
    f32 swap; // From 1 to 0 while the map moves to a new room
    s32 scale;
    s32 startX, startZ, startYaw;
    bool hasRooms, hasIcons, hasStart, isMirrored;
} MinimapView;
bool Hud3DS_DrawMinimap(PlayState* play, const MinimapView* view);
bool Hud3DS_DrawTimerIcon(PlayState* play, s32 timer);
bool Hud3DS_DrawBossName(PlayState* play, TitleCardContext* titleCtx);
bool Hud3DS_DrawTimerDigits(PlayState* play, s32 timer, const s16* digits, s32 count, u32 color);
// The 3DS message box. The other functions work only while it is on
bool TextBox3DS_IsOn(PlayState* play);
// True while a box covers the lower part of the screen
bool TextBox3DS_IsLow(PlayState* play);
Gfx* TextBox3DS_DrawBox(PlayState* play, Gfx* gfx);
Gfx* TextBox3DS_DrawItem(MessageContext* msgCtx, Gfx* gfx);
Gfx* TextBox3DS_DrawCross(MessageContext* msgCtx, Gfx* gfx);
// The numbers that the player enters, and the light behind the current one
bool TextBox3DS_IsInput(MessageContext* msgCtx, s16 pos);
Gfx* TextBox3DS_DrawDigit(MessageContext* msgCtx, Gfx* gfx, u8 character);
Gfx* TextBox3DS_DrawSign(MessageContext* msgCtx, Gfx* gfx, u8 character);
Gfx* TextBox3DS_DrawInput(MessageContext* msgCtx, Gfx* gfx);
Gfx* TextBox3DS_DrawEndIcon(PlayState* play, Gfx* gfx);
Gfx* TextBox3DS_DrawChoice(PlayState* play, Gfx* gfx, s32 count);
void TextBox3DS_SetEndIcon(u16 icon);
s16 TextBox3DS_GetTextX(MessageContext* msgCtx, s16 line);
s16 TextBox3DS_GetTextY(MessageContext* msgCtx);
s16 TextBox3DS_GetWidth(u8 character);
s16 TextBox3DS_GetShift(u8 character);
s16 TextBox3DS_GetNoteY(s16 y);
Color_RGB8 TextBox3DS_GetColor(u8 code);

#ifdef __cplusplus
};
#endif

#endif // GRAPHICS_H
