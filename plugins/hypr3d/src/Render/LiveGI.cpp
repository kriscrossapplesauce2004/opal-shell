#include "Render/LiveGI.hpp"

#include <GLES3/gl32.h>

#include <chrono>
#include <cmath>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <string>

namespace H3D {

namespace {

constexpr float PI_F = 3.14159265358979f;

void logLine(const std::string& text) {
    const char* RUN = std::getenv("XDG_RUNTIME_DIR");
    std::ofstream out(std::string{RUN ? RUN : "/tmp"} + "/hypr3d-render.log", std::ios::app);
    out << text << "\n";
}

unsigned compileShader(GLenum type, const std::string& src, const char* name) {
    const unsigned SH = glCreateShader(type);
    const char* P = src.c_str();
    glShaderSource(SH, 1, &P, nullptr);
    glCompileShader(SH);
    GLint ok = GL_FALSE;
    glGetShaderiv(SH, GL_COMPILE_STATUS, &ok);
    if (ok != GL_TRUE) {
        char LOG[4096] = {};
        glGetShaderInfoLog(SH, sizeof(LOG), nullptr, LOG);
        logLine(std::string{"live light compile "} + name + ": " + LOG);
        glDeleteShader(SH);
        return 0;
    }
    return SH;
}

unsigned linkProgram(std::initializer_list<unsigned> shaders, const char* name) {
    for (const unsigned S : shaders)
        if (!S) {
            for (const unsigned D : shaders)
                if (D)
                    glDeleteShader(D);
            return 0;
        }
    const unsigned P = glCreateProgram();
    for (const unsigned S : shaders)
        glAttachShader(P, S);
    glLinkProgram(P);
    for (const unsigned S : shaders)
        glDeleteShader(S);
    GLint ok = GL_FALSE;
    glGetProgramiv(P, GL_LINK_STATUS, &ok);
    if (ok != GL_TRUE) {
        char LOG[4096] = {};
        glGetProgramInfoLog(P, sizeof(LOG), nullptr, LOG);
        logLine(std::string{"live light link "} + name + ": " + LOG);
        glDeleteProgram(P);
        return 0;
    }
    return P;
}

unsigned computeProgram(const std::string& src, const char* name) {
    return linkProgram({compileShader(GL_COMPUTE_SHADER, src, name)}, name);
}

// The frame block, the same layout as in Pipeline.cpp. Only what the light needs is read.
const char* const FRAME_BLOCK = R"GLSL(
layout(std140) uniform Frame {
    mat4 uVP;
    mat4 uView;
    mat4 uProj;
    mat4 uCascade[3];
    mat4 uSpotVP[4];
    vec4 uCam;
    vec4 uSunDir;
    vec4 uSunColor;
    vec4 uAmbient;
    vec4 uFog;
    vec4 uFog2;
    vec4 uSplits;
    vec4 uScreen;
    vec4 uCounts;
    vec4 uClip;
    vec4 uLightPos[32];
    vec4 uLightDir[32];
    vec4 uLightCol[32];
    vec4 uLightMisc[32];
    vec4 uProbeLo[48];
    vec4 uProbeHi[48];
    vec4 uProbePos[48];
};
)GLSL";

// Shared by the surface shader and the compute passes.
const char* const GI_BLOCK = R"GLSL(
layout(std140) uniform GI {
    vec4  uGIVoxLo[2];     // xyz corner of the voxel box, w voxel size
    vec4  uGIProbe[2];     // w probe spacing
    ivec4 uGIProbeBase[2]; // xyz grid coordinate of the first probe
    vec4  uGIMisc;         // x on, y bounce gain, z frame, w spare
};
uniform highp sampler2DArray uGIIrr;
uniform highp sampler2DArray uGIDep;

const ivec3 GI_DIM = ivec3(32, 16, 32);
const float GI_IRR_N = 6.0;
const float GI_DEP_N = 14.0;
const vec2  GI_IRR_ATLAS = vec2(32.0 * 16.0 * 8.0, 32.0 * 8.0);
const vec2  GI_DEP_ATLAS = vec2(32.0 * 16.0 * 16.0, 32.0 * 16.0);

vec2 giSignNZ(vec2 v) { return vec2(v.x >= 0.0 ? 1.0 : -1.0, v.y >= 0.0 ? 1.0 : -1.0); }
vec2 giOctEncode(vec3 n) {
    n /= (abs(n.x) + abs(n.y) + abs(n.z));
    vec2 p = n.xz;
    if (n.y < 0.0)
        p = (1.0 - abs(p.yx)) * giSignNZ(p);
    return p;
}
vec3 giOctDecode(vec2 p) {
    vec3 n = vec3(p.x, 1.0 - abs(p.x) - abs(p.y), p.y);
    if (n.y < 0.0)
        n.xz = (1.0 - abs(n.zx)) * giSignNZ(n.xz);
    return normalize(n);
}
ivec3 giMod(ivec3 a, ivec3 m) { return ((a % m) + m) % m; }
ivec2 giTile(ivec3 slot) { return ivec2(slot.x + slot.y * GI_DIM.x, slot.z); }

// Indirect light from one level. w is the summed weight, 0 when no probe helps.
vec4 giLevel(int l, vec3 P, vec3 N, vec3 V) {
    float sp = uGIProbe[l].w;
    vec3 biasP = P + (N * 0.2 + V * 0.8) * (0.3 * sp);
    vec3 g = biasP / sp - 0.5;
    ivec3 c0 = ivec3(floor(g));
    vec3 a = g - vec3(c0);
    ivec3 base = uGIProbeBase[l].xyz;
    vec3 sum = vec3(0.0);
    float wsum = 0.0;
    for (int i = 0; i < 8; ++i) {
        ivec3 off = ivec3(i & 1, (i >> 1) & 1, (i >> 2) & 1);
        ivec3 c = c0 + off;
        if (any(lessThan(c, base)) || any(greaterThanEqual(c, base + GI_DIM)))
            continue;
        vec3 pp = (vec3(c) + 0.5) * sp;
        ivec2 tile = giTile(giMod(c, GI_DIM));

        vec2 iuv = (vec2(tile * 8) + 1.0 + (giOctEncode(N) * 0.5 + 0.5) * GI_IRR_N) / GI_IRR_ATLAS;
        vec4 irr = textureLod(uGIIrr, vec3(iuv, float(l)), 0.0);
        if (irr.a < 0.75)
            continue; // not traced yet, or inside a wall

        vec3 dirTo = normalize(pp - P);
        float w = (dot(dirTo, N) + 1.0) * 0.5;
        w = w * w + 0.2;

        vec3 fromProbe = biasP - pp;
        float d = length(fromProbe);
        vec2 duv = (vec2(tile * 16) + 1.0 + (giOctEncode(fromProbe / max(d, 1e-4)) * 0.5 + 0.5) * GI_DEP_N) / GI_DEP_ATLAS;
        vec2 m = textureLod(uGIDep, vec3(duv, float(l)), 0.0).rg;
        if (d > m.x) {
            float var = abs(m.y - m.x * m.x);
            float t = d - m.x;
            float cheb = var / (var + t * t);
            w *= max(cheb * cheb * cheb, 0.0);
        }
        w = max(w, 1e-6);
        if (w < 0.2)
            w = w * w * w / 0.04;
        vec3 tri = mix(1.0 - a, a, vec3(off));
        w *= tri.x * tri.y * tri.z;
        sum += sqrt(max(irr.rgb, 0.0)) * w;
        wsum += w;
    }
    if (wsum <= 0.0)
        return vec4(0.0);
    vec3 r = sum / wsum;
    return vec4(r * r, wsum);
}

// How far inside a level's probe grid P is: 1 well inside, 0 at the edge.
float giInside(int l, vec3 P) {
    float sp = uGIProbe[l].w;
    vec3 lo = vec3(uGIProbeBase[l].xyz) * sp + sp;
    vec3 hi = vec3(uGIProbeBase[l].xyz + GI_DIM) * sp - sp;
    vec3 e = min(P - lo, hi - P) / (sp * 2.0);
    return clamp(min(e.x, min(e.y, e.z)), 0.0, 1.0);
}

// Indirect light for a surface. w is 0 when the live light has nothing here.
vec4 giIndirect(vec3 P, vec3 N, vec3 V) {
    if (uGIMisc.x < 0.5)
        return vec4(0.0);
    float in0 = giInside(0, P);
    vec4 fine = in0 > 0.0 ? giLevel(0, P, N, V) : vec4(0.0);
    if (in0 >= 1.0 && fine.w > 0.0)
        return vec4(fine.rgb, 1.0);
    vec4 coarse = giInside(1, P) > 0.0 ? giLevel(1, P, N, V) : vec4(0.0);
    if (fine.w <= 0.0)
        return vec4(coarse.rgb, coarse.w > 0.0 ? 1.0 : 0.0);
    if (coarse.w <= 0.0)
        return vec4(fine.rgb, 1.0);
    return vec4(mix(coarse.rgb, fine.rgb, in0), 1.0);
}
)GLSL";

