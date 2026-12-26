// The Sheikah Stone of the 3DS game: hints for the current save as short movies and photos. nbconv.py and hintconv.py
// write the data

#include <algorithm>
#include <string>
#include <vector>

#include <libultraship/bridge.h>
#include <ship/Context.h>
#include <ship/resource/ResourceManager.h>
#include <ship/resource/type/Blob.h>
#include "2s2h/Enhancements/FrameInterpolation/FrameInterpolation.h"
#include "2s2h/GameInteractor/GameInteractor.h"
#include "2s2h/ShipInit.hpp"
#include "HintMovie.h"
#include "NotebookGroups.h"
#include "Page3DS.h"

extern "C" {
#include "functions.h"
#include "macros.h"
#include "variables.h"
#include "Graphics.h"
extern PlayState* gPlayState;
extern ActorOverlay gActorOverlayTable[ACTOR_ID_MAX];
}

struct Condition {
    u16 type; // a scene, or one of the kinds below
    u8 a, bit;
};
struct Hint {
    u8 category, order;
    u16 movie, title, pad;
    Condition start, end;
};

enum { IS_EVENT = 1000, IS_ITEM, IS_OWN, IS_MAGIC, IS_QUEST = 1006 };
enum { FIRST_DAYS, HEARTS, FAIRIES, SWAMP, FINAL = 11, NUM_CATEGORIES };
enum { NUM_HINTS = 200, CHOSEN = NUM_HINTS };
enum { OPEN = 1, SEEN = 2, DONE = 4 };

static bool IsOn() {
    return CVarGetInteger("gEnhancements.Graphics.3DSSheikahStone", 1) && LoadPages();
}

static const Hint& GetHint(s32 i) {
    return ((const Hint*)GetPart(PART_HINTS))[i];
}

// One byte for each hint, and then the region that the page opens with
static u8* States() {
    return gSaveContext.save.shipSaveInfo.hints;
}

// Which hints the save opens

static s8 sRoom, sLastRoom;
static bool sSawGibdoText;

static bool IsIn(s32 scene, s32 room) {
    return gPlayState->sceneId == scene && sRoom == room;
}

static bool HasSwitches(s32 scene, s32 first, s32 last) {
    bool has = gPlayState->sceneId == scene;
    for (s32 i = first; has && i <= last; i++) {
        has = Flags_GetSwitch(gPlayState, i);
    }
    return has;
}

static bool SceneFlag(s32 scene, s32 kind, s32 bit) {
    scene = Play_GetOriginalSceneId(scene);
    const CycleSceneFlags& cycle = gSaveContext.cycleSceneFlags[scene];
    const PermanentSceneFlags& saved = gSaveContext.save.saveInfo.permanentSceneFlags[scene];
    const ActorContextSceneFlags& live = gPlayState->actorCtx.sceneFlags;
    bool isHere = Play_GetOriginalSceneId(gPlayState->sceneId) == scene;
    u32 flags = 0;
    switch (kind) {
        case 0:
            flags = cycle.chest | saved.chest | (isHere ? live.chest : 0);
            break;
        case 1:
            flags = cycle.switch0 | saved.switch0 | (isHere ? live.switches[0] : 0);
            break;
        case 2:
            flags = cycle.switch1 | saved.switch1 | (isHere ? live.switches[1] : 0);
            break;
        case 3:
            flags = cycle.clearedRoom | saved.clearedRoom | (isHere ? live.clearedRoom : 0);
            break;
        case 4:
            flags = cycle.collectible | saved.collectible | (isHere ? live.collectible[0] : 0);
            break;
        case 6: // visited rooms
            flags = saved.rooms | (isHere && sRoom >= 0 ? 1 << sRoom : 0);
            break;
    }
    return flags & (1 << bit);
}

static Actor* FindActor(s32 category, s32 id) {
    Actor* actor = gPlayState->actorCtx.actorLists[category].first;
    while (actor != NULL && actor->id != id) {
        actor = actor->next;
    }
    return actor;
}

