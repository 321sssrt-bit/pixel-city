class_name GzRenderer
extends Node2D
## 5-pass Afterbloom Paper Diorama renderer for Guangzhou New Central Axis (OSM v2).
## Supports dynamic 1792x1152 organic OSM terrain plates, interleaved depth-banded
## real OSM city fabric (343 context buildings), 21 hero landmarks, 16 urban lamps,
## SubViewport Pearl River reflections & clipped shadows, and Year-End animations.

const Grid = preload("res://scripts/gz_grid.gd")

const VIEWS := ["day", "dusk", "night"]
const MAX_LIGHTS := 16

var world_data: Dictionary = {}
var district_data: Dictionary = {}
var manifest_data: Dictionary = {}
var fabric_data: Dictionary = {}

var canvas_origin: Vector2 = Vector2(-896.0, -544.0)
var canvas_size: Vector2i = Vector2i(1792, 1152)

var light_mode: int = 0 # 0=Day, 1=Dusk, 2=Night
var clock_s: float = 0.0
var frozen: bool = false

var paper_mat: ShaderMaterial
var shadow_vp: SubViewport
var mirror_vp: SubViewport
var carto_layer: Node2D
var shadow_drop_outer: Sprite2D
var shadow_drop_inner: Sprite2D
var world_root: Node2D
var anim_layer: Node2D

var all_materials: Array[ShaderMaterial] = []
var timed_materials: Array[ShaderMaterial] = []
var casters: Array[Dictionary] = []
var landmark_records: Array[Dictionary] = []
var fabric_band_count: int = 0
var fabric_building_count: int = 0
var base_lights := PackedVector4Array()
var shimmer_anchors := PackedVector4Array()
var textures: Dictionary = {}

var _cruise_paths: Array[Dictionary] = []
var _tram_track: Dictionary = {}


func _ready() -> void:
	_load_json_data()
	_setup_backdrop()
	_setup_cartographic_hints()
	_setup_offscreen_viewports()
	_build_terrain_passes()
	_build_landmarks_and_fabric()
	_setup_living_animations()
	set_lighting(light_mode)


func _load_json_data() -> void:
	world_data = _read_json("res://data/world.json")
	var dist_rel := "data/districts/central_axis.json"
	if world_data.has("districts"):
		for d in world_data["districts"]:
			if d.get("status", "") == "active" and d.has("data"):
				dist_rel = String(d["data"])
				break
	district_data = _read_json("res://" + dist_rel)
	if FileAccess.file_exists("res://assets/iso/manifest.json"):
		manifest_data = _read_json("res://assets/iso/manifest.json")

	var fabric_rel := String(district_data.get("fabricManifest", "assets/iso/fabric/manifest.json"))
	if fabric_rel != "" and FileAccess.file_exists("res://" + fabric_rel):
		fabric_data = _read_json("res://" + fabric_rel)

	var c: Dictionary = district_data.get("canvas", {})
	if c.has("width") and c.has("height"):
		canvas_size = Vector2i(int(c["width"]), int(c["height"]))
	if c.has("origin") and c["origin"] is Array and c["origin"].size() >= 2:
		canvas_origin = Vector2(float(c["origin"][0]), float(c["origin"][1]))


func _read_json(path: String) -> Dictionary:
	if not FileAccess.file_exists(path):
		push_warning("Missing JSON: " + path)
		return {}
	var text := FileAccess.get_file_as_string(path)
	var parsed = JSON.parse_string(text)
	return parsed if parsed is Dictionary else {}


func _load_png(res_path: String) -> Texture2D:
	if textures.has(res_path):
		return textures[res_path]
	if not FileAccess.file_exists(res_path):
		return null
	var img := Image.new()
	var err := img.load_png_from_buffer(FileAccess.get_file_as_bytes(res_path))
	if err != OK:
		push_warning("Failed to load PNG: " + res_path)
		return null
	var tex := ImageTexture.create_from_image(img)
	textures[res_path] = tex
	return tex


