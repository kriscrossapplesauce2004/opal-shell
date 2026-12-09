#pragma once

#include "Render/LiveGI.hpp"
#include "Render/MapModel.hpp"
#include "World/Camera.hpp"

#include <array>
#include <atomic>
#include <cstdint>
#include <functional>
#include <memory>
#include <stop_token>
#include <string>
#include <thread>
#include <vector>

namespace H3D {

// The look of a world. Every world sets its own values.
struct SWorldEnv {
    std::string sky;                  // equirectangular image (.hdr gives real light levels)
    float       skyIntensity = 1.0f;
    float       skyYaw       = 0.0f;  // degrees
    float       skySpin      = 0.0f;  // degrees per second
    Vec3        sunDir{0.3f, 0.8f, 0.4f}; // points to the sun
    Vec3        sunColor{1.0f, 0.96f, 0.9f};
    float       sunIntensity = 0.0f;
    Vec3        ambient{0.03f, 0.035f, 0.045f};
    float       exposure     = 1.0f;
    Vec3        fogColor{0.5f, 0.55f, 0.6f};
    float       fogDensity   = 0.0f;
    float       fogHeight    = 0.0f;
    float       fogFalloff   = 0.2f;
    float       bloom        = 0.05f;
    float       saturation   = 1.0f;
    float       contrast     = 1.0f;
    float       liveLight    = 0.0f;  // 1: bounced light worked out live, no lightmaps

    bool operator==(const SWorldEnv&) const = default;
};

// A real-time light. Spot lights with shadow = true get a shadow map.
struct SWorldLight {
    std::string name;
    bool        spot = false;
    Vec3        position{};
    Vec3        direction{0.f, -1.f, 0.f};
    Vec3        color{1.f, 1.f, 1.f};
    float       intensity = 1.f;
    float       range     = 8.f;
    float       innerDeg  = 25.f;
    float       outerDeg  = 40.f;
    bool        shadow    = false;
    bool        on        = true;
    float       level     = 1.f; // eases to on or off
    int         shadowSlot = -1;   // which spot shadow map it holds this frame

    bool sameSetup(const SWorldLight& o) const {
        return name == o.name && spot == o.spot && shadow == o.shadow;
    }
};

// A reflection capture for one room. Reflections inside the box use its image.
struct SWorldProbe {
    Vec3 position{};
    Vec3 lo{}, hi{};
    bool operator==(const SWorldProbe&) const = default;
};

// Numbers for the F3 HUD and the test rig.
struct SPipelineStats {
    float gpuMs      = 0.f;
    int   drawCalls  = 0;
    int   triangles  = 0;
    int   probesDone = 0;
    int   quality    = 2;
    float cpuMs      = 0.f;  // CPU time of the lit pipeline, averaged
    float worstMs    = 0.f;  // the slowest frame since the last read
    float giMs       = 0.f;  // live light, CPU side
    float shadowMs   = 0.f, bakeMs = 0.f, depthMs = 0.f, litMs = 0.f, postMs = 0.f;
};

// A portal as the renderer sees it. With hasView, the world seen through it is drawn on it.
struct SPortalDraw {
    Vec3  pos{}, right{}, up{}, normal{};
    float halfW = 0.f, halfH = 0.f, open = 1.f;
    Vec3  color{1.f, 1.f, 1.f};
    bool  hasView = false;
    Mat4  view{};
    Vec3  viewEye{}, exitPos{}, exitNormal{};
    int   exitIndex = -1;
};

class CRenderPipeline {
  public:
    static constexpr int kMaxLights = 32;
    static constexpr int kMaxProbes = 48;
    static constexpr int kMaxSpotShadows = 4;
    static constexpr int kCascades = 3;

    CRenderPipeline();
    ~CRenderPipeline();

    // Makes the programs. A false return selects the old renderer.
    bool ensureReady();
    bool hasWorld() const { return m_haveWorld; }

