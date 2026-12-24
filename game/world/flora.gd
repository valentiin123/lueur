extends RefCounted
## Builds the plant, tree and rock meshes once at start-up.

const DIR := "res://assets/world/"

static func tex(name: String) -> Texture2D:
	return load(DIR + name)

static func shader_material(shader: String, params: Dictionary = {}) -> ShaderMaterial:
	var m := ShaderMaterial.new()
	m.shader = load("res://world/shaders/%s.gdshader" % shader)
	for key: String in params:
		m.set_shader_parameter(key, params[key])
	return m

# --- Grass and flowers --------------------------------------------------------

## A clump of curved blades. `segments` sets how round each blade bends.
static func grass_clump(blades: int, segments: int, height: float, width: float, spread: float, seed_value: int) -> ArrayMesh:
	var rng := RandomNumberGenerator.new()
	rng.seed = seed_value
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	for b in blades:
		var a := rng.randf() * TAU
		var r := sqrt(rng.randf()) * spread
		var base := Vector3(cos(a) * r, 0.0, sin(a) * r)
		var turn := rng.randf() * TAU
		var forward := Vector3(cos(turn), 0.0, sin(turn))
		var side := Vector3(-forward.z, 0.0, forward.x)
		var h := height * rng.randf_range(0.6, 1.15)
		var lean := rng.randf_range(0.1, 0.55)
		var w := width * rng.randf_range(0.7, 1.3)
		var points := []
		for s in segments + 1:
			var t := float(s) / segments
			var p := base + forward * (lean * h * t * t) + Vector3.UP * (h * (t - 0.28 * lean * t * t))
			var half := w * 0.5 * (1.0 - t * t * 0.92)
			var slope := Vector3(forward.x * 2.0 * lean * t, 1.0 - 0.56 * lean * t, forward.z * 2.0 * lean * t).normalized()
			var normal := side.cross(slope).normalized()
			points.append([p - side * half, p + side * half, normal, t])
		for s in segments:
			var lo: Array = points[s]
			var hi: Array = points[s + 1]
			var quad := [[lo, 0], [lo, 1], [hi, 1], [lo, 0], [hi, 1], [hi, 0]]
			if s == segments - 1:
				quad = [[lo, 0], [lo, 1], [hi, 0]]
			for corner: Array in quad:
				var row: Array = corner[0]
				st.set_normal(row[2])
				st.set_uv(Vector2(corner[1], row[3]))
				st.set_color(Color.WHITE)
				var v: Vector3 = row[corner[1]]
				if s == segments - 1 and row == hi:
					v = (row[0] + row[1]) * 0.5
				st.add_vertex(v)
	return st.commit()

static func _tri(st: SurfaceTool, a: Vector3, b: Vector3, c: Vector3, color: Color, up_a: float, up_b: float, up_c: float, normal := Vector3.UP) -> void:
	var ups := [up_a, up_b, up_c]
	var i := 0
	for v: Vector3 in [a, b, c]:
		st.set_normal(normal)
		st.set_color(color)
		st.set_uv(Vector2(0.5 if i == 0 else 1.0, ups[i]))
		st.add_vertex(v)
		i += 1

