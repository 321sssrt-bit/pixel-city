#!/usr/bin/env python3
"""
Extract a clean, continuous, right-hand-drive Guangzhou Liwan (Baietan-Shamian-Yongqingfang)
traffic, tunnel, bridge, pedestrian, and ferry/cruise network from real OpenStreetMap geometry
(`osm_projected.json`) verified against the registered 1792x1152 terrain masks
(`assets/plates/land_clip.png` & `assets/plates/water_mask.png`).

Outputs:
  baietan-diorama/data/traffic_network.json

Validation guarantees:
  - 100% of non-bridge/non-tunnel road & pedestrian vertices inside land_clip.png & outside water_mask.png
  - 100% of Zhujiang Tunnel underwater vertices covered by explicit `tunnelSegments` & `inTunnelPerVertex`
    with exact North/South portal entry/exit distances & world coordinates
  - 100% of ferry/cruise `waterRoutes` vertices strictly inside water_mask.png & land_clip.png
  - 0 NaN or zero-length segments
"""

from __future__ import annotations

import json
import math
import statistics
import sys
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
PROJ_PATH = ROOT / "data" / "osm_projected.json"
CLIP_PATH = ROOT / "assets" / "plates" / "land_clip.png"
WATER_PATH = ROOT / "assets" / "plates" / "water_mask.png"
OUT_PATH = ROOT / "data" / "traffic_network.json"

# Locked coordinate & canvas contract matching osm_project.py 1:1
LAT0 = 23.1100
LON0 = 113.2355
M_PER_DEG_LAT = 110751.0
M_PER_DEG_LON = 111320.0 * math.cos(math.radians(LAT0))
ISO_U = 0.45
ORIGIN_X = -896.0
ORIGIN_Y = -576.0
CANVAS_W = 1792
CANVAS_H = 1152


def world_to_meters(wx: float, wy: float) -> tuple[float, float]:
    u = 0.5 * (wx + 2.0 * wy)
    v = 0.5 * (2.0 * wy - wx)
    return u / ISO_U, v / ISO_U


def meters_to_world(em: float, sm: float) -> tuple[float, float]:
    u = em * ISO_U
    v = sm * ISO_U
    return u - v, 0.5 * (u + v)


def latlon_to_world(lat: float, lon: float) -> tuple[float, float]:
    em = (lon - LON0) * M_PER_DEG_LON
    sm = (LAT0 - lat) * M_PER_DEG_LAT
    return meters_to_world(em, sm)


def world_to_canvas_int(wx: float, wy: float) -> tuple[int, int]:
    return int(round(wx - ORIGIN_X)), int(round(wy - ORIGIN_Y))


def r1(v: float) -> float:
    return round(float(v), 1)


class MaskChecker:
    def __init__(self, clip_path: Path, water_path: Path) -> None:
        self.clip = Image.open(clip_path).convert("RGBA")
        self.water = Image.open(water_path).convert("RGBA")
        self.w, self.h = self.clip.size
        self.clip_px = self.clip.load()
        self.water_px = self.water.load()

    def in_island(self, wx: float, wy: float, margin: int = 2) -> bool:
        cx, cy = world_to_canvas_int(wx, wy)
        if cx < margin or cx >= self.w - margin or cy < margin or cy >= self.h - margin:
            return False
        for dx in (-margin, 0, margin):
            for dy in (-margin, 0, margin):
                if self.clip_px[cx + dx, cy + dy][3] < 128:
                    return False
        return True

    def in_water(self, wx: float, wy: float, pad: int = 0) -> bool:
        cx, cy = world_to_canvas_int(wx, wy)
        if cx < 0 or cx >= self.w or cy < 0 or cy >= self.h:
            return False
        if pad <= 0:
            return self.water_px[cx, cy][3] >= 128
        for dx in range(-pad, pad + 1):
            for dy in range(-pad, pad + 1):
                nx, ny = cx + dx, cy + dy
                if 0 <= nx < self.w and 0 <= ny < self.h:
                    if self.water_px[nx, ny][3] >= 128:
                        return True
        return False

    def all_water(self, wx: float, wy: float, pad: int = 1) -> bool:
        cx, cy = world_to_canvas_int(wx, wy)
        if cx < pad or cx >= self.w - pad or cy < pad or cy >= self.h - pad:
            return False
        for dx in range(-pad, pad + 1):
            for dy in range(-pad, pad + 1):
                if self.water_px[cx + dx, cy + dy][3] < 128:
                    return False
        return True


def polyline_length(pts: list[tuple[float, float]]) -> float:
    return sum(math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1]) for i in range(len(pts) - 1))


def cumulative_dists(pts: list[tuple[float, float]]) -> list[float]:
    dists = [0.0]
    for i in range(1, len(pts)):
        dists.append(dists[-1] + math.hypot(pts[i][0] - pts[i - 1][0], pts[i][1] - pts[i - 1][1]))
    return dists


def smooth_open_polyline(pts: list[tuple[float, float]], iters: int = 1) -> list[tuple[float, float]]:
    cur = list(pts)
    for _ in range(iters):
        if len(cur) < 3:
            break
        nxt = [cur[0]]
        for i in range(len(cur) - 1):
            x0, y0 = cur[i]
            x1, y1 = cur[i + 1]
            nxt.append((0.75 * x0 + 0.25 * x1, 0.75 * y0 + 0.25 * y1))
            nxt.append((0.25 * x0 + 0.75 * x1, 0.25 * y0 + 0.75 * y1))
        nxt.append(cur[-1])
        cur = nxt
    return cur


def resample_polyline(pts: list[tuple[float, float]], step_px: float = 12.0) -> list[tuple[float, float]]:
    if len(pts) < 2:
        return pts
    out = [pts[0]]
    acc = 0.0
    for i in range(len(pts) - 1):
        x0, y0 = pts[i]
        x1, y1 = pts[i + 1]
        seg = math.hypot(x1 - x0, y1 - y0)
        if seg < 1e-4:
            continue
        t = (step_px - acc) / seg if acc > 0 else step_px / seg
        while t < 1.0:
            out.append((x0 + (x1 - x0) * t, y0 + (y1 - y0) * t))
            t += step_px / seg
        acc = (1.0 - (t - step_px / seg)) * seg
    if math.hypot(out[-1][0] - pts[-1][0], out[-1][1] - pts[-1][1]) > 2.5:
        out.append(pts[-1])
    else:
        out[-1] = pts[-1]
    return out


def offset_rhd(pts: list[tuple[float, float]], offset_px: float) -> list[tuple[float, float]]:
    """Offset polyline to the RIGHT-hand side of travel in screen coords (+x right, +y down)."""
    n = len(pts)
    if n < 2:
        return pts
    out: list[tuple[float, float]] = []
    for i in range(n):
        if i == 0:
            dx, dy = pts[1][0] - pts[0][0], pts[1][1] - pts[0][1]
        elif i == n - 1:
            dx, dy = pts[-1][0] - pts[-2][0], pts[-1][1] - pts[-2][1]
        else:
            dx, dy = pts[i + 1][0] - pts[i - 1][0], pts[i + 1][1] - pts[i - 1][1]
        ln = math.hypot(dx, dy)
        if ln < 1e-6:
            out.append(pts[i])
            continue
        nx, ny = -dy / ln, dx / ln
        out.append((pts[i][0] + nx * offset_px, pts[i][1] + ny * offset_px))
    return out


