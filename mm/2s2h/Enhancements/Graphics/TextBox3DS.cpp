#include <algorithm>
#include <cmath>
#include <iterator>

#include <libultraship/bridge.h>
#include "Page3DS.h"

extern "C" {
#include "functions.h"
#include "macros.h"
#include "variables.h"
#include "message_data_fmt_nes.h"
#include "Graphics.h"
}

// The message box of the 3DS game. The N64 code still decides what the text does and when.
// One pixel of the 3DS screen is one pixel of the N64 screen, with the middle at 160 and not at 200

static constexpr f32 MIDDLE = SCREEN_WIDTH / 2;
static constexpr s32 PLATE_ALPHA = 224, LINE = 17;
static constexpr s32 LEFT = 30, RIGHT = 290, PICTURE = 31, OPTION = 32;
// Bits in the number of a shift code, see textmod.py
static constexpr s32 SHIFT_CENTER = 0x40, SHIFT_RIGHT = 0x80;

static s32 sEndIcon;

extern "C" bool TextBox3DS_IsOn(PlayState* play) {
    MessageContext* msgCtx = &play->msgCtx;
    switch (msgCtx->textBoxType) {
        case TEXTBOX_TYPE_0:
        case TEXTBOX_TYPE_1:
        case TEXTBOX_TYPE_2:
        case TEXTBOX_TYPE_3:
        case TEXTBOX_TYPE_6:
        case TEXTBOX_TYPE_8:
        case TEXTBOX_TYPE_D:
            return !msgCtx->textIsCredits && !play->pauseCtx.bombersNotebookOpen &&
                   CVarGetInteger("gEnhancements.Graphics.3DSTextBox", 1) && LoadPages();
        default:
            return false;
    }
}

// The middle of the box. The N64 game has the same three places
static s32 BoxY(MessageContext* msgCtx) {
    return msgCtx->textboxYTarget < 90 ? 45 : msgCtx->textboxYTarget < 142 ? 120 : 195;
}

extern "C" bool TextBox3DS_IsLow(PlayState* play) {
    MessageContext* msgCtx = &play->msgCtx;
    return msgCtx->msgMode >= MSGMODE_TEXT_BOX_GROWING && msgCtx->msgMode <= MSGMODE_TEXT_CLOSING &&
           BoxY(msgCtx) == 195 && TextBox3DS_IsOn(play);
}

// The N64 text code sets these before it draws
static Gfx* EndBox() {
    Gfx* gfx = EndPage();
    gDPSetCombineLERP(gfx++, 0, 0, 0, PRIMITIVE, TEXEL0, 0, PRIMITIVE, 0, 0, 0, 0, PRIMITIVE, TEXEL0, 0, PRIMITIVE, 0);
    return gfx;
}

extern "C" Gfx* TextBox3DS_DrawBox(PlayState* play, Gfx* gfx) {
    MessageContext* msgCtx = &play->msgCtx;
    // The box opens and closes in a sixth of a second and grows a bit too far on the way
    static const f32 sOpening[] = { 0.0f, 0.525f, 1.05f }, sClosing[] = { 0.0f, 0.525f, 0.92f };
    f32 size = 1.0f;
    s32 alpha = PLATE_ALPHA;
    if (msgCtx->msgMode == MSGMODE_TEXT_BOX_GROWING) {
        size = sOpening[std::clamp<s32>(msgCtx->stateTimer, 0, 2)];
    } else if (msgCtx->msgMode == MSGMODE_TEXT_CLOSING) {
        size = sClosing[std::clamp<s32>(msgCtx->stateTimer, 0, 2)];
    } else {
        alpha = alpha * msgCtx->textboxColorAlphaCurrent / std::max<s32>(msgCtx->textboxColorAlphaTarget, 1);
    }
    f32 y = BoxY(msgCtx), w = 304 * size, h = 84 * size;
    s32 plate = 0;
    if (msgCtx->textBoxType == TEXTBOX_TYPE_1) {
        plate = 1;
    } else if (msgCtx->textBoxType == TEXTBOX_TYPE_2 || msgCtx->textBoxType == TEXTBOX_TYPE_8) {
        plate = 2;
        w *= 1.02f;
        h *= 1.1f;
    } else if (msgCtx->textBoxType == TEXTBOX_TYPE_3) {
        plate = 3;
    } else if (msgCtx->textBoxType != TEXTBOX_TYPE_D) {
        w *= 1.01f;
        h *= 1.02f;
    }
    BeginPage(gfx, std::clamp(alpha, 0, 255));
    PutMiddle(PLATE, MIDDLE, y, w, h, 0, plate * 64, 256, 64);
    if (plate == 3) {
        PutMiddle(PARTS, MIDDLE - 99 * size, y + 13 * size, 20 * size, 40 * size, 207, 96, 16, 32);
    }
    return EndPage();
}

