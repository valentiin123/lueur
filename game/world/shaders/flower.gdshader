shader_type spatial;
render_mode cull_disabled, diffuse_lambert_wrap, specular_disabled;
#include "common.gdshaderinc"

varying vec3 c;

void vertex() {
	vec3 root = (MODEL_MATRIX * vec4(0.0, 0.0, 0.0, 1.0)).xyz;
	float d = distance(root.xz, CAMERA_POSITION_WORLD.xz);
	VERTEX *= 1.0 - smoothstep(34.0, 44.0, d);
	float g = gust(root.xz, TIME);
	float bend = UV.y * UV.y;
	vec2 push = wind_dir * (g * g * 0.25 + 0.03 * sin(TIME * 3.0 + INSTANCE_CUSTOM.r * 30.0)) * wind_strength;
	vec2 away = (MODEL_MATRIX * vec4(VERTEX, 1.0)).xz - hero_pos.xz;
	push += normalize(away + vec2(0.001)) * (1.0 - smoothstep(0.2, 1.0, length(away))) * 0.5;
	VERTEX += inverse(mat3(MODEL_MATRIX)) * vec3(push.x, -length(push) * 0.3, push.y) * bend * 0.45;
	c = COLOR.rgb;
	COLOR = vec4(1.0);
}

void fragment() {
	ALBEDO = c * (0.9 + 0.2 * UV.x);
	if (!FRONT_FACING) {
		NORMAL = -NORMAL;
	}
	BACKLIGHT = c * 0.5;
	ROUGHNESS = 1.0;
}
