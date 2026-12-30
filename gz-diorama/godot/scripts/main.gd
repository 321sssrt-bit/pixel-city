extends Node2D
## Root controller for Guangzhou New Central Axis Year-End Paper Diorama.
## Smooth mouse-drag pan with inertia, cursor-anchored crisp zoom (1x-4x),
## keyboard navigation (WASD/Arrows, L lighting, 1-5 axis stations, R reset, Space pause).

const RendererScript = preload("res://scripts/gz_renderer.gd")
const HudScript = preload("res://scripts/gz_hud.gd")

var view: GzRenderer
var hud: GzHud
var camera: Camera2D

var target_pos := Vector2(-40.0, -10.0)
var target_zoom := 1.5
var min_zoom := 0.75
var max_zoom := 4.0
var pan_min := Vector2(-960.0, -620.0)
var pan_max := Vector2(880.0, 620.0)

var _dragging := false
var _drag_moved := false
var _drag_start := Vector2.ZERO
var _last_mouse := Vector2.ZERO
var _velocity := Vector2.ZERO


func _ready() -> void:
	view = RendererScript.new()
	add_child(view)

	camera = Camera2D.new()
	camera.position_smoothing_enabled = false
	add_child(camera)
	camera.make_current()

	var cam_cfg: Dictionary = view.world_data.get("camera", {})
	if cam_cfg.has("defaultCenter"):
		target_pos = Vector2(float(cam_cfg["defaultCenter"][0]), float(cam_cfg["defaultCenter"][1]))
	target_zoom = float(cam_cfg.get("defaultZoom", 1.5))
	min_zoom = float(cam_cfg.get("minZoom", 0.75))
	max_zoom = float(cam_cfg.get("maxZoom", 4.0))
	if cam_cfg.has("panBounds"):
		var pb: Dictionary = cam_cfg["panBounds"]
		pan_min = Vector2(float(pb.get("minX", -960.0)), float(pb.get("minY", -620.0)))
		pan_max = Vector2(float(pb.get("maxX", 880.0)), float(pb.get("maxY", 620.0)))

	camera.position = target_pos
	camera.zoom = Vector2(target_zoom, target_zoom)

	hud = HudScript.new()
	add_child(hud)
	hud.setup(view.world_data, view.get_presets())
	hud.light_selected.connect(_set_light)
	hud.preset_selected.connect(jump_to_preset)
	hud.reset_requested.connect(reset_view)


func _set_light(idx: int) -> void:
	view.set_lighting(idx)
	hud.sync_light(view.light_mode)


func jump_to_preset(idx: int) -> void:
	var presets := view.get_presets()
	if idx < 0 or idx >= presets.size():
		return
	var pr: Dictionary = presets[idx]
	var c: Array = pr.get("center", [-40.0, -10.0])
	target_pos = Vector2(float(c[0]), float(c[1]))
	target_zoom = clampf(float(pr.get("zoom", 1.5)), min_zoom, max_zoom)
	_velocity = Vector2.ZERO


func reset_view() -> void:
	jump_to_preset(0)
	hud.show_landmark({})


func _unhandled_input(event: InputEvent) -> void:
	if event is InputEventMouseButton:
		if event.button_index == MOUSE_BUTTON_LEFT:
			if event.pressed:
				_dragging = true
				_drag_moved = false
				_drag_start = event.position
				_last_mouse = event.position
				_velocity = Vector2.ZERO
			else:
				if _dragging and not _drag_moved:
					var world_pos: Vector2 = get_canvas_transform().affine_inverse() * event.position
					hud.show_landmark(view.pick_landmark(world_pos))
				_dragging = false
		elif event.pressed and (event.button_index == MOUSE_BUTTON_WHEEL_UP or event.button_index == MOUSE_BUTTON_WHEEL_DOWN):
			var factor := 1.18 if event.button_index == MOUSE_BUTTON_WHEEL_UP else (1.0 / 1.18)
			_zoom_at_screen(event.position, clampf(target_zoom * factor, min_zoom, max_zoom))

	elif event is InputEventMouseMotion and _dragging:
		var delta_px: Vector2 = event.position - _last_mouse
		_last_mouse = event.position
		if event.position.distance_to(_drag_start) > 5.0:
			_drag_moved = true
		var world_delta := -delta_px / maxf(camera.zoom.x, 0.25)
		target_pos = (target_pos + world_delta).clamp(pan_min, pan_max)
		camera.position = target_pos
		_velocity = world_delta * 12.0

	elif event is InputEventKey and event.pressed and not event.echo:
		match event.keycode:
			KEY_L:
				_set_light((view.light_mode + 1) % 3)
			KEY_R:
				reset_view()
			KEY_SPACE:
				view.frozen = not view.frozen
			KEY_ESCAPE:
				hud.show_landmark({})
			KEY_1:
				jump_to_preset(0)
			KEY_2:
				jump_to_preset(1)
			KEY_3:
				jump_to_preset(2)
			KEY_4:
				jump_to_preset(3)
			KEY_5:
				jump_to_preset(4)


func _zoom_at_screen(screen_pos: Vector2, new_zoom: float) -> void:
	var before: Vector2 = get_canvas_transform().affine_inverse() * screen_pos
	target_zoom = new_zoom
	var vp_half := get_viewport_rect().size * 0.5
	var after_offset := (screen_pos - vp_half) / new_zoom
	target_pos = (before - after_offset).clamp(pan_min, pan_max)


func _process(delta: float) -> void:
	var kb := Vector2.ZERO
	if Input.is_key_pressed(KEY_A) or Input.is_key_pressed(KEY_LEFT):
		kb.x -= 1.0
	if Input.is_key_pressed(KEY_D) or Input.is_key_pressed(KEY_RIGHT):
		kb.x += 1.0
	if Input.is_key_pressed(KEY_W) or Input.is_key_pressed(KEY_UP):
		kb.y -= 1.0
	if Input.is_key_pressed(KEY_S) or Input.is_key_pressed(KEY_DOWN):
		kb.y += 1.0
	if kb.length_squared() > 0.0:
		var pan_speed := 360.0 / maxf(camera.zoom.x, 0.5)
		target_pos = (target_pos + kb.normalized() * pan_speed * delta).clamp(pan_min, pan_max)
		_velocity = Vector2.ZERO
	elif not _dragging and _velocity.length_squared() > 1.0:
		target_pos = (target_pos + _velocity * delta).clamp(pan_min, pan_max)
		_velocity = _velocity.lerp(Vector2.ZERO, minf(1.0, delta * 7.0))

	camera.position = camera.position.lerp(target_pos, minf(1.0, delta * 12.0))
	var z := lerpf(camera.zoom.x, target_zoom, minf(1.0, delta * 14.0))
	camera.zoom = Vector2(z, z)
