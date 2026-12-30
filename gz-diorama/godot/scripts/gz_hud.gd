class_name GzHud
extends CanvasLayer
## Minimalist, gallery-grade floating paper-and-ink UI for Guangzhou New Central Axis.
## Strict UI discipline: no secondary explanatory walls, let the miniature diorama speak.

signal light_selected(index: int)
signal preset_selected(preset_idx: int)
signal reset_requested()

const LIGHT_CLOCKS := ["12:30", "17:50", "21:12"]

var _light_buttons: Array[Button] = []
var _preset_buttons: Array[Button] = []
var _popover: PanelContainer
var _pop_title: Label
var _pop_meta: Label
var _pop_caption: Label
var _badge_panel: PanelContainer
var _title_lbl: Label
var _clock_panel: PanelContainer
var _clock_lbl: Label
var _pill_panel: PanelContainer


func setup(world_data: Dictionary, presets: Array) -> void:
	layer = 20
	var root := Control.new()
	root.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	root.mouse_filter = Control.MOUSE_FILTER_IGNORE
	add_child(root)

	# 1. Top-left minimal gallery header badge (pure title, no seal)
	_badge_panel = _make_paper_panel()
	_badge_panel.set_anchors_preset(Control.PRESET_TOP_LEFT)
	_badge_panel.position = Vector2(20, 18)
	root.add_child(_badge_panel)

	var title_info: Dictionary = world_data.get("title", {})
	_title_lbl = Label.new()
	_title_lbl.text = String(title_info.get("zh", "广州 · 新中轴"))
	_title_lbl.add_theme_font_size_override("font_size", 18)
	_title_lbl.add_theme_color_override("font_color", Color(0.23, 0.16, 0.13))
	_badge_panel.add_child(_title_lbl)

	# 2. Top-right pure HH:MM clock badge
	_clock_panel = _make_paper_panel()
	_clock_panel.set_anchors_preset(Control.PRESET_TOP_RIGHT)
	_clock_panel.grow_horizontal = Control.GROW_DIRECTION_BEGIN
	_clock_panel.offset_right = -20
	_clock_panel.offset_top = 18
	root.add_child(_clock_panel)

	_clock_lbl = Label.new()
	_clock_lbl.text = LIGHT_CLOCKS[0]
	_clock_lbl.add_theme_font_size_override("font_size", 15)
	_clock_lbl.add_theme_color_override("font_color", Color(0.23, 0.16, 0.13))
	_clock_panel.add_child(_clock_lbl)

	# 3. Bottom-center compact floating control pill
	_pill_panel = _make_paper_panel()
	_pill_panel.set_anchors_preset(Control.PRESET_CENTER_BOTTOM)
	_pill_panel.grow_horizontal = Control.GROW_DIRECTION_BOTH
	_pill_panel.grow_vertical = Control.GROW_DIRECTION_BEGIN
	_pill_panel.offset_bottom = -18
	root.add_child(_pill_panel)

	var pill := HBoxContainer.new()
	pill.add_theme_constant_override("separation", 6)
	_pill_panel.add_child(pill)

	var light_labels := ["昼", "暮", "夜"]
	for i in range(light_labels.size()):
		var btn := _make_pill_btn(light_labels[i])
		btn.pressed.connect(func(): light_selected.emit(i))
		pill.add_child(btn)
		_light_buttons.append(btn)

	var sep := VSeparator.new()
	pill.add_child(sep)

	for i in range(presets.size()):
		var pr: Dictionary = presets[i]
		var btn := _make_pill_btn(String(pr.get("labelZh", str(i + 1))))
		btn.pressed.connect(func(): preset_selected.emit(i))
		pill.add_child(btn)
		_preset_buttons.append(btn)

	var reset_btn := _make_pill_btn("复位")
	reset_btn.pressed.connect(func(): reset_requested.emit())
	pill.add_child(reset_btn)

	# 4. Clean landmark popover (hidden until a landmark is clicked; sits below clock badge)
	_popover = _make_paper_panel()
	_popover.set_anchors_preset(Control.PRESET_TOP_RIGHT)
	_popover.grow_horizontal = Control.GROW_DIRECTION_BEGIN
	_popover.offset_right = -20
	_popover.offset_top = 64
	_popover.visible = false
	root.add_child(_popover)

	var pv := VBoxContainer.new()
	pv.add_theme_constant_override("separation", 4)
	pv.custom_minimum_size = Vector2(240, 0)
	_popover.add_child(pv)

	_pop_title = Label.new()
	_pop_title.add_theme_font_size_override("font_size", 16)
	_pop_title.add_theme_color_override("font_color", Color(0.23, 0.16, 0.13))
	pv.add_child(_pop_title)

	_pop_meta = Label.new()
	_pop_meta.add_theme_font_size_override("font_size", 11)
	_pop_meta.add_theme_color_override("font_color", Color(0.45, 0.36, 0.29))
	pv.add_child(_pop_meta)

	_pop_caption = Label.new()
	_pop_caption.autowrap_mode = TextServer.AUTOWRAP_WORD_SMART
	_pop_caption.add_theme_font_size_override("font_size", 13)
	_pop_caption.add_theme_color_override("font_color", Color(0.30, 0.22, 0.18))
	pv.add_child(_pop_caption)

	sync_light(0)


