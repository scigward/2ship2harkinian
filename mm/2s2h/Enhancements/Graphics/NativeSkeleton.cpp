#include <cmath>
#include <cstring>
#include <memory>
#include <string>
#include <unordered_map>
#include <vector>

#include <ship/Context.h>
#include <ship/resource/ResourceManager.h>
#include <ship/resource/archive/ArchiveManager.h>

#include "NativeSkeleton.h"

extern "C" {
#include "functions.h"
#include "macros.h"
#include "variables.h"
bool ResourceMgr_IsAltAssetsEnabled();
int ResourceMgr_OTRSigCheck(char* imgData);
}

// Model file: "SK3D", number of bones, limbs, groups and clips, 0, then s32 parent[bones] and the tables below.
// Clip data is one Key per bone per frame.
struct NativeLimb {
    s32 bone, parent;
    f32 turn[3][3]; // from the 3DS bone frame to the N64 limb frame
};
struct NativeGroup {
    s32 limb; // hidden together with this limb, or -1
    char path[128];
};
struct NativeClip {
    char anim[128];
    u32 frames, groups, data;
};
struct NativeKey {
    s16 q[4], t[3];
};
struct NativeJoint {
    f32 q[4], t[3];
};

struct NativeModel {
    std::shared_ptr<Ship::IResource> file;
    const u8* base;
    u32 bones, limbs, groups, clips;
    const s32* parent;
    const NativeLimb* limb;
    const NativeGroup* group;
    const NativeClip* clip;
};

struct NativeInstance {
    SkelAnime* anime;
    std::shared_ptr<NativeModel> model;
    const void* animation = nullptr;
    const NativeClip* clip = nullptr;
    f32 morphWeight = 0.0f;
    std::vector<NativeJoint> pose, morphFrom;
};

struct NativeDraw {
    NativeInstance* inst;
    const NativeModel* model;
    Mtx* mtx;
    Gfx* list;
    MtxF base;
    std::vector<MtxF> world;
    std::vector<bool> done, hidden;
    // the limb between NativeSkel_PreLimb and NativeSkel_Limb
    MtxF parent;
    Vec3f pos;
    Vec3s rot;
};

static std::unordered_map<const Vec3s*, NativeInstance> sInstances;
static std::vector<std::unique_ptr<NativeDraw>> sDraws; // null for a skeleton without a 3DS model

static std::shared_ptr<NativeModel> LoadModel(const std::string& path) {
    static std::unordered_map<std::string, std::shared_ptr<NativeModel>> sModels;
    if (auto it = sModels.find(path); it != sModels.end()) {
        return it->second;
    }

    auto& model = sModels[path];
    auto resources = Ship::Context::GetRawInstance()->GetResourceManager();
    if (!resources->GetArchiveManager()->HasFile(path)) {
        return nullptr;
    }
    auto file = resources->LoadResource(path);
    const u8* base = file ? (const u8*)file->GetRawPointer() : nullptr;
    if (base == nullptr || memcmp(base, "SK3D", 4) != 0) {
        return nullptr;
    }
    const u32* count = (const u32*)(base + 4);
    model = std::make_shared<NativeModel>();
    model->file = file;
    model->base = base;
    model->bones = count[0];
    model->limbs = count[1];
    model->groups = count[2];
    model->clips = count[3];
    model->parent = (const s32*)(base + 24);
    model->limb = (const NativeLimb*)(model->parent + model->bones);
    model->group = (const NativeGroup*)(model->limb + model->limbs);
    model->clip = (const NativeClip*)(model->group + model->groups);
    return model;
}

