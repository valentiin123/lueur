extends Node3D
## Streams the land around the camera: a quadtree of terrain tiles (12 km of
## view) and grids of vegetation cells. Meshes are computed by Rust threads.

const LEAF := 64.0
const ROOT := 4096.0
const QUADS := 32
const SPLIT := 1.4
const MAX_CACHED := 360

enum Kind { GRASS_NEAR, GRASS_FAR, FLOWERS, TREES, ROCKS, UNDERGROWTH }

## Vegetation layers: cell size and view radius in metres.
var layers := {
	Kind.GRASS_NEAR: {"size": 8.0, "radius": 18.0},
	Kind.GRASS_FAR: {"size": 24.0, "radius": 80.0},
	Kind.FLOWERS: {"size": 16.0, "radius": 36.0},
	Kind.TREES: {"size": 64.0, "radius": 380.0},
	Kind.ROCKS: {"size": 32.0, "radius": 110.0},
	Kind.UNDERGROWTH: {"size": 16.0, "radius": 34.0},
}
## Meshes per layer and species; trees hold [near, mid, impostor].
var meshes := {}
var terrain_material: Material
var water_material: Material
var gen: RefCounted
var tree_near := 36.0
var tree_mid := 72.0
## Finished jobs turned into meshes per frame.
var apply_budget := 4
## Trunks placed by hand (x, z, radius).
var fixed_trunks: Array[Vector3] = []

var _jobs := {} # job id -> key
var _next_id := 1
var _tiles := {} # Vector3i(level, x, z) -> {node, used}
var _tile_pending := {}
var _cells := {} # Vector3i(kind, x, z) -> {nodes}
var _cell_pending := {}
var _shown := {}
var _frame := 0
var _in_flight := 0
var _trunks := {} # tree cell key -> PackedVector3Array (x, z, radius)

func _ready() -> void:
	gen = ClassDB.instantiate(&"WorldGen")
	gen.start(7, maxi(2, OS.get_processor_count() - 3))

func busy() -> bool:
	return _in_flight > 0

func height(x: float, z: float) -> float:
	return gen.height(x, z)

func update(at: Vector3) -> void:
	_frame += 1
	for done: Dictionary in gen.poll(apply_budget):
		_apply(done)
	_update_terrain(at)
	if _frame % 3 == 0 or _in_flight == 0:
		_update_cells(at)

# --- Terrain ------------------------------------------------------------------

func _size_of(level: int) -> float:
	return LEAF * (1 << level)

func _distance(at: Vector3, key: Vector3i) -> float:
	var size := _size_of(key.x)
	var x := clampf(at.x, key.y * size, (key.y + 1) * size)
	var z := clampf(at.z, key.z * size, (key.z + 1) * size)
	return Vector3(at.x - x, maxf(0.0, at.y - 60.0), at.z - z).length()

func _update_terrain(at: Vector3) -> void:
	var top := int(round(log(ROOT / LEAF) / log(2.0)))
	var cx := floori(at.x / ROOT)
	var cz := floori(at.z / ROOT)
	var show := {}
	var wanted := []
	for dz in range(-1, 2):
		for dx in range(-1, 2):
			var key := Vector3i(top, cx + dx, cz + dz)
			if _tiles.has(key):
				_visit(key, at, show, wanted)
			else:
				wanted.append([_distance(at, key) - 100000.0, key])
	wanted.sort_custom(func(a: Array, b: Array) -> bool: return a[0] < b[0])
	for w: Array in wanted:
		if _in_flight >= 24:
			break
		_request_tile(w[1])
	for key: Vector3i in _shown:
		if not show.has(key) and _tiles.has(key):
			_tiles[key].node.visible = false
	for key: Vector3i in show:
		_tiles[key].node.visible = true
		_tiles[key].used = _frame
	_shown = show
	if _tiles.size() > MAX_CACHED and _frame % 60 == 0:
		_evict()

func _children(key: Vector3i) -> Array:
	var out := []
	for j in 2:
		for i in 2:
			out.append(Vector3i(key.x - 1, key.y * 2 + i, key.z * 2 + j))
	return out

