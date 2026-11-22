// The portal gun. Two portals per player, on any flat surface. Anyone can use anyone's pair.

static void netRefreshProps();
static void netSendProp(size_t order);

static constexpr float PORTAL_HW = 0.62f, PORTAL_HH = 1.02f, PORTAL_RANGE = 200.f;

struct SPortal {
    bool  on = false;
    Vec3  pos{}, n{}, up{}, right{};
    float open = 0.f;
};
struct SPortalPair {
    SPortal p[2];
};
static SPortalPair g_portals[16];

// The player between two sides of a wall: walls do not hold them until they are clear of the far side.
struct SPortalGhost {
    bool  on = false, savedCollision = true, crossed = false;
    int   owner = 0, side = 0;
    float cooldown = 0.f;
};
static SPortalGhost g_ghost;

static Vec3 portalMapDir(const SPortal& A, const SPortal& B, const Vec3& d) {
    return B.right * -dot(d, A.right) + B.up * dot(d, A.up) + B.n * -dot(d, A.n);
}

struct SStaticHit {
    bool  hit = false;
    float dist = 0.f;
    Vec3  n{};
};

// The fixed world only: a portal never lands on a prop, a player or a window.
static SStaticHit staticRay(const Vec3& o, const Vec3& d, float len) {
    SStaticHit out;
    if (!g_joltSystem)
        return out;
    const JPH::RRayCast RAY{JPH::RVec3(o.x, o.y, o.z), JPH::Vec3(d.x * len, d.y * len, d.z * len)};
    JPH::RayCastResult  HIT;
    const JPH::SpecifiedObjectLayerFilter ONLY(LAYER_STATIC);
    if (!g_joltSystem->GetNarrowPhaseQuery().CastRay(RAY, HIT, JPH::BroadPhaseLayerFilter(), ONLY))
        return out;
    const JPH::BodyLockRead LOCK(g_joltSystem->GetBodyLockInterface(), HIT.mBodyID);
    if (!LOCK.Succeeded())
        return out;
    const auto N = LOCK.GetBody().GetWorldSpaceSurfaceNormal(HIT.mSubShapeID2, RAY.GetPointOnRay(HIT.mFraction));
    out.hit = true;
    out.dist = HIT.mFraction * len;
    out.n = {N.GetX(), N.GetY(), N.GetZ()};
    if (dot(out.n, d) > 0.f)
        out.n = out.n * -1.f;
    return out;
}

// Slides a portal until all of its edge sits on the same flat surface, with nothing in the way. False when it cannot fit.
static bool portalFit(const Vec3& n, const Vec3& up, const Vec3& right, Vec3& center) {
    constexpr int   POINTS = 16;
    constexpr float MARGIN = 1.04f;
    for (int attempt = 0; attempt < 9; ++attempt) {
        Vec3 push{};
        bool good = true;
        for (int i = 0; i < POINTS; ++i) {
            const float A = 6.2831853f * i / POINTS;
            const Vec3  OFF = right * (std::cos(A) * PORTAL_HW * MARGIN) + up * (std::sin(A) * PORTAL_HH * MARGIN);
            const Vec3  EDGE = center + OFF;
            const auto  BACK = staticRay(EDGE + n * 0.2f, n * -1.f, 0.4f);
            const float LEN = std::sqrt(dot(OFF, OFF));
            const bool  FLAT = BACK.hit && dot(BACK.n, n) > 0.985f && std::fabs(BACK.dist - 0.2f) < 0.04f;
            const bool  CLEAR = !staticRay(center + n * 0.08f, OFF * (1.f / LEN), LEN).hit;
            if (!FLAT || !CLEAR) {
                good = false;
                push = push + OFF * -1.f;
            }
        }
        if (good)
            return true;
        const float PUSH = std::sqrt(dot(push, push));
        if (PUSH < 1e-4f)
            return false;
        center = center + push * (0.14f / PUSH);
    }
    return false;
}

static bool portalPlaced(int which) {
    return g_portals[netMySlot()].p[which].on;
}

static bool staticRayClear(const Vec3& from, const Vec3& dir, float len) {
    return !staticRay(from, dir, len).hit;
}