static const s8* GetLetter(u8 character) {
    return (const s8*)GetPart(PART_FONT) + 2 * std::max(character - ' ', 0);
}

extern "C" s16 TextBox3DS_GetWidth(u8 character) {
    return GetLetter(character)[0];
}

// The letter pictures have their letters in the middle, for the widths of the N64 game
extern "C" s16 TextBox3DS_GetShift(u8 character) {
    return GetLetter(character)[1];
}

// Where a line of the page starts
extern "C" s16 TextBox3DS_GetTextX(MessageContext* msgCtx, s16 line) {
    s32 x = LEFT, width = 0, shift = msgCtx->textBoxType == TEXTBOX_TYPE_1 ? SHIFT_CENTER : 0, current = 0;
    for (s32 i = 0; i < msgCtx->decodedTextLen && current <= line; i++) {
        u8 c = msgCtx->decodedBuffer.schar[i];
        if (c == MESSAGE_NEWLINE || c == MESSAGE_CARRIAGE_RETURN) {
            current++;
        } else if (c == MESSAGE_SFX || c == MESSAGE_DELAY) {
            i += 2;
        } else if (c == MESSAGE_SHIFT) {
            i++;
            if (current == line) {
                shift = (u8)msgCtx->decodedBuffer.schar[i];
            }
        } else if (current == line && c >= ' ' && c < MESSAGE_BACKGROUND) {
            width += TextBox3DS_GetWidth(c);
        }
    }
    if (msgCtx->itemId != 0xFE) {
        x += PICTURE;
    }
    if (msgCtx->choiceNum >= 2 && line > msgCtx->unk120D8 - msgCtx->choiceNum) {
        return x + OPTION;
    }
    if (shift & SHIFT_CENTER) {
        return (x + RIGHT - width) / 2;
    }
    return shift & SHIFT_RIGHT ? RIGHT - width : x;
}

// All lines together have their middle in the middle of the box. The staff has its text at the top
extern "C" s16 TextBox3DS_GetTextY(MessageContext* msgCtx) {
    if (msgCtx->textBoxType == TEXTBOX_TYPE_3) {
        return BoxY(msgCtx) - 40;
    }
    return BoxY(msgCtx) + 2 - (msgCtx->unk120D8 + 1) * LINE / 2;
}

extern "C" Color_RGB8 TextBox3DS_GetColor(u8 code) {
    static const Color_RGB8 sColors[] = {
        { 255, 255, 255 }, { 255, 63, 0 },  { 63, 191, 63 },   { 0, 94, 255 },  { 255, 190, 0 },
        { 0, 191, 255 },   { 223, 0, 255 }, { 170, 170, 170 }, { 255, 127, 0 },
    };
    return sColors[code < std::size(sColors) ? code : 0];
}

extern "C" void TextBox3DS_SetEndIcon(u16 icon) {
    sEndIcon = icon;
}

// The arrow or square of a message. It breathes once in a second
static Gfx* DrawArrow(PlayState* play, Gfx* gfx, s32 icon, f32 x, f32 y, f32 jump) {
    f32 part = 1 - fabsf(1 - play->state.frames % 20 / 10.0f);
    u32 light = 255 * (1 - 0.294f * part);
    BeginPage(gfx, 255 * (1 - 0.412f * part));
    // A 4:3 window ends before the place of the 3DS game
    f32 right = MIDDLE + PAGE_W / 2 * SCREEN_HEIGHT / gPageHeight;
    PutMiddle(PARTS, std::min(x, right - 10), y - jump * part, 16, 16, icon * 16, 48, 16, 16,
              RGBA(light, light, light, 255));
    play->msgCtx.stateTimer++;
    return EndPage();
}

extern "C" Gfx* TextBox3DS_DrawEndIcon(PlayState* play, Gfx* gfx) {
    return DrawArrow(play, gfx, sEndIcon, MIDDLE + 170, BoxY(&play->msgCtx) + 33, 3);
}

extern "C" Gfx* TextBox3DS_DrawChoice(PlayState* play, Gfx* gfx, s32 count) {
    MessageContext* msgCtx = &play->msgCtx;
    s32 line = msgCtx->unk120D8 + 1 - count + msgCtx->choiceIndex;
    return DrawArrow(play, gfx, 2, MIDDLE - 132, msgCtx->unk11FFA + line * LINE + 9, 0);
}

