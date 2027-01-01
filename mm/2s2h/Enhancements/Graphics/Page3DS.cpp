#include "Page3DS.h"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <memory>
#include <unordered_map>

#include <libultraship/bridge/resourcebridge.h>
#include <ship/Context.h>
#include <ship/resource/ResourceManager.h>
#include <ship/resource/archive/ArchiveManager.h>
#include <ship/resource/type/Blob.h>
#include "NotebookGroups.h"

extern "C" {
#include "functions.h"
#include "macros.h"
#include "variables.h"
#include "sys_cfb.h"
float OTRGetAspectRatio();
uint32_t OTRGetCurrentHeight();
}

static struct {
    const char* path;
    s32 w, h;
} sSheets[] = {
    { "__OTR__mm3d/ui/icons", 512, 512 },    { "__OTR__mm3d/ui/numbers", 128, 128 },
    { "__OTR__mm3d/ui/bg_low", 512, 256 },   { "__OTR__mm3d/ui/buttons", 128, 64 },
    { "__OTR__mm3d/ui/menu", 512, 128 },     { "__OTR__mm3d/ui/day", 128, 32 },
    { "__OTR__mm3d/ui/parts", 256, 128 },    { "__OTR__mm3d/ui/bg_up", 16, 256 },
    { "__OTR__mm3d/ui/quests", 512, 128 },   { "__OTR__mm3d/ui/schedule", 512, 256 },
    { "__OTR__mm3d/ui/masks", 256, 256 },    { "__OTR__mm3d/ui/gear", 512, 256 },
    { "__OTR__mm3d/ui/items", 256, 256 },    { "__OTR__mm3d/ui/world", 512, 256 },
    { "__OTR__mm3d/ui/dungeon", 256, 256 }, { "__OTR__mm3d/ui/popup", 256, 256 },
    { "__OTR__mm3d/ui/hud", 512, 256 },      { "__OTR__mm3d/ui/touch", 256, 128 },
    { "__OTR__mm3d/ui/hints", 512, 128 },    { "__OTR__mm3d/ui/got", 64, 32 },
    { "__OTR__mm3d/ui/plate", 256, 256 },    { "__OTR__mm3d/ui/ascii", 128, 128 },
    { "__OTR__mm3d/ui/files", 512, 256 },    { "__OTR__mm3d/ui/startup", 256, 128 },
    { "__OTR__mm3d/ui/options", 256, 256 },  { "__OTR__mm3d/ui/volume", 256, 32 },
    { "__OTR__mm3d/ui/saving", 128, 64 },    { "__OTR__mm3d/ui/movie", 400, 240 },
    { "__OTR__mm3d/ui/letters", 320, 320 },  { "__OTR__mm3d/ui/boss_names", 512, 448 },
    { "__OTR__mm3d/ui/dawns", 256, 352 },
    { "__OTR__mm3d/ui/radar", 128, 64 },     { "__OTR__mm3d/ui/wipes", 512, 512 },
    { nullptr, 0, 0 },
};

f32 gPageHeight;

static std::shared_ptr<Ship::Blob> sBlob;
static bool sIsOn = false;

void SwitchPages(bool isOn) {
    sIsOn = isOn;
}

bool LoadPages() {
    static bool sTried = false;
    if (!sTried) {
        sTried = true;
        auto resources = Ship::Context::GetRawInstance()->GetResourceManager();
        // The newest file of the pages. A mod from an older converter shows the N64 pages
        if (resources->GetArchiveManager()->HasFile("mm3d/ui/wipes")) {
            sBlob = std::static_pointer_cast<Ship::Blob>(resources->LoadResource("mm3d/ui/notebook"));
        }
    }
    return sIsOn && sBlob != nullptr;
}

const u8* GetPart(s32 part) {
    const u8* base = sBlob->Data.data();
    return base + ((const u32*)base)[part];
}

void SetMinimapSheet(s32 scene, s32 w, s32 h) {
    // The renderer reads the path later, so it must stay
    static std::unordered_map<s32, std::string> sPaths;
    std::string& path = sPaths[scene];
    if (path.empty()) {
        char name[32];
        snprintf(name, sizeof(name), "__OTR__mm3d/ui/minimap_%02x", scene);
        path = name;
    }
    sSheets[MINIMAP] = { path.c_str(), w, h };
}

