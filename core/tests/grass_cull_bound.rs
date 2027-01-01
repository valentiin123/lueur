//! The early rejection of `grass_cull` (engine/Shaders/Scene.metal) may only drop
//! blades `blade_out` would drop: its `reach` must cover the tallest, most bent
//! blade. The figures are read from the shader, so changing one of them, or the
//! margin, fails here without a GPU.

const SHADER: &str = include_str!("../../engine/Shaders/Scene.metal");

/// The number that follows `before` (found exactly once).
fn figure(before: &str) -> f32 {
    assert_eq!(SHADER.matches(before).count(), 1, "shader changed, check the bound: {before}");
    let rest = &SHADER[SHADER.find(before).unwrap() + before.len()..];
    let end = rest.find(|c: char| !c.is_ascii_digit() && c != '.').unwrap();
    rest[..end].parse().unwrap()
}

fn has(line: &str, times: usize) {
    assert_eq!(SHADER.matches(line).count(), times, "shader changed, check the bound: {line}");
}

#[test]
fn reach_covers_every_blade() {
    // Tallest stature: everything else multiplying `height` after `reach` is <= 1.
    let tall = figure("height *= mix(0.40, ") * (figure("smoothstep(0.30, 0.68, stature)) * (") + figure("stature)) * (0.8 + "));
    has("height *= 1.0 - smoothstep(0.08, 0.45, contact.y);", 1);
    has("height *= 1.0 - contact.x * 0.30;", 1);

    // Longest wind vector for a strength of 1, noises in 0..1.
    let gust = figure("float push = 0.10 + smoothstep(0.35, 0.75, gust) * ");
    let wave = figure("+ (wave - 0.5) * ");
    let flutter = figure("float flutter = sin(time * 3.7 + phase * 6.283 + dot(p, direction) * 1.9) * ");
    let across = figure("float2(-direction.y, direction.x) * flutter * ");
    has("return (direction * (push + flutter) + float2(-direction.y, direction.x) * flutter * ", 1);
    let wind = (0.10 + gust + 0.5 * wave + flutter).hypot(across * flutter) * 0.86f32.hypot(0.51);
    has("const float2 direction = float2(0.86, 0.51);", 1);

    let margin = figure("float lean = bend + ");
    assert!(margin >= wind, "wind bound {margin} < {wind}");
    has("float lean = bend + 0.95 * abs(u.player.w);", 1);

    let stature = figure("float reach = height * ");
    let square = figure(" * sqrt(1.0 + ");
    let slack = figure("* lean * lean) * ");
    assert!(stature >= tall - 1e-5, "stature bound {stature} < {tall}");
    assert!(slack > 1.0);

    // Knee and tip as the kernel places them, per unit of height.
    has("knee = root + float3(lean.x * height * 0.12, height * 0.66, lean.y * height * 0.12);", 1);
    has("tip = root + float3(lean.x * height * 0.75, height * max(0.25, 1.0 - 0.34 * l * l), lean.y * height * 0.75);", 1);
    has("blade_shape(kind, root, facing, s.lean, height, knee, tip);", 1);
    // Broken blade, lying straw, rosette: (ahead, blown, up) per unit of height.
    let shapes: [[[f32; 3]; 2]; 3] = [
        [[0.0, 0.10, 0.72], [0.40, 0.30, 0.42]],
        [[0.35, 0.04, 0.20], [0.85, 0.07, 0.10]],
        [[0.40, 0.0, 0.70], [0.95, 0.0, 0.30]],
    ];
    has("knee = root + height * (blown * 0.10 + up * 0.72);", 1);
    has("tip = root + height * (ahead * 0.40 + blown * 0.30 + up * 0.42);", 1);
    has("knee = root + height * (ahead * 0.35 + blown * 0.04 + up * 0.20);", 1);
    has("tip = root + height * (ahead * 0.85 + blown * 0.07 + up * 0.10);", 1);
    has("knee = root + height * (ahead * 0.40 + up * 0.70);", 1);
    has("tip = root + height * (ahead * 0.95 + up * 0.30);", 1);
    for k in 0..=4000 {
        let l = k as f32 * 0.001;
        let knee = (l * 0.12).hypot(0.66);
        let tip = (l * 0.75).hypot((1.0 - 0.34 * l * l).max(0.25));
        let bound = (1.0 + square * l * l).sqrt() * slack;
        // Actual stature `tall`, bounded stature `stature`.
        assert!(tall * knee.max(tip) <= stature * bound, "blade out of reach at lean {l}");
        for [a, b] in shapes.iter().flatten().map(|p| [p[0] + p[1] * l, p[2]]) {
            assert!(tall * a.hypot(b) <= stature * bound, "shape out of reach at lean {l}");
        }
    }
}

#[test]
fn early_test_keeps_the_radius_and_the_reach() {
    // The planes, the widening with distance and the pixel margin of `blade_out`,
    // taken at the farthest point the blade can have.
    has("float radius = max(0.02 * width, farthest * 0.00055) * 1.01 + 0.01;", 1);
    has("float radius = max(0.02 * width, (distance(eye, root) + reach) * 0.00055) * 1.01 + 0.01;", 1);
    has("float4 planes[6] = { t[3] + t[0], t[3] - t[0], t[3] + t[1], t[3] - t[1], t[2], t[3] - t[2] };", 2);
    has("if (dot(planes[k], float4(root, 1)) < -(radius + reach) * length(planes[k].xyz)) { return true; }", 1);
    has("if (root_out(root, reach, g.width, u.eye.xyz, u.viewProjection)) { return; }", 1);
}
