#include "Render/Pipeline.hpp"

#include <filesystem>
#include <fstream>

#include <GLES3/gl32.h>
#include <GLES2/gl2ext.h>
#include <EGL/egl.h>

#include "stb_image.h"

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <string>

namespace H3D {

namespace {

constexpr float PI_F = 3.14159265358979f;

// Records a GL compile problem where the test rig and the user can read it.
void logLine(const std::string& text) {
    const char* RUN = std::getenv("XDG_RUNTIME_DIR");
    std::ofstream out(std::string{RUN ? RUN : "/tmp"} + "/hypr3d-render.log", std::ios::app);
    out << text << "\n";
}

unsigned compile(GLenum type, const std::string& src, const char* name) {
    const unsigned SH = glCreateShader(type);
    const char* P = src.c_str();
    glShaderSource(SH, 1, &P, nullptr);
    glCompileShader(SH);
    GLint ok = GL_FALSE;
    glGetShaderiv(SH, GL_COMPILE_STATUS, &ok);
    if (ok != GL_TRUE) {
        char LOG[4096] = {};
        glGetShaderInfoLog(SH, sizeof(LOG), nullptr, LOG);
        logLine(std::string{"compile "} + name + ": " + LOG);
        glDeleteShader(SH);
        return 0;
    }
    return SH;
}

unsigned link(const std::string& vs, const std::string& fs, const char* name) {
    const unsigned V = compile(GL_VERTEX_SHADER, vs, name);
    const unsigned F = compile(GL_FRAGMENT_SHADER, fs, name);
    if (!V || !F) {
        if (V) glDeleteShader(V);
        if (F) glDeleteShader(F);
        return 0;
    }
    const unsigned P = glCreateProgram();
    glAttachShader(P, V);
    glAttachShader(P, F);
    glLinkProgram(P);
    glDeleteShader(V);
    glDeleteShader(F);
    GLint ok = GL_FALSE;
    glGetProgramiv(P, GL_LINK_STATUS, &ok);
    if (ok != GL_TRUE) {
        char LOG[4096] = {};
        glGetProgramInfoLog(P, sizeof(LOG), nullptr, LOG);
        logLine(std::string{"link "} + name + ": " + LOG);
        glDeleteProgram(P);
        return 0;
    }
    return P;
}

const char* const FULLSCREEN_VS = R"GLSL(#version 320 es
out vec2 vUV;
void main() {
    vec2 p = vec2(float((gl_VertexID & 1) << 2), float((gl_VertexID & 2) << 1));
    vUV = p * 0.5;
    gl_Position = vec4(p - 1.0, 0.0, 1.0);
}
)GLSL";

// The frame block. FrameUBO in C++ follows this layout (std140).
const char* const FRAME_BLOCK = R"GLSL(
layout(std140) uniform Frame {
    mat4 uVP;
    mat4 uView;
    mat4 uProj;
    mat4 uCascade[3];
    mat4 uSpotVP[4];
    vec4 uCam;        // xyz position, w time
    vec4 uSunDir;     // xyz to the sun, w 1 when the sun is on
    vec4 uSunColor;
    vec4 uAmbient;    // rgb, w sky gain
    vec4 uFog;        // rgb, w density
    vec4 uFog2;       // height, falloff, sky yaw radians, capture pass
    vec4 uSplits;     // far distance of each cascade, w spare
    vec4 uScreen;     // w, h, 1/w, 1/h
    vec4 uCounts;     // lights, probes, env ready, ssao on
    vec4 uClip;       // world clip plane: discard where dot(p, xyz) + w < 0
    vec4 uLightPos[32];  // xyz, w range
    vec4 uLightDir[32];  // xyz, w cos outer (-2 for a point light)
    vec4 uLightCol[32];  // rgb with intensity, w cos inner
    vec4 uLightMisc[32]; // x shadow slot or -1
    vec4 uProbeLo[48];   // xyz, w env layer
    vec4 uProbeHi[48];
    vec4 uProbePos[48];
};
)GLSL";

const std::string PBR_VS = std::string{R"GLSL(#version 320 es
precision highp float;
layout(location = 0) in vec3 aPos;
layout(location = 1) in vec3 aNormal;
layout(location = 2) in vec2 aUV;
layout(location = 3) in vec2 aUV2;
)GLSL"} + FRAME_BLOCK + R"GLSL(
uniform mat4 uModel;
out vec3 vWorld;
out vec3 vNormal;
out vec2 vUV;
out vec2 vUV2;
out float vViewZ;
void main() {
    vec4 w = uModel * vec4(aPos, 1.0);
    vWorld = w.xyz;
    vNormal = mat3(uModel) * aNormal;
    vUV = aUV;
    vUV2 = aUV2;
    vViewZ = -(uView * w).z;
    gl_Position = uVP * w;
}
)GLSL";

const std::string PBR_FS = std::string{R"GLSL(#version 320 es
precision highp float;
precision highp sampler2D;
precision highp sampler2DArrayShadow;
precision highp samplerCubeArray;
)GLSL"} + FRAME_BLOCK + CLiveGI::shaderBlock() + R"GLSL(
in vec3 vWorld;
in vec3 vNormal;
in vec2 vUV;
in vec2 vUV2;
in float vViewZ;

uniform sampler2D uTexBase;
uniform sampler2D uTexMR;
uniform sampler2D uTexNormal;
uniform sampler2D uTexAO;
uniform sampler2D uTexEmissive;
uniform sampler2D uTexLight;
uniform sampler2DArrayShadow uCascadeMap;
uniform sampler2DArrayShadow uSpotMap;
uniform sampler2D uAOMap;
uniform samplerCubeArray uEnv;
uniform sampler2D uBackdrop;

uniform vec4 uBase;      // base color factor
uniform vec4 uPBR;       // metallic, roughness, normal scale, ao strength
uniform vec3 uEmit;
uniform int  uFlags;     // 1 base, 2 mr, 4 normal, 8 ao, 16 emissive, 32 lightmap
uniform int  uAlphaMode;
uniform float uCutoff;
uniform vec3 uTrans;     // transmission, ior, lightmap gain

layout(location = 0) out vec4 outColor;

const float PI = 3.14159265359;
const vec2 POISSON[8] = vec2[8](
    vec2(-0.326,-0.406), vec2(-0.840,-0.074), vec2(-0.696, 0.457), vec2(-0.203, 0.621),
    vec2( 0.962,-0.195), vec2( 0.473,-0.480), vec2( 0.519, 0.767), vec2( 0.185,-0.893));

float noiseIGN(vec2 p) {
    return fract(52.9829189 * fract(dot(p, vec2(0.06711056, 0.00583715))));
}

float cascadeShadow(vec3 P, vec3 N, vec3 L) {
    int c = vViewZ < uSplits.x ? 0 : (vViewZ < uSplits.y ? 1 : (vViewZ < uSplits.z ? 2 : 3));
    if (c == 3)
        return 1.0;
    float slope = 1.0 - clamp(dot(N, L), 0.0, 1.0);
    float offs = 0.012 * (float(c) * 2.0 + 1.0) * (0.3 + slope);
    vec4 sc = uCascade[c] * vec4(P + N * offs, 1.0);
    vec3 uvz = sc.xyz / sc.w * 0.5 + 0.5;
    if (uvz.x < 0.0 || uvz.x > 1.0 || uvz.y < 0.0 || uvz.y > 1.0 || uvz.z > 1.0)
        return 1.0;
    float a = noiseIGN(gl_FragCoord.xy) * 6.2831;
    mat2 r = mat2(cos(a), sin(a), -sin(a), cos(a));
    float radius = 1.6 / 2048.0;
    float s = 0.0;
    for (int i = 0; i < 8; ++i) {
        vec2 o = r * POISSON[i] * radius;
        s += texture(uCascadeMap, vec4(uvz.xy + o, float(c), uvz.z - 0.0002));
    }
    return s / 8.0;
}

float spotShadow(int slot, vec3 P, vec3 N) {
    vec4 sc = uSpotVP[slot] * vec4(P + N * 0.02, 1.0);
    if (sc.w <= 0.0)
        return 1.0;
    vec3 uvz = sc.xyz / sc.w * 0.5 + 0.5;
    if (uvz.x < 0.0 || uvz.x > 1.0 || uvz.y < 0.0 || uvz.y > 1.0)
        return 1.0;
    float a = noiseIGN(gl_FragCoord.xy) * 6.2831;
    mat2 r = mat2(cos(a), sin(a), -sin(a), cos(a));
    float s = 0.0;
    for (int i = 0; i < 6; ++i) {
        vec2 o = r * POISSON[i] * (2.0 / 1024.0);
        s += texture(uSpotMap, vec4(uvz.xy + o, float(slot), uvz.z - 0.0004));
    }
    return s / 6.0;
}

float D_GGX(float NoH, float a) {
    float a2 = a * a;
    float f = NoH * NoH * (a2 - 1.0) + 1.0;
    return a2 / max(PI * f * f, 1e-5);
}
float V_Smith(float NoV, float NoL, float a) {
    float k = a * 0.5;
    float gv = NoV * (1.0 - k) + k;
    float gl = NoL * (1.0 - k) + k;
    return 0.25 / max(gv * gl, 1e-4);
}
vec3 F_Schlick(vec3 f0, float VoH) {
    float f = pow(1.0 - VoH, 5.0);
    return f0 + (vec3(1.0) - f0) * f;
}

vec3 shade(vec3 L, vec3 radiance, vec3 N, vec3 V, vec3 albedo, vec3 f0, float rough) {
    float NoL = clamp(dot(N, L), 0.0, 1.0);
    if (NoL <= 0.0)
        return vec3(0.0);
    vec3 H = normalize(L + V);
    float NoV = clamp(dot(N, V), 0.001, 1.0);
    float NoH = clamp(dot(N, H), 0.0, 1.0);
    float VoH = clamp(dot(V, H), 0.0, 1.0);
    float a = max(rough * rough, 0.002);
    vec3 F = F_Schlick(f0, VoH);
    vec3 spec = D_GGX(NoH, a) * V_Smith(NoV, NoL, a) * F;
    vec3 diff = (vec3(1.0) - F) * albedo / PI;
    return (diff + spec) * radiance * NoL;
}

// Reflections come from the room's probe with box correction, otherwise from the sky.
vec3 envColor(vec3 dir, vec3 P, float lod) {
    int layer = 0;
    vec3 d = dir;
    int n = int(uCounts.y);
    for (int i = 0; i < n; ++i) {
        vec3 lo = uProbeLo[i].xyz, hi = uProbeHi[i].xyz;
        if (all(greaterThanEqual(P, lo)) && all(lessThanEqual(P, hi))) {
            vec3 t1 = (hi - P) / dir;
            vec3 t2 = (lo - P) / dir;
            vec3 tm = max(t1, t2);
            float t = min(min(tm.x, tm.y), tm.z);
            d = P + dir * t - uProbePos[i].xyz;
            layer = int(uProbeLo[i].w);
            break;
        }
    }
    return textureLod(uEnv, vec4(d, float(layer)), lod).rgb;
}

// Approximate split-sum term for image lighting (Karis).
vec3 envBRDF(vec3 f0, float rough, float NoV) {
    const vec4 c0 = vec4(-1.0, -0.0275, -0.572, 0.022);
    const vec4 c1 = vec4(1.0, 0.0425, 1.04, -0.04);
    vec4 r = rough * c0 + c1;
    float a004 = min(r.x * r.x, exp2(-9.28 * NoV)) * r.x + r.y;
    vec2 ab = vec2(-1.04, 1.04) * a004 + r.zw;
    return f0 * ab.x + ab.y;
}

void main() {
    if (uClip.xyz != vec3(0.0) && dot(vWorld, uClip.xyz) + uClip.w < 0.0)
        discard;

    vec4 baseSample = (uFlags & 1) != 0 ? texture(uTexBase, vUV) : vec4(1.0);
    vec4 base = uBase * baseSample;
    if (uAlphaMode == 1 && base.a < uCutoff)
        discard;

    float metal = uPBR.x, rough = uPBR.y;
    if ((uFlags & 2) != 0) {
        vec4 mr = texture(uTexMR, vUV);
        rough *= mr.g;
        metal *= mr.b;
    }
    rough = clamp(rough, 0.04, 1.0);

    vec3 Ng = normalize(vNormal);
    vec3 V = normalize(uCam.xyz - vWorld);
    if (!gl_FrontFacing)
        Ng = -Ng;
    vec3 N = Ng;
    if ((uFlags & 4) != 0) {
        vec3 tn = texture(uTexNormal, vUV).xyz * 2.0 - 1.0;
        tn.xy *= uPBR.z;
        vec3 dp1 = dFdx(vWorld), dp2 = dFdy(vWorld);
        vec2 duv1 = dFdx(vUV), duv2 = dFdy(vUV);
        vec3 dp2p = cross(dp2, Ng), dp1p = cross(Ng, dp1);
        vec3 T = dp2p * duv1.x + dp1p * duv2.x;
        vec3 B = dp2p * duv1.y + dp1p * duv2.y;
        float inv = sqrt(max(max(dot(T, T), dot(B, B)), 1e-12));
        N = normalize(mat3(T / inv, B / inv, Ng) * tn);
    }

    vec3 albedo = base.rgb * (1.0 - metal);
    vec3 f0 = mix(vec3(0.04), base.rgb, metal);
    float NoV = clamp(dot(N, V), 0.001, 1.0);

    float ao = 1.0;
    if ((uFlags & 8) != 0)
        ao = mix(1.0, texture(uTexAO, vUV2).r, uPBR.w);
    float ssao = uCounts.w > 0.5 ? texture(uAOMap, gl_FragCoord.xy * uScreen.zw).r : 1.0;

    vec3 color = vec3(0.0);

    // Direct light.
    if (uSunDir.w > 0.5) {
        float s = cascadeShadow(vWorld, Ng, uSunDir.xyz);
        if (s > 0.0)
            color += shade(uSunDir.xyz, uSunColor.rgb * s, N, V, albedo, f0, rough);
    }
    int lights = int(uCounts.x);
    for (int i = 0; i < lights; ++i) {
        vec3 toL = uLightPos[i].xyz - vWorld;
        float d2 = dot(toL, toL);
        float range = uLightPos[i].w;
        if (d2 > range * range)
            continue;
        float dist = sqrt(d2);
        vec3 L = toL / max(dist, 1e-4);
        float fall = clamp(1.0 - pow(dist / range, 4.0), 0.0, 1.0);
        float att = fall * fall / max(d2, 0.04);
        float cosOuter = uLightDir[i].w;
        if (cosOuter > -1.5) {
            float cd = dot(-L, uLightDir[i].xyz);
            att *= smoothstep(cosOuter, uLightCol[i].w, cd);
        }
        if (att <= 0.0)
            continue;
        int slot = int(uLightMisc[i].x);
        if (slot >= 0)
            att *= spotShadow(slot, vWorld, Ng);
        color += shade(L, uLightCol[i].rgb * att, N, V, albedo, f0, rough);
    }

    // Saved and image light.
    vec3 indirect;
    vec4 live = giIndirect(vWorld, Ng, V);
    if (live.w > 0.0)
        indirect = live.rgb;
    else if ((uFlags & 32) != 0 && uGIMisc.x < 0.5)
        indirect = texture(uTexLight, vUV2).rgb * uTrans.z;
    else if (uFog2.w > 1.5)
        indirect = envColor(N, vWorld, 5.0) + uAmbient.rgb; // later capture pass: uses the first pass
    else if (uFog2.w > 0.5)
        indirect = uAmbient.rgb; // first capture pass: the sky does not reach indoor walls
    else
        indirect = envColor(N, vWorld, 5.0) * uCounts.z + uAmbient.rgb;
    vec3 R = reflect(-V, N);
    vec3 spec = uCounts.z > 0.5 ? envColor(R, vWorld, rough * 5.0) : uAmbient.rgb;
    float specOcc = clamp(pow(NoV + ao * ssao, exp2(-16.0 * rough - 1.0)) - 1.0 + ao * ssao, 0.0, 1.0);
    color += albedo * indirect * ao * ssao;
    color += spec * envBRDF(f0, rough, NoV) * specOcc;

    // Emission.
    vec3 emit = uEmit;
    if ((uFlags & 16) != 0)
        emit *= texture(uTexEmissive, vUV).rgb;
    color += emit;

    float alpha = base.a;
    if (uAlphaMode == 0 || uAlphaMode == 1)
        alpha = 1.0;

    // Glass: what is behind it blurs with roughness, tinted by the base color.
    if (uTrans.x > 0.0) {
        vec2 uv = gl_FragCoord.xy * uScreen.zw;
        vec3 viewN = mat3(uView) * N;
        uv += viewN.xy * 0.02 * (uTrans.y - 1.0);
        vec3 back = textureLod(uBackdrop, uv, rough * 6.0).rgb;
        vec3 F = envBRDF(f0, rough, NoV);
        color = mix(color, back * base.rgb * (vec3(1.0) - F) + spec * F + emit, uTrans.x);
        alpha = 1.0;
    }

    // Fog.
    float density = uFog.w;
    if (density > 0.0) {
        float dist = length(vWorld - uCam.xyz);
        float h = exp(-max(vWorld.y - uFog2.x, 0.0) * uFog2.y);
        float f = 1.0 - exp(-dist * density * h);
        color = mix(color, uFog.rgb, f);
    }

    outColor = vec4(color, alpha);
}
)GLSL";

