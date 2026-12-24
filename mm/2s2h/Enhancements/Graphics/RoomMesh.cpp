#include <string>
#include <unordered_map>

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
}

// A scene with this file also replaces the floors, and those only change when the scene loads
static bool sOwnFloor = false;
static bool sStartedWithMod = false;

// The light settings of the 3DS scene, and the light that the game makes from them for this frame
static std::shared_ptr<Ship::Blob> sLightSettings;
static bool sLightReady = false;
static LightContext sLight;
static LightInfo sSun[2];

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
    EnvironmentContext env = play->envCtx;
    auto* own = play->envCtx.lightSettingsList;
    play->envCtx.lightSettingsList = (EnvLightSettings*)sLightSettings->Data.data();
    env.numLightSettings = sLightSettings->Data.size() / sizeof(EnvLightSettings);
    sLight = play->lightCtx;
    Environment_UpdateLights(play, &env, &sLight);
    play->envCtx.lightSettingsList = own;
    sSun[0] = env.dirLight1;
    sSun[1] = env.dirLight2;
    sLightReady = true;
}

static void BindLights(PlayState* play, LightContext* light) {
    Lights* lights = LightContext_NewLights(light, play->state.gfxCtx);
    lights->enablePosLights = play->roomCtx.curRoom.enablePosLights;
    Lights_BindAll(lights, play->lightCtx.listHead, NULL, play);
    Lights_Draw(lights, play->state.gfxCtx);
}

static void SwapSun(PlayState* play) {
    std::swap(play->envCtx.dirLight1, sSun[0]);
    std::swap(play->envCtx.dirLight2, sSun[1]);
}

extern "C" s32 RoomMesh_HasOwnFloor(void) {
    return sOwnFloor && sStartedWithMod;
}

// Draws the 3DS model of a room. Returns false for a room without one
extern "C" s32 RoomMesh_Draw(PlayState* play, Room* room, u32 flags) {
    static std::unordered_map<std::string, std::string> sLists;
    if (!(sOwnFloor ? sStartedWithMod : ResourceMgr_IsAltAssetsEnabled()) || room->num < 0) {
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
    auto list = [&](const char* kind) {
        auto [it, isNew] = sLists.try_emplace(path + kind);
        if (isNew) {
            it->second = "__OTR__" + path + kind;
        }
        return (Gfx*)it->second.c_str();
    };
    static Vec3f sZero = { 0.0f, 0.0f, 0.0f };

    if (sLightReady) {
        SwapSun(play);
        BindLights(play, &sLight);
        SwapSun(play);
    }
    OPEN_DISPS(play->state.gfxCtx);
    if ((flags & ROOM_DRAW_OPA) && hasOpa) {
        func_800BCBF4(&sZero, play);
        func_8012C268(&play->state);
        gSPMatrix(POLY_OPA_DISP++, &gIdentityMtx, G_MTX_NOPUSH | G_MTX_LOAD | G_MTX_MODELVIEW);
        gSPUvScrollTime(POLY_OPA_DISP++, play->gameplayFrames * 3);
        gSPDisplayList(POLY_OPA_DISP++, list("_opa"));
    }
    if ((flags & ROOM_DRAW_XLU) && hasXlu) {
        func_800BCC68(&sZero, play);
        Gfx_SetupDL25_Xlu(play->state.gfxCtx);
        gSPMatrix(POLY_XLU_DISP++, &gIdentityMtx, G_MTX_NOPUSH | G_MTX_LOAD | G_MTX_MODELVIEW);
        gSPUvScrollTime(POLY_XLU_DISP++, play->gameplayFrames * 3);
        gSPDisplayList(POLY_XLU_DISP++, list("_xlu"));
    }
    CLOSE_DISPS(play->state.gfxCtx);
    if (sLightReady) {
        BindLights(play, &play->lightCtx);
    }
    return true;
}
