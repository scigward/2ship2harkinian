#include <algorithm>
#include <cmath>
#include <string>
#include <vector>

#include <libultraship/bridge.h>
#include "2s2h/GameInteractor/GameInteractor.h"
#include "2s2h/ShipInit.hpp"
#include "Page3DS.h"
#include "NotebookGroups.h"

extern "C" {
#include "functions.h"
#include "macros.h"
#include "variables.h"
#include "Graphics.h"
extern PlayState* gPlayState;
}

// The records of the notebook, as nbconv.py writes them
struct Quest {
    u8 onlyLast, count, events[8];
    u16 title;
};
struct Event {
    u8 face, times, startDay[3], endDay[3], start[3][2], end[3][2]; // minute, hour
    u8 items[2], startFlag[2], doneFlag[2], stays, pad;             // register, bit
    u16 title, place, text;
};
struct Slot {
    u8 event, row, time;
};
struct Person {
    u8 face, metFlag[2], count;
    Slot slots[6];
    u16 name, text;
};
struct Rule {
    u8 event, kind, a, bit;
    u16 text, scene;
};
struct Words {
    u16 ongoing, completed, unknown, rules;
};

enum { NUM_QUESTS = 64, NUM_EVENTS = 122, NUM_PEOPLE = 28, QUEST_MARKS = NUM_EVENTS + NUM_PEOPLE };
// Done counts for this cycle only, past for an earlier one
enum { STARTED = 1, DONE = 2, PAST = 4, KNOWN = DONE | PAST };
enum { MARKED = 1, MARKED_PAST = 2, SEEN_START = 4, SEEN_END = 8, STARTED_PAST = 16 };
static const Quest* sQuests;
static const Event* sEvents;
static const Person* sPeople;
static const Rule* sRules;
static const Words* sWords;

static bool Load() {
    if (sWords == nullptr && LoadPages()) {
        sQuests = (const Quest*)GetPart(PART_QUESTS);
        sEvents = (const Event*)GetPart(PART_EVENTS);
        sPeople = (const Person*)GetPart(PART_PEOPLE);
        sRules = (const Rule*)GetPart(PART_RULES);
        sWords = (const Words*)GetPart(PART_WORDS);
    }
    return sWords != nullptr;
}

// What the save knows

static u8* Marks() {
    return gSaveContext.save.shipSaveInfo.notebook;
}

static bool HasFlag(const u8* flag) {
    return flag[0] != 0 && (gSaveContext.save.saveInfo.weekEventReg[flag[0]] & flag[1]);
}

static bool RuleHolds(const Rule& rule) {
    switch (rule.kind) {
        case 0:
            return gSaveContext.save.saveInfo.weekEventReg[rule.a] & rule.bit;
        case 2: {
            u32 chests = gSaveContext.cycleSceneFlags[rule.scene].chest;
            if (gPlayState != NULL && Play_GetOriginalSceneId(gPlayState->sceneId) == rule.scene) {
                chests |= gPlayState->actorCtx.sceneFlags.chest;
            }
            return chests & (1 << rule.a);
        }
        case 3:
            return (gSaveContext.save.saveInfo.unk_EA0 >> (rule.a * 3)) & 7;
        default: // texts leave a mark when they open
            return false;
    }
}

static u8 GetState(s32 index) {
    const Event& event = sEvents[index];
    u8 marks = Marks()[index];
    u8 state = (marks & MARKED) ? STARTED | DONE : (marks & STARTED_PAST) ? STARTED : 0;

    if (HasFlag(event.startFlag)) {
        state |= event.doneFlag[0] == 0 ? STARTED | DONE : STARTED;
    }
    if (HasFlag(event.doneFlag)) {
        state |= STARTED | DONE;
    }
    for (s32 i = 0; i < sWords->rules; i++) {
        if (sRules[i].event == index && RuleHolds(sRules[i])) {
            state |= STARTED | DONE;
        }
    }
    return (marks & MARKED_PAST) ? state | STARTED | PAST : state;
}