// The moments that the 3DS game marks itself, because no other flag has them
static bool OwnFlag(s32 word, s32 bit) {
    if (word > 0) {
        return IsIn(word == 1 ? SCENE_INISIE_N : SCENE_INISIE_R, bit);
    }
    s32 region = gSaveContext.save.entrance >> 9;
    f32 height = GET_PLAYER(gPlayState)->actor.world.pos.y;
    switch (bit) {
        case 0:
            return region == ENTR_SCENE_TERMINA_FIELD && CHECK_QUEST_ITEM(QUEST_REMAINS_ODOLWA);
        case 1:
            return region == ENTR_SCENE_TERMINA_FIELD && CHECK_QUEST_ITEM(QUEST_REMAINS_GOHT);
        case 2:
            return region == ENTR_SCENE_ROAD_TO_IKANA && CHECK_QUEST_ITEM(QUEST_REMAINS_GYORG);
        case 4:
            return INV_CONTENT(ITEM_MAGIC_BEANS) == ITEM_MAGIC_BEANS;
        case 5:
            return IsIn(SCENE_22DEKUCITY, 1) && sLastRoom == 0 && height >= 250;
        case 6:
            return HasSwitches(SCENE_SINKAI, 0xA, 0xC);
        case 7:
            return HasSwitches(SCENE_SEA, 0x33, 0x36);
        case 8:
            return sSawGibdoText;
        case 9:
            return IsIn(SCENE_INISIE_R, 1) && Flags_GetTreasure(gPlayState, 5);
        case 10:
            return IsIn(SCENE_INISIE_R, 0xB);
        case 11:
            for (Actor* door = gPlayState->actorCtx.actorLists[ACTORCAT_BG].first; door != NULL; door = door->next) {
                s32 first = door->params & 0x7F;
                if (door->id == ACTOR_BG_IKANA_SHUTTER && door->xzDistToPlayer < 80 &&
                    HasSwitches(SCENE_INISIE_N, first, first + 3)) {
                    return true;
                }
            }
            return false;
        case 12:
            return IsIn(SCENE_HAKUGIN, 4) && sLastRoom == 8;
        case 13: {
            Actor* post = FindActor(ACTORCAT_BG, ACTOR_BG_HAKUGIN_POST);
            return post != NULL && Flags_GetSwitch(gPlayState, (post->params >> 8) & 0x7F);
        }
        case 14:
            return IsIn(SCENE_KAIZOKU, 0) && SceneFlag(SCENE_PIRATE, 6, 9);
        case 15:
            return CURRENT_DAY == 3 && CURRENT_TIME < CLOCK_TIME(6, 0) &&
                   (gSaveContext.save.saveInfo.weekEventReg[0x11] & 0x80);
        case 16:
            return IsIn(SCENE_16GORON_HOUSE, 0) && INV_CONTENT(ITEM_MASK_GORON) == ITEM_MASK_GORON;
        default:
            return false;
    }
}

static bool Holds(const Condition& condition) {
    const SaveInfo& save = gSaveContext.save.saveInfo;
    switch (condition.type) {
        case IS_EVENT:
            return save.weekEventReg[condition.a] & (1 << condition.bit);
        case IS_ITEM:
            return std::find(std::begin(save.inventory.items), std::end(save.inventory.items), condition.a) !=
                   std::end(save.inventory.items);
        case IS_OWN:
            return OwnFlag(condition.a, condition.bit);
        case IS_MAGIC:
            return save.playerData.isMagicAcquired;
        case IS_QUEST:
            return CHECK_QUEST_ITEM(condition.a);
        default:
            return SceneFlag(condition.type, condition.a, condition.bit);
    }
}

static void Refresh() {
    static s16 sScene = -1;
    s8 room = gPlayState->roomCtx.curRoom.num;
    if (sScene != gPlayState->sceneId) {
        sScene = gPlayState->sceneId;
        sRoom = sLastRoom = -1;
    }
    if (sRoom != room) {
        sLastRoom = sRoom;
        sRoom = room;
    }
    for (s32 i = 0; i < NUM_HINTS; i++) {
        const Hint& hint = GetHint(i);
        u8& state = States()[i];
        if (!(state & DONE) && Holds(hint.end)) {
            state |= OPEN | DONE;
        }
        if (!(state & OPEN) && Holds(hint.start)) {
            state |= OPEN;
            if (hint.category != HEARTS && hint.category != FAIRIES) {
                States()[CHOSEN] = hint.category;
            }
        }
    }
    sSawGibdoText = false;
}

