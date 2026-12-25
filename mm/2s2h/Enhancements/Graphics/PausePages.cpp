#include <algorithm>
#include <cmath>

#include <libultraship/bridge.h>
#include "Page3DS.h"

extern "C" {
#include "functions.h"
#include "macros.h"
#include "variables.h"
#include "overlays/kaleido_scope/ovl_kaleido_scope/z_kaleido_scope.h"
#include "Graphics.h"
#include "2s2h/Enhancements/Songs/Songs.h"
#include "libultraship/libultra/gu.h"
extern u8 sQuestSongPlayedOcarinaButtons[];
extern s16 sQuestSongPlayedOcarinaButtonsAlpha[];
void View_ViewportToVp(Vp* dest, Viewport* src);
extern s16 sInDungeonScene;
extern s16 gWorldMapLinkRegion;
s32 MapDisp_ConvertBossSceneToDungeonScene(s32 sceneId);
}

// The panel has the size of the lower 3DS screen without its buttons
static const f32 PANEL_X = 438;
static const f32 INFO_X = 48, INFO_Y = 232;

static const struct {
    f32 x, y, size;
} sGear[] = {
    { 78, 95, 42 },      // QUEST_REMAINS_ODOLWA
    { 78, 15, 42 },      // QUEST_REMAINS_GOHT
    { 32, 56, 42 },      // QUEST_REMAINS_GYORG
    { 124, 56, 42 },     // QUEST_REMAINS_TWINMOLD
    { 209, 8, 42 },      // QUEST_SHIELD
    { 159, 8, 42 },      // QUEST_SWORD
    { 17, 171, 22 },     // QUEST_SONG_SONATA
    { 42, 171, 22 },     // QUEST_SONG_LULLABY
    { 68, 171, 22 },     // QUEST_SONG_BOSSA_NOVA
    { 93, 171, 22 },     // QUEST_SONG_ELEGY
    { 119, 171, 22 },    // QUEST_SONG_OATH
    { 119, 171, 22 },    // QUEST_SONG_SARIA
    { 17, 143, 22 },     // QUEST_SONG_TIME
    { 42, 143, 22 },     // QUEST_SONG_HEALING
    { 68, 143, 22 },     // QUEST_SONG_EPONA
    { 93, 143, 22 },     // QUEST_SONG_SOARING
    { 119, 143, 22 },    // QUEST_SONG_STORMS
    { 119, 143, 22 },    // QUEST_SONG_SUN
    { 222, 152, 32 },    // QUEST_BOMBERS_NOTEBOOK
    { 169, 112, 32 },    // QUEST_QUIVER
    { 209, 112, 32 },    // QUEST_BOMB_BAG
    { 12, 8, 42 },       // QUEST_SKULL_TOKEN
    { 184, 57, 42 },     // QUEST_HEART_PIECE
};

static const Color sSongColors[] = {
    0x96FF64FF, 0xFF5028FF, 0x6496FFFF, 0xFFA000FF, 0xFF64FFFF, 0xFFF064FF, WHITE, WHITE, WHITE, WHITE, WHITE, WHITE,
};

static s32 sFrames;
static f32 sPanelY;