static bool IsNew(s32 event, u8 state) {
    return state != 0 && !(Marks()[event] & ((state & KNOWN) ? SEEN_END : SEEN_START));
}

// Drawing. All places are in the units of the 3DS screens: the upper screen is the left
// 400 units of the page and the lower screen the right 320

static const f32 LOW_X = 400.0f, LOW_Y = 90.0f;
static const f32 LIST_X = 212.0f, LIST_Y = 52.0f, LIST_STEP = 38.0f;
static const f32 ROWS_X = 43.0f, ROWS_Y = 58.0f, ROWS_STEP = 40.0f;
static const s32 LIST_ROWS = 9, PEOPLE_ROWS = 8;

static s32 sFrames;

// The frames of the selection fade between two pictures of the sheet
static void DrawCursor(s32 group, f32 x, f32 y, f32 shiftU, f32 shiftV) {
    s32 glow = lroundf(127.5f + 127.5f * cosf(sFrames * (f32)M_PI / 10));
    DrawGroup(group, x, y, 0xFFFFFF00 | (255 - glow));
    DrawGroup(group, x, y, 0xFFFFFF00 | glow, shiftU, shiftV);
}

static void DrawFace(s32 face, f32 x, f32 y, f32 size, Color color = WHITE) {
    f32 u = face < 64 ? face % 16 * 32 : 256 + (face - 64) * 32;
    Quad(ICONS, x, y, size, size, u, face < 64 ? 378 + face / 16 * 32 : 346, 32, 32, color);
}

// Cursor

static bool sOnSchedule = false;
static s32 sQuestAt = 0, sEventAt = NUM_EVENTS, sPersonAt = 0;
static s32 sSlotAt = -1; // -1 is the person
static s32 sListTop = 0, sPeopleTop = 0;
static std::vector<s32> sList; // quests; -1 and -2 are the two headings
static std::vector<s32> sShownPeople;
static u8 sStates[NUM_EVENTS];

static std::vector<s32> EventsOf(s32 quest) {
    std::vector<s32> events;
    for (s32 i = 0; i < sQuests[quest].count; i++) {
        if (sStates[sQuests[quest].events[i]] != 0) {
            events.push_back(sQuests[quest].events[i]);
        }
    }
    return events;
}

// 0 is the start of the first day and 3 the end of the last
static f32 TimeAt(u8 day, const u8* time, bool isEnd) {
    f32 hours = (time[1] + 18) % 24 + time[0] / 60.0f;
    return day - 1 + (isEnd && hours == 0 ? 24 : hours) / 24;
}

static std::vector<Slot> SlotsOf(s32 person) {
    std::vector<Slot> slots;
    for (s32 i = 0; i < sPeople[person].count; i++) {
        const Slot& slot = sPeople[person].slots[i];
        if ((sStates[slot.event] & KNOWN) && sEvents[slot.event].startDay[slot.time - 1] <= 3) {
            slots.push_back(slot);
        }
    }
    std::stable_sort(slots.begin(), slots.end(), [](const Slot& a, const Slot& b) {
        const Event &p = sEvents[a.event], &q = sEvents[b.event];
        return TimeAt(p.startDay[a.time - 1], p.start[a.time - 1], false) <
               TimeAt(q.startDay[b.time - 1], q.start[b.time - 1], false);
    });
    return slots;
}

static bool HasMet(s32 person) {
    const Person& p = sPeople[person];
    return p.metFlag[0] != 0 ? HasFlag(p.metFlag) : !SlotsOf(person).empty();
}

// Finished in this cycle
static bool IsQuestDone(s32 index) {
    const Quest& quest = sQuests[index];
    for (s32 k = quest.onlyLast ? quest.count - 1 : 0; k < quest.count; k++) {
        if (!(GetState(quest.events[k]) & DONE)) {
            return false;
        }
    }
    return quest.count != 0;
}

