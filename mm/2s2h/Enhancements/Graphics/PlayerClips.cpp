#include <cstring>
#include <memory>
#include <string>
#include <string_view>
#include <unordered_map>

#include <ship/Context.h>
#include <ship/resource/ResourceManager.h>
#include <ship/resource/archive/ArchiveManager.h>

#include "NativeSkeleton.h"

extern "C" {
#include "functions.h"
#include "macros.h"
#include "variables.h"
extern Gfx* gPlayerLeftHandClosedDLs[2 * PLAYER_FORM_MAX];
extern Gfx* gPlayerLeftHandBottleDLs[2 * PLAYER_FORM_MAX];
extern Gfx* gPlayerRightHandClosedDLs[2 * PLAYER_FORM_MAX];
extern Gfx* gPlayerRightHandOpenDLs[2 * PLAYER_FORM_MAX];
bool ResourceMgr_IsAltAssetsEnabled();
}

// File: "LK3D", f32 lift, number of clips, then the clips. Clip data is a root place and 21 limb turns per frame, with
// the clip name and the frame count of the N64.
#define FRAME_VECS 22

struct PlayerClip {
    char name[56];
    u32 frames, data;
};
struct PlayerClips {
    std::shared_ptr<Ship::IResource> file;
    const u8* base;
    f32 lift;
    std::unordered_map<std::string_view, const PlayerClip*> clips;
};

static const PlayerClips* LoadClips(const Player* player) {
    static const char* const sNames[] = { "fd", "goron", "zora", "deku", "human", "kafei" };
    static std::unique_ptr<PlayerClips> sClips[ARRAY_COUNT(sNames)];
    static bool sTried[ARRAY_COUNT(sNames)];
    s32 form = player->actor.id == ACTOR_EN_TEST3 ? 5 : player->transformation;

    if (!ResourceMgr_IsAltAssetsEnabled()) {
        return nullptr;
    }
    if (sTried[form]) {
        return sClips[form].get();
    }
    sTried[form] = true;

    std::string path = std::string("mm3d/player/") + sNames[form];
    auto resources = Ship::Context::GetRawInstance()->GetResourceManager();
    if (!resources->GetArchiveManager()->HasFile(path)) {
        return nullptr;
    }
    auto file = resources->LoadResource(path);
    const u8* base = file ? (const u8*)file->GetRawPointer() : nullptr;
    if (base == nullptr || memcmp(base, "LK3D", 4) != 0) {
        return nullptr;
    }
    auto& result = sClips[form] = std::make_unique<PlayerClips>();
    result->file = file;
    result->base = base;
    result->lift = *(const f32*)(base + 4);
    const PlayerClip* clip = (const PlayerClip*)(base + 12);
    for (u32 i = 0; i < *(const u32*)(base + 8); i++) {
        result->clips[clip[i].name] = &clip[i];
    }
    return result.get();
}

// Other actors play player animations too, on skeletons of their own
static Player* FindOwner(PlayState* play, const Vec3s* frameTable) {
    for (s32 category : { ACTORCAT_PLAYER, ACTORCAT_NPC }) {
        for (Actor* actor = play->actorCtx.actorLists[category].first; actor != nullptr; actor = actor->next) {
            if ((actor->id == ACTOR_PLAYER || actor->id == ACTOR_EN_TEST3) && (const void*)frameTable >= actor &&
                (const void*)frameTable < (Player*)actor + 1) {
                return (Player*)actor;
            }
        }
    }
    return nullptr;
}