// Voxels: each triangle is drawn on the plane it faces most, and each pixel writes its voxel.
const char* const VOX_VS = R"GLSL(#version 320 es
precision highp float;
layout(location = 0) in vec3 aPos;
layout(location = 1) in vec3 aNormal;
layout(location = 2) in vec2 aUV;
uniform mat4 uModel;
out vec3 gW;
out vec3 gN;
out vec2 gUV;
void main() {
    vec4 w = uModel * vec4(aPos, 1.0);
    gW = w.xyz;
    gN = mat3(uModel) * aNormal;
    gUV = aUV;
    gl_Position = w;
}
)GLSL";

const char* const VOX_GS = R"GLSL(#version 320 es
precision highp float;
layout(triangles) in;
layout(triangle_strip, max_vertices = 3) out;
uniform vec4 uVoxLo;
in vec3 gW[];
in vec3 gN[];
in vec2 gUV[];
out vec3 fW;
out vec3 fN;
out vec2 fUV;
void main() {
    vec3 fn = abs(cross(gW[1] - gW[0], gW[2] - gW[0]));
    int axis = (fn.x > fn.y && fn.x > fn.z) ? 0 : (fn.y > fn.z ? 1 : 2);
    for (int i = 0; i < 3; ++i) {
        vec3 v = (gW[i] - uVoxLo.xyz) / (uVoxLo.w * 128.0) * 2.0 - 1.0;
        vec2 xy = axis == 0 ? v.zy : (axis == 1 ? v.xz : v.xy);
        gl_Position = vec4(xy, 0.0, 1.0);
        fW = gW[i];
        fN = gN[i];
        fUV = gUV[i];
        EmitVertex();
    }
    EndPrimitive();
}
)GLSL";

