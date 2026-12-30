#!/usr/bin/env python3
"""build_osm_terrain.py — Real OSM Guangzhou New Central Axis Terrain Plates (1792x1152).

Reads `gz-diorama/data/osm_projected.json` and `gz-diorama/aseprite/palettes/gz_paper.gpl`,
and generates the 5 registered paper-diorama plates + layered Aseprite master:
  * assets/iso/tiles/diorama_ground_day.png    (daylight albedo, 112-color gz_paper.gpl)
  * assets/iso/tiles/diorama_ground_n.png      (tangent-space normal map, 1:1 alpha parity)
  * assets/iso/tiles/diorama_river_bed.png     (Pearl River & Huangpu Yong jade-teal bathymetry)
  * assets/iso/tiles/diorama_river_mask.png    (binary open-water mask for WebGL2/Godot ripples)
  * assets/iso/tiles/diorama_island_clip.png   (binary organic top-surface silhouette mask)
  * aseprite/iso/diorama_canvas.aseprite       (5-layer Aseprite master)
  * assets/iso/tiles/diorama_canvas.meta.json  (plate metadata for build_all.py)

Strict Afterbloom rules:
  * 100% locked to gz_paper.gpl (0 off-palette pixels, 0 #000000, 0 #FFFFFF in albedo/bed).
  * 100% binary alpha (0 or 255) on all 5 plates.
  * 1:1 alpha parity between diorama_ground_day.png and diorama_ground_n.png.
  * Sculptural 26px organic paper-diorama cutaway plinth + translucent water cross-sections.
"""
from __future__ import annotations

import json
import math
import re
import time
from pathlib import Path
from struct import pack
from zlib import compress

from PIL import Image, ImageChops, ImageDraw, ImageFilter

ROOT = Path(__file__).resolve().parents[1]
OSM_PATH = ROOT / "data" / "osm_projected.json"
GPL_PATH = ROOT / "aseprite" / "palettes" / "gz_paper.gpl"
TILES_DIR = ROOT / "assets" / "iso" / "tiles"
ASE_PATH = ROOT / "aseprite" / "iso" / "diorama_canvas.aseprite"

# Canonical 112 palette keys matching gz_lib.lua & aseprite/palettes/gz_paper.gpl
PALETTE_KEYS = [
    "ink_deep", "ink", "ink_sepia", "paper_edge", "paper_cream", "paper_ivory",
    "grass_ao", "grass_shade", "grass_mid", "grass_sun", "grass_tip", "crop_deep", "crop_bright",
    "soil_deep", "soil_dark", "soil_mid", "soil_warm", "soil_hi",
    "stone_mortar", "stone_shade", "stone_mid", "stone_light", "stone_sun", "stone_crown",
    "water_deep", "water_mid", "water_sun", "water_bright", "water_foam", "koi_coral", "koi_peach",
    "timber_dark", "timber_mid", "timber_warm", "ochre_mid", "ochre_light",
    "plaster_shade", "plaster_mid", "plaster_sun",
    "terra_deep", "terra_shade", "terra_mid", "terra_sun", "awning_red", "brick_warm",
    "slate_dark", "slate_mid", "slate_light",
    "pine_deep", "pine_shade", "pine_mid", "pine_sun",
    "sakura_deep", "sakura_mid", "sakura_light", "sakura_hi",
    "window_glass",
    "skin_warm", "skin_shade", "tunic_cobalt", "tunic_navy", "mayor_crimson",
    "amber", "emit_orange", "emit_gold", "emit_core", "night_indigo", "night_deep",
    "jungle_deep", "jungle_shade", "jungle_mid", "jungle_sun", "jungle_hi",
    "jungle_moss", "jungle_blossom",
    "canyon_deep", "canyon_shade", "canyon_mid", "canyon_sun", "canyon_hi", "canyon_dust",
    "coal_deep", "coal_mid", "copper_patina", "copper_mid", "copper_hi",
    "crystal_deep", "crystal_mid", "crystal_hi",
    "delta_sand", "delta_shade", "steel_dark", "steel_mid", "steel_light",
    "glass_tint", "wifi_violet",
    "citic_teal_dark", "citic_teal_mid", "citic_teal_hi",
    "pearl_jade_deep", "pearl_jade_mid",
    "lacquer_deep", "lacquer_red", "lacquer_trim",
    "opera_charcoal", "opera_silver",
    "neon_magenta", "neon_cyan", "neon_violet",
    "festive_crimson", "festive_gold", "kapok_red",
]


def load_palette(gpl_path: Path) -> tuple[dict[str, tuple[int, int, int, int]], set[tuple[int, int, int]]]:
    colors: dict[str, tuple[int, int, int, int]] = {}
    rgb_set: set[tuple[int, int, int]] = set()
    idx = 0
    for raw in gpl_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith(("GIMP", "Name:", "Columns:")):
            continue
        m = re.match(r"^(\d+)\s+(\d+)\s+(\d+)", line)
        if m:
            r, g, b = int(m.group(1)), int(m.group(2)), int(m.group(3))
            key = PALETTE_KEYS[idx]
            colors[key] = (r, g, b, 255)
            rgb_set.add((r, g, b))
            idx += 1
    if idx != len(PALETTE_KEYS):
        raise ValueError(f"Palette count mismatch: got {idx}, expected {len(PALETTE_KEYS)}")
    return colors, rgb_set


def pack_normal(nx: float, ny: float, nz: float) -> tuple[int, int, int, int]:
    if nz < 0.05:
        nz = 0.05
    inv = 1.0 / max(1e-6, math.sqrt(nx * nx + ny * ny + nz * nz))
    nx *= inv
    ny *= inv
    nz *= inv
    r = max(0, min(255, int(round((nx * 0.5 + 0.5) * 255.0))))
    g = max(0, min(255, int(round((ny * 0.5 + 0.5) * 255.0))))
    b = max(128, min(255, int(round((nz * 0.5 + 0.5) * 255.0))))
    return (r, g, b, 255)


NORM_TOP = pack_normal(0.0, 0.78, 0.62)
NORM_WALL_SW = pack_normal(-0.66, 0.05, 0.75)
NORM_WALL_SE = pack_normal(0.66, 0.05, 0.75)
NORM_OUTLINE_FALLBACK = (128, 140, 245, 255)


def hash2d(x: int, y: int, seed: int = 17) -> int:
    n = (x * 374761393 + y * 668265263 + seed * 1442695041) & 0x7FFFFFFF
    n = ((n * 1103515245) + 12345) & 0x7FFFFFFF
    return n % 10000


def make_smooth_noise_tile(size: int, period: int, seed: int) -> list[float]:
    """Generate a fast, tileable smooth value-noise grid of size x size in [0, 1]."""
    grid = [
        [(hash2d(gx % period, gy % period, seed) % 1000) * 0.001 for gx in range(period)]
        for gy in range(period)
    ]
    out = [0.0] * (size * size)
    inv_step = period / float(size)
    for y in range(size):
        fy = y * inv_step
        y0 = int(fy) % period
        y1 = (y0 + 1) % period
        ty = fy - int(fy)
        sy = ty * ty * (3.0 - 2.0 * ty)
        row0 = grid[y0]
        row1 = grid[y1]
        base = y * size
        for x in range(size):
            fx = x * inv_step
            x0 = int(fx) % period
            x1 = (x0 + 1) % period
            tx = fx - int(fx)
            sx = tx * tx * (3.0 - 2.0 * tx)
            v0 = row0[x0] + (row0[x1] - row0[x0]) * sx
            v1 = row1[x0] + (row1[x1] - row1[x0]) * sx
            out[base + x] = v0 + (v1 - v0) * sy
    return out


def make_fbm_tile(size: int, seed: int) -> list[float]:
    n1 = make_smooth_noise_tile(size, 4, seed)
    n2 = make_smooth_noise_tile(size, 8, seed + 101)
    n3 = make_smooth_noise_tile(size, 16, seed + 211)
    return [n1[i] * 0.56 + n2[i] * 0.30 + n3[i] * 0.14 for i in range(size * size)]