const char* const DEPTH_VS = R"GLSL(#version 320 es
precision highp float;
layout(location = 0) in vec3 aPos;
uniform mat4 uViewProj;
uniform mat4 uModel;
void main() { gl_Position = uViewProj * uModel * vec4(aPos, 1.0); }
)GLSL";
const char* const DEPTH_FS = R"GLSL(#version 320 es
precision highp float;
void main() {}
)GLSL";
const char* const MASK_VS = R"GLSL(#version 320 es
precision highp float;
layout(location = 0) in vec3 aPos;
layout(location = 2) in vec2 aUV;
uniform mat4 uViewProj;
uniform mat4 uModel;
out vec2 vUV;
void main() { vUV = aUV; gl_Position = uViewProj * uModel * vec4(aPos, 1.0); }
)GLSL";
const char* const MASK_FS = R"GLSL(#version 320 es
precision highp float;
in vec2 vUV;
uniform sampler2D uTexBase;
uniform float uCutoff;
void main() { if (texture(uTexBase, vUV).a < uCutoff) discard; }
)GLSL";

const std::string SKY_VS = R"GLSL(#version 320 es
out vec2 vNDC;
void main() {
    vec2 p = vec2(float((gl_VertexID & 1) << 2), float((gl_VertexID & 2) << 1)) - 1.0;
    vNDC = p;
    gl_Position = vec4(p, 1.0, 1.0);
}
)GLSL";
const std::string SKY_FS = R"GLSL(#version 320 es
precision highp float;
in vec2 vNDC;
uniform mat4 uInvVP;
uniform vec3 uCamPos;
uniform sampler2D uSkyTex;
uniform float uGain;
uniform float uYaw;
uniform float uClampTo;
out vec4 outColor;
void main() {
    vec4 far = uInvVP * vec4(vNDC, 1.0, 1.0);
    vec3 d = normalize(far.xyz / far.w - uCamPos);
    float u = atan(d.x, -d.z) / 6.28318531 + 0.5 + uYaw;
    float v = 0.5 - asin(clamp(d.y, -1.0, 1.0)) / 3.14159265;
    outColor = vec4(min(textureGrad(uSkyTex, vec2(u, v), vec2(0.0), vec2(0.0)).rgb * uGain, vec3(uClampTo)), 1.0);
}
)GLSL";

const char* const SSAO_FS = R"GLSL(#version 320 es
precision highp float;
in vec2 vUV;
uniform highp sampler2D uDepth;
uniform mat4 uProjM;
uniform mat4 uInvProj;
uniform vec2 uPx;
out vec4 outColor;
vec3 viewPos(vec2 uv) {
    float z = textureLod(uDepth, uv, 0.0).r * 2.0 - 1.0;
    vec4 p = uInvProj * vec4(uv * 2.0 - 1.0, z, 1.0);
    return p.xyz / p.w;
}
float ign(vec2 p) { return fract(52.9829189 * fract(dot(p, vec2(0.06711056, 0.00583715)))); }
void main() {
    float dc = textureLod(uDepth, vUV, 0.0).r;
    if (dc >= 1.0) { outColor = vec4(1.0); return; }
    vec3 P = viewPos(vUV);
    vec3 N = normalize(cross(dFdx(P), dFdy(P)));
    const float R = 0.55;
    const int SAMPLES = 14;
    float projR = R * uProjM[1][1] * 0.5 / max(-P.z, 0.1);
    float a0 = ign(gl_FragCoord.xy) * 6.2831853;
    float sum = 0.0, w = 0.0;
    for (int i = 0; i < SAMPLES; ++i) {
        float t = (float(i) + 0.5) / float(SAMPLES);
        float a = a0 + t * 37.699;
        vec2 uv = vUV + vec2(cos(a) * uPx.x / uPx.y, sin(a)) * projR * sqrt(t);
        if (uv.x < 0.0 || uv.y < 0.0 || uv.x > 1.0 || uv.y > 1.0)
            continue;
        vec3 v = viewPos(uv) - P;
        float vv = dot(v, v);
        float f = max(R * R - vv, 0.0) / (R * R);
        sum += f * f * f * max((dot(v, N) - 0.015) / (vv + 0.004), 0.0);
        w += 1.0;
    }
    float ao = 1.0 - sum * 2.4 * R / max(w, 1.0) * 2.0;
    outColor = vec4(clamp(ao, 0.0, 1.0));
}
)GLSL";

const char* const BLUR_FS = R"GLSL(#version 320 es
precision highp float;
in vec2 vUV;
uniform highp sampler2D uAO;
uniform highp sampler2D uDepth;
uniform vec2 uDir;
out vec4 outColor;
void main() {
    float dc = textureLod(uDepth, vUV, 0.0).r;
    float sum = 0.0, wsum = 0.0;
    for (int i = -3; i <= 3; ++i) {
        vec2 uv = vUV + uDir * float(i);
        float d = textureLod(uDepth, uv, 0.0).r;
        float w = exp(-abs(d - dc) * 3000.0) * (1.0 - abs(float(i)) * 0.18);
        sum += textureLod(uAO, uv, 0.0).r * w;
        wsum += w;
    }
    outColor = vec4(sum / max(wsum, 1e-4));
}
)GLSL";

const char* const DOWN_FS = R"GLSL(#version 320 es
precision highp float;
in vec2 vUV;
uniform highp sampler2D uTex;
uniform vec2 uPx;
uniform int uFirst;
out vec4 outColor;
void main() {
    vec2 p = uPx;
    vec3 a = texture(uTex, vUV + p * vec2(-2, 2)).rgb, b = texture(uTex, vUV + p * vec2(0, 2)).rgb, c = texture(uTex, vUV + p * vec2(2, 2)).rgb;
    vec3 d = texture(uTex, vUV + p * vec2(-2, 0)).rgb, e = texture(uTex, vUV).rgb, f = texture(uTex, vUV + p * vec2(2, 0)).rgb;
    vec3 g = texture(uTex, vUV + p * vec2(-2, -2)).rgb, h = texture(uTex, vUV + p * vec2(0, -2)).rgb, i = texture(uTex, vUV + p * vec2(2, -2)).rgb;
    vec3 j = texture(uTex, vUV + p * vec2(-1, 1)).rgb, k = texture(uTex, vUV + p * vec2(1, 1)).rgb;
    vec3 l = texture(uTex, vUV + p * vec2(-1, -1)).rgb, m = texture(uTex, vUV + p * vec2(1, -1)).rgb;
    vec3 col = e * 0.125 + (a + c + g + i) * 0.03125 + (b + d + f + h) * 0.0625 + (j + k + l + m) * 0.125;
    if (uFirst != 0) {
        float lum = dot(col, vec3(0.2126, 0.7152, 0.0722));
        col *= 1.0 / (1.0 + max(lum - 8.0, 0.0) * 0.5);
    }
    outColor = vec4(max(col, vec3(0.0)), 1.0);
}
)GLSL";

const char* const UP_FS = R"GLSL(#version 320 es
precision highp float;
in vec2 vUV;
uniform highp sampler2D uTex;
uniform vec2 uPx;
out vec4 outColor;
void main() {
    vec2 p = uPx;
    vec3 c = texture(uTex, vUV).rgb * 4.0;
    c += (texture(uTex, vUV + p * vec2(-1, 0)).rgb + texture(uTex, vUV + p * vec2(1, 0)).rgb + texture(uTex, vUV + p * vec2(0, -1)).rgb + texture(uTex, vUV + p * vec2(0, 1)).rgb) * 2.0;
    c += texture(uTex, vUV + p * vec2(-1, -1)).rgb + texture(uTex, vUV + p * vec2(1, -1)).rgb + texture(uTex, vUV + p * vec2(-1, 1)).rgb + texture(uTex, vUV + p * vec2(1, 1)).rgb;
    outColor = vec4(c / 16.0, 1.0);
}
)GLSL";

// Tone mapping: the minimal AgX fit by Benjamin Wrensch.
const char* const TONEMAP_FS = R"GLSL(#version 320 es
precision highp float;
in vec2 vUV;
uniform highp sampler2D uHdr;
uniform highp sampler2D uBloom;
uniform float uExposure;
uniform float uBloomGain;
uniform float uSat;
uniform float uCon;
out vec4 outColor;
vec3 agxContrast(vec3 x) {
    vec3 x2 = x * x;
    vec3 x4 = x2 * x2;
    return 15.5 * x4 * x2 - 40.14 * x4 * x + 31.96 * x4 - 6.868 * x2 * x + 0.4298 * x2 + 0.1191 * x - 0.00232;
}
vec3 agx(vec3 c) {
    const mat3 m = mat3(0.842479062253094, 0.0423282422610123, 0.0423756549057051,
                        0.0784335999999992, 0.878468636469772, 0.0784336,
                        0.0792237451477643, 0.0791661274605434, 0.879142973793104);
    c = m * c;
    c = clamp(log2(max(c, vec3(1e-10))), -12.47393, 4.026069);
    c = (c + 12.47393) / 16.5;
    return agxContrast(c);
}
vec3 agxEnd(vec3 c) {
    const mat3 m = mat3(1.19687900512017, -0.0528968517574562, -0.0529716355144438,
                        -0.0980208811401368, 1.15190312990417, -0.0980434501171241,
                        -0.0990297440797205, -0.0989611768448433, 1.15107367264116);
    return pow(max(m * c, vec3(0.0)), vec3(2.2));
}
vec3 oetf(vec3 c) {
    return mix(c * 12.92, 1.055 * pow(max(c, vec3(1e-5)), vec3(1.0 / 2.4)) - 0.055, step(0.0031308, c));
}
void main() {
    vec3 hdr = textureLod(uHdr, vUV, 0.0).rgb;
    vec3 bloom = textureLod(uBloom, vUV, 0.0).rgb;
    vec3 c = mix(hdr, bloom, uBloomGain) * uExposure;
    c = agx(c);
    // The look step: a slight punch, then the world's own grade.
    float luma = dot(c, vec3(0.2126, 0.7152, 0.0722));
    c = pow(max(c, vec3(0.0)), vec3(1.3 * uCon));
    luma = dot(c, vec3(0.2126, 0.7152, 0.0722));
    c = luma + 1.3 * uSat * (c - luma);
    c = agxEnd(c);
    c = oetf(clamp(c, 0.0, 1.0));
    float l = dot(c, vec3(0.299, 0.587, 0.114));
    outColor = vec4(c, l);
}
)GLSL";

