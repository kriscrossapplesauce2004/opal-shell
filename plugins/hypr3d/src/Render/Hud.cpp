#include "Render/Hud.hpp"

#include <GLES3/gl32.h>
#include <cairo/cairo.h>
#include <pango/pangocairo.h>

#include <algorithm>
#include <cmath>
#include <vector>

namespace H3D {

namespace {

constexpr const char* VS = R"GLSL(#version 300 es
uniform vec4 uRect; // NDC x, y, width, height
out vec2 vUV;
void main() {
    vec2 c = vec2(float(gl_VertexID & 1), float((gl_VertexID >> 1) & 1));
    vUV = vec2(c.x, 1.0 - c.y);
    gl_Position = vec4(uRect.xy + c * uRect.zw, 0.0, 1.0);
}
)GLSL";

constexpr const char* FS = R"GLSL(#version 300 es
precision mediump float;
in vec2 vUV;
uniform sampler2D uTex;
uniform float uAlpha;
out vec4 outColor;
void main() { outColor = texture(uTex, vUV) * uAlpha; }
)GLSL";

constexpr const char* FONT = "Google Sans Flex";

struct SRgba {
    double r, g, b, a;
};
// Opal's Material roles. These are the Iris dark defaults until the world's script passes the theme in.
SRgba SURFACE{0.09, 0.10, 0.12, 0.86};
SRgba SURFACE_HIGH{0.16, 0.17, 0.21, 0.94};
SRgba SURFACE_HIGHEST{0.22, 0.23, 0.28, 0.96};
SRgba ON_SURFACE{0.95, 0.95, 0.97, 1.0};
SRgba MUTED{0.70, 0.72, 0.76, 1.0};
SRgba KEY_FILL{0.27, 0.29, 0.40, 1.0};
SRgba KEY_TEXT{0.88, 0.89, 1.0, 1.0};
SRgba PRIMARY{0.81, 0.74, 1.0, 1.0};
SRgba TERTIARY{0.50, 0.88, 0.78, 1.0};
SRgba ON_TERTIARY{0.04, 0.23, 0.18, 1.0};
SRgba ERROR_ROLE{1.0, 0.71, 0.67, 1.0};
SRgba ON_ERROR{0.41, 0.0, 0.02, 1.0};
SRgba ON_PRIMARY{0.19, 0.13, 0.37, 1.0};
SRgba OUTLINE{0.30, 0.31, 0.36, 1.0};
constexpr const char* ICON_FONT = "Material Symbols Rounded";

void setColor(cairo_t* c, const SRgba& v) {
    cairo_set_source_rgba(c, v.r, v.g, v.b, v.a);
}

void roundRect(cairo_t* c, double x, double y, double w, double h, double r) {
    r = std::min({r, w * 0.5, h * 0.5});
    cairo_new_sub_path(c);
    cairo_arc(c, x + w - r, y + r, r, -M_PI / 2, 0);
    cairo_arc(c, x + w - r, y + h - r, r, 0, M_PI / 2);
    cairo_arc(c, x + r, y + h - r, r, M_PI / 2, M_PI);
    cairo_arc(c, x + r, y + r, r, M_PI, 1.5 * M_PI);
    cairo_close_path(c);
}

PangoLayout* textLayout(cairo_t* c, const std::string& text, int size, int weight) {
    PangoLayout* L = pango_cairo_create_layout(c);
    PangoFontDescription* D = pango_font_description_new();
    pango_font_description_set_family(D, FONT);
    pango_font_description_set_absolute_size(D, size * PANGO_SCALE);
    pango_font_description_set_weight(D, static_cast<PangoWeight>(weight));
    pango_layout_set_font_description(L, D);
    pango_font_description_free(D);
    pango_layout_set_text(L, text.c_str(), -1);
    return L;
}

// Measures with a scratch surface, so a texture is made at its exact size.
void measure(const std::string& text, int size, int weight, int& w, int& h) {
    cairo_surface_t* S = cairo_image_surface_create(CAIRO_FORMAT_ARGB32, 1, 1);
    cairo_t*         C = cairo_create(S);
    PangoLayout*     L = textLayout(C, text, size, weight);
    pango_layout_get_pixel_size(L, &w, &h);
    g_object_unref(L);
    cairo_destroy(C);
    cairo_surface_destroy(S);
}

void drawText(cairo_t* c, const std::string& text, int size, int weight, double x, double y, const SRgba& color) {
    PangoLayout* L = textLayout(c, text, size, weight);
    setColor(c, color);
    cairo_move_to(c, x, y);
    pango_cairo_show_layout(c, L);
    g_object_unref(L);
}