static void Blend(NativeJoint& a, const NativeJoint& b, f32 weight) {
    f32 dot = 0.0f, length = 0.0f;
    for (s32 i = 0; i < 4; i++) {
        dot += a.q[i] * b.q[i];
    }
    for (s32 i = 0; i < 4; i++) {
        a.q[i] = LERPIMP(a.q[i], dot < 0.0f ? -b.q[i] : b.q[i], weight);
        length += SQ(a.q[i]);
    }
    length = sqrtf(length);
    for (s32 i = 0; i < 4; i++) {
        a.q[i] /= length;
    }
    for (s32 i = 0; i < 3; i++) {
        a.t[i] = LERPIMP(a.t[i], b.t[i], weight);
    }
}

static MtxF JointMtx(const NativeJoint& joint) {
    f32 x = joint.q[0], y = joint.q[1], z = joint.q[2], w = joint.q[3];
    MtxF m = {};
    m.xx = 1.0f - 2.0f * (y * y + z * z);
    m.xy = 2.0f * (x * y - z * w);
    m.xz = 2.0f * (x * z + y * w);
    m.yx = 2.0f * (x * y + z * w);
    m.yy = 1.0f - 2.0f * (x * x + z * z);
    m.yz = 2.0f * (y * z - x * w);
    m.zx = 2.0f * (x * z - y * w);
    m.zy = 2.0f * (y * z + x * w);
    m.zz = 1.0f - 2.0f * (x * x + y * y);
    m.xw = joint.t[0];
    m.yw = joint.t[1];
    m.zw = joint.t[2];
    m.ww = 1.0f;
    return m;
}

static MtxF Mult(MtxF a, MtxF b) {
    MtxF out;
    SkinMatrix_MtxFMtxFMult(&a, &b, &out);
    return out;
}

// The pose at the N64 animation's current frame, with its morph from the last drawn pose
static void UpdatePose(NativeInstance& inst, const NativeClip* clip) {
    const SkelAnime* anime = inst.anime;
    const u32 bones = inst.model->bones;
    const NativeKey* keys = (const NativeKey*)(inst.model->base + clip->data);

    if (anime->morphWeight <= 0.0f) {
        inst.morphFrom.clear();
    } else if (clip != inst.clip || anime->morphWeight > inst.morphWeight) {
        inst.morphFrom = inst.pose;
    }
    inst.morphWeight = anime->morphWeight;
    inst.clip = clip;

    // 3DS clips can be longer: both run from their first to their last frame in the same time
    const f32 n64Last = anime->animLength - 1.0f;
    const f32 last = clip->frames - 1;
    f32 frame = n64Last > 0.0f ? anime->curFrame * last / n64Last : 0.0f;
    u32 from = (u32)CLAMP(frame, 0.0f, last);
    u32 to = MIN(from + 1, clip->frames - 1);
    f32 weight = frame - from;
    if (anime->curFrame > n64Last) { // a loop on its way back to the first frame
        to = 0;
        weight = anime->curFrame - n64Last;
    }
    weight = CLAMP(weight, 0.0f, 1.0f);

    auto joint = [&](u32 f, u32 bone) {
        const NativeKey& key = keys[f * bones + bone];
        NativeJoint out;
        for (s32 i = 0; i < 4; i++) {
            out.q[i] = key.q[i] / 32767.0f;
        }
        for (s32 i = 0; i < 3; i++) {
            out.t[i] = key.t[i];
        }
        return out;
    };
    inst.pose.resize(bones);
    for (u32 b = 0; b < bones; b++) {
        inst.pose[b] = joint(from, b);
        Blend(inst.pose[b], joint(to, b), weight);
        if (!inst.morphFrom.empty()) {
            Blend(inst.pose[b], inst.morphFrom[b], inst.morphWeight);
        }
    }
}

static MtxF& BoneWorld(NativeDraw& draw, s32 bone) {
    if (!draw.done[bone]) {
        s32 parent = draw.model->parent[bone];
        draw.world[bone] = Mult(parent < 0 ? draw.base : BoneWorld(draw, parent), JointMtx(draw.inst->pose[bone]));
        draw.done[bone] = true;
    }
    return draw.world[bone];
}