const char* const VOX_FS = R"GLSL(#version 320 es
precision highp float;
precision highp image3D;
layout(rgba8, binding = 0) writeonly uniform image3D uAlbedo;
layout(rgba8, binding = 1) writeonly uniform image3D uNormal;
layout(rgba16f, binding = 2) writeonly uniform image3D uEmitImg;
uniform sampler2D uTexBase;
uniform sampler2D uTexEmissive;
uniform vec4 uVoxLo;
uniform vec4 uBase;
uniform vec3 uEmit;
uniform int  uFlags;
uniform int  uAlphaMode;
uniform float uCutoff;
in vec3 fW;
in vec3 fN;
in vec2 fUV;
void main() {
    ivec3 v = ivec3(floor((fW - uVoxLo.xyz) / uVoxLo.w));
    if (any(lessThan(v, ivec3(0))) || any(greaterThanEqual(v, ivec3(128))))
        discard;
    vec4 b = uBase * ((uFlags & 1) != 0 ? textureLod(uTexBase, fUV, 3.0) : vec4(1.0));
    if (uAlphaMode == 1 && b.a < uCutoff)
        discard;
    vec3 e = uEmit;
    if ((uFlags & 16) != 0)
        e *= textureLod(uTexEmissive, fUV, 3.0).rgb;
    vec3 n = normalize(fN);
    imageStore(uAlbedo, v, vec4(b.rgb, 1.0));
    imageStore(uNormal, v, vec4(n * 0.5 + 0.5, 1.0));
    imageStore(uEmitImg, v, vec4(e, 1.0));
}
)GLSL";

const char* const CLEAR_CS = R"GLSL(#version 320 es
precision highp float;
precision highp image3D;
layout(local_size_x = 8, local_size_y = 8, local_size_z = 4) in;
layout(rgba8, binding = 0) writeonly uniform image3D uAlbedo;
layout(rgba8, binding = 1) writeonly uniform image3D uNormal;
layout(rgba16f, binding = 2) writeonly uniform image3D uEmitImg;
layout(rgba16f, binding = 3) writeonly uniform image3D uRad;
void main() {
    ivec3 v = ivec3(gl_GlobalInvocationID);
    imageStore(uAlbedo, v, vec4(0.0));
    imageStore(uNormal, v, vec4(0.5, 0.5, 0.5, 0.0));
    imageStore(uEmitImg, v, vec4(0.0));
    imageStore(uRad, v, vec4(0.0));
}
)GLSL";

// Ray marching through both voxel levels, shared by light and probe passes.
const char* const TRACE_COMMON = R"GLSL(
uniform highp sampler3D uOcc0;   // albedo, a = solid
uniform highp sampler3D uOcc1;
uniform highp sampler3D uRad0;   // light leaving each voxel
uniform highp sampler3D uRad1;
uniform highp sampler3D uNrm0;
uniform highp sampler3D uNrm1;
uniform highp samplerCubeArray uEnv;

// Which level holds p, and its voxel there. -1 outside both.
int giVoxelAt(vec3 p, out ivec3 v) {
    for (int l = 0; l < 2; ++l) {
        vec3 u = (p - uGIVoxLo[l].xyz) / uGIVoxLo[l].w;
        if (all(greaterThanEqual(u, vec3(0.0))) && all(lessThan(u, vec3(128.0)))) {
            v = ivec3(u);
            return l;
        }
    }
    v = ivec3(0);
    return -1;
}
float giSolid(int l, ivec3 v) {
    return l == 0 ? texelFetch(uOcc0, v, 0).a : texelFetch(uOcc1, v, 0).a;
}

// March from p along dir. Returns the hit distance, or -1 when it leaves the voxels or reaches maxDist.
float giMarch(vec3 p, vec3 dir, float maxDist, out int hitLevel, out ivec3 hitVox) {
    float t = 0.0;
    hitLevel = -1;
    hitVox = ivec3(0);
    for (int i = 0; i < 256; ++i) {
        if (t > maxDist)
            return -1.0;
        ivec3 v;
        int l = giVoxelAt(p + dir * t, v);
        if (l < 0)
            return -1.0;
        if (giSolid(l, v) > 0.5) {
            hitLevel = l;
            hitVox = v;
            return t;
        }
        t += uGIVoxLo[l].w * 0.7;
    }
    return -1.0;
}
)GLSL";

const char* const INJECT_CS_TAIL = R"GLSL(
layout(local_size_x = 8, local_size_y = 8, local_size_z = 1) in;
layout(rgba16f, binding = 2) readonly uniform highp image3D uEmitIn;
layout(rgba16f, binding = 3) writeonly uniform highp image3D uRadOut;
uniform int uLevel;
uniform int uPhase;
const float PI = 3.14159265359;

void main() {
    ivec3 v = ivec3(gl_GlobalInvocationID.xy, int(gl_GlobalInvocationID.z) * 4 + uPhase);
    vec4 alb = uLevel == 0 ? texelFetch(uOcc0, v, 0) : texelFetch(uOcc1, v, 0);
    if (alb.a < 0.5)
        return;
    vec3 n = uLevel == 0 ? texelFetch(uNrm0, v, 0).xyz : texelFetch(uNrm1, v, 0).xyz;
    vec3 N = normalize(n * 2.0 - 1.0);
    float vs = uGIVoxLo[uLevel].w;
    vec3 P = uGIVoxLo[uLevel].xyz + (vec3(v) + 0.5) * vs;
    vec3 start = P + N * vs * 1.5;

    vec3 E = vec3(0.0);
    int hl;
    ivec3 hv;
    if (uSunDir.w > 0.5) {
        float NoL = dot(N, uSunDir.xyz);
        if (NoL > 0.0 && giMarch(start, uSunDir.xyz, 1e6, hl, hv) < 0.0)
            E += uSunColor.rgb * NoL;
    }
    int lights = min(int(uCounts.x), 16);
    for (int i = 0; i < lights; ++i) {
        vec3 toL = uLightPos[i].xyz - P;
        float d2 = dot(toL, toL);
        float range = uLightPos[i].w;
        if (d2 > range * range)
            continue;
        float dist = sqrt(d2);
        vec3 L = toL / max(dist, 1e-4);
        float NoL = dot(N, L);
        if (NoL <= 0.0)
            continue;
        float fall = clamp(1.0 - pow(dist / range, 4.0), 0.0, 1.0);
        float att = fall * fall / max(d2, 0.04);
        float cosOuter = uLightDir[i].w;
        if (cosOuter > -1.5)
            att *= smoothstep(cosOuter, uLightCol[i].w, dot(-L, uLightDir[i].xyz));
        if (att <= 0.0)
            continue;
        if (giMarch(start, L, max(dist - vs * 2.0, 0.0), hl, hv) >= 0.0)
            continue;
        E += uLightCol[i].rgb * att * NoL;
    }

    vec3 bounce = giIndirect(P, N, N).rgb * uGIMisc.y;
    vec3 emit = imageLoad(uEmitIn, v).rgb;
    vec3 rad = alb.rgb / PI * E + alb.rgb * bounce + emit;
    imageStore(uRadOut, v, vec4(rad, 1.0));
}
)GLSL";

