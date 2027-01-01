#include <algorithm>
#include <cmath>
#include <cstdlib>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <vector>

#include <ship/Context.h>
#include <ship/resource/ResourceManager.h>
#include <ship/resource/archive/ArchiveManager.h>
#include <ship/resource/type/Blob.h>
#include "Page3DS.h"

extern "C" {
#include "functions.h"
#include "macros.h"
#include "variables.h"
#include "Graphics.h"
#include "objects/gameplay_keep/gameplay_keep.h"
bool ResourceMgr_IsAltAssetsEnabled();
float OTRGetAspectRatio();
void OTRMessage_SelectTable(PlayState* play, bool isAlt);
s32 Environment_IsSceneUpsideDown(PlayState* play);
extern f32 sSunPrimAlpha;
extern Mtx* sSkyboxDrawMatrix;
void Environment_UpdateLights(PlayState* play, EnvironmentContext* envCtx, LightContext* lightCtx);
Light* Lights_FindSlot(Lights* lights);
void Lights_BindDirectional(Lights* lights, LightParams* params, void* unused);
}

// A scene with this file also replaces the floors, and those only change when the scene loads
static bool sOwnFloor = false;
static bool sStartedWithMod = false;

// The light settings of the 3DS scene (first those for rooms, then those for actors),
// and the light that the game makes from them for this frame
static std::shared_ptr<Ship::Blob> sLightSettings;
static bool sLightReady = false;
// limit and strength of the bloom for each layer of the scene
static std::shared_ptr<Ship::Blob> sBloom;
static LightContext sRoomLight, sActorLight;
static LightInfo sSun[2];

static bool IsOn() {
    return sOwnFloor ? sStartedWithMod : ResourceMgr_IsAltAssetsEnabled();
}

static bool HasFile(const std::string& path) {
    static std::unordered_map<std::string, bool> sFiles;
    auto [it, isNew] = sFiles.try_emplace(path);
    if (isNew) {
        it->second = Ship::Context::GetRawInstance()->GetResourceManager()->GetArchiveManager()->HasFile(path);
    }
    return it->second;
}

extern "C" s32 RoomMesh_IsModOff(void) {
    return !ResourceMgr_IsAltAssetsEnabled() && HasFile("mm3d/ui/notebook");
}

static void SwitchMenus(PlayState* play) {
    SwitchPages(ResourceMgr_IsAltAssetsEnabled());
    OTRMessage_SelectTable(play, ResourceMgr_IsAltAssetsEnabled());
}

// Link returns to this place after a fall. The spot of the reload can be a pit in the other floor.
static RespawnData sOldRespawn;
static bool sIsReload = false;

// The floors, start places and paths of the 3DS scenes differ, so the scene loads again at the same spot
static void ReloadScene(PlayState* play) {
    Player* player = GET_PLAYER(play);
    sOldRespawn = gSaveContext.respawn[RESPAWN_MODE_DOWN];
    sIsReload = true;
    Play_SetRespawnData(play, RESPAWN_MODE_DOWN, gSaveContext.save.entrance, play->roomCtx.curRoom.num,
                        PLAYER_PARAMS(0xFF, PLAYER_START_MODE_D), &player->actor.world.pos, player->actor.shape.rot.y);
    play->nextEntrance = gSaveContext.respawn[RESPAWN_MODE_DOWN].entrance;
    play->transitionTrigger = TRANS_TRIGGER_START;
    play->transitionType = TRANS_TYPE_INSTANT;
    gSaveContext.nextTransitionType = TRANS_TYPE_FADE_BLACK_FAST;
    gSaveContext.respawnFlag = -8;
}

