#!/usr/bin/env python3
"""
Project real OpenStreetMap Guangzhou geometry (osm_guangzhou_raw.json) into a
compass-accurate 2:1 isometric canvas (1792x1152) with an organic, richly filled
Guangzhou city-slice silhouette, all 21 hero landmark coordinates, real Pearl River
S-bend & islands, real avenues/bridges/Haizhu Tramway, parks/Floating Island Lake,
and ~280-360 subordinate real OSM context buildings.

Outputs:
  - gz-diorama/data/osm_projected.json
  - gz-diorama/proof/osm_map_reference.png
"""

from __future__ import annotations

import hashlib
import json
import math
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

# ---------------------------------------------------------------------------
# 1. Canonical Compass-Accurate 2:1 Isometric Metric Projection
# ---------------------------------------------------------------------------
# +East  -> Bottom-Right (+1, +0.5)
# +South -> Bottom-Left  (-1, +0.5)
# +North -> Top-Right    (+1, -0.5)
# +West  -> Top-Left     (-1, -0.5)
# Zero geographic distortion (uniform true metric scale across river & city).

LAT0 = 23.1240
LON0 = 113.3193
M_PER_DEG_LAT = 110751.0
M_PER_DEG_LON = 111320.0 * math.cos(math.radians(LAT0))  # ~102373.2 m/deg

ISO_UNITS_PER_METER = 0.225  # 1 iso unit = 4.4444 m; 1 tile (16u = 32x16 px) = 71.11 m
METERS_PER_UNIT = 1.0 / ISO_UNITS_PER_METER

CANVAS_W = 1792  # 56 * 32
CANVAS_H = 1152  # 72 * 16
ORIGIN_X = -896  # world X at canvas x=0
ORIGIN_Y = -544  # world Y at canvas y=0
ANCHOR_X = -ORIGIN_X
ANCHOR_Y = -ORIGIN_Y


def latlon_to_meters(lat: float, lon: float) -> tuple[float, float]:
    east_m = (lon - LON0) * M_PER_DEG_LON
    south_m = (LAT0 - lat) * M_PER_DEG_LAT
    return east_m, south_m


def meters_to_world(east_m: float, south_m: float) -> tuple[float, float]:
    u = east_m * ISO_UNITS_PER_METER
    v = south_m * ISO_UNITS_PER_METER
    wx = u - v
    wy = 0.5 * (u + v)
    return wx, wy


def latlon_to_world(lat: float, lon: float) -> tuple[float, float]:
    em, sm = latlon_to_meters(lat, lon)
    return meters_to_world(em, sm)


def world_to_canvas(wx: float, wy: float) -> tuple[float, float]:
    return wx - ORIGIN_X, wy - ORIGIN_Y


def r1(v: float) -> float:
    return round(v, 1)


# ---------------------------------------------------------------------------
# 2. Organic, Richly Filled Guangzhou City-Slice Silhouette (in meters E, S)
# ---------------------------------------------------------------------------
# Non-square sculpted silhouette:
#   - Wide Tianhe crown (East Station -> Tianhe Sports Center -> Teemall/Parc/Grandview/Taikoo Hui)
#   - Rich West & East Zhujiang New Town CBD wings (past Huaxia Rd & Guangzhou Ave to Zhujiang Park & Liede Ave)
#   - Wide Pearl River S-bend inflow (west of Guangzhou Bridge & Ersha Island) & outflow (past Liede Bridge & Party Pier)
#   - Fuller Haizhu South Bank around Canton Tower, Art Museum, and riverside blocks

ISLAND_POLY_METERS: list[tuple[float, float]] = [
    # North chamfered Tianhe crown (generous margin north of East Station Waterfall at S=-2802m)
    (-580, -3060),
    (580, -3060),
    (840, -2780),
    # Tianhe East flank (Linhe East -> Tianhe Sports East -> Grandview & Taikoo Hui)
    (940, -2080),
    (1180, -1480),
    (1140, -900),
    # Zhujiang New Town East CBD wing (Xiancun Rd -> Liede Ave -> Zhujiang Park)
    (1480, -420),
    (1560, 380),
    (1460, 880),
    # Pearl River East outflow flare (wide sweeping bay past Liede Bridge & Party Pier)
    (1920, 1080),
    (1920, 1880),
    (1620, 2060),
    # Haizhu South-East bank (Regal Riviera / Chigang / Art Museum East)
    (1020, 2060),
    (700, 2320),
    (420, 2580),
    # South promontory framing Guangzhou Art Museum & reflecting pool (S=+2241m)
    (-220, 2580),
    (-620, 2340),
    # Haizhu South-West bank (Canton Tower West -> Yizhou Rd -> Guangzhou Bridge South)
    (-940, 2040),
    (-1180, 1780),
    # Pearl River West inflow flare (west of Guangzhou Bridge & Ersha Island villas)
    (-1540, 1520),
    (-1540, 960),
    (-1180, 740),
    # Zhujiang New Town West CBD wing (Wuyang / Guangzhou Ave / Huaxia Rd)
    (-1160, 220),
    (-1120, -520),
    # Tianhe West flank (Tiyu West / Teemall West / Victory Plaza / Linhe West)
    (-920, -1120),
    (-940, -1760),
    (-800, -2400),
    (-740, -2800),
]


def smooth_closed_polygon(pts: list[tuple[float, float]], iterations: int = 2) -> list[tuple[float, float]]:
    """Chaikin corner-cutting for an organic, sculpted paper-cutout contour."""
    cur = list(pts)
    for _ in range(iterations):
        nxt: list[tuple[float, float]] = []
        n = len(cur)
        for i in range(n):
            x0, y0 = cur[i]
            x1, y1 = cur[(i + 1) % n]
            nxt.append((0.78 * x0 + 0.22 * x1, 0.78 * y0 + 0.22 * y1))
            nxt.append((0.22 * x0 + 0.78 * x1, 0.22 * y0 + 0.78 * y1))
        cur = nxt
    return cur


# ---------------------------------------------------------------------------
# 3. Geometry Helpers (Point-in-Polygon, Clipping, Ring Stitching, Simplification)
# ---------------------------------------------------------------------------

def point_in_poly(x: float, y: float, poly: list[tuple[float, float]]) -> bool:
    inside = False
    n = len(poly)
    if n < 3:
        return False
    j = n - 1
    for i in range(n):
        xi, yi = poly[i]
        xj, yj = poly[j]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def poly_area(poly: list[tuple[float, float]]) -> float:
    n = len(poly)
    if n < 3:
        return 0.0
    s = 0.0
    for i in range(n):
        x0, y0 = poly[i]
        x1, y1 = poly[(i + 1) % n]
        s += x0 * y1 - x1 * y0
    return abs(s) * 0.5


def point_seg_dist(px: float, py: float, x1: float, y1: float, x2: float, y2: float) -> float:
    dx, dy = x2 - x1, y2 - y1
    l2 = dx * dx + dy * dy
    if l2 < 1e-9:
        return math.hypot(px - x1, py - y1)
    t = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / l2))
    return math.hypot(px - (x1 + t * dx), py - (y1 + t * dy))


def dist_to_poly_edge(px: float, py: float, poly: list[tuple[float, float]]) -> float:
    n = len(poly)
    best = 1e9
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        d = point_seg_dist(px, py, x1, y1, x2, y2)
        if d < best:
            best = d
    return best


def stitch_ways(ways: list[list[list[float]]], tol: float = 1e-4) -> list[list[list[float]]]:
    """Stitch ordered or reversed way segments into continuous rings/polylines."""
    segs = [list(w) for w in ways if len(w) >= 2]
    chains: list[list[list[float]]] = []
    while segs:
        cur = segs.pop(0)
        changed = True
        while changed:
            changed = False
            for i, s in enumerate(segs):
                if math.hypot(cur[-1][0] - s[0][0], cur[-1][1] - s[0][1]) <= tol:
                    cur.extend(s[1:])
                    segs.pop(i)
                    changed = True
                    break
                if math.hypot(cur[-1][0] - s[-1][0], cur[-1][1] - s[-1][1]) <= tol:
                    cur.extend(list(reversed(s))[1:])
                    segs.pop(i)
                    changed = True
                    break
                if math.hypot(cur[0][0] - s[-1][0], cur[0][1] - s[-1][1]) <= tol:
                    cur = s[:-1] + cur
                    segs.pop(i)
                    changed = True
                    break
                if math.hypot(cur[0][0] - s[0][0], cur[0][1] - s[0][1]) <= tol:
                    cur = list(reversed(s))[:-1] + cur
                    segs.pop(i)
                    changed = True
                    break
        chains.append(cur)
    return chains


