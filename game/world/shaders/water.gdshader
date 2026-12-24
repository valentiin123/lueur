shader_type spatial;
render_mode unshaded, cull_back, depth_draw_opaque, blend_mix;
#include "common.gdshaderinc"

uniform sampler2D wave_normal : filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D reflection : source_color, filter_linear, repeat_disable;
uniform float reflection_on = 0.0;

varying vec3 wpos;

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	float depth = clamp(COLOR.r, 0.0, 1.0);
	VERTEX.y += (sin(wpos.x * 0.9 + TIME * 1.4) + sin(wpos.z * 1.3 + TIME * 1.1)) * 0.012 * depth;
}

void fragment() {
	float depth = COLOR.r;
	vec2 flow = wind_dir * TIME;
	vec3 a = texture(wave_normal, wpos.xz * 0.13 - flow * 0.028).rgb * 2.0 - 1.0;
	vec3 b = texture(wave_normal, wpos.xz.yx * 0.37 + flow * 0.05).rgb * 2.0 - 1.0;
	vec3 c = texture(wave_normal, wpos.xz * 0.031 - flow * 0.011).rgb * 2.0 - 1.0;
	float g = gust(wpos.xz, TIME);
	float dist = length(VERTEX);
	vec2 slope = (a.xy * 0.55 + b.xy * 0.35 + c.xy * 0.6) * (0.08 + g * 0.22) / (1.0 + dist * 0.006);
	// Wake of the hero.
	vec2 to_hero = wpos.xz - hero_pos.xz;
	float hd = length(to_hero);
	float ripple = sin(hd * 14.0 - TIME * 9.0) * exp(-hd * 1.3) * step(hero_pos.y, 0.35);
	slope += to_hero / max(hd, 0.1) * ripple * 0.35;
	vec3 n = normalize(vec3(slope.x, 1.0, slope.y));
	vec3 v = normalize(CAMERA_POSITION_WORLD - wpos);
	float fresnel = 0.025 + 0.975 * pow(1.0 - max(dot(v, n), 0.0), 5.0);

	vec3 r = reflect(-v, n);
	vec3 sky = mix(sky_horizon, sky_top, pow(clamp(r.y, 0.0, 1.0), 0.55));
	vec3 mirrored = sky;
	if (reflection_on > 0.5) {
		vec2 uv = vec2(SCREEN_UV.x, 1.0 - SCREEN_UV.y) + slope * vec2(0.22, 0.5);
		mirrored = texture(reflection, clamp(uv, vec2(0.001), vec2(0.999))).rgb;
	}
	float light = clamp(sun_dir.y * 2.0 + 0.25, 0.08, 1.0);
	vec3 shallow = vec3(0.09, 0.2, 0.155) * light;
	vec3 deep = vec3(0.008, 0.05, 0.07) * light;
	vec3 body = mix(shallow, deep, smoothstep(0.15, 2.2, depth));
	vec3 col = mix(body, mirrored, clamp(fresnel * 1.25 + 0.06, 0.0, 1.0));
	float spec = pow(max(dot(r, sun_dir), 0.0), 420.0);
	col += sun_light * spec * 6.0 * step(0.0, sun_dir.y);

	// Foam: a lace at the shore and a line that breathes in and out.
	float n1 = texture(noise_tex, wpos.xz * 0.21 + flow * 0.02).r;
	float n2 = texture(noise_tex, wpos.xz * 0.63 - flow * 0.035).r;
	float lace = smoothstep(0.5, 0.68, n1 * 0.45 + n2 * 0.55);
	float band = sin(depth * 24.0 - TIME * 1.6 + n1 * 7.0);
	float foam = (1.0 - smoothstep(0.02, 0.2 + n1 * 0.12, depth)) * (0.35 + lace);
	foam += smoothstep(0.82, 1.0, band) * lace * (1.0 - smoothstep(0.1, 0.55, depth));
	foam = clamp(foam, 0.0, 1.0);
	col = mix(col, vec3(0.55, 0.6, 0.63) * (light + 0.15) + sun_light * 0.12, foam * 0.85);

	ALBEDO = col;
	float see = smoothstep(-0.02, 1.1, depth + (n2 - 0.5) * 0.18);
	ALPHA = clamp(mix(0.0, 0.94, see) + fresnel * 0.5 * see + foam * 0.8 * step(-0.04, depth), 0.0, 1.0);
}
