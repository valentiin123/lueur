extends SceneTree
## Run before exporting. The shader baker only precompiles the shaders of
## materials saved in the project, and the game builds its materials in code:
## this writes one resource per shader into res://world/materials/.
##   godot --headless --path game -s ../scripts/save_materials.gd

const OUT := "res://world/materials"

var _count := 0
var _seen := {}

func _initialize() -> void:
	_run()

func _run() -> void:
	DirAccess.make_dir_recursive_absolute(OUT)
	for file in DirAccess.get_files_at(OUT):
		DirAccess.remove_absolute(OUT + "/" + file)
	_shaders("res://")
	var world: Node = load("res://world/world.tscn").instantiate()
	root.add_child(world)
	for i in 4000:
		await process_frame
		if world._loaded and not world._stream.busy():
			break
	_walk(root)
	print("MATERIALS %d" % _count)
	quit(0 if _count > 0 else 1)

func _shaders(dir: String) -> void:
	for sub in DirAccess.get_directories_at(dir):
		if not sub.begins_with("."):
			_shaders(dir.path_join(sub))
	for file in DirAccess.get_files_at(dir):
		if file.ends_with(".gdshader"):
			var material := ShaderMaterial.new()
			material.shader = load(dir.path_join(file))
			_save(material)

func _save(material: Material) -> void:
	_count += 1
	ResourceSaver.save(material, "%s/m%03d.tres" % [OUT, _count])

## Built-in materials: one per combination of settings that changes the shader.
func _keep(material: Material) -> void:
	if material == null or material is ShaderMaterial or _seen.has(material):
		return
	_seen[material] = true
	var copy := material.duplicate()
	if copy is BaseMaterial3D:
		copy.albedo_texture = null
	_save(copy)

func _walk(node: Node) -> void:
	if node is GeometryInstance3D:
		_keep(node.material_override)
	var meshes: Array = []
	if node is MeshInstance3D:
		meshes.append(node.mesh)
	elif node is MultiMeshInstance3D and node.multimesh:
		meshes.append(node.multimesh.mesh)
	elif node is GPUParticles3D:
		_keep(node.process_material)
		meshes.append(node.draw_pass_1)
	for mesh: Mesh in meshes:
		if mesh is PrimitiveMesh:
			_keep(mesh.material)
		elif mesh:
			for i in mesh.get_surface_count():
				_keep(mesh.surface_get_material(i))
	for child in node.get_children():
		_walk(child)
