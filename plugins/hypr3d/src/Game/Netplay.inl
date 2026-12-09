// Playing together. The host's plugin decides what is true and tells everyone. All of this is checked on arrival:
// anyone with the invite link can send anything, and nothing they send can run a command or touch a window.

enum : unsigned char { EV_PORTAL = 1, EV_LIGHT = 2, EV_POD_REQ = 3, EV_POD_STATE = 4, EV_GRAVITY = 5, EV_SAY = 6, EV_PROP = 7 };

static bool              g_netWasOn = false, g_netToldLink = false;
static ENetState         g_netLastState = ENetState::Off;
static std::vector<uint8_t> g_netKnown;
// g_netProps declared in main.cpp before inl includes
static float             g_netPropTimer = 0.f;
static size_t            g_netPropCursor = 0;
struct SCaption {
    std::string text;
    float       time = 0.f;
};
static SCaption g_captions[16];

static bool netHost() {
    return g_net.active() && g_net.isHost();
}
static bool netGuest() {
    return g_net.active() && !g_net.isHost();
}
static int netMySlot() {
    return g_net.active() ? g_net.slot() : 0;
}

namespace {
struct SWriter {
    std::vector<unsigned char> b;
    explicit SWriter(unsigned char kind) { b.push_back(kind); }
    void u8(unsigned char v) { b.push_back(v); }
    void f(float v) {
        unsigned char o[4];
        std::memcpy(o, &v, 4);
        b.insert(b.end(), o, o + 4);
    }
    void vec(const Vec3& v) {
        f(v.x);
        f(v.y);
        f(v.z);
    }
    void text(const std::string& s, size_t room) {
        const size_t N = std::min(s.size(), room);
        b.insert(b.end(), s.data(), s.data() + N);
    }
};
struct SReader {
    const std::vector<unsigned char>& b;
    size_t at = 1;
    bool   ok = true;
    unsigned char u8() {
        if (at >= b.size()) {
            ok = false;
            return 0;
        }
        return b[at++];
    }
    float f() {
        if (at + 4 > b.size()) {
            ok = false;
            return 0.f;
        }
        float v;
        std::memcpy(&v, b.data() + at, 4);
        at += 4;
        if (!std::isfinite(v) || std::fabs(v) > 100000.f)
            ok = false;
        return v;
    }
    Vec3 vec() {
        const float X = f(), Y = f(), Z = f();
        return {X, Y, Z};
    }
    std::string rest() {
        std::string out(reinterpret_cast<const char*>(b.data()) + at, b.size() - at);
        at = b.size();
        return out;
    }
};
}

// Only valid UTF-8 without control characters reaches the text renderer.
static std::string netCleanText(const std::string& in) {
    std::string out;
    for (size_t i = 0; i < in.size();) {
        const unsigned char C = in[i];
        const size_t N = C < 0x80 ? 1 : (C >> 5) == 6 ? 2 : (C >> 4) == 14 ? 3 : (C >> 3) == 30 ? 4 : 0;
        if (N == 0 || i + N > in.size()) {
            ++i;
            continue;
        }
        bool good = N > 1 || C >= 0x20;
        for (size_t k = 1; k < N; ++k)
            good = good && (static_cast<unsigned char>(in[i + k]) >> 6) == 2;
        if (good)
            out.append(in, i, N);
        i += N;
    }
    return out;
}

static void netSend(const SWriter& W) {
    if (g_net.active())
        g_net.sendEvent(W.b.data(), W.b.size());
}

static SWriter netPortalEvent(int owner, int which) {
    const auto& P = g_portals[owner].p[which];
    SWriter W(EV_PORTAL);
    W.u8(static_cast<unsigned char>(owner));
    W.u8(static_cast<unsigned char>(which));
    W.u8(P.on ? 1 : 0);
    W.vec(P.pos);
    W.vec(P.n);
    W.vec(P.up);
    return W;
}

static void netPortal(int owner, int which) {
    netSend(netPortalEvent(owner, which));
}

static void netLight(const std::string& name, bool on) {
    SWriter W(EV_LIGHT);
    W.u8(on ? 1 : 0);
    W.text(name, 64);
    netSend(W);
}

