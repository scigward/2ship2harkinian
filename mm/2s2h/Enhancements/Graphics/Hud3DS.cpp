#include <algorithm>
#include <cmath>

#include <libultraship/bridge.h>
#include "Page3DS.h"
#include "2s2h/BenGui/HudEditor.h"
#include "2s2h/Rando/Rando.h"
#include "2s2h/GameInteractor/GameInteractor.h"
#include "2s2h/Enhancements/FrameInterpolation/FrameInterpolation.h"

extern "C" {
#include "functions.h"
#include "macros.h"
#include "variables.h"
#include "Graphics.h"
extern s16 sPictoState;
extern const char* doActionTbl[];
extern u16 sMinigameScoreDigits[];
#include "overlays/actors/ovl_Bg_Hakugin_Post/z_bg_hakugin_post.h"
#include "overlays/actors/ovl_Door_Shutter/z_door_shutter.h"
#include "overlays/actors/ovl_En_Door/z_en_door.h"
extern BgHakuginPostUnkStruct D_80A9E028;
f32 MapDisp_GetStoreyY(f32 checkY);
}

// The HUD keeps the places of the N64 game and takes the pictures of the 3DS game.
// All places here are pixels of the 320x240 screen of the N64 game

static bool IsOn() {
    return CVarGetInteger("gEnhancements.Graphics.3DSHud", 1) && LoadPages();
}

static f32 sScale;

static void Begin(PlayState* play, s32 alpha) {
    OPEN_DISPS(play->state.gfxCtx);
    BeginPage(OVERLAY_DISP, std::clamp(alpha, 0, 255));
    CLOSE_DISPS(play->state.gfxCtx);
    sScale = gPageHeight / SCREEN_HEIGHT;
}

static void End(PlayState* play) {
    OPEN_DISPS(play->state.gfxCtx);
    OVERLAY_DISP = EndPage();
    CLOSE_DISPS(play->state.gfxCtx);
    Gfx_SetupDL39_Overlay(play->state.gfxCtx);
}

extern "C" bool Hud3DS_DrawHearts(PlayState* play) {
    if (!IsOn()) {
        return false;
    }
    InterfaceContext* interfaceCtx = &play->interfaceCtx;
    const SavePlayerData& player = gSaveContext.save.saveInfo.playerData;
    Begin(play, interfaceCtx->healthAlpha);
    for (s32 i = 0; i < player.healthCapacity / 0x10; i++) {
        s32 health = std::clamp(player.health - i * 0x10, 0, 0x10);
        // The quarters as in the N64 game: 1 to 5 of 16 is one quarter
        s32 row = health == 0 ? 4 : health == 0x10 ? 0 : health > 10 ? 1 : health > 5 ? 2 : 3;
        // The last heart that is not empty beats
        f32 size = health > 0 && player.health <= (i + 1) * 0x10 ? 15.1f - 0.43f * interfaceCtx->lifeSizeChange : 12.6f;
        bool isDouble = i < gSaveContext.save.saveInfo.inventory.defenseHearts;
        PutMiddle(HUD, 30 + i % 10 * 10, 26 + i / 10 * 10, size, size, isDouble ? 497 : 481, row * 16 + 1, 14, 14);
    }
    End(play);
    return true;
}

extern "C" bool Hud3DS_DrawMagic(PlayState* play) {
    if (!IsOn()) {
        return false;
    }
    const SavePlayerData& player = gSaveContext.save.saveInfo.playerData;
    if (player.magicLevel == 0) {
        return true;
    }
    f32 y = player.healthCapacity > 0xA0 ? 44 : 36, width = gSaveContext.magicCapacity;
    Begin(play, play->interfaceCtx.magicAlpha);
    Put(HUD, 24, y, 2, 9, 464, 0, 2, 9);
    Put(HUD, 26, y, width, 9, 468, 0, 0, 9);
    Put(HUD, 26 + width, y, 2, 9, 466, 0, -2, 9);
    f32 used = gSaveContext.magicState == MAGIC_STATE_METER_FLASH_2 ? gSaveContext.magicToConsume : 0;
    f32 rest = std::max(player.magic - used, 0.0f);
    Color color = CHECK_WEEKEVENTREG(WEEKEVENTREG_DRANK_CHATEAU_ROMANI) ? 0x00CFFFFF : 0x00FF06FF;
    // The bar in the sheet is clear in its first and last rows
    Put(HUD, 26, y + 2, rest, 5, 476, 2, 0, 5, color);
    Put(HUD, 26 + rest, y + 2, player.magic - rest, 5, 476, 2, 0, 5, 0xFAFA00FF);
    End(play);
    return true;
}

