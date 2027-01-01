#include <algorithm>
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
// Clip data is one Key per bone per frame. With SCALED in its groups, three s16 follow per key: the size, 4096 is 1.
struct NativeLimb {
    s32 bone, parent;
    f32 turn[3][3]; // from the 3DS bone frame to the N64 limb frame
};
struct NativeGroup {
    s32 limb; // hidden together with this limb, or -1
    char list[128]; // drawn only while the actor gives the limb this N64 list; empty: while no other group has the list
    char path[128];
};
struct NativeClip {
    char anim[128];
    u32 frames, groups, data;
};
#define SCALED (1u << 31)
struct NativeKey {
    s16 q[4], t[3];
};
struct NativeJoint {
    f32 q[4], t[3], s[3] = { 1.0f, 1.0f, 1.0f };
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
    f32 clock = 0.0f; // frame of a clip that keeps its own time
    u32 tick = 0;     // gameplayFrames at the last draw
    const char* extra[2] = {}; // motions of NativeSkel_SetMotion
    std::vector<NativeJoint> pose, morphFrom;
};

struct NativeDraw {
    NativeInstance* inst;
    const NativeModel* model;
    MtxF base;
    std::vector<MtxF> world, drawn;
    std::vector<bool> done, turned; // turned: drawn differs from world, for turns that the child limbs do not follow
    std::vector<bool> had;          // limbs with a list of their own
    std::vector<Gfx*> list;         // what the actor's callback left for each limb
    std::vector<bool> skipped;
    const NativeChain* chain = nullptr;
    const char* last = nullptr;
    Mtx* lastMtx;
    // the limb between NativeSkel_PreLimb and NativeSkel_Limb
    MtxF parent, limb;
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
        a.s[i] = LERPIMP(a.s[i], b.s[i], weight);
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
    for (s32 i = 0; i < 9; i++) {
        m.mf[i / 3][i % 3] *= joint.s[i / 3];
    }
    m.xw = joint.t[0];
    m.yw = joint.t[1];
    m.zw = joint.t[2];
    m.ww = 1.0f;
    return m;
}

static NativeJoint RotJoint(const Vec3s& rot) {
    f32 x = BINANG_TO_RAD(rot.x) * 0.5f, y = BINANG_TO_RAD(rot.y) * 0.5f, z = BINANG_TO_RAD(rot.z) * 0.5f;
    f32 sx = sinf(x), cx = cosf(x), sy = sinf(y), cy = cosf(y), sz = sinf(z), cz = cosf(z);
    return { { sx * cy * cz - cx * sy * sz, cx * sy * cz + sx * cy * sz, cx * cy * sz - sx * sy * cz,
               cx * cy * cz + sx * sy * sz } };
}

void NativeSkel_BlendRot(Vec3s* out, const Vec3s* from, const Vec3s* to, f32 weight) {
    if (from->x == to->x && from->y == to->y && from->z == to->z) {
        *out = *to;
        return;
    }
    NativeJoint joint = RotJoint(*from);
    Blend(joint, RotJoint(*to), weight);
    MtxF m = JointMtx(joint);
    out->x = RAD_TO_BINANG(atan2f(m.zy, m.zz));
    out->y = RAD_TO_BINANG(asinf(CLAMP(-m.zx, -1.0f, 1.0f)));
    out->z = RAD_TO_BINANG(atan2f(m.yx, m.xx));
}

static MtxF Mult(MtxF a, MtxF b) {
    MtxF out;
    SkinMatrix_MtxFMtxFMult(&a, &b, &out);
    return out;
}

// SkinMatrix_Invert takes the small numbers of a scaled-down actor for zero
static bool Invert(const MtxF& m, MtxF& out) {
    f32 det = 0.0f;
    out = {};
    out.ww = 1.0f;
    for (s32 i = 0; i < 3; i++) {
        for (s32 j = 0; j < 3; j++) {
            const s32 a = (i + 1) % 3, b = (i + 2) % 3, c = (j + 1) % 3, d = (j + 2) % 3;
            out.mf[j][i] = m.mf[a][c] * m.mf[b][d] - m.mf[a][d] * m.mf[b][c];
        }
        det += m.mf[i][0] * out.mf[0][i];
    }
    if (det == 0.0f) {
        return false;
    }
    for (s32 i = 0; i < 3; i++) {
        for (s32 j = 0; j < 3; j++) {
            out.mf[i][j] /= det;
        }
    }
    for (s32 j = 0; j < 3; j++) {
        out.mf[3][j] = -(m.mf[3][0] * out.mf[0][j] + m.mf[3][1] * out.mf[1][j] + m.mf[3][2] * out.mf[2][j]);
    }
    return true;
}