// Not in a cutscene, a fight with a boss, a minigame, on a moving platform or while Link holds something
static bool CanReload(PlayState* play) {
    Player* player = GET_PLAYER(play);
    if (gSaveContext.gameMode != GAMEMODE_NORMAL || player == nullptr ||
        play->transitionTrigger != TRANS_TRIGGER_OFF || play->transitionMode != TRANS_MODE_OFF ||
        play->csCtx.state != CS_STATE_IDLE || play->roomCtx.status != 0 || Player_InCsMode(play) ||
        play->actorCtx.actorLists[ACTORCAT_BOSS].first != nullptr ||
        gSaveContext.minigameStatus == MINIGAME_STATUS_ACTIVE) {
        return false;
    }
    for (s32 timer = 0; timer < TIMER_ID_MAX; timer++) {
        if (timer != TIMER_ID_MOON_CRASH && gSaveContext.timerStates[timer] != TIMER_STATE_OFF) {
            return false;
        }
    }
    if (player->stateFlags1 & (PLAYER_STATE1_DEAD | PLAYER_STATE1_CARRYING_ACTOR | PLAYER_STATE1_800000)) { // on Epona
        return false;
    }
    return (player->stateFlags1 & PLAYER_STATE1_8000000) || // swims
           ((player->actor.bgCheckFlags & BGCHECKFLAG_GROUND) && player->actor.floorBgId == BGCHECK_SCENE);
}

extern "C" void RoomMesh_FollowSwitch(PlayState* play) {
    if (sIsReload && play->transitionTrigger == TRANS_TRIGGER_OFF && gSaveContext.respawnFlag != -8) {
        sOldRespawn.data = gSaveContext.respawn[RESPAWN_MODE_DOWN].data; // 0 lets the game store the next spot
        gSaveContext.respawn[RESPAWN_MODE_DOWN] = sOldRespawn;
        sIsReload = false;
    }
    if (play->pauseCtx.state != PAUSE_STATE_OFF || play->pauseCtx.bombersNotebookOpen ||
        play->msgCtx.msgMode != MSGMODE_NONE) {
        return;
    }
    SwitchMenus(play);
    if (sOwnFloor && sStartedWithMod != ResourceMgr_IsAltAssetsEnabled() && CanReload(play)) {
        ReloadScene(play);
    }
}

extern "C" void RoomMesh_SceneStart(PlayState* play) {
    SwitchMenus(play);
    sOwnFloor = HasFile(std::string("mm3d/scenes/") + play->loadedScene->segment.fileName + "/floor");
    sStartedWithMod = ResourceMgr_IsAltAssetsEnabled();

    const std::string light = std::string("mm3d/scenes/") + play->loadedScene->segment.fileName + "/light";
    const std::string layer = light + std::to_string(gSaveContext.sceneLayer);
    const std::string bloom = std::string("mm3d/scenes/") + play->loadedScene->segment.fileName + "/bloom";
    sLightReady = false;
    sLightSettings = sBloom = nullptr;
    auto resources = Ship::Context::GetRawInstance()->GetResourceManager();
    if (HasFile(light + "0")) {
        sLightSettings =
            std::static_pointer_cast<Ship::Blob>(resources->LoadResource(HasFile(layer) ? layer : light + "0"));
    }
    if (HasFile(bloom)) {
        sBloom = std::static_pointer_cast<Ship::Blob>(resources->LoadResource(bloom));
    }
}

// Runs before the game's own update, on a copy, so that both blend in step
extern "C" void RoomMesh_UpdateLights(PlayState* play) {
    if (sLightSettings == nullptr) {
        return;
    }
    // The 3DS floors use light numbers that the shorter N64 list does not have
    static std::vector<EnvLightSettings> sPadded;
    auto* own = play->envCtx.lightSettingsList;
    if (own != sPadded.data()) {
        sPadded.assign(own, own + play->envCtx.numLightSettings);
        sPadded.resize(LIGHT_SETTING_MAX + 1, own[0]);
        own = sPadded.data();
    }
    const int count = sLightSettings->Data.size() / sizeof(EnvLightSettings) / 2;
    auto* settings = (EnvLightSettings*)sLightSettings->Data.data();
    for (LightContext* light : { &sRoomLight, &sActorLight }) {
        EnvironmentContext env = play->envCtx;
        env.numLightSettings = count;
        // the 3DS fog is in world units
        env.adjLightSettings.fogNear = env.adjLightSettings.zFar = 0;
        play->envCtx.lightSettingsList = settings;
        settings += count;
        *light = play->lightCtx;
        Environment_UpdateLights(play, &env, light);
        sSun[0] = env.dirLight1;
        sSun[1] = env.dirLight2;
    }
    play->envCtx.lightSettingsList = own;
    sLightReady = true;
}

