// The player's actions in a world: aim, prompts, click to use, hold to carry. Included by main.cpp.

static bool  g_gravTool = false, g_gun = false, g_portalHover = false, g_portalTipShown = false;
static float g_gunRecoil = 0.f;
static Vec3  g_launchVel{}, g_portalPush{};
static void  portalFire(int which);
static void  gravityPull();
static void  gravityPush();
static bool  gravitySees();
static void  portalClearOwn();
static bool  portalPlaced(int which);
static bool  staticRayClear(const Vec3& from, const Vec3& dir, float len);
static void  portalReset();
static void  updatePortals(float dt);
static int   netMySlot();
static bool  netHost();
static bool  netGuest();
static void  netPortal(int owner, int which);
static void  netLight(const std::string& name, bool on);
static void  netGravity(size_t zone, size_t level);
static void  netPodState();
static void  netTick(float dt);
static void  netLoadSave();
static void  netWriteSave();
static void  netApplySave();
static void  netPlayerCards(std::vector<GLScene::SCard>& cards, float dt);
static void  rebuildArc();
static void  netBackToSolo();

// The panels' pages. The top rows stay on every page, so the grid never has to grow.
enum class EArcPage : uint8_t { Home, People, Station, Opal };
static EArcPage    g_arcPage = EArcPage::Home;
static Vec3        g_arcEye{}, g_arcFlat{0.f, 0.f, -1.f};
static bool        g_nameEdit = false, g_clipHasLink = false, g_joinHint = false;
static std::string g_nameDraft;
static float       g_peekTimer = 0.f;

static std::string g_netName = "Player";
static bool        g_micMuted = false, g_radioHeld = false, g_voiceOff[16] = {};
static float       g_voiceLevel[16] = {1.f, 1.f, 1.f, 1.f, 1.f, 1.f, 1.f, 1.f, 1.f, 1.f, 1.f, 1.f, 1.f, 1.f, 1.f, 1.f};
enum : uint8_t { SND_FOOTSTEP, SND_DOOR, SND_CHIME, SND_MOTOR, SND_HUM, SND_PORTAL_OPEN, SND_PORTAL_ENTER, SND_GUN, SND_THUD, SND_AIR, SND_PORTAL_HUM, SND_REFUSE };
struct SSoundSpot {
    uint8_t sound = 0;
    Vec3    at{};
    float   gain = 1.f;
};

static std::vector<SSoundSpot> g_soundSpots;
static void soundPlay(uint8_t sound, const Vec3& at, float gain);
static void updateRoomSound(float dt);
static void netMicChip(SHudState& H);
static bool g_jetOn = false;

enum class EAimKind : uint8_t { None, Window, Hotspot, Prop, EmptyScreen, Seat, Card };
struct SAim {
    EAimKind       kind = EAimKind::None;
    std::uintptr_t window = 0;
    size_t         index = SIZE_MAX;
    float          dist = 0.f;
};

static constexpr float REACH_HOTSPOT = 4.5f, REACH_PROP = 3.5f, REACH_SEAT = 3.2f, HOLD_SECONDS = 0.22f;

static SAim  g_aimNow;
static SAim  g_pressAim;
static bool  g_pressDown = false;
static float g_pressTime = 0.f;
static bool  g_helpOpen = false;
static float g_hintTime = 8.f;
static bool  g_freeCursor = false, g_autoFreed = false;
static float g_pendingTime = 0.f;

// Stepping in to use a window, and back to where the player stood.
struct SUseMove {
    bool  active = false, leaving = false;
    float t = 0.f;
    Vec3  fromPos{}, toPos{};
    float fromYaw = 0.f, toYaw = 0.f, fromPitch = 0.f, toPitch = 0.f;
};
static SUseMove       g_useMove;
static bool           g_using = false;
static bool           g_centred = false; // the player asked to face the window
static std::uintptr_t g_usingId = 0;
static Vec3           g_homePos{};
static float          g_homeYaw = 0.f, g_homePitch = 0.f;
static bool           g_savedFlying = false, g_savedCollision = true;
static float          g_useBannerTime = 0.f;

// Sitting. The player stands up where they stood before they sat, which is known to be free.
static long  g_seat = -1;
static Vec3  g_seatHomePos{};
static float g_seatHomeYaw = 0.f, g_seatHomePitch = 0.f;
static bool  g_seatSavedFlying = false, g_seatSavedCollision = true;

// The player's panels. The world's script supplies the apps and what the system is doing; here they stand, get aimed at and get clicked.
struct SArcItem {
    std::string id, title, sub, iconFile;
};
static std::vector<SArcItem> g_arcItems;
static bool                  g_arcOpen = false;
static Vec3                  g_arcAnchor{};
struct SArcCard {
    GLScene::SCard card;
    Vec3           base{};
    float          hover = 0.f;
    std::string    action, action2; // what a click and a right click do, in plain words
};
static std::vector<SArcCard> g_arcCards;
static std::vector<SArcCard> g_pinned;
static std::vector<SArcCard> g_podCards; // the panel inside the capsule
// Which list an aimed panel is in: 0 the player's panels, 1 pinned, 2 the capsule.
static std::vector<SArcCard>& cardList(std::uintptr_t which) {
    return which == 2 ? g_podCards : which == 1 ? g_pinned : g_arcCards;
}
static float                 g_arcShow = 0.f; // 0 put away, 1 standing
static float                 g_aimU = 0.f;    // where along an aimed panel the crosshair is
static std::string           g_ping;            // a message waiting on the watch, until it is read
static float                 g_pingRaise = 0.f; // how much longer it holds the watch up by itself
static bool                  g_pingNew = false;
static float                 g_launchIntent = 0.f; // the player just asked for an app, so the next window is theirs
static float                 g_statusTimer = 0.f;
static bool                  g_wantStatus = false;
struct SSystemStatus {
    float       volume = -1.f;
    bool        muted = false, playing = false;
    std::string mediaTitle, mediaArtist, weather, weatherText;
    int         unread = 0;
};
static SSystemStatus         g_status;
struct SWatchPage {
    std::string kind, title, sub, icon, action, action2;
    std::uintptr_t window = 0;
    float       arrow = -1000.f;
};
static std::vector<SWatchPage> g_watchPages;
static bool                  g_wristHeld = false;
static bool                  g_wristKey = false; // Q is down, not yet long enough to mean the watch
static float                 g_wristHold = 0.f;
static float                 g_wristRaise = 0.f;
static constexpr float       WRIST_HOLD_SECONDS = 0.2f;
// Windows the player has already seen. A window new to this list that has the keyboard is one they just opened.
static std::unordered_set<std::uintptr_t> g_knownWindows;
static bool                  g_knownReady = false;
static int                   g_watchCursor = 0;
static constexpr float       ARC_RADIUS = 1.25f, ARC_LEAVE = 3.5f;
static void                  updateShell3D(float dt);
static void                  refreshStatus();
static void                  placePlayer(const Vec3& eye, float yaw, float pitch);
static void                  standUp();
static void                  beginUse(std::uintptr_t id, bool centre);
static std::string           windowLabel(std::uintptr_t id);

// The world's named places: where the player is, and where the watch and the panels can take them.
struct SPlace {
    std::string name;
    Vec3        eye{}, lo{}, hi{};
    float       yawDeg = 0.f;
};
static std::vector<SPlace> g_places;

static int placeIndexFor(const Vec3& p) {
    for (size_t i = 0; i < g_places.size(); ++i) {
        const auto& R = g_places[i];
        if (p.x >= R.lo.x && p.x <= R.hi.x && p.z >= R.lo.z && p.z <= R.hi.z && p.y >= R.lo.y - 0.5f && p.y <= R.hi.y + 2.f)
            return static_cast<int>(i);
    }
    return -1;
}

static std::string placeNameFor(const Vec3& p) {
    const int I = placeIndexFor(p);
    return I >= 0 ? g_places[I].name : std::string{"Corridor"};
}

static void warpToPlace(size_t index) {
    if (index >= g_places.size())
        return;
    if (g_seat >= 0) {
        g_seat = -1;
        g_playerFlying = g_seatSavedFlying;
        g_playerCollision = g_seatSavedCollision;
    }
    g_useMove = {};
    g_centred = false;
    placePlayer(g_places[index].eye, g_places[index].yawDeg * 0.0174532925f, 0.f);
    damageCurrentMonitor();
}

static size_t sceneObjectNamed(const std::string& name) {
    for (size_t i = 0; i < g_sceneObjects.size(); ++i)
        if (g_sceneObjects[i].name == name)
            return i;
    return SIZE_MAX;
}

// The elevator. One open car runs up and down a shaft in the atrium, and the player rides it and watches the decks go past.
// Walking up to the shaft on any deck calls it there. A panel on the car lists the decks. Moving objects have no collision, so
// the car has its own physics floor, and a rider is held on the car for the trip.
struct SPodStop {
    std::string name;
    Vec3        at{};
    float       yawDeg = 0.f;
};
enum class EPodState : uint8_t { Down, Open, Closing, Moving, Opening };
struct SPod {
    EPodState state = EPodState::Down;
    float     t = 0.f, y = 0.f, fromY = 0.f;
    int       stop = -1, dest = -1;
    bool      riding = false, savedFlying = false, savedCollision = true;
    Vec3      eyeFrom{};
};
static std::vector<SPodStop> g_podStops;
static SPod                  g_pod;
static JPH::BodyID           g_podFloor;
static constexpr float       POD_RADIUS = 2.35f, POD_CALL = 3.5f, POD_SPEED = 4.5f, POD_GATE_SECONDS = 0.7f, POD_GATE_DROP = 1.25f;

static void podRemoveFloor() {
    if (g_bodyIf && !g_podFloor.IsInvalid()) {
        g_bodyIf->RemoveBody(g_podFloor);
        g_bodyIf->DestroyBody(g_podFloor);
    }
    g_podFloor = JPH::BodyID();
}

static void podEnsureFloor(const Vec3& at) {
    if (!g_bodyIf || !g_podFloor.IsInvalid())
        return;
    JPH::CylinderShapeSettings DISC(0.1f, POD_RADIUS + 0.05f);
    DISC.SetEmbedded();
    auto RES = DISC.Create();
    if (RES.HasError())
        return;
    JPH::BodyCreationSettings BCS(RES.Get(), JPH::RVec3(at.x, at.y - 0.1f, at.z), JPH::Quat::sIdentity(), JPH::EMotionType::Static, LAYER_STATIC);
    auto* B = g_bodyIf->CreateBody(BCS);
    if (!B)
        return;
    g_bodyIf->AddBody(B->GetID(), JPH::EActivation::DontActivate);
    g_podFloor = B->GetID();
}

// gate is how far the gates are down: 0 is shut, 1 is open. Only the deck the car stands at opens its gate.
static void podPose(const Vec3& at, float y, float gate) {
    const size_t CAR = sceneObjectNamed("v_pod"), DOOR = sceneObjectNamed("v_pod_door");
    if (CAR == SIZE_MAX || DOOR == SIZE_MAX)
        return;
    g_sceneObjects[CAR].position = {at.x, y, at.z};
    g_sceneObjects[DOOR].position = {at.x, y - POD_GATE_DROP * gate, at.z};
    for (size_t i = 0; i < g_podStops.size(); ++i) {
        const size_t LANDING = sceneObjectNamed("v_gate_" + std::to_string(i));
        if (LANDING != SIZE_MAX)
            g_sceneObjects[LANDING].position = {g_podStops[i].at.x, g_podStops[i].at.y - (static_cast<int>(i) == g_pod.stop ? POD_GATE_DROP * gate : 0.f), g_podStops[i].at.z};
    }
    if (g_bodyIf && !g_podFloor.IsInvalid())
        g_bodyIf->SetPosition(g_podFloor, JPH::RVec3(at.x, y - 0.1f, at.z), JPH::EActivation::DontActivate);
    damageCurrentMonitor();
}

static void podHide() {
    podRemoveFloor();
    podPose({0.f, 0.f, 0.f}, -500.f, 0.f);
}

static int   podDeckOf(float eyeY);
static float podDistance(const Vec3& eye);

// Sends the car to a deck. A player standing on it goes along.
static void podSend(int dest, bool rider) {
    if (g_pod.state == EPodState::Down || dest < 0 || dest >= static_cast<int>(g_podStops.size()))
        return;
    if (g_pod.state == EPodState::Open && dest == g_pod.stop)
        return;
    if (g_pod.state != EPodState::Open && dest == g_pod.dest)
        return;
    // In someone else's game the car answers to the host. Whoever is aboard rides along when it leaves.
    if (netGuest()) {
        const unsigned char ASK[2] = {3, static_cast<unsigned char>(dest)};
        g_net.sendEvent(ASK, 2);
        return;
    }
    const bool WAS_OPEN = g_pod.state == EPodState::Open;
    g_pod.dest = dest;
    if (WAS_OPEN || g_pod.state == EPodState::Opening) {
        g_pod.state = EPodState::Closing;
        g_pod.t = 0.f;
    } else if (g_pod.state == EPodState::Moving) {
        g_pod.fromY = g_pod.y;
        g_pod.t = 0.f;
    }
    netPodState();
    if (g_pod.riding)
        return;
    const Vec3 ME = g_scene.camera().position;
    rider = rider || (WAS_OPEN && podDeckOf(ME.y) == g_pod.stop && podDistance(ME) < POD_RADIUS + 0.1f);
    if (!rider)
        return;
    g_pod.riding = true;
    g_pod.savedFlying = g_playerFlying;
    g_pod.savedCollision = g_playerCollision;
    g_pod.eyeFrom = g_scene.camera().position;
    g_playerFlying = true;
    g_playerCollision = false;
    s_moveVel = {};
}

// Which deck the player stands at, or -1 between decks.
static int podDeckOf(float eyeY) {
    for (size_t i = 0; i < g_podStops.size(); ++i)
        if (std::fabs(eyeY - (g_podStops[i].at.y + Camera::kEyeHeight)) < 1.4f)
            return static_cast<int>(i);
    return -1;
}