const char* const FXAA_FS = R"GLSL(#version 320 es
precision highp float;
in vec2 vUV;
uniform highp sampler2D uTex;
uniform vec2 uPx;
out vec4 outColor;
void main() {
    vec4 cM = textureLod(uTex, vUV, 0.0);
    float lM = cM.a;
    float lNW = textureLodOffset(uTex, vUV, 0.0, ivec2(-1, -1)).a;
    float lNE = textureLodOffset(uTex, vUV, 0.0, ivec2(1, -1)).a;
    float lSW = textureLodOffset(uTex, vUV, 0.0, ivec2(-1, 1)).a;
    float lSE = textureLodOffset(uTex, vUV, 0.0, ivec2(1, 1)).a;
    float lMin = min(lM, min(min(lNW, lNE), min(lSW, lSE)));
    float lMax = max(lM, max(max(lNW, lNE), max(lSW, lSE)));
    if (lMax - lMin < max(0.04, lMax * 0.1)) {
        outColor = vec4(cM.rgb, 1.0);
        return;
    }
    vec2 dir = vec2(-((lNW + lNE) - (lSW + lSE)), (lNW + lSW) - (lNE + lSE));
    float reduce = max((lNW + lNE + lSW + lSE) * 0.03125, 0.0078125);
    float rcp = 1.0 / (min(abs(dir.x), abs(dir.y)) + reduce);
    dir = clamp(dir * rcp, vec2(-8.0), vec2(8.0)) * uPx;
    vec3 a = 0.5 * (textureLod(uTex, vUV + dir * (1.0 / 3.0 - 0.5), 0.0).rgb + textureLod(uTex, vUV + dir * (2.0 / 3.0 - 0.5), 0.0).rgb);
    vec3 b = a * 0.5 + 0.25 * (textureLod(uTex, vUV - dir * 0.5, 0.0).rgb + textureLod(uTex, vUV + dir * 0.5, 0.0).rgb);
    float lB = dot(b, vec3(0.299, 0.587, 0.114));
    outColor = vec4((lB < lMin || lB > lMax) ? a : b, 1.0);
}
)GLSL";

const char* const FACE_DIR = R"GLSL(
vec3 faceDir(int face, vec2 uv) {
    vec2 p = uv * 2.0 - 1.0;
    if (face == 0) return normalize(vec3(1.0, -p.y, -p.x));
    if (face == 1) return normalize(vec3(-1.0, -p.y, p.x));
    if (face == 2) return normalize(vec3(p.x, 1.0, p.y));
    if (face == 3) return normalize(vec3(p.x, -1.0, -p.y));
    if (face == 4) return normalize(vec3(p.x, -p.y, 1.0));
    return normalize(vec3(-p.x, -p.y, -1.0));
}
)GLSL";

// Sky into a cube face.
const std::string BAKESKY_FS = std::string{R"GLSL(#version 320 es
precision highp float;
in vec2 vUV;
uniform highp sampler2D uSkyTex;
uniform int uFaceId;
uniform float uGain;
uniform float uYaw;
out vec4 outColor;
)GLSL"} + FACE_DIR + R"GLSL(
void main() {
    vec3 d = faceDir(uFaceId, vUV);
    float u = atan(d.x, -d.z) / 6.28318531 + 0.5 + uYaw;
    float v = 0.5 - asin(clamp(d.y, -1.0, 1.0)) / 3.14159265;
    // The sun is drawn by the real-time light, so reflections must not repeat it as a huge white disc.
    outColor = vec4(min(textureLod(uSkyTex, vec2(u, v), 3.0).rgb * uGain, vec3(6.0)), 1.0);
}
)GLSL";

// GGX importance sampled prefilter of a captured cube.
const std::string PREFILTER_FS = std::string{R"GLSL(#version 320 es
precision highp float;
in vec2 vUV;
uniform highp samplerCube uEnvCube;
uniform int uFaceId;
uniform float uRough;
uniform float uCubeSize;
out vec4 outColor;
)GLSL"} + FACE_DIR + R"GLSL(
float vdc(uint b) {
    b = (b << 16u) | (b >> 16u);
    b = ((b & 0x55555555u) << 1u) | ((b & 0xAAAAAAAAu) >> 1u);
    b = ((b & 0x33333333u) << 2u) | ((b & 0xCCCCCCCCu) >> 2u);
    b = ((b & 0x0F0F0F0Fu) << 4u) | ((b & 0xF0F0F0F0u) >> 4u);
    b = ((b & 0x00FF00FFu) << 8u) | ((b & 0xFF00FF00u) >> 8u);
    return float(b) * 2.3283064365386963e-10;
}
void main() {
    vec3 N = faceDir(uFaceId, vUV);
    if (uRough <= 0.001) {
        outColor = vec4(textureLod(uEnvCube, N, 0.0).rgb, 1.0);
        return;
    }
    vec3 up = abs(N.z) < 0.999 ? vec3(0.0, 0.0, 1.0) : vec3(1.0, 0.0, 0.0);
    vec3 T = normalize(cross(up, N));
    vec3 B = cross(N, T);
    float a = uRough * uRough;
    vec3 sum = vec3(0.0);
    float w = 0.0;
    const uint COUNT = 256u;
    float texel = 4.0 * 3.14159265 / (6.0 * uCubeSize * uCubeSize);
    for (uint i = 0u; i < COUNT; ++i) {
        vec2 xi = vec2(float(i) / float(COUNT), vdc(i));
        float phi = 6.28318531 * xi.x;
        float cosT = sqrt((1.0 - xi.y) / (1.0 + (a * a - 1.0) * xi.y));
        float sinT = sqrt(1.0 - cosT * cosT);
        vec3 H = T * (cos(phi) * sinT) + B * (sin(phi) * sinT) + N * cosT;
        vec3 L = normalize(2.0 * dot(N, H) * H - N);
        float NoL = dot(N, L);
        if (NoL > 0.0) {
            float d = (a * a - 1.0) * cosT * cosT + 1.0;
            float pdf = a * a / (3.14159265 * d * d) * 0.25 + 1e-4;
            float mip = 0.5 * log2((1.0 / (float(COUNT) * pdf)) / texel);
            sum += min(textureLod(uEnvCube, L, max(mip, 0.0)).rgb, vec3(32.0)) * NoL;
            w += NoL;
        }
    }
    outColor = vec4(sum / max(w, 1e-4), 1.0);
}
)GLSL";

} // namespace

// The C++ twin of the Frame block.
struct CRenderPipeline::SFrameUBO {
    float vp[16], view[16], proj[16];
    float cascade[3][16];
    float spot[4][16];
    float cam[4], sunDir[4], sunColor[4], ambient[4], fog[4], fog2[4], splits[4], screen[4], counts[4], clip[4];
    float lightPos[32][4], lightDir[32][4], lightCol[32][4], lightMisc[32][4];
    float probeLo[48][4], probeHi[48][4], probePos[48][4];
};

namespace {

Mat4 invertMat(const Mat4& a) {
    const auto& m = a.m;
    std::array<float, 16> inv{};
    inv[0] = m[5] * m[10] * m[15] - m[5] * m[11] * m[14] - m[9] * m[6] * m[15] + m[9] * m[7] * m[14] + m[13] * m[6] * m[11] - m[13] * m[7] * m[10];
    inv[4] = -m[4] * m[10] * m[15] + m[4] * m[11] * m[14] + m[8] * m[6] * m[15] - m[8] * m[7] * m[14] - m[12] * m[6] * m[11] + m[12] * m[7] * m[10];
    inv[8] = m[4] * m[9] * m[15] - m[4] * m[11] * m[13] - m[8] * m[5] * m[15] + m[8] * m[7] * m[13] + m[12] * m[5] * m[11] - m[12] * m[7] * m[9];
    inv[12] = -m[4] * m[9] * m[14] + m[4] * m[10] * m[13] + m[8] * m[5] * m[14] - m[8] * m[6] * m[13] - m[12] * m[5] * m[10] + m[12] * m[6] * m[9];
    inv[1] = -m[1] * m[10] * m[15] + m[1] * m[11] * m[14] + m[9] * m[2] * m[15] - m[9] * m[3] * m[14] - m[13] * m[2] * m[11] + m[13] * m[3] * m[10];
    inv[5] = m[0] * m[10] * m[15] - m[0] * m[11] * m[14] - m[8] * m[2] * m[15] + m[8] * m[3] * m[14] + m[12] * m[2] * m[11] - m[12] * m[3] * m[10];
    inv[9] = -m[0] * m[9] * m[15] + m[0] * m[11] * m[13] + m[8] * m[1] * m[15] - m[8] * m[3] * m[13] - m[12] * m[1] * m[11] + m[12] * m[3] * m[9];
    inv[13] = m[0] * m[9] * m[14] - m[0] * m[10] * m[13] - m[8] * m[1] * m[14] + m[8] * m[2] * m[13] + m[12] * m[1] * m[10] - m[12] * m[2] * m[9];
    inv[2] = m[1] * m[6] * m[15] - m[1] * m[7] * m[14] - m[5] * m[2] * m[15] + m[5] * m[3] * m[14] + m[13] * m[2] * m[7] - m[13] * m[3] * m[6];
    inv[6] = -m[0] * m[6] * m[15] + m[0] * m[7] * m[14] + m[4] * m[2] * m[15] - m[4] * m[3] * m[14] - m[12] * m[2] * m[7] + m[12] * m[3] * m[6];
    inv[10] = m[0] * m[5] * m[15] - m[0] * m[7] * m[13] - m[4] * m[1] * m[15] + m[4] * m[3] * m[13] + m[12] * m[1] * m[7] - m[12] * m[3] * m[5];
    inv[14] = -m[0] * m[5] * m[14] + m[0] * m[6] * m[13] + m[4] * m[1] * m[14] - m[4] * m[2] * m[13] - m[12] * m[1] * m[6] + m[12] * m[2] * m[5];
    inv[3] = -m[1] * m[6] * m[11] + m[1] * m[7] * m[10] + m[5] * m[2] * m[11] - m[5] * m[3] * m[10] - m[9] * m[2] * m[7] + m[9] * m[3] * m[6];
    inv[7] = m[0] * m[6] * m[11] - m[0] * m[7] * m[10] - m[4] * m[2] * m[11] + m[4] * m[3] * m[10] + m[8] * m[2] * m[7] - m[8] * m[3] * m[6];
    inv[11] = -m[0] * m[5] * m[11] + m[0] * m[7] * m[9] + m[4] * m[1] * m[11] - m[4] * m[3] * m[9] - m[8] * m[1] * m[7] + m[8] * m[3] * m[5];
    inv[15] = m[0] * m[5] * m[10] - m[0] * m[6] * m[9] - m[4] * m[1] * m[10] + m[4] * m[2] * m[9] + m[8] * m[1] * m[6] - m[8] * m[2] * m[5];
    const float DET = m[0] * inv[0] + m[1] * inv[4] + m[2] * inv[8] + m[3] * inv[12];
    Mat4 out;
    if (std::fabs(DET) < 1e-12f)
        return Mat4::identity();
    for (int i = 0; i < 16; ++i)
        out.m[i] = inv[i] / DET;
    return out;
}

Vec3 transformH(const Mat4& m, const Vec3& p) {
    const float X = m.m[0] * p.x + m.m[4] * p.y + m.m[8] * p.z + m.m[12];
    const float Y = m.m[1] * p.x + m.m[5] * p.y + m.m[9] * p.z + m.m[13];
    const float Z = m.m[2] * p.x + m.m[6] * p.y + m.m[10] * p.z + m.m[14];
    const float W = m.m[3] * p.x + m.m[7] * p.y + m.m[11] * p.z + m.m[15];
    return {X / W, Y / W, Z / W};
}

Mat4 orthoMat(float l, float r, float b, float t, float n, float f) {
    Mat4 m = Mat4::identity();
    m.m[0] = 2.f / (r - l);
    m.m[5] = 2.f / (t - b);
    m.m[10] = -2.f / (f - n);
    m.m[12] = -(r + l) / (r - l);
    m.m[13] = -(t + b) / (t - b);
    m.m[14] = -(f + n) / (f - n);
    return m;
}

void makeTarget(unsigned& fbo, unsigned& tex, GLenum internal, int w, int h, GLenum filter) {
    if (!fbo)
        glGenFramebuffers(1, &fbo);
    if (tex)
        glDeleteTextures(1, &tex);
    glGenTextures(1, &tex);
    glBindTexture(GL_TEXTURE_2D, tex);
    glTexStorage2D(GL_TEXTURE_2D, 1, internal, w, h);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, filter);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, filter);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    glBindFramebuffer(GL_FRAMEBUFFER, fbo);
    glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, tex, 0);
}

using PFNGenQueries = void (*)(GLsizei, GLuint*);
using PFNBeginQuery = void (*)(GLenum, GLuint);
using PFNEndQuery = void (*)(GLenum);
using PFNGetQueryObjectui64 = void (*)(GLuint, GLenum, unsigned long long*);
using PFNGetQueryObjectuiv = void (*)(GLuint, GLenum, GLuint*);
PFNGenQueries g_genQueries = nullptr;
PFNBeginQuery g_beginQuery = nullptr;
PFNEndQuery g_endQuery = nullptr;
PFNGetQueryObjectui64 g_queryUi64 = nullptr;
PFNGetQueryObjectuiv g_queryUi = nullptr;
constexpr GLenum TIME_ELAPSED = 0x88BF;
constexpr GLenum QUERY_RESULT = 0x8866;
constexpr GLenum QUERY_AVAILABLE = 0x8867;

} // namespace

CRenderPipeline::CRenderPipeline() = default;
CRenderPipeline::~CRenderPipeline() {
    if (m_skyWorker.joinable()) {
        m_skyWorker.request_stop();
        m_skyWorker.join();
    }
}

