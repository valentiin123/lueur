extends Node3D
## Representative open-world slice: terrain chunks, streamed grass, trees with
## two levels of detail, lake, sun with shadows, fog, local lights, particles.

const HALF := 160.0
const CHUNK := 64.0
const LAKE := Vector2(20.0, -10.0)
const WATER_Y := -0.6
const GRASS_TILE := 10.0
const GRASS_RING := 7
const GRASS_BASE := 240
const PATH_PERIOD := 60.0

var sun: DirectionalLight3D
var environment: Environment
var particles: GPUParticles3D
var lights: Array[OmniLight3D] = []
var grass_root := Node3D.new()
var tree_root := Node3D.new()
var water: MeshInstance3D

var _noise := FastNoiseLite.new()
var _grass_tiles := {} # Vector2i -> MultiMeshInstance3D
var _grass_free: Array[MultiMeshInstance3D] = []
var _grass_queue: Array[Vector2i] = []
var _grass_count := GRASS_BASE
var _rng := RandomNumberGenerator.new()

func _ready() -> void:
	_noise.seed = 1234
	_noise.frequency = 0.018
	_noise.fractal_octaves = 3
	_build_sky()
	_build_terrain()
	_build_water()
	add_child(grass_root)
	add_child(tree_root)
	_build_grass_pool()
	_build_trees()
	_build_rocks()
	_build_lights()
	_build_particles()

# --- Ground -----------------------------------------------------------------

func height(x: float, z: float) -> float:
	var h := _noise.get_noise_2d(x, z) * 7.0 + _noise.get_noise_2d(x * 3.0, z * 3.0) * 0.7 + 1.0
	var d := Vector2(x, z).distance_to(LAKE)
	# Flat shore ring for the running loop, then the lake basin.
	h = lerpf(0.3 + h * 0.15, h, smoothstep(38.0, 60.0, d))
	return lerpf(-2.2, h, smoothstep(17.0, 29.0, d))

## Point of the closed loop followed by the hero; t in seconds.
func path_point(t: float) -> Vector3:
	var a := TAU * t / PATH_PERIOD
	var r := 34.0 + 4.0 * sin(3.0 * a)
	var p := LAKE + Vector2(cos(a), sin(a)) * r
	return Vector3(p.x, height(p.x, p.y), p.y)

func _ground_color(x: float, z: float, h: float) -> Color:
	var warm := clampf(_noise.get_noise_2d(x * 0.6 + 90.0, z * 0.6) * 2.5 + 0.3, 0.0, 1.0)
	var c := Color("8db36a").lerp(Color("d29a5b"), warm)
	c = c.lerp(Color("9a8f9c"), smoothstep(4.0, 6.0, h))
	c = c.lerp(Color("c2ad8a"), 1.0 - smoothstep(WATER_Y, WATER_Y + 0.5, h))
	var occlusion := clampf(0.85 + _noise.get_noise_2d(x * 4.0, z * 4.0) * 0.4, 0.6, 1.0)
	return c * occlusion

func _build_terrain() -> void:
	var material := ShaderMaterial.new()
	material.shader = load("res://load/shaders/terrain.gdshader")
	material.set_shader_parameter("detail_albedo", load("res://load/textures/detail_albedo.png"))
	material.set_shader_parameter("detail_normal", load("res://load/textures/detail_normal.png"))
	var n := int(HALF * 2.0 / CHUNK)
	for cz in n:
		for cx in n:
			var origin := Vector2(cx, cz) * CHUNK - Vector2(HALF, HALF)
			var center := origin + Vector2(CHUNK, CHUNK) * 0.5
			for lod in 2:
				var mi := MeshInstance3D.new()
				mi.mesh = _terrain_mesh(center, 32 if lod == 0 else 12)
				mi.material_override = material
				mi.position = Vector3(center.x, 0.0, center.y)
				mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
				if lod == 0:
					mi.visibility_range_end = 80.0
				else:
					mi.visibility_range_begin = 80.0
				add_child(mi)

