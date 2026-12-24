shader_type canvas_item;

uniform float strength = 0.32;

void fragment() {
	vec2 d = (UV - 0.5) * vec2(1.15, 1.0);
	COLOR = vec4(0.03, 0.02, 0.08, smoothstep(0.32, 0.82, length(d)) * strength);
}
