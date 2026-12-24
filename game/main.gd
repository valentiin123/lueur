extends Node3D
## Load scene deciding whether Godot holds 60 fps on iPhone 13 (docs/tech/perf.md).
## Desktop test arguments after "--": --minute=S --shots=DIR --at=S,S --sweep --tier=N

const World := preload("res://load/world.gd")
const Characters := preload("res://load/characters.gd")
const Meter := preload("res://load/meter.gd")

const STABILITY_DAYS := 3.0
const REFERENCE := 1
const TIERS := [
	{"name": "Éco", "scale": 0.55, "msaa": Viewport.MSAA_DISABLED, "splits": 1, "atlas": 1024, "shadow": 20.0,
			"grass": 0.5, "fur": 0, "particles": 250, "fps": 30, "glow": false},
	{"name": "Réf", "scale": 0.70, "msaa": Viewport.MSAA_2X, "splits": 2, "atlas": 2048, "shadow": 25.0,
			"grass": 1.0, "fur": 8, "particles": 600, "fps": 60, "glow": false},
	{"name": "Haut", "scale": 0.85, "msaa": Viewport.MSAA_2X, "splits": 2, "atlas": 2048, "shadow": 35.0,
			"grass": 1.4, "fur": 8, "particles": 600, "fps": 60, "glow": false},
	{"name": "Max", "scale": 1.0, "msaa": Viewport.MSAA_4X, "splits": 4, "atlas": 4096, "shadow": 50.0,
			"grass": 2.0, "fur": 8, "particles": 600, "fps": 60, "glow": true},
]
const SWEEP := ["complet", "sans herbe", "sans arbres", "sans ombres", "sans fourrure", "sans eau",
		"sans lumières ni particules", "3D pleine résolution"]
const SWEEP_SETTLE := 3.0
const SWEEP_MEASURE := 11.0

var _world: World
var _characters: Characters
var _meter: Meter
var _camera := Camera3D.new()
var _core: RefCounted
var _tier := REFERENCE
var _time := 0.0
var _sweep_step := -1
var _sweep_time := 0.0
var _sweep_usec := 0
var _sweep_stats := {}
var _sweep_rows := []
var _shot_dir := ""
var _shot_at: Array[float] = []
var _real_time := 0.0

func _ready() -> void:
	# Looked up by name so a missing library shows on screen instead of a parse error.
	if ClassDB.class_exists(&"LueurCore"):
		_core = ClassDB.instantiate(&"LueurCore")
	_world = World.new()
	add_child(_world)
	_characters = Characters.new()
	add_child(_characters)
	_camera.far = 260.0
	add_child(_camera)
	_meter = Meter.new()
	if ClassDB.class_exists(&"DeviceProbe"):
		_meter.probe = ClassDB.instantiate(&"DeviceProbe")
	add_child(_meter)
	_meter.tier_pressed.connect(func() -> void: _set_tier((_tier + 1) % TIERS.size()))
	_meter.restart_pressed.connect(func() -> void: _set_tier(_tier))
	_meter.sweep_pressed.connect(_start_sweep)

	var sweep := false
	for arg in OS.get_cmdline_user_args():
		var value := arg.get_slice("=", 1)
		if arg.begins_with("--minute="):
			_meter.minute_length = value.to_float()
		elif arg.begins_with("--shots="):
			_shot_dir = value
		elif arg.begins_with("--at="):
			for s in value.split(","):
				_shot_at.append(s.to_float())
		elif arg.begins_with("--tier="):
			_tier = value.to_int()
		elif arg == "--sweep":
			sweep = true
	_set_tier(_tier)
	_place(0.0)
	for i in World.GRASS_RING:
		_world.update_grass(_camera.position, World.GRASS_RING)
	if sweep:
		_start_sweep()

	if _core:
		print("LUEUR_PROOF rust=OK target=%s r(3,3)=%.4f" % [_core.build_target(), _core.retrievability(3.0, 3.0)])
	else:
		print("LUEUR_PROOF rust=MISSING")
	print("LUEUR_SCREEN window=%s refresh=%s gpu=%s" % [DisplayServer.window_get_size(),
			DisplayServer.screen_get_refresh_rate(), RenderingServer.get_video_adapter_name()])

func _set_tier(index: int) -> void:
	_tier = index
	var tier: Dictionary = TIERS[index]
	var view := get_viewport()
	view.scaling_3d_mode = Viewport.SCALING_3D_MODE_BILINEAR
	view.scaling_3d_scale = tier.scale
	view.msaa_3d = tier.msaa
	RenderingServer.directional_shadow_atlas_set_size(tier.atlas, true)
	var sun: DirectionalLight3D = _world.sun
	sun.shadow_enabled = true
	sun.directional_shadow_mode = {1: DirectionalLight3D.SHADOW_ORTHOGONAL,
			2: DirectionalLight3D.SHADOW_PARALLEL_2_SPLITS, 4: DirectionalLight3D.SHADOW_PARALLEL_4_SPLITS}[tier.splits]
	sun.directional_shadow_max_distance = tier.shadow
	_world.set_grass_density(tier.grass)
	_world.grass_root.visible = true
	_world.tree_root.visible = true
	_world.water.visible = true
	_world.particles.visible = true
	_world.particles.amount = tier.particles
	for light in _world.lights:
		light.visible = true
	_characters.set_fur_layers(tier.fur)
	_world.environment.glow_enabled = tier.glow
	# Never above 60: an iPad ProMotion screen would otherwise change the test.
	var fps_cap: int = tier.fps
	if fps_cap >= 60 and DisplayServer.screen_get_refresh_rate() <= 61.0:
		fps_cap = 0
	Engine.max_fps = fps_cap
	_sweep_step = -1
	_meter.sweeping = false
	_meter.sweep_done = false
	_meter.tier_name = tier.name
	_meter.tier_is_reference = index == REFERENCE
	_meter.set_tier_label(tier.name)
	_meter.restart()

