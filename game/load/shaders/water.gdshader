shader_type spatial;
render_mode specular_schlick_ggx;
// Opaque water: two scrolling normal maps and the reflection probe. No screen or depth reads.

uniform sampler2D water_normal : hint_normal, filter_linear_mipmap, repeat_enable;

varying vec2 world_uv;

void vertex() {
	world_uv = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xz;
	VERTEX.y += 0.04 * sin(TIME * 1.4 + world_uv.x * 0.6) * sin(TIME + world_uv.y * 0.5);
}

void fragment() {
	vec3 a = texture(water_normal, world_uv * 0.11 + TIME * vec2(0.021, 0.013)).rgb;
	vec3 b = texture(water_normal, world_uv * 0.23 - TIME * vec2(0.017, 0.024)).rgb;
	NORMAL_MAP = (a + b) * 0.5;
	NORMAL_MAP_DEPTH = 0.7;
	float fresnel = pow(1.0 - clamp(dot(NORMAL, VIEW), 0.0, 1.0), 4.0);
	ALBEDO = mix(vec3(0.05, 0.35, 0.39), vec3(0.45, 0.6, 0.72), fresnel);
	ROUGHNESS = 0.08;
	METALLIC = 0.3;
}
