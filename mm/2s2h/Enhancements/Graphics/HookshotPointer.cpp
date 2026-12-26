// The laser pointer of the 3DS hookshot: a mark that lies on the target, with arcs around it when the hook can grab it,
// and a beam from the hook to the mark

#include <algorithm>
#include <cmath>

#include "2s2h/Enhancements/FrameInterpolation/FrameInterpolation.h"

extern "C" {
#include "functions.h"
#include "macros.h"
#include "variables.h"
#include "Graphics.h"
}

static f32 Dot(const Vec3f& a, const Vec3f& b) {
    return a.x * b.x + a.y * b.y + a.z * b.z;
}

static Vec3f Direction(const Vec3f& from, const Vec3f& to) {
    Vec3f d = { to.x - from.x, to.y - from.y, to.z - from.z };
    f32 length = std::max(sqrtf(Dot(d, d)), 0.001f);
    return { d.x / length, d.y / length, d.z / length };
}

static bool HitSphere(const Sphere16& sphere, const Vec3f& start, const Vec3f& end, Vec3f* hit, Vec3f* normal) {
    Vec3f center = { (f32)sphere.center.x, (f32)sphere.center.y, (f32)sphere.center.z };
    Vec3f offset = { center.x - start.x, center.y - start.y, center.z - start.z };
    Vec3f line = { end.x - start.x, end.y - start.y, end.z - start.z };
    Vec3f dir = Direction(start, end);
    f32 middle = Dot(offset, dir);
    f32 inside = SQ((f32)sphere.radius) - (Dot(offset, offset) - SQ(middle));
    f32 distance = middle - sqrtf(std::max(inside, 0.0f));

    if (inside <= 0.0f || distance < 0.0f || SQ(distance) > Dot(line, line)) {
        return false;
    }
    *hit = { start.x + dir.x * distance, start.y + dir.y * distance, start.z + dir.z * distance };
    *normal = Direction(center, *hit);
    return true;
}

static bool HitActor(PlayState* play, Actor* self, Vec3f start, Vec3f end, Vec3f* hit, Vec3f* normal, bool* canGrab) {
    for (s32 i = 0; i < play->colChkCtx.colACCount; i++) {
        Collider* col = play->colChkCtx.colAC[i];
        u8 flags = 0;

        if (!(col->acFlags & AC_ON) || col->actor == self) {
            continue;
        }
        if (col->shape == COLSHAPE_CYLINDER) {
            ColliderCylinder* cyl = (ColliderCylinder*)col;
            Vec3f exit;
            if ((cyl->elem.acElemFlags & ACELEM_ON) && Math3D_CylVsLineSeg(&cyl->dim, &start, &end, hit, &exit)) {
                Vec3f axis = { (f32)cyl->dim.pos.x, hit->y, (f32)cyl->dim.pos.z };
                *normal = Direction(axis, *hit);
                flags = cyl->elem.acElemFlags;
            }
        } else if (col->shape == COLSHAPE_SPHERE) {
            ColliderSphere* sph = (ColliderSphere*)col;
            if ((sph->elem.acElemFlags & ACELEM_ON) && HitSphere(sph->dim.worldSphere, start, end, hit, normal)) {
                flags = sph->elem.acElemFlags;
            }
        } else if (col->shape == COLSHAPE_JNTSPH) {
            ColliderJntSph* jntSph = (ColliderJntSph*)col;
            for (s32 k = 0; k < jntSph->count && flags == 0; k++) {
                ColliderJntSphElement& elem = jntSph->elements[k];
                if ((elem.base.acElemFlags & ACELEM_ON) &&
                    HitSphere(elem.dim.worldSphere, start, end, hit, normal)) {
                    flags = elem.base.acElemFlags;
                }
            }
        }
        if (flags != 0) {
            *canGrab = (flags & ACELEM_HOOKABLE) && col->actor != NULL &&
                       (col->actor->flags & (ACTOR_FLAG_HOOKSHOT_PULLS_ACTOR | ACTOR_FLAG_HOOKSHOT_PULLS_PLAYER));
            return true;
        }
    }
    return false;
}