func _terrain_mesh(center: Vector2, quads: int) -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var step := CHUNK / quads
	for j in quads + 1:
		for i in quads + 1:
			var x := center.x - CHUNK * 0.5 + i * step
			var z := center.y - CHUNK * 0.5 + j * step
			var h := height(x, z)
			var normal := Vector3(height(x - 1.0, z) - height(x + 1.0, z), 2.0,
					height(x, z - 1.0) - height(x, z + 1.0)).normalized()
			st.set_normal(normal)
			st.set_tangent(Plane(Vector3.RIGHT.slide(normal).normalized(), 1.0))
			st.set_color(_ground_color(x, z, h))
			st.set_uv(Vector2(x, z))
			st.add_vertex(Vector3(x - center.x, h, z - center.y))
	for j in quads:
		for i in quads:
			var a := j * (quads + 1) + i
			var b := a + quads + 1
			for index in [a, a + 1, b, a + 1, b + 1, b]:
				st.add_index(index)
	return st.commit()

func _build_water() -> void:
	var plane := PlaneMesh.new()
	plane.size = Vector2(60.0, 60.0)
	plane.subdivide_width = 30
	plane.subdivide_depth = 30
	var material := ShaderMaterial.new()
	material.shader = load("res://load/shaders/water.gdshader")
	material.set_shader_parameter("water_normal", load("res://load/textures/water_normal.png"))
	water = MeshInstance3D.new()
	water.mesh = plane
	water.material_override = material
	water.position = Vector3(LAKE.x, WATER_Y, LAKE.y)
	water.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(water)
	var probe := ReflectionProbe.new()
	probe.position = Vector3(LAKE.x, 4.0, LAKE.y)
	probe.size = Vector3(70.0, 24.0, 70.0)
	probe.update_mode = ReflectionProbe.UPDATE_ONCE
	add_child(probe)

# --- Grass ------------------------------------------------------------------

func _grass_clump() -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	for blade in 3:
		var turn := Basis(Vector3.UP, blade * 2.1)
		var base := turn * Vector3(0.07, 0.0, 0.0)
		var side := turn * Vector3(0.0, 0.0, 0.028)
		var mid := base + turn * Vector3(0.04, 0.24, 0.0)
		var tip := base + turn * Vector3(0.13, 0.42, 0.0)
		var points := [base - side, base + side, mid + side * 0.6,
				base - side, mid + side * 0.6, mid - side * 0.6,
				mid - side * 0.6, mid + side * 0.6, tip]
		for p in points:
			var up: float = p.y / 0.42
			st.set_uv(Vector2(0.0, up))
			st.set_color(Color(0.55, 0.55, 0.55).lerp(Color(1.15, 1.15, 1.0), up))
			st.add_vertex(p)
	return st.commit()

func _build_grass_pool() -> void:
	var material := ShaderMaterial.new()
	material.shader = load("res://load/shaders/grass.gdshader")
	var clump := _grass_clump()
	clump.surface_set_material(0, material)
	for i in GRASS_RING * GRASS_RING:
		var mm := MultiMesh.new()
		mm.transform_format = MultiMesh.TRANSFORM_3D
		mm.use_colors = true
		mm.mesh = clump
		mm.instance_count = GRASS_BASE * 2
		var mi := MultiMeshInstance3D.new()
		mi.multimesh = mm
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		mi.visible = false
		grass_root.add_child(mi)
		_grass_free.append(mi)

func set_grass_density(density: float) -> void:
	_grass_count = int(GRASS_BASE * density)
	for mi: MultiMeshInstance3D in _grass_tiles.values():
		mi.multimesh.visible_instance_count = _grass_count

## Keeps a ring of tiles around the camera, like the streaming of the real game.
func update_grass(around: Vector3, budget: int = 2) -> void:
	var center := Vector2i(floori(around.x / GRASS_TILE), floori(around.z / GRASS_TILE))
	var half := GRASS_RING / 2
	for key: Vector2i in _grass_tiles.keys():
		if absi(key.x - center.x) > half or absi(key.y - center.y) > half:
			var old: MultiMeshInstance3D = _grass_tiles[key]
			old.visible = false
			_grass_free.append(old)
			_grass_tiles.erase(key)
	_grass_queue.clear()
	for dz in range(-half, half + 1):
		for dx in range(-half, half + 1):
			var key := center + Vector2i(dx, dz)
			if not _grass_tiles.has(key):
				_grass_queue.append(key)
	_grass_queue.sort_custom(func(a: Vector2i, b: Vector2i) -> bool:
		return (a - center).length_squared() < (b - center).length_squared())
	for i in mini(budget, _grass_queue.size()):
		_fill_grass(_grass_queue[i])

