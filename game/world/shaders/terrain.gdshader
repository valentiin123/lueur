shader_type spatial;
render_mode diffuse_lambert, specular_schlick_ggx;
#include "common.gdshaderinc"

uniform sampler2D meadow_albedo : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D meadow_normal : filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D forest_albedo : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D forest_normal : filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D rock_albedo : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D rock_normal : filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D sand_albedo : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D sand_normal : filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D snow_albedo : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D snow_normal : filter_linear_mipmap_anisotropic, repeat_enable;

varying vec3 wpos;
varying vec3 wnormal;

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	wnormal = NORMAL;
}

void fragment() {
	vec2 p = wpos.xz;
	vec2 dx = dFdx(p);
	vec2 dy = dFdy(p);
	float dist = length(VERTEX);
	float n_big = texture(noise_tex, p * 0.0021).r;
	float n_mid = texture(noise_tex, p * 0.019).r;
	float n_fine = texture(noise_tex, p * 0.16).r;

	float forest = COLOR.r;
	float sand = smoothstep(0.25, 0.75, COLOR.b + (n_fine - 0.5) * 0.6 + (n_mid - 0.5) * 0.9 * step(0.02, COLOR.b));
	float snow = smoothstep(0.3, 0.7, COLOR.a + (n_mid - 0.5) * 0.6);
	float slope = 1.0 - wnormal.y;
	float rock = smoothstep(0.17, 0.3, slope + (n_mid - 0.5) * 0.16 + (n_fine - 0.5) * 0.08);
	float alpine = smoothstep(95.0, 150.0, wpos.y + (n_big - 0.5) * 80.0);
	rock = max(rock, alpine * 0.75);
	snow *= 1.0 - smoothstep(0.28, 0.5, slope);

	vec3 albedo = vec3(0.0);
	vec3 nmap = vec3(0.0);
	float rough = 0.95;
	float ground = 1.0 - rock;
	if (ground > 0.001) {
		float f = smoothstep(0.25, 0.75, forest + (n_fine - 0.5) * 0.7);
		float meadow_w = (1.0 - f) * (1.0 - sand);
		if (meadow_w > 0.001) {
			// Under the grass blades: same hues, so the field stays one surface.
			vec3 t = textureGrad(meadow_albedo, p * 0.37, dx * 0.37, dy * 0.37).rgb;
			float lum = dot(t, vec3(0.3, 0.6, 0.1));
			vec3 green = vec3(0.105, 0.175, 0.032);
			vec3 gold = vec3(0.29, 0.215, 0.062);
			vec3 tint = mix(green, gold, smoothstep(0.3, 0.7, COLOR.g + (n_mid - 0.5) * 0.7));
			vec3 near_c = mix(t * 0.75, tint * (0.45 + lum * 2.6), 0.66);
			// Far away the blades are gone: paint their light on the ground.
			vec3 far_c = tint * (0.6 + n_fine * 0.7 + texture(noise_tex, p * 0.63).r * 0.5);
			albedo += mix(near_c, far_c, smoothstep(30.0, 75.0, dist)) * meadow_w;
			nmap += textureGrad(meadow_normal, p * 0.37, dx * 0.37, dy * 0.37).rgb * meadow_w;
		}
		float forest_w = f * (1.0 - sand);
		if (forest_w > 0.001) {
			vec3 t = textureGrad(forest_albedo, p * 0.31, dx * 0.31, dy * 0.31).rgb;
			vec3 far_c = vec3(0.028, 0.052, 0.022) * (0.4 + n_fine * 1.3);
			// Moss and young grass over the litter.
			vec3 mossy = mix(t * 0.9, t * vec3(0.55, 1.1, 0.3), smoothstep(0.4, 0.65, n_mid));
			albedo += mix(mossy, far_c, smoothstep(90.0, 300.0, dist)) * forest_w;
			nmap += textureGrad(forest_normal, p * 0.31, dx * 0.31, dy * 0.31).rgb * forest_w;
		}
		if (sand > 0.001) {
			vec3 t = textureGrad(sand_albedo, p * 0.45, dx * 0.45, dy * 0.45).rgb;
			float wet = 1.0 - smoothstep(0.03, 0.35, wpos.y + (n_fine - 0.5) * 0.15);
			albedo += t * mix(1.0, 0.45, wet) * sand;
			nmap += textureGrad(sand_normal, p * 0.45, dx * 0.45, dy * 0.45).rgb * sand;
			rough = mix(rough, 0.35, wet * sand);
		}
		albedo *= ground;
		nmap *= ground;
	}
	if (rock > 0.001) {
		// Two vertical projections avoid stretched cliffs.
		float w = abs(wnormal.x) / (abs(wnormal.x) + abs(wnormal.z) + 0.0001);
		float sc = mix(0.16, 0.028, smoothstep(40.0, 250.0, dist));
		vec2 ux = vec2(wpos.z, wpos.y) * sc;
		vec2 uz = vec2(wpos.x, wpos.y) * sc;
		vec3 a = mix(texture(rock_albedo, uz).rgb, texture(rock_albedo, ux).rgb, w);
		vec3 strata = mix(vec3(0.8, 0.83, 0.95), vec3(1.15, 1.02, 0.9), texture(noise_tex, vec2(n_big, wpos.y * 0.011)).r);
		albedo += a * strata * (0.75 + n_big * 0.5) * rock * mix(vec3(1.0), vec3(0.72, 0.76, 0.85), alpine * smoothstep(0.35, 0.65, n_mid));
		nmap += mix(texture(rock_normal, uz).rgb, texture(rock_normal, ux).rgb, w) * rock;
		rough = mix(rough, 0.8, rock);
	}
	if (snow > 0.001) {
		vec3 t = textureGrad(snow_albedo, p * 0.2, dx * 0.2, dy * 0.2).rgb;
		albedo = mix(albedo, t * vec3(0.78, 0.84, 0.95), snow);
		nmap = mix(nmap, textureGrad(snow_normal, p * 0.2, dx * 0.2, dy * 0.2).rgb, snow);
		rough = mix(rough, 0.55, snow);
	}
	albedo *= 0.8 + n_big * 0.4;

	// Detail normal in world space around the geometric normal.
	vec2 nxy = (nmap.xy * 2.0 - 1.0) * mix(1.0, 0.25, smoothstep(20.0, 160.0, dist));
	vec3 n = normalize(wnormal + vec3(nxy.x, 0.0, -nxy.y) * 0.85);
	NORMAL = normalize((VIEW_MATRIX * vec4(n, 0.0)).xyz);
	ALBEDO = albedo;
	ROUGHNESS = rough;
	SPECULAR = 0.25;
}