static void DrawMark(PlayState* play, Vec3f dir, Vec3f hit, Vec3f normal, bool canGrab) {
    Vec3f clip;
    f32 w;
    f32 offset = -7.5f;

    SkinMatrix_Vec3fMtxFMultXYZW(&play->viewProjectionMtxF, &hit, &clip, &w);
    f32 scale = std::max(w / 200.0f, 1.0f) * 0.08f * (canGrab ? 4.0f : 3.0f);

    OPEN_DISPS(play->state.gfxCtx);
    Matrix_Translate(hit.x, hit.y, hit.z, MTXMODE_NEW);
    Matrix_Scale(scale, scale, scale, MTXMODE_APPLY);
    if (Dot(dir, normal) < -0.7f) {
        Matrix_ReplaceRotation(&play->billboardMtxF);
    } else {
        f32 side = sqrtf(SQ(normal.x) + SQ(normal.y));
        Vec3f axis = { 0.0f, 1.0f, 0.0f };
        if (side > 0.001f) {
            axis = { -normal.y / side, normal.x / side, 0.0f };
        }
        Matrix_RotateAxisF(atan2f(side, normal.z), &axis, MTXMODE_APPLY);
        // on a floor or a ceiling the mark turns with the camera
        if (fabsf(normal.y) > 0.71f) {
            f32 yaw = BINANG_TO_RAD(Camera_GetCamDirYaw(GET_ACTIVE_CAM(play)));
            if (fabsf(yaw) > M_PI / 2) {
                yaw -= copysignf(M_PI, yaw);
            }
            Matrix_RotateZF(normal.y * yaw, MTXMODE_APPLY);
            if (play->view.at.z > play->view.eye.z) {
                offset = 7.5f;
            }
        }
    }
    Matrix_Translate(0.0f, offset, 5.0f, MTXMODE_APPLY);
    MATRIX_FINALIZE_AND_LOAD(POLY_XLU_DISP++, play->state.gfxCtx);
    gSPModel(POLY_XLU_DISP++, canGrab ? "mm3d/extra/hook_mark_grab" : "mm3d/extra/hook_mark", G_MODEL_PLAIN);
    CLOSE_DISPS(play->state.gfxCtx);
}

extern "C" s32 HookshotPointer_Draw(PlayState* play, Player* player, Vec3f* start, Vec3f* end) {
    static f32 sBeamAlpha = 1.0f;
    CollisionPoly* poly;
    s32 bgId;
    Vec3f hit;
    Vec3f normal;
    bool canGrab = false;

    if (!RoomMesh_HasModel("mm3d/extra/hook_beam")) {
        return false;
    }

    s32 isHit = BgCheck_AnyLineTest3(&play->colCtx, start, end, &hit, &poly, true, true, true, true, &bgId);
    if (isHit) {
        normal = { COLPOLY_GET_NORMAL(poly->normal.x), COLPOLY_GET_NORMAL(poly->normal.y),
                   COLPOLY_GET_NORMAL(poly->normal.z) };
        canGrab = SurfaceType_IsHookshotSurface(&play->colCtx, poly, bgId);
    }
    isHit |= HitActor(play, &player->actor, *start, isHit ? hit : *end, &hit, &normal, &canGrab);

    OPEN_DISPS(play->state.gfxCtx);
    Gfx_SetupDL25_Xlu(play->state.gfxCtx);
    if (isHit) {
        DrawMark(play, Direction(*start, *end), hit, normal, canGrab);
    }

    Vec3f* hand = &player->rightHandWorld.pos;
    Vec3s* rot = &player->heldActor->shape.rot;
    f32 length = isHit ? Math_Vec3f_DistXYZ(hand, &hit) : 800.0f;
    Math_StepToF(&sBeamAlpha, isHit ? 1.0f : 0.2f, 0.3f);
    gDPSetPrimColor(POLY_XLU_DISP++, 0, 0, 255, 255, 255, (u8)(sBeamAlpha * 255.0f));
    // two flat beams that cross
    for (s32 i = 0; i < 2; i++) {
        Matrix_Translate(hand->x, hand->y, hand->z, MTXMODE_NEW);
        Matrix_RotateYS(rot->y, MTXMODE_APPLY);
        Matrix_RotateXS(rot->x, MTXMODE_APPLY);
        Matrix_RotateZS(i * 0x4000, MTXMODE_APPLY);
        Matrix_Scale(0.375f, 0.015f, length * 0.013f, MTXMODE_APPLY);
        MATRIX_FINALIZE_AND_LOAD(POLY_XLU_DISP++, play->state.gfxCtx);
        gSPModel(POLY_XLU_DISP++, "mm3d/extra/hook_beam", G_MODEL_FADE);
    }
    CLOSE_DISPS(play->state.gfxCtx);
    return true;
}