def simplify_rdp(pts: list[tuple[float, float]], eps: float) -> list[tuple[float, float]]:
    if len(pts) <= 2:
        return pts
    x1, y1 = pts[0]
    x2, y2 = pts[-1]
    max_d = -1.0
    idx = 0
    for i in range(1, len(pts) - 1):
        d = point_seg_dist(pts[i][0], pts[i][1], x1, y1, x2, y2)
        if d > max_d:
            max_d = d
            idx = i
    if max_d > eps:
        left = simplify_rdp(pts[: idx + 1], eps)
        right = simplify_rdp(pts[idx:], eps)
        return left[:-1] + right
    return [pts[0], pts[-1]]


def clip_polyline_to_bbox(
    pts: list[tuple[float, float]], xmin: float, ymin: float, xmax: float, ymax: float
) -> list[list[tuple[float, float]]]:
    """Keep sub-polylines inside an expanded world bounding box."""
    out: list[list[tuple[float, float]]] = []
    cur: list[tuple[float, float]] = []
    for x, y in pts:
        if xmin <= x <= xmax and ymin <= y <= ymax:
            cur.append((x, y))
        else:
            if len(cur) >= 2:
                out.append(cur)
            cur = []
    if len(cur) >= 2:
        out.append(cur)
    return out


# ---------------------------------------------------------------------------
# 4. Canonical 21 Hero Landmarks (OSM + K3.2 Cross-Verified Coordinates)
# ---------------------------------------------------------------------------
# Each entry includes real WGS84 center, exclusion box in meters (exclE, exclS)
# so real OSM context buildings never collide with hero sprites, and v1 metadata.

HERO_SPECS = [
    {
        "id": "east_station_waterfall",
        "nameZh": "东站水景瀑布",
        "nameEn": "Guangzhou East Station Waterfall",
        "zone": "north_crown",
        "lat": 23.14930,
        "lon": 113.31934,
        "osmRef": "way/34412236",
        "exclM": (115, 70),
        "realHeightM": 8,
        "scaledHeightPx": 10,
    },
    {
        "id": "citic_plaza",
        "nameZh": "中信广场",
        "nameEn": "CITIC Plaza",
        "zone": "north_crown",
        "lat": 23.14468,
        "lon": 113.31934,
        "osmRef": "way/1308645186+157418082",
        "exclM": (150, 140),
        "realHeightM": 390,
        "scaledHeightPx": 110,
    },
    {
        "id": "tianhe_sports_center",
        "nameZh": "天河体育中心",
        "nameEn": "Tianhe Sports Center",
        "zone": "sports_green",
        "lat": 23.14058,
        "lon": 113.31938,
        "osmRef": "way/29162424",
        "exclM": (235, 250),
        "realHeightM": 34,
        "scaledHeightPx": 18,
    },
    {
        "id": "parc_central",
        "nameZh": "天环广场",
        "nameEn": "Parc Central",
        "zone": "tianhe_retail",
        "lat": 23.13491,
        "lon": 113.31928,
        "osmRef": "way/295929689",
        "exclM": (120, 130),
        "realHeightM": 16,
        "scaledHeightPx": 10,
    },
    {
        "id": "teemall",
        "nameZh": "天河城",
        "nameEn": "Teemall & Teem Tower",
        "zone": "tianhe_retail",
        "lat": 23.13509,
        "lon": 113.31718,
        "osmRef": "way/240498649+194339717",
        "exclM": (115, 130),
        "realHeightM": 195,
        "scaledHeightPx": 58,
    },
    {
        "id": "grandview_mall",
        "nameZh": "正佳广场",
        "nameEn": "Grandview Mall",
        "zone": "tianhe_retail",
        "lat": 23.13486,
        "lon": 113.32161,
        "osmRef": "way/240402425+513793179",
        "exclM": (135, 130),
        "realHeightM": 189,
        "scaledHeightPx": 54,
    },
    {
        "id": "gz_ifc_west",
        "nameZh": "广州国际金融中心（西塔）",
        "nameEn": "Guangzhou IFC (West Tower)",
        "zone": "cbd_core",
        "lat": 23.12032,
        "lon": 113.31786,
        "osmRef": "way/184738716",
        "exclM": (95, 105),
        "realHeightM": 440,
        "scaledHeightPx": 124,
    },
    {
        "id": "ctf_east_tower",
        "nameZh": "周大福金融中心（东塔）",
        "nameEn": "CTF Finance Centre (East Tower)",
        "zone": "cbd_core",
        "lat": 23.12036,
        "lon": 113.32066,
        "osmRef": "way/511404889+299687657",
        "exclM": (105, 110),
        "realHeightM": 530,
        "scaledHeightPx": 148,
    },
    {
        "id": "cbd_west_cluster",
        "nameZh": "珠江新城西翼楼群",
        "nameEn": "Zhujiang New Town West Skyline",
        "zone": "cbd_core",
        "lat": 23.12575,
        "lon": 113.31780,
        "osmRef": "way/295928085 (Pearl River Tower cluster)",
        "exclM": (110, 125),
        "realHeightM": 310,
        "scaledHeightPx": 76,
    },
    {
        "id": "cbd_east_cluster",
        "nameZh": "珠江新城东翼楼群",
        "nameEn": "Zhujiang New Town East Skyline",
        "zone": "cbd_core",
        "lat": 23.12430,
        "lon": 113.32100,
        "osmRef": "Leatop / GT Land East CBD cluster",
        "exclM": (110, 125),
        "realHeightM": 303,
        "scaledHeightPx": 80,
    },
    {
        "id": "childrens_palace",
        "nameZh": "广州市第二少年宫",
        "nameEn": "Guangzhou Second Children's Palace",
        "zone": "cultural_cluster",
        "lat": 23.11896,
        "lon": 113.31775,
        "osmRef": "way/312876745",
        "exclM": (85, 80),
        "realHeightM": 45,
        "scaledHeightPx": 22,
    },
    {
        "id": "gz_library",
        "nameZh": "广州图书馆",
        "nameEn": "Guangzhou Library",
        "zone": "cultural_cluster",
        "lat": 23.11896,
        "lon": 113.32055,
        "osmRef": "way/240896441",
        "exclM": (90, 85),
        "realHeightM": 50,
        "scaledHeightPx": 24,
    },
    {
        "id": "gz_opera_house",
        "nameZh": "广州大剧院",
        "nameEn": "Guangzhou Opera House",
        "zone": "cultural_cluster",
        "lat": 23.11778,
        "lon": 113.31715,
        "osmRef": "rel/10061850",
        "exclM": (115, 95),
        "realHeightM": 43,
        "scaledHeightPx": 20,
    },
    {
        "id": "gd_museum",
        "nameZh": "广东省博物馆",
        "nameEn": "Guangdong Museum",
        "zone": "cultural_cluster",
        "lat": 23.11745,
        "lon": 113.32135,
        "osmRef": "way/240896442",
        "exclM": (115, 95),
        "realHeightM": 45,
        "scaledHeightPx": 21,
    },
    {
        "id": "haixinsha",
        "nameZh": "海心沙亚运公园",
        "nameEn": "Haixinsha Island",
        "zone": "pearl_river",
        "lat": 23.11395,
        "lon": 113.31950,
        "osmRef": "way/29167398",
        "exclM": (470, 125),
        "realHeightM": 84,
        "scaledHeightPx": 30,
    },
    {
        "id": "gz_bridge",
        "nameZh": "广州大桥",
        "nameEn": "Guangzhou Bridge",
        "zone": "river_bridges",
        "lat": 23.11195,
        "lon": 113.31002,
        "osmRef": "way/449547602+449548999",
        "exclM": (60, 290),
        "realHeightM": 18,
        "scaledHeightPx": 8,
    },
    {
        "id": "haixin_bridge",
        "nameZh": "海心桥",
        "nameEn": "Haixin Bridge",
        "zone": "river_bridges",
        "lat": 23.11110,
        "lon": 113.31415,
        "osmRef": "way/1313608038",
        "exclM": (95, 190),
        "realHeightM": 36,
        "scaledHeightPx": 18,
    },
    {
        "id": "liede_bridge",
        "nameZh": "猎德大桥",
        "nameEn": "Liede Bridge",
        "zone": "river_bridges",
        "lat": 23.11210,
        "lon": 113.32850,
        "osmRef": "way/1193265531",
        "exclM": (75, 290),
        "realHeightM": 128,
        "scaledHeightPx": 46,
    },
    {
        "id": "canton_tower",
        "nameZh": "广州塔（小蛮腰）",
        "nameEn": "Canton Tower",
        "zone": "south_anchor",
        "lat": 23.10899,
        "lon": 113.31914,
        "osmRef": "way/584204634",
        "exclM": (130, 140),
        "realHeightM": 600,
        "scaledHeightPx": 180,
    },
    {
        "id": "gz_art_museum",
        "nameZh": "广州艺术博物院新馆",
        "nameEn": "Guangzhou Museum of Art (New Hall)",
        "zone": "south_waterfront",
        "lat": 23.10376,
        "lon": 113.32072,
        "osmRef": "way/847909993",
        "exclM": (125, 125),
        "realHeightM": 40,
        "scaledHeightPx": 20,
    },
    {
        "id": "party_pier",
        "nameZh": "珠江琶醍 · 有轨电车段",
        "nameEn": "Party Pier & Haizhu Tramway",
        "zone": "south_waterfront",
        "lat": 23.10935,
        "lon": 113.33500,
        "osmRef": "rel/6367822",
        "exclM": (190, 105),
        "realHeightM": 22,
        "scaledHeightPx": 16,
    },
]