static void portalFire(int which) {
    const auto& CAM = g_scene.camera();
    const Vec3  EYE = CAM.position, DIR = CAM.centerRay();
    g_gunRecoil = 1.f;
    soundPlay(SND_GUN, EYE, 0.7f);
    const auto HIT = staticRay(EYE, DIR, PORTAL_RANGE);
    const auto REFUSE = [&] {
        soundPlay(SND_REFUSE, EYE, 0.9f);
        g_toast = "Portals need a flat wall";
        g_toastTime = 2.f;
    };
    if (!HIT.hit)
        return REFUSE();
    const Vec3 N = normalize(HIT.n);
    // On a wall up is up. On a floor or ceiling up is the way the player faces, so they walk in straight.
    Vec3 up = std::fabs(N.y) > 0.9f ? DIR : Vec3{0.f, 1.f, 0.f};
    up = up - N * dot(up, N);
    if (dot(up, up) < 1e-5f)
        up = Vec3{1.f, 0.f, 0.f} - N * N.x;
    up = normalize(up);
    const Vec3 RIGHT = normalize(cross(up, N));
    Vec3       center = EYE + DIR * (HIT.dist - 0.001f);
    if (!portalFit(N, up, RIGHT, center))
        return REFUSE();
    const int  OWNER = netMySlot();
    const auto& OTHER = g_portals[OWNER].p[1 - which];
    if (OTHER.on && dot(OTHER.n, N) > 0.98f && std::fabs(dot(center - OTHER.pos, N)) < 0.05f) {
        // Two portals on one wall stand side by side. They never overlap.
        const Vec3 GAP = center - OTHER.pos;
        const float X = dot(GAP, OTHER.right), Y = dot(GAP, OTHER.up);
        if ((X * X) / (4.f * PORTAL_HW * PORTAL_HW) + (Y * Y) / (4.f * PORTAL_HH * PORTAL_HH) < 1.f)
            return REFUSE();
    }
    auto& P = g_portals[OWNER].p[which];
    P.on = true;
    P.pos = center;
    P.n = N;
    P.up = up;
    P.right = RIGHT;
    P.open = 0.f;
    soundPlay(SND_PORTAL_OPEN, center, 1.f);
    netPortal(OWNER, which);
    if (g_portals[OWNER].p[1 - which].on && !g_portalTipShown) {
        g_portalTipShown = true;
        g_toast = "Walk into one and come out of the other";
        g_toastTime = 3.f;
    }
    damageCurrentMonitor();
}

static void portalClearOwn() {
    const int OWNER = netMySlot();
    for (int which = 0; which < 2; ++which) {
        g_portals[OWNER].p[which].on = false;
        netPortal(OWNER, which);
    }
    damageCurrentMonitor();
}

// How far from the surface the player's eye stands when their body touches it.
static float portalExtent(const SPortal& P) {
    return P.n.y > 0.5f ? Camera::kEyeHeight : Camera::kBodyHalfWidth;
}

static void ghostEnd() {
    if (!g_ghost.on)
        return;
    g_ghost.on = false;
    g_playerCollision = g_ghost.savedCollision;
    g_portalHover = false;
    g_portalPush = {};
}

// Puts the player out of the far side, facing and moving as the near side implies.
static void portalCross(const SPortal& A, const SPortal& B, int owner, int side) {
    auto&      CAM = g_scene.camera();
    const Vec3 EYE = CAM.position, REL = EYE - A.pos;
    const auto V = g_bodyIf->GetLinearVelocity(g_playerBody);
    const Vec3 VEL{V.GetX(), V.GetY(), V.GetZ()};
    const Vec3 OUT = B.pos + B.right * -dot(REL, A.right) + B.up * dot(REL, A.up) + B.n * 0.1f;
    const Vec3 FACE = portalMapDir(A, B, CAM.forward());
    Vec3       outVel = portalMapDir(A, B, VEL);
    Vec3       moved = portalMapDir(A, B, s_moveVel);
    moved.y = 0.f;

    soundPlay(SND_PORTAL_ENTER, OUT, 0.9f);
    CAM.position = OUT;
    CAM.yaw = std::atan2(FACE.x, -FACE.z);
    CAM.pitch = std::asin(std::clamp(FACE.y, -0.99f, 0.99f));
    s_moveVel = moved;
    // What the keys do not account for keeps going, so a long fall comes out as a long flight.
    Vec3 extra{outVel.x - moved.x, 0.f, outVel.z - moved.z};
    g_launchVel = dot(extra, extra) > 0.5f ? extra : Vec3{};
    g_bodyIf->SetPosition(g_playerBody, JPH::RVec3(OUT.x, OUT.y - PLAYER_EYE_OFF, OUT.z), JPH::EActivation::Activate);
    g_bodyIf->SetLinearVelocity(g_playerBody, JPH::Vec3(outVel.x, outVel.y, outVel.z));
    g_ghost.crossed = true;
    g_ghost.owner = owner;
    g_ghost.side = 1 - side;
    g_ghost.cooldown = 0.25f;
    g_portalHover = std::fabs(B.n.y) < 0.5f && std::fabs(outVel.y) < 2.f;
    damageCurrentMonitor();
}

