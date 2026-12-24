#include <metal_stdlib>
using namespace metal;

// Layouts shared with core/ (see noolume_core.h).
struct Uniforms {
    float4x4 viewProjection, current, previous, inverse, shadowNear, shadowFar;
    float4 eye, previousEye, sun, screen, player, detail;
};
struct Ground { packed_float3 position; packed_char4 normal; packed_uchar4 cover; };
struct Blade { packed_float3 position; packed_uchar4 shape; packed_uchar4 tone; };
struct Vertex { packed_float3 position; packed_float3 normal; packed_uchar4 color; packed_uchar4 extra; };
struct Prop { float4 r0, r1, r2, info; };
struct GrassParams { float width, segments, reach, count; };

struct Surface {
    float4 color [[color(0)]];
    float2 motion [[color(1)]];
};

constexpr sampler tiled(filter::linear, mip_filter::linear, address::repeat);
constexpr sampler aniso(filter::linear, mip_filter::linear, address::repeat, max_anisotropy(4));
constexpr sampler around(filter::linear, address::clamp_to_zero);
constexpr sampler compare(filter::linear, address::clamp_to_edge, compare_func::less_equal);

// ---------------------------------------------------------------- shared

static float2 motion_of(float4 current, float4 previous) {
    return previous.xy / previous.w - current.xy / current.w;
}

constexpr sampler panorama(filter::linear, mip_filter::linear, s_address::repeat, t_address::clamp_to_edge);

// The panorama holds the upper half of the sky: azimuth, then the square root
// of the height, which spends its texels near the horizon.
static float2 sky_uv(float3 d) {
    return float2(atan2(d.z, d.x) / 6.2831853 + 0.5, sqrt(saturate(d.y)));
}

static float3 sky_at(float3 d, texture2d<float> sky, float lod) {
    return sky.sample(panorama, sky_uv(normalize(d)), level(lod)).rgb;
}

// Aerial perspective: blue is scattered first, so that far ridges turn blue
// plane after plane, and the haze takes the colour of the sky behind them.
static float3 apply_fog(float3 color, float3 world, constant Uniforms &u, texture2d<float> sky) {
    float3 v = world - u.eye.xyz;
    float distance = length(v);
    if (distance <= 25.0) { return color; }   // nothing of the air shows yet
    float3 d = v / max(distance, 1e-3);
    float low = exp(-max(world.y, 0.0) / 55.0);
    float depth = max(distance - 25.0, 0.0) * (0.00022 + 0.00050 * low);
    float3 through = exp(-depth * float3(0.72, 0.98, 1.38));
    float3 haze = sky_at(float3(d.x, 0.03 + max(d.y, 0.0) * 0.3, d.z), sky, 4.0);
    haze = mix(haze, float3(0.28, 0.44, 0.76), 0.30 * (1.0 - smoothstep(900.0, 3500.0, distance)));
    haze += float3(0.55, 0.36, 0.18) * pow(saturate(dot(d, u.sun.xyz)), 8.0) * 0.5;
    return color * through + haze * (1.0 - through);
}

// Colour of the grass seen from afar: the ground and the last blades share it,
// so the end of the sown area does not show as a band.
static float3 meadow_color(float2 p, float dry, float distance, texture2d<float> noise) {
    float4 mid = noise.sample(tiled, p / 13.0);
    float4 patch = noise.sample(tiled, p / 41.0 + 0.19);
    float4 grain = noise.sample(tiled, p / 1.9);
    float3 c = mix(float3(0.125, 0.245, 0.036), float3(0.350, 0.260, 0.072), dry);
    c *= 0.68 + mid.r * 0.50 + (grain.g - 0.5) * 0.45;
    c = mix(c, float3(0.075, 0.180, 0.040), smoothstep(0.55, 0.75, patch.r) * 0.75);
    c = mix(c, float3(0.330, 0.360, 0.060), smoothstep(0.56, 0.72, patch.g) * 0.55);
    // Drifts of small flowers, too far to be modelled.
    float drift = smoothstep(0.62, 0.74, noise.sample(tiled, p / 67.0 + 0.53).g);
    float dot_ = smoothstep(0.70, 0.80, noise.sample(tiled, p / 5.3).b) * drift * smoothstep(20.0, 40.0, distance);
    float3 petal = patch.b > 0.5 ? float3(0.80, 0.78, 0.66) : float3(0.85, 0.60, 0.05);
    float3 grown = mix(c, petal, dot_ * 0.6);
    return mix(float3(dot(grown, float3(0.2126, 0.7152, 0.0722))), grown, 0.78);
}

// Contact occlusion (r) and trodden paths (g) around the player, see core/contact.rs.
static float2 contact_at(float2 p, float4 rect, texture2d<float> map) {
    return map.sample(around, (p - rect.xy) * rect.z, level(0)).rg;
}

// Interleaved gradient noise: the pattern of level of detail hand-overs.
static float dither(float2 pixel) {
    return fract(52.9829189 * fract(dot(pixel, float2(0.06711056, 0.00583715))));
}

// Negative fade keeps the complement of the same pattern, so the two levels
// of a hand-over always cover each pixel once.
static bool faded(float fade, float2 pixel) {
    float d = dither(pixel);
    return fade >= 0.0 ? d >= fade : d < -fade;
}

static float cell_random(float2 c) {
    return fract(sin(dot(c, float2(127.1, 311.7))) * 43758.5453);
}

static float cloud_shade(float3 world, constant Uniforms &u, texture2d<float> noise) {
    float2 p = (world.xz + u.sun.xz * (120.0 - world.y)) / 310.0 + u.eye.w * float2(0.0045, 0.0017);
    float c = noise.sample(tiled, p, level(0)).r * 0.7 + noise.sample(tiled, p * 2.7, level(0)).g * 0.3;
    return 1.0 - smoothstep(0.50, 0.70, c) * 0.55;
}

static float shadow_at(float3 world, float3 n, constant Uniforms &u,
                       depth2d<float> near, depth2d<float> far) {
    float4 p = u.shadowNear * float4(world + n * 0.07, 1);
    // The map is a quarter wider than what it shows and centred near the
    // focus, not on it (`core/src/game.rs`): the fade stays around the focus.
    float edge = max(abs(p.x - u.detail.y), abs(p.y - u.detail.z)) * 1.25;
    float out = p.z < 1.0 ? smoothstep(0.72, 0.96, edge) : 1.0;
    float lit = 1.0;
    if (out < 1.0) {
        float2 uv = float2(p.x * 0.5 + 0.5, 0.5 - p.y * 0.5);
        float texel = 1.0 / near.get_width();
        lit = near.sample_compare(compare, uv, p.z - 0.00025) * 2.0;
        lit += near.sample_compare(compare, uv + float2(1.4, 0.5) * texel, p.z - 0.00025);
        lit += near.sample_compare(compare, uv + float2(-1.4, -0.5) * texel, p.z - 0.00025);
        lit += near.sample_compare(compare, uv + float2(-0.5, 1.4) * texel, p.z - 0.00025);
        lit += near.sample_compare(compare, uv + float2(0.5, -1.4) * texel, p.z - 0.00025);
        lit /= 6.0;
    }
    // One cascade melts into the next, and the last one into full light.
    if (out > 0.0) {
        float4 q = u.shadowFar * float4(world + n * 0.5, 1);
        float reach = max(abs(q.x), abs(q.y));
        float behind = 1.0;
        if (reach < 1.0 && q.z < 1.0) {
            float2 uv = float2(q.x * 0.5 + 0.5, 0.5 - q.y * 0.5);
            behind = mix(far.sample_compare(compare, uv, q.z - 0.0008), 1.0, smoothstep(0.75, 1.0, reach));
        }
        lit = mix(lit, behind, out);
    }
    return lit;
}

// Bounced sun (rgb) and share of the sky seen (a). `area`: anchor of the
// village in x, z, its half extent, its height. Outside: open field.
static float4 indirect(float3 world, float3 n, texture3d<float> volume, float4 area) {
    constexpr sampler smooth_(filter::linear, address::clamp_to_edge);
    float4 open = float4(0.11, 0.105, 0.05, 1.0);
    if (area.z <= 0.0) { return open; }
    float3 at = world + n * 0.45;
    float3 uvw = float3((at.x - area.x) / (2.0 * area.z) + 0.5, (at.y - area.w) / 8.0,
                        (at.z - area.y) / (2.0 * area.z) + 0.5);
    float edge = max(abs(uvw.x - 0.5), abs(uvw.z - 0.5));
    float inside = (1.0 - smoothstep(0.42, 0.49, edge)) * (1.0 - smoothstep(0.85, 1.0, uvw.y));
    if (inside <= 0.0) { return open; }
    float4 probe = volume.sample(smooth_, uvw, level(0));
    float4 baked = float4(probe.rgb * probe.rgb * 4.2, pow(saturate(probe.a / 0.92), 1.6));
    return mix(open, baked, inside);
}

