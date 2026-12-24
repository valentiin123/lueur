shader_type spatial;
render_mode cull_disabled, depth_draw_opaque, diffuse_lambert_wrap, specular_schlick_ggx;
#include "common.gdshaderinc"

uniform sampler2D leaves : source_color, filter_linear_mipmap, repeat_disable;
uniform vec3 tint : source_color = vec3(1.0);
uniform float sway = 1.0;

varying float ao;
varying float var_tint;

void vertex() {
	vec3 root = (MODEL_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	float g = gust(root.xz, TIME);
	float weight = COLOR.r * sway;
	float phase = root.x * 0.7 + root.z * 0.9 + VERTEX.y * 0.9 + VERTEX.x * 1.3;
	vec3 offs = vec3(wind_dir.x, 0.0, wind_dir.y) * (g * g * 0.34 + sin(TIME * 1.3 + phase) * 0.05) * weight;
	offs += vec3(sin(TIME * 4.3 + phase * 3.0), sin(TIME * 5.1 + phase * 2.0), sin(TIME * 3.7 + phase * 4.0))
			* COLOR.g * 0.035 * (0.4 + g) * sway;
	offs *= wind_strength;
	VERTEX += inverse(mat3(MODEL_MATRIX)) * offs;
	ao = COLOR.b;
	var_tint = INSTANCE_CUSTOM.r;
	COLOR = vec4(1.0);
}

void fragment() {
	if (!IN_SHADOW_PASS && hides_hero(length(VERTEX), CAMERA_POSITION_WORLD, SCREEN_UV, FRAGCOORD.xy)) {
		discard;
	}
	vec4 t = texture(leaves, UV);
	// Keep coverage in the distance: mipmaps thin out alpha.
	vec2 texel = UV * vec2(textureSize(leaves, 0));
	float mip = max(0.0, 0.5 * log2(max(dot(dFdx(texel), dFdx(texel)), dot(dFdy(texel), dFdy(texel)))));
	float a = t.a * (1.0 + mip * 0.3);
	ALPHA = a;
	ALPHA_SCISSOR_THRESHOLD = 0.45;
	ALPHA_ANTIALIASING_EDGE = 0.25;
	ALPHA_TEXTURE_COORDINATE = texel;
	vec3 hue = mix(vec3(0.86, 0.96, 1.0), vec3(1.2, 1.05, 0.72), var_tint * var_tint);
	vec3 c = t.rgb * tint * hue;
	ALBEDO = c * mix(0.4, 1.1, ao);
	if (!FRONT_FACING) {
		NORMAL = -NORMAL;
	}
	BACKLIGHT = c * vec3(0.9, 1.0, 0.4) * (0.35 + ao * 0.5);
	ROUGHNESS = 0.75;
	SPECULAR = 0.2;
}