    // Where to keep the finished reflections. They count as stale when they are older than the stamp file.
    void setProbeCache(const std::string& path, const std::string& stamp) {
        m_probeCache = path;
        m_probeCacheStamp = stamp;
        m_probeCacheTried = false;
    }
    void setWorld(const SWorldEnv& env, const std::vector<SWorldLight>& lights,
                  const std::vector<SWorldProbe>& probes);
    void clearWorld();
    void setLightOn(const std::string& name, bool on);
    bool lightOn(const std::string& name) const;
    template <class F>
    void forEachLight(F&& visit) const {
        for (const auto& L : m_lights)
            visit(L.name, L.on);
    }

    struct SFrame {
        Vec3        cameraPos{};
        Mat4        view{}, projection{};
        float       nearZ = 0.05f, farZ = 400.f;
        int         width = 0, height = 0;
        float       dt = 0.f;
        unsigned    sceneFBO = 0;   // receives the final image
        unsigned    depthTex = 0;   // shared with the scene FBO
        std::vector<CMapModel*> models;
        bool        settled = true; // every model finished loading
    };

    // Draws the world into frame.sceneFBO. Windows draw after this on top.
    void renderWorld(const SFrame& frame);

    // What the next frame draws. extra paints moving figures into each view through a portal.
    using PortalExtra = std::function<void(const Mat4& vp, const Vec3& clipPoint, const Vec3& clipNormal)>;
    void setPortals(std::vector<SPortalDraw> portals, PortalExtra extra) {
        m_portals = std::move(portals);
        m_portalExtra = std::move(extra);
    }
    static constexpr int kMaxPortalViews = 2;

    // One view through a gate into `fbo`, with geometry behind clip removed.
    void renderExtraView(const SFrame& frame, const Vec3& pos, const Mat4& view,
                         const Mat4& proj, const std::array<float, 4>& clip,
                         unsigned fbo, int w, int h, bool useProbes = false);

    const SPipelineStats& stats() const { return m_stats; }
    bool baking() const { return m_haveWorld && m_bake != EBake::Done; }
    void resetWorst() { m_stats.worstMs = 0.f; }
    std::string rendererName() const;
    void shutdown();

  private:
    struct SFrameUBO;
    void loadSky();
    void pollSky();
    void ensureTargets(int w, int h, unsigned depthTex);
    void ensureEnv();
    void bakeStep(const SFrame& frame);
    void fillUBO(SFrameUBO& u, const Vec3& pos, const Mat4& view, const Mat4& proj,
                 int w, int h, const std::array<float, 4>& clip, bool probes, float nearZ, float farZ);
    void updateCascades(const SFrame& frame);
    void renderShadows(const SFrame& frame);
    void drawCasters(const SFrame& frame, const Mat4& vp);
    void renderSSAO(const SFrame& frame);
    void drawOpaque(const std::vector<CMapModel*>& models, const std::array<std::array<float, 4>, 6>& frustum);
    void drawSky(const Mat4& invVP, const Vec3& pos);
    void renderBloom(int w, int h);
    void renderPortalViews(const SFrame& frame);
    void drawPortals(const Mat4& vp, int w, int h, int skip, int rendering);
    void bindGlobalTextures();
    void beginGpuTimer();
    void endGpuTimer();

    bool m_ready = false, m_failed = false, m_haveWorld = false;
    CLiveGI  m_gi;
    unsigned m_giOffUBO = 0; // stands in for the GI block while live light is off
    bool     liveLightWanted() const;
    SWorldEnv                m_env;
    std::vector<SWorldLight> m_lights;
    std::vector<SWorldProbe> m_probes;

    // Programs.
    unsigned m_pbr = 0, m_depth = 0, m_depthMask = 0, m_sky = 0, m_ssao = 0, m_blur = 0;
    unsigned m_down = 0, m_up = 0, m_tonemap = 0, m_fxaa = 0, m_prefilter = 0, m_bakeSky = 0;
    SPBRLocs m_pbrLocs{};
    int m_depthVP = -1, m_depthModel = -1, m_maskVP = -1, m_maskModel = -1, m_maskBase = -1, m_maskCut = -1;
    int m_skyInvVP = -1, m_skyCam = -1, m_skyTex = -1, m_skyGain = -1, m_skyYawU = -1, m_skyClampU = -1;
    int m_ssaoDepth = -1, m_ssaoProj = -1, m_ssaoInvProj = -1, m_ssaoPx = -1;
    int m_blurTex = -1, m_blurDepth = -1, m_blurDir = -1;
    int m_downTex = -1, m_downPx = -1, m_downFirst = -1, m_upTex = -1, m_upPx = -1;
    int m_tmHdr = -1, m_tmBloom = -1, m_tmExposure = -1, m_tmBloomGain = -1, m_tmSat = -1, m_tmCon = -1;
    int m_fxaaTex = -1, m_fxaaPx = -1;
    int m_preEnv = -1, m_preRough = -1, m_preFace = -1, m_preSize = -1;
    int m_bakeTex = -1, m_bakeFace = -1, m_bakeGain = -1, m_bakeYaw = -1;