static Gfx* sGfx;
static f32 sScaleX, sScaleY, sLeft;
static s32 sSheet, sAlpha;
static f32 sEdge;
static Color sColor;

f32 BeginPage(Gfx* gfx, s32 alpha) {
    sGfx = Gfx_SetupDL39(gfx);
    gDPSetCombineMode(sGfx++, G_CC_MODULATEIA_PRIM, G_CC_MODULATEIA_PRIM);
    gDPSetRenderMode(sGfx++, G_RM_XLU_SURF, G_RM_XLU_SURF2);
    gDPSetTextureFilter(sGfx++, G_TF_BILERP);
    sSheet = -1;
    sColor = 0;
    sAlpha = alpha;

    // The picture of the game is 4:3, with pixels that are not always square, and continues at both sides
    f32 aspect = OTRGetAspectRatio();
    gPageHeight = std::max(PAGE_H, PAGE_W / aspect);
    sScaleY = gCfbHeight / gPageHeight;
    sScaleX = gCfbWidth / (gPageHeight * 4 / 3);
    sLeft = (gCfbWidth - PAGE_W * sScaleX) / 2;
    return (gPageHeight * aspect - PAGE_W) / 2 + 1;
}

Gfx* EndPage() {
    gDPPipeSync(sGfx++);
    return sGfx;
}

static void SetPicture(s32 sheet, Color color) {
    s32 sheetW = sSheets[sheet].w, sheetH = sSheets[sheet].h;
    if (sheet != sSheet) {
        sSheet = sheet;
        // Half a pixel of the loaded picture, which is larger in a texture pack, and half a pixel of the screen
        sEdge = 0.5f * sheetW / ResourceGetTexWidthByName(sSheets[sheet].path);
        sEdge += 0.5f * gPageHeight / OTRGetCurrentHeight();
        gDPLoadTextureBlock(sGfx++, sSheets[sheet].path, G_IM_FMT_RGBA, G_IM_SIZ_32b, sheetW, sheetH, 0,
                            G_TX_NOMIRROR | G_TX_WRAP, G_TX_NOMIRROR | G_TX_WRAP, G_TX_NOMASK, G_TX_NOMASK, G_TX_NOLOD,
                            G_TX_NOLOD);
    }
    color = (color & ~0xFF) | ((color & 0xFF) * sAlpha / 255);
    if (color != sColor) {
        sColor = color;
        gDPSetPrimColor(sGfx++, 0, 0, color >> 24, (color >> 16) & 0xFF, (color >> 8) & 0xFF, color & 0xFF);
    }
}

// The pictures of a texture pack often go a little over the edge of their cell
bool IsLarger(s32 sheet) {
    return ResourceGetTexWidthByName(sSheets[sheet].path) > sSheets[sheet].w;
}

// u, v, du and dv are pixels of the sheet. The edges take the middle of the outer pixels, so that
// the neighbors in the sheet do not shine through
void Quad(s32 sheet, f32 x, f32 y, f32 w, f32 h, f32 u, f32 v, f32 du, f32 dv, Color color) {
    SetPicture(sheet, color);
    s32 x0 = lroundf((sLeft + x * sScaleX) * 4), x1 = lroundf((sLeft + (x + w) * sScaleX) * 4);
    s32 y0 = lroundf(y * sScaleY * 4), y1 = lroundf((y + h) * sScaleY * 4);
    f32 inX = du > 0 ? sEdge : du < 0 ? -sEdge : 0, inY = dv > 0 ? sEdge : 0;
    static const s32 FINE = 16;
    s32 s0 = lroundf((u + inX) * FINE), s1 = lroundf((u + du - inX) * FINE);
    s32 t0 = lroundf((v + inY) * FINE), t1 = lroundf((v + dv - inY) * FINE);
    gDPImageRectangle(sGfx++, x0, y0, s0, t0, x1, y1, s1, t1, G_TX_RENDERTILE, sSheets[sheet].w * FINE,
                      sSheets[sheet].h * FINE);
}

