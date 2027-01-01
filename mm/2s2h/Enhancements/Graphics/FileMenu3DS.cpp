// The file menu of the 3DS game. The states of the N64 menu still run the fades, new files and the start of the game

#include <algorithm>
#include <cmath>
#include <ctime>
#include <sys/stat.h>
#include <vector>

#include <libultraship/bridge/consolevariablebridge.h>

#include "NotebookGroups.h"
#include "Page3DS.h"
#include "2s2h/BenPort.h"
#include "2s2h/Enhancements/FrameInterpolation/FrameInterpolation.h"
#include "2s2h/GameInteractor/GameInteractor.h"
#include "2s2h/SaveManager/SaveManager.h"
#include "2s2h/ShipInit.hpp"

extern "C" {
#include "functions.h"
#include "macros.h"
#include "variables.h"
#include "overlays/gamestates/ovl_file_choose/z_file_select.h"
#include "overlays/gamestates/ovl_opening/z_opening.h"
extern u8 D_808141F0[];
void Sram_SyncWriteToFlash(SramContext* sramCtx, s32 curPage, s32 numPages);
extern void (*gFileSelectUpdateFuncs[])(GameState*);
bool Title3DS_IsOn();
}

// Label and value of each row
std::vector<std::pair<std::string, std::string>> NewFileSetup_GetRows(s32* selected);
extern bool gIsTitleWanted;

enum Page { LIST, FILE_PAGE, COPY, OPTION_PAGE };
enum FileButton { START, COPY_BUTTON, ERASE_BUTTON, OPTION_BUTTON };
enum Question { NO_QUESTION, OVERWRITE, OVERWRITE_AGAIN, ERASE, ERASE_AGAIN, COPYING, ERASING, COPIED, ERASED };
enum Option { TARGETING, FIRST_PERSON, MOTION, FREE_CAMERA, OPTION_COUNT };

// In the order of nbconv.py
enum {
    TEXT_NEW_GAME,
    TEXT_SELECT,
    TEXT_START,
    TEXT_COPY_TO,
    TEXT_COPYING,
    TEXT_COPIED,
    TEXT_OVERWRITE,
    TEXT_OVERWRITE_AGAIN = TEXT_OVERWRITE + 3,
    TEXT_ERASE,
    TEXT_ERASE_AGAIN,
    TEXT_ERASING,
    TEXT_ERASED,
    TEXT_CREATING,
    TEXT_TARGETING,
    TEXT_MOTION = TEXT_TARGETING + 2,
    TEXT_FIRST_PERSON = TEXT_MOTION + 2,
    TEXT_FREE_CAMERA = TEXT_FIRST_PERSON + 4,
    TEXT_OWLS = TEXT_FREE_CAMERA + 4,
    TEXT_PLACES = TEXT_OWLS + 10
};

static const f32 LOW_X = 400, TITLE_H = 40;
static const f32 SLIDE = 3, SLIDE_DELAY = 1.5f;
static const Color GRAY = 0x828282FF;

static const char* const CVAR_AIM_X = "gEnhancements.Camera.FirstPerson.InvertX";
static const char* const CVAR_AIM_Y = "gEnhancements.Camera.FirstPerson.InvertY";
static const char* const CVAR_GYRO = "gEnhancements.Camera.FirstPerson.GyroEnabled";
static const char* const CVAR_FREE = "gEnhancements.Camera.FreeLook.Enable";
static const char* const CVAR_FREE_X = "gEnhancements.Camera.RightStick.InvertXAxis";
static const char* const CVAR_FREE_Y = "gEnhancements.Camera.RightStick.InvertYAxis";

static Save sSaves[FILE_NUM_MAX_WITH_OWL_SAVE];
static std::string sTimes[FILE_NUM_MAX];
static s32 sPage, sButton, sQuestion, sAnswer, sOption;
// Since the page opened, and since its parts began to slide in
static s32 sFrames, sSlide;
static f32 sHighY, sLowY;

static s32 FileCount() {
    return CVarGetInteger("gEnhancements.Saving.FileSlot3", true) ? 3 : 2;
}

static void ReadTimes() {
    for (s32 file = 0; file < FILE_NUM_MAX; file++) {
        struct stat info;
        std::string path = Ship::Context::GetPathRelativeToAppDirectory("saves", appShortName) + "/" +
                           SaveManager_GetFileName(file + 1);
        char text[20] = "";
        if (stat(path.c_str(), &info) == 0) {
            strftime(text, sizeof(text), "%m/%d/%y %I:%M%p", localtime(&info.st_mtime));
        }
        sTimes[file] = text;
    }
}

static const Save& GetSave(FileSelectState* menu, s32 file) {
    return sSaves[menu->isOwlSave[file + FILE_NUM_OWL_SAVE_OFFSET] ? file + FILE_NUM_OWL_SAVE_OFFSET : file];
}

static void WriteFlash(FileSelectState* menu, s32 page) {
    if (gSaveContext.flashSaveAvailable) {
        Sram_SetFlashPagesDefault(&menu->sramCtx, gFlashSaveStartPages[page], gFlashSpecialSaveNumPages[page]);
        Sram_StartWriteToFlashDefault(&menu->sramCtx);
    }
}

// Options

static s32 GetInverted(const char* x, const char* y) {
    return CVarGetInteger(y, 1) + CVarGetInteger(x, 0) * 2;
}

static void SetInverted(const char* x, const char* y, s32 value) {
    CVarSetInteger(y, value & 1);
    CVarSetInteger(x, value >> 1);
}