static float podDistance(const Vec3& eye) {
    const Vec3& AT = g_podStops.front().at;
    return std::hypot(eye.x - AT.x, eye.z - AT.z);
}

// Asked from the panel on the car.
static void podGo(int dest) {
    const Vec3 EYE = g_scene.camera().position;
    podSend(dest, g_pod.riding || (podDeckOf(EYE.y) == g_pod.stop && podDistance(EYE) < POD_RADIUS + 0.1f));
}

static void podPlacePlayer(const Vec3& eye) {
    g_scene.camera().position = eye;
    if (g_bodyIf && !g_playerBody.IsInvalid())
        g_bodyIf->SetPosition(g_playerBody, JPH::RVec3(eye.x, eye.y - PLAYER_EYE_OFF, eye.z), JPH::EActivation::Activate);
}

static void updatePod(float dt) {
    if (g_podStops.empty())
        return;
    const Vec3 AT = g_podStops.front().at;
    podEnsureFloor(AT);
    if (g_pod.state == EPodState::Down) {
        // It waits on the deck nearest the station's own floor.
        g_pod.stop = 0;
        for (size_t i = 0; i < g_podStops.size(); ++i)
            if (std::fabs(g_podStops[i].at.y) < std::fabs(g_podStops[static_cast<size_t>(g_pod.stop)].at.y))
                g_pod.stop = static_cast<int>(i);
        g_pod.y = g_podStops[static_cast<size_t>(g_pod.stop)].at.y;
        g_pod.state = EPodState::Open;
        podPose(AT, g_pod.y, 1.f);
    }

    const float SECONDS = g_pod.state == EPodState::Moving ? std::max(std::fabs(g_podStops[static_cast<size_t>(g_pod.dest)].at.y - g_pod.fromY) / POD_SPEED, 1.f) : POD_GATE_SECONDS;
    if (g_pod.state != EPodState::Open)
        g_pod.t = std::min(g_pod.t + dt / SECONDS, 1.f);
    const float T = g_pod.t, E = T * T * (3.f - 2.f * T);
    float       gate = 1.f;
    if (g_pod.state == EPodState::Closing)
        gate = 1.f - E;
    else if (g_pod.state == EPodState::Moving) {
        gate = 0.f;
        g_pod.y = g_pod.fromY + (g_podStops[static_cast<size_t>(g_pod.dest)].at.y - g_pod.fromY) * E;
    } else if (g_pod.state == EPodState::Opening)
        gate = E;
    if (g_pod.state != EPodState::Open)
        podPose(AT, g_pod.y, gate);

    auto&      CAM = g_scene.camera();
    const Vec3 EYE = CAM.position;
    const int  DECK = podDeckOf(EYE.y);
    const float D = podDistance(EYE);
    if (g_pod.riding) {
        // Let the rider walk inside the car while it moves and clamp them inside the railing.
        g_keyUp = g_keyDown = false;
        g_pod.eyeFrom.x += s_moveVel.x * dt;
        g_pod.eyeFrom.z += s_moveVel.z * dt;
        const float RX = g_pod.eyeFrom.x - AT.x, RZ = g_pod.eyeFrom.z - AT.z;
        const float RD = std::hypot(RX, RZ), MAX_R = POD_RADIUS - 0.32f;
        if (RD > MAX_R && RD > 0.001f) {
            g_pod.eyeFrom.x = AT.x + RX * (MAX_R / RD);
            g_pod.eyeFrom.z = AT.z + RZ * (MAX_R / RD);
        }
        podPlacePlayer({g_pod.eyeFrom.x, g_pod.y + Camera::kEyeHeight, g_pod.eyeFrom.z});
        if (g_bodyIf && !g_playerBody.IsInvalid())
            g_bodyIf->SetLinearVelocity(g_playerBody, JPH::Vec3::sZero());
    } else if (DECK >= 0) {
        const bool HERE = g_pod.state == EPodState::Open && DECK == g_pod.stop;
        const float DIR_X = D > 0.01f ? (EYE.x - AT.x) / D : 0.f, DIR_Z = D > 0.01f ? (EYE.z - AT.z) / D : 1.f;
        if (!HERE && std::fabs(EYE.x - AT.x) < 1.85f && EYE.z > AT.z + POD_RADIUS - 0.35f && EYE.z < AT.z + POD_RADIUS + 0.28f)
            // Keep the player on the south landing when the gate is shut.
            podPlacePlayer({EYE.x, EYE.y, AT.z + POD_RADIUS + 0.28f});
        else if (!HERE && D < POD_RADIUS + 0.28f)
            podPlacePlayer({AT.x + DIR_X * (POD_RADIUS + 0.28f), EYE.y, AT.z + DIR_Z * (POD_RADIUS + 0.28f)});
        else if (HERE && D < POD_RADIUS + 0.15f && D > POD_RADIUS - 0.28f && !(EYE.z > AT.z + 1.4f && std::fabs(EYE.x - AT.x) < 1.45f))
            // Keep the player inside the car railing except through the open south gate.
            podPlacePlayer({AT.x + DIR_X * (POD_RADIUS - 0.28f), EYE.y, AT.z + DIR_Z * (POD_RADIUS - 0.28f)});
    }

    if (g_pod.state == EPodState::Open) {
        // Anyone walking up to the shaft calls the car, unless someone is standing on it.
        bool aboard = DECK == g_pod.stop && D < POD_RADIUS + 0.1f;
        if (netHost())
            for (const auto& P : g_net.players())
                aboard = aboard || (podDeckOf(P.eye.y) == g_pod.stop && podDistance(P.eye) < POD_RADIUS + 0.1f);
        if (!aboard && !netGuest()) {
            if (DECK >= 0 && DECK != g_pod.stop && D < POD_CALL)
                podSend(DECK, false);
            else if (netHost())
                for (const auto& P : g_net.players()) {
                    const int THEIRS = podDeckOf(P.eye.y);
                    if (THEIRS >= 0 && THEIRS != g_pod.stop && podDistance(P.eye) < POD_CALL) {
                        podSend(THEIRS, false);
                        break;
                    }
                }
        } else if (!aboard && DECK >= 0 && DECK != g_pod.stop && D < POD_CALL) {
            static float s_asked = 0.f;
            s_asked = std::max(s_asked - dt, 0.f);
            if (s_asked <= 0.f) {
                s_asked = 1.f;
                podSend(DECK, false);
            }
        }
        return;
    }
    if (g_pod.t < 1.f)
        return;
    g_pod.t = 0.f;
    switch (g_pod.state) {
        case EPodState::Closing:
            g_pod.state = EPodState::Moving;
            g_pod.fromY = g_pod.y;
            g_pod.stop = -1;
            break;
        case EPodState::Moving:
            g_pod.y = g_podStops[static_cast<size_t>(g_pod.dest)].at.y;
            g_pod.stop = g_pod.dest;
            g_pod.state = EPodState::Opening;
            break;
        case EPodState::Opening:
            g_pod.state = EPodState::Open;
            podPose(AT, g_pod.y, 1.f);
            if (g_pod.riding) {
                g_pod.riding = false;
                g_playerFlying = g_pod.savedFlying;
                g_playerCollision = g_pod.savedCollision;
            }
            break;
        default: break;
    }
}

// The host says the car has moved on. The same timers then run here, so it looks the same on every machine.
static void netApplyPod(int stop, int dest, EPodState state, float y, float t, float fromY) {
    const bool LEAVING = state == EPodState::Closing && g_pod.state == EPodState::Open;
    g_pod.stop = stop;
    g_pod.dest = dest;
    g_pod.state = state;
    g_pod.y = y;
    g_pod.t = t;
    g_pod.fromY = fromY;
    if (LEAVING && !g_pod.riding && !g_podStops.empty()) {
        const Vec3 ME = g_scene.camera().position;
        if (podDistance(ME) < POD_RADIUS + 0.1f && std::fabs(ME.y - (y + Camera::kEyeHeight)) < 1.4f) {
            g_pod.riding = true;
            g_pod.savedFlying = g_playerFlying;
            g_pod.savedCollision = g_playerCollision;
            g_pod.eyeFrom = ME;
            g_playerFlying = true;
            g_playerCollision = false;
            s_moveVel = {};
        }
    }
    damageCurrentMonitor();
}

// Sliding doors. Each doorway is two leaves that slide apart as the player walks up and close behind. Moving objects have no
// collision, so a door never blocks anyone: it opens well before the player reaches it.
struct SDoor {
    std::string a, b;
    Vec3        at{};
    float       yawDeg = 0.f, w = 0.f, open = -1.f;
    size_t      ia = SIZE_MAX, ib = SIZE_MAX;
};
static std::vector<SDoor> g_doors;
static constexpr float    DOOR_NEAR = 3.6f, DOOR_EYE_BAND = 2.5f, DOOR_SPEED = 3.f;

// The scene index of a named leaf. The index is kept, and looked up again only when the kept one no longer matches.
static size_t doorLeaf(size_t& kept, const std::string& name) {
    if (kept >= g_sceneObjects.size() || g_sceneObjects[kept].name != name)
        kept = sceneObjectNamed(name);
    return kept;
}

static void updateDoors(float dt) {
    const Vec3 EYE = g_scene.camera().position;
    for (auto& D : g_doors) {
        const size_t IA = doorLeaf(D.ia, D.a), IB = doorLeaf(D.ib, D.b);
        if (IA == SIZE_MAX || IB == SIZE_MAX)
            continue;
        const auto  CLOSE = [&](const Vec3& P) { return std::hypot(P.x - D.at.x, P.z - D.at.z) < DOOR_NEAR && std::fabs(P.y - (D.at.y + Camera::kEyeHeight)) < DOOR_EYE_BAND; };
        bool        NEAR   = CLOSE(EYE);
        for (const auto& P : g_net.players())
            NEAR = NEAR || CLOSE(P.eye);
        const float TARGET = NEAR ? 1.f : 0.f;
        const bool  FIRST  = D.open < 0.f;
        float       next   = TARGET;
        if (!FIRST) {
            const float STEP = DOOR_SPEED * dt;
            next = D.open < TARGET ? std::min(D.open + STEP, TARGET) : std::max(D.open - STEP, TARGET);
            if (next == D.open)
                continue;
            if (D.open == 0.f || D.open == 1.f)
                soundPlay(SND_DOOR, {D.at.x, D.at.y + 1.2f, D.at.z}, 0.75f);
        }
        D.open = next;
        // ACROSS is the doorway's width direction. Leaf a slides to the left, leaf b to the right.
        const float YAW = D.yawDeg * 0.0174532925f;
        const float AX = std::cos(YAW), AZ = -std::sin(YAW);
        const float T = next * next * (3.f - 2.f * next);
        const float OFFSET = D.w * 0.25f + T * D.w * 0.5f;
        g_sceneObjects[IA].position = {D.at.x - AX * OFFSET, D.at.y, D.at.z - AZ * OFFSET};
        g_sceneObjects[IB].position = {D.at.x + AX * OFFSET, D.at.y, D.at.z + AZ * OFFSET};
        g_sceneObjects[IA].rotationDeg = {0.f, D.yawDeg, 0.f};
        g_sceneObjects[IB].rotationDeg = {0.f, D.yawDeg, 0.f};
        damageCurrentMonitor();
    }
}

// Rooms with their own gravity. A player in a room without any floats and steers with the same keys; loose things float too.
struct SGravityZone {
    std::string        name;
    Vec3               lo{}, hi{};
    std::vector<float> levels;
    size_t             at = 0;
};
static std::vector<SGravityZone> g_gravityZones;
static float                     g_playerGravity = 1.f;
static bool                      g_floating = false, g_floatSavedFlying = false;
static std::string               g_toast;
static float                     g_toastTime = 0.f;

static float gravityAt(const Vec3& p) {
    for (const auto& Z : g_gravityZones)
        if (!Z.levels.empty() && p.x >= Z.lo.x && p.x <= Z.hi.x && p.y >= Z.lo.y - 2.f && p.y <= Z.hi.y && p.z >= Z.lo.z && p.z <= Z.hi.z)
            return Z.levels[Z.at % Z.levels.size()];
    return 1.f;
}

static void updateGravity() {
    if (g_gravityZones.empty())
        return;
    const float HERE = gravityAt(g_scene.camera().position);
    g_playerGravity = HERE;
    const bool BUSY = g_pod.riding || g_seat >= 0 || g_useMove.active || g_centred;
    if (!BUSY && (HERE <= 0.001f) != g_floating) {
        g_floating = HERE <= 0.001f;
        if (g_floating)
            g_floatSavedFlying = g_playerFlying;
        g_playerFlying = g_floating ? true : g_floatSavedFlying;
    }
    if (!g_bodyIf)
        return;
    for (size_t i = 0; i < g_sceneObjects.size() && i < g_joltBodies.size(); ++i) {
        const auto& OBJ = g_sceneObjects[i];
        if (!OBJ.dynamic || !OBJ.physics || !g_joltBodies[i].valid || i == g_mapGrabIndex)
            continue;
        const float WANT = gravityAt(OBJ.position);
        if (g_bodyIf->GetGravityFactor(g_joltBodies[i].body) != WANT) {
            g_bodyIf->SetGravityFactor(g_joltBodies[i].body, WANT);
            g_bodyIf->ActivateBody(g_joltBodies[i].body);
        }
    }
}

// A docked window in client-only fullscreen goes back to plain before it leaves its screen.
static void clearDockedClientFullscreen(std::uintptr_t id) {
    const auto W = Compat::findWindowById(id);
    if (!W || !g_docks.contains(id))
        return;
    if (Fullscreen::controller()->getFullscreenModes(W).client == Fullscreen::FSMODE_FULLSCREEN)
        fireOnUse(dockedFsEvent("off", id));
}