// Runs after the game's own update
extern "C" void RoomMesh_ApplyLights(PlayState* play) {
    if (!sLightReady || !IsOn()) {
        return;
    }
    std::copy_n(sActorLight.ambientColor, 3, play->lightCtx.ambientColor);
    std::copy_n(sActorLight.fogColor, 3, play->lightCtx.fogColor);
    play->envCtx.dirLight1 = sSun[0];
    play->envCtx.dirLight2 = sSun[1];
}

extern "C" void RoomMesh_DrawBloom(PlayState* play) {
    const size_t at = gSaveContext.sceneLayer * 2;
    if (sBloom == nullptr || !IsOn() || at + 1 >= sBloom->Data.size() || sBloom->Data[at + 1] == 0) {
        return;
    }
    f32* params = (f32*)GRAPH_ALLOC(play->state.gfxCtx, 12 * sizeof(f32));
    std::fill_n(params, 12, 0.0f);
    params[2] = (u8)sBloom->Data[at] / 255.0f;
    params[11] = std::min((u8)sBloom->Data[at + 1] / 255.0f / 0.7f, 1.0f);
    OPEN_DISPS(play->state.gfxCtx);
    gSPEffect(OVERLAY_DISP++, G_FX_BLOOM, params);
    CLOSE_DISPS(play->state.gfxCtx);
}

extern "C" Gfx* RoomMesh_SetFog(PlayState* play, Gfx* gfx) {
    gSPModel(gfx++, NULL, play->gameplayFrames * 3);
    // a day has 2400 frames and starts at 6:00
    const u32 day = CLAMP(CURRENT_DAY, 1, 3) - 1;
    gSPModel(gfx++, NULL, G_MODEL_DAY + day * 2400 + (u16)(CURRENT_TIME - CLOCK_TIME(6, 0)) * 2400 / DAY_LENGTH);
    if (sLightReady && IsOn()) {
        // the file has the end of the fog and the far plane in 1/8 units
        gSPFogRange(gfx++, sRoomLight.fogNear, sRoomLight.zFar * 2);
        gSPFogFar(gfx++, sActorLight.zFar * 8);
    }
    return gfx;
}

// The 3DS gives a room or an actor at most 4 lights: the directional ones (not inside), then the nearest lamps.
// Lamps that do not reach a sphere of the given size are left out
static void BindLights(PlayState* play, LightContext* ambient, bool inside, const Vec3f& at, f32 size) {
    Lights* lights = LightContext_NewLights(ambient, play->state.gfxCtx);
    std::vector<std::pair<float, LightPoint*>> lamps;
    for (LightNode* node = play->lightCtx.listHead; node != NULL; node = node->next) {
        LightParams* params = &node->info->params;
        if (node->info->type != LIGHT_DIRECTIONAL) {
            const float distance =
                hypotf(hypotf(params->point.x - at.x, params->point.y - at.y), params->point.z - at.z);
            if (params->point.radius > 0 && (size <= 0.0f || distance < hypotf(size, params->point.radius))) {
                lamps.emplace_back(distance, &params->point);
            }
        } else if (!inside) {
            Lights_BindDirectional(lights, params, NULL);
        }
    }
    std::sort(lamps.begin(), lamps.end());
    for (auto& [distance, lamp] : lamps) {
        Light* light = lights->numLights < 4 ? Lights_FindSlot(lights) : NULL;
        if (light == NULL) {
            break;
        }
        std::copy_n(lamp->color, 3, light->p.col);
        std::copy_n(lamp->color, 3, light->p.colc);
        light->p.pos[0] = lamp->x;
        light->p.pos[1] = lamp->y;
        light->p.pos[2] = lamp->z;
        light->p.unk3 = G_MODEL_LAMP;
        light->p.unk7 = lamp->radius >> 8;
        light->p.unkE = lamp->radius;
    }
    Lights_Draw(lights, play->state.gfxCtx);
}