static s32 GetOption(s32 option) {
    switch (option) {
        case TARGETING:
            return gSaveContext.options.zTargetSetting ? 0 : 1;
        case FIRST_PERSON:
            return GetInverted(CVAR_AIM_X, CVAR_AIM_Y);
        case MOTION:
            return CVarGetInteger(CVAR_GYRO, 0) ? 0 : 1;
        default:
            return CVarGetInteger(CVAR_FREE, 0) ? GetInverted(CVAR_FREE_X, CVAR_FREE_Y) : 4;
    }
}

static void ChangeOption(s32 step) {
    static const s32 sCounts[] = { 2, 4, 2, 5 };
    s32 value = (GetOption(sOption) + step + sCounts[sOption]) % sCounts[sOption];
    switch (sOption) {
        case TARGETING:
            gSaveContext.options.zTargetSetting = value == 0;
            break;
        case FIRST_PERSON:
            SetInverted(CVAR_AIM_X, CVAR_AIM_Y, value);
            break;
        case MOTION:
            CVarSetInteger(CVAR_GYRO, value == 0);
            break;
        default:
            CVarSetInteger(CVAR_FREE, value < 4);
            if (value < 4) {
                SetInverted(CVAR_FREE_X, CVAR_FREE_Y, value);
            }
            ShipInit::Init(CVAR_FREE);
    }
}

// Update

static void OpenPage(s32 page) {
    sPage = page;
    sFrames = 0;
    sQuestion = NO_QUESTION;
}

static void Ask(s32 question) {
    bool isAgain = question == OVERWRITE_AGAIN || question == ERASE_AGAIN;
    sQuestion = question;
    // Cancel is on the other side the second time, and always selected
    sAnswer = isAgain ? 1 : 0;
}

static void StartNameEntry(FileSelectState* menu) {
    menu->configMode = CM_ROTATE_TO_NAME_ENTRY;
    menu->kbdButton = FS_KBD_BTN_NONE;
    menu->charPage = FS_CHAR_PAGE_ENG;
    menu->kbdX = menu->kbdY = menu->charIndex = menu->charBgAlpha = 0;
    menu->newFileNameCharCount = 0;
    menu->nameEntryBoxPosX = 120;
    menu->nameEntryBoxAlpha = 0;
    std::fill_n(menu->fileNames[menu->buttonIndex], 8, 0x3E);
}

static void UpdateQuestion(FileSelectState* menu, bool isA, bool isB, s32 stepX) {
    if (sQuestion == COPYING || sQuestion == ERASING) {
        (sQuestion == COPYING ? FileSelect_CopyWaitForFlashSave : FileSelect_EraseWaitForFlashSave)(&menu->state);
        // The N64 function goes to its next state when the file is written
        if (menu->configMode != CM_MAIN_MENU) {
            menu->configMode = CM_MAIN_MENU;
            ReadTimes();
            sQuestion = sQuestion == COPYING ? COPIED : ERASED;
        }
        return;
    }
    if (sQuestion == COPIED || sQuestion == ERASED) {
        if (isA || isB) {
            Audio_PlaySfx(NA_SE_SY_FSEL_DECIDE_L);
            menu->buttonIndex = sQuestion == COPIED ? menu->copyDestFileIndex : menu->selectedFileIndex;
            OpenPage(LIST);
        }
        return;
    }

    bool isAgain = sQuestion == OVERWRITE_AGAIN || sQuestion == ERASE_AGAIN;
    if (isB || (isA && (sAnswer == 0) != isAgain)) {
        Audio_PlaySfx(NA_SE_SY_FSEL_CLOSE);
        sQuestion = NO_QUESTION;
    } else if (isA && !isAgain) {
        Audio_PlaySfx(NA_SE_SY_FSEL_DECIDE_L);
        Ask(sQuestion + 1);
    } else if (isA) {
        bool isCopy = sQuestion == OVERWRITE_AGAIN;
        s32 file = isCopy ? menu->copyDestFileIndex : menu->selectedFileIndex;
        Audio_PlaySfx(isCopy ? NA_SE_SY_FSEL_DECIDE_L : NA_SE_EV_DIAMOND_SWITCH);
        Rumble_Request(300.0f, 180, 20, 100);
        isCopy ? Sram_CopySave(menu, &menu->sramCtx) : Sram_EraseSave(menu, &menu->sramCtx, file);
        WriteFlash(menu, file * FLASH_SAVE_MAIN_MULTIPLIER);
        sQuestion = isCopy ? COPYING : ERASING;
    } else if (stepX != 0 && sAnswer != (stepX > 0)) {
        Audio_PlaySfx(NA_SE_SY_FSEL_CURSOR);
        sAnswer ^= 1;
    }
}