static void summonWindowToPlayer(std::uintptr_t id) {
    auto* E = g_world.find(id);
    if (!E)
        return;
    const auto& CAM = g_scene.camera();
    Vec3        flatF = CAM.forward();
    flatF.y = 0.f;
    flatF = normalize(flatF);
    const Vec3  POS = CAM.position + flatF * 2.0f;
    const float YAW = std::atan2(-flatF.x, -flatF.z);
    clearDockedClientFullscreen(id);
    g_docks.erase(id);
    E->center = POS;
    E->yaw = YAW;
    E->pitch = 0.f;
    E->roll = 0.f;
    g_userPlacedInRoom.insert(id);
    auto& saved = g_savedPoses[id];
    saved.center = POS;
    saved.yaw = YAW;
    saved.pitch = 0.f;
    saved.roll = 0.f;
    damageCurrentMonitor();
}

static void fireOnUse(const std::string& name) {
    if (!g_luaState || !g_hasOnUse)
        return;
    lua_getfield(g_luaState, LUA_REGISTRYINDEX, kOnUseKey);
    if (!lua_isfunction(g_luaState, -1)) {
        lua_pop(g_luaState, 1);
        return;
    }
    lua_pushlstring(g_luaState, name.data(), name.size());
    // A broken world script must be findable, not silent.
    if (lua_pcall(g_luaState, 1, 0, 0) != LUA_OK) {
        const char* WHY = lua_tostring(g_luaState, -1);
        Log::logger->log(Log::ERR, std::format("[hypr3d] on_use({}) failed: {}", name, WHY ? WHY : "unknown error"));
        lua_pop(g_luaState, 1);
    }
}

// Distance along a ray to a box, or -1. Slab test.
static float rayBox(const Vec3& o, const Vec3& d, const Vec3& c, const Vec3& h) {
    float t0 = 0.f, t1 = 1e9f;
    const float OR[3] = {o.x, o.y, o.z}, DR[3] = {d.x, d.y, d.z}, CR[3] = {c.x, c.y, c.z}, HR[3] = {h.x, h.y, h.z};
    for (int i = 0; i < 3; ++i) {
        if (std::fabs(DR[i]) < 1e-6f) {
            if (std::fabs(OR[i] - CR[i]) > HR[i])
                return -1.f;
            continue;
        }
        float a = (CR[i] - HR[i] - OR[i]) / DR[i], b = (CR[i] + HR[i] - OR[i]) / DR[i];
        if (a > b)
            std::swap(a, b);
        t0 = std::max(t0, a);
        t1 = std::min(t1, b);
        if (t0 > t1)
            return -1.f;
    }
    return t0;
}

// Distance along a ray to a screen's rectangle, or -1.
static float rayScreen(const Vec3& o, const Vec3& d, const SScreen& s) {
    const float YAW = s.yawDeg * 0.0174532925f;
    const Vec3  N{std::sin(YAW), 0.f, std::cos(YAW)};
    const float DN = dot(d, N);
    if (DN > -1e-4f)
        return -1.f; // only from the front
    const float T = dot(s.position - o, N) / DN;
    if (T <= 0.f)
        return -1.f;
    const Vec3 P = o + d * T - s.position;
    const Vec3 R{std::cos(YAW), 0.f, -std::sin(YAW)};
    if (std::fabs(dot(P, R)) > s.width * 0.5f || std::fabs(P.y) > s.height * 0.5f)
        return -1.f;
    return T;
}

static long screenUnderAim(const Vec3& o, const Vec3& d, float maxDist) {
    long  best = -1;
    float bestT = maxDist;
    for (size_t i = 0; i < g_screens.size(); ++i) {
        const float T = rayScreen(o, d, g_screens[i]);
        if (T > 0.f && T < bestT) {
            bestT = T;
            best = static_cast<long>(i);
        }
    }
    return best;
}

static bool screenFree(size_t index, std::uintptr_t except = 0) {
    for (const auto& [ID, SC] : g_docks)
        if (SC == index && ID != except)
            return false;
    return true;
}

static SAim computeAim() {
    SAim        best;
    const auto& CAM = g_scene.camera();
    const Vec3  O = CAM.position, D = CAM.centerRay();

    // Everything solid in the way, including what the aim ends on.
    const auto  WORLD = modelRayHit(O, D, false);
    const float WALL = WORLD.hit ? WORLD.dist : 1e9f;

    const World3D::SHit WIN = aimHit();
    float closest = 1e9f;
    if (WIN.hit && WIN.distance < WALL + 0.05f && targetFromHit(WIN.id).window) {
        best = {EAimKind::Window, focusIdFor(WIN.id), SIZE_MAX, WIN.distance};
        closest = WIN.distance;
    }
    if (WORLD.hit && WORLD.dynamic && WORLD.dist < closest && WORLD.dist < REACH_PROP) {
        best = {EAimKind::Prop, 0, WORLD.index, WORLD.dist};
        closest = WORLD.dist;
    }
    for (size_t i = 0; i < g_hotspots.size(); ++i) {
        // A little larger than the switch that shows, so a button is easy to hit.
        const float T = rayBox(O, D, g_hotspots[i].center, g_hotspots[i].half + Vec3{0.18f, 0.18f, 0.18f});
        if (T >= 0.f && T < REACH_HOTSPOT && T < closest && T < WALL + 0.25f) {
            best = {EAimKind::Hotspot, 0, i, T};
            closest = T;
        }
    }
    for (size_t i = 0; i < g_seats.size(); ++i) {
        if (static_cast<long>(i) == g_seat)
            continue;
        const float T = rayBox(O, D, g_seats[i].center, g_seats[i].half);
        if (T >= 0.f && T < REACH_SEAT && T < closest && T < WALL + 0.7f) {
            best = {EAimKind::Seat, 0, i, T};
            closest = T;
        }
    }
    for (size_t i = 0; i < g_screens.size(); ++i) {
        const float T = rayScreen(O, D, g_screens[i]);
        if (T > 0.f && T < 12.f && T < closest && T < WALL + 0.12f && screenFree(i)) {
            best = {EAimKind::EmptyScreen, 0, i, T};
            closest = T;
        }
    }
    // Panels stand in front of everything, so they answer first. Pinned ones stand in the world like anything else.
    const auto HIT_CARD = [&](const GLScene::SCard& C, float& t, float& u) {
        if (C.curveRadius > 0.01f) {
            // Intersect the ray with the vertical cylinder that holds the curved card.
            const float R = C.curveRadius;
            Vec3        FWD{C.facing.x, 0.f, C.facing.z};
            FWD = normalize(FWD);
            const Vec3  AXIS = C.center - FWD * R;
            const float OX = O.x - AXIS.x, OZ = O.z - AXIS.z;
            const float A = D.x * D.x + D.z * D.z;
            if (A < 1e-6f)
                return false;
            const float B = 2.f * (OX * D.x + OZ * D.z);
            const float CC = OX * OX + OZ * OZ - R * R;
            const float DISC = B * B - 4.f * A * CC;
            if (DISC < 0.f)
                return false;
            const float SQ = std::sqrt(DISC);
            const float T1 = (-B + SQ) / (2.f * A), T2 = (-B - SQ) / (2.f * A);
            t = T1 > 0.05f ? T1 : T2;
            if (t <= 0.05f || t > 4.f)
                return false;
            const Vec3  P = O + D * t;
            const float Y = P.y - C.center.y;
            if (std::fabs(Y) > C.height * 0.5f)
                return false;
            const Vec3  RIGHT = normalize(cross(FWD, Vec3{0.f, 1.f, 0.f}));
            const Vec3  RAD{P.x - AXIS.x, 0.f, P.z - AXIS.z};
            if (dot(RAD, FWD) <= 0.f)
                return false;
            const float THETA = std::atan2(dot(RAD, RIGHT), dot(RAD, FWD));
            const float X = THETA * R;
            if (std::fabs(X) > C.width * 0.5f)
                return false;
            u = X / C.width + 0.5f;
            return true;
        }
        const float DN = dot(D, C.facing);
        if (DN < 0.05f)
            return false;
        t = dot(C.center - O, C.facing) / DN;
        if (t <= 0.f || t > 4.f)
            return false;
        const Vec3 HIT = O + D * t - C.center;
        const Vec3 RIGHT = normalize(cross(C.facing, Vec3{0.f, 1.f, 0.f}));
        const Vec3 UP = cross(RIGHT, C.facing);
        const float X = dot(HIT, RIGHT), Y = dot(HIT, UP);
        if (std::fabs(X) > C.width * 0.5f || std::fabs(Y) > C.height * 0.5f)
            return false;
        u = X / C.width + 0.5f;
        return true;
    };
    float t = 0.f, u = 0.f;
    if (g_arcOpen)
        for (size_t i = 0; i < g_arcCards.size(); ++i)
            if (HIT_CARD(g_arcCards[i].card, t, u)) {
                g_aimU = u;
                return {EAimKind::Card, 0, i, t};
            }
    for (size_t i = 0; i < g_podCards.size(); ++i)
        if (HIT_CARD(g_podCards[i].card, t, u) && t < 2.8f) {
            g_aimU = u;
            return {EAimKind::Card, 2, i, t};
        }
    for (size_t i = 0; i < g_pinned.size(); ++i)
        if (HIT_CARD(g_pinned[i].card, t, u) && t < closest && t < WALL + 0.05f) {
            g_aimU = u;
            return {EAimKind::Card, 1, i, t};
        }
    return best;
}

// Starts carrying a prop. It floats to a comfortable distance in front of the eye.
static void grabProp(size_t index) {
    const auto* MODEL = g_scene.sceneModel(index);
    if (!MODEL || !MODEL->loaded())
        return;
    g_mapGrabIndex = index;
    g_mapGrabDist  = 1.6f;
    g_carryVel     = {};
    s_modelZoomId  = SIZE_MAX;
    g_pointerGesture = EPointerGesture::MapDrag;
    g_pointerButton  = BTN_LEFT;
    g_pointerDown    = true;
    g_resize         = {};
}

// A dropped prop keeps the speed the hand gave it, up to a gentle toss.
static void finishCarry() {
    if (g_pointerGesture != EPointerGesture::MapDrag || g_mapGrabIndex == SIZE_MAX || !g_bodyIf ||
        g_mapGrabIndex >= g_joltBodies.size() || !g_joltBodies[g_mapGrabIndex].valid)
        return;
    Vec3 V = g_carryVel;
    const float LEN = std::sqrt(dot(V, V));
    if (LEN > 6.f)
        V = V * (6.f / LEN);
    g_pendingThrowBody = g_joltBodies[g_mapGrabIndex].body;
    g_pendingThrowVel  = V;
    g_pendingThrow     = true;
}

static void throwCarried() {
    if (g_mapGrabIndex >= g_joltBodies.size() || !g_joltBodies[g_mapGrabIndex].valid) {
        resetPointerGesture();
        return;
    }
    const Vec3 DIR = g_scene.camera().centerRay();
    g_pendingThrowBody = g_joltBodies[g_mapGrabIndex].body;
    g_pendingThrowVel  = DIR * 13.f + Vec3{0.f, 1.5f, 0.f};
    g_pendingThrow     = true;
    resetPointerGesture();
}

// Sizes a real window to its screen's shape, so the content fills the screen.
static void fitWindowToScreen(std::uintptr_t id, const SScreen& sc) {
    const auto WINDOW = Compat::findWindowById(id);
    const auto MON = targetMonitor();
    if (!WINDOW || !MON)
        return;
    // About one window pixel per screen pixel from the seat at a desk, so text stays sharp without moving the view.
    const float WIDTH = std::clamp(sc.width * 800.f, 900.f, 1920.f);
    const float HEIGHT = WIDTH * sc.height / sc.width;
    const CBox  CUR = Compat::currentWindowBox(WINDOW);
    const CBox  BOX{CUR.x, CUR.y, WIDTH, HEIGHT};
    if (Compat::driveWindowBox(WINDOW, BOX)) {
        g_boxDriven.insert(id);
        g_roomBoxes[id] = CBox{BOX.x - MON->m_position.x, BOX.y - MON->m_position.y, BOX.w, BOX.h};
    }
}

static void dockWindow(std::uintptr_t id, size_t screen) {
    if (screen >= g_screens.size())
        return;
    g_docks[id] = screen;
    g_newlyDocked.push_back(id);
}

static void normalizeUseYaw() {
    // The short way round, so a turn never spins the long way.
    while (g_useMove.toYaw - g_useMove.fromYaw > 3.14159265f)
        g_useMove.toYaw -= 6.28318531f;
    while (g_useMove.toYaw - g_useMove.fromYaw < -3.14159265f)
        g_useMove.toYaw += 6.28318531f;
}

// Moves the view to face a window. This happens only when the player asks for it.
static void centreOnWindow(std::uintptr_t id) {
    const auto* E = g_world.find(id);
    if (!E)
        return;
    auto&       CAM = g_scene.camera();
    const Vec3  N = g_world.normalOf(id);
    const float TAN_Y = std::tan(kFovDeg * 0.5f * 0.0174532925f);
    const auto  MON = targetMonitor();
    const float ASPECT = MON && MON->m_size.y > 0 ? static_cast<float>(MON->m_size.x / MON->m_size.y) : 1.78f;
    // Text is sharpest at one window pixel per screen pixel, so stop there when the whole window fits at that size.
    const float FIT = std::max(E->height / (2.f * TAN_Y), E->width / (2.f * TAN_Y * ASPECT));
    const float SCREEN_H = MON ? static_cast<float>(MON->m_size.y) : 1080.f, SCREEN_W = SCREEN_H * ASPECT;
    const float NATIVE = E->logicalHeight > 0.f ? E->height * SCREEN_H / (E->logicalHeight * 2.f * TAN_Y) : FIT;
    const float DIST = std::max(FIT, NATIVE);

    if (!g_centred) {
        g_homePos = CAM.position;
        g_homeYaw = CAM.yaw;
        g_homePitch = CAM.pitch;
        g_savedFlying = g_playerFlying;
        g_savedCollision = g_playerCollision;
        g_centred = true;
    }
    g_playerFlying = true;
    g_playerCollision = false;
    s_moveVel = {};

    const Vec3 F = N * -1.f;
    // Half a pixel to the side when the window and the screen differ by an odd number of pixels, so their pixels line up.
    const Vec3  RIGHT = normalize(cross(F, Vec3{0.f, 1.f, 0.f}));
    const Vec3  UP = cross(RIGHT, F);
    const float PIXEL = 2.f * TAN_Y * DIST / SCREEN_H;
    Vec3        target = E->center + N * DIST;
    if (static_cast<long>(std::lround(SCREEN_W - E->logicalWidth)) % 2 != 0)
        target = target + RIGHT * (PIXEL * 0.5f);
    if (static_cast<long>(std::lround(SCREEN_H - E->logicalHeight)) % 2 != 0)
        target = target + UP * (PIXEL * 0.5f);
    g_useMove = {true, false, 0.f, CAM.position, target, CAM.yaw, std::atan2(F.x, -F.z), CAM.pitch,
                 std::asin(std::clamp(F.y, -1.f, 1.f))};
    normalizeUseYaw();
}

