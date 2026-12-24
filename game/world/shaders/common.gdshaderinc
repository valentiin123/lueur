global uniform vec2 wind_dir;
global uniform float wind_strength;
global uniform vec3 hero_pos;
global uniform vec3 sun_dir;
global uniform vec3 sun_light;
global uniform vec3 sky_top;
global uniform vec3 sky_horizon;
global uniform sampler2D noise_tex : filter_linear_mipmap, repeat_enable;

// Gusts travelling across the land: 0..1 at a world position.
float gust(vec2 p, float t) {
	float a = textureLod(noise_tex, p * 0.011 - wind_dir * t * 0.055, 0.0).r;
	float b = textureLod(noise_tex, p * 0.047 - wind_dir * t * 0.21, 0.0).r;
	return clamp((a - 0.5) * 1.9 + (b - 0.5) * 0.9 + 0.5, 0.0, 1.0);
}

// True where something stands between the camera and the hero: punch a
// dithered hole so the hero stays visible through trunks and leaves.
bool hides_hero(float view_distance, vec3 camera, vec2 screen_uv, vec2 frag) {
	float limit = distance(camera, hero_pos) - 0.7;
	vec2 d = (screen_uv - vec2(0.5, 0.56)) * vec2(2.1, 1.3);
	float hole = (1.0 - smoothstep(0.36, 0.46, length(d))) * step(view_distance, limit);
	float dither = fract(52.9829189 * fract(dot(frag, vec2(0.06711056, 0.00583715))));
	return dither < hole;
}
