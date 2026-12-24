shader_type spatial;
render_mode cull_back, diffuse_lambert_wrap, specular_disabled;
#include "common.gdshaderinc"

uniform sampler2D strands : filter_linear_mipmap, repeat_enable;
uniform float fur_length = 0.1;
uniform vec3 fur_color : source_color = vec3(0.72, 0.72, 0.75);
uniform vec3 root_color : source_color = vec3(0.3, 0.28, 0.42);

varying float layer;
varying float up;

void vertex() {
	layer = COLOR.r;
	up = normalize(mat3(MODEL_MATRIX) * NORMAL).y;
	float g = gust((MODEL_MATRIX * vec4(VERTEX, 1.0)).xz, TIME);
	vec3 comb = vec3(wind_dir.x, -0.55, wind_dir.y) * (0.45 + g * 0.5);
	comb = inverse(mat3(MODEL_MATRIX)) * comb;
	// Uneven tufts break the outline.
	float tuft = 0.65 + 0.7 * textureLod(noise_tex, UV * vec2(3.0, 4.0), 0.0).r;
	VERTEX += (NORMAL + comb * layer) * layer * fur_length * COLOR.g * tuft;
	COLOR = vec4(1.0);
}

void fragment() {
	float s = texture(strands, UV * vec2(2.4, 1.8)).r;
	ALPHA = step(layer * 0.95, s);
	ALPHA_SCISSOR_THRESHOLD = 0.5;
	// Darker belly, lighter back: the ball keeps its volume under any light.
	ALBEDO = mix(root_color, fur_color, smoothstep(0.0, 0.8, layer)) * mix(0.55, 1.05, smoothstep(-0.8, 0.8, up));
	BACKLIGHT = vec3(0.18, 0.18, 0.22);
	RIM = 0.3;
	AO = mix(0.5, 1.0, layer);
	ROUGHNESS = 1.0;
}