func _solid_placeholder_tex(w: int, h: int, fill_hex: String) -> Texture2D:
	var key := "__placeholder_%dx%d_%s" % [w, h, fill_hex]
	if textures.has(key):
		return textures[key]
	var img := Image.create(maxi(8, w), maxi(8, h), false, Image.FORMAT_RGBA8)
	img.fill(Color(0, 0, 0, 0))
	var col := Color.from_string(fill_hex, Color(0.84, 0.80, 0.72, 1.0))
	var shade := col.darkened(0.22)
	var ink := Color(0.231, 0.157, 0.125, 1.0)
	var cx := w / 2
	var top_y := maxi(4, h / 6)
	var bot_y := h - 6
	var half_w := mini(w / 2 - 4, 24)
	for y in range(top_y, bot_y):
		for x in range(cx - half_w, cx + half_w):
			var is_border := (y == top_y or y == bot_y - 1 or x == cx - half_w or x == cx + half_w - 1)
			img.set_pixel(x, y, ink if is_border else (col if x < cx else shade))
	var tex := ImageTexture.create_from_image(img)
	textures[key] = tex
	return tex


func _make_shader(shader_name: String) -> ShaderMaterial:
	var mat := ShaderMaterial.new()
	mat.shader = load("res://shaders/iso/iso_" + shader_name + ".gdshader")
	all_materials.append(mat)
	if shader_name in ["paper_backdrop", "water_reflection", "atmosphere_overlay"]:
		timed_materials.append(mat)
	return mat


func _make_grade(norm_tex: Texture2D, emit_tex: Texture2D, finish: String, anim_tag: String = "") -> ShaderMaterial:
	var mat := _make_shader("diorama_grade")
	mat.set_shader_parameter(finish + "_finish", true)
	if norm_tex != null:
		mat.set_shader_parameter("normal_tex", norm_tex)
		mat.set_shader_parameter("has_normal", 1.0)
	if emit_tex != null:
		mat.set_shader_parameter("emit_tex", emit_tex)
		mat.set_shader_parameter("has_emit", 1.0)
	if anim_tag == "canton_led_bands":
		mat.set_shader_parameter("canton_led_mode", 1.0)
		timed_materials.append(mat)
	elif anim_tag == "haixinsha_sails":
		mat.set_shader_parameter("haixinsha_sail_mode", 1.0)
		timed_materials.append(mat)
	return mat


func _add_sheet(parent: Node, tex: Texture2D, pos: Vector2, z: int, mat: Material) -> Sprite2D:
	var s := Sprite2D.new()
	s.texture = tex
	s.centered = false
	s.texture_filter = CanvasItem.TEXTURE_FILTER_NEAREST
	s.position = pos
	s.z_index = z
	s.material = mat
	parent.add_child(s)
	return s


func _sort_z_from_wy(sort_y: float) -> int:
	# Maps world sortY (~[-450..+450]) into Godot z_index [100..1900], strictly
	# above shadow_composite (-14) and below animations (1950) & atmosphere (2020).
	return clampi(roundi(sort_y * 2.0) + 1000, 10, 1940)


func _setup_backdrop() -> void:
	var backdrop_layer := CanvasLayer.new()
	backdrop_layer.layer = -10
	add_child(backdrop_layer)

	var rect := ColorRect.new()
	rect.set_anchors_and_offsets_preset(Control.PRESET_FULL_RECT)
	rect.mouse_filter = Control.MOUSE_FILTER_IGNORE
	paper_mat = _make_shader("paper_backdrop")
	rect.material = paper_mat
	backdrop_layer.add_child(rect)


func _setup_cartographic_hints() -> void:
	carto_layer = Node2D.new()
	carto_layer.z_index = -60
	carto_layer.draw.connect(_draw_cartographic_hints)
	add_child(carto_layer)


