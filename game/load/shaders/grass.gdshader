shader_type spatial;
render_mode cull_disabled, diffuse_lambert_wrap, specular_disabled;
// Instanced blades: wind waves and a distance fade by shrinking, no alpha.

uniform float fade_end = 30.0;

void vertex() {
	vec3 root = MODEL_MATRIX[3].xyz;
	float keep = 1.0 - smoothstep(fade_end * 0.75, fade_end, distance(root.xz, CAMERA_POSITION_WORLD.xz));
	VERTEX *= keep;
	float tip = UV.y;
	float wave = sin(TIME * 1.8 + root.x * 0.35 + root.z * 0.22) + 0.4 * sin(TIME * 4.1 + root.x * 1.7);
	vec3 push = vec3(0.16, 0.0, 0.09) * wave * tip * tip;
	VERTEX += inverse(mat3(MODEL_MATRIX)) * push * keep;
	NORMAL = vec3(0.0, 1.0, 0.0);
}

void fragment() {
	// Both faces keep the upward normal, so blades are lit like the ground.
	NORMAL = normalize((VIEW_MATRIX * vec4(0.0, 1.0, 0.0, 0.0)).xyz);
	ALBEDO = pow(COLOR.rgb, vec3(2.2));
	ROUGHNESS = 1.0;
}