// The page. The lower 3DS screen is at the right and the text of the upper one at the left

enum { CLOSED, REGIONS, LIST, SHOWN };
static const f32 LOW_X = 400, LOW_Y = PAGE_H - 240;
static const Color PLATE_COLORS[] = { 0xFFB7B7FF, WHITE,      WHITE,      0xCCFFB7FF, 0xCCFFB7FF, 0x9BF9FFFF,
                                      0x9BF9FFFF, 0x649AFFFF, 0x649AFFFF, 0xFFD782FF, 0xFFD782FF, 0xFFB7B7FF };
static const s8 GRID[5][3] = { { 0, 0, 11 }, { 1, 3, 4 }, { 1, 5, 6 }, { 2, 7, 8 }, { 2, 9, 10 } };

static s32 sPage, sFrames, sFade, sOldRate;
static s32 sRow, sCol;
static std::vector<s32> sList;
static s32 sAt;

struct Count {
    s32 open, done, all;
    bool isNew;
};

static Count CountHints(s32 category) {
    Count count = {};
    for (s32 i = 0; i < NUM_HINTS; i++) {
        u8 state = States()[i];
        if (GetHint(i).category == category) {
            count.all++;
            count.open += (state & OPEN) != 0;
            count.done += (state & DONE) != 0;
            count.isNew |= (state & (OPEN | SEEN)) == OPEN;
        }
    }
    return count;
}

static s32 CategoryAt(s32 row, s32 col) {
    s32 category = GRID[row][col];
    return category == FINAL && CountHints(FINAL).open == 0 ? FIRST_DAYS : category;
}

static void GoTo(s32 category) {
    for (s32 i = 0; i < 15; i++) {
        s32 row = i / 3, col = 2 - i % 3; // the first days have their place in the middle
        if (CategoryAt(row, col) == category) {
            sRow = row;
            sCol = col;
        }
        if (category == FIRST_DAYS) {
            sRow = 0;
            sCol = 1;
        }
    }
}

static void OpenPage() {
    s32 category = States()[CHOSEN];
    Count count = CountHints(category);
    GoTo(count.done == count.all ? FIRST_DAYS : category);
    sPage = REGIONS;
    sFade = 0;
    sOldRate = R_UPDATE_RATE;
    R_UPDATE_RATE = 2; // the movies have 30 pictures for each second
}

static void OpenList(s32 category) {
    sList.clear();
    for (s32 i = 0; i < NUM_HINTS; i++) {
        if (GetHint(i).category == category && (States()[i] & OPEN)) {
            sList.push_back(i);
        }
    }
    std::stable_sort(sList.begin(), sList.end(), [](s32 a, s32 b) {
        s32 doneA = States()[a] & DONE, doneB = States()[b] & DONE;
        return doneA != doneB ? doneA < doneB : GetHint(a).order < GetHint(b).order;
    });
    sAt = 0;
    sPage = LIST;
}

static bool OpenHint(s32 i) {
    static const char* const NAMES[] = { "hint", "jh", "jf" };
    const Hint& hint = GetHint(i);
    char path[32];
    snprintf(path, sizeof(path), "mm3d/hints/%s%03d", NAMES[hint.category > FAIRIES ? 0 : hint.category], hint.movie);
    if (!HintMovie_Open(path)) {
        return false;
    }
    States()[i] |= SEEN;
    sPage = SHOWN;
    return true;
}

static bool IsPhoto() {
    s32 category = CategoryAt(sRow, sCol);
    return category == HEARTS || category == FAIRIES;
}

static void DrawNumber(s32 number, f32 x, f32 y, Color color) {
    if (number >= 10) {
        Quad(NUMBERS, x - 10, y, 12, 22, number / 10 % 10 * 12, 30, 12, 22, color);
    }
    Quad(NUMBERS, x, y, 12, 22, number % 10 * 12, 30, 12, 22, color);
}

// White with a dark edge, for a text on a button
static void DrawName(u16 text, f32 x, f32 y) {
    for (s32 i = 0; i < 9; i++) {
        if (i != 4) {
            DrawString(text, x + i % 3 - 1, y + i / 3 - 1, BLACK, true);
        }
    }
    DrawString(text, x, y, WHITE, true);
}