func _fill_grass(key: Vector2i) -> void:
	var mi: MultiMeshInstance3D = _grass_free.pop_back()
	if mi == null:
		return
	_rng.seed = hash(key)
	var origin := Vector3(key.x * GRASS_TILE, 0.0, key.y * GRASS_TILE)
	var mm := mi.multimesh
	for i in mm.instance_count:
		var x := origin.x + _rng.randf() * GRASS_TILE
		var z := origin.z + _rng.randf() * GRASS_TILE
		var h := height(x, z)
		var s := _rng.randf_range(0.6, 1.25) if h > WATER_Y + 0.2 else 0.0
		var basis := Basis(Vector3.UP, _rng.randf() * TAU).scaled(Vector3(s, s, s))
		mm.set_instance_transform(i, Transform3D(basis, Vector3(x, h, z) - origin))
		mm.set_instance_color(i, _ground_color(x, z, h) * 1.15)
	mm.visible_instance_count = _grass_count
	mi.position = origin
	mi.visible = true
	_grass_tiles[key] = mi

# --- Trees and rocks --------------------------------------------------------

func _append(st: SurfaceTool, mesh: PrimitiveMesh, xf: Transform3D, color: Color, wind: float, lumpy: float = 0.0) -> void:
	var arrays := mesh.get_mesh_arrays()
	var vertices: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
	var normals: PackedVector3Array = arrays[Mesh.ARRAY_NORMAL]
	var uvs: PackedVector2Array = arrays[Mesh.ARRAY_TEX_UV]
	for index: int in arrays[Mesh.ARRAY_INDEX]:
		var v := vertices[index]
		if lumpy > 0.0:
			v += normals[index] * sin(v.x * 9.0) * sin(v.y * 7.0 + v.z * 8.0) * lumpy
		var p := xf * v
		var shade := clampf(0.8 + normals[index].y * 0.25, 0.55, 1.0)
		st.set_normal((xf.basis.inverse().transposed() * normals[index]).normalized())
		st.set_color(Color(color.r * shade, color.g * shade, color.b * shade, wind))
		st.set_uv(uvs[index] * 3.0)
		st.add_vertex(p)

func _cone(bottom: float, top: float, h: float, segments: int, rings: int) -> CylinderMesh:
	var m := CylinderMesh.new()
	m.bottom_radius = bottom
	m.top_radius = top
	m.height = h
	m.radial_segments = segments
	m.rings = rings
	m.cap_top = false
	return m

func _ball(radius: float, segments: int, rings: int) -> SphereMesh:
	var m := SphereMesh.new()
	m.radius = radius
	m.height = radius * 2.0
	m.radial_segments = segments
	m.rings = rings
	return m

func _tree_mesh(pine: bool, detailed: bool) -> ArrayMesh:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var seg := 12 if detailed else 5
	_append(st, _cone(0.24, 0.13, 2.0, 8 if detailed else 4, 2 if detailed else 0),
			Transform3D(Basis(), Vector3(0, 1.0, 0)), Color("6e5263"), 0.0)
	if pine:
		var tiers := 4 if detailed else 2
		for i in tiers:
			var k := float(i) / tiers
			_append(st, _cone(1.5 - k * 1.0, 0.0, 1.5 if detailed else 2.2, seg, 3 if detailed else 0),
					Transform3D(Basis(), Vector3(0, 1.8 + k * 2.6, 0)), Color("4f7f63"), 0.4 + k)
	else:
		var blobs := [Vector3(0, 2.7, 0), Vector3(0.75, 2.35, 0.2), Vector3(-0.65, 2.4, -0.35), Vector3(0.05, 3.35, 0.1)]
		for i in (blobs.size() if detailed else 1):
			_append(st, _ball(1.0 if detailed else 1.45, 12 if detailed else 7, 7 if detailed else 4),
					Transform3D(Basis(), blobs[i]), Color("6f9a5a") if i % 2 == 0 else Color("85a862"),
					0.8, 0.12 if detailed else 0.0)
	return st.commit()