void PlayerClips_LoadFrame(PlayState* play, const char* animation, const Vec3s* n64Data, s32 frame, Vec3s* frameTable) {
    static const std::string_view sPrefix = "__OTR__objects/gameplay_keep/gPlayerAnim_";
    Player* player = FindOwner(play, frameTable);
    const PlayerClips* clips = player != nullptr ? LoadClips(player) : nullptr;

    if (clips == nullptr || strncmp(animation, sPrefix.data(), sPrefix.size()) != 0) {
        return;
    }
    auto it = clips->clips.find(animation + sPrefix.size());
    if (it == clips->clips.end() || frame >= (s32)it->second->frames) {
        return;
    }
    s32 last = it->second->frames - 1;
    const Vec3s* data = (const Vec3s*)(clips->base + it->second->data);
    memcpy(frameTable, data + frame * FRAME_VECS, FRAME_VECS * sizeof(Vec3s));

    // An animation that moves the actor travels as far as the N64 one
    if (frameTable == player->skelAnime.jointTable && last > 0) {
        u8 flags = player->skelAnime.movementFlags;
        const Vec3s* end = data + last * FRAME_VECS;
        const Vec3s* n64End = (const Vec3s*)((const u8*)n64Data + last * (FRAME_VECS * sizeof(Vec3s) + sizeof(s16)));
        f32 done = (f32)frame / last;

        if (flags & (ANIM_FLAG_1 | ANIM_FLAG_ENABLE_MOVEMENT)) {
            frameTable->x += (s16)(done * ((n64End->x - n64Data->x) - (end->x - data->x)));
            frameTable->z += (s16)(done * ((n64End->z - n64Data->z) - (end->z - data->z)));
        }
        if (flags & ANIM_FLAG_UPDATE_Y) {
            frameTable->y += (s16)(done * ((n64End->y - n64Data->y) - (end->y - data->y)));
        }
    }
}

f32 PlayerClips_GetLift(Actor* actor) {
    const PlayerClips* clips = LoadClips((Player*)actor);
    return clips != nullptr ? clips->lift : 0.0f;
}

// The 3DS body has shapes that the N64 game has no list for, like the fist of the Fierce Deity
static Gfx* FindPart(const Player* player, const char* name) {
    static const char* const sObjects[] = { "boy", "goron", "zora", "nuts", "child" };
    static std::unordered_map<std::string, std::string> sParts;

    if (!ResourceMgr_IsAltAssetsEnabled() || player->actor.id != ACTOR_PLAYER) {
        return nullptr;
    }
    std::string path = std::string("objects/object_link_") + sObjects[player->transformation] + "/mm3d_" + name;
    auto [part, isNew] = sParts.try_emplace(path);
    if (isNew && Ship::Context::GetRawInstance()->GetResourceManager()->GetArchiveManager()->HasFile(path)) {
        part->second = "__OTR__" + path;
    }
    return part->second.empty() ? nullptr : (Gfx*)part->second.c_str();
}

Gfx* PlayerParts_Hand(Player* player, Gfx** lists, Gfx* dList, s32 fromAnimation) {
    const char* name = nullptr;
    auto isIn = [lists](Gfx** table) { return lists >= table && lists < table + 2 * PLAYER_FORM_MAX; };

    if (isIn(gPlayerLeftHandClosedDLs)) {
        name = "left_closed";
    } else if (isIn(gPlayerLeftHandBottleDLs)) {
        name = "left_bottle";
    } else if (isIn(gPlayerRightHandClosedDLs)) {
        name = "right_closed";
    } else if (fromAnimation && isIn(gPlayerRightHandOpenDLs)) {
        name = "right_open";
    }
    Gfx* part = name != nullptr ? FindPart(player, name) : nullptr;
    return part != nullptr ? part : dList;
}

// The whole arm is one shape and hangs on the hand
Gfx* PlayerParts_FirstPersonArm(Player* player, s32 limbIndex, Gfx* dList) {
    bool isLeft = limbIndex == PLAYER_LIMB_LEFT_FOREARM || limbIndex == PLAYER_LIMB_LEFT_HAND;
    Gfx* part = FindPart(player, isLeft                             ? "first_left"
                                 : Player_IsHoldingHookshot(player) ? "first_hookshot"
                                                                    : "first_right");
    if (part == nullptr) {
        return dList;
    }
    return limbIndex == PLAYER_LIMB_LEFT_HAND || limbIndex == PLAYER_LIMB_RIGHT_HAND ? part : nullptr;
}

const MtxF* PlayerParts_GetBowString(Player* player) {
    static std::shared_ptr<Ship::IResource> sFile;

    if (FindPart(player, "first_right") == nullptr) {
        return nullptr;
    }
    if (sFile == nullptr) {
        sFile = Ship::Context::GetRawInstance()->GetResourceManager()->LoadResource("mm3d/player/bowstring");
    }
    return sFile != nullptr ? (const MtxF*)sFile->GetRawPointer() : nullptr;
}