def write_aseprite(out_path: Path, w: int, h: int, layers_spec: list[tuple[str, bool, Image.Image]]) -> None:
    """Write a native single-frame multi-layer .aseprite matching build_all.py format."""
    def chunk(code: int, data: bytes) -> bytes:
        return pack("<IH", 6 + len(data), code) + data

    layers_chunks, cel_chunks = [], []
    for idx, (name, visible, img) in enumerate(layers_spec):
        name_b = name.encode("utf-8")
        raw = img.convert("RGBA").tobytes()
        layers_chunks.append(
            chunk(
                0x2004,
                pack("<6HB3xH", (1 if visible else 0) | 2, 0, 0, 0, 0, 0, 255, len(name_b)) + name_b,
            )
        )
        cel_chunks.append(
            chunk(
                0x2005,
                pack("<HhhBHh5xHH", idx, 0, 0, 255, 2, 0, w, h) + compress(raw),
            )
        )
    count = len(layers_spec)
    body = b"".join(layers_chunks + cel_chunks)
    frame = pack("<IHHH2xI", 16 + len(body), 0xF1FA, 2 * count, 100, 2 * count) + body
    header = pack("<I5HIH12xHBB", 128 + len(frame), 0xA5E0, 1, w, h, 32, 1, 100, 256, 1, 1)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_bytes(header.ljust(128, b"\0") + frame)


def draw_dashed_polyline(
    draw: ImageDraw.ImageDraw,
    pts: list[tuple[float, float]],
    dash_len: float = 4.0,
    gap_len: float = 5.0,
    fill: int = 255,
) -> None:
    """Draw clean crisp dashed road centerlines along a polyline."""
    if len(pts) < 2:
        return
    period = dash_len + gap_len
    acc = 0.0
    for i in range(len(pts) - 1):
        x0, y0 = pts[i]
        x1, y1 = pts[i + 1]
        dx, dy = x1 - x0, y1 - y0
        seg_len = math.hypot(dx, dy)
        if seg_len < 1.5:
            continue
        ux, uy = dx / seg_len, dy / seg_len
        pos = 0.0
        while pos < seg_len:
            phase = (acc + pos) % period
            if phase < dash_len:
                step = min(dash_len - phase, seg_len - pos)
                if step >= 1.2:
                    sx = x0 + ux * pos
                    sy = y0 + uy * pos
                    ex = x0 + ux * (pos + step)
                    ey = y0 + uy * (pos + step)
                    draw.line([(sx, sy), (ex, ey)], fill=fill, width=1)
                pos += max(step, 0.5)
            else:
                pos += max(period - phase, 0.5)
        acc += seg_len