static void PutNumber(s32 number, s32 digits, f32 x, f32 y, Color color) {
    s32 divisor = 1;
    for (s32 i = 1; i < digits; i++) {
        divisor *= 10;
    }
    for (; divisor > 0; divisor /= 10, x += 9) {
        // Like the 3DS game: no zeros in front
        if (number >= divisor || divisor == 1) {
            Put(NUMBERS, x, y, 10, 18.3f, number / divisor % 10 * 12, 30, 12, 22, color);
        }
    }
}

extern "C" bool Hud3DS_DrawCounters(PlayState* play) {
    // The randomizer draws its own wallet
    if (!IsOn() || IS_RANDO) {
        return false;
    }
    static const u8 sRupeeV[] = { 60, 42, 24, 24 };
    s32 rupees = gSaveContext.save.saveInfo.playerData.rupees;
    s32 count = -1, iconU = 456;

    switch (play->sceneId) {
        case SCENE_INISIE_N:
        case SCENE_INISIE_R:
        case SCENE_MITURIN:
        case SCENE_HAKUGIN:
        case SCENE_SEA:
            count = DUNGEON_KEY_COUNT(gSaveContext.mapIndex);
            break;

        case SCENE_KINSTA1:
        case SCENE_KINDAN2:
            count = Inventory_GetSkullTokenCount(play->sceneId);
            iconU = 432;
            break;

        default:
            break;
    }

    // The 3DS game has its rupees on the lower screen, so they never stand behind a message
    f32 up = TextBox3DS_IsLow(play) ? 72 : 0;
    Begin(play, play->interfaceCtx.magicAlpha);
    Put(HUD, 25, 206 - up, 16, 16, 456, sRupeeV[GET_CUR_UPG_VALUE(UPG_WALLET)], 18, 18);
    PutNumber(rupees, GET_CUR_UPG_VALUE(UPG_WALLET) == 0 ? 2 : 3, 42, 204.5f - up,
              rupees == CUR_CAPACITY(UPG_WALLET) ? 0x00FF00FF
              : rupees == 0                      ? 0x808080FF
                                                 : WHITE);
    if (count >= 0) {
        Put(HUD, 22, 184 - up, 20, 20, iconU, 96, 24, 24);
        PutNumber(count, count >= 10 ? 2 : 1, 42, 186 - up, WHITE);
    }
    End(play);
    return true;
}

static const struct {
    f32 x, y, size;
} sButtons[] = {
    { 181.5f, 31.5f, 32 }, { 240.5f, 31.5f, 29 }, { 262.5f, 47.5f, 29 }, { 284.5f, 31.5f, 29 }, // B and C
    { 212, 46, 32 },                                                                             // A
    { 303, 71, 16 },       { 271, 71, 16 },       { 287, 87, 16 },       { 287, 55, 16 },       // D-pad
};

static s32 GetAlpha(PlayState* play, s32 button) {
    InterfaceContext* interfaceCtx = &play->interfaceCtx;
    const DpadInterface& dpad = interfaceCtx->shipInterface.dpad;
    const s32 alphas[] = { interfaceCtx->bAlpha,      interfaceCtx->cLeftAlpha, interfaceCtx->cDownAlpha,
                           interfaceCtx->cRightAlpha, interfaceCtx->aAlpha,     dpad.dRightAlpha,
                           dpad.dLeftAlpha,           dpad.dDownAlpha,          dpad.dUpAlpha };
    return alphas[button];
}

static s32 GetItem(s32 button) {
    return button < EQUIP_SLOT_MAX ? GET_CUR_FORM_BTN_ITEM(button) : DPAD_BUTTON_ITEM_EQUIP(0, button - EQUIP_SLOT_MAX);
}

// The words of the sheet are in the order of the N64 game, but without the eight numbers
static void PutAction(const char* texture, f32 x, f32 y, f32 height) {
    s32 action = std::find(doActionTbl, doActionTbl + DO_ACTION_MAX, texture) - doActionTbl;
    if (action == DO_ACTION_NONE || action == DO_ACTION_MAX) {
        return;
    }
    if (action >= DO_ACTION_1 && action <= DO_ACTION_8) {
        PutMiddle(HUD, x, y, 14, 16 * height, 384 + (action - DO_ACTION_1) * 16, 238, 16, 18);
        return;
    }
    s32 cell = action < DO_ACTION_1 ? action : action - DO_ACTION_CURL + 27;
    // Some words of a texture pack are a little larger than their cell
    f32 more = cell >= 18 ? 1 : 0;
    PutMiddle(HUD, x, y + 0.2f * height, 54 + 1.7f * more, 15.6f * height, cell / 9 * 64 - more, 94 + cell % 9 * 18,
              64 + 2 * more, 18.5f);
}