static void DrawText(s32 category, f32 y) {
    const u16* words = (const u16*)GetPart(PART_HINT_WORDS);
    Count count = CountHints(category);
    Quad(PLATE, 47, y, 306, 83, 0, 0, 256, 63);
    std::string numbers =
        std::to_string(count.open) + " " + std::to_string(count.all) + " " + std::to_string(count.done);
    // Without a hint the text of the last region stands for all
    u16 text = words[NUM_CATEGORIES + (count.open > 0 ? category : FINAL)];
    DrawString(text, 200, y + 42 - (CountLines(text) - 1) * 8.5f, WHITE, true, numbers);
}

static void DrawRegions() {
    static const struct {
        s16 x, y, w, h, base, face, textX, numberX, numberY, medalX, medalY;
    } WIDE[] = {
        { 62, 4, 252, 40, NB_HINT_DAYS_BASE, NB_HINT_DAYS, 192, 297, 21, 74, 24 },
        { 6, 48, 52, 68, NB_HINT_HEARTS_BASE, NB_HINT_HEARTS, 0, 41, 93, 13, 96 },
        { 6, 120, 52, 68, NB_HINT_FAIRIES_BASE, NB_HINT_FAIRIES, 0, 42, 165, 13, 168 },
        { 6, 4, 180, 40, NB_HINT_DAYS_SMALL_BASE, NB_HINT_DAYS_SMALL, 97, 169, 21, 12, 24 },
        { 190, 4, 124, 40, NB_HINT_MOON_BASE, NB_HINT_MOON, 252, 297, 21, 200, 24 },
    };
    const u16* names = (const u16*)GetPart(PART_HINT_WORDS);
    bool hasFinal = CountHints(FINAL).open > 0;
    s32 chosen = CategoryAt(sRow, sCol);
    f32 frame[4];
    for (s32 i = 0; i < NUM_CATEGORIES; i++) {
        if (i == FINAL && !hasFinal) {
            continue;
        }
        f32 x = i % 2 ? 62 : 190, y = (i - 1) / 2 * 48.0f, w = 124, h = 44;
        auto button = WIDE[i == FINAL ? 4 : i == FIRST_DAYS && hasFinal ? 3 : std::min<s32>(i, FAIRIES)];
        if (i >= SWAMP && i != FINAL) {
            button = { 0, 0, 0, 0, NB_HINT_REGION_BASE, NB_HINT_REGION, (s16)(x + 62), (s16)(x + 107), (s16)(y + 21),
                       (s16)(x + 10), (s16)(y + 24) };
        } else {
            x = button.x, y = button.y, w = button.w, h = button.h;
        }
        bool isRegion = button.face == NB_HINT_REGION;
        f32 left = LOW_X + (isRegion ? x - 62 : 0), top = LOW_Y + (isRegion ? y - 48 : 0);
        if (i == chosen) {
            frame[0] = LOW_X + x, frame[1] = LOW_Y + y, frame[2] = w, frame[3] = h;
        }
        Count count = CountHints(i);
        DrawGroup(button.base, left, top);
        if (count.open == 0) {
            Quad(HINTS, LOW_X + x + w / 2 - 12, LOW_Y + y + h / 2 - 12, 24, 24, 0, 80, 24, 24);
            continue;
        }
        DrawGroup(button.face, left, top, isRegion ? PLATE_COLORS[i] : WHITE);
        if (button.textX != 0) {
            DrawName(names[i], LOW_X + button.textX, LOW_Y + y + (isRegion ? 22 : 20));
        }
        DrawNumber(count.open, LOW_X + button.numberX, LOW_Y + button.numberY,
                   count.open == count.all ? 0x00FF00FF : WHITE);
        if (count.done == count.all) {
            DrawGroup(NB_HINT_COMPLETE, LOW_X + button.medalX, LOW_Y + button.medalY);
        }
        if (count.isNew) {
            DrawGroup(NB_HINT_NEW, LOW_X + x + 1, LOW_Y + y);
        }
    }
    DrawFrame(frame[0], frame[1], frame[2], frame[3], sFrames);
}

