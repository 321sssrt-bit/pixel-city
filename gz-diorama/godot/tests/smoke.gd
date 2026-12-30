extends SceneTree
## Headless smoke check for Guangzhou New Central Axis native Godot 4 project (OSM v2).
## Run: godot --headless --path gz-diorama/godot --script res://tests/smoke.gd

func _initialize() -> void:
	call_deferred("_run")


func _run() -> void:
	var checks := 0
	var scene: PackedScene = load("res://scenes/main.tscn")
	assert(scene != null, "Failed to load main.tscn")
	checks += 1

	var root_node := scene.instantiate()
	root.add_child(root_node)
	checks += 1

	var view = root_node.view
	assert(view != null, "Renderer missing")
	assert(view.world_data.has("districts"), "world.json failed to load")
	assert(view.district_data.get("id", "") == "central_axis", "central_axis.json failed to load")
	assert(view.canvas_size == Vector2i(1792, 1152), "Expected 1792x1152 canvas, got %s" % str(view.canvas_size))
	assert(view.landmark_records.size() == 44, "Expected 44 landmarks, got %d" % view.landmark_records.size())
	assert(view.shadow_vp != null and view.mirror_vp != null, "SubViewports missing")
	checks += 6

	for sname in ["paper_backdrop", "diorama_grade", "water_reflection", "shadow_composite", "atmosphere_overlay"]:
		var sh: Shader = load("res://shaders/iso/iso_" + sname + ".gdshader")
		assert(sh != null, "Shader failed to load: " + sname)
		checks += 1

	assert(not view.world_data.get("title", {}).has("sealZh"), "world.json should not contain sealZh")
	checks += 1

	var expected_clocks := ["12:30", "17:50", "21:12", "12:30"]
	var mode_seq := [0, 1, 2, 0]
	for idx in range(mode_seq.size()):
		var mode: int = mode_seq[idx]
		view.set_lighting(mode)
		root_node.hud.sync_light(mode)
		assert(root_node.hud.get_clock_text() == expected_clocks[idx], "Expected HUD clock %s, got %s" % [expected_clocks[idx], root_node.hud.get_clock_text()])
		checks += 1

	for i in range(view.get_presets().size()):
		root_node.jump_to_preset(i)
		checks += 1

	# Exercise landmark picking at Canton Tower real OSM coordinates (-378, 120)
	var picked: Dictionary = view.pick_landmark(Vector2(-378.0, 120.0))
	assert(not picked.is_empty(), "Expected landmark hit near Canton Tower")
	checks += 1

	var real_pngs := 0
	for k in view.textures.keys():
		if String(k).begins_with("res://"):
			real_pngs += 1

	print("PASS  Godot headless smoke check (%d checks, %d landmarks, %d fabric bands / %d context bldgs, %d materials, %d PNG textures)" % [
		checks, view.landmark_records.size(), view.fabric_band_count, view.fabric_building_count, view.all_materials.size(), real_pngs
	])
	quit(0)
