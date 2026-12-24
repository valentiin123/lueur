shader_type spatial;
render_mode diffuse_lambert_wrap, specular_disabled, alpha_to_coverage, cull_back;
// Shell fur: all layers in one mesh. COLOR.r = layer (0..1], COLOR.g = length / 5 cm.

uniform sampler2D fur_noise : filter_linear_mipmap, repeat_enable;
uniform vec3 tip_color : source_color = vec3(0.76, 0.76, 0.8);
uniform vec3 root_color : source_color = vec3(0.5, 0.49, 0.65);

void vertex() {
	float layer = COLOR.r;
	VERTEX += NORMAL * layer * COLOR.g * 0.05;
	VERTEX += vec3(0.008 * sin(TIME * 3.0 + VERTEX.y * 9.0), -0.006, 0.012) * layer * layer;
}

void fragment() {
	float strand = texture(fur_noise, UV * vec2(1.0, 0.75), -0.7).r;
	ALPHA = clamp((strand - COLOR.r * 0.8) * 5.0 + 0.5, 0.0, 1.0);
	ALPHA_SCISSOR_THRESHOLD = 0.5;
	ALPHA_ANTIALIASING_EDGE = 0.3;
	ALPHA_TEXTURE_COORDINATE = UV * vec2(256.0, 192.0);
	// Darker between strands: reads as fur even where shells are dense.
	ALBEDO = mix(root_color, tip_color, clamp(COLOR.r * 0.6 + strand * 0.55, 0.0, 1.0));
	ROUGHNESS = 1.0;
	}