static void DrawList() {
    s32 category = CategoryAt(sRow, sCol), page = sAt / 4, pages = ((s32)sList.size() + 3) / 4;
    f32 x = LOW_X + 6;
    for (s32 i = page * 4; i < std::min<s32>(page * 4 + 4, sList.size()); i++) {
        f32 y = LOW_Y + 6 + i % 4 * 48;
        u8 state = States()[sList[i]];
        DrawGroup(NB_HINT_PLATE_BASE, x, y);
        DrawGroup(NB_HINT_PLATE, x, y, PLATE_COLORS[category]);
        DrawName(GetHint(sList[i]).title, LOW_X + 164, y + 20);
        if (state & DONE) {
            DrawGroup(IsPhoto() ? NB_HINT_GOT : NB_HINT_CLEAR, x, y);
        }
        if (state & SEEN) {
            DrawGroup(NB_HINT_SEEN, x, y);
        } else {
            DrawGroup(NB_HINT_NEW, x + 16, y);
        }
        if (i == sAt) {
            DrawFrame(x, y, 308, 40, sFrames);
        }
    }
    DrawGroup(NB_HINT_PAGE, LOW_X, LOW_Y);
    DrawNumber(page + 1, LOW_X + 142, LOW_Y + 217, WHITE);
    DrawNumber(pages, LOW_X + (pages < 10 ? 165 : 175), LOW_Y + 217, WHITE);
    DrawGroup(NB_HINT_UP_BASE, LOW_X, LOW_Y);
    DrawGroup(NB_HINT_UP, LOW_X, LOW_Y, page > 0 ? WHITE : 0x808080FF);
    DrawGroup(NB_HINT_DOWN_BASE, LOW_X, LOW_Y);
    DrawGroup(NB_HINT_DOWN, LOW_X, LOW_Y, page < pages - 1 ? WHITE : 0x808080FF);
}

// As large as the window allows, with the white frame of the 3DS game around a photo
static void DrawShown(f32 margin) {
    f32 scale = std::min(gPageHeight / 240, PAGE_W / 400.0f + margin / 200);
    f32 x = (PAGE_W - 400 * scale) / 2, y = (gPageHeight - 240 * scale) / 2;
    Fill(-margin, 0, PAGE_W + 2 * margin, gPageHeight + 1, 0x000000FF);
    Quad(MOVIE, x, y, 400 * scale, 240 * scale, 0, 0, 400, 240);
    if (IsPhoto()) {
        static const f32 at[] = { 0, 24, 216 }, high[] = { 24, 192, 24 };
        static const f32 sheet[] = { 192, 216, 232 }, size[] = { 24, 16, 24 };
        for (s32 i = 0; i < 9; i++) {
            s32 col = i % 3, row = i / 3;
            if (i != 4) {
                Quad(POPUP, x + (col == 2 ? 376 : at[col]) * scale, y + at[row] * scale,
                     (col == 1 ? 352 : 24) * scale, high[row] * scale, sheet[col], sheet[row], size[col], size[row]);
            }
        }
    }
}

extern "C" bool HintPage3DS_Draw(GraphicsContext* gfxCtx) {
    if (sPage == CLOSED) {
        return false;
    }
    func_8012CF0C(gfxCtx, true, false, 0, 0, 0);

    OPEN_DISPS(gfxCtx);
    gSPInvalidateTexCache(POLY_OPA_DISP++, (uintptr_t) "__OTR__mm3d/ui/movie");
    f32 margin = BeginPage(POLY_OPA_DISP, sFade * 255 / 15), bottom = gPageHeight + 1;
    if (sPage == SHOWN) {
        DrawShown(margin);
        DrawGroup(NB_RETURN, 0, PAGE_H - 38);
    } else {
        Quad(BG_UP, -margin, 0, LOW_X + margin, bottom, 0, 0, LOW_X + margin, bottom);
        Quad(BG_LOW, LOW_X, 32, 160, bottom - 32, 328, 0, 160, 240);
        Quad(BG_LOW, LOW_X + 160, 32, 160 + margin, bottom - 32, 488, 0, -160, 240);
        DrawText(CategoryAt(sRow, sCol), 177);
        if (sPage == REGIONS) {
            DrawRegions();
            DrawTitle(144, 32, margin);
        } else {
            DrawList();
            DrawTitle(0, IsPhoto() ? 232 : 208, margin, POPUP);
        }
        DrawGroup(NB_RETURN, LOW_X, PAGE_H - 38);
    }
    POLY_OPA_DISP = EndPage();
    CLOSE_DISPS(gfxCtx);
    return true;
}