func _scatter(mesh: Mesh, transforms: Array, origin: Vector3, begin: float, end: float, shadows: bool) -> void:
	var mm := MultiMesh.new()
	mm.transform_format = MultiMesh.TRANSFORM_3D
	mm.mesh = mesh
	mm.instance_count = transforms.size()
	for i in transforms.size():
		mm.set_instance_transform(i, transforms[i])
	var mi := MultiMeshInstance3D.new()
	mi.multimesh = mm
	mi.position = origin
	mi.visibility_range_begin = begin
	mi.visibility_range_end = end
	if not shadows:
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	tree_root.add_child(mi)

func _build_trees() -> void:
	var material := ShaderMaterial.new()
	material.shader = load("res://load/shaders/tree.gdshader")
	material.set_shader_parameter("detail_albedo", load("res://load/textures/detail_albedo.png"))
	var meshes := []
	for pine in [false, true]:
		var pair := [_tree_mesh(pine, true), _tree_mesh(pine, false)]
		for mesh: ArrayMesh in pair:
			mesh.surface_set_material(0, material)
		meshes.append(pair)
	const TILE := 40.0
	var n := int(HALF * 2.0 / TILE)
	for tz in n:
		for tx in n:
			var origin := Vector3(tx * TILE - HALF + TILE * 0.5, 0.0, tz * TILE - HALF + TILE * 0.5)
			_rng.seed = hash(Vector2i(tx, tz)) + 99
			var list := []
			for i in 26:
				var x := origin.x + _rng.randf_range(-0.5, 0.5) * TILE
				var z := origin.z + _rng.randf_range(-0.5, 0.5) * TILE
				var d := Vector2(x, z).distance_to(LAKE)
				if d < 30.0 or (d > 30.5 and d < 41.5):
					continue
				var s := _rng.randf_range(0.8, 1.35)
				var basis := Basis(Vector3.UP, _rng.randf() * TAU).scaled(Vector3(s, s, s))
				list.append(Transform3D(basis, Vector3(x, height(x, z) - 0.1, z) - origin))
			if list.is_empty():
				continue
			var species: Array = meshes[(tx + tz * 3) % 2]
			_scatter(species[0], list, origin, 0.0, 42.0, true)
			_scatter(species[1], list, origin, 42.0, 170.0, false)

func _build_rocks() -> void:
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	_append(st, _ball(0.6, 12, 7), Transform3D(Basis().scaled(Vector3(1.3, 0.8, 1.0)), Vector3.ZERO), Color("9a8f9c"), 0.0, 0.1)
	var mesh := st.commit()
	var material := ShaderMaterial.new()
	material.shader = load("res://load/shaders/tree.gdshader")
	material.set_shader_parameter("detail_albedo", load("res://load/textures/detail_albedo.png"))
	mesh.surface_set_material(0, material)
	var list := []
	_rng.seed = 5
	for i in 36:
		var a := TAU * i / 36.0
		var r := 28.0 + _rng.randf() * 2.0 if i % 2 == 0 else 40.0 + _rng.randf() * 3.0
		var p := LAKE + Vector2(cos(a), sin(a)) * r
		var basis := Basis(Vector3.UP, _rng.randf() * TAU).scaled(Vector3.ONE * _rng.randf_range(0.4, 1.3))
		list.append(Transform3D(basis, Vector3(p.x - LAKE.x, height(p.x, p.y), p.y - LAKE.y)))
	_scatter(mesh, list, Vector3(LAKE.x, 0.0, LAKE.y), 0.0, 0.0, true)

# --- Light and atmosphere ---------------------------------------------------