extern "C" bool Hud3DS_DrawButtons(PlayState* play) {
    if (!IsOn()) {
        return false;
    }
    InterfaceContext* interfaceCtx = &play->interfaceCtx;

    if (CVarGetInteger("gEnhancements.Dpad.DpadEquips", 0)) {
        s32 alpha = 0;
        for (s32 i = 0; i < 4; i++) {
            alpha = std::max(alpha, GetAlpha(play, EQUIP_SLOT_MAX + i));
        }
        Begin(play, alpha);
        PutMiddle(HUD, 287, 71, 35.7f, 35.7f, 38.5f, 38.5f, 29, 29);
        End(play);
    }
    for (s32 i = EQUIP_SLOT_B; i <= EQUIP_SLOT_C_RIGHT; i++) {
        const auto& at = sButtons[i];
        Begin(play, GetAlpha(play, i));
        if (i == EQUIP_SLOT_B) {
            PutMiddle(HUD, at.x, at.y, at.size, at.size, 47, 0, 38, 38);
        } else {
            PutMiddle(TOUCH, at.x, at.y, at.size, at.size, 148, 56, 38, 38);
            if (GetItem(i) > 0xF0) {
                // The converter put the turned arrows next to each other
                PutMiddle(HUD, at.x, at.y, 14, 14, 288 + (i - EQUIP_SLOT_C_LEFT) * 12, 0, 12, 12);
            }
        }
        End(play);
    }

    // Tatl calls
    if (interfaceCtx->tatlCalling && !IS_PAUSED(&play->pauseCtx) && play->csCtx.state == CS_STATE_IDLE &&
        sPictoState == 0 && play->msgCtx.msgMode == MSGMODE_NONE &&
        gSaveContext.hudVisibility != HUD_VISIBILITY_NONE && gSaveContext.hudVisibility != HUD_VISIBILITY_NONE_ALT &&
        gSaveContext.hudVisibility != HUD_VISIBILITY_A_HEARTS_MAGIC_WITH_OVERWRITE &&
        play->state.frames / 10 % 2 == 0) {
        Begin(play, (GET_PLAYER(play)->stateFlags1 & PLAYER_STATE1_200000) ? 70 : interfaceCtx->aAlpha);
        PutMiddle(HUD, 262, 18, 22, 22, 114, 0, 26, 26);
        PutMiddle(HUD, 262, 25, 23.8f, 13.6f, 256, 0, 28, 16);
        End(play);
    }
    return true;
}

static void DrawAmmo(PlayState* play, s32 button) {
    s32 ammo, most;
    if (GetAmmo(GetItem(button), &ammo, &most)) {
        // Minigames count with their own arrows
        if (button == EQUIP_SLOT_B && gSaveContext.minigameStatus == MINIGAME_STATUS_ACTIVE) {
            ammo = play->interfaceCtx.minigameAmmo;
            most = -1;
        } else if (button == EQUIP_SLOT_B && play->bButtonAmmoPlusOne > 1) {
            ammo = play->bButtonAmmoPlusOne - 1;
            most = -1;
        }
        const auto& at = sButtons[button];
        f32 x = at.x + (button < EQUIP_SLOT_MAX ? 6 : 1), y = at.y + (button < EQUIP_SLOT_MAX ? 5 : 1);
        Color color = GetAmmoColor(ammo, most);
        Begin(play, GetAlpha(play, button));
        Put(NUMBERS, x, y, 9, 10, ammo % 10 * 11, 0, 11, 12, color);
        if (ammo >= 10) {
            Put(NUMBERS, x - 7.4f, y, 9, 10, ammo / 10 % 10 * 11, 0, 11, 12, color);
        }
        End(play);
    }
}

extern "C" bool Hud3DS_DrawIcon(PlayState* play, s32 button) {
    s32 item = GetItem(button);
    // The 3DS game has no picture of the last sword, so the N64 picture stays
    if (!IsOn() || item >= ITEM_F0 || item == ITEM_SWORD_DEITY) {
        return false;
    }
    const auto& at = sButtons[button];
    Begin(play, GetAlpha(play, button));
    f32 size = (button == EQUIP_SLOT_B ? 32 : button < EQUIP_SLOT_MAX ? 28 : 18) * sScale;
    DrawIcon(((const ItemInfo*)GetPart(PART_ITEMS))[item].icon, PageX(at.x) - size / 2, at.y * sScale - size / 2, WHITE,
             size);
    End(play);
    // The lower picture reaches over the amount of the left button
    if (button == EQUIP_SLOT_C_DOWN) {
        DrawAmmo(play, EQUIP_SLOT_C_LEFT);
    }
    return true;
}

extern "C" bool Hud3DS_DrawAmmo(PlayState* play, s32 button) {
    if (!IsOn()) {
        return false;
    }
    // Hud3DS_DrawIcon draws this one
    if (button != EQUIP_SLOT_C_LEFT || GetItem(EQUIP_SLOT_C_DOWN) >= ITEM_F0) {
        DrawAmmo(play, button);
    }
    return true;
}