static void UpdateMenu(FileSelectState* menu) {
    u16 pressed = CONTROLLER1(&menu->state)->press.button;
    bool isA = pressed & (BTN_A | BTN_START), isB = pressed & BTN_B;
    s32 stepX = menu->stickAdjX < -30 || (pressed & BTN_DLEFT)    ? -1
                : menu->stickAdjX > 30 || (pressed & BTN_DRIGHT) ? 1
                                                                 : 0;
    s32 stepY = menu->stickAdjY > 30 || (pressed & BTN_DUP)      ? -1
                : menu->stickAdjY < -30 || (pressed & BTN_DDOWN) ? 1
                                                                 : 0;
    if (sQuestion != NO_QUESTION) {
        UpdateQuestion(menu, isA, isB, stepX);
        return;
    }

    s32 count = FileCount();
    switch (sPage) {
        case LIST:
            menu->buttonIndex = std::clamp<s32>(menu->buttonIndex, 0, count - 1);
            if (isA && !SLOT_OCCUPIED(menu, menu->buttonIndex)) {
                Audio_PlaySfx(NA_SE_SY_FSEL_DECIDE_L);
                StartNameEntry(menu);
            } else if (isA) {
                Audio_PlaySfx(NA_SE_SY_FSEL_DECIDE_L);
                menu->selectedFileIndex = menu->buttonIndex;
                sButton = START;
                OpenPage(FILE_PAGE);
            } else if (isB) {
                gIsTitleWanted = true;
                gSaveContext.gameMode = GAMEMODE_TITLE_SCREEN;
                STOP_GAMESTATE(&menu->state);
                SET_NEXT_GAMESTATE(&menu->state, TitleSetup_Init, sizeof(TitleSetupState));
            } else if (stepY != 0) {
                Audio_PlaySfx(NA_SE_SY_FSEL_CURSOR);
                menu->buttonIndex = (menu->buttonIndex + stepY + count) % count;
            }
            break;

        case FILE_PAGE:
            if (isB) {
                Audio_PlaySfx(NA_SE_SY_FSEL_CLOSE);
                OpenPage(LIST);
            } else if (isA && sButton == START) {
                Rumble_Request(300.0f, 180, 20, 100);
                Audio_PlaySfx(NA_SE_SY_FSEL_DECIDE_L);
                menu->menuMode = FS_MENU_MODE_SELECT;
                menu->selectMode = SM_FADE_OUT;
                Audio_MuteAllSeqExceptSystemAndOcarina(15);
            } else if (isA) {
                Audio_PlaySfx(NA_SE_SY_FSEL_DECIDE_L);
                if (sButton == COPY_BUTTON) {
                    menu->copyDestFileIndex = (menu->selectedFileIndex + 1) % count;
                    OpenPage(COPY);
                } else if (sButton == ERASE_BUTTON) {
                    Ask(ERASE);
                } else {
                    sOption = 0;
                    OpenPage(OPTION_PAGE);
                    sSlide = 0;
                }
            } else {
                s32 next = sButton;
                if (stepY < 0) {
                    next = sButton == OPTION_BUTTON ? COPY_BUTTON : START;
                } else if (stepY > 0) {
                    next = sButton == START ? COPY_BUTTON : OPTION_BUTTON;
                } else if (stepX != 0 && (sButton == COPY_BUTTON || sButton == ERASE_BUTTON)) {
                    next = stepX < 0 ? COPY_BUTTON : ERASE_BUTTON;
                }
                if (next != sButton) {
                    Audio_PlaySfx(NA_SE_SY_FSEL_CURSOR);
                    sButton = next;
                }
            }
            break;

        case COPY:
            if (isB) {
                Audio_PlaySfx(NA_SE_SY_FSEL_CLOSE);
                OpenPage(FILE_PAGE);
            } else if (isA && SLOT_OCCUPIED(menu, menu->copyDestFileIndex)) {
                Audio_PlaySfx(NA_SE_SY_FSEL_DECIDE_L);
                Ask(OVERWRITE);
            } else if (isA) {
                sQuestion = OVERWRITE_AGAIN;
                sAnswer = 0;
                UpdateQuestion(menu, true, false, 0);
            } else if (stepY != 0 && count > 2) {
                Audio_PlaySfx(NA_SE_SY_FSEL_CURSOR);
                do {
                    menu->copyDestFileIndex = (menu->copyDestFileIndex + stepY + count) % count;
                } while (menu->copyDestFileIndex == menu->selectedFileIndex);
            }
            break;

        case OPTION_PAGE:
            if (isB) {
                Audio_PlaySfx(NA_SE_SY_FSEL_CLOSE);
                CVarSave();
                Sram_WriteSaveOptionsToBuffer(&menu->sramCtx);
                if (gSaveContext.flashSaveAvailable) {
                    Sram_SyncWriteToFlash(&menu->sramCtx, gFlashSaveStartPages[FLASH_SAVE_SRAM_HEADER],
                                          gFlashSpecialSaveNumPages[FLASH_SAVE_SRAM_HEADER]);
                }
                OpenPage(FILE_PAGE);
            } else if (stepY != 0) {
                Audio_PlaySfx(NA_SE_SY_FSEL_CURSOR);
                sOption = (sOption + stepY + OPTION_COUNT) % OPTION_COUNT;
            } else if (isA || stepX != 0) {
                Audio_PlaySfx(NA_SE_SY_FSEL_CURSOR);
                ChangeOption(isA ? 1 : stepX);
            }
            break;
    }
}

// Drawing

static u16 GetText(s32 text) {
    return ((const u16*)(GetPart(PART_MENU) + 96))[text];
}

static char GetLetter(s8 code) {
    return code < 0x0A    ? '0' + code
           : code < 0x24  ? 'A' + code - 0x0A
           : code < 0x3E  ? 'a' + code - 0x24
           : code == 0x3F ? '-'
           : code == 0x40 ? '.'
                          : ' ';
}

static std::string GetName(const char* name) {
    std::string text(8, ' ');
    std::transform(name, name + 8, text.begin(), GetLetter);
    return text;
}