static void Refresh() {
    for (s32 i = 0; i < NUM_EVENTS; i++) {
        sStates[i] = GetState(i);
    }
    sList.clear();
    for (s32 completed = 0; completed < 2; completed++) {
        bool hasHeading = false;
        for (s32 i = 0; i < NUM_QUESTS; i++) {
            if (EventsOf(i).empty() || (Marks()[QUEST_MARKS + i] || IsQuestDone(i)) != (completed != 0)) {
                continue;
            }
            if (!hasHeading) {
                sList.push_back(-1 - completed);
                hasHeading = true;
            }
            sList.push_back(i);
        }
    }
    sShownPeople.clear();
    for (s32 i = 0; i < NUM_PEOPLE; i++) {
        if (HasMet(i) || !SlotsOf(i).empty()) {
            sShownPeople.push_back(i);
        }
    }
}

// The two views

static void DrawScrollBar(s32 top, s32 shown, s32 all) {
    f32 h = PAGE_H - 36 - 4;
    Quad(MENU, 384, 36, 16, 8, 432, 64, 16, 8);
    Quad(MENU, 384, 44, 16, h - 16, 432, 72, 16, 0);
    Quad(MENU, 384, 36 + h - 8, 16, 8, 432, 72, 16, 8);
    if (all > shown) {
        f32 y = 41 + (h - 10) * top / all, bar = (h - 10) * shown / all;
        Quad(MENU, 388, y, 8, 2, 440, 56, 8, 2);
        Quad(MENU, 388, y + 2, 8, bar - 4, 440, 60, 8, 0);
        Quad(MENU, 388, y + bar - 2, 8, 2, 440, 62, 8, 2);
    }
    if (top > 0) {
        Quad(MENU, 189, 41, 24, 18, 400, 32, 24, 18);
    }
    if (top + shown < all) {
        Quad(MENU, 189, PAGE_H - 18, 24, 18, 376, 32, 24, 18);
    }
}

static void DrawPaper(u16 title, u16 text, u16 place, const u8* items, Color titleColor) {
    DrawGroup(NB_PAPER, LOW_X, LOW_Y);
    DrawString(title, LOW_X + 160, LOW_Y + 90, titleColor, true);
    if (text != 0) {
        DrawString(text, LOW_X + 16, LOW_Y + 138.5f - (CountLines(text) - 1) * 8.5f, BLACK, false);
    }
    if (place != 0) {
        DrawString(place, LOW_X + 160, LOW_Y + 187, BLACK, true);
    }
    for (s32 i = 0; items != NULL && i < 2; i++) {
        if (items[i] != 0 && items[i] != 255) {
            DrawIcon(items[i], LOW_X + 267 - 40 * i, LOW_Y + 110);
        }
    }
}

static void DrawEventPaper(s32 index) {
    const Event& event = sEvents[index];
    if (sStates[index] & KNOWN) {
        DrawPaper(event.title, event.text, event.place, event.items, BLUE);
    } else {
        DrawPaper(sWords->unknown, 0, 0, NULL, BLACK);
    }
}

static s32 FaceOf(s32 event) {
    return (sStates[event] & KNOWN) ? sEvents[event].face : 70;
}