def parse_height_m(tags: dict) -> float | None:
    h = tags.get("height")
    if h:
        s = str(h).strip().lower().replace("m", "").replace("米", "").strip()
        try:
            v = float(s)
            if 2.0 <= v <= 650.0:
                return v
        except ValueError:
            pass
    lv = tags.get("building:levels")
    if lv:
        s = str(lv).strip().split(";")[0].split("-")[0]
        try:
            n = float(s)
            if 1.0 <= n <= 130.0:
                return n * 3.4
        except ValueError:
            pass
    return None


def classify_building(east_m: float, south_m: float, tags: dict, area_m2: float, real_h: float | None) -> tuple[str, float, str]:
    """Return (style_class, scaled_hPx, roof_style) strictly subordinate to hero supertalls (max 78 px)."""
    btype = (tags.get("building") or "yes").lower()
    name = tags.get("name", "")
    # Deterministic micro-jitter from building coordinates/name
    seed = int(hashlib.md5(f"{east_m:.0f},{south_m:.0f},{name}".encode()).hexdigest()[:6], 16)
    jitter = ((seed % 100) / 100.0)  # 0..1

    # Prominent regional skyline towers (strictly capped 60-78 px, well under CITIC 110 / IFC 124 / CTF 148 / Canton 180)
    regional_peaks = {
        "广晟国际大厦": ("cbd_glass", 78.0, "crown"),
        "越秀金融中心": ("cbd_glass", 74.0, "crown"),
        "珠江城大厦": ("cbd_glass", 72.0, "crown"),
        "利通广场": ("cbd_glass", 70.0, "crown"),
        "富力盈凯广场": ("cbd_stone", 68.0, "crown"),
        "富力中心": ("cbd_stone", 62.0, "stepped"),
        "凯华国际中心": ("cbd_glass", 64.0, "crown"),
        "太古汇二座": ("cbd_glass", 64.0, "stepped"),
        "太古汇一座": ("cbd_glass", 56.0, "stepped"),
        "维多利广场": ("commercial", 62.0, "crown"),
        "天河城大厦": ("cbd_glass", 60.0, "crown"),
        "IGC 天汇广场": ("commercial", 44.0, "stepped"),
        "赤岗塔": ("haizhu_block", 32.0, "crown"),
    }
    for key, val in regional_peaks.items():
        if key in name:
            # Avoid making low retail podiums of Taikoo Hui/Victory tall if levels<=10
            if real_h is not None and real_h < 40.0 and key in ("维多利广场", "太古汇"):
                break
            return val

    # 1. Ersha Island (villas & cultural pavilions)
    if -1540 <= east_m <= -340 and 960 <= south_m <= 1460:
        h_m = real_h if real_h is not None else (15.0 if area_m2 > 1400 else 9.0 + jitter * 5.0)
        h_px = max(8.0, min(18.0, 5.0 + h_m * 0.42))
        return "er_sha_villa", round(h_px, 1), ("garden" if area_m2 > 1200 else "pitched")

    # 2. Haizhu South Bank (south of Pearl River)
    if south_m > 1480:
        h_m = real_h if real_h is not None else (46.0 if area_m2 < 1400 else 28.0 + jitter * 28.0)
        h_px = max(12.0, min(40.0, 7.0 + (h_m ** 0.72) * 1.48))
        style = "commercial" if btype in ("commercial", "retail", "office", "hotel") else "haizhu_block"
        roof = "stepped" if h_px > 28 else ("garden" if jitter > 0.72 else "flat")
        return style, round(h_px, 1), roof

    # 3. Zhujiang New Town CBD (Huangpu Ave S=-630m to Linjiang Ave S=+920m)
    if -650 <= south_m <= 980:
        in_core_cbd = -780 <= east_m <= 1040
        if real_h is not None:
            h_m = real_h
        elif in_core_cbd:
            h_m = 62.0 + jitter * 145.0 if area_m2 > 850 else 42.0 + jitter * 78.0
        else:
            h_m = 36.0 + jitter * 72.0
        # Sub-linear scaling capped strictly at 76 px (well below CITIC 110 / IFC 124 / CTF 148)
        h_px = max(12.0, min(76.0, 7.5 + (h_m ** 0.74) * 1.06))
        if btype in ("apartments", "residential") or (not in_core_cbd and jitter < 0.45):
            style = "residential"
        elif jitter > 0.40 or btype in ("office", "commercial", "hotel"):
            style = "cbd_glass" if jitter > 0.36 else "cbd_stone"
        else:
            style = "cbd_stone"
        roof = "crown" if h_px >= 52 else ("stepped" if h_px >= 32 else "flat")
        return style, round(h_px, 1), roof

    # 4. Liuyun Xiaoqu (六运小区) authentic 6-8 story low-rise walk-up belt flanking tianhe_south_promenade
    if -1150 <= south_m <= -615 and -230 <= east_m <= 230:
        if real_h is None or real_h < 80.0:
            h_px = round(12.0 + jitter * 4.0, 1)  # 12.0..16.0 px (6-8F residential walk-ups)
            roof = "garden" if jitter > 0.72 else "flat"
            return "residential", h_px, roof

    # 5. Tianhe Commercial & North Axis (north of Huangpu Ave)
    if real_h is not None:
        h_m = real_h
    elif abs(east_m) < 880 and -1650 <= south_m <= -650:
        h_m = 48.0 + jitter * 115.0  # Tianhe Road / Tiyu West / Tiyu East / Taikoo Hui towers
    else:
        h_m = 30.0 + jitter * 78.0
    h_px = max(12.0, min(64.0, 7.0 + (h_m ** 0.73) * 1.04))
    if btype in ("apartments", "residential") or abs(east_m) > 680:
        style = "residential" if jitter < 0.58 else "commercial"
    else:
        style = "commercial" if jitter < 0.52 else "cbd_glass"
    roof = "crown" if h_px >= 46 else ("stepped" if h_px >= 28 else "flat")
    return style, round(h_px, 1), roof


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    raw_path = root / "data" / "osm_guangzhou_raw.json"
    flank_spec_path = root / "data" / "flank_landmarks_spec.json"
    out_json = root / "data" / "osm_projected.json"
    out_png = root / "proof" / "osm_map_reference.png"
    out_png.parent.mkdir(parents=True, exist_ok=True)

    raw = json.loads(raw_path.read_text(encoding="utf-8"))
    flank_spec = json.loads(flank_spec_path.read_text(encoding="utf-8")) if flank_spec_path.exists() else {"landmarks": [], "heroIntegration": {}}

    # Collect all blocked OSM context IDs (29 duplicates + 3 bugs + Central Tower + Bank of Guangzhou + defensive companion ways)
    blocked_ids_set: set[int] = set()
    bi = flank_spec.get("heroIntegration", {}).get("blockedContextIds", {})
    for group_key in ("duplicate29", "bugFixes", "conflictCleanup"):
        for cid in bi.get(group_key, []):
            if str(cid).startswith("osm_bldg_"):
                blocked_ids_set.add(int(str(cid).replace("osm_bldg_", "")))
    for lm in flank_spec.get("landmarks", []):
        for cid in lm.get("blockedContextIds", []):
            if str(cid).startswith("osm_bldg_"):
                blocked_ids_set.add(int(str(cid).replace("osm_bldg_", "")))
    # Defensive companion/duplicate OSM way IDs so no flank building footprint ever duplicates
    blocked_ids_set.update({
        334124301, 511404891, 735437866,
        319829795, 319829796, 319829793, 240498647,
        585942449, 240498648, 926225616, 926225617,
        319831728, 319831729, 1336813586,
    })

    # Localized world-pixel exclusion circles for all 25 K3.2 flank landmarks (+ sub-tower centers)
    flank_excl_circles: list[tuple[float, float, float, str]] = []
    for lm in flank_spec.get("landmarks", []):
        fwx, fwy = float(lm["world"][0]), float(lm["world"][1])
        rad = float(lm.get("exclRadiusPx", 16.0))
        if lm["id"] == "liede_ancestral_halls":
            # Keep surrounding residential high-rises at 15-21px as real urban-village backdrop
            rad = 14.0
        flank_excl_circles.append((fwx, fwy, rad, lm["id"]))
        for st in lm.get("subTowers", []):
            rx, ry = float(st["rel"][0]), float(st["rel"][1])
            if abs(rx) > 2.0 or abs(ry) > 2.0:
                sub_rad = 11.5 if "Companion" not in st.get("name", "") else 10.0
                flank_excl_circles.append((fwx + rx, fwy + ry, sub_rad, f"{lm['id']}:{st.get('name', '')}"))

    # 1. Build sculpted organic island polygon in meters & world coords (1 Chaikin pass = handcrafted corners)
    island_poly_m = smooth_closed_polygon(ISLAND_POLY_METERS, iterations=1)
    island_poly_w = [(r1(wx), r1(wy)) for em, sm in island_poly_m for wx, wy in [meters_to_world(em, sm)]]

    # 2. Extract Pearl River & Huangpu Yong water polygons (in meters & world coords)
    water_polys_m: list[list[tuple[float, float]]] = []
    water_polys_w: list[dict] = []
    island_polys_m: dict[str, list[tuple[float, float]]] = {}
    island_polys_w: list[dict] = []
    lake_polys_m: list[list[tuple[float, float]]] = []
    lake_polys_w: list[dict] = []

    water_els = raw["layers"]["water_and_islands"]

    # Main Pearl River (REL/65154) & Eastern River (REL/254018) & Huangpu Yong (REL/6367824, WAY/1565582360)
    for el in water_els:
        eid = el["id"]
        if el["type"] == "relation" and eid in (65154, 254018, 6367824):
            outers = [m["geometry"] for m in el["members"] if m["role"] == "outer"]
            chains = stitch_ways(outers, tol=2e-4)
            for ch in chains:
                if len(ch) < 4:
                    continue
                # Close if open (e.g. REL/254018 eastern clip at 113.352..113.357, well east of slice)
                if math.hypot(ch[0][0] - ch[-1][0], ch[0][1] - ch[-1][1]) > 1e-4:
                    ch.append(ch[0])
                pm = [latlon_to_meters(p[0], p[1]) for p in ch]
                pw = [meters_to_world(em, sm) for em, sm in pm]
                pw = simplify_rdp(pw, 0.8)
                water_polys_m.append(pm)
                water_polys_w.append({
                    "id": f"osm_rel_{eid}",
                    "kind": "pearl_river" if eid in (65154, 254018) else "huangpu_yong",
                    "points": [[r1(x), r1(y)] for x, y in pw],
                })
        elif el["type"] == "way" and eid == 1565582360:
            g = el["geometry"]
            pm = [latlon_to_meters(p[0], p[1]) for p in g]
            pw = simplify_rdp([meters_to_world(em, sm) for em, sm in pm], 0.8)
            water_polys_m.append(pm)
            water_polys_w.append({
                "id": f"osm_way_{eid}",
                "kind": "huangpu_yong",
                "points": [[r1(x), r1(y)] for x, y in pw],
            })
        elif el["type"] == "way" and eid in (29327738, 29167398):
            name_key = "ersha_island" if eid == 29327738 else "haixinsha_island"
            g = el["geometry"]
            pm = [latlon_to_meters(p[0], p[1]) for p in g]
            pw = simplify_rdp([meters_to_world(em, sm) for em, sm in pm], 0.8)
            island_polys_m[name_key] = pm
            island_polys_w.append({
                "id": name_key,
                "osmId": eid,
                "nameZh": el["tags"].get("name", name_key),
                "points": [[r1(x), r1(y)] for x, y in pw],
            })
        elif el["type"] == "relation" and eid in (3984726, 7695953):
            # Floating Island Lake (3984726) & Zhujiang Park Lake (7695953)
            kind = "floating_island_lake" if eid == 3984726 else "zhujiang_park_lake"
            outers = [m["geometry"] for m in el["members"] if m["role"] == "outer"]
            inners = [m["geometry"] for m in el["members"] if m["role"] == "inner"]
            for ch in stitch_ways(outers, tol=2e-4):
                pm = [latlon_to_meters(p[0], p[1]) for p in ch]
                pw = simplify_rdp([meters_to_world(em, sm) for em, sm in pm], 0.6)
                lake_polys_m.append(pm)
                holes_w = []
                for ih in inners:
                    hpw = simplify_rdp([latlon_to_world(p[0], p[1]) for p in ih], 0.5)
                    if len(hpw) >= 3:
                        holes_w.append([[r1(x), r1(y)] for x, y in hpw])
                lake_polys_w.append({
                    "id": kind,
                    "osmId": eid,
                    "points": [[r1(x), r1(y)] for x, y in pw],
                    "holes": holes_w,
                })
        elif el["type"] == "way" and eid in (34412236, 312876747, 511475341, 511475342):
            kind_map = {
                34412236: "east_station_waterfall_basin",
                312876747: "opera_house_pond",
                511475341: "haixinsha_water_basin_s",
                511475342: "haixinsha_water_basin_n",
            }
            pm = [latlon_to_meters(p[0], p[1]) for p in el["geometry"]]
            pw = simplify_rdp([meters_to_world(em, sm) for em, sm in pm], 0.5)
            lake_polys_m.append(pm)
            lake_polys_w.append({
                "id": kind_map[eid],
                "osmId": eid,
                "points": [[r1(x), r1(y)] for x, y in pw],
                "holes": [],
            })

    # Add Guangzhou Art Museum circular reflecting pool around WAY/847909993 (23.10376, 113.32072)
    am_em, am_sm = latlon_to_meters(23.10376, 113.32072)
    pool_pts_m = [
        (am_em + 95.0 * math.cos(2 * math.pi * i / 24), am_sm + 88.0 * math.sin(2 * math.pi * i / 24))
        for i in range(24)
    ]
    lake_polys_m.append(pool_pts_m)
    lake_polys_w.append({
        "id": "art_museum_reflecting_pool",
        "osmId": None,
        "points": [[r1(wx), r1(wy)] for em, sm in pool_pts_m for wx, wy in [meters_to_world(em, sm)]],
        "holes": [],
    })

    # 3. Extract Parks & Green Spaces (plus Flower City Square continuous pedestrian green spine!)
    park_polys_w: list[dict] = []
    park_polys_m: list[list[tuple[float, float]]] = []
    for el in raw["layers"]["parks_and_green"]:
        t = el["tags"]
        if el["type"] == "way" and el.get("geometry") and len(el["geometry"]) >= 4:
            g = el["geometry"]
            # Must be roughly closed polygon
            if math.hypot(g[0][0] - g[-1][0], g[0][1] - g[-1][1]) > 0.0015:
                continue
            pm = [latlon_to_meters(p[0], p[1]) for p in g]
            area = poly_area(pm)
            if area < 900.0 or area > 450000.0:
                continue
            # Include any park that overlaps our organic city-slice (e.g. Zhujiang Park on East flank!)
            if not any(point_in_poly(p[0], p[1], island_poly_m) for p in pm):
                continue
            # Skip Haixinsha / Ersha outer polygon here (already in islandPolygons)
            if el["id"] in (29167398, 29327738):
                continue
            pw = simplify_rdp([meters_to_world(em, sm) for em, sm in pm], 0.9)
            if len(pw) >= 3:
                park_polys_m.append(pm)
                park_polys_w.append({
                    "id": f"osm_park_{el['id']}",
                    "name": t.get("name", ""),
                    "kind": t.get("leisure") or t.get("landuse") or "park",
                    "points": [[r1(x), r1(y)] for x, y in pw],
                })

    # Ensure continuous pedestrian green spine & central axis promenade (Parc Central -> Tianhe South -> Flower City Square)
    # 1) Wide Flower City Square pedestrian spine (Huangpu Ave S=-630m to Linjiang Ave S=+910m, ~180-204m wide)
    fcs_spine_m = [
        (-92, -625),
        (92, -625),
        (104, -180),
        (108, 220),
        (104, 520),
        (98, 905),
        (-98, 905),
        (-104, 520),
        (-108, 220),
        (-104, -180),
    ]
    fcs_paving_m = [
        (-34, -625),
        (34, -625),
        (42, 220),
        (48, 420),
        (38, 905),
        (-38, 905),
        (-48, 420),
        (-42, 220),
    ]
    # 2) Tianhe South Central Axis Pedestrian Promenade (Parc Central S=-1120m -> Huangpu Ave S=-625m, 76m wide)
    tianhe_south_prom_m = [
        (-38, -1120),
        (38, -1120),
        (38, -625),
        (-38, -625),
    ]
    tianhe_south_paving_m = [
        (-18, -1120),
        (18, -1120),
        (18, -625),
        (-18, -625),
    ]
    # 3) Teemall - Parc Central - Grandview Mall trio breathing corridors (south promenade + two N-S lanes)
    trio_south_plaza_m = [
        (-335, -1095),
        (375, -1095),
        (375, -985),
        (-335, -985),
    ]
    trio_west_lane_m = [
        (-142, -1345),
        (-86, -1345),
        (-86, -985),
        (-142, -985),
    ]
    trio_east_lane_m = [
        (84, -1345),
        (140, -1345),
        (140, -985),
        (84, -985),
    ]

    def poly_m_to_w(pts_m: list[tuple[float, float]]) -> list[list[float]]:
        return [[r1(wx), r1(wy)] for em, sm in pts_m for wx, wy in [meters_to_world(em, sm)]]

    central_axis_promenade = {
        "meridianLon": LON0,
        "segments": [
            {
                "id": "tianhe_south_promenade",
                "nameZh": "天河南中轴步行街",
                "nameEn": "Tianhe South Central Axis Promenade",
                "kind": "pedestrian_promenade",
                "widthM": 76,
                "points": poly_m_to_w(tianhe_south_prom_m),
                "pavingPoints": poly_m_to_w(tianhe_south_paving_m),
            },
            {
                "id": "trio_south_plaza",
                "nameZh": "天河城·天环·正佳南侧步行带",
                "nameEn": "Teemall-Parc Central-Grandview South Promenade",
                "kind": "trio_breathing_plaza",
                "points": poly_m_to_w(trio_south_plaza_m),
            },
            {
                "id": "trio_west_lane",
                "nameZh": "天河城大道步行间隔",
                "nameEn": "Teemall-Parc Central Pedestrian Gap",
                "kind": "trio_separator",
                "points": poly_m_to_w(trio_west_lane_m),
            },
            {
                "id": "trio_east_lane",
                "nameZh": "正佳大街步行间隔",
                "nameEn": "Parc Central-Grandview Pedestrian Gap",
                "kind": "trio_separator",
                "points": poly_m_to_w(trio_east_lane_m),
            },
            {
                "id": "flower_city_square_promenade",
                "nameZh": "花城广场中轴绿带",
                "nameEn": "Flower City Square Central Green Spine",
                "kind": "flower_city_spine",
                "widthM": 200,
                "points": poly_m_to_w(fcs_spine_m),
                "pavingPoints": poly_m_to_w(fcs_paving_m),
            },
        ],
    }

    park_polys_m.append(fcs_spine_m)
    park_polys_w.append({
        "id": "flower_city_square_spine",
        "name": "花城广场中轴绿带",
        "kind": "civic_spine",
        "points": poly_m_to_w(fcs_spine_m),
    })
    park_polys_m.append(tianhe_south_prom_m)
    park_polys_w.append({
        "id": "tianhe_south_central_axis_promenade",
        "name": "天河南中轴步行绿带",
        "kind": "civic_spine",
        "points": poly_m_to_w(tianhe_south_prom_m),
    })

    # Ensure Tianhe Sports Center green park ring & East Station green plaza
    tsc_park_m = [
        (-255, -2140),
        (260, -2140),
        (260, -1420),
        (-255, -1420),
    ]
    park_polys_m.append(tsc_park_m)
    park_polys_w.append({
        "id": "tianhe_sports_park_pad",
        "name": "天河体育中心绿地",
        "kind": "sports_park",
        "points": [[r1(wx), r1(wy)] for em, sm in tsc_park_m for wx, wy in [meters_to_world(em, sm)]],
    })

    east_plaza_m = [
        (-130, -2800),
        (130, -2800),
        (130, -2420),
        (-130, -2420),
    ]
    park_polys_m.append(east_plaza_m)
    park_polys_w.append({
        "id": "east_station_green_plaza",
        "name": "东站绿化广场",
        "kind": "civic_plaza",
        "points": [[r1(wx), r1(wy)] for em, sm in east_plaza_m for wx, wy in [meters_to_world(em, sm)]],
    })

    # 4. Extract Real Road Network, Bridges & Haizhu Tramway
    roads_out: list[dict] = []
    road_segs_m: list[tuple[float, float, float, float, float]] = []  # (x1,y1,x2,y2,half_width_m)

    for el in raw["layers"]["roads_bridges_tram"]:
        if el["type"] != "way" or not el.get("geometry") or len(el["geometry"]) < 2:
            continue
        t = el["tags"]
        # Exclude underground tunnels & subterranean layers
        if t.get("tunnel") in ("yes", "building_passage") or str(t.get("layer", "0")).startswith("-"):
            continue
        hw = t.get("highway", "")
        rw = t.get("railway", "")
        name = t.get("name", "")
        is_bridge = t.get("bridge") in ("yes", "viaduct") or t.get("man_made") == "bridge"

        if rw == "tram":
            cat = "tram"
            half_w_m = 10.0
        elif any(k in name for k in ("海心桥", "广州大桥", "猎德大桥", "海心沙亚运公园")):
            cat = "bridge"
            half_w_m = 16.0
        elif hw in ("motorway", "trunk", "motorway_link", "trunk_link"):
            cat = "bridge" if is_bridge else "expressway"
            half_w_m = 22.0
        elif hw in ("primary", "primary_link"):
            cat = "bridge" if is_bridge else "avenue"
            half_w_m = 18.0
        elif hw in ("secondary", "secondary_link", "tertiary", "tertiary_link"):
            cat = "bridge" if is_bridge else "street"
            half_w_m = 13.0
        else:
            continue

        # Ensure NO N-S car road cuts through Flower City Square open pedestrian spine
        pm = [latlon_to_meters(p[0], p[1]) for p in el["geometry"]]
        # Keep only segments whose midpoint is near/inside islandPolygon
        kept_pts_m: list[tuple[float, float]] = []
        for p in pm:
            # Skip any stray way running N-S right down the middle of Flower City Square
            if cat in ("avenue", "street", "expressway") and abs(p[0]) < 78 and -580 < p[1] < 880:
                # Allow Huacheng Avenue (E-W crossing near S=+230m, lat~23.1219)
                if not (170 <= p[1] <= 290):
                    continue
            kept_pts_m.append(p)
        if len(kept_pts_m) < 2:
            continue

        # Filter to island bounds (with slight margin so avenues reach edge cleanly)
        inside_any = any(point_in_poly(p[0], p[1], island_poly_m) for p in kept_pts_m)
        if not inside_any:
            continue

        # Record road segments for building collision avoidance
        for i in range(len(kept_pts_m) - 1):
            x1, y1 = kept_pts_m[i]
            x2, y2 = kept_pts_m[i + 1]
            if point_in_poly(0.5 * (x1 + x2), 0.5 * (y1 + y2), island_poly_m):
                road_segs_m.append((x1, y1, x2, y2, half_w_m))

        pw = simplify_rdp([meters_to_world(em, sm) for em, sm in kept_pts_m], 0.9)
        if len(pw) >= 2:
            roads_out.append({
                "id": f"osm_way_{el['id']}",
                "category": cat,
                "name": name,
                "points": [[r1(x), r1(y)] for x, y in pw],
            })

    # 5. Project all 21 Hero Landmarks (note: F08 pearl_river_tower replaces cbd_west_cluster in-place)
    hero_out: list[dict] = []
    hero_excl: list[tuple[float, float, float, float]] = []  # (em, sm, rx, ry)
    replaced_heroes = {lm["replacesHero"] for lm in flank_spec.get("landmarks", []) if lm.get("replacesHero")}
    for h in HERO_SPECS:
        em, sm = latlon_to_meters(h["lat"], h["lon"])
        wx, wy = meters_to_world(em, sm)
        cx, cy = world_to_canvas(wx, wy)
        if h["id"] not in replaced_heroes:
            hero_excl.append((em, sm, h["exclM"][0], h["exclM"][1]))
        hero_out.append({
            "id": h["id"],
            "nameZh": h["nameZh"],
            "nameEn": h["nameEn"],
            "zone": h["zone"],
            "osmRef": h["osmRef"],
            "geo": [h["lat"], h["lon"]],
            "meters": [r1(em), r1(sm)],
            "world": [r1(wx), r1(wy)],
            "canvas": [r1(cx), r1(cy)],
            "realHeightM": h["realHeightM"],
            "scaledHeightPx": h["scaledHeightPx"],
        })

    # Helper: check if point (em, sm) is in water (river minus islands, or lake)
    def in_water_m(em: float, sm: float) -> bool:
        for ip in island_polys_m.values():
            if point_in_poly(em, sm, ip):
                # Inside Ersha or Haixinsha island: still check internal basins
                for lp in lake_polys_m:
                    if point_in_poly(em, sm, lp):
                        return True
                return False
        for wp in water_polys_m:
            if point_in_poly(em, sm, wp):
                return True
        for lp in lake_polys_m:
            if point_in_poly(em, sm, lp):
                return True
        return False

    # 6. Extract & Curate ~750-950 Real OSM Context Buildings inside the Organic Cutout
    # Collect major open-park & central-axis exclusion polygons so context buildings never encroach
    protected_parks_m: list[list[tuple[float, float]]] = [
        fcs_spine_m,
        tianhe_south_prom_m,
        trio_south_plaza_m,
        trio_west_lane_m,
        trio_east_lane_m,
        tsc_park_m,
        east_plaza_m,
    ]
    for pk_el in raw["layers"]["parks_and_green"]:
        if pk_el["type"] != "way" or not pk_el.get("geometry") or len(pk_el["geometry"]) < 4:
            continue
        pkn = pk_el["tags"].get("name", "")
        pk_kind = pk_el["tags"].get("leisure", "")
        if pk_el["id"] in (80912583, 243319596, 29162424, 313828793) or pk_kind in ("stadium", "pitch") or any(
            k in pkn for k in ("珠江公园", "花城广场", "艺术公园", "传祺公园", "宏城公园", "天河体育", "广州塔广场", "东站绿化")
        ):
            pm_pk = [latlon_to_meters(p[0], p[1]) for p in pk_el["geometry"]]
            if poly_area(pm_pk) >= 1200.0:
                protected_parks_m.append(pm_pk)

    candidates: list[dict] = []
    blocked_by_id_hits = 0
    blocked_by_flank_circle_hits = 0
    for el in raw["layers"]["buildings"]:
        if el["type"] != "way" or not el.get("geometry") or len(el["geometry"]) < 4:
            continue
        if el["id"] in blocked_ids_set:
            blocked_by_id_hits += 1
            continue
        t = el["tags"]
        if not t.get("building"):
            continue
        if str(t.get("layer", "0")).startswith("-"):
            continue
        if t.get("building") in ("train_station", "roof", "bridge", "tunnel", "shed", "kiosk", "toilets"):
            continue

        pm = [latlon_to_meters(p[0], p[1]) for p in el["geometry"]]
        area = poly_area(pm)
        xs = [p[0] for p in pm]
        ys = [p[1] for p in pm]
        em = 0.5 * (min(xs) + max(xs))
        sm = 0.5 * (min(ys) + max(ys))
        is_ersha = ("ersha_island" in island_polys_m and point_in_poly(em, sm, island_polys_m["ersha_island"]))
        min_area = 90.0 if is_ersha else 115.0
        if area < min_area or area > 24000.0:
            continue

        span_e = max(xs) - min(xs)
        span_s = max(ys) - min(ys)
        min_span = 9.0 if is_ersha else 10.5
        if span_e < min_span or span_s < min_span or span_e > 210.0 or span_s > 210.0:
            continue

        # Must be strictly inside organic cutout with clean rim margin
        if not point_in_poly(em, sm, island_poly_m):
            continue
        if dist_to_poly_edge(em, sm, island_poly_m) < (24.0 if is_ersha else 30.0):
            continue

        # Exclude Pearl River water, lakes, and protected open parks/plazas/central-axis promenade
        if in_water_m(em, sm):
            continue
        if any(point_in_poly(em, sm, pk) for pk in protected_parks_m):
            continue
        # Strict envelope clearance along the entire Central Axis Promenade & Teemall-Parc-Grandview Trio
        half_e = 0.5 * min(span_e, 90.0)
        half_s = 0.5 * min(span_s, 90.0)
        # (a) Tianhe South pedestrian spine (lat 23.1342 -> 23.1296): +-38m clear promenade + footprint setback
        if -1135 <= sm <= -615 and (abs(em) - half_e) < 42.0:
            continue
        # (b) Flower City Square wide central green spine (lat 23.1297 -> 23.1158): +-92..108m clear spine
        if -625 <= sm <= 915 and (abs(em) - half_e) < 92.0:
            continue
        # (c) Teemall - Parc Central - Grandview Mall trio south breathing plaza (Tianhe South 1st Rd)
        if -345 <= em <= 385 and -1105 <= (sm + half_s) and (sm - half_s) <= -980:
            if -1115 <= sm <= -975:
                continue
        # Keep Zhujiang Park lawn completely clean
        if 1050 <= em <= 1650 and -80 <= sm <= 380:
            continue

        # Exclude all 21 hero landmark zones
        hit_hero = False
        for hem, hsm, rx, ry in hero_excl:
            if abs(em - hem) < rx and abs(sm - hsm) < ry:
                hit_hero = True
                break
        if hit_hero:
            continue

        # Exclude Haixinsha Island entirely (owned by Haixinsha hero sprite)
        if "haixinsha_island" in island_polys_m and point_in_poly(em, sm, island_polys_m["haixinsha_island"]):
            continue

        # Exclude buildings sitting directly on major road/bridge centerlines
        on_road = False
        for x1, y1, x2, y2, hw in road_segs_m:
            if em < min(x1, x2) - hw - 8 or em > max(x1, x2) + hw + 8:
                continue
            if sm < min(y1, y2) - hw - 8 or sm > max(y1, y2) + hw + 8:
                continue
            if point_seg_dist(em, sm, x1, y1, x2, y2) < hw * 0.65:
                on_road = True
                break
        if on_road:
            continue

        real_h = parse_height_m(t)
        style, h_px, roof = classify_building(em, sm, t, area, real_h)
        wx, wy = meters_to_world(em, sm)

        # Exclude any context building inside the localized exclusion circles of the 25 K3.2 flank landmarks
        hit_flank = False
        for fwx, fwy, frad, _fid in flank_excl_circles:
            if abs(wx - fwx) < frad and abs(wy - fwy) < frad and math.hypot(wx - fwx, wy - fwy) < frad:
                hit_flank = True
                break
        if hit_flank:
            blocked_by_flank_circle_hits += 1
            continue

        # Crisp miniature isometric footprint half-extents (avoiding bloated overlapping footprints)
        du = max(3.5, min(12.5, 0.5 * span_e * ISO_UNITS_PER_METER * 0.80))
        dv = max(3.5, min(12.5, 0.5 * span_s * ISO_UNITS_PER_METER * 0.80))

        # Priority score: named / real-height / prominent towers win spatial deduplication
        prio = (1000.0 if t.get("name") else 0.0) + (400.0 if real_h else 0.0) + h_px * 6.0 + min(area, 4000.0) * 0.02

        # Granular 10-subzone bucketing so EVERY West & East flank fills richly
        if is_ersha:
            zbucket = "ersha"
        elif sm < -1900:
            zbucket = "tianhe_north_e" if em >= 0 else "tianhe_north_w"
        elif sm < -1000:
            zbucket = "tianhe_core_e" if em >= 0 else "tianhe_core_w"
        elif sm < -550:
            zbucket = "tiyu_huangpu_e" if em >= 0 else "tiyu_huangpu_w"
        elif sm <= 980:
            zbucket = "cbd_east" if em >= 0 else "cbd_west"
        else:
            zbucket = "haizhu_east" if em >= 100 else "haizhu_west"

        candidates.append({
            "osmId": el["id"],
            "name": t.get("name", ""),
            "em": em,
            "sm": sm,
            "spanE": min(span_e, 110.0),
            "spanS": min(span_s, 110.0),
            "wx": wx,
            "wy": wy,
            "du": du,
            "dv": dv,
            "realHeightM": round(real_h, 1) if real_h else None,
            "hPx": h_px,
            "style": style,
            "roof": roof,
            "prio": prio,
            "zbucket": zbucket,
        })

    # Footprint-aware non-overlap selection across all 10 subzones -> target ~780-920 crisp real OSM buildings!
    zone_quotas = {
        "ersha": 24,
        "tianhe_north_w": 80,
        "tianhe_north_e": 90,
        "tianhe_core_w": 75,
        "tianhe_core_e": 105,
        "tiyu_huangpu_w": 68,
        "tiyu_huangpu_e": 115,
        "cbd_west": 145,
        "cbd_east": 155,
        "haizhu_west": 58,
        "haizhu_east": 70,
    }
    selected: list[dict] = []
    zone_counts: dict[str, int] = {}
    for zname, quota in zone_quotas.items():
        z_cands = [c for c in candidates if c["zbucket"] == zname]
        z_cands.sort(key=lambda b: b["prio"], reverse=True)
        picked = 0
        pad_m = 6.0 if zname == "ersha" else 7.5
        for c in z_cands:
            if picked >= quota:
                break
            overlaps = False
            hw_c = max(12.0, 0.42 * c["spanE"])
            hd_c = max(12.0, 0.42 * c["spanS"])
            for s in selected:
                hw_s = max(12.0, 0.42 * s["spanE"])
                hd_s = max(12.0, 0.42 * s["spanS"])
                if abs(c["em"] - s["em"]) < (hw_c + hw_s + pad_m) and abs(c["sm"] - s["sm"]) < (hd_c + hd_s + pad_m):
                    overlaps = True
                    break
            if not overlaps:
                selected.append(c)
                picked += 1
        zone_counts[zname] = picked

    # Sort back-to-front by isometric depth (wy) for clean painter's order
    selected.sort(key=lambda b: (b["wy"], b["wx"]))
    context_out = [
        {
            "id": f"osm_bldg_{b['osmId']}",
            "name": b["name"],
            "cx": r1(b["wx"]),
            "cy": r1(b["wy"]),
            "du": r1(b["du"]),
            "dv": r1(b["dv"]),
            "hPx": b["hPx"],
            "realHeightM": b["realHeightM"],
            "style": b["style"],
            "roof": b["roof"],
        }
        for b in selected
    ]

    # 7. Write osm_projected.json
    projected = {
        "meta": {
            "source": "OpenStreetMap (ODbL) projected for Guangzhou New Central Axis v2",
            "projection": {
                "type": "iso_2to1_uniform_metric",
                "orientation": "compass_accurate_A",
                "lat0": LAT0,
                "lon0": LON0,
                "metersPerDegLat": M_PER_DEG_LAT,
                "metersPerDegLon": round(M_PER_DEG_LON, 2),
                "isoUnitsPerMeter": ISO_UNITS_PER_METER,
                "metersPerUnit": round(METERS_PER_UNIT, 4),
                "tileSizePx": [32, 16],
                "metersPerTile": round(16.0 * METERS_PER_UNIT, 2),
                "formula": {
                    "eastM": "(lon - lon0) * metersPerDegLon",
                    "southM": "(lat0 - lat) * metersPerDegLat",
                    "wx": "(eastM - southM) * isoUnitsPerMeter",
                    "wy": "0.5 * (eastM + southM) * isoUnitsPerMeter",
                    "canvasX": "wx - origin[0]",
                    "canvasY": "wy - origin[1]",
                },
            },
            "canvas": {
                "width": CANVAS_W,
                "height": CANVAS_H,
                "origin": [ORIGIN_X, ORIGIN_Y],
                "anchor": [ANCHOR_X, ANCHOR_Y],
                "cliffHeight": 26,
                "riverDrop": 5,
            },
            "stats": {
                "waterPolygons": len(water_polys_w),
                "islandPolygons": len(island_polys_w),
                "lakePolygons": len(lake_polys_w),
                "parkPolygons": len(park_polys_w),
                "roads": len(roads_out),
                "heroLandmarks": len(hero_out),
                "flankLandmarks": len(flank_spec.get("landmarks", [])),
                "contextBuildings": len(context_out),
                "blockedContextIdsConfigured": len(blocked_ids_set),
                "blockedByIdHits": blocked_by_id_hits,
                "blockedByFlankCircles": blocked_by_flank_circle_hits,
            },
        },
        "islandPolygon": [[x, y] for x, y in island_poly_w],
        "waterPolygons": water_polys_w,
        "islandPolygons": island_polys_w,
        "lakePolygons": lake_polys_w,
        "parkPolygons": park_polys_w,
        "centralAxisPromenade": central_axis_promenade,
        "roads": roads_out,
        "heroLandmarks": hero_out,
        "flankLandmarks": flank_spec.get("landmarks", []),
        "contextBuildings": context_out,
    }

    with out_json.open("w", encoding="utf-8") as f:
        json.dump(projected, f, ensure_ascii=False, separators=(",", ":"))

    # 8. Render high-contrast 2:1 isometric verification reference map (1792x1152)
    render_reference_map(projected, out_png)

    # Print summary stats
    style_counts: dict[str, int] = {}
    for b in context_out:
        style_counts[b["style"]] = style_counts.get(b["style"], 0) + 1
    max_ctx_h = max((b["hPx"] for b in context_out), default=0)

    print(f"Saved {out_json} ({out_json.stat().st_size / 1024:.1f} KB)")
    print(f"Saved {out_png} ({CANVAS_W}x{CANVAS_H})")
    print(f"Stats: water={len(water_polys_w)}, islands={len(island_polys_w)}, lakes={len(lake_polys_w)}, "
          f"parks={len(park_polys_w)}, roads={len(roads_out)}, heroes={len(hero_out)}, "
          f"flanks={len(flank_spec.get('landmarks', []))}, context={len(context_out)}")
    print(f"Blocked: configured_ids={len(blocked_ids_set)}, id_hits={blocked_by_id_hits}, circle_hits={blocked_by_flank_circle_hits}")
    print(f"Context styles: {style_counts} | max context hPx={max_ctx_h}")
    print(f"Context subzones: {zone_counts}")
    return 0


