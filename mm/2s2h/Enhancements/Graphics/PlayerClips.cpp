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

// File: header, limbs, clips. The clips have the names and frame counts of the N64
#define N64_FRAME_SIZE (PLAYER_ANIM_LIMB_MAX * sizeof(Vec3s) + sizeof(s16))
#define LIMB_COUNT (PLAYER_LIMB_MAX - 1)

struct PlayerFile {
    char magic[4]; // LK3E
    f32 lift;
    PlayerLegs legs;
    u32 numClips;
    struct {
        Vec3s jointPos;
        u8 child, sibling;
    } limbs[LIMB_COUNT];
};

struct PlayerClip {
    char name[52];
    u32 ownLength; // a loop that runs at its own length
    u32 frames, data;
};
struct PlayerClips {
    std::shared_ptr<Ship::IResource> file;
    const PlayerFile* base;
    LodLimb limbs[LIMB_COUNT];
    void* skeleton[LIMB_COUNT];
    std::unordered_map<std::string_view, const PlayerClip*> clips;
};

static PlayerClips* LoadClips(const Player* player) {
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
    const PlayerFile* base = file ? (const PlayerFile*)file->GetRawPointer() : nullptr;
    if (base == nullptr || memcmp(base->magic, "LK3E", 4) != 0) {
        return nullptr;
    }
    auto& result = sClips[form] = std::make_unique<PlayerClips>();
    result->file = file;
    result->base = base;
    for (s32 i = 0; i < LIMB_COUNT; i++) {
        result->limbs[i] = { base->limbs[i].jointPos, base->limbs[i].child, base->limbs[i].sibling };
        result->skeleton[i] = &result->limbs[i];
    }
    const PlayerClip* clip = (const PlayerClip*)(base + 1);
    for (u32 i = 0; i < base->numClips; i++) {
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
    if (it == clips->clips.end()) {
        return;
    }
    const PlayerAnimationFrame* data = (const PlayerAnimationFrame*)((const u8*)clips->base + it->second->data);
    if (it->second->ownLength) {
        memcpy(frameTable, &data[play->gameplayFrames % it->second->frames], sizeof(*data));
        return;
    }
    if (frame >= (s32)it->second->frames) {
        return;
    }
    s32 last = it->second->frames - 1;
    memcpy(frameTable, &data[frame], sizeof(*data));

    // An animation that moves the actor travels as far as the N64 one
    if (frameTable == player->skelAnime.jointTable && last > 0) {
        u8 flags = player->skelAnime.movementFlags;
        const Vec3s* start = data->frameTable;
        const Vec3s* end = data[last].frameTable;
        const Vec3s* n64End = (const Vec3s*)((const u8*)n64Data + last * N64_FRAME_SIZE);
        f32 done = (f32)frame / last;

        if (flags & (ANIM_FLAG_1 | ANIM_FLAG_ENABLE_MOVEMENT)) {
            frameTable->x += (s16)(done * ((n64End->x - n64Data->x) - (end->x - start->x)));
            frameTable->z += (s16)(done * ((n64End->z - n64Data->z) - (end->z - start->z)));
        }
        if (flags & ANIM_FLAG_UPDATE_Y) {
            frameTable->y += (s16)(done * ((n64End->y - n64Data->y) - (end->y - start->y)));
        }
    }
}

s32 PlayerClips_Blend(s32 count, Vec3s* out, const Vec3s* from, const Vec3s* to, f32 weight) {
    Player* player = count == PLAYER_LIMB_MAX && gPlayState != nullptr ? FindOwner(gPlayState, out) : nullptr;

    if (player == nullptr || LoadClips(player) == nullptr) {
        return false;
    }
    // The first entry is a position
    out->x = from->x + (s16)((to->x - from->x) * weight);
    out->y = from->y + (s16)((to->y - from->y) * weight);
    out->z = from->z + (s16)((to->z - from->z) * weight);
    for (s32 i = 1; i < count; i++) {
        NativeSkel_BlendRot(&out[i], &from[i], &to[i], weight);
    }
    return true;
}

f32 PlayerClips_GetLift(Actor* actor) {
    const PlayerClips* clips = LoadClips((Player*)actor);
    return clips != nullptr ? clips->base->lift : 0.0f;
}

const PlayerLegs* PlayerClips_GetLegs(Actor* actor) {
    const PlayerClips* clips = LoadClips((Player*)actor);
    return clips != nullptr ? &clips->base->legs : nullptr;
}

void** PlayerClips_GetSkeleton(Actor* actor, void** skeleton) {
    PlayerClips* clips = LoadClips((Player*)actor);
    if (clips == nullptr) {
        return skeleton;
    }
    for (s32 i = 0; i < PLAYER_ANIM_LIMB_MAX - 1; i++) {
        const LodLimb* limb = (const LodLimb*)Lib_SegmentedToVirtual(skeleton[i]);
        clips->limbs[i].dLists[0] = limb->dLists[0];
        clips->limbs[i].dLists[1] = limb->dLists[1];
    }
    return clips->skeleton;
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