extern "C" bool Hud3DS_DrawBAction(PlayState* play) {
    if (!IsOn()) {
        return false;
    }
    InterfaceContext* interfaceCtx = &play->interfaceCtx;
    const ActionLabel& label = interfaceCtx->doActionSegment[DO_ACTION_SEG_B];
    if (interfaceCtx->bButtonInterfaceDoActionActive || interfaceCtx->bButtonPlayerDoAction != DO_ACTION_NONE) {
        Begin(play, interfaceCtx->bAlpha);
        PutAction(interfaceCtx->bButtonInterfaceDoActionActive ? label.mainTex : label.subTex, sButtons[0].x,
                  sButtons[0].y + 2, 1);
        End(play);
    }
    return true;
}

extern "C" bool Hud3DS_DrawAButton(PlayState* play) {
    if (!IsOn()) {
        return false;
    }
    InterfaceContext* interfaceCtx = &play->interfaceCtx;
    Begin(play, interfaceCtx->aAlpha);
    PutMiddle(HUD, 212, 46, 32, 32, 9, 0, 38, 38);
    // The button turns, and the new word comes in the second half
    bool isOld = interfaceCtx->aButtonState <= A_BTN_STATE_CHANGE_1_UNPAUSED ||
                 interfaceCtx->aButtonState == A_BTN_STATE_CHANGE_1_PAUSED;
    const ActionLabel& label = interfaceCtx->doActionSegment[DO_ACTION_SEG_A];
    PutAction(isOld ? label.mainTex : label.subTex, 212, 48,
              std::abs(std::cos(interfaceCtx->aButtonRoll / 10000)));
    End(play);
    return true;
}

extern "C" bool Hud3DS_DrawMinigame(PlayState* play) {
    if (!IsOn()) {
        return false;
    }
    InterfaceContext* interfaceCtx = &play->interfaceCtx;
    bool hasCarrots = interfaceCtx->aButtonDoActionDelayed == DO_ACTION_FASTER &&
                      GameInteractor_Should(VB_CONSUME_EPONA_CARROT, true);
    Gfx_SetupDL39_Overlay(play->state.gfxCtx);
    if (IS_PAUSED(&play->pauseCtx)) {
        return true;
    }
    if (hasCarrots) {
        f32 y = interfaceCtx->minigameState != MINIGAME_STATE_NONE ? 208 : 64;
        Begin(play, interfaceCtx->aAlpha);
        for (s32 i = 0; i < 6; i++) {
            PutMiddle(HUD, 118 + 16 * i, y, 20, 20, 488, i < interfaceCtx->numHorseBoosts ? 136 : 160, 24, 24);
        }
        End(play);
    }
    if (gSaveContext.minigameStatus == MINIGAME_STATUS_ACTIVE) {
        f32 y = gSaveContext.save.saveInfo.playerData.healthCapacity > 0xA0 ? 75 : 67;
        const u16* digits = sMinigameScoreDigits;
        Begin(play, interfaceCtx->bAlpha);
        if (gSaveContext.save.entrance == ENTRANCE(WATERFALL_RAPIDS, 1)) {
            Put(HUD, 20, y, 24, 16, 136, 32, 24, 16);
        } else if (play->sceneId == SCENE_DOUJOU) {
            Put(HUD, 20, y, 24, 16, 168, 40, 24, 16);
        } else if (play->sceneId == SCENE_30GYOSON) {
            Put(HUD, 24, y - 4, 16, 24, 176, 56, 16, 24);
        } else {
            Put(HUD, 20, y, 24, 16, 168, 0, 24, 16);
        }
        s32 score = digits[0] * 1000 + digits[1] * 100 + digits[2] * 10 + digits[3];
        PutNumber(score, score >= 1000 ? 4 : score >= 100 ? 3 : score >= 10 ? 2 : 1, 45, y - 1, WHITE);
        End(play);
    }
    return true;
}

extern "C" bool Hud3DS_DrawTimerIcon(PlayState* play, s32 timer) {
    if (!IsOn()) {
        return false;
    }
    Begin(play, 255);
    PutMiddle(HUD, gSaveContext.timerX[timer] + 8, gSaveContext.timerY[timer] + 10, 17, 17, 168, 16, 20, 20);
    End(play);
    return true;
}

extern "C" bool Hud3DS_DrawTimerDigits(PlayState* play, s32 timer, const s16* digits, s32 count, u32 color) {
    if (!IsOn()) {
        return false;
    }
    f32 x = gSaveContext.timerX[timer] + 17;
    Begin(play, 255);
    for (s32 i = 0; i < count; i++) {
        bool isColon = digits[i] == 10;
        Put(NUMBERS, x, gSaveContext.timerY[timer], isColon ? 6.7f : 10, 18.3f, digits[i] * 12, 30, isColon ? 8 : 12,
            22, color);
        x += isColon ? 7 : 9;
    }
    End(play);
    return true;
}