static void portalWalk(float dt) {
    g_ghost.cooldown = std::max(g_ghost.cooldown - dt, 0.f);
    if (!g_bodyIf || g_playerBody.IsInvalid() || g_pod.riding || g_seat >= 0 || g_using) {
        ghostEnd();
        return;
    }
    auto&      CAM = g_scene.camera();
    const Vec3 EYE = CAM.position;
    const auto RAW = g_bodyIf->GetLinearVelocity(g_playerBody);
    const Vec3 VEL{RAW.GetX(), RAW.GetY(), RAW.GetZ()};

    if (g_ghost.on) {
        const auto& P = g_portals[g_ghost.owner].p[g_ghost.side];
        const auto& Q = g_portals[g_ghost.owner].p[1 - g_ghost.side];
        const Vec3  REL = EYE - P.pos;
        const float D = dot(REL, P.n), X = dot(REL, P.right), Y = dot(REL, P.up), EXTENT = portalExtent(P);
        if (!P.on || (!g_ghost.crossed && !Q.on)) {
            ghostEnd();
            return;
        }
        if (g_ghost.crossed) {
            if (D > EXTENT + 0.08f) {
                ghostEnd();
                return;
            }
            // Nobody stops inside a wall: the far side carries them clear.
            const float OUTWARD = dot(VEL, P.n);
            g_portalPush = OUTWARD < 1.6f ? P.n * (1.6f - OUTWARD) : Vec3{};
        } else {
            if (D < 0.1f) {
                portalCross(P, Q, g_ghost.owner, g_ghost.side);
                return;
            }
            const float VN = dot(VEL, P.n);
            if (D > EXTENT + 0.35f || (VN > 0.2f && D > EXTENT)) {
                ghostEnd();
                return;
            }
        }
        // The opening holds them while they are level with the wall, so they cannot slide inside it.
        const float MAX_X = PORTAL_HW - Camera::kBodyHalfWidth * 0.5f;
        if (D < EXTENT && std::fabs(X) > MAX_X) {
            const Vec3 FIX = EYE + P.right * ((X > 0.f ? MAX_X : -MAX_X) - X);
            CAM.position = FIX;
            g_bodyIf->SetPosition(g_playerBody, JPH::RVec3(FIX.x, FIX.y - PLAYER_EYE_OFF, FIX.z), JPH::EActivation::Activate);
        }
        return;
    }
    if (g_ghost.cooldown > 0.f)
        return;
    for (int owner = 0; owner < 16; ++owner) {
        auto& PAIR = g_portals[owner];
        if (!PAIR.p[0].on || !PAIR.p[1].on)
            continue;
        for (int side = 0; side < 2; ++side) {
            const auto& P = PAIR.p[side];
            const Vec3  REL = EYE - P.pos;
            const float D = dot(REL, P.n), EXTENT = portalExtent(P);
            if (D <= 0.f || D > EXTENT + 0.25f)
                continue;
            const float X = dot(REL, P.right), Y = dot(REL, P.up);
            const bool  FLOOR = P.n.y > 0.5f;
            const bool  FITS = std::fabs(X) < PORTAL_HW - 0.12f && (FLOOR ? std::fabs(Y) < PORTAL_HH - 0.12f : Y < PORTAL_HH - 0.08f && Y > -PORTAL_HH + 0.3f);
            if (!FITS)
                continue;
            const float VN = dot(VEL, P.n);
            // A floor portal takes whoever stands on it. A wall or ceiling needs them to move into it.
            if (VN > -0.2f && !(FLOOR && VN < 0.2f))
                continue;
            g_ghost.on = true;
            g_ghost.crossed = false;
            g_ghost.owner = owner;
            g_ghost.side = side;
            g_ghost.savedCollision = g_playerCollision;
            g_playerCollision = false;
            g_portalHover = std::fabs(P.n.y) < 0.5f;
            return;
        }
    }
}