## Shows either this tile or its four children, never a hole.
func _visit(key: Vector3i, at: Vector3, show: Dictionary, wanted: Array) -> void:
	_tiles[key].used = _frame
	if key.x > 0 and _distance(at, key) < _size_of(key.x) * SPLIT:
		var kids := _children(key)
		var ready := true
		for k: Vector3i in kids:
			if not _tiles.has(k):
				ready = false
				wanted.append([_distance(at, k), k])
		if ready:
			for k: Vector3i in kids:
				_visit(k, at, show, wanted)
			return
	show[key] = true

func _request_tile(key: Vector3i) -> void:
	if _tile_pending.has(key):
		return
	var size := _size_of(key.x)
	_tile_pending[key] = true
	_jobs[_next_id] = ["tile", key]
	gen.request_tile(_next_id, key.y * size, key.z * size, size, QUADS)
	_next_id += 1
	_in_flight += 1

func _array_mesh(data: Dictionary) -> ArrayMesh:
	var arrays := []
	arrays.resize(Mesh.ARRAY_MAX)
	arrays[Mesh.ARRAY_VERTEX] = data.positions
	arrays[Mesh.ARRAY_NORMAL] = data.normals
	arrays[Mesh.ARRAY_COLOR] = data.colors
	arrays[Mesh.ARRAY_INDEX] = data.indices
	var mesh := ArrayMesh.new()
	mesh.add_surface_from_arrays(Mesh.PRIMITIVE_TRIANGLES, arrays)
	return mesh

func _apply(done: Dictionary) -> void:
	var job: Array = _jobs[done.id]
	_jobs.erase(done.id)
	_in_flight -= 1
	var key: Vector3i = job[1]
	if job[0] == "tile":
		_tile_pending.erase(key)
		var size := _size_of(key.x)
		var node := MeshInstance3D.new()
		node.mesh = _array_mesh(done.land)
		node.material_override = terrain_material
		node.position = Vector3(key.y * size, 0.0, key.z * size)
		node.visible = false
		# Only nearby ground needs to cast shadows.
		node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON if key.x == 0 else GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
		if done.has("water"):
			var water := MeshInstance3D.new()
			water.mesh = _array_mesh(done.water)
			water.material_override = water_material
			water.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
			water.layers = 4
			node.add_child(water)
		add_child(node)
		node.add_to_group("terrain")
		_tiles[key] = {"node": node, "used": _frame}
	else:
		_cell_pending.erase(key)
		_fill_cell(key, done.species)

func _evict() -> void:
	var old := _tiles.keys().filter(func(k: Vector3i) -> bool: return _frame - _tiles[k].used > 240)
	old.sort_custom(func(a: Vector3i, b: Vector3i) -> bool: return _tiles[a].used < _tiles[b].used)
	for i in mini(old.size(), _tiles.size() - MAX_CACHED):
		_tiles[old[i]].node.queue_free()
		_tiles.erase(old[i])

# --- Vegetation ---------------------------------------------------------------

func _cell_distance(at: Vector3, key: Vector3i) -> float:
	var size: float = layers[key.x].size
	return Vector2(at.x - clampf(at.x, key.y * size, (key.y + 1) * size),
			at.z - clampf(at.z, key.z * size, (key.z + 1) * size)).length()

func _update_cells(at: Vector3) -> void:
	for key: Vector3i in _cells.keys():
		if _cell_distance(at, key) > layers[key.x].radius + layers[key.x].size * 0.5:
			for node: Node in _cells[key].nodes:
				if node:
					node.queue_free()
			_cells.erase(key)
			_trunks.erase(key)
	var wanted := []
	for kind: int in layers:
		var size: float = layers[kind].size
		var radius: float = layers[kind].radius
		var span := ceili(radius / size)
		var c := Vector2i(floori(at.x / size), floori(at.z / size))
		for dz in range(-span, span + 1):
			for dx in range(-span, span + 1):
				var key := Vector3i(kind, c.x + dx, c.y + dz)
				var d := _cell_distance(at, key)
				if d <= radius and not _cells.has(key) and not _cell_pending.has(key):
					wanted.append([d + kind * 0.1, key])
	wanted.sort_custom(func(a: Array, b: Array) -> bool: return a[0] < b[0])
	for w: Array in wanted:
		if _in_flight >= 32:
			break
		var key: Vector3i = w[1]
		var size: float = layers[key.x].size
		_cell_pending[key] = true
		_jobs[_next_id] = ["cell", key]
		gen.request_scatter(_next_id, key.x, key.y * size, key.z * size, size)
		_next_id += 1
		_in_flight += 1
	for key: Vector3i in _cells:
		if key.x == Kind.TREES:
			_set_tree_lod(key, at)