static void netGravity(size_t zone, size_t level) {
    SWriter W(EV_GRAVITY);
    W.u8(static_cast<unsigned char>(zone));
    W.u8(static_cast<unsigned char>(level));
    netSend(W);
}

static void netPodState() {
    SWriter W(EV_POD_STATE);
    W.u8(static_cast<unsigned char>(g_pod.stop + 1));
    W.u8(static_cast<unsigned char>(g_pod.dest + 1));
    W.u8(static_cast<unsigned char>(g_pod.state));
    W.f(g_pod.y);
    W.f(g_pod.t);
    W.f(g_pod.fromY);
    netSend(W);
}

static SWriter netPropEvent(size_t order) {
    const size_t I = g_netProps[order];
    const auto&  O = g_sceneObjects[I];
    Vec3         vel{};
    if (g_bodyIf && I < g_joltBodies.size() && g_joltBodies[I].valid) {
        const auto V = g_bodyIf->GetLinearVelocity(g_joltBodies[I].body);
        vel = {V.GetX(), V.GetY(), V.GetZ()};
    }
    SWriter W(EV_PROP);
    W.u8(static_cast<unsigned char>(order & 0xff));
    W.u8(static_cast<unsigned char>(order >> 8));
    W.vec(O.position);
    W.vec(O.rotationDeg);
    W.vec(vel);
    return W;
}

static void netSendProp(size_t order) {
    netSend(netPropEvent(order));
}

static void netRefreshProps() {
    size_t count = 0;
    for (const auto& O : g_sceneObjects)
        count += O.physics ? 1 : 0;
    if (count == g_netProps.size())
        return;
    g_netProps.clear();
    for (size_t i = 0; i < g_sceneObjects.size(); ++i)
        if (g_sceneObjects[i].physics)
            g_netProps.push_back(i);
    std::sort(g_netProps.begin(), g_netProps.end(), [](size_t A, size_t B) { return g_sceneObjects[A].name < g_sceneObjects[B].name; });
}

// Tells everyone how things stand. Sending it all again harms nobody, so a new arrival just gets the whole lot.
static void netSnapshot() {
    for (int owner = 0; owner < 16; ++owner)
        for (int which = 0; which < 2; ++which)
            if (g_portals[owner].p[which].on)
                netPortal(owner, which);
    g_scene.pipeline().forEachLight([](const std::string& name, bool on) {
        if (!on)
            netLight(name, false);
    });
    for (size_t i = 0; i < g_gravityZones.size(); ++i)
        netGravity(i, g_gravityZones[i].at);
    netPodState();
    netRefreshProps();
    for (size_t i = 0; i < g_netProps.size() && i < 300; ++i)
        netSend(netPropEvent(i));
}