static void DrawNotes() {
    DrawGroup(NB_SLIDE_PAD, 0, 60);
    bool blue = false;
    for (s32 i = 0; i < (s32)sList.size() && i < sListTop + LIST_ROWS; i++) {
        blue = sList[i] < 0 ? sList[i] == -2 : blue;
        if (i < sListTop) {
            continue;
        }
        f32 y = LIST_Y + LIST_STEP * (i - sListTop);
        if (sList[i] < 0) {
            DrawGroup(NB_CATEGORY, LIST_X, y + 2, blue ? RGBA(15, 83, 165, 255) : RGBA(139, 13, 9, 255));
            DrawGroup(NB_CATEGORY_LIGHT, LIST_X, y + 2);
            DrawString(blue ? sWords->completed : sWords->ongoing, LIST_X, y + 2, WHITE, true);
            continue;
        }
        Fill(40, y - 21, 344, LIST_STEP, blue ? RGBA(4, 88, 189, 110) : RGBA(163, 2, 3, 110));
        std::vector<s32> events = EventsOf(sList[i]);
        bool isSelected = i == sQuestAt, isNew = false;
        s32 started = 0, known = 0;
        for (s32 event : events) {
            isNew = isNew || IsNew(event, sStates[event]);
            known |= sStates[event] & KNOWN;
            started += (sStates[event] & STARTED) ? 1 : 0;
        }
        DrawGroup(isSelected ? NB_PLATE_SELECTED : NB_PLATE, LIST_X, y);
        DrawFace(FaceOf(events.back()), LIST_X + (isSelected ? 118 : 122), y - 16, 32, isSelected ? WHITE : DIM);
        DrawString(known ? sQuests[sList[i]].title : sWords->unknown, LIST_X - (isSelected ? 18 : 2), y, isSelected ? BLACK : 0x3C3A32FF, true,
                   started > 0 ? std::to_string(started) : "");
        if (isSelected) {
            DrawCursor(NB_PLATE_CURSOR, LIST_X, y, 0, 56);
        }
        if (isNew) {
            DrawGroup(NB_PLATE_NEW, LIST_X + (isSelected ? 2 : 25), y);
        }
    }
    DrawScrollBar(sListTop, LIST_ROWS, sList.size());
    if (sList.empty()) {
        DrawPaper(sWords->unknown, 0, 0, NULL, BLACK);
        return;
    }

    std::vector<s32> events = EventsOf(sList[sQuestAt]);
    s32 count = events.size();
    f32 step = count == 2 ? 52 : std::min(62.0f, 276.0f / std::max(count - 1, 1));
    DrawGroup(NB_LINE, LOW_X, LOW_Y);
    for (s32 i = 0; i < count; i++) {
        f32 x = LOW_X + 160 + (i - (count - 1) / 2.0f) * step, y = LOW_Y + 35;
        u8 state = sStates[events[i]];
        // Bright with a blue frame when it is done in this cycle, otherwise dark with a gray one
        DrawFace(FaceOf(events[i]), x - 16, y - 15, 32, (state & DONE) ? WHITE : 0x646464FF);
        Quad(QUESTS, x - 19, y - 18, 42, 42, (state & DONE) ? 116 : 72, 0, 42, 42);
        if (i == sEventAt) {
            DrawCursor(NB_EVENT_CURSOR, x, y, 24, 0);
            if (sEvents[events[i]].times != 0 && (state & KNOWN)) {
                Quad(PARTS, x - 8, y + 22, 16, 16, 112, 0, 16, 16);
            }
            if (i > 0) {
                DrawGroup(NB_EVENT_LEFT, x, y);
            }
            if (i < count - 1) {
                DrawGroup(NB_EVENT_RIGHT, x, y);
            }
        }
        if (sEvents[events[i]].times != 0) {
            Quad(QUESTS, x - 23, y - 28, 21, 21, 488, 64, 21, 21);
        }
    }
    DrawEventPaper(events[sEventAt]);
}

// One time on the calendar: 1 is blue and 2 red
static void DrawBlock(f32 x0, f32 x1, f32 y, bool isBig) {
    f32 w = x1 - x0, cap = std::min(isBig ? 8.0f : 6.0f, w / 2), h = isBig ? 14 : 9;
    f32 u = isBig ? 488 : 472, end = isBig ? 507 : 487, v = 16;
    Quad(SCHEDULE, x0, y, cap, h, u, v, cap, h);
    Quad(SCHEDULE, x0 + cap, y, w - 2 * cap, h, u + 8, v, 0, h);
    Quad(SCHEDULE, x1 - cap, y, cap, h, end - cap, v, cap, h);
}