extern "C" bool Hud3DS_DrawBossName(PlayState* play, TitleCardContext* titleCtx) {
    // The rows of the sheet
    static const char* sNames[] = { "Odolwa", "Goht", "Gyorg", "Twinmold", "sMask", "sIncarnation", "sWrath" };
    if (!IsOn()) {
        return false;
    }
    for (s32 i = 0; i < ARRAY_COUNT(sNames); i++) {
        if (strstr((const char*)titleCtx->texture, sNames[i]) != nullptr) {
            Color color = RGBA(titleCtx->intensity, titleCtx->intensity, titleCtx->intensity, 0xFF);
            Begin(play, titleCtx->alpha);
            PutMiddle(BOSS_NAMES, titleCtx->x, titleCtx->y, 512, 64, 0, i * 64, 512, 64, color);
            End(play);
            return true;
        }
    }
    return false;
}

// The clock is a bar of three days. The 3DS screen is wider than the N64 screen, so the bar is smaller here
static const f32 CLOCK_SCALE = 0.76f;

static void PutClock(f32 x, f32 y, f32 w, f32 h, f32 u, f32 v, Color color = WHITE, f32 du = 0) {
    Put(HUD, 160 + (x - 200) * CLOCK_SCALE, 224 + (y - 238) * CLOCK_SCALE, w * CLOCK_SCALE, h * CLOCK_SCALE, u, v,
        du != 0 ? du : w, h, color);
}

static Color Mix(Color a, Color b, f32 t) {
    Color mixed = 0;
    for (s32 shift = 0; shift < 32; shift += 8) {
        s32 from = (a >> shift) & 0xFF, to = (b >> shift) & 0xFF;
        mixed |= (Color)lroundf(from + (to - from) * t) << shift;
    }
    return mixed;
}

static void DrawFinalHours() {
    s32 left = TIME_UNTIL_MOON_CRASH;
    s32 seconds = std::max((s32)TIME_TO_SECONDS_F(left), 0);
    Color color = RGBA(255, std::min(seconds * 255 / (6 * 60 * 60), 255), 0, 255);

    // The digits come down in the first minutes, and the moon glows and opens its mouth
    static const struct {
        s32 time;
        Color color;
    } sGlow[] = { { 125, 0xF0F0F0FF }, { 146, 0xFF1C1CFF }, { 162, 0xF0F0F0FF }, { 173, 0xF0F0F0FF }, { 189, 0 } };
    s32 time = CURRENT_DAY == 3 ? CURRENT_TIME : 0x10000;
    f32 t = std::clamp((time - 20) / 160.0f, 0.0f, 1.0f);
    f32 y = 206 - 36 * (1 - t * t * (3 - 2 * t));
    u32 alpha = std::clamp((time - 26) * 7, 0, 255);
    Color moon = color, last = color;
    s32 lastTime = 108;
    for (const auto& glow : sGlow) {
        Color next = glow.color != 0 ? glow.color : color;
        if (time >= lastTime && time < glow.time) {
            moon = Mix(last, next, (f32)(time - lastTime) / (glow.time - lastTime));
        }
        last = next;
        lastTime = glow.time;
    }
    color = (color & ~0xFF) | alpha;
    PutClock(191.5f, y - 18, 18, 17, time >= 128 && time < 181 ? 87.5f : 111.5f, 28, (moon & ~0xFF) | alpha);
    const s32 parts[] = { seconds / 3600, seconds / 60 % 60, seconds % 60 };
    for (s32 i = 0; i < 3; i++) {
        PutClock(169 + 23 * i, y, 8, 16, parts[i] / 10 * 8, 72, color);
        PutClock(178 + 23 * i, y, 8, 16, parts[i] % 10 * 8, 72, color);
        if (i < 2) {
            PutClock(187 + 23 * i, y - 1, 4, 16, 80, 72, color);
        }
    }
}