// 1 when a part of the page that starts this much later is at its place
static f32 GetSlide(f32 delay) {
    return std::clamp((sSlide - delay) / SLIDE, 0.0f, 1.0f);
}

static void DrawTime(const std::string& text, f32 x, f32 y, Color color) {
    for (size_t i = 0; i < text.size(); i++) {
        s32 c = text[i] - ' ';
        // The digits of a texture pack start a little left of their cell
        Quad(ASCII, x + i * 7 - 0.5f, y, 8, 16, c % 16 * 8 - 0.5f, c / 16 * 16, 8, 16, color);
    }
}

static void DrawHearts(const SaveInfo& save, f32 x, f32 y, Color color) {
    s32 count = std::min(save.playerData.healthCapacity / 0x10, 20);
    for (s32 i = 0; i < count; i++) {
        s32 health = std::clamp(save.playerData.health - i * 0x10, 0, 0x10);
        s32 cell = (0x10 - health + 3) / 4 + (i < save.inventory.defenseHearts ? 5 : 0);
        Quad(FILES, x + i % 10 * 11, y + i / 10 * 11, 10, 10, 289 + cell * 10, 245, 10, 10, color);
    }
}

static bool HasItem(const SaveInfo& save, s32 item) {
    return save.inventory.items[SLOT(item)] == item;
}

static void DrawForms(const SaveInfo& save, f32 x, f32 y, f32 step, Color color) {
    static const u8 sMasks[] = { ITEM_MASK_DEKU, ITEM_MASK_GORON, ITEM_MASK_ZORA, ITEM_MASK_FIERCE_DEITY };
    for (s32 i = 0; i < 4; i++) {
        if (HasItem(save, sMasks[i])) {
            Quad(FILES, x + i * step, y, 14, 14, 376 + i * 14, 184, 14, 14, color);
        }
    }
}

static bool HasQuest(const SaveInfo& save, s32 quest) {
    return save.inventory.questItems & (1 << quest);
}

// The letters on the stones have a dark edge
static void DrawEdged(std::string words, u16 text, f32 x, f32 y, Color color, bool centered) {
    static const s32 COPIES = 12;
    for (s32 i = 0; i <= COPIES; i++) {
        f32 angle = i * 2 * (f32)M_PI / COPIES, size = i < COPIES ? 1.2f : 0;
        f32 edgeX = size * cosf(angle), edgeY = size * sinf(angle);
        Color layer = i < COPIES ? 0x000000FF : color;
        if (words.empty()) {
            DrawString(text, x + edgeX, y + edgeY, layer, centered);
        } else {
            DrawWords(words, x + edgeX, y + edgeY, layer, centered);
        }
    }
}

static void DrawPlate(FileSelectState* menu, s32 file, f32 x, f32 y, Color color = WHITE) {
    DrawGroup(NB_FILE_PLATE, x, y, color);
    Quad(FILES, x + 6, y + 6, 20, 20, 448 + file * 20, 176, 20, 20, color);
    if (!SLOT_OCCUPIED(menu, file)) {
        DrawEdged("", GetText(TEXT_NEW_GAME), x + 146, y + 24, color, true);
        return;
    }
    const SaveInfo& save = GetSave(menu, file).saveInfo;
    DrawEdged(GetName(save.playerData.playerName), 0, x + 29, y + 16, color, false);
    DrawForms(save, x + 27, y + 28, 14, color);
    for (s32 i = 0; i < 4; i++) {
        if (HasQuest(save, QUEST_REMAINS_ODOLWA + i)) {
            Quad(FILES, x + 101 + i * 14, y + 28, 14, 14, 112 + i * 14, 196, 14, 14, color);
        }
    }
    DrawHearts(save, x + 166, y + 8, color);
    DrawTime(sTimes[file], x + 165, y + 29, color);
}

static void DrawBigNumber(s32 number, f32 x, f32 y) {
    Quad(NUMBERS, x, y, 12, 22, number * 12, 30, 12, 22);
}