const char* const TRACE_CS_TAIL = R"GLSL(
layout(local_size_x = 64) in;
layout(rgba16f, binding = 0) writeonly uniform highp image2DArray uIrrOut;
layout(rg16f, binding = 1) writeonly uniform highp image2DArray uDepOut;
uniform int uLevel;
uniform int uSlice;
uniform mat3 uRot;

shared vec3  sRad[64];
shared vec3  sDir[64];
shared float sDist[64];
shared int   sBack;
shared float sOldState;

const float GOLDEN = 2.39996323;

ivec2 borderSource(ivec2 t, int n) {
    int T = n + 2;
    int last = T - 1;
    bool bx = t.x == 0 || t.x == last;
    bool by = t.y == 0 || t.y == last;
    if (bx && by)
        return ivec2(t.x == 0 ? n : 1, t.y == 0 ? n : 1);
    if (t.y == 0)
        return ivec2(last - t.x, 1);
    if (t.y == last)
        return ivec2(last - t.x, n);
    if (t.x == 0)
        return ivec2(1, last - t.y);
    if (t.x == last)
        return ivec2(n, last - t.y);
    return t;
}
vec3 texelDir(ivec2 t, int n) {
    ivec2 s = borderSource(t, n);
    vec2 p = (vec2(s - 1) + 0.5) / float(n) * 2.0 - 1.0;
    return giOctDecode(p);
}

void main() {
    int probe = int(gl_WorkGroupID.x) * 16 + uSlice;
    ivec3 slot = ivec3(probe % GI_DIM.x, (probe / GI_DIM.x) % GI_DIM.y, probe / (GI_DIM.x * GI_DIM.y));
    ivec3 base = uGIProbeBase[uLevel].xyz;
    ivec3 c = base + giMod(slot - base, GI_DIM);
    float sp = uGIProbe[uLevel].w;
    vec3 P = (vec3(c) + 0.5) * sp;
    ivec2 tile = giTile(slot);
    int ray = int(gl_LocalInvocationIndex);
    if (ray == 0) {
        sBack = 0;
        sOldState = texelFetch(uGIIrr, ivec3(tile * 8 + 1, uLevel), 0).a;
    }
    barrier();

    // A spherical Fibonacci set, turned a new way each frame.
    float z = 1.0 - (2.0 * float(ray) + 1.0) / 64.0;
    float r = sqrt(max(1.0 - z * z, 0.0));
    float phi = float(ray) * GOLDEN;
    vec3 dir = normalize(uRot * vec3(cos(phi) * r, z, sin(phi) * r));

    float maxD = sp * 1.5;
    int hl;
    ivec3 hv;
    float t = giMarch(P, dir, 1e6, hl, hv);
    vec3 rad;
    float dist;
    if (t < 0.0) {
        rad = textureLod(uEnv, vec4(dir, 0.0), 2.0).rgb;
        dist = 1e4;
    } else {
        vec4 rv = hl == 0 ? texelFetch(uRad0, hv, 0) : texelFetch(uRad1, hv, 0);
        vec3 en = (hl == 0 ? texelFetch(uNrm0, hv, 0).xyz : texelFetch(uNrm1, hv, 0).xyz) * 2.0 - 1.0;
        rad = rv.rgb;
        dist = t;
        if (dot(en, dir) > 0.1 && t < sp) {
            atomicAdd(sBack, 1);
            rad = vec3(0.0);
        }
    }
    sRad[ray] = rad;
    sDir[ray] = dir;
    sDist[ray] = min(dist, maxD);
    barrier();

    bool inside = sBack > 16;
    float hyst = 0.6;

    // Irradiance: one texel per thread (8 x 8).
    {
        ivec2 t8 = ivec2(ray % 8, ray / 8);
        vec3 d = texelDir(t8, 6);
        vec3 sum = vec3(0.0);
        float ws = 0.0;
        for (int i = 0; i < 64; ++i) {
            float w = max(dot(d, sDir[i]), 0.0);
            sum += sRad[i] * w;
            ws += w;
        }
        vec3 result = sum / max(ws, 1e-4);
        ivec2 px = tile * 8 + t8;
        vec4 old = texelFetch(uGIIrr, ivec3(px, uLevel), 0);
        float h = sOldState < 0.25 ? 0.0 : hyst;
        imageStore(uIrrOut, ivec3(px, uLevel), vec4(mix(result, old.rgb, h), inside ? 0.5 : 1.0));
    }

    // Distance: four texels per thread (16 x 16).
    for (int k = 0; k < 4; ++k) {
        int idx = ray * 4 + k;
        ivec2 t16 = ivec2(idx % 16, idx / 16);
        vec3 d = texelDir(t16, 14);
        vec2 sum = vec2(0.0);
        float ws = 0.0;
        for (int i = 0; i < 64; ++i) {
            float w = pow(max(dot(d, sDir[i]), 0.0), 50.0);
            sum += vec2(sDist[i], sDist[i] * sDist[i]) * w;
            ws += w;
        }
        vec2 result = ws > 1e-5 ? sum / ws : vec2(maxD, maxD * maxD);
        ivec2 px = tile * 16 + t16;
        vec2 old = texelFetch(uGIDep, ivec3(px, uLevel), 0).rg;
        float h = sOldState < 0.25 ? 0.0 : hyst;
        imageStore(uDepOut, ivec3(px, uLevel), vec4(mix(result, old, h), 0.0, 0.0));
    }
}
)GLSL";