void drawTextClipped(cairo_t* c, const std::string& text, int size, int weight, double x, double y, double maxW, const SRgba& color) {
    PangoLayout* L = textLayout(c, text, size, weight);
    if (maxW > 8.0) {
        pango_layout_set_width(L, static_cast<int>(maxW * PANGO_SCALE));
        pango_layout_set_ellipsize(L, PANGO_ELLIPSIZE_END);
        pango_layout_set_single_paragraph_mode(L, TRUE);
    }
    setColor(c, color);
    cairo_move_to(c, x, y);
    pango_cairo_show_layout(c, L);
    g_object_unref(L);
}

std::vector<std::string> splitPipe(const std::string& s, char delim = '|') {
    std::vector<std::string> out;
    size_t start = 0;
    while (start <= s.size()) {
        const size_t pos = s.find(delim, start);
        if (pos == std::string::npos) {
            out.push_back(s.substr(start));
            break;
        }
        out.push_back(s.substr(start, pos - start));
        start = pos + 1;
    }
    return out;
}

} // namespace

// Defined after upload().
void CHud::freeTex(STex& tex) {
    if (tex.id)
        glDeleteTextures(1, &tex.id);
    tex = {};
}

namespace {

// Cairo gives premultiplied BGRA, and the blend in draw() expects premultiplied RGBA.
unsigned upload(cairo_surface_t* s, int w, int h) {
    cairo_surface_flush(s);
    const unsigned char* src = cairo_image_surface_get_data(s);
    const int stride = cairo_image_surface_get_stride(s);
    std::vector<unsigned char> px(static_cast<size_t>(w) * h * 4);
    for (int y = 0; y < h; ++y) {
        const unsigned char* row = src + static_cast<size_t>(y) * stride;
        unsigned char* dst = px.data() + static_cast<size_t>(y) * w * 4;
        for (int x = 0; x < w; ++x) {
            dst[x * 4 + 0] = row[x * 4 + 2];
            dst[x * 4 + 1] = row[x * 4 + 1];
            dst[x * 4 + 2] = row[x * 4 + 0];
            dst[x * 4 + 3] = row[x * 4 + 3];
        }
    }
    unsigned tex = 0;
    glGenTextures(1, &tex);
    glBindTexture(GL_TEXTURE_2D, tex);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    glTexImage2D(GL_TEXTURE_2D, 0, GL_RGBA8, w, h, 0, GL_RGBA, GL_UNSIGNED_BYTE, px.data());
    glBindTexture(GL_TEXTURE_2D, 0);
    return tex;
}

} // namespace

namespace {

void setColorA(cairo_t* c, const SRgba& v, double alpha) {
    cairo_set_source_rgba(c, v.r, v.g, v.b, v.a * alpha);
}

// A Material Symbol by name, drawn centred at x, y.
void drawIcon(cairo_t* c, const std::string& name, int size, double x, double y, const SRgba& color, bool fill = true) {
    PangoLayout* L = pango_cairo_create_layout(c);
    PangoFontDescription* D = pango_font_description_new();
    pango_font_description_set_family(D, ICON_FONT);
    pango_font_description_set_absolute_size(D, size * PANGO_SCALE);
    pango_font_description_set_variations(D, fill ? "FILL=1,wght=500" : "FILL=0,wght=500");
    pango_layout_set_font_description(L, D);
    pango_font_description_free(D);
    pango_layout_set_text(L, name.c_str(), -1);
    int w = 0, h = 0;
    pango_layout_get_pixel_size(L, &w, &h);
    setColor(c, color);
    cairo_move_to(c, x - w * 0.5, y - h * 0.5);
    pango_cairo_show_layout(c, L);
    g_object_unref(L);
}

// An app's own picture, scaled to a square centred at x, y. False when the file cannot be read.
bool drawImage(cairo_t* c, const std::string& file, double size, double x, double y) {
    if (file.empty())
        return false;
    cairo_surface_t* I = cairo_image_surface_create_from_png(file.c_str());
    if (cairo_surface_status(I) != CAIRO_STATUS_SUCCESS) {
        cairo_surface_destroy(I);
        return false;
    }
    const double W = cairo_image_surface_get_width(I), H = cairo_image_surface_get_height(I);
    const double SCALE = size / std::max(W, H);
    cairo_save(c);
    cairo_translate(c, x - W * SCALE * 0.5, y - H * SCALE * 0.5);
    cairo_scale(c, SCALE, SCALE);
    cairo_set_source_surface(c, I, 0, 0);
    cairo_pattern_set_filter(cairo_get_source(c), CAIRO_FILTER_BEST);
    cairo_paint(c);
    cairo_restore(c);
    cairo_surface_destroy(I);
    return true;
}

} // namespace

void CHud::portalColor(int which, float out[3]) {
    const SRgba& C = which == 0 ? PRIMARY : TERTIARY;
    out[0] = static_cast<float>(std::pow(C.r, 2.2));
    out[1] = static_cast<float>(std::pow(C.g, 2.2));
    out[2] = static_cast<float>(std::pow(C.b, 2.2));
}

