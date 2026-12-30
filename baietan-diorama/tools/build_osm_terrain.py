#!/usr/bin/env python3
"""build_osm_terrain.py — Real OSM Guangzhou Liwan (Baietan-Shamian-Yongqingfang)
Registered 1792x1152 Afterbloom Paper-Diorama Terrain Plates.

Reads:
  - baietan-diorama/data/osm_projected.json
  - .agents/skills/afterbloom-paper-art/assets/afterbloom_iso_paper.gpl
  - Unless --base is set, the fitted fabric, landmark and route manifests

Writes 5 registered 1792x1152 PNG plates:
  - baietan-diorama/assets/plates/day.png        (daylight albedo, 100% locked to 96-color Afterbloom palette)
  - baietan-diorama/assets/plates/normal.png     (tangent-space normal map, 1:1 alpha parity with day.png)
  - baietan-diorama/assets/plates/bed.png        (Pearl River, Shajichong & Lizhiwan Canal bathymetry + 5px bleed)
  - baietan-diorama/assets/plates/water_mask.png (binary open-water mask for WebGL2 ripples & reflections)
  - baietan-diorama/assets/plates/land_clip.png  (binary organic floating city-slice silhouette mask)

Strict Afterbloom guarantees:
  - 0 off-palette pixels in day.png & bed.png (0 #000000, 0 #FFFFFF)
  - 100% binary alpha (0 or 255) on all 5 plates
  - 100% 1:1 alpha parity between day.png and normal.png
  - 100% of water_mask.png covered by bed.png (zero seam gaps)
"""

from __future__ import annotations

import argparse
import json
import math
import re
import time
from pathlib import Path

from PIL import Image, ImageChops, ImageDraw, ImageFilter

from ground_plan import surface_runs

ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = ROOT.parent
OSM_PATH = ROOT / "data" / "osm_projected.json"
GPL_PATH = REPO_ROOT / ".agents" / "skills" / "afterbloom-paper-art" / "assets" / "afterbloom_iso_paper.gpl"
PLATES_DIR = ROOT / "assets" / "plates"