func _build_sky() -> void:
	var sky_material := ProceduralSkyMaterial.new()
	sky_material.sky_top_color = Color("6fa8dc")
	sky_material.sky_horizon_color = Color("f6d8b8")
	sky_material.ground_horizon_color = Color("bfd3e6")
	sky_material.ground_bottom_color = Color("5b6796")
	var sky := Sky.new()
	sky.sky_material = sky_material
	sky.radiance_size = Sky.RADIANCE_SIZE_128
	environment = Environment.new()
	environment.background_mode = Environment.BG_SKY
	environment.sky = sky
	environment.ambient_light_source = Environment.AMBIENT_SOURCE_SKY
	environment.ambient_light_energy = 0.65
	environment.tonemap_mode = Environment.TONE_MAPPER_FILMIC
	environment.fog_enabled = true
	environment.fog_mode = Environment.FOG_MODE_DEPTH
	environment.fog_light_color = Color("bfd3e6")
	environment.fog_depth_begin = 25.0
	environment.fog_depth_end = 170.0
	environment.fog_density = 0.9
	environment.fog_sky_affect = 0.2
	environment.fog_height = 0.0
	environment.fog_height_density = 0.12
	environment.glow_intensity = 0.5
	var world := WorldEnvironment.new()
	world.environment = environment
	add_child(world)
	sun = DirectionalLight3D.new()
	sun.light_color = Color("ffe6bf")
	sun.light_energy = 1.0
	sun.shadow_enabled = true
	sun.rotation_degrees = Vector3(-38, -35, 0)
	add_child(sun)

func _build_lights() -> void:
	for i in 4:
		var light := OmniLight3D.new()
		light.light_color = [Color("6fd3cf"), Color("b6a2e0"), Color("ffc27a"), Color("d99aa8")][i]
		light.light_energy = 0.9
		light.omni_range = 4.5
		var mesh := MeshInstance3D.new()
		mesh.mesh = _ball(0.06, 8, 4)
		var material := StandardMaterial3D.new()
		material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		material.albedo_color = light.light_color
		mesh.material_override = material
		mesh.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		light.add_child(mesh)
		add_child(light)
		lights.append(light)

func _build_particles() -> void:
	var process := ParticleProcessMaterial.new()
	process.emission_shape = ParticleProcessMaterial.EMISSION_SHAPE_BOX
	process.emission_box_extents = Vector3(12.0, 2.0, 12.0)
	process.gravity = Vector3(0.35, 0.02, 0.2)
	process.turbulence_enabled = true
	process.turbulence_noise_strength = 0.6
	process.scale_min = 0.5
	process.scale_max = 1.4
	var quad := QuadMesh.new()
	quad.size = Vector2(0.06, 0.06)
	var material := StandardMaterial3D.new()
	material.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	material.billboard_mode = BaseMaterial3D.BILLBOARD_PARTICLES
	material.blend_mode = BaseMaterial3D.BLEND_MODE_ADD
	material.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	material.albedo_color = Color(1.0, 0.9, 0.6, 0.7)
	# Round soft dot instead of a square.
	var dot := GradientTexture2D.new()
	dot.gradient = Gradient.new()
	dot.gradient.colors = PackedColorArray([Color.WHITE, Color(1, 1, 1, 0)])
	dot.fill = GradientTexture2D.FILL_RADIAL
	dot.fill_from = Vector2(0.5, 0.5)
	dot.fill_to = Vector2(0.5, 0.0)
	material.albedo_texture = dot
	quad.material = material
	particles = GPUParticles3D.new()
	particles.amount = 600
	particles.lifetime = 6.0
	particles.preprocess = 6.0
	particles.process_material = process
	particles.draw_pass_1 = quad
	particles.local_coords = false
	particles.visibility_aabb = AABB(Vector3(-20, -6, -20), Vector3(40, 12, 40))
	add_child(particles)

func update_world(t: float, focus: Vector3) -> void:
	particles.position = focus + Vector3(0, 1.0, 0)
	for i in lights.size():
		var a := t * 0.7 + i * TAU / 4.0
		lights[i].position = focus + Vector3(cos(a) * 2.6, 0.9 + 0.3 * sin(t * 2.0 + i), sin(a) * 2.6)
	# Small periodic drift: moving shadows, identical load on every loop.
	sun.rotation_degrees = Vector3(-38.0 + 6.0 * sin(TAU * t / PATH_PERIOD), -35.0 + 15.0 * cos(TAU * t / PATH_PERIOD), 0.0)