func _draw_cartographic_hints() -> void:
	var is_night := (light_mode == 2)
	var line_col := Color(0.54, 0.64, 0.80, 0.16) if is_night else Color(0.45, 0.37, 0.29, 0.16)
	var river_col := Color(0.32, 0.56, 0.78, 0.18) if is_night else Color(0.28, 0.54, 0.64, 0.18)
	var hints: Dictionary = world_data.get("cartographicHints", {})

	for key in ["riverContinuationWest", "riverContinuationEast"]:
		if hints.has(key) and hints[key] is Array and hints[key].size() >= 2:
			var pts := PackedVector2Array()
			for p in hints[key]:
				pts.append(Vector2(float(p[0]), float(p[1])))
			carto_layer.draw_polyline(pts, river_col, 2.0, true)

	if hints.has("axisMeridianLine"):
		var m: Dictionary = hints["axisMeridianLine"]
		var a := Vector2(float(m["startWorld"][0]), float(m["startWorld"][1]))
		var b := Vector2(float(m["endWorld"][0]), float(m["endWorld"][1]))
		carto_layer.draw_dashed_line(a, b, line_col, 1.0, 8.0)

	for d in world_data.get("districts", []):
		if d.get("status", "") != "planned" or not d.has("footprintHint"):
			continue
		var poly := PackedVector2Array()
		for p in d["footprintHint"]:
			poly.append(Vector2(float(p[0]), float(p[1])))
		if poly.size() >= 3:
			poly.append(poly[0])
			carto_layer.draw_polyline(poly, line_col, 1.0, true)


func _setup_offscreen_viewports() -> void:
	shadow_vp = _make_subviewport("Silhouette")
	mirror_vp = _make_subviewport("BankMirror")


func _make_subviewport(label: String) -> SubViewport:
	var vp := SubViewport.new()
	vp.name = label
	vp.size = canvas_size
	vp.disable_3d = true
	vp.transparent_bg = true
	vp.render_target_update_mode = SubViewport.UPDATE_ONCE
	add_child(vp)
	vp.canvas_transform = Transform2D(0.0, -canvas_origin)
	return vp


func _build_terrain_passes() -> void:
	var plates: Dictionary = district_data.get("plates", {})
	var tex_ground := _load_png("res://" + String(plates.get("groundDay", "assets/iso/tiles/diorama_ground_day.png")))
	var tex_ground_n := _load_png("res://" + String(plates.get("groundNormal", "assets/iso/tiles/diorama_ground_n.png")))
	var tex_bed := _load_png("res://" + String(plates.get("riverBed", "assets/iso/tiles/diorama_river_bed.png")))
	var tex_river := _load_png("res://" + String(plates.get("riverMask", "assets/iso/tiles/diorama_river_mask.png")))
	var tex_clip := _load_png("res://" + String(plates.get("islandClip", "assets/iso/tiles/diorama_island_clip.png")))

	var cliff_h := float(district_data.get("canvas", {}).get("cliffHeight", 26.0))
	if tex_clip != null:
		shadow_drop_outer = _add_sheet(self, tex_clip, canvas_origin + Vector2(5.0, cliff_h + 4.0), -52, null)
		shadow_drop_inner = _add_sheet(self, tex_clip, canvas_origin + Vector2(2.5, cliff_h), -50, null)

	if tex_bed != null:
		_add_sheet(self, tex_bed, canvas_origin, -32, _make_grade(null, null, "ground"))

	if tex_river != null:
		var water_mat := _make_shader("water_reflection")
		water_mat.set_shader_parameter("reflection_tex", mirror_vp.get_texture())
		water_mat.set_shader_parameter("river_mask", tex_river)
		water_mat.set_shader_parameter("canvas_size", Vector2(canvas_size))
		water_mat.set_shader_parameter("local_river_optics", true)
		_pack_shimmer_anchors()
		water_mat.set_shader_parameter("water_shimmer_anchors", shimmer_anchors)
		water_mat.set_shader_parameter("water_shimmer_count", shimmer_anchors.size())
		_add_sheet(self, tex_river, canvas_origin, -28, water_mat)

	if tex_ground != null:
		_add_sheet(self, tex_ground, canvas_origin, -24, _make_grade(tex_ground_n, null, "ground"))

	if tex_clip != null:
		var shadow_mat := _make_shader("shadow_composite")
		shadow_mat.set_shader_parameter("shadow_tex", shadow_vp.get_texture())
		shadow_mat.set_shader_parameter("island_clip_tex", tex_clip)
		shadow_mat.set_shader_parameter("use_island_clip", 1.0)
		_add_sheet(self, tex_clip, canvas_origin, -14, shadow_mat)

		var atmo_mat := _make_shader("atmosphere_overlay")
		atmo_mat.set_shader_parameter("island_clip_tex", tex_clip)
		atmo_mat.set_shader_parameter("use_clip_mask", 1.0)
		atmo_mat.set_shader_parameter("canvas_origin", canvas_origin)
		atmo_mat.set_shader_parameter("canvas_size", Vector2(canvas_size))
		_add_sheet(self, tex_clip, canvas_origin, 2020, atmo_mat)