bool CRenderPipeline::ensureReady() {
    if (m_ready)
        return true;
    if (m_failed)
        return false;

    const std::string EXT = reinterpret_cast<const char*>(glGetString(GL_EXTENSIONS));
    GLint major = 0, minor = 0;
    glGetIntegerv(GL_MAJOR_VERSION, &major);
    glGetIntegerv(GL_MINOR_VERSION, &minor);
    if (major < 3 || (major == 3 && minor < 2) || EXT.find("GL_EXT_color_buffer_float") == std::string::npos) {
        logLine("The driver lacks OpenGL ES 3.2 or float render targets. The old renderer stays on.");
        m_failed = true;
        return false;
    }

    m_pbr = link(PBR_VS, PBR_FS, "pbr");
    m_depth = link(DEPTH_VS, DEPTH_FS, "depth");
    m_depthMask = link(MASK_VS, MASK_FS, "mask");
    m_sky = link(SKY_VS, SKY_FS, "sky");
    m_ssao = link(FULLSCREEN_VS, SSAO_FS, "ssao");
    m_blur = link(FULLSCREEN_VS, BLUR_FS, "blur");
    m_down = link(FULLSCREEN_VS, DOWN_FS, "down");
    m_up = link(FULLSCREEN_VS, UP_FS, "up");
    m_tonemap = link(FULLSCREEN_VS, TONEMAP_FS, "tonemap");
    m_fxaa = link(FULLSCREEN_VS, FXAA_FS, "fxaa");
    m_prefilter = link(FULLSCREEN_VS, PREFILTER_FS, "prefilter");
    m_bakeSky = link(FULLSCREEN_VS, BAKESKY_FS, "bakesky");
    if (!m_pbr || !m_depth || !m_depthMask || !m_sky || !m_ssao || !m_blur || !m_down || !m_up || !m_tonemap || !m_fxaa || !m_prefilter || !m_bakeSky) {
        logLine("A shader failed. The old renderer stays on.");
        m_failed = true;
        return false;
    }

    const auto U = [](unsigned p, const char* n) { return glGetUniformLocation(p, n); };
    auto& L = m_pbrLocs;
    L.model = U(m_pbr, "uModel");
    L.base = U(m_pbr, "uBase");
    L.pbr = U(m_pbr, "uPBR");
    L.emit = U(m_pbr, "uEmit");
    L.flags = U(m_pbr, "uFlags");
    L.alphaMode = U(m_pbr, "uAlphaMode");
    L.cutoff = U(m_pbr, "uCutoff");
    L.trans = U(m_pbr, "uTrans");
    const GLuint BLOCK = glGetUniformBlockIndex(m_pbr, "Frame");
    glUniformBlockBinding(m_pbr, BLOCK, 0);
    glUseProgram(m_pbr);
    const std::pair<const char*, int> UNITS[] = {
        {"uTexBase", 0}, {"uTexMR", 1}, {"uTexNormal", 2}, {"uTexAO", 3}, {"uTexEmissive", 4}, {"uTexLight", 5},
        {"uCascadeMap", 6}, {"uSpotMap", 7}, {"uAOMap", 8}, {"uEnv", 9}, {"uBackdrop", 10}};
    for (const auto& [NAME, UNIT] : UNITS)
        glUniform1i(U(m_pbr, NAME), UNIT);
    glUniform1i(U(m_pbr, "uGIIrr"), 11);
    glUniform1i(U(m_pbr, "uGIDep"), 12);
    if (const GLuint GI_BLOCK = glGetUniformBlockIndex(m_pbr, "GI"); GI_BLOCK != GL_INVALID_INDEX)
        glUniformBlockBinding(m_pbr, GI_BLOCK, 1);

    m_depthVP = U(m_depth, "uViewProj");
    m_depthModel = U(m_depth, "uModel");
    m_maskVP = U(m_depthMask, "uViewProj");
    m_maskModel = U(m_depthMask, "uModel");
    m_maskBase = U(m_depthMask, "uTexBase");
    m_maskCut = U(m_depthMask, "uCutoff");
    m_skyInvVP = U(m_sky, "uInvVP");
    m_skyCam = U(m_sky, "uCamPos");
    m_skyTex = U(m_sky, "uSkyTex");
    m_skyGain = U(m_sky, "uGain");
    m_skyYawU = U(m_sky, "uYaw");
    m_skyClampU = U(m_sky, "uClampTo");
    m_ssaoDepth = U(m_ssao, "uDepth");
    m_ssaoProj = U(m_ssao, "uProjM");
    m_ssaoInvProj = U(m_ssao, "uInvProj");
    m_ssaoPx = U(m_ssao, "uPx");
    m_blurTex = U(m_blur, "uAO");
    m_blurDepth = U(m_blur, "uDepth");
    m_blurDir = U(m_blur, "uDir");
    m_downTex = U(m_down, "uTex");
    m_downPx = U(m_down, "uPx");
    m_downFirst = U(m_down, "uFirst");
    m_upTex = U(m_up, "uTex");
    m_upPx = U(m_up, "uPx");
    m_tmHdr = U(m_tonemap, "uHdr");
    m_tmBloom = U(m_tonemap, "uBloom");
    m_tmExposure = U(m_tonemap, "uExposure");
    m_tmBloomGain = U(m_tonemap, "uBloomGain");
    m_tmSat = U(m_tonemap, "uSat");
    m_tmCon = U(m_tonemap, "uCon");
    m_fxaaTex = U(m_fxaa, "uTex");
    m_fxaaPx = U(m_fxaa, "uPx");
    m_preEnv = U(m_prefilter, "uEnvCube");
    m_preRough = U(m_prefilter, "uRough");
    m_preFace = U(m_prefilter, "uFaceId");
    m_preSize = U(m_prefilter, "uCubeSize");
    m_bakeTex = U(m_bakeSky, "uSkyTex");
    m_bakeFace = U(m_bakeSky, "uFaceId");
    m_bakeGain = U(m_bakeSky, "uGain");
    m_bakeYaw = U(m_bakeSky, "uYaw");

    {
        // An all-zero GI block: live light off.
        const std::vector<unsigned char> ZERO(256, 0);
        glGenBuffers(1, &m_giOffUBO);
        glBindBuffer(GL_UNIFORM_BUFFER, m_giOffUBO);
        glBufferData(GL_UNIFORM_BUFFER, 256, ZERO.data(), GL_STATIC_DRAW);
    }
    glGenBuffers(1, &m_ubo);
    glBindBuffer(GL_UNIFORM_BUFFER, m_ubo);
    glBufferData(GL_UNIFORM_BUFFER, sizeof(SFrameUBO), nullptr, GL_DYNAMIC_DRAW);
    glBindBuffer(GL_UNIFORM_BUFFER, 0);
    glGenVertexArrays(1, &m_vao);

    // Shadows: three sun cascades and four spot slots.
    glGenFramebuffers(1, &m_shadowFBO);
    const auto SHADOW_ARRAY = [](unsigned& tex, int size, int layers) {
        glGenTextures(1, &tex);
        glBindTexture(GL_TEXTURE_2D_ARRAY, tex);
        glTexStorage3D(GL_TEXTURE_2D_ARRAY, 1, GL_DEPTH_COMPONENT24, size, size, layers);
        glTexParameteri(GL_TEXTURE_2D_ARRAY, GL_TEXTURE_MIN_FILTER, GL_LINEAR);
        glTexParameteri(GL_TEXTURE_2D_ARRAY, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
        glTexParameteri(GL_TEXTURE_2D_ARRAY, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
        glTexParameteri(GL_TEXTURE_2D_ARRAY, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
        glTexParameteri(GL_TEXTURE_2D_ARRAY, GL_TEXTURE_COMPARE_MODE, GL_COMPARE_REF_TO_TEXTURE);
        glTexParameteri(GL_TEXTURE_2D_ARRAY, GL_TEXTURE_COMPARE_FUNC, GL_LEQUAL);
    };
    SHADOW_ARRAY(m_cascadeTex, 2048, kCascades);
    SHADOW_ARRAY(m_spotTex, 1024, kMaxSpotShadows);
    glBindTexture(GL_TEXTURE_2D_ARRAY, 0);

    // GPU timer, when the driver offers one.
    if (EXT.find("GL_EXT_disjoint_timer_query") != std::string::npos) {
        g_genQueries = reinterpret_cast<PFNGenQueries>(eglGetProcAddress("glGenQueriesEXT"));
        g_beginQuery = reinterpret_cast<PFNBeginQuery>(eglGetProcAddress("glBeginQueryEXT"));
        g_endQuery = reinterpret_cast<PFNEndQuery>(eglGetProcAddress("glEndQueryEXT"));
        g_queryUi64 = reinterpret_cast<PFNGetQueryObjectui64>(eglGetProcAddress("glGetQueryObjectui64vEXT"));
        g_queryUi = reinterpret_cast<PFNGetQueryObjectuiv>(eglGetProcAddress("glGetQueryObjectuivEXT"));
        if (g_genQueries && g_beginQuery && g_endQuery && g_queryUi64 && g_queryUi) {
            g_genQueries(4, m_query);
            m_haveTimer = true;
        }
    }

    m_ready = true;
    return true;
}

std::string CRenderPipeline::rendererName() const {
    const auto* R = reinterpret_cast<const char*>(glGetString(GL_RENDERER));
    return R ? R : "unknown";
}

void CRenderPipeline::setWorld(const SWorldEnv& env, const std::vector<SWorldLight>& lights,
                               const std::vector<SWorldProbe>& probes) {
    const bool SKY_CHANGED = env.sky != m_env.sky;
    const bool ENV_CHANGED = !(env == m_env) || probes != m_probes || !m_haveWorld;
    // A light keeps its switch state when the same world reloads.
    std::vector<SWorldLight> next = lights;
    for (auto& N : next)
        for (const auto& O : m_lights)
            if (O.name == N.name && !N.name.empty()) {
                N.on = O.on;
                N.level = O.level;
            }
    m_env = env;
    m_lights = std::move(next);
    orderLights({});
    m_probes = probes;
    if (static_cast<int>(m_probes.size()) > kMaxProbes)
        m_probes.resize(kMaxProbes);
    m_haveWorld = true;
    m_spotDirty = true;
    m_gi.setEnabled(liveLightWanted());
    m_gi.markDirty();
    // The sky file is read on the first frame, so an unused 3D room costs no memory.
    if (SKY_CHANGED)
        m_skyLoaded.clear();
    if (ENV_CHANGED) {
        m_bake = EBake::Sky;
        m_bakeFaceN = m_bakeMip = m_bakeProbe = m_bakePass = 0;
        m_stats.probesDone = 0;
        m_cascadesFresh = true;
    }
}

void CRenderPipeline::clearWorld() {
    m_haveWorld = false;
}

void CRenderPipeline::setLightOn(const std::string& name, bool on) {
    for (auto& L : m_lights)
        if (L.name == name)
            L.on = on;
    m_spotDirty = true;
}

bool CRenderPipeline::lightOn(const std::string& name) const {
    for (const auto& L : m_lights)
        if (L.name == name)
            return L.on;
    return false;
}

void CRenderPipeline::loadSky() {
    if (m_skyWorker.joinable()) {
        m_skyWorker.request_stop();
        m_skyWorker.join();
    }
    m_skyPixels.reset();
    m_skyReady.store(false);
    if (m_env.sky.empty())
        return;
    const std::string PATH = m_env.sky;
    m_skyWorker = std::jthread([this, PATH](std::stop_token) {
        auto out = std::make_unique<SSkyPixels>();
        // stb decodes both .hdr and ordinary images to linear floats.
        int w = 0, h = 0, comp = 0;
        float* PX = stbi_loadf(PATH.c_str(), &w, &h, &comp, 3);
        if (PX) {
            out->w = w;
            out->h = h;
            out->rgb.assign(PX, PX + static_cast<size_t>(w) * h * 3);
            stbi_image_free(PX);
        }
        m_skyPixels = std::move(out);
        m_skyReady.store(true, std::memory_order_release);
    });
}

void CRenderPipeline::pollSky() {
    if (!m_skyReady.load(std::memory_order_acquire))
        return;
    m_skyWorker.join();
    m_skyReady.store(false);
    if (m_skyPixels && m_skyPixels->w > 0) {
        if (m_skyTexId)
            glDeleteTextures(1, &m_skyTexId);
        glGenTextures(1, &m_skyTexId);
        glBindTexture(GL_TEXTURE_2D, m_skyTexId);
        glTexImage2D(GL_TEXTURE_2D, 0, GL_RGB16F, m_skyPixels->w, m_skyPixels->h, 0, GL_RGB, GL_FLOAT, m_skyPixels->rgb.data());
        glGenerateMipmap(GL_TEXTURE_2D);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR_MIPMAP_LINEAR);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_REPEAT);
        glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
        glBindTexture(GL_TEXTURE_2D, 0);
        m_bake = EBake::Sky;
        m_bakeFaceN = m_bakeMip = m_bakeProbe = 0;
    }
    m_skyPixels.reset();
}

void CRenderPipeline::ensureTargets(int w, int h, unsigned depthTex) {
    if (w == m_w && h == m_h && depthTex == m_depthAttached)
        return;
    m_w = w;
    m_h = h;
    m_depthAttached = depthTex;

    makeTarget(m_hdrFBO, m_hdrTex, GL_RGBA16F, w, h, GL_LINEAR);
    glFramebufferTexture2D(GL_FRAMEBUFFER, GL_DEPTH_ATTACHMENT, GL_TEXTURE_2D, depthTex, 0);
    if (glCheckFramebufferStatus(GL_FRAMEBUFFER) != GL_FRAMEBUFFER_COMPLETE)
        logLine("The HDR framebuffer is not complete.");

    makeTarget(m_ldrFBO, m_ldrTex, GL_RGBA8, w, h, GL_LINEAR);

    // Half-size backdrop with a mip chain for frosted glass.
    if (!m_backFBO)
        glGenFramebuffers(1, &m_backFBO);
    if (m_backTex)
        glDeleteTextures(1, &m_backTex);
    glGenTextures(1, &m_backTex);
    glBindTexture(GL_TEXTURE_2D, m_backTex);
    const int MIPS = 1 + static_cast<int>(std::floor(std::log2(std::max(w / 2, h / 2))));
    glTexStorage2D(GL_TEXTURE_2D, MIPS, GL_RGBA16F, w / 2, h / 2);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MIN_FILTER, GL_LINEAR_MIPMAP_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_S, GL_CLAMP_TO_EDGE);
    glTexParameteri(GL_TEXTURE_2D, GL_TEXTURE_WRAP_T, GL_CLAMP_TO_EDGE);
    glBindFramebuffer(GL_FRAMEBUFFER, m_backFBO);
    glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_2D, m_backTex, 0);

    for (int i = 0; i < 2; ++i)
        makeTarget(m_aoFBO[i], m_aoTex[i], GL_R8, std::max(w / 2, 1), std::max(h / 2, 1), GL_LINEAR);

    int bw = w, bh = h;
    for (int i = 0; i < kBloomLevels; ++i) {
        bw = std::max(bw / 2, 1);
        bh = std::max(bh / 2, 1);
        m_bloomW[i] = bw;
        m_bloomH[i] = bh;
        makeTarget(m_bloomFBO[i], m_bloomTex[i], GL_R11F_G11F_B10F, bw, bh, GL_LINEAR);
    }
    glBindTexture(GL_TEXTURE_2D, 0);
    glBindFramebuffer(GL_FRAMEBUFFER, 0);
}

