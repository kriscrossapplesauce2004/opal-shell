#include "NetClient.hpp"

#include <algorithm>
#include <cmath>
#include <cstring>
#include <fcntl.h>
#include <sys/socket.h>
#include <sys/un.h>
#include <unistd.h>

namespace H3D {

namespace {
constexpr size_t kPose = 20, kName = 24, kEntry = 1 + kPose + 1 + kName, kMaxPlayers = 16;
constexpr unsigned char kRecPose = 0x01, kRecEvent = 0x02, kRecLeave = 0x03, kRecName = 0x04;
constexpr unsigned char kRecPeers = 0x11, kRecFrom = 0x12, kRecStatus = 0x13;

bool fillAddress(sockaddr_un& out, const std::string& path) {
    if (path.size() >= sizeof(out.sun_path))
        return false;
    std::memset(&out, 0, sizeof(out));
    out.sun_family = AF_UNIX;
    std::memcpy(out.sun_path, path.c_str(), path.size() + 1);
    return true;
}

float wrapAngle(float a) {
    if (!std::isfinite(a))
        return 0.f;
    a = std::fmod(a, 6.28318530f);
    if (a > 3.14159265f)
        a -= 6.28318530f;
    else if (a < -3.14159265f)
        a += 6.28318530f;
    return a;
}
}

CNetClient::~CNetClient() {
    close();
}

bool CNetClient::open(const std::string& helperSocket) {
    close();
    sockaddr_un own{};
    m_helper = helperSocket;
    m_own = helperSocket + ".plugin";
    if (!fillAddress(own, m_own))
        return false;
    m_fd = socket(AF_UNIX, SOCK_DGRAM | SOCK_NONBLOCK | SOCK_CLOEXEC, 0);
    if (m_fd < 0)
        return false;
    unlink(m_own.c_str());
    if (bind(m_fd, reinterpret_cast<const sockaddr*>(&own), sizeof(own)) != 0) {
        close();
        return false;
    }
    m_opened = m_lastPeers = m_lastStatus = std::chrono::steady_clock::now();
    m_state = ENetState::Connecting;
    m_reason = ENetReason::None;
    m_slot = 0;
    m_host = false;
    return true;
}

void CNetClient::close() {
    if (m_fd >= 0) {
        ::close(m_fd);
        unlink(m_own.c_str());
    }
    m_fd = -1;
    m_players.clear();
    m_events.clear();
    m_state = ENetState::Off;
}

void CNetClient::sendRecord(const unsigned char* data, size_t size) {
    sockaddr_un helper{};
    if (m_fd < 0 || !fillAddress(helper, m_helper))
        return;
    sendto(m_fd, data, size, MSG_DONTWAIT | MSG_NOSIGNAL, reinterpret_cast<const sockaddr*>(&helper), sizeof(helper));
}

void CNetClient::sendPose(const Vec3& eye, float yaw, float pitch, uint8_t flags) {
    const float   VALUES[5] = {eye.x, eye.y, eye.z, yaw, pitch};
    unsigned char out[2 + kPose];
    out[0] = kRecPose;
    std::memcpy(out + 1, VALUES, kPose);
    out[1 + kPose] = flags;
    sendRecord(out, sizeof(out));
}

void CNetClient::sendEvent(const unsigned char* data, size_t size) {
    if (size == 0 || size > kEventMax)
        return;
    unsigned char out[1 + kEventMax];
    out[0] = kRecEvent;
    std::memcpy(out + 1, data, size);
    sendRecord(out, 1 + size);
}

void CNetClient::sendName(const std::string& name) {
    unsigned char out[1 + kName] = {kRecName};
    const size_t  N = std::min(name.size(), kName);
    std::memcpy(out + 1, name.data(), N);
    sendRecord(out, 1 + N);
}

void CNetClient::sendGain(uint8_t slot, uint8_t percent) {
    const unsigned char OUT[3] = {0x05, slot, percent};
    sendRecord(OUT, 3);
}

void CNetClient::sendLeave() {
    const unsigned char OUT = kRecLeave;
    sendRecord(&OUT, 1);
}

void CNetClient::apply(const unsigned char* data, size_t size) {
    if (size < 1)
        return;
    const auto NOW = std::chrono::steady_clock::now();
    if (data[0] == kRecStatus) {
        if (size != 5 || data[1] > 2 || data[2] > 4)
            return;
        m_state = data[1] == 0 ? ENetState::Connecting : data[1] == 1 ? ENetState::Playing : ENetState::Ended;
        m_reason = static_cast<ENetReason>(data[2]);
        m_slot = data[3] < kMaxPlayers ? data[3] : 0;
        m_host = data[4] != 0;
        m_lastStatus = NOW;
        return;
    }
    if (data[0] == kRecFrom) {
        if (size < 3 || size > 2 + kEventMax || data[1] >= kMaxPlayers || m_events.size() >= 1024)
            return;
        m_events.push_back({data[1], std::vector<unsigned char>(data + 2, data + size)});
        return;
    }
    if (data[0] != kRecPeers || size < 2)
        return;
    const size_t COUNT = data[1];
    if (COUNT > kMaxPlayers || size != 2 + COUNT * kEntry)
        return;
    std::vector<SRemotePlayer> next;
    next.reserve(COUNT);
    for (size_t i = 0; i < COUNT; ++i) {
        const unsigned char* E = data + 2 + i * kEntry;
        float                V[5];
        std::memcpy(V, E + 1, kPose);
        if (E[0] >= kMaxPlayers || !std::all_of(V, V + 5, [](float v) { return std::isfinite(v) && std::fabs(v) < 100000.f; }))
            continue;
        SRemotePlayer P;
        P.id = E[0];
        P.targetEye = {V[0], V[1], V[2]};
        P.targetYaw = wrapAngle(V[3]);
        P.pitch = std::clamp(V[4], -1.6f, 1.6f);
        P.flags = E[1 + kPose];
        const char* NAME = reinterpret_cast<const char*>(E + 2 + kPose);
        P.name.assign(NAME, strnlen(NAME, kName));
        const auto OLD = std::find_if(m_players.begin(), m_players.end(), [&](const auto& O) { return O.id == P.id; });
        if (OLD != m_players.end()) {
            P.eye = OLD->eye;
            P.yaw = OLD->yaw;
            P.speed = OLD->speed;
            P.walk = OLD->walk;
            // Someone who stepped through a portal or warped appears there at once.
            const Vec3 JUMP = P.targetEye - OLD->eye;
            if (dot(JUMP, JUMP) > 9.f)
                P.eye = P.targetEye;
        } else {
            P.eye = P.targetEye;
            P.yaw = P.targetYaw;
        }
        next.push_back(std::move(P));
    }
    m_players = std::move(next);
    m_lastPeers = NOW;
}

void CNetClient::update(float dt) {
    if (m_fd < 0)
        return;
    unsigned char buffer[2 + kMaxPlayers * kEntry + kEventMax + 1];
    for (int i = 0; i < 256; ++i) {
        const ssize_t SIZE = recv(m_fd, buffer, sizeof(buffer), MSG_DONTWAIT);
        if (SIZE <= 0)
            break;
        apply(buffer, static_cast<size_t>(SIZE));
    }
    const auto NOW = std::chrono::steady_clock::now();
    // The helper has gone quiet: nobody is known to be here any more.
    if (NOW - m_lastPeers > std::chrono::seconds(4))
        m_players.clear();
    // A helper that never started or has died says nothing at all.
    if (m_state != ENetState::Ended && NOW - m_lastStatus > std::chrono::seconds(6)) {
        m_state = ENetState::Ended;
        m_reason = m_slot || m_host ? ENetReason::HostGone : ENetReason::Unreachable;
    }
    const float T = std::min(dt * 14.f, 1.f);
    for (auto& P : m_players) {
        const Vec3 BEFORE = P.eye;
        P.eye = P.eye + (P.targetEye - P.eye) * T;
        P.yaw = wrapAngle(P.yaw + wrapAngle(P.targetYaw - P.yaw) * T);
        if (dt > 0.0001f) {
            const Vec3  D = P.eye - BEFORE;
            const float V = std::min(std::hypot(D.x, D.z) / dt, 12.f);
            P.speed += (V - P.speed) * std::min(dt * 8.f, 1.f);
            P.walk = std::fmod(P.walk + P.speed * dt * 4.6f, 6.2831853f);
        }
    }
}

CSoundClient::~CSoundClient() {
    close();
}

void CSoundClient::open(const std::string& path) {
    close();
    m_path = path;
    m_fd = socket(AF_UNIX, SOCK_DGRAM | SOCK_NONBLOCK | SOCK_CLOEXEC, 0);
}

void CSoundClient::close() {
    if (m_fd >= 0) {
        const unsigned char QUIT = 0x24;
        send(&QUIT, 1);
        ::close(m_fd);
    }
    m_fd = -1;
}

void CSoundClient::send(const unsigned char* data, size_t size) {
    sockaddr_un to{};
    if (m_fd < 0 || !fillAddress(to, m_path))
        return;
    sendto(m_fd, data, size, MSG_DONTWAIT | MSG_NOSIGNAL, reinterpret_cast<const sockaddr*>(&to), sizeof(to));
}

void CSoundClient::listener(const Vec3& eye, float yaw, float pitch) {
    const float   VALUES[5] = {eye.x, eye.y, eye.z, yaw, pitch};
    unsigned char out[21] = {0x21};
    std::memcpy(out + 1, VALUES, 20);
    send(out, sizeof(out));
}

void CSoundClient::play(uint8_t sound, const Vec3& at, float gain) {
    const float   VALUES[4] = {at.x, at.y, at.z, gain};
    unsigned char out[18] = {0x22, sound};
    std::memcpy(out + 2, VALUES, 16);
    send(out, sizeof(out));
}

void CSoundClient::loop(uint8_t slot, uint8_t sound, const Vec3& at, float gain) {
    const float   VALUES[4] = {at.x, at.y, at.z, gain};
    unsigned char out[19] = {0x23, slot, sound};
    std::memcpy(out + 3, VALUES, 16);
    send(out, sizeof(out));
}

}