f32 PageX(f32 x) {
    return PAGE_W / 2 + (x - SCREEN_WIDTH / 2) * gPageHeight / SCREEN_HEIGHT;
}

void Put(s32 sheet, f32 x, f32 y, f32 w, f32 h, f32 u, f32 v, f32 du, f32 dv, Color color) {
    f32 scale = gPageHeight / SCREEN_HEIGHT;
    Quad(sheet, PageX(x), y * scale, w * scale, h * scale, u, v, du, dv, color);
}

void PutMiddle(s32 sheet, f32 x, f32 y, f32 w, f32 h, f32 u, f32 v, f32 du, f32 dv, Color color) {
    Put(sheet, x - w / 2, y - h / 2, w, h, u, v, du, dv, color);
}

void PutTurned(s32 sheet, f32 x, f32 y, f32 w, f32 h, f32 u, f32 v, f32 du, f32 dv, f32 angle, Color color) {
    SetPicture(sheet, color);
    // Loading counts only 4096 pixels of a sheet, but this empty rectangle sets the full size
    gDPImageRectangle(sGfx++, 0, 0, 0, 0, 0, 0, 0, 0, G_TX_RENDERTILE, sSheets[sheet].w, sSheets[sheet].h);
    // Parts of a pixel, because the places of the corners are whole numbers
    static const s32 FINE = 32;
    GraphicsContext* gfxCtx = gPlayState->state.gfxCtx;
    Vtx* vtx = (Vtx*)GRAPH_ALLOC(gfxCtx, 4 * sizeof(Vtx));
    for (s32 i = 0; i < 4; i++) {
        f32 right = i & 1, down = i >> 1;
        f32 dx = (right - 0.5f) * w, dy = (down - 0.5f) * h;
        f32 cornerX = x + dx * cosf(angle) - dy * sinf(angle), cornerY = y + dx * sinf(angle) + dy * cosf(angle);
        s16 placeX = lroundf((cornerX - SCREEN_WIDTH / 2) * FINE);
        s16 placeY = lroundf((SCREEN_HEIGHT / 2 - cornerY) * FINE);
        s16 s = lroundf((u + right * du) * 32), t = lroundf((v + down * dv) * 32);
        vtx[i] = VTX(placeX, placeY, 0, s, t, 255, 255, 255, 255);
    }
    Matrix_Scale(1.0f / FINE, 1.0f / FINE, 1.0f, MTXMODE_NEW);
    MATRIX_FINALIZE_AND_LOAD(sGfx++, gfxCtx);
    gSPVertex(sGfx++, (uintptr_t)vtx, 4, 0);
    gSP2Triangles(sGfx++, 0, 1, 2, 0, 1, 3, 2, 0);
}

void Fill(f32 x, f32 y, f32 w, f32 h, Color color) {
    Quad(SCHEDULE, x, y, w, h, 503, 243, 0, 0, color);
}

// Hides the screen outside of a round hole. At scale 1 its picture is as high as the screen
extern "C" void Wipe3DS_Draw(Gfx** gfx, s32 picture, f32 scale, u32 color) {
    f32 side = BeginPage(*gfx), half = gPageHeight / 2 * scale;
    f32 left = PAGE_W / 2 - half, top = gPageHeight / 2 - half;
    if (half > 0) {
        Quad(WIPES, left, top, half * 2, half * 2, picture % 2 * 256, picture / 2 * 256, 256, 256, color);
    }
    if (left > -side) {
        Fill(-side, 0, side + left, gPageHeight, color);
        Fill(left + half * 2, 0, side + left, gPageHeight, color);
    }
    if (top > 0) {
        Fill(left, 0, half * 2, top, color);
        Fill(left, top + half * 2, half * 2, top, color);
    }
    *gfx = EndPage();
}

void DrawGroup(s32 group, f32 x, f32 y, Color tint, f32 shiftU, f32 shiftV) {
    const Group& pics = ((const Group*)GetPart(PART_GROUPS))[group];
    for (s32 i = 0; i < pics.count; i++) {
        const Pic& pic = ((const Pic*)GetPart(PART_PICS))[pics.first + i];
        Color color = 0;
        for (s32 c = 0; c < 4; c++) {
            color = color << 8 | pic.color[c] * ((tint >> (24 - 8 * c)) & 0xFF) / 255;
        }
        s32 w = sSheets[pic.sheet].w, h = sSheets[pic.sheet].h;
        Quad(pic.sheet, x + pic.x, y + pic.y, pic.w, pic.h, pic.u * w + shiftU, pic.v * h + shiftV, pic.du * w,
             pic.dv * h, color);
    }
}