static float3 ambient_light(float3 n, float4 gi) {
    float3 sky = float3(0.40, 0.55, 0.90) * (0.62 + 0.55 * n.y) * gi.a;
    float3 ground = gi.rgb * (1.0 - 0.35 * n.y);
    return sky * 0.80 + ground * 1.15 + float3(0.035, 0.032, 0.030);
}

static float3 indoor_light(float3 albedo, float3 n, float ao, float lamp) {
    float3 day = float3(0.56, 0.50, 0.45) * (0.82 + 0.18 * n.y);
    return albedo * (day * ao + float3(1.55, 1.02, 0.58) * lamp * mix(0.35, 1.0, ao));
}

static float3 light_in(float3 albedo, float3 n, float lit, float ao, float4 gi, constant Uniforms &u) {
    float wrap = saturate((dot(n, u.sun.xyz) + 0.12) / 1.12);
    return albedo * (float3(3.75, 3.00, 2.00) * wrap * lit + ambient_light(n, gi) * ao);
}

static float3 light(float3 albedo, float3 n, float lit, float ao, constant Uniforms &u) {
    return light_in(albedo, n, lit, ao, float4(0.11, 0.105, 0.05, 1.0), u);
}

// Linear, unclamped: the tone curve comes after MetalFX.
static float4 finish(float3 color, float3 world, constant Uniforms &u, texture2d<float> sky) {
    return float4(apply_fog(color, world, u, sky) * u.sun.w, 1);
}

// Slow large gusts that travel across the land, plus a local flutter.
static float2 wind_at(float2 p, float time, float phase, float strength, texture2d<float> noise) {
    const float2 direction = float2(0.86, 0.51);
    float gust = noise.sample(tiled, (p - direction * time * 5.5) / 46.0, level(0)).r;
    float wave = noise.sample(tiled, (p - direction * time * 3.2) / 13.0, level(0)).g;
    float push = 0.10 + smoothstep(0.35, 0.75, gust) * 0.55 + (wave - 0.5) * 0.45;
    float flutter = sin(time * 3.7 + phase * 6.283 + dot(p, direction) * 1.9) * 0.07;
    return (direction * (push + flutter) + float2(-direction.y, direction.x) * flutter * 0.8) * strength;
}

// ---------------------------------------------------------------- ground

struct GroundOut {
    float4 position [[position]];
    float3 world;
    float3 normal;
    float4 cover;
    float4 current;
    float4 previous;
};

vertex GroundOut ground_vertex(uint id [[vertex_id]], const device Ground *v [[buffer(0)]],
                               constant Uniforms &u [[buffer(1)]]) {
    GroundOut o;
    o.world = float3(v[id].position);
    o.normal = float3(char3(v[id].normal[0], v[id].normal[1], v[id].normal[2])) / 127.0;
    o.cover = float4(uchar4(v[id].cover)) / 255.0;
    o.position = u.viewProjection * float4(o.world, 1);
    o.current = u.current * float4(o.world, 1);
    o.previous = u.previous * float4(o.world, 1);
    return o;
}

fragment Surface ground_fragment(GroundOut in [[stage_in]], constant Uniforms &u [[buffer(1)]],
                                 depth2d<float> near [[texture(0)]], depth2d<float> far [[texture(1)]],
                                 texture2d<float> noise [[texture(2)]], texture2d<float> contacts [[texture(3)]],
                                 constant float4 &rect [[buffer(2)]], constant float4 &area [[buffer(5)]],
                                 texture2d<float> sky [[texture(7)]], texture3d<float> volume [[texture(9)]]) {
    float3 n = normalize(in.normal);
    float2 p = in.world.xz;
    float2 contact = contact_at(p, rect, contacts);
    float distance = length(in.world - u.eye.xyz);
    float4 broad = noise.sample(tiled, p / 97.0);
    float4 mid = noise.sample(tiled, p / 13.0);
    float4 fine = noise.sample(tiled, p / 2.3);
    float4 grain = noise.sample(tiled, p / 0.55);

    float dry = saturate(in.cover.y + (broad.g - 0.5) * 0.9);
    float3 soil = mix(float3(0.070, 0.140, 0.022), float3(0.220, 0.160, 0.048), dry);
    // Short growth between the tufts.
    soil *= 0.55 + fine.b * 0.6 + grain.g * 0.45;
    // Fallen blades and thatch: thin crossed streaks, close to the eye only.
    float close = 1.0 - smoothstep(6.0, 18.0, distance);
    float straw = 0.0;
    if (close > 0.0) {
        straw = max(smoothstep(0.62, 0.80, noise.sample(tiled, float2(p.x + p.y, (p.x - p.y) * 9.0) / 5.0, level(1)).b),
                    smoothstep(0.64, 0.80, noise.sample(tiled, float2((p.x - p.y) * 0.8 + p.y, p.x * 8.0) / 4.3 + 0.31, level(1)).b));
    }
    soil = mix(soil * (1.0 - 0.25 * close), mix(float3(0.16, 0.30, 0.04), float3(0.42, 0.30, 0.09), dry), straw * close * 0.7);
    // Under the tufts the ground already has the colour of the meadow, more so
    // with distance, so the end of the blades does not show.
    float3 meadow = meadow_color(p, dry, distance, noise);
    float3 albedo = mix(mix(soil, meadow * 0.62, 0.45), meadow, smoothstep(8.0, 42.0, distance));
    if (close > 0.0) {
        // Clover carpets, bare crumbs of earth, fallen petals.
        float clover = smoothstep(0.55, 0.68, noise.sample(tiled, p / 7.3 + 0.61).r);
        float2 c = float2(p.x * 0.80 - p.y * 0.60, p.x * 0.60 + p.y * 0.80) / 0.11
            + (noise.sample(tiled, p / 0.9).rg - 0.5) * 2.2;
        float2 id = floor(c);
        float r = cell_random(id);
        float2 q = fract(c) - 0.5 - (float2(r, fract(r * 9.7)) - 0.5) * 0.45;
        float lobes = 0.30 + 0.13 * cos(atan2(q.y, q.x) * 3.0 + r * 40.0);
        float leaf = (1.0 - smoothstep(lobes - 0.10, lobes + 0.05, length(q))) * step(0.35, fract(r * 3.1));
        albedo = mix(albedo, float3(0.070, 0.200, 0.040) * (0.8 + r * 0.6), leaf * clover * close * 0.7);
        float earth = smoothstep(0.60, 0.74, noise.sample(tiled, p / 4.1 + 0.27).g);
        albedo = mix(albedo, float3(0.165, 0.100, 0.050) * (0.6 + grain.a * 0.8), earth * close * 0.75);
        float petal = step(0.993, fract(r * 5.3)) * leaf * close;
        albedo = mix(albedo, fract(r * 31.0) > 0.5 ? float3(0.90, 0.62, 0.66) : float3(0.92, 0.88, 0.70), petal);
    }
    float3 forest = mix(float3(0.060, 0.050, 0.022), float3(0.075, 0.125, 0.030), smoothstep(0.4, 0.65, mid.g));
    forest = mix(forest, float3(0.170, 0.085, 0.030), smoothstep(0.66, 0.80, fine.r));
    albedo = mix(albedo, forest, in.cover.x * 0.85);
    float3 sand = float3(0.36, 0.27, 0.15) * (0.6 + grain.a * 0.55 + fine.r * 0.35);
    float pebble = smoothstep(0.62, 0.74, grain.b);
    sand = mix(sand, float3(0.23, 0.21, 0.19), pebble * 0.8);
    float beach = smoothstep(0.25, 0.75, in.cover.z + (fine.g - 0.5) * 0.9 + (mid.r - 0.5) * 0.6);
    albedo = mix(albedo, mix(sand, soil, smoothstep(0.55, 0.75, mid.b) * 0.7), beach);
    // Bare rock with strata on steep slopes.
    float steep = smoothstep(0.20, 0.36, 1.0 - n.y + (mid.b - 0.5) * 0.14);
    float strata = noise.sample(tiled, float2(in.world.y / 9.0, (p.x + p.y) / 140.0)).g;
    float3 rock = mix(float3(0.135, 0.125, 0.135), float3(0.33, 0.29, 0.25), strata) * (0.7 + mid.r * 0.6);
    albedo = mix(albedo, rock, steep);
    float snow = smoothstep(0.35, 0.65, in.cover.w + (mid.r - 0.5) * 0.5) * (1.0 - steep * 0.7);
    albedo = mix(albedo, float3(0.66, 0.70, 0.84), snow);

    // Far away: a patchwork of fields and woods, so that the hills do not
    // read as one pale sheet.
    float far_land = smoothstep(55.0, 130.0, distance) * (1.0 - steep) * (1.0 - snow) * (1.0 - beach);
    if (far_land > 0.0) {
        float2 field = noise.sample(tiled, p / 310.0 + 0.17).rg;
        albedo *= mix(float3(1.0), mix(float3(0.78, 0.96, 0.80), float3(1.35, 1.10, 0.66), smoothstep(0.38, 0.62, field.x)), far_land);
        float wood = smoothstep(0.50, 0.58, noise.sample(tiled, p / 173.0 + 0.43).b + (field.y - 0.5) * 0.3);
        float crowns = noise.sample(tiled, p / 21.0).a;
        albedo = mix(albedo, float3(0.030, 0.075, 0.032) * (0.45 + crowns * 1.5), wood * far_land * 0.9);
    }

    // Trodden earth with flat stones, and a ragged grassy edge.
    float path = smoothstep(0.12, 0.62, contact.y + (fine.r - 0.5) * 0.45);
    float2 cobble = float2(0);
    if (path > 0.0) {
        float3 earth = float3(0.290, 0.195, 0.105) * (0.70 + mid.g * 0.35 + grain.a * 0.3);
        float2 c = p / 0.27 + (noise.sample(tiled, p / 1.3).rg - 0.5) * 0.8;
        float2 base = floor(c);
        float first = 9.0, second = 9.0, r = 0.0;
        float2 away = float2(0);
        for (int j = -1; j <= 1; j++) {
            for (int i = -1; i <= 1; i++) {
                float2 id = base + float2(i, j);
                float h = cell_random(id);
                float2 d = c - id - 0.15 - 0.7 * float2(h, fract(h * 13.7));
                float l = length(d);
                if (l < first) { second = first; first = l; r = h; away = d; }
                else if (l < second) { second = l; }
            }
        }
        float stone = smoothstep(0.04, 0.16, second - first) * step(0.12, fract(r * 3.3))
            * (1.0 - smoothstep(25.0, 45.0, distance));
        float3 rock = mix(float3(0.34, 0.27, 0.19), float3(0.27, 0.25, 0.25), fract(r * 7.0));
        rock = mix(rock, float3(0.36, 0.23, 0.19), step(0.82, fract(r * 11.0)));
        float3 joint = mix(earth * 0.65, float3(0.060, 0.120, 0.025), smoothstep(0.45, 0.65, fine.g));
        earth = mix(joint, rock * (0.80 + grain.a * 0.3 + fine.b * 0.2), stone);
        cobble = away * smoothstep(0.18, 0.55, first) * stone * path;
        albedo = mix(albedo, earth, path);
    }

    float wet = 1.0 - smoothstep(0.02, 0.28, in.world.y);
    albedo *= 1.0 - wet * 0.45;

    // Gullies and ledges on far rock, where the mesh is too coarse to show them.
    float massif = steep * smoothstep(120.0, 300.0, distance);
    if (massif > 0.0) {
        float2 a = noise.sample(tiled, float2(p.x + p.y * 0.3, in.world.y * 3.0) / 190.0).rg;
        float2 b = noise.sample(tiled, float2(p.y - p.x * 0.4, in.world.y * 2.0) / 61.0).gb;
        albedo *= 1.0 + massif * ((a.x - 0.5) * 0.55 + (b.x - 0.5) * 0.25);
        n = normalize(n + float3(a.y - 0.5, 0, b.y - 0.5) * massif * 0.8);
    }
    float2 bump = (fine.rg - 0.5) * 0.7 + (grain.rg - 0.5) * 0.5 * (1.0 - smoothstep(10.0, 30.0, distance));
    bump += (mid.gb - 0.5) * (0.3 + steep);
    bump = mix(bump, cobble * 1.4, path * 0.8);
    float3 bumped = normalize(n + float3(bump.x, 0, bump.y));
    float lit = shadow_at(in.world, n, u, near, far) * cloud_shade(in.world, u, noise);
    float ao = (1.0 - (1.0 - smoothstep(20.0, 60.0, distance)) * 0.22) * (1.0 - contact.x * 0.68);
    float3 color = light_in(albedo, bumped, lit * (1.0 - contact.x * 0.45), ao,
                            indirect(in.world, n, volume, area), u);

    Surface s;
    s.color = finish(color, in.world, u, sky);
    s.motion = motion_of(in.current, in.previous);
    return s;
}