void CHud::playerPortalColor(int player, int which, float out[3]) {
    static constexpr float PAIRS[6][2][3] = {{{0.95f, 0.42f, 0.42f}, {0.95f, 0.72f, 0.28f}}, {{0.30f, 0.62f, 0.95f}, {0.28f, 0.90f, 0.95f}},
                                             {{0.45f, 0.90f, 0.40f}, {0.85f, 0.95f, 0.30f}}, {{0.95f, 0.40f, 0.80f}, {0.72f, 0.45f, 0.98f}},
                                             {{0.98f, 0.60f, 0.35f}, {0.98f, 0.40f, 0.55f}}, {{0.35f, 0.92f, 0.70f}, {0.40f, 0.70f, 0.95f}}};
    const auto& C = PAIRS[static_cast<size_t>(player) % 6][which ? 1 : 0];
    out[0] = C[0];
    out[1] = C[1];
    out[2] = C[2];
}

void CHud::setThemeRole(const std::string& role, const std::string& hex) {
    if (hex.size() != 7 || hex[0] != '#')
        return;
    const auto PART = [&](size_t at) { return std::strtol(hex.substr(at, 2).c_str(), nullptr, 16) / 255.0; };
    const SRgba COLOR{PART(1), PART(3), PART(5), 1.0};
    const auto WITH = [&](double a) { return SRgba{COLOR.r, COLOR.g, COLOR.b, a}; };
    if (role == "surface_container")
        SURFACE = WITH(0.90);
    else if (role == "surface_container_high")
        SURFACE_HIGH = WITH(0.95);
    else if (role == "surface_container_highest")
        SURFACE_HIGHEST = WITH(0.97);
    else if (role == "on_surface")
        ON_SURFACE = COLOR;
    else if (role == "on_surface_variant")
        MUTED = COLOR;
    else if (role == "secondary_container")
        KEY_FILL = COLOR;
    else if (role == "on_secondary_container")
        KEY_TEXT = COLOR;
    else if (role == "primary")
        PRIMARY = COLOR;
    else if (role == "tertiary")
        TERTIARY = COLOR;
    else if (role == "on_tertiary")
        ON_TERTIARY = COLOR;
    else if (role == "error")
        ERROR_ROLE = COLOR;
    else if (role == "on_error")
        ON_ERROR = COLOR;
    else if (role == "on_primary")
        ON_PRIMARY = COLOR;
    else if (role == "outline_variant")
        OUTLINE = COLOR;
}