// Clicking a window gives it the keyboard and mouse from where the player stands.
static void beginUse(std::uintptr_t id, bool centre) {
    const auto WINDOW = Compat::findWindowById(id);
    if (!WINDOW || !g_world.find(id))
        return;
    g_using = true;
    g_usingId = id;
    g_useBannerTime = 4.f;
    if (centre)
        centreOnWindow(id);
    Compat::focusWindow(WINDOW);
    g_lastFocusId = id;
    setKeyboardMode(EKeyboardMode::Window);
}

static void endUse() {
    if (!g_using)
        return;
    // Only a player who asked to be centred has anywhere to go back to.
    if (g_centred) {
        auto& CAM = g_scene.camera();
        g_useMove = {true, true, 0.f, CAM.position, g_homePos, CAM.yaw, g_homeYaw, CAM.pitch, g_homePitch};
        normalizeUseYaw();
        g_centred = false;
    }
    g_using = false;
    g_usingId = 0;
    setKeyboardMode(EKeyboardMode::Space);
    Compat::clearFocus();
    g_lastFocusId = 0;
}

// Sits on a seat from where the player stands. From another seat, the way back stays the first place they stood.
static void sitDown(size_t index) {
    if (index >= g_seats.size())
        return;
    auto& CAM = g_scene.camera();
    if (g_seat < 0) {
        g_seatHomePos = CAM.position;
        g_seatHomeYaw = CAM.yaw;
        g_seatHomePitch = CAM.pitch;
        g_seatSavedFlying = g_playerFlying;
        g_seatSavedCollision = g_playerCollision;
    }
    g_seat = static_cast<long>(index);
    g_playerFlying = true;
    g_playerCollision = false;
    g_keyFwd = g_keyBack = g_keyLeft = g_keyRight = g_keyUp = g_keyDown = false;
    s_moveVel = {};
    g_useMove = {true, false, 0.f, CAM.position, g_seats[index].eye, CAM.yaw, g_seats[index].yawDeg * 0.0174532925f, CAM.pitch, -0.06f};
    normalizeUseYaw();
}

static void standUp() {
    if (g_seat < 0)
        return;
    auto& CAM = g_scene.camera();
    g_seat = -1;
    g_savedFlying = g_seatSavedFlying;
    g_savedCollision = g_seatSavedCollision;
    g_useMove = {true, true, 0.f, CAM.position, g_seatHomePos, CAM.yaw, g_seatHomeYaw, CAM.pitch, g_seatHomePitch};
    normalizeUseYaw();
}

static void updateUseMove(float dt) {
    if (!g_useMove.active)
        return;
    g_useMove.t = std::min(g_useMove.t + dt / 0.38f, 1.f);
    const float T = g_useMove.t, S = T * T * (3.f - 2.f * T);
    auto&       CAM = g_scene.camera();
    const Vec3  POS = g_useMove.fromPos + (g_useMove.toPos - g_useMove.fromPos) * S;
    CAM.position = POS;
    CAM.yaw = g_useMove.fromYaw + (g_useMove.toYaw - g_useMove.fromYaw) * S;
    CAM.pitch = g_useMove.fromPitch + (g_useMove.toPitch - g_useMove.fromPitch) * S;
    CAM.roll = 0.f;
    if (g_bodyIf && !g_playerBody.IsInvalid()) {
        g_bodyIf->SetPosition(g_playerBody, JPH::RVec3(POS.x, POS.y - PLAYER_EYE_OFF, POS.z), JPH::EActivation::Activate);
        g_bodyIf->SetLinearVelocity(g_playerBody, JPH::Vec3::sZero());
    }
    if (T >= 1.f) {
        g_useMove.active = false;
        if (g_useMove.leaving) {
            g_playerFlying = g_savedFlying;
            g_playerCollision = g_savedCollision;
        }
    }
    damageCurrentMonitor();
}

static std::string windowLabel(std::uintptr_t id) {
    const auto WINDOW = Compat::findWindowById(id);
    if (!WINDOW)
        return "window";
    std::string title = WINDOW->metadata().appID();
    if (const size_t DOT = title.rfind('.'); DOT != std::string::npos && DOT + 1 < title.size())
        title = title.substr(DOT + 1);
    if (title.empty())
        title = "window";
    title[0] = static_cast<char>(std::toupper(static_cast<unsigned char>(title[0])));
    return title;
}

// Plain words for what the player can do right now.
static void updateHud() {
    SHudState H;
    H.help = g_helpOpen;
    H.crosshair = !pointerFree();
    netMicChip(H);
    if (g_toastTime > 0.f)
        H.hint = g_toast;
    else if (g_hintTime > 0.f)
        H.hint = "Press F1 for controls";

    if (g_using) {
        // It leaves the text alone after a moment. Holding Super brings it back.
        if (g_useBannerTime > 0.f || g_superHeld)
            H.banner = "Using " + windowLabel(g_usingId) + "   ·   Super + Esc to stop   ·   Super + F for fullscreen";
    } else if (g_freeCursor || g_autoFreed) {
        H.banner = g_freeCursor ? "Mouse is free   ·   Tab to go back" : "";
    } else if (g_wristRaise > 0.5f && !g_watchPages.empty()) {
        const auto& P = g_watchPages[std::clamp<size_t>(g_watchCursor, 0, g_watchPages.size() - 1)];
        H.crosshair = false;
        H.key = "Wheel";
        H.action = "More";
        if (!P.action.empty()) {
            H.key2 = "Click";
            H.action2 = P.action;
        }
        if (!P.action2.empty()) {
            H.key3 = "Right click";
            H.action3 = P.action2;
        }
    } else if (g_gun && g_aimNow.kind != EAimKind::Card && g_pointerGesture != EPointerGesture::MapDrag) {
        H.gun = true;
        H.gunA = portalPlaced(0);
        H.gunB = portalPlaced(1);
        H.key = "Click";
        H.action = "First portal";
        H.key2 = "Right click";
        H.action2 = "Second portal";
        H.key3 = "G";
        H.action3 = "Next tool";
    } else if (g_gravTool && g_aimNow.kind != EAimKind::Card && g_pointerGesture != EPointerGesture::MapDrag) {
        if (gravitySees()) {
            H.key = "Click";
            H.action = "Pull it to you";
        }
        H.key2 = "Right click";
        H.action2 = "Push things away";
        H.key3 = "G";
        H.action3 = "Put it away";
        if (H.key.empty()) {
            H.key = std::move(H.key2);
            H.action = std::move(H.action2);
            H.key2 = std::move(H.key3);
            H.action2 = std::move(H.action3);
            H.key3.clear();
            H.action3.clear();
        }
    } else if (g_pointerGesture == EPointerGesture::MapDrag && g_mapGrabIndex != SIZE_MAX) {
        H.key = "Release";
        H.action = "Drop";
        H.key2 = "Right click";
        H.action2 = "Throw";
    } else if (g_pointerGesture == EPointerGesture::Move3D && g_world.dragActive()) {
        const auto& CAM = g_scene.camera();
        const long  SC = screenUnderAim(CAM.position, CAM.centerRay(), 40.f);
        H.key = "Release";
        H.action = SC >= 0 ? "Put on this screen" : "Leave it here";
        H.key2 = "Wheel";
        H.action2 = "Closer or farther";
    } else {
        H.aimActive = g_aimNow.kind != EAimKind::None;
        switch (g_aimNow.kind) {
            case EAimKind::Window:
                H.key = "Click";
                H.action = "Use " + windowLabel(g_aimNow.window);
                H.key2 = "Hold";
                H.action2 = "Move";
                H.key3 = "F";
                H.action3 = "Go to it";
                break;
            case EAimKind::Hotspot:
                H.key = "Click";
                H.action = g_hotspots[g_aimNow.index].prompt;
                break;
            case EAimKind::Prop:
                H.key = "Hold";
                H.action = "Pick up";
                break;
            case EAimKind::EmptyScreen:
                H.key = "Click";
                H.action = "Open an app on this screen";
                break;
            case EAimKind::Seat:
                H.key = "Click";
                H.action = "Sit";
                break;
            case EAimKind::Card: {
                const auto& LIST = cardList(g_aimNow.window);
                if (g_aimNow.index < LIST.size()) {
                    const auto& C = LIST[g_aimNow.index];
                    if (!C.action.empty()) {
                        H.key = "Click";
                        H.action = C.action;
                    }
                    if (!C.action2.empty()) {
                        H.key2 = "Right click";
                        H.action2 = C.action2;
                    }
                    if (g_aimNow.window != 2) {
                        H.key3 = "P";
                        H.action3 = g_aimNow.window ? "Unpin" : "Pin here";
                    }
                }
                break;
            }
            default: break;
        }
        if (g_seat >= 0 && H.key.empty()) {
            H.key = "Space";
            H.action = "Stand up";
        }
    }
    g_scene.hud().setState(H);
}

// Everything that changes the compositor runs here, before the frame starts.
// update3D runs inside the frame, and a change of pointer, focus or window size there breaks Hyprland's render pass.
static void serviceInteraction(float dt) {
    if (!g_interactive)
        return;

    g_useBannerTime = std::max(g_useBannerTime - dt, 0.f);

    if (g_net.active())
        netTick(dt);
    netApplySave();

    // The launcher and other Opal panels need a free mouse while they hold the keyboard.
    const bool LAYER = Compat::layerHasKeyboardFocus();
    if (LAYER && !g_autoFreed && g_keyboardMode == EKeyboardMode::Space) {
        g_autoFreed = true;
        setKeyboardMode(EKeyboardMode::Window);
    } else if (!LAYER && g_autoFreed) {
        g_autoFreed = false;
        if (!g_using && !g_freeCursor)
            setKeyboardMode(EKeyboardMode::Space);
    }

    // The window under use may close. The player then steps back.
    if (g_using && !Compat::findWindowById(g_usingId))
        endUse();

    // The keyboard belongs to the player's choice, never to whatever asked for it. Walking around, no window may hold it:
    // a window that took it would swallow some keys and leave the rest, which is the half-stolen state. The exceptions are
    // a window the player just asked to open, and a dialog from the app they are using.
    g_launchIntent = LAYER ? 8.f : std::max(g_launchIntent - dt, 0.f);
    if (g_fsPhase == EFullscreenPhase::None && ownsInput()) {
        const auto FOCUS = Compat::focusedWindow();
        const auto FOCUS_ID = Compat::windowId(FOCUS);
        std::unordered_set<std::uintptr_t> present;
        bool fresh = false;
        for (const auto& E : g_world.entities()) {
            if (!Compat::findWindowById(E.id))
                continue;
            present.insert(E.id);
            if (g_knownWindows.insert(E.id).second && g_knownReady) {
                if (E.id == FOCUS_ID)
                    fresh = true;
                if (!(E.id == FOCUS_ID && g_launchIntent > 0.f)) {
                    g_toast = windowLabel(E.id) + " opened";
                    g_toastTime = 3.f;
                }
            }
        }
        std::erase_if(g_knownWindows, [&](std::uintptr_t id) { return !present.count(id); });
        g_knownReady = g_knownReady || !present.empty();
        if (!LAYER && FOCUS && present.count(FOCUS_ID)) {
            if (g_using && FOCUS_ID != g_usingId) {
                const auto USING = Compat::findWindowById(g_usingId);
                if (USING && USING->backend().pid() == FOCUS->backend().pid()) {
                    g_usingId = FOCUS_ID; // the same app: its dialog or second window
                    g_useBannerTime = 4.f;
                } else if (USING)
                    Compat::focusWindow(USING);
            } else if (!g_using && fresh && g_launchIntent > 0.f) {
                g_launchIntent = 0.f;
                beginUse(FOCUS_ID, false);
            } else if (!g_using && !g_superHeld && g_keyboardMode == EKeyboardMode::Space && g_fsWasOn == false) {
                Compat::clearFocus();
                g_lastFocusId = 0;
            }
        }
    }

    updatePointerClaim();

    // The system's state is read only while something shows it.
    g_statusTimer -= dt;
    if (g_wantStatus || ((g_arcOpen || g_wristHeld || !g_pinned.empty()) && g_statusTimer <= 0.f)) {
        g_wantStatus = false;
        refreshStatus();
    }

    // Forget screens for windows that closed.
    for (auto IT = g_docks.begin(); IT != g_docks.end();) {
        if (!Compat::findWindowById(IT->first))
            IT = g_docks.erase(IT);
        else
            ++IT;
    }

    if (g_pendingScreenFor >= 0) {
        g_pendingTime -= dt;
        if (g_pendingTime <= 0.f)
            g_pendingScreenFor = -1;
    }
    for (const auto ID : g_newlyDocked)
        if (const auto DOCK = g_docks.find(ID); DOCK != g_docks.end())
            fitWindowToScreen(ID, g_screens[DOCK->second]);
    g_newlyDocked.clear();

}

// The physics body survives leaving the view and pulls the camera back to it, so both must move.
static void placePlayer(const Vec3& eye, float yaw, float pitch) {
    auto& CAM = g_scene.camera();
    CAM.position = eye;
    CAM.yaw = yaw;
    CAM.pitch = pitch;
    if (g_bodyIf && !g_playerBody.IsInvalid()) {
        g_bodyIf->SetPosition(g_playerBody, JPH::RVec3(eye.x, eye.y - PLAYER_EYE_OFF, eye.z), JPH::EActivation::Activate);
        g_bodyIf->SetLinearVelocity(g_playerBody, JPH::Vec3::sZero());
    }
}

