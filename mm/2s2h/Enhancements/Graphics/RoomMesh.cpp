#include <string>
#include <unordered_map>

#include <ship/Context.h>
#include <ship/resource/ResourceManager.h>
#include <ship/resource/archive/ArchiveManager.h>

extern "C" {
#include "functions.h"
#include "macros.h"
#include "variables.h"
#include "Graphics.h"
bool ResourceMgr_IsAltAssetsEnabled();
}

// A scene with this file also replaces the floors, and those only change when the scene loads
static bool sOwnFloor = false;
static bool sStartedWithMod = false;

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
    return true;
}