static void DrawSlots(s32 person, f32 x, f32 y, f32 dayWidth, f32 dayStep, s32 onlyDay) {
    static const f32 sSmallRows[] = { 2, 10, 14.5f, 19, 28 }, sBigRows[] = { 24, 36, 42, 48, 59 };
    std::vector<Slot> slots = SlotsOf(person);
    bool isBig = onlyDay >= 0;
    auto place = [&](f32 time, bool isEnd) {
        s32 day = isEnd ? (s32)std::ceil(time) - 1 : (s32)time;
        // The bars stay inside the frame of the day
        if (isBig) {
            return x + std::clamp((time - onlyDay) * dayWidth, 1.5f, 285.0f);
        }
        return x + day * dayStep + std::clamp((time - day) * dayWidth, 1.5f, 107.0f);
    };
    f32 pointerX = 0, pointerY = 0;
    for (s32 i = 0; i < (s32)slots.size(); i++) {
        const Event& event = sEvents[slots[i].event];
        s32 t = slots[i].time - 1;
        f32 start = TimeAt(event.startDay[t], event.start[t], false);
        f32 end = TimeAt(event.endDay[t], event.end[t], true);
        f32 rowY = y + (isBig ? sBigRows : sSmallRows)[std::clamp(slots[i].row - 1, 0, 4)];
        f32 x1 = place(end, true), x0 = std::min(place(start, false), x1 - (isBig ? 10 : 5));
        for (s32 k = i + 1; k < (s32)slots.size(); k++) {
            if (slots[k].event == slots[i].event) {
                f32 next = place(TimeAt(event.startDay[slots[k].time - 1], event.start[slots[k].time - 1], false), false);
                if (next - x1 > 1) {
                    Quad(SCHEDULE, x1, rowY + (isBig ? 2 : 0), next - x1, 8, 344, 8, std::min(next - x1, 126.0f),
                         8);
                }
                break;
            }
        }
        if (isBig && (end <= onlyDay || start >= onlyDay + 1)) {
            continue;
        }
        DrawBlock(x0, x1, rowY, isBig);
        if (i == sSlotAt && person == sShownPeople[sPersonAt]) {
            pointerX = x1 - 1.5f;
            pointerY = rowY + (isBig ? 5 : 3);
        }
    }
    if (pointerX != 0) {
        Quad(BUTTONS, pointerX, pointerY, 15, 16, 64, 0, 15, 16);
    }
}

static void DrawClock(f32 x, f32 y, const u8* time) {
    s32 hour = time[1] % 12 == 0 ? 12 : time[1] % 12;
    Quad(PARTS, x, y, 16, 16, time[1] >= 6 && time[1] < 18 ? 144 : 160, 48, 16, 16);
    Quad(PARTS, x + 16, y, 16, 16, 96 + hour / 10 * 16, 64, 16, 16);
    Quad(PARTS, x + 32, y, 16, 16, 96 + hour % 10 * 16, 64, 16, 16);
    Quad(PARTS, x + 48, y, 8, 16, 0, 64, 8, 16);
    Quad(PARTS, x + 56, y, 16, 16, 96 + time[0] / 10 * 16, 64, 16, 16);
    Quad(PARTS, x + 72, y, 16, 16, 96 + time[0] % 10 * 16, 64, 16, 16);
}