// All that the file contains, on the large stone
static void DrawDetail(FileSelectState* menu, s32 file) {
    const ItemInfo* infos = (const ItemInfo*)GetPart(PART_ITEMS);
    const Save& save = GetSave(menu, file);
    const SaveInfo& info = save.saveInfo;
    const Inventory& inventory = info.inventory;
    f32 y = sHighY;
    auto icon = [&](s32 item, f32 x, f32 iconY, f32 size) { DrawIcon(infos[item].icon, x, y + iconY, WHITE, size); };
    auto upgrade = [&](s32 type) { return (inventory.upgrades & gUpgradeMasks[type]) >> gUpgradeShifts[type]; };

    DrawGroup(NB_FILE_DETAIL, 0, y);
    Quad(FILES, 53, y + 44, 20, 20, 448 + file * 20, 176, 20, 20);
    DrawEdged(GetName(info.playerData.playerName), 0, 77, y + 54, WHITE, false);
    DrawForms(info, 75, y + 65, 15, WHITE);
    DrawHearts(info, 229, y + 45, WHITE);
    DrawTime(sTimes[file], 228, y + 65, WHITE);

    static const f32 sRemains[][2] = { { 179, 151 }, { 179, 79 }, { 135, 116 }, { 223, 116 } };
    for (s32 i = 0; i < 4; i++) {
        if (HasQuest(info, QUEST_REMAINS_ODOLWA + i)) {
            icon(ITEM_REMAINS_ODOLWA + i, sRemains[i][0], sRemains[i][1], 42);
        }
    }
    auto equip = [&](s32 type) { return (info.equips.equipment & gEquipMasks[type]) >> gEquipShifts[type]; };
    s32 sword = equip(EQUIP_TYPE_SWORD), shield = equip(EQUIP_TYPE_SHIELD);
    if (sword != EQUIP_VALUE_SWORD_NONE) {
        icon(ITEM_SWORD_KOKIRI - 1 + sword, 265, 80, 42);
    }
    if (shield != EQUIP_VALUE_SHIELD_NONE) {
        icon(ITEM_SHIELD_HERO - 1 + shield, 307, 80, 42);
    }
    if (upgrade(UPG_QUIVER) != 0) {
        icon(ITEM_QUIVER_30 - 1 + upgrade(UPG_QUIVER), 270.2f, 163.2f, 31.5f);
    }
    if (upgrade(UPG_BOMB_BAG) != 0) {
        icon(ITEM_BOMB_BAG_20 - 1 + upgrade(UPG_BOMB_BAG), 312.2f, 163.2f, 31.5f);
    }
    s32 pieces = inventory.questItems >> QUEST_HEART_PIECE_COUNT;
    if (pieces != 0) {
        Quad(FILES, 286, y + 129, 42, 40, 168 + (std::min(pieces, 4) - 1) * 42, 136, 42, 40);
    }

    static const struct {
        u8 quest;
        f32 x, y;
        Color color;
    } sSongs[] = {
        { QUEST_SONG_TIME, 52, 162, 0x41AAC6FF },    { QUEST_SONG_HEALING, 72, 162, 0x41AAC6FF },
        { QUEST_SONG_EPONA, 92, 162, 0x41AAC6FF },   { QUEST_SONG_SOARING, 112, 162, 0x41AAC6FF },
        { QUEST_SONG_STORMS, 132, 162, 0x41AAC6FF }, { QUEST_SONG_SONATA, 52, 180, 0xFFC600FF },
        { QUEST_SONG_LULLABY, 72, 180, 0xB05E7AFF }, { QUEST_SONG_BOSSA_NOVA, 92, 180, 0x0A51FFFF },
        { QUEST_SONG_ELEGY, 112, 180, 0x199D19FF },  { QUEST_SONG_OATH, 132, 180, 0x8341C6FF },
    };
    for (const auto& song : sSongs) {
        if (HasQuest(info, song.quest)) {
            f32 more = IsLarger(FILES) ? 0.5f : 0;
            Quad(FILES, song.x - more, y + song.y, 16 + more, 16, 96 - more, 196, 16 + more, 16, song.color);
        }
    }

    s32 masks = 0;
    for (s32 i = 0; i < MASK_NUM_SLOTS; i++) {
        masks += inventory.items[ITEM_NUM_SLOTS + i] != ITEM_NONE;
    }
    if (masks > 0) {
        Quad(FILES, 56, y + 118, 64, 16, 432, 152, 64, 16);
        if (masks >= 10) {
            DrawBigNumber(masks / 10, 75, y + 133);
        }
        DrawBigNumber(masks % 10, 84, y + 133);
        Quad(FILES, 93, y + 136, 32, 16, 264, 48, 32, 16);
    }

    if (save.isOwlSave && save.day > 0) {
        s32 minutes = (s32)TIME_TO_MINUTES_F(save.time), hour = minutes / 60;
        s32 shown = hour % 12 == 0 ? 12 : hour % 12;
        Quad(FILES, 52, y + 85, 44, 24, 244 + (std::min(save.day, 3) - 1) * 44, 184, 44, 24);
        Quad(FILES, 96, y + 90, 18, 18, hour >= 6 && hour < 18 ? 184 : 202, 112, 18, 18);
        if (shown >= 10) {
            DrawBigNumber(shown / 10, 114, y + 89);
        }
        DrawBigNumber(shown % 10, 125, y + 89);
        Quad(NUMBERS, 137, y + 89, 8, 20, 120, 52, 8, 20);
        DrawBigNumber(minutes % 60 / 10, 143, y + 89);
        DrawBigNumber(minutes % 10, 154, y + 89);
    }

    static const f32 PLACE_X = 200, PLACE_Y = 214;
    s32 entrance = save.shipSaveInfo.pauseSaveEntrance;
    if (save.isOwlSave && entrance >= 0) {
        s32 title = gSceneTable[Entrance_GetSceneIdAbsolute(entrance)].titleTextId - 0x100;
        if (title >= 0 && title < 128) {
            DrawString(GetText(TEXT_PLACES + title), PLACE_X, y + PLACE_Y, WHITE, true);
        }
    } else if (save.isOwlSave && save.owlWarpId < 10) {
        DrawString(GetText(TEXT_OWLS + save.owlWarpId), PLACE_X, y + PLACE_Y, WHITE, true);
    } else if (save.shipSaveInfo.saveType == SAVETYPE_RANDO) {
        DrawWords("Randomizer", PLACE_X, y + PLACE_Y, WHITE, true);
    }
}

static void DrawMessage(s32 text) {
    DrawGroup(NB_FILE_MESSAGE, LOW_X, sLowY);
    DrawString(GetText(text), LOW_X + 160, sLowY + 24, WHITE, true);
}

static f32 PlateY(s32 file) {
    return sLowY + 46 + file * 52;
}