def render_reference_map(proj: dict, out_png: Path) -> None:
    w, h = CANVAS_W, CANVAS_H
    img = Image.new("RGBA", (w, h), (242, 236, 222, 255))  # Warm paper backdrop
    draw = ImageDraw.Draw(img, "RGBA")

    # Subtle paper grid lines
    for gx in range(0, w, 64):
        draw.line([(gx, 0), (gx, h)], fill=(230, 222, 206, 180), width=1)
    for gy in range(0, h, 64):
        draw.line([(0, gy), (w, gy)], fill=(230, 222, 206, 180), width=1)

    island_c = [world_to_canvas(x, y) for x, y in proj["islandPolygon"]]

    # Create island mask for clipping terrain, river, parks, roads cleanly to organic cutout
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).polygon(island_c, fill=255)

    # Drop shadow & cliff cutaway rim under island
    cliff = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    cd = ImageDraw.Draw(cliff)
    shadow_c = [(x + 8, y + 32) for x, y in island_c]
    cd.polygon(shadow_c, fill=(72, 62, 52, 55))
    for dz in range(24, 0, -2):
        col = (158, 138, 114, 255) if dz > 12 else (196, 178, 152, 255)
        cd.polygon([(x, y + dz) for x, y in island_c], fill=col)
    img.alpha_composite(cliff)

    # Layer inside organic cutout
    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer, "RGBA")

    # Urban paper ground fill
    ld.polygon(island_c, fill=(224, 217, 202, 255))

    # Parks & green spaces
    for pk in proj["parkPolygons"]:
        pts = [world_to_canvas(x, y) for x, y in pk["points"]]
        if len(pts) >= 3:
            col = (124, 178, 108, 235) if pk["kind"] in ("civic_spine", "sports_park") else (140, 188, 122, 215)
            ld.polygon(pts, fill=col, outline=(96, 148, 86, 190))

    # Central Axis Pedestrian Promenade (pale granite pedestrian spine + trio breathing plazas)
    prom = proj.get("centralAxisPromenade", {})
    for seg in prom.get("segments", []):
        if seg["kind"] in ("trio_breathing_plaza", "trio_separator"):
            pts = [world_to_canvas(x, y) for x, y in seg["points"]]
            if len(pts) >= 3:
                ld.polygon(pts, fill=(238, 231, 214, 240), outline=(188, 178, 158, 210))
        if seg.get("pavingPoints"):
            ppts = [world_to_canvas(x, y) for x, y in seg["pavingPoints"]]
            if len(ppts) >= 3:
                ld.polygon(ppts, fill=(240, 234, 218, 245), outline=(176, 168, 148, 210))

    # Pearl River water polygons (teal)
    for wp in proj["waterPolygons"]:
        pts = [world_to_canvas(x, y) for x, y in wp["points"]]
        if len(pts) >= 3:
            col = (56, 154, 170, 255) if wp["kind"] == "pearl_river" else (74, 168, 180, 255)
            ld.polygon(pts, fill=col, outline=(36, 118, 134, 255))

    # River islands punched cleanly back on top of Pearl River (Ersha + Haixinsha)
    for isl in proj["islandPolygons"]:
        pts = [world_to_canvas(x, y) for x, y in isl["points"]]
        if len(pts) >= 3:
            fill_c = (132, 186, 114, 255) if isl["id"] == "ersha_island" else (214, 208, 192, 255)
            ld.polygon(pts, fill=fill_c, outline=(120, 112, 96, 255))

    # Lakes & reflecting pools (Floating Island Lake with flower islands, Art Museum pool, East Station basin)
    for lk in proj["lakePolygons"]:
        pts = [world_to_canvas(x, y) for x, y in lk["points"]]
        if len(pts) >= 3:
            ld.polygon(pts, fill=(76, 176, 196, 255), outline=(44, 132, 152, 255))
            for hole in lk.get("holes", []):
                hpts = [world_to_canvas(x, y) for x, y in hole]
                if len(hpts) >= 3:
                    ld.polygon(hpts, fill=(134, 186, 112, 255))

    # Real road network & Haizhu Tramway
    road_styles = {
        "street": ((166, 162, 154, 210), 2),
        "avenue": ((132, 130, 126, 235), 4),
        "expressway": ((104, 102, 100, 245), 6),
        "tram": ((42, 168, 94, 255), 3),
        "bridge": ((248, 244, 232, 255), 5),
    }
    for cat in ("street", "avenue", "expressway", "tram", "bridge"):
        col, width = road_styles[cat]
        for rd in proj["roads"]:
            if rd["category"] != cat:
                continue
            pts = [world_to_canvas(x, y) for x, y in rd["points"]]
            if len(pts) >= 2:
                ld.line(pts, fill=col, width=width)

    # Context buildings (3D isometric prisms shaded by height & style!)
    style_colors = {
        "cbd_glass": ((124, 166, 194), (92, 132, 160), (156, 196, 222)),
        "cbd_stone": ((188, 176, 156), (148, 136, 118), (214, 204, 186)),
        "commercial": ((196, 166, 138), (156, 126, 100), (222, 194, 168)),
        "residential": ((194, 186, 172), (154, 146, 132), (218, 212, 200)),
        "er_sha_villa": ((214, 196, 172), (176, 154, 128), (234, 218, 196)),
        "haizhu_block": ((186, 170, 154), (146, 130, 116), (210, 196, 182)),
    }
    for b in proj["contextBuildings"]:
        cx, cy = world_to_canvas(b["cx"], b["cy"])
        du, dv = b["du"], b["dv"]
        bh = max(4.0, b["hPx"] * 0.48)  # compact preview height so map & labels stay ultra-legible
        c_left, c_right, c_top = style_colors.get(b["style"], style_colors["residential"])
        # Darken slightly for taller towers so height hierarchy pops visually
        shade = max(0.76, 1.0 - b["hPx"] / 260.0)
        c_left = tuple(int(v * shade) for v in c_left) + (245,)
        c_right = tuple(int(v * shade) for v in c_right) + (245,)
        c_top = tuple(int(min(255, v * (0.92 + b["hPx"] / 320.0))) for v in c_top) + (250,)

        # Isometric diamond base corners: N=(du-dv?), wait: +u=(+1,+0.5), +v=(-1,+0.5)
        # Top/North=(-du,-dv), East=(+du,-dv), South=(+du,+dv), West=(-du,+dv)
        pN = (cx + (-du) - (-dv), cy + 0.5 * (-du - dv))
        pE = (cx + (du) - (-dv), cy + 0.5 * (du - dv))
        pS = (cx + (du) - (dv), cy + 0.5 * (du + dv))
        pW = (cx + (-du) - (dv), cy + 0.5 * (-du + dv))
        tN = (pN[0], pN[1] - bh)
        tE = (pE[0], pE[1] - bh)
        tS = (pS[0], pS[1] - bh)
        tW = (pW[0], pW[1] - bh)

        # Left (SW) face, Right (SE) face, Top face
        ld.polygon([pW, pS, tS, tW], fill=c_left, outline=(72, 68, 64, 150))
        ld.polygon([pS, pE, tE, tS], fill=c_right, outline=(60, 56, 52, 160))
        ld.polygon([tN, tE, tS, tW], fill=c_top, outline=(72, 68, 64, 150))

    # Composite clipped organic slice onto backdrop
    clipped = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    clipped.paste(layer, (0, 0), mask)
    img.alpha_composite(clipped)

    # Crisp cutout border
    draw.line(island_c + [island_c[0]], fill=(88, 76, 64, 240), width=3)

    # Axis meridian reference dashed line (113.3193°E)
    ax0 = world_to_canvas(*latlon_to_world(23.1505, LON0))
    ax1 = world_to_canvas(*latlon_to_world(23.1015, LON0))
    draw.line([ax0, ax1], fill=(216, 68, 56, 120), width=2)

    # Draw 21 Hero Landmark markers + vertical height stems + clear labels
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 12)
        font_title = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 18)
        font_small = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf", 12)
    except OSError:
        font = ImageFont.load_default()
        font_title = font
        font_small = font

    short_labels = {
        "east_station_waterfall": "1.EastStnWF",
        "citic_plaza": "2.CITIC(110)",
        "tianhe_sports_center": "3.SportsCtr",
        "parc_central": "4.ParcCtr",
        "teemall": "5.Teemall",
        "grandview_mall": "6.Grandview",
        "gz_ifc_west": "7.IFC-W(124)",
        "ctf_east_tower": "8.CTF-E(148)",
        "cbd_west_cluster": "9.CBD-W",
        "cbd_east_cluster": "10.CBD-E",
        "childrens_palace": "11.ChildPal",
        "gz_library": "12.Library",
        "gz_opera_house": "13.Opera",
        "gd_museum": "14.GDMus",
        "haixinsha": "15.Haixinsha",
        "gz_bridge": "16.GZBridge",
        "haixin_bridge": "17.HaixinBr",
        "liede_bridge": "18.LiedeBr",
        "canton_tower": "19.CantonTwr(180)",
        "gz_art_museum": "20.ArtMus",
        "party_pier": "21.PartyPier",
    }
    label_offsets = {
        "east_station_waterfall": (12, -16),
        "citic_plaza": (12, -55),
        "tianhe_sports_center": (16, -8),
        "parc_central": (0, -24),
        "teemall": (-88, -22),
        "grandview_mall": (14, 4),
        "gz_ifc_west": (-96, -54),
        "ctf_east_tower": (12, -62),
        "cbd_west_cluster": (-84, -36),
        "cbd_east_cluster": (12, -32),
        "childrens_palace": (-94, -14),
        "gz_library": (12, -10),
        "gz_opera_house": (-80, 12),
        "gd_museum": (14, 10),
        "haixinsha": (14, 12),
        "gz_bridge": (-92, -16),
        "haixin_bridge": (-98, 12),
        "liede_bridge": (12, -26),
        "canton_tower": (-138, -118),
        "gz_art_museum": (12, 12),
        "party_pier": (12, 8),
    }

    for lm in proj["heroLandmarks"]:
        cx, cy = lm["canvas"]
        sh = lm["scaledHeightPx"]
        stem_h = min(130, sh * 0.65)
        is_supertall = sh >= 100
        pin_col = (212, 42, 62, 255) if is_supertall else (228, 120, 24, 255)

        # Vertical height spire indicator (to visually prove zero skyscraper occlusion!)
        if sh >= 40:
            draw.line([(cx, cy), (cx, cy - stem_h)], fill=pin_col, width=3 if is_supertall else 2)
            draw.ellipse([cx - 3, cy - stem_h - 3, cx + 3, cy - stem_h + 3], fill=pin_col)

        # Footprint anchor dot
        r = 6 if is_supertall else 5
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=pin_col, outline=(255, 255, 255, 255), width=2)

        lbl = short_labels.get(lm["id"], lm["id"])
        ox, oy = label_offsets.get(lm["id"], (10, -14))
        lx, ly = cx + ox, cy + oy
        bbox = draw.textbbox((lx, ly), lbl, font=font)
        pad = 2
        draw.rectangle([bbox[0] - pad, bbox[1] - pad, bbox[2] + pad, bbox[3] + pad],
                       fill=(28, 32, 38, 220), outline=pin_col, width=1)
        draw.text((lx, ly), lbl, fill=(255, 252, 244, 255), font=font)

    # Title banner & legend
    st = proj["meta"]["stats"]
    draw.rectangle([18, 16, 740, 108], fill=(28, 34, 42, 228), outline=(210, 194, 164, 255), width=2)
    draw.text((30, 24), "GUANGZHOU NEW CENTRAL AXIS — REAL OSM 2:1 ISO REFERENCE", fill=(252, 244, 224, 255), font=font_title)
    draw.text(
        (30, 52),
        f"Canvas: {w}x{h} | Uniform Metric: 1u={METERS_PER_UNIT:.2f}m (1 tile=71.1m) | Compass A (N=TR, E=BR, S=BL, W=TL)",
        fill=(196, 214, 224, 255),
        font=font_small,
    )
    draw.text(
        (30, 76),
        f"Real OSM: {st['contextBuildings']} context buildings | {st['roads']} roads/bridges/tram | "
        f"{st['parkPolygons']} parks | {st['lakePolygons']} lakes | 21 heroes",
        fill=(166, 226, 178, 255),
        font=font_small,
    )

    # Compass rose (bottom-right corner)
    rx, ry = w - 88, h - 84
    draw.ellipse([rx - 52, ry - 52, rx + 52, ry + 52], fill=(28, 34, 42, 215), outline=(210, 194, 164, 240), width=2)
    draw.line([(rx, ry), (rx + 36, ry - 18)], fill=(238, 88, 72, 255), width=3)  # N (TR)
    draw.line([(rx, ry), (rx - 32, ry + 16)], fill=(180, 192, 200, 220), width=2)  # S (BL)
    draw.line([(rx, ry), (rx + 32, ry + 16)], fill=(180, 192, 200, 220), width=2)  # E (BR)
    draw.line([(rx, ry), (rx - 32, ry - 16)], fill=(180, 192, 200, 220), width=2)  # W (TL)
    draw.text((rx + 34, ry - 30), "N", fill=(255, 112, 96, 255), font=font)
    draw.text((rx - 44, ry + 14), "S", fill=(220, 224, 228, 255), font=font)
    draw.text((rx + 34, ry + 14), "E", fill=(220, 224, 228, 255), font=font)
    draw.text((rx - 44, ry - 26), "W", fill=(220, 224, 228, 255), font=font)

    img.convert("RGB").save(out_png)


if __name__ == "__main__":
    from build_lock import city_build
    with city_build():
        sys.exit(main())