unsigned CHud::makeTile(const STileLook& T) {
    const int w = std::max(T.w, 8), h = std::max(T.h, 8);
    // Texture pixels for one screen pixel at the panels' distance, so type stays the same size on every tile.
    constexpr double S = 1.92;
    cairo_surface_t* X = cairo_image_surface_create(CAIRO_FORMAT_ARGB32, w, h);
    cairo_t*         C = cairo_create(X);
    const double     R = 18.0 * S;
    roundRect(C, 0, 0, w, h, R);
    setColor(C, T.lit ? PRIMARY : T.open ? KEY_FILL : SURFACE);
    cairo_fill(C);

    const SRgba TEXT = T.lit ? ON_PRIMARY : T.open ? KEY_TEXT : ON_SURFACE;
    const SRgba SUB = T.lit ? ON_PRIMARY : T.open ? KEY_TEXT : MUTED;
    const double PAD = 14.0 * S;

    // A name tag or what someone said: centred text, sized to the card's height, nothing else.
    if (T.kind == 4 || T.kind == 5) {
        PangoLayout* L = pango_cairo_create_layout(C);
        PangoFontDescription* D = pango_font_description_new();
        pango_font_description_set_family(D, FONT);
        pango_font_description_set_weight(D, T.kind == 4 ? PANGO_WEIGHT_SEMIBOLD : PANGO_WEIGHT_NORMAL);
        pango_font_description_set_absolute_size(D, 17 * S * PANGO_SCALE);
        pango_layout_set_font_description(L, D);
        pango_font_description_free(D);
        pango_layout_set_width(L, static_cast<int>((w - PAD * 2) * PANGO_SCALE));
        pango_layout_set_alignment(L, PANGO_ALIGN_CENTER);
        pango_layout_set_wrap(L, PANGO_WRAP_WORD_CHAR);
        pango_layout_set_ellipsize(L, PANGO_ELLIPSIZE_END);
        pango_layout_set_height(L, static_cast<int>((h - PAD) * PANGO_SCALE));
        pango_layout_set_text(L, T.title.c_str(), -1);
        int lw = 0, lh = 0;
        pango_layout_get_pixel_size(L, &lw, &lh);
        setColor(C, TEXT);
        cairo_move_to(C, PAD, (h - lh) * 0.5);
        pango_cairo_show_layout(C, L);
        g_object_unref(L);
        cairo_surface_flush(X);
        cairo_destroy(C);
        const unsigned TEX = upload(X, w, h);
        cairo_surface_destroy(X);
        return TEX;
    }

    if (T.kind == 1 && T.value >= 0.f) {
        // A slider fills the tile, like Opal's quick settings.
        cairo_save(C);
        roundRect(C, 0, 0, w, h, R);
        cairo_clip(C);
        setColor(C, KEY_FILL);
        cairo_rectangle(C, 0, 0, w * std::clamp(static_cast<double>(T.value), 0.0, 1.0), h);
        cairo_fill(C);
        cairo_restore(C);
    }

    if (T.hover) {
        roundRect(C, 0, 0, w, h, R);
        setColorA(C, TEXT, 0.12);
        cairo_fill(C);
        roundRect(C, 1.5 * S * 0.5, 1.5 * S * 0.5, w - 1.5 * S, h - 1.5 * S, R - 1.0);
        cairo_set_line_width(C, 1.5 * S);
        setColorA(C, TEXT, 0.55);
        cairo_stroke(C);
    }

    if (T.kind == 2) {
        // The picture sits above, the name below. GLScene draws the picture.
        const double LABEL = h * 0.24;
        const double Y = h - LABEL - h * 0.02;
        int tw = 0, th = 0;
        measure(T.title, static_cast<int>(17 * S), 600, tw, th);
        drawTextClipped(C, T.title, static_cast<int>(17 * S), 600, PAD, Y + (LABEL - th) * 0.5, tw + 2, TEXT);
        if (!T.sub.empty())
            drawTextClipped(C, T.sub, static_cast<int>(15 * S), 450, PAD + tw + 10 * S, Y + (LABEL - th) * 0.5 + 1.5 * S, w - PAD * 2 - tw - 10 * S, SUB);
    } else {
        double x = PAD;
        const double ICON = std::min(h * 0.62, 34.0 * S);
        bool drew = false;
        if (!T.iconFile.empty())
            drew = drawImage(C, T.iconFile, ICON, x + ICON * 0.5, h * 0.5);
        if (!drew && !T.icon.empty()) {
            drawIcon(C, T.icon, static_cast<int>(ICON * 0.82), x + ICON * 0.5, h * 0.5, TEXT);
            drew = true;
        }
        if (!drew && !T.iconFile.empty()) {
            // No picture yet: the app's first letter in a tonal circle.
            cairo_arc(C, x + ICON * 0.5, h * 0.5, ICON * 0.5, 0, 2 * M_PI);
            setColor(C, KEY_FILL);
            cairo_fill(C);
            int lw = 0, lh = 0;
            const std::string FIRST = T.title.substr(0, 1);
            measure(FIRST, static_cast<int>(ICON * 0.5), 650, lw, lh);
            drawText(C, FIRST, static_cast<int>(ICON * 0.5), 650, x + ICON * 0.5 - lw * 0.5, h * 0.5 - lh * 0.5, KEY_TEXT);
            drew = true;
        }
        if (drew)
            x += ICON + 10.0 * S;
        const int LINE = static_cast<int>(14 * S);
        const double AVAIL = w - x - PAD * 0.6;
        int TITLE = static_cast<int>((h > 70 * S ? 20 : 15) * S);
        int tw = 0, th = 0, lw = 0, lh = 0;
        measure(T.title, TITLE, 600, tw, th);
        // A title that would be cut off steps down in size, to 70% of normal at the least, before it is clipped.
        const int TITLE_MIN = std::max(1, static_cast<int>(TITLE * 0.7));
        while (tw > AVAIL && TITLE > TITLE_MIN) {
            --TITLE;
            measure(T.title, TITLE, 600, tw, th);
        }
        const bool SHOW_SUB = !T.sub.empty() && h > 58 * S;
        if (SHOW_SUB)
            measure(T.sub, LINE, 450, lw, lh);
        const double Y = (h - th - (SHOW_SUB ? lh : 0)) * 0.5;
        drawTextClipped(C, T.title, TITLE, 600, x, Y, AVAIL, TEXT);
        if (SHOW_SUB)
            drawTextClipped(C, T.sub, LINE, 450, x, Y + th, w - x - PAD * 0.6, SUB);
    }
    const unsigned TEX = upload(X, w, h);
    cairo_destroy(C);
    cairo_surface_destroy(X);
    return TEX;
}