// Moves to the next other region in this direction
static void MoveRegion(s32 dx, s32 dy) {
    s32 old = CategoryAt(sRow, sCol);
    for (s32 row = sRow + dy, col = sCol + dx; row >= 0 && row < 5 && col >= 0 && col < 3; row += dy, col += dx) {
        if (CategoryAt(row, col) != old) {
            sRow = row;
            sCol = col;
            return;
        }
        if (dx == 0 && dy == 0) {
            return;
        }
    }
}

extern "C" bool HintPage3DS_Update(PlayState* play) {
    static s32 sTimerX, sTimerY;
    if (sPage == CLOSED) {
        return false;
    }
    Input* input = CONTROLLER1(&play->state);
    u16 press = input->press.button;
    s32 dx = StickStep(input->rel.stick_x, input->cur.button, BTN_DLEFT, BTN_DRIGHT, &sTimerX);
    s32 dy = -StickStep(input->rel.stick_y, input->cur.button, BTN_DDOWN, BTN_DUP, &sTimerY);
    s32 old = sPage * 1000 + sRow * 100 + sCol * 10 + sAt;
    sFrames++;
    sFade = std::min(sFade + 1, 15);

    if (sPage == SHOWN) {
        bool isRunning = HintMovie_Next();
        if ((press & BTN_B) || (IsPhoto() ? (press & BTN_A) : !isRunning)) {
            HintMovie_Close();
            Audio_PlaySfx(NA_SE_SY_CANCEL);
            sPage = LIST;
        }
        return true;
    }
    if (press & BTN_B) {
        Audio_PlaySfx(NA_SE_SY_CANCEL);
        sPage--;
        if (sPage == CLOSED) {
            R_UPDATE_RATE = sOldRate;
        }
    } else if (press & BTN_A) {
        bool isOpen;
        if (sPage == REGIONS) {
            isOpen = CountHints(CategoryAt(sRow, sCol)).open > 0;
            if (isOpen) {
                OpenList(CategoryAt(sRow, sCol));
            }
        } else {
            isOpen = OpenHint(sList[sAt]);
        }
        Audio_PlaySfx(isOpen ? NA_SE_SY_DECIDE : NA_SE_SY_ERROR);
    } else {
        if (sPage == REGIONS) {
            MoveRegion(dy == 0 ? dx : 0, dy);
        } else {
            s32 last = (s32)sList.size() - 1, page = sAt / 4 + dx;
            sAt = dx == 0 ? std::clamp(sAt + dy, 0, last) : page >= 0 && page <= last / 4 ? page * 4 : sAt;
        }
        if (old != sPage * 1000 + sRow * 100 + sCol * 10 + sAt) {
            Audio_PlaySfx(NA_SE_SY_CURSOR);
        }
    }
    return true;
}

// The stone in the Clock Tower

enum { STONE_ID = ACTOR_UNSET_13, TEXT_NEW = 0x3FB4, TEXT_SEEN, TEXT_NONE };

static u16 StoneText() {
    bool isOpen = false;
    for (s32 i = 0; i < NUM_HINTS; i++) {
        if ((States()[i] & (OPEN | SEEN | DONE)) == OPEN) {
            return TEXT_NEW;
        }
        isOpen |= (States()[i] & OPEN) != 0;
    }
    return isOpen ? TEXT_SEEN : TEXT_NONE;
}

