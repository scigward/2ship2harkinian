// The title of the 3DS game: its logo, the PRESS START picture and the trails of the first scene

#include <algorithm>
#include <cmath>

#include "Page3DS.h"
#include "2s2h/Enhancements/FrameInterpolation/FrameInterpolation.h"

extern "C" {
#include "functions.h"
#include "macros.h"
#include "variables.h"
bool ResourceMgr_IsAltAssetsEnabled();
}

static const s32 LOGO_FRAMES = 140;      // the logo needs 7 seconds to appear
static const f32 PROMPT_FRAMES = 21;     // PRESS START comes or goes in this time
static const f32 LOGO_CAMERA_Z = 30.57f; // with 45 degrees

static s32 sFrames;     // since the logo began to appear
static s32 sFadeIn;     // since a button called the logo, -1 when it came by itself
static s32 sFadeOut;    // since the scene ended
static s32 sPressed;    // since START opened the file menu
static bool sIsWaiting; // the logo has to be drawn in this frame
static bool sHasPrompt;
static s32 sAlpha;

extern "C" bool Title3DS_IsOn() {
    SwitchPages(ResourceMgr_IsAltAssetsEnabled());
    return LoadPages();
}

extern "C" bool Title3DS_IsComplete() {
    return LoadPages() && sFrames >= LOGO_FRAMES;
}

extern "C" void Title3DS_Reset() {
    sFrames = sFadeIn = sFadeOut = sPressed = 0;
}

static void DrawLogo(GraphicsContext* gfxCtx, s32 alpha) {
    Mtx* view = (Mtx*)GRAPH_ALLOC(gfxCtx, 2 * sizeof(Mtx));
    u16 norm;
    // So near that nothing in the scene can cover it
    guPerspective(&view[0], &norm, 45, 4.0f / 3, 25, 1000, 1);
    guLookAt(&view[1], 0, 0, LOGO_CAMERA_Z, 0, 0, 0, 0, 1, 0);

    OPEN_DISPS(gfxCtx);
    OVERLAY_DISP = Gfx_SetupDL(OVERLAY_DISP, SETUPDL_25);
    gSPClearGeometryMode(OVERLAY_DISP++, G_FOG);
    gDPSetPrimColor(OVERLAY_DISP++, 0, 0, 255, 255, 255, alpha);
    gSPMatrix(OVERLAY_DISP++, &view[0], G_MTX_NOPUSH | G_MTX_LOAD | G_MTX_PROJECTION);
    gSPMatrix(OVERLAY_DISP++, &view[1], G_MTX_NOPUSH | G_MTX_MUL | G_MTX_PROJECTION);
    gSPMatrix(OVERLAY_DISP++, &gIdentityMtx, G_MTX_NOPUSH | G_MTX_LOAD | G_MTX_MODELVIEW);
    gSPModel(OVERLAY_DISP++, "mm3d/ui/title_logo", G_MODEL_FADE_AT(sFrames * 3));
    CLOSE_DISPS(gfxCtx);
}

// The 3DS game has these words on its second screen. Here they stand between the logo and the copyright line
static void DrawPrompt(GraphicsContext* gfxCtx) {
    static const f32 X = 160, Y = 184, W = 208 * 0.7f, H = 32 * 0.7f;
    f32 part = fmodf((sFrames - LOGO_FRAMES) / PROMPT_FRAMES, 2);
    s32 alpha = sPressed > 0 ? std::max(255 - sPressed * 16, 0) : 255 * std::fabs(1 - part);
    OPEN_DISPS(gfxCtx);
    BeginPage(OVERLAY_DISP);
    PutMiddle(STARTUP, X, Y, W, H, 0, 0, 208, 32, 0xFFFFFF00 | alpha);
    if (sPressed > 0) {
        PutMiddle(STARTUP, X, Y, W, H, 0, 32, 208, 32, 0xFFFFFF00 | std::max(255 - sPressed * 18, 0));
    }
    OVERLAY_DISP = EndPage();
    CLOSE_DISPS(gfxCtx);
}

// isCalled: a button brought the logo, so it does not appear part by part
extern "C" void Title3DS_Draw(PlayState* play, bool isCalled, bool isEnding) {
    if (isCalled && sFrames < LOGO_FRAMES) {
        sFadeIn = 1;
        sFrames = LOGO_FRAMES;
    }
    bool isPressed = gSaveContext.gameMode == GAMEMODE_FILE_SELECT;
    s32 alpha = sFadeIn > 0 ? std::min(sFadeIn++ * 32, 255) : 255;
    if (isPressed) {
        alpha = std::max(alpha - sPressed++ * 25, 0);
    } else if (isEnding) {
        alpha = std::max(alpha - sFadeOut++ * 20, 0);
    }
    sAlpha = alpha;
    sHasPrompt = sFrames >= LOGO_FRAMES && (!isEnding || isPressed);
    sIsWaiting = true;
}

// After the trails of the scene, because the logo has none
extern "C" void Title3DS_DrawLogo(PlayState* play) {
    if (!sIsWaiting) {
        return;
    }
    sIsWaiting = false;
    if (sAlpha > 0) {
        DrawLogo(play->state.gfxCtx, sAlpha);
    }
    if (sHasPrompt) {
        DrawPrompt(play->state.gfxCtx);
    }
    sFrames++;
}

// The "Dawn of" screen between two days, and the walking figure of the loading screen in its last frames
extern "C" bool Title3DS_DrawDawn(GraphicsContext* gfxCtx, s32 framesLeft, s32 hoursAlpha) {
    static const s32 LOADING_FRAMES = 100;
    static const f32 SCALE = PAGE_H / 240, W = 256 * SCALE;
    if (!Title3DS_IsOn()) {
        return false;
    }
    s32 day = CURRENT_DAY - 1;
    bool isNewDay = day == 3;
    OPEN_DISPS(gfxCtx);
    f32 margin = BeginPage(POLY_OPA_DISP);
    f32 x = (PAGE_W - W) / 2, y = gPageHeight / 2 - 48 * SCALE;
    if (framesLeft <= LOADING_FRAMES) {
        s32 cell = 7 - framesLeft / 6 % 8;
        Quad(SAVING, PAGE_W + margin - 46 * SCALE, gPageHeight - 36 * SCALE, 32 * SCALE, 32 * SCALE, cell % 4 * 32,
             cell / 4 * 32, 32, 32, 0xF6FF91FF);
    } else {
        if (isNewDay) {
            Fill(-margin, 0, PAGE_W + 2 * margin, gPageHeight + 1, WHITE);
        }
        Quad(DAWNS, x, y, W, 64 * SCALE, 0, day * 64, 256, 64);
        if (!isNewDay) {
            Quad(DAWNS, x, y + 72 * SCALE, W, 32 * SCALE, 0, 256 + day * 32, 256, 32, 0xFFFFFF00 | hoursAlpha);
        }
    }
    POLY_OPA_DISP = EndPage();
    CLOSE_DISPS(gfxCtx);
    return true;
}