vertex float4 ground_shadow_vertex(uint id [[vertex_id]], const device Ground *v [[buffer(0)]],
                                   constant float4x4 &light [[buffer(1)]]) {
    return light * float4(float3(v[id].position), 1);
}

// ---------------------------------------------------------------- grass

struct GrassOut {
    float4 position [[position]];
    float3 world;
    float3 normal;
    float3 color;
    float2 shade;    // height along the blade, ambient occlusion
    float4 current;
    float4 previous;
};

static float3 bezier(float3 a, float3 b, float3 c, float t) {
    return mix(mix(a, b, t), mix(b, c, t), t);
}

vertex GrassOut grass_vertex(uint id [[vertex_id]], uint instance [[instance_id]],
                             const device Blade *blades [[buffer(0)]],
                             constant Uniforms &u [[buffer(1)]],
                             constant GrassParams &g [[buffer(2)]],
                             texture2d<float> noise [[texture(2)]], texture2d<float> contacts [[texture(3)]],
                             constant float4 &rect [[buffer(3)]]) {
    Blade blade = blades[instance];
    float3 root = float3(blade.position);
    float4 shape = float4(uchar4(blade.shape)) / 255.0;
    float4 tone = float4(uchar4(blade.tone)) / 255.0;
    uint kind = blade.shape[3];
    float yaw = shape.x * 6.2831853;
    float phase = tone.w;

    float distance = length(root.xz - u.eye.xz);
    float height = shape.y * 1.2;
    height *= 1.0 - smoothstep(g.reach * 0.55, g.reach * 0.96, distance);
    // The last blades of the drawn prefix grow in instead of popping.
    height *= 0.45 + 0.55 * saturate((g.count - float(instance)) / (g.count * 0.12 + 1.0));

    // Meadow and short lawn alternate; nothing tall on a path or against a wall.
    float2 contact = contact_at(root.xz, rect, contacts);
    float stature = noise.sample(tiled, root.xz / 9.0 + 0.13, level(0)).g;
    float broad = noise.sample(tiled, root.xz / 31.0 + 0.71, level(0)).r;
    height *= mix(0.40, 1.40, smoothstep(0.30, 0.68, stature)) * (0.8 + 0.4 * broad);
    height *= 1.0 - smoothstep(0.08, 0.45, contact.y);
    height *= 1.0 - contact.x * 0.30;

    yaw += (fract(phase * 13.7) - 0.5) * 2.4;
    float2 facing = float2(cos(yaw), sin(yaw));
    float bend = 0.18 + fract(phase * 7.13) * 0.55;
    if (kind == 1) { bend *= 0.45; }
    if (kind == 2) { bend = 0.55 + bend * 0.6; }

    float segments = g.segments;
    uint row = id / 2;
    float t = min(float(row) / segments, 1.0);
    float side = (id & 1) ? 1.0 : -1.0;
    if (id >= uint(segments) * 2) { side = 0.0; t = 1.0; }

    float3 points[2];
    float3 tangent = float3(0, 1, 0);
    float times[2] = { u.eye.w, u.previousEye.w };
    for (int k = 0; k < 2; k++) {
        float2 wind = wind_at(root.xz, times[k], phase, u.player.w, noise);
        float2 lean = facing * bend + wind;
        float l = length(lean);
        float droop = height * max(0.25, 1.0 - 0.34 * l * l);
        float3 tip = root + float3(lean.x * height * 0.75, droop, lean.y * height * 0.75);
        float3 knee = root + float3(lean.x * height * 0.12, height * 0.66, lean.y * height * 0.12);
        points[k] = bezier(root, knee, tip, t);
        if (k == 0) { tangent = normalize(mix(knee - root, tip - knee, t)); }
    }

    float3 view = u.eye.xyz - points[0];
    float view_distance = length(view);
    view /= view_distance;
    float3 across = float3(-facing.y, 0, facing.x);
    float3 face = normalize(cross(across, tangent));
    // Blades seen edge-on turn a little towards the eye so they do not vanish.
    float edge = 1.0 - abs(dot(face, view));
    float3 screen_across = normalize(cross(view, tangent) + across * 1e-3);
    if (dot(screen_across, across) < 0) { screen_across = -screen_across; }
    across = normalize(mix(across, screen_across, edge * 0.7));

    float half_width = 0.0068 + shape.z * 0.0048;
    float profile = 1.0 - t * t * 0.82;
    if (kind == 1) {
        half_width = 0.0026;
        profile = t > 0.66 ? 1.0 + 2.6 * sin((t - 0.66) / 0.34 * 2.6) : 1.0;
    } else if (kind == 2) {
        half_width = 0.012 + shape.z * 0.008;
        profile = sin(0.35 + t * 2.6);
    }
    half_width *= g.width * profile;
    half_width = max(half_width, view_distance * 0.00055);

    float3 offset = across * side * half_width;
    float3 world = points[0] + offset;

    float dry = saturate(tone.x + (tone.z - 0.6) * 0.5);
    float3 base = mix(float3(0.035, 0.095, 0.012), float3(0.150, 0.100, 0.022), dry);
    float3 top = mix(float3(0.245, 0.450, 0.060), float3(0.700, 0.500, 0.140), dry);
    float3 color = mix(base, top, pow(t, 1.15)) * (0.72 + tone.z * 0.45);
    if (kind == 1 && t > 0.66) { color = mix(float3(0.46, 0.34, 0.13), float3(0.34, 0.17, 0.13), fract(phase * 3.7)); }
    if (kind == 2) { color = mix(color, top * 0.85, 0.45) * float3(0.95, 1.1, 0.95); }
    color = mix(color, color * float3(0.6, 0.75, 0.7), tone.y);
    // Drifts of darker clover green and of sunny straw.
    float4 patch = noise.sample(tiled, root.xz / 41.0 + 0.19, level(0));
    color = mix(color, color * float3(0.55, 0.78, 0.85), smoothstep(0.52, 0.72, patch.r));
    color = mix(color, color * float3(1.45, 1.18, 0.60), smoothstep(0.55, 0.72, patch.g));

    if (dot(face, view) < 0) { face = -face; }
    GrassOut o;
    o.world = world;
    o.normal = normalize(mix(normalize(face + across * side * 0.55), float3(0, 1, 0), 0.42));
    o.color = color;
    o.shade = float2(t, mix(0.40, 1.0, saturate(t * 1.5)) * (1.0 - contact.x * 0.55));
    o.position = u.viewProjection * float4(world, 1);
    o.current = u.current * float4(world, 1);
    o.previous = u.previous * float4(points[1] + offset, 1);
    return o;
}

