extends Node3D
## Air around the hero: pollen, fireflies, falling leaves, light shafts, and the
## mirrored camera that feeds the water reflection.

const Flora := preload("res://world/flora.gd")
const SHAFTS := 26
const SHAFT_CELL := 9.0

var mirror := SubViewport.new()
var mirror_camera := Camera3D.new()
var water_material: ShaderMaterial

var _pollen: GPUParticles3D
var _fireflies: GPUParticles3D
var _leaves: GPUParticles3D
var _shafts := MultiMeshInstance3D.new()
var _shaft_material: ShaderMaterial
var _shaft_center := Vector2i(1 << 20, 0)
var reflections := true

func _ready() -> void:
	_pollen = _particles(260, 9.0, Vector3(16, 3, 16), _dot(Color(1.0, 0.92, 0.62, 0.75), true), 0.035,
			Vector3(0.25, 0.02, 0.18), 0.7)
	_fireflies = _particles(160, 6.0, Vector3(18, 1.6, 18), _dot(Color(0.75, 1.0, 0.45, 1.0), true), 0.085,
			Vector3(0.0, 0.03, 0.0), 1.6)
	var leaf := StandardMaterial3D.new()
	leaf.albedo_texture = Flora.tex("leaves_birch.png")
	leaf.uv1_scale = Vector3(0.22, 0.22, 1.0)
	leaf.uv1_offset = Vector3(0.39, 0.25, 0.0)
	leaf.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA_SCISSOR
	leaf.cull_mode = BaseMaterial3D.CULL_DISABLED
	leaf.albedo_color = Color(1.3, 1.05, 0.55)
	leaf.billboard_mode = BaseMaterial3D.BILLBOARD_PARTICLES
	leaf.billboard_keep_scale = true
	_leaves = _particles(70, 8.0, Vector3(14, 0.5, 14), leaf, 0.14, Vector3(0.6, -0.45, 0.3), 1.2)

	var quad := QuadMesh.new()
	quad.size = Vector2(1.0, 1.0)
	quad.center_offset = Vector3(0.0, 0.5, 0.0)
	_shaft_material = Flora.shader_material("shaft")
	quad.material = _shaft_material
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.use_custom_data = true
	mm.mesh = quad
	mm.instance_count = SHAFTS
	_shafts.multimesh = mm
	_shafts.layers = 2
	_shafts.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	# Vertices move along the sun ray in the shader.
	_shafts.custom_aabb = AABB(Vector3(-200, -100, -200), Vector3(400, 400, 400))
	add_child(_shafts)

	mirror.size = Vector2i(512, 256)
	mirror.render_target_update_mode = SubViewport.UPDATE_ALWAYS
	mirror.positional_shadow_atlas_size = 0
	mirror.mesh_lod_threshold = 6.0
	add_child(mirror)
	# Layer 1 only: terrain, trees and rocks. No grass, no water.
	mirror_camera.cull_mask = 1
	mirror_camera.far = 2500.0
	mirror.add_child(mirror_camera)

func _dot(color: Color, additive: bool) -> StandardMaterial3D:
	var m := StandardMaterial3D.new()
	m.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	m.billboard_mode = BaseMaterial3D.BILLBOARD_PARTICLES
	m.billboard_keep_scale = true
	m.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	if additive:
		m.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	m.albedo_color = color
	m.vertex_color_use_as_albedo = true
	var dot := GradientTexture2D.new()
	dot.gradient = Gradient.new()
	dot.gradient.offsets = PackedFloat32Array([0.0, 0.3, 1.0])
	dot.gradient.colors = PackedColorArray([Color.WHITE, Color(1, 1, 1, 0.5), Color(1, 1, 1, 0)])
	dot.fill = GradientTexture2D.FILL_RADIAL
	dot.fill_from = Vector2(0.5, 0.5)
	dot.fill_to = Vector2(0.5, 0.0)
	m.albedo_texture = dot
	return m

func _particles(amount: int, life: float, box: Vector3, material: Material, size: float,
		gravity: Vector3, turbulence: float) -> GPUParticles3D:
	var process := ParticleProcessMaterial.new()
	process.emission_shape = ParticleProcessMaterial.EMISSION_SHAPE_BOX
	process.emission_box_extents = box
	process.gravity = gravity
	process.turbulence_enabled = true
	process.turbulence_noise_strength = turbulence
	process.turbulence_noise_scale = 3.0
	process.turbulence_influence_min = 0.03
	process.turbulence_influence_max = 0.12
	process.scale_min = 0.5
	process.scale_max = 1.4
	process.angle_min = -180.0
	process.angle_max = 180.0
	var fade := Curve.new()
	fade.add_point(Vector2(0.0, 0.0))
	fade.add_point(Vector2(0.15, 1.0))
	fade.add_point(Vector2(0.8, 1.0))
	fade.add_point(Vector2(1.0, 0.0))
	var curve := CurveTexture.new()
	curve.curve = fade
	process.scale_curve = curve
	var quad := QuadMesh.new()
	quad.size = Vector2(size, size)
	quad.material = material
	var p := GPUParticles3D.new()
	p.amount = amount
	p.lifetime = life
	p.preprocess = life
	p.process_material = process
	p.draw_pass_1 = quad
	p.local_coords = false
	p.layers = 2
	p.visibility_aabb = AABB(Vector3(-30, -10, -30), Vector3(60, 24, 60))
	add_child(p)
	return p

func update(focus: Vector3, camera: Camera3D, night: float, shaft: float, forest: float, stream: Node3D) -> void:
	_pollen.position = focus + Vector3(0, 1.5, 0)
	_pollen.emitting = night < 0.5
	_fireflies.position = focus + Vector3(0, 0.9, 0)
	_fireflies.emitting = night >= 0.5
	_leaves.position = focus + Vector3(-3.0, 6.0, -1.0)
	_leaves.emitting = forest > 0.25
	_shaft_material.set_shader_parameter(&"strength", shaft * (0.6 + forest))
	_shafts.visible = shaft > 0.01
	var cell := Vector2i(floori(focus.x / SHAFT_CELL), floori(focus.z / SHAFT_CELL))
	if cell != _shaft_center:
		_shaft_center = cell
		var rng := RandomNumberGenerator.new()
		for i in SHAFTS:
			# Anchored to the world: a shaft does not follow the hero.
			var key := Vector2i(cell.x + i % 5 - 2, cell.y + i / 5 - 2)
			rng.seed = hash(key) + i / 25
			var x := (key.x + rng.randf()) * SHAFT_CELL
			var z := (key.y + rng.randf()) * SHAFT_CELL
			_shafts.multimesh.set_instance_transform(i, Transform3D(Basis(), Vector3(x, stream.height(x, z) - 0.4, z)))
			_shafts.multimesh.set_instance_custom_data(i, Color(rng.randf(), 0, 0, 0))

	var on: bool = reflections and water_material != null and stream.water_near(camera.global_position, 160.0)
	mirror.render_target_update_mode = SubViewport.UPDATE_ALWAYS if on else SubViewport.UPDATE_DISABLED
	if water_material:
		water_material.set_shader_parameter(&"reflection_on", 1.0 if on else 0.0)
		water_material.set_shader_parameter(&"reflection", mirror.get_texture())
	var view := camera.get_viewport().get_visible_rect().size
	var width := 640
	mirror.size = Vector2i(width, maxi(2, int(width * view.y / maxf(1.0, view.x))))
	var eye := camera.global_position
	var forward := -camera.global_basis.z
	eye.y = -eye.y
	forward.y = -forward.y
	mirror_camera.fov = camera.fov
	mirror_camera.look_at_from_position(eye, eye + forward)