def filter_valid_subpaths(
    pts: list[tuple[float, float]],
    masks: MaskChecker,
    allow_water: bool = False,
    water_pad: int = 1,
    min_len_px: float = 40.0,
) -> list[list[tuple[float, float]]]:
    subpaths: list[list[tuple[float, float]]] = []
    cur: list[tuple[float, float]] = []

    def pt_ok(wx: float, wy: float) -> bool:
        if not masks.in_island(wx, wy, margin=2):
            return False
        if not allow_water and masks.in_water(wx, wy, pad=water_pad):
            return False
        return True

    for p in pts:
        if pt_ok(p[0], p[1]):
            if cur:
                mx, my = 0.5 * (cur[-1][0] + p[0]), 0.5 * (cur[-1][1] + p[1])
                if not pt_ok(mx, my):
                    if len(cur) >= 2 and polyline_length(cur) >= min_len_px:
                        subpaths.append(cur)
                    cur = [p]
                    continue
            cur.append(p)
        else:
            if len(cur) >= 2 and polyline_length(cur) >= min_len_px:
                subpaths.append(cur)
            cur = []
    if len(cur) >= 2 and polyline_length(cur) >= min_len_px:
        subpaths.append(cur)
    return subpaths


def extract_arterial_centerline(
    roads: list[dict],
    name_keywords: list[str],
    axis: str,  # "EW" (bin along east_m) or "NS" (bin along south_m)
    range_primary: tuple[float, float],
    range_perp: tuple[float, float],
    bin_m: float = 42.0,
    allow_bridge: bool = False,
) -> list[tuple[float, float]]:
    samples: list[tuple[float, float]] = []
    for rd in roads:
        name = rd.get("name", "")
        if not any(k in name for k in name_keywords):
            continue
        if rd.get("isTunnel") or "隧道" in name:
            continue
        if not allow_bridge and rd.get("isBridge"):
            continue
        pts = rd.get("points", [])
        for i in range(len(pts) - 1):
            x0, y0 = pts[i]
            x1, y1 = pts[i + 1]
            seg = math.hypot(x1 - x0, y1 - y0)
            steps = max(1, int(math.ceil(seg / 5.0)))
            for k in range(steps + 1):
                f = k / steps
                wx = x0 + (x1 - x0) * f
                wy = y0 + (y1 - y0) * f
                em, sm = world_to_meters(wx, wy)
                prim, perp = (em, sm) if axis == "EW" else (sm, em)
                if range_primary[0] <= prim <= range_primary[1] and range_perp[0] <= perp <= range_perp[1]:
                    samples.append((prim, perp))

    if len(samples) < 4:
        return []

    buckets: dict[int, list[float]] = {}
    for prim, perp in samples:
        b = int(math.floor(prim / bin_m))
        buckets.setdefault(b, []).append(perp)

    pts_w: list[tuple[float, float]] = []
    for b in sorted(buckets.keys()):
        med_perp = statistics.median(buckets[b])
        mid_prim = (b + 0.5) * bin_m
        em, sm = (mid_prim, med_perp) if axis == "EW" else (med_perp, mid_prim)
        pts_w.append(meters_to_world(em, sm))

    if len(pts_w) >= 3:
        pts_w = smooth_open_polyline(pts_w, iters=1)
    return resample_polyline(pts_w, step_px=12.0)


def stitch_way_ids(roads_by_id: dict[str, dict], way_ids: list[str]) -> list[tuple[float, float]]:
    """Concatenate ordered OSM ways from osm_projected.json without duplicate seam vertices."""
    pts: list[tuple[float, float]] = []
    for wid in way_ids:
        rd = roads_by_id.get(wid)
        if not rd:
            continue
        wpts = [(float(x), float(y)) for x, y in rd["points"]]
        if not wpts:
            continue
        if not pts:
            pts.extend(wpts)
        else:
            if math.hypot(pts[-1][0] - wpts[0][0], pts[-1][1] - wpts[0][1]) < 4.0:
                pts.extend(wpts[1:])
            elif math.hypot(pts[-1][0] - wpts[-1][0], pts[-1][1] - wpts[-1][1]) < 4.0:
                pts.extend(list(reversed(wpts))[1:])
            else:
                pts.extend(wpts)
    return pts