// The file has two bits for each actor: 1 takes the ambient light of the room, 2 takes no directional lights
extern "C" s32 RoomMesh_BindActorLights(PlayState* play, Actor* actor) {
    static std::shared_ptr<Ship::Blob> sFlags =
        HasFile("mm3d/actorlight") ? std::static_pointer_cast<Ship::Blob>(
                                         Ship::Context::GetRawInstance()->GetResourceManager()->LoadResource("mm3d/actorlight"))
                                   : nullptr;
    if (!sLightReady || !IsOn() || sFlags == nullptr) {
        return false;
    }
    const u8 flags = actor->id < (s32)sFlags->Data.size() ? sFlags->Data[actor->id] : 0;
    BindLights(play, flags & 1 ? &sRoomLight : &play->lightCtx, flags & 2, actor->world.pos, actor->cullingVolumeScale);
    return true;
}

// For actors that draw many things in different places
extern "C" void RoomMesh_BindLightsAt(PlayState* play, Vec3f* pos) {
    if (sLightReady && IsOn()) {
        BindLights(play, &play->lightCtx, false, *pos, 0.0f);
    }
}

extern "C" s32 RoomMesh_HasModel(const char* path) {
    return IsOn() && HasFile(path);
}

extern "C" Gfx* RoomMesh_BushLeaf(Gfx* leaf) {
    static Gfx sLeaf[] = { gsDma0p(G_MODEL, "mm3d/extra/bush_leaf", G_MODEL_PLAIN), gsSPEndDisplayList() };
    return RoomMesh_HasModel("mm3d/extra/bush_leaf") ? sLeaf : leaf;
}

// The 3DS game has an own picture for each user of the N64 sun sparkle
extern "C" Gfx* RoomMesh_Sparkle(const char* list) {
    return RoomMesh_HasModel("mm3d/effects/gSearchLight") ? (Gfx*)list : (Gfx*)gSunSparkleModelDL;
}

// The light tunnel in front of the camera while a song plays, 100 game frames long
extern "C" s32 SongEffect_Draw(PlayState* play, const char* path, s32 counter) {
    if (!RoomMesh_HasModel(path)) {
        return false;
    }
    Camera* camera = GET_ACTIVE_CAM(play);
    const Vec3f quake = Camera_GetQuakeOffset(camera);
    f32 distance = 1292.0f - 87.0f * std::clamp((play->view.fovy - 45.0f) / 15.0f, 0.0f, 1.0f);
    if (counter < 16) {
        distance *= Math_SinS(counter << 10);
    }

    OPEN_DISPS(play->state.gfxCtx);
    Gfx_SetupDL25_Xlu(play->state.gfxCtx);
    Matrix_Translate(camera->eye.x + quake.x, camera->eye.y + quake.y, camera->eye.z + quake.z, MTXMODE_NEW);
    Matrix_Scale(0.1f, 0.1f, 0.1f, MTXMODE_APPLY);
    Matrix_ReplaceRotation(&play->billboardMtxF);
    Matrix_Translate(0.0f, 0.0f, -distance, MTXMODE_APPLY);
    MATRIX_FINALIZE_AND_LOAD(POLY_XLU_DISP++, play->state.gfxCtx);
    gSPModel(POLY_XLU_DISP++, path, counter * 3);
    CLOSE_DISPS(play->state.gfxCtx);
    return true;
}

extern "C" s32 RoomMesh_HasOwnFloor(void) {
    return sOwnFloor && sStartedWithMod;
}