fragment Surface grass_fragment(GrassOut in [[stage_in]], constant Uniforms &u [[buffer(1)]],
                                depth2d<float> near [[texture(0)]], depth2d<float> far [[texture(1)]],
                                texture2d<float> noise [[texture(2)]], texture2d<float> sky [[texture(7)]]) {
    float3 n = normalize(in.normal);
    float lit = shadow_at(in.world, float3(0, 1, 0), u, near, far) * cloud_shade(in.world, u, noise);
    // Deep in the tuft less sun gets through.
    float along = in.shade.x;
    float direct = lit * mix(0.35, 1.0, saturate(along * 1.7)) * mix(0.55, 1.0, in.shade.y);
    float distance = length(in.world - u.eye.xyz);
    float far_blend = smoothstep(22.0, 62.0, distance);
    float3 meadow = meadow_color(in.world.xz, 0.3, distance, noise) * (0.75 + 0.6 * along);
    float3 albedo = mix(in.color, meadow, mix(0.22, 0.85, far_blend));
    n = normalize(mix(n, float3(0, 1, 0), far_blend * 0.7));
    float3 color = light(albedo, n, direct, in.shade.y, u);
    float3 view = normalize(u.eye.xyz - in.world);
    float back = pow(saturate(dot(-view, u.sun.xyz) * 0.5 + 0.5), 4.0);
    color += in.color * float3(1.7, 1.9, 0.6) * back * along * lit;
    float gloss = pow(saturate(dot(n, normalize(view + u.sun.xyz))), 40.0);
    color += float3(0.28, 0.30, 0.18) * gloss * along * lit * (1.0 - far_blend);

    Surface s;
    s.color = finish(color, in.world, u, sky);
    s.motion = motion_of(in.current, in.previous);
    return s;
}

// ---------------------------------------------------------------- plants and stones

struct PlantOut {
    float4 position [[position]];
    float3 world;
    float3 normal;
    float3 color;
    float3 extra;    // wind weight, translucency, occlusion
    float species [[flat]];
    float fray;
    float above;     // metres above the foot of the object
    float4 current;
    float4 previous;
    float fade [[flat]];
};

static float3 place(Prop p, float3 local) {
    float4 v = float4(local, 1);
    return float3(dot(p.r0, v), dot(p.r1, v), dot(p.r2, v));
}

static float3 sway(float3 world, float weight, float leaf, float time, float strength) {
    float phase = world.x * 0.31 + world.z * 0.23;
    float gust = 0.55 + 0.45 * sin(time * 0.7 - (world.x * 0.86 + world.z * 0.51) * 0.09);
    float2 bend = float2(0.86, 0.51) * sin(time * 1.35 + phase) * gust * weight * weight * 0.14;
    float3 flutter = float3(sin(time * 6.1 + world.y * 5.0 + world.x * 3.0),
                            sin(time * 5.3 + world.x * 4.0 + world.z * 2.0),
                            sin(time * 6.7 + world.z * 5.0)) * 0.018 * leaf * weight;
    return world + (float3(bend.x, 0, bend.y) + flutter) * strength;
}

vertex PlantOut plant_vertex(uint id [[vertex_id]], uint instance [[instance_id]],
                             const device Vertex *v [[buffer(0)]],
                             constant Uniforms &u [[buffer(1)]],
                             const device Prop *props [[buffer(2)]]) {
    Vertex in = v[id];
    Prop p = props[instance];
    float3 local = float3(in.position);
    float3 extra = float3(uchar4(in.extra).xyz) / 255.0;
    float3 base = place(p, local);
    float3 world = sway(base, extra.x, extra.y, u.eye.w, u.player.w);
    float3 before = sway(base, extra.x, extra.y, u.previousEye.w, u.player.w);
    float3 n = float3(in.normal);
    PlantOut o;
    o.world = world;
    o.normal = normalize(float3(dot(p.r0.xyz, n), dot(p.r1.xyz, n), dot(p.r2.xyz, n)));
    float3 srgb = float3(uchar4(in.color).xyz) / 255.0;
    o.color = pow(srgb, float3(2.2));
    // Each plant has its own shade of green.
    if (extra.y > 0.5) {
        o.color *= mix(float3(0.82, 0.92, 0.9), float3(1.22, 1.08, 0.75), fract(p.info.y * 5.7));
    }
    o.extra = extra;
    o.species = p.info.x;
    o.fade = p.info.z;
    o.fray = float(in.extra[3]) / 255.0;
    o.above = base.y - p.r1.w;
    o.position = u.viewProjection * float4(world, 1);
    o.current = u.current * float4(world, 1);
    o.previous = u.previous * float4(before, 1);
    return o;
}

fragment Surface plant_fragment(PlantOut in [[stage_in]], constant Uniforms &u [[buffer(1)]],
                                depth2d<float> near [[texture(0)]], depth2d<float> far [[texture(1)]],
                                texture2d<float> noise [[texture(2)]], texture2d<float> sky [[texture(7)]]) {
    if (faded(in.fade, in.position.xy)) { discard_fragment(); }
    float3 n = normalize(in.normal);
    float3 albedo = in.color;
    float3 q = in.world;
    if (in.species > 3.5 && in.species < 4.5) {
        // Stone: speckles, veins and moss on top.
        float a = noise.sample(tiled, q.xz / 1.7 + q.y * 0.31).g;
        float b = noise.sample(tiled, float2(q.x + q.z, q.y * 2.0) / 0.9).b;
        albedo *= 0.55 + a * 0.6 + b * 0.35;
        float moss = smoothstep(0.55, 0.85, n.y + (a - 0.5) * 1.1);
        albedo = mix(albedo, float3(0.075, 0.150, 0.025) * (0.6 + b), moss);
        n = normalize(n + (float3(a, b, noise.sample(tiled, q.zy / 1.1).g) - 0.5) * 0.6);
    } else if (in.extra.y < 0.5) {
        // Bark: vertical furrows and lichen.
        float furrow = noise.sample(tiled, float2((q.x + q.z) / 0.8, q.y / 4.5)).b;
        albedo *= 0.5 + furrow * 1.0;
        float lichen = smoothstep(0.6, 0.75, noise.sample(tiled, float2(q.x - q.z, q.y) / 2.9).g);
        albedo = mix(albedo, float3(0.16, 0.22, 0.07), lichen * 0.5);
        n = normalize(n + float3(furrow - 0.5, 0, 0.5 - furrow) * 0.9);
    }
    if (in.fray > 0.5) {
        float leaf = noise.sample(tiled, (q.xz + q.y * 0.71) / 2.1).b * 0.6
            + noise.sample(tiled, (q.zy + q.x * 0.53) / 0.9).b * 0.4;
        float rim = 1.0 - abs(dot(n, normalize(u.eye.xyz - q)));
        if (rim + (leaf - 0.5) * 1.6 > 0.80) { discard_fragment(); }
        albedo *= 0.55 + leaf * 0.9;
        n = normalize(n + (float3(leaf, noise.sample(tiled, q.xy / 1.3).g, 1.0 - leaf) - 0.5) * 1.1);
    }
    float lit = shadow_at(q, n, u, near, far) * cloud_shade(q, u, noise);
    float ao = in.extra.z;
    if (in.extra.y < 0.5) {
        // Contact with the ground: darker, with moss climbing the foot.
        float foot = smoothstep(0.0, 0.7, in.above);
        float moss = 1.0 - smoothstep(0.2, 1.6, in.above + (noise.sample(tiled, q.xz / 0.7 + q.y).g - 0.5) * 2.0);
        albedo = mix(albedo, float3(0.070, 0.135, 0.022), moss * 0.6);
        ao *= 0.40 + 0.60 * foot;
    }
    float3 color = light(albedo, n, lit * (0.35 + 0.65 * ao), ao, u);
    float3 view = normalize(u.eye.xyz - q);
    float back = pow(saturate(dot(-view, u.sun.xyz) * 0.5 + 0.5), 3.0);
    color += albedo * float3(1.6, 1.8, 0.6) * back * in.extra.y * ao * (0.25 + 0.75 * lit);
    Surface s;
    s.color = finish(color, q, u, sky);
    s.motion = motion_of(in.current, in.previous);
    return s;
}