def build_zhujiang_tunnel_lanes(proj: dict, masks: MaskChecker) -> list[dict]:
    """
    Build two exact directed right-hand-drive lanes for Zhujiang Tunnel (珠江隧道)
    strictly following real painted OSM Huangsha Ave (north) and Huadi Ave North / Fangcun Ave (south),
    staying continuously underground (`inTunnelPerVertex = True`) portal-to-portal from
    `huangsha_tunnel_portal` (16.4, -86.5) to `fangcun_tunnel_portal` (-534.3, 66.3)!
    """
    roads_by_id = {r["id"]: r for r in proj["roads"]}
    hero_by_id = {h["id"]: h for h in proj["heroLandmarks"]}
    h_north = tuple(float(v) for v in hero_by_id["huangsha_tunnel_portal"]["world"])
    h_south = tuple(float(v) for v in hero_by_id["fangcun_tunnel_portal"]["world"])

    # Southbound (North Huangsha Ave -> huangsha_tunnel_portal -> underwater -> fangcun_tunnel_portal -> SW Huadi Ave North)
    sb_north = stitch_way_ids(
        roads_by_id,
        [
            "osm_way_447829307",
            "osm_way_438172014",
            "osm_way_446759894",
            "osm_way_440601514",
            "osm_way_1442419568",
            "osm_way_437796981",
        ],
    )
    # Trim north approach right at huangsha_tunnel_portal (y <= h_north[1]) so no red V-loop peeks south of portal!
    sb_north = [p for p in sb_north if p[1] <= h_north[1] + 2.0]
    sb_under = [(float(x), float(y)) for x, y in roads_by_id["osm_way_180567039"]["points"]]
    # Trim underwater start to stay cleanly south of north portal, then continue underground through Fangcun approach to south portal
    sb_fangcun = stitch_way_ids(
        roads_by_id,
        [
            "osm_way_437734647",
            "osm_way_451369216",
            "osm_way_446346508",
        ],
    )
    sb_raw = sb_north + [h_north] + sb_under[1:] + sb_fangcun[1:]

    # Northbound (SW Huadi Ave North -> fangcun_tunnel_portal -> underwater -> huangsha_tunnel_portal -> North Huangsha Ave)
    nb_fangcun = stitch_way_ids(
        roads_by_id,
        [
            "osm_way_451357796",
            "osm_way_445136099",
            "osm_way_496826349",
            "osm_way_446355529",
            "osm_way_646847767",
        ],
    )
    nb_under = [(float(x), float(y)) for x, y in roads_by_id["osm_way_397260275"]["points"]]
    nb_north_exit = [(float(x), float(y)) for x, y in roads_by_id["osm_way_222969347"]["points"]]
    nb_north_exit = [p for p in nb_north_exit if p[1] <= h_north[1] + 2.0]
    nb_north_ave = stitch_way_ids(
        roads_by_id,
        [
            "osm_way_437735767",
            "osm_way_440603855",
            "osm_way_440603857",
            "osm_way_441572714",
            "osm_way_442751301",
            "osm_way_441573791",
        ],
    )
    nb_raw = nb_fangcun + nb_under[1:-1] + [h_north] + nb_north_exit + nb_north_ave[1:]

    lanes: list[dict] = []
    for lane_id, direction, raw_pts, entry_pid, exit_pid, p_in_portal, p_out_portal in (
        (
            "zhujiang_tunnel_sb",
            1,
            sb_raw,
            "huangsha_tunnel_portal",
            "fangcun_tunnel_portal",
            h_north,
            h_south,
        ),
        (
            "zhujiang_tunnel_nb",
            -1,
            nb_raw,
            "fangcun_tunnel_portal",
            "huangsha_tunnel_portal",
            h_south,
            h_north,
        ),
    ):
        trimmed = [p for p in resample_polyline(raw_pts, step_px=10.0) if masks.in_island(p[0], p[1], margin=3)]
        dists = cumulative_dists(trimmed)

        # Lock tunnel entry & exit strictly to the two hero portal landmarks (portal-to-portal!)
        entry_idx = min(range(len(trimmed)), key=lambda i: math.hypot(trimmed[i][0] - p_in_portal[0], trimmed[i][1] - p_in_portal[1]))
        exit_idx = min(range(len(trimmed)), key=lambda i: math.hypot(trimmed[i][0] - p_out_portal[0], trimmed[i][1] - p_out_portal[1]))
        if exit_idx < entry_idx:
            entry_idx, exit_idx = exit_idx, entry_idx

        # Also guarantee 100% of water-crossing vertices stay strictly inside [entry_idx, exit_idx]
        for i, (wx, wy) in enumerate(trimmed):
            if masks.in_water(wx, wy, pad=2):
                entry_idx = min(entry_idx, max(0, i - 1))
                exit_idx = max(exit_idx, min(len(trimmed) - 1, i + 1))

        in_tunnel = [entry_idx <= i <= exit_idx for i in range(len(trimmed))]
        elevs = [-6.0 if flag else 0.0 for flag in in_tunnel]

        entry_dist = r1(dists[entry_idx])
        exit_dist = r1(dists[exit_idx])
        entry_pt = [r1(trimmed[entry_idx][0]), r1(trimmed[entry_idx][1])]
        exit_pt = [r1(trimmed[exit_idx][0]), r1(trimmed[exit_idx][1])]

        lanes.append({
            "id": lane_id,
            "roadId": "zhujiang_tunnel",
            "nameZh": "珠江隧道（往芳村）" if direction == 1 else "珠江隧道（往黄沙）",
            "nameEn": "Zhujiang Tunnel Southbound" if direction == 1 else "Zhujiang Tunnel Northbound",
            "class": "expressway",
            "dir": direction,
            "isBridge": False,
            "hasTunnel": True,
            "reflectInWater": False,
            "speedScale": 1.20,
            "densityWeight": 1.75,
            "deckElevationPx": 0.0,
            "lengthPx": r1(dists[-1]),
            "points": [[r1(x), r1(y)] for x, y in trimmed],
            "elevPx": elevs,
            "sortYPerVertex": [r1(y) for _, y in trimmed],
            "inTunnelPerVertex": in_tunnel,
            "tunnelSegments": [
                {
                    "nameZh": "珠江隧道水下段",
                    "entryPortalId": entry_pid,
                    "exitPortalId": exit_pid,
                    "entryIdx": entry_idx,
                    "exitIdx": exit_idx,
                    "entryDistPx": entry_dist,
                    "exitDistPx": exit_dist,
                    "entryWorld": entry_pt,
                    "exitWorld": exit_pt,
                }
            ],
            "portalMarkers": {
                "entry": {"id": entry_pid, "world": entry_pt, "distPx": entry_dist},
                "exit": {"id": exit_pid, "world": exit_pt, "distPx": exit_dist},
            },
        })

    return lanes


def build_inner_ring_viaduct_lanes(proj: dict, masks: MaskChecker) -> list[dict]:
    """
    Build the sweeping L-curved Guangzhou Inner Ring Road Viaduct (内环路高架) from exact OSM ways:
    North Huangsha Ave viaduct -> curves SE onto Liuersan Rd elevated deck -> Renmin Bridge interchange.
    """
    roads_by_id = {r["id"]: r for r in proj["roads"]}
    # Forward (A-line outer ring: NW Huangsha -> SE Liuersan -> Renmin Bridge interchange)
    fwd_ids = ["osm_way_180901227", "osm_way_180901205", "osm_way_180567041", "osm_way_535189634", "osm_way_40096333"]
    # Reverse (B-line inner ring: Renmin Bridge interchange -> NW Liuersan -> North Huangsha)
    rev_ids = ["osm_way_180901235", "osm_way_180901224", "osm_way_705046688", "osm_way_180567035", "osm_way_180567034"]

    out: list[dict] = []
    for suffix, direction, wid_list in (("fwd", 1, fwd_ids), ("rev", -1, rev_ids)):
        pts_raw: list[tuple[float, float]] = []
        for wid in wid_list:
            rd = roads_by_id.get(wid)
            if not rd:
                continue
            wpts = [(float(x), float(y)) for x, y in rd["points"]]
            if not pts_raw:
                pts_raw.extend(wpts)
            else:
                # Append avoiding duplicate seam vertex
                if math.hypot(pts_raw[-1][0] - wpts[0][0], pts_raw[-1][1] - wpts[0][1]) < 3.0:
                    pts_raw.extend(wpts[1:])
                else:
                    pts_raw.extend(wpts)
        dense = resample_polyline(smooth_open_polyline(pts_raw, iters=1), step_px=12.0)
        subs = filter_valid_subpaths(dense, masks, allow_water=False, water_pad=0, min_len_px=120.0)
        if not subs:
            continue
        seg_pts = max(subs, key=polyline_length)
        elev_const = 6.5
        out.append({
            "id": f"inner_ring_viaduct_{suffix}",
            "roadId": "inner_ring_viaduct",
            "nameZh": "内环路高架",
            "nameEn": "Inner Ring Road Viaduct",
            "class": "expressway",
            "dir": direction,
            "isBridge": False,
            "hasTunnel": False,
            "isViaduct": True,
            "reflectInWater": True,
            "speedScale": 1.30,
            "densityWeight": 1.65,
            "deckElevationPx": elev_const,
            "lengthPx": r1(polyline_length(seg_pts)),
            "points": [[r1(x), r1(y)] for x, y in seg_pts],
            "elevPx": [elev_const] * len(seg_pts),
            "sortYPerVertex": [r1(y + 4.0) for _, y in seg_pts],
        })
    return out