void CRenderPipeline::ensureEnv() {
    const int LAYERS = 1 + static_cast<int>(m_probes.size());
    if (m_envArray && m_envLayers == LAYERS)
        return;
    if (m_envArray)
        glDeleteTextures(1, &m_envArray);
    glGenTextures(1, &m_envArray);
    glBindTexture(GL_TEXTURE_CUBE_MAP_ARRAY, m_envArray);
    glTexStorage3D(GL_TEXTURE_CUBE_MAP_ARRAY, kEnvMips, GL_RGBA16F, kEnvSize, kEnvSize, LAYERS * 6);
    glTexParameteri(GL_TEXTURE_CUBE_MAP_ARRAY, GL_TEXTURE_MIN_FILTER, GL_LINEAR_MIPMAP_LINEAR);
    glTexParameteri(GL_TEXTURE_CUBE_MAP_ARRAY, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
    glBindTexture(GL_TEXTURE_CUBE_MAP_ARRAY, 0);
    m_envLayers = LAYERS;

    if (!m_captureCube) {
        glGenTextures(1, &m_captureCube);
        glBindTexture(GL_TEXTURE_CUBE_MAP, m_captureCube);
        glTexStorage2D(GL_TEXTURE_CUBE_MAP, kEnvMips + 2, GL_RGBA16F, kEnvSize, kEnvSize);
        glTexParameteri(GL_TEXTURE_CUBE_MAP, GL_TEXTURE_MIN_FILTER, GL_LINEAR_MIPMAP_LINEAR);
        glTexParameteri(GL_TEXTURE_CUBE_MAP, GL_TEXTURE_MAG_FILTER, GL_LINEAR);
        glBindTexture(GL_TEXTURE_CUBE_MAP, 0);
        glGenRenderbuffers(1, &m_captureDepth);
        glBindRenderbuffer(GL_RENDERBUFFER, m_captureDepth);
        glRenderbufferStorage(GL_RENDERBUFFER, GL_DEPTH_COMPONENT24, kEnvSize, kEnvSize);
        glBindRenderbuffer(GL_RENDERBUFFER, 0);
        glGenFramebuffers(1, &m_bakeFBO);
    }
}

// A station has more lights than one frame can draw. The ones nearest the player win, so a switch in the room they stand in always works.
void CRenderPipeline::orderLights(const Vec3& from) {
    m_lightOrder.clear();
    for (size_t i = 0; i < m_lights.size(); ++i)
        if (m_lights[i].level > 0.002f)
            m_lightOrder.push_back(static_cast<int>(i));
    const auto DIST2 = [&](int i) {
        const Vec3 D = m_lights[i].position - from;
        return dot(D, D);
    };
    std::sort(m_lightOrder.begin(), m_lightOrder.end(), [&](int A, int B) { return DIST2(A) < DIST2(B); });
    std::array<int, kMaxSpotShadows> taken{};
    taken.fill(-1);
    int next = 0;
    for (const int INDEX : m_lightOrder)
        if (m_lights[INDEX].spot && m_lights[INDEX].shadow && next < kMaxSpotShadows)
            taken[next++] = INDEX;
    for (size_t i = 0; i < m_lights.size(); ++i) {
        int slot = -1;
        for (int s = 0; s < next; ++s)
            if (taken[s] == static_cast<int>(i))
                slot = s;
        if (m_lights[i].shadowSlot != slot) {
            m_lights[i].shadowSlot = slot;
            m_spotDirty = true;
        }
    }
}

void CRenderPipeline::fillUBO(SFrameUBO& u, const Vec3& pos, const Mat4& view, const Mat4& proj, int w, int h,
                              const std::array<float, 4>& clip, bool probes, float nearZ, float farZ) {
    (void)nearZ;
    (void)farZ;
    const Mat4 VP = proj * view;
    std::memcpy(u.vp, VP.m.data(), 64);
    std::memcpy(u.view, view.m.data(), 64);
    std::memcpy(u.proj, proj.m.data(), 64);
    for (int i = 0; i < kCascades; ++i)
        std::memcpy(u.cascade[i], m_cascadeVP[i].m.data(), 64);
    for (int i = 0; i < kMaxSpotShadows; ++i)
        std::memcpy(u.spot[i], m_spotVP[i].m.data(), 64);

    const auto SET4 = [](float* d, float a, float b, float c, float e) { d[0] = a; d[1] = b; d[2] = c; d[3] = e; };
    SET4(u.cam, pos.x, pos.y, pos.z, m_time);
    const Vec3 S = normalize(m_env.sunDir);
    SET4(u.sunDir, S.x, S.y, S.z, m_env.sunIntensity > 0.f ? 1.f : 0.f);
    SET4(u.sunColor, m_env.sunColor.x * m_env.sunIntensity, m_env.sunColor.y * m_env.sunIntensity, m_env.sunColor.z * m_env.sunIntensity, 0.f);
    SET4(u.ambient, m_env.ambient.x, m_env.ambient.y, m_env.ambient.z, m_env.skyIntensity);
    SET4(u.fog, m_env.fogColor.x, m_env.fogColor.y, m_env.fogColor.z, m_env.fogDensity);
    SET4(u.fog2, m_env.fogHeight, m_env.fogFalloff, m_env.skyYaw * PI_F / 180.f, m_capturePass);
    SET4(u.splits, m_cascadeFar[0], m_cascadeFar[1], m_cascadeFar[2], 0.f);
    SET4(u.screen, float(w), float(h), 1.f / float(w), 1.f / float(h));

    int lights = 0;
    for (const int INDEX : m_lightOrder) {
        if (lights >= kMaxLights)
            break;
        const auto& L = m_lights[INDEX];
        const float I = L.intensity * L.level;
        const Vec3 D = normalize(L.direction);
        SET4(u.lightPos[lights], L.position.x, L.position.y, L.position.z, L.range);
        SET4(u.lightDir[lights], D.x, D.y, D.z, L.spot ? std::cos(L.outerDeg * PI_F / 180.f) : -2.f);
        SET4(u.lightCol[lights], L.color.x * I, L.color.y * I, L.color.z * I, std::cos(L.innerDeg * PI_F / 180.f));
        SET4(u.lightMisc[lights], float(L.shadowSlot), 0.f, 0.f, 0.f);
        ++lights;
    }

    const int PROBES = probes ? static_cast<int>(m_probes.size()) : 0;
    for (int i = 0; i < PROBES; ++i) {
        const auto& P = m_probes[i];
        // Only a finished probe is used. Until then the sky stands in.
        const bool DONE = i < m_stats.probesDone;
        SET4(u.probeLo[i], DONE ? P.lo.x : 1e9f, DONE ? P.lo.y : 1e9f, DONE ? P.lo.z : 1e9f, float(i + 1));
        SET4(u.probeHi[i], DONE ? P.hi.x : -1e9f, DONE ? P.hi.y : -1e9f, DONE ? P.hi.z : -1e9f, 0.f);
        SET4(u.probePos[i], P.position.x, P.position.y, P.position.z, 0.f);
    }
    SET4(u.counts, float(lights), float(PROBES), m_bake == EBake::Sky || m_bake == EBake::SkyFilter ? 0.f : 1.f, 0.f);
    SET4(u.clip, clip[0], clip[1], clip[2], clip[3]);
}

void CRenderPipeline::updateCascades(const SFrame& frame) {
    // Cascade ranges in metres from the camera.
    m_cascadeFar = {5.f, 18.f, 70.f};
    const Vec3 SUN = normalize(m_env.sunDir);
    const Mat4 INV = invertMat(frame.projection * frame.view);

    float prevFar = frame.nearZ;
    for (int c = 0; c < kCascades; ++c) {
        // A sphere around this slice of the view keeps the shadow steady as the camera turns.
        const auto NDC = [&](float d) {
            const float A = (frame.farZ + frame.nearZ) / (frame.nearZ - frame.farZ);
            const float B = 2.f * frame.farZ * frame.nearZ / (frame.nearZ - frame.farZ);
            return (-A * d + B) / d;
        };
        const float Z0 = NDC(prevFar), Z1 = NDC(m_cascadeFar[c]);
        Vec3 corners[8];
        int i = 0;
        for (float z : {Z0, Z1})
            for (float y : {-1.f, 1.f})
                for (float x : {-1.f, 1.f})
                    corners[i++] = transformH(INV, Vec3{x, y, z});
        Vec3 center{};
        for (const auto& P : corners)
            center += P * 0.125f;
        float radius = 0.f;
        for (const auto& P : corners)
            radius = std::max(radius, std::sqrt(dot(P - center, P - center)));
        radius = std::ceil(radius * 8.f) / 8.f;

        const Vec3 UP = std::fabs(SUN.y) > 0.95f ? Vec3{0.f, 0.f, 1.f} : Vec3{0.f, 1.f, 0.f};
        const Mat4 BASE = Mat4::lookAt(SUN * 100.f, Vec3{0.f, 0.f, 0.f}, UP);

        // Snap to whole shadow texels so edges do not crawl.
        Vec3 ls = transformH(BASE, center);
        const float TEXEL = 2.f * radius / 2048.f;
        ls.x = std::floor(ls.x / TEXEL) * TEXEL;
        ls.y = std::floor(ls.y / TEXEL) * TEXEL;
        const Mat4 ORTHO = orthoMat(ls.x - radius, ls.x + radius, ls.y - radius, ls.y + radius, -ls.z - radius - 80.f, -ls.z + radius + 80.f);
        m_cascadeNext[c] = ORTHO * BASE;
        prevFar = m_cascadeFar[c];
    }
}

void CRenderPipeline::drawCasters(const SFrame& frame, const Mat4& vp) {
    const auto F = frustumPlanes(vp);
    glUseProgram(m_depth);
    glUniformMatrix4fv(m_depthVP, 1, GL_FALSE, vp.m.data());
    for (auto* M : frame.models)
        m_stats.drawCalls += M->drawDepth(m_depthModel, F, false, -1, -1, m_stats.triangles, /*casters=*/true);
    glUseProgram(m_depthMask);
    glUniformMatrix4fv(m_maskVP, 1, GL_FALSE, vp.m.data());
    glUniform1i(m_maskBase, 0);
    for (auto* M : frame.models)
        m_stats.drawCalls += M->drawDepth(m_maskModel, F, true, m_maskCut, 0, m_stats.triangles, /*casters=*/true);
}

void CRenderPipeline::renderShadows(const SFrame& frame) {
    glBindFramebuffer(GL_FRAMEBUFFER, m_shadowFBO);
    glDrawBuffers(0, nullptr);
    glEnable(GL_DEPTH_TEST);
    glDepthFunc(GL_LESS);
    glDepthMask(GL_TRUE);
    glDisable(GL_BLEND);
    glDisable(GL_CULL_FACE);
    glEnable(GL_POLYGON_OFFSET_FILL);
    glPolygonOffset(1.5f, 2.0f);

    const auto DRAW = [&](const Mat4& vp) { drawCasters(frame, vp); };

    if (m_env.sunIntensity > 0.f) {
        glViewport(0, 0, 2048, 2048);
        // The near cascade updates every frame; the far ones take turns.
        // A matrix changes only with its map, or the shadows would slide.
        const int OTHER = 1 + (m_cascadeCursor++ % 2);
        const int LIST[3] = {0, OTHER, 3 - OTHER};
        const int COUNT = m_cascadesFresh ? 3 : 2;
        for (int n = 0; n < COUNT; ++n) {
            const int C = LIST[n];
            m_cascadeVP[C] = m_cascadeNext[C];
            glFramebufferTextureLayer(GL_FRAMEBUFFER, GL_DEPTH_ATTACHMENT, m_cascadeTex, 0, C);
            glClear(GL_DEPTH_BUFFER_BIT);
            DRAW(m_cascadeVP[C]);
        }
        m_cascadesFresh = false;
    }

    for (const auto& L : m_lights) {
        if (L.shadowSlot < 0)
            continue;
        const int  slot = L.shadowSlot;
        const Vec3 D = normalize(L.direction);
        const Vec3 UP = std::fabs(D.y) > 0.95f ? Vec3{0.f, 0.f, 1.f} : Vec3{0.f, 1.f, 0.f};
        m_spotVP[slot] = Mat4::perspective(std::clamp(L.outerDeg * 2.f, 10.f, 170.f) * PI_F / 180.f, 1.f, 0.05f, L.range) *
            Mat4::lookAt(L.position, L.position + D, UP);
        // One spot per frame, unless the switch state just changed.
        if (m_spotDirty || (m_frameCounter % kMaxSpotShadows) == slot) {
            glViewport(0, 0, 1024, 1024);
            glFramebufferTextureLayer(GL_FRAMEBUFFER, GL_DEPTH_ATTACHMENT, m_spotTex, 0, slot);
            glClear(GL_DEPTH_BUFFER_BIT);
            DRAW(m_spotVP[slot]);
        }
    }
    m_spotDirty = false;

    glDisable(GL_POLYGON_OFFSET_FILL);
    const GLenum BUF = GL_COLOR_ATTACHMENT0;
    glBindFramebuffer(GL_FRAMEBUFFER, 0);
    glDrawBuffers(1, &BUF);
}

void CRenderPipeline::renderSSAO(const SFrame& frame) {
    const int W = std::max(frame.width / 2, 1), H = std::max(frame.height / 2, 1);
    glDisable(GL_DEPTH_TEST);
    glDisable(GL_BLEND);
    glDepthMask(GL_FALSE);
    glBindVertexArray(m_vao);
    glViewport(0, 0, W, H);

    glBindFramebuffer(GL_FRAMEBUFFER, m_aoFBO[0]);
    glUseProgram(m_ssao);
    glActiveTexture(GL_TEXTURE0);
    glBindTexture(GL_TEXTURE_2D, frame.depthTex);
    glUniform1i(m_ssaoDepth, 0);
    glUniformMatrix4fv(m_ssaoProj, 1, GL_FALSE, frame.projection.m.data());
    const Mat4 INV = invertMat(frame.projection);
    glUniformMatrix4fv(m_ssaoInvProj, 1, GL_FALSE, INV.m.data());
    glUniform2f(m_ssaoPx, 1.f / W, 1.f / H);
    glDrawArrays(GL_TRIANGLES, 0, 3);

    glUseProgram(m_blur);
    glUniform1i(m_blurTex, 0);
    glUniform1i(m_blurDepth, 1);
    glActiveTexture(GL_TEXTURE1);
    glBindTexture(GL_TEXTURE_2D, frame.depthTex);
    glActiveTexture(GL_TEXTURE0);
    glBindFramebuffer(GL_FRAMEBUFFER, m_aoFBO[1]);
    glBindTexture(GL_TEXTURE_2D, m_aoTex[0]);
    glUniform2f(m_blurDir, 1.f / W, 0.f);
    glDrawArrays(GL_TRIANGLES, 0, 3);
    glBindFramebuffer(GL_FRAMEBUFFER, m_aoFBO[0]);
    glBindTexture(GL_TEXTURE_2D, m_aoTex[1]);
    glUniform2f(m_blurDir, 0.f, 1.f / H);
    glDrawArrays(GL_TRIANGLES, 0, 3);
    glBindTexture(GL_TEXTURE_2D, 0);
    glActiveTexture(GL_TEXTURE1);
    glBindTexture(GL_TEXTURE_2D, 0);
    glActiveTexture(GL_TEXTURE0);
}

bool CRenderPipeline::liveLightWanted() const {
    const char* FORCE = std::getenv("H3D_LIVE_LIGHT");
    if (FORCE && *FORCE)
        return FORCE[0] == '1';
    return m_env.liveLight > 0.5f;
}

void CRenderPipeline::bindGlobalTextures() {
    if (m_gi.enabled())
        m_gi.bindBlock();
    else
        glBindBufferBase(GL_UNIFORM_BUFFER, 1, m_giOffUBO);
    glActiveTexture(GL_TEXTURE6);
    glBindTexture(GL_TEXTURE_2D_ARRAY, m_cascadeTex);
    glActiveTexture(GL_TEXTURE7);
    glBindTexture(GL_TEXTURE_2D_ARRAY, m_spotTex);
    glActiveTexture(GL_TEXTURE8);
    glBindTexture(GL_TEXTURE_2D, m_aoTex[0]);
    glActiveTexture(GL_TEXTURE9);
    glBindTexture(GL_TEXTURE_CUBE_MAP_ARRAY, m_envArray);
    glActiveTexture(GL_TEXTURE10);
    glBindTexture(GL_TEXTURE_2D, m_backTex);
    glActiveTexture(GL_TEXTURE0);
}

void CRenderPipeline::drawOpaque(const std::vector<CMapModel*>& models, const std::array<std::array<float, 4>, 6>& frustum) {
    glUseProgram(m_pbr);
    bindGlobalTextures();
    for (auto* M : models)
        m_stats.drawCalls += M->drawLit(m_pbrLocs, frustum, m_stats.triangles);
}

void CRenderPipeline::drawSky(const Mat4& invVP, const Vec3& pos) {
    if (!m_skyTexId)
        return;
    glUseProgram(m_sky);
    glUniformMatrix4fv(m_skyInvVP, 1, GL_FALSE, invVP.m.data());
    glUniform3f(m_skyCam, pos.x, pos.y, pos.z);
    glUniform1f(m_skyGain, m_env.skyIntensity);
    glUniform1f(m_skyYawU, m_skyAngle / 360.f);
    glUniform1f(m_skyClampU, m_skyClamp ? 6.f : 1e6f);
    glUniform1i(m_skyTex, 0);
    glActiveTexture(GL_TEXTURE0);
    glBindTexture(GL_TEXTURE_2D, m_skyTexId);
    glDepthFunc(GL_LEQUAL);
    glDepthMask(GL_FALSE);
    glEnable(GL_DEPTH_TEST);
    glBindVertexArray(m_vao);
    glDrawArrays(GL_TRIANGLES, 0, 3);
    glBindTexture(GL_TEXTURE_2D, 0);
}

void CRenderPipeline::renderBloom(int w, int h) {
    (void)h;
    glDisable(GL_DEPTH_TEST);
    glDisable(GL_BLEND);
    glDepthMask(GL_FALSE);
    glBindVertexArray(m_vao);
    glUseProgram(m_down);
    glUniform1i(m_downTex, 0);
    glActiveTexture(GL_TEXTURE0);
    unsigned src = m_hdrTex;
    float srcW = float(w), srcH = float(m_h);
    for (int i = 0; i < kBloomLevels; ++i) {
        glBindFramebuffer(GL_FRAMEBUFFER, m_bloomFBO[i]);
        glViewport(0, 0, m_bloomW[i], m_bloomH[i]);
        glBindTexture(GL_TEXTURE_2D, src);
        glUniform2f(m_downPx, 1.f / srcW, 1.f / srcH);
        glUniform1i(m_downFirst, i == 0 ? 1 : 0);
        glDrawArrays(GL_TRIANGLES, 0, 3);
        src = m_bloomTex[i];
        srcW = float(m_bloomW[i]);
        srcH = float(m_bloomH[i]);
    }
    glUseProgram(m_up);
    glUniform1i(m_upTex, 0);
    glEnable(GL_BLEND);
    glBlendFunc(GL_ONE, GL_ONE);
    for (int i = kBloomLevels - 1; i > 0; --i) {
        glBindFramebuffer(GL_FRAMEBUFFER, m_bloomFBO[i - 1]);
        glViewport(0, 0, m_bloomW[i - 1], m_bloomH[i - 1]);
        glBindTexture(GL_TEXTURE_2D, m_bloomTex[i]);
        glUniform2f(m_upPx, 1.f / m_bloomW[i], 1.f / m_bloomH[i]);
        glDrawArrays(GL_TRIANGLES, 0, 3);
    }
    glDisable(GL_BLEND);
    glBindTexture(GL_TEXTURE_2D, 0);
}

// The cache: a small header, then every mip of every cube face of every layer, as RGBA floats.
namespace {
struct SProbeCacheHeader {
    uint32_t magic = 0x4F503352;
    int32_t  size = 0, mips = 0, layers = 0;
};
} // namespace

bool CRenderPipeline::loadProbeCache() {
    if (m_probeCache.empty())
        return false;
    std::error_code ec;
    const auto CACHE_TIME = std::filesystem::last_write_time(m_probeCache, ec);
    if (ec)
        return false;
    const auto STAMP_TIME = std::filesystem::last_write_time(m_probeCacheStamp, ec);
    if (ec || CACHE_TIME < STAMP_TIME)
        return false;
    std::ifstream in(m_probeCache, std::ios::binary);
    SProbeCacheHeader H, WANT;
    WANT.size = kEnvSize;
    WANT.mips = kEnvMips;
    WANT.layers = m_envLayers;
    if (!in.read(reinterpret_cast<char*>(&H), sizeof(H)) || H.magic != WANT.magic || H.size != WANT.size || H.mips != WANT.mips || H.layers != WANT.layers)
        return false;
    std::vector<float> pixels;
    glBindTexture(GL_TEXTURE_CUBE_MAP_ARRAY, m_envArray);
    for (int mip = 0; mip < kEnvMips; ++mip) {
        const int SIZE = kEnvSize >> mip;
        pixels.resize(static_cast<size_t>(SIZE) * SIZE * 4 * m_envLayers * 6);
        if (!in.read(reinterpret_cast<char*>(pixels.data()), static_cast<std::streamsize>(pixels.size() * sizeof(float)))) {
            glBindTexture(GL_TEXTURE_CUBE_MAP_ARRAY, 0);
            return false;
        }
        glTexSubImage3D(GL_TEXTURE_CUBE_MAP_ARRAY, mip, 0, 0, 0, SIZE, SIZE, m_envLayers * 6, GL_RGBA, GL_FLOAT, pixels.data());
    }
    glBindTexture(GL_TEXTURE_CUBE_MAP_ARRAY, 0);
    return true;
}

void CRenderPipeline::saveProbeCache() {
    if (m_probeCache.empty())
        return;
    const std::string TEMP = m_probeCache + ".tmp";
    std::ofstream out(TEMP, std::ios::binary);
    SProbeCacheHeader H;
    H.size = kEnvSize;
    H.mips = kEnvMips;
    H.layers = m_envLayers;
    out.write(reinterpret_cast<const char*>(&H), sizeof(H));
    std::vector<float> pixels;
    glBindFramebuffer(GL_FRAMEBUFFER, m_bakeFBO);
    for (int mip = 0; mip < kEnvMips; ++mip) {
        const int SIZE = kEnvSize >> mip;
        pixels.resize(static_cast<size_t>(SIZE) * SIZE * 4);
        for (int face = 0; face < m_envLayers * 6; ++face) {
            glFramebufferTextureLayer(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, m_envArray, mip, face);
            glReadPixels(0, 0, SIZE, SIZE, GL_RGBA, GL_FLOAT, pixels.data());
            out.write(reinterpret_cast<const char*>(pixels.data()), static_cast<std::streamsize>(pixels.size() * sizeof(float)));
        }
    }
    out.close();
    std::error_code ec;
    if (out.good())
        std::filesystem::rename(TEMP, m_probeCache, ec);
    else
        std::filesystem::remove(TEMP, ec);
}

void CRenderPipeline::bakeStep(const SFrame& frame) {
    if (m_bake == EBake::Done || !m_skyTexId)
        return;
    // Worked out before: take it from disk and skip the minute of heavy frames.
    if (m_bake == EBake::Sky && !m_probeCacheTried) {
        m_probeCacheTried = true;
        ensureEnv();
        if (!(liveLightWanted() && !m_gi.failed()) && loadProbeCache()) {
            m_stats.probesDone = static_cast<int>(m_probes.size());
            m_bake = EBake::Done;
            m_cascadesFresh = true;
            return;
        }
    }
    // Probes must see the finished room, so they wait for every model.
    // With live light, rooms are captured once their light has settled, and never saved.
    if (m_bake == EBake::ProbeCapture && (!frame.settled || (liveLightWanted() && !m_gi.failed() && !m_gi.settled())))
        return;
    ensureEnv();

    glDisable(GL_BLEND);
    glDisable(GL_CULL_FACE);
    glBindFramebuffer(GL_FRAMEBUFFER, m_bakeFBO);

    const auto ADVANCE_FILTER = [&](int layer, EBake next) {
        // Filter all six faces of one mip, or all mips at once while building the initial probe cache.
        const int LIMIT = !m_probeCache.empty() ? kEnvMips : m_bakeMip + 1;
        glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_DEPTH_ATTACHMENT, GL_RENDERBUFFER, 0);
        glDisable(GL_DEPTH_TEST);
        glDepthMask(GL_FALSE);
        glUseProgram(m_prefilter);
        glUniform1i(m_preEnv, 0);
        glUniform1f(m_preSize, float(kEnvSize));
        glActiveTexture(GL_TEXTURE0);
        glBindTexture(GL_TEXTURE_CUBE_MAP, m_captureCube);
        glBindVertexArray(m_vao);
        while (m_bakeMip < LIMIT) {
            const int SIZE = kEnvSize >> m_bakeMip;
            glViewport(0, 0, SIZE, SIZE);
            glUniform1f(m_preRough, float(m_bakeMip) / float(kEnvMips - 1));
            for (int f = 0; f < 6; ++f) {
                glFramebufferTextureLayer(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, m_envArray, m_bakeMip, layer * 6 + f);
                glUniform1i(m_preFace, f);
                glDrawArrays(GL_TRIANGLES, 0, 3);
            }
            ++m_bakeMip;
        }
        glBindTexture(GL_TEXTURE_CUBE_MAP, 0);
        if (m_bakeMip >= kEnvMips) {
            m_bakeMip = 0;
            m_bake = next;
        }
    };

    if (m_bake == EBake::Sky) {
        // All six sky faces at once: a small and cheap draw.
        glUseProgram(m_bakeSky);
        glDisable(GL_DEPTH_TEST);
        glDepthMask(GL_FALSE);
        glUniform1i(m_bakeTex, 0);
        glUniform1f(m_bakeGain, m_env.skyIntensity);
        glUniform1f(m_bakeYaw, m_skyAngle / 360.f);
        glActiveTexture(GL_TEXTURE0);
        glBindTexture(GL_TEXTURE_2D, m_skyTexId);
        glBindVertexArray(m_vao);
        glViewport(0, 0, kEnvSize, kEnvSize);
        for (int f = 0; f < 6; ++f) {
            glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_CUBE_MAP_POSITIVE_X + f, m_captureCube, 0);
            glUniform1i(m_bakeFace, f);
            glDrawArrays(GL_TRIANGLES, 0, 3);
        }
        glBindTexture(GL_TEXTURE_2D, 0);
        glBindTexture(GL_TEXTURE_CUBE_MAP, m_captureCube);
        glGenerateMipmap(GL_TEXTURE_CUBE_MAP);
        glBindTexture(GL_TEXTURE_CUBE_MAP, 0);
        m_bake = EBake::SkyFilter;
        m_bakeFaceN = m_bakeMip = 0;
    } else if (m_bake == EBake::SkyFilter) {
        ADVANCE_FILTER(0, m_probes.empty() ? EBake::Done : EBake::ProbeCapture);
    } else if (m_bake == EBake::ProbeCapture) {
        // A probe image holds what the room looks like with sky light and direct light.
        const auto& P = m_probes[m_bakeProbe];
        static const Vec3 DIRS[6] = {{1, 0, 0}, {-1, 0, 0}, {0, 1, 0}, {0, -1, 0}, {0, 0, 1}, {0, 0, -1}};
        static const Vec3 UPS[6] = {{0, -1, 0}, {0, -1, 0}, {0, 0, 1}, {0, 0, -1}, {0, -1, 0}, {0, -1, 0}};
        const Mat4 PROJ = Mat4::perspective(PI_F / 2.f, 1.f, 0.05f, frame.farZ);

        // The player's cascades do not cover the probe, so it gets a sun map of its own.
        // Layer 0 refreshes later in this frame, because this step runs before renderShadows.
        const auto SAVED_VP = m_cascadeVP[0];
        const auto SAVED_FAR = m_cascadeFar;
        if (m_env.sunIntensity > 0.f) {
            const Vec3 SUN = normalize(m_env.sunDir);
            const Vec3 UP = std::fabs(SUN.y) > 0.95f ? Vec3{0.f, 0.f, 1.f} : Vec3{0.f, 1.f, 0.f};
            const float R = std::max(std::sqrt(dot(P.hi - P.lo, P.hi - P.lo)), 10.f);
            m_cascadeVP[0] = orthoMat(-R, R, -R, R, 1.f, 2.f * R + 80.f) * Mat4::lookAt(P.position + SUN * (R + 40.f), P.position, UP);
            m_cascadeFar = {1e6f, 1e6f, 1e6f};
            glBindFramebuffer(GL_FRAMEBUFFER, m_shadowFBO);
            glDrawBuffers(0, nullptr);
            glFramebufferTextureLayer(GL_FRAMEBUFFER, GL_DEPTH_ATTACHMENT, m_cascadeTex, 0, 0);
            glViewport(0, 0, 2048, 2048);
            glEnable(GL_DEPTH_TEST);
            glDepthFunc(GL_LESS);
            glDepthMask(GL_TRUE);
            glClear(GL_DEPTH_BUFFER_BIT);
            glEnable(GL_POLYGON_OFFSET_FILL);
            glPolygonOffset(1.5f, 2.0f);
            drawCasters(frame, m_cascadeVP[0]);
            glDisable(GL_POLYGON_OFFSET_FILL);
            const GLenum BUF = GL_COLOR_ATTACHMENT0;
            glBindFramebuffer(GL_FRAMEBUFFER, m_bakeFBO);
            glDrawBuffers(1, &BUF);
        }

        m_capturePass = float(m_bakePass + 1);
        for (int f = 0; f < 6; ++f) {
            const Mat4 VIEW = Mat4::lookAt(P.position, P.position + DIRS[f], UPS[f]);
            glFramebufferTexture2D(GL_FRAMEBUFFER, GL_COLOR_ATTACHMENT0, GL_TEXTURE_CUBE_MAP_POSITIVE_X + f, m_captureCube, 0);
            glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_DEPTH_ATTACHMENT, GL_RENDERBUFFER, m_captureDepth);
            renderExtraView(frame, P.position, VIEW, PROJ, {0.f, 0.f, 0.f, 0.f}, m_bakeFBO, kEnvSize, kEnvSize, m_bakePass > 0);
        }
        m_capturePass = 0.f;
        glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_DEPTH_ATTACHMENT, GL_RENDERBUFFER, 0);
        m_cascadeVP[0] = SAVED_VP;
        m_cascadeFar = SAVED_FAR;
        m_bakeFaceN = 0;
        glBindTexture(GL_TEXTURE_CUBE_MAP, m_captureCube);
        glGenerateMipmap(GL_TEXTURE_CUBE_MAP);
        glBindTexture(GL_TEXTURE_CUBE_MAP, 0);
        m_bake = EBake::ProbeFilter;
        ADVANCE_FILTER(m_bakeProbe + 1, EBake::ProbeCapture);
        if (m_bake == EBake::ProbeCapture) {
            m_stats.probesDone = std::max(m_stats.probesDone, m_bakeProbe + 1);
            if (++m_bakeProbe >= static_cast<int>(m_probes.size())) {
                m_bakeProbe = 0;
                // The second pass adds one bounce of the room's own light.
                if (++m_bakePass >= 2) {
                    m_bakePass = 0;
                    m_bake = EBake::Done;
                    if (!liveLightWanted())
                        saveProbeCache();
                }
            }
        }
    } else if (m_bake == EBake::ProbeFilter) {
        ADVANCE_FILTER(m_bakeProbe + 1, EBake::ProbeCapture);
        if (m_bake == EBake::ProbeCapture) {
            m_stats.probesDone = std::max(m_stats.probesDone, m_bakeProbe + 1);
            if (++m_bakeProbe >= static_cast<int>(m_probes.size())) {
                m_bakeProbe = 0;
                // The second pass adds one bounce of the room's own light.
                if (++m_bakePass >= 2) {
                    m_bakePass = 0;
                    m_bake = EBake::Done;
                    if (!liveLightWanted())
                        saveProbeCache();
                }
            }
        }
    }
    glBindFramebuffer(GL_FRAMEBUFFER, 0);
}