// Nine parts of the sheet around the middle, with a glow that comes and goes
static void DrawFrame(f32 x, f32 y, f32 w, f32 h) {
    static const f32 CORNER = 12;
    s32 glow = lroundf(127.5f + 127.5f * cosf(sFrames * (f32)M_PI / 10));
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

static void DrawNumber(s32 number, f32 x, f32 y, Color color) {
    if (number >= 10) {
        Quad(NUMBERS, x + 18, y + 26, 11, 12, number / 10 % 10 * 11, 0, 11, 12, color);
    }
    Quad(NUMBERS, x + 27, y + 26, 11, 12, number % 10 * 11, 0, 11, 12, color);
}

// Items and masks

bool GetAmmo(s32 item, s32* ammo, s32* most) {
    if (item >= ITEM_BOW_FIRE && item <= ITEM_BOW_LIGHT) {
        item = ITEM_BOW;
    }
    // Masks and swords have no place in the table
    if (item > ITEM_BOW_LIGHT || SLOT(item) >= ITEM_NUM_SLOTS || gAmmoItems[SLOT(item)] == ITEM_NONE) {
        return false;
    }
    *ammo = item == ITEM_PICTOGRAPH_BOX ? CHECK_QUEST_ITEM(QUEST_PICTOGRAPH) != 0 : AMMO(item);
    *most = item == ITEM_BOW           ? CUR_CAPACITY(UPG_QUIVER)
            : item == ITEM_DEKU_STICK  ? CUR_CAPACITY(UPG_DEKU_STICKS)
            : item == ITEM_DEKU_NUT    ? CUR_CAPACITY(UPG_DEKU_NUTS)
            : item == ITEM_MAGIC_BEANS ? 20
            : item == ITEM_BOMB || item == ITEM_BOMBCHU ? CUR_CAPACITY(UPG_BOMB_BAG)
                                                        : 1;
    return true;
}

Color GetAmmoColor(s32 ammo, s32 most) {
    return ammo == 0 ? 0x828282FF : ammo == most ? 0x78FF00FF : WHITE;
}

static void DrawAmmo(s32 item, f32 x, f32 y, bool isRestricted) {
    s32 ammo, most;
    if (GetAmmo(item, &ammo, &most)) {
        DrawNumber(ammo, x, y, isRestricted ? 0x646464FF : GetAmmoColor(ammo, most));
    }
}

static f32 CellX(s32 slot) {
    return PANEL_X + 3.5f + slot % 6 * 42;
}

static f32 CellY(s32 slot) {
    return sPanelY + 5 + slot % ITEM_NUM_SLOTS / 6 * 48;
}

static void DrawCells(PlayState* play, bool isMasks) {
    const ItemInfo* infos = (const ItemInfo*)GetPart(PART_ITEMS);
    s32 sheet = isMasks ? MASKS : ITEMS, first = isMasks ? ITEM_NUM_SLOTS : 0;
    Quad(sheet, PANEL_X, sPanelY, 128, 200, 0, 0, 128, 200);
    Quad(sheet, PANEL_X + 128, sPanelY, 128, 200, 128, 0, -128, 200);

    for (s32 slot = first; slot < first + ITEM_NUM_SLOTS; slot++) {
        s32 item = gSaveContext.save.saveInfo.inventory.items[slot];
        if (item == ITEM_NONE) {
            continue;
        }
        ItemId id = (ItemId)item;
        bool isRestricted =
            GameInteractor_Should(VB_ITEM_BE_RESTRICTED, !gPlayerFormItemRestrictions[GET_PLAYER_FORM][item], &id);
        f32 x = CellX(slot), y = CellY(slot);
        DrawIcon(infos[item].icon, x, y, isRestricted ? 0x5A5A5AFF : WHITE);
        if (!isMasks) {
            DrawAmmo(item, x, y, isRestricted);
        }
    }
    for (s32 button = EQUIP_SLOT_C_LEFT; button <= EQUIP_SLOT_C_RIGHT; button++) {
        s32 slot = GET_CUR_FORM_BTN_SLOT(button);
        if (GET_CUR_FORM_BTN_ITEM(button) != ITEM_NONE && slot >= first && slot < first + ITEM_NUM_SLOTS) {
            Quad(ITEMS, CellX(slot) - 1, CellY(slot) - 1, 44, 44, 212, 0, 44, 44, 0x00FFFFFF);
        }
    }
    if (CVarGetInteger("gEnhancements.Dpad.DpadEquips", 0)) {
        for (s32 button = EQUIP_SLOT_D_RIGHT; button <= EQUIP_SLOT_D_UP; button++) {
            s32 slot = DPAD_GET_CUR_FORM_BTN_SLOT(button);
            if (DPAD_GET_CUR_FORM_BTN_ITEM(button) != ITEM_NONE && slot >= first && slot < first + ITEM_NUM_SLOTS) {
                Quad(ITEMS, CellX(slot) - 1, CellY(slot) - 1, 44, 44, 212, 0, 44, 44, 0x00FFFFFF);
            }
        }
    }
}

// Gear

static void DrawGear(PlayState* play) {
    const ItemInfo* infos = (const ItemInfo*)GetPart(PART_ITEMS);
    Quad(GEAR, PANEL_X, sPanelY, 254, 200, 4, 0, 254, 200);
    auto draw = [&](s32 quest, s32 item) {
        DrawIcon(infos[item].icon, PANEL_X - 4 + sGear[quest].x, sPanelY + sGear[quest].y, WHITE, sGear[quest].size);
    };

    for (s32 i = 0; i < 4; i++) {
        if (CHECK_QUEST_ITEM(QUEST_REMAINS_ODOLWA + i)) {
            draw(QUEST_REMAINS_ODOLWA + i, ITEM_REMAINS_ODOLWA + i);
        }
    }
    if (GET_CUR_EQUIP_VALUE(EQUIP_TYPE_SHIELD) != EQUIP_VALUE_SHIELD_NONE) {
        draw(QUEST_SHIELD, ITEM_SHIELD_HERO - 1 + GET_CUR_EQUIP_VALUE(EQUIP_TYPE_SHIELD));
    }
    if (GET_CUR_EQUIP_VALUE(EQUIP_TYPE_SWORD) != EQUIP_VALUE_SWORD_NONE) {
        draw(QUEST_SWORD, ITEM_SWORD_KOKIRI - 1 + GET_CUR_EQUIP_VALUE(EQUIP_TYPE_SWORD));
    }
    if (GET_CUR_UPG_VALUE(UPG_QUIVER) != 0) {
        draw(QUEST_QUIVER, ITEM_QUIVER_30 - 1 + GET_CUR_UPG_VALUE(UPG_QUIVER));
    }
    if (GET_CUR_UPG_VALUE(UPG_BOMB_BAG) != 0) {
        draw(QUEST_BOMB_BAG, ITEM_BOMB_BAG_20 - 1 + GET_CUR_UPG_VALUE(UPG_BOMB_BAG));
    }
    if (GET_CUR_UPG_VALUE(UPG_WALLET) != 0) {
        DrawIcon(infos[ITEM_WALLET_DEFAULT + GET_CUR_UPG_VALUE(UPG_WALLET)].icon, PANEL_X + 185, sPanelY + 152, WHITE,
                 32);
    }
    if (CHECK_QUEST_ITEM(QUEST_BOMBERS_NOTEBOOK)) {
        draw(QUEST_BOMBERS_NOTEBOOK, ITEM_BOMBERS_NOTEBOOK);
    }
    if (CHECK_QUEST_ITEM(QUEST_SKULL_TOKEN) && (play->sceneId == SCENE_KINSTA1 || play->sceneId == SCENE_KINDAN2)) {
        draw(QUEST_SKULL_TOKEN, ITEM_SKULL_TOKEN);
        DrawNumber(Inventory_GetSkullTokenCount(play->sceneId), PANEL_X + 8, sPanelY + 8, WHITE);
    }
    s32 pieces = GET_SAVE_INVENTORY_QUEST_ITEMS >> QUEST_HEART_PIECE_COUNT;
    if (pieces != 0) {
        Quad(GEAR, PANEL_X + 180, sPanelY + 57, 42, 42, (std::min(pieces, 4) - 1) * 42, 208, 42, 42);
    }
    for (s32 quest = QUEST_SONG_SONATA; quest <= QUEST_SONG_SUN; quest++) {
        if (CHECK_QUEST_ITEM(quest) || (quest == QUEST_SONG_LULLABY && CHECK_QUEST_ITEM(QUEST_SONG_LULLABY_INTRO))) {
            Quad(GEAR, PANEL_X + sGear[quest].x, sPanelY + sGear[quest].y + 0.5f, 14, 21, 340, 152, 16, 24,
                 sSongColors[quest - QUEST_SONG_SONATA]);
        }
    }
}

// The notes of the song under the cursor. While Link plays, they fill up one by one
static void DrawNotes(PauseContext* pauseCtx, f32 x, f32 y) {
    auto draw = [&](s32 at, u8 button, u32 alpha, bool isGray) {
        Color color = isGray ? 0x96969600 : button == OCARINA_BTN_A ? 0x5096FF00 : 0xFFFF3200;
        Quad(GEAR, x + at * 24, y, 20, 20, 364 + button * 24, 152, 16, 16, color | alpha);
    };
    if (pauseCtx->mainState == PAUSE_MAIN_STATE_IDLE) {
        return;
    }
    if (pauseCtx->mainState != PAUSE_MAIN_STATE_SONG_PLAYBACK) {
        const OcarinaSongButtons& song = gOcarinaSongButtons[pauseCtx->ocarinaSongIndex];
        for (s32 i = 0; i < song.numButtons; i++) {
            draw(i, song.buttonIndex[i], 255, pauseCtx->mainState != PAUSE_MAIN_STATE_IDLE_CURSOR_ON_SONG);
        }
    }
    if (pauseCtx->mainState != PAUSE_MAIN_STATE_IDLE_CURSOR_ON_SONG) {
        for (s32 i = 0; i < 8 && sQuestSongPlayedOcarinaButtons[i] <= OCARINA_BTN_C_UP; i++) {
            draw(i, sQuestSongPlayedOcarinaButtons[i], sQuestSongPlayedOcarinaButtonsAlpha[i], false);
        }
    }
}

// The dark box that explains what the cursor is on
static void DrawInfo(PauseContext* pauseCtx) {
    const ItemInfo* infos = (const ItemInfo*)GetPart(PART_ITEMS);
    s32 page = pauseCtx->pageIndex, item = pauseCtx->cursorItem[page], slot = pauseCtx->cursorSlot[page];
    if (item > ITEM_SONG_LULLABY_INTRO || infos[item].text == 0) {
        return;
    }
    bool isSong = page == PAUSE_QUEST && slot >= QUEST_SONG_SONATA && slot <= QUEST_SONG_SUN;
    Quad(WORLD, INFO_X - 4, INFO_Y - 4, 20, 100, 472, 105, 20, 120);
    Quad(WORLD, INFO_X + 16, INFO_Y - 4, 272, 100, 492, 105, 0, 120);
    Quad(WORLD, INFO_X + 288, INFO_Y - 4, 20, 100, 492, 105, 20, 120);
    f32 y = INFO_Y + 46 - (CountLines(infos[item].text) + (isSong ? 1.5f : 0) - 1) * 17 / 2;
    if (isSong) {
        Quad(GEAR, INFO_X + 16, INFO_Y + 28, 24, 36, 340, 152, 16, 24, sSongColors[slot - QUEST_SONG_SONATA]);
        DrawNotes(pauseCtx, INFO_X + 54, y + 14);
    } else {
        DrawIcon(infos[item].icon, INFO_X + 6, INFO_Y + 25);
    }
    DrawString(infos[item].text, INFO_X + 53, y, WHITE, false);
}

// Map

// The map covers the page like the upper 3DS screen, 400x240, so it loses a little at the top and at the bottom
static const f32 MAP_SCALE = PAGE_W / 400;

// The names of the places in the sheet, by column and row
struct MapPoint {
    f32 x, y;
    s32 column, row;
};
static const MapPoint sRegions[] = {
    { 99.5f, 123.4f, 0, 1 },  // REGION_GREAT_BAY
    { 83.8f, 136.9f, 2, 4 },  // REGION_ZORA_HALL
    { 174.1f, 131.3f, 1, 4 }, // REGION_ROMANI_RANCH
    { 186.9f, 165.1f, 1, 6 }, // REGION_DEKU_PALACE
    { 205.6f, 153.0f, 1, 2 }, // REGION_WOODFALL
    { 203.9f, 116.7f, 1, 0 }, // REGION_CLOCK_TOWN
    { 187.8f, 72.9f, 2, 2 },  // REGION_SNOWHEAD
    { 253.5f, 106.1f, 1, 5 }, // REGION_IKANA_GRAVEYARD
    { 294.6f, 104.5f, 0, 6 }, // REGION_IKANA_CANYON
    { 243.7f, 70.7f, 2, 3 },  // REGION_GORON_VILLAGE
    { 335.5f, 99.9f, 2, 5 },  // REGION_STONE_TOWER
};
static const MapPoint sOwls[] = {
    { 99.5f, 123.4f, 0, 1 },  // OWL_WARP_GREAT_BAY_COAST
    { 83.8f, 136.9f, 2, 4 },  // OWL_WARP_ZORA_CAPE
    { 187.8f, 72.9f, 2, 2 },  // OWL_WARP_SNOWHEAD
    { 201.9f, 80.3f, 1, 3 },  // OWL_WARP_MOUNTAIN_VILLAGE
    { 203.9f, 116.7f, 1, 0 }, // OWL_WARP_CLOCK_TOWN
    { 180.3f, 125.5f, 0, 4 }, // OWL_WARP_MILK_ROAD
    { 205.6f, 153.0f, 1, 2 }, // OWL_WARP_WOODFALL
    { 191.5f, 148.6f, 1, 1 }, // OWL_WARP_SOUTHERN_SWAMP
    { 294.6f, 104.5f, 0, 6 }, // OWL_WARP_IKANA_CANYON
    { 335.5f, 99.9f, 2, 5 },  // OWL_WARP_STONE_TOWER
};

// The parts of the map that the Tingle maps show, with their names
static const struct {
    u32 clouds;
    f32 x, y, u, v, w, h;
} sParts[] = {
    { 0x0003, 205.1f, 99.3f, 0, 133, 144, 18 },  { 0x001C, 228.5f, 188.3f, 404, 63, 96, 20 },
    { 0x00E0, 205.4f, 42.5f, 404, 42, 96, 20 },  { 0x0100, 145.8f, 148.6f, 0, 38, 144, 18 },
    { 0x1E00, 55.0f, 98.8f, 404, 0, 96, 20 },    { 0x6000, 310.1f, 74.2f, 404, 21, 96, 20 },
};

// Ambient, main and second light of the four times of the day
static const f32 sMapLights[][9] = {
    { .35f, .21f, .22f, .85f, .69f, .48f, .43f, .09f, .2f },
    { .42f, .33f, .24f, 1, .96f, .94f, .1f, .11f, .27f },
    { .45f, .08f, .22f, 1, .65f, .16f, .26f, .13f, .29f },
    { .25f, .24f, .48f, .08f, .33f, .74f, .75f, .14f, .78f },
};
static const struct {
    f32 time;
    s32 light;
} sMapTimes[] = { { 0, 3 },     { 10922, 3 }, { 13653, 0 }, { 16384, 0 }, { 21845, 1 },
                  { 43690, 1 }, { 46421, 2 }, { 49152, 2 }, { 51882, 3 }, { 65536, 3 } };

static Gfx* DrawMapModel(PlayState* play, Gfx* gfx) {
    static const char* const sModels[] = { "mm3d/ui/map_1", "mm3d/ui/map_2", "mm3d/ui/map_3",
                                           "mm3d/ui/map_4", "mm3d/ui/map_5", "mm3d/ui/map_6" };
    GraphicsContext* gfxCtx = play->state.gfxCtx;
    Mtx* view = (Mtx*)GRAPH_ALLOC(gfxCtx, 2 * sizeof(Mtx));
    Vp* viewport = (Vp*)GRAPH_ALLOC(gfxCtx, sizeof(Vp));
    Lights2& lights = *(Lights2*)GRAPH_ALLOC(gfxCtx, sizeof(Lights2));
    u16 norm;

    // The 3DS camera sees 17.91 degrees on the height of its screen
    f32 height = tanf(17.91f / 2 * (f32)M_PI / 180) * gPageHeight / (240 * MAP_SCALE);
    guPerspective(&view[0], &norm, atanf(height) * 360 / (f32)M_PI, 4.0f / 3, 5000, 15000, 1);
    guLookAt(&view[1], -6.2f, 6014.1f, 7009.4f, -6.2f, 0, 0, 0, 1, 0);
    View_ViewportToVp(viewport, &play->pauseCtx.view.viewport);

    s32 next = 1;
    f32 time = CURRENT_TIME;
    while (sMapTimes[next].time <= time) {
        next++;
    }
    const auto& from = sMapTimes[next - 1];
    const auto& to = sMapTimes[next];
    u8 color[9];
    for (s32 i = 0; i < 9; i++) {
        color[i] = 255 * std::lerp(sMapLights[from.light][i], sMapLights[to.light][i],
                                   (time - from.time) / (to.time - from.time));
    }
    lights = gdSPDefLights2(color[0], color[1], color[2], color[3], color[4], color[5], 67, 96, 48, color[6],
                             color[7], color[8], -120, 30, -30);

    gfx = Gfx_SetupDL(gfx, SETUPDL_25);
    gSPClearGeometryMode(gfx++, G_FOG);
    gSPViewport(gfx++, viewport);
    gSPMatrix(gfx++, &view[0], G_MTX_NOPUSH | G_MTX_LOAD | G_MTX_PROJECTION);
    gSPMatrix(gfx++, &view[1], G_MTX_NOPUSH | G_MTX_MUL | G_MTX_PROJECTION);
    gSPMatrix(gfx++, &gIdentityMtx, G_MTX_NOPUSH | G_MTX_LOAD | G_MTX_MODELVIEW);
    gSPSetLights2(gfx++, lights);
    gSPModel(gfx++, NULL, G_MODEL_HOLD);
    gSPModel(gfx++, "mm3d/ui/map_0", sFrames * 3);
    for (size_t i = 0; i < ARRAY_COUNT(sParts); i++) {
        if (gSaveContext.save.saveInfo.worldMapCloudVisibility & sParts[i].clouds) {
            gSPModel(gfx++, sModels[i], sFrames * 3);
        }
    }
    gSPModel(gfx++, NULL, G_MODEL_RELEASE);
    return gfx;
}

static void DrawMapInfo(PauseContext* pauseCtx) {
    static const f32 SCALE = 1.5f;
    bool isOwls = IS_PAUSE_STATE_OWL_WARP(pauseCtx) || PauseOwlWarp_IsOwlWarpEnabled();
    const MapPoint* points = isOwls ? sOwls : sRegions;
    s32 count = isOwls ? ARRAY_COUNT(sOwls) : ARRAY_COUNT(sRegions);
    s32 cursor = pauseCtx->cursorSpecialPos == 0 ? pauseCtx->cursorPoint[PAUSE_WORLD_MAP] : -1;
    // x and y are the middle of the picture, in pixels of the 3DS screen
    auto draw = [&](f32 x, f32 y, f32 u, f32 v, f32 w, f32 h, f32 scale, Color color = WHITE) {
        Quad(WORLD, x * MAP_SCALE - w * scale / 2, gPageHeight / 2 + (y - 120) * MAP_SCALE - h * scale / 2, w * scale,
             h * scale, u, v, w, h, color);
    };

    for (const auto& part : sParts) {
        if (gSaveContext.save.saveInfo.worldMapCloudVisibility & part.clouds) {
            draw(part.x, part.y, part.u, part.v, part.w, part.h, SCALE);
        }
    }
    for (s32 i = 0; i < count; i++) {
        if (!pauseCtx->worldMapPoints[i]) {
            continue;
        }
        if (i == cursor) {
            draw(points[i].x, points[i].y, 406, 174, 20, 20, SCALE * (1.35f + 0.15f * cosf(sFrames * (f32)M_PI / 10)));
        }
        if (isOwls) {
            draw(points[i].x, points[i].y, 440, 176, 20, 16, SCALE);
        } else {
            draw(points[i].x, points[i].y, 360, 204, 16, 16, SCALE);
        }
    }
    if (!isOwls && gWorldMapLinkRegion < REGION_MAX) {
        draw(points[gWorldMapLinkRegion].x, points[gWorldMapLinkRegion].y, 408, 200, 16, 16, SCALE);
    }

    // The name of the place under the cursor, on the scroll of the 3DS map
    static const f32 sColumns[] = { 0, 145, 274 }, sWidths[] = { 144, 128, 128 };
    bool isPlace = cursor >= 0 && cursor < count && pauseCtx->worldMapPoints[cursor];
    s32 column = isPlace ? points[cursor].column : 0, row = isPlace ? points[cursor].row : 0;
    f32 w = sWidths[column];
    Quad(WORLD, 0, 40, 160 * SCALE, 32 * SCALE, 352, 224, 160, 32);
    Quad(WORLD, (80 - w / 2) * SCALE, 40 + 6 * SCALE, w * SCALE, 18 * SCALE, sColumns[column], row * 19, w, 18);
}

// The map of a temple is a page of the lower 3DS screen, 320x240, with the items at the left and the floors at the right

static bool IsDungeon(PauseContext* pauseCtx) {
    return sInDungeonScene && !IS_PAUSE_STATE_OWL_WARP(pauseCtx);
}

static void DrawDungeon(PlayState* play, f32 margin) {
    static const f32 SCALE = 1.5f, TOP = 40;
    static const struct {
        f32 x, y, size, u, v;
    } sItems[] = {
        { 6, 96, 32, 72, 80 },    // DUNGEON_BOSS_KEY
        { 5, 48, 42, 214, 132 },  // DUNGEON_COMPASS
        { 5, 6, 42, 214, 88 },    // DUNGEON_MAP
        { 6, 164, 32, 72, 144 },  // DUNGEON_STRAY_FAIRIES
    };
    static const Color sFairyColors[] = { 0x7AFF46FF, 0xFF6990FF, 0x9988FFFF, 0xFFFF23FF };
    PauseContext* pauseCtx = &play->pauseCtx;
    s32 dungeon = gSaveContext.dungeonSceneSharedIndex;
    bool hasCursor = pauseCtx->state == PAUSE_STATE_MAIN && pauseCtx->cursorSpecialPos == 0;
    s32 cursor = hasCursor ? pauseCtx->cursorPoint[PAUSE_MAP] : DUNGEON_NONE;
    f32 left = -margin, right = PAGE_W + margin - 320 * SCALE;
    auto draw = [&](f32 side, f32 x, f32 y, f32 w, f32 h, f32 u, f32 v, Color color = WHITE, s32 sheet = DUNGEON) {
        Quad(sheet, side + x * SCALE, TOP + y * SCALE, w * SCALE, h * SCALE, u, v, w, h, color);
    };

    draw(left, 0, 0, 56, 202, 0, 0);
    for (s32 i = DUNGEON_BOSS_KEY; i <= DUNGEON_STRAY_FAIRIES; i++) {
        const auto& item = sItems[i];
        if (i == DUNGEON_STRAY_FAIRIES || CHECK_DUNGEON_ITEM(i, dungeon)) {
            draw(left, item.x, item.y, item.size, item.size, item.u, item.v,
                 i == DUNGEON_STRAY_FAIRIES ? sFairyColors[dungeon] : WHITE);
        }
    }
    draw(left, 6, 130, 32, 32, 72, 112);
    if (cursor >= DUNGEON_BOSS_KEY && cursor <= DUNGEON_STRAY_FAIRIES) {
        const auto& item = sItems[cursor];
        DrawFrame(left + item.x * SCALE, TOP + item.y * SCALE, item.size * SCALE, item.size * SCALE);
    }
    s32 keys = DUNGEON_KEY_COUNT(dungeon);
    if (keys > 0) {
        draw(left, 31, 153, 11, 12, 113, 76 + 12 * std::min(keys, 9));
    }
    s32 fairies = gSaveContext.save.saveInfo.inventory.strayFairies[dungeon];
    if (fairies <= 10) {
        draw(left, 6, 188, 16, 12, 108, 76 + 12 * fairies);
    } else {
        draw(left, 6, 188, 16, 12, 132, 104 + 12 * (std::min(fairies, 15) - 11));
    }
    draw(left, 20, 188, 23, 12, 125, 188);

    // The floors, with the highest one in row 0
    s32 scene = Play_GetOriginalSceneId(MapDisp_ConvertBossSceneToDungeonScene(play->sceneId));
    s32 selected = pauseCtx->cursorMapDungeonItem - DUNGEON_FLOOR_INDEX_4;
    s32 bossRow = CHECK_DUNGEON_ITEM(DUNGEON_COMPASS, dungeon) ? FLOOR_INDEX_MAX - MapDisp_GetBossRoomStorey() : -1;
    draw(right, 288, 0, 16, 202, 56, 0);
    bool isAbove = false, isBelow = false;
    for (s32 row = 0; row <= FLOOR_INDEX_MAX; row++) {
        s32 storey = FLOOR_INDEX_MAX - row, floor = MapDisp_GetBottomStorey() + storey;
        // The sheet has 1F to 4F, then B1 and B2
        s32 name = floor >= 0 ? floor : 3 - floor;
        if (!MapDisp_IsValidStorey(storey) || name > 5 || row == selected ||
            !(GET_DUNGEON_FLOOR_VISITED(scene, row) || CHECK_DUNGEON_ITEM(DUNGEON_MAP, dungeon))) {
            continue;
        }
        (row < selected ? isAbove : isBelow) = true;
        draw(right, 264, 20 + 38 * row, 28, 16, 175, 16 * name);
        if (row == R_PLAYER_FLOOR_REVERSE_INDEX) {
            draw(right, 289, 19 + 38 * row, 14, 14, 296, 32, WHITE, MENU);
        }
        if (row == bossRow) {
            draw(right, 305, 19 + 38 * row, 14, 14, 312, 32, WHITE, MENU);
        }
    }
    f32 y = 9 + 38 * selected;
    s32 floor = MapDisp_GetBottomStorey() + FLOOR_INDEX_MAX - selected;
    draw(right, 263, y, 57, 38, 75, 36);
    draw(right, 275, y + 9, 38, 17, 136, 17 * std::clamp(floor >= 0 ? floor : 3 - floor, 0, 5));
    if (selected == R_PLAYER_FLOOR_REVERSE_INDEX) {
        draw(right, 268, y + 1, 14, 14, 296, 32, WHITE, MENU);
    }
    if (selected == bossRow) {
        draw(right, 305, y + 1, 14, 14, 312, 32, WHITE, MENU);
    }
    if (isAbove) {
        draw(right, 290, y - 12, 13, 12, 256, 232, WHITE, GEAR);
    }
    if (isBelow) {
        draw(right, 290, y + 35, 13, 12, 240, 232, WHITE, GEAR);
    }
    if (cursor >= DUNGEON_FLOOR_INDEX_4) {
        DrawFrame(right + 265 * SCALE, TOP + (y + 2) * SCALE, 53 * SCALE, 32 * SCALE);
    }

    Quad(DUNGEON, PAGE_W / 2 - 98, 48, 196, 40, 0, 216, 196, 40, 0xFF8080FF);
    DrawString(((const u16*)GetPart(PART_WORDS))[4 + dungeon], PAGE_W / 2, 68, WHITE, true);
}

// The names of the pages at both sides, with the red arrows of the 3DS menu
static void DrawNeighbors(PauseContext* pauseCtx, s32 page) {
    static const struct {
        f32 u, v, w;
    } sNames[] = { { 144, 104, 50 }, { 0, 104, 40 }, { 144, 56, 46 }, { 144, 80, 56 } };
    const auto& left = sNames[(page + 3) % 4];
    const auto& right = sNames[(page + 1) % 4];
    f32 y = sPanelY + 206, end = PANEL_X + 256;
    Quad(MENU, PANEL_X, y, 14, 24, 432, 80, 14, 24);
    Quad(MENU, PANEL_X + 18, y, left.w, 24, left.u, left.v, left.w, 24);
    Quad(MENU, end - 14, y, 14, 24, 432, 104, 14, 24);
    Quad(MENU, end - 18 - right.w, y, right.w, 24, right.u, right.v, right.w, 24);
    if (pauseCtx->cursorSpecialPos == PAUSE_CURSOR_PAGE_LEFT) {
        DrawFrame(PANEL_X - 4, y - 1, left.w + 26, 26);
    } else if (pauseCtx->cursorSpecialPos == PAUSE_CURSOR_PAGE_RIGHT) {
        DrawFrame(end - right.w - 22, y - 1, right.w + 26, 26);
    }
}

// The question of the 3DS game before it saves. Yes and No stand like in the N64 menu, because the stick picks them
static void DrawPrompt(PauseContext* pauseCtx, f32 margin) {
    const u16* words = (const u16*)GetPart(PART_WORDS);
    f32 x = PAGE_W / 2 - 160, y = gPageHeight / 2 - 120;
    s32 state = pauseCtx->savePromptState;
    f32 shown = std::clamp((-314 - pauseCtx->roll) / 314, 0.0f, 1.0f);
    Fill(-margin, 0, PAGE_W + 2 * margin, gPageHeight + 1, (Color)(192 * shown));
    if (shown < 1 || state == PAUSE_SAVEPROMPT_STATE_3 || state == PAUSE_SAVEPROMPT_STATE_7) {
        return;
    }

    static const f32 xs[] = { 12, 28, 292 }, ws[] = { 16, 264, 16 }, ys[] = { 52, 68, 180 }, hs[] = { 16, 112, 16 };
    for (s32 i = 0; i < 9; i++) {
        s32 col = i % 3, row = i / 3;
        Quad(POPUP, x + xs[col], y + ys[row], ws[col], hs[row], col == 0 ? 148 : 164, row == 0 ? 224 : 240,
             col == 1 ? 0 : 16, row == 1 ? 0 : 16);
    }
    if (state == PAUSE_SAVEPROMPT_STATE_5) {
        DrawString(words[9], PAGE_W / 2, y + 124, WHITE, true);
        return;
    }
    DrawString(words[8], PAGE_W / 2, y + 101, WHITE, true);
    Quad(POPUP, x + 32, y + 148, 120, 34, 16, 0, 120, 34);
    Quad(POPUP, x + 168, y + 148, 120, 34, 16, 36, 120, 34);
    DrawFrame(x + (pauseCtx->promptChoice == PAUSE_PROMPT_YES ? 34 : 170), y + 149, 116, 32);
}

// The icon that flies to a C button starts where the N64 menu has its corners, so they move to the cells of this page
static void MoveCorners(Vtx* corners, s32 first) {
    f32 scale = SCREEN_HEIGHT / gPageHeight;
    for (s32 i = 0; i < ITEM_NUM_SLOTS; i++) {
        s32 x = lroundf((CellX(first + i) + 5 - PAGE_W / 2) * scale);
        s32 y = lroundf(SCREEN_HEIGHT / 2 - (CellY(first + i) + 5) * scale);
        for (s32 k = 0; k < 4; k++) {
            corners[i * 4 + k].v.ob[0] = x + (k & 1) * 28;
            corners[i * 4 + k].v.ob[1] = y - (k >> 1) * 28;
        }
    }
}

extern "C" bool PausePages3DS_IsOn(PauseContext* pauseCtx) {
    s32 state = pauseCtx->state;
    // The mirrored world needs the mirrored map of the N64 game
    bool hasPage = pauseCtx->pageIndex != PAUSE_MAP ||
                   (!CVarGetInteger("gModes.MirroredWorld.State", 0) && RoomMesh_HasModel("mm3d/ui/map_0"));
    return ((state >= PAUSE_STATE_OPENING_3 && state <= PAUSE_STATE_SAVEPROMPT) || state >= PAUSE_STATE_UNPAUSE_SETUP ||
            IS_PAUSE_STATE_OWL_WARP(pauseCtx)) &&
           hasPage && CVarGetInteger("gEnhancements.Graphics.3DSPauseMenu", 1) && LoadPages();
}

extern "C" bool PausePages3DS_IsMap(PauseContext* pauseCtx) {
    return pauseCtx->pageIndex == PAUSE_MAP && PausePages3DS_IsOn(pauseCtx);
}

extern "C" void PausePages3DS_Draw(PlayState* play) {
    PauseContext* pauseCtx = &play->pauseCtx;
    s32 page = pauseCtx->pageIndex;
    sFrames++;

    OPEN_DISPS(play->state.gfxCtx);
    s32 alpha = std::min<s32>(pauseCtx->alpha, 255);
    f32 margin = BeginPage(POLY_OPA_DISP, page == PAUSE_MAP ? 255 : alpha);
    // Below the C buttons, or below the buttons of the D-pad
    sPanelY = CVarGetInteger("gEnhancements.Dpad.DpadEquips", 0) ? 140 : 104;

    bool isDungeon = page == PAUSE_MAP && IsDungeon(pauseCtx);
    if (isDungeon) {
        sPanelY = gPageHeight - 238;
        // The paper is much darker here than in the message box that it comes from
        Quad(BG_LOW, -margin, 0, PAGE_W + 2 * margin, gPageHeight + 1, 0, 0, 320, 240, 0x555555FF);
        Quad(DUNGEON, -margin, 0, 96, gPageHeight + 1, 0, 206, 64, 0, 0xFFFFFF80);
        Quad(DUNGEON, PAGE_W + margin - 96, 0, 96, gPageHeight + 1, 64, 206, -64, 0, 0xFFFFFF80);
        POLY_OPA_DISP = EndPage();
        MapDisp_DrawDungeonMap(play);
        BeginPage(POLY_OPA_DISP);
    } else if (page == PAUSE_MAP) {
        sPanelY = gPageHeight - 238;
        Fill(-margin, 0, PAGE_W + 2 * margin, gPageHeight + 1, 0x351545FF);
        POLY_OPA_DISP = DrawMapModel(play, EndPage());
        BeginPage(POLY_OPA_DISP);
    } else {
        Fill(-margin, 0, PAGE_W + 2 * margin, gPageHeight + 1, 0x00000080);
    }
    switch (page) {
        case PAUSE_MAP:
            isDungeon ? DrawDungeon(play, margin) : DrawMapInfo(pauseCtx);
            DrawTitle(0, 104, margin);
            break;
        case PAUSE_ITEM:
        case PAUSE_MASK:
            page == PAUSE_MASK ? MoveCorners(pauseCtx->maskVtx, ITEM_NUM_SLOTS) : MoveCorners(pauseCtx->itemVtx, 0);
            DrawCells(play, page == PAUSE_MASK);
            DrawTitle(144, page == PAUSE_MASK ? 80 : 104, margin);
            break;
        case PAUSE_QUEST:
            DrawGear(play);
            DrawTitle(144, 56, margin);
            break;
    }
    if (pauseCtx->state == PAUSE_STATE_MAIN) {
        DrawNeighbors(pauseCtx, page);
        if (page != PAUSE_MAP && pauseCtx->cursorSpecialPos == 0) {
            DrawInfo(pauseCtx);
            s32 slot = pauseCtx->cursorSlot[page];
            if (page == PAUSE_QUEST) {
                f32 size = sGear[slot].size + (sGear[slot].size > 22 ? 0 : 2);
                DrawFrame(PANEL_X - 4 + sGear[slot].x, sPanelY + sGear[slot].y, size, size);
            } else {
                slot += page == PAUSE_MASK ? ITEM_NUM_SLOTS : 0;
                DrawFrame(CellX(slot) - 1, CellY(slot) - 1, 44, 44);
            }
        }
    }
    if (pauseCtx->state == PAUSE_STATE_SAVEPROMPT) {
        DrawPrompt(pauseCtx, margin);
    }
    if (page == PAUSE_MAP && alpha < 255) {
        // The model cannot be see-through, so the map comes out of the dark
        Fill(-margin, 0, PAGE_W + 2 * margin, gPageHeight + 1, 255 - alpha);
    }
    POLY_OPA_DISP = EndPage();
    CLOSE_DISPS(play->state.gfxCtx);
}
