shader_type spatial;
render_mode diffuse_lambert_wrap, specular_disabled;
// COLOR.a is the wind weight (0 on trunks).

uniform sampler2D detail_albedo : source_color, filter_linear_mipmap, repeat_enable;

void vertex() {
	vec3 root = MODEL_MATRIX[3].xyz;
	float wave = sin(TIME * 1.3 + root.x * 0.3 + VERTEX.y * 0.8) + 0.3 * sin(TIME * 5.0 + VERTEX.x * 6.0);
	VERTEX.xz += vec2(0.07, 0.04) * wave * COLOR.a;
}

void fragment() {
	ALBEDO = pow(COLOR.rgb, vec3(2.2)) * (0.45 + 0.65 * texture(detail_albedo, UV).r);
	ROUGHNESS = 1.0;
}
