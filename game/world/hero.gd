extends Node3D
## Stand-in hero: an elongated white fur ball with small eyes and half hidden
## feet. Walks, runs, hops and floats; the real model comes later.

const Flora := preload("res://world/flora.gd")
const SHELLS := 18
const SPEED := 6.2
const GRAVITY := 17.0

var velocity := Vector3.ZERO
var grounded := true
var _body := Node3D.new()
var _feet: Array[MeshInstance3D] = []
var _stride := 0.0
var _squash := 0.0
var _blob := MeshInstance3D.new()

func _ready() -> void:
	# Soft contact shadow, finer than what the sun cascades give.
	var disc := GradientTexture2D.new()
	disc.gradient = Gradient.new()
	disc.gradient.offsets = PackedFloat32Array([0.0, 0.55, 1.0])
	disc.gradient.colors = PackedColorArray([Color(0, 0, 0, 0.62), Color(0, 0, 0, 0.3), Color(0, 0, 0, 0)])
	disc.fill = GradientTexture2D.FILL_RADIAL
	disc.fill_from = Vector2(0.5, 0.5)
	disc.fill_to = Vector2(0.5, 0.0)
	var shade := StandardMaterial3D.new()
	shade.albedo_texture = disc
	shade.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	shade.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA
	var plane := PlaneMesh.new()
	plane.size = Vector2(1.15, 1.15)
	plane.material = shade
	_blob.mesh = plane
	_blob.top_level = true
	_blob.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	add_child(_blob)
	add_child(_body)
	var strands := FastNoiseLite.new()
	strands.noise_type = FastNoiseLite.TYPE_CELLULAR
	strands.frequency = 0.22
	strands.cellular_return_type = FastNoiseLite.RETURN_DISTANCE
	var image := strands.get_seamless_image(256, 256)
	image.convert(Image.FORMAT_L8)
	for y in 256:
		for x in 256:
			image.set_pixel(x, y, Color(1.0 - image.get_pixel(x, y).r * 1.15, 0, 0))
	image.generate_mipmaps()
	var fur := Flora.shader_material("fur", {"strands": ImageTexture.create_from_image(image)})
	var coat := MeshInstance3D.new()
	coat.mesh = _fur_mesh()
	coat.material_override = fur
	_body.add_child(coat)
	var eye := StandardMaterial3D.new()
	eye.albedo_color = Color("171326")
	eye.roughness = 0.08
	var glint := StandardMaterial3D.new()
	glint.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
	var nose := StandardMaterial3D.new()
	nose.albedo_color = Color("3b2a45")
	nose.roughness = 0.4
	for side in [-1.0, 1.0]:
		_ball(_body, Vector3(side * 0.092, 0.5, -0.345), Vector3(0.033, 0.042, 0.022), eye)
		_ball(_body, Vector3(side * 0.092 + 0.012, 0.516, -0.367), Vector3.ONE * 0.008, glint)
	_ball(_body, Vector3(0, 0.44, -0.375), Vector3(0.022, 0.015, 0.016), nose)
	var paw := StandardMaterial3D.new()
	paw.albedo_color = Color("e8e2dc")
	paw.roughness = 1.0
	for i in 4:
		var at := Vector3(0.14 if i % 2 == 0 else -0.14, 0.055, -0.17 if i < 2 else 0.17)
		_feet.append(_ball(self, at, Vector3(0.085, 0.06, 0.12), paw))

func _ball(parent: Node3D, at: Vector3, radii: Vector3, material: Material) -> MeshInstance3D:
	var mesh := SphereMesh.new()
	mesh.radius = 1.0
	mesh.height = 2.0
	mesh.radial_segments = 14
	mesh.rings = 7
	var node := MeshInstance3D.new()
	node.mesh = mesh
	node.material_override = material
	node.position = at
	node.scale = radii
	parent.add_child(node)
	return node