// Probes that moved into the grid's new part start fresh.
const char* const RESET_CS_TAIL = R"GLSL(
layout(local_size_x = 64) in;
layout(rgba16f, binding = 0) writeonly uniform highp image2DArray uIrrOut;
uniform int uLevel;
uniform ivec3 uOldBase;
void main() {
    int probe = int(gl_WorkGroupID.x);
    ivec3 slot = ivec3(probe % GI_DIM.x, (probe / GI_DIM.x) % GI_DIM.y, probe / (GI_DIM.x * GI_DIM.y));
    ivec3 base = uGIProbeBase[uLevel].xyz;
    ivec3 c = base + giMod(slot - base, GI_DIM);
    if (all(greaterThanEqual(c, uOldBase)) && all(lessThan(c, uOldBase + GI_DIM)))
        return;
    int t = int(gl_LocalInvocationIndex);
    ivec2 px = giTile(slot) * 8 + ivec2(t % 8, t / 8);
    imageStore(uIrrOut, ivec3(px, uLevel), vec4(0.0));
}
)GLSL";

std::string computeSource(const char* tail, bool trace) {
    std::string s = "#version 320 es\nprecision highp float;\nprecision highp int;\n";
    s += FRAME_BLOCK;
    s += GI_BLOCK;
    if (trace)
        s += TRACE_COMMON;
    s += tail;
    return s;
}

} // namespace

struct CLiveGI::SUBO {
    float voxLo[2][4];
    float probe[2][4];
    int   probeBase[2][4];
    float misc[4];
};

const char* CLiveGI::shaderBlock() {
    return GI_BLOCK;
}