# Exact 96 keys matching afterbloom_iso_paper.gpl (0..95)
PALETTE_KEYS = [
    # Inks & Archival Paper (0-5)
    "ink_deep", "ink", "ink_sepia", "paper_edge", "paper_cream", "paper_ivory",
    # Meadow Grass & Crops (6-12)
    "grass_ao", "grass_shade", "grass_mid", "grass_sun", "grass_tip", "crop_deep", "crop_bright",
    # Soil Strata & Farm Earth (13-17)
    "soil_deep", "soil_dark", "soil_mid", "soil_warm", "soil_hi",
    # Limestone, Bridge & Cobblestone (18-23)
    "stone_mortar", "stone_shade", "stone_mid", "stone_light", "stone_sun", "stone_crown",
    # River Water, Foam & Koi (24-30)
    "water_deep", "water_mid", "water_sun", "water_bright", "water_foam", "koi_coral", "koi_peach",
    # Timber, Windmill & Plaster (31-38)
    "timber_dark", "timber_mid", "timber_warm", "ochre_mid", "ochre_light",
    "plaster_shade", "plaster_mid", "plaster_sun",
    # Terracotta Roofs & Bakery Brick (39-44)
    "terra_deep", "terra_shade", "terra_mid", "terra_sun", "awning_red", "brick_warm",
    # Chapel Slate, Conifers & Sakura (45-56)
    "slate_dark", "slate_mid", "slate_light",
    "pine_deep", "pine_shade", "pine_mid", "pine_sun",
    "sakura_deep", "sakura_mid", "sakura_light", "sakura_hi",
    "window_glass",
    # Villagers, Mayor Accent & Emissive Gold (57-67)
    "skin_warm", "skin_shade", "tunic_cobalt", "tunic_navy", "mayor_crimson",
    "amber", "emit_orange", "emit_gold", "emit_core", "night_indigo", "night_deep",
    # Deep Jungle (68-74)
    "jungle_deep", "jungle_shade", "jungle_mid", "jungle_sun", "jungle_hi",
    "jungle_moss", "jungle_blossom",
    # Stone Canyon (75-80)
    "canyon_deep", "canyon_shade", "canyon_mid", "canyon_sun", "canyon_hi", "canyon_dust",
    # Wall Minerals (81-88)
    "coal_deep", "coal_mid", "copper_patina", "copper_mid", "copper_hi",
    "crystal_deep", "crystal_mid", "crystal_hi",
    # River Delta & Modern Steel/Glass/Wi-Fi (89-95)
    "delta_sand", "delta_shade", "steel_dark", "steel_mid", "steel_light",
    "glass_tint", "wifi_violet",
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
NORM_OUTLINE_FALLBACK = (128, 140, 245, 255)


def hash2d(x: int, y: int, seed: int = 17) -> int:
    n = (x * 374761393 + y * 668265263 + seed * 1442695041) & 0x7FFFFFFF
    n = ((n * 1103515245) + 12345) & 0x7FFFFFFF
    return n % 10000


def make_smooth_noise_tile(size: int, period: int, seed: int) -> list[float]:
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


def draw_dashed_polyline(
    draw: ImageDraw.ImageDraw,
    pts: list[tuple[float, float]],
    dash_len: float = 5.0,
    gap_len: float = 6.0,
    fill: int = 255,
) -> None:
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
                    draw.line(
                        [(x0 + ux * pos, y0 + uy * pos), (x0 + ux * (pos + step), y0 + uy * (pos + step))],
                        fill=fill,
                        width=1,
                    )
                pos += max(step, 0.5)
            else:
                pos += max(period - phase, 0.5)
        acc += seg_len


def build_terrain(base: bool = False) -> None:
    t0 = time.monotonic()
    C, palette_rgb = load_palette(GPL_PATH)
    data = json.loads(OSM_PATH.read_text(encoding="utf-8"))

    network = None
    if not base:
        # Place plaza pads, contact shadows, paving and trees using the actual
        # fitted models. The first pass only supplies route-independent masks.
        network = json.loads((ROOT / "data/traffic_network.json").read_text())
        data["contextBuildings"] = json.loads((ROOT / "data/fabric_manifest.json").read_text())["groundBuildings"]
        manifest = json.loads((ROOT / "data/landmarks_manifest.json").read_text())
        display = {h["id"]: h for h in manifest["landmarks"]}
        ox, oy = data["meta"]["canvas"]["origin"]
        for hero in data["heroLandmarks"]:
            lm = display[hero["id"]]
            hero["canvas"] = [lm["worldX"] - ox, lm["worldY"] - oy]
            hero["bases"] = lm.get("groundFootprints", [])

    canvas_meta = data["meta"]["canvas"]
    W = int(canvas_meta["width"])       # 1792
    H = int(canvas_meta["height"])      # 1152
    OX, OY = canvas_meta["origin"]      # [-896, -576]
    CLIFF_H = int(canvas_meta["cliffHeight"])  # 26
    RIVER_DROP = int(canvas_meta["riverDrop"])  # 5
    CANAL_DROP = 2  # Crisp 2px granite coping on narrow Shajichong & Lizhiwan Canal so reflections stay wide!

    def to_c(pts: list[list[float]]) -> list[tuple[float, float]]:
        return [(p[0] - OX, p[1] - OY) for p in pts]

    PB = {k: bytes(v) for k, v in C.items()}
    TRANSP_B = b"\x00\x00\x00\x00"
    MASK_W_B = b"\xff\xff\xff\xff"
    NORM_TOP_B = bytes(NORM_TOP)

    NT = 256
    N_MACRO = make_fbm_tile(NT, 311)
    N_MID = make_smooth_noise_tile(NT, 16, 419)
    N_BED = make_fbm_tile(NT, 607)
    N_FINE = make_smooth_noise_tile(NT, 32, 619)

    # =========================================================================
    # STEP 1: Rasterize Organic City-Slice, Pearl River, Shamian Island & Canals
    # =========================================================================
    island_poly = to_c(data["islandPolygon"])
    island_img = Image.new("L", (W, H), 0)
    ImageDraw.Draw(island_img).polygon(island_poly, fill=255)

    # 1a. Main Pearl River / Baietan + Huadi River polygons
    river_main_img = Image.new("L", (W, H), 0)
    rmd = ImageDraw.Draw(river_main_img)
    for wp in data["waterPolygons"]:
        if len(wp["points"]) >= 3:
            rmd.polygon(to_c(wp["points"]), fill=255)

    # 1b. Shamian Island exact polygon punched cleanly out of river
    shamian_img = Image.new("L", (W, H), 0)
    for ip in data["islandPolygons"]:
        cpts = to_c(ip["points"])
        if len(cpts) >= 3:
            rmd.polygon(cpts, fill=0)
            if ip["id"] == "shamian_island":
                ImageDraw.Draw(shamian_img).polygon(cpts, fill=255)

    # 1b-2. Dressed-granite ferry pier quay aprons punched cleanly out of Pearl River
    # so Baietan Art Center Pier & Huangsha Pier rest solidly on continuous bank-connected quays!
    pier_quay_polys_world = [
        # Baietan Art Center Pier quay head jutting eastward from Fangcun bank (world x=-316..-285, y=249..269)
        [(-316, 249), (-289, 249), (-284, 254), (-284, 265), (-290, 270), (-316, 270)],
        # Huangsha Ferry Pier quay apron on Huangsha/Shamian west embankment (keeps y < -1 Shajichong mouth open!)
        [(-84, 0), (-58, 0), (-58, 16), (-79, 16), (-86, 10), (-86, 3)],
    ]
    pier_quay_img = Image.new("L", (W, H), 0)
    pqd = ImageDraw.Draw(pier_quay_img)
    for qpoly in pier_quay_polys_world:
        qcpts = to_c(qpoly)
        rmd.polygon(qcpts, fill=0)
        pqd.polygon(qcpts, fill=255)

    river_main_img = ImageChops.darker(river_main_img, island_img)
    shamian_img = ImageChops.darker(shamian_img, island_img)
    pier_quay_img = ImageChops.darker(pier_quay_img, island_img)

    # 1c. Widened historic canals: Shajichong & Lizhiwan Canal + Cantonese Opera Museum pond
    # All go into open_water so the WebGL2 shader draws crisp water ripples & night reflections
    # (especially Moon Bridge's 19:00 golden full moon reflection in Lizhiwan Canal!).
    canal_img = Image.new("L", (W, H), 0)
    cd = ImageDraw.Draw(canal_img)
    for cl in data.get("canalLines", []):
        cpts = to_c(cl["points"])
        if len(cpts) >= 2:
            w_px = int(cl.get("widthPx", 10)) + 4  # generous width for crisp Shajichong & Lizhiwan reflections
            cd.line(cpts, fill=255, width=w_px, joint="curve")
    for lk in data.get("lakePolygons", []):
        cpts = to_c(lk["points"])
        if len(cpts) >= 3:
            cd.polygon(cpts, fill=255)

    # Keep Shajichong from biting into Shamian Island's historic villas (only widen slightly on the north/east side)
    shamian_eroded = shamian_img.filter(ImageFilter.MinFilter(5))
    canal_img = ImageChops.subtract(canal_img, shamian_eroded)
    canal_img = ImageChops.subtract(canal_img, pier_quay_img)
    canal_img = ImageChops.darker(canal_img, island_img)

    # Combined raw water = Pearl River U Canals & Opera Pond
    river_raw_img = ImageChops.lighter(river_main_img, canal_img)
    solid_land_img = ImageChops.subtract(island_img, river_raw_img)

    # Recessed water level:
    #   Main Pearl River uses RIVER_DROP=5 (bold 5px granite embankment seawall)
    #   Narrow canals use CANAL_DROP=2 (crisp 2px historic stone quay wall so reflections stay wide!)
    sh_river_5 = ImageChops.offset(river_raw_img, 0, RIVER_DROP)
    sh_river_5.paste(0, (0, 0, W, RIVER_DROP))
    sh_isl_5 = ImageChops.offset(island_img, 0, RIVER_DROP)
    sh_isl_5.paste(0, (0, 0, W, RIVER_DROP))
    ow_main = ImageChops.darker(river_main_img, ImageChops.lighter(sh_river_5, ImageChops.invert(sh_isl_5)))

    sh_river_2 = ImageChops.offset(river_raw_img, 0, CANAL_DROP)
    sh_river_2.paste(0, (0, 0, W, CANAL_DROP))
    sh_isl_2 = ImageChops.offset(island_img, 0, CANAL_DROP)
    sh_isl_2.paste(0, (0, 0, W, CANAL_DROP))
    ow_canal = ImageChops.darker(canal_img, ImageChops.lighter(sh_river_2, ImageChops.invert(sh_isl_2)))

    open_water_img = ImageChops.lighter(ow_main, ow_canal)
    back_bank_img = ImageChops.subtract(river_raw_img, open_water_img)

    # Bathymetry distance-from-shore map (0..26 via fast MinFilter passes)
    depth_acc = [0] * (W * H)
    cur = river_raw_img
    max_steps = 26
    for _step in range(max_steps):
        cur = cur.filter(ImageFilter.MinFilter(3))
        cb = cur.tobytes()
        rb = cur.getbbox()
        if not rb:
            break
        rx0, ry0, rx1, ry1 = rb
        for y in range(ry0, ry1):
            base = y * W
            for x in range(rx0, rx1):
                if cb[base + x]:
                    depth_acc[base + x] += 1

    # +5px under-bank bleed for bed.png (guarantees zero WebGL2 ripple seam gaps!)
    river_bleed_img = river_raw_img.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.MaxFilter(5))
    island_dil = island_img.filter(ImageFilter.MaxFilter(5))
    river_bleed_img = ImageChops.darker(river_bleed_img, island_dil)

    # =========================================================================
    # STEP 2: Parks, Plazas, Promenades, Roads, Pedestrian Streets & Historic Rail
    # =========================================================================
    # Surface class IDs on solid_land:
    #   0 = archival warm paper/limestone urban ground
    #   1 = lush park / banyan lawn meadow
    #   2 = manicured lawn / sports court green
    #   3 = pale granite civic plaza / Qilou & Yongqingfang flagstone
    #   4 = riverfront & canal granite promenade
    #   5 = Shamian warm cobblestone heritage ground
    #   6 = warm historic timber/brick pier & museum terrace
    #   7 = pale limestone road sidewalk
    #   8 = smooth slate-charcoal asphalt roadway
    #   9 = warm ivory dashed avenue centerline
    #  10 = historic railway gravel ballast bed
    #  11 = historic steel railway rails

    zone_img = Image.new("L", (W, H), 0)
    zd = ImageDraw.Draw(zone_img)
    park_raw_mask = Image.new("L", (W, H), 0)
    prd = ImageDraw.Draw(park_raw_mask)

    # Base Shamian Island ground = warm European heritage cobblestone/plaster courtyard (5)
    zone_img.paste(5, (0, 0), shamian_img)

    # 2a. Real OSM parks & green spaces (Shamian Park, Shamian Central Banyan Mall, Cultural Park, Baietan Plaza, Zhoutouzui)
    def park_priority(pk: dict) -> int:
        k = pk.get("kind", "")
        if k in ("park", "forest", "recreation_ground", "village_green"):
            return 0
        if k in ("grass", "garden"):
            return 1
        if k in ("civic_spine",):
            return 2
        return 3

    for pk in sorted(data["parkPolygons"], key=park_priority):
        cpts = to_c(pk["points"])
        if len(cpts) < 3:
            continue
        kind = pk.get("kind", "park")
        if kind in ("civic_plaza", "square"):
            zd.polygon(cpts, fill=3)
        elif kind == "pitch":
            zd.polygon(cpts, fill=2)
            prd.polygon(cpts, fill=255)
        else:
            zd.polygon(cpts, fill=1)
            prd.polygon(cpts, fill=255)

    # Hero civic plaza pads (MixC, GBA Art Center, Yongqingfang, Opera Museum, Link Plaza, Railway Museum, Customs)
    hero_by_id = {h["id"]: h for h in data["heroLandmarks"]}
    for cid, rx, ry, fill_id in (
        ("baietan_mixc", 46, 26, 3),
        ("gba_art_center", 64, 34, 3),
        ("etanfang", 22, 13, 3),
        ("xinyi_club", 22, 13, 3),
        ("art_center_pier", 16, 10, 6),
        ("huangsha_pier", 16, 10, 6),
        ("link_plaza_huangsha", 44, 24, 3),
        ("yongqingfang_core", 28, 16, 3),
        ("cantonese_opera_museum", 32, 18, 3),
        ("canton_customs", 24, 14, 3),
        ("nanfang_building", 24, 14, 3),
    ):
        if cid in hero_by_id:
            hx, hy = hero_by_id[cid]["canvas"]
            zd.ellipse((hx - rx, hy - ry, hx + rx, hy + ry), fill=fill_id)
    # Paint the extended ferry pier quay aprons with granite/timber pier paving
    zone_img.paste(6, (0, 0), pier_quay_img)

    # 2b. Real OSM Roads, Pedestrian Streets & Historic Rail (strictly masked to solid_land!)
    road_walk_img = Image.new("L", (W, H), 0)
    road_asph_img = Image.new("L", (W, H), 0)
    road_dash_img = Image.new("L", (W, H), 0)
    ped_pave_img = Image.new("L", (W, H), 0)
    rail_bed_img = Image.new("L", (W, H), 0)
    rail_line_img = Image.new("L", (W, H), 0)

    rwd = ImageDraw.Draw(road_walk_img)
    rad = ImageDraw.Draw(road_asph_img)
    rdd = ImageDraw.Draw(road_dash_img)
    ppd = ImageDraw.Draw(ped_pave_img)
    rbd = ImageDraw.Draw(rail_bed_img)
    rld = ImageDraw.Draw(rail_line_img)

    cat_order = {"pedestrian": 0, "street": 1, "bridge": 2, "avenue": 3, "expressway": 4, "rail": 5}
    roads_sorted = sorted(data["roads"], key=lambda r: cat_order.get(r.get("category", "street"), 0))

    for road in roads_sorted:
        cat = road.get("category", "street")
        # Never draw underwater Zhujiang Tunnel asphalt on terrain surface!
        if cat == "tunnel" or road.get("isTunnel"):
            continue
        pts = road["points"]
        if network:
            # Replace these OSM strokes with the fitted lanes below. The tiny
            # service loop and courtyard inside the enlarged podium are covered.
            if road["name"] == "白鹅潭南路" or road["id"] in {
                "osm_way_441572713", "osm_way_520784958", "osm_way_449926043",
                "osm_way_853024200", "osm_way_1306306894", "osm_way_1559217895",
                "osm_way_1581402329", "osm_way_1498618066",
            }:
                continue
            if road["id"] == "osm_way_183555341":  # Penglai Road junction
                pts = [(207, -242), *pts[1:]]
            if road["id"] == "osm_way_188255501":  # Mingxin Road service entrance
                pts = [pts[0], (-415.8, 161.4)]
        cpts = to_c(pts)
        if len(cpts) < 2:
            continue

        if cat == "rail":
            rbd.line(cpts, fill=255, width=5, joint="curve")
            rld.line([(x + 0.8, y - 0.8) for x, y in cpts], fill=255, width=1)
            rld.line([(x - 0.8, y + 0.8) for x, y in cpts], fill=255, width=1)
            continue

        if cat == "pedestrian" or road.get("highway") == "footway":
            ppd.line(cpts, fill=255, width=6, joint="curve")
            continue

        if cat == "expressway":
            w_walk, w_asph, do_dash = 12, 8, True
        elif cat == "avenue":
            w_walk, w_asph, do_dash = 9, 6, True
        elif cat == "bridge":
            # Only land abutments survive solid_land clipping; bridge decks are rendered by hero/bridge sprites
            w_walk, w_asph, do_dash = 8, 5, False
        else:
            w_walk, w_asph, do_dash = 6, 3, False

        rwd.line(cpts, fill=255, width=w_walk, joint="curve")
        rad.line(cpts, fill=255, width=w_asph, joint="curve")
        if do_dash:
            draw_dashed_polyline(rdd, cpts, dash_len=5.0, gap_len=6.0, fill=255)

    ramps = []
    if network:
        # Pave the very same samples used by the simulation. Keep crossings
        # open and never join a pair of portals with surface asphalt.
        for walk in network["pedestrianPaths"]:
            if not walk["isBridge"]:
                ppd.line(to_c(walk["points"]), fill=255, width=7, joint="curve")
        for lane in network["roadLanes"]:
            if lane["isBridge"] or lane.get("isViaduct"):
                continue
            for run in surface_runs(lane):
                if len(run) < 2:
                    continue
                pts = to_c(run)
                rwd.line(pts, fill=255, width=9, joint="curve")
                rad.line(pts, fill=255, width=5, joint="curve")
            if lane["roadId"] == "baietan_south_rd":
                for span in lane["tunnelSegments"]:
                    a, b = span["entryIdx"], span["exitIdx"]
                    pts = to_c(lane["points"])
                    ramps.extend(((pts[a], pts[a - 1]), (pts[b], pts[b + 1])))
        # Complete the short bridge approach, with a narrow broken centre line
        # on the two-way section of Enning Road.
        enning = [r["points"] for r in network["roadLanes"] if r["roadId"] == "enning_rd"]
        mid = [((x + u) / 2, (y + v) / 2) for (x, y), (u, v) in zip(enning[0], reversed(enning[1]))]
        enning_pts = to_c([(207.3, -308.6), *mid])
        rwd.line(enning_pts, fill=255, width=14, joint="curve")
        rad.line(enning_pts, fill=255, width=8, joint="curve")
        draw_dashed_polyline(rdd, enning_pts, dash_len=3, gap_len=7, fill=255)

    # Ensure seamless asphalt abutment aprons at both Renmin Bridge land approaches
    for ab_pts in (
        [(448, 160), (434, 174)],   # North abutment merging flush into Liuersan / Yanjiang West Rd
        [(338, 286), (314, 322)],   # South abutment merging flush into Haizhu south bank avenue
    ):
        acpts = to_c(ab_pts)
        rwd.line(acpts, fill=255, width=13, joint="curve")
        rad.line(acpts, fill=255, width=9, joint="curve")
        draw_dashed_polyline(rdd, acpts, dash_len=5.0, gap_len=6.0, fill=255)

    # Clip all roads, pedestrian walks & historic rail strictly to solid_land
    road_walk_img = ImageChops.darker(road_walk_img, solid_land_img)
    road_asph_img = ImageChops.darker(road_asph_img, solid_land_img)
    road_dash_img = ImageChops.darker(road_dash_img, road_asph_img)
    ped_pave_img = ImageChops.darker(ped_pave_img, solid_land_img)
    rail_bed_img = ImageChops.darker(rail_bed_img, solid_land_img)
    rail_line_img = ImageChops.darker(rail_line_img, rail_bed_img)

    zone_img.paste(3, (0, 0), ped_pave_img)
    zone_img.paste(7, (0, 0), road_walk_img)
    zone_img.paste(8, (0, 0), road_asph_img)
    zone_img.paste(9, (0, 0), road_dash_img)
    zone_img.paste(10, (0, 0), rail_bed_img)
    zone_img.paste(11, (0, 0), rail_line_img)

    # 2c. Dressed Granite Waterfront Promenades hugging Pearl River, Baietan, Shajichong & Lizhiwan embankments
    prom_river = ImageChops.darker(river_main_img.filter(ImageFilter.MaxFilter(7)), solid_land_img)
    prom_canal = ImageChops.darker(canal_img.filter(ImageFilter.MaxFilter(5)), solid_land_img)
    prom_all = ImageChops.lighter(prom_river, prom_canal)
    prom_clean = ImageChops.subtract(prom_all, road_asph_img)
    zone_img.paste(4, (0, 0), prom_clean)

    # Recessed tunnel thresholds, with a dark mouth and granite kerbs. The
    # ordered points face outward on both the inbound and outbound carriageway.
    for (x, y), (px, py) in ramps:
        length = math.hypot(px - x, py - y)
        dx, dy = (px - x) / length, (py - y) / length

        def ramp_point(s, t):
            return round(x + s * dx - t * dy), round(y + s * dy + t * dx)

        for a, b, tone in ((-1, 9, 12), (-1, 4, 13), (-1, 1, 14)):
            zd.polygon([ramp_point(a, -2.5), ramp_point(b, -2.5),
                        ramp_point(b, 2.5), ramp_point(a, 2.5)], fill=tone)
        for side in (-3, 3):
            zd.line([ramp_point(-1, side), ramp_point(9, side)], fill=7)
        zd.line([ramp_point(-2, -3), ramp_point(-2, 3)], fill=9)

    # 2d. Ground-contact AO under the registered building bases
    ao_img = Image.new("L", (W, H), 0)
    aod = ImageDraw.Draw(ao_img)
    for b in data["contextBuildings"]:
        bx = b["cx"] - OX + 2.0
        by = b["cy"] - OY + 1.0
        du = b["du"] + 1.2
        dv = b["dv"] + 1.2
        poly = [
            (bx + (du - dv), by + 0.5 * (du + dv)),
            (bx + (du + dv), by + 0.5 * (du - dv)),
            (bx - (du - dv), by - 0.5 * (du + dv)),
            (bx - (du + dv), by - 0.5 * (du - dv)),
        ]
        aod.polygon(poly, fill=180)
    for h in data["heroLandmarks"]:
        if h["id"] in ("renmin_bridge", "moon_bridge"):
            continue
        if h.get("bases"):
            for ring in h["bases"]:
                aod.polygon([(x + 2, y + 1) for x, y in to_c(ring)], fill=200)
            continue
        hx, hy = h["canvas"]
        rx = max(14, int(h["exclRadiusPx"] * 0.65))
        ry = max(8, int(rx * 0.55))
        aod.ellipse((hx - rx + 2, hy - ry + 1, hx + rx + 2, hy + ry + 1), fill=200)
    ao_img = ImageChops.darker(ao_img, solid_land_img)

    # =========================================================================
    # STEP 3: Pixel Synthesis into Registered Bytearrays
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
    cn_b = canal_img.filter(ImageFilter.MaxFilter(5)).tobytes()
    z_b = zone_img.tobytes()
    ao_b = ao_img.tobytes()

    N_BANK_TOP = bytes(pack_normal(-0.22, 0.65, 0.73))
    N_BANK_MID = bytes(pack_normal(-0.48, 0.14, 0.86))
    N_BANK_LOW = bytes(pack_normal(-0.48, -0.06, 0.87))
    N_RAIL = bytes(pack_normal(-0.12, 0.84, 0.53))

    # Color shortcuts (100% locked to afterbloom_iso_paper.gpl)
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
    c_st_lt2 = PB["steel_light"]
    c_co_dp = PB["coal_deep"]
    c_co_md = PB["coal_mid"]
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

    bx0, by0, bx1, by1 = island_dil.getbbox()
    inv_max_depth = 1.0 / float(max_steps)

    # 3a. Paint bed.png across river_bleed (Pearl River + Shajichong + Lizhiwan bathymetry)
    for y in range(by0, by1):
        base = y * W
        ny = (y & 255) * NT
        for x in range(bx0, bx1):
            idx = base + x
            if rb_b[idx]:
                d_norm = depth_acc[idx] * inv_max_depth
                # Give narrow historic canals (Shajichong, Lizhiwan, Opera pond) rich jade-turquoise water depth!
                if cn_b[idx] and d_norm < 0.36:
                    d_norm = 0.36
                n_idx = ny + (x & 255)
                bed_n = N_BED[n_idx]
                fine_n = N_FINE[n_idx]
                d_val = d_norm + (bed_n - 0.5) * 0.22 + (fine_n - 0.5) * 0.08
                if d_val < 0.12:
                    col = c_dl_sn if bed_n > 0.54 else c_dl_sh
                elif d_val < 0.28:
                    col = c_wt_br if fine_n > 0.52 else c_wt_sn
                elif d_val < 0.52:
                    col = c_wt_sn if bed_n > 0.48 else c_wt_md
                elif d_val < 0.76:
                    col = c_wt_md if fine_n > 0.50 else c_wt_dp
                else:
                    col = c_wt_dp
                o = idx * 4
                bed_buf[o:o + 4] = col

    # 3b. Paint top surface: land_clip, water_mask, day, normal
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
                rmk_buf[o:o + 4] = MASK_W_B
                continue

            if bb_b[idx]:
                # Dressed granite quay seawall on river & canal back banks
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

            z = z_b[idx]
            ao = ao_b[idx] > 0
            n_idx = ny + (x & 255)
            n_mac = N_MACRO[n_idx]
            n_mid = N_MID[ny2 + ((x * 2) & 255)]
            iso_u = x + (y << 1)
            iso_v = (y << 1) - x

            if z == 1:
                # Lush subtropical park / banyan lawn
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
                # Manicured lawn / sports court
                stripe = (iso_u >> 4) & 1
                if ao:
                    col = c_grass_sh
                elif stripe:
                    col = c_crop_br if n_mac > 0.36 else c_grass_sn
                else:
                    col = c_grass_md if n_mac > 0.36 else c_crop_dp
                nc = NORM_TOP_B
            elif z == 3 or z == 4:
                # Limestone civic plaza / Qilou flagstone (3) or waterfront granite promenade (4)
                slab_tone = ((iso_u >> 4) + (iso_v >> 4)) & 1
                if ao:
                    col = c_st_md
                elif z == 4:
                    col = c_st_cr if (n_mac > 0.56 and slab_tone == 0) else c_st_sn
                else:
                    col = c_st_sn if (n_mac > 0.44 or slab_tone == 0) else c_st_lt
                nc = NORM_TOP_B
            elif z == 5:
                # Shamian Island heritage warm stone & plaster terrace
                slab_tone = ((iso_u >> 4) + (iso_v >> 4)) & 1
                if ao:
                    col = c_st_md
                elif slab_tone == 0:
                    col = c_pl_sn if n_mac > 0.52 else c_st_sn
                else:
                    col = c_st_lt if n_mac > 0.48 else c_pl_md
                nc = NORM_TOP_B
            elif z == 6:
                # Historic timber & red-brick pier / warehouse terrace
                if (iso_u & 31) < 14:
                    col = c_tm_md if ao else (c_oc_md if n_mac > 0.56 else c_tm_wm)
                else:
                    col = c_tr_sh if ao else (c_bk_wm if n_mac > 0.44 else c_cy_md)
                nc = NORM_TOP_B
            elif z == 7:
                # Bright limestone road sidewalk
                col = c_st_lt if ao else c_st_sn
                nc = NORM_TOP_B
            elif z == 8:
                # Clean smooth charcoal-slate roadway
                col = c_co_md if ao else c_st_dk
                nc = NORM_TOP_B
            elif z == 9:
                # Warm ivory dashed avenue centerline
                col = c_st_cr
                nc = NORM_TOP_B
            elif 12 <= z <= 14:
                col = (c_co_md, c_co_dp, PB["ink"])[z - 12]
                nc = N_BANK_MID
            elif z == 10:
                # Historic railway gravel ballast & timber sleepers
                col = c_tm_md if ((iso_u >> 2) & 3) == 0 else (c_st_mor if ao else c_st_sh)
                nc = NORM_TOP_B
            elif z == 11:
                # Historic steel rails at Guangzhou Railway Museum
                col = c_st_lt2
                nc = N_RAIL
            else:
                # Calm archival warm paper/limestone urban ground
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
    # STEP 4: Sculptural 26px Floating Paper-Diorama Cutaway Plinth + Water Slices
    # =========================================================================
    n_poly = len(island_poly)
    poly_edges = []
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
        onx = sign * dy * inv_l
        ony = sign * (-dx) * inv_l
        poly_edges.append((x0, y0, dx, dy, 1.0 / l2, onx, ony))

    def smooth_rim_nx(px: int, py: int) -> float:
        wx_sum = 0.0
        w_sum = 0.0
        for x0, y0, dx, dy, inv_l2, onx, ony in poly_edges:
            t = max(0.0, min(1.0, ((px - x0) * dx + (py - y0) * dy) * inv_l2))
            qx = x0 + dx * t
            qy = y0 + dy * t
            d2 = (px - qx) ** 2 + (py - qy) ** 2
            if d2 < 225.0:
                w = 1.0 / (d2 + 16.0)
                wx_sum += onx * w
                w_sum += w
        if w_sum > 0.0:
            return max(-0.68, min(0.68, (wx_sum / w_sum) * 0.72))
        return 0.0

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
            sunlit = smooth_nx <= 0.06
            nz_base = math.sqrt(max(0.25, 1.0 - smooth_nx * smooth_nx))
            is_water_rim = bool(ow_b[idx])
            is_park_rim = z_b[idx] in (1, 2)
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
                if isl_b[w_idx]:
                    break
                o = w_idx * 4

                if dy == CLIFF_H:
                    gnd_buf[o:o + 4] = c_ink
                    nrm_buf[o:o + 4] = n_wall_bot
                    continue

                if is_bank_cheek:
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
                        rmk_buf[o:o + 4] = MASK_W_B
                        icp_buf[o:o + 4] = MASK_W_B
                        bed_buf[o:o + 4] = c_wt_sn if sunlit else c_wt_md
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
                            col = (c_wt_br if shimmer else c_wt_sn) if sunlit else (c_wt_sn if shimmer else c_wt_md)
                            nc = n_wall
                        elif wdy <= 13:
                            col = (c_wt_sn if shimmer else c_wt_md) if sunlit else (c_wt_md if shimmer else c_wt_dp)
                            nc = n_wall
                        elif wdy <= 16:
                            col = (c_st_md if sunlit else c_st_sh) if peb < 14 else c_wt_dp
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
    # STEP 6: Lush Miniature Subtropical Banyan & Kapok Trees (Shamian & Parks!)
    # =========================================================================
    blocked_img = Image.new("L", (W, H), 0)
    blocked_img = ImageChops.lighter(blocked_img, river_raw_img.filter(ImageFilter.MaxFilter(7)))
    blocked_img = ImageChops.lighter(blocked_img, road_walk_img.filter(ImageFilter.MaxFilter(3)))
    blocked_img = ImageChops.lighter(blocked_img, ped_pave_img)
    blocked_img = ImageChops.lighter(blocked_img, rail_bed_img.filter(ImageFilter.MaxFilter(3)))
    safe_inner = island_img.filter(ImageFilter.MinFilter(7))
    blocked_img = ImageChops.lighter(blocked_img, ImageChops.invert(safe_inner))
    bd = ImageDraw.Draw(blocked_img)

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

    for h in data["heroLandmarks"]:
        hx, hy = h["canvas"]
        rx = max(18, int(h["exclRadiusPx"] * 0.85))
        ry = max(12, int(rx * 0.62))
        bd.ellipse((hx - rx, hy - ry, hx + rx, hy + ry), fill=255)

    # Eligible tree pixels: parks + Shamian Island open garden pockets (minus blocked!)
    tree_candidate = ImageChops.lighter(park_raw_mask, shamian_img)
    tree_zone_img = ImageChops.subtract(tree_candidate, blocked_img)
    tz_b = tree_zone_img.tobytes()

    trees: list[tuple[int, int, str, int]] = []
    for cy_cell in range(by0 + 6, by1 - 6, 11):
        for cx_cell in range(bx0 + 6, bx1 - 6, 13):
            h = hash2d(cx_cell, cy_cell, 2311)
            if (h % 100) >= 52:
                continue
            tx = cx_cell + ((h // 100) % 7) - 3
            ty = cy_cell + ((h // 700) % 5) - 2
            if not (4 <= tx < W - 4 and 8 <= ty < H - 4):
                continue
            idx = ty * W + tx
            if not tz_b[idx]:
                continue
            o = idx * 4
            if gnd_buf[o + 3] == 0 or rmk_buf[o + 3] > 0:
                continue
            kind = "kapok" if ((h % 19) < 3) else "banyan"
            trees.append((tx, ty, kind, h))

    trees.sort(key=lambda t: (t[1], t[0]))
    ramps = {
        "banyan": (PB["jungle_deep"], PB["jungle_shade"], PB["jungle_mid"], PB["jungle_sun"]),
        "kapok": (PB["pine_deep"], PB["jungle_mid"], PB["grass_mid"], PB["grass_sun"]),
    }
    c_kapok = PB["mayor_crimson"]
    c_awn = PB["awning_red"]
    n_sw_b = bytes(NORM_WALL_SW)

    for tx, ty, kind, seed in trees:
        for dy in (-1, 0, 1):
            for dx in (-2, -1, 0, 1, 2, 3):
                if dx * dx + dy * dy * 3 <= 7:
                    sx, sy = tx + dx + 1, ty + dy + 1
                    so = (sy * W + sx) * 4
                    if icp_buf[so + 3] and rmk_buf[so + 3] == 0 and gnd_buf[so + 3]:
                        gnd_buf[so:so + 4] = c_grass_ao

        for dy, tcol in ((0, c_tm_md), (-1, c_tm_wm)):
            to = ((ty + dy) * W + tx) * 4
            gnd_buf[to:to + 4] = tcol
            nrm_buf[to:to + 4] = n_sw_b

        ramp = ramps[kind]
        lobes = (
            ((-2.0, -3.2, 2.4, 1.7), (2.0, -3.2, 2.4, 1.7), (0.0, -5.0, 2.9, 2.0))
            if kind == "kapok"
            else ((-2.6, -2.6, 2.8, 1.8), (2.6, -2.6, 2.8, 1.8), (0.0, -4.4, 3.3, 2.2))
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
    # STEP 7: Enforce 100% 1:1 Alpha Parity & Export All 5 Plates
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

    PLATES_DIR.mkdir(parents=True, exist_ok=True)
    out_files = {
        "day.png": gnd_img,
        "normal.png": nrm_img,
        "bed.png": bed_img,
        "water_mask.png": rmk_img,
        "land_clip.png": icp_img,
    }
    for fname, img in out_files.items():
        img.save(PLATES_DIR / fname, optimize=False)

    # Built-in strict self-validation
    da = gnd_img.getchannel("A").tobytes()
    na = nrm_img.getchannel("A").tobytes()
    assert da == na, "Alpha parity mismatch between day.png and normal.png!"
    rma = rmk_img.getchannel("A").tobytes()
    rba = bed_img.getchannel("A").tobytes()
    uncovered = sum(1 for i in range(len(rma)) if rma[i] > 0 and rba[i] == 0)
    assert uncovered == 0, f"{uncovered} water_mask.png pixels uncovered in bed.png!"

    off_gnd = sum(
        1 for i in range(0, len(gnd_buf), 4)
        if gnd_buf[i + 3] > 0 and (gnd_buf[i], gnd_buf[i + 1], gnd_buf[i + 2]) not in palette_rgb
    )
    off_bed = sum(
        1 for i in range(0, len(bed_buf), 4)
        if bed_buf[i + 3] > 0 and (bed_buf[i], bed_buf[i + 1], bed_buf[i + 2]) not in palette_rgb
    )
    assert off_gnd == 0 and off_bed == 0, f"Off-palette pixels found: day={off_gnd}, bed={off_bed}"

    # Verify strictly binary alpha on all 5 plates
    for fname, img in out_files.items():
        a_vals = set(img.getchannel("A").tobytes())
        assert a_vals.issubset({0, 255}), f"Non-binary alpha in {fname}: {a_vals}"

    dt = time.monotonic() - t0
    print(
        f"[build_osm_terrain] PASS ({dt:.2f}s) -> {W}x{H} 5 plates in {PLATES_DIR} "
        f"(trees={len(trees)}, off_palette=0, alpha_parity=100%, uncovered_water=0)"
    )


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base", action="store_true", help="Bootstrap the land and water masks before fitting routes and buildings")
    build_terrain(base=parser.parse_args().base)