static void netApply(const SNetEvent& E) {
    SReader R{E.data};
    if (E.data.empty())
        return;
    switch (E.data[0]) {
        case EV_PORTAL: {
            int         owner = R.u8();
            const int   WHICH = R.u8(), ON = R.u8();
            const Vec3  POS = R.vec(), N = R.vec(), UP = R.vec();
            if (netHost())
                owner = E.from; // a player can only move their own portals
            if (!R.ok || owner >= 16 || WHICH > 1 || owner == netMySlot())
                return;
            if (ON && (std::fabs(dot(N, N) - 1.f) > 0.01f || std::fabs(dot(UP, UP) - 1.f) > 0.01f || std::fabs(dot(N, UP)) > 0.01f))
                return;
            auto& P = g_portals[owner].p[WHICH];
            P.on = ON != 0;
            if (P.on) {
                const bool MOVED = !(P.pos == POS);
                P.pos = POS;
                P.n = N;
                P.up = UP;
                P.right = normalize(cross(UP, N));
                if (MOVED) {
                    P.open = 0.f;
                    soundPlay(SND_PORTAL_OPEN, POS, 1.f);
                }
            }
            if (netHost())
                netPortal(owner, WHICH);
            damageCurrentMonitor();
            break;
        }
        case EV_LIGHT: {
            const bool        ON = R.u8() != 0;
            const std::string NAME = R.rest();
            if (!R.ok || NAME.empty() || NAME.size() > 64)
                return;
            g_scene.pipeline().setLightOn(NAME, ON); // an unknown name does nothing
            if (netHost())
                netLight(NAME, ON);
            damageCurrentMonitor();
            break;
        }
        case EV_POD_REQ: {
            const int DEST = R.u8();
            if (R.ok && netHost() && DEST < static_cast<int>(g_podStops.size()))
                podSend(DEST, false);
            break;
        }
        case EV_POD_STATE: {
            const int  STOP = R.u8() - 1, DEST = R.u8() - 1, STATE = R.u8();
            const float Y = R.f(), T = R.f(), FROM = R.f();
            const int  N = static_cast<int>(g_podStops.size());
            if (!R.ok || netHost() || N == 0 || STOP < -1 || STOP >= N || DEST < -1 || DEST >= N || STATE < 1 || STATE > 4 || T < 0.f || T > 1.f)
                return;
            netApplyPod(STOP, DEST, static_cast<EPodState>(STATE), Y, T, FROM);
            break;
        }
        case EV_GRAVITY: {
            const size_t ZONE = R.u8(), LEVEL = R.u8();
            if (!R.ok || ZONE >= g_gravityZones.size() || LEVEL >= g_gravityZones[ZONE].levels.size())
                return;
            g_gravityZones[ZONE].at = LEVEL;
            if (netHost())
                netGravity(ZONE, LEVEL);
            break;
        }
        case EV_SAY: {
            int owner = R.u8();
            if (netHost())
                owner = E.from;
            const std::string TEXT = netCleanText(R.rest());
            if (!R.ok || owner >= 16 || TEXT.size() > 170)
                return;
            g_captions[owner] = {TEXT, 4.f + 0.06f * static_cast<float>(TEXT.size())};
            if (netHost()) {
                SWriter W(EV_SAY);
                W.u8(static_cast<unsigned char>(owner));
                W.text(TEXT, 170);
                netSend(W);
            }
            damageCurrentMonitor();
            break;
        }
        case EV_PROP: {
            const size_t ORDER = R.u8();
            const size_t INDEX = ORDER | (static_cast<size_t>(R.u8()) << 8);
            const Vec3   POS = R.vec(), ROT = R.vec(), VEL = R.vec();
            netRefreshProps();
            if (!R.ok || INDEX >= g_netProps.size())
                return;
            const size_t I = g_netProps[INDEX];
            if (I == g_mapGrabIndex || I >= g_joltBodies.size() || !g_joltBodies[I].valid || !g_bodyIf)
                return;
            const float SPEED2 = dot(VEL, VEL);
            if (SPEED2 > 40000.f)
                return;
            g_sceneObjects[I].position = POS;
            g_sceneObjects[I].rotationDeg = ROT;
            g_scene.setSceneObjectTransform(I, POS, ROT);
            g_bodyIf->SetPositionAndRotation(g_joltBodies[I].body, JPH::RVec3(POS.x, POS.y, POS.z), eulerToQuat(ROT), JPH::EActivation::Activate);
            g_bodyIf->SetLinearVelocity(g_joltBodies[I].body, JPH::Vec3(VEL.x, VEL.y, VEL.z));
            if (netHost()) {
                // Everyone else follows. The sender already has it.
                netSend(netPropEvent(INDEX));
            }
            damageCurrentMonitor();
            break;
        }
        default: break;
    }
}

// Loose things in motion: the host reports them, and whoever carries one reports that one.
static void netProps(float dt) {
    g_netPropTimer += dt;
    if (g_netPropTimer < 0.1f)
        return;
    g_netPropTimer = 0.f;
    netRefreshProps();
    if (g_netProps.empty())
        return;
    if (g_mapGrabIndex != SIZE_MAX) {
        const auto IT = std::find(g_netProps.begin(), g_netProps.end(), g_mapGrabIndex);
        if (IT != g_netProps.end())
            netSend(netPropEvent(static_cast<size_t>(IT - g_netProps.begin())));
    }
    if (!netHost() || !g_bodyIf)
        return;
    int sent = 0;
    for (size_t step = 0; step < g_netProps.size() && sent < 8; ++step) {
        g_netPropCursor = (g_netPropCursor + 1) % g_netProps.size();
        const size_t I = g_netProps[g_netPropCursor];
        if (I < g_joltBodies.size() && g_joltBodies[I].valid && I != g_mapGrabIndex && g_bodyIf->IsActive(g_joltBodies[I].body)) {
            netSend(netPropEvent(g_netPropCursor));
            ++sent;
        }
    }
}