bool CLiveGI::ensureReady() {
    if (m_ready)
        return true;
    if (m_failed)
        return false;
    GLint maxTex = 0;
    glGetIntegerv(GL_MAX_TEXTURE_SIZE, &maxTex);
    if (maxTex < kPX * kPY * kDep) {
        logLine("live light: textures too small on this GPU, staying off");
        m_failed = true;
        return false;
    }

    m_voxProg = linkProgram({compileShader(GL_VERTEX_SHADER, VOX_VS, "vox vs"),
                             compileShader(GL_GEOMETRY_SHADER, VOX_GS, "vox gs"),
                             compileShader(GL_FRAGMENT_SHADER, VOX_FS, "vox fs")},
                            "voxelize");
    m_clearProg = computeProgram(std::string{CLEAR_CS}, "clear");
    m_injectProg = computeProgram(computeSource(INJECT_CS_TAIL, true), "inject");
    m_traceProg = computeProgram(computeSource(TRACE_CS_TAIL, true), "trace");
    m_resetProg = computeProgram(computeSource(RESET_CS_TAIL, false), "reset");
    if (!m_voxProg || !m_clearProg || !m_injectProg || !m_traceProg || !m_resetProg) {
        logLine("live light: a shader failed, staying off");
        m_failed = true;
        return false;
    }

    const auto U = [](unsigned p, const char* n) { return glGetUniformLocation(p, n); };
    m_voxLocs.model = U(m_voxProg, "uModel");
    m_voxLocs.base = U(m_voxProg, "uBase");
    m_voxLocs.emit = U(m_voxProg, "uEmit");
    m_voxLocs.flags = U(m_voxProg, "uFlags");
    m_voxLocs.alphaMode = U(m_voxProg, "uAlphaMode");
    m_voxLocs.cutoff = U(m_voxProg, "uCutoff");
    m_uVoxLo = U(m_voxProg, "uVoxLo");
    glUseProgram(m_voxProg);
    glUniform1i(U(m_voxProg, "uTexBase"), 0);
    glUniform1i(U(m_voxProg, "uTexEmissive"), 4);

    m_uInjLevel = U(m_injectProg, "uLevel");
    m_uInjPhase = U(m_injectProg, "uPhase");
    m_uTrLevel = U(m_traceProg, "uLevel");
    m_uTrSlice = U(m_traceProg, "uSlice");
    m_uTrRot = U(m_traceProg, "uRot");
    m_uResLevel = U(m_resetProg, "uLevel");
    m_uResOld = U(m_resetProg, "uOldBase");

    // Units: 11 irradiance, 12 distance, 13-18 voxels, 9 sky (as in the pipeline).
    for (const unsigned P : {m_injectProg, m_traceProg, m_resetProg}) {
        glUseProgram(P);
        const std::pair<const char*, int> UNITS[] = {{"uGIIrr", 11}, {"uGIDep", 12}, {"uOcc0", 13}, {"uOcc1", 14},
                                                     {"uRad0", 15}, {"uRad1", 16}, {"uNrm0", 17}, {"uNrm1", 18}, {"uEnv", 9}};
        for (const auto& [NAME, UNIT] : UNITS)
            if (const int LOC = U(P, NAME); LOC >= 0)
                glUniform1i(LOC, UNIT);
        if (const GLuint B = glGetUniformBlockIndex(P, "Frame"); B != GL_INVALID_INDEX)
            glUniformBlockBinding(P, B, 0);
        if (const GLuint B = glGetUniformBlockIndex(P, "GI"); B != GL_INVALID_INDEX)
            glUniformBlockBinding(P, B, 1);
    }
    glUseProgram(0);

    const auto TEX3D = [](unsigned& t, GLenum fmt) {
        glGenTextures(1, &t);
        glBindTexture(GL_TEXTURE_3D, t);
        glTexStorage3D(GL_TEXTURE_3D, 1, fmt, kVox, kVox, kVox);
        glTexParameteri(GL_TEXTURE_3D, GL_TEXTURE_MIN_FILTER, GL_NEAREST);
        glTexParameteri(GL_TEXTURE_3D, GL_TEXTURE_MAG_FILTER, GL_NEAREST);
        glTexParameteri(GL_TEXTURE_3D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
        glTexParameteri(GL_TEXTURE_3D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
        glTexParameteri(GL_TEXTURE_3D, GL_TEXTURE_WRAP_R, GL_CLAMP_TO_EDGE);
    };
    for (auto& L : m_levels) {
        TEX3D(L.albedo, GL_RGBA8);
        TEX3D(L.normal, GL_RGBA8);
        TEX3D(L.emit, GL_RGBA16F);
        TEX3D(L.radiance, GL_RGBA16F);
    }
    glBindTexture(GL_TEXTURE_3D, 0);

    const auto ATLAS = [](unsigned& t, GLenum fmt, int w, int h) {
        glGenTextures(1, &t);
        glBindTexture(GL_TEXTURE_2D_ARRAY, t);
        glTexStorage3D(GL_TEXTURE_2D_ARRAY, 1, fmt, w, h, kLevels);
        glTexParameteri(GL_TEXTURE_2D_ARRAY, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
        glTexParameteri(GL_TEXTURE_2D_ARRAY, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
        glTexParameteri(GL_TEXTURE_2D_ARRAY, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
        glTexParameteri(GL_TEXTURE_2D_ARRAY, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    };
    ATLAS(m_irr, GL_RGBA16F, kPX * kPY * kIrr, kPZ * kIrr);
    ATLAS(m_dep, GL_RG16F, kPX * kPY * kDep, kPZ * kDep);
    glBindTexture(GL_TEXTURE_2D_ARRAY, 0);

    // Every probe starts as never traced.
    {
        std::vector<uint16_t> zero(size_t(kPX * kPY * kIrr) * kPZ * kIrr * 4, 0);
        glBindTexture(GL_TEXTURE_2D_ARRAY, m_irr);
        for (int l = 0; l < kLevels; ++l)
            glTexSubImage3D(GL_TEXTURE_2D_ARRAY, 0, 0, 0, l, kPX * kPY * kIrr, kPZ * kIrr, 1, GL_RGBA, GL_HALF_FLOAT, zero.data());
        glBindTexture(GL_TEXTURE_2D_ARRAY, 0);
    }

    glGenFramebuffers(1, &m_voxFBO);
    glBindFramebuffer(GL_FRAMEBUFFER, m_voxFBO);
    glFramebufferParameteri(GL_FRAMEBUFFER, GL_FRAMEBUFFER_DEFAULT_WIDTH, kVox);
    glFramebufferParameteri(GL_FRAMEBUFFER, GL_FRAMEBUFFER_DEFAULT_HEIGHT, kVox);
    glBindFramebuffer(GL_FRAMEBUFFER, 0);

    glGenBuffers(1, &m_ubo);
    glBindBuffer(GL_UNIFORM_BUFFER, m_ubo);
    glBufferData(GL_UNIFORM_BUFFER, sizeof(SUBO), nullptr, GL_DYNAMIC_DRAW);
    glBindBuffer(GL_UNIFORM_BUFFER, 0);

    m_ready = true;
    writeUBO();
    logLine("live light: ready");
    return true;
}

void CLiveGI::setEnabled(bool on) {
    if (on == m_enabled)
        return;
    m_enabled = on;
    m_dirty = true;
    m_settleFrames = 0;
    for (auto& L : m_levels) {
        L.voxelsValid = false;
        L.voxLo = {1e9f, 1e9f, 1e9f};
    }
}

void CLiveGI::writeUBO() {
    if (!m_ubo)
        return;
    SUBO u{};
    for (int l = 0; l < kLevels; ++l) {
        const auto& L = m_levels[l];
        u.voxLo[l][0] = L.voxLo[0];
        u.voxLo[l][1] = L.voxLo[1];
        u.voxLo[l][2] = L.voxLo[2];
        u.voxLo[l][3] = kVoxSize[l];
        u.probe[l][3] = kProbeSpacing[l];
        u.probeBase[l][0] = L.probeBase[0];
        u.probeBase[l][1] = L.probeBase[1];
        u.probeBase[l][2] = L.probeBase[2];
    }
    u.misc[0] = enabled() && m_settleFrames > kSlices * kLevels ? 1.f : 0.f;
    u.misc[1] = 1.f;
    u.misc[2] = float(m_settleFrames);
    glBindBuffer(GL_UNIFORM_BUFFER, m_ubo);
    glBufferSubData(GL_UNIFORM_BUFFER, 0, sizeof(SUBO), &u);
    glBindBuffer(GL_UNIFORM_BUFFER, 0);
}

void CLiveGI::bindBlock() {
    if (!m_ready)
        return;
    glBindBufferBase(GL_UNIFORM_BUFFER, 1, m_ubo);
    glActiveTexture(GL_TEXTURE11);
    glBindTexture(GL_TEXTURE_2D_ARRAY, m_irr);
    glActiveTexture(GL_TEXTURE12);
    glBindTexture(GL_TEXTURE_2D_ARRAY, m_dep);
    glActiveTexture(GL_TEXTURE0);
}

void CLiveGI::bindForShading(unsigned program) {
    if (!m_ready)
        return;
    if (const GLuint B = glGetUniformBlockIndex(program, "GI"); B != GL_INVALID_INDEX)
        glUniformBlockBinding(program, B, 1);
    bindBlock();
}

void CLiveGI::bindTraceTextures(unsigned envArray) {
    bindBlock();
    const unsigned UNITS[] = {m_levels[0].albedo, m_levels[1].albedo, m_levels[0].radiance,
                              m_levels[1].radiance, m_levels[0].normal, m_levels[1].normal};
    for (int i = 0; i < 6; ++i) {
        glActiveTexture(GL_TEXTURE13 + i);
        glBindTexture(GL_TEXTURE_3D, UNITS[i]);
    }
    glActiveTexture(GL_TEXTURE9);
    glBindTexture(GL_TEXTURE_CUBE_MAP_ARRAY, envArray);
    glActiveTexture(GL_TEXTURE0);
}

void CLiveGI::voxelize(int level, const std::vector<CMapModel*>& models) {
    auto& L = m_levels[level];
    // Clear the four volumes.
    glUseProgram(m_clearProg);
    glBindImageTexture(0, L.albedo, 0, GL_TRUE, 0, GL_WRITE_ONLY, GL_RGBA8);
    glBindImageTexture(1, L.normal, 0, GL_TRUE, 0, GL_WRITE_ONLY, GL_RGBA8);
    glBindImageTexture(2, L.emit, 0, GL_TRUE, 0, GL_WRITE_ONLY, GL_RGBA16F);
    glBindImageTexture(3, L.radiance, 0, GL_TRUE, 0, GL_WRITE_ONLY, GL_RGBA16F);
    glDispatchCompute(kVox / 8, kVox / 8, kVox / 4);
    glMemoryBarrier(GL_SHADER_IMAGE_ACCESS_BARRIER_BIT);

    // Draw everything in the box.
    glUseProgram(m_voxProg);
    glBindImageTexture(0, L.albedo, 0, GL_TRUE, 0, GL_WRITE_ONLY, GL_RGBA8);
    glBindImageTexture(1, L.normal, 0, GL_TRUE, 0, GL_WRITE_ONLY, GL_RGBA8);
    glBindImageTexture(2, L.emit, 0, GL_TRUE, 0, GL_WRITE_ONLY, GL_RGBA16F);
    glUniform4f(m_uVoxLo, L.voxLo[0], L.voxLo[1], L.voxLo[2], kVoxSize[level]);
    glBindFramebuffer(GL_FRAMEBUFFER, m_voxFBO);
    glViewport(0, 0, kVox, kVox);
    glDisable(GL_DEPTH_TEST);
    glDisable(GL_CULL_FACE);
    glDisable(GL_BLEND);
    glColorMask(GL_FALSE, GL_FALSE, GL_FALSE, GL_FALSE);
    const float SIZE = kVoxSize[level] * kVox;
    const Vec3 LO{L.voxLo[0], L.voxLo[1], L.voxLo[2]};
    const Vec3 HI{LO.x + SIZE, LO.y + SIZE, LO.z + SIZE};
    // Planes facing in: x >= lo, x <= hi and so on.
    const FrustumPlanes BOX = {{{1.f, 0.f, 0.f, -LO.x}, {-1.f, 0.f, 0.f, HI.x}, {0.f, 1.f, 0.f, -LO.y},
                                {0.f, -1.f, 0.f, HI.y}, {0.f, 0.f, 1.f, -LO.z}, {0.f, 0.f, -1.f, HI.z}}};
    int tris = 0;
    for (auto* M : models)
        M->drawLit(m_voxLocs, BOX, tris);
    glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);
    glBindFramebuffer(GL_FRAMEBUFFER, 0);
    glMemoryBarrier(GL_SHADER_IMAGE_ACCESS_BARRIER_BIT | GL_TEXTURE_FETCH_BARRIER_BIT);
    L.voxelsValid = true;
}

void CLiveGI::inject(int level, int phase, unsigned frameUBO, unsigned envArray) {
    auto& L = m_levels[level];
    glUseProgram(m_injectProg);
    glBindBufferBase(GL_UNIFORM_BUFFER, 0, frameUBO);
    bindTraceTextures(envArray);
    glBindImageTexture(2, L.emit, 0, GL_TRUE, 0, GL_READ_ONLY, GL_RGBA16F);
    glBindImageTexture(3, L.radiance, 0, GL_TRUE, 0, GL_WRITE_ONLY, GL_RGBA16F);
    glUniform1i(m_uInjLevel, level);
    glUniform1i(m_uInjPhase, phase);
    glDispatchCompute(kVox / 8, kVox / 8, kVox / 4);
    glMemoryBarrier(GL_TEXTURE_FETCH_BARRIER_BIT | GL_SHADER_IMAGE_ACCESS_BARRIER_BIT);
}

void CLiveGI::traceProbes(int level, int slice, unsigned frameUBO, unsigned envArray) {
    glUseProgram(m_traceProg);
    glBindBufferBase(GL_UNIFORM_BUFFER, 0, frameUBO);
    bindTraceTextures(envArray);
    glBindImageTexture(0, m_irr, 0, GL_TRUE, 0, GL_WRITE_ONLY, GL_RGBA16F);
    glBindImageTexture(1, m_dep, 0, GL_TRUE, 0, GL_WRITE_ONLY, GL_RG16F);
    glUniform1i(m_uTrLevel, level);
    glUniform1i(m_uTrSlice, slice);

    // A random rotation, so the rays cover new directions every time.
    const auto RND = [this]() {
        m_rng = m_rng * 1664525u + 1013904223u;
        return float(m_rng >> 8) / float(1u << 24);
    };
    const float U1 = RND(), U2 = RND(), U3 = RND();
    const float Q[4] = {std::sqrt(1.f - U1) * std::sin(2.f * PI_F * U2), std::sqrt(1.f - U1) * std::cos(2.f * PI_F * U2),
                        std::sqrt(U1) * std::sin(2.f * PI_F * U3), std::sqrt(U1) * std::cos(2.f * PI_F * U3)};
    const float X = Q[0], Y = Q[1], Z = Q[2], W = Q[3];
    const float R[9] = {1 - 2 * (Y * Y + Z * Z), 2 * (X * Y + Z * W), 2 * (X * Z - Y * W),
                        2 * (X * Y - Z * W), 1 - 2 * (X * X + Z * Z), 2 * (Y * Z + X * W),
                        2 * (X * Z + Y * W), 2 * (Y * Z - X * W), 1 - 2 * (X * X + Y * Y)};
    glUniformMatrix3fv(m_uTrRot, 1, GL_FALSE, R);
    glDispatchCompute(kPX * kPY * kPZ / kSlices, 1, 1);
    glMemoryBarrier(GL_TEXTURE_FETCH_BARRIER_BIT | GL_SHADER_IMAGE_ACCESS_BARRIER_BIT);
}

void CLiveGI::resetProbes(int level, const std::array<int, 3>& oldBase) {
    glUseProgram(m_resetProg);
    bindBlock();
    glBindImageTexture(0, m_irr, 0, GL_TRUE, 0, GL_WRITE_ONLY, GL_RGBA16F);
    glUniform1i(m_uResLevel, level);
    glUniform3i(m_uResOld, oldBase[0], oldBase[1], oldBase[2]);
    glDispatchCompute(kPX * kPY * kPZ, 1, 1);
    glMemoryBarrier(GL_TEXTURE_FETCH_BARRIER_BIT | GL_SHADER_IMAGE_ACCESS_BARRIER_BIT);
}

void CLiveGI::update(const SInputs& in) {
    if (!m_enabled || !ensureReady()) {
        if (m_ready)
            writeUBO();
        return;
    }
    const auto T0 = std::chrono::steady_clock::now();
    GLint prevFBO = 0, prevVP[4] = {};
    glGetIntegerv(GL_FRAMEBUFFER_BINDING, &prevFBO);
    glGetIntegerv(GL_VIEWPORT, prevVP);

    // Follow the camera. The voxel boxes move in steps of 16 voxels, the probe grids one probe at a time.
    bool moved[kLevels] = {};
    for (int l = 0; l < kLevels; ++l) {
        auto& L = m_levels[l];
        const float STEP = kVoxSize[l] * 16.f;
        const float HALF = kVoxSize[l] * kVox * 0.5f;
        const std::array<float, 3> LO = {std::floor(in.camera.x / STEP) * STEP + STEP * 0.5f - HALF,
                                         std::floor(in.camera.y / STEP) * STEP + STEP * 0.5f - HALF,
                                         std::floor(in.camera.z / STEP) * STEP + STEP * 0.5f - HALF};
        if (LO != L.voxLo) {
            L.voxLo = LO;
            L.voxelsValid = false;
        }
        const float SP = kProbeSpacing[l];
        const std::array<int, 3> BASE = {int(std::floor(in.camera.x / SP)) - kPX / 2,
                                         int(std::floor(in.camera.y / SP)) - kPY / 2,
                                         int(std::floor(in.camera.z / SP)) - kPZ / 2};
        if (BASE != L.probeBase) {
            const auto OLD = L.probeBase;
            L.probeBase = BASE;
            moved[l] = true;
            writeUBO();
            resetProbes(l, OLD);
        }
    }
    if (m_dirty && in.modelsSettled) {
        for (auto& L : m_levels)
            L.voxelsValid = false;
        m_dirty = false;
    }
    writeUBO();

    // New voxels get all their light at once; otherwise a quarter per frame.
    for (int l = 0; l < kLevels; ++l) {
        if (!m_levels[l].voxelsValid) {
            voxelize(l, in.models);
            for (int phase = 0; phase < 4; ++phase)
                inject(l, phase, in.frameUBO, in.envArray);
        }
    }
    const int LEVEL = int(in.frame % kLevels);
    inject(LEVEL, int((in.frame / kLevels) % 4), in.frameUBO, in.envArray);
    traceProbes(LEVEL, int((in.frame / kLevels) % kSlices), in.frameUBO, in.envArray);
    (void)moved;
    ++m_settleFrames;

    glUseProgram(0);
    glBindFramebuffer(GL_FRAMEBUFFER, prevFBO);
    glViewport(prevVP[0], prevVP[1], prevVP[2], prevVP[3]);
    m_ms = m_ms * 0.9f + std::chrono::duration<float, std::milli>(std::chrono::steady_clock::now() - T0).count() * 0.1f;
}

void CLiveGI::shutdown() {
    if (!m_ready)
        return;
    for (const unsigned P : {m_voxProg, m_clearProg, m_injectProg, m_traceProg, m_resetProg})
        if (P)
            glDeleteProgram(P);
    for (auto& L : m_levels) {
        const unsigned T[4] = {L.albedo, L.normal, L.emit, L.radiance};
        glDeleteTextures(4, T);
        L = SLevel{};
    }
    glDeleteTextures(1, &m_irr);
    glDeleteTextures(1, &m_dep);
    glDeleteFramebuffers(1, &m_voxFBO);
    glDeleteBuffers(1, &m_ubo);
    m_irr = m_dep = m_voxFBO = m_ubo = 0;
    m_voxProg = m_clearProg = m_injectProg = m_traceProg = m_resetProg = 0;
    m_ready = false;
}

} // namespace H3D