extern "C" Gfx* TextBox3DS_DrawItem(MessageContext* msgCtx, Gfx* gfx) {
    f32 x = MIDDLE - 127, y = BoxY(msgCtx);
    s32 item = msgCtx->itemId;
    BeginPage(gfx, msgCtx->textColorAlpha);
    if (item >= ITEM_B8) {
        // The faces of the notebook follow the icons, 16 in a row
        s32 face = item - ITEM_B8;
        PutMiddle(ICONS, x, y, 32, 32, face % 16 * 32, 378 + face / 16 * 32, 32, 32);
    } else {
        // The keys and maps have their own place in the sheet
        s32 icon = item >= ITEM_KEY_BOSS ? item - 19 : ((const ItemInfo*)GetPart(PART_ITEMS))[item].icon;
        PutMiddle(ICONS, x, y, 42, 42, icon % 12 * 42, icon / 12 * 42, 42, 42);
    }
    return EndBox();
}

extern "C" bool TextBox3DS_IsInput(MessageContext* msgCtx, s16 pos) {
    s32 count = 0;
    switch (msgCtx->textboxEndType) {
        case TEXTBOX_ENDTYPE_INPUT_BANK:
        case TEXTBOX_ENDTYPE_INPUT_LOTTERY_CODE:
            count = 3;
            break;

        case TEXTBOX_ENDTYPE_INPUT_DOGGY_RACETRACK_BET:
            count = 2;
            break;

        case TEXTBOX_ENDTYPE_INPUT_BOMBER_CODE:
            count = 5;
            break;
    }
    return pos >= msgCtx->unk120C0 && pos < msgCtx->unk120C0 + count;
}

extern "C" Gfx* TextBox3DS_DrawDigit(MessageContext* msgCtx, Gfx* gfx, u8 character) {
    BeginPage(gfx, msgCtx->textColorAlpha);
    PutMiddle(PARTS, msgCtx->textPosX + 8, msgCtx->textPosY + 9, 16, 16, 96 + (character - '0') * 16, 64, 16, 16,
              RGBA((u32)msgCtx->textColorR, msgCtx->textColorG, msgCtx->textColorB, 255));
    return EndBox();
}

// A, B, L, R and the stick have a sign in the 3DS game. C and Z do not, so they look like the C buttons of the HUD
extern "C" Gfx* TextBox3DS_DrawSign(MessageContext* msgCtx, Gfx* gfx, u8 character) {
    static const u8 sSigns[] = { 1, 2, 0, 5, 6, 0, 0, 0, 0, 0, 0, 17 };
    s32 sign = sSigns[character - MESSAGE_BTN_A];
    f32 x = msgCtx->textPosX + 8, y = msgCtx->textPosY + 9;
    BeginPage(gfx, msgCtx->textColorAlpha);
    if (sign != 0) {
        PutMiddle(PARTS, x, y, 16, 16, 96 + sign % 10 * 16, sign / 10 * 16, 16, 16);
        return EndBox();
    }
    PutMiddle(TOUCH, x, y, 16, 16, 148, 56, 38, 38);
    switch (character) {
        case MESSAGE_BTN_CUP:
            PutMiddle(HUD, x, y, 8, 8, 300, 12, 12, -12);
            break;

        case MESSAGE_BTN_CDOWN:
            PutMiddle(HUD, x, y, 8, 8, 300, 0, 12, 12);
            break;

        case MESSAGE_BTN_CLEFT:
            PutMiddle(HUD, x, y, 8, 8, 288, 0, 12, 12);
            break;

        case MESSAGE_BTN_CRIGHT:
            PutMiddle(HUD, x, y, 8, 8, 312, 0, 12, 12);
            break;

        default:
            DrawWords(character == MESSAGE_BTN_C ? "C" : "Z", PageX(x), y * gPageHeight / SCREEN_HEIGHT, 0x202020FF,
                      true);
            break;
    }
    return EndBox();
}

extern "C" Gfx* TextBox3DS_DrawInput(MessageContext* msgCtx, Gfx* gfx) {
    s32 line = msgCtx->unk120BE;
    BeginPage(gfx, 255);
    PutMiddle(PARTS, TextBox3DS_GetTextX(msgCtx, line) + msgCtx->unk120C2 * 16 + 8,
              msgCtx->unk11FFA + line * LINE + 9, 16, 16, 48, 48, 16, 16);
    msgCtx->stateTimer++;
    return EndBox();
}

// The red cross after a wrong song
extern "C" Gfx* TextBox3DS_DrawCross(MessageContext* msgCtx, Gfx* gfx) {
    BeginPage(gfx, msgCtx->textColorAlpha);
    PutMiddle(PARTS, MIDDLE, BoxY(msgCtx), 96, 48, 0, 0, 96, 48);
    return EndBox();
}

// The notes stand on the lines of the staff, which are wider apart than in the N64 game
extern "C" s16 TextBox3DS_GetNoteY(s16 y) {
    return lroundf(185.5f + (y - 165) * 9.17f / 7);
}