static void DrawList(FileSelectState* menu, s32 cursor, s32 disabled) {
    for (s32 file = 0; file < FileCount(); file++) {
        // The stones come in from the right one after the other
        f32 slide = GetSlide(file * SLIDE_DELAY);
        DrawPlate(menu, file, LOW_X + 14 + (1 - slide) * 320, PlateY(file), file == disabled ? GRAY : WHITE);
        if (file == cursor && GetSlide(6) == 1) {
            DrawFrame(LOW_X + 17, PlateY(file) + 3, 286, 42, sFrames);
        }
    }
}

static void DrawFileButtons() {
    static const struct {
        s32 group;
        f32 x, y, shiftX, w, h;
    } sButtons[] = {
        { NB_FILE_START, 48, 68, -320, 224, 40 },
        { NB_FILE_COPY, 68, 120, -320, 80, 34 },
        { NB_FILE_DELETE, 172, 120, -320, 80, 34 },
        { NB_FILE_OPTION, 96, 164, -320, 128, 34 },
    };
    for (const auto& button : sButtons) {
        DrawGroup(button.group, LOW_X + button.shiftX, sLowY);
    }
    if (sQuestion == NO_QUESTION) {
        const auto& button = sButtons[sButton];
        DrawFrame(LOW_X + button.x + 1, sLowY + button.y + 1, button.w - 2, button.h - 2, sFrames);
    }
}

// The dark rounded box of the upper 3DS screen
static void DrawBox(f32 x, f32 y, f32 w, f32 h) {
    Quad(WORLD, x, y, 20, h, 472, 105, 20, 119);
    Quad(WORLD, x + 20, y, w - 40, h, 492, 105, 0, 119);
    Quad(WORLD, x + w - 20, y, 20, h, 492, 105, 20, 119);
}

// Returns the y of its middle. The words of 2 Ship need a wider place for the value than the 3DS ones
static f32 DrawRow(s32 row, s32 count, bool isSelected, bool isWide) {
    f32 x = LOW_X + 8 + (1 - GetSlide(row * SLIDE_DELAY)) * 320, y = sLowY + 102 - count * 24 + row * 48;
    Quad(OPTIONS, x, y, 32, 48, 192, 160, 32, 48);
    Quad(OPTIONS, x + 32, y, 240, 48, 224, 160, 0, 48);
    Quad(OPTIONS, x + 272, y, 32, 48, 224, 160, 32, 48);
    Quad(OPTIONS, x + (isWide ? 76 : 156), y + 12, 24, 24, 168, 160, 24, 24);
    Quad(OPTIONS, x + 272, y + 12, 24, 24, 192, 160, -24, 24);
    if (isSelected && GetSlide(6) == 1) {
        DrawFrame(x + 4, y + 4, 296, 40, sFrames);
    }
    return y + 24;
}

static void DrawOptions() {
    static const f32 sLabels[] = { 0, 16, 32, 80 };
    // The rows of the values in the sheet
    static const u8 sValues[][5] = { { 0, 1 }, { 2, 3, 4, 5 }, { 9, 8 }, { 2, 3, 4, 5, 8 } };
    static const u8 sTexts[] = { TEXT_TARGETING, TEXT_FIRST_PERSON, TEXT_MOTION, TEXT_FREE_CAMERA };
    for (s32 i = 0; i < OPTION_COUNT; i++) {
        f32 y = DrawRow(i, OPTION_COUNT, i == sOption, false) - 8;
        f32 x = LOW_X + (1 - GetSlide(i * SLIDE_DELAY)) * 320;
        Quad(OPTIONS, x + 16, y, 144, 16, 0, sLabels[i], 144, 16);
        Quad(OPTIONS, x + 188, y, 92, 16, 164, sValues[i][GetOption(i)] * 16, 92, 16);
    }
    if (sOption == FREE_CAMERA && GetOption(sOption) == 4) {
        return;
    }
    u16 text = GetText(sTexts[sOption] + GetOption(sOption));
    f32 y = gPageHeight / 2 - 30;
    f32 size = GetSlide(0);
    DrawBox(200 - 152 * size, y + 45 - 45 * size, 304 * size, 90 * size);
    if (size < 1) {
        return;
    }
    DrawString(text, 69, y + 45 - (CountLines(text) - 1) * 17 / 2.0f, WHITE, false);
}

static void DrawSetup() {
    s32 selected;
    auto rows = NewFileSetup_GetRows(&selected);
    for (size_t i = 0; i < rows.size(); i++) {
        f32 y = DrawRow(i, rows.size(), (s32)i == selected, true);
        DrawWords(rows[i].first, LOW_X + 18, y, WHITE, false);
        std::string value = rows[i].second;
        if (GetWidth(value) > 165) {
            while (GetWidth(value + "...") > 165) {
                value.pop_back();
            }
            value += "...";
        }
        DrawWords(value, LOW_X + 194, y, WHITE, true);
    }
}