extern "C" bool Hud3DS_DrawClock(PlayState* play, s32 alpha) {
    if (!IsOn()) {
        return false;
    }
    s32 day = CURRENT_DAY, time = CURRENT_TIME;
    bool isFinal = day >= 4 || (day == 3 && time >= 5 && time < CLOCK_TIME(6, 0));

    Begin(play, alpha);
    for (s32 i = 0; i < 3; i++) {
        PutClock(109 + 61 * i, 230, 60, 8, 90, 56 + 8 * i, i + 1 == std::clamp(day, 1, 3) ? WHITE : 0xFFFFFF4D);
    }
    PutClock(103, 230, 193, 8.5f, 256, 80);
    PutClock(136, 214, 129, 16, 383, 222);
    PutClock(80.5f, 222, 55.5f, 16, 335.5f, 0);
    PutClock(265, 222, 54.5f, 16, 390, 0, WHITE, -54.5f);

    // A day starts at 6:00, and the marks move along the bar
    f32 done = day - 1 + (f32)((time - CLOCK_TIME(6, 0)) & 0xFFFF) / 0x10000;
    f32 x = 61 * std::clamp(done, 0.0f, 3.0f);
    PutClock(85 + x, 230, 49, 5, 200, 72);
    if (isFinal) {
        DrawFinalHours();
    } else {
        s32 minutes = (s32)TIME_TO_MINUTES_F(time), hour = minutes / 60;
        bool isDay = hour >= 6 && hour < 18;
        Color digits = WHITE;
        PutClock(85 + x, 214, 49, 16, 200, 56);
        if (gSaveContext.save.timeSpeedOffset == -2) {
            // Slow time: the digits, the edge and the sign glow
            f32 glow = std::abs((s32)(play->state.frames % 58) - 29) / 29.0f;
            Color edge = 0xFFFFFF00 | (u32)(glow * 255);
            digits = 0x86FFFF00 | (u32)(102 + glow * 153);
            PutClock(85 + x, 214, 49, 17, 352, 60, edge);
            PutClock(134 + x, 213, 18, 16, 344, 240, edge);
            PutClock(135 + x, 213, 16, 16, 368, 240, 0xFFFFFF00 | (digits & 0xFF));
        }
        PutClock(89 + x, 214.5f, 13, 14.5f, 72, isDay ? 38.5f : 54.5f);
        bool is24Hours = CVarGetInteger("gEnhancements.Graphics.24HoursClock", 0);
        if (is24Hours && hour == 0) {
            hour = 24;
        }
        if (is24Hours && hour > 12) {
            PutClock(99 + x, 218, 8.5f, 11, 91 + 11 * (hour / 10), 80, digits);
            PutClock(105 + x, 218, 8.5f, 11, 91 + 11 * (hour % 10), 80, digits);
        } else {
            PutClock(101 + x, 218, 11, 11, 88 + 11 * (hour % 12 == 0 ? 12 : hour % 12), 80, digits);
        }
        PutClock(116 + x, 218, 8.5f, 11, 91 + 11 * (minutes % 60 / 10), 80, digits);
        PutClock(123 + x, 218, 8.5f, 11, 91 + 11 * (minutes % 10), 80, digits);
    }
    End(play);
    return true;
}

// The small map

// A picture of a floor of a room and its place in the scene, sorted by scene, room and floor
struct MapPicture {
    u8 scene, room, floor, layer;
    f32 minY, x, z, w, h;
    u16 u, v, du, dv, sheetW, sheetH;
};

// The visible layers of a floor that changes with the story, as bits. The rules come from the code of the 3DS game
static u32 GetMapLayers(PlayState* play, s32 room, s32 floor) {
    auto isSet = [play](s32 flag) { return Flags_GetSwitch(play, flag) != 0; };
    bool isSwampClean = CHECK_WEEKEVENTREG(WEEKEVENTREG_CLEARED_WOODFALL_TEMPLE);
    s32 day = CURRENT_DAY, time = CURRENT_TIME;

    switch (play->sceneId) {
        case SCENE_22DEKUCITY:
            return isSwampClean ? 2 : 1;

        case SCENE_21MITURINMAE:
            return isSwampClean ? 4 : CHECK_WEEKEVENTREG(WEEKEVENTREG_20_01) ? 3 : 1;

        case SCENE_MITURIN:
            return CHECK_WEEKEVENTREG(WEEKEVENTREG_12_01) ? 2 : 1;

        case SCENE_31MISAKI:
            return CHECK_WEEKEVENTREG(WEEKEVENTREG_53_20) ? 0xB : 7;

        case SCENE_35TAKI:
            return day == 2 ? 0x15 : day == 3 ? 0xD : 0xB;

        case SCENE_CASTLE:
            return isSet(0x25) ? 3 : 1;

        case SCENE_BOTI:
            return isSet(0xA) ? 1 : 3;

        case SCENE_INISIE_N:
            return isSet(8) ? 3 : 1;

        case SCENE_INISIE_R:
            return isSet(room == 5 ? 0x78 : 0x79) ? 2 : 1;

        case SCENE_IKANA:
            return CHECK_WEEKEVENTREG(WEEKEVENTREG_14_04) ? 3 : 1;

        case SCENE_SINKAI:
            // The way through the fog, which the N64 map never shows
            return 1;

        case SCENE_ROMANYMAE:
        case SCENE_KOEPONARACE: {
            bool isRanch = play->sceneId == SCENE_ROMANYMAE;
            bool isNight = time >= CLOCK_TIME(18, 0) || time < CLOCK_TIME(6, 0);
            if (day != 2 || !isNight) {
                return isRanch && day <= 2 ? 3 : 1;
            }
            if (!CHECK_WEEKEVENTREG(WEEKEVENTREG_DEFENDED_AGAINST_ALIENS)) {
                return isRanch ? 3 : 6;
            }
            if (time >= CLOCK_TIME(5, 30) && time < CLOCK_TIME(6, 0)) {
                return isRanch ? 7 : 6;
            }
            return isRanch ? 5 : 2;
        }

        case SCENE_HAKUGIN: {
            if (room != 4 || !isSet(0x34)) {
                return 1;
            }
            if (floor < 3) {
                return 3;
            }
            s32 parts = 0;
            for (s32 i = 0; i < D_80A9E028.count; i++) {
                auto& part = D_80A9E028.unk_0000[i];
                parts += part.collider != nullptr && !isSet(part.switchFlag);
            }
            static const u8 LAYERS[][2] = { { 3, 3 }, { 5, 3 }, { 5, 5 }, { 9, 5 }, { 9, 9 } };
            return LAYERS[std::min(parts, 4)][floor - 3];
        }

        case SCENE_SEA: {
            // The water in the green, red and yellow pipes
            bool green = isSet(0x34), green2 = green && isSet(0x35), green3 = green2 && isSet(0x36);
            bool red = isSet(0x37), red2 = red && isSet(0x38), red3 = red2 && isSet(0x39);
            if (room == 8) {
                red = !isSet(0x33);
                red2 = isSet(0x3A);
            }
            return 0x81 | red << 1 | red2 << 2 | red3 << 3 | green << 4 | green2 << 5 | green3 << 6;
        }
    }
    return 0xFF;
}