unsigned CHud::makeWatchFace(const STileLook& T) {
    const auto F = splitPipe(T.extra, '|');
    const auto FIELD = [&](size_t i) { return i < F.size() ? F[i] : std::string{}; };
    const std::string KIND = FIELD(0), PLACE = FIELD(3), DATE = FIELD(4), UNREAD = FIELD(5), VOLUME = FIELD(6), WEATHER = FIELD(7);
    const int PAGE = std::atoi(FIELD(1).c_str()), PAGES = std::atoi(FIELD(2).c_str());
    const int w = std::max(T.w, 8), h = std::max(T.h, 8);
    const double U = w / 640.0; // the face is designed at 640 wide
    const auto PX = [&](double v) { return static_cast<int>(v * U); };

    cairo_surface_t* X = cairo_image_surface_create(CAIRO_FORMAT_ARGB32, w, h);
    cairo_t*         C = cairo_create(X);
    // A black glass face, as a real watch has, with Opal's colours on it.
    roundRect(C, 0, 0, w, h, 118 * U);
    cairo_set_source_rgb(C, 0.012, 0.013, 0.018);
    cairo_fill(C);

    const double PAD = 56 * U;
    const double RIGHT = w - PAD - 26 * U; // the page dots live in the last column
    if (KIND == "clock") {
        int tw = 0, th = 0, lw = 0, lh = 0;
        measure(PLACE, PX(36), 550, lw, lh);
        drawTextClipped(C, PLACE, PX(36), 550, PAD, 52 * U, RIGHT - PAD, MUTED);
        measure(T.title, PX(196), 620, tw, th);
        drawText(C, T.title, PX(196), 620, PAD - 8 * U, 92 * U, ON_SURFACE);
        drawText(C, DATE, PX(44), 500, PAD, 92 * U + th - 14 * U, MUTED);
        // Three complications on one baseline. Bright only for what needs the player.
        const double TOP = h - 56 * U - 158 * U, CW = (RIGHT - PAD - 2 * 14 * U) / 3.0, CH = 158 * U;
        const bool NEW = !UNREAD.empty() && UNREAD != "0";
        const struct {
            const char* icon;
            std::string text;
            bool        lit;
        } COMPS[3] = {{NEW ? "notifications_unread" : "notifications", NEW ? UNREAD : "0", NEW},
                      {VOLUME == "0" ? "volume_off" : "volume_up", VOLUME.empty() ? "–" : VOLUME + "%", false},
                      {"partly_cloudy_day", WEATHER.empty() ? "–" : WEATHER, false}};
        for (int i = 0; i < 3; ++i) {
            const double CX = PAD + i * (CW + 14 * U);
            roundRect(C, CX, TOP, CW, CH, 46 * U);
            setColor(C, COMPS[i].lit ? PRIMARY : SURFACE_HIGH);
            cairo_fill(C);
            const SRgba FG = COMPS[i].lit ? ON_PRIMARY : ON_SURFACE;
            drawIcon(C, COMPS[i].icon, PX(58), CX + CW * 0.5, TOP + 56 * U, FG);
            int vw = 0, vh = 0;
            measure(COMPS[i].text, PX(36), 600, vw, vh);
            drawText(C, COMPS[i].text, PX(36), 600, CX + (CW - vw) * 0.5, TOP + 92 * U, FG);
        }
    } else if (KIND == "ping") {
        // A message is what the whole face is for. It wraps, and it is the one bright thing here because it needs the player.
        cairo_arc(C, PAD + 44 * U, 96 * U, 44 * U, 0, 2 * M_PI);
        setColor(C, PRIMARY);
        cairo_fill(C);
        drawIcon(C, T.icon, PX(52), PAD + 44 * U, 96 * U, ON_PRIMARY);
        drawText(C, T.title, PX(42), 600, PAD + 106 * U, 68 * U, ON_SURFACE);
        PangoLayout* L = textLayout(C, T.sub, PX(50), 500);
        pango_layout_set_width(L, static_cast<int>((RIGHT - PAD + 16 * U) * PANGO_SCALE));
        pango_layout_set_height(L, static_cast<int>(-6));
        pango_layout_set_wrap(L, PANGO_WRAP_WORD_CHAR);
        pango_layout_set_ellipsize(L, PANGO_ELLIPSIZE_END);
        setColor(C, ON_SURFACE);
        cairo_move_to(C, PAD, 166 * U);
        pango_cairo_show_layout(C, L);
        g_object_unref(L);
    } else {
        // Every other page: one big thing, one line, nothing else to read.
        const double MID = 250 * U;
        cairo_arc(C, PAD + 110 * U, MID, 110 * U, 0, 2 * M_PI);
        setColor(C, KIND == "alert" ? PRIMARY : SURFACE_HIGHEST);
        cairo_fill(C);
        const SRgba FG = KIND == "alert" ? ON_PRIMARY : ON_SURFACE;
        if (KIND == "window" && T.value > -900.f) {
            // An arrow that points at the window, wherever the player looks.
            cairo_save(C);
            cairo_translate(C, PAD + 110 * U, MID);
            cairo_rotate(C, T.value * M_PI / 180.0);
            cairo_move_to(C, 0, -68 * U);
            cairo_line_to(C, 50 * U, 44 * U);
            cairo_line_to(C, 0, 20 * U);
            cairo_line_to(C, -50 * U, 44 * U);
            cairo_close_path(C);
            setColor(C, FG);
            cairo_fill(C);
            cairo_restore(C);
        } else
            drawIcon(C, T.icon, PX(120), PAD + 110 * U, MID, FG);
        drawTextClipped(C, T.title, PX(64), 620, PAD, 400 * U, RIGHT - PAD + 20 * U, ON_SURFACE);
        drawTextClipped(C, T.sub, PX(40), 480, PAD, 484 * U, RIGHT - PAD + 20 * U, MUTED);
    }
    // Page dots along the crown's side.
    if (PAGES > 1) {
        const int    SHOWN = std::min(PAGES, 9);
        const double GAP = 26 * U, Y0 = h * 0.5 - (SHOWN - 1) * GAP * 0.5, DX = w - 40 * U;
        const int    FIRST = std::clamp(PAGE - SHOWN / 2, 0, PAGES - SHOWN);
        for (int i = 0; i < SHOWN; ++i) {
            const bool ON = FIRST + i == PAGE;
            cairo_arc(C, DX, Y0 + i * GAP, (ON ? 9 : 6) * U, 0, 2 * M_PI);
            setColorA(C, ON ? ON_SURFACE : MUTED, ON ? 1.0 : 0.45);
            cairo_fill(C);
        }
    }
    const unsigned TEX = upload(X, w, h);
    cairo_destroy(C);
    cairo_surface_destroy(X);
    return TEX;
}