func _start_sweep() -> void:
	_set_tier(_tier)
	_meter.sweeping = true
	_sweep_rows = [["Bilan (%s)" % TIERS[_tier].name, "GPU ms", "CPU ms", "FPS", "appels", "tri. k"]]
	_meter.show_sweep(_sweep_rows)
	_next_sweep_step()

func _next_sweep_step() -> void:
	var tier := _tier
	var step := _sweep_step + 1
	var rows := _sweep_rows
	# Reset to the full tier, then remove one thing.
	_set_tier(tier)
	_meter.sweeping = true
	_sweep_rows = rows
	_meter.show_sweep(rows)
	if step >= SWEEP.size():
		# Stays on screen (no timed run over it) until a button is pressed.
		_meter.sweep_done = true
		return
	_sweep_step = step
	_sweep_time = 0.0
	_sweep_usec = 0
	_sweep_stats = Meter.new_stats()
	# Same stretch of the loop for every configuration.
	_time = 0.0
	match step:
		1: _world.grass_root.visible = false
		2: _world.tree_root.visible = false
		3: _world.sun.shadow_enabled = false
		4: _characters.set_fur_layers(0)
		5: _world.water.visible = false
		6:
			_world.particles.visible = false
			for light in _world.lights:
				light.visible = false
		7: get_viewport().scaling_3d_scale = 1.0

func _run_sweep() -> void:
	var now := Time.get_ticks_usec()
	var delta := (now - _sweep_usec) / 1000000.0 if _sweep_usec > 0 else 0.0
	_sweep_usec = now
	_sweep_time += delta
	if delta <= 0.0 or _sweep_time < SWEEP_SETTLE:
		return
	var rid := get_viewport().get_viewport_rid()
	Meter.add_frame(_sweep_stats, delta * 1000.0, RenderingServer.viewport_get_measured_render_time_gpu(rid),
			RenderingServer.viewport_get_measured_render_time_cpu(rid) + RenderingServer.get_frame_setup_time_cpu() + _meter.script_ms)
	if _sweep_time < SWEEP_SETTLE + SWEEP_MEASURE:
		return
	var s := _sweep_stats
	var info := _meter.snapshot()
	var row := [SWEEP[_sweep_step], "%.1f" % Meter.gpu_ms(s) if s.gpu_frames > 0 else "n/d", "%.1f" % Meter.cpu_ms(s),
			"%.1f" % Meter.fps(s), str(info.draws), str(roundi(info.tris / 1000.0))]
	_sweep_rows.append(row)
	print("PERF_SWEEP %s" % " | ".join(PackedStringArray(row)))
	_next_sweep_step()

func _place(t: float) -> void:
	_characters.update_characters(t, _world)
	var hero: Vector3 = _characters.hero.position
	_world.update_world(t, hero)
	# Third person behind the hero, about 25 degrees down, slowly swinging around.
	var forward := (_world.path_point(t + 1.0) - hero).normalized()
	var back := (-forward).rotated(Vector3.UP, 0.7 * sin(TAU * t / 30.0))
	var eye := hero + Vector3(back.x, 0.0, back.z).normalized() * 5.2 + Vector3(0, 2.3, 0)
	eye.y = maxf(eye.y, _world.height(eye.x, eye.z) + 1.0)
	_camera.look_at_from_position(eye, hero + forward * 2.0 + Vector3(0, 0.4, 0))

func _process(delta: float) -> void:
	var start := Time.get_ticks_usec()
	# A hitch must not teleport the hero.
	_time += minf(delta, 0.1)
	_real_time += delta
	_place(_time)
	_world.update_grass(_camera.position)
	var view := get_viewport()
	var size := view.get_visible_rect().size
	var window := Vector2(DisplayServer.window_get_size())
	var aspect := size.x / maxf(1.0, size.y)
	_camera.fov = clampf(remap(aspect, 4.0 / 3.0, 19.5 / 9.0, 55.0, 45.0), 45.0, 55.0)
	_meter.render_info = "3D %d×%d" % [int(window.x * view.scaling_3d_scale), int(window.y * view.scaling_3d_scale)]
	if _core:
		var days := fmod(_time * 2.0, 30.0)
		_meter.proof = "Rust (%s) : rappel à J+%.1f = %.1f %%" % [
				_core.build_target(), days, _core.retrievability(days, STABILITY_DAYS) * 100.0]
	else:
		_meter.proof = "Rust : ABSENT"
	_meter.script_ms = (Time.get_ticks_usec() - start) / 1000.0
	if _sweep_step >= 0:
		_run_sweep()
	_take_shots()

func _take_shots() -> void:
	if _shot_dir.is_empty() or _shot_at.is_empty() or _real_time < _shot_at[0]:
		return
	var at: float = _shot_at.pop_front()
	await RenderingServer.frame_post_draw
	get_viewport().get_texture().get_image().save_png("%s/shot_%d.png" % [_shot_dir, int(at)])
	print("PERF_SHOT %d %s" % [int(at), _meter.snapshot()])
	if _shot_at.is_empty():
		get_tree().quit()