## Body shells: colour red is the layer, green the hair length.
func _fur_mesh() -> ArrayMesh:
	var sphere := SphereMesh.new()
	sphere.radius = 1.0
	sphere.height = 2.0
	sphere.radial_segments = 40
	sphere.rings = 24
	var arrays := sphere.get_mesh_arrays()
	var points: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
	var uvs: PackedVector2Array = arrays[Mesh.ARRAY_TEX_UV]
	var indices: PackedInt32Array = arrays[Mesh.ARRAY_INDEX]
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	for layer in SHELLS:
		for i in points.size():
			var n := points[i]
			# Wider low down, a little taller than wide.
			var wide := 1.0 + 0.16 * clampf(-n.y, 0.0, 1.0) - 0.08 * clampf(n.y, 0.0, 1.0)
			var p := Vector3(n.x * 0.27 * wide, n.y * 0.31 + 0.39, n.z * 0.31 * wide)
			var face := smoothstep(0.55, 0.95, -n.z) * (1.0 - smoothstep(0.35, 0.65, absf(n.y - 0.22)))
			st.set_normal(Vector3(n.x / 0.27, n.y / 0.31, n.z / 0.31).normalized())
			st.set_uv(uvs[i] * Vector2(2.0, 1.0))
			st.set_color(Color(float(layer) / (SHELLS - 1), 1.0 - face * 0.82, 0.0))
			st.add_vertex(p)
		for i in indices:
			st.add_index(layer * points.size() + i)
	return st.commit()

func jump() -> void:
	if grounded:
		velocity.y = 6.4
		grounded = false
		_squash = 0.22

## `wish` is a horizontal direction of length 0..1; `glide` slows the fall.
func step(delta: float, wish: Vector3, glide: bool, stream: Node3D) -> void:
	var target := wish * SPEED
	var k := 1.0 - exp(-delta * (9.0 if grounded else 3.0))
	velocity.x = lerpf(velocity.x, target.x, k)
	velocity.z = lerpf(velocity.z, target.z, k)
	var next := position + Vector3(velocity.x, 0.0, velocity.z) * delta
	# Deep water is not a verb yet: the shore holds the hero back.
	if stream.height(next.x, next.z) < -0.55 and stream.height(next.x, next.z) < stream.height(position.x, position.z):
		next = position
		velocity.x = 0.0
		velocity.z = 0.0
	for trunk: Vector3 in stream.trunks_near(next):
		var away := Vector2(next.x - trunk.x, next.z - trunk.y)
		var reach := trunk.z + 0.28
		if away.length() < reach:
			var pushed := Vector2(trunk.x, trunk.y) + away.normalized() * reach
			next.x = pushed.x
			next.z = pushed.y
	var ground: float = stream.height(next.x, next.z)
	if grounded and next.y - ground < 0.45:
		next.y = ground
		velocity.y = 0.0
	else:
		grounded = false
		velocity.y -= GRAVITY * delta
		if glide and velocity.y < -1.6:
			velocity.y = -1.6
		next.y += velocity.y * delta
		if next.y <= ground:
			next.y = ground
			velocity.y = 0.0
			grounded = true
			_squash = 0.2
	position = next
	var flat := Vector2(velocity.x, velocity.z)
	var pace := flat.length()
	if pace > 0.35:
		rotation.y = lerp_angle(rotation.y, atan2(-velocity.x, -velocity.z), 1.0 - exp(-delta * 11.0))
	_stride += delta * pace * 2.6
	_squash = move_toward(_squash, 0.0, delta * 1.1)
	var bob := absf(sin(_stride)) * 0.07 * minf(1.0, pace / 3.0) if grounded else 0.0
	var breathe := sin(Time.get_ticks_msec() * 0.0021) * 0.015
	_body.position.y = bob
	_body.scale = Vector3(1.0 + _squash * 0.6 - breathe, 1.0 - _squash + breathe, 1.0 + _squash * 0.6 - breathe)
	_body.rotation.x = -minf(pace / SPEED, 1.0) * 0.16
	for i in _feet.size():
		var phase := _stride + (0.0 if i == 0 or i == 3 else PI)
		var lift := maxf(0.0, sin(phase)) * 0.1 * minf(1.0, pace / 2.0)
		_feet[i].position.y = 0.055 + (lift if grounded else 0.05)
		_feet[i].position.z = (-0.17 if i < 2 else 0.17) + (cos(phase) * 0.1 * minf(1.0, pace / 3.0) if grounded else 0.04)

## Lays the contact shadow on the ground under the hero.
func ground_shadow(stream: Node3D) -> void:
	var p := position
	var y: float = stream.height(p.x, p.z)
	var n := Vector3(stream.height(p.x - 0.4, p.z) - stream.height(p.x + 0.4, p.z), 0.8,
			stream.height(p.x, p.z - 0.4) - stream.height(p.x, p.z + 0.4)).normalized()
	var x := Vector3.RIGHT.slide(n).normalized()
	_blob.global_transform = Transform3D(Basis(x, n, x.cross(n)), Vector3(p.x, y, p.z) + n * 0.05)
	_blob.transparency = clampf((p.y - y) / 3.0, 0.0, 0.8)