def build_haizhu_south_lanes(proj: dict, masks: MaskChecker) -> list[dict]:
    """Build exact painted-road lanes along Haizhu South Bank (滨江西路 & 同福西路) without off-road zigzags."""
    roads_by_id = {r["id"]: r for r in proj["roads"]}
    specs = [
        (
            "binjiang_west_rd",
            "滨江西路",
            "Binjiang West Road",
            ["osm_way_448917632", "osm_way_449546094", "osm_way_449549700"],
            True,
        ),
        (
            "tongfu_west_rd",
            "同福西路",
            "Tongfu West Road",
            ["osm_way_672658326", "osm_way_442615642", "osm_way_357120662", "osm_way_183157361"],
            False,
        ),
    ]
    out: list[dict] = []
    # Tongfu's first way is digitised westbound. Joining it end-to-start
    # without reversing it created a 290 px shortcut through the south bank.
    first = "osm_way_672658326"
    roads_by_id[first] = {**roads_by_id[first], "points": roads_by_id[first]["points"][::-1]}
    for road_id, name_zh, name_en, wids, reflect in specs:
        center = resample_polyline(stitch_way_ids(roads_by_id, wids), step_px=8.0)
        if road_id == "binjiang_west_rd":
            center.reverse()
        for direction, suffix in ((1, "fwd"), (-1, "rev")):
            ordered = center if direction == 1 else list(reversed(center))
            shifted = offset_rhd(ordered, 1.4)
            subs = filter_valid_subpaths(shifted, masks, allow_water=False, water_pad=1, min_len_px=55.0)
            if not subs:
                continue
            seg_pts = max(subs, key=polyline_length)
            out.append({
                "id": f"{road_id}_{suffix}",
                "roadId": road_id,
                "nameZh": name_zh,
                "nameEn": name_en,
                "class": "street",
                "dir": direction,
                "isBridge": False,
                "hasTunnel": False,
                "isViaduct": False,
                "reflectInWater": reflect,
                "speedScale": 0.90,
                "densityWeight": 1.05,
                "deckElevationPx": 0.0,
                "lengthPx": r1(polyline_length(seg_pts)),
                "points": [[r1(x), r1(y)] for x, y in seg_pts],
                "elevPx": [0.0] * len(seg_pts),
                "sortYPerVertex": [r1(y) for _, y in seg_pts],
            })
    return out


def build_renmin_bridge_lanes(proj: dict, masks: MaskChecker) -> list[dict]:
    """Build exact elevated dual-direction RHD lanes for Renmin Bridge (人民桥) across Pearl River."""
    roads_by_id = {r["id"]: r for r in proj["roads"]}
    hero_by_id = {h["id"]: h for h in proj["heroLandmarks"]}
    rb_sort = float(hero_by_id["renmin_bridge"]["sortY"])

    # Southbound: way 440503147 -> 440503148 (North abutment -> South bank)
    sb_raw = (
        [(float(x), float(y)) for x, y in roads_by_id["osm_way_440503147"]["points"]]
        + [(float(x), float(y)) for x, y in roads_by_id["osm_way_440503148"]["points"][1:]]
    )
    # Northbound: way 253145646 -> 244792481 (South bank -> North abutment)
    nb_raw = (
        [(float(x), float(y)) for x, y in roads_by_id["osm_way_253145646"]["points"]]
        + [(float(x), float(y)) for x, y in roads_by_id["osm_way_244792481"]["points"][1:]]
    )

    out: list[dict] = []
    for suffix, direction, raw_pts in (("sb", 1, sb_raw), ("nb", -1, nb_raw)):
        pts = [p for p in resample_polyline(raw_pts, step_px=10.0) if masks.in_island(p[0], p[1], margin=3)]
        n = len(pts)
        elevs = [r1(3.5 + 8.5 * math.sin(math.pi * i / max(1, n - 1))) for i in range(n)]
        out.append({
            "id": f"renmin_bridge_{suffix}",
            "roadId": "renmin_bridge",
            "nameZh": "人民桥",
            "nameEn": "Renmin Bridge",
            "class": "bridge",
            "dir": direction,
            "isBridge": True,
            "hasTunnel": False,
            "reflectInWater": True,
            "speedScale": 1.15,
            "densityWeight": 1.55,
            "deckElevationPx": r1(max(elevs)),
            "sortY": r1(rb_sort + 4.0),
            "lengthPx": r1(polyline_length(pts)),
            "points": [[r1(x), r1(y)] for x, y in pts],
            "elevPx": elevs,
            "sortYPerVertex": [r1(max(rb_sort + 4.0, y)) for _, y in pts],
        })
    return out


def enning_centerline() -> list[tuple[float, float]]:
    """Fit OSM 520784958 / 441572713 between the enlarged plinths and the west shopfronts."""
    return smooth_open_polyline([
        (206, -298), (203, -288), (203, -279), (205, -267), (207, -244),
        (207, -242), (211, -232), (221, -221), (239, -205), (258, -189),
        (279, -173), (289, -165), (301, -157.1), (323.6, -144.2), (343.6, -133.8),
    ])


def build_baietan_south_lanes(roads: list[dict]) -> list[dict]:
    """Follow the two OSM carriageways through the covered links without averaging across portals."""
    ways = {r["id"]: r for r in roads if r["name"] == "白鹅潭南路"}
    # Each direction has two building passages at MixC. The tiny courtyard
    # between them lies within the model podium, so keep it covered too.
    routes = [
        (1, "fwd", [1461645289, 1565576267, 1565576264, 1565576263, 1565576260,
                     1461645290, 1306306892, 1498618065, 1306306895, 1503462286, 1306306890]),
        (-1, "rev", [1306306891, 1503462287, 1306306896, 1306306893, 1351494332,
                      1565576261, 1565576262, 1565576265, 1565576266, 1380202067]),
    ]
    lanes = []
    for direction, suffix, ids in routes:
        pts, spans = [], {}
        for wid in ids:
            way = ways[f"osm_way_{wid}"]
            vertices = way["points"]
            if pts and pts[-1] != vertices[0]:
                raise ValueError(f"Disconnect before Baietan South Road way {wid}")
            start = max(0, len(pts) - 1)
            pts.extend(vertices[1:] if pts else vertices)
            if way["isTunnel"]:
                label = "万象城楼下通道" if way["tunnelType"] == "building_passage" else "艺术中心下穿段"
                spans.setdefault(label, [start, None])[1] = len(pts) - 1
        if len(spans) != 2:
            raise ValueError("Both the MixC passages and the Arts Centre tunnel must be mapped")
        # Ease the bend inland at the ferry quay. Both lanes share the same
        # displacement so the return bus and its long-exposure halo clear the tip.
        for i, (x, y) in enumerate(pts):
            if 239 < y < 273:
                inset = 1.9 * min(1.0, (y - 239) / 10, (273 - y) / 10)
                pts[i] = [r1(x - inset), r1(y + inset)]
        # The scale-model podium overhangs the southern portal. Extend the
        # visual cover along the OSM tangent, leaving both survey nodes intact.
        a, b = spans["万象城楼下通道"]
        edge, outside = (b, b + 1) if direction > 0 else (a, a - 1)
        f = 13.0 / math.dist(pts[edge], pts[outside])
        if f >= 1:
            raise ValueError("MixC portal approach too short for its podium")
        apron = [r1(u + f * (v - u)) for u, v in zip(pts[edge], pts[outside])]
        i = max(edge, outside)
        pts.insert(i, apron)
        for label, (start, end) in spans.items():
            spans[label] = [start + (start >= i), end + (end >= i)]
        spans["万象城楼下通道"][1 if direction > 0 else 0] = i
        dists = cumulative_dists(pts)
        segments = [
            {"nameZh": label, "entryIdx": a, "exitIdx": b,
             "entryDistPx": r1(dists[a]), "exitDistPx": r1(dists[b]),
             "entryWorld": pts[a], "exitWorld": pts[b]}
            for label, (a, b) in spans.items()
        ]
        lanes.append({
            "id": f"baietan_south_rd_{suffix}", "roadId": "baietan_south_rd",
            "nameZh": "白鹅潭南路", "nameEn": "Baietan South Road",
            "class": "avenue", "dir": direction, "isBridge": False, "hasTunnel": True,
            "reflectInWater": False, "speedScale": 0.95, "densityWeight": 1.20,
            "deckElevationPx": 0.0, "lengthPx": r1(dists[-1]), "points": pts,
            "elevPx": [0.0] * len(pts), "sortYPerVertex": [y for _, y in pts],
            "inTunnelPerVertex": [any(a <= i <= b for a, b in spans.values()) for i in range(len(pts))],
            "tunnelSegments": segments,
        })
    return lanes