// The matrix the N64 limb would have if it followed its 3DS bone
static MtxF LimbWorld(NativeDraw& draw, s32 limb) {
    MtxF turn = {};
    turn.ww = 1.0f;
    for (s32 i = 0; i < 3; i++) {
        for (s32 j = 0; j < 3; j++) {
            turn.mf[j][i] = draw.model->limb[limb].turn[i][j];
        }
    }
    return Mult(BoneWorld(draw, draw.model->limb[limb].bone), turn);
}

static NativeDraw* CurrentDraw() {
    return sDraws.empty() ? nullptr : sDraws.back().get();
}

void NativeSkel_Register(SkelAnime* skelAnime, const char* skeletonPath) {
    sInstances.erase(skelAnime->jointTable);
    if (!ResourceMgr_OTRSigCheck((char*)skeletonPath)) {
        return;
    }
    if (auto model = LoadModel(std::string("mm3d/") + (skeletonPath + strlen("__OTR__")))) {
        sInstances[skelAnime->jointTable] = { skelAnime, model };
    }
}

void NativeSkel_Begin(PlayState* play, Gfx** gfx, void** skeleton, Vec3s* jointTable) {
    sDraws.push_back(nullptr);
    auto it = sInstances.find(jointTable);
    if (it == sInstances.end() || !ResourceMgr_IsAltAssetsEnabled()) {
        return;
    }
    NativeInstance& inst = it->second;
    const SkelAnime* anime = inst.anime;
    if (anime->jointTable != jointTable || anime->skeleton != skeleton) {
        return;
    }

    const NativeModel& model = *inst.model;
    const NativeClip* clip = inst.animation == anime->animation ? inst.clip : nullptr;
    if (clip == nullptr && ResourceMgr_OTRSigCheck((char*)anime->animation)) {
        for (u32 i = 0; i < model.clips && clip == nullptr; i++) {
            if (strcmp(model.clip[i].anim, (const char*)anime->animation) == 0) {
                clip = &model.clip[i];
            }
        }
    }
    if (clip == nullptr) {
        inst.pose.clear();
        inst.clip = nullptr;
        return;
    }
    inst.animation = anime->animation;
    UpdatePose(inst, clip);

    auto draw = std::make_unique<NativeDraw>();
    draw->inst = &inst;
    draw->model = &model;
    draw->mtx = (Mtx*)GRAPH_ALLOC(play->state.gfxCtx, model.bones * sizeof(Mtx));
    draw->list = (Gfx*)GRAPH_ALLOC(play->state.gfxCtx, (model.groups + 1) * sizeof(Gfx));
    Matrix_Get(&draw->base);
    draw->world.resize(model.bones);
    draw->done.resize(model.bones);
    draw->hidden.resize(model.limbs);

    // both are filled in NativeSkel_End, when the actor's callbacks are known
    gSPSkinMatrices((*gfx)++, draw->mtx, model.bones);
    gSPMatrix((*gfx)++, draw->mtx, G_MTX_NOPUSH | G_MTX_LOAD | G_MTX_MODELVIEW);
    gSPDisplayList((*gfx)++, draw->list);
    sDraws.back() = std::move(draw);
}

void NativeSkel_PreLimb(s32 limbIndex, Gfx* dList, Vec3f* pos, Vec3s* rot) {
    if (NativeDraw* draw = CurrentDraw()) {
        Matrix_Get(&draw->parent);
        draw->pos = *pos;
        draw->rot = *rot;
        draw->hidden[limbIndex - 1] = dList != NULL;
    }
}