func _pack_shimmer_anchors() -> void:
	shimmer_anchors.clear()
	for a in district_data.get("waterShimmerAnchors", []):
		if shimmer_anchors.size() >= 4:
			break
		var w: Array = a.get("world", [0, 0])
		shimmer_anchors.append(Vector4(
			float(w[0]), float(w[1]),
			float(a.get("sigma", 20.0)),
			float(a.get("intensity", 1.0))
		))


func _build_landmarks_and_fabric() -> void:
	world_root = Node2D.new()
	world_root.name = "CityWorld"
	add_child(world_root)

	base_lights.clear()
	for lamp in district_data.get("nightLamps", []):
		if base_lights.size() >= MAX_LIGHTS:
			break
		var w: Array = lamp.get("world", [0, 0])
		base_lights.append(Vector4(
			float(w[0]), float(w[1]),
			float(lamp.get("radius", 110.0)),
			float(lamp.get("intensity", 1.0))
		))

	var manifest_sprites: Dictionary = manifest_data.get("sprites", {})
	landmark_records.clear()
	casters.clear()
	fabric_band_count = 0
	fabric_building_count = 0

	# 1. Load interleaved OSM context building bands from fabric/manifest.json
	for band in fabric_data.get("bands", []):
		var day_rel := String(band.get("day", band.get("files", {}).get("day", "")))
		var norm_rel := String(band.get("normal", band.get("files", {}).get("normal", "")))
		var emit_rel := String(band.get("emit", band.get("files", {}).get("emit", "")))
		if day_rel == "":
			continue
		var day_tex := _load_png("res://" + day_rel)
		if day_tex == null:
			continue
		var norm_tex := _load_png("res://" + norm_rel) if norm_rel != "" else null
		var emit_tex := _load_png("res://" + emit_rel) if emit_rel != "" else null

		var foot: Vector2
		var anchor: Vector2
		if band.has("world") and band["world"] is Array and band.has("anchor") and band["anchor"] is Array:
			foot = Vector2(float(band["world"][0]), float(band["world"][1]))
			anchor = Vector2(float(band["anchor"][0]), float(band["anchor"][1]))
		else:
			var tl := Vector2(float(band.get("worldX", 0.0)), float(band.get("worldY", 0.0)))
			var bsz := day_tex.get_size()
			# Pivot near bottom-center for clean shear shadows & vertical mirror flip
			anchor = Vector2(bsz.x * 0.5, bsz.y)
			foot = tl + anchor

		var sort_y := float(band.get("sortY", foot.y))
		var z := _sort_z_from_wy(sort_y)
		var grade_mat := _make_grade(norm_tex, emit_tex, "architectural")

		var front := _add_sheet(world_root, day_tex, foot, z, grade_mat)
		front.offset = -anchor

		if bool(band.get("castShadow", true)):
			var cast := _add_sheet(shadow_vp, day_tex, foot, z, null)
			cast.offset = -anchor
			casters.append({ "node": cast, "foot": foot })

		if bool(band.get("reflectInWater", false)):
			var echo := _add_sheet(mirror_vp, day_tex, foot, z, grade_mat)
			echo.offset = -anchor
			echo.transform = Transform2D(Vector2.RIGHT, Vector2(0.0, -0.82), foot + Vector2(0.0, 4.0))

		fabric_band_count += 1
		fabric_building_count += int(band.get("buildingCount", 0))

	# 2. Load 21 hero landmarks interleaved on the exact same sortY scale
	for lm in district_data.get("landmarks", []):
		var id := String(lm.get("id", ""))
		var g_arr: Array = lm.get("grid", [35, 36])
		var fp_arr: Array = lm.get("footprint", [2, 2])
		var grid_pos := Vector2(float(g_arr[0]), float(g_arr[1]))
		var fp := Vector2(float(fp_arr[0]), float(fp_arr[1]))

		var foot: Vector2
		if lm.has("world") and lm["world"] is Array and lm["world"].size() >= 2:
			foot = Vector2(float(lm["world"][0]), float(lm["world"][1]))
		else:
			foot = Grid.footprint_bottom_world(grid_pos, fp)

		var sort_y: float
		if lm.has("sortY"):
			sort_y = float(lm["sortY"]) + float(lm.get("sortBias", 0))
		else:
			sort_y = foot.y + float(lm.get("sortBias", 0))
		var z := _sort_z_from_wy(sort_y)

		var sp: Dictionary = lm.get("sprite", {})
		var day_tex := _load_png("res://" + String(sp.get("day", "")))
		var norm_tex := _load_png("res://" + String(sp.get("normal", "")))
		var emit_tex := _load_png("res://" + String(sp.get("emit", "")))

		var anchor_arr: Array = sp.get("anchor", [48, 80])
		if manifest_sprites.has(id) and manifest_sprites[id].has("anchor"):
			anchor_arr = manifest_sprites[id]["anchor"]
		var anchor := Vector2(float(anchor_arr[0]), float(anchor_arr[1]))

		if day_tex == null:
			var sc: Array = sp.get("suggestedCanvas", [96, 96])
			day_tex = _solid_placeholder_tex(int(sc[0]), int(sc[1]), String(lm.get("fallbackColor", "#D6CCB6")))

		var anim_tag := String(lm.get("animation", ""))
		var grade_mat := _make_grade(norm_tex, emit_tex, "architectural", anim_tag)

		var front := _add_sheet(world_root, day_tex, foot, z, grade_mat)
		front.offset = -anchor

		if bool(lm.get("castShadow", true)):
			var cast := _add_sheet(shadow_vp, day_tex, foot, z, null)
			cast.offset = -anchor
			casters.append({ "node": cast, "foot": foot })

		if bool(lm.get("reflectInWater", true)):
			var echo := _add_sheet(mirror_vp, day_tex, foot, z, grade_mat)
			echo.offset = -anchor
			echo.transform = Transform2D(Vector2.RIGHT, Vector2(0.0, -0.82), foot + Vector2(0.0, 4.0))

		var tex_size := day_tex.get_size()
		var bounds := Rect2(foot - anchor, tex_size)
		landmark_records.append({
			"id": id,
			"data": lm,
			"foot": foot,
			"z": z,
			"bounds": bounds,
		})


