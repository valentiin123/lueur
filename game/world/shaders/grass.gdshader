shader_type spatial;
render_mode cull_disabled, diffuse_lambert_wrap, specular_disabled;
#include "common.gdshaderinc"

uniform float fade_in_start = 0.0;
uniform float fade_in_end = 0.01;
uniform float fade_out_start = 16.0;
uniform float fade_out_end = 22.0;

varying float tip;
varying vec3 tint;
varying float wave;

void vertex() {
	vec3 root = (MODEL_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	float d = distance(root.xz, CAMERA_POSITION_WORLD.xz);
	float rnd = INSTANCE_CUSTOM.r;
	// Each clump has its own fade distance, so there is no visible ring.
	float grow = smoothstep(fade_in_start, fade_in_end, d + rnd * 4.0)
			* (1.0 - smoothstep(fade_out_start, fade_out_end, d + rnd * 4.0));
	VERTEX *= grow;
	tip = UV.y;
	float bend = UV.y * UV.y;
	float g = gust(root.xz, TIME);
	wave = g * bend;
	float flutter = sin(TIME * 5.0 + rnd * 40.0 + VERTEX.x * 9.0) * 0.022;
	vec2 push = wind_dir * ((g * g) * 0.42 + 0.05) * wind_strength + vec2(flutter, flutter * 0.6);
	// The hero parts the grass.
	vec3 wp = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	vec2 away = wp.xz - hero_pos.xz;
	float near = 1.0 - smoothstep(0.25, 1.25, length(away));
	near *= 1.0 - smoothstep(0.5, 1.8, abs(root.y - hero_pos.y));
	push += normalize(away + vec2(0.001)) * near * 0.65;
	// World offset to model space (rotation and scale of the instance).
	mat3 inv = inverse(mat3(MODEL_MATRIX));
	float height = length(MODEL_MATRIX[1].xyz);
	VERTEX += inv * vec3(push.x, -(length(push) * 0.45 + near * 0.18), push.y) * bend * height * step(0.001, grow);
	vec3 face = NORMAL;
	NORMAL = normalize(mix(vec3(0.0, 1.0, 0.0), face, 0.35));

	float dry = clamp(COLOR.r + (rnd - 0.5) * 0.35, 0.0, 1.0);
	vec3 green = mix(vec3(0.07, 0.16, 0.022), vec3(0.155, 0.27, 0.042), COLOR.b);
	vec3 gold = vec3(0.44, 0.31, 0.085);
	tint = mix(green, gold, smoothstep(0.3, 0.75, dry));
	tint = mix(tint, vec3(0.05, 0.11, 0.035), COLOR.g);
	COLOR = vec4(1.0);
}

void fragment() {
	vec3 base = tint * mix(0.45, 1.2, smoothstep(0.0, 0.9, tip));
	base = mix(base, base + vec3(0.09, 0.085, 0.03), smoothstep(0.65, 1.0, tip) * 0.6);
	ALBEDO = base * (1.0 + wave * 0.45);
	// Seen from below the blade, the normal must not flip to the ground.
	if (!FRONT_FACING) {
		NORMAL = -NORMAL;
	}
	BACKLIGHT = tint * tip * 0.9;
	ROUGHNESS = 1.0;
	AO = mix(0.45, 1.0, tip);
}
