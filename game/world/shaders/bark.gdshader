shader_type spatial;
render_mode diffuse_lambert;
#include "common.gdshaderinc"

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D normal_tex : filter_linear_mipmap_anisotropic, repeat_enable;
uniform vec3 tint : source_color = vec3(1.0);

varying float ao;

void vertex() {
	vec3 root = (MODEL_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	float g = gust(root.xz, TIME);
	float phase = root.x * 0.7 + root.z * 0.9 + VERTEX.y * 0.9 + VERTEX.x * 1.3;
	vec3 offs = vec3(wind_dir.x, 0.0, wind_dir.y) * (g * g * 0.34 + sin(TIME * 1.3 + phase) * 0.05) * COLOR.r;
	VERTEX += inverse(mat3(MODEL_MATRIX)) * offs * wind_strength;
	ao = COLOR.b;
	COLOR = vec4(1.0);
}

void fragment() {
	ALBEDO = texture(albedo_tex, UV).rgb * tint * ao;
	NORMAL_MAP = texture(normal_tex, UV).rgb;
	ROUGHNESS = 0.95;
}
