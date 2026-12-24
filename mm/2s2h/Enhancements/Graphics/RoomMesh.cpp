#include <algorithm>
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
    if (sLightReady && IsOn()) {
        // the file has the end of the fog and the far plane in 1/8 units
        gSPFogRange(gfx++, sRoomLight.fogNear, sRoomLight.zFar * 2);
        gSPFogFar(gfx++, sActorLight.zFar * 8);
    }
    return gfx;
}

// The 3DS gives a room at most 4 lights: the directional ones (not in rooms with the _inside file), then the lamps
// nearest to a point at 0.8 times the camera target
static void BindRoomLights(PlayState* play, bool inside) {
    Lights* lights = LightContext_NewLights(&sRoomLight, play->state.gfxCtx);
    std::vector<std::pair<float, LightPoint*>> lamps;
    for (LightNode* node = play->lightCtx.listHead; node != NULL; node = node->next) {
        LightParams* params = &node->info->params;
        if (node->info->type != LIGHT_DIRECTIONAL) {
            if (params->point.radius > 0) {
                const Vec3f& at = play->view.at;
                lamps.emplace_back(hypotf(hypotf(params->point.x - at.x * 0.8f, params->point.y - at.y * 0.8f),
                                          params->point.z - at.z * 0.8f),
                                   &params->point);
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
        light->p.unk3 = 8;
        light->p.unk7 = lamp->radius >> 8;
        light->p.unkE = lamp->radius;
    }
    Lights_Draw(lights, play->state.gfxCtx);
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
        BindRoomLights(play, HasFile(path + "_inside" + std::to_string(gSaveContext.sceneLayer)));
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