    unsigned m_ubo = 0, m_vao = 0, m_vbo = 0;

    // Portals.
    std::vector<SPortalDraw>         m_portals;
    PortalExtra                      m_portalExtra;
    unsigned m_portalProgram = 0, m_portalFBO[kMaxPortalViews] = {}, m_portalTex[kMaxPortalViews] = {}, m_portalDepth[kMaxPortalViews] = {};
    int      m_portalW = 0, m_portalH = 0;
    int      m_uPortalVP = -1, m_uPortalCenter = -1, m_uPortalRight = -1, m_uPortalUp = -1, m_uPortalColor = -1, m_uPortalTime = -1;
    int      m_uPortalOpen = -1, m_uPortalHasView = -1, m_uPortalScreen = -1, m_uPortalView = -1;

    // Targets.
    int      m_w = 0, m_h = 0;
    unsigned m_hdrFBO = 0, m_hdrTex = 0;
    unsigned m_ldrFBO = 0, m_ldrTex = 0;
    unsigned m_backFBO = 0, m_backTex = 0;
    unsigned m_aoFBO[2] = {}, m_aoTex[2] = {};
    static constexpr int kBloomLevels = 6;
    unsigned m_bloomFBO[kBloomLevels] = {}, m_bloomTex[kBloomLevels] = {};
    int      m_bloomW[kBloomLevels] = {}, m_bloomH[kBloomLevels] = {};
    unsigned m_depthAttached = 0;

    // Shadows.
    unsigned m_cascadeTex = 0, m_spotTex = 0, m_shadowFBO = 0;
    std::array<Mat4, kCascades> m_cascadeVP{}, m_cascadeNext{};
    bool m_cascadesFresh = true;
    std::array<float, kCascades> m_cascadeFar{};
    std::array<Mat4, kMaxSpotShadows> m_spotVP{};
    std::vector<int> m_lightOrder; // active lights, nearest to the player first
    void             orderLights(const Vec3& from);
    int m_spotCursor = 0, m_cascadeCursor = 0;
    bool m_spotDirty = true;

    // Sky and reflections.
    static constexpr int kEnvSize = 128, kEnvMips = 6;
    unsigned m_skyTexId = 0, m_envArray = 0, m_captureCube = 0, m_captureDepth = 0, m_bakeFBO = 0;
    std::string m_skyLoaded;
    int m_envLayers = 0;
    // The finished reflections live on disk beside the world, so they are only ever worked out once.
    std::string m_probeCache, m_probeCacheStamp;
    bool        m_probeCacheTried = false;
    bool        loadProbeCache();
    void        saveProbeCache();
    enum class EBake { Sky, SkyFilter, ProbeCapture, ProbeFilter, Done };
    EBake m_bake = EBake::Sky;
    int   m_bakeProbe = 0, m_bakeFaceN = 0, m_bakeMip = 0, m_bakePass = 0;
    float m_capturePass = 0.f;

    struct SSkyPixels {
        int w = 0, h = 0;
        std::vector<float> rgb;
    };
    std::unique_ptr<SSkyPixels> m_skyPixels;
    std::atomic<bool> m_skyReady{false};
    std::jthread m_skyWorker;

    float m_time = 0.f, m_skyAngle = 0.f;
    bool  m_skyClamp = false;
    SPipelineStats m_stats{};
    int m_frameCounter = 0;
    float m_slowFrames = 0.f;

    // GPU timer: EXT_disjoint_timer_query.
    unsigned m_query[4] = {};
    int m_queryIdx = 0, m_queryPending = 0;
    bool m_haveTimer = false;
};

} // namespace H3D