vertex float4 plant_shadow_vertex(uint id [[vertex_id]], uint instance [[instance_id]],
                                  const device Vertex *v [[buffer(0)]],
                                  constant float4x4 &light [[buffer(1)]],
                                  const device Prop *props [[buffer(2)]]) {
    return light * float4(place(props[instance], float3(v[id].position)), 1);
}

// ---------------------------------------------------------------- water

struct WaterOut {
    float4 position [[position]];
    float3 world;
    float depth;
};

vertex WaterOut water_vertex(uint id [[vertex_id]], const device Ground *v [[buffer(0)]],
                             constant Uniforms &u [[buffer(1)]]) {
    float3 p = float3(v[id].position);
    WaterOut o;
    o.world = float3(p.x, 0, p.z);
    o.depth = -p.y;
    o.position = u.viewProjection * float4(o.world, 1);
    return o;
}

fragment float4 water_fragment(WaterOut in [[stage_in]], constant Uniforms &u [[buffer(1)]],
                               depth2d<float> near [[texture(0)]], depth2d<float> far [[texture(1)]],
                               texture2d<float> noise [[texture(2)]], texture2d<float> sky [[texture(7)]]) {
    float2 p = in.world.xz;
    float t = u.eye.w;
    float2 a = noise.sample(tiled, p / 9.0 + t * float2(0.021, 0.013)).rg;
    float2 b = noise.sample(tiled, p / 3.1 - t * float2(0.017, 0.031)).gb;
    float2 c = noise.sample(tiled, p / 0.9 + t * float2(-0.04, 0.05)).bg;
    float calm = 1.0 / (1.0 + length(in.world - u.eye.xyz) * 0.018);
    // Breeze patches ruffle some of the surface and leave the rest glassy.
    float breeze = smoothstep(0.40, 0.66, noise.sample(tiled, p / 23.0 - t * float2(0.012, 0.007)).r);
    float2 slope = ((a - 0.5) * 0.16 + (b - 0.5) * (0.10 + 0.20 * breeze) + (c - 0.5) * (0.04 + 0.18 * breeze)) * calm;
    float3 n = normalize(float3(slope.x, 1, slope.y));
    float3 view = normalize(u.eye.xyz - in.world);
    float3 r = reflect(-view, n);
    r.y = abs(r.y);
    float fresnel = 0.02 + 0.98 * pow(1.0 - saturate(dot(n, view)), 5.0);
    float3 reflection = sky_at(r, sky, 1.0);
    // Banks and woods darken the lower reflections.
    // A line of trees and banks mirrored above the far shore.
    float2 heading = normalize(r.xz);
    float skyline = 0.035 + noise.sample(tiled, heading * 1.7, level(0)).g * 0.09
        + noise.sample(tiled, heading * 5.0 + slope, level(0)).g * 0.025;
    float3 bank = mix(float3(0.030, 0.075, 0.040), float3(0.11, 0.20, 0.13), smoothstep(0.0, skyline, r.y));
    reflection = mix(bank, reflection, smoothstep(skyline - 0.035, skyline + 0.045, r.y));
    float depth = max(in.depth + (b.x - 0.5) * 0.12, 0.0);
    float3 body = mix(float3(0.085, 0.330, 0.270), float3(0.006, 0.070, 0.130), smoothstep(0.0, 1.6, depth));
    // Stones seen through the shallows, shifted by the ripples.
    float4 bed = noise.sample(tiled, (p + slope * 1.5) / 1.3);
    float3 stones = mix(float3(0.085, 0.095, 0.045), float3(0.27, 0.22, 0.13), smoothstep(0.35, 0.75, bed.b));
    body = mix(stones, body, smoothstep(0.05, 0.75, depth));
    float lit = shadow_at(in.world, n, u, near, far) * cloud_shade(in.world, u, noise);
    float3 color = mix(body * (0.6 + 1.2 * lit), reflection * 0.82, min(saturate(fresnel * 1.3 + 0.03), 0.72));
    float spark = pow(saturate(dot(r, u.sun.xyz)), 260.0);
    color += float3(9.0, 7.5, 5.0) * spark * lit;
    // Foam: a lacy line at the shore and a second one a little further out.
    float lace = c.x * 0.6 + b.y * 0.6;
    float foam = (1.0 - smoothstep(0.02, 0.12, depth)) * smoothstep(0.54, 0.78, lace) * 0.65;
    foam += (1.0 - smoothstep(0.0, 0.05, abs(depth - 0.22 - sin(t * 0.9 + lace * 4.0) * 0.05))) * smoothstep(0.60, 0.78, lace) * 0.6;
    color = mix(color, float3(1.1, 1.15, 1.1) * (0.5 + 0.7 * lit), saturate(foam));
    // Clear over the shallows, so that the shore line stays soft.
    float alpha = saturate(smoothstep(0.0, 0.45, in.depth) * (0.80 + fresnel) + foam);
    // Lily pads in the quiet water near the banks, a few in flower.
    float2 cell = p / 0.62;
    float2 id = floor(cell);
    float pick = cell_random(id);
    if (pick > 0.72 && length(in.world - u.eye.xyz) < 28.0 && in.depth > 0.12 && depth < 1.3 && noise.sample(tiled, id / 23.0).g > 0.56) {
        float2 q = fract(cell) - 0.5 - (float2(fract(pick * 7.3), fract(pick * 13.1)) - 0.5) * 0.35;
        float angle = atan2(q.y, q.x) + pick * 40.0;
        float radius = 0.20 + 0.16 * fract(pick * 3.7);
        float inside = (1.0 - smoothstep(radius - 0.025, radius, length(q))) * step(0.16, abs(fract(angle / 6.2831853) - 0.5));
        if (inside > 0.0) {
            float3 pad = mix(float3(0.085, 0.230, 0.045), float3(0.210, 0.400, 0.070), length(q) / radius) * (0.8 + 1.1 * lit);
            if (fract(pick * 17.0) > 0.66 && length(q) < 0.09 * (0.75 + 0.25 * cos(angle * 7.0))) {
                pad = mix(float3(1.0, 0.75, 0.15), float3(0.95, 0.55, 0.68), smoothstep(0.015, 0.04, length(q))) * (0.7 + 0.6 * lit);
            }
            color = mix(color, pad, inside);
            alpha = max(alpha, inside);
        }
    }
    return float4(finish(color, in.world, u, sky).rgb, alpha);
}

// ---------------------------------------------------------------- village

// 28 bytes, written by scripts/cook_village.py.
struct MeshBox { float4 low, size; };
struct VillageVertex {
    packed_ushort4 position;   // fractions of the mesh box
    packed_half2 uv;
    packed_char4 normal, tangent;
    packed_uchar4 color, extra;   // colour: square root of the linear tint, AO
};

struct VillageOut {
    float4 position [[position]];
    float3 world;
    float3 normal;
    float3 tangent;
    float2 uv;
    float4 color;
    float layer [[flat]];
    float fade [[flat]];
    float height;
    float indoor [[flat]];  // 1: a furnished room, lit by its windows and lamps
    float lamp;             // lamp light baked per vertex by the art scripts
    float4 current;
    float4 previous;
};

static float3 flutter(float3 world, float weight, float time, float strength) {
    float phase = world.x * 2.1 + world.z * 1.7;
    return world + float3(sin(time * 2.1 + phase), sin(time * 3.3 + phase * 1.3) * 0.4, sin(time * 1.7 + phase))
        * weight * strength * 0.025;
}

static float3 unpack(VillageVertex v, constant MeshBox &box) {
    return box.low.xyz + float3(ushort3(v.position[0], v.position[1], v.position[2])) / 65535.0 * box.size.xyz;
}

static float3 turn(Prop p, float3 v) {
    return normalize(float3(dot(p.r0.xyz, v), dot(p.r1.xyz, v), dot(p.r2.xyz, v)));
}