void CHud::setState(const SHudState& state) {
    if (!state.sameText(m_state))
        m_dirty = true;
    m_state = state;
}

bool CHud::ensureProgram() {
    if (m_program)
        return true;
    const auto COMPILE = [](GLenum type, const char* src) {
        const GLuint S = glCreateShader(type);
        glShaderSource(S, 1, &src, nullptr);
        glCompileShader(S);
        return S;
    };
    const GLuint V = COMPILE(GL_VERTEX_SHADER, VS), F = COMPILE(GL_FRAGMENT_SHADER, FS);
    m_program = glCreateProgram();
    glAttachShader(m_program, V);
    glAttachShader(m_program, F);
    glLinkProgram(m_program);
    glDeleteShader(V);
    glDeleteShader(F);
    GLint ok = GL_FALSE;
    glGetProgramiv(m_program, GL_LINK_STATUS, &ok);
    if (ok != GL_TRUE) {
        glDeleteProgram(m_program);
        m_program = 0;
        return false;
    }
    m_uRect = glGetUniformLocation(m_program, "uRect");
    m_uAlpha = glGetUniformLocation(m_program, "uAlpha");
    m_uTex = glGetUniformLocation(m_program, "uTex");
    glGenVertexArrays(1, &m_vao);

    // The crosshair is a small dot that gains a ring on anything that responds.
    const auto DISC = [&](STex& t, int size, bool ring) {
        cairo_surface_t* S = cairo_image_surface_create(CAIRO_FORMAT_ARGB32, size, size);
        cairo_t*         C = cairo_create(S);
        const double     M = size * 0.5;
        if (ring) {
            cairo_set_source_rgba(C, 0, 0, 0, 0.45);
            cairo_set_line_width(C, 4.0);
            cairo_arc(C, M, M, M - 4.0, 0, 2 * M_PI);
            cairo_stroke(C);
            setColor(C, ON_SURFACE);
            cairo_set_line_width(C, 2.0);
            cairo_arc(C, M, M, M - 4.0, 0, 2 * M_PI);
            cairo_stroke(C);
        } else {
            cairo_set_source_rgba(C, 0, 0, 0, 0.5);
            cairo_arc(C, M, M, M - 1.0, 0, 2 * M_PI);
            cairo_fill(C);
            setColor(C, ON_SURFACE);
            cairo_arc(C, M, M, M - 2.0, 0, 2 * M_PI);
            cairo_fill(C);
        }
        t = {upload(S, size, size), size, size};
        cairo_destroy(C);
        cairo_surface_destroy(S);
    };
    DISC(m_dot, 9, false);
    DISC(m_ring, 34, true);
    // The gun's sight: one arc per portal, each in that portal's colour.
    for (int side = 0; side < 2; ++side) {
        constexpr int SIZE = 64;
        cairo_surface_t* X = cairo_image_surface_create(CAIRO_FORMAT_ARGB32, SIZE, SIZE);
        cairo_t*         G = cairo_create(X);
        setColor(G, side == 0 ? PRIMARY : TERTIARY);
        cairo_set_line_width(G, 3.5);
        cairo_set_line_cap(G, CAIRO_LINE_CAP_ROUND);
        cairo_arc(G, SIZE / 2.0, SIZE / 2.0, SIZE / 2.0 - 4.0, side == 0 ? M_PI * 0.72 : -M_PI * 0.28, side == 0 ? M_PI * 1.28 : M_PI * 0.28);
        cairo_stroke(G);
        cairo_surface_flush(X);
        m_gunArc[side] = {upload(X, SIZE, SIZE), SIZE, SIZE};
        cairo_destroy(G);
        cairo_surface_destroy(X);
    }
    return true;
}