// Leaving the view while using a window puts the player back where they stood.
static void resetInteraction() {
    if (g_centred || (g_useMove.active && g_useMove.leaving)) {
        placePlayer(g_homePos, g_homeYaw, g_homePitch);
        g_playerFlying = g_savedFlying;
        g_playerCollision = g_savedCollision;
    }
    // Leaving the view while seated also stands the player up.
    if (g_seat >= 0) {
        placePlayer(g_seatHomePos, g_seatHomeYaw, g_seatHomePitch);
        g_playerFlying = g_seatSavedFlying;
        g_playerCollision = g_seatSavedCollision;
        g_seat = -1;
    }
    g_arcOpen = false;
    g_arcShow = 0.f;
    g_arcCards.clear();
    g_wristHeld = false;
    g_wristKey = false;
    g_wristHold = 0.f;
    g_wristRaise = 0.f;
    if (g_floating) {
        g_floating = false;
        g_playerFlying = g_floatSavedFlying;
    }
    g_playerGravity = 1.f;
    if (g_pod.riding) {
        g_playerFlying = g_pod.savedFlying;
        g_playerCollision = g_pod.savedCollision;
    }
    // A docked window still fullscreened for its client goes back to plain: the desktop must not inherit it.
    std::vector<std::uintptr_t> DOCKED_IDS;
    for (const auto& [ID, SC] : g_docks)
        DOCKED_IDS.push_back(ID);
    for (const auto ID : DOCKED_IDS)
        clearDockedClientFullscreen(ID);
    g_pod = {};
    for (auto& D : g_doors)
        D.open = -1.f;   // the doors re-pose on the next pass
    podHide();
    g_knownWindows.clear();
    g_knownReady = false;
    g_claimOn = false;
    g_scene.setCards({});
    g_scene.setArm(false);
    g_using = false;
    g_centred = false;
    g_usingId = 0;
    g_useMove = {};
    g_freeCursor = false;
    g_autoFreed = false;
    g_helpOpen = false;
    g_pressDown = false;
    g_pendingThrow = false;
    g_aimNow = {};
    g_hintTime = 8.f;
}

static void updateInteraction(float dt) {
    if (!g_interactive)
        return;

    if (g_hintTime > 0.f)
        g_hintTime -= dt;

    updateUseMove(dt);
    updatePod(dt);
    updateDoors(dt);
    updateGravity();
    updatePortals(dt);
    updateRoomSound(dt);
    g_toastTime = std::max(g_toastTime - dt, 0.f);

    // A thrown or dropped prop takes its speed once it is back in the simulation.
    if (g_pendingThrow && g_bodyIf) {
        g_pendingThrow = false;
        g_bodyIf->SetLinearVelocity(g_pendingThrowBody, JPH::Vec3(g_pendingThrowVel.x, g_pendingThrowVel.y, g_pendingThrowVel.z));
        g_bodyIf->ActivateBody(g_pendingThrowBody);
    }

    // A held press on a window turns into moving it.
    if (g_pressDown) {
        g_pressTime += dt;
        if (g_pressAim.kind == EAimKind::Window && g_pressTime >= HOLD_SECONDS) {
            g_pressDown = false;
            const auto& CAM = g_scene.camera();
            const World3D::SHit HIT = aimHit();
            if (HIT.hit && g_world.startDrag(HIT.id, HIT, CAM.position, CAM.forward())) {
                s_zoomId = 0;
                clearDockedClientFullscreen(HIT.id);
                g_docks.erase(HIT.id);
                g_pointerGesture = EPointerGesture::Move3D;
                g_pointerButton = BTN_LEFT;
                g_pointerDown = true;
                g_resize = {};
            }
        }
    }

    const bool CAN_AIM = !pointerFree() && !g_pointerDown && ownsInput() && g_wristRaise < 0.5f;
    g_aimNow = CAN_AIM ? computeAim() : SAim{};
    updateShell3D(dt);
    updateHud();
}

// A release that ends moving a window puts it on the screen under the aim.
static void finishWindowMove() {
    const auto& CAM = g_scene.camera();
    const auto  ID = g_world.draggedId();
    const long  SC = screenUnderAim(CAM.position, CAM.centerRay(), 40.f);
    if (SC >= 0 && screenFree(static_cast<size_t>(SC), ID))
        dockWindow(ID, static_cast<size_t>(SC));
}

struct SWatchWin {
    std::uintptr_t id = 0;
    std::string    name;
    float          dist = 0.f;
    std::string    dirSub;
};

static std::vector<SWatchWin> gatherWatchWindows() {
    const auto& CAM = g_scene.camera();
    Vec3        flatF = CAM.forward();
    flatF.y = 0.f;
    flatF = normalize(flatF);
    const Vec3 flatR{flatF.z * -1.f, 0.f, flatF.x};

    std::vector<SWatchWin> out;
    for (const auto& E : g_world.entities()) {
        if (!Compat::findWindowById(E.id))
            continue;
        const Vec3  DELTA = E.center - CAM.position;
        const float DIST = std::sqrt(dot(DELTA, DELTA));
        const float FWD_DOT = dot(DELTA, flatF);
        const float RIGHT_DOT = dot(DELTA, flatR);
        const char* dir = "Ahead";
        if (std::fabs(FWD_DOT) >= std::fabs(RIGHT_DOT))
            dir = FWD_DOT >= 0.f ? "Ahead" : "Behind";
        else
            dir = RIGHT_DOT >= 0.f ? "Right" : "Left";
        char subBuf[64] = {};
        std::snprintf(subBuf, sizeof(subBuf), "%s  ·  %.1f m", dir, DIST);
        out.push_back({E.id, windowLabel(E.id), DIST, subBuf});
    }
    std::sort(out.begin(), out.end(), [](const SWatchWin& a, const SWatchWin& b) { return a.dist < b.dist; });
    return out;
}

// What the watch shows, one page at a time. The first page is always the time, so a glance needs no scrolling.
static void buildWatchPages() {
    const auto  OLD = g_watchPages.empty() ? std::string{} : g_watchPages[std::clamp<size_t>(g_watchCursor, 0, g_watchPages.size() - 1)].title;
    const auto& CAM = g_scene.camera();
    g_watchPages.clear();
    if (!g_ping.empty())
        g_watchPages.push_back({"ping", "Message", g_ping, "chat", "Got it", ""});
    g_watchPages.push_back({"clock", "", "", "", "", ""});
    if (g_status.unread > 0)
        g_watchPages.push_back({"alert", std::to_string(g_status.unread) + " new", "Notifications", "notifications_unread", "Read them", ""});
    if (!g_status.mediaTitle.empty())
        g_watchPages.push_back({"media", g_status.mediaTitle, g_status.mediaArtist, g_status.playing ? "pause" : "play_arrow", g_status.playing ? "Pause" : "Play", "Next track"});
    const Vec3 F = CAM.forward();
    Vec3       flat{F.x, 0.f, F.z};
    flat = normalize(flat);
    const Vec3 RIGHT{-flat.z, 0.f, flat.x};
    for (const auto& W : gatherWatchWindows()) {
        SWatchPage P{"window", W.name, W.dirSub, "", "Use it", "Bring it here"};
        P.window = W.id;
        if (const auto* E = g_world.find(W.id)) {
            const Vec3 TO = E->center - CAM.position;
            // Whole steps, so the face is not redrawn for every small turn of the head.
            const float DEG = std::atan2(dot(TO, RIGHT), dot(TO, flat)) * 57.29578f;
            P.arrow = std::round(DEG / 15.f) * 15.f;
        }
        g_watchPages.push_back(std::move(P));
    }
    g_watchPages.push_back({"tool", "Lights", placeNameFor(CAM.position), "lightbulb", "Switch them", ""});
    g_watchPages.push_back({"tool", "All apps", "Open the launcher", "apps", "Open", ""});
    g_watchPages.push_back({"tool", "Leave 3D", "Back to the desktop", "logout", "Leave", ""});
    if (g_watchCursor >= static_cast<int>(g_watchPages.size()))
        g_watchCursor = 0;
    (void)OLD;
}

static void watchClick(bool secondary) {
    if (g_watchPages.empty())
        return;
    const auto P = g_watchPages[std::clamp<size_t>(g_watchCursor, 0, g_watchPages.size() - 1)];
    if (P.kind == "ping") {
        if (!secondary) {
            g_ping.clear();
            g_pingRaise = 0.f;
            g_watchCursor = 0;
        }
        return;
    }
    if (P.kind == "window") {
        if (secondary)
            summonWindowToPlayer(P.window);
        else {
            g_wristKey = false;
            beginUse(P.window, true);
        }
    } else if (P.kind == "media")
        fireOnUse(secondary ? "arc:media:next" : "arc:media:toggle");
    else if (secondary)
        return;
    else if (P.kind == "alert") {
        g_wristKey = false;
        fireOnUse("arc:notifications");
    } else if (P.title == "Lights")
        fireOnUse("arc:lights");
    else if (P.title == "All apps") {
        g_wristKey = false;
        fireOnUse("arc:launcher");
    } else if (P.title == "Leave 3D") {
        g_wristKey = false;
        close3D();
    }
}

// One page per notch of the wheel. A fast wheel reports several events for one notch, so a short pause keeps them together.
static void watchScroll(double steps) {
    static auto s_last = std::chrono::steady_clock::time_point{};
    const auto  NOW = std::chrono::steady_clock::now();
    if (std::chrono::duration<float>(NOW - s_last).count() < 0.09f || steps == 0.0)
        return;
    s_last = NOW;
    const int N = std::max<int>(g_watchPages.size(), 1);
    g_watchCursor = (g_watchCursor + (steps > 0.0 ? N - 1 : 1)) % N;
}

// The slider and the live tiles read the system's state every frame.
static std::string placeNameAt(const Vec3& eye) {
    const int I = placeIndexFor(eye);
    return I >= 0 && static_cast<size_t>(I) < g_places.size() ? "In " + g_places[static_cast<size_t>(I)].name : "Somewhere on the station";
}

static void applyLive(SArcCard& A) {
    auto& C = A.card;
    if (C.id == "clock") {
        char when[16] = {}, day[32] = {};
        const auto NOW = std::time(nullptr);
        std::tm    LOCAL{};
        localtime_r(&NOW, &LOCAL);
        std::strftime(when, sizeof(when), "%H:%M", &LOCAL);
        std::strftime(day, sizeof(day), "%a %-d %b", &LOCAL);
        C.title = when;
        C.sub = day + (g_status.weather.empty() ? std::string{} : "   ·   " + g_status.weather + " " + g_status.weatherText);
    } else if (C.id == "media") {
        C.title = g_status.mediaTitle.empty() ? "Nothing playing" : g_status.mediaTitle;
        C.sub = g_status.mediaArtist;
        C.icon = g_status.mediaTitle.empty() ? "music_note" : g_status.playing ? "pause" : "play_arrow";
        A.action = g_status.mediaTitle.empty() ? "" : g_status.playing ? "Pause" : "Play";
        A.action2 = g_status.mediaTitle.empty() ? "" : "Next track";
    } else if (C.id == "volume") {
        C.value = std::clamp(g_status.volume < 0.f ? 0.f : g_status.volume, 0.f, 1.f);
        C.title = g_status.muted ? "Muted" : std::to_string(static_cast<int>(std::lround(C.value * 100.f))) + "%";
        C.icon = g_status.muted || C.value <= 0.f ? "volume_off" : C.value < 0.5f ? "volume_down" : "volume_up";
    } else if (C.id == "notifications") {
        C.title = g_status.unread > 0 ? std::to_string(g_status.unread) : "0";
        C.lit = g_status.unread > 0;
        C.icon = g_status.unread > 0 ? "notifications_unread" : "notifications";
    } else if (C.id.rfind("place:", 0) == 0) {
        const size_t I = std::strtoul(C.id.c_str() + 6, nullptr, 10);
        C.open = static_cast<int>(I) == placeIndexFor(g_scene.camera().position);
    } else if (C.id == "net:join") {
        C.title = g_clipHasLink ? "Join this game" : "Join a friend";
        C.sub = g_clipHasLink ? "You have a link copied. Press to go there." : g_joinHint ? "No link copied yet. Copy the one your friend sent, then press here." : "Copy the link your friend sent, then press here";
        C.lit = g_clipHasLink;
        A.action = g_clipHasLink ? "Join this game" : "Check for a link";
    } else if (C.id == "net:name") {
        const bool SOLO = !g_net.active();
        C.title = g_nameEdit ? g_nameDraft + "|" : SOLO ? "Your name: " + g_netName : "Change name";
        C.sub = g_nameEdit ? "Type your name, then press Enter" : "";
        C.open = g_nameEdit;
    } else if (C.id == "mic") {
        C.title = g_micMuted ? "Muted" : "Mic on";
        C.icon = g_micMuted ? "mic_off" : "mic";
        C.open = !g_micMuted;
    } else if (C.id.rfind("vol:", 0) == 0) {
        const int ID = std::atoi(C.id.c_str() + 4) & 15;
        C.value = std::clamp(g_voiceLevel[ID], 0.f, 1.f);
        C.title = "Voice " + std::to_string(static_cast<int>(std::lround(C.value * 100.f))) + "%";
    } else if (C.id.rfind("mute:", 0) == 0) {
        const bool OFF = g_voiceOff[std::atoi(C.id.c_str() + 5) & 15];
        C.title = OFF ? "Muted" : "Mute";
        C.lit = OFF;
    } else if (C.id == "net:me") {
        C.title = g_netName;
        C.sub = "You   ·   " + placeNameAt(g_scene.camera().position);
    } else if (C.id.rfind("person:", 0) == 0) {
        const int ID = std::atoi(C.id.c_str() + 7);
        for (const auto& P : g_net.players())
            if (P.id == ID) {
                C.title = P.name;
                C.sub = ((P.flags & CNetClient::kFlagMuted) ? "Muted   ·   " : (P.flags & CNetClient::kFlagTalking) ? "Talking   ·   " : "") + placeNameAt(P.eye);
                C.lit = (P.flags & CNetClient::kFlagTalking) != 0;
            }
    }
}

