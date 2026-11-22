// What the room sounds like. The sound itself is made in the opal3d-net sound program: this only says what and where.

// Which loop is which. Each slot holds one sound at a time.
enum : uint8_t { LOOP_AIR = 0, LOOP_CAR = 1, LOOP_PORTAL_A = 2, LOOP_PORTAL_B = 3, LOOP_JET = 4, LOOP_SPOTS = 8 };

static void soundPlay(uint8_t sound, const Vec3& at, float gain) {
    if (g_sound.active())
        g_sound.play(sound, at, gain);
}

// Footfalls, for this player and for everyone else in the game.
static void soundSteps(float dt) {
    static float s_walked = 0.f;
    static float s_theirs[16] = {};
    if (g_bodyIf && !g_playerBody.IsInvalid() && g_grounded && !g_pod.riding && g_seat < 0 && !g_playerFlying) {
        const auto V = g_bodyIf->GetLinearVelocity(g_playerBody);
        s_walked += std::hypot(V.GetX(), V.GetZ()) * dt;
        if (s_walked > 1.45f) {
            s_walked = 0.f;
            const auto& EYE = g_scene.camera().position;
            soundPlay(SND_FOOTSTEP, {EYE.x, EYE.y - Camera::kEyeHeight, EYE.z}, 0.55f);
        }
    }
    for (const auto& P : g_net.players()) {
        // The stride's phase passes a half turn twice each cycle, once per foot.
        const float STEP = std::floor(P.walk / 3.14159265f);
        float&      LAST = s_theirs[P.id & 15];
        if (STEP != LAST) {
            LAST = STEP;
            if (P.speed > 0.6f)
                soundPlay(SND_FOOTSTEP, {P.eye.x, P.eye.y - Camera::kEyeHeight, P.eye.z}, 0.8f);
        }
    }
}

// A loose thing that suddenly loses speed has just hit something.
static void soundProps() {
    static std::vector<float> s_speed;
    static std::vector<float> s_cool;
    if (!g_bodyIf)
        return;
    s_speed.resize(g_sceneObjects.size(), 0.f);
    s_cool.resize(g_sceneObjects.size(), 0.f);
    for (size_t i = 0; i < g_sceneObjects.size() && i < g_joltBodies.size(); ++i) {
        if (s_cool[i] > 0.f)
            s_cool[i] = std::max(0.f, s_cool[i] - 0.016f);
        if (!g_sceneObjects[i].physics || !g_joltBodies[i].valid || i == g_mapGrabIndex)
            continue;
        const auto  V = g_bodyIf->GetLinearVelocity(g_joltBodies[i].body);
        const float NOW = V.Length();
        if (s_cool[i] <= 0.f && s_speed[i] > 2.2f && s_speed[i] - NOW > 2.0f) {
            const auto P = g_bodyIf->GetCenterOfMassPosition(g_joltBodies[i].body);
            soundPlay(SND_THUD, {static_cast<float>(P.GetX()), static_cast<float>(P.GetY()), static_cast<float>(P.GetZ())}, std::min((s_speed[i] - NOW) * 0.16f, 1.0f));
            s_cool[i] = 0.6f;
        }
        s_speed[i] = NOW;
    }
}

static void updateRoomSound(float dt) {
    if (!g_sound.active())
        return;
    static float s_slow = 0.f;
    const auto&  CAM = g_scene.camera();
    g_sound.listener(CAM.position, CAM.yaw, CAM.pitch);
    soundSteps(dt);
    soundProps();

    // The car hums while it travels, and rings when it arrives.
    static EPodState s_podWas = EPodState::Down;
    if (!g_podStops.empty()) {
        const Vec3 CAR{g_podStops.front().at.x, g_pod.y + 1.2f, g_podStops.front().at.z};
        if (s_podWas != g_pod.state) {
            if (g_pod.state == EPodState::Opening)
                soundPlay(SND_CHIME, CAR, 0.9f);
            else if (g_pod.state == EPodState::Closing)
                soundPlay(SND_DOOR, CAR, 0.6f);
            s_podWas = g_pod.state;
        }
        g_sound.loop(LOOP_CAR, SND_MOTOR, CAR, g_pod.state == EPodState::Moving ? 0.7f : 0.f);
    }

    g_sound.loop(LOOP_JET, SND_MOTOR, CAM.position, g_jetOn ? 0.45f : 0.f);
    s_slow += dt;
    if (s_slow < 0.25f)
        return;
    s_slow = 0.f;
    g_sound.loop(LOOP_AIR, SND_AIR, CAM.position, 0.5f);
    for (size_t i = 0; i < g_soundSpots.size() && i < 16; ++i)
        g_sound.loop(static_cast<uint8_t>(LOOP_SPOTS + i), g_soundSpots[i].sound, g_soundSpots[i].at, g_soundSpots[i].gain);

    // The nearest two portals hum.
    struct SNear {
        Vec3  at{};
        float dist = 1e9f;
    };
    SNear best[2];
    for (const auto& PAIR : g_portals)
        for (const auto& P : PAIR.p) {
            if (!P.on)
                continue;
            const Vec3  D = P.pos - CAM.position;
            const float DIST = dot(D, D);
            if (DIST < best[0].dist) {
                best[1] = best[0];
                best[0] = {P.pos, DIST};
            } else if (DIST < best[1].dist)
                best[1] = {P.pos, DIST};
        }
    for (int i = 0; i < 2; ++i)
        g_sound.loop(static_cast<uint8_t>(LOOP_PORTAL_A + i), SND_PORTAL_HUM, best[i].at, best[i].dist < 1e8f ? 0.5f : 0.f);
}
