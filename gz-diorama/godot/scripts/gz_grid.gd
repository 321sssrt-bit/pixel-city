class_name GzGrid
extends RefCounted
## Exact 2:1 isometric projection for Guangzhou New Central Axis (48x50, Orientation A).
## Matches gz-diorama/data/districts/central_axis.json and gz_lib.lua 1:1.

const GRID_W: int = 48
const GRID_H: int = 50
const TILE_W: float = 32.0
const TILE_H: float = 16.0
const HALF_W: float = 16.0
const HALF_H: float = 8.0
const CENTER := Vector2(23.5, 24.5)
const CANVAS_SIZE := Vector2i(1152, 768)
const CANVAS_ORIGIN := Vector2(-608.0, -368.0)


static func grid_to_world(cell: Vector2) -> Vector2:
	var dx: float = cell.x - CENTER.x
	var dy: float = cell.y - CENTER.y
	return Vector2((dx - dy) * HALF_W, (dx + dy) * HALF_H)


static func world_to_grid(world_pos: Vector2) -> Vector2:
	var u: float = world_pos.x / HALF_W
	var v: float = world_pos.y / HALF_H
	return Vector2(0.5 * (v + u) + CENTER.x, 0.5 * (v - u) + CENTER.y)


static func sort_y(cell: Vector2, bias: int = 0) -> int:
	return roundi((cell.x + cell.y) * 8.0) + bias


static func footprint_bottom_world(center_grid: Vector2, footprint: Vector2) -> Vector2:
	# Anchor landmark on the South (front-most) vertex of its footprint around center_grid.
	var half_fp := (footprint - Vector2.ONE) * 0.5
	var south := center_grid + half_fp
	return grid_to_world(south) + Vector2(0.0, HALF_H)