// Puts the player beside someone, in a spot that is clear, facing them.
static void netGoTo(int id) {
    for (const auto& P : g_net.players()) {
        if (P.id != id)
            continue;
        const Vec3 AWAYS[4] = {{std::sin(P.yaw), 0.f, -std::cos(P.yaw)}, {std::cos(P.yaw), 0.f, std::sin(P.yaw)}, {-std::cos(P.yaw), 0.f, -std::sin(P.yaw)}, {-std::sin(P.yaw), 0.f, std::cos(P.yaw)}};
        for (const auto& D : AWAYS) {
            if (staticRayClear(P.eye, D, 1.5f)) {
                const Vec3 AT = P.eye + D * 1.3f;
                placePlayer(AT, std::atan2(-D.x, D.z), 0.f);
                damageCurrentMonitor();
                return;
            }
        }
        placePlayer(P.eye, P.yaw, 0.f);
        return;
    }
}

// Asks the world's script to read the system again. The script's reader runs on its own, so this never waits.
static void refreshStatus() {
    g_statusTimer = 2.f;
    fireOnUse("arc:refresh");
}

static void closeArc();
// Runs what a panel does. Most put the panels away; the ones you adjust leave them standing.
static void arcAction(const SArcCard& A, bool secondary) {
    const std::string ID = A.card.id;
    if (ID.rfind("win:", 0) == 0) {
        const auto WIN = static_cast<std::uintptr_t>(std::strtoull(ID.c_str() + 4, nullptr, 10));
        if (secondary)
            summonWindowToPlayer(WIN);
        else {
            closeArc();
            beginUse(WIN, true);
        }
    } else if (ID.rfind("pod:", 0) == 0) {
        if (!secondary)
            podGo(std::atoi(ID.c_str() + 4));
    } else if (ID.rfind("place:", 0) == 0) {
        if (secondary)
            return;
        closeArc();
        warpToPlace(std::strtoul(ID.c_str() + 6, nullptr, 10));
    } else if (ID == "media") {
        if (!g_status.mediaTitle.empty())
            fireOnUse(secondary ? "arc:media:next" : "arc:media:toggle");
    } else if (ID == "volume") {
        if (!secondary) {
            g_status.volume = std::clamp(g_aimU, 0.f, 1.f);
            g_status.muted = false;
            fireOnUse("arc:volume:" + std::to_string(static_cast<int>(std::lround(g_status.volume * 100.f))));
        }
    } else if (ID == "lights") {
        if (!secondary)
            fireOnUse("arc:lights");
    } else if (ID == "mic") {
        if (!secondary)
            g_micMuted = !g_micMuted;
    } else if (ID.rfind("vol:", 0) == 0) {
        if (!secondary) {
            const int WHO = std::atoi(ID.c_str() + 4) & 15;
            g_voiceLevel[WHO] = std::clamp(g_aimU, 0.f, 1.f);
            g_voiceOff[WHO] = false;
            g_net.sendGain(static_cast<uint8_t>(WHO), static_cast<uint8_t>(std::lround(g_voiceLevel[WHO] * 100.f)));
        }
    } else if (ID.rfind("mute:", 0) == 0) {
        if (!secondary) {
            const int WHO = std::atoi(ID.c_str() + 5) & 15;
            g_voiceOff[WHO] = !g_voiceOff[WHO];
            g_net.sendGain(static_cast<uint8_t>(WHO), g_voiceOff[WHO] ? 0 : static_cast<uint8_t>(std::lround(g_voiceLevel[WHO] * 100.f)));
        }
    } else if (ID.rfind("page:", 0) == 0) {
        if (!secondary) {
            g_arcPage = ID == "page:people" ? EArcPage::People : ID == "page:station" ? EArcPage::Station : ID == "page:opal" ? EArcPage::Opal : EArcPage::Home;
            g_nameEdit = false;
            g_peekTimer = 0.f;
            rebuildArc();
        }
    } else if (ID == "net:invite") {
        if (!secondary) {
            closeArc();
            fireOnUse("arc:net:host");
        }
    } else if (ID == "net:join") {
        if (secondary)
            return;
        if (!g_clipHasLink) {
            g_joinHint = true;
            g_peekTimer = 0.f;
            return;
        }
        closeArc();
        g_toast = "Joining...";
        g_toastTime = 3.f;
        fireOnUse("arc:net:join");
    } else if (ID == "net:name") {
        if (!secondary) {
            g_nameEdit = true;
            g_nameDraft.clear();
        }
    } else if (ID == "net:copy") {
        if (!secondary) {
            fireOnUse("arc:net:copy");
            g_toast = "Invite link copied";
            g_toastTime = 3.f;
        }
    } else if (ID == "net:newlink") {
        if (!secondary) {
            closeArc();
            g_toast = "New link copied. The old one no longer works.";
            g_toastTime = 5.f;
            fireOnUse("arc:net:newlink");
        }
    } else if (ID == "net:end") {
        if (!secondary) {
            closeArc();
            g_toast = netHost() ? "Game ended. Your station is saved." : "You left. Back in your own station.";
            g_toastTime = 4.f;
            netWriteSave();
            g_net.sendLeave();
            netBackToSolo();
        }
    } else if (ID.rfind("goto:", 0) == 0) {
        if (!secondary) {
            closeArc();
            netGoTo(std::atoi(ID.c_str() + 5));
        }
    } else if (ID == "net:me" || ID.rfind("person:", 0) == 0) {
        return;
    } else if (ID == "leave") {
        if (!secondary) {
            closeArc();
            close3D();
        }
    } else if (!secondary) {
        closeArc();
        if (ID.rfind("app:", 0) == 0 || ID.rfind("shell:", 0) == 0 || ID == "launcher")
            g_launchIntent = 8.f;
        fireOnUse("arc:" + ID);
    }
}

static void interactionButton(uint32_t button, bool pressed) {
    // A raised watch takes the clicks, so what it says is what happens.
    if (g_wristRaise > 0.5f && (g_wristHeld || g_pingRaise > 0.f)) {
        if (pressed && (button == BTN_LEFT || button == BTN_RIGHT))
            watchClick(button == BTN_RIGHT);
        return;
    }
    if (g_pod.riding && g_aimNow.kind != EAimKind::Card)
        return;
    // With the gun out, clicks fire it. Panels still work when they are open.
    if (g_gun && g_aimNow.kind != EAimKind::Card && !pointerFree() && g_pointerGesture != EPointerGesture::MapDrag) {
        if (pressed && button == BTN_LEFT)
            portalFire(0);
        else if (pressed && button == BTN_RIGHT)
            portalFire(1);
        return;
    }
    if (g_gravTool && g_aimNow.kind != EAimKind::Card && !pointerFree() && g_pointerGesture != EPointerGesture::MapDrag) {
        if (pressed && button == BTN_LEFT)
            gravityPull();
        else if (pressed && button == BTN_RIGHT)
            gravityPush();
        return;
    }
    if (button == BTN_RIGHT && g_aimNow.kind == EAimKind::Card) {
        if (pressed) {
            const auto& LIST = cardList(g_aimNow.window);
            if (g_aimNow.index < LIST.size()) {
                const SArcCard COPY = LIST[g_aimNow.index];
                arcAction(COPY, true);
            }
        }
        return;
    }
    if (button != BTN_LEFT)
        return;
    if (pressed) {
        g_helpOpen = false;
        g_pressAim = g_aimNow;
        g_pressDown = true;
        g_pressTime = 0.f;
        if (g_pressAim.kind == EAimKind::Prop) {
            g_pressDown = false;
            grabProp(g_pressAim.index);
        }
        return;
    }
    if (!g_pressDown)
        return;
    g_pressDown = false;
    switch (g_pressAim.kind) {
        case EAimKind::Window:
            beginUse(g_pressAim.window, false);
            break;
        case EAimKind::Hotspot:
            if (g_pressAim.index < g_hotspots.size())
                fireOnUse(g_hotspots[g_pressAim.index].name);
            break;
        case EAimKind::Seat:
            sitDown(g_pressAim.index);
            break;
        case EAimKind::Card: {
            const auto& LIST = cardList(g_pressAim.window);
            if (g_pressAim.index < LIST.size()) {
                const SArcCard COPY = LIST[g_pressAim.index];
                arcAction(COPY, false);
            }
            break;
        }
        case EAimKind::EmptyScreen:
            // The next window to open lands on this screen.
            g_pendingScreenFor = static_cast<long>(g_pressAim.index);
            g_pendingTime = 30.f;
            g_launchIntent = 8.f;
            fireOnUse("screen:" + g_screens[g_pressAim.index].name);
            break;
        default: break;
    }
}

