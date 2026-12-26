#include <algorithm>
#include <cstdlib>
#include <string>
#include <unordered_map>
#include <unordered_set>
#include <vector>

#include <ship/Context.h>
#include <ship/resource/ResourceManager.h>
#include <ship/resource/archive/ArchiveManager.h>
#include <ship/resource/type/Blob.h>

extern "C" {
#include "functions.h"
#include "macros.h"
#include "variables.h"
#include "Graphics.h"
bool ResourceMgr_IsAltAssetsEnabled();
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

extern "C" void RoomMesh_SceneStart(PlayState* play) {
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

    if (sLightReady) {
        const Vec3f& at = play->view.at;
        BindLights(play, &sRoomLight, HasFile(path + "_inside" + std::to_string(gSaveContext.sceneLayer)),
                   { at.x * 0.8f, at.y * 0.8f, at.z * 0.8f }, 0.0f);
    }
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

// The file has 9 slots for each sky: start, end, first and second color set. A set number is 24 per sky plus the
// weather (fine, cloudy, dark) by 4 plus the part of the day, and the last part is the night
// ponytail: always fine weather, the other two only come up in story scenes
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
}

extern "C" s32 RoomMesh_DrawSky(Gfx** gfx) {
    if (!HasFile("mm3d/sky/hours") || !IsOn()) {
        return false;
    }
    Gfx* g = *gfx;
    gSPClearGeometryMode(g++, G_FOG);
    gDPSetPrimColor(g++, 0, 0, sSkySet[0], sSkySet[1], (u8)(sSkyMix * 255.0f), 255);
    gSPModel(g++, "mm3d/sky/dome", G_MODEL_SKY);
    if (sSkyStars > 0.0f) {
        // the stars flicker, and this must not touch the random numbers of the game
        gDPSetPrimColor(g++, 0, 0, 0, 0, 0, (u8)(sSkyStars * (179 + rand() % 77)));
        gSPModel(g++, "mm3d/sky/stars", G_MODEL_SKY);
        gDPSetPrimColor(g++, 0, 0, sSkySet[0], sSkySet[1], (u8)(sSkyMix * 255.0f), 255);
    }
    gSPModel(g++, "mm3d/sky/clouds", G_MODEL_SKY);
    *gfx = g;
    return true;
}