func _fill_cell(key: Vector3i, species: Array) -> void:
	var size: float = layers[key.x].size
	var origin := Vector3(key.y * size, 0.0, key.z * size)
	var nodes := []
	for i in species.size():
		var buffer: PackedFloat32Array = species[i]
		if buffer.is_empty():
			nodes.append(null)
			continue
		var mm := MultiMesh.new()
		mm.transform_format = MultiMesh.TRANSFORM_3D
		mm.use_colors = true
		mm.use_custom_data = true
		var entry = meshes[key.x][i]
		mm.mesh = entry[2] if key.x == Kind.TREES else entry
		mm.instance_count = buffer.size() / 20
		mm.buffer = buffer
		var node := MultiMeshInstance3D.new()
		node.multimesh = mm
		node.position = origin
		match key.x:
			Kind.GRASS_NEAR, Kind.GRASS_FAR, Kind.FLOWERS:
				node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
				node.layers = 2
			Kind.UNDERGROWTH:
				node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
				node.visibility_range_end = 44.0
				node.layers = 2
			Kind.ROCKS:
				if i == 3:
					node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_OFF
					node.visibility_range_end = 48.0
					node.layers = 2
		node.add_to_group("kind%d" % key.x)
		add_child(node)
		nodes.append(node)
	_cells[key] = {"nodes": nodes, "lod": 2}
	if key.x == Kind.TREES:
		var trunks := PackedVector3Array()
		for buffer: PackedFloat32Array in species:
			for i in range(0, buffer.size(), 20):
				var s := Vector3(buffer[i], buffer[i + 4], buffer[i + 8]).length()
				trunks.append(Vector3(origin.x + buffer[i + 3], origin.z + buffer[i + 11], 0.38 * s))
		_trunks[key] = trunks

func _set_tree_lod(key: Vector3i, at: Vector3) -> void:
	var d := _cell_distance(at, key)
	var cell: Dictionary = _cells[key]
	var lod := 0 if d < tree_near * 0.5 else (1 if d < tree_mid else 2)
	if lod == cell.lod:
		return
	cell.lod = lod
	for i in cell.nodes.size():
		var node: MultiMeshInstance3D = cell.nodes[i]
		if node:
			node.multimesh.mesh = meshes[Kind.TREES][i][lod]
			node.cast_shadow = GeometryInstance3D.SHADOW_CASTING_SETTING_ON if lod < 2 else GeometryInstance3D.SHADOW_CASTING_SETTING_OFF

## Trunks within reach, for the hero's collisions.
func trunks_near(at: Vector3) -> Array[Vector3]:
	var out: Array[Vector3] = []
	for t: Vector3 in fixed_trunks:
		if Vector2(t.x - at.x, t.y - at.z).length() < t.z + 2.0:
			out.append(t)
	for key: Vector3i in _trunks:
		if _cell_distance(at, key) < 2.0:
			for t: Vector3 in _trunks[key]:
				if Vector2(t.x - at.x, t.y - at.z).length() < 3.0:
					out.append(t)
	return out

## Share of the segment from `from` to `to` before the first trunk (0.3..1).
func clear_fraction(from: Vector3, to: Vector3) -> float:
	var a := Vector2(from.x, from.z)
	var b := Vector2(to.x, to.z)
	var free := 1.0
	var trunks: Array[Vector3] = fixed_trunks.duplicate()
	for key: Vector3i in _trunks:
		if _cell_distance(from, key) < 8.0:
			for t: Vector3 in _trunks[key]:
				trunks.append(t)
	for t: Vector3 in trunks:
		var c := Vector2(t.x, t.y)
		if c.distance_to(a) > a.distance_to(b) + t.z + 1.0:
			continue
		var near := Geometry2D.get_closest_point_to_segment(c, a, b)
		if near.distance_to(c) < t.z + 0.6:
			free = minf(free, maxf(0.3, (a.distance_to(near) - t.z) / maxf(0.01, a.distance_to(b))))
	return free

## True when a sheet of water is shown within `reach` metres.
func water_near(at: Vector3, reach: float) -> bool:
	for key: Vector3i in _shown:
		if _tiles.has(key) and _tiles[key].node.get_child_count() > 0 and _distance(at, key) < reach:
			return true
	return false
