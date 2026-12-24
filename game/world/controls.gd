extends Control
## Touch: floating stick under the left thumb, camera drag and hop on the right.
## Keyboard (desktop tests): arrows or WASD, space.

const STICK_RADIUS := 90.0

var move := Vector2.ZERO
var gliding := false
var _turn := 0.0
var _jump := false
var _stick_finger := -1
var _stick_origin := Vector2.ZERO
var _stick_at := Vector2.ZERO
var _look_finger := -1
var _look_travel := 0.0
var _look_time := 0

func _ready() -> void:
	set_anchors_preset(Control.PRESET_FULL_RECT)
	mouse_filter = Control.MOUSE_FILTER_IGNORE

func take_turn() -> float:
	var t := _turn
	_turn = 0.0
	return t

func take_jump() -> bool:
	var j := _jump or Input.is_physical_key_pressed(KEY_SPACE)
	_jump = false
	return j

func vector() -> Vector2:
	var keys := Vector2(
			float(Input.is_physical_key_pressed(KEY_D) or Input.is_physical_key_pressed(KEY_RIGHT))
			- float(Input.is_physical_key_pressed(KEY_A) or Input.is_physical_key_pressed(KEY_LEFT)),
			float(Input.is_physical_key_pressed(KEY_S) or Input.is_physical_key_pressed(KEY_DOWN))
			- float(Input.is_physical_key_pressed(KEY_W) or Input.is_physical_key_pressed(KEY_UP)))
	return move if keys == Vector2.ZERO else keys.normalized()

func _notification(what: int) -> void:
	# A lost touch must not leave the hero running.
	if what == NOTIFICATION_APPLICATION_FOCUS_OUT:
		_release_all()

func _release_all() -> void:
	_stick_finger = -1
	_look_finger = -1
	move = Vector2.ZERO
	gliding = false
	queue_redraw()

func _unhandled_input(event: InputEvent) -> void:
	var width := get_viewport_rect().size.x
	if event is InputEventScreenTouch:
		if event.pressed:
			if event.position.x < width * 0.45 and _stick_finger < 0:
				_stick_finger = event.index
				_stick_origin = event.position
				_stick_at = event.position
			elif _look_finger < 0:
				_look_finger = event.index
				_look_travel = 0.0
				_look_time = Time.get_ticks_msec()
				gliding = true
		elif event.index == _stick_finger:
			_stick_finger = -1
			move = Vector2.ZERO
		elif event.index == _look_finger:
			_look_finger = -1
			gliding = false
			if _look_travel < 14.0 and Time.get_ticks_msec() - _look_time < 250:
				_jump = true
		queue_redraw()
	elif event is InputEventScreenDrag:
		if event.index == _stick_finger:
			_stick_at = event.position
			var offset := _stick_at - _stick_origin
			# The base follows a thumb that drifts away.
			if offset.length() > STICK_RADIUS:
				_stick_origin = _stick_at - offset.limit_length(STICK_RADIUS)
			move = ((_stick_at - _stick_origin) / STICK_RADIUS).limit_length(1.0)
			queue_redraw()
		elif event.index == _look_finger:
			_look_travel += event.relative.length()
			_turn -= event.relative.x / width * 4.2

func _draw() -> void:
	if _stick_finger < 0:
		return
	draw_circle(_stick_origin, STICK_RADIUS, Color(1, 1, 1, 0.07))
	draw_arc(_stick_origin, STICK_RADIUS, 0.0, TAU, 48, Color(1, 1, 1, 0.22), 2.0, true)
	draw_circle(_stick_origin + (_stick_at - _stick_origin).limit_length(STICK_RADIUS), 30.0, Color(1, 1, 1, 0.3))