void DrawIcon(s32 icon, f32 x, f32 y, Color color, f32 size) {
    Quad(ICONS, x, y, size, size, icon % 12 * 42, icon / 12 * 42, 42, 42, color);
}

enum { CODE_NORMAL = 0xF0, CODE_NUMBER = 0xF4, CODE_LINE, CODE_LOTTERY, CODE_BOMBERS = 0xF9 };
enum { FIRST_PICTURE = 0xD0, FIRST_DIGIT = 0xE0 };
// By code: normal, red, blue, pink, then green, yellow, light blue and orange
static const Color sTextColors[] = { 0, 0xFF3F00FF, 0x005EFFFF, 0xDF00FFFF, 0,          0,          0,
                                     0, 0,          0,          0x3FBF3FFF, 0xFFBE00FF, 0x00BFFFFF, 0xFF7F00FF };

// The places of the button signs from FIRST_PICTURE on, 10 in a row: L, the circle pad without and with an arrow, A, B, X,
// Y, R, I, II and the Pictograph Box. The last one is the flag of the notebook
static const u8 sSigns[] = { 5, 17, 18, 19, 20, 21, 1, 2, 3, 4, 6, 24, 27, 31, 0, 50 };

// The line starts at x, or has its middle there. y is the middle of the first line
static void DrawCodes(const std::string& all, f32 x, f32 y, Color normal, bool centered) {
    const u8* widths = GetPart(PART_WIDTHS);
    Color color = normal;
    f32 at = x;
    for (size_t i = 0; i < all.size(); i++) {
        if (centered && (i == 0 || (u8)all[i - 1] == CODE_LINE)) {
            f32 width = 0;
            for (size_t k = i; k < all.size() && (u8)all[k] != CODE_LINE; k++) {
                width += widths[(u8)all[k]];
            }
            at = x - width / 2;
        }
        u8 c = all[i];
        if (c == CODE_LINE) {
            y += 17;
            at = x;
        } else if (c >= CODE_NORMAL) {
            color = c == CODE_NORMAL ? normal : sTextColors[c - CODE_NORMAL];
        } else {
            if (c >= FIRST_PICTURE && c < FIRST_DIGIT) {
                s32 sign = sSigns[c - FIRST_PICTURE];
                Quad(PARTS, at, y - 8, 16, 16, 96 + sign % 10 * 16, sign / 10 * 16, 16, 16);
            } else {
                Quad(LETTERS, at - 0.5f, y - 9.5f, 19, 19, c % 16 * 20, c / 16 * 20, 20, 20, color);
            }
            at += widths[c];
        }
    }
}

static std::string GetCodes(const std::string& words) {
    std::string codes;
    for (u8 c : words) {
        codes += (char)GetPart(PART_MENU)[(c >= ' ' && c < 0x80 ? c : '?') - ' '];
    }
    return codes;
}

void DrawWords(const std::string& words, f32 x, f32 y, Color color, bool centered) {
    DrawCodes(GetCodes(words), x, y, color, centered);
}

f32 GetWidth(const std::string& words) {
    f32 width = 0;
    for (u8 c : GetCodes(words)) {
        width += GetPart(PART_WIDTHS)[c];
    }
    return width;
}

void DrawString(u16 text, f32 x, f32 y, Color normal, bool centered, const std::string& number) {
    std::string all;
    size_t next = 0;
    for (const u8* c = GetPart(PART_TEXT) + text; *c != 0; c++) {
        if (*c == CODE_NUMBER) {
            // The numbers follow the letters in the last cells of the sheet
            for (; next < number.size() && number[next] != ' '; next++) {
                all += (char)(FIRST_DIGIT + number[next] - '0');
            }
            next++;
        } else if (*c >= CODE_LOTTERY && *c <= CODE_BOMBERS) {
            const SaveInfo& save = gSaveContext.save.saveInfo;
            bool isLottery = *c < CODE_BOMBERS;
            const s8* digits = isLottery ? save.lotteryCodes[*c - CODE_LOTTERY] : save.bomberCode;
            for (s32 i = 0; i < (isLottery ? 3 : 5); i++) {
                all += (char)(FIRST_DIGIT + digits[i]);
            }
        } else {
            all += (char)*c;
        }
    }
    DrawCodes(all, x, y, normal, centered);
}