// Carries what the actor's callback changed on the N64 limb over to its 3DS bone, and returns the list to draw
Gfx* NativeSkel_Limb(s32 limbIndex, Gfx* dList) {
    NativeDraw* draw = CurrentDraw();
    if (draw == nullptr) {
        return dList;
    }
    const s32 limb = limbIndex - 1;
    const s32 bone = draw->model->limb[limb].bone;
    const s32 parent = draw->model->limb[limb].parent;
    if (dList != NULL) {
        draw->hidden[limb] = false;
    }
    if (bone < 0 || (parent >= 0 && draw->model->limb[parent].bone < 0)) {
        return NULL;
    }

    MtxF plain, current, inverse;
    Matrix_Get(&current);
    Matrix_Push();
    Matrix_Put(&draw->parent);
    Matrix_TranslateRotateZYX(&draw->pos, &draw->rot);
    Matrix_Get(&plain);
    Matrix_Pop();
    f32 change = 0.0f, size = 0.0f;
    for (s32 i = 0; i < 4; i++) {
        for (s32 j = 0; j < 3; j++) {
            change = MAX(change, fabsf(current.mf[i][j] - plain.mf[i][j]));
            size = MAX(size, i < 3 ? fabsf(plain.mf[i][j]) : 0.0f);
        }
    }
    if (change <= size * 1e-4f || SkinMatrix_Invert(&draw->parent, &inverse) != 0) {
        return NULL;
    }

    // in the parent limb: the turn about the joint and the move of the joint
    MtxF after = Mult(inverse, current), before = Mult(inverse, plain);
    MtxF turn = {}, out = {};
    turn.ww = out.ww = 1.0f;
    for (s32 i = 0; i < 3; i++) {
        for (s32 j = 0; j < 3; j++) {
            for (s32 k = 0; k < 3; k++) {
                turn.mf[j][i] += after.mf[k][i] * before.mf[k][j];
            }
        }
    }
    MtxF frame = parent < 0 ? draw->base : LimbWorld(*draw, parent);
    Vec3f move = { after.xw - before.xw, after.yw - before.yw, after.zw - before.zw };
    if (SkinMatrix_Invert(&frame, &inverse) != 0) {
        return NULL;
    }
    turn = Mult(Mult(frame, turn), inverse);
    MtxF& world = BoneWorld(*draw, bone);
    for (s32 i = 0; i < 3; i++) {
        for (s32 j = 0; j < 3; j++) {
            for (s32 k = 0; k < 3; k++) {
                out.mf[j][i] += turn.mf[k][i] * world.mf[j][k];
            }
        }
        out.mf[3][i] = world.mf[3][i] + frame.mf[0][i] * move.x + frame.mf[1][i] * move.y + frame.mf[2][i] * move.z;
    }
    world = out;
    return NULL;
}

// Held items and the look-at point of the actor's post callback follow the 3DS bone
void NativeSkel_PushLimb(s32 limbIndex) {
    if (NativeDraw* draw = CurrentDraw()) {
        Matrix_Push();
        if (draw->model->limb[limbIndex - 1].bone >= 0) {
            MtxF limb = LimbWorld(*draw, limbIndex - 1);
            Matrix_Put(&limb);
        }
    }
}

void NativeSkel_PopLimb(void) {
    if (CurrentDraw() != nullptr) {
        Matrix_Pop();
    }
}

void NativeSkel_End(Gfx** gfx) {
    if (NativeDraw* draw = CurrentDraw()) {
        for (u32 b = 0; b < draw->model->bones; b++) {
            Matrix_Push();
            Matrix_Put(&BoneWorld(*draw, b));
            Matrix_ToMtx(&draw->mtx[b]);
            Matrix_Pop();
        }
        Gfx* list = draw->list;
        for (u32 g = 0; g < draw->model->groups; g++) {
            const NativeGroup& group = draw->model->group[g];
            if ((draw->inst->clip->groups & (1 << g)) && (group.limb < 0 || !draw->hidden[group.limb])) {
                gSPDisplayList(list++, (Gfx*)group.path);
            }
        }
        gSPEndDisplayList(list);
        gSPSkinMatrices((*gfx)++, NULL, 0);
    }
    sDraws.pop_back();
}