static void netToast(const std::string& text, float seconds = 4.f) {
    g_toast = text;
    g_toastTime = seconds;
    damageCurrentMonitor();
}

static void netForget(int slot) {
    if (slot >= 0 && slot < 16) {
        g_portals[slot] = {};
        g_captions[slot] = {};
        g_voiceLevel[slot] = 1.f;
        g_voiceOff[slot] = false;
    }
}

// One word for the state of the microphone, on screen for as long as there is a game.
static void netMicChip(SHudState& H) {
    if (!g_net.active() || g_net.state() != ENetState::Playing)
        return;
    if (netHost() && g_net.players().empty())
        return;
    else if (g_micMuted) {
        H.chip = "Muted. Press M to talk";
        H.chipKind = 1;
    } else if (g_radioHeld) {
        H.chip = "Radio: everyone hears you";
        H.chipKind = 2;
    } else
        H.chip = "Mic on";
}

// Back to the player's own station, as they left it.
static void netBackToSolo() {
    const bool WAS_GUEST = netGuest();
    g_radioHeld = false;
    g_net.close();
    fireOnUse("arc:net:stopped");
    g_scene.setAvatars({});
    g_netKnown.clear();
    for (int i = 1; i < 16; ++i)
        netForget(i);
    if (WAS_GUEST) {
        netForget(0);
        netLoadSave();
    }
    if (g_arcOpen)
        rebuildArc();
}

// Leaving the room leaves the game. A host's station is kept as it stands.
static void netRoomClosed() {
    netWriteSave();
    if (!g_net.active())
        return;
    g_net.sendLeave();
    const bool WAS_GUEST = netGuest();
    g_net.close();
    g_scene.setAvatars({});
    g_netKnown.clear();
    for (int i = WAS_GUEST ? 0 : 1; i < 16; ++i)
        netForget(i);
    announceView("arc:net:stopped");
}

// Every tick while connected: reads the helper, follows the host, and tells the helper where this player stands.
static void netTick(float dt) {
    static float s_sendTimer = 0.f;
    s_sendTimer += dt;
    if (s_sendTimer >= 0.05f) {
        s_sendTimer = 0.f;
        const auto& CAM = g_scene.camera();
        g_net.sendPose(CAM.position, CAM.yaw, CAM.pitch,
                       static_cast<uint8_t>(((g_gun || g_gravTool) ? CNetClient::kFlagGun : 0) | (g_micMuted ? CNetClient::kFlagMuted : 0) | (g_radioHeld ? CNetClient::kFlagRadio : 0)));
    }
    g_net.update(dt);
    for (const auto& E : g_net.takeEvents())
        netApply(E);

    const ENetState STATE = g_net.state();
    if (STATE != g_netLastState) {
        if (STATE == ENetState::Playing && g_net.isHost())
            netToast(g_netToldLink ? "Friends can reach you again" : "Invite link copied. Send it to a friend.", 5.f);
        else if (STATE == ENetState::Playing) {
            for (int i = 0; i < 16; ++i)
                netForget(i);
            g_micMuted = false;
            netToast("You joined the game. Your mic is on, press M to mute.", 5.f);
        }
        g_netToldLink = g_netToldLink || STATE == ENetState::Playing;
        g_netLastState = STATE;
        if (g_arcOpen)
            rebuildArc();
    }
    if (STATE == ENetState::Connecting && g_net.isHost() && g_net.reason() == ENetReason::RelayDown && g_toastTime <= 0.f)
        netToast("Friends cannot reach you right now. Still trying.", 4.f);
    if (STATE == ENetState::Ended) {
        const ENetReason WHY = g_net.reason();
        netToast(WHY == ENetReason::Full       ? "That game is full"
                     : WHY == ENetReason::HostGone ? "The game ended. You are back in your own station."
                                                   : "Could not reach that game. Ask your friend if it is still open.",
                 6.f);
        netBackToSolo();
        return;
    }

    // Who came and went.
    std::vector<uint8_t> now;
    for (const auto& P : g_net.players()) {
        now.push_back(P.id);
        if (std::find(g_netKnown.begin(), g_netKnown.end(), P.id) == g_netKnown.end()) {
            netToast(P.name + " joined. Your mic is on, press M to mute.");
            if (netHost())
                netSnapshot();
            if (g_arcOpen)
                rebuildArc();
        }
    }
    for (const uint8_t ID : g_netKnown)
        if (std::find(now.begin(), now.end(), ID) == now.end()) {
            netForget(ID);
            if (netHost())
                for (int which = 0; which < 2; ++which)
                    netPortal(ID, which);
            if (g_arcOpen)
                rebuildArc();
        }
    g_netKnown = std::move(now);

    netProps(dt);

    std::vector<GLScene::SAvatar> avatars;
    for (const auto& P : g_net.players()) {
        GLScene::SAvatar A;
        A.feet = {P.eye.x, P.eye.y - Camera::kEyeHeight, P.eye.z};
        A.yaw = P.yaw;
        A.pitch = P.pitch;
        A.id = P.id;
        A.speed = P.speed;
        A.walk = P.walk;
        A.gun = (P.flags & CNetClient::kFlagGun) != 0;
        avatars.push_back(A);
    }
    g_scene.setAvatars(std::move(avatars));
}