def build_pedestrian_paths(proj: dict, masks: MaskChecker) -> list[dict]:
    """Build 12 authentic Liwan pedestrian walkways: Shamian, Enning/Yongqingfang, Moon Bridge, Baietan waterfront, Huangsha."""
    hero_by_id = {h["id"]: h for h in proj["heroLandmarks"]}
    specs = [
        # 1. Shamian Central Avenue (banyan-shaded heritage stroll)
        {
            "id": "ped_shamian_central_ave",
            "nameZh": "沙面大街古榕中轴步道",
            "nameEn": "Shamian Central Avenue Banyan Walk",
            "zone": "shamian_island",
            "isBridge": False,
            "closed": False,
            "densityWeight": 1.85,
            "ptsWorld": [
                (1, 2), (41, 23), (93, 50), (138, 74), (183, 98),
                (223, 119), (273, 146), (339, 181), (352, 189),
            ],
        },
        # 2. Shamian South Waterfront & Park Promenade (past White Swan Hotel & Shamian Park)
        {
            "id": "ped_shamian_south_promenade",
            "nameZh": "沙面南岸白鹅潭滨江步道",
            "nameEn": "Shamian South Waterfront Promenade",
            "zone": "shamian_island",
            "isBridge": False,
            "closed": False,
            "densityWeight": 1.65,
            "ptsWorld": [
                (-24, 31), (-19, 43), (-11, 51), (8, 50), (23, 53),
                (44, 66), (66, 78), (77, 94), (89, 113), (117, 134),
                (149, 151), (175, 165), (205, 179), (232, 191), (265, 202),
                (285, 207), (302, 213),
            ],
        },
        # 3. Shamian East Bridge crossing Shajichong (bridge!)
        {
            "id": "ped_shamian_east_bridge",
            "nameZh": "沙面东桥过涌步道",
            "nameEn": "Shamian East Bridge Crossing",
            "zone": "shamian_island",
            "isBridge": True,
            "closed": False,
            "densityWeight": 1.30,
            "elevPeak": 3.5,
            "ptsGeo": [
                (23.10972, 113.24355),
                (23.10975, 113.24405),
                (23.10980, 113.24455),
            ],
        },
        # 4. Shamian West / North Bridge crossing Shajichong toward Huangsha & Link Plaza (bridge!)
        {
            "id": "ped_shamian_north_bridge",
            "nameZh": "沙面北桥—黄沙过涌步道",
            "nameEn": "Shamian North Bridge Crossing",
            "zone": "shamian_island",
            "isBridge": True,
            "closed": False,
            "densityWeight": 1.45,
            "elevPeak": 3.5,
            "ptsGeo": [
                (23.11055, 113.23952),
                (23.11100, 113.23955),
                (23.11145, 113.23958),
            ],
        },
        # 5. Front pavement, following the same kerb as the two directed lanes.
        {
            "id": "ped_enning_qilou_walk",
            "nameZh": "恩宁路骑楼步行长廊",
            "nameEn": "Enning Road Qilou Arcade Walk",
            "zone": "old_xiguan",
            "isBridge": False,
            "closed": False,
            "densityWeight": 1.95,
            "ptsWorld": offset_rhd(enning_centerline()[1:-4], -6.4),
        },
        # 6. Yongqingfang -> Bruce Lee House -> Cantonese Opera Museum South Promenade
        {
            "id": "ped_yongqingfang_walk",
            "nameZh": "永庆坊—李小龙祖居—粤剧博物馆步道",
            "nameEn": "Yongqingfang & Bruce Lee Alley Walk",
            "zone": "old_xiguan",
            "isBridge": False,
            "closed": False,
            "densityWeight": 1.90,
            "ptsWorld": [
                (212, -267), (224, -267), (235, -266), (246, -263),
                (258, -256), (266, -248), (269, -244),
            ],
        },
        # 7. Moon Bridge (叠月桥 / 月亮桥) crossing Lizhiwan Canal (bridge!)
        {
            "id": "ped_moon_bridge_walk",
            "nameZh": "叠月桥（月亮桥）跨荔枝湾涌步道",
            "nameEn": "Moon Bridge Arch Crossing",
            "zone": "old_xiguan",
            "isBridge": True,
            "closed": False,
            "densityWeight": 1.75,
            "elevPeak": 7.5,
            "sortYOverride": float(hero_by_id["moon_bridge"]["sortY"]) + 3.0,
            "ptsWorld": [
                (310, -273), (320, -273), (336, -273),
            ],
        },
        # 8. Baietan Fangcun Waterfront Promenade (MixC -> Huadi Park -> GBA Art Center -> Art Center Pier)
        {
            "id": "ped_baietan_waterfront",
            "nameZh": "白鹅潭芳村滨江长廊",
            "nameEn": "Baietan Fangcun Waterfront Promenade",
            "zone": "fangcun_baietan",
            "isBridge": False,
            "closed": False,
            "densityWeight": 1.80,
            "ptsWorld": [
                (-410, -28), (-398, -9), (-389, 8), (-379, 27), (-374, 39),
                (-360, 53), (-340, 72), (-331, 88), (-326, 95), (-326, 123),
                (-323, 130), (-310, 147), (-310, 154), (-305, 163), (-302, 172),
                (-302, 181), (-306, 190), (-311, 212), (-317, 234), (-316, 240),
            ],
        },
        # 9. Xinyi Club Waterfront Walk (Art Center Pier -> Xinyi Club)
        {
            "id": "ped_xinyi_waterfront",
            "nameZh": "信义会馆滨江步道",
            "nameEn": "Xinyi Club Riverside Walk",
            "zone": "fangcun_baietan",
            "isBridge": False,
            "closed": False,
            "densityWeight": 1.25,
            "ptsWorld": [
                (-331, 246), (-343, 250), (-355, 256), (-368, 260),
                (-383, 256), (-402, 253), (-424, 263), (-441, 272),
            ],
        },
        # 10. Huangsha Shajichong North Promenade (Link Plaza <-> Huangsha Hub)
        {
            "id": "ped_huangsha_promenade",
            "nameZh": "黄沙沙基涌北岸步道",
            "nameEn": "Huangsha Shajichong North Promenade",
            "zone": "huangsha_hub",
            "isBridge": False,
            "closed": False,
            "densityWeight": 1.45,
            "ptsGeo": [
                (23.11215, 113.23495),
                (23.11175, 113.23685),
                (23.11155, 113.23885),
                (23.11145, 113.24120),
                (23.11125, 113.24320),
            ],
        },
        # 11. Yanjiang West Road Customs & Nanfang Waterfront Promenade
        {
            "id": "ped_yanjiang_customs_walk",
            "nameZh": "沿江西路粤海关—南方大厦滨江步道",
            "nameEn": "Canton Customs & Nanfang Waterfront Walk",
            "zone": "east_edge",
            "isBridge": False,
            "closed": False,
            "densityWeight": 1.40,
            "ptsWorld": [
                (424, 244), (446, 249), (466, 254), (489, 259), (511, 265),
                (535, 270), (554, 274), (578, 279), (603, 284), (629, 290),
                (658, 296), (686, 302),
            ],
        },
        # 12. Guangzhou Railway Museum Historic Track Walk
        {
            "id": "ped_railway_museum_walk",
            "nameZh": "广州铁路博物馆铁轨公园步道",
            "nameEn": "Guangzhou Railway Museum Track Walk",
            "zone": "huangsha_hub",
            "isBridge": False,
            "closed": False,
            "densityWeight": 1.15,
            "ptsWorld": [
                (-266, -320), (-268, -315), (-263, -310), (-250, -301),
                (-230, -291), (-213, -282), (-196, -274),
            ],
        },
    ]

    out: list[dict] = []
    for sp in specs:
        raw_w = list(sp["ptsWorld"]) if "ptsWorld" in sp else [latlon_to_world(la, lo) for la, lo in sp["ptsGeo"]]
        # Keep designed corners, especially those at building and quay edges.
        dense = raw_w if "ptsWorld" in sp else resample_polyline(raw_w, step_px=10.0)
        is_br = bool(sp["isBridge"])
        if is_br:
            best = [p for p in dense if masks.in_island(p[0], p[1], margin=2)]
            peak = float(sp.get("elevPeak", 3.5))
            n = len(best)
            elevs = [r1(peak * math.sin(math.pi * i / max(1, n - 1))) for i in range(n)]
            sy_override = sp.get("sortYOverride")
            sorts = [r1(sy_override if sy_override is not None else y) for _, y in best]
        else:
            subs = filter_valid_subpaths(dense, masks, allow_water=False, water_pad=0, min_len_px=20.0)
            if not subs:
                print(f"WARN: skipped pedestrian path {sp['id']} (no valid land segment)", file=sys.stderr)
                continue
            best = max(subs, key=polyline_length)
            elevs = [0.0] * len(best)
            sorts = [r1(y) for _, y in best]

        out.append({
            "id": sp["id"],
            "nameZh": sp["nameZh"],
            "nameEn": sp["nameEn"],
            "zone": sp["zone"],
            "isBridge": is_br,
            "closed": bool(sp["closed"]),
            "densityWeight": sp["densityWeight"],
            "lengthPx": r1(polyline_length(best)),
            "points": [[r1(x), r1(y)] for x, y in best],
            "elevPx": elevs,
            "sortYPerVertex": sorts,
        })
    return out