// Draws the 3DS model of a room. Returns false for a room without one
extern "C" s32 RoomMesh_Draw(PlayState* play, Room* room, u32 flags) {
    static std::unordered_set<std::string> sModels;
    if (!IsOn() || room->num < 0) {
        return false;
    }
    const std::string path =
        std::string("mm3d/scenes/") + play->loadedScene->segment.fileName + "/" + std::to_string(room->num);
    const bool hasOpa = HasFile(path + "_opa");
    const bool hasXlu = HasFile(path + "_xlu");
    const bool hasMore = HasFile(path + "_more");
    if (!hasOpa && !hasXlu && !hasMore) {
        return false;
    }
    // the drawing thread reads the names later
    auto model = [&](const char* kind) { return sModels.insert(path + kind).first->c_str(); };
    static Vec3f sZero = { 0.0f, 0.0f, 0.0f };
    const u32 time = play->gameplayFrames * 3;

    auto bindLights = [&](LightContext* light, bool inside) {
        const Vec3f& at = play->view.at;
        if (sLightReady) {
            BindLights(play, light, inside, { at.x * 0.8f, at.y * 0.8f, at.z * 0.8f }, 0.0f);
        }
    };
    bindLights(&sRoomLight, HasFile(path + "_inside" + std::to_string(gSaveContext.sceneLayer)));
    OPEN_DISPS(play->state.gfxCtx);
    if ((flags & ROOM_DRAW_OPA) && (hasOpa || hasMore)) {
        func_800BCBF4(&sZero, play);
        func_8012C268(&play->state);
        gSPMatrix(POLY_OPA_DISP++, &gIdentityMtx, G_MTX_NOPUSH | G_MTX_LOAD | G_MTX_MODELVIEW);
        if (hasOpa) {
            gSPModel(POLY_OPA_DISP++, model("_opa"), time);
        }
        if (hasMore) {
            // water or a platform that the 3DS game adds to the room
            gSPModel(POLY_OPA_DISP++, model("_more"), time);
        }
    }
    if ((flags & ROOM_DRAW_XLU) && hasXlu) {
        func_800BCC68(&sZero, play);
        Gfx_SetupDL25_Xlu(play->state.gfxCtx);
        gSPMatrix(POLY_XLU_DISP++, &gIdentityMtx, G_MTX_NOPUSH | G_MTX_LOAD | G_MTX_MODELVIEW);
        gSPModel(POLY_XLU_DISP++, model("_xlu"), time);
        if (HasFile(path + "_water")) {
            bindLights(&play->lightCtx, false); // the 3DS lights the water like an actor
            gSPModel(POLY_XLU_DISP++, model("_water"), time);
        }
    }
    CLOSE_DISPS(play->state.gfxCtx);
    if (sLightReady) {
        Lights* lights = LightContext_NewLights(&play->lightCtx, play->state.gfxCtx);
        lights->enablePosLights = play->roomCtx.curRoom.enablePosLights;
        Lights_BindAll(lights, play->lightCtx.listHead, NULL, play);
        Lights_Draw(lights, play->state.gfxCtx);
    }
    return true;
}

// The 3DS sky: which two color sets this hour mixes, and how far the stars are out
static u8 sSkySet[2];
static f32 sSkyMix, sSkyStars;
// The weather of the 3DS sky (fine, cloudy, dark): the old one fades into the new one in five seconds
static u8 sSkyWeather[2];
static f32 sWeatherMix;

// The rain and the snow have the cloudy sky, and the last day is dark from nine o'clock on
static u8 SkyWeather() {
    if (gWeatherMode != WEATHER_MODE_CLEAR) {
        return 1;
    }
    const bool isEnd = CURRENT_DAY == 3 && (CURRENT_TIME >= CLOCK_TIME(9, 0) || CURRENT_TIME < CLOCK_TIME(6, 0));
    return isEnd && SubS_FindActor(gPlayState, NULL, ACTORCAT_SWITCH, ACTOR_EN_TEST4) != NULL ? 2 : 0;
}