// The middle of the screen place of a world position is x * scale + left, z * scale + top
struct MapPlace {
    f32 scale, left, top;
};

static void DrawMapRoom(PlayState* play, const MapPicture* pic, s32 room, const MapPlace& place, f32 mirror,
                        f32 alpha, s32 light = 255) {
    f32 y = GET_PLAYER(play)->actor.world.pos.y;
    s32 floor = -1;
    for (const MapPicture* p = pic; p->scene == pic->scene; p++) {
        if (p->room == room && (floor < 0 || p->minY <= y)) {
            floor = p->floor;
        }
    }
    u32 layers = 0;
    for (const MapPicture* p = pic; p->scene == pic->scene; p++) {
        if (p->room == room && p->floor == floor) {
            layers |= 1 << p->layer;
        }
    }
    if (layers != 1) {
        layers &= GetMapLayers(play, room, floor);
    }
    Color color = RGBA(light, light, light, (u8)(alpha * 255));
    for (const MapPicture* p = pic; p->scene == pic->scene; p++) {
        if (p->room == room && p->floor == floor && (layers >> p->layer & 1) && p->du != 0) {
            PutMiddle(MINIMAP, p->x * place.scale * mirror + place.left, p->z * place.scale + place.top,
                      p->w * place.scale, p->h * place.scale, mirror < 0 ? p->u + p->du : p->u, p->v, p->du * mirror,
                      p->dv, color);
        }
    }
}

static void DrawMapIcons(PlayState* play, const MinimapView* view, const MapPlace& place, f32 mirror, f32 size) {
    auto getX = [&](f32 x) { return x * place.scale * mirror + place.left; };
    auto getY = [&](f32 z) { return z * place.scale + place.top; };
    auto isHere = [&](Actor* actor) {
        return actor->update != nullptr && actor->init == nullptr &&
               Object_IsLoaded(&play->objectCtx, actor->objectSlot) && (actor->room == view->room || actor->room == -1);
    };
    auto putIcon = [&](Actor* actor, f32 u) {
        PutMiddle(RADAR, getX(actor->world.pos.x), getY(actor->world.pos.z), 9 * size, 9 * size, u, 0, 16, 16);
    };
    // An arrow of the sheet points up, and the angle 0 is down on the map
    auto getAngle = [mirror](s16 yaw) { return (M_PIf - BINANG_TO_RAD(yaw)) * mirror; };
    Player* player = GET_PLAYER(play);
    f32 storey = MapDisp_GetStoreyY(player->actor.world.pos.y);

    if (view->hasRooms) {
        for (Actor* door = play->actorCtx.actorLists[ACTORCAT_DOOR].first; door != nullptr; door = door->next) {
            if (!isHere(door) || MapDisp_GetStoreyY(door->world.pos.y) != storey) {
                continue;
            }
            s32 type = door->params >> 7 & 7;
            bool isShutter = door->id == ACTOR_DOOR_SHUTTER;
            if (isShutter && type == DOORSHUTTER_TYPE_BOSS_DOOR) {
                putIcon(door, 32);
                continue;
            }
            bool hasLock =
                isShutter ? type == DOORSHUTTER_TYPE_4 : door->id == ACTOR_EN_DOOR && type == ENDOOR_TYPE_LOCKED;
            if (hasLock && !Flags_GetSwitch(play, door->params & 0x7F)) {
                putIcon(door, 48);
            }
        }
    }
    if (!view->hasIcons) {
        return;
    }
    if (view->hasStart) {
        PutTurned(RADAR, getX(view->startX), getY(view->startZ), 12 * size, 12 * size, 64, 0, 16, 16,
                  getAngle(view->startYaw));
    }
    for (s32 i = 0; i < ACTORCAT_MAX; i++) {
        for (Actor* actor = play->actorCtx.actorLists[i].first; actor != nullptr; actor = actor->next) {
            if (!isHere(actor) || i == ACTORCAT_PLAYER) {
                continue;
            }
            if (actor->id == ACTOR_EN_BOX && !Flags_GetTreasure(play, actor->params & 0x1F) &&
                MapDisp_GetStoreyY(actor->world.pos.y) == storey) {
                putIcon(actor, 16);
            } else if (actor->flags & ACTOR_FLAG_MINIMAP_ICON_ENABLED) {
                Color color = i == ACTORCAT_ENEMY || i == ACTORCAT_BOSS ? 0xFF0000FF : WHITE;
                PutMiddle(RADAR, getX(actor->world.pos.x), getY(actor->world.pos.z), 2 * size, 2 * size, 62, 62, 0, 0,
                          color);
            }
        }
    }
    if (player->actor.flags & ACTOR_FLAG_MINIMAP_ICON_ENABLED) {
        f32 x = getX(player->actor.world.pos.x), y = getY(player->actor.world.pos.z);
        f32 angle = getAngle(player->actor.focus.rot.y);
        // The light around the arrow comes and goes within two seconds
        u8 light = std::abs((s32)(play->gameplayFrames % 40) - 20) * 255 / 20;
        PutTurned(RADAR, x, y, 14 * size, 14 * size, 81, 41, 22, 22, angle);
        PutTurned(RADAR, x, y, 14 * size, 14 * size, 105, 41, 22, 22, angle, RGBA(255, 255, 255, light));
    }
}