// Stands the panels in a curve in front of the player, all in view at once. One grid of eight columns:
// every row shares the same outer edges, and every tile starts and ends on a column line.
static void buildArc() {
    g_arcCards.clear();
    const Vec3  EYE = g_arcEye;
    const Vec3  flat = g_arcFlat;
    const Vec3  RIGHT = normalize(cross(flat, Vec3{0.f, 1.f, 0.f}));
    const auto  MON = targetMonitor();
    const float ASPECT = MON && MON->m_size.y > 0 ? static_cast<float>(MON->m_size.x / MON->m_size.y) : 1.78f;
    const float HFOV = 2.f * std::atan(std::tan(kFovDeg * 0.5f * 0.0174532925f) * ASPECT);
    constexpr int COLS = 8;
    const float TOTAL = std::min(HFOV * 0.88f, 1.65f), COL = TOTAL / COLS;
    constexpr float GAP = 0.016f;

    const auto ADD = [&](int col, int span, float top, float height, GLScene::SCard card, std::string action, std::string action2) {
        const float MID = -TOTAL * 0.5f + (col + span * 0.5f) * COL;
        const Vec3  OUT = flat * std::cos(MID) + RIGHT * std::sin(MID);
        card.width = span * COL * ARC_RADIUS - GAP;
        card.height = height;
        card.facing = OUT;
        card.curveRadius = ARC_RADIUS;
        SArcCard A;
        A.base = EYE + OUT * ARC_RADIUS + Vec3{0.f, top - height * 0.5f, 0.f};
        card.center = A.base;
        A.card = std::move(card);
        A.action = std::move(action);
        A.action2 = std::move(action2);
        g_arcCards.push_back(std::move(A));
    };
    const auto TILE = [](std::string id, std::string title, std::string icon) {
        GLScene::SCard C;
        C.id = std::move(id);
        C.title = std::move(title);
        C.icon = std::move(icon);
        return C;
    };

    float y = 0.31f;
    // What is going on: the time, the music, the volume, the messages.
    constexpr float H_STATUS = 0.104f;
    // In a game the music gives up a column to the microphone.
    const bool IN_GAME = g_net.active();
    ADD(0, 2, y, H_STATUS, TILE("clock", "", "schedule"), "Open the calendar", "");
    ADD(2, IN_GAME ? 2 : 3, y, H_STATUS, TILE("media", "", "music_note"), "", "");
    {
        auto V = TILE("volume", "", "volume_up");
        V.kind = 1;
        V.value = 0.f;
        ADD(IN_GAME ? 4 : 5, 2, y, H_STATUS, std::move(V), "Set the volume", "");
    }
    if (IN_GAME)
        ADD(6, 1, y, H_STATUS, TILE("mic", "", "mic"), "Mute or unmute", "");
    ADD(7, 1, y, H_STATUS, TILE("notifications", "0", "notifications"), "Open notifications", "");
    y -= H_STATUS + GAP;

    // Where to look. These four stay put, so the way around is always the same.
    constexpr float H_NAV = 0.07f;
    const struct {
        EArcPage    page;
        const char* id;
        const char* title;
        const char* icon;
    } PAGES[] = {{EArcPage::Home, "page:home", "Home", "home"}, {EArcPage::People, "page:people", "People", "group"}, {EArcPage::Station, "page:station", "Station", "explore"}, {EArcPage::Opal, "page:opal", "Opal", "settings"}};
    int navCol = 0;
    for (const auto& P : PAGES) {
        auto C = TILE(P.id, P.title, P.icon);
        C.open = g_arcPage == P.page;
        ADD(navCol, 2, y, H_NAV, std::move(C), P.page == g_arcPage ? "" : std::string{"Show "} + P.title, "");
        navCol += 2;
    }
    y -= H_NAV + GAP;

    if (g_arcPage == EArcPage::Home) {
        // Open windows, with their real pictures, nearest first.
        constexpr float H_WINDOWS = 0.27f;
        const auto WINS = gatherWatchWindows();
        if (WINS.empty()) {
            ADD(0, COLS, y, H_WINDOWS, TILE("launcher", "No windows open yet", "web_asset"), "Open an app", "");
        } else {
            const int SHOWN = std::min<int>(WINS.size(), COLS);
            const int SPAN = SHOWN <= 4 ? 2 : 1;
            // Centred on the column lines, so a few windows stand in front of the player.
            const int START = (COLS - SHOWN * SPAN) / 2;
            for (int i = 0; i < SHOWN; ++i) {
                GLScene::SCard C;
                C.id = "win:" + std::to_string(WINS[i].id);
                C.kind = 2;
                C.title = WINS[i].name;
                C.sub = SPAN == 2 ? WINS[i].dirSub : "";
                ADD(START + i * SPAN, SPAN, y, H_WINDOWS, std::move(C), "Go to " + WINS[i].name, "Bring it here");
            }
        }
        y -= H_WINDOWS + GAP;
        // Pinned apps from Opal, with All apps in the last column.
        constexpr float H_APPS = 0.10f;
        int col = 0;
        for (const auto& I : g_arcItems) {
            if (col >= COLS - 1)
                break;
            GLScene::SCard C;
            C.id = I.id;
            C.title = I.title;
            C.iconFile = I.iconFile;
            ADD(col++, 1, y, H_APPS, std::move(C), "Open " + I.title, "");
        }
        ADD(COLS - 1, 1, y, H_APPS, TILE("launcher", "All apps", "apps"), "Open all apps", "");
        y -= H_APPS + GAP;
    } else if (g_arcPage == EArcPage::People) {
        if (!g_net.active()) {
            constexpr float H_BIG = 0.24f, H_NAME = 0.09f;
            auto I = TILE("net:invite", "Invite friends", "person_add");
            I.sub = "Starts your game and copies a link to send";
            I.lit = true;
            ADD(0, 4, y, H_BIG, std::move(I), "Invite friends", "");
            ADD(4, 4, y, H_BIG, TILE("net:join", "", "login"), "", "");
            y -= H_BIG + GAP;
            ADD(0, COLS, y, H_NAME, TILE("net:name", "", "badge"), "Change your name", "");
            y -= H_NAME + GAP;
        } else {
            // One column each. You come first, then everyone else in the order they joined.
            const auto& PEOPLE = g_net.players();
            const int   TOTAL_PEOPLE = 1 + static_cast<int>(PEOPLE.size());
            const int   SPAN = TOTAL_PEOPLE <= 4 ? 2 : 1;
            const int   SHOWN = std::min(TOTAL_PEOPLE, COLS / SPAN);
            constexpr float H_PERSON = 0.12f, H_ROW = 0.066f;
            // You: your mic and your name. Everyone else: how loud they are, and a way to reach them.
            ADD(0, SPAN, y, H_PERSON, TILE("net:me", "", "person"), "", "");
            ADD(0, SPAN, y - H_PERSON - GAP, H_ROW, TILE("mic", "", "mic"), "Mute or unmute", "");
            ADD(0, SPAN, y - H_PERSON - H_ROW - GAP * 2, H_ROW, TILE("net:name", "", "badge"), "Change your name", "");
            for (int i = 1; i < SHOWN; ++i) {
                const auto& P = PEOPLE[static_cast<size_t>(i - 1)];
                const int   X = i * SPAN;
                const std::string ID = std::to_string(P.id);
                ADD(X, SPAN, y, H_PERSON, TILE("person:" + ID, P.name, "person"), "", "");
                auto V = TILE("vol:" + ID, "", "volume_up");
                V.kind = 1;
                V.value = g_voiceLevel[P.id & 15];
                ADD(X, SPAN, y - H_PERSON - GAP, H_ROW, std::move(V), "Set how loud " + P.name + " is", "");
                const float Y3 = y - H_PERSON - H_ROW - GAP * 2;
                if (SPAN == 2) {
                    ADD(X, 1, Y3, H_ROW, TILE("mute:" + ID, "", "volume_off"), "Mute or unmute " + P.name, "");
                    ADD(X + 1, 1, Y3, H_ROW, TILE("goto:" + ID, "Go to", "near_me"), "Go to " + P.name, "");
                } else
                    ADD(X, 1, Y3, H_ROW, TILE("goto:" + ID, "Go to", "near_me"), "Go to " + P.name, "");
            }
            y -= H_PERSON + H_ROW * 2 + GAP * 3;
            constexpr float H_ACT = 0.08f;
            if (netHost()) {
                auto C = TILE("net:copy", "Copy invite link", "content_copy");
                C.sub = "Anyone with it can join";
                ADD(0, 3, y, H_ACT, std::move(C), "Copy the invite link", "");
                auto N = TILE("net:newlink", "New link", "person_add");
                N.sub = "The old link stops working";
                ADD(3, 2, y, H_ACT, std::move(N), "Make a new link", "");
                auto E = TILE("net:end", "End the game", "logout");
                E.sub = "Everyone goes back to their own station";
                ADD(5, 3, y, H_ACT, std::move(E), "End the game", "");
            } else {
                auto E = TILE("net:end", "Leave the game", "logout");
                E.sub = "Back to your own station";
                ADD(0, COLS, y, H_ACT, std::move(E), "Leave the game", "");
            }
            y -= H_ACT + GAP;
        }
    } else if (g_arcPage == EArcPage::Station) {
        // Everywhere on the station. Choosing one takes you straight there.
        constexpr float H_PLACE = 0.078f;
        const size_t COUNT = std::min<size_t>(g_places.size(), 4 * COLS);
        for (size_t i = 0; i < COUNT; ++i) {
            const int ROW = static_cast<int>(i) / COLS, C = static_cast<int>(i) % COLS;
            ADD(C, 1, y - ROW * (H_PLACE + GAP), H_PLACE, TILE("place:" + std::to_string(i), g_places[i].name, ""), "Go to " + g_places[i].name, "");
        }
        y -= (static_cast<int>(COUNT + COLS - 1) / COLS) * (H_PLACE + GAP);
    } else {
        // Opal's own panels, in plain words. Each one opens in the shell, not in the room.
        constexpr float H_SHELL = 0.12f;
        const char* SHELL[8][3] = {{"shell:controls", "Quick settings", "tune"}, {"shell:launcher", "Search", "search"}, {"shell:clipboard", "Clipboard", "content_paste"}, {"shell:screenshot", "Screenshot", "screenshot_monitor"},
                                   {"shell:workspaces", "Workspaces", "view_carousel"}, {"shell:appearance", "Appearance", "palette"}, {"shell:settings", "Settings", "settings"}, {"shell:powerMenu", "Power", "power_settings_new"}};
        for (int i = 0; i < 8; ++i)
            ADD((i % 4) * 2, 2, y - (i / 4) * (H_SHELL + GAP), H_SHELL, TILE(SHELL[i][0], SHELL[i][1], SHELL[i][2]), std::string{"Open "} + SHELL[i][1], "");
        y -= 2 * (H_SHELL + GAP);
    }

    // The same two at the bottom of every page.
    constexpr float H_END = 0.07f;
    auto L = TILE("lights", "Lights here", "lightbulb");
    ADD(0, 4, y, H_END, std::move(L), "Switch the lights here", "");
    ADD(4, 4, y, H_END, TILE("leave", "Leave the 3D view", "logout"), "Leave the 3D view", "");
}

static void rebuildArc() {
    if (g_arcOpen)
        buildArc();
}

static void openArc() {
    refreshStatus();
    const auto& CAM = g_scene.camera();
    g_arcEye = CAM.position;
    g_arcFlat = CAM.forward();
    g_arcFlat.y = 0.f;
    g_arcFlat = normalize(g_arcFlat);
    buildArc();
    g_arcAnchor = g_arcEye;
    g_arcOpen = !g_arcCards.empty();
    g_peekTimer = 0.f;
}

static void closeArc() {
    g_arcOpen = false; // the panels stay a moment, sinking away
}

// P pins the panel under the crosshair where it stands, or takes a pinned one down.
static void togglePin() {
    if (g_aimNow.kind != EAimKind::Card || g_aimNow.window == 2)
        return;
    if (g_aimNow.window) {
        if (g_aimNow.index < g_pinned.size())
            g_pinned.erase(g_pinned.begin() + static_cast<long>(g_aimNow.index));
        return;
    }
    if (g_aimNow.index >= g_arcCards.size())
        return;
    SArcCard A = g_arcCards[g_aimNow.index];
    A.card.overlay = false;
    A.card.alpha = 1.f;
    A.hover = 0.f;
    g_pinned.push_back(std::move(A));
}

// A window's live picture on its panel.
static void applyThumbnail(GLScene::SCard& C) {
    if (C.kind != 2 || C.id.rfind("win:", 0) != 0)
        return;
    const auto  ID = static_cast<std::uintptr_t>(std::strtoull(C.id.c_str() + 4, nullptr, 10));
    const auto* E = g_world.find(ID);
    const auto* SNAP = g_capture.get(ID);
    if (!E || !SNAP || SNAP->texSpan.x <= 0.f || SNAP->texSpan.y <= 0.f || E->logicalHeight <= 0.f) {
        C.thumbTexture = 0;
        return;
    }
    const float W = SNAP->texSpan.x, H = SNAP->texSpan.y;
    C.thumbTexture = SNAP->bigTex ? SNAP->bigTex : SNAP->texID;
    C.thumbGeneration = SNAP->generation;
    C.u0 = std::clamp(E->logicalLeft / W, 0.f, 1.f);
    C.u1 = std::clamp((E->logicalLeft + E->logicalWidth) / W, 0.f, 1.f);
    C.v0 = std::clamp((E->logicalTop + E->logicalHeight) / H, 0.f, 1.f);
    C.v1 = std::clamp(E->logicalTop / H, 0.f, 1.f);
    C.thumbAspect = E->logicalWidth / E->logicalHeight;
}

