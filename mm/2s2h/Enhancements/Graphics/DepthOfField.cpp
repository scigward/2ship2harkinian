#include <libultraship/bridge/consolevariablebridge.h>
#include "2s2h/Enhancements/FrameInterpolation/FrameInterpolation.h"

extern "C" {
#include "functions.h"
#include "macros.h"
#include "variables.h"
}

extern "C" void DepthOfField_Draw(PlayState* play) {
    if (!CVarGetInteger("gEnhancements.Graphics.DepthOfField.Enabled", 0)) {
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

    f32* params = (f32*)GRAPH_ALLOC(play->state.gfxCtx, 4 * sizeof(f32));
    params[0] = play->view.zNear;
    params[1] = play->view.zFar;
    // the subject of the shot and the ground around it are sharp
    params[2] = Math_Vec3f_DistXYZ(&play->view.eye, &play->view.at) + 300.0f;
    params[3] = CVarGetInteger("gEnhancements.Graphics.DepthOfField.Strength", 50) * 0.0002f;

    OPEN_DISPS(play->state.gfxCtx);
    gSPDepthOfField(OVERLAY_DISP++, params);
    CLOSE_DISPS(play->state.gfxCtx);
}