func _setup_living_animations() -> void:
	anim_layer = Node2D.new()
	anim_layer.name = "LivingAnimations"
	anim_layer.z_index = 1950
	anim_layer.draw.connect(_draw_living_animations)
	add_child(anim_layer)

	var anims: Dictionary = district_data.get("animations", {})
	_cruise_paths.clear()
	for cp in anims.get("cruisePaths", []):
		_cruise_paths.append(cp)
	_tram_track = anims.get("tramTrack", {})


func _sample_polyline(item: Dictionary, phase_01: float) -> Dictionary:
	var world_pts: Array[Vector2] = []
	if item.has("waypointsWorld") and item["waypointsWorld"] is Array:
		for wp in item["waypointsWorld"]:
			world_pts.append(Vector2(float(wp[0]), float(wp[1])))
	elif item.has("waypointsGrid") and item["waypointsGrid"] is Array:
		for wp in item["waypointsGrid"]:
			world_pts.append(Grid.grid_to_world(Vector2(float(wp[0]), float(wp[1]))))
	if world_pts.size() < 2:
		return { "pos": Vector2.ZERO, "dir": Vector2.RIGHT }
	var seg_lens: Array[float] = []
	var total := 0.0
	for i in range(world_pts.size() - 1):
		var l := world_pts[i].distance_to(world_pts[i + 1])
		seg_lens.append(l)
		total += l
	if total <= 0.001:
		return { "pos": world_pts[0], "dir": Vector2.RIGHT }
	var target := fposmod(phase_01, 1.0) * total
	var acc := 0.0
	for i in range(seg_lens.size()):
		if acc + seg_lens[i] >= target or i == seg_lens.size() - 1:
			var t := clampf((target - acc) / maxf(seg_lens[i], 0.001), 0.0, 1.0)
			var pos := world_pts[i].lerp(world_pts[i + 1], t)
			var dir := (world_pts[i + 1] - world_pts[i]).normalized()
			return { "pos": pos, "dir": dir }
		acc += seg_lens[i]
	return { "pos": world_pts[0], "dir": Vector2.RIGHT }


