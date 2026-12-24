extends Node3D
## Toolchain proof: lit 3D scene, animated orb, value computed in Rust, FPS.

const STABILITY_DAYS := 3.0
const DAYS_PER_SECOND := 2.0

var _core: RefCounted
var _orb: MeshInstance3D
var _glow: OmniLight3D
var _label: Label
var _hud: MarginContainer
var _time := 0.0

func _ready() -> void:
	# Looked up by name so a missing library shows on screen instead of a parse error.
	if ClassDB.class_exists(&"LueurCore"):
		_core = ClassDB.instantiate(&"LueurCore")
	_build_world()
	_build_hud()
	if _core:
		print("LUEUR_PROOF rust=OK target=%s r(3,3)=%.4f" % [_core.build_target(), _core.retrievability(3.0, 3.0)])
		print("LUEUR_SCREEN window=%s safe=%s" % [DisplayServer.window_get_size(), DisplayServer.get_display_safe_area()])
	else:
		print("LUEUR_PROOF rust=MISSING")

func _process(delta: float) -> void:
	_apply_safe_area()
	_time += delta
	_orb.position.y = 1.2 + 0.35 * sin(_time * 2.0)
	_orb.rotate_y(delta)
	var text := "Rust : ABSENT"
	if _core:
		var days := fmod(_time * DAYS_PER_SECOND, 30.0)
		var recall: float = _core.retrievability(days, STABILITY_DAYS)
		_glow.light_energy = 6.0 * recall * recall
		text = "Rust (%s) : rappel à J+%.1f = %.1f %%" % [_core.build_target(), days, recall * 100.0]
	_label.text = "%s\nFPS : %d" % [text, Engine.get_frames_per_second()]

func _build_world() -> void:
	var env := Environment.new()
	env.background_mode = Environment.BG_COLOR
	env.background_color = Color(0.03, 0.03, 0.08)
	env.ambient_light_source = Environment.AMBIENT_SOURCE_COLOR
	env.ambient_light_color = Color(0.25, 0.28, 0.45)
	var world := WorldEnvironment.new()
	world.environment = env
	add_child(world)

	var camera := Camera3D.new()
	camera.position = Vector3(0, 2.5, 5)
	camera.rotation_degrees = Vector3(-18, 0, 0)
	add_child(camera)

	var sun := DirectionalLight3D.new()
	sun.rotation_degrees = Vector3(-50, -35, 0)
	sun.light_energy = 0.6
	sun.shadow_enabled = true
	add_child(sun)

	var ground := MeshInstance3D.new()
	var plane := PlaneMesh.new()
	plane.size = Vector2(12, 12)
	ground.mesh = plane
	ground.material_override = _material(Color(0.2, 0.35, 0.3))
	add_child(ground)

	_orb = MeshInstance3D.new()
	var box := BoxMesh.new()
	box.size = Vector3(0.9, 0.9, 0.9)
	_orb.mesh = box
	_orb.material_override = _material(Color(1.0, 0.75, 0.4))
	add_child(_orb)

	_glow = OmniLight3D.new()
	_glow.position = Vector3(1.4, 1.6, 1.0)
	_glow.light_color = Color(1.0, 0.8, 0.45)
	_glow.omni_range = 7.0
	add_child(_glow)

func _material(color: Color) -> StandardMaterial3D:
	var material := StandardMaterial3D.new()
	material.albedo_color = color
	return material

func _build_hud() -> void:
	var layer := CanvasLayer.new()
	add_child(layer)
	_hud = MarginContainer.new()
	_hud.set_anchors_preset(Control.PRESET_FULL_RECT)
	layer.add_child(_hud)
	_label = Label.new()
	_label.size_flags_vertical = Control.SIZE_SHRINK_BEGIN
	_label.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_label.add_theme_font_size_override("font_size", 34)
	_hud.add_child(_label)

## Keeps the HUD clear of notches and the home indicator; re-read every frame
## because rotation and iPadOS window resizing change it.
func _apply_safe_area() -> void:
	var left := 24.0
	var top := 24.0
	var right := 24.0
	var bottom := 24.0
	var window := Vector2(DisplayServer.window_get_size())
	if OS.has_feature("mobile") and window.x > 0.0 and window.y > 0.0:
		var safe := Rect2(DisplayServer.get_display_safe_area())
		var to_view := get_viewport().get_visible_rect().size / window
		left += maxf(0.0, safe.position.x) * to_view.x
		top += maxf(0.0, safe.position.y) * to_view.y
		right += maxf(0.0, window.x - safe.end.x) * to_view.x
		bottom += maxf(0.0, window.y - safe.end.y) * to_view.y
	_hud.add_theme_constant_override("margin_left", int(left))
	_hud.add_theme_constant_override("margin_top", int(top))
	_hud.add_theme_constant_override("margin_right", int(right))
	_hud.add_theme_constant_override("margin_bottom", int(bottom))
