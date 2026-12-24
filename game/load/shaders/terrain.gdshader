shader_type spatial;
render_mode diffuse_lambert_wrap, specular_disabled;
// Vertex colour carries palette and baked occlusion, textures carry the grain.

uniform sampler2D detail_albedo : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D detail_normal : hint_normal, filter_linear_mipmap_anisotropic, repeat_enable;

varying vec2 world_uv;

void vertex() {
	world_uv = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xz;
}

void fragment() {
	float near_grain = texture(detail_albedo, world_uv * 0.35).r;
	float far_grain = texture(detail_albedo, world_uv * 0.043).r;
	ALBEDO = pow(COLOR.rgb, vec3(2.2)) * (0.55 + near_grain * 0.35 + far_grain * 0.35);
	NORMAL_MAP = texture(detail_normal, world_uv * 0.35).rgb;
	NORMAL_MAP_DEPTH = 0.8;
	ROUGHNESS = 1.0;
}
