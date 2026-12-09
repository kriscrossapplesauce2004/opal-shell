#pragma once

#include "Render/MapModel.hpp"
#include "World/Camera.hpp"

#include <array>
#include <string>
#include <vector>

namespace H3D {

// Live light that bounces, with no bake.
// The world near the player is made into voxels (two levels round the camera).
// Direct light goes into the voxels each frame. A grid of probes then traces rays
// through the voxels and keeps what it sees. Surfaces read the probes for their
// indirect light. The previous probes light the voxels, so light bounces many times.
class CLiveGI {
  public:
    static constexpr int kLevels = 2;
    static constexpr int kVox = 128;                         // voxels per side, each level
    static constexpr int kPX = 32, kPY = 16, kPZ = 32;       // probes per level
    static constexpr int kIrr = 8, kDep = 16;                // probe tile sizes, border included
    static constexpr int kSlices = 16;                       // probes are updated in this many parts
    static constexpr float kVoxSize[kLevels] = {0.25f, 1.0f};
    static constexpr float kProbeSpacing[kLevels] = {1.0f, 4.0f};

    // GLSL: the GI block, its samplers and giIndirect(P, N, V). Texture units 11 and 12.
    static const char* shaderBlock();

    bool ensureReady();
    bool failed() const { return m_failed; }

    // Turn on for a world. Off gives giIndirect weight 0, so shaders use their old light.
    void setEnabled(bool on);
    bool enabled() const { return m_enabled && m_ready; }
    // True once every probe near the player has been traced a few times.
    bool settled() const { return enabled() && m_settleFrames > kSlices * kLevels * 4; }
    // Make the voxels again, for example after a model loads, moves or a door opens.
    void markDirty() { m_dirty = true; }

    struct SInputs {
        Vec3                    camera{};
        std::vector<CMapModel*> models;
        bool                    modelsSettled = true;
        unsigned frameUBO = 0;        // the pipeline's Frame block (lights, sun, cascades)
        unsigned envArray = 0;        // sky and room reflections; layer 0 is the sky
        unsigned frame = 0;
    };
    // Runs the voxel, light and probe work for this frame. Call before the opaque pass.
    void update(const SInputs& in);

    // Binds the GI block at binding 1 and the probe textures at units 11 and 12.
    // With GI off it still binds a block that says off.
    void bindForShading(unsigned program);
    void bindBlock();

    float lastMs() const { return m_ms; }
    void  shutdown();

  private:
    struct SUBO;
    void voxelize(int level, const std::vector<CMapModel*>& models);
    void inject(int level, int phase, unsigned frameUBO, unsigned envArray);
    void traceProbes(int level, int slice, unsigned frameUBO, unsigned envArray);
    void resetProbes(int level, const std::array<int, 3>& oldBase);
    void writeUBO();
    void bindTraceTextures(unsigned envArray);

    bool m_ready = false, m_failed = false, m_enabled = false, m_dirty = true;
    int  m_settleFrames = 0;
    float m_ms = 0.f;

    unsigned m_voxProg = 0, m_clearProg = 0, m_injectProg = 0, m_traceProg = 0, m_resetProg = 0;
    unsigned m_voxFBO = 0, m_ubo = 0;
    SPBRLocs m_voxLocs{};
    int m_uVoxLo = -1, m_uClearLevel = -1, m_uInjLevel = -1, m_uInjPhase = -1;
    int m_uTrLevel = -1, m_uTrSlice = -1, m_uTrRot = -1, m_uResLevel = -1, m_uResOld = -1;

    struct SLevel {
        unsigned albedo = 0, normal = 0, emit = 0, radiance = 0;
        std::array<float, 3> voxLo{1e9f, 1e9f, 1e9f};
        std::array<int, 3>   probeBase{-100000, -100000, -100000};
        bool voxelsValid = false;
    };
    std::array<SLevel, kLevels> m_levels{};
    unsigned m_irr = 0, m_dep = 0; // 2D array textures, one layer per level
    unsigned m_rng = 12345u;
};

} // namespace H3D