vertex VillageOut village_vertex(uint id [[vertex_id]], uint instance [[instance_id]],
                                 const device VillageVertex *v [[buffer(0)]], constant Uniforms &u [[buffer(1)]],
                                 const device Prop *props [[buffer(2)]], constant MeshBox &box [[buffer(4)]]) {
    VillageVertex in = v[id];
    Prop p = props[instance];
    float3 local = unpack(in, box);
    float3 base = place(p, local);
    float sway = float(in.extra[1]) / 255.0;
    float3 world = flutter(base, sway, u.eye.w, u.player.w);
    float4 c = float4(uchar4(in.color)) / 255.0;
    VillageOut o;
    o.world = world;
    o.normal = turn(p, float3(char3(in.normal[0], in.normal[1], in.normal[2])) / 127.0);
    o.tangent = turn(p, float3(char3(in.tangent[0], in.tangent[1], in.tangent[2])) / 127.0);
    o.uv = float2(in.uv);
    o.color = float4(c.rgb * c.rgb, c.a);
    o.layer = float(in.extra[0]);
    o.fade = p.info.y;
    o.height = local.y;
    o.indoor = p.info.z;
    o.lamp = float(in.extra[2]) / 255.0 * 1.6;
    o.position = u.viewProjection * float4(world, 1);
    o.current = u.current * float4(world, 1);
    o.previous = u.previous * float4(flutter(base, sway, u.previousEye.w, u.player.w), 1);
    return o;
}

static Surface village_surface(VillageOut in, constant Uniforms &u, depth2d<float> near, depth2d<float> far,
                               texture2d<float> noise, texture2d_array<float> albedo, texture2d_array<float> normals,
                               texture2d<float> contacts, float4 rect, float4 area,
                               texture2d_array<float> orm, texture2d<float> sky, texture3d<float> volume) {
    float3 n = normalize(in.normal);
    float3 view = normalize(u.eye.xyz - in.world);
    float3 sun = u.sun.xyz;
    float3 color;
    float layer = floor(in.layer + 0.5);
    float3 tint = in.color.rgb;
    // Painted surfaces lean towards earth and lime: no candy colours.
    if (layer < 50.0) { tint = mix(float3(dot(tint, float3(0.2126, 0.7152, 0.0722))), tint, 0.86) * float3(1.01, 1.0, 0.97); }
    if (layer > 101.5) {             // the room behind a window
        float warm = smoothstep(0.25, 0.45, tint.r);
        color = tint * (0.45 + warm * 0.35);
    } else if (layer > 100.5) {      // window panes
        float warm = smoothstep(0.08, 0.2, dot(tint, float3(0.33)));
        float3 r = reflect(-view, n);
        float3 glass = mix(float3(0.05, 0.08, 0.12), sky_at(float3(r.x, abs(r.y), r.z), sky, 1.5), saturate(r.y * 1.6 + 0.35));
        color = mix(glass, tint * 0.4, warm * 0.3) + tint * warm * 0.12;
        // The sun only glints where it reaches; looked up for glinting pixels only.
        float glint = pow(saturate(dot(r, sun)), 60.0);
        if (glint > 0.004 && in.indoor < 0.5) { color += float3(3.0, 2.5, 1.8) * glint * shadow_at(in.world, n, u, near, far); }
    } else if (layer > 50.0) {       // lanterns, jars
        color = tint * 1.1;
    } else {
        uint slice = uint(layer);
        float3 base = min(albedo.sample(aniso, in.uv, slice, bias(u.detail.x)).rgb * tint * 1.72, float3(0.84));
        if (layer < 0.5) {           // weathered lime wash, damp foot
            float patches = noise.sample(tiled, float2(in.world.x + in.world.z, in.world.y) / 4.3).r;
            base *= 0.74 + 0.5 * patches;
            base *= mix(float3(0.72, 0.70, 0.60), float3(1.0), smoothstep(0.1, 1.0, in.height + patches * 0.5 - 0.25));
        }
        // The village lawn takes the colour of the meadow towards its border,
        // so that no straight line shows where one ground ends.
        if (layer > 12.5 && layer < 13.5 && tint.g > tint.r) {
            float edge = area.z - max(abs(in.world.x - area.x), abs(in.world.z - area.y))
                + (noise.sample(tiled, in.world.xz / 7.0).r - 0.5) * 7.0;
            float distance = length(in.world - u.eye.xyz);
            float3 meadow = meadow_color(in.world.xz, 0.3, distance, noise) * mix(0.66, 1.0, smoothstep(8.0, 42.0, distance));
            base = mix(base, meadow, mix(1.0, 0.45, smoothstep(0.0, 11.0, edge)));
        }
        float3 t = normalize(in.tangent - n * dot(n, in.tangent) + 1e-5);
        float3 nm = normals.sample(aniso, in.uv, slice, bias(u.detail.x * 0.5)).rgb * 2.0 - 1.0;
        nm.xy *= 1.7;   // relief that reads under a grazing sun
        float3 bump = normalize(t * nm.x - cross(n, t) * nm.y + n * max(nm.z, 0.2));
        float3 material = orm.sample(aniso, in.uv, slice, bias(u.detail.x * 0.5)).rgb;
        float rough = clamp(material.g, 0.25, 1.0);
        float ao = (in.color.a * in.color.a * 0.6 + in.color.a * 0.4) * (0.35 + 0.65 * material.r);
        // Stone (posts, walls, paving): veins, speckle, grime at the foot and
        // moss, drawn in the world so that no two blocks look alike.
        if ((layer > 0.5 && layer < 2.5) || (layer > 8.5 && layer < 9.5) || (layer > 10.5 && layer < 11.5)) {
            float3 w = in.world;
            float2 q = float2(w.x + w.y * 0.83, w.z - w.y * 0.71);
            float4 big = noise.sample(tiled, q / 1.9);
            float4 small = noise.sample(tiled, q / 0.47 + 0.19);
            float speck = noise.sample(tiled, q / 0.13 + 0.53).a;
            base = min(base, float3(0.62));
            base *= (0.62 + big.r * 0.76) * (0.80 + small.g * 0.40) * (0.86 + speck * 0.28);
            base *= mix(float3(1.08, 1.0, 0.88), float3(0.90, 0.95, 1.08), smoothstep(0.35, 0.65, big.b));
            base *= 1.0 - 0.45 * smoothstep(0.60, 0.72, small.r);
            float moss = smoothstep(0.54, 0.68, big.g + (small.b - 0.5) * 0.5) * saturate(0.35 + n.y * 0.5);
            base = mix(base, float3(0.090, 0.160, 0.030) * (0.6 + speck), moss * 0.75);
            if (abs(n.y) < 0.6) {
                base *= mix(float3(0.58, 0.55, 0.46), float3(1.0), smoothstep(0.02, 0.45, in.height + small.r * 0.2));
            }
            bump = normalize(bump + (float3(small.r, big.a, small.a) - 0.5) * 0.9);
        }
        float lit = in.indoor > 0.5 ? 0.0 : shadow_at(in.world, n, u, near, far) * cloud_shade(in.world, u, noise)
            * smoothstep(-0.2, 0.05, dot(n, sun));
        // Soft contact under whatever stands on the flat ground.
        if (n.y > 0.7 && (in.height < 0.14 || (in.height > 1.0 && in.height < 1.3 && layer < 12.5))) {
            float held = contact_at(in.world.xz, rect, contacts).x;
            held = smoothstep(0.0, 0.85, held);
            ao *= 1.0 - held * 0.70;
            lit *= 1.0 - held * 0.55;
        }
        if (layer < 12.5 && in.height < 0.45 && tint.g > tint.r * 1.15 && tint.g > tint.b * 1.15) {
            base = mix(base, float3(0.200, 0.370, 0.065), 0.55);
            ao = max(ao, 0.85);
            bump = normalize(mix(bump, float3(0, 1, 0), 0.7));
        }
        float4 gi = indirect(in.world, n, volume, area);
        if (in.indoor > 0.5) {      // no sun through the roof, no sky to mirror
            gi.a = 0.0;
            color = indoor_light(base, bump, ao, in.lamp);
        } else {
            color = light_in(base, bump, lit * mix(1.0, ao, 0.35), ao, gi, u);
        }
        // Sun highlight and sky reflection, both widened by the roughness.
        float3 h = normalize(sun + view);
        float a2 = rough * rough * rough * rough;
        float nh = saturate(dot(bump, h)), lh = saturate(dot(sun, h));
        float spread = nh * nh * (a2 - 1.0) + 1.0;
        float highlight = a2 / (spread * spread * max(lh * lh, 0.1) * (rough * 4.0 + 2.0));
        color += float3(3.35, 2.80, 2.00) * 0.04 * min(highlight, 12.0) * saturate(dot(bump, sun)) * lit;
        float grazing = pow(1.0 - saturate(dot(bump, view)), 5.0);
        float mirror = 0.03 + (1.0 - rough) * (1.0 - rough) * grazing;
        color += sky_at(reflect(-view, bump), sky, 2.0 + rough * 5.0) * mirror * gi.a * ao;
    }
    Surface s;
    s.color = finish(color, in.world, u, sky);
    s.motion = motion_of(in.current, in.previous);
    return s;
}