// Runs every frame: the panels' motion, hover and live state, and the watch. Nothing here touches the compositor.
static void updateShell3D(float dt) {
    // The People page's Join tile says whether a link is waiting. The script reads the clipboard outside the compositor.
    if (g_arcOpen && g_arcPage == EArcPage::People && !g_net.active()) {
        g_peekTimer -= dt;
        if (g_peekTimer <= 0.f) {
            g_peekTimer = 1.5f;
            fireOnUse("arc:net:peek");
        }
    }
    if (!g_arcOpen)
        g_nameEdit = g_joinHint = false;
    if (g_arcOpen) {
        const Vec3 AWAY = g_scene.camera().position - g_arcAnchor;
        if (dot(AWAY, AWAY) > ARC_LEAVE * ARC_LEAVE)
            closeArc();
    }
    // Quick to come, quicker to go.
    g_arcShow = g_arcOpen ? std::min(g_arcShow + dt / 0.2f, 1.f) : std::max(g_arcShow - dt / 0.12f, 0.f);
    if (!g_arcOpen && g_arcShow <= 0.f)
        g_arcCards.clear();
    const float SHOW = 1.f - (1.f - g_arcShow) * (1.f - g_arcShow) * (1.f - g_arcShow);

    std::vector<GLScene::SCard> cards;
    cards.reserve(g_arcCards.size() + g_pinned.size() + 1);
    const auto STEP = std::min(dt * 14.f, 1.f);
    const auto PLACE_CARD = [&](SArcCard& A, bool hovered, float show) {
        applyLive(A);
        applyThumbnail(A.card);
        A.hover += ((hovered ? 1.f : 0.f) - A.hover) * STEP;
        A.card.hover = hovered;
        // A tile under the crosshair comes a little towards the player.
        const float OFFSET = -0.022f * A.hover + 0.05f * (1.f - show);
        A.card.center = A.base + A.card.facing * OFFSET + Vec3{0.f, -0.03f * (1.f - show), 0.f};
        if (A.card.curveRadius > 0.f)
            A.card.curveRadius = ARC_RADIUS + OFFSET;
        A.card.alpha = show;
        cards.push_back(A.card);
    };
    const bool ON_ARC = g_aimNow.kind == EAimKind::Card && g_aimNow.window == 0, ON_PIN = g_aimNow.kind == EAimKind::Card && g_aimNow.window == 1,
               ON_POD = g_aimNow.kind == EAimKind::Card && g_aimNow.window == 2;
    for (size_t i = 0; i < g_arcCards.size(); ++i)
        PLACE_CARD(g_arcCards[i], ON_ARC && g_aimNow.index == i, SHOW);
    for (size_t i = 0; i < g_pinned.size(); ++i)
        PLACE_CARD(g_pinned[i], ON_PIN && g_aimNow.index == i, 1.f);

    // The car's panel stands at its back, one row per deck, top deck first. Only worth drawing from close by.
    g_podCards.clear();
    if (!g_podStops.empty() && g_pod.state != EPodState::Down && podDistance(g_scene.camera().position) < 9.f) {
        constexpr float W = 0.62f, H = 0.13f, GAP = 0.016f;
        const Vec3      AT = g_podStops.front().at;
        const Vec3      BACK{0.f, 0.f, -1.f};
        const int       ROWS = static_cast<int>(g_podStops.size());
        const bool      OPEN = g_pod.state == EPodState::Open;
        if (std::fabs(g_scene.camera().position.y - g_pod.y) < 7.f) {
            static const char* const SUBS[5] = {"Command dome & consoles", "Canteen, bunks & gym", "Hub, office, spine & quarters", "Machine hall & workshop", "Core chamber"};
            for (int i = 0; i < ROWS; ++i) {
                SArcCard A;
                A.card.id = "pod:" + std::to_string(i);
                A.card.title = g_podStops[static_cast<size_t>(i)].name;
                if (i < 5)
                    A.card.sub = SUBS[i];
                A.card.overlay = false;
                A.card.width = W;
                A.card.height = H;
                A.card.facing = BACK;
                const bool CURRENT = OPEN && i == g_pod.stop, GOING = !OPEN && i == g_pod.dest;
                A.card.lit = CURRENT || GOING;
                A.card.open = CURRENT || GOING;
                A.action = CURRENT || GOING ? "" : "Go to " + g_podStops[static_cast<size_t>(i)].name;
                const float Y = g_pod.y + 1.35f + ((ROWS - 1) * 0.5f - i) * (H + GAP);
                A.base = Vec3{AT.x, Y, AT.z} + BACK * 1.62f;
                const bool HOVER = ON_POD && g_aimNow.index == g_podCards.size() && !CURRENT && !GOING;
                A.hover = HOVER ? 1.f : 0.f;
                A.card.hover = HOVER;
                A.card.center = A.base - BACK * (0.012f * A.hover);
                A.card.alpha = 1.f;
                cards.push_back(A.card);
                g_podCards.push_back(std::move(A));
            }
        }
        // Call panel on the landing gatepost for the deck the player stands on.
        const int DECK = podDeckOf(g_scene.camera().position.y);
        if (DECK >= 0 && !g_pod.riding) {
            SArcCard CALL;
            CALL.card.id = "pod:" + std::to_string(DECK);
            const bool HERE = OPEN && g_pod.stop == DECK;
            const bool COMING = !OPEN && g_pod.dest == DECK;
            CALL.card.title = HERE ? "Elevator here" : COMING ? "Arriving..." : "Call elevator";
            if (HERE)
                CALL.card.sub = "Step aboard and choose a deck";
            else if (OPEN && g_pod.stop >= 0 && g_pod.stop < ROWS)
                CALL.card.sub = "At " + g_podStops[static_cast<size_t>(g_pod.stop)].name;
            else if (g_pod.dest >= 0 && g_pod.dest < ROWS)
                CALL.card.sub = "Moving to " + g_podStops[static_cast<size_t>(g_pod.dest)].name;
            CALL.card.icon = HERE ? "meeting_room" : COMING ? "south" : "swap_vert";
            CALL.card.overlay = false;
            CALL.card.width = 0.44f;
            CALL.card.height = 0.14f;
            CALL.card.facing = {0.f, 0.f, -1.f};
            CALL.card.lit = HERE || COMING;
            CALL.card.open = HERE || COMING;
            CALL.action = HERE || COMING ? "" : "Call elevator to " + g_podStops[static_cast<size_t>(DECK)].name;
            CALL.base = {AT.x + 1.88f, g_podStops[static_cast<size_t>(DECK)].at.y + 1.38f, AT.z + 2.52f};
            const bool HOVER = ON_POD && g_aimNow.index == g_podCards.size() && !HERE && !COMING;
            CALL.hover = HOVER ? 1.f : 0.f;
            CALL.card.hover = HOVER;
            CALL.card.center = CALL.base - CALL.card.facing * (0.012f * CALL.hover);
            CALL.card.alpha = 1.f;
            cards.push_back(CALL.card);
            g_podCards.push_back(std::move(CALL));
        }
    }

    // A tap of Q does nothing. The watch comes up only for a hold, and never while a window has the keys.
    if (g_using || g_freeCursor || g_autoFreed) {
        g_wristKey = false;
        g_radioHeld = false; // nobody stays on the air after going back to a window
    }
    const bool WAS_HELD = g_wristHeld;
    g_wristHold = g_wristKey ? g_wristHold + dt : 0.f;
    g_wristHeld = g_wristHold >= WRIST_HOLD_SECONDS;
    if (g_wristHeld && !WAS_HELD) {
        g_watchCursor = 0; // a waiting message first, then the time
        g_wantStatus = true;
    }
    if (g_pingNew) {
        g_pingNew = false;
        g_watchCursor = 0;
        g_wantStatus = true;
    }
    g_pingRaise = std::max(g_pingRaise - dt, 0.f);
    const bool PING_UP = g_pingRaise > 0.f && !g_ping.empty();

    const float TARGET = (g_wristHeld || PING_UP) && ownsInput() && !g_using ? 1.f : 0.f;
    g_wristRaise += (TARGET - g_wristRaise) * std::min(dt * 11.f, 1.f);
    const auto& CAM = g_scene.camera();
    bool arm = false;
    Vec3 armAt{}, armX{1.f, 0.f, 0.f}, armY{0.f, 1.f, 0.f};
    if (g_wristRaise > 0.01f) {
        buildWatchPages();
        const float EASE = g_wristRaise * g_wristRaise * (3.f - 2.f * g_wristRaise);
        const Vec3  F = CAM.centerRay();
        const Vec3  R = normalize(cross(F, Vec3{0.f, 1.f, 0.f}));
        const Vec3  U = cross(R, F);

        // Raised across the body, the way anyone looks at a watch: in from the lower left, face turned to the eye.
        const float LIFT = (1.f - EASE);
        // A message taps the wrist: a short shake as it comes up, then still.
        static float s_shake = 0.f;
        s_shake = PING_UP && g_pingRaise > 4.3f ? s_shake + dt : 0.f;
        const float BUZZ = s_shake > 0.f ? std::sin(s_shake * 75.f) * 0.004f : 0.f;
        armAt = CAM.position + F * 0.58f + R * (-0.08f - LIFT * 0.2f + BUZZ) + U * (-0.13f - LIFT * 0.55f);
        const Vec3 TO_EYE = normalize(CAM.position - armAt);
        const Vec3 FACE_R = normalize(cross(U, TO_EYE));
        const Vec3 FACE_U = cross(TO_EYE, FACE_R);
        const float ROLL = (11.f + LIFT * 34.f) * 0.0174532925f;
        armX = FACE_R * std::cos(ROLL) + FACE_U * std::sin(ROLL);
        armY = FACE_U * std::cos(ROLL) - FACE_R * std::sin(ROLL);
        arm = true;

        const auto& P = g_watchPages[std::clamp<size_t>(g_watchCursor, 0, g_watchPages.size() - 1)];
        char        when[16] = {}, day[32] = {};
        const auto  NOW = std::time(nullptr);
        std::tm     LOCAL{};
        localtime_r(&NOW, &LOCAL);
        std::strftime(when, sizeof(when), "%H:%M", &LOCAL);
        std::strftime(day, sizeof(day), "%a %-d %b", &LOCAL);

        GLScene::SCard W;
        W.id = "wrist";
        W.kind = 3;
        W.title = P.kind == "clock" ? when : P.title;
        W.sub = P.sub;
        W.icon = P.icon;
        W.value = P.arrow;
        W.extra = P.kind + "|" + std::to_string(g_watchCursor) + "|" + std::to_string(g_watchPages.size()) + "|" + placeNameFor(CAM.position) + "|" + day + "|" +
            std::to_string(g_status.unread) + "|" + (g_status.muted || g_status.volume < 0.f ? std::string{g_status.muted ? "0" : ""} : std::to_string(static_cast<int>(std::lround(g_status.volume * 100.f)))) + "|" + g_status.weather;
        W.width = 0.21f;
        W.height = 0.245f;
        W.center = armAt + TO_EYE * 0.0035f;
        W.facing = TO_EYE * -1.f;
        // A card turns by yaw and pitch, which keeps its right edge level, and the case does not stay level when looking up or down.
        // So the roll is measured against the case, to keep the face on it at every angle.
        const float FACE_YAW = std::atan2(TO_EYE.x, TO_EYE.z);
        const Vec3  LEVEL_R{std::cos(FACE_YAW), 0.f, -std::sin(FACE_YAW)};
        const Vec3  LEVEL_U = cross(TO_EYE, LEVEL_R);
        W.roll = std::atan2(dot(armX, LEVEL_U), dot(armX, LEVEL_R));
        cards.push_back(std::move(W));
    }
    g_scene.setCards(std::move(cards));
    g_scene.setArm(arm, armAt, armX, armY);
}

// The keyboard went to something else, so a held Q can never be released here.
static void interactionKeyGone() {
    g_wristKey = false;
}

// One key, one step at a time: the window you look at gets focus. A window with focus goes fullscreen, and back.
static void focusThenFullscreen(std::uintptr_t id) {
    const auto W = Compat::findWindowById(id);
    if (!W)
        return;
    if (!g_using || g_usingId != id) {
        beginUse(id, false);
        return;
    }
    // A docked window toggles its client fullscreen only, through Lua: it fills its screen and never covers the monitor.
    if (g_docks.contains(id)) {
        const bool CLIENT_FS = Fullscreen::controller()->getFullscreenModes(W).client == Fullscreen::FSMODE_FULLSCREEN;
        fireOnUse(dockedFsEvent(CLIENT_FS ? "off" : "screen", id));
        return;
    }
    const auto MODE = Fullscreen::controller()->isFullscreen(W, Fullscreen::FSMODE_FULLSCREEN) ? Fullscreen::FSMODE_NONE : Fullscreen::FSMODE_FULLSCREEN;
    Fullscreen::controller()->setFullscreenMode(W, MODE, MODE);
}

static bool interactionKey(xkb_keysym_t sym, bool pressed) {
    if (!pressed && (sym == XKB_KEY_r || sym == XKB_KEY_R) && g_radioHeld) {
        g_radioHeld = false;
        return true;
    }
    // While a name is being typed, the keys type it.
    if (g_nameEdit && g_arcOpen && g_keyPlain) {
        if (!pressed)
            return true;
        if (sym == XKB_KEY_Return || sym == XKB_KEY_KP_Enter) {
            g_nameEdit = false;
            if (!g_nameDraft.empty()) {
                g_netName = g_nameDraft;
                if (g_net.active())
                    g_net.sendName(g_netName);
                fireOnUse("arc:net:name:" + g_netName);
            }
        } else if (sym == XKB_KEY_Escape || sym == XKB_KEY_Tab) {
            g_nameEdit = false;
        } else if (sym == XKB_KEY_BackSpace) {
            while (!g_nameDraft.empty()) {
                const unsigned char LAST = g_nameDraft.back();
                g_nameDraft.pop_back();
                if ((LAST >> 6) != 2)
                    break;
            }
        } else {
            const uint32_t CODE = xkb_keysym_to_utf32(sym);
            char           UTF8[8] = {};
            if (CODE >= 0x20 && CODE != 0x7f && xkb_keysym_to_utf8(sym, UTF8, sizeof(UTF8)) > 0 && g_nameDraft.size() + std::strlen(UTF8) <= 24)
                g_nameDraft += UTF8;
        }
        return true;
    }
    // The end of a hold belongs to the room, wherever the keys went since.
    if (!pressed && (sym == XKB_KEY_q || sym == XKB_KEY_Q) && g_wristKey) {
        g_wristKey = false;
        return true;
    }
    // Super + Esc steps back from a window, and also ends a free mouse.
    if (pressed && sym == XKB_KEY_Escape && g_superHeld) {
        if (g_using) {
            // A window on its way to fullscreen comes back first. The player is still using it after.
            const auto W = Compat::findWindowById(g_usingId);
            if (W && Fullscreen::controller()->isFullscreen(W, Fullscreen::FSMODE_FULLSCREEN))
                Fullscreen::controller()->setFullscreenMode(W, Fullscreen::FSMODE_NONE, Fullscreen::FSMODE_NONE);
            else {
                clearDockedClientFullscreen(g_usingId);
                endUse();
            }
            return true;
        }
        if (g_freeCursor) {
            g_freeCursor = false;
            setKeyboardMode(EKeyboardMode::Space);
            return true;
        }
        close3D();
        return true;
    }
    if (pressed && sym == XKB_KEY_c && g_superHeld && g_using) {
        centreOnWindow(g_usingId);
        return true;
    }
    if (pressed && sym == XKB_KEY_f && g_superHeld) {
        const auto ID = g_using ? g_usingId : (g_aimNow.kind == EAimKind::Window ? g_aimNow.window : 0);
        if (ID) {
            focusThenFullscreen(ID);
            return true;
        }
    }
    if (g_superHeld) {
        g_wristKey = false;
        if (pressed && (sym == XKB_KEY_q || sym == XKB_KEY_Q) && !g_using && g_aimNow.kind == EAimKind::Window) {
            if (const auto W = Compat::findWindowById(g_aimNow.window)) {
                Compat::focusWindow(W);
                g_lastFocusId = g_aimNow.window;
            }
        }
        return false;
    }
    if (g_using)
        return false; // every other key belongs to the app

    // With a modifier held, a key is a shortcut. Ctrl + Q, Alt + Tab and the like are not the room's.
    if (!g_keyPlain)
        return false;

    // With panels, Tab opens them. Esc or Tab puts them away. Walking away does too.
    if (sym == XKB_KEY_Tab && g_hasOnUse && !g_autoFreed && !g_freeCursor) {
        if (pressed) {
            if (g_arcOpen)
                closeArc();
            else
                openArc();
        }
        return true;
    }
    if (sym == XKB_KEY_Escape && g_arcOpen) {
        if (pressed)
            closeArc();
        return true;
    }
    if (sym == XKB_KEY_Tab && !g_autoFreed) {
        if (pressed) {
            g_freeCursor = !g_freeCursor;
            setKeyboardMode(g_freeCursor ? EKeyboardMode::Window : EKeyboardMode::Space);
        }
        return true;
    }
    if (g_keyboardMode != EKeyboardMode::Space)
        return false;
    // Any move away from a seat stands up, so nobody has to learn a key to get out of it.
    if (g_seat >= 0 && pressed && !g_superHeld &&
        (sym == XKB_KEY_space || sym == XKB_KEY_w || sym == XKB_KEY_a || sym == XKB_KEY_s || sym == XKB_KEY_d)) {
        standUp();
        return true;
    }
    if (sym == XKB_KEY_q || sym == XKB_KEY_Q) {
        if (pressed)
            g_wristKey = true;
        return true;
    }
    if (sym == XKB_KEY_F1) {
        if (pressed)
            g_helpOpen = !g_helpOpen;
        return true;
    }
    if (sym == XKB_KEY_g || sym == XKB_KEY_G) {
        // One key goes through what the player can hold: portal gun, gravity tool, empty hands.
        if (pressed) {
            if (!g_gun && !g_gravTool) {
                g_gun = true;
                g_toast = "Portal gun. Click and right click place the two portals";
            } else if (g_gun) {
                g_gun = false;
                g_gravTool = true;
                g_toast = "Gravity tool. Pull and push loose things, and hold Space in the air to fly";
            } else {
                g_gravTool = false;
                g_toast = "Hands empty";
            }
            g_toastTime = 3.f;
        }
        return true;
    }
    if ((sym == XKB_KEY_r || sym == XKB_KEY_R) && g_gun) {
        if (pressed)
            portalClearOwn();
        return true;
    }
    if (g_net.active() && (sym == XKB_KEY_m || sym == XKB_KEY_M)) {
        if (pressed)
            g_micMuted = !g_micMuted;
        return true;
    }
    if (g_net.active() && (sym == XKB_KEY_r || sym == XKB_KEY_R)) {
        if (pressed)
            g_radioHeld = true;
        return true;
    }
    if (sym == XKB_KEY_p && g_aimNow.kind == EAimKind::Card) {
        if (pressed)
            togglePin();
        return true;
    }
    if (sym == XKB_KEY_f && g_aimNow.kind == EAimKind::Window) {
        if (pressed)
            beginUse(g_aimNow.window, true);
        return true;
    }
    return false;
}