def build_water_routes(masks: MaskChecker) -> list[dict]:
    """
    Build verified open-water ferry & Pearl River night cruise routes:
      1. Water Bus S06 (黄沙码头 <-> 白鹅潭艺术中心码头) bidirectional ferry loop
      2. Pearl River Night Cruise (珠江夜游白鹅潭航线) sweeping through Baietan confluence under Renmin Bridge
    100% of vertices are verified inside water_mask.png & land_clip.png!
    """
    route_specs = [
        # Water Bus S06 Outbound: Huangsha Pier offshore -> Baietan confluence -> Art Center Pier offshore
        {
            "id": "waterbus_s06_outbound",
            "routeId": "waterbus_s06",
            "nameZh": "水上巴士S06（黄沙码头 → 白鹅潭艺术中心码头）",
            "nameEn": "Water Bus S06 (Huangsha Pier to Art Center Pier)",
            "kind": "ferry",
            "dir": 1,
            "speedScale": 0.72,
            "dockStart": "huangsha_pier",
            "dockEnd": "art_center_pier",
            "ptsGeo": [
                (23.10885, 113.23440),
                (23.10785, 113.23455),
                (23.10635, 113.23540),
                (23.10480, 113.23675),
                (23.10335, 113.23785),
                (23.10215, 113.23845),
            ],
        },
        # Water Bus S06 Return: Art Center Pier offshore -> Baietan confluence -> Huangsha Pier offshore
        {
            "id": "waterbus_s06_return",
            "routeId": "waterbus_s06",
            "nameZh": "水上巴士S06（白鹅潭艺术中心码头 → 黄沙码头）",
            "nameEn": "Water Bus S06 (Art Center Pier to Huangsha Pier)",
            "kind": "ferry",
            "dir": -1,
            "speedScale": 0.72,
            "dockStart": "art_center_pier",
            "dockEnd": "huangsha_pier",
            "ptsGeo": [
                (23.10220, 113.23875),
                (23.10360, 113.23830),
                (23.10525, 113.23725),
                (23.10680, 113.23600),
                (23.10815, 113.23495),
                (23.10895, 113.23450),
            ],
        },
        # Pearl River Night Cruise Eastbound: West Channel -> Baietan Center -> South of Shamian -> Under Renmin Bridge -> East
        {
            "id": "pearl_river_cruise_eb",
            "routeId": "pearl_river_night_cruise",
            "nameZh": "珠江夜游白鹅潭航线（东行）",
            "nameEn": "Pearl River Baietan Night Cruise Eastbound",
            "kind": "cruise",
            "dir": 1,
            "speedScale": 0.55,
            "ptsGeo": [
                (23.11280, 113.22480),
                (23.11040, 113.22780),
                (23.10820, 113.23140),
                (23.10665, 113.23560),
                (23.10655, 113.23920),
                (23.10745, 113.24260),
                (23.10825, 113.24520),
                (23.10910, 113.24840),
            ],
        },
        # Pearl River Night Cruise Westbound / South Loop: East -> Under Renmin Bridge -> Baietan -> Back Channel South
        {
            "id": "pearl_river_cruise_wb",
            "routeId": "pearl_river_night_cruise",
            "nameZh": "珠江夜游白鹅潭航线（西行返程）",
            "nameEn": "Pearl River Baietan Night Cruise Westbound",
            "kind": "cruise",
            "dir": -1,
            "speedScale": 0.55,
            "ptsGeo": [
                (23.10945, 113.24820),
                (23.10865, 113.24505),
                (23.10785, 113.24245),
                (23.10715, 113.23910),
                (23.10615, 113.23690),
                (23.10430, 113.23850),
                (23.10180, 113.23980),
                (23.09980, 113.24060),
            ],
        },
    ]

    out: list[dict] = []
    for sp in route_specs:
        raw_w = [latlon_to_world(la, lo) for la, lo in sp["ptsGeo"]]
        dense = resample_polyline(smooth_open_polyline(raw_w, iters=1), step_px=14.0)
        # Keep strictly inside open water_mask & land_clip
        valid = [p for p in dense if masks.in_island(p[0], p[1], margin=3) and masks.all_water(p[0], p[1], pad=1)]
        assert len(valid) >= 3, f"Water route {sp['id']} has insufficient open-water points ({len(valid)})"
        out.append({
            "id": sp["id"],
            "routeId": sp["routeId"],
            "nameZh": sp["nameZh"],
            "nameEn": sp["nameEn"],
            "kind": sp["kind"],
            "dir": sp["dir"],
            "speedScale": sp["speedScale"],
            "dockStart": sp.get("dockStart"),
            "dockEnd": sp.get("dockEnd"),
            "reflectInWater": True,
            "lengthPx": r1(polyline_length(valid)),
            "points": [[r1(x), r1(y)] for x, y in valid],
            "elevPx": [0.0] * len(valid),
            "sortYPerVertex": [r1(y) for _, y in valid],
        })
    return out


