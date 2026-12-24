shader_type spatial;
render_mode diffuse_lambert;
#include "common.gdshaderinc"

uniform sampler2D albedo_tex : source_color, filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D normal_tex : filter_linear_mipmap_anisotropic, repeat_enable;
uniform sampler2D moss_albedo : source_color, filter_linear_mipmap, repeat_enable;

varying vec3 wpos;
varying vec3 wn;
varying float forest;

void vertex() {
	wpos = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xyz;
	wn = normalize(mat3(MODEL_MATRIX) * NORMAL);
	forest = INSTANCE_CUSTOM.r;
}

void fragment() {
	vec3 a = texture(albedo_tex, UV).rgb;
	// Cool grey stone: the scanned rocks are desert orange.
	a = mix(vec3(dot(a, vec3(0.3, 0.6, 0.1))), a, 0.35) * vec3(0.95, 0.98, 1.08);
	float n = texture(noise_tex, wpos.xz * 0.23 + wpos.y * 0.11).r;
	float moss = smoothstep(0.5, 0.85, wn.y + (n - 0.5) * 1.3) * smoothstep(0.3, 0.6, texture(noise_tex, wpos.xz * 0.037).r + forest * 0.15);
	vec3 m = texture(moss_albedo, wpos.xz * 0.9).rgb;
	vec3 moss_c = vec3(0.06, 0.11, 0.015) * (0.5 + dot(m, vec3(1.0, 2.0, 0.4)));
	ALBEDO = mix(a * (0.85 + n * 0.4), moss_c, moss);
	// Darker where the stone meets water or ground.
	ALBEDO *= mix(0.55, 1.0, smoothstep(0.0, 0.35, wpos.y));
	NORMAL_MAP = texture(normal_tex, UV).rgb;
	ROUGHNESS = mix(mix(0.35, 0.9, smoothstep(0.0, 0.3, wpos.y)), 1.0, moss);
}