fragment Surface village_fragment(VillageOut in [[stage_in]], constant Uniforms &u [[buffer(1)]],
                                  depth2d<float> near [[texture(0)]], depth2d<float> far [[texture(1)]],
                                  texture2d<float> noise [[texture(2)]],
                                  texture2d_array<float> albedo [[texture(4)]], texture2d_array<float> normals [[texture(5)]],
                                  texture2d<float> contacts [[texture(3)]], constant float4 &rect [[buffer(2)]],
                                  constant float4 &area [[buffer(5)]],
                                  texture2d<float> sky [[texture(7)]], texture2d_array<float> orm [[texture(8)]],
                                  texture3d<float> volume [[texture(9)]]) {
    return village_surface(in, u, near, far, noise, albedo, normals, contacts, rect, area, orm, sky, volume);
}

fragment Surface village_fade_fragment(VillageOut in [[stage_in]], constant Uniforms &u [[buffer(1)]],
                                       depth2d<float> near [[texture(0)]], depth2d<float> far [[texture(1)]],
                                       texture2d<float> noise [[texture(2)]],
                                       texture2d_array<float> albedo [[texture(4)]], texture2d_array<float> normals [[texture(5)]],
                                  texture2d<float> contacts [[texture(3)]], constant float4 &rect [[buffer(2)]],
                                  constant float4 &area [[buffer(5)]],
                                  texture2d<float> sky [[texture(7)]], texture2d_array<float> orm [[texture(8)]],
                                  texture3d<float> volume [[texture(9)]]) {
    if (faded(in.fade, in.position.xy)) { discard_fragment(); }
    return village_surface(in, u, near, far, noise, albedo, normals, contacts, rect, area, orm, sky, volume);
}

constexpr sampler leaves(filter::linear, mip_filter::linear, address::clamp_to_edge);

// Leaves, flowers and cloth. `coverage`: the target has samples for the edges.
constant bool coverage [[function_constant(0)]];

fragment Surface village_leaf_fragment(VillageOut in [[stage_in]], constant Uniforms &u [[buffer(1)]],
                                       depth2d<float> near [[texture(0)]], depth2d<float> far [[texture(1)]],
                                       texture2d<float> noise [[texture(2)]],
                                       texture2d_array<float> atlas [[texture(6)]],
                                       constant float4 &area [[buffer(5)]], texture2d<float> sky [[texture(7)]],
                                       texture3d<float> volume [[texture(9)]]) {
    float4 tex = atlas.sample(leaves, in.uv, 0);
    float alpha = saturate((tex.a - 0.45) / max(fwidth(tex.a), 1e-4) + 0.5);
    if (alpha < (coverage ? 0.05 : 0.5) || faded(in.fade, in.position.xy)) { discard_fragment(); }
    float3 base = tex.rgb * in.color.rgb;
    float3 n = normalize(in.normal);
    float3 view = normalize(u.eye.xyz - in.world);
    float lit = in.indoor > 0.5 ? 0.0 : shadow_at(in.world, u.sun.xyz, u, near, far) * cloud_shade(in.world, u, noise);
    float ao = 0.35 + 0.65 * in.color.a;
    float3 facing = normalize(n + float3(0, 0.6, 0));
    float green = step(base.r, base.g) * step(base.b, base.g);
    float low = (1.0 - smoothstep(0.12, 0.40, in.height)) * green;
    // Clumps of light and shade, young and old leaves: ivy and bushes must
    // not read as flat patches.
    float2 q = float2(in.world.x + in.world.z, in.world.y * 1.3 + (in.world.x - in.world.z) * 0.4);
    float clump = noise.sample(tiled, q / 1.1).r;
    float4 single = noise.sample(tiled, q / 0.21 + 0.37);
    float vary = green * (1.0 - low);
    base *= mix(float3(1.0), (0.45 + clump * 1.1) * mix(float3(0.70, 0.92, 1.05), float3(1.40, 1.12, 0.62), smoothstep(0.34, 0.68, single.g)), vary);
    // Low growth takes the colour of the ground at its foot, lighter at the tip.
    float3 meadow = meadow_color(in.world.xz, 0.25, length(in.world - u.eye.xyz), noise);
    base = mix(base, meadow * (0.45 + saturate(in.height / 0.26) * 0.75), low * 0.85);
    lit = mix(lit, max(lit, 0.75), low);
    facing = normalize(mix(facing, float3(0, 1, 0), low));
    ao = mix(ao, max(ao, 0.85), low);
    float3 color = in.indoor > 0.5 ? indoor_light(base, facing, ao, in.lamp)
        : light_in(base, facing, lit * ao, ao, indirect(in.world, facing, volume, area), u);
    color += base * float3(1.4, 1.6, 0.6) * pow(saturate(dot(-view, u.sun.xyz) * 0.5 + 0.5), 3.0) * lit * ao;
    Surface s;
    s.color = float4(finish(color, in.world, u, sky).rgb, coverage ? alpha : 1.0);
    s.motion = motion_of(in.current, in.previous);
    return s;
}

struct ShadowOut {
    float4 position [[position]];
    float2 uv;
};

vertex ShadowOut village_shadow_vertex(uint id [[vertex_id]], uint instance [[instance_id]],
                                       const device VillageVertex *v [[buffer(0)]],
                                       constant float4x4 &light [[buffer(1)]], const device Prop *props [[buffer(2)]],
                                       constant MeshBox &box [[buffer(4)]]) {
    return { light * float4(place(props[instance], unpack(v[id], box)), 1), float2(v[id].uv) };
}

fragment void village_shadow_fragment(ShadowOut in [[stage_in]], texture2d_array<float> atlas [[texture(6)]]) {
    if (atlas.sample(leaves, in.uv, 0).a < 0.45) { discard_fragment(); }
}

// The stream of the village, shaded by the water of the world.
vertex WaterOut village_water_vertex(uint id [[vertex_id]], uint instance [[instance_id]],
                                     const device VillageVertex *v [[buffer(0)]], constant Uniforms &u [[buffer(1)]],
                                     const device Prop *props [[buffer(2)]], constant MeshBox &box [[buffer(4)]]) {
    VillageVertex in = v[id];
    WaterOut o;
    o.world = place(props[instance], unpack(in, box));
    o.depth = 0.04 + 0.62 * (1.0 - min(abs(in.uv[1] - 0.5) * 2.0, 1.0));
    o.position = u.viewProjection * float4(o.world, 1);
    return o;
}

struct SmokeOut {
    float4 position [[position]];
    float2 corner;
    float alpha;
};

vertex SmokeOut smoke_vertex(uint id [[vertex_id]], uint instance [[instance_id]],
                             const device float4 *chimneys [[buffer(0)]], constant Uniforms &u [[buffer(1)]]) {
    uint chimney = instance / 7;
    float t = fract(u.eye.w * 0.085 + float(instance % 7) / 7.0 + float(chimney) * 0.37);
    float3 centre = chimneys[chimney].xyz
        + float3(t * t * 1.5 + sin(t * 9.0 + float(chimney)) * 0.12, t * 2.4, t * t * 0.8);
    float3 view = normalize(centre - u.eye.xyz);
    float3 right = normalize(cross(view, float3(0, 1, 0)));
    float3 up = cross(right, view);
    float2 corner = float2(float(id & 1), float(id >> 1)) * 2.0 - 1.0;
    float size = 0.13 + t * 0.42;
    SmokeOut o;
    o.position = u.viewProjection * float4(centre + (right * corner.x + up * corner.y) * size, 1);
    o.corner = corner;
    o.alpha = smoothstep(0.0, 0.15, t) * (1.0 - t) * 0.42;
    return o;
}

fragment float4 smoke_fragment(SmokeOut in [[stage_in]]) {
    float soft = 1.0 - smoothstep(0.25, 1.0, length(in.corner));
    return float4(0.80, 0.77, 0.76, soft * in.alpha);
}

// ---------------------------------------------------------------- sky

struct ScreenOut {
    float4 position [[position]];
    float2 uv;
};

vertex ScreenOut screen_vertex(uint id [[vertex_id]]) {
    float2 p = float2((id << 1) & 2, id & 2);
    return { float4(p * 2 - 1, 0, 1), float2(p.x, 1 - p.y) };
}

struct SkyOut {
    float4 position [[position]];
    float2 ndc;
};

vertex SkyOut sky_vertex(uint id [[vertex_id]]) {
    float2 p = float2((id << 1) & 2, id & 2) * 2 - 1;
    return { float4(p, 0, 1), p };
}

fragment Surface sky_fragment(SkyOut in [[stage_in]], constant Uniforms &u [[buffer(1)]],
                              texture2d<float> sky [[texture(7)]]) {
    // Without jitter in the matrix: a sub-pixel shift of the sky is invisible.
    float4 point = u.inverse * float4(in.ndc, 0.5, 1);
    float3 d = normalize(point.xyz / point.w - u.eye.xyz);
    // The clouds drift by turning the whole panorama, very slowly.
    float2 uv = sky_uv(d) + float2(u.eye.w * 0.00006, 0);
    float4 sample = sky.sample(panorama, uv, level(0));
    float toward = saturate(dot(d, u.sun.xyz));
    float3 color = sample.rgb + float3(30.0, 23.0, 15.0) * smoothstep(0.99955, 0.9998, toward) * (1.0 - sample.a);

    Surface s;
    s.color = float4(color * u.sun.w, 1);
    s.motion = motion_of(u.current * float4(d, 0), u.previous * float4(d, 0));
    return s;
}