static func flower(kind: int) -> ArrayMesh:
	var petals: Color = [Color(0.72, 0.68, 0.52), Color(0.98, 0.68, 0.08), Color(0.42, 0.32, 0.82), Color(0.9, 0.36, 0.5)][kind]
	var rng := RandomNumberGenerator.new()
	rng.seed = 40 + kind
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var stem := Color(0.09, 0.19, 0.04)
	for f in 4:
		var base := Vector3(rng.randf_range(-0.2, 0.2), 0.0, rng.randf_range(-0.2, 0.2))
		var h := rng.randf_range(0.3, 0.55)
		var head := base + Vector3(rng.randf_range(-0.05, 0.05), h, rng.randf_range(-0.05, 0.05))
		_tri(st, base + Vector3(-0.006, 0, 0), base + Vector3(0.006, 0, 0), head, stem, 0.0, 0.0, 1.0, Vector3.BACK)
		_tri(st, base, base + Vector3(0.11, h * 0.4, 0.02), base + Vector3(0.02, h * 0.25, 0.05), stem, 0.0, 0.5, 0.3)
		if kind == 2:
			# Bell spikes, like lavender.
			for i in 9:
				var y := head.y - i * 0.022
				var a := i * 2.4
				var p := Vector3(head.x, y, head.z)
				var o := Vector3(cos(a), 0.0, sin(a)) * 0.028
				_tri(st, p, p + o + Vector3(0, 0.028, 0), p + o.rotated(Vector3.UP, 0.9), petals, 1.0, 1.0, 1.0)
			continue
		var count := 7 if kind != 3 else 5
		var radius := 0.045 if kind != 1 else 0.038
		for i in count:
			var a := TAU * i / count
			var d := Vector3(cos(a), 0.0, sin(a))
			var s := Vector3(-d.z, 0.0, d.x) * radius * 0.42
			var mid := head + d * radius * 0.65 + Vector3(0, 0.012, 0)
			var tip := head + d * radius * 1.25 + Vector3(0, 0.02, 0)
			_tri(st, head, mid - s, mid + s, petals, 1.0, 1.0, 1.0)
			_tri(st, mid - s, tip, mid + s, petals, 1.0, 1.0, 1.0)
		for i in 5:
			var a := TAU * i / 5.0
			_tri(st, head + Vector3(0, 0.022, 0), head + Vector3(cos(a), 0.6, sin(a)) * 0.016 - Vector3(0, 0, 0),
					head + Vector3(cos(a + 1.3), 0.6, sin(a + 1.3)) * 0.016, Color(0.85, 0.55, 0.05), 1.0, 1.0, 1.0)
	return st.commit()

# --- Trees --------------------------------------------------------------------

static func _ring(points: Array, radius: float, sides: int, axis: Vector3) -> Array:
	var u := axis.cross(Vector3.RIGHT if absf(axis.x) < 0.9 else Vector3.FORWARD).normalized()
	var v := axis.cross(u).normalized()
	var out := []
	for i in sides + 1:
		var a := TAU * i / sides
		var n := u * cos(a) + v * sin(a)
		out.append([points[0] + n * radius, n, float(i) / sides])
	return out

## Tapered tube along a polyline; sways more towards the thin end.
static func _limb(st: SurfaceTool, path: Array, r0: float, r1: float, sides: int, sway0: float, sway1: float) -> void:
	var rings := []
	var length := 0.0
	for i in path.size():
		var t := float(i) / (path.size() - 1)
		if i > 0:
			length += (path[i] as Vector3).distance_to(path[i - 1])
		var axis: Vector3 = (path[mini(i + 1, path.size() - 1)] - path[maxi(i - 1, 0)]).normalized()
		var radius := lerpf(r0, r1, t)
		# Root flare.
		if i == 0 and r0 > 0.15:
			radius *= 1.55
		rings.append([_ring([path[i]], radius, sides, axis), length, lerpf(sway0, sway1, t)])
	for i in rings.size() - 1:
		for s in sides:
			for c: Array in [[i, s], [i, s + 1], [i + 1, s], [i, s + 1], [i + 1, s + 1], [i + 1, s]]:
				var ring: Array = rings[c[0]]
				var p: Array = ring[0][c[1]]
				st.set_normal(p[1])
				st.set_uv(Vector2(p[2] * maxf(1.0, roundf(r0 * 5.0)), ring[1] * 0.45))
				var y: float = (p[0] as Vector3).y
				st.set_color(Color(ring[2], 0.0, clampf(0.55 + y * 0.25, 0.55, 1.0)))
				st.add_vertex(p[0])

## A leaf card facing `facing`, shaded as part of a crown centred on `core`.
static func _card(st: SurfaceTool, at: Vector3, size: float, facing: Basis, core: Vector3, radius: float, sway: float) -> void:
	var out := (at - core)
	var ao := clampf(out.length() / radius * 0.75 + out.y / radius * 0.35 + 0.1, 0.0, 1.0)
	for c: Vector2 in [Vector2(0, 0), Vector2(1, 0), Vector2(1, 1), Vector2(0, 0), Vector2(1, 1), Vector2(0, 1)]:
		var v := at + facing * Vector3((c.x - 0.5) * size, (0.5 - c.y) * size, 0.0)
		var normal := (v - core).normalized().lerp(Vector3.UP, 0.2).normalized()
		st.set_normal(normal)
		st.set_uv(c)
		st.set_color(Color(sway, 1.0 - c.y * 0.6, ao))
		st.add_vertex(v)

