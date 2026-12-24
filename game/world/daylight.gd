extends Node
## Day and night cycle: sun and moon, fill light, fog, sky and water colours.

const DAY_SECONDS := 24.0 * 60.0

# hour, sky top, horizon, sun colour, sun energy, fill colour, fill energy, ambient, cloud lit, cloud shade, night
const KEYS := [
	[0.0, "0b0d24", "232a55", "9fb6f0", 0.34, "3b4788", 0.34, "28305c", "3a4378", "151a38", 1.0],
	[5.0, "141a3c", "43386a", "a9b8f0", 0.22, "46508c", 0.34, "333a66", "54508a", "23264a", 0.85],
	[6.3, "3f62a8", "f2a878", "ff9a55", 0.95, "6d78b8", 0.34, "4d4f7a", "ffb98a", "6b5f90", 0.0],
	[8.5, "3f7fd0", "d9dcdc", "ffdcae", 1.55, "86a6e0", 0.38, "5b6a90", "fff0dc", "8496bc", 0.0],
	[13.0, "2f70cc", "b7d3ea", "fff0d8", 1.7, "8fb4ea", 0.42, "647598", "ffffff", "8fa4c8", 0.0],
	[17.3, "3b6cbc", "f1cf9e", "ffc47a", 1.65, "8494d0", 0.36, "5a5c86", "ffe2b8", "8079a4", 0.0],
	[18.8, "34407e", "ff9a62", "ff7d40", 1.0, "6a62a8", 0.34, "46406c", "ff9e6e", "58477e", 0.0],
	[20.0, "171430", "4b3566", "a9c4ff", 0.24, "48468c", 0.34, "332e5c", "5a4678", "221d42", 0.75],
	[24.0, "0b0d24", "232a55", "9fb6f0", 0.34, "3b4788", 0.34, "28305c", "3a4378", "151a38", 1.0],
]

var hour := 8.0
var running := true
var night := 0.0
var sun := DirectionalLight3D.new()
var fill := DirectionalLight3D.new()
var environment := Environment.new()

var _sky := ShaderMaterial.new()

func _ready() -> void:
	_sky.shader = load("res://world/shaders/sky.gdshader")
	var sky := Sky.new()
	sky.sky_material = _sky
	sky.radiance_size = Sky.RADIANCE_SIZE_32
	sky.process_mode = Sky.PROCESS_MODE_INCREMENTAL
	environment.background_mode = Environment.BG_SKY
	environment.sky = sky
	environment.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	environment.reflected_light_source = Environment.REFLECTION_SOURCE_DISABLED
	environment.tonemap_mode = Environment.TONE_MAPPER_FILMIC
	environment.tonemap_exposure = 1.05
	environment.tonemap_white = 4.0
	environment.fog_enabled = true
	environment.fog_mode = Environment.FOG_MODE_EXPONENTIAL
	environment.fog_sky_affect = 0.0
	environment.adjustment_enabled = true
	environment.adjustment_contrast = 1.07
	environment.adjustment_saturation = 1.08
	environment.glow_intensity = 0.55
	environment.glow_bloom = 0.06
	environment.glow_blend_mode = Environment.GLOW_BLEND_MODE_SOFTLIGHT
	environment.glow_hdr_threshold = 0.95
	var world := WorldEnvironment.new()
	world.environment = environment
	add_child(world)
	sun.shadow_enabled = true
	sun.shadow_blur = 1.2
	sun.shadow_opacity = 0.78
	sun.directional_shadow_blend_splits = true
	sun.directional_shadow_fade_start = 0.85
	add_child(sun)
	fill.shadow_enabled = false
	fill.light_specular = 0.0
	fill.sky_mode = DirectionalLight3D.SKY_MODE_LIGHT_ONLY
	add_child(fill)
	apply(0.0)

func apply(delta: float) -> void:
	if running:
		hour = fposmod(hour + delta * 24.0 / DAY_SECONDS, 24.0)
	var i := 0
	while i < KEYS.size() - 2 and hour >= float(KEYS[i + 1][0]):
		i += 1
	var a: Array = KEYS[i]
	var b: Array = KEYS[i + 1]
	var t := clampf((hour - a[0]) / (b[0] - a[0]), 0.0, 1.0)
	var mix := func(k: int) -> Color: return Color(a[k] as String).lerp(Color(b[k] as String), t)
	var top: Color = mix.call(1)
	var horizon: Color = mix.call(2)
	var light: Color = mix.call(3)
	var energy := lerpf(a[4], b[4], t)
	night = lerpf(a[10], b[10], t)

	# The sun rises in the east and passes south; at night the same light is the moon.
	var day_t := (hour - 6.0) / 13.6
	var is_day := day_t > 0.0 and day_t < 1.0
	if not is_day:
		day_t = fposmod(hour - 19.6, 24.0) / 10.4
	var azimuth := lerpf(PI * 0.5, -PI * 0.5, day_t) - 0.45
	var elevation := 0.07 + sin(day_t * PI) * (0.9 if is_day else 0.7)
	var dir := Vector3(sin(azimuth) * cos(elevation), sin(elevation), cos(azimuth) * cos(elevation)).normalized()
	sun.look_at_from_position(Vector3.ZERO, -dir)
	sun.light_color = light
	# Dips to zero when the sun hands over to the moon.
	sun.light_energy = energy * smoothstep(0.0, 0.06, minf(day_t, 1.0 - day_t) + 0.012)
	fill.look_at_from_position(Vector3.ZERO, -Vector3(-dir.x, 0.7, -dir.z).normalized())
	fill.light_color = mix.call(5)
	fill.light_energy = lerpf(a[6], b[6], t) * 1.35
	environment.ambient_light_color = mix.call(7)
	environment.ambient_light_energy = 1.7 + night * 2.4

	# Morning and evening haze sits in the low ground.
	var haze := maxf(0.0, 1.0 - absf(hour - 6.8) / 2.6) + 0.5 * maxf(0.0, 1.0 - absf(hour - 19.0) / 1.8)
	environment.fog_light_color = horizon.lerp(top, 0.35)
	environment.fog_density = 0.00045 + haze * 0.0006
	environment.fog_sun_scatter = 0.22 + haze * 0.2
	environment.fog_height = 3.0
	environment.fog_height_density = 0.012 + haze * 0.075
	environment.fog_aerial_perspective = 0.55

	RenderingServer.global_shader_parameter_set(&"sun_dir", dir)
	RenderingServer.global_shader_parameter_set(&"sun_light", Vector3(light.r, light.g, light.b) * minf(energy, 1.0))
	RenderingServer.global_shader_parameter_set(&"sky_top", Vector3(top.srgb_to_linear().r, top.srgb_to_linear().g, top.srgb_to_linear().b))
	var h := horizon.srgb_to_linear()
	RenderingServer.global_shader_parameter_set(&"sky_horizon", Vector3(h.r, h.g, h.b))
	_sky.set_shader_parameter(&"cloud_lit", mix.call(8))
	_sky.set_shader_parameter(&"cloud_shade", mix.call(9))
	_sky.set_shader_parameter(&"night", night)

## Strength of light shafts: low sun or thin morning mist.
func shaft_strength() -> float:
	var low := maxf(0.0, 1.0 - absf(hour - 7.8) / 2.4) + maxf(0.0, 1.0 - absf(hour - 17.8) / 2.0)
	return (0.05 + 0.13 * clampf(low, 0.0, 1.0)) * (1.0 - night)