s32 CountLines(u16 text) {
    const char* first = (const char*)GetPart(PART_TEXT) + text;
    return 1 + (s32)std::count(first, first + strlen(first), (char)CODE_LINE);
}

// Nine parts of the sheet around the middle, with a glow that comes and goes
void DrawFrame(f32 x, f32 y, f32 w, f32 h, s32 frames) {
    static const f32 CORNER = 12;
    s32 glow = lroundf(127.5f + 127.5f * cosf(frames * (f32)M_PI / 10));
    f32 xs[] = { x - CORNER / 2, x + CORNER / 2, x + w - CORNER / 2 }, ws[] = { CORNER, w - CORNER, CORNER };
    f32 ys[] = { y - CORNER / 2, y + CORNER / 2, y + h - CORNER / 2 }, hs[] = { CORNER, h - CORNER, CORNER };
    for (s32 light = 0; light < 2; light++) {
        for (s32 i = 0; i < 9; i++) {
            s32 col = i % 3, row = i / 3;
            if (i == 4) {
                continue;
            }
            Quad(BUTTONS, xs[col], ys[row], ws[col], hs[row], light * 24 + (col > 0 ? 12 : 0), row > 0 ? 12 : 0,
                 col == 1 ? 0 : 12, row == 1 ? 0 : 12, 0xFFFFFF00 | (light ? glow : 255 - glow));
        }
    }
}

// True on the first frame of a push of the stick, and again while it stays there
s32 StickStep(s8 value, u16 buttons, u16 lessButton, u16 moreButton, s32* timer) {
    s32 step = value < -30 || (buttons & lessButton) ? -1 : value > 30 || (buttons & moreButton) ? 1 : 0;
    if (step == 0) {
        *timer = 0;
        return 0;
    }
    s32 held = (*timer)++;
    return held == 0 || (held >= 10 && held % 3 == 0) ? step : 0;
}

void DrawTitleBar(f32 u, f32 v, f32 margin, s32 sheet, f32 y) {
    Quad(MENU, -margin, y, PAGE_W + 2 * margin, 32, 0, 0, 400, 32);
    Quad(MENU, -margin, y + 32, PAGE_W + 2 * margin, 8, 404, 24, 0, 8);
    Quad(sheet, 6, y + 4, 144, 24, u, v, 144, 24);
}

void DrawTitle(f32 u, f32 v, f32 margin, s32 sheet) {
    DrawTitleBar(u, v, margin, sheet);
    f32 x = PAGE_W - 400;
    DrawGroup(NB_CLOCK, x, 0);
    Quad(MENU, x + 400, 0, margin, 28, 445, 24, 0, 28);
    u16 time = CURRENT_TIME;
    s32 minutes = (s32)TIME_TO_MINUTES_F(time), hour = minutes / 60, shown = hour % 12 == 0 ? 12 : hour % 12;
    Quad(DAY, x + 274, 2, 42, 24, 42 * (std::clamp(CURRENT_DAY, 1, 3) - 1), 0, 42, 24);
    Quad(MENU, x + 321, 2, 24, 24, hour >= 6 && hour < 18 ? 400 : 424, 0, 24, 24);
    if (shown >= 10) {
        Quad(NUMBERS, x + 344, 2, 12, 24, 12, 48, 12, 24);
    }
    Quad(NUMBERS, x + 355, 2, 12, 24, 12 * (shown % 10), 48, 12, 24);
    Quad(NUMBERS, x + 368, 5, 8, 20, 120, 52, 8, 20);
    Quad(NUMBERS, x + 375, 2, 12, 24, 12 * (minutes % 60 / 10), 48, 12, 24);
    Quad(NUMBERS, x + 386, 2, 12, 24, 12 * (minutes % 10), 48, 12, 24);
}
