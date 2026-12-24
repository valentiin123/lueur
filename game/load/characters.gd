extends Node3D
## Stand-in hero (skinned quadruped, 37 bones, shell fur) and six skinned creatures.

const BONES := 37
const HERO_HEIGHT := 0.0

var fur: MeshInstance3D
var hero := Node3D.new()

var _fur_meshes := {}
var _skeletons: Array[Skeleton3D] = []
var _creatures: Array[Node3D] = []

# Ellipsoids: [center, radii, bone]. Head towards -Z.
const PARTS := [
	[Vector3(0, 0.34, 0.04), Vector3(0.17, 0.16, 0.27), 0],
	[Vector3(0, 0.55, -0.27), Vector3(0.18, 0.15, 0.16), 1],
	[Vector3(0.11, 0.16, -0.14), Vector3(0.07, 0.18, 0.08), 2],
	[Vector3(-0.11, 0.16, -0.14), Vector3(0.07, 0.18, 0.08), 3],
	[Vector3(0.12, 0.18, 0.2), Vector3(0.09, 0.19, 0.11), 4],
	[Vector3(-0.12, 0.18, 0.2), Vector3(0.09, 0.19, 0.11), 5],
	[Vector3(0, 0.4, 0.4), Vector3(0.09, 0.07, 0.19), 6],
	[Vector3(0, 0.42, 0.66), Vector3(0.11, 0.055, 0.19), 7],
	[Vector3(0.12, 0.69, -0.23), Vector3(0.05, 0.09, 0.03), 1],
	[Vector3(-0.12, 0.69, -0.23), Vector3(0.05, 0.09, 0.03), 1],
]
const PIVOTS := [Vector3(0, 0.34, 0), Vector3(0, 0.48, -0.18), Vector3(0.11, 0.3, -0.14), Vector3(-0.11, 0.3, -0.14),
		Vector3(0.12, 0.31, 0.18), Vector3(-0.12, 0.31, 0.18), Vector3(0, 0.37, 0.27), Vector3(0, 0.42, 0.52)]

func _ready() -> void:
	var skin := StandardMaterial3D.new()
	skin.vertex_color_use_as_albedo = true
	skin.vertex_color_is_srgb = true
	skin.roughness = 1.0
	skin.diffuse_mode = BaseMaterial3D.DIFFUSE_LAMBERT_WRAP
	skin.rim_enabled = true
	skin.rim = 0.12

	add_child(hero)
	# 3 draw calls outside shadows: body, face, fur. Body about 11 500 triangles.
	var skeleton := _make_skeleton(hero)
	_add_skinned(skeleton, _build(PARTS, 34, 18, [], Color("a9a8c4")), skin, true)
	var face := [
		[Vector3(0.07, 0.57, -0.415), Vector3(0.022, 0.028, 0.014), 1],
		[Vector3(-0.07, 0.57, -0.415), Vector3(0.022, 0.028, 0.014), 1],
		[Vector3(0, 0.52, -0.43), Vector3(0.022, 0.016, 0.016), 1],
	]
	_add_skinned(skeleton, _build(face, 14, 10, [], Color("171326")), skin, false)
	var fur_material := ShaderMaterial.new()
	fur_material.shader = load("res://load/shaders/fur.gdshader")
	fur_material.set_shader_parameter("fur_noise", load("res://load/textures/fur_noise.png"))
	for layers in [4, 8]:
		var shells := []
		for i in layers:
			shells.append(float(i + 1) / layers)
		# Source surface about 4 900 triangles, times the layer count.
		_fur_meshes[layers] = _build(PARTS, 22, 12, shells, Color.WHITE)
	fur = _add_skinned(skeleton, _fur_meshes[8], fur_material, false)

	var colors := [Color("d29a5b"), Color("b6a2e0"), Color("d99aa8"), Color("6fa8a0"), Color("9a8f9c"), Color("c9a27a")]
	for i in 6:
		var creature := Node3D.new()
		add_child(creature)
		# About 1 900 triangles each.
		_add_skinned(_make_skeleton(creature), _build(PARTS, 12, 9, [], colors[i]), skin, true)
		creature.scale = Vector3.ONE * (0.7 + 0.1 * (i % 3))
		_creatures.append(creature)

func set_fur_layers(layers: int) -> void:
	fur.visible = layers > 0
	if layers > 0:
		var material := fur.material_override
		fur.mesh = _fur_meshes[layers]
		fur.material_override = material