// Name tags and what someone just said, standing in the room above each figure.
static void netPlayerCards(std::vector<GLScene::SCard>& cards, float dt) {
    if (!g_net.active())
        return;
    for (auto& C : g_captions)
        C.time = std::max(C.time - dt, 0.f);
    const Vec3 EYE = g_scene.camera().position;
    for (const auto& P : g_net.players()) {
        const Vec3  HEAD{P.eye.x, P.eye.y + 0.32f, P.eye.z};
        const Vec3  TO = HEAD - EYE;
        const float DIST = std::sqrt(dot(TO, TO));
        if (DIST < 0.2f || DIST > 60.f)
            continue;
        const float SCALE = std::clamp(DIST * 0.62f, 0.7f, 5.f);
        const Vec3  FACE = TO * (1.f / DIST);
        GLScene::SCard TAG;
        TAG.id = "tag:" + std::to_string(P.id);
        TAG.kind = 4;
        TAG.title = P.name;
        TAG.lit = (P.flags & CNetClient::kFlagTalking) != 0;
        TAG.overlay = false;
        TAG.height = 0.066f * SCALE;
        TAG.width = (0.11f + 0.0165f * static_cast<float>(P.name.size())) * SCALE;
        TAG.center = HEAD;
        TAG.facing = FACE;
        cards.push_back(TAG);
        const auto& SAY = g_captions[P.id];
        if (SAY.time > 0.f && !SAY.text.empty()) {
            GLScene::SCard C;
            C.id = "say:" + std::to_string(P.id);
            C.kind = 5;
            C.title = SAY.text;
            C.overlay = false;
            const int LINES = 1 + static_cast<int>(SAY.text.size()) / 34;
            C.width = 0.56f * SCALE;
            C.height = (0.042f + 0.04f * LINES) * SCALE;
            C.center = HEAD + Vec3{0.f, TAG.height * 0.5f + C.height * 0.5f + 0.012f * SCALE, 0.f};
            C.facing = FACE;
            C.alpha = std::min(SAY.time * 2.f, 1.f);
            cards.push_back(C);
        }
    }
}

// What is kept between visits. The host's or solo player's station only: a guest's game is someone else's.
static std::string netSavePath() {
    if (const char* SAVE = std::getenv("OPAL_3D_SAVE"))
        return SAVE;
    const char* HOME = std::getenv("HOME");
    const char* STATE = std::getenv("OPAL_STATE_DIR");
    return (STATE ? std::string{STATE} : std::string{HOME ? HOME : "/tmp"} + "/.local/state/opal") + "/hypr3d-save.txt";
}