extern "C" bool Hud3DS_DrawMinimap(PlayState* play, const MinimapView* view) {
    if (!IsOn()) {
        return false;
    }
    if (view->room < 0) {
        return true;
    }

    const MapPicture* pic = (const MapPicture*)GetPart(PART_MAPS);
    while (pic->scene != 0xFF && pic->scene != play->sceneId) {
        pic++;
    }
    // Each area of the town has the rest of the town as room 1, and Pinnacle Rock has the open sea there
    bool isTown = play->sceneId >= SCENE_TOWN && play->sceneId <= SCENE_ALLEY;
    bool hasRest = isTown || play->sceneId == SCENE_SINKAI;

    f32 left = INFINITY, top = INFINITY, right = -INFINITY, bottom = -INFINITY;
    f32 mirror = view->isMirrored ? -1 : 1;
    for (const MapPicture* p = pic; pic->scene != 0xFF && p->scene == pic->scene; p++) {
        if ((p->room == view->room || hasRest) && p->du != 0) {
            left = std::min(left, p->x * mirror - p->w / 2);
            right = std::max(right, p->x * mirror + p->w / 2);
            top = std::min(top, p->z - p->h / 2);
            bottom = std::max(bottom, p->z + p->h / 2);
        }
    }
    if (left > right) {
        return true;
    }

    // The map ends above the clock and has the scale of the N64 one, unless it is too large for that
    static const f32 MOST_W = 100, MOST_H = 110;
    s16 cornerX = 295, cornerY = 211;
    f32 size = 1;
    if (HudEditor_ShouldOverrideDraw()) {
        HudEditor_ModifyRectPosValues(&cornerX, &cornerY);
        size = HudEditor_GetActiveElementScale();
    }
    f32 scale = std::min({ 1.0f / view->scale, MOST_W / (right - left), MOST_H / (bottom - top) }) * size;
    MapPlace goal = { scale, cornerX - right * scale, cornerY - bottom * scale };

    static MapPlace sPlace, sOldPlace;
    static s32 sScene = -1, sRoom = -1;
    if (sScene != play->sceneId || sRoom != view->room) {
        sOldPlace = sScene == play->sceneId && view->prevRoom == sRoom ? sPlace : goal;
        sScene = play->sceneId;
        sRoom = view->room;
    }
    auto mix = [view](f32 a, f32 b) { return a + (b - a) * view->swap; };
    sPlace = { mix(goal.scale, sOldPlace.scale), mix(goal.left, sOldPlace.left), mix(goal.top, sOldPlace.top) };

    SetMinimapSheet(play->sceneId, pic->sheetW, pic->sheetH);
    Begin(play, play->interfaceCtx.minimapAlpha);
    if (view->hasRooms) {
        if (hasRest) {
            DrawMapRoom(play, pic, 1, sPlace, mirror, 1, isTown ? 128 : 255);
        }
        DrawMapRoom(play, pic, view->room, sPlace, mirror, 1 - view->swap);
        if (view->prevRoom >= 0) {
            DrawMapRoom(play, pic, view->prevRoom, sPlace, mirror, view->swap);
        }
    }
    DrawMapIcons(play, view, sPlace, mirror, size);
    End(play);
    return true;
}