// ---- the panorama itself: single scattering air, then two cloud layers

static float2 sphere(float3 from, float3 d, float radius) {
    float b = dot(from, d);
    float h = b * b - dot(from, from) + radius * radius;
    if (h < 0.0) { return float2(1e9, -1e9); }
    h = sqrt(h);
    return float2(-b - h, -b + h);
}

static float3 air(float3 d, float3 sun) {
    const float planet = 6371e3, top = 6471e3, hr = 8000.0, hm = 1200.0;
    const float3 rayleigh = float3(5.5e-6, 13.0e-6, 22.4e-6);
    const float mie = 14e-6, g = 0.76;
    float3 from = float3(0, planet + 200.0, 0);
    float step = sphere(from, d, top).y / 24.0;
    float2 depth = 0.0;
    float3 r = 0.0, m = 0.0;
    for (int i = 0; i < 24; i++) {
        float3 at = from + d * step * (float(i) + 0.5);
        float height = length(at) - planet;
        float2 here = float2(exp(-height / hr), exp(-height / hm)) * step;
        depth += here;
        float toSun = sphere(at, sun, top).y / 8.0;
        float2 light = 0.0;
        for (int j = 0; j < 8; j++) {
            float h = max(length(at + sun * toSun * (float(j) + 0.5)) - planet, 0.0);
            light += float2(exp(-h / hr), exp(-h / hm)) * toSun;
        }
        float3 through = exp(-(rayleigh * (depth.x + light.x) + mie * 1.1 * (depth.y + light.y)));
        r += here.x * through;
        m += here.y * through;
    }
    float mu = dot(d, sun);
    float pr = 3.0 / (16.0 * 3.14159) * (1.0 + mu * mu);
    float pm = 3.0 / (8.0 * 3.14159) * ((1.0 - g * g) * (1.0 + mu * mu))
        / (pow(1.0 + g * g - 2.0 * mu * g, 1.5) * (2.0 + g * g));
    // A little multiple scattering keeps the horizon from going dull.
    return 19.0 * (pr * rayleigh * r + pm * mie * m) + rayleigh * r * 0.55;
}

// Cumulus between 1500 and 2700 m.
static float cloud_density(float3 at, texture2d<float> noise, bool detail) {
    float height = (at.y - 1500.0) / 1200.0;
    if (height < 0.0 || height > 1.0) { return 0.0; }
    float2 p = at.xz;
    float weather = noise.sample(tiled, p / 23000.0 + 0.11, level(0)).r;
    float base = noise.sample(tiled, p / 7300.0, level(0)).r * 0.62
        + noise.sample(tiled, p / 2900.0 + 0.37, level(0)).g * 0.38 + (weather - 0.5) * 0.5;
    float profile = smoothstep(0.0, 0.12, height) * (1.0 - smoothstep(0.25, 1.0, height));
    float d = base * profile - 0.40;   // scattered fair weather cumulus
    if (d > -0.10 && detail) {
        float a = noise.sample(tiled, (p + at.y * float2(0.9, -0.6)) / 1100.0, level(0)).b;
        float b = noise.sample(tiled, (p - at.y * float2(0.5, 1.1)) / 370.0 + 0.6, level(0)).g;
        d -= (1.0 - a) * 0.10 + (1.0 - b) * 0.055 - 0.06;
    }
    return saturate(d * 6.5);
}

fragment float4 sky_bake_fragment(ScreenOut in [[stage_in]], constant float4 &sun_ [[buffer(0)]],
                                  texture2d<float> noise [[texture(2)]]) {
    float3 sun = normalize(sun_.xyz);
    float y = max((1.0 - in.uv.y) * (1.0 - in.uv.y), 0.0004);
    float phi = (in.uv.x - 0.5) * 6.2831853;
    float3 d = float3(cos(phi) * sqrt(1.0 - y * y), y, sin(phi) * sqrt(1.0 - y * y));
    float3 color = air(d, sun);
    float3 horizon = air(normalize(float3(d.x, 0.04, d.z)), sun);
    float3 zenith = air(float3(0, 1, 0), sun);

    color *= float3(0.74, 0.93, 1.22);   // the curve would otherwise grey the blue

    // High thin streaks.
    float2 q = d.xz / (y + 0.06);
    float wisps = noise.sample(tiled, float2(q.x * 0.11 + q.y * 0.03, q.y * 0.55) + 0.37, level(0)).g * 0.7
        + noise.sample(tiled, q * float2(0.6, 1.9), level(0)).b * 0.3;
    float veil = smoothstep(0.62, 0.86, wisps) * 0.22 * smoothstep(0.04, 0.3, y);
    color = mix(color, float3(1.0, 0.97, 0.95), veil);

    float near = 1500.0 / max(y, 0.035), far = 2700.0 / max(y, 0.035);
    float step = (far - near) / 48.0;
    float jitter = fract(52.9829189 * fract(dot(in.position.xy, float2(0.06711056, 0.00583715))));
    float mu = dot(d, sun);
    float phase = 0.75 + 0.9 * pow(saturate(mu), 6.0);
    float through = 1.0;
    float3 gathered = 0.0;
    for (int i = 0; i < 48 && through > 0.02; i++) {
        float3 at = d * (near + step * (float(i) + jitter));
        float density = cloud_density(at, noise, true);
        if (density <= 0.0) { continue; }
        float shade = 0.0;
        for (int j = 1; j <= 5; j++) {
            shade += cloud_density(at + sun * float(j * j) * 40.0, noise, false) * float(j) * 80.0;
        }
        float height = saturate((at.y - 1500.0) / 1200.0);
        float3 lit = float3(3.0, 2.7, 2.3) * phase * (exp(-shade * 0.0042) + 0.22 * exp(-shade * 0.0007))
            + mix(float3(0.34, 0.43, 0.62), zenith * 1.4 + 0.30, height);
        float kept = exp(-density * step * 0.0085);
        gathered += through * (1.0 - kept) * lit * 0.72;
        through *= kept;
    }
    float fade = smoothstep(0.015, 0.20, y);
    float3 clouded = color * through + gathered;
    color = mix(color, mix(horizon, clouded, 0.25 + 0.75 * fade), smoothstep(0.0, 0.07, y));
    return float4(color, (1.0 - through) * fade);
}

// ---------------------------------------------------------------- to the screen

// The tone curve is a table made once at start-up (`ToneTable.swift`), so the
// choice of curve costs nothing per pixel. Its axes are the logarithm of the
// linear colour; it holds the square root of the result.
static float3 develop(float3 c, texture3d<float> table) {
    constexpr sampler grid(filter::linear, address::clamp_to_edge);
    float3 at = saturate((log2(max(c, 1.0 / 4096.0)) + 12.0) / 16.0);
    float size = table.get_width();
    float3 v = table.sample(grid, at * ((size - 1.0) / size) + 0.5 / size).rgb;
    return v * v;
}

// Sharpening happens in a bounded space that can be undone exactly.
static float3 squeeze(float3 c) { return c / (1.0 + max(c.r, max(c.g, c.b))); }
static float3 unsqueeze(float3 c) { return c / max(1.0 - max(c.r, max(c.g, c.b)), 1.0 / 64.0); }

fragment float4 screen_fragment(ScreenOut in [[stage_in]], constant float &sharpen [[buffer(0)]],
                                texture2d<float> image [[texture(0)]], texture3d<float> table [[texture(1)]]) {
    constexpr sampler linear(filter::linear, address::clamp_to_edge);
    float2 texel = 1.0 / float2(image.get_width(), image.get_height());
    float3 c = image.sample(linear, in.uv).rgb;
    if (sharpen > 0) {
        float3 m = squeeze(c);
        float3 a = squeeze(image.sample(linear, in.uv + float2(texel.x, 0)).rgb);
        float3 b = squeeze(image.sample(linear, in.uv - float2(texel.x, 0)).rgb);
        float3 d = squeeze(image.sample(linear, in.uv + float2(0, texel.y)).rgb);
        float3 e = squeeze(image.sample(linear, in.uv - float2(0, texel.y)).rgb);
        float3 low = min(m, min(min(a, b), min(d, e)));
        float3 high = max(m, max(max(a, b), max(d, e)));
        c = unsqueeze(clamp(m + (m * 4 - a - b - d - e) * sharpen, low, high));
    }
    c = develop(c, table);
    float2 v = in.uv - 0.5;
    c *= 1.0 - dot(v, v) * 0.22;
    // Dither against banding in the sky.
    float noise = fract(52.9829189 * fract(dot(in.position.xy, float2(0.06711056, 0.00583715))));
    c = max(c + (noise - 0.5) / 255.0 * sqrt(max(c, 0.0)), 0.0);
    return float4(c, 1);
}