static void DrawKeyboard(FileSelectState* menu) {
    static const s32 COLUMNS = 13;
    static const f32 KEY = 22;
    f32 left = LOW_X + 17, top = sLowY + 58;
    std::string name = GetName(menu->fileNames[menu->buttonIndex]);

    DrawGroup(NB_FILE_PLATE, LOW_X + 14, sLowY);
    Quad(FILES, LOW_X + 20, sLowY + 6, 20, 20, 448 + menu->buttonIndex * 20, 176, 20, 20);
    DrawEdged(name, 0, LOW_X + 100, sLowY + 24, WHITE, false);
    if (sFrames % 20 < 12) {
        f32 x = LOW_X + 100 + GetWidth(name.substr(0, menu->newFileNameCharCount));
        Fill(x, sLowY + 34, 9, 2, WHITE);
    }

    DrawBox(LOW_X + 8, top - 6, 304, KEY * 6 + 12);
    for (s32 i = 0; i < 65; i++) {
        DrawWords(std::string(1, GetLetter(D_808141F0[i])), left + (i % COLUMNS + 0.5f) * KEY,
                  top + (i / COLUMNS + 0.5f) * KEY, WHITE, true);
    }
    f32 lastY = top + 5 * KEY;
    DrawWords("Back", left + 2.5f * KEY, lastY + KEY / 2, WHITE, true);
    DrawWords("End", left + 10.5f * KEY, lastY + KEY / 2, WHITE, true);
    if (menu->configMode != CM_NAME_ENTRY) {
        return;
    }
    if (menu->kbdY == 5) {
        DrawFrame(left + (menu->kbdButton == FS_KBD_BTN_END ? 9 : 1) * KEY, lastY + 1, 3 * KEY, KEY - 2, sFrames);
    } else {
        DrawFrame(left + menu->charIndex % COLUMNS * KEY + 1, top + menu->charIndex / COLUMNS * KEY + 1, KEY - 2,
                  KEY - 2, sFrames);
    }
}

// Darkens the panel. The upper 3DS screen stays as it is
static void DrawWindow(s32 text, f32 margin) {
    Fill(LOW_X, TITLE_H - 8, 320 + margin, gPageHeight, 0x000000C0);
    DrawGroup(NB_WINDOW, LOW_X, sLowY);
    u16 words = GetText(text);
    bool isQuestion = sQuestion >= OVERWRITE && sQuestion <= ERASE_AGAIN;
    DrawString(words, LOW_X + 160, sLowY + (isQuestion ? 102 : 118) - (CountLines(words) - 1) * 17 / 2.0f, WHITE,
               true);
    if (isQuestion) {
        bool isAgain = sQuestion == OVERWRITE_AGAIN || sQuestion == ERASE_AGAIN;
        bool isErase = sQuestion == ERASE || sQuestion == ERASE_AGAIN;
        // The buttons change their places the second time
        DrawGroup(NB_WINDOW_QUIT, LOW_X + (isAgain ? 136 : 0), sLowY);
        DrawGroup(isErase ? NB_WINDOW_DELETE : NB_WINDOW_OVERWRITE, LOW_X - (isAgain ? 136 : 0), sLowY);
        DrawFrame(LOW_X + 33 + sAnswer * 136, sLowY + 149, 118, 32, sFrames);
    } else if (sQuestion == COPIED || sQuestion == ERASED) {
        Quad(PARTS, LOW_X + 280, sLowY + 168, 16, 16, 112, 0, 16, 16);
    } else {
        s32 cell = sFrames / 2 % 8;
        Quad(SAVING, LOW_X + 264, sLowY + 156, 32, 32, cell % 4 * 32, cell / 4 * 32, 32, 32, 0xF6FF91FF);
    }
}

static void DrawMenu(FileSelectState* menu) {
    static const u8 sQuestionTexts[] = { 0,
                                         TEXT_OVERWRITE,
                                         TEXT_OVERWRITE_AGAIN,
                                         TEXT_ERASE,
                                         TEXT_ERASE_AGAIN,
                                         TEXT_COPYING,
                                         TEXT_ERASING,
                                         TEXT_COPIED,
                                         TEXT_ERASED };
    static const f32 NAME_V = 112, ERASE_V = 136, COPY_V = 160, SELECT_V = 184;

    OPEN_DISPS(menu->state.gfxCtx);
    f32 margin = BeginPage(POLY_OPA_DISP);
    f32 bottom = gPageHeight + 1;
    s32 mode = menu->configMode, file = menu->selectedFileIndex;
    bool isNaming = mode >= CM_START_NAME_ENTRY && mode <= CM_NAME_ENTRY_WAIT_FOR_FLASH_SAVE;
    bool isSetup = mode == CM_2S2H_NEW_FILE_SETUP;
    bool isStarting = menu->menuMode == FS_MENU_MODE_SELECT;
    f32 titleY = -TITLE_H * (1 - GetSlide(0));
    sHighY = (gPageHeight + TITLE_H) / 2 - 138;
    sLowY = (gPageHeight + TITLE_H - 38) / 2 - 101;

    // From purple to a dark blue, in steps that nobody can see
    static const s32 STEPS = 66, sTop[] = { 0x73, 0x38, 0x70 }, sBottom[] = { 0x31, 0x1E, 0x3E };
    for (s32 i = 0; i < STEPS; i++) {
        auto mix = [&](s32 c) { return sTop[c] + (sBottom[c] - sTop[c]) * i / (STEPS - 1); };
        Fill(-margin, bottom * i / STEPS, LOW_X + margin, bottom / STEPS, RGBA(mix(0), mix(1), mix(2), 0xFF));
    }
    Quad(BG_LOW, LOW_X, 32, 160, bottom - 32, 328, 0, 160, 240);
    Quad(BG_LOW, LOW_X + 160, 32, 160 + margin, bottom - 32, 488, 0, -160, 240);

    if (isNaming) {
        DrawKeyboard(menu);
        if (mode == CM_NAME_ENTRY_WAIT_FOR_FLASH_SAVE) {
            DrawWindow(TEXT_CREATING, margin);
        }
        DrawTitleBar(0, NAME_V, margin, POPUP);
    } else if (isSetup) {
        DrawSetup();
        DrawTitleBar(0, SELECT_V, margin, POPUP);
    } else if (sPage == LIST) {
        if (SLOT_OCCUPIED(menu, menu->buttonIndex) && GetSlide(0) == 1) {
            DrawDetail(menu, menu->buttonIndex);
        }
        DrawMessage(TEXT_SELECT);
        DrawList(menu, menu->buttonIndex, -1);
        DrawTitleBar(0, SELECT_V, margin, POPUP, titleY);
    } else if (sPage == FILE_PAGE) {
        if (!isStarting && sQuestion != ERASED) {
            DrawDetail(menu, file);
        }
        DrawMessage(TEXT_START);
        DrawFileButtons();
        if (!isStarting) {
            DrawTitleBar(0, sQuestion == NO_QUESTION ? SELECT_V : ERASE_V, margin, POPUP);
        }
    } else if (sPage == COPY) {
        if (SLOT_OCCUPIED(menu, menu->copyDestFileIndex)) {
            DrawDetail(menu, menu->copyDestFileIndex);
        }
        DrawMessage(TEXT_COPY_TO);
        DrawList(menu, menu->copyDestFileIndex, file);
        DrawTitleBar(0, COPY_V, margin, POPUP);
    } else {
        DrawOptions();
        DrawTitleBar(288, 56, margin, MENU, titleY);
    }
    DrawGroup(NB_RETURN, LOW_X, bottom - 38 * GetSlide(4));
    if (sQuestion != NO_QUESTION) {
        DrawWindow(sQuestionTexts[sQuestion] + (sQuestion == OVERWRITE ? menu->copyDestFileIndex : 0), margin);
    }
    if (menu->screenFillAlpha > 0) {
        Fill(-margin, 0, PAGE_W + 2 * margin, bottom, std::min<s32>(menu->screenFillAlpha, 255));
    }
    POLY_OPA_DISP = EndPage();
    CLOSE_DISPS(menu->state.gfxCtx);
    sFrames++;
    sSlide++;
}