void CRenderPipeline::renderExtraView(const SFrame& frame, const Vec3& pos, const Mat4& view, const Mat4& proj,
                                      const std::array<float, 4>& clip, unsigned fbo, int w, int h, bool useProbes) {
    auto u = std::make_unique<SFrameUBO>();
    fillUBO(*u, pos, view, proj, w, h, clip, useProbes, frame.nearZ, frame.farZ);
    glBindBuffer(GL_UNIFORM_BUFFER, m_ubo);
    glBufferSubData(GL_UNIFORM_BUFFER, 0, sizeof(SFrameUBO), u.get());
    glBindBufferBase(GL_UNIFORM_BUFFER, 0, m_ubo);

    glBindFramebuffer(GL_FRAMEBUFFER, fbo);
    glViewport(0, 0, w, h);
    glEnable(GL_DEPTH_TEST);
    glDepthFunc(GL_LESS);
    glDepthMask(GL_TRUE);
    glDisable(GL_BLEND);
    glClearColor(0.f, 0.f, 0.f, 1.f);
    glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);
    const auto F = frustumPlanes(proj * view);
    drawOpaque(frame.models, F);
    // Probes must not hold the sun disc either, for the same reason.
    m_skyClamp = true;
    drawSky(invertMat(proj * view), pos);
    m_skyClamp = false;
    glDepthFunc(GL_LESS);
    glDepthMask(GL_TRUE);
}