static void DrawSchedule() {
    s32 count = sShownPeople.size();
    std::vector<Slot> slots = count > 0 ? SlotsOf(sShownPeople[sPersonAt]) : std::vector<Slot>();
    const Slot* slot = sSlotAt >= 0 ? &slots[sSlotAt] : NULL;
    s32 day = slot != NULL ? sEvents[slot->event].startDay[slot->time - 1] - 1 : -1;

    DrawGroup(NB_DAYS, 0, 0);
    for (s32 i = sPeopleTop; i < count && i < sPeopleTop + PEOPLE_ROWS; i++) {
        s32 person = sShownPeople[i];
        f32 y = ROWS_Y + ROWS_STEP * (i - sPeopleTop);
        Color tint = i == sPersonAt ? WHITE : DIM;
        DrawGroup(NB_ROW, ROWS_X, y, tint);
        DrawFace(HasMet(person) ? sPeople[person].face : 70, 5, y + 5, 32, tint);
        DrawSlots(person, ROWS_X, y, 110, 115, -1);
        bool isDone = sPeople[person].count > 0;
        for (s32 k = 0; k < sPeople[person].count; k++) {
            isDone = isDone && (sStates[sPeople[person].slots[k].event] & KNOWN);
        }
        if (isDone) {
            DrawGroup(NB_HAPPY, 0, y);
        }
        if (!(Marks()[NUM_EVENTS + person] & SEEN_START)) {
            DrawGroup(NB_ROW_NEW, 0, y);
        }
    }
    DrawGroup(NB_RULER, 0, PAGE_H - 240);
    if (day >= 0) {
        Quad(SCHEDULE, 61 + 115 * day, PAGE_H - 20, 20, 20, 96, 96, 20, 20);
        Quad(SCHEDULE, 114 + 115 * day, PAGE_H - 19, 20, 20, 96, 116, 20, 20);
    }
    s32 today = std::clamp(CURRENT_DAY, 1, 3) - 1;
    f32 now = 38 + 115 * today + 110 * (f32)(u16)(CURRENT_TIME - CLOCK_TIME(6, 0)) / 0x10000;
    Quad(BUTTONS, now, 54, 16, 7, 64, 20, 16, 7);
    Quad(BUTTONS, now, 61, 16, PAGE_H - 63, 80, 24, 16, 0);
    if (day >= 0) {
        DrawCursor(NB_ROW_CURSOR, 115 * day, ROWS_Y + ROWS_STEP * (sPersonAt - sPeopleTop), 24, 0);
    } else if (count > 0) {
        DrawCursor(NB_EVENT_CURSOR, 21, ROWS_Y + ROWS_STEP * (sPersonAt - sPeopleTop) + 19, 24, 0);
    }
    DrawScrollBar(sPeopleTop, PEOPLE_ROWS, count);

    if (slot != NULL) {
        const Event& event = sEvents[slot->event];
        s32 t = slot->time - 1;
        DrawGroup(NB_PANEL0 + day, LOW_X - 292 * day, LOW_Y);
        DrawSlots(sShownPeople[sPersonAt], LOW_X + 16, LOW_Y, 286, 0, day);
        DrawGroup(NB_TIME, LOW_X, LOW_Y);
        if (event.start[t][1] == 6 && event.start[t][0] == 0 && event.end[t][1] == 6 && event.end[t][0] == 0) {
            Quad(PARTS, LOW_X + 124, LOW_Y + 3, 72, 16, 16, 80, 72, 16);
        } else if (event.start[t][1] == event.end[t][1] && event.start[t][0] == event.end[t][0]) {
            DrawClock(LOW_X + 116, LOW_Y + 3, event.start[t]);
        } else {
            DrawClock(LOW_X + 67, LOW_Y + 3, event.start[t]);
            Quad(PARTS, LOW_X + 154, LOW_Y + 3, 16, 16, 128, 80, 16, 16);
            DrawClock(LOW_X + 169, LOW_Y + 3, event.end[t]);
        }
        DrawEventPaper(slot->event);
    } else if (count > 0) {
        const Person& person = sPeople[sShownPeople[sPersonAt]];
        bool hasMet = HasMet(sShownPeople[sPersonAt]);
        DrawGroup(NB_PORTRAIT, LOW_X + 168, LOW_Y - 7);
        DrawFace(hasMet ? person.face : 70, LOW_X + 144, LOW_Y + 20, 32);
        DrawPaper(hasMet ? person.name : sWords->unknown, hasMet ? person.text : 0, 0, NULL, BLACK);
    } else {
        DrawPaper(sWords->unknown, 0, 0, NULL, BLACK);
    }
}

