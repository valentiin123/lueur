shader_type spatial;
render_mode unshaded, blend_add, cull_disabled, depth_draw_never, shadows_disabled, fog_disabled;
#include "common.gdshaderinc"

uniform float strength = 0.1;

varying vec3 wpos;

void vertex() {
	// The ribbon lies along the sun ray and turns around it to face the camera.
	vec3 base = MODEL_MATRIX[3].xyz;
	vec3 axis = sun_dir;
	vec3 side = normalize(cross(axis, CAMERA_POSITION_WORLD - base));
	float width = 0.5 + INSTANCE_CUSTOM.r * 1.4;
	wpos = base + side * VERTEX.x * width + axis * VERTEX.y * 14.0;
	POSITION = PROJECTION_MATRIX * VIEW_MATRIX * vec4(wpos, 1.0);
}

void fragment() {
	float x = 1.0 - abs(UV.x * 2.0 - 1.0);
	float a = x * x * smoothstep(0.0, 0.25, UV.y) * (1.0 - smoothstep(0.45, 1.0, UV.y));
	float n = texture(noise_tex, vec2(wpos.x + wpos.z, wpos.y) * 0.06 + TIME * 0.012).r;
	vec3 v = normalize(wpos - CAMERA_POSITION_WORLD);
	float towards = pow(max(dot(v, sun_dir), 0.0), 3.0);
	float close = smoothstep(2.0, 9.0, distance(wpos, CAMERA_POSITION_WORLD));
	ALBEDO = sun_light * a * (n * 1.6 - 0.35) * strength * (0.25 + towards) * close;
	ALPHA = 1.0;
}
