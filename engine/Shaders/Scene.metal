#include <metal_stdlib>
using namespace metal;

struct Vertex {
    packed_float3 position;
    packed_float3 normal;
    packed_float3 color;
};

struct Uniforms {
    float4x4 viewProjection;
    float4x4 inverseViewProjection;
    float4x4 lightViewProjection;
    float4 eye;
    float4 sun;
};

struct SceneOut {
    float4 position [[position]];
    float3 world;
    float3 normal;
    float3 color;
    float4 light;
};

vertex float4 shadow_vertex(uint id [[vertex_id]], const device Vertex *v [[buffer(0)]],
                            constant Uniforms &u [[buffer(1)]]) {
    return u.lightViewProjection * float4(float3(v[id].position), 1);
}

vertex SceneOut scene_vertex(uint id [[vertex_id]], const device Vertex *v [[buffer(0)]],
                             constant Uniforms &u [[buffer(1)]]) {
    SceneOut o;
    o.world = float3(v[id].position);
    o.normal = float3(v[id].normal);
    o.color = float3(v[id].color);
    o.position = u.viewProjection * float4(o.world, 1);
    o.light = u.lightViewProjection * float4(o.world + o.normal * 0.08, 1);
    return o;
}

static float3 sky_color(float3 direction, float3 sun) {
    float up = saturate(direction.y);
    float3 sky = mix(float3(0.62, 0.74, 0.86), float3(0.12, 0.30, 0.66), pow(up, 0.55));
    float glow = saturate(dot(direction, sun));
    return sky + float3(1.0, 0.75, 0.45) * (pow(glow, 8.0) * 0.18 + pow(glow, 600.0) * 3.0);
}

static float3 tone_map(float3 c) {
    return saturate((c * (2.51 * c + 0.03)) / (c * (2.43 * c + 0.59) + 0.14));
}

fragment float4 scene_fragment(SceneOut in [[stage_in]], constant Uniforms &u [[buffer(1)]],
                               depth2d<float> shadow [[texture(0)]]) {
    constexpr sampler compare(filter::linear, address::clamp_to_edge, compare_func::less_equal);
    float3 n = normalize(in.normal);
    float3 sun = u.sun.xyz;
    float3 p = in.light.xyz / in.light.w;
    float2 uv = float2(p.x * 0.5 + 0.5, 0.5 - p.y * 0.5);
    float lit = 1;
    if (all(uv >= 0) && all(uv <= 1)) {
        lit = 0;
        float texel = 1.0 / shadow.get_width();
        for (int x = -1; x <= 1; x++) {
            for (int y = -1; y <= 1; y++) {
                lit += shadow.sample_compare(compare, uv + float2(x, y) * texel, p.z - 0.0015);
            }
        }
        lit /= 9;
    }
    float3 view = normalize(u.eye.xyz - in.world);
    float diffuse = saturate(dot(n, sun)) * lit;
    float3 ambient = mix(float3(0.16, 0.13, 0.10), float3(0.32, 0.45, 0.68), n.y * 0.5 + 0.5);
    float rim = pow(1 - saturate(dot(n, view)), 3.0) * 0.25;
    float3 color = in.color * (float3(1.9, 1.65, 1.3) * diffuse + ambient) + rim * in.color;
    float distance = length(u.eye.xyz - in.world);
    float fog = 1 - exp(-distance * 0.0045);
    color = mix(color, sky_color(-view * float3(1, 0, 1), sun), fog);
    return float4(tone_map(color), 1);
}

struct SkyOut {
    float4 position [[position]];
    float2 ndc;
};

vertex SkyOut sky_vertex(uint id [[vertex_id]]) {
    float2 p = float2((id << 1) & 2, id & 2) * 2 - 1;
    return { float4(p, 1, 1), p };
}

fragment float4 sky_fragment(SkyOut in [[stage_in]], constant Uniforms &u [[buffer(1)]]) {
    float4 far = u.inverseViewProjection * float4(in.ndc, 1, 1);
    float3 direction = normalize(far.xyz / far.w - u.eye.xyz);
    return float4(tone_map(sky_color(direction, u.sun.xyz)), 1);
}
