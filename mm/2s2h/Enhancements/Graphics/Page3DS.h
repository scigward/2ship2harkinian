#ifndef PAGE_3DS_H
#define PAGE_3DS_H

// Shared drawing of the full screen 3DS pages: the notebook and the pause menu. nbconv.py writes the data

#include <string>

extern "C" {
#include "z64.h"
}

struct Group {
    u16 first, count;
};
struct Pic {
    f32 x, y, w, h, u, v, du, dv;
    u32 sheet;
    u8 color[4];
};
struct ItemInfo {
    u16 icon, text;
};

typedef u32 Color;
#define RGBA(r, g, b, a) ((Color)((r) << 24 | (g) << 16 | (b) << 8 | (a)))
static const Color WHITE = 0xFFFFFFFF, DIM = 0xB4B4B4FF, BLACK = 0x1E1E1EFF, BLUE = 0x005EFFFF;

enum {
    ICONS,
    NUMBERS,
    BG_LOW,
    BUTTONS,
    MENU,
    DAY,
    PARTS,
    BG_UP,
    QUESTS,
    SCHEDULE,
    MASKS,
    GEAR,
    ITEMS,
    WORLD,
    DUNGEON,
    POPUP,
    HUD,
    TOUCH,
    HINTS,
    GOT,
    PLATE,
    ASCII,
    FILES,
    STARTUP,
    OPTIONS,
    VOLUME,
    SAVING,
    MOVIE,
    LETTERS,
    BOSS_NAMES,
    DAWNS,
    RADAR,
    WIPES,
    MINIMAP
};
enum {
    PART_GROUPS,
    PART_PICS,
    PART_QUESTS,
    PART_EVENTS,
    PART_PEOPLE,
    PART_RULES,
    PART_WORDS,
    PART_WIDTHS,
    PART_TEXT,
    PART_ITEMS,
    PART_HINTS,
    PART_HINT_WORDS,
    PART_FONT,
    PART_MENU,
    PART_MAPS
};

// The page is this large in 3DS pixels. A window that is wider or higher shows more at the edges
static const f32 PAGE_W = 720.0f, PAGE_H = 405.0f;
extern f32 gPageHeight;

// False without the 3DS files, and while the mods are off
bool LoadPages();
void SwitchPages(bool isOn);
const u8* GetPart(s32 part);
// Each scene has its own picture for the sheet MINIMAP
void SetMinimapSheet(s32 scene, s32 w, s32 h);

// Returns the width that the window shows at each side of the page
f32 BeginPage(Gfx* gfx, s32 alpha = 255);
Gfx* EndPage();

bool IsLarger(s32 sheet);
void Quad(s32 sheet, f32 x, f32 y, f32 w, f32 h, f32 u, f32 v, f32 du, f32 dv, Color color = WHITE);
// The same with a place on the N64 screen of 320 x 240. PutMiddle takes the middle of the picture
f32 PageX(f32 x);
void Put(s32 sheet, f32 x, f32 y, f32 w, f32 h, f32 u, f32 v, f32 du, f32 dv, Color color = WHITE);
void PutMiddle(s32 sheet, f32 x, f32 y, f32 w, f32 h, f32 u, f32 v, f32 du, f32 dv, Color color = WHITE);
// A picture around its middle, turned clockwise in radians. Only during the game
void PutTurned(s32 sheet, f32 x, f32 y, f32 w, f32 h, f32 u, f32 v, f32 du, f32 dv, f32 angle, Color color = WHITE);
void Fill(f32 x, f32 y, f32 w, f32 h, Color color);
void DrawGroup(s32 group, f32 x, f32 y, Color tint = WHITE, f32 shiftU = 0, f32 shiftV = 0);
void DrawIcon(s32 icon, f32 x, f32 y, Color color = WHITE, f32 size = 42);
// A space in number parts the values of a text with more than one
void DrawString(u16 text, f32 x, f32 y, Color normal, bool centered, const std::string& number = "");
s32 CountLines(u16 text);
// Words that are not in the 3DS files: names and settings of 2 Ship
void DrawWords(const std::string& words, f32 x, f32 y, Color color, bool centered);
f32 GetWidth(const std::string& words);
// Returns false for an item without a number
bool GetAmmo(s32 item, s32* ammo, s32* most);
Color GetAmmoColor(s32 ammo, s32 most);
// The bar at the top with the name of the page and the clock. u and v are the place of the name in the sheet
void DrawTitle(f32 u, f32 v, f32 margin, s32 sheet = MENU);
// The same without the clock
void DrawTitleBar(f32 u, f32 v, f32 margin, s32 sheet = MENU, f32 y = 0);
// The gold frame of a selection
void DrawFrame(f32 x, f32 y, f32 w, f32 h, s32 frames);
s32 StickStep(s8 value, u16 buttons, u16 lessButton, u16 moreButton, s32* timer);

#endif // PAGE_3DS_H