// The file has 9 slots for each sky: start, end, first and second color set. A set number is 24 per sky plus the
// part of the day, and the last part is the night
extern "C" void RoomMesh_UpdateSky(EnvironmentContext* envCtx) {
    if (!HasFile("mm3d/sky/hours")) {
        return;
    }
    auto hours = std::static_pointer_cast<Ship::Blob>(
        Ship::Context::GetRawInstance()->GetResourceManager()->LoadResource("mm3d/sky/hours"));
    const u16* slot = (const u16*)hours->Data.data() + envCtx->skyboxConfig * 9 * 4;
    const u16 time = gSaveContext.skyboxTime;
    for (int i = 0; i < 9; i++, slot += 4) {
        if (time < slot[0] || (time >= slot[1] && slot[1] != 0xFFFF)) {
            continue;
        }
        sSkyMix = (f32)(time - slot[0]) / (slot[1] - slot[0]);
        sSkyStars = 0.0f;
        for (int k = 0; k < 2; k++) {
            sSkySet[k] = slot[2 + k] / 24 * 4 + slot[2 + k] % 4;
            if (slot[2 + k] % 4 == 3) {
                sSkyStars += k == 0 ? 1.0f - sSkyMix : sSkyMix;
            }
        }
        break;
    }

    if (gPlayState->gameplayFrames < 2) {
        sSkyWeather[0] = sSkyWeather[1] = gWeatherMode != WEATHER_MODE_CLEAR;
        sWeatherMix = 1.0f;
    }
    sWeatherMix = std::min(sWeatherMix + 0.01f, 1.0f);
    // The 3DS game starts no change while the sky goes from one part of the day to the next
    if (sWeatherMix >= 1.0f && sSkySet[0] == sSkySet[1] && sSkyWeather[1] != SkyWeather()) {
        sSkyWeather[0] = sSkyWeather[1];
        sSkyWeather[1] = SkyWeather();
        sWeatherMix = 0.0f;
    }
}

// Draws the model of the old and of the new weather. The dome is solid, so its old model never fades
static Gfx* DrawWeather(Gfx* g, const char* const (&models)[3], bool isSolid) {
    for (int i = sWeatherMix < 1.0f ? 0 : 1; i < 2; i++) {
        const f32 alpha = i == 1 ? sWeatherMix : isSolid ? 1.0f : 1.0f - sWeatherMix;
        gDPSetPrimColor(g++, 0, 0, sSkySet[0], sSkySet[1], (u8)(sSkyMix * 255.0f), (u8)(alpha * 255.0f));
        gSPModel(g++, models[sSkyWeather[i]], G_MODEL_SKY);
    }
    return g;
}

extern "C" void RoomMesh_DrawSun(PlayState* play, bool isGlow) {
    static const char* sSuns[] = { "mm3d/effects/sun", "mm3d/effects/sun_dull" };
    static const char* sCaps[] = { "mm3d/effects/suncap", "mm3d/effects/suncap_dull" };
    const Vec3f eye = play->view.eye, sun = play->envCtx.sunPos;
    const f32 height = Environment_IsSceneUpsideDown(play) ? -sun.y : sun.y;
    const f32 fade = std::clamp((height / 25.0f + 50.0f) / 75.0f, 0.0f, 1.0f);
    // Ten times closer and smaller than in the 3DS game, so that the far plane never cuts it
    const f32 size = (0.6f + 0.4f * fade) * 0.1f;
    const f32 aside = hypotf(sun.x, sun.z);
    Vec3f axis = { sun.z / aside, 0.0f, -sun.x / aside };

    OPEN_DISPS(play->state.gfxCtx);
    Gfx_SetupDL54_Opa(play->state.gfxCtx);
    gSPClearGeometryMode(POLY_OPA_DISP++, G_FOG);

    Matrix_Translate(eye.x + sun.x * 0.1f, eye.y + sun.y * 0.1f, eye.z + sun.z * 0.1f, MTXMODE_NEW);
    if (isGlow) {
        Matrix_RotateAxisF(atan2f(aside, sun.y), &axis, MTXMODE_APPLY);
        Matrix_Scale(20.0f * size, 20.0f * size, 20.0f * size, MTXMODE_APPLY);
    } else {
        Matrix_Mult(&play->billboardMtxF, MTXMODE_APPLY);
        Matrix_Scale(12.8f * size, 12.8f * size, 1.0f, MTXMODE_APPLY);
    }
    MATRIX_FINALIZE_AND_LOAD(POLY_OPA_DISP++, play->state.gfxCtx);
    for (int i = sWeatherMix < 1.0f ? 0 : 1; i < 2; i++) {
        const f32 alpha = i == 1 ? sWeatherMix : 1.0f - sWeatherMix;
        gDPSetPrimColor(POLY_OPA_DISP++, 0, 0, 0, 0, 0, (u8)(fade * alpha * sSunPrimAlpha));
        gSPModel(POLY_OPA_DISP++, (isGlow ? sCaps : sSuns)[sSkyWeather[i] != 0], G_MODEL_SKY);
    }
    CLOSE_DISPS(play->state.gfxCtx);
}