namespace {
constexpr const char* PORTAL_VS = R"GLSL(#version 300 es
uniform mat4 uVP;
uniform vec3 uCenter, uRight, uUp;
out vec2 vLocal;
void main() {
    vec2 c = vec2(float(gl_VertexID & 1), float((gl_VertexID >> 1) & 1)) * 2.0 - 1.0;
    vLocal = c * 1.2;
    gl_Position = uVP * vec4(uCenter + uRight * vLocal.x + uUp * vLocal.y, 1.0);
}
)GLSL";

// A thin bright rim that drifts slowly, a soft glow outside it, and the far side within it.
constexpr const char* PORTAL_FS = R"GLSL(#version 300 es
precision highp float;
in vec2 vLocal;
uniform sampler2D uView;
uniform vec3 uColor;
uniform vec2 uScreen;
uniform float uTime, uOpen;
uniform int uHasView;
out vec4 outColor;
void main() {
    float r = length(vLocal) / max(uOpen, 0.001);
    float a = atan(vLocal.y, vLocal.x);
    float edge = 0.95 + 0.012 * sin(a * 5.0 + uTime * 1.7) + 0.007 * sin(a * 11.0 - uTime * 2.6);
    vec3 inside = uHasView == 1 ? texture(uView, gl_FragCoord.xy / uScreen).rgb
                                : uColor * (0.10 + 0.14 * (0.5 + 0.5 * sin(r * 20.0 - uTime * 2.4 + a * 2.0)));
    vec3 rim = uColor * (3.2 + 1.6 * sin(a * 3.0 - uTime * 1.3));
    vec3 body = mix(inside, rim, smoothstep(edge - 0.035, edge - 0.004, r));
    float solid = 1.0 - smoothstep(edge, edge + 0.012, r);
    vec3 glow = uColor * 0.9 * exp(-max(r - edge, 0.0) * 13.0) * (1.0 - smoothstep(1.06, 1.18, r));
    outColor = vec4(body * solid + glow * (1.0 - solid), solid);
}
)GLSL";
}

// The far side of each portal the player can see, drawn from where the player would stand on that side.
void CRenderPipeline::renderPortalViews(const SFrame& frame) {
    bool any = false;
    for (const auto& P : m_portals)
        any = any || P.hasView;
    if (!any)
        return;
    const int W = std::max(frame.width / 2, 64), H = std::max(frame.height / 2, 64);
    if (W != m_portalW || H != m_portalH) {
        m_portalW = W;
        m_portalH = H;
        for (int i = 0; i < kMaxPortalViews; ++i) {
            makeTarget(m_portalFBO[i], m_portalTex[i], GL_RGBA16F, W, H, GL_LINEAR);
            if (!m_portalDepth[i])
                glGenRenderbuffers(1, &m_portalDepth[i]);
            glBindRenderbuffer(GL_RENDERBUFFER, m_portalDepth[i]);
            glRenderbufferStorage(GL_RENDERBUFFER, GL_DEPTH_COMPONENT24, W, H);
            glFramebufferRenderbuffer(GL_FRAMEBUFFER, GL_DEPTH_ATTACHMENT, GL_RENDERBUFFER, m_portalDepth[i]);
            if (glCheckFramebufferStatus(GL_FRAMEBUFFER) != GL_FRAMEBUFFER_COMPLETE)
                logLine("A portal framebuffer is not complete.");
        }
        glBindRenderbuffer(GL_RENDERBUFFER, 0);
    }
    glDisable(GL_CULL_FACE);
    int slot = 0;
    for (size_t i = 0; i < m_portals.size() && slot < kMaxPortalViews; ++i) {
        const auto& P = m_portals[i];
        if (!P.hasView)
            continue;
        const Vec3 N = P.exitNormal;
        // Everything between the far-side eye and the far portal is cut away, including the wall it sits on.
        const std::array<float, 4> CLIP = {N.x, N.y, N.z, -dot(N, P.exitPos) - 0.012f};
        renderExtraView(frame, P.viewEye, P.view, frame.projection, CLIP, m_portalFBO[slot], W, H, true);
        const Mat4 VP = frame.projection * P.view;
        if (m_portalExtra) {
            glBindFramebuffer(GL_FRAMEBUFFER, m_portalFBO[slot]);
            m_portalExtra(VP, P.exitPos, P.exitNormal);
        }
        glBindFramebuffer(GL_FRAMEBUFFER, m_portalFBO[slot]);
        glViewport(0, 0, W, H);
        drawPortals(VP, W, H, P.exitIndex, slot);
        ++slot;
    }
}

// rendering is the view being drawn into, which cannot also be read. Those portals show their surface instead.
void CRenderPipeline::drawPortals(const Mat4& vp, int w, int h, int skip, int rendering) {
    if (m_portals.empty())
        return;
    if (!m_portalProgram) {
        m_portalProgram = link(PORTAL_VS, PORTAL_FS, "portal");
        m_uPortalVP = glGetUniformLocation(m_portalProgram, "uVP");
        m_uPortalCenter = glGetUniformLocation(m_portalProgram, "uCenter");
        m_uPortalRight = glGetUniformLocation(m_portalProgram, "uRight");
        m_uPortalUp = glGetUniformLocation(m_portalProgram, "uUp");
        m_uPortalColor = glGetUniformLocation(m_portalProgram, "uColor");
        m_uPortalTime = glGetUniformLocation(m_portalProgram, "uTime");
        m_uPortalOpen = glGetUniformLocation(m_portalProgram, "uOpen");
        m_uPortalHasView = glGetUniformLocation(m_portalProgram, "uHasView");
        m_uPortalScreen = glGetUniformLocation(m_portalProgram, "uScreen");
        m_uPortalView = glGetUniformLocation(m_portalProgram, "uView");
    }
    if (!m_portalProgram)
        return;
    glUseProgram(m_portalProgram);
    glUniformMatrix4fv(m_uPortalVP, 1, GL_FALSE, vp.m.data());
    glUniform1f(m_uPortalTime, m_time);
    glUniform2f(m_uPortalScreen, static_cast<float>(w), static_cast<float>(h));
    glUniform1i(m_uPortalView, 0);
    glActiveTexture(GL_TEXTURE0);
    glBindVertexArray(m_vao);
    glEnable(GL_DEPTH_TEST);
    glDepthFunc(GL_LEQUAL);
    glDepthMask(GL_FALSE);
    glEnable(GL_BLEND);
    glBlendFunc(GL_ONE, GL_ONE_MINUS_SRC_ALPHA);
    glEnable(GL_POLYGON_OFFSET_FILL);
    glPolygonOffset(-2.f, -8.f);
    int slot = 0;
    for (size_t i = 0; i < m_portals.size(); ++i) {
        const auto& P = m_portals[i];
        const int   THIS = P.hasView && slot < kMaxPortalViews ? slot++ : -1;
        if (static_cast<int>(i) == skip)
            continue;
        const Vec3 AT = P.pos + P.normal * 0.012f;
        glUniform3f(m_uPortalCenter, AT.x, AT.y, AT.z);
        const Vec3 R = P.right * P.halfW, U = P.up * P.halfH;
        glUniform3f(m_uPortalRight, R.x, R.y, R.z);
        glUniform3f(m_uPortalUp, U.x, U.y, U.z);
        glUniform3f(m_uPortalColor, P.color.x, P.color.y, P.color.z);
        glUniform1f(m_uPortalOpen, P.open);
        const bool VIEW = THIS >= 0 && THIS != rendering;
        glUniform1i(m_uPortalHasView, VIEW ? 1 : 0);
        glBindTexture(GL_TEXTURE_2D, VIEW ? m_portalTex[THIS] : 0);
        glDrawArrays(GL_TRIANGLE_STRIP, 0, 4);
    }
    glBindTexture(GL_TEXTURE_2D, 0);
    glDisable(GL_POLYGON_OFFSET_FILL);
    glDisable(GL_BLEND);
    glBindVertexArray(0);
    glDepthMask(GL_TRUE);
    glDepthFunc(GL_LESS);
}