// Returns false when the N64 menu must run
extern "C" bool FileMenu3DS_Run(FileSelectState* menu) {
    if (menu->menuMode == FS_MENU_MODE_INIT) {
        gIsTitleWanted = false;
    }
    s32 mode = menu->configMode;
    bool isInN64Page = (menu->menuMode == FS_MENU_MODE_CONFIG &&
                        ((mode > CM_MAIN_MENU && mode < CM_ROTATE_TO_NAME_ENTRY) ||
                         (mode >= CM_MAIN_TO_OPTIONS && mode <= CM_UNUSED_DELAY))) ||
                       (menu->menuMode == FS_MENU_MODE_SELECT && menu->selectMode < SM_FADE_OUT);
    if (!Title3DS_IsOn() || isInN64Page) {
        OpenPage(LIST);
        return false;
    }

    if (menu->menuMode == FS_MENU_MODE_INIT) {
        OpenPage(LIST);
        // The complete page under the black, so that its pictures are loaded when it slides in
        sSlide = 20;
        ReadTimes();
    }
    if (menu->menuMode == FS_MENU_MODE_CONFIG && menu->configMode < CM_MAIN_MENU) {
        sSlide = 0;
    }
    // The pages slide in, so the N64 fade is over at once
    while (menu->menuMode == FS_MENU_MODE_CONFIG && menu->configMode < CM_MAIN_MENU) {
        gFileSelectUpdateFuncs[FS_MENU_MODE_CONFIG](&menu->state);
    }
    mode = menu->configMode;
    if (menu->menuMode == FS_MENU_MODE_CONFIG && mode == CM_MAIN_MENU) {
        UpdateMenu(menu);
    } else {
        // The N64 window turns to the next page. Here the next page is there at once
        if (mode == CM_ROTATE_TO_NAME_ENTRY || mode == CM_2S2H_ROTATE_TO_NEW_FILE_SETUP) {
            menu->windowRot = 314;
        } else if (mode == CM_NAME_ENTRY_TO_MAIN || mode == CM_2S2H_NEW_FILE_SETUP_TO_MAIN) {
            menu->windowRot = 628;
            OpenPage(LIST);
            ReadTimes();
        }
        gFileSelectUpdateFuncs[menu->menuMode](&menu->state);
        if (menu->menuMode == FS_MENU_MODE_SELECT && menu->selectMode == SM_FADE_OUT) {
            menu->screenFillAlpha -= 22; // the 3DS fade takes twice as long
        }
    }
    if (menu->configMode == CM_NAME_ENTRY) {
        // The N64 page reads the keys while it draws, so it draws to a list that nobody shows
        OPEN_DISPS(menu->state.gfxCtx);
        Gfx* gfx = POLY_OPA_DISP;
        FileSelect_DrawNameEntry(&menu->state);
        POLY_OPA_DISP = gfx;
        CLOSE_DISPS(menu->state.gfxCtx);
    }
    FrameInterpolation_StartRecord();
    DrawMenu(menu);
    FrameInterpolation_StopRecord();
    return true;
}

static void RegisterFileMenu3DS() {
    GameInteractor::Instance->RegisterGameHook<GameInteractor::OnFileSelectSaveLoad>(
        [](s16 file, bool isOwlSave, SaveContext* saveContext) {
            sSaves[file + (isOwlSave ? FILE_NUM_OWL_SAVE_OFFSET : 0)] = saveContext->save;
        });
}

static RegisterShipInitFunc initFunc(RegisterFileMenu3DS);