static func _random_basis(rng: RandomNumberGenerator, tilt: float) -> Basis:
	return Basis(Vector3.UP, rng.randf() * TAU) * Basis(Vector3.RIGHT, rng.randf_range(-tilt, tilt)) \
			* Basis(Vector3.BACK, rng.randf_range(-0.6, 0.6))

## Returns [ArrayMesh near, ArrayMesh mid]. Surface 0 bark, surface 1 leaves.
static func tree(species: int, bark: Material, leaves: Material) -> Array:
	var result := []
	for detail in 2:
		var rng := RandomNumberGenerator.new()
		rng.seed = 900 + species
		var wood := SurfaceTool.new()
		wood.begin(Mesh.PRIMITIVE_TRIANGLES)
		var crown := SurfaceTool.new()
		crown.begin(Mesh.PRIMITIVE_TRIANGLES)
		var near := detail == 0
		var sides := 9 if near else 5
		if species == 1:
			# Conifer: straight trunk, drooping whorls.
			var top := 9.5
			_limb(wood, [Vector3.ZERO, Vector3(0.05, 3.0, 0.0), Vector3(-0.03, 6.5, 0.04), Vector3(0, top, 0)], 0.24, 0.03, sides, 0.0, 0.7)
			var tiers := 17 if near else 9
			for i in tiers:
				var k := float(i) / (tiers - 1)
				var y := lerpf(1.6, top + 0.1, k)
				var reach := lerpf(2.5, 0.35, pow(k, 0.85))
				var count := (7 if near else 5) if k < 0.75 else 4
				var offset := rng.randf() * TAU
				for j in count:
					var a := offset + TAU * j / count + rng.randf_range(-0.25, 0.25)
					var dir := Vector3(cos(a), 0.0, sin(a))
					var size := reach * (1.05 if near else 1.5) + 0.35
					var at := Vector3(0, y, 0) + dir * reach * 0.55 + Vector3(0, rng.randf_range(-0.25, 0.25), 0)
					# Cards lie almost flat, stem at the trunk, tip drooping.
					var right := dir.cross(Vector3.UP).normalized()
					var upv := (dir * 0.92 - Vector3.UP * rng.randf_range(0.2, 0.45)).normalized()
					var facing := Basis(right, upv, right.cross(upv).normalized())
					_card(crown, at, size, facing, Vector3(0, y - 1.0, 0), reach + 0.8, 0.35 + k * 0.4)
			for i in (6 if near else 3):
				_card(crown, Vector3(0, top - 0.3, 0), 1.3, Basis(Vector3.UP, i * PI / 3.0), Vector3(0, top - 1.2, 0), 1.2, 0.8)
		else:
			var birch := species == 2
			var trunk_top := Vector3(rng.randf_range(-0.3, 0.3), 3.6 if birch else 2.5, rng.randf_range(-0.3, 0.3))
			var r0 := 0.17 if birch else 0.36
			_limb(wood, [Vector3.ZERO, Vector3(0.1, trunk_top.y * 0.4, -0.06), trunk_top], r0, r0 * 0.66, sides, 0.0, 0.12)
			var core := Vector3(0, 6.2 if birch else 5.0, 0)
			var extent := Vector3(1.9, 2.9, 1.9) if birch else Vector3(3.3, 2.5, 3.3)
			var tips: Array[Vector3] = [core + Vector3(0, extent.y * 0.75, 0)]
			var branches := 8
			for b in branches:
				var a := TAU * b / branches * 1.0 + rng.randf_range(-0.3, 0.3)
				var elev := rng.randf_range(-0.25, 0.85)
				var tip := core + Vector3(cos(a) * extent.x, sin(elev) * extent.y, sin(a) * extent.z) * rng.randf_range(0.65, 0.95)
				var start := trunk_top * rng.randf_range(0.82, 1.0)
				var mid := start.lerp(tip, 0.55) + Vector3(0, rng.randf_range(0.2, 0.7), 0)
				_limb(wood, [start, mid, tip], r0 * 0.42, 0.025, maxi(4, sides - 3), 0.1, 0.55)
				tips.append(tip)
				if near:
					for s in 2:
						var sub := mid.lerp(tip, rng.randf_range(0.1, 0.6))
						var end := sub + Vector3(rng.randf_range(-1.1, 1.1), rng.randf_range(0.1, 1.0), rng.randf_range(-1.1, 1.1))
						_limb(wood, [sub, sub.lerp(end, 0.5) + Vector3(0, 0.15, 0), end], r0 * 0.14, 0.012, 4, 0.4, 0.8)
						tips.append(end)
			var clusters := (160 if near else 46) if not birch else (110 if near else 34)
			var size := (1.3 if near else 2.2) * (0.85 if birch else 1.0)
			for i in clusters:
				var at: Vector3
				if i % 2 == 0:
					at = tips[i / 2 % tips.size()] + Vector3(rng.randf_range(-0.7, 0.7), rng.randf_range(-0.5, 0.6), rng.randf_range(-0.7, 0.7))
				else:
					# Fill the shell of the crown.
					var d := Vector3(rng.randfn(), rng.randfn(), rng.randfn()).normalized()
					at = core + d * extent * rng.randf_range(0.6, 1.0)
					if at.y < core.y - extent.y * 0.6:
						at.y = core.y - extent.y * 0.6 + rng.randf() * 0.5
				_card(crown, at, size * rng.randf_range(0.8, 1.25), _random_basis(rng, 0.9), core, extent.x, rng.randf_range(0.35, 0.8))
		wood.generate_tangents()
		var mesh := wood.commit()
		mesh = crown.commit(mesh)
		mesh.surface_set_material(0, bark)
		mesh.surface_set_material(1, leaves)
		result.append(mesh)
	return result