def main() -> int:
    proj = json.loads(PROJ_PATH.read_text(encoding="utf-8"))
    masks = MaskChecker(CLIP_PATH, WATER_PATH)
    roads = proj["roads"]

    # Major Liwan surface arterials -> paired bidirectional RHD lanes
    arterial_specs = [
        {
            "roadId": "liuersan_rd",
            "nameZh": "六二三路",
            "nameEn": "Liuersan Road",
            "names": ["六二三路"],
            "axis": "EW",
            "primRange": (-160, 880),
            "perpRange": (-260, -20),
            "class": "avenue",
            "offsetPx": 2.2,
            "speedScale": 1.15,
            "densityWeight": 1.55,
            "reflectInWater": True,
        },
        {
            "roadId": "huangsha_ave",
            "nameZh": "黄沙大道",
            "nameEn": "Huangsha Avenue",
            "names": ["黄沙大道"],
            "axis": "NS",
            "primRange": (-1150, -180),
            "perpRange": (-520, -140),
            "class": "expressway",
            "offsetPx": 2.3,
            "speedScale": 1.15,
            "densityWeight": 1.45,
            "reflectInWater": False,
        },
        {
            "roadId": "yanjiang_west_rd",
            "nameZh": "沿江西路",
            "nameEn": "Yanjiang West Road",
            "names": ["沿江西路"],
            "axis": "EW",
            "primRange": (880, 1480),
            "perpRange": (-220, 140),
            "class": "avenue",
            "offsetPx": 2.0,
            "speedScale": 0.95,
            "densityWeight": 1.30,
            "reflectInWater": True,
        },
        {
            "roadId": "fangcun_ave",
            "nameZh": "芳村大道中",
            "nameEn": "Fangcun Avenue Middle",
            "names": ["芳村大道中", "芳村大道东", "芳村大道"],
            "axis": "EW",
            "primRange": (-920, -180),
            "perpRange": (480, 1080),
            "class": "expressway",
            "offsetPx": 2.3,
            "speedScale": 1.15,
            "densityWeight": 1.45,
            "reflectInWater": False,
        },
        {
            "roadId": "huadi_ave_north",
            "nameZh": "花地大道北",
            "nameEn": "Huadi Avenue North",
            "names": ["花地大道北"],
            "axis": "NS",
            "primRange": (680, 1220),
            "perpRange": (-840, -340),
            "class": "avenue",
            "offsetPx": 2.1,
            "speedScale": 1.05,
            "densityWeight": 1.25,
            "reflectInWater": False,
        },
        {
            "roadId": "enning_rd",
            "nameZh": "恩宁路",
            "nameEn": "Enning Road",
            "names": ["恩宁路"],
            "axis": "EW",
            "primRange": (-520, 180),
            "perpRange": (-920, -520),
            "class": "street",
            "offsetPx": 1.8,
            "speedScale": 0.65,
            "densityWeight": 0.95,
            "reflectInWater": False,
        },
        {
            "roadId": "conggui_rd",
            "nameZh": "丛桂路",
            "nameEn": "Conggui Road",
            "names": ["丛桂路"],
            "axis": "NS",
            "primRange": (-740, -280),
            "perpRange": (-260, 40),
            "class": "street",
            "offsetPx": 1.5,
            "speedScale": 0.78,
            "densityWeight": 0.90,
            "reflectInWater": False,
        },
        {
            "roadId": "duobao_rd",
            "nameZh": "多宝路",
            "nameEn": "Duobao Road",
            "names": ["多宝路"],
            "axis": "EW",
            "primRange": (-840, 180),
            "perpRange": (-1100, -560),
            "class": "street",
            "offsetPx": 1.5,
            "speedScale": 0.75,
            "densityWeight": 0.85,
            "reflectInWater": False,
        },
    ]

    # Separate carriageways cannot be reduced to a median line where the
    # directions split around an island, a tunnel approach, or a city block.
    divided = {
        "huangsha_ave": (
            [1442419568, 437735768, 449924381],
            [437735767, 440603855],
        ),
        "fangcun_ave": (
            [188255514, 1575588666, 448327490, 1571990659, 446936991, 496925828,
             446346509, 445136098, 451357798, 753677193],
            [442069886, 646847761, 446355528, 496826350, 445151205, 1571990660, 446955596],
        ),
    }
    by_id = {r["id"]: r for r in roads}
    road_lanes: list[dict] = []
    for sp in arterial_specs:
        paired = divided.get(sp["roadId"])
        if paired:
            centerline = None
        elif sp["roadId"] == "enning_rd":
            centerline = enning_centerline()
        else:
            centerline = extract_arterial_centerline(
                roads, sp["names"], sp["axis"], sp["primRange"], sp["perpRange"],
                bin_m=42.0, allow_bridge=bool(sp.get("allowBridge", False)),
            )
        if not paired and len(centerline) < 2:
            print(f"WARN: skipped empty arterial {sp['roadId']}", file=sys.stderr)
            continue

        elev_const = float(sp.get("elevConst", 0.0))
        for direction, suffix in ((1, "fwd"), (-1, "rev")):
            if paired:
                ids = paired[0 if direction > 0 else 1]
                raw = stitch_way_ids(by_id, [f"osm_way_{i}" for i in ids])
                shifted = resample_polyline(raw, step_px=6.0)
                if sp["roadId"] == "huangsha_ave":
                    # Use the outside lane beside the Zhujiang Tunnel approach.
                    shifted = offset_rhd(shifted, 3.6)
            else:
                ordered = centerline if direction == 1 else list(reversed(centerline))
                shifted = offset_rhd(ordered, sp["offsetPx"])
            valid_subs = filter_valid_subpaths(
                shifted,
                masks,
                allow_water=False,
                water_pad=1,
                min_len_px=45.0,
            )
            if not valid_subs:
                continue
            seg_pts = max(valid_subs, key=polyline_length)
            road_lanes.append({
                "id": f"{sp['roadId']}_{suffix}",
                "roadId": sp["roadId"],
                "nameZh": sp["nameZh"],
                "nameEn": sp["nameEn"],
                "class": sp["class"],
                "dir": direction,
                "isBridge": False,
                "hasTunnel": False,
                "isViaduct": elev_const > 0.0,
                "reflectInWater": sp["reflectInWater"],
                "speedScale": sp["speedScale"],
                "densityWeight": sp["densityWeight"],
                "deckElevationPx": elev_const,
                "lengthPx": r1(polyline_length(seg_pts)),
                "points": [[r1(x), r1(y)] for x, y in seg_pts],
                "elevPx": [elev_const] * len(seg_pts),
                "sortYPerVertex": [r1(y) for _, y in seg_pts],
            })

    # Add Inner Ring Road Viaduct, Haizhu South Bank exact roads, Zhujiang Tunnel dual underwater lanes, and Renmin Bridge lanes
    viaduct_lanes = build_inner_ring_viaduct_lanes(proj, masks)
    haizhu_lanes = build_haizhu_south_lanes(proj, masks)
    zhujiang_lanes = build_zhujiang_tunnel_lanes(proj, masks)
    bridge_lanes = build_renmin_bridge_lanes(proj, masks)
    road_lanes.extend(build_baietan_south_lanes(roads))
    road_lanes.extend(viaduct_lanes)
    road_lanes.extend(haizhu_lanes)
    road_lanes.extend(zhujiang_lanes)
    tunnel_lanes = [lane for lane in road_lanes if lane["hasTunnel"]]
    road_lanes.extend(bridge_lanes)

    # Add Liwan pedestrian walkways & Baietan water routes (Water Bus S06 + Pearl River Night Cruise)
    ped_paths = build_pedestrian_paths(proj, masks)
    water_routes = build_water_routes(masks)

    # =========================================================================
    # Strict Validation Gate
    # =========================================================================
    water_hits = 0
    outside_hits = 0
    zero_len_segs = 0
    nan_hits = 0
    tunnel_water_leaks = 0
    ferry_land_hits = 0

    for coll_name, coll in (("roadLanes", road_lanes), ("pedestrianPaths", ped_paths)):
        for item in coll:
            pts = item["points"]
            elevs = item["elevPx"]
            sorts = item["sortYPerVertex"]
            in_tun = item.get("inTunnelPerVertex")
            assert len(pts) >= 2, f"{coll_name}:{item['id']} has <2 points"
            assert len(pts) == len(elevs) == len(sorts), f"{coll_name}:{item['id']} array length mismatch"
            is_br = bool(item.get("isBridge"))
            has_tun = bool(item.get("hasTunnel"))
            for i, (wx, wy) in enumerate(pts):
                if math.isnan(wx) or math.isnan(wy) or math.isnan(elevs[i]):
                    nan_hits += 1
                if not is_br and not masks.in_island(wx, wy, margin=1):
                    outside_hits += 1
                if has_tun:
                    if masks.in_water(wx, wy, pad=0) and not (in_tun and in_tun[i]):
                        tunnel_water_leaks += 1
                elif not is_br:
                    if masks.in_water(wx, wy, pad=0):
                        water_hits += 1
                if i > 0:
                    d = math.hypot(wx - pts[i - 1][0], wy - pts[i - 1][1])
                    if d < 0.1:
                        zero_len_segs += 1
                    if not is_br and not has_tun:
                        mx, my = 0.5 * (wx + pts[i - 1][0]), 0.5 * (wy + pts[i - 1][1])
                        if masks.in_water(mx, my, pad=0):
                            water_hits += 1

    for wr in water_routes:
        pts = wr["points"]
        assert len(pts) >= 2, f"waterRoutes:{wr['id']} has <2 points"
        for i, (wx, wy) in enumerate(pts):
            if not masks.in_island(wx, wy, margin=1):
                outside_hits += 1
            if not masks.in_water(wx, wy, pad=0):
                ferry_land_hits += 1
            if i > 0 and math.hypot(wx - pts[i - 1][0], wy - pts[i - 1][1]) < 0.1:
                zero_len_segs += 1

    assert nan_hits == 0, f"NaN hits: {nan_hits}"
    assert zero_len_segs == 0, f"Zero-length segments: {zero_len_segs}"
    assert outside_hits == 0, f"Outside land_clip hits: {outside_hits}"
    assert water_hits == 0, f"Non-bridge/non-tunnel surface water hits: {water_hits}"
    assert tunnel_water_leaks == 0, f"Tunnel water leak hits: {tunnel_water_leaks}"
    assert ferry_land_hits == 0, f"Water route land hits: {ferry_land_hits}"

    total_road_px = round(sum(l["lengthPx"] for l in road_lanes), 1)
    total_ped_px = round(sum(p["lengthPx"] for p in ped_paths), 1)
    total_water_px = round(sum(w["lengthPx"] for w in water_routes), 1)

    output = {
        "version": 1,
        "source": "OpenStreetMap Guangzhou Liwan arterials + Baietan South Road passages + Zhujiang Tunnel underwater portals + Renmin Bridge + Water Bus S06 & Pearl River Night Cruise",
        "canvas": {
            "width": CANVAS_W,
            "height": CANVAS_H,
            "origin": [int(ORIGIN_X), int(ORIGIN_Y)],
        },
        "stats": {
            "roadLaneCount": len(road_lanes),
            "bridgeLaneCount": len(bridge_lanes),
            "tunnelLaneCount": len(tunnel_lanes),
            "totalRoadPx": total_road_px,
            "pedestrianPathCount": len(ped_paths),
            "totalPedestrianPx": total_ped_px,
            "waterRouteCount": len(water_routes),
            "totalWaterRoutePx": total_water_px,
            "validation": {
                "outsideIslandHits": outside_hits,
                "nonBridgeWaterHits": water_hits,
                "tunnelWaterLeaks": tunnel_water_leaks,
                "ferryLandHits": ferry_land_hits,
                "zeroLengthSegs": zero_len_segs,
                "nanHits": nan_hits,
            },
        },
        "roadLanes": road_lanes,
        "pedestrianPaths": ped_paths,
        "waterRoutes": water_routes,
    }

    OUT_PATH.write_text(json.dumps(output, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    print(f"Saved {OUT_PATH} ({OUT_PATH.stat().st_size / 1024:.1f} KB)")
    print(
        f"Road lanes: {len(road_lanes)} (tunnel={len(tunnel_lanes)}, bridge={len(bridge_lanes)}), total={total_road_px}px | "
        f"Ped paths: {len(ped_paths)}, total={total_ped_px}px | "
        f"Water routes: {len(water_routes)}, total={total_water_px}px"
    )
    print(
        f"Validation PASS: outside={outside_hits}, water={water_hits}, "
        f"tunnel_leaks={tunnel_water_leaks}, ferry_land={ferry_land_hits}, zero_len={zero_len_segs}, nan={nan_hits}"
    )
    for l in road_lanes:
        if l["dir"] == 1 or l.get("hasTunnel"):
            extra = ""
            if l.get("hasTunnel"):
                extra = "".join(f" TUNNEL[{ts['entryDistPx']}..{ts['exitDistPx']}px]" for ts in l["tunnelSegments"])
            print(f"  [ROAD  {l['class']:10s}] {l['id']:24s} len={l['lengthPx']:6.1f}px pts={len(l['points']):2d}{extra}")
    for p in ped_paths:
        print(f"  [PED   {p['zone']:16s}] {p['id']:28s} len={p['lengthPx']:6.1f}px pts={len(p['points']):2d} br={p['isBridge']}")
    for w in water_routes:
        print(f"  [WATER {w['kind']:10s}] {w['id']:24s} len={w['lengthPx']:6.1f}px pts={len(w['points']):2d}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