static void Stone_Init(Actor* actor, PlayState* play) {
    static SurfaceType sSurfaces[] = { { 0x200000, 0x7C2 }, { 0, 0x7D2 } };
    static CollisionHeader sShape = { { -4623, 0, -3788 }, { 4623, 9600, 1760 }, 11, NULL, 13, NULL, sSurfaces };
    static auto sFile = std::static_pointer_cast<Ship::Blob>(
        Ship::Context::GetRawInstance()->GetResourceManager()->LoadResource("mm3d/hints/shape"));
    Actor_SetScale(actor, 0.01f);
    DynaPolyActor_Init((DynaPolyActor*)actor, 0);
    if (sFile != nullptr) {
        sShape.vtxList = (Vec3s*)sFile->Data.data();
        sShape.polyList = (CollisionPoly*)(sFile->Data.data() + 68);
        ((DynaPolyActor*)actor)->bgId = DynaPoly_SetBgActor(play, &play->colCtx.dyna, actor, &sShape);
    }
    Actor_SetFocus(actor, 53.5f);
    actor->focus.pos.x += 11.5f * Math_SinS(actor->shape.rot.y);
    actor->focus.pos.z += 11.5f * Math_CosS(actor->shape.rot.y);
}

static void Stone_Destroy(Actor* actor, PlayState* play) {
    DynaPoly_DeleteBgActor(play, &play->colCtx.dyna, ((DynaPolyActor*)actor)->bgId);
}

static void Stone_Update(Actor* actor, PlayState* play) {
    if (Message_GetState(&play->msgCtx) == TEXT_STATE_CHOICE && play->msgCtx.currentTextId == actor->textId &&
        Message_ShouldAdvance(play)) {
        if (play->msgCtx.choiceIndex == 0) {
            Audio_PlaySfx_MessageDecide();
            OpenPage();
        } else {
            Audio_PlaySfx_MessageCancel();
        }
        Message_CloseTextbox(play);
    }
    if (Actor_TalkOfferAccepted(actor, &play->state)) {
        return;
    }
    if (Message_GetState(&play->msgCtx) == TEXT_STATE_NONE && Player_IsFacingActor(actor, 0x3000, play)) {
        actor->textId = StoneText();
        Actor_OfferTalkExchange(actor, play, 45.5f, 10.0f, PLAYER_IA_NONE);
    }
}

static void Stone_Draw(Actor* actor, PlayState* play) {
    OPEN_DISPS(play->state.gfxCtx);
    Gfx_SetupDL25_Opa(play->state.gfxCtx);
    MATRIX_FINALIZE_AND_LOAD(POLY_OPA_DISP++, play->state.gfxCtx);
    gSPModel(POLY_OPA_DISP++, StoneText() == TEXT_NEW ? "mm3d/hints/stone_new" : "mm3d/hints/stone",
             play->gameplayFrames * 3);
    CLOSE_DISPS(play->state.gfxCtx);
}

static void RegisterHints() {
    static ActorProfile sProfile = {
        STONE_ID,
        ACTORCAT_PROP,
        ACTOR_FLAG_ATTENTION_ENABLED | ACTOR_FLAG_FRIENDLY,
        GAMEPLAY_KEEP,
        sizeof(DynaPolyActor),
        Stone_Init,
        Stone_Destroy,
        Stone_Update,
        Stone_Draw,
    };
    gActorOverlayTable[STONE_ID].profile = &sProfile;

    GameInteractor::Instance->RegisterGameHook<GameInteractor::OnOpenText>(
        [](u16* textId, bool* loadFromMessageTable) { sSawGibdoText |= *textId == 0x1388; });
    GameInteractor::Instance->RegisterGameHook<GameInteractor::OnPlayDestroy>([]() {
        if (sPage != CLOSED) {
            HintMovie_Close();
            sPage = CLOSED;
        }
    });
    GameInteractor::Instance->RegisterGameHook<GameInteractor::OnGameStateUpdate>([]() {
        if (gPlayState == NULL || sPage != CLOSED || gSaveContext.gameMode != GAMEMODE_NORMAL ||
            GET_PLAYER(gPlayState) == NULL || !IsOn()) {
            return;
        }
        Refresh();
        if (IsIn(SCENE_INSIDETOWER, 0) && gPlayState->roomCtx.status == 0 &&
            FindActor(ACTORCAT_PROP, STONE_ID) == NULL) {
            Actor_Spawn(&gPlayState->actorCtx, gPlayState, STONE_ID, 254, -30, 42, 0, -0x4000, 0, 0);
        }
    });
}

static RegisterShipInitFunc initFunc(RegisterHints);
