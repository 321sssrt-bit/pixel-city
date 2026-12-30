#!/usr/bin/env python3
"""
Extract a clean, continuous, right-hand-drive Guangzhou traffic & pedestrian network
from real OpenStreetMap geometry (`osm_projected.json`) + exact bridge deck geometry
(`build_gz_south.lua` / `central_axis.json`) for the 72-hour Day-to-Night Timelapse.

Outputs:
  gz-diorama/data/traffic_network.json

Validation guarantees:
  - 100% of vertices strictly inside `diorama_island_clip.png` (organic city slice)
  - 0 non-bridge road or pedestrian pixels inside `diorama_river_mask.png`
  - 0 NaN or zero-length segments
  - Pixel-exact bridge deck coordinates, `elevPx`, and `sortY` for Guangzhou Bridge,
    Liede Bridge, and Haixin Bridge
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
CA_PATH = ROOT / "data" / "districts" / "central_axis.json"
CLIP_PATH = ROOT / "assets" / "iso" / "tiles" / "diorama_island_clip.png"
RIVER_PATH = ROOT / "assets" / "iso" / "tiles" / "diorama_river_mask.png"
OUT_PATH = ROOT / "data" / "traffic_network.json"

# Projection constants matching osm_projected.json 1:1
LAT0 = 23.124
LON0 = 113.3193
M_PER_DEG_LAT = 110751.0
M_PER_DEG_LON = 102376.23
ISO_U = 0.225
ORIGIN_X = -896.0
ORIGIN_Y = -544.0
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


def world_to_canvas_int(wx: float, wy: float) -> tuple[int, int]:
    return int(round(wx - ORIGIN_X)), int(round(wy - ORIGIN_Y))


def r1(v: float) -> float:
    return round(float(v), 1)


def r2(v: float) -> float:
    return round(float(v), 2)


class MaskChecker:
    def __init__(self, clip_path: Path, river_path: Path) -> None:
        self.clip = Image.open(clip_path).convert("RGBA")
        self.river = Image.open(river_path).convert("RGBA")
        self.w, self.h = self.clip.size
        self.clip_px = self.clip.load()
        self.river_px = self.river.load()

    def in_island(self, wx: float, wy: float, margin: int = 2) -> bool:
        cx, cy = world_to_canvas_int(wx, wy)
        if cx < margin or cx >= self.w - margin or cy < margin or cy >= self.h - margin:
            return False
        for dx in (-margin, 0, margin):
            for dy in (-margin, 0, margin):
                if self.clip_px[cx + dx, cy + dy][3] < 128:
                    return False
        return True

    def in_river(self, wx: float, wy: float, pad: int = 0) -> bool:
        cx, cy = world_to_canvas_int(wx, wy)
        if cx < 0 or cx >= self.w or cy < 0 or cy >= self.h:
            return False
        if pad <= 0:
            return self.river_px[cx, cy][3] >= 128
        for dx in range(-pad, pad + 1):
            for dy in range(-pad, pad + 1):
                nx, ny = cx + dx, cy + dy
                if 0 <= nx < self.w and 0 <= ny < self.h:
                    if self.river_px[nx, ny][3] >= 128:
                        return True
        return False


def polyline_length(pts: list[tuple[float, float]]) -> float:
    total = 0.0
    for i in range(len(pts) - 1):
        total += math.hypot(pts[i + 1][0] - pts[i][0], pts[i + 1][1] - pts[i][1])
    return total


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


def resample_polyline(pts: list[tuple[float, float]], step_px: float = 14.0) -> list[tuple[float, float]]:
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
    """Offset a polyline to the RIGHT-hand side of travel direction in screen coords (+x right, +y down)."""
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
        # Right-hand perpendicular in (+x right, +y down) screen space: (-dy/ln, +dx/ln)
        nx, ny = -dy / ln, dx / ln
        out.append((pts[i][0] + nx * offset_px, pts[i][1] + ny * offset_px))
    return out


def filter_valid_subpaths(
    pts: list[tuple[float, float]],
    masks: MaskChecker,
    allow_river: bool = False,
    river_pad: int = 1,
    min_len_px: float = 48.0,
) -> list[list[tuple[float, float]]]:
    """Split a polyline into valid sub-polylines strictly inside island_clip and outside river_mask."""
    subpaths: list[list[tuple[float, float]]] = []
    cur: list[tuple[float, float]] = []

    def pt_ok(wx: float, wy: float) -> bool:
        if not masks.in_island(wx, wy, margin=2):
            return False
        if not allow_river and masks.in_river(wx, wy, pad=river_pad):
            return False
        return True

    for p in pts:
        if pt_ok(p[0], p[1]):
            if cur:
                # Check midpoint too so segment never bridges across a water channel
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
    bin_m: float = 55.0,
) -> list[tuple[float, float]]:
    """Collapse multi-segment / dual-carriageway OSM ways into one clean metric centerline."""
    samples: list[tuple[float, float]] = []
    for rd in roads:
        name = rd.get("name", "")
        if not any(k in name for k in name_keywords):
            continue
        if "隧道" in name:
            continue
        pts = rd.get("points", [])
        # Densify along segments so long straight OSM ways populate every bin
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

    ordered_bins = sorted(buckets.keys())
    pts_w: list[tuple[float, float]] = []
    for b in ordered_bins:
        vals = buckets[b]
        med_perp = statistics.median(vals)
        mid_prim = (b + 0.5) * bin_m
        em, sm = (mid_prim, med_perp) if axis == "EW" else (med_perp, mid_prim)
        pts_w.append(meters_to_world(em, sm))

    if len(pts_w) >= 3:
        pts_w = smooth_open_polyline(pts_w, iters=1)
    return resample_polyline(pts_w, step_px=14.0)


def catmull_rom(p0: float, p1: float, p2: float, p3: float, t: float) -> float:
    t2 = t * t
    t3 = t2 * t
    return 0.5 * (
        (2.0 * p1)
        + (-p0 + p2) * t
        + (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2
        + (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
    )


def build_bridge_lanes(ca: dict) -> tuple[list[dict], dict]:
    """Build pixel-exact vehicle lanes for Guangzhou Bridge & Liede Bridge and pedestrian deck for Haixin Bridge."""
    heroes = {lm["id"]: lm for lm in ca["landmarks"]}
    bridge_lanes: list[dict] = []

    # 1. Guangzhou Bridge (exact Lua bridgeCenter(tau) from build_gz_south.lua)
    gz = heroes["gz_bridge"]
    gz_wx, gz_wy = float(gz["world"][0]), float(gz["world"][1])
    gz_sort = float(gz.get("sortY", gz_wy))
    ctrl = [(100.0, -54.0), (52.0, -32.0), (-6.0, 2.0), (-84.0, 56.0)]
    # Transverse vector perpendicular to bridge (+0.52, +0.85) points SE
    tx_e, ty_e = 0.52, 0.85

    def gz_pt(tau: float, lane_off: float) -> tuple[float, float, float]:
        segs = len(ctrl) - 1
        u = max(0.0, min(1.0, tau)) * segs
        i = min(segs - 1, int(math.floor(u)))
        f = u - i
        p0, p1 = ctrl[i], ctrl[i + 1]
        px = gz_wx + p0[0] + (p1[0] - p0[0]) * f + tx_e * lane_off
        py = gz_wy + p0[1] + (p1[1] - p0[1]) * f + ty_e * lane_off
        if tau < 0.28:
            z = 3.5 + 3.8 * math.sin((tau / 0.28) * math.pi)
        elif tau < 0.58:
            z = 5.5
        else:
            z = 3.5 + 5.2 * math.sin(((tau - 0.58) / 0.42) * math.pi)
        return px, py, z + 1.0

    # Southbound (tau 0 -> 1, moving SW: right side is NW -> -lane_off)
    # Northbound (tau 1 -> 0, moving NE: right side is SE -> +lane_off)
    n_steps = 28
    sb_pts, sb_elev = [], []
    nb_pts, nb_elev = [], []
    for k in range(n_steps + 1):
        tau = k / n_steps
        x, y, z = gz_pt(tau, -2.6)
        sb_pts.append((x, y))
        sb_elev.append(z)
    for k in range(n_steps, -1, -1):
        tau = k / n_steps
        x, y, z = gz_pt(tau, +2.6)
        nb_pts.append((x, y))
        nb_elev.append(z)

    for suffix, direction, pts, elevs in (
        ("sb", 1, sb_pts, sb_elev),
        ("nb", -1, nb_pts, nb_elev),
    ):
        bridge_lanes.append({
            "id": f"bridge_gz_{suffix}",
            "roadId": "gz_bridge",
            "nameZh": "广州大桥",
            "nameEn": "Guangzhou Bridge",
            "class": "bridge",
            "dir": direction,
            "isBridge": True,
            "reflectInWater": True,
            "speedScale": 1.15,
            "densityWeight": 1.45,
            "deckElevationPx": r1(max(elevs)),
            "sortY": r1(gz_sort + 3.0),
            "lengthPx": r1(polyline_length(pts)),
            "points": [[r1(x), r1(y)] for x, y in pts],
            "elevPx": [r1(z) for z in elevs],
            "sortYPerVertex": [r1(gz_sort + 3.0)] * len(pts),
        })

    # 2. Liede Bridge (exact Lua projB(s, w, deckZ(s)) from build_gz_south.lua)
    ld = heroes["liede_bridge"]
    ld_wx, ld_wy = float(ld["world"][0]), float(ld["world"][1])
    ld_sort = float(ld.get("sortY", ld_wy))
    s_min, s_max = -76.0, 68.0

    def ld_pt(s: float, w_off: float) -> tuple[float, float, float]:
        span = -s_min if s < 0 else s_max
        f = abs(s) / span
        z = 4.0 + 8.0 * max(0.0, 1.0 - f * f) + 1.0
        px = ld_wx + (w_off - s)
        py = ld_wy + (w_off * 0.50 + s * 0.526)
        return px, py, z

    # Southbound (s: -76 -> +68, moving SW: right side is NW -> w_off = -2.8)
    # Northbound (s: +68 -> -76, moving NE: right side is SE -> w_off = +2.8)
    ld_sb_pts, ld_sb_elev = [], []
    ld_nb_pts, ld_nb_elev = [], []
    for k in range(n_steps + 1):
        s = s_min + (s_max - s_min) * (k / n_steps)
        x, y, z = ld_pt(s, -2.8)
        ld_sb_pts.append((x, y))
        ld_sb_elev.append(z)
    for k in range(n_steps, -1, -1):
        s = s_min + (s_max - s_min) * (k / n_steps)
        x, y, z = ld_pt(s, +2.8)
        ld_nb_pts.append((x, y))
        ld_nb_elev.append(z)

    for suffix, direction, pts, elevs in (
        ("sb", 1, ld_sb_pts, ld_sb_elev),
        ("nb", -1, ld_nb_pts, ld_nb_elev),
    ):
        bridge_lanes.append({
            "id": f"bridge_liede_{suffix}",
            "roadId": "liede_bridge",
            "nameZh": "猎德大桥",
            "nameEn": "Liede Bridge",
            "class": "bridge",
            "dir": direction,
            "isBridge": True,
            "reflectInWater": True,
            "speedScale": 1.25,
            "densityWeight": 1.55,
            "deckElevationPx": r1(max(elevs)),
            "sortY": r1(ld_sort + 3.0),
            "lengthPx": r1(polyline_length(pts)),
            "points": [[r1(x), r1(y)] for x, y in pts],
            "elevPx": [r1(z) for z in elevs],
            "sortYPerVertex": [r1(ld_sort + 3.0)] * len(pts),
        })

    # 3. Haixin Bridge pedestrian arch deck (exact Lua deckCenter(tau) from build_gz_south.lua)
    hx = heroes["haixin_bridge"]
    hx_wx, hx_wy = float(hx["world"][0]), float(hx["world"][1])
    hx_sort = float(hx.get("sortY", hx_wy))
    hx_ctrl = [
        (58.0, -6.0),
        (46.5, -9.5),
        (14.0, -13.6),
        (-12.0, -6.5),
        (-27.5, 8.5),
        (-20.0, 19.8),
        (4.5, 31.5),
        (18.0, 37.0),
    ]
    n_seg = len(hx_ctrl) - 3
    hx_pts, hx_elev = [], []
    for k in range(31):
        tau = k / 30.0
        u = tau * n_seg
        seg = min(n_seg - 1, int(math.floor(u)))
        f = u - seg
        p0, p1, p2, p3 = hx_ctrl[seg], hx_ctrl[seg + 1], hx_ctrl[seg + 2], hx_ctrl[seg + 3]
        rx = catmull_rom(p0[0], p1[0], p2[0], p3[0], f)
        ry = catmull_rom(p0[1], p1[1], p2[1], p3[1], f)
        z = 2.0 + 7.5 * math.sin(tau * math.pi) + 1.0
        hx_pts.append((hx_wx + rx, hx_wy + ry))
        hx_elev.append(z)

    haixin_ped = {
        "id": "ped_haixin_bridge",
        "nameZh": "海心桥步行弧道",
        "nameEn": "Haixin Bridge Pedestrian Arch",
        "zone": "pearl_river",
        "isBridge": True,
        "closed": False,
        "densityWeight": 1.6,
        "sortY": r1(hx_sort + 3.0),
        "lengthPx": r1(polyline_length(hx_pts)),
        "points": [[r1(x), r1(y)] for x, y in hx_pts],
        "elevPx": [r1(z) for z in hx_elev],
        "sortYPerVertex": [r1(hx_sort + 3.0)] * len(hx_pts),
    }
    return bridge_lanes, haixin_ped


def build_pedestrian_paths(masks: MaskChecker, haixin_ped: dict) -> list[dict]:
    """Build 15 continuous bustling walkways along Guangzhou's central axis, plazas & riverfront."""
    specs = [
        # 1. Tianhe Sports Center perimeter ring (oval jogging/strolling loop)
        {
            "id": "ped_tianhe_sports_ring",
            "nameZh": "天河体育中心环场步道",
            "nameEn": "Tianhe Sports Center Ring",
            "zone": "sports_green",
            "closed": True,
            "densityWeight": 1.25,
            "ptsM": [
                (170.0 * math.cos(2 * math.pi * i / 20), -1835.0 + 185.0 * math.sin(2 * math.pi * i / 20))
                for i in range(21)
            ],
        },
        # 2. Tianhe Sports Center south promenade -> Parc Central north
        {
            "id": "ped_sports_to_parc",
            "nameZh": "天体南广场—天环步道",
            "nameEn": "Sports Center South Approach",
            "zone": "tianhe_retail",
            "closed": False,
            "densityWeight": 1.3,
            "ptsM": [(0, -1630), (0, -1490), (0, -1370), (0, -1240)],
        },
        # 3. Teemall — Parc Central — Grandview Mall trio south plaza promenade
        {
            "id": "ped_trio_plaza",
            "nameZh": "天河城·天环·正佳三联步行街",
            "nameEn": "Teemall-Parc Central-Grandview Trio Plaza",
            "zone": "tianhe_retail",
            "closed": False,
            "densityWeight": 1.8,
            "ptsM": [(-310, -1045), (-205, -1045), (-110, -1045), (0, -1045), (112, -1045), (235, -1045), (355, -1045)],
        },
        # 4. Parc Central sunken double-koi plaza loop
        {
            "id": "ped_parc_central_loop",
            "nameZh": "天环下沉花园步道",
            "nameEn": "Parc Central Sunken Garden Loop",
            "zone": "tianhe_retail",
            "closed": True,
            "densityWeight": 1.5,
            "ptsM": [
                (-68, -1275), (68, -1275), (82, -1200), (68, -1125),
                (-68, -1125), (-82, -1200), (-68, -1275),
            ],
        },
        # 5. Unbroken Tianhe South Central Axis Promenade (West lane, Parc Central -> Huangpu Ave)
        {
            "id": "ped_tianhe_south_west",
            "nameZh": "天河南中轴步行街（西侧）",
            "nameEn": "Tianhe South Axis Promenade West",
            "zone": "tianhe_south",
            "closed": False,
            "densityWeight": 1.65,
            "ptsM": [(-14, -1120), (-14, -990), (-14, -860), (-14, -730), (-14, -625)],
        },
        # 6. Unbroken Tianhe South Central Axis Promenade (East lane, Huangpu Ave -> Parc Central)
        {
            "id": "ped_tianhe_south_east",
            "nameZh": "天河南中轴步行街（东侧）",
            "nameEn": "Tianhe South Axis Promenade East",
            "zone": "tianhe_south",
            "closed": False,
            "densityWeight": 1.65,
            "ptsM": [(14, -625), (14, -730), (14, -860), (14, -990), (14, -1120)],
        },
        # 7. Flower City Square West Pedestrian Boulevard (Huangpu Ave -> Linjiang Ave)
        {
            "id": "ped_flower_city_west",
            "nameZh": "花城广场西侧林荫大道",
            "nameEn": "Flower City Square West Boulevard",
            "zone": "cbd_core",
            "closed": False,
            "densityWeight": 1.9,
            "ptsM": [(-44, -610), (-50, -340), (-56, -80), (-58, 220), (-58, 460), (-52, 700), (-48, 885)],
        },
        # 8. Flower City Square East Pedestrian Boulevard (Linjiang Ave -> Huangpu Ave)
        {
            "id": "ped_flower_city_east",
            "nameZh": "花城广场东侧林荫大道",
            "nameEn": "Flower City Square East Boulevard",
            "zone": "cbd_core",
            "closed": False,
            "densityWeight": 1.9,
            "ptsM": [(48, 885), (52, 700), (58, 460), (58, 220), (56, -80), (50, -340), (44, -610)],
        },
        # 9. Floating Island Lake scenic boardwalk loop (north Flower City Square)
        {
            "id": "ped_floating_lake_loop",
            "nameZh": "花城广场浮岛湖环湖栈道",
            "nameEn": "Floating Island Lake Boardwalk",
            "zone": "cbd_core",
            "closed": True,
            "densityWeight": 1.4,
            "ptsM": [
                (-62, -520), (62, -520), (68, -320), (62, -115),
                (-62, -115), (-68, -320), (-62, -520),
            ],
        },
        # 10. Linjiang Ave North Waterfront Promenade (Opera House -> Guangdong Museum -> igc)
        {
            "id": "ped_linjiang_waterfront",
            "nameZh": "临江大道珠江北岸滨江步道",
            "nameEn": "Linjiang North Waterfront Promenade",
            "zone": "cbd_core",
            "closed": False,
            "densityWeight": 1.45,
            "ptsM": [(-680, 885), (-400, 895), (-150, 910), (120, 920), (420, 935), (760, 955), (1080, 975)],
        },
        # 11. Ersha Island East Tip Art Park promenade (leading to Haixin Bridge north ramp)
        {
            "id": "ped_ersha_art_park",
            "nameZh": "二沙岛艺术公园滨江绿道",
            "nameEn": "Ersha Island Art Park Promenade",
            "zone": "pearl_river",
            "closed": False,
            "densityWeight": 1.1,
            "ptsM": [(-860, 1225), (-720, 1235), (-580, 1245), (-465, 1260)],
        },
        # 12. Haixinsha Asian Games Park waterfront & stadium promenade
        {
            "id": "ped_haixinsha_promenade",
            "nameZh": "海心沙亚运公园星光大道",
            "nameEn": "Haixinsha Waterfront Promenade",
            "zone": "pearl_river",
            "closed": False,
            "densityWeight": 1.5,
            "ptsM": [(-300, 1140), (-140, 1155), (20, 1150), (190, 1135), (340, 1120)],
        },
        # 13. Canton Tower & Media Harbour South Bank Waterfront Promenade
        {
            "id": "ped_canton_waterfront",
            "nameZh": "广州塔—媒体港南岸滨江长廊",
            "nameEn": "Canton Tower & Media Harbour Waterfront",
            "zone": "south_anchor",
            "closed": False,
            "densityWeight": 1.85,
            "ptsM": [(-720, 1595), (-520, 1605), (-320, 1615), (-110, 1595), (90, 1575), (340, 1560), (620, 1560)],
        },
        # 14. Canton Tower South Plaza -> Chigang Pagoda & Art Museum North Rim (avoids reflecting pool water)
        {
            "id": "ped_canton_to_art_museum",
            "nameZh": "广州塔南广场—赤岗塔艺博院步道",
            "nameEn": "Canton Tower to Chigang Pagoda & Art Museum Walk",
            "zone": "south_waterfront",
            "closed": False,
            "densityWeight": 1.35,
            "ptsM": [(-30, 1730), (15, 1890), (65, 2030), (110, 2115), (-40, 2145), (-180, 2175)],
        },
        # 15. Party Pier & Huabang Riverside Boardwalk
        {
            "id": "ped_party_pier_boardwalk",
            "nameZh": "珠江琶醍滨江微醺步道",
            "nameEn": "Party Pier Riverside Boardwalk",
            "zone": "south_waterfront",
            "closed": False,
            "densityWeight": 1.45,
            "ptsM": [(1080, 1555), (1260, 1575), (1440, 1605), (1620, 1625), (1740, 1650)],
        },
    ]

    out: list[dict] = []
    for sp in specs:
        raw_w = [meters_to_world(em, sm) for em, sm in sp["ptsM"]]
        dense = resample_polyline(raw_w, step_px=12.0)
        valid_subs = filter_valid_subpaths(dense, masks, allow_river=False, river_pad=0, min_len_px=24.0)
        if not valid_subs:
            continue
        # Keep the longest valid continuous walk segment
        best = max(valid_subs, key=polyline_length)
        out.append({
            "id": sp["id"],
            "nameZh": sp["nameZh"],
            "nameEn": sp["nameEn"],
            "zone": sp["zone"],
            "isBridge": False,
            "closed": sp["closed"] and len(valid_subs) == 1,
            "densityWeight": sp["densityWeight"],
            "lengthPx": r1(polyline_length(best)),
            "points": [[r1(x), r1(y)] for x, y in best],
            "elevPx": [0.0] * len(best),
            "sortYPerVertex": [r1(y) for _, y in best],
        })

    # Insert Haixin Bridge pedestrian arch path right next to Pearl River paths
    out.append(haixin_ped)
    return out