## A low leafy bush.
static func bush(material: Material) -> ArrayMesh:
	var rng := RandomNumberGenerator.new()
	rng.seed = 77
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	for i in 22:
		var d := Vector3(rng.randfn(), absf(rng.randfn()), rng.randfn()).normalized()
		var at := Vector3(0, 0.25, 0) + d * Vector3(0.55, 0.45, 0.55) * rng.randf_range(0.5, 1.0)
		_card(st, at, rng.randf_range(0.45, 0.68), _random_basis(rng, 0.9), Vector3(0, 0.15, 0), 0.65, 0.25)
	var mesh := st.commit()
	mesh.surface_set_material(0, material)
	return mesh

# --- Imported models ----------------------------------------------------------

static func _first_meshes(path: String) -> Array:
	var scene: Node = (load(path) as PackedScene).instantiate()
	var out := []
	var stack: Array[Node] = [scene]
	while not stack.is_empty():
		var node: Node = stack.pop_back()
		if node is MeshInstance3D and node.mesh:
			out.append(node.mesh)
		stack.append_array(node.get_children())
	scene.free()
	return out

## Picks the importer's level of detail closest to `target` triangles, then
## recentres it: base at y = 0, horizontal radius `radius`.
static func model(path: String, target: int, radius: float, material: Material, which := 0) -> ArrayMesh:
	var meshes := _first_meshes(path)
	var source: ArrayMesh = meshes[which % meshes.size()]
	var arrays := source.surface_get_arrays(0)
	var indices: PackedInt32Array = arrays[Mesh.ARRAY_INDEX]
	var surface := RenderingServer.mesh_get_surface(source.get_rid(), 0)
	var best := indices
	var wide: bool = surface.vertex_count > 65536
	for lod: Dictionary in surface.get("lods", []):
		var data: PackedByteArray = lod.index_data
		var list := PackedInt32Array()
		if wide:
			list = data.to_int32_array()
		else:
			list.resize(data.size() / 2)
			for i in list.size():
				list[i] = data.decode_u16(i * 2)
		if absi(list.size() / 3 - target) < absi(best.size() / 3 - target):
			best = list
	var vertices: PackedVector3Array = arrays[Mesh.ARRAY_VERTEX]
	var normals: PackedVector3Array = arrays[Mesh.ARRAY_NORMAL]
	var uvs: PackedVector2Array = arrays[Mesh.ARRAY_TEX_UV]
	var box := AABB(vertices[best[0]], Vector3.ZERO)
	for i in best:
		box = box.expand(vertices[i])
	var scale := radius / maxf(0.001, maxf(box.size.x, box.size.z) * 0.5)
	var origin := Vector3(box.get_center().x, box.position.y, box.get_center().z)
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var remap_index := {}
	for i in best:
		if not remap_index.has(i):
			remap_index[i] = remap_index.size()
			st.set_normal(normals[i])
			st.set_uv(uvs[i])
			st.set_color(Color(0.15, 0.3, 0.8))
			st.add_vertex((vertices[i] - origin) * scale)
		st.add_index(remap_index[i])
	st.generate_tangents()
	var mesh := st.commit()
	mesh.surface_set_material(0, material)
	return mesh

