#include <algorithm>
#include <libultraship/bridge/consolevariablebridge.h>
#include "2s2h/Enhancements/FrameInterpolation/FrameInterpolation.h"

extern "C" {
#include "functions.h"
#include "macros.h"
#include "variables.h"
#include "Graphics.h"
}

static bool IsOn(const char* option) {
    return CVarGetInteger(option, 0) && !RoomMesh_IsModOff();
}

// the numbers are described at gSPEffect
static f32* NewParams(PlayState* play) {
    f32* params = (f32*)GRAPH_ALLOC(play->state.gfxCtx, 12 * sizeof(f32));
    std::fill_n(params, 12, 0.0f);
    params[0] = play->view.zNear;
    params[1] = play->view.zFar;
    return params;
}

extern "C" void ContactShadows_Start(PlayState* play) {
    if (!IsOn("gEnhancements.Graphics.ContactShadows.Enabled")) {
        return;
    }
    OPEN_DISPS(play->state.gfxCtx);
    gSPEffect(POLY_OPA_DISP++, G_FX_SHADOWS_START, NewParams(play));
    CLOSE_DISPS(play->state.gfxCtx);
}

// Drawn after the solid world and before the see-through parts, so water and smoke stay clean
extern "C" void ContactShadows_Draw(PlayState* play) {
    if (!IsOn("gEnhancements.Graphics.ContactShadows.Enabled")) {
        return;
    }
    f32* params = NewParams(play);
    const EnvironmentContext* env = &play->envCtx;
    // the sun and the moon are opposite lights, the one above the ground makes the shadow
    for (const LightInfo* light : { &env->dirLight1, &env->dirLight2 }) {
        const LightDirectional& dir = light->params.dir;
        const f32 length = sqrtf(SQ(dir.x) + SQ(dir.y) + SQ(dir.z));
        const f32 bright = (dir.color[0] + dir.color[1] + dir.color[2]) / 765.0f;
        if (dir.y > 0 && bright > params[8]) {
            params[4] = dir.x / length;
            params[5] = dir.y / length;
            params[6] = dir.z / length;
            params[8] = bright;
        }
    }
    const u8* ambient = play->lightCtx.ambientColor;
    params[9] = (ambient[0] + ambient[1] + ambient[2]) / 765.0f + 0.05f;
    params[10] = play->lightCtx.fogNear;
    params[11] = CVarGetInteger("gEnhancements.Graphics.ContactShadows.Strength", 50) * 0.02f;

    OPEN_DISPS(play->state.gfxCtx);
    gSPEffect(POLY_OPA_DISP++, G_FX_SHADOWS, params);
    CLOSE_DISPS(play->state.gfxCtx);
}

extern "C" void DepthOfField_Draw(PlayState* play) {
    // the clocks and wings of the songs fly in front of an empty background, which counts as far
    if (!IsOn("gEnhancements.Graphics.DepthOfField.Enabled") || play->soaringCsOrSoTCsPlaying) {
        return;
    }
    // a scripted shot can look at a point far in front of its subject
    if (play->activeCamId != CAM_ID_MAIN) {
        return;
    }
    // what the player aims at stays sharp
    switch (GET_ACTIVE_CAM(play)->mode) {
        case CAM_MODE_FIRSTPERSON:
        case CAM_MODE_DEKUSHOOT:
        case CAM_MODE_SLINGSHOT:
        case CAM_MODE_BOWARROW:
        case CAM_MODE_HOOKSHOT:
        case CAM_MODE_BOOMERANG:
            return;
        default:
            break;
    }

    f32* params = NewParams(play);
    // the subject of the shot and the ground around it are sharp
    params[2] = Math_Vec3f_DistXYZ(&play->view.eye, &play->view.at) + 300.0f;
    params[3] = CVarGetInteger("gEnhancements.Graphics.DepthOfField.Strength", 50) * 0.0002f;

    OPEN_DISPS(play->state.gfxCtx);
    gSPEffect(OVERLAY_DISP++, G_FX_DEPTH_OF_FIELD, params);
    CLOSE_DISPS(play->state.gfxCtx);
}

extern "C" void Glow_Start(PlayState* play) {
    if (!IsOn("gEnhancements.Graphics.Glow.Enabled")) {
        return;
    }
    OPEN_DISPS(play->state.gfxCtx);
    gSPEffect(POLY_OPA_DISP++, G_FX_GLOW_START, NewParams(play));
    CLOSE_DISPS(play->state.gfxCtx);
}

extern "C" void Glow_Draw(PlayState* play) {
    if (!IsOn("gEnhancements.Graphics.Glow.Enabled")) {
        return;
    }
    f32* params = NewParams(play);
    params[11] = CVarGetInteger("gEnhancements.Graphics.Glow.Strength", 50) * 0.02f;

    OPEN_DISPS(play->state.gfxCtx);
    gSPEffect(OVERLAY_DISP++, G_FX_GLOW, params);
    CLOSE_DISPS(play->state.gfxCtx);
}