void CHud::rebuild() {
    m_dirty = false;
    freeTex(m_prompt);
    freeTex(m_banner);
    freeTex(m_help);
    freeTex(m_hint);
    freeTex(m_chip);

    // A row of keycaps with their actions inside one rounded pill.
    const auto PILL = [](const std::vector<std::pair<std::string, std::string>>& items, const SRgba& fill = SURFACE, const SRgba& ink = ON_SURFACE) -> STex {
        constexpr int SIZE = 19, PAD = 14, GAP = 10, ROW_GAP = 22, H = 50, KEY_PAD = 11;
        int total = PAD * 2;
        struct SM {
            int kw = 0, aw = 0;
        };
        std::vector<SM> sizes;
        for (size_t i = 0; i < items.size(); ++i) {
            SM m;
            int h = 0;
            if (!items[i].first.empty())
                measure(items[i].first, SIZE - 2, 650, m.kw, h);
            measure(items[i].second, SIZE, 500, m.aw, h);
            total += (m.kw ? m.kw + KEY_PAD * 2 + GAP : 0) + m.aw + (i ? ROW_GAP : 0);
            sizes.push_back(m);
        }
        cairo_surface_t* S = cairo_image_surface_create(CAIRO_FORMAT_ARGB32, total, H);
        cairo_t*         C = cairo_create(S);
        roundRect(C, 0, 0, total, H, H * 0.5);
        setColor(C, fill);
        cairo_fill(C);
        double x = PAD;
        for (size_t i = 0; i < items.size(); ++i) {
            if (i)
                x += ROW_GAP;
            int tw = 0, th = 0;
            if (sizes[i].kw) {
                measure(items[i].first, SIZE - 2, 650, tw, th);
                const double KW = sizes[i].kw + KEY_PAD * 2.0;
                roundRect(C, x, 10, KW, H - 20, (H - 20) * 0.5);
                setColor(C, KEY_FILL);
                cairo_fill(C);
                drawText(C, items[i].first, SIZE - 2, 650, x + KEY_PAD, (H - th) * 0.5, KEY_TEXT);
                x += KW + GAP;
            }
            measure(items[i].second, SIZE, 500, tw, th);
            drawText(C, items[i].second, SIZE, 500, x, (H - th) * 0.5, ink);
            x += sizes[i].aw;
        }
        STex out{upload(S, total, H), total, H};
        cairo_destroy(C);
        cairo_surface_destroy(S);
        return out;
    };

    if (!m_state.action.empty()) {
        std::vector<std::pair<std::string, std::string>> items{{m_state.key, m_state.action}};
        if (!m_state.action2.empty())
            items.push_back({m_state.key2, m_state.action2});
        if (!m_state.action3.empty())
            items.push_back({m_state.key3, m_state.action3});
        m_prompt = PILL(items);
    }
    if (!m_state.banner.empty())
        m_banner = PILL({{"", m_state.banner}});
    if (!m_state.hint.empty())
        m_hint = PILL({{"", m_state.hint}});
    if (!m_state.chip.empty())
        m_chip = PILL({{"", m_state.chip}}, m_state.chipKind == 1 ? ERROR_ROLE : m_state.chipKind == 2 ? TERTIARY : SURFACE, m_state.chipKind == 1 ? ON_ERROR : m_state.chipKind == 2 ? ON_TERTIARY : ON_SURFACE);

    if (m_state.help) {
        const std::vector<std::pair<std::string, std::string>> ROWS = {
            {"W A S D", "Walk"},
            {"Mouse", "Look around"},
            {"Space", "Jump, or stand up"},
            {"Ctrl", "Run"},
            {"Click", "Use what you look at, or sit"},
            {"Hold click", "Pick up, or move a window"},
            {"F", "Go to the window you look at"},
            {"Right click", "Throw what you hold"},
            {"Wheel", "Bring what you hold closer or farther"},
            {"Super + Esc", "Stop using a window, or leave 3D"},
            {"Super + F", "Fullscreen, and back"},
            {"Super + C", "Centre the window you are using"},
            {"Tab", "Open your panels"},
            {"Hold Q", "Look at your watch. Wheel for more"},
            {"P", "Pin the panel you look at, or take it down"},
            {"G", "Portal gun, then gravity tool, then empty hands"},
            {"M", "Mute your mic, in a game"},
            {"Hold R", "Radio: everyone in the game hears you"},
            {"F1", "Show or hide this card"},
            {"Super + F12", "Leave the 3D view"},
        };
        constexpr int W = 620, ROW = 44, TOP = 86, PAD = 34;
        const int     H = TOP + static_cast<int>(ROWS.size()) * ROW + 22;
        cairo_surface_t* S = cairo_image_surface_create(CAIRO_FORMAT_ARGB32, W, H);
        cairo_t*         C = cairo_create(S);
        roundRect(C, 0, 0, W, H, 30);
        cairo_set_source_rgba(C, SURFACE.r, SURFACE.g, SURFACE.b, 0.95);
        cairo_fill(C);
        drawText(C, "Controls", 30, 600, PAD, 28, ON_SURFACE);
        int y = TOP;
        for (const auto& [KEY, TEXT] : ROWS) {
            int kw = 0, kh = 0, th = 0, tw = 0;
            measure(KEY, 17, 650, kw, kh);
            roundRect(C, PAD, y + 5, kw + 22, ROW - 12, (ROW - 12) * 0.5);
            setColor(C, KEY_FILL);
            cairo_fill(C);
            drawText(C, KEY, 17, 650, PAD + 11, y + 5 + (ROW - 12 - kh) * 0.5, KEY_TEXT);
            measure(TEXT, 18, 450, tw, th);
            drawText(C, TEXT, 18, 450, PAD + 170, y + (ROW - 2 - th) * 0.5, MUTED);
            y += ROW;
        }
        m_help = {upload(S, W, H), W, H};
        cairo_destroy(C);
        cairo_surface_destroy(S);
    }
}