## Albedo and normal of the first material of an imported model.
static func model_textures(path: String) -> Array:
	var mesh: Mesh = _first_meshes(path)[0]
	var m: BaseMaterial3D = mesh.surface_get_material(0)
	return [m.albedo_texture, m.normal_texture]

# --- Impostors ----------------------------------------------------------------

## Renders a tree once into a texture, used on crossed quads far away.
static func impostor(host: Node, mesh: ArrayMesh, bark: Texture2D, leaves: Texture2D) -> ArrayMesh:
	var box := mesh.get_aabb()
	var width := maxf(box.size.x, box.size.z)
	var height := box.end.y
	var view := SubViewport.new()
	view.own_world_3d = true
	view.transparent_bg = true
	view.size = Vector2i(int(256 * clampf(width / height, 0.4, 1.0)), 256)
	view.render_target_update_mode = SubViewport.UPDATE_ONCE
	host.add_child(view)
	var camera := Camera3D.new()
	camera.projection = Camera3D.PROJECTION_ORTHOGONAL
	camera.size = height
	camera.position = Vector3(0, height * 0.5, 30)
	view.add_child(camera)
	var copy := mesh.duplicate() as ArrayMesh
	for i in 2:
		var flat := StandardMaterial3D.new()
		flat.shading_mode = BaseMaterial3D.SHADING_MODE_UNSHADED
		flat.cull_mode = BaseMaterial3D.CULL_DISABLED
		flat.albedo_texture = bark if i == 0 else leaves
		if i == 1:
			flat.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA_SCISSOR
			flat.vertex_color_use_as_albedo = false
		copy.surface_set_material(i, flat)
	var instance := MeshInstance3D.new()
	instance.mesh = copy
	view.add_child(instance)
	var material := StandardMaterial3D.new()
	material.albedo_texture = view.get_texture()
	material.albedo_color = Color(0.82, 0.88, 0.8)
	material.transparency = BaseMaterial3D.TRANSPARENCY_ALPHA_SCISSOR
	material.alpha_scissor_threshold = 0.4
	material.cull_mode = BaseMaterial3D.CULL_DISABLED
	material.roughness = 1.0
	material.metallic_specular = 0.05
	material.backlight_enabled = true
	material.backlight = Color(0.2, 0.25, 0.1)
	var st := SurfaceTool.new()
	st.begin(Mesh.PRIMITIVE_TRIANGLES)
	var half := height * float(view.size.x) / view.size.y * 0.5
	for turn in 2:
		var side := Vector3(1, 0, 0).rotated(Vector3.UP, turn * PI / 2.0)
		for c: Vector2 in [Vector2(0, 0), Vector2(1, 0), Vector2(1, 1), Vector2(0, 0), Vector2(1, 1), Vector2(0, 1)]:
			st.set_normal((side * (c.x - 0.5) * 1.6 + Vector3(0, 0.9, 0) + side.cross(Vector3.UP) * 0.2).normalized())
			st.set_uv(c)
			st.add_vertex(side * (c.x * 2.0 - 1.0) * half + Vector3(0, (1.0 - c.y) * height, 0))
	var out := st.commit()
	out.surface_set_material(0, material)
	return out