func _make_skeleton(parent: Node3D) -> Skeleton3D:
	var skeleton := Skeleton3D.new()
	for i in BONES:
		skeleton.add_bone("b%d" % i)
		var pivot: Vector3 = PIVOTS[i] if i < PIVOTS.size() else Vector3(0, 0.34, 0)
		if i > 0:
			skeleton.set_bone_parent(i, 0)
			pivot -= PIVOTS[0]
		skeleton.set_bone_rest(i, Transform3D(Basis(), pivot))
	skeleton.reset_bone_poses()
	parent.add_child(skeleton)
	_skeletons.append(skeleton)
	return skeleton

func _add_skinned(skeleton: Skeleton3D, mesh: ArrayMesh, material: Material, shadow: bool) -> MeshInstance3D:
	var mi := MeshInstance3D.new()
	mi.mesh = mesh
	mi.material_override = material
	if not shadow:
		mi.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
	skeleton.add_child(mi)
	mi.skeleton = NodePath("..")
	return mi

## Merges ellipsoids into one skinned surface. With `shells`, the surface is
## repeated once per layer (inner first), layer in COLOR.r and length in COLOR.g.
func _build(parts: Array, segments: int, rings: int, shells: Array, color: Color) -> ArrayMesh:
	var vertices := PackedVector3Array()
	var normals := PackedVector3Array()
	var uvs := PackedVector2Array()
	var colors := PackedColorArray()
	var bones := PackedInt32Array()
	var weights := PackedFloat32Array()
	var indices := PackedInt32Array()
	for layer: float in (shells if not shells.is_empty() else [0.0]):
		for part: Array in parts:
			var center: Vector3 = part[0]
			var radii: Vector3 = part[1]
			var bone: int = part[2]
			var first := vertices.size()
			for r in rings + 1:
				var v := PI * r / rings
				for s in segments + 1:
					var u := TAU * s / segments
					var unit := Vector3(sin(v) * cos(u), cos(v), sin(v) * sin(u))
					vertices.append(center + unit * radii)
					normals.append((unit / radii).normalized())
					uvs.append(Vector2(float(s) / segments * 2.0, float(r) / rings))
					var length := 0.8 if bone in [1, 6, 7] else 0.5
					colors.append(Color(layer, length, 0.0) if not shells.is_empty() else color)
					bones.append_array([bone, 0, 0, 0])
					weights.append_array([1.0, 0.0, 0.0, 0.0])
			for r in rings:
				for s in segments:
					var a := first + r * (segments + 1) + s
					var b := a + segments + 1
					if r > 0:
						indices.append_array([a, a + 1, b])
					if r < rings - 1:
						indices.append_array([a + 1, b + 1, b])
	var arrays := []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = vertices
	arrays[Mesh.ARRAY_NORMAL] = normals
	arrays[Mesh.ARRAY_TEX_UV] = uvs
	arrays[Mesh.ARRAY_COLOR] = colors
	arrays[Mesh.ARRAY_BONES] = bones
	arrays[Mesh.ARRAY_WEIGHTS] = weights
	arrays[Mesh.ARRAY_INDEX] = indices
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	return mesh

func _animate(skeleton: Skeleton3D, t: float) -> void:
	var stride := sin(t * 11.0)
	skeleton.set_bone_pose_position(0, PIVOTS[0] + Vector3(0, 0.03 * absf(stride), 0))
	for i in range(1, BONES):
		var angle := 0.04 * sin(t * 3.0 + i)
		if i >= 2 and i <= 5:
			angle = 0.6 * stride * (1.0 if i == 2 or i == 5 else -1.0)
		elif i == 6 or i == 7:
			angle = 0.25 * sin(t * 11.0 - i)
		skeleton.set_bone_pose_rotation(i, Quaternion(Vector3.RIGHT, angle))

## world is the node providing height() and path_point().
func update_characters(t: float, world: Node3D) -> void:
	for i in _skeletons.size():
		_animate(_skeletons[i], t + i)
	var here: Vector3 = world.path_point(t)
	var next: Vector3 = world.path_point(t + 0.2)
	hero.position = here
	hero.rotation.y = atan2(here.x - next.x, here.z - next.z)
	for i in _creatures.size():
		var lead := 2.0 + i * 0.55
		var p: Vector3 = world.path_point(t + lead)
		var side := (1.4 + 0.4 * sin(t + i)) * (1.0 if i % 2 == 0 else -1.0)
		var radial := Vector2(p.x - world.LAKE.x, p.z - world.LAKE.y).normalized()
		var x := p.x + radial.x * side
		var z := p.z + radial.y * side
		var ahead: Vector3 = world.path_point(t + lead + 0.2)
		_creatures[i].position = Vector3(x, world.height(x, z), z)
		_creatures[i].rotation.y = atan2(p.x - ahead.x, p.z - ahead.z)