func _make_paper_panel() -> PanelContainer:
	var panel := PanelContainer.new()
	var sb := StyleBoxFlat.new()
	sb.bg_color = Color(0.984, 0.969, 0.918, 0.92)
	sb.border_color = Color(0.231, 0.157, 0.125, 0.28)
	sb.set_border_width_all(1)
	sb.set_corner_radius_all(6)
	sb.content_margin_left = 12
	sb.content_margin_right = 12
	sb.content_margin_top = 8
	sb.content_margin_bottom = 8
	panel.add_theme_stylebox_override("panel", sb)
	return panel


func _make_pill_btn(text: String) -> Button:
	var btn := Button.new()
	btn.text = text
	btn.flat = true
	btn.focus_mode = Control.FOCUS_NONE
	btn.add_theme_font_size_override("font_size", 13)
	btn.add_theme_color_override("font_color", Color(0.28, 0.20, 0.16))
	btn.add_theme_color_override("font_hover_color", Color(0.75, 0.24, 0.20))
	return btn


func sync_light(index: int) -> void:
	var is_night := (index == 2)
	var bg := Color(0.118, 0.145, 0.220, 0.90) if is_night else Color(0.984, 0.969, 0.918, 0.92)
	var border := Color(0.92, 0.85, 0.65, 0.30) if is_night else Color(0.231, 0.157, 0.125, 0.28)
	var fg := Color(0.96, 0.93, 0.84) if is_night else Color(0.23, 0.16, 0.13)
	var accent := Color(1.0, 0.82, 0.40) if is_night else Color(0.78, 0.25, 0.20)

	for p in [_badge_panel, _clock_panel, _pill_panel, _popover]:
		if p == null:
			continue
		var sb: StyleBoxFlat = p.get_theme_stylebox("panel").duplicate()
		sb.bg_color = bg
		sb.border_color = border
		p.add_theme_stylebox_override("panel", sb)

	if _title_lbl != null:
		_title_lbl.add_theme_color_override("font_color", fg)
	if _clock_lbl != null:
		_clock_lbl.text = LIGHT_CLOCKS[clampi(index, 0, LIGHT_CLOCKS.size() - 1)]
		_clock_lbl.add_theme_color_override("font_color", fg)

	for i in range(_light_buttons.size()):
		_light_buttons[i].add_theme_color_override("font_color", accent if i == index else fg)
	for b in _preset_buttons:
		b.add_theme_color_override("font_color", fg)
	if _pop_title != null:
		_pop_title.add_theme_color_override("font_color", fg)
		_pop_caption.add_theme_color_override("font_color", fg.darkened(0.08))


func get_clock_text() -> String:
	return _clock_lbl.text if _clock_lbl != null else ""


func show_landmark(lm: Dictionary) -> void:
	if lm.is_empty():
		_popover.visible = false
		return
	_pop_title.text = String(lm.get("nameZh", ""))
	var h := int(lm.get("realHeightM", 0))
	var en := String(lm.get("nameEn", ""))
	_pop_meta.text = ("%s · %dm" % [en, h]) if h > 0 else en
	_pop_caption.text = String(lm.get("captionZh", ""))
	_popover.visible = true