static bool IsOn() {
    return CVarGetInteger("gEnhancements.Graphics.3DSNotebook", 1) && Load();
}

extern "C" bool Notebook3DS_Draw(GraphicsContext* gfxCtx) {
    if (!IsOn()) {
        return false;
    }
    Refresh();
    func_8012CF0C(gfxCtx, true, false, 0, 0, 0);

    OPEN_DISPS(gfxCtx);
    f32 margin = BeginPage(POLY_OPA_DISP), bottom = gPageHeight + 1;

    Quad(BG_UP, -margin, 0, LOW_X + margin, bottom, 0, 0, LOW_X + margin, bottom);
    Quad(BG_LOW, LOW_X, 32, 160, bottom - 32, 328, 0, 160, 240);
    Quad(BG_LOW, LOW_X + 160, 32, 160 + margin, bottom - 32, 488, 0, -160, 240);
    if (sOnSchedule) {
        DrawSchedule();
    } else {
        DrawNotes();
    }

    DrawTitle(0, sOnSchedule ? 56 : 80, margin);

    DrawGroup(NB_RETURN, LOW_X, PAGE_H - 38);
    DrawGroup(sOnSchedule ? NB_BUTTON_EVENTS : NB_BUTTON_SCHEDULE, LOW_X, PAGE_H - 240);
    Quad(PARTS, LOW_X + 246, PAGE_H - 20, 16, 16, 192, 0, 16, 16);

    POLY_OPA_DISP = EndPage();
    CLOSE_DISPS(gfxCtx);
    return true;
}

// True on the first frame of a push of the stick, and again while it stays there
static s32 StickStep(s8 value, u16 buttons, u16 lessButton, u16 moreButton, s32* timer) {
    s32 step = value < -30 || (buttons & lessButton) ? -1 : value > 30 || (buttons & moreButton) ? 1 : 0;
    if (step == 0) {
        *timer = 0;
        return 0;
    }
    s32 held = (*timer)++;
    return held == 0 || (held >= 10 && held % 3 == 0) ? step : 0;
}

static void OpenSchedule(s32 event) {
    for (s32 i = 0; i < (s32)sShownPeople.size(); i++) {
        std::vector<Slot> slots = SlotsOf(sShownPeople[i]);
        for (s32 k = 0; k < (s32)slots.size(); k++) {
            if (slots[k].event == event) {
                sOnSchedule = true;
                sPersonAt = i;
                sSlotAt = k;
                Audio_PlaySfx(NA_SE_SY_DECIDE);
                return;
            }
        }
    }
    Audio_PlaySfx(NA_SE_SY_ERROR);
}