// The pose at the N64 animation's current frame, with its morph from the last drawn pose
static void UpdatePose(NativeInstance& inst, const NativeClip* clip, u32 tick) {
    const SkelAnime* anime = inst.anime;
    const u32 bones = inst.model->bones;
    const NativeKey* keys = (const NativeKey*)(inst.model->base + clip->data);
    const s16* sizes = (clip->groups & SCALED) ? (const s16*)(keys + clip->frames * bones) : nullptr;

    const bool extra = inst.extra[1] != nullptr;
    const f32 step = gFramerateDivisorThird * (tick - inst.tick);
    const f32 morph = !extra                ? anime->morphWeight
                      : (clip != inst.clip) ? 1.0f
                                            : inst.morphWeight - step / 4.0f; // the 3DS game blends over four frames
    if (morph <= 0.0f) {
        inst.morphFrom.clear();
    } else if (clip != inst.clip || morph > inst.morphWeight) {
        inst.morphFrom = inst.pose;
    }
    inst.morphWeight = MAX(morph, 0.0f);
    if (clip != inst.clip) {
        inst.clock = 0.0f;
        inst.tick = tick;
    }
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
    const bool loops =
        extra ? inst.extra[0] == nullptr : anime->mode < ANIMMODE_ONCE || anime->mode > ANIMMODE_ONCE_INTERP;
    const f32 ratio = clip->frames / anime->animLength;
    if (extra || (ratio > 1.0f && anime->animLength <= 3.0f) ||
        (loops && clip->frames > 2 && (ratio > 1.7f || ratio < 0.55f))) {
        // an N64 still pose or a loop of another length, the 3DS clip runs at its own pace
        inst.clock += extra ? step : anime->playSpeed * gFramerateDivisorThird * (tick - inst.tick);
        inst.clock = loops ? inst.clock - clip->frames * floorf(inst.clock / clip->frames) : CLAMP(inst.clock, 0.0f, last);
        from = MIN((u32)inst.clock, clip->frames - 1);
        to = from + 1 < clip->frames ? from + 1 : loops ? 0 : from;
        weight = inst.clock - from;
    }
    inst.tick = tick;
    weight = CLAMP(weight, 0.0f, 1.0f);

    auto joint = [&](u32 f, u32 bone) {
        const NativeKey& key = keys[f * bones + bone];
        NativeJoint out;
        for (s32 i = 0; i < 4; i++) {
            out.q[i] = key.q[i] / 32767.0f;
        }
        for (s32 i = 0; i < 3; i++) {
            out.t[i] = key.t[i];
            out.s[i] = sizes ? sizes[(f * bones + bone) * 3 + i] / 4096.0f : 1.0f;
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

// Gives a bone a new matrix. The bones below it that already have one follow.
static void TurnBone(NativeDraw& draw, s32 bone, const MtxF& world) {
    MtxF undo;
    if (Invert(BoneWorld(draw, bone), undo)) {
        const MtxF step = Mult(world, undo);
        std::vector<bool> follows(draw.model->bones);
        follows[bone] = true;
        for (u32 b = bone + 1; b < draw.model->bones; b++) {
            follows[b] = draw.model->parent[b] >= 0 && follows[draw.model->parent[b]];
            if (follows[b] && draw.done[b]) {
                draw.world[b] = Mult(step, draw.world[b]);
            }
            if (follows[b] && draw.turned[b]) {
                draw.drawn[b] = Mult(step, draw.drawn[b]);
            }
        }
    }
    draw.world[bone] = world;
}

// The matrix the N64 limb would have if it followed its 3DS bone, or that bone as drawn
static MtxF LimbWorld(NativeDraw& draw, s32 limb, bool drawn = false) {
    const s32 bone = draw.model->limb[limb].bone;
    MtxF turn = {};
    turn.ww = 1.0f;
    for (s32 i = 0; i < 3; i++) {
        for (s32 j = 0; j < 3; j++) {
            turn.mf[j][i] = draw.model->limb[limb].turn[i][j];
        }
    }
    return Mult(drawn && draw.turned[bone] ? draw.drawn[bone] : BoneWorld(draw, bone), turn);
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

// The three share an N64 skeleton, but not a 3DS model
void NativeSkel_RegisterFairy(SkelAnime* skelAnime, s32 kind) {
    static const char* skeletons[] = { "__OTR__objects/gameplay_keep/gameplay_keep_Skel_02Atat",
                                       "__OTR__objects/gameplay_keep/gameplay_keep_Skel_02Atae",
                                       "__OTR__objects/gameplay_keep/gameplay_keep_Skel_02Afly" };
    NativeSkel_Register(skelAnime, skeletons[kind]);
}

s32 NativeSkel_SetMotion(SkelAnime* skelAnime, const char* start, const char* loop) {
    auto it = sInstances.find(skelAnime->jointTable);
    if (it == sInstances.end() || !ResourceMgr_IsAltAssetsEnabled()) {
        return false;
    }
    NativeInstance& inst = it->second;
    if (inst.extra[1] != loop) {
        inst.extra[0] = start;
        inst.extra[1] = loop;
        inst.animation = nullptr;
    }
    return true;
}

static std::unique_ptr<NativeDraw> StartDraw(NativeInstance& inst) {
    const NativeModel& model = *inst.model;
    auto draw = std::make_unique<NativeDraw>();
    draw->inst = &inst;
    draw->model = &model;
    Matrix_Get(&draw->base);
    draw->world.resize(model.bones);
    draw->done.resize(model.bones);
    draw->drawn.resize(model.bones);
    draw->turned.resize(model.bones);
    draw->had.resize(model.limbs);
    draw->list.resize(model.limbs);
    draw->skipped.resize(model.limbs);
    return draw;
}

void NativeSkel_Begin(PlayState* play, void** skeleton, Vec3s* jointTable) {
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
    if (inst.extra[0] != nullptr && inst.clip != nullptr && inst.clock >= inst.clip->frames - 1 &&
        strcmp(inst.clip->anim, inst.extra[0]) == 0) {
        inst.extra[0] = nullptr;
        inst.animation = nullptr;
    }
    const NativeClip* clip = inst.animation == anime->animation ? inst.clip : nullptr;
    if (clip == nullptr && inst.extra[1] != nullptr) {
        const char* name = inst.extra[0] != nullptr ? inst.extra[0] : inst.extra[1];
        clip = std::find_if(model.clip, model.clip + model.clips,
                            [&](const NativeClip& c) { return strcmp(c.anim, name) == 0; });
        clip = clip == model.clip + model.clips ? nullptr : clip; // an older mod file
    }
    if (clip == nullptr && ResourceMgr_OTRSigCheck((char*)anime->animation)) {
        // the 3DS game has two motions for some N64 ones, the frames of the blend tell them apart
        const std::string name = (const char*)anime->animation;
        const std::string blend = name + "@" + std::to_string((s32)roundf(1.0f / MAX(anime->morphRate, 0.001f)));
        for (u32 i = 0; i < model.clips; i++) {
            if (blend == model.clip[i].anim) {
                clip = &model.clip[i];
                break;
            } else if (name == model.clip[i].anim) {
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
    UpdatePose(inst, clip, play->gameplayFrames);
    sDraws.back() = StartDraw(inst);
}

void NativeSkel_PreLimb(s32 limbIndex, Gfx* dList, Vec3f* pos, Vec3s* rot) {
    if (NativeDraw* draw = CurrentDraw()) {
        Matrix_Get(&draw->parent);
        draw->pos = *pos;
        draw->rot = *rot;
        draw->had[limbIndex - 1] = dList != NULL;
        draw->skipped[limbIndex - 1] = true;
    }
}

static bool Differs(const MtxF& plain, const MtxF& current) {
    f32 change = 0.0f, size = 0.0f;
    for (s32 i = 0; i < 4; i++) {
        for (s32 j = 0; j < 3; j++) {
            change = MAX(change, fabsf(current.mf[i][j] - plain.mf[i][j]));
            size = MAX(size, i < 3 ? fabsf(plain.mf[i][j]) : 0.0f);
        }
    }
    return change > size * 1e-4f;
}

// The bone's matrix with the change from the limb matrix `plain` to `current`, or false if there is none
static bool Carry(NativeDraw& draw, s32 limb, MtxF plain, MtxF current, MtxF& out) {
    const s32 bone = draw.model->limb[limb].bone;
    const s32 parent = draw.model->limb[limb].parent;
    MtxF inverse;
    if (bone < 0 || (parent >= 0 && draw.model->limb[parent].bone < 0)) {
        return false;
    }
    if (!Differs(plain, current) || !Invert(draw.parent, inverse)) {
        return false;
    }

    // in the parent limb: the turn about the joint and the move of the joint
    MtxF after = Mult(inverse, current), before = Mult(inverse, plain), undo;
    if (!Invert(before, undo)) {
        return false;
    }
    MtxF frame = parent < 0 ? draw.base : LimbWorld(draw, parent);
    MtxF turn = Mult(after, undo);
    Vec3f move = { after.xw - before.xw, after.yw - before.yw, after.zw - before.zw };
    if (!Invert(frame, inverse)) {
        return false;
    }
    turn.xw = turn.yw = turn.zw = 0.0f;
    turn = Mult(Mult(frame, turn), inverse);
    MtxF world = BoneWorld(draw, bone);
    out = {};
    out.ww = 1.0f;
    for (s32 i = 0; i < 3; i++) {
        for (s32 j = 0; j < 3; j++) {
            for (s32 k = 0; k < 3; k++) {
                out.mf[j][i] += turn.mf[k][i] * world.mf[j][k];
            }
        }
        out.mf[3][i] = world.mf[3][i] + frame.mf[0][i] * move.x + frame.mf[1][i] * move.y + frame.mf[2][i] * move.z;
    }
    return true;
}

// Carries what the actor's callback changed on the N64 limb over to its 3DS bone, and returns the list to draw
Gfx* NativeSkel_Limb(s32 limbIndex, Gfx* dList) {
    NativeDraw* draw = CurrentDraw();
    if (draw == nullptr) {
        return dList;
    }
    const s32 limb = limbIndex - 1;
    MtxF plain, world;
    draw->list[limb] = dList;
    draw->skipped[limb] = false;

    Matrix_Get(&draw->limb);
    Matrix_Push();
    Matrix_Put(&draw->parent);
    Matrix_TranslateRotateZYX(&draw->pos, &draw->rot);
    Matrix_Get(&plain);
    Matrix_Pop();
    if (Carry(*draw, limb, plain, draw->limb, world)) {
        TurnBone(*draw, draw->model->limb[limb].bone, world);
    }
    return NULL;
}

// Some transform callbacks read the limb matrix or replace all of it, so they get the matrix of the 3DS limb
void NativeSkel_PreTransform(s32 limbIndex) {
    NativeDraw* draw = CurrentDraw();
    if (draw != nullptr && draw->model->limb[limbIndex - 1].bone >= 0) {
        MtxF limb = LimbWorld(*draw, limbIndex - 1);
        Matrix_Pop();
        Matrix_Put(&limb);
        Matrix_Push();
    }
}

// Carries a turn of this limb alone over. Some actors also change the matrix below, which the child limbs follow.
void NativeSkel_Transform(s32 limbIndex) {
    NativeDraw* draw = CurrentDraw();
    const s32 bone = draw != nullptr ? draw->model->limb[limbIndex - 1].bone : -1;
    if (bone < 0) {
        return;
    }
    MtxF plain = LimbWorld(*draw, limbIndex - 1), current, below, undo;
    Matrix_Get(&current);
    Matrix_Pop();
    Matrix_Get(&below);
    if (!Differs(plain, below)) {
        Matrix_Put(&draw->limb);
    }
    if (Invert(plain, undo)) {
        const MtxF rest = Mult(undo, BoneWorld(*draw, bone));
        if (Differs(plain, below)) {
            TurnBone(*draw, bone, Mult(below, rest));
        }
        if (Differs(plain, current)) {
            draw->drawn[bone] = Mult(current, rest);
            draw->turned[bone] = true;
        }
    }
    Matrix_Push();
    Matrix_Put(&current);
}

// Held items and the look-at point of the actor's post callback follow the 3DS bone
void NativeSkel_PushLimb(PlayState* play, s32 limbIndex, Gfx** dList, Gfx** gfx) {
    if (NativeDraw* draw = CurrentDraw()) {
        if (dList != NULL && !draw->skipped[limbIndex - 1]) {
            *dList = draw->list[limbIndex - 1];
        }
        Matrix_Push();
        if (draw->model->limb[limbIndex - 1].bone >= 0) {
            MtxF limb = LimbWorld(*draw, limbIndex - 1);
            // some callbacks draw with the matrix that is still loaded from the limb's own list
            if (!draw->skipped[limbIndex - 1] && draw->list[limbIndex - 1] != NULL) {
                MtxF drawn = LimbWorld(*draw, limbIndex - 1, true);
                Matrix_Put(&drawn);
                MATRIX_FINALIZE_AND_LOAD((*gfx)++, play->state.gfxCtx);
            }
            Matrix_Put(&limb);
        }
    }
}

void NativeSkel_PopLimb(void) {
    if (CurrentDraw() != nullptr) {
        Matrix_Pop();
    }
}

s32 NativeSkel_IsActive(void) {
    return CurrentDraw() != nullptr;
}

s32 NativeSkel_GetBone(s32 bone, MtxF* out) {
    NativeDraw* draw = CurrentDraw();
    if (draw != nullptr) {
        *out = BoneWorld(*draw, bone);
    }
    return draw != nullptr;
}

// For a post callback that draws the limb's list itself, with the current matrix. True: the 3DS model has that part.
s32 NativeSkel_DrawPart(s32 limbIndex, Gfx* dList, s32 withChildren) {
    NativeDraw* draw = CurrentDraw();
    if (draw == nullptr) {
        return false;
    }
    const s32 limb = limbIndex - 1;
    const s32 bone = draw->model->limb[limb].bone;
    MtxF current, undo;
    draw->list[limb] = dList;
    draw->skipped[limb] = false;
    Matrix_Get(&current);
    if (bone >= 0 && Invert(LimbWorld(*draw, limb), undo)) {
        MtxF world = Mult(Mult(current, undo), BoneWorld(*draw, bone));
        if (withChildren) {
            TurnBone(*draw, bone, world);
        } else {
            draw->drawn[bone] = world;
            draw->turned[bone] = true;
        }
    }
    return true;
}

static bool SameList(const Gfx* list, const char* path) {
    return list != NULL && ResourceMgr_OTRSigCheck((char*)list) && strcmp((const char*)list, path) == 0;
}

// The bones of limbs the actor took away. A few hidden limbs are props, which have groups of their own.
static std::vector<bool> HiddenBones(const NativeDraw& draw) {
    const NativeModel& model = *draw.model;
    std::vector<s8> state(model.bones, -1);
    s32 limbs = 0, hidden = 0;
    for (u32 l = 0; l < model.limbs; l++) {
        if (draw.had[l]) {
            const bool gone = draw.skipped[l] || draw.list[l] == NULL;
            const s32 bone = model.limb[l].bone;
            limbs++;
            hidden += gone;
            if (bone >= 0) {
                state[bone] = gone && state[bone] != 0;
            }
        }
    }
    if (hidden * 2 <= limbs) {
        return std::vector<bool>(model.bones);
    }
    for (u32 b = 0; b < model.bones; b++) { // parents come first
        if (state[b] < 0 && model.parent[b] >= 0) {
            state[b] = state[model.parent[b]];
        }
    }
    for (u32 b = model.bones; b-- > 0;) {
        if (model.parent[b] >= 0 && state[model.parent[b]] < 0) {
            state[model.parent[b]] = state[b];
        }
    }
    std::vector<bool> out(model.bones);
    for (u32 b = 0; b < model.bones; b++) {
        out[b] = state[b] == 1;
    }
    return out;
}

static bool IsShown(const NativeDraw& draw, const NativeGroup& group) {
    if (group.limb < 0) {
        return true;
    }
    const Gfx* list = draw.list[group.limb];
    if (draw.skipped[group.limb] || list == NULL) {
        return false;
    }
    if (group.list[0] != '\0') {
        return SameList(list, group.list);
    }
    for (u32 g = 0; g < draw.model->groups; g++) {
        const NativeGroup& other = draw.model->group[g];
        if (other.limb == group.limb && other.list[0] != '\0' && SameList(list, other.list)) {
            return false;
        }
    }
    return true;
}

// For the actor's callback: this list comes after the 3DS model, with the current matrix
void NativeSkel_DrawLast(PlayState* play, const char* list) {
    if (NativeDraw* draw = CurrentDraw()) {
        draw->last = list;
        draw->lastMtx = (Mtx*)GRAPH_ALLOC(play->state.gfxCtx, sizeof(Mtx));
        Matrix_ToMtx(draw->lastMtx);
    }
}

// Drawn last, because the callbacks can still set texture segments for the N64 lists
void NativeSkel_End(PlayState* play, Gfx** gfx) {
    if (NativeDraw* draw = CurrentDraw()) {
        const NativeModel& model = *draw->model;
        const std::vector<bool> hidden = HiddenBones(*draw);
        Mtx* mtx = (Mtx*)GRAPH_ALLOC(play->state.gfxCtx, (model.bones + 1) * sizeof(Mtx));
        std::vector<bool> mapped(model.bones);
        for (u32 l = 0; l < model.limbs; l++) {
            if (model.limb[l].bone >= 0) {
                mapped[model.limb[l].bone] = true;
            }
        }
        for (u32 b = 0; b < model.bones; b++) {
            const s32 parent = model.parent[b];
            const s32 link = draw->chain != nullptr ? b - draw->chain->first : -1;
            MtxF world = link >= 0 && link < draw->chain->count ? draw->chain->bones[link] : BoneWorld(*draw, b);
            if (!draw->turned[b] && !mapped[b] && parent >= 0 && draw->turned[parent]) {
                draw->drawn[b] = Mult(draw->drawn[parent], JointMtx(draw->inst->pose[b]));
                draw->turned[b] = true;
            }
            Matrix_Push();
            Matrix_Put(draw->turned[b] ? &draw->drawn[b] : &world);
            if (hidden[b]) {
                Matrix_Scale(0.0f, 0.0f, 0.0f, MTXMODE_APPLY);
            }
            Matrix_ToMtx(&mtx[b]);
            Matrix_Pop();
        }
        Matrix_Push();
        Matrix_Put(&draw->base);
        Matrix_ToMtx(&mtx[model.bones]);
        Matrix_Pop();
        gSPSkinMatrices((*gfx)++, mtx, model.bones);
        gSPMatrix((*gfx)++, &mtx[model.bones], G_MTX_NOPUSH | G_MTX_LOAD | G_MTX_MODELVIEW);
        for (u32 g = 0; g < model.groups; g++) {
            const NativeGroup& group = model.group[g];
            if (draw->chain != nullptr && !(draw->chain->shown & (1 << g))) {
                continue;
            }
            const bool red = draw->chain != nullptr && (draw->chain->red & (1 << g));
            if (red) {
                *gfx = Gfx_SetFog(*gfx, 255, 0, 0, 255, 0x384, 0x44B);
            }
            if ((draw->inst->clip->groups & (1 << g)) && IsShown(*draw, group)) {
                gSPDisplayList((*gfx)++, (Gfx*)group.path);
            }
            if (red) {
                *gfx = Play_SetFog(play, *gfx);
            }
        }
        gSPSkinMatrices((*gfx)++, NULL, 0);
        if (draw->last != nullptr) {
            gSPMatrix((*gfx)++, draw->lastMtx, G_MTX_NOPUSH | G_MTX_LOAD | G_MTX_MODELVIEW);
            gSPDisplayList((*gfx)++, (Gfx*)draw->last);
        }
    }
    sDraws.pop_back();
}

s32 NativeSkel_DrawPose(PlayState* play, const char* path, s32 clip, f32 frame, const NativeChain* chain, Gfx** gfx) {
    auto model = ResourceMgr_IsAltAssetsEnabled() ? LoadModel(path) : nullptr;
    if (model == nullptr) {
        return false;
    }
    SkelAnime anime = {};
    anime.curFrame = frame;
    anime.animLength = model->clip[clip].frames;
    NativeInstance inst = { &anime, model };
    UpdatePose(inst, &model->clip[clip], 0);
    sDraws.push_back(StartDraw(inst));
    CurrentDraw()->chain = chain;
    NativeSkel_End(play, gfx);
    return true;
}

// Horses are drawn in one piece, with skin->mtx as the actor's matrix
s32 NativeSkel_BeginSkin(PlayState* play, Skin* skin, s32 setTranslation) {
    const SkelAnime& anime = skin->skelAnime;
    Matrix_Push();
    Matrix_Put(&skin->mtx);
    if (!setTranslation) { // the actor itself already moved by this
        const Vec3s& root = anime.jointTable[LIMB_ROOT_POS];
        Matrix_Translate(-root.x, -root.y, -root.z, MTXMODE_APPLY);
    }
    NativeSkel_Begin(play, anime.skeleton, anime.jointTable);
    return CurrentDraw() != nullptr;
}

void NativeSkel_EndSkin(PlayState* play, Gfx** gfx) {
    NativeSkel_End(play, gfx);
    Matrix_Pop();
}