func _draw_living_animations() -> void:
	var night_w := 1.0 if light_mode == 2 else (0.55 if light_mode == 1 else 0.0)
	for idx in range(_cruise_paths.size()):
		var cp: Dictionary = _cruise_paths[idx]
		var speed := float(cp.get("speedPxPerSec", 14.0)) * 0.0014
		var sample := _sample_polyline(cp, clock_s * speed + float(idx) * 0.37)
		var pos: Vector2 = sample["pos"]
		var dir: Vector2 = sample["dir"]
		var body_col := Color.from_string(String(cp.get("bodyColor", "#FBF7EA")), Color.WHITE)
		var glow_col := Color.from_string(String(cp.get("glowColor", "#FFD066")), Color.GOLD)

		var wake_col := Color(0.85, 0.95, 0.98, 0.45 if night_w < 0.5 else 0.28)
		anim_layer.draw_line(pos - dir * 3.0, pos - dir * 11.0 + Vector2(-dir.y, dir.x) * 2.0, wake_col, 1.0)
		anim_layer.draw_line(pos - dir * 3.0, pos - dir * 11.0 - Vector2(-dir.y, dir.x) * 2.0, wake_col, 1.0)
		anim_layer.draw_line(pos - dir * 4.0, pos + dir * 4.0, Color(0.23, 0.16, 0.13, 1.0), 3.0)
		anim_layer.draw_line(pos - dir * 3.0, pos + dir * 3.0, body_col, 2.0)
		if night_w > 0.05:
			anim_layer.draw_circle(pos, 5.5, Color(glow_col.r, glow_col.g, glow_col.b, 0.24 * night_w))
			anim_layer.draw_line(pos - dir * 2.0, pos + dir * 2.0, glow_col, 1.5)

	if not _tram_track.is_empty():
		var t_raw := fposmod(clock_s * float(_tram_track.get("speedPxPerSec", 16.0)) * 0.0025, 2.0)
		var ping_pong := t_raw if t_raw <= 1.0 else (2.0 - t_raw)
		var t_sample := _sample_polyline(_tram_track, ping_pong)
		var tpos: Vector2 = t_sample["pos"]
		var tdir: Vector2 = t_sample["dir"]
		var car_col := Color.from_string(String(_tram_track.get("carColor", "#4CA3B0")), Color.TEAL)
		var tglow := Color.from_string(String(_tram_track.get("glowColor", "#FFF2B2")), Color.LIGHT_YELLOW)
		anim_layer.draw_line(tpos - tdir * 4.0, tpos + tdir * 4.0, Color(0.23, 0.16, 0.13, 1.0), 3.0)
		anim_layer.draw_line(tpos - tdir * 3.0, tpos + tdir * 3.0, car_col, 2.0)
		if night_w > 0.05:
			anim_layer.draw_circle(tpos, 4.0, Color(tglow.r, tglow.g, tglow.b, 0.30 * night_w))