extern "C" bool Notebook3DS_Update(Input* input) {
    static s32 sTimerX, sTimerY;
    if (!IsOn()) {
        return false;
    }
    Refresh();
    sFrames++;
    u16 press = input->press.button;
    s32 dx = StickStep(input->rel.stick_x, input->cur.button, BTN_DLEFT, BTN_DRIGHT, &sTimerX);
    s32 dy = -StickStep(input->rel.stick_y, input->cur.button, BTN_DDOWN, BTN_DUP, &sTimerY);
    s32 old = sOnSchedule ? sPersonAt * 100 + sSlotAt : sQuestAt * 100 + sEventAt;

    if (press & (BTN_R | BTN_Z)) {
        sOnSchedule = !sOnSchedule;
        Audio_PlaySfx(NA_SE_SY_DECIDE);
    } else if (sOnSchedule) {
        sPersonAt += dy;
        sSlotAt = dy != 0 ? -1 : sSlotAt + dx;
    } else {
        sQuestAt += dy;
        if (dy < 0 && sQuestAt > 0 && sList[sQuestAt] < 0) {
            sQuestAt--;
        }
        sEventAt = dy != 0 ? NUM_EVENTS : sEventAt + dx; // a quest opens at its last entry
    }

    // The heading of a part is not a place to stop
    s32 last = (s32)sList.size() - 1;
    sQuestAt = std::clamp(sQuestAt, 0, std::max(last, 0));
    if (last >= 0) {
        sQuestAt += sList[sQuestAt] < 0 ? 1 : 0;
        std::vector<s32> events = EventsOf(sList[sQuestAt]);
        sEventAt = std::clamp(sEventAt, 0, (s32)events.size() - 1);
        if (!sOnSchedule) {
            Marks()[events[sEventAt]] |= (sStates[events[sEventAt]] & KNOWN) ? SEEN_END : SEEN_START;
        }
        sListTop = std::clamp(sListTop, std::max(sQuestAt - LIST_ROWS + 1, 0), std::max(sQuestAt - 1, 0));
    }
    s32 lastPerson = (s32)sShownPeople.size() - 1;
    sPersonAt = std::clamp(sPersonAt, 0, std::max(lastPerson, 0));
    s32 slotCount = lastPerson >= 0 ? (s32)SlotsOf(sShownPeople[sPersonAt]).size() : 0;
    sSlotAt = std::clamp(sSlotAt, -1, slotCount - 1);
    sPeopleTop = std::clamp(sPeopleTop, std::max(sPersonAt - PEOPLE_ROWS + 1, 0), sPersonAt);
    if (sOnSchedule && lastPerson >= 0) {
        Marks()[NUM_EVENTS + sShownPeople[sPersonAt]] |= SEEN_START;
    }

    if (old != (sOnSchedule ? sPersonAt * 100 + sSlotAt : sQuestAt * 100 + sEventAt) && !(press & (BTN_R | BTN_Z))) {
        Audio_PlaySfx(NA_SE_SY_CURSOR);
    }
    if ((press & BTN_A) && !sOnSchedule && last >= 0) {
        OpenSchedule(EventsOf(sList[sQuestAt])[sEventAt]);
    }
    return true;
}

static void RegisterNotebook() {
    GameInteractor::Instance->RegisterGameHook<GameInteractor::OnOpenText>([](u16* textId, bool* loadFromMessageTable) {
        if (gPlayState == NULL || !Load()) {
            return;
        }
        for (s32 i = 0; i < sWords->rules; i++) {
            const Rule& rule = sRules[i];
            if (rule.kind == 1 && rule.text == *textId && (rule.a == 0 || rule.a == CURRENT_DAY) &&
                (rule.scene == 0xFFFF || rule.scene == Play_GetOriginalSceneId(gPlayState->sceneId))) {
                Marks()[rule.event] |= MARKED;
            }
        }
    });
    // The flags of the cycle go away after this, so the marks keep what the notebook knows.
    // A few entries, for example the bomb bags, stay done for good
    GameInteractor::Instance->RegisterGameHook<GameInteractor::BeforeEndOfCycleSave>([]() {
        if (!Load()) {
            return;
        }
        for (s32 i = 0; i < NUM_QUESTS; i++) {
            Marks()[QUEST_MARKS + i] |= IsQuestDone(i);
        }
        for (s32 i = 0; i < NUM_EVENTS; i++) {
            u8 state = GetState(i), past = (state & STARTED) ? STARTED_PAST : 0;
            if (state & DONE) {
                past |= sEvents[i].stays ? MARKED_PAST | MARKED : MARKED_PAST;
            }
            Marks()[i] = (Marks()[i] & ~MARKED) | past;
        }
    });
}

static RegisterShipInitFunc initFunc(RegisterNotebook);