extern "C" s32 RoomMesh_DrawSky(Gfx** gfx) {
    if (!HasFile("mm3d/sky/hours") || !IsOn()) {
        return false;
    }
    static const char* sDomes[] = { "mm3d/sky/dome", "mm3d/sky/dome1", "mm3d/sky/dome2" };
    static const char* sClouds[] = { "mm3d/sky/clouds", "mm3d/sky/clouds1", "mm3d/sky/clouds2" };
    Gfx* g = *gfx;
    gSPClearGeometryMode(g++, G_FOG);
    g = DrawWeather(g, sDomes, true);
    if (sSkyStars > 0.0f) {
        // the stars flicker, and this must not touch the random numbers of the game
        gDPSetPrimColor(g++, 0, 0, 0, 0, 0, (u8)(sSkyStars * (179 + rand() % 77)));
        gSPModel(g++, "mm3d/sky/stars", G_MODEL_SKY);
    }
    // The clouds cover the light around the sun, but not the sun itself
    const bool hasSun =
        gPlayState != NULL && !gPlayState->envCtx.sunDisabled && RoomMesh_HasModel("mm3d/effects/suncap");
    if (hasSun) {
        *gfx = g;
        RoomMesh_DrawSun(gPlayState, true);
        g = *gfx;
        gSPMatrix(g++, sSkyboxDrawMatrix, G_MTX_NOPUSH | G_MTX_LOAD | G_MTX_MODELVIEW);
    }
    *gfx = DrawWeather(g, sClouds, false);
    if (hasSun) {
        RoomMesh_DrawSun(gPlayState, false);
    }
    return true;
}