func set_lighting(index: int) -> void:
	light_mode = posmod(index, 3)
	var dusk := 1.0 if light_mode == 1 else 0.0
	var night := 1.0 if light_mode == 2 else 0.0
	var sun: Vector3 = [
		Vector3(-0.60, 0.72, 0.35),
		Vector3(-0.78, 0.48, 0.40),
		Vector3(0.42, 0.72, 0.55),
	][light_mode]

	var lamps := base_lights.duplicate()
	for i in range(lamps.size()):
		lamps[i].w *= (0.48 * dusk + 1.0 * night)

	for m in all_materials:
		m.set_shader_parameter("dusk_amount", dusk)
		m.set_shader_parameter("night_amount", night)
		m.set_shader_parameter("sun_dir", sun.normalized())
		m.set_shader_parameter("point_lights", lamps)
		m.set_shader_parameter("point_light_count", lamps.size())

	if shadow_drop_outer != null and shadow_drop_inner != null:
		if light_mode == 2:
			shadow_drop_outer.modulate = Color(0.04, 0.06, 0.13, 0.22)
			shadow_drop_inner.modulate = Color(0.03, 0.05, 0.11, 0.30)
		else:
			shadow_drop_outer.modulate = Color(0.28, 0.21, 0.14, 0.075)
			shadow_drop_inner.modulate = Color(0.26, 0.19, 0.13, 0.125)

	for part in casters:
		var foot: Vector2 = part["foot"]
		var sweep := Vector2(0.76, 0.36).lerp(Vector2(1.06, 0.42), dusk)
		if night > 0.5 and lamps.size() > 0:
			var best := INF
			for lamp in lamps:
				var delta := foot - Vector2(lamp.x, lamp.y)
				if delta.length_squared() < best:
					best = delta.length_squared()
					if best > 1.0:
						sweep = delta.normalized() * Vector2(0.55, 0.30)
		var base := foot + Vector2(0.0, -4.0)
		part["node"].transform = Transform2D(Vector2.RIGHT, -sweep, base)

	carto_layer.queue_redraw()
	refresh_offscreen()


func refresh_offscreen() -> void:
	if shadow_vp != null:
		shadow_vp.render_target_update_mode = SubViewport.UPDATE_ONCE
	if mirror_vp != null:
		mirror_vp.render_target_update_mode = SubViewport.UPDATE_ONCE


func pick_landmark(world_pos: Vector2) -> Dictionary:
	var best: Dictionary = {}
	var best_z := -999999
	for rec in landmark_records:
		var r: Rect2 = rec["bounds"]
		if r.has_point(world_pos) and int(rec["z"]) >= best_z:
			best_z = int(rec["z"])
			best = rec["data"]
	return best


func get_presets() -> Array:
	return district_data.get("cameraPresets", [])


func _process(delta: float) -> void:
	if paper_mat != null:
		paper_mat.set_shader_parameter("viewport_size", get_viewport_rect().size)
	if frozen:
		return
	clock_s += delta
	for m in timed_materials:
		m.set_shader_parameter("time_sec", clock_s)
	anim_layer.queue_redraw()
