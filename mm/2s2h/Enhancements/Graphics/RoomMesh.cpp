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
    sLightReady = false;
    sLightSettings = nullptr;
    if (HasFile(light + "0")) {
        sLightSettings = std::static_pointer_cast<Ship::Blob>(
            Ship::Context::GetRawInstance()->GetResourceManager()->LoadResource(HasFile(layer) ? layer : light + "0"));
    }
}

// Runs before the game's own update, on a copy, so that both blend in step
extern "C" void RoomMesh_UpdateLights(PlayState* play) {
    if (sLightSettings == nullptr) {
        return;
    }
    auto* own = play->envCtx.lightSettingsList;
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

extern "C" Gfx* RoomMesh_SetFog(PlayState* play, Gfx* gfx) {
    gSPModel(gfx++, NULL, play->gameplayFrames * 3);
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
    if (!hasOpa && !hasXlu) {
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
    if ((flags & ROOM_DRAW_OPA) && hasOpa) {
        func_800BCBF4(&sZero, play);
        func_8012C268(&play->state);
        gSPMatrix(POLY_OPA_DISP++, &gIdentityMtx, G_MTX_NOPUSH | G_MTX_LOAD | G_MTX_MODELVIEW);
        gSPModel(POLY_OPA_DISP++, model("_opa"), time);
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
