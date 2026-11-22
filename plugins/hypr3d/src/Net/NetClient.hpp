#pragma once
#include <chrono>
#include <cstdint>
#include <string>
#include <vector>

#include "World/Camera.hpp"

namespace H3D {

// The compositor's side of multiplayer. It exchanges small checked records with the opal3d-net helper over a
// local socket and never touches the network, so nothing from another machine can reach Hyprland unchecked.
struct SRemotePlayer {
    uint8_t     id = 0, flags = 0;
    Vec3        eye{}, targetEye{};
    float       yaw = 0.f, targetYaw = 0.f, pitch = 0.f;
    float       speed = 0.f, walk = 0.f; // for the figure's stride
    std::string name;
};

struct SNetEvent {
    uint8_t                    from = 0;
    std::vector<unsigned char> data;
};

enum class ENetState : uint8_t { Off, Connecting, Playing, Ended };
enum class ENetReason : uint8_t { None, Full, HostGone, Unreachable, RelayDown };

// Room sound: tells the opal3d-net sound program what to play. Nothing comes back, and a send never waits.
class CSoundClient {
  public:
    ~CSoundClient();
    void open(const std::string& path);
    void close();
    bool active() const {
        return m_fd >= 0;
    }
    void listener(const Vec3& eye, float yaw, float pitch);
    void play(uint8_t sound, const Vec3& at, float gain);
    void loop(uint8_t slot, uint8_t sound, const Vec3& at, float gain);

  private:
    void send(const unsigned char* data, size_t size);
    int         m_fd = -1;
    std::string m_path;
};

class CNetClient {
  public:
    static constexpr size_t kEventMax = 180;
    static constexpr uint8_t kFlagGun = 1, kFlagMuted = 2, kFlagTalking = 4, kFlagRadio = 8;

    ~CNetClient();
    bool open(const std::string& helperSocket);
    void close();
    bool active() const {
        return m_fd >= 0;
    }
    // Reads what arrived and moves each player towards their latest pose. Never blocks.
    void update(float dt);
    void sendPose(const Vec3& eye, float yaw, float pitch, uint8_t flags);
    void sendEvent(const unsigned char* data, size_t size);
    void sendName(const std::string& name);
    void sendLeave();
    void sendGain(uint8_t slot, uint8_t percent);
    const std::vector<SRemotePlayer>& players() const {
        return m_players;
    }
    std::vector<SNetEvent> takeEvents() {
        return std::move(m_events);
    }
    ENetState state() const {
        return m_state;
    }
    ENetReason reason() const {
        return m_reason;
    }
    uint8_t slot() const {
        return m_slot;
    }
    bool isHost() const {
        return m_host;
    }

  private:
    void apply(const unsigned char* data, size_t size);
    void sendRecord(const unsigned char* data, size_t size);

    int                                   m_fd = -1;
    std::string                           m_helper, m_own;
    std::vector<SRemotePlayer>            m_players;
    std::vector<SNetEvent>                m_events;
    std::chrono::steady_clock::time_point m_lastPeers{}, m_lastStatus{}, m_opened{};
    ENetState                             m_state = ENetState::Off;
    ENetReason                            m_reason = ENetReason::None;
    uint8_t                               m_slot = 0;
    bool                                  m_host = false;
};

}