// Sizes are pixels of the 240 lines of the 3DS screen. The place goes from the sun (0) through the middle (0.5)
extern "C" void RoomMesh_DrawSunFlare(PlayState* play, s32 isCovered) {
    static const char* sParts[2][6] = {
        { "mm3d/effects/flare0", "mm3d/effects/flare1", "mm3d/effects/flare2", "mm3d/effects/flare3",
          "mm3d/effects/flare4", "mm3d/effects/flare5" },
        { "mm3d/effects/flare0_dull", "mm3d/effects/flare1_dull", "mm3d/effects/flare2_dull",
          "mm3d/effects/flare3_dull", "mm3d/effects/flare4_dull", "mm3d/effects/flare5_dull" },
    };
    static const struct {
        u8 part;
        f32 size, sizeAtEdge, place;
    } sFlares[] = {
        { 0, 60, 70, 0.1122f },  { 1, 22, 32, 0.1454f }, { 2, 10, 20, 0.1888f }, { 3, 11, 21, 0.2092f },
        { 4, 15, 25, 0.2781f },  { 1, 10, 20, 0.3852f }, { 2, 16, 26, 0.5051f }, { 0, 40, 50, 0.5459f },
        { 3, 24, 44, 0.5867f },  { 4, 32, 42, 0.6709f }, { 1, 12, 22, 0.7194f }, { 0, 70, 80, 0.7653f },
        { 5, 112, 122, 0.8546f },
    };
    static const u8 sGlare[][3] = { { 255, 255, 160 }, { 255, 255, 255 }, { 255, 180, 160 }, { 255, 180, 160 } };
    EnvironmentContext* env = &play->envCtx;
    const Vec3f eye = play->view.eye;
    const f32(*axes)[4] = play->billboardMtxF.mf;
    const auto along = [&](int i) {
        return axes[i][0] * env->sunPos.x + axes[i][1] * env->sunPos.y + axes[i][2] * env->sunPos.z;
    };
    const f32 depth = -along(2);
    const f32 slope = tanf(DEG_TO_RAD(play->view.fovy * 0.5f)) / 120.0f;
    const f32 x = along(0) / (depth * slope), y = along(1) / (depth * slope);
    const bool isHidden =
        isCovered || depth <= 0.0f || fabsf(x) > 120.0f * OTRGetAspectRatio() || fabsf(y) > 120.0f;
    const f32 edge = std::min(std::max(fabsf(x) / 200.0f, fabsf(y) / 120.0f), 1.0f);

    Math_SmoothStepToF(&env->lensFlareAlphaScale, isHidden ? 0.0f : 1.0f, 0.5f, 0.075f, 0.001f);
    Math_SmoothStepToF(&env->glareAlpha, isHidden ? 0.0f : 1.0f - sinf(edge * M_PIf / 2), 0.5f, 0.0375f, 0.0005f);

    OPEN_DISPS(play->state.gfxCtx);
    if (env->lensFlareAlphaScale > 0.0f && depth > 0.0f) {
        // Just behind the near plane, so that nothing covers them
        const f32 distance = play->view.zNear * 1.05f, unit = slope * distance;
        const f32 grow = std::min((SQ(x) + SQ(y)) * 1.8382e-5f, 1.0f);

        POLY_XLU_DISP = Gfx_SetupDL65_NoCD(POLY_XLU_DISP);
        gSPClearGeometryMode(POLY_XLU_DISP++, G_FOG);
        gDPSetPrimColor(POLY_XLU_DISP++, 0, 0, 255, 255, 255, (u8)(env->lensFlareAlphaScale * 255.0f));
        for (const auto& flare : sFlares) {
            const f32 at = (1.0f - 2.0f * flare.place) * unit;
            const f32 scale = std::lerp(flare.size, flare.sizeAtEdge, grow) * unit * 0.01f;

            Matrix_Translate(eye.x, eye.y, eye.z, MTXMODE_NEW);
            Matrix_Mult(&play->billboardMtxF, MTXMODE_APPLY);
            Matrix_Translate(x * at, y * at, -distance, MTXMODE_APPLY);
            if (flare.part == 5) {
                Matrix_RotateZF(atan2f(-y, -x), MTXMODE_APPLY);
            }
            Matrix_Scale(scale, scale, 1.0f, MTXMODE_APPLY);
            MATRIX_FINALIZE_AND_LOAD(POLY_XLU_DISP++, play->state.gfxCtx);
            gSPModel(POLY_XLU_DISP++, sParts[sSkyWeather[1] != 0][flare.part], G_MODEL_FADE_AT(0));
        }
    }
    if (env->glareAlpha > 0.0f) {
        const u8 *from = sGlare[sSkySet[0] % 4], *to = sGlare[sSkySet[1] % 4];

        POLY_XLU_DISP = Gfx_SetupDL57(POLY_XLU_DISP);
        gDPSetPrimColor(POLY_XLU_DISP++, 0, 0, (u8)std::lerp(from[0], to[0], sSkyMix),
                        (u8)std::lerp(from[1], to[1], sSkyMix), (u8)std::lerp(from[2], to[2], sSkyMix),
                        (u8)(env->glareAlpha * 128.0f));
        gSPDisplayList(POLY_XLU_DISP++, (Gfx*)D_0E000000_TO_SEGMENTED(clearFillRect));
    }
    CLOSE_DISPS(play->state.gfxCtx);
}