void CRenderPipeline::beginGpuTimer() {
    if (!m_haveTimer)
        return;
    g_beginQuery(TIME_ELAPSED, m_query[m_queryIdx]);
}

void CRenderPipeline::endGpuTimer() {
    if (!m_haveTimer)
        return;
    g_endQuery(TIME_ELAPSED);
    m_queryIdx = (m_queryIdx + 1) % 4;
    if (m_queryPending < 3) {
        ++m_queryPending;
        return;
    }
    // The oldest query in the ring has its result by now.
    GLuint avail = 0;
    g_queryUi(m_query[m_queryIdx], QUERY_AVAILABLE, &avail);
    if (avail) {
        unsigned long long ns = 0;
        g_queryUi64(m_query[m_queryIdx], QUERY_RESULT, &ns);
        m_stats.gpuMs = m_stats.gpuMs * 0.9f + float(ns) * 1e-6f * 0.1f;
    }
}

void CRenderPipeline::renderWorld(const SFrame& frame) {
    if (!ensureReady())
        return;
    ensureTargets(frame.width, frame.height, frame.depthTex);
    if (m_skyLoaded != m_env.sky) {
        m_skyLoaded = m_env.sky;
        loadSky();
    }
    pollSky();

    m_time += frame.dt;
    m_skyAngle = m_env.skyYaw + m_time * m_env.skySpin;
    m_stats.drawCalls = 0;
    m_stats.triangles = 0;
    ++m_frameCounter;

    // Lights ease to their switch state.
    for (auto& L : m_lights) {
        const float T = L.on ? 1.f : 0.f;
        const float PREV = L.level;
        L.level += (T - L.level) * std::min(frame.dt * 12.f, 1.f);
        if (std::fabs(L.level - T) < 0.003f)
            L.level = T;
        if ((PREV > 0.002f) != (L.level > 0.002f))
            m_spotDirty = true;
    }
    orderLights(frame.cameraPos);

    beginGpuTimer();

    // The quality level follows real GPU cost, so a slow frame never stalls the desktop.
    if (m_stats.gpuMs > 12.f)
        m_slowFrames += frame.dt;
    else
        m_slowFrames = std::max(m_slowFrames - frame.dt * 0.25f, 0.f);
    if (m_slowFrames > 2.f && m_stats.quality > 0) {
        --m_stats.quality;
        m_slowFrames = 0.f;
    }

    glBindVertexArray(m_vao);

    using Clock = std::chrono::steady_clock;
    const auto T_START = Clock::now();
    auto phase = T_START;
    const auto MARK = [&](float& slot) {
        const auto NOW = Clock::now();
        slot = slot * 0.9f + std::chrono::duration<float, std::milli>(NOW - phase).count() * 0.1f;
        phase = NOW;
    };

    updateCascades(frame);
    bakeStep(frame);
    MARK(m_stats.bakeMs);
    renderShadows(frame);
    MARK(m_stats.shadowMs);
    renderPortalViews(frame);

    auto u = std::make_unique<SFrameUBO>();
    fillUBO(*u, frame.cameraPos, frame.view, frame.projection, frame.width, frame.height, {0.f, 0.f, 0.f, 0.f}, true, frame.nearZ, frame.farZ);

    const auto VP = frame.projection * frame.view;
    const auto FRUSTUM = frustumPlanes(VP);

    // Depth first: no shading work for hidden surfaces, and SSAO reads it.
    glBindFramebuffer(GL_FRAMEBUFFER, m_hdrFBO);
    glViewport(0, 0, frame.width, frame.height);
    glEnable(GL_DEPTH_TEST);
    glDepthFunc(GL_LESS);
    glDepthMask(GL_TRUE);
    glDisable(GL_BLEND);
    glDisable(GL_CULL_FACE);
    glClearColor(0.f, 0.f, 0.f, 1.f);
    glClear(GL_COLOR_BUFFER_BIT | GL_DEPTH_BUFFER_BIT);
    glColorMask(GL_FALSE, GL_FALSE, GL_FALSE, GL_FALSE);
    glUseProgram(m_depth);
    glUniformMatrix4fv(m_depthVP, 1, GL_FALSE, VP.m.data());
    for (auto* M : frame.models)
        m_stats.drawCalls += M->drawDepth(m_depthModel, FRUSTUM, false, -1, -1, m_stats.triangles, false);
    glUseProgram(m_depthMask);
    glUniformMatrix4fv(m_maskVP, 1, GL_FALSE, VP.m.data());
    glUniform1i(m_maskBase, 0);
    for (auto* M : frame.models)
        m_stats.drawCalls += M->drawDepth(m_maskModel, FRUSTUM, true, m_maskCut, 0, m_stats.triangles, false);
    glColorMask(GL_TRUE, GL_TRUE, GL_TRUE, GL_TRUE);

    MARK(m_stats.depthMs);

    const bool DO_AO = m_stats.quality >= 1;
    if (DO_AO)
        renderSSAO(frame);
    u->counts[3] = DO_AO ? 1.f : 0.f;

    glBindBuffer(GL_UNIFORM_BUFFER, m_ubo);
    glBufferSubData(GL_UNIFORM_BUFFER, 0, sizeof(SFrameUBO), u.get());
    glBindBufferBase(GL_UNIFORM_BUFFER, 0, m_ubo);

    // Live light: voxels, direct light into them, then a share of the probes.
    if (m_gi.enabled() || liveLightWanted()) {
        CLiveGI::SInputs gi;
        gi.camera = frame.cameraPos;
        gi.models = frame.models;
        gi.modelsSettled = frame.settled;
        gi.frameUBO = m_ubo;
        gi.envArray = m_envArray;
        gi.frame = static_cast<unsigned>(m_frameCounter);
        m_gi.setEnabled(liveLightWanted());
        m_gi.update(gi);
        glBindBufferBase(GL_UNIFORM_BUFFER, 0, m_ubo);
        glBindVertexArray(m_vao);
    }
    MARK(m_stats.giMs);

    // Opaque colour on top of the finished depth.
    glBindFramebuffer(GL_FRAMEBUFFER, m_hdrFBO);
    glViewport(0, 0, frame.width, frame.height);
    glEnable(GL_DEPTH_TEST);
    glDepthFunc(GL_LEQUAL);
    glDepthMask(GL_FALSE);
    glDisable(GL_BLEND);
    drawOpaque(frame.models, FRUSTUM);

    drawSky(invertMat(VP), frame.cameraPos);
    drawPortals(VP, frame.width, frame.height, -1, -1);
    glBindFramebuffer(GL_FRAMEBUFFER, m_hdrFBO);
    glDepthFunc(GL_LEQUAL);
    glDepthMask(GL_FALSE);

    // Glass sits on a blurred copy of what is behind it.
    bool glass = false;
    for (auto* M : frame.models)
        glass = glass || M->hasBlend();
    if (glass) {
        glBindFramebuffer(GL_READ_FRAMEBUFFER, m_hdrFBO);
        glBindFramebuffer(GL_DRAW_FRAMEBUFFER, m_backFBO);
        glBlitFramebuffer(0, 0, frame.width, frame.height, 0, 0, frame.width / 2, frame.height / 2, GL_COLOR_BUFFER_BIT, GL_LINEAR);
        glBindTexture(GL_TEXTURE_2D, m_backTex);
        glGenerateMipmap(GL_TEXTURE_2D);
        glBindTexture(GL_TEXTURE_2D, 0);
        glBindFramebuffer(GL_FRAMEBUFFER, m_hdrFBO);
        glViewport(0, 0, frame.width, frame.height);
        glEnable(GL_DEPTH_TEST);
        glDepthFunc(GL_LEQUAL);
        glDepthMask(GL_FALSE);
        glEnable(GL_BLEND);
        glBlendFuncSeparate(GL_SRC_ALPHA, GL_ONE_MINUS_SRC_ALPHA, GL_ONE, GL_ONE_MINUS_SRC_ALPHA);
        glUseProgram(m_pbr);
        bindGlobalTextures();
        std::vector<SBlendDraw> blend;
        for (auto* M : frame.models)
            M->collectBlend(blend, FRUSTUM, frame.cameraPos);
        std::sort(blend.begin(), blend.end(), [](const auto& A, const auto& B) { return A.dist2 > B.dist2; });
        for (const auto& B : blend) {
            B.model->drawBlendOne(m_pbrLocs, B.prim);
            ++m_stats.drawCalls;
        }
        glDisable(GL_BLEND);
    }
    glDepthFunc(GL_LESS);
    glDepthMask(GL_TRUE);
    MARK(m_stats.litMs);

    renderBloom(frame.width, frame.height);

    // Tone map to display colours, then smooth edges into the scene buffer.
    glDisable(GL_DEPTH_TEST);
    glDisable(GL_BLEND);
    glDepthMask(GL_FALSE);
    glBindVertexArray(m_vao);
    glBindFramebuffer(GL_FRAMEBUFFER, m_ldrFBO);
    glViewport(0, 0, frame.width, frame.height);
    glUseProgram(m_tonemap);
    glUniform1i(m_tmHdr, 0);
    glUniform1i(m_tmBloom, 1);
    glUniform1f(m_tmExposure, m_env.exposure);
    glUniform1f(m_tmBloomGain, m_env.bloom);
    glUniform1f(m_tmSat, m_env.saturation);
    glUniform1f(m_tmCon, m_env.contrast);
    glActiveTexture(GL_TEXTURE0);
    glBindTexture(GL_TEXTURE_2D, m_hdrTex);
    glActiveTexture(GL_TEXTURE1);
    glBindTexture(GL_TEXTURE_2D, m_bloomTex[0]);
    glDrawArrays(GL_TRIANGLES, 0, 3);

    glBindFramebuffer(GL_FRAMEBUFFER, frame.sceneFBO);
    glUseProgram(m_fxaa);
    glUniform1i(m_fxaaTex, 0);
    glUniform2f(m_fxaaPx, 1.f / frame.width, 1.f / frame.height);
    glActiveTexture(GL_TEXTURE1);
    glBindTexture(GL_TEXTURE_2D, 0);
    glActiveTexture(GL_TEXTURE0);
    glBindTexture(GL_TEXTURE_2D, m_ldrTex);
    glDrawArrays(GL_TRIANGLES, 0, 3);
    glBindTexture(GL_TEXTURE_2D, 0);

    // Leave no pipeline texture bound on the units the compositor may reuse.
    for (int unit = 1; unit <= 10; ++unit) {
        glActiveTexture(GL_TEXTURE0 + unit);
        glBindTexture(GL_TEXTURE_2D, 0);
        glBindTexture(GL_TEXTURE_2D_ARRAY, 0);
        glBindTexture(GL_TEXTURE_CUBE_MAP_ARRAY, 0);
    }
    glActiveTexture(GL_TEXTURE0);
    glBindBuffer(GL_UNIFORM_BUFFER, 0);
    glBindVertexArray(0);

    glEnable(GL_DEPTH_TEST);
    glDepthFunc(GL_LESS);
    glDepthMask(GL_TRUE);

    endGpuTimer();
    MARK(m_stats.postMs);
    const float TOTAL = std::chrono::duration<float, std::milli>(Clock::now() - T_START).count();
    m_stats.cpuMs = m_stats.cpuMs * 0.9f + TOTAL * 0.1f;
    m_stats.worstMs = std::max(m_stats.worstMs, TOTAL);
}

void CRenderPipeline::shutdown() {
    m_gi.shutdown();
    if (m_giOffUBO) {
        glDeleteBuffers(1, &m_giOffUBO);
        m_giOffUBO = 0;
    }
    if (m_skyWorker.joinable()) {
        m_skyWorker.request_stop();
        m_skyWorker.join();
    }
    const unsigned PROGRAMS[] = {m_pbr, m_depth, m_depthMask, m_sky, m_ssao, m_blur, m_down, m_up, m_tonemap, m_fxaa, m_prefilter, m_bakeSky};
    for (const auto P : PROGRAMS)
        if (P)
            glDeleteProgram(P);
    m_pbr = m_depth = m_depthMask = m_sky = m_ssao = m_blur = m_down = m_up = m_tonemap = m_fxaa = m_prefilter = m_bakeSky = 0;
    const unsigned TEX[] = {m_hdrTex, m_ldrTex, m_backTex, m_aoTex[0], m_aoTex[1], m_cascadeTex, m_spotTex, m_skyTexId, m_envArray, m_captureCube};
    for (const auto T : TEX)
        if (T)
            glDeleteTextures(1, &T);
    m_hdrTex = m_ldrTex = m_backTex = m_aoTex[0] = m_aoTex[1] = m_cascadeTex = m_spotTex = m_skyTexId = m_envArray = m_captureCube = 0;
    for (int i = 0; i < kBloomLevels; ++i)
        if (m_bloomTex[i]) {
            glDeleteTextures(1, &m_bloomTex[i]);
            m_bloomTex[i] = 0;
        }
    const unsigned FBOS[] = {m_hdrFBO, m_ldrFBO, m_backFBO, m_aoFBO[0], m_aoFBO[1], m_shadowFBO, m_bakeFBO};
    for (const auto F : FBOS)
        if (F)
            glDeleteFramebuffers(1, &F);
    m_hdrFBO = m_ldrFBO = m_backFBO = m_aoFBO[0] = m_aoFBO[1] = m_shadowFBO = m_bakeFBO = 0;
    for (int i = 0; i < kBloomLevels; ++i)
        if (m_bloomFBO[i]) {
            glDeleteFramebuffers(1, &m_bloomFBO[i]);
            m_bloomFBO[i] = 0;
        }
    if (m_captureDepth) {
        glDeleteRenderbuffers(1, &m_captureDepth);
        m_captureDepth = 0;
    }
    if (m_ubo) {
        glDeleteBuffers(1, &m_ubo);
        m_ubo = 0;
    }
    if (m_vao) {
        glDeleteVertexArrays(1, &m_vao);
        m_vao = 0;
    }
    m_w = m_h = 0;
    m_depthAttached = 0;
    m_envLayers = 0;
    m_skyLoaded.clear();
    m_ready = false;
    m_failed = false;
}

} // namespace H3D