def build_terrain() -> None:
    t0 = time.monotonic()
    C, palette_rgb = load_palette(GPL_PATH)
    data = json.loads(OSM_PATH.read_text(encoding="utf-8"))

    canvas_meta = data["meta"]["canvas"]
    W = int(canvas_meta["width"])       # 1792
    H = int(canvas_meta["height"])      # 1152
    OX, OY = canvas_meta["origin"]      # [-896, -544]
    AX, AY = canvas_meta["anchor"]      # [896, 544]
    CLIFF_H = int(canvas_meta["cliffHeight"])  # 26
    RIVER_DROP = int(canvas_meta["riverDrop"])  # 5

    def to_c(pts: list[list[float]]) -> list[tuple[float, float]]:
        return [(p[0] - OX, p[1] - OY) for p in pts]

    # Pre-pack RGBAs as 4-byte strings for ultra-fast bytearray assembly
    PB = {k: bytes(v) for k, v in C.items()}
    TRANSP_B = b"\x00\x00\x00\x00"
    MASK_W_B = b"\xff\xff\xff\xff"
    NORM_TOP_B = bytes(NORM_TOP)

    # Precompute tileable procedural noise grids (256x256, masked with & 255!)
    NT = 256
    N_MACRO = make_fbm_tile(NT, 311)
    N_MID = make_smooth_noise_tile(NT, 16, 419)
    N_BED = make_fbm_tile(NT, 607)
    N_FINE = make_smooth_noise_tile(NT, 32, 619)

    # =========================================================================
    # STEP 1: Rasterize Real OSM Organic Silhouette, River, Islands & Banks
    # =========================================================================
    island_poly = to_c(data["islandPolygon"])
    island_img = Image.new("L", (W, H), 0)
    ImageDraw.Draw(island_img).polygon(island_poly, fill=255)

    # Pearl River + main Huangpu Yong river polygons minus Ersha & Haixinsha islands.
    # Tiny narrow inland canal (osm_way_1565582360, ~3px wide in Haizhu park) is painted
    # as a serene flush turquoise park stream rather than a 5px recessed chasm.
    river_raw_img = Image.new("L", (W, H), 0)
    rd = ImageDraw.Draw(river_raw_img)
    flush_canals = []
    for wp in data["waterPolygons"]:
        if len(wp["points"]) >= 3:
            if wp.get("id") == "osm_way_1565582360":
                flush_canals.append(wp["points"])
            else:
                rd.polygon(to_c(wp["points"]), fill=255)

    ersha_img = Image.new("L", (W, H), 0)
    haixinsha_img = Image.new("L", (W, H), 0)
    for ip in data["islandPolygons"]:
        cpts = to_c(ip["points"])
        if len(cpts) >= 3:
            rd.polygon(cpts, fill=0)
            if ip["id"] == "ersha_island":
                ImageDraw.Draw(ersha_img).polygon(cpts, fill=255)
            elif ip["id"] == "haixinsha_island":
                ImageDraw.Draw(haixinsha_img).polygon(cpts, fill=255)

    river_raw_img = ImageChops.darker(river_raw_img, island_img)
    ersha_img = ImageChops.darker(ersha_img, island_img)
    haixinsha_img = ImageChops.darker(haixinsha_img, island_img)

    # Solid land = island minus river_raw
    solid_land_img = ImageChops.subtract(island_img, river_raw_img)

    # Recessed water level (RIVER_DROP=5):
    #   open_water = river_raw[y] & (river_raw[y - RIVER_DROP] | ~island[y - RIVER_DROP])
    #   back_bank  = river_raw[y] & ~open_water  (reveals crisp 5px Pearl River granite seawalls!)
    shifted_river = ImageChops.offset(river_raw_img, 0, RIVER_DROP)
    shifted_river.paste(0, (0, 0, W, RIVER_DROP))
    shifted_island = ImageChops.offset(island_img, 0, RIVER_DROP)
    shifted_island.paste(0, (0, 0, W, RIVER_DROP))
    outside_shifted_island = ImageChops.invert(shifted_island)
    open_water_cond = ImageChops.lighter(shifted_river, outside_shifted_island)
    open_water_img = ImageChops.darker(river_raw_img, open_water_cond)
    back_bank_img = ImageChops.subtract(river_raw_img, open_water_img)

    # Bathymetry distance-from-shore map (0..26 via fast C MinFilter passes!)
    depth_acc = [0] * (W * H)
    cur = river_raw_img
    max_steps = 26
    for _step in range(max_steps):
        cur = cur.filter(ImageFilter.MinFilter(3))
        cb = cur.tobytes()
        # Only accumulate inside bounding box of river for speed
        rb = cur.getbbox()
        if not rb:
            break
        rx0, ry0, rx1, ry1 = rb
        for y in range(ry0, ry1):
            base = y * W
            for x in range(rx0, rx1):
                if cb[base + x]:
                    depth_acc[base + x] += 1

    # Generous +5px under-bank bleed for diorama_river_bed.png (zero WebGL2 ripple seam gaps!)
    river_bleed_img = river_raw_img.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.MaxFilter(5))
    island_dil = island_img.filter(ImageFilter.MaxFilter(5))
    river_bleed_img = ImageChops.darker(river_bleed_img, island_dil)

    # =========================================================================
    # STEP 2: Real OSM Parks, Plazas, Promenades, Roads, Tramway & Lakes
    # =========================================================================
    # Surface class IDs on solid_land:
    #   0 = urban block paving (base)
    #   1 = lush park / meadow grass
    #   2 = bright manicured pitch / sunken garden lawn
    #   3 = pale granite civic plaza (Flower City Square walk, Sports concourse, Canton Tower plaza)
    #   4 = riverfront granite promenade (hugging Pearl River embankments)
    #   5 = Haixinsha sculpted concrete ship deck
    #   6 = Party Pier warm timber & red-brick waterfront terrace
    #   7 = pale granite road sidewalk
    #   8 = asphalt roadway (expressway / avenue / street)
    #   9 = road centerline dash (warm stone_crown)
    #  10 = Haizhu Tramway emerald grass bed
    #  11 = Haizhu Tramway twin silver rails
    #  12 = lake / reflecting pool stone coping rim
    #  13 = lake / reflecting pool shallow turquoise water

    zone_img = Image.new("L", (W, H), 0)
    zd = ImageDraw.Draw(zone_img)

    # Track Flower City Square spine polygon so we preserve its continuous pedestrian green carpet!
    spine_mask = Image.new("L", (W, H), 0)
    park_raw_mask = Image.new("L", (W, H), 0)
    prd = ImageDraw.Draw(park_raw_mask)

    # 2a. Paint all real OSM parks & green spaces (ordered largest/broadest first)
    def park_priority(pk: dict) -> int:
        k = pk.get("kind", "")
        if k in ("sports_park", "park", "forest", "recreation_ground", "village_green"):
            return 0
        if k in ("grass", "garden"):
            return 1
        if k in ("civic_spine",):
            return 2
        if k in ("stadium", "sports_centre", "civic_plaza", "retail"):
            return 3
        return 4  # pitch

    for pk in sorted(data["parkPolygons"], key=park_priority):
        cpts = to_c(pk["points"])
        if len(cpts) < 3:
            continue
        kind = pk.get("kind", "park")
        pid = pk.get("id", "")
        if pid == "flower_city_square_spine":
            ImageDraw.Draw(spine_mask).polygon(cpts, fill=255)
            zd.polygon(cpts, fill=1)
            prd.polygon(cpts, fill=255)
        elif kind in ("civic_plaza", "retail"):
            zd.polygon(cpts, fill=3)
        elif kind in ("stadium",):
            # Pale granite concourse ring framing stadium bowls
            zd.polygon(cpts, fill=3)
        elif kind == "pitch":
            zd.polygon(cpts, fill=2)
            prd.polygon(cpts, fill=255)
        else:
            zd.polygon(cpts, fill=1)
            prd.polygon(cpts, fill=255)

    # Ersha Island: lush green art park base across the island
    zone_img.paste(1, (0, 0), ersha_img)
    park_raw_mask.paste(255, (0, 0), ersha_img)

    # Haixinsha Island: sculpted concrete ship deck + verdant eastern bow tip
    zone_img.paste(5, (0, 0), haixinsha_img)
    hxs_bow_pts = to_c([[-175.0, 152.0], [-115.0, 188.0], [-152.0, 194.0], [-185.0, 174.0]])
    hxs_bow_mask = Image.new("L", (W, H), 0)
    ImageDraw.Draw(hxs_bow_mask).polygon(hxs_bow_pts, fill=255)
    hxs_bow_mask = ImageChops.darker(hxs_bow_mask, haixinsha_img)
    zone_img.paste(1, (0, 0), hxs_bow_mask)
    park_raw_mask.paste(255, (0, 0), hxs_bow_mask)

    # Subtle granite pedestrian plazas beneath key civic heroes (Canton Tower, Opera/Museum, Parc Central)
    hero_by_id = {h["id"]: h for h in data["heroLandmarks"]}
    ct_cx, ct_cy = hero_by_id["canton_tower"]["canvas"]
    zd.ellipse((ct_cx - 42, ct_cy - 22, ct_cx + 42, ct_cy + 22), fill=3)
    for civic_id, rx, ry in (
        ("gz_opera_house", 34, 18),
        ("gd_museum", 34, 18),
        ("childrens_palace", 26, 14),
        ("gz_library", 28, 15),
        ("parc_central", 38, 20),
    ):
        hx, hy = hero_by_id[civic_id]["canvas"]
        zd.ellipse((hx - rx, hy - ry, hx + rx, hy + ry), fill=3)

    # Party Pier warm timber & red-brick riverside loft deck
    pp_cx, pp_cy = hero_by_id["party_pier"]["canvas"]
    pier_pts = [
        (pp_cx - 56, pp_cy - 22),
        (pp_cx + 62, pp_cy + 36),
        (pp_cx + 42, pp_cy + 48),
        (pp_cx - 72, pp_cy - 10),
    ]
    zd.polygon(pier_pts, fill=6)

    # Flower City Square & Tianhe South unbroken central-axis pedestrian promenade + Teemall/Parc/Grandview trio plazas!
    promenade_paving_img = Image.new("L", (W, H), 0)
    ppd = ImageDraw.Draw(promenade_paving_img)
    promenade_tree_strips = []
    prom_data = data.get("centralAxisPromenade") or {}
    for seg in prom_data.get("segments", []):
        sid = seg.get("id", "")
        skind = seg.get("kind", "")
        cpts = to_c(seg.get("points", []))
        if len(cpts) < 3:
            continue
        if skind in ("pedestrian_promenade", "flower_city_spine"):
            # Lush emerald planting corridor + block any N-S car road cuts through the pedestrian spine
            ImageDraw.Draw(spine_mask).polygon(cpts, fill=255)
            zd.polygon(cpts, fill=1)
            prd.polygon(cpts, fill=255)
            pave = to_c(seg.get("pavingPoints", []))
            if len(pave) >= 3:
                zd.polygon(pave, fill=3)
                ppd.polygon(pave, fill=255)
            if sid == "tianhe_south_promenade":
                promenade_tree_strips.append((cpts, pave))
        elif skind in ("trio_breathing_plaza", "trio_separator"):
            # Crisp pale-granite pedestrian plazas separating & framing Teemall - Parc Central - Grandview Mall
            zd.polygon(cpts, fill=3)
            ppd.polygon(cpts, fill=255)

    # Restore Parc Central sunken emerald garden cushion inside the trio so it reads as a green jewel between the malls
    pc_cx, pc_cy = hero_by_id["parc_central"]["canvas"]
    zd.ellipse((pc_cx - 34, pc_cy - 18, pc_cx + 34, pc_cy + 18), fill=2)
    prd.ellipse((pc_cx - 34, pc_cy - 18, pc_cx + 34, pc_cy + 18), fill=255)

    # 2b. Real OSM Road Network (painted strictly on solid_land, NEVER over open water!)
    # Sidewalks first, then asphalt, then crisp dashed centerlines on major avenues.
    road_walk_img = Image.new("L", (W, H), 0)
    road_asph_img = Image.new("L", (W, H), 0)
    road_dash_img = Image.new("L", (W, H), 0)
    rwd = ImageDraw.Draw(road_walk_img)
    rad = ImageDraw.Draw(road_asph_img)
    rdd = ImageDraw.Draw(road_dash_img)

    spine_px = spine_mask.load()
    cat_order = {"street": 0, "bridge": 1, "avenue": 2, "expressway": 3}
    roads_sorted = sorted(data["roads"], key=lambda r: cat_order.get(r.get("category", "street"), 0))

    for road in roads_sorted:
        cat = road.get("category", "street")
        name = road.get("name", "") or ""
        cpts = to_c(road["points"])
        if len(cpts) < 2:
            continue
        # Skip Haixin Bridge footbridge lines completely so our hero curved arch sprite owns it cleanly!
        if "海心桥" in name or "海心" in name:
            continue

        # Widths calibrated for 1792x1152 miniature diorama readability
        if cat == "expressway":
            w_walk, w_asph, do_dash = 11, 7, True
        elif cat == "avenue":
            w_walk, w_asph, do_dash = 8, 5, True
        elif cat == "bridge":
            # Only land approaches (water pixels are masked out cleanly below!)
            w_walk, w_asph, do_dash = 7, 5, False
        else:
            w_walk, w_asph, do_dash = 5, 3, False

        # Filter out N-S road segments inside Flower City Square pedestrian spine (ZERO N-S car cut!)
        clean_segs: list[list[tuple[float, float]]] = []
        cur_seg: list[tuple[float, float]] = []
        for i in range(len(cpts) - 1):
            x0, y0 = cpts[i]
            x1, y1 = cpts[i + 1]
            mx, my = int(0.5 * (x0 + x1)), int(0.5 * (y0 + y1))
            in_spine = (0 <= mx < W and 0 <= my < H and spine_px[mx, my] > 0)
            # In Orientation A: E-W has dx*dy > 0, N-S has dx*dy < 0
            is_ns = (x1 - x0) * (y1 - y0) < -0.5
            if in_spine and is_ns:
                if len(cur_seg) >= 2:
                    clean_segs.append(cur_seg)
                cur_seg = []
                continue
            if not cur_seg:
                cur_seg = [(x0, y0), (x1, y1)]
            else:
                cur_seg.append((x1, y1))
        if len(cur_seg) >= 2:
            clean_segs.append(cur_seg)

        for seg in clean_segs:
            rwd.line(seg, fill=255, width=w_walk, joint="curve")
            rad.line(seg, fill=255, width=w_asph, joint="curve")
            if do_dash:
                draw_dashed_polyline(rdd, seg, dash_len=4.0, gap_len=5.0, fill=255)

    # Clip ALL road layers strictly to solid_land (and keep Haixinsha clean of bridge artifacts!)
    land_no_hxs = ImageChops.subtract(solid_land_img, haixinsha_img)
    road_walk_img = ImageChops.darker(road_walk_img, land_no_hxs)
    road_asph_img = ImageChops.darker(road_asph_img, land_no_hxs)
    road_dash_img = ImageChops.darker(road_dash_img, road_asph_img)

    # Composite roads onto zone_img
    zone_img.paste(7, (0, 0), road_walk_img)
    zone_img.paste(8, (0, 0), road_asph_img)
    zone_img.paste(9, (0, 0), road_dash_img)

    # 2c. Riverfront Granite Promenades hugging Pearl River & Huangpu Yong embankments (on solid_land)
    prom_mask = ImageChops.darker(river_raw_img.filter(ImageFilter.MaxFilter(7)), solid_land_img)
    # Don't overwrite major road asphalt at bridge landings, only non-asphalt shore strips
    prom_clean = ImageChops.subtract(prom_mask, road_asph_img)
    zone_img.paste(4, (0, 0), prom_clean)

    # 2d. Haizhu Tramway (THZ1) emerald grass bed + twin silver rails along Yuejiang Rd south embankment!
    # Hugs the sunny south Pearl River bank from Canton Tower east past Liede Bridge to Party Pier.
    tram_grass_img = Image.new("L", (W, H), 0)
    tram_rail_img = Image.new("L", (W, H), 0)
    tgd = ImageDraw.Draw(tram_grass_img)
    trd = ImageDraw.Draw(tram_rail_img)
    tram_world = [
        [-332.0, 186.0],
        [-296.0, 206.0],
        [-258.0, 229.0],
        [-224.0, 250.0],
        [-186.0, 274.0],
        [-144.0, 286.0],
        [-96.0, 297.0],
        [-50.0, 307.0],
        [-16.0, 324.0],
        [16.0, 350.0],
        [44.0, 375.0],
        [72.0, 397.0],
    ]
    tram_c = to_c(tram_world)
    tgd.line(tram_c, fill=255, width=7, joint="curve")
    tram_r1 = [(x + 1.0, y - 1.4) for x, y in tram_c]
    tram_r2 = [(x - 1.0, y + 1.4) for x, y in tram_c]
    trd.line(tram_r1, fill=255, width=1)
    trd.line(tram_r2, fill=255, width=1)
    tram_grass_img = ImageChops.darker(tram_grass_img, solid_land_img)
    tram_rail_img = ImageChops.darker(tram_rail_img, tram_grass_img)
    zone_img.paste(10, (0, 0), tram_grass_img)
    zone_img.paste(11, (0, 0), tram_rail_img)

    # 2e. Real OSM Lakes, Reflecting Pools & Haizhu Park Canal
    lake_water_img = Image.new("L", (W, H), 0)
    lake_holes_img = Image.new("L", (W, H), 0)
    lwd = ImageDraw.Draw(lake_water_img)
    lhd = ImageDraw.Draw(lake_holes_img)
    for canal_pts in flush_canals:
        lwd.polygon(to_c(canal_pts), fill=255)
    for lk in data["lakePolygons"]:
        cpts = to_c(lk["points"])
        if len(cpts) >= 3:
            lwd.polygon(cpts, fill=255)
            for hole in lk.get("holes", []):
                hpts = to_c(hole)
                if len(hpts) >= 3:
                    lwd.polygon(hpts, fill=0)
                    lhd.polygon(hpts, fill=255)
    lake_water_img = ImageChops.darker(lake_water_img, solid_land_img)
    lake_holes_img = ImageChops.darker(lake_holes_img, solid_land_img)
    lake_rim_img = ImageChops.subtract(
        ImageChops.darker(lake_water_img.filter(ImageFilter.MaxFilter(3)), solid_land_img),
        lake_water_img,
    )
    zone_img.paste(12, (0, 0), lake_rim_img)
    zone_img.paste(13, (0, 0), lake_water_img)
    # Restore lush green park on the 5 Floating Island Lake flower islands & Zhujiang Park Kuailv Lake island!
    zone_img.paste(2, (0, 0), lake_holes_img)
    park_raw_mask.paste(255, (0, 0), lake_holes_img)

    # 2f. Subtle Ground-Contact AO Mask under all 21 Hero Landmarks & 343 Context Buildings
    ao_img = Image.new("L", (W, H), 0)
    aod = ImageDraw.Draw(ao_img)
    # Context building footprints (slight +2, +1 down-right sunlight offset)
    for b in data["contextBuildings"]:
        bx = b["cx"] - OX + 2.0
        by = b["cy"] - OY + 1.0
        du = b["du"] + 1.5
        dv = b["dv"] + 1.5
        # 2:1 isometric diamond footprint
        poly = [
            (bx + (du - dv), by + 0.5 * (du + dv)),
            (bx + (du + dv), by + 0.5 * (du - dv)),
            (bx - (du - dv), by - 0.5 * (du + dv)),
            (bx - (du + dv), by - 0.5 * (du - dv)),
        ]
        aod.polygon(poly, fill=180)
    # Hero landmark soft contact skirts
    hero_ao_radii = {
        "east_station_waterfall": (22, 10),
        "citic_plaza": (32, 18),
        "tianhe_sports_center": (54, 30),
        "parc_central": (32, 18),
        "teemall": (28, 16),
        "grandview_mall": (32, 18),
        "gz_ifc_west": (24, 14),
        "ctf_east_tower": (24, 14),
        "cbd_west_cluster": (30, 18),
        "cbd_east_cluster": (30, 18),
        "childrens_palace": (22, 13),
        "gz_library": (24, 14),
        "gz_opera_house": (28, 16),
        "gd_museum": (28, 16),
        "haixinsha": (52, 20),
        "canton_tower": (22, 13),
        "gz_art_museum": (24, 14),
        "party_pier": (32, 16),
    }
    for hid, (rx, ry) in hero_ao_radii.items():
        if hid in hero_by_id:
            hx, hy = hero_by_id[hid]["canvas"]
            aod.ellipse((hx - rx + 2, hy - ry + 1, hx + rx + 2, hy + ry + 1), fill=200)
    # K3.2 Flank Landmarks (25 named icons) soft ground-contact AO skirts
    for fl in data.get("flankLandmarks", []):
        fx, fy = fl["canvas"]
        r = max(10, int(fl.get("exclRadiusPx", 16) * 0.72))
        aod.ellipse((fx - r + 2, fy - int(r * 0.56) + 1, fx + r + 2, fy + int(r * 0.56) + 1), fill=185)
    ao_img = ImageChops.darker(ao_img, solid_land_img)

    # =========================================================================
    # STEP 3: Pixel Synthesis into Registered Bytearrays (Ground, Norm, Bed, Masks)
    # =========================================================================
    gnd_buf = bytearray(W * H * 4)
    nrm_buf = bytearray(W * H * 4)
    bed_buf = bytearray(W * H * 4)
    rmk_buf = bytearray(W * H * 4)
    icp_buf = bytearray(W * H * 4)

    isl_b = island_img.tobytes()
    ow_b = open_water_img.tobytes()
    bb_b = back_bank_img.tobytes()
    rb_b = river_bleed_img.tobytes()
    z_b = zone_img.tobytes()
    ao_b = ao_img.tobytes()

    # Pre-packed micro-normal palette for fast lookup
    N_GR_A = bytes(pack_normal(-0.08, 0.80, 0.60))
    N_GR_B = bytes(pack_normal(0.08, 0.76, 0.64))
    N_MORTAR = bytes(pack_normal(0.0, 0.68, 0.73))
    N_STONE_HI = bytes(pack_normal(-0.12, 0.82, 0.56))
    N_BANK_TOP = bytes(pack_normal(-0.22, 0.65, 0.73))
    N_BANK_MID = bytes(pack_normal(-0.48, 0.14, 0.86))
    N_BANK_LOW = bytes(pack_normal(-0.48, -0.06, 0.87))
    N_RAIL = bytes(pack_normal(-0.12, 0.84, 0.53))

    # Color byte shortcuts
    c_grass_ao = PB["grass_ao"]
    c_grass_sh = PB["grass_shade"]
    c_grass_md = PB["grass_mid"]
    c_grass_sn = PB["grass_sun"]
    c_grass_tp = PB["grass_tip"]
    c_crop_dp = PB["crop_deep"]
    c_crop_br = PB["crop_bright"]
    c_jungle_sh = PB["jungle_shade"]
    c_st_mor = PB["stone_mortar"]
    c_st_sh = PB["stone_shade"]
    c_st_md = PB["stone_mid"]
    c_st_lt = PB["stone_light"]
    c_st_sn = PB["stone_sun"]
    c_st_cr = PB["stone_crown"]
    c_pl_md = PB["plaster_mid"]
    c_pl_sn = PB["plaster_sun"]
    c_ink_sep = PB["ink_sepia"]
    c_st_dk = PB["steel_dark"]
    c_st_m2 = PB["steel_mid"]
    c_op_ch = PB["opera_charcoal"]
    c_op_sv = PB["opera_silver"]
    c_gl_tn = PB["glass_tint"]
    c_tm_dk = PB["timber_dark"]
    c_tm_md = PB["timber_mid"]
    c_tm_wm = PB["timber_warm"]
    c_oc_md = PB["ochre_mid"]
    c_bk_wm = PB["brick_warm"]
    c_tr_sh = PB["terra_shade"]
    c_cy_md = PB["canyon_mid"]
    c_dl_sn = PB["delta_sand"]
    c_dl_sh = PB["delta_shade"]
    c_wt_fm = PB["water_foam"]
    c_wt_br = PB["water_bright"]
    c_wt_sn = PB["water_sun"]
    c_wt_md = PB["water_mid"]
    c_wt_dp = PB["water_deep"]
    c_pj_md = PB["pearl_jade_mid"]
    c_pj_dp = PB["pearl_jade_deep"]

    # Determine tight scan bounding box around island_dil
    bx0, by0, bx1, by1 = island_dil.getbbox()
    inv_max_depth = 1.0 / float(max_steps)

    # 3a. Paint diorama_river_bed.png across river_bleed
    for y in range(by0, by1):
        base = y * W
        ny = (y & 255) * NT
        for x in range(bx0, bx1):
            idx = base + x
            if rb_b[idx]:
                d_norm = depth_acc[idx] * inv_max_depth
                n_idx = ny + (x & 255)
                bed_n = N_BED[n_idx]
                fine_n = N_FINE[n_idx]
                d_val = d_norm + (bed_n - 0.5) * 0.22 + (fine_n - 0.5) * 0.08
                if d_val < 0.13:
                    col = c_dl_sn if bed_n > 0.52 else c_dl_sh
                elif d_val < 0.26:
                    col = c_wt_br if fine_n > 0.56 else c_pj_md
                elif d_val < 0.50:
                    col = c_wt_sn if bed_n > 0.50 else c_pj_md
                elif d_val < 0.74:
                    col = c_wt_md if fine_n > 0.52 else c_pj_dp
                else:
                    col = c_pj_dp if bed_n > 0.46 else c_wt_dp
                o = idx * 4
                bed_buf[o:o + 4] = col

    # 3b. Paint top surface: island_clip, river_mask, ground_day, ground_n
    for y in range(by0, by1):
        base = y * W
        ny = (y & 255) * NT
        ny2 = ((y * 2) & 255) * NT
        for x in range(bx0, bx1):
            idx = base + x
            if not isl_b[idx]:
                continue
            o = idx * 4
            icp_buf[o:o + 4] = MASK_W_B

            if ow_b[idx]:
                # Open Pearl River / Huangpu Yong water (transparent in ground_day!)
                rmk_buf[o:o + 4] = MASK_W_B
                continue

            if bb_b[idx]:
                # Crisp 5px vertical Pearl River dressed granite seawall!
                bank_dy = 0
                for k in range(1, RIVER_DROP + 1):
                    yk = y - k
                    if yk >= 0 and (ow_b[yk * W + x] or bb_b[yk * W + x]):
                        bank_dy = k
                    else:
                        break
                joint = ((x + bank_dy * 3) % 9 == 0)
                bh = ((x >> 1) * 31 + y * 17) & 63
                if bank_dy == 0:
                    col = c_st_cr if bh < 30 else c_st_sn
                    nc = N_BANK_TOP
                elif bank_dy <= 2:
                    col = c_st_mor if joint else (c_st_lt if bh < 28 else c_st_md)
                    nc = N_BANK_MID
                elif bank_dy == 3:
                    col = c_ink_sep if joint else c_st_sh
                    nc = N_BANK_MID
                else:
                    col = c_jungle_sh if bh < 18 else c_st_mor
                    nc = N_BANK_LOW
                gnd_buf[o:o + 4] = col
                nrm_buf[o:o + 4] = nc
                continue

            # Solid land surface material
            z = z_b[idx]
            ao = ao_b[idx] > 0
            n_idx = ny + (x & 255)
            n_mac = N_MACRO[n_idx]
            n_mid = N_MID[ny2 + ((x * 2) & 255)]
            # Isometric diamond paving coordinates (u = x + 2y, v = 2y - x)
            iso_u = x + (y << 1)
            iso_v = (y << 1) - x

            if z == 1:
                # Calm, lush broad-value subtropical park / meadow grass (zero noisy 1px dither!)
                tone = n_mac * 0.78 + n_mid * 0.22 - (0.24 if ao else 0.0)
                if tone > 0.66:
                    col = c_grass_tp
                elif tone > 0.46:
                    col = c_grass_sn
                elif tone > 0.27:
                    col = c_grass_md
                elif tone > 0.14:
                    col = c_grass_sh
                else:
                    col = c_grass_ao
                nc = NORM_TOP_B

            elif z == 2:
                # Clean manicured sports pitch / flower-island lawn (broad subtle mowed stripes)
                stripe = ((iso_u >> 4) & 1)
                if ao:
                    col = c_grass_sh
                elif stripe:
                    col = c_crop_br if n_mac > 0.36 else c_grass_sn
                else:
                    col = c_grass_md if n_mac > 0.36 else c_crop_dp
                nc = NORM_TOP_B

            elif z == 3 or z == 4:
                # Clean architectural limestone civic plaza (3) or Pearl River promenade (4) — zero moire grid!
                slab_tone = (((iso_u >> 4) + (iso_v >> 4)) & 1)
                if ao:
                    col = c_st_md
                elif z == 4:
                    col = c_st_cr if (n_mac > 0.56 and slab_tone == 0) else c_st_sn
                else:
                    col = c_st_sn if (n_mac > 0.44 or slab_tone == 0) else c_st_lt
                nc = NORM_TOP_B

            elif z == 5:
                # Haixinsha clean sculpted pale-stone ship deck (zero noisy grid!)
                if ao:
                    col = c_st_md
                else:
                    col = c_st_sn if n_mac > 0.48 else c_st_lt
                nc = NORM_TOP_B

            elif z == 6:
                # Party Pier warm timber boardwalk & red-brick loft terrace (clean architectural bands)
                if (iso_u & 31) < 14:
                    col = c_tm_md if ao else (c_oc_md if n_mac > 0.56 else c_tm_wm)
                else:
                    col = c_tr_sh if ao else (c_bk_wm if n_mac > 0.44 else c_cy_md)
                nc = NORM_TOP_B

            elif z == 7:
                # Crisp bright pale-stone boulevard sidewalk (high clarity against slate roads!)
                col = c_st_lt if ao else c_st_sn
                nc = NORM_TOP_B

            elif z == 8:
                # Clean, smooth charcoal-slate asphalt (zero salt-and-pepper grain!)
                col = c_op_ch if ao else c_st_dk
                nc = NORM_TOP_B

            elif z == 9:
                # Crisp warm ivory-stone dashed avenue centerline
                col = c_st_cr
                nc = NORM_TOP_B

            elif z == 10:
                # Haizhu Tramway lush emerald grass bed
                col = c_crop_br if n_mac > 0.52 else c_grass_md
                nc = NORM_TOP_B

            elif z == 11:
                # Haizhu Tramway twin silver steel rails
                col = c_op_sv
                nc = N_RAIL

            elif z == 12:
                # Lake / reflecting pool limestone coping rim
                col = c_st_cr
                nc = N_STONE_HI

            elif z == 13:
                # Serene glassy turquoise lake / reflecting pool water
                v = n_mac * 0.72 + n_mid * 0.28
                if v > 0.76:
                    col = c_wt_fm
                elif v > 0.50:
                    col = c_wt_br
                elif v > 0.28:
                    col = c_wt_sn
                else:
                    col = c_pj_md
                nc = NORM_TOP_B

            else:
                # Calm archival stone/paper urban city-block ground (broad serene paper grain, zero moire speckle!)
                # Lets dense building silhouettes & dark avenues pop cleanly at every zoom level.
                blk = ((iso_u >> 6) * 17 + (iso_v >> 6) * 31) & 15
                if ao:
                    col = c_st_md
                elif blk < 5:
                    col = c_pl_md if n_mac > 0.42 else c_st_lt
                elif blk < 12:
                    col = c_st_lt if n_mac > 0.46 else c_pl_md
                else:
                    col = c_st_sn if n_mac > 0.55 else c_st_lt
                nc = NORM_TOP_B

            gnd_buf[o:o + 4] = col
            nrm_buf[o:o + 4] = nc

    # =========================================================================
    # STEP 4: Sculptural 26px Organic Cutaway Paper-Diorama Plinth + Water Slices
    # =========================================================================
    # Compute smooth outward polygon edge normals along every front-facing rim pixel!
    n_poly = len(island_poly)
    poly_edges = []
    # Check winding orientation via signed area (screen Y down: CW has positive area -> outward normal is (dy, -dx))
    area2 = 0.0
    for i in range(n_poly):
        x0, y0 = island_poly[i]
        x1, y1 = island_poly[(i + 1) % n_poly]
        area2 += (x0 * y1 - x1 * y0)
    sign = 1.0 if area2 > 0.0 else -1.0
    for i in range(n_poly):
        x0, y0 = island_poly[i]
        x1, y1 = island_poly[(i + 1) % n_poly]
        dx, dy = x1 - x0, y1 - y0
        l2 = dx * dx + dy * dy
        if l2 < 1e-4:
            continue
        inv_l = 1.0 / math.sqrt(l2)
        # Outward unit normal in screen coords (Y down: CW edge (dx, dy) has outward normal (dy, -dx))
        onx = sign * (dy) * inv_l
        ony = sign * (-dx) * inv_l
        poly_edges.append((x0, y0, dx, dy, 1.0 / l2, onx, ony))

    def smooth_rim_nx(px: int, py: int) -> float:
        # Inverse-distance weighted blend of nearest polygon edges for buttery smooth corner normals!
        wx_sum = 0.0
        w_sum = 0.0
        for x0, y0, dx, dy, inv_l2, onx, ony in poly_edges:
            t = max(0.0, min(1.0, ((px - x0) * dx + (py - y0) * dy) * inv_l2))
            qx = x0 + dx * t
            qy = y0 + dy * t
            d2 = (px - qx) ** 2 + (py - qy) ** 2
            if d2 < 225.0:  # within 15px radius
                w = 1.0 / (d2 + 16.0)
                wx_sum += onx * w
                w_sum += w
        if w_sum > 0.0:
            return max(-0.68, min(0.68, (wx_sum / w_sum) * 0.72))
        return 0.0

    # Pre-collect all front-facing bottom rim pixels (isl[x, y] == 255 and isl[x, y+1] == 0)
    c_ink = PB["ink"]
    c_pp_cr = PB["paper_cream"]
    c_so_dp = PB["soil_deep"]
    c_so_dk = PB["soil_dark"]
    c_so_md = PB["soil_mid"]
    c_so_wm = PB["soil_warm"]
    c_so_hi = PB["soil_hi"]

    def touches_land_neighbor(px: int, py: int) -> bool:
        for oy in (-1, 0, 1):
            yy = py + oy
            if yy < 0 or yy >= H:
                continue
            row = yy * W
            for ox in (-1, 1):
                xx = px + ox
                if 0 <= xx < W:
                    i = row + xx
                    if isl_b[i] and not ow_b[i]:
                        return True
        return False

    for y in range(by0, min(H - 1, by1)):
        row = y * W
        row_next = (y + 1) * W
        for x in range(bx0, bx1):
            idx = row + x
            if not (isl_b[idx] and not isl_b[row_next + x]):
                continue

            smooth_nx = smooth_rim_nx(x, y)
            sunlit = (smooth_nx <= 0.06)
            nz_base = math.sqrt(max(0.25, 1.0 - smooth_nx * smooth_nx))
            is_water_rim = bool(ow_b[idx])
            is_park_rim = (z_b[idx] in (1, 2, 10))
            is_bank_cheek = is_water_rim and touches_land_neighbor(x, y)
            turf_dip = 2 + (hash2d(x >> 1, 37, 1601) % 3)
            wave = int(math.sin(x * 0.068) * 1.4 + (N_MID[(x * 2) & 255] - 0.5) * 2.2)

            n_wall = bytes(pack_normal(smooth_nx, 0.04, nz_base))
            n_wall_top = bytes(pack_normal(smooth_nx * 0.70, 0.42, nz_base))
            n_wall_bot = bytes(pack_normal(smooth_nx, -0.10, nz_base))
            n_mortar_w = bytes(pack_normal(smooth_nx * 0.85, -0.12, nz_base))
            n_foam_w = bytes(pack_normal(smooth_nx * 0.55, 0.62, nz_base))

            for dy in range(1, CLIFF_H + 1):
                wy = y + dy
                if wy >= H:
                    break
                w_idx = wy * W + x
                # Stop cleanly if a foreground lobe occludes this recessed cutaway wall
                if isl_b[w_idx]:
                    break
                o = w_idx * 4

                if dy == CLIFF_H:
                    gnd_buf[o:o + 4] = c_ink
                    nrm_buf[o:o + 4] = n_wall_bot
                    continue

                if is_bank_cheek:
                    # Crisp granite seawall cross-section strictly at bank-to-water cheeks
                    if dy <= 7:
                        col = c_st_lt if sunlit else c_st_sh
                    elif dy <= 16:
                        col = c_st_md if sunlit else c_st_mor
                    else:
                        col = c_so_dp
                    gnd_buf[o:o + 4] = col
                    nrm_buf[o:o + 4] = n_wall
                    continue

                if is_water_rim:
                    if dy < RIVER_DROP:
                        # Extend recessed open water cleanly to the cutaway meniscus lip!
                        rmk_buf[o:o + 4] = MASK_W_B
                        icp_buf[o:o + 4] = MASK_W_B
                        # Paint matching deep jade riverbed under the extended lip
                        bed_buf[o:o + 4] = c_wt_sn if sunlit else c_pj_md
                        gnd_buf[o:o + 4] = TRANSP_B
                        nrm_buf[o:o + 4] = TRANSP_B
                    else:
                        wdy = dy - RIVER_DROP
                        shimmer = ((x + wdy * 2) % 13 in (2, 3)) or ((x - wdy) % 17 == 5)
                        peb = hash2d(x, wy, 1657) % 100
                        if wdy == 0:
                            col, nc = (c_wt_fm if sunlit else c_wt_br), n_foam_w
                        elif wdy <= 3:
                            if sunlit:
                                col = c_wt_fm if (shimmer and wdy <= 2) else c_wt_br
                            else:
                                col = c_wt_br if (shimmer and wdy <= 2) else c_wt_sn
                            nc = n_wall
                        elif wdy <= 8:
                            col = (c_wt_br if shimmer else c_wt_sn) if sunlit else (c_wt_sn if shimmer else c_pj_md)
                            nc = n_wall
                        elif wdy <= 13:
                            col = (c_pj_md if shimmer else c_wt_md) if sunlit else (c_wt_md if shimmer else c_pj_dp)
                            nc = n_wall
                        elif wdy <= 16:
                            if peb < 14:
                                col = c_st_md if sunlit else c_st_sh
                            else:
                                col = c_pj_dp if sunlit else c_wt_dp
                            nc = n_wall
                        elif wdy <= 18:
                            col, nc = c_so_dk, n_wall
                        else:
                            col, nc = c_so_dp, n_wall
                        gnd_buf[o:o + 4] = col
                        nrm_buf[o:o + 4] = nc
                    continue

                if is_park_rim and dy <= turf_dip + 1:
                    if dy == 1:
                        col = c_grass_sn if sunlit else c_grass_md
                        nc = n_wall_top
                    elif dy <= turf_dip:
                        col = c_grass_ao if (dy == turf_dip) else (c_grass_sh if sunlit else c_grass_ao)
                        nc = n_wall
                    else:
                        col = c_so_dk if sunlit else c_so_dp
                        nc = n_wall
                    gnd_buf[o:o + 4] = col
                    nrm_buf[o:o + 4] = nc
                    continue

                # Urban blocks & promenades get a crisp 9px museum-board / limestone ashlar cap
                if (not is_park_rim) and dy <= 9:
                    h = hash2d(x >> 1, dy, 1433 if sunlit else 1447) % 100
                    if dy == 1:
                        col, nc = (c_pp_cr if sunlit else c_st_lt), n_wall_top
                    elif dy == 5 or dy == 9:
                        col, nc = (c_st_mor if sunlit else c_ink_sep), n_mortar_w
                    else:
                        course = 0 if dy < 5 else 1
                        blk_w = 12 if course == 0 else 10
                        bx = (x + course * 5) % blk_w
                        if bx == 0:
                            col, nc = c_st_mor, n_mortar_w
                        elif sunlit:
                            col = c_st_sn if dy in (2, 6) else (c_st_lt if h < 45 else c_st_md)
                            nc = n_wall
                        else:
                            col = c_st_md if dy in (2, 6) else (c_st_sh if h < 40 else c_st_mor)
                            nc = n_wall
                    gnd_buf[o:o + 4] = col
                    nrm_buf[o:o + 4] = nc
                    continue

                # Layered warm sunlit SW vs cool shaded SE geological soil & sandstone strata
                d = dy + wave
                h = hash2d(x >> 1, dy, 1433 if sunlit else 1447) % 100
                peb = hash2d(x, wy, 1451 if sunlit else 1459) % 100
                if 10 <= dy <= 20 and peb < 3:
                    col = c_st_md if sunlit else c_st_sh
                elif sunlit:
                    if dy <= 5:
                        col = c_so_hi if h < 30 else c_so_wm
                    elif d <= 12:
                        col = c_cy_md if h < 22 else c_so_wm
                    elif d <= 18:
                        col = c_so_wm if h < 24 else c_so_md
                    elif d <= 22:
                        col = c_so_md if h < 18 else c_so_dk
                    else:
                        col = c_so_dp
                else:
                    if dy <= 6:
                        col = c_so_wm if h < 22 else c_so_md
                    elif d <= 13:
                        col = c_so_md if h < 18 else c_so_dk
                    elif d <= 20:
                        col = c_so_dk if h < 22 else c_so_dp
                    else:
                        col = c_so_dp
                gnd_buf[o:o + 4] = col
                nrm_buf[o:o + 4] = n_wall

    # =========================================================================
    # STEP 5: Crisp 1px Warm Espresso Ink Outer Silhouette Outline
    # =========================================================================
    ink_pts = []
    scan_y0 = max(1, by0 - 2)
    scan_y1 = min(H - 1, by1 + CLIFF_H + 2)
    scan_x0 = max(1, bx0 - 2)
    scan_x1 = min(W - 1, bx1 + 2)
    for y in range(scan_y0, scan_y1):
        row = y * W
        for x in range(scan_x0, scan_x1):
            o = (row + x) * 4
            if gnd_buf[o + 3] == 0 and rmk_buf[o + 3] == 0:
                # 4-connected touch with opaque ground_day
                o_l = o - 4
                o_r = o + 4
                o_u = o - W * 4
                o_d = o + W * 4
                adj = None
                if gnd_buf[o_d + 3]:
                    adj = bytes(nrm_buf[o_d:o_d + 4])
                elif gnd_buf[o_u + 3]:
                    adj = bytes(nrm_buf[o_u:o_u + 4])
                elif gnd_buf[o_l + 3]:
                    adj = bytes(nrm_buf[o_l:o_l + 4])
                elif gnd_buf[o_r + 3]:
                    adj = bytes(nrm_buf[o_r:o_r + 4])
                if adj is not None:
                    ink_pts.append((o, adj))
    for o, adj_n in ink_pts:
        gnd_buf[o:o + 4] = c_ink
        nrm_buf[o:o + 4] = adj_n

    # =========================================================================
    # STEP 6: Miniature Subtropical Banyan & Kapok Boulevard Trees
    # =========================================================================
    # Strictly avoid roads, water, lakes, hero landmark footprints, context building footprints, and cliff edges!
    blocked_img = Image.new("L", (W, H), 0)
    bd = ImageDraw.Draw(blocked_img)
    # Rivers, lakes, roads, tramway, and central-axis pedestrian paving kept clear of random trees
    blocked_img = ImageChops.lighter(blocked_img, river_raw_img.filter(ImageFilter.MaxFilter(7)))
    blocked_img = ImageChops.lighter(blocked_img, lake_water_img.filter(ImageFilter.MaxFilter(5)))
    blocked_img = ImageChops.lighter(blocked_img, road_walk_img.filter(ImageFilter.MaxFilter(3)))
    blocked_img = ImageChops.lighter(blocked_img, tram_grass_img.filter(ImageFilter.MaxFilter(3)))
    blocked_img = ImageChops.lighter(blocked_img, promenade_paving_img)
    # Outer rim margin (eroded island)
    safe_inner = island_img.filter(ImageFilter.MinFilter(7))
    blocked_img = ImageChops.lighter(blocked_img, ImageChops.invert(safe_inner))
    bd = ImageDraw.Draw(blocked_img)

    # All 343 context building footprints padded +3px
    for b in data["contextBuildings"]:
        bx = b["cx"] - OX
        by = b["cy"] - OY
        du = b["du"] + 3.0
        dv = b["dv"] + 3.0
        poly = [
            (bx + (du - dv), by + 0.5 * (du + dv)),
            (bx + (du + dv), by + 0.5 * (du - dv)),
            (bx - (du - dv), by - 0.5 * (du + dv)),
            (bx - (du + dv), by - 0.5 * (du - dv)),
        ]
        bd.polygon(poly, fill=255)

    # All 21 hero landmark footprints padded generously so trees never clash with hero sprites
    hero_tree_pads = {
        "east_station_waterfall": (28, 15),
        "citic_plaza": (38, 22),
        "tianhe_sports_center": (62, 36),
        "parc_central": (38, 22),
        "teemall": (34, 20),
        "grandview_mall": (38, 22),
        "gz_ifc_west": (28, 18),
        "ctf_east_tower": (28, 18),
        "cbd_west_cluster": (36, 22),
        "cbd_east_cluster": (36, 22),
        "childrens_palace": (26, 16),
        "gz_library": (28, 16),
        "gz_opera_house": (34, 20),
        "gd_museum": (34, 20),
        "haixinsha": (68, 26),
        "gz_bridge": (24, 24),
        "haixin_bridge": (26, 26),
        "liede_bridge": (28, 28),
        "canton_tower": (30, 18),
        "gz_art_museum": (32, 20),
        "party_pier": (42, 22),
    }
    for hid, (rx, ry) in hero_tree_pads.items():
        if hid in hero_by_id:
            hx, hy = hero_by_id[hid]["canvas"]
            bd.ellipse((hx - rx, hy - ry, hx + rx, hy + ry), fill=255)
    # Keep all 25 K3.2 flank landmarks clear of baked terrain trees
    for fl in data.get("flankLandmarks", []):
        fx, fy = fl["canvas"]
        r = max(14, int(fl.get("exclRadiusPx", 16)) + 3)
        bd.ellipse((fx - r, fy - int(r * 0.68), fx + r, fy + int(r * 0.68)), fill=255)

    # Eligible tree pixels: inside park_raw_mask AND NOT blocked
    tree_zone_img = ImageChops.subtract(park_raw_mask, blocked_img)
    tz_b = tree_zone_img.tobytes()

    # Sample well-spaced miniature subtropical banyan & crimson kapok trees (grid cell 12x10 px with jitter)
    trees: list[tuple[int, int, str, int]] = []
    for cy_cell in range(by0 + 6, by1 - 6, 10):
        for cx_cell in range(bx0 + 6, bx1 - 6, 12):
            h = hash2d(cx_cell, cy_cell, 2311)
            # Keep parks lush yet breathing (~50% occupancy in eligible open park patches)
            if (h % 100) >= 50:
                continue
            tx = cx_cell + ((h // 100) % 7) - 3
            ty = cy_cell + ((h // 700) % 5) - 2
            if not (4 <= tx < W - 4 and 8 <= ty < H - 4):
                continue
            idx = ty * W + tx
            if not tz_b[idx]:
                continue
            # Also confirm pixel is opaque park ground and not road/water
            o = idx * 4
            if gnd_buf[o + 3] == 0 or rmk_buf[o + 3] > 0:
                continue
            kind = "kapok" if ((h % 17) < 4) else "banyan"
            trees.append((tx, ty, kind, h))

    # Neat rhythmic rows of miniature boulevard trees along BOTH emerald planting strips of Tianhe South Promenade!
    for outer_pts, inner_pts in promenade_tree_strips:
        if len(outer_pts) >= 4 and len(inner_pts) >= 4:
            # West planting strip: midpoint between outer edge (0->3) and inner paving edge (0->3)
            # East planting strip: midpoint between outer edge (1->2) and inner paving edge (1->2)
            for side_idx, (a0, a1) in enumerate(((0, 3), (1, 2))):
                sx0 = 0.5 * (outer_pts[a0][0] + inner_pts[a0][0])
                sy0 = 0.5 * (outer_pts[a0][1] + inner_pts[a0][1])
                sx1 = 0.5 * (outer_pts[a1][0] + inner_pts[a1][0])
                sy1 = 0.5 * (outer_pts[a1][1] + inner_pts[a1][1])
                steps = 11
                for st in range(1, steps):
                    t = st / float(steps)
                    tx = int(round(sx0 + (sx1 - sx0) * t))
                    ty = int(round(sy0 + (sy1 - sy0) * t))
                    if 4 <= tx < W - 4 and 8 <= ty < H - 4 and tz_b[ty * W + tx]:
                        o = (ty * W + tx) * 4
                        if gnd_buf[o + 3] and rmk_buf[o + 3] == 0:
                            kind = "kapok" if ((st + side_idx) % 3 == 0) else "banyan"
                            trees.append((tx, ty, kind, 3100 + side_idx * 97 + st * 23))

    # Sort strictly back-to-front by Y for crisp isometric canopy overlap
    trees.sort(key=lambda t: (t[1], t[0]))

    ramps = {
        "banyan": (PB["jungle_deep"], PB["jungle_shade"], PB["jungle_mid"], PB["jungle_sun"]),
        "kapok": (PB["pine_deep"], PB["jungle_mid"], PB["grass_mid"], PB["grass_sun"]),
    }
    c_kapok = PB["kapok_red"]
    c_awn = PB["awning_red"]
    n_sw_b = bytes(NORM_WALL_SW)

    for tx, ty, kind, seed in trees:
        # Soft ground contact shadow under canopy
        for dy in (-1, 0, 1):
            for dx in (-2, -1, 0, 1, 2, 3):
                if dx * dx + dy * dy * 3 <= 7:
                    sx, sy = tx + dx + 1, ty + dy + 1
                    so = (sy * W + sx) * 4
                    if icp_buf[so + 3] and rmk_buf[so + 3] == 0 and gnd_buf[so + 3]:
                        gnd_buf[so:so + 4] = c_grass_ao

        # Miniature trunk (2px)
        for dy, tcol in ((0, c_tm_md), (-1, c_tm_wm)):
            to = ((ty + dy) * W + tx) * 4
            gnd_buf[to:to + 4] = tcol
            nrm_buf[to:to + 4] = n_sw_b

        ramp = ramps[kind]
        lobes = (
            ((-2.0, -3.0, 2.3, 1.6), (2.0, -3.0, 2.3, 1.6), (0.0, -4.8, 2.8, 1.9))
            if kind == "kapok"
            else ((-2.4, -2.5, 2.6, 1.7), (2.4, -2.5, 2.6, 1.7), (0.0, -4.2, 3.1, 2.1))
        )
        for li, (ox_l, oy_l, rx, ry) in enumerate(lobes):
            lx, ly = tx + ox_l, ty + oy_l
            for y in range(int(math.floor(ly - ry)), int(math.ceil(ly + ry)) + 1):
                if y < 0 or y >= H:
                    continue
                row = y * W
                dy_n = (y - ly) / ry
                for x in range(int(math.floor(lx - rx)), int(math.ceil(lx + rx)) + 1):
                    if x < 0 or x >= W:
                        continue
                    dx_n = (x - lx) / rx
                    nv = ((hash2d(x, y, seed + li * 37) % 100) * 0.01 - 0.5) * 0.16
                    if dx_n * dx_n + dy_n * dy_n + nv <= 1.0:
                        o = (row + x) * 4
                        if icp_buf[o + 3] and rmk_buf[o + 3] == 0:
                            lit = -(dx_n * 0.56 + dy_n * 0.80) + nv * 0.4
                            if lit > 0.42:
                                col = ramp[3]
                            elif lit > 0.02:
                                col = ramp[2]
                            elif lit > -0.35:
                                col = ramp[1]
                            else:
                                col = ramp[0]
                            r2 = min(0.92, dx_n * dx_n + dy_n * dy_n)
                            nz = math.sqrt(max(0.10, 1.0 - r2))
                            gnd_buf[o:o + 4] = col
                            nrm_buf[o:o + 4] = bytes(pack_normal(dx_n * 0.82, -dy_n * 0.82 + 0.24, nz))

        if kind == "kapok":
            for si, (bx_o, by_o) in enumerate(((-1, -4), (1, -5), (2, -3))):
                bo = ((ty + by_o) * W + (tx + bx_o)) * 4
                if icp_buf[bo + 3] and rmk_buf[bo + 3] == 0 and gnd_buf[bo + 3]:
                    gnd_buf[bo:bo + 4] = c_kapok if si == 1 else c_awn
                    nrm_buf[bo:bo + 4] = NORM_TOP_B

    # =========================================================================
    # STEP 7: Enforce 100% 1:1 Alpha Parity & Export All 5 Plates + .aseprite
    # =========================================================================
    norm_fallback_b = bytes(NORM_OUTLINE_FALLBACK)
    for o in range(0, W * H * 4, 4):
        if gnd_buf[o + 3] == 0:
            nrm_buf[o:o + 4] = TRANSP_B
        elif nrm_buf[o + 3] == 0:
            nrm_buf[o:o + 4] = norm_fallback_b

    gnd_img = Image.frombytes("RGBA", (W, H), bytes(gnd_buf))
    nrm_img = Image.frombytes("RGBA", (W, H), bytes(nrm_buf))
    bed_img = Image.frombytes("RGBA", (W, H), bytes(bed_buf))
    rmk_img = Image.frombytes("RGBA", (W, H), bytes(rmk_buf))
    icp_img = Image.frombytes("RGBA", (W, H), bytes(icp_buf))

    TILES_DIR.mkdir(parents=True, exist_ok=True)
    out_files = {
        "groundDay": ("assets/iso/tiles/diorama_ground_day.png", gnd_img),
        "groundNormal": ("assets/iso/tiles/diorama_ground_n.png", nrm_img),
        "riverBed": ("assets/iso/tiles/diorama_river_bed.png", bed_img),
        "riverMask": ("assets/iso/tiles/diorama_river_mask.png", rmk_img),
        "islandClip": ("assets/iso/tiles/diorama_island_clip.png", icp_img),
    }
    file_map = {"master": "aseprite/iso/diorama_canvas.aseprite"}
    for key, (rel_path, img) in out_files.items():
        img.save(ROOT / rel_path, optimize=False)
        file_map[key] = rel_path

    # Export layered Aseprite master
    write_aseprite(
        ASE_PATH,
        W,
        H,
        [
            ("river_bed", True, bed_img),
            ("ground_day", True, gnd_img),
            ("river_mask", False, rmk_img),
            ("island_clip", False, icp_img),
            ("ground_normal", False, nrm_img),
        ],
    )

    # Emit plate metadata sidecar for build_all.py manifest merging
    meta_record = {
        "kind": "plate",
        "id": "diorama_canvas",
        "width": W,
        "height": H,
        "origin": [OX, OY],
        "anchor": [AX, AY],
        "cliffHeight": CLIFF_H,
        "riverDrop": RIVER_DROP,
        "files": file_map,
    }
    (TILES_DIR / "diorama_canvas.meta.json").write_text(
        json.dumps(meta_record, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    # Built-in strict self-validation
    da = gnd_img.getchannel("A").tobytes()
    na = nrm_img.getchannel("A").tobytes()
    assert da == na, "Alpha parity mismatch between ground_day and ground_n!"
    rma = rmk_img.getchannel("A").tobytes()
    rba = bed_img.getchannel("A").tobytes()
    uncovered = sum(1 for i in range(len(rma)) if rma[i] > 0 and rba[i] == 0)
    assert uncovered == 0, f"{uncovered} river_mask pixels uncovered in river_bed!"

    # Verify 0 off-palette pixels in ground_day & river_bed
    off_gnd = sum(
        1 for i in range(0, len(gnd_buf), 4)
        if gnd_buf[i + 3] > 0 and (gnd_buf[i], gnd_buf[i + 1], gnd_buf[i + 2]) not in palette_rgb
    )
    off_bed = sum(
        1 for i in range(0, len(bed_buf), 4)
        if bed_buf[i + 3] > 0 and (bed_buf[i], bed_buf[i + 1], bed_buf[i + 2]) not in palette_rgb
    )
    assert off_gnd == 0 and off_bed == 0, f"Off-palette pixels found: ground={off_gnd}, bed={off_bed}"

    dt = time.monotonic() - t0
    print(
        f"[build_osm_terrain] PASS ({dt:.2f}s) -> {W}x{H} plates + diorama_canvas.aseprite "
        f"(trees={len(trees)}, off_palette=0, alpha_parity=100%, uncovered_river=0)"
    )


if __name__ == "__main__":
    build_terrain()