// Loose things go through as well, keeping their speed.
static void portalProps() {
    if (!g_bodyIf)
        return;
    for (size_t i = 0; i < g_sceneObjects.size() && i < g_joltBodies.size(); ++i) {
        if (!g_sceneObjects[i].physics || !g_joltBodies[i].valid || i == g_mapGrabIndex)
            continue;
        const auto BODY = g_joltBodies[i].body;
        if (!g_bodyIf->IsActive(BODY))
            continue;
        const auto RP = g_bodyIf->GetCenterOfMassPosition(BODY);
        const auto RV = g_bodyIf->GetLinearVelocity(BODY);
        const Vec3 C{static_cast<float>(RP.GetX()), static_cast<float>(RP.GetY()), static_cast<float>(RP.GetZ())}, V{RV.GetX(), RV.GetY(), RV.GetZ()};
        for (int owner = 0; owner < 16; ++owner) {
            auto& PAIR = g_portals[owner];
            if (!PAIR.p[0].on || !PAIR.p[1].on)
                continue;
            bool sent = false;
            for (int side = 0; side < 2 && !sent; ++side) {
                const auto& A = PAIR.p[side];
                const auto& B = PAIR.p[1 - side];
                const Vec3  REL = C - A.pos;
                const float D = dot(REL, A.n), X = dot(REL, A.right), Y = dot(REL, A.up);
                if (D <= 0.f || D > 0.5f || dot(V, A.n) > -0.3f || (X * X) / (PORTAL_HW * PORTAL_HW) + (Y * Y) / (PORTAL_HH * PORTAL_HH) > 0.85f)
                    continue;
                const Vec3 OUT = B.pos + B.right * -X + B.up * Y + B.n * 0.5f;
                const Vec3 NV = portalMapDir(A, B, V);
                g_bodyIf->SetPosition(BODY, JPH::RVec3(OUT.x, OUT.y, OUT.z), JPH::EActivation::Activate);
                g_bodyIf->SetLinearVelocity(BODY, JPH::Vec3(NV.x, NV.y, NV.z));
                soundPlay(SND_PORTAL_ENTER, OUT, 0.5f);
                sent = true;
            }
            if (sent)
                break;
        }
    }
}

// The renderer gets every open portal each frame. It works out what can be seen through each.
static void portalPublish(float dt) {
    std::vector<GLScene::SPortalSpec> specs;
    float mine[2][3], theirs[3];
    CHud::portalColor(0, mine[0]);
    CHud::portalColor(1, mine[1]);
    const int ME = netMySlot();
    for (int owner = 0; owner < 16; ++owner) {
        auto& PAIR = g_portals[owner];
        const int FIRST = static_cast<int>(specs.size());
        const bool BOTH = PAIR.p[0].on && PAIR.p[1].on;
        for (int side = 0; side < 2; ++side) {
            auto& P = PAIR.p[side];
            if (!P.on)
                continue;
            P.open = std::min(P.open + dt / 0.22f, 1.f);
            GLScene::SPortalSpec S;
            S.pos = P.pos;
            S.right = P.right;
            S.up = P.up;
            S.normal = P.n;
            S.halfW = PORTAL_HW;
            S.halfH = PORTAL_HH;
            S.open = 1.f - (1.f - P.open) * (1.f - P.open);
            if (owner == ME)
                S.color = {mine[side][0], mine[side][1], mine[side][2]};
            else {
                CHud::playerPortalColor(owner, side, theirs);
                S.color = {theirs[0], theirs[1], theirs[2]};
            }
            S.partner = BOTH ? FIRST + (1 - side) : -1;
            specs.push_back(S);
        }
        if ((PAIR.p[0].on && PAIR.p[0].open < 1.f) || (PAIR.p[1].on && PAIR.p[1].open < 1.f))
            damageCurrentMonitor();
    }
    g_scene.setPortals(std::move(specs));
}

