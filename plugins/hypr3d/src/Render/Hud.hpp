#pragma once

#include <string>
#include <vector>

namespace H3D {

// What the player can do right now, shown as plain words. main.cpp fills it each frame.
struct SHudState {
    std::string key, action;   // the main prompt, such as "Click" and "Open Files"
    std::string key2, action2; // an optional second prompt
    std::string key3, action3; // an optional third prompt
    std::string banner;        // a line at the top of the view
    bool        aimActive = false; // the crosshair is on something that responds
    bool        crosshair = true;
    bool        help      = false;
    bool        gun = false, gunA = false, gunB = false; // the portal gun's sight, and which portals are placed
    std::string hint;          // a short tip that fades
    std::string chip;          // the microphone's state, on screen for the whole game
    int         chipKind = 0;  // 0 plain, 1 needs attention (muted), 2 live on the radio

    bool sameText(const SHudState& o) const {
        return key == o.key && action == o.action && key2 == o.key2 && action2 == o.action2 && key3 == o.key3 &&
            action3 == o.action3 && banner == o.banner && chip == o.chip && chipKind == o.chipKind &&
            help == o.help && hint == o.hint;
    }
};

// What a card or watch face shows. Sizes are in texture pixels.
struct STileLook {
    std::string title, sub, icon, iconFile, extra;
    int         kind = 0;
    float       value = -1.f;
    bool        lit = false, open = false, hover = false;
    int         w = 0, h = 0;
};

// Opal-styled overlay for the 3D view. Text draws with Pango on the render thread only when it changes.
class CHud {
  public:
    void setState(const SHudState& state);
    void invalidate() { m_dirty = true; }
    void draw(int width, int height, float alpha);
    void destroy();
    // A panel tile. Bright only when lit, which means it needs the player. Open means it is the current one.
    static unsigned makeTile(const STileLook& look);
    // The watch. look.extra holds: page kind, page, page count, place, date, unread, volume percent, weather.
    static unsigned makeWatchFace(const STileLook& look);
    // Material colour roles from Opal's theme, as #rrggbb by role name.
    static void setThemeRole(const std::string& role, const std::string& hex);
    // Linear colour for the player's own two portals, from the theme, and for another player's.
    static void portalColor(int which, float out[3]);
    static void playerPortalColor(int player, int which, float out[3]);

  private:
    struct STex {
        unsigned id = 0;
        int      w = 0, h = 0;
    };
    bool ensureProgram();
    void rebuild();
    void drawTex(const STex& tex, float x, float y, float alpha, int width, int height);
    void freeTex(STex& tex);

    SHudState m_state{};
    bool      m_dirty = true;
    float     m_aimLevel = 0.f;

    unsigned m_program = 0, m_vao = 0;
    int      m_uRect = -1, m_uAlpha = -1, m_uTex = -1;

    STex m_prompt, m_banner, m_help, m_hint, m_chip, m_dot, m_ring, m_gunArc[2];
    float m_promptLevel = 0.f;
};

} // namespace H3D