def main() -> int:
    proj = json.loads(PROJ_PATH.read_text(encoding="utf-8"))
    ca = json.loads(CA_PATH.read_text(encoding="utf-8"))
    masks = MaskChecker(CLIP_PATH, RIVER_PATH)
    roads = proj["roads"]

    # Arterial extraction definitions (8 E-W avenues + 7 N-S avenues -> paired bidirectional RHD lanes!)
    arterial_specs = [
        # --- Major East-West Avenues ---
        {
            "roadId": "tianhe_north_rd",
            "nameZh": "天河北路",
            "nameEn": "Tianhe North Road",
            "names": ["天河北路"],
            "axis": "EW",
            "primRange": (-860, 1080),
            "perpRange": (-2300, -2060),
            "class": "avenue",
            "offsetPx": 1.8,
            "speedScale": 1.0,
            "densityWeight": 1.15,
            "reflectInWater": False,
        },
        {
            "roadId": "tianhe_rd",
            "nameZh": "天河路",
            "nameEn": "Tianhe Road",
            "names": ["天河路"],
            "axis": "EW",
            "primRange": (-920, 1220),
            "perpRange": (-1460, -1250),
            "class": "expressway",
            "offsetPx": 2.1,
            "speedScale": 1.15,
            "densityWeight": 1.55,
            "reflectInWater": False,
        },
        {
            "roadId": "huangpu_ave",
            "nameZh": "黄埔大道西",
            "nameEn": "Huangpu Avenue West",
            "names": ["黄埔大道西", "黄埔大道"],
            "axis": "EW",
            "primRange": (-1100, 1460),
            "perpRange": (-740, -540),
            "class": "expressway",
            "offsetPx": 2.2,
            "speedScale": 1.25,
            "densityWeight": 1.65,
            "reflectInWater": False,
        },
        {
            "roadId": "jinsui_rd",
            "nameZh": "金穗路",
            "nameEn": "Jinsui Road",
            "names": ["金穗路"],
            "axis": "EW",
            "primRange": (-1120, 1480),
            "perpRange": (-340, -80),
            "class": "avenue",
            "offsetPx": 1.7,
            "speedScale": 0.95,
            "densityWeight": 1.05,
            "reflectInWater": False,
        },
        {
            "roadId": "huacheng_ave",
            "nameZh": "花城大道",
            "nameEn": "Huacheng Avenue",
            "names": ["花城大道"],
            "axis": "EW",
            "primRange": (-1140, 1520),
            "perpRange": (140, 340),
            "class": "avenue",
            "offsetPx": 2.0,
            "speedScale": 1.1,
            "densityWeight": 1.45,
            "reflectInWater": False,
        },
        {
            "roadId": "linjiang_ave",
            "nameZh": "临江大道",
            "nameEn": "Linjiang Avenue",
            "names": ["临江大道"],
            "axis": "EW",
            "primRange": (-1240, 1780),
            "perpRange": (780, 1060),
            "class": "avenue",
            "offsetPx": 1.9,
            "speedScale": 1.1,
            "densityWeight": 1.45,
            "reflectInWater": True,
        },
        {
            "roadId": "yuejiang_west_rd",
            "nameZh": "阅江西路·滨江东路",
            "nameEn": "Yuejiang West & Binjiang East Rd",
            "names": ["阅江西路", "滨江东路"],
            "axis": "EW",
            "primRange": (-1260, 1860),
            "perpRange": (1440, 1680),
            "class": "avenue",
            "offsetPx": 1.9,
            "speedScale": 1.05,
            "densityWeight": 1.45,
            "reflectInWater": True,
            "keepMultiple": True,
            "minSubLenPx": 115.0,
        },
        {
            "roadId": "yizhou_rd",
            "nameZh": "艺洲路·双塔路",
            "nameEn": "Yizhou & Shuangta Road",
            "names": ["艺洲路", "艺景路"],
            "axis": "EW",
            "primRange": (-1040, 1380),
            "perpRange": (1760, 2060),
            "class": "street",
            "offsetPx": 1.5,
            "speedScale": 0.9,
            "densityWeight": 0.9,
            "reflectInWater": False,
        },
        {
            "roadId": "liede_south_approach",
            "nameZh": "猎德大桥南引道·江海大道",
            "nameEn": "Liede Bridge South Approach",
            "names": ["猎德大桥", "江海大道", "新光快速", "磨碟沙路"],
            "axis": "NS",
            "primRange": (1540, 2040),
            "perpRange": (820, 1080),
            "class": "expressway",
            "offsetPx": 2.1,
            "speedScale": 1.15,
            "densityWeight": 1.35,
            "reflectInWater": False,
        },
        # --- Major North-South Avenues ---
        {
            "roadId": "guangzhou_ave_mid",
            "nameZh": "广州大道中",
            "nameEn": "Guangzhou Avenue Middle",
            "names": ["广州大道中"],
            "axis": "NS",
            "primRange": (-1280, 820),
            "perpRange": (-1100, -860),
            "class": "expressway",
            "offsetPx": 2.1,
            "speedScale": 1.2,
            "densityWeight": 1.45,
            "reflectInWater": False,
        },
        {
            "roadId": "tiyu_west_rd",
            "nameZh": "体育西路",
            "nameEn": "Tiyu West Road",
            "names": ["体育西路", "林和西路"],
            "axis": "NS",
            "primRange": (-2780, -640),
            "perpRange": (-420, -240),
            "class": "avenue",
            "offsetPx": 1.7,
            "speedScale": 0.95,
            "densityWeight": 1.15,
            "reflectInWater": False,
        },
        {
            "roadId": "tiyu_east_rd",
            "nameZh": "体育东路",
            "nameEn": "Tiyu East Road",
            "names": ["体育东路", "林和中路"],
            "axis": "NS",
            "primRange": (-2760, -640),
            "perpRange": (260, 460),
            "class": "avenue",
            "offsetPx": 1.7,
            "speedScale": 0.95,
            "densityWeight": 1.15,
            "reflectInWater": False,
        },
        {
            "roadId": "huaxia_rd",
            "nameZh": "华夏路",
            "nameEn": "Huaxia Road",
            "names": ["华夏路"],
            "axis": "NS",
            "primRange": (-610, 880),
            "perpRange": (-420, -240),
            "class": "avenue",
            "offsetPx": 1.7,
            "speedScale": 0.95,
            "densityWeight": 1.2,
            "reflectInWater": False,
        },
        {
            "roadId": "zhujiang_west_rd",
            "nameZh": "珠江西路",
            "nameEn": "Zhujiang West Road",
            "names": ["珠江西路"],
            "axis": "NS",
            "primRange": (-540, 660),
            "perpRange": (-210, -112),
            "class": "street",
            "offsetPx": 1.4,
            "speedScale": 0.85,
            "densityWeight": 0.95,
            "reflectInWater": False,
        },
        {
            "roadId": "zhujiang_east_rd",
            "nameZh": "珠江东路",
            "nameEn": "Zhujiang East Road",
            "names": ["珠江东路"],
            "axis": "NS",
            "primRange": (-540, 660),
            "perpRange": (112, 210),
            "class": "street",
            "offsetPx": 1.4,
            "speedScale": 0.85,
            "densityWeight": 0.95,
            "reflectInWater": False,
        },
        {
            "roadId": "xiancun_rd",
            "nameZh": "冼村路",
            "nameEn": "Xiancun Road",
            "names": ["冼村路"],
            "axis": "NS",
            "primRange": (-610, 900),
            "perpRange": (260, 440),
            "class": "avenue",
            "offsetPx": 1.7,
            "speedScale": 0.95,
            "densityWeight": 1.2,
            "reflectInWater": False,
        },
        {
            "roadId": "liede_ave",
            "nameZh": "猎德大道",
            "nameEn": "Liede Avenue",
            "names": ["猎德大道", "天河东路"],
            "axis": "NS",
            "primRange": (-2280, 920),
            "perpRange": (780, 1060),
            "class": "expressway",
            "offsetPx": 2.1,
            "speedScale": 1.2,
            "densityWeight": 1.45,
            "reflectInWater": False,
        },
    ]

    road_lanes: list[dict] = []
    for sp in arterial_specs:
        centerline = extract_arterial_centerline(
            roads,
            sp["names"],
            sp["axis"],
            sp["primRange"],
            sp["perpRange"],
            bin_m=55.0,
        )
        if len(centerline) < 2:
            print(f"WARN: skipped empty arterial {sp['roadId']}", file=sys.stderr)
            continue

        # Generate paired right-hand-drive bidirectional lanes (+1 forward, -1 reverse)
        for direction, suffix in ((1, "fwd"), (-1, "rev")):
            ordered = centerline if direction == 1 else list(reversed(centerline))
            shifted = offset_rhd(ordered, sp["offsetPx"])
            valid_subs = filter_valid_subpaths(
                shifted,
                masks,
                allow_river=False,
                river_pad=1,
                min_len_px=float(sp.get("minSubLenPx", 55.0)),
            )
            if not valid_subs:
                continue
            chosen = valid_subs if sp.get("keepMultiple") else [max(valid_subs, key=polyline_length)]
            for sidx, seg_pts in enumerate(chosen):
                sub_tag = f"_{sidx}" if len(chosen) > 1 else ""
                road_lanes.append({
                    "id": f"{sp['roadId']}{sub_tag}_{suffix}",
                    "roadId": sp["roadId"],
                    "nameZh": sp["nameZh"],
                    "nameEn": sp["nameEn"],
                    "class": sp["class"],
                    "dir": direction,
                    "isBridge": False,
                    "reflectInWater": sp["reflectInWater"],
                    "speedScale": sp["speedScale"],
                    "densityWeight": sp["densityWeight"],
                    "deckElevationPx": 0.0,
                    "lengthPx": r1(polyline_length(seg_pts)),
                    "points": [[r1(x), r1(y)] for x, y in seg_pts],
                    "elevPx": [0.0] * len(seg_pts),
                    "sortYPerVertex": [r1(y) for _, y in seg_pts],
                })

    # Add pixel-exact Hero Pearl River Bridge lanes (Guangzhou Bridge + Liede Bridge) & Haixin Bridge ped path
    bridge_lanes, haixin_ped = build_bridge_lanes(ca)
    road_lanes.extend(bridge_lanes)
    ped_paths = build_pedestrian_paths(masks, haixin_ped)

    # Strict Final Validation Gate
    water_hits = 0
    outside_hits = 0
    zero_len_segs = 0
    nan_hits = 0

    for coll_name, coll in (("roadLanes", road_lanes), ("pedestrianPaths", ped_paths)):
        for item in coll:
            pts = item["points"]
            elevs = item["elevPx"]
            sorts = item["sortYPerVertex"]
            assert len(pts) >= 2, f"{coll_name}:{item['id']} has <2 points"
            assert len(pts) == len(elevs) == len(sorts), f"{coll_name}:{item['id']} array length mismatch"
            is_br = bool(item.get("isBridge"))
            for i, (wx, wy) in enumerate(pts):
                if math.isnan(wx) or math.isnan(wy) or math.isnan(elevs[i]):
                    nan_hits += 1
                if not is_br:
                    if not masks.in_island(wx, wy, margin=1):
                        outside_hits += 1
                    if masks.in_river(wx, wy, pad=0):
                        water_hits += 1
                if i > 0:
                    d = math.hypot(wx - pts[i - 1][0], wy - pts[i - 1][1])
                    if d < 0.1:
                        zero_len_segs += 1
                    if not is_br:
                        mx, my = 0.5 * (wx + pts[i - 1][0]), 0.5 * (wy + pts[i - 1][1])
                        if masks.in_river(mx, my, pad=0):
                            water_hits += 1

    assert nan_hits == 0, f"NaN hits: {nan_hits}"
    assert zero_len_segs == 0, f"Zero-length segments: {zero_len_segs}"
    assert outside_hits == 0, f"Outside island_clip hits: {outside_hits}"
    assert water_hits == 0, f"Non-bridge water hits: {water_hits}"

    total_road_px = round(sum(l["lengthPx"] for l in road_lanes), 1)
    total_ped_px = round(sum(p["lengthPx"] for p in ped_paths), 1)
    bridge_lane_count = sum(1 for l in road_lanes if l["isBridge"])

    output = {
        "version": 1,
        "source": "OpenStreetMap Guangzhou arterials + exact bridge decks (gz_bridge, liede_bridge, haixin_bridge)",
        "canvas": {
            "width": CANVAS_W,
            "height": CANVAS_H,
            "origin": [int(ORIGIN_X), int(ORIGIN_Y)],
        },
        "stats": {
            "roadLaneCount": len(road_lanes),
            "bridgeLaneCount": bridge_lane_count,
            "totalRoadPx": total_road_px,
            "pedestrianPathCount": len(ped_paths),
            "totalPedestrianPx": total_ped_px,
            "validation": {
                "outsideIslandHits": outside_hits,
                "nonBridgeWaterHits": water_hits,
                "zeroLengthSegs": zero_len_segs,
                "nanHits": nan_hits,
            },
        },
        "roadLanes": road_lanes,
        "pedestrianPaths": ped_paths,
    }

    OUT_PATH.write_text(json.dumps(output, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    print(f"Saved {OUT_PATH} ({OUT_PATH.stat().st_size / 1024:.1f} KB)")
    print(f"Road lanes: {len(road_lanes)} (bridge lanes: {bridge_lane_count}), total road px: {total_road_px}")
    print(f"Pedestrian paths: {len(ped_paths)} (Haixin Bridge incl.), total ped px: {total_ped_px}")
    print(f"Validation PASS: outside={outside_hits}, water={water_hits}, zero_len={zero_len_segs}, nan={nan_hits}")
    for l in road_lanes:
        if l["dir"] == 1:
            print(f"  [ROAD {l['class']:10s}] {l['roadId']:18s} len={l['lengthPx']:6.1f}px pts={len(l['points']):2d} bridge={l['isBridge']}")
    for p in ped_paths:
        print(f"  [PED  {p['zone']:16s}] {p['id']:26s} len={p['lengthPx']:6.1f}px pts={len(p['points']):2d} bridge={p['isBridge']}")
    return 0


if __name__ == "__main__":
    from build_lock import city_build
    with city_build():
        sys.exit(main())