static void updatePortals(float dt) {
    g_gunRecoil = std::max(g_gunRecoil - dt * 7.f, 0.f);
    portalWalk(dt);
    portalProps();
    if (g_launchVel.x != 0.f || g_launchVel.z != 0.f) {
        // Landing ends a flight at once. In the air it fades slowly.
        const float KEEP = std::exp(-dt * (g_grounded ? 9.f : 0.12f));
        g_launchVel = g_launchVel * KEEP;
        if (dot(g_launchVel, g_launchVel) < 0.01f)
            g_launchVel = {};
    }
    portalPublish(dt);
    {
        // The player's own figure, seen only through a portal.
        const auto& CAM = g_scene.camera();
        static float s_walk = 0.f, s_speed = 0.f;
        Vec3 vel{};
        if (g_bodyIf && !g_playerBody.IsInvalid()) {
            const auto V = g_bodyIf->GetLinearVelocity(g_playerBody);
            vel = {V.GetX(), 0.f, V.GetZ()};
        }
        s_speed += (std::sqrt(dot(vel, vel)) - s_speed) * std::min(dt * 8.f, 1.f);
        s_walk = std::fmod(s_walk + s_speed * dt * 4.6f, 6.2831853f);
        GLScene::SAvatar SELF;
        SELF.feet = {CAM.position.x, CAM.position.y - Camera::kEyeHeight, CAM.position.z};
        SELF.yaw = CAM.yaw;
        SELF.pitch = CAM.pitch;
        SELF.id = static_cast<uint8_t>(netMySlot());
        SELF.speed = s_speed;
        SELF.walk = s_walk;
        SELF.gun = g_gun;
        g_scene.setSelfFigure(SELF);
    }
    float a[3], b[3];
    CHud::portalColor(0, a);
    CHud::portalColor(1, b);
    if (g_gravTool && !g_gun) {
        // The gravity tool wears the second colour on both collars.
        a[0] = b[0];
        a[1] = b[1];
        a[2] = b[2];
    }
    const bool SHOW = (g_gun || g_gravTool) && !g_using && g_arcShow <= 0.f && !pointerFree() && g_wristRaise < 0.05f && !g_pod.riding;
    g_scene.setGun(SHOW, g_gunRecoil, Vec3{a[0], a[1], a[2]}, Vec3{b[0], b[1], b[2]});
}

// The gravity tool: pulls a loose thing to the hand from across a room, and shoves everything ahead away.
static constexpr float GRAVITY_REACH = 30.f, GRAVITY_PUSH_REACH = 12.f, GRAVITY_PUSH_SPEED = 15.f;

static size_t gravityTarget() {
    const auto& CAM = g_scene.camera();
    const Vec3  EYE = CAM.position, DIR = CAM.centerRay();
    const auto  LOOSE = modelRayHit(EYE, DIR, true);
    if (!LOOSE.hit || LOOSE.dist > GRAVITY_REACH || LOOSE.index >= g_sceneObjects.size() || !g_sceneObjects[LOOSE.index].physics)
        return SIZE_MAX;
    // A wall in the way blocks it.
    const auto WALL = staticRay(EYE, DIR, LOOSE.dist);
    return WALL.hit ? SIZE_MAX : LOOSE.index;
}

static bool gravitySees() {
    return gravityTarget() != SIZE_MAX;
}

static void gravityPull() {
    const size_t I = gravityTarget();
    g_gunRecoil = 0.6f;
    if (I == SIZE_MAX)
        return;
    soundPlay(SND_PORTAL_ENTER, g_scene.camera().position, 0.5f);
    grabProp(I);
    g_mapGrabDist = 2.0f;
}

static void gravityPush() {
    const auto& CAM = g_scene.camera();
    const Vec3  EYE = CAM.position, DIR = CAM.centerRay();
    g_gunRecoil = 1.f;
    soundPlay(SND_GUN, EYE, 1.f);
    if (!g_bodyIf)
        return;
    netRefreshProps();
    for (size_t order = 0; order < g_netProps.size(); ++order) {
        const size_t I = g_netProps[order];
        if (I >= g_joltBodies.size() || !g_joltBodies[I].valid || I == g_mapGrabIndex)
            continue;
        const auto  BODY = g_joltBodies[I].body;
        const auto  RP = g_bodyIf->GetCenterOfMassPosition(BODY);
        const Vec3  TO{static_cast<float>(RP.GetX()) - EYE.x, static_cast<float>(RP.GetY()) - EYE.y, static_cast<float>(RP.GetZ()) - EYE.z};
        const float DIST = std::sqrt(dot(TO, TO));
        if (DIST < 0.01f || DIST > GRAVITY_PUSH_REACH || dot(TO, DIR) / DIST < 0.8f || staticRay(EYE, TO * (1.f / DIST), DIST).hit)
            continue;
        const Vec3 SHOVE = (TO * (1.f / DIST) + Vec3{0.f, 0.18f, 0.f}) * (GRAVITY_PUSH_SPEED * (1.f - DIST / (GRAVITY_PUSH_REACH * 1.25f)));
        const auto V = g_bodyIf->GetLinearVelocity(BODY);
        g_bodyIf->SetLinearVelocity(BODY, JPH::Vec3(V.GetX() + SHOVE.x, V.GetY() + SHOVE.y, V.GetZ() + SHOVE.z));
        g_bodyIf->ActivateBody(BODY);
        netSendProp(order);
    }
}

static void portalReset() {
    ghostEnd();
    g_launchVel = {};
    g_gunRecoil = 0.f;
    g_scene.setGun(false, 0.f, {}, {});
}
