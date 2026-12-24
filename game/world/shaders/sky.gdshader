shader_type sky;

global uniform vec2 wind_dir;
global uniform vec3 sun_dir;
global uniform vec3 sun_light;
global uniform vec3 sky_top;
global uniform vec3 sky_horizon;
global uniform sampler2D noise_tex;

uniform vec3 cloud_lit : source_color = vec3(1.0, 0.92, 0.85);
uniform vec3 cloud_shade : source_color = vec3(0.55, 0.62, 0.78);
uniform float cover = 0.46;
uniform float night = 0.0;

float density(vec2 p) {
	float d = texture(noise_tex, p * 0.21).r * 0.55;
	d += texture(noise_tex, p * 0.57 + vec2(0.31, 0.77)).r * 0.29;
	d += texture(noise_tex, p * 1.63 + vec2(0.13, 0.19)).r * 0.16;
	return d;
}

void sky() {
	vec3 dir = EYEDIR;
	float up = max(dir.y, 0.0);
	vec3 col = mix(sky_horizon, sky_top, pow(up, 0.55));
	float s = max(dot(dir, sun_dir), 0.0);
	float sun_up = smoothstep(-0.08, 0.05, sun_dir.y);
	col += sun_light * (pow(s, 6.0) * 0.16 + pow(s, 60.0) * 0.32) * sun_up * (1.0 - night);
	col += sun_light * smoothstep(0.99955, 0.99975, s) * 14.0 * sun_up * (1.0 - night);
	if (night > 0.01 && dir.y > 0.0) {
		vec2 sp = dir.xz / (dir.y + 0.35) * 190.0;
		vec2 cell = floor(sp);
		float h = fract(sin(dot(cell, vec2(127.1, 311.7))) * 43758.5453);
		float star = step(0.985, h) * smoothstep(0.45, 0.0, length(fract(sp) - 0.5));
		col += vec3(0.8, 0.85, 1.0) * star * (0.6 + 0.4 * sin(TIME * 2.0 + h * 90.0)) * night * smoothstep(0.0, 0.2, dir.y);
		float m = dot(dir, sun_dir);
		col += vec3(0.75, 0.8, 0.95) * (smoothstep(0.9993, 0.9996, m) * 1.4 + pow(max(m, 0.0), 300.0) * 0.12) * night;
	}
	if (dir.y > 0.005) {
		vec2 wind = wind_dir * TIME * 0.004;
		vec2 p = dir.xz / (dir.y + 0.24) * 1.35 + wind;
		float d = density(p);
		float a = smoothstep(cover + 0.02, cover + 0.17, d);
		if (a > 0.002) {
			// One step towards the sun gives the lit edges and dark bellies.
			float d2 = density(p + sun_dir.xz * 0.09);
			float lit = clamp(0.55 + (d - d2) * 5.5 - smoothstep(cover + 0.1, cover + 0.3, d) * 0.4, 0.0, 1.0);
			vec3 c = mix(cloud_shade, cloud_lit, lit);
			c += sun_light * pow(s, 10.0) * (1.0 - a) * 1.3 * sun_up;
			col = mix(col, c, a * smoothstep(0.005, 0.14, dir.y));
		}
		// High thin veil.
		vec2 q = dir.xz / (dir.y + 0.3) - wind * 0.4;
		float veil = smoothstep(0.52, 0.8, texture(noise_tex, q * vec2(0.18, 0.34)).r);
		col = mix(col, cloud_lit, veil * 0.13 * smoothstep(0.05, 0.3, dir.y) * (1.0 - night * 0.8));
	}
	col = mix(col, sky_horizon, (1.0 - smoothstep(0.0, 0.11, dir.y)) * 0.75);
	COLOR = col;
}