static void netWriteSave() {
    if (netGuest())
        return;
    const std::string PATH = netSavePath();
    std::ofstream     OUT(PATH + ".tmp");
    if (!OUT)
        return;
    g_scene.pipeline().forEachLight([&](const std::string& name, bool on) {
        if (!on)
            OUT << "light " << name << "\n";
    });
    for (const auto& Z : g_gravityZones)
        OUT << "gravity " << Z.name << " " << Z.at << "\n";
    for (int which = 0; which < 2; ++which) {
        const auto& P = g_portals[0].p[which];
        if (P.on)
            OUT << "portal " << which << " " << P.pos.x << " " << P.pos.y << " " << P.pos.z << " " << P.n.x << " " << P.n.y << " " << P.n.z << " " << P.up.x << " " << P.up.y << " " << P.up.z << "\n";
    }
    for (const auto& O : g_sceneObjects)
        if (O.physics)
            OUT << "prop " << O.name << " " << O.position.x << " " << O.position.y << " " << O.position.z << " " << O.rotationDeg.x << " " << O.rotationDeg.y << " " << O.rotationDeg.z << "\n";
    OUT.close();
    std::rename((PATH + ".tmp").c_str(), PATH.c_str());
}

static bool g_saveWanted = false;

// Applied once the world's bodies exist.
static void netLoadSave() {
    g_saveWanted = true;
}

static void netApplySave() {
    if (!g_saveWanted || !g_bodyIf)
        return;
    for (size_t i = 0; i < g_sceneObjects.size(); ++i)
        if (g_sceneObjects[i].physics && (i >= g_joltBodies.size() || !g_joltBodies[i].valid))
            return;
    g_saveWanted = false;
    std::ifstream IN(netSavePath());
    std::string   KIND;
    const auto    FINITE = [](std::initializer_list<float> V) { return std::all_of(V.begin(), V.end(), [](float v) { return std::isfinite(v) && std::fabs(v) < 100000.f; }); };
    g_scene.pipeline().forEachLight([](const std::string& name, bool) { g_scene.pipeline().setLightOn(name, true); });
    while (IN >> KIND) {
        if (KIND == "light") {
            std::string name;
            if (IN >> name)
                g_scene.pipeline().setLightOn(name, false);
        } else if (KIND == "gravity") {
            std::string name;
            size_t      at = 0;
            if (IN >> name >> at)
                for (auto& Z : g_gravityZones)
                    if (Z.name == name && at < Z.levels.size())
                        Z.at = at;
        } else if (KIND == "portal") {
            int   which = 0;
            float V[9];
            if ((IN >> which >> V[0] >> V[1] >> V[2] >> V[3] >> V[4] >> V[5] >> V[6] >> V[7] >> V[8]) && (which == 0 || which == 1) && FINITE({V[0], V[1], V[2], V[3], V[4], V[5], V[6], V[7], V[8]})) {
                auto& P = g_portals[0].p[which];
                P.on = true;
                P.pos = {V[0], V[1], V[2]};
                P.n = normalize(Vec3{V[3], V[4], V[5]});
                P.up = normalize(Vec3{V[6], V[7], V[8]});
                P.right = normalize(cross(P.up, P.n));
                P.open = 1.f;
            }
        } else if (KIND == "prop") {
            std::string name;
            float       V[6];
            if ((IN >> name >> V[0] >> V[1] >> V[2] >> V[3] >> V[4] >> V[5]) && FINITE({V[0], V[1], V[2], V[3], V[4], V[5]}))
                for (size_t i = 0; i < g_sceneObjects.size(); ++i)
                    if (g_sceneObjects[i].physics && g_sceneObjects[i].name == name) {
                        const Vec3 POS{V[0], V[1], V[2]}, ROT{V[3], V[4], V[5]};
                        g_sceneObjects[i].position = POS;
                        g_sceneObjects[i].rotationDeg = ROT;
                        g_scene.setSceneObjectTransform(i, POS, ROT);
                        g_bodyIf->SetPositionAndRotation(g_joltBodies[i].body, JPH::RVec3(POS.x, POS.y, POS.z), eulerToQuat(ROT), JPH::EActivation::DontActivate);
                    }
        } else {
            std::string skip;
            std::getline(IN, skip);
        }
    }
}