void CHud::drawTex(const STex& tex, float x, float y, float alpha, int width, int height) {
    if (!tex.id || alpha <= 0.f)
        return;
    const float NX = x / width * 2.f - 1.f;
    const float NY = 1.f - (y + tex.h) / height * 2.f;
    glUniform4f(m_uRect, NX, NY, 2.f * tex.w / width, 2.f * tex.h / height);
    glUniform1f(m_uAlpha, alpha);
    glBindTexture(GL_TEXTURE_2D, tex.id);
    glDrawArrays(GL_TRIANGLE_STRIP, 0, 4);
}

void CHud::draw(int width, int height, float alpha) {
    if (!ensureProgram())
        return;
    if (m_dirty)
        rebuild();

    glUseProgram(m_program);
    glUniform1i(m_uTex, 0);
    glActiveTexture(GL_TEXTURE0);
    glBindVertexArray(m_vao);
    glDisable(GL_DEPTH_TEST);
    glDisable(GL_CULL_FACE);
    glEnable(GL_BLEND);
    glBlendFuncSeparate(GL_ONE, GL_ONE_MINUS_SRC_ALPHA, GL_ONE, GL_ONE_MINUS_SRC_ALPHA);

    const float CX = width * 0.5f, CY = height * 0.5f;
    m_aimLevel += ((m_state.aimActive ? 1.f : 0.f) - m_aimLevel) * 0.25f;
    if (m_state.crosshair) {
        drawTex(m_dot, CX - m_dot.w * 0.5f, CY - m_dot.h * 0.5f, alpha, width, height);
        drawTex(m_ring, CX - m_ring.w * 0.5f, CY - m_ring.h * 0.5f, alpha * m_aimLevel, width, height);
        if (m_state.gun) {
            drawTex(m_gunArc[0], CX - m_gunArc[0].w * 0.5f, CY - m_gunArc[0].h * 0.5f, alpha * (m_state.gunA ? 1.f : 0.38f), width, height);
            drawTex(m_gunArc[1], CX - m_gunArc[1].w * 0.5f, CY - m_gunArc[1].h * 0.5f, alpha * (m_state.gunB ? 1.f : 0.38f), width, height);
        }
    }
    // Above the bar, in line with the middle of the view.
    const float BOTTOM = height - 150.f;
    drawTex(m_prompt, CX - m_prompt.w * 0.5f, BOTTOM, alpha, width, height);
    drawTex(m_hint, CX - m_hint.w * 0.5f, BOTTOM - 62.f, alpha, width, height);
    drawTex(m_chip, 32.f, BOTTOM, alpha, width, height);
    drawTex(m_banner, CX - m_banner.w * 0.5f, 26.f, alpha, width, height);
    drawTex(m_help, CX - m_help.w * 0.5f, CY - m_help.h * 0.5f, alpha, width, height);

    glBindTexture(GL_TEXTURE_2D, 0);
    glBindVertexArray(0);
}

void CHud::destroy() {
    freeTex(m_prompt);
    freeTex(m_banner);
    freeTex(m_help);
    freeTex(m_hint);
    freeTex(m_chip);
    freeTex(m_dot);
    freeTex(m_ring);
    freeTex(m_gunArc[0]);
    freeTex(m_gunArc[1]);
    if (m_program)
        glDeleteProgram(m_program);
    if (m_vao)
        glDeleteVertexArrays(1, &m_vao);
    m_program = m_vao = 0;
    m_dirty = true;
}

} // namespace H3D
