#!/usr/bin/env python3
"""
Project real OpenStreetMap Guangzhou Liwan (Baietan - Shamian - Huangsha - Yongqingfang)
geometry from `osm_baietan_raw.json` into the locked compass-accurate 2:1 isometric canvas
(1792x1152, ISO_UNITS_PER_METER=0.45) with:
  - Organic sculpted floating paper-diorama city-slice polygon
  - All 23 canonical hero landmarks (measured osmCenter + readability-tuned world/sortY + footprints)
  - Real Pearl River / Baietan three-river confluence, Shamian Island, Shajichong & Lizhiwan Canal
  - Real road, bridge, tunnel, pedestrian, and historic railway geometry
  - District-tagged real OSM context buildings (`qilou_arcade`, `xiguan_courtyard`,
    `shamian_verandah`, `huangsha_mixed`, `baietan_modern`) with hero footprints deducted

Outputs:
  - baietan-diorama/data/osm_projected.json
  - baietan-diorama/proof/osm_map_reference.png
"""

from __future__ import annotations

import hashlib
import json
import math
import sys
from pathlib import Path
from PIL import Image, ImageDraw, ImageFont

# ---------------------------------------------------------------------------
# 1. Locked Compass-Accurate 2:1 Isometric Metric Projection
# ---------------------------------------------------------------------------
# +East  -> Bottom-Right (+1, +0.5)
# +South -> Bottom-Left  (-1, +0.5)
# +North -> Top-Right    (+1, -0.5)
# +West  -> Top-Left     (-1, -0.5)

LAT0 = 23.1100
LON0 = 113.2355
M_PER_DEG_LAT = 110751.0
M_PER_DEG_LON = 111320.0 * math.cos(math.radians(LAT0))  # ~102383.85 m/deg

ISO_UNITS_PER_METER = 0.45  # 1 iso unit = 2.2222 m (2x finer than gz-diorama)
METERS_PER_UNIT = 1.0 / ISO_UNITS_PER_METER

CANVAS_W = 1792
CANVAS_H = 1152
ORIGIN_X = -896
ORIGIN_Y = -576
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
    return round(float(v), 1)


# ---------------------------------------------------------------------------
# 2. Organic Sculpted Floating Paper-Diorama City-Slice Polygon (meters E, S)
# ---------------------------------------------------------------------------
# Sculpted non-rectangular Liwan silhouette framing:
#   - NE Old Xiguan crown: Enning Rd Qilou, Yongqingfang, Bruce Lee House,
#     Cantonese Opera Museum, Moon Bridge & Lizhiwan Canal
#   - NW Huangsha / Railway Museum waterfront & Pearl River West Channel inflow
#   - Center: Baietan wide 3-river confluence, Shamian Island & Shajichong
#   - East closing anchor: Renmin Bridge, Canton Customs, Nanfang Building, Cultural Park edge
#   - SW Fangcun Baietan waterfront: MixC, Etanfang, Baietan Plaza, Fangcun Station,
#     Zhujiang Tunnel south portal, GBA Art Center, Art Center Pier, Xinyi Club
#   - SE Pearl River Back Channel outflow bay

ISLAND_POLY_METERS: list[tuple[float, float]] = [
    # NE Old Xiguan crown (generous margin north of Moon Bridge sm=-962, Opera Museum sm=-904, Bruce Lee sm=-879)
    (-620, -1260),
    (-140, -1280),
    (220, -1120),
    # East Xiguan / Baohua / Dishifu / Shibafu Qilou flank
    (540, -880),
    (860, -640),
    (1220, -440),
    # East closing edge: Nanfang Building (1231, -88), Canton Customs (1048, 0), Cultural Park
    (1520, -240),
    (1560, 120),
    # Pearl River Front Channel East outflow past Renmin Bridge
    (1440, 480),
    (1180, 620),
    (860, 680),
    # SE Pearl River Back Channel wide confluence & outflow flare
    (740, 1020),
    (520, 1300),
    # South Fangcun promontory framing Xinyi Club (188, 1060) & Art Center Pier (257, 896)
    (160, 1340),
    (-220, 1260),
    (-620, 1180),
    # SW Fangcun Station (-504, 966), Baietan Yuefu, Tunnel South (-446, 741), Etanfang (-630, 618), MixC (-536, 496)
    (-880, 1020),
    (-980, 700),
    (-960, 360),
    # West Pearl River West Channel inflow bay (wide river mouth between MixC & Railway Museum)
    (-1140, 80),
    (-1240, -280),
    # NW Guangzhou Railway Museum (-919, -463) & Old Huangsha South Station tracks
    (-1220, -640),
    (-1020, -860),
    (-820, -1080),
]


def smooth_closed_polygon(pts: list[tuple[float, float]], iterations: int = 1) -> list[tuple[float, float]]:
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
# 3. Geometry Helpers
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


def stitch_ways(ways: list[list[list[float]]], tol: float = 3e-4) -> list[list[list[float]]]:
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


# ---------------------------------------------------------------------------
# 4. Canonical 23 Hero Landmarks (Measured OSM Center + Tuned Draw Anchor)
# ---------------------------------------------------------------------------
# Every entry preserves real measured osmLat/osmLon, optional readability-tuned
# anchor lat/lon + adjustReason, exclusion box in meters (exclM), footprint
# half-extents fallback, and target sprite scale at K=0.45.

HERO_SPECS = [
    # --- South-West Fangcun Baietan Waterfront ---
    {
        "id": "baietan_mixc",
        "nameZh": "白鹅潭万象城",
        "nameEn": "Baietan MixC",
        "zone": "fangcun_baietan",
        "district": "baietan_modern",
        "osmRef": "way/929573701+rel/21424794",
        "osmLat": 23.10549,
        "osmLon": 113.23036,
        "lat": 23.10552,
        "lon": 113.23027,
        "adjustReason": "Anchored on KPF Pearl-of-the-Pearl-River waterfront shell crown (9m NW of way centroid)",
        "exclM": (115, 95),
        "fpHalfM": (95, 72),
        "realHeightM": 48,
        "scaledHeightPx": 46,
    },
    {
        "id": "etanfang",
        "nameZh": "鹅潭坊",
        "nameEn": "Etanfang (Pui Ying Revitalization)",
        "zone": "fangcun_baietan",
        "district": "baietan_modern",
        "osmRef": "way/1594316383",
        "osmLat": 23.10451,
        "osmLon": 113.22924,
        "lat": 23.10442,
        "lon": 113.22935,
        "adjustReason": "Centered on historic Pui Ying red-brick courtyard arcade",
        "exclM": (65, 58),
        "fpHalfM": (50, 42),
        "realHeightM": 16,
        "scaledHeightPx": 22,
    },
    {
        "id": "gba_art_center",
        "nameZh": "白鹅潭大湾区艺术中心",
        "nameEn": "Baietan GBA Art Center",
        "zone": "fangcun_baietan",
        "district": "baietan_modern",
        "osmRef": "way/1037985868",
        "osmLat": 23.10332,
        "osmLon": 113.23501,
        "lat": 23.10340,
        "lon": 113.23513,
        "adjustReason": "Aligned along He Jingtang's 360m white ceramic Cultural Megaship facing Baietan",
        "exclM": (145, 140),
        "fpHalfM": (120, 95),
        "realHeightM": 64,
        "scaledHeightPx": 56,
    },
    {
        "id": "art_center_pier",
        "nameZh": "白鹅潭艺术中心码头",
        "nameEn": "Baietan Art Center Pier",
        "zone": "fangcun_baietan",
        "district": "baietan_modern",
        "osmRef": "node/12101731064",
        "osmLat": 23.10191,
        "osmLon": 113.23801,
        "lat": 23.10191,
        "lon": 113.23801,
        "adjustReason": "Exact OSM ferry terminal waterfront position for Water Bus S06",
        "exclM": (42, 42),
        "fpHalfM": (32, 24),
        "realHeightM": 8,
        "scaledHeightPx": 16,
    },
    {
        "id": "fangcun_tunnel_portal",
        "nameZh": "珠江隧道南口",
        "nameEn": "Zhujiang Tunnel South Portal",
        "zone": "fangcun_baietan",
        "district": "baietan_modern",
        "osmRef": "way/395069460+way/397260275",
        "osmLat": 23.10333,
        "osmLon": 113.23105,
        "lat": 23.10331,
        "lon": 113.23114,
        "adjustReason": "Aligned on Fangcun toll plaza & tunnel ramp mouth",
        "exclM": (110, 95),
        "fpHalfM": (54, 42),
        "realHeightM": 12,
        "scaledHeightPx": 18,
    },
    {
        "id": "xinyi_club",
        "nameZh": "信义会馆",
        "nameEn": "Xinyi International Club",
        "zone": "fangcun_baietan",
        "district": "baietan_modern",
        "osmRef": "way/536571154",
        "osmLat": 23.10042,
        "osmLon": 113.23718,
        "lat": 23.10043,
        "lon": 113.23734,
        "adjustReason": "Centered on historic red-brick riverfront warehouse courtyard",
        "exclM": (62, 56),
        "fpHalfM": (48, 40),
        "realHeightM": 15,
        "scaledHeightPx": 22,
    },
    # --- Center: Shamian Island ---
    {
        "id": "white_swan_hotel",
        "nameZh": "白天鹅宾馆",
        "nameEn": "White Swan Hotel",
        "zone": "shamian_island",
        "district": "shamian_verandah",
        "osmRef": "way/791257923",
        "osmLat": 23.10866,
        "osmLon": 113.23737,
        "lat": 23.10849,
        "lon": 113.23737,
        "adjustReason": "Anchored on southern Baietan waterfront tower frontage for crisp river reflection",
        "exclM": (78, 62),
        "fpHalfM": (64, 46),
        "realHeightM": 100,
        "scaledHeightPx": 84,
    },
    {
        "id": "shamian_church",
        "nameZh": "基督教沙面堂",
        "nameEn": "Shamian Christ Church",
        "zone": "shamian_island",
        "district": "shamian_verandah",
        "osmRef": "way/509641361",
        "osmLat": 23.10962,
        "osmLon": 113.23631,
        "lat": 23.10964,
        "lon": 113.23632,
        "adjustReason": "Exact OSM church footprint on Shamian South St west",
        "exclM": (32, 30),
        "fpHalfM": (24, 20),
        "realHeightM": 16,
        "scaledHeightPx": 26,
    },
    {
        "id": "hsbc_shamian",
        "nameZh": "汇丰银行旧址",
        "nameEn": "Former HSBC Building Shamian",
        "zone": "shamian_island",
        "district": "shamian_verandah",
        "osmRef": "way/1581818971",
        "osmLat": 23.11019,
        "osmLon": 113.23824,
        "lat": 23.11020,
        "lon": 113.23822,
        "adjustReason": "Exact OSM corner cupola mansion at Shamian Central Ave & 4th St",
        "exclM": (34, 30),
        "fpHalfM": (28, 24),
        "realHeightM": 24,
        "scaledHeightPx": 34,
    },
    {
        "id": "shamian_exhibition",
        "nameZh": "沙面展览馆",
        "nameEn": "Shamian Exhibition Hall",
        "zone": "shamian_island",
        "district": "shamian_verandah",
        "osmRef": "way/956516988",
        "osmLat": 23.10968,
        "osmLon": 113.23755,
        "lat": 23.10966,
        "lon": 113.23752,
        "adjustReason": "Exact OSM heritage red-brick verandah hall on Shamian Central Ave",
        "exclM": (32, 28),
        "fpHalfM": (25, 22),
        "realHeightM": 18,
        "scaledHeightPx": 26,
    },
    {
        "id": "our_lady_lourdes",
        "nameZh": "露德圣母堂",
        "nameEn": "Our Lady of Lourdes Chapel",
        "zone": "shamian_island",
        "district": "shamian_verandah",
        "osmRef": "way/392765468",
        "osmLat": 23.11004,
        "osmLon": 113.24237,
        "lat": 23.11006,
        "lon": 113.24238,
        "adjustReason": "Exact OSM French Gothic spire chapel at Shamian East",
        "exclM": (32, 28),
        "fpHalfM": (24, 18),
        "realHeightM": 28,
        "scaledHeightPx": 42,
    },
    # --- East Closing Edge ---
    {
        "id": "renmin_bridge",
        "nameZh": "人民桥",
        "nameEn": "Renmin Bridge",
        "zone": "east_edge",
        "district": "huangsha_mixed",
        "osmRef": "way/253145646+way/440503148+way/1313608036",
        "osmLat": 23.10863,
        "osmLon": 113.24488,
        "lat": 23.10875,
        "lon": 113.24482,
        "adjustReason": "Centered on main Pearl River bridge span (north abutment at 23.10950,113.24460) for crisp span alignment",
        "exclM": (48, 120),
        "fpHalfM": (36, 110),
        "realHeightM": 18,
        "scaledHeightPx": 26,
    },
    {
        "id": "canton_customs",
        "nameZh": "粤海关旧址（大钟楼）",
        "nameEn": "Canton Custom House",
        "zone": "east_edge",
        "district": "huangsha_mixed",
        "osmRef": "way/331715161",
        "osmLat": 23.11000,
        "osmLon": 113.24569,
        "lat": 23.11000,
        "lon": 113.24574,
        "adjustReason": "Exact OSM neoclassical clock tower along Yanjiang West Rd",
        "exclM": (48, 42),
        "fpHalfM": (40, 32),
        "realHeightM": 32,
        "scaledHeightPx": 48,
    },
    {
        "id": "nanfang_building",
        "nameZh": "南方大厦",
        "nameEn": "Nanfang Building",
        "zone": "east_edge",
        "district": "huangsha_mixed",
        "osmRef": "way/506489608",
        "osmLat": 23.11077,
        "osmLon": 113.24753,
        "lat": 23.11079,
        "lon": 113.24752,
        "adjustReason": "Exact OSM historic 12-story arched landmark at Xidi",
        "exclM": (52, 46),
        "fpHalfM": (42, 36),
        "realHeightM": 50,
        "scaledHeightPx": 56,
    },
    # --- North Huangsha Hub ---
    {
        "id": "link_plaza_huangsha",
        "nameZh": "广州荔湾领展广场",
        "nameEn": "Link Plaza Huangsha",
        "zone": "huangsha_hub",
        "district": "huangsha_mixed",
        "osmRef": "way/298062052",
        "osmLat": 23.11287,
        "osmLon": 113.23488,
        "lat": 23.11310,
        "lon": 113.23485,
        "adjustReason": "Centered on Huangsha Metro transit mall podium between Liuersan Rd & Huangsha Ave",
        "exclM": (95, 75),
        "fpHalfM": (82, 62),
        "realHeightM": 38,
        "scaledHeightPx": 42,
    },
    {
        "id": "huangsha_pier",
        "nameZh": "黄沙码头",
        "nameEn": "Huangsha Ferry Pier",
        "zone": "huangsha_hub",
        "district": "huangsha_mixed",
        "osmRef": "way/509641351+node/3108842730",
        "osmLat": 23.10919,
        "osmLon": 113.23489,
        "lat": 23.10919,
        "lon": 113.23489,
        "adjustReason": "Placed on verified OSM waterfront ferry pier way/509641351 (23.11106,113.23419 is the inland bus stop) so Water Bus S06 docks cleanly at the Pearl River",
        "exclM": (42, 36),
        "fpHalfM": (32, 24),
        "realHeightM": 10,
        "scaledHeightPx": 18,
    },
    {
        "id": "huangsha_tunnel_portal",
        "nameZh": "珠江隧道北口",
        "nameEn": "Zhujiang Tunnel North Portal",
        "zone": "huangsha_hub",
        "district": "huangsha_mixed",
        "osmRef": "way/222969347+way/222969348+way/180567039",
        "osmLat": 23.11193,
        "osmLon": 113.23380,
        "lat": 23.11190,
        "lon": 113.23380,
        "adjustReason": "Aligned on sunken tunnel portal mouth beside Liuersan Rd viaduct",
        "exclM": (52, 46),
        "fpHalfM": (40, 32),
        "realHeightM": 10,
        "scaledHeightPx": 16,
    },
    {
        "id": "gz_railway_museum",
        "nameZh": "广州铁路博物馆（旧黄沙南站）",
        "nameEn": "Guangzhou Railway Museum",
        "zone": "huangsha_hub",
        "district": "huangsha_mixed",
        "osmRef": "way/395267803+rel/15853515",
        "osmLat": 23.11413,
        "osmLon": 113.22643,
        "lat": 23.11418,
        "lon": 113.22652,
        "adjustReason": "Anchored on historic Yellow-trim Canton-Hankou station hall & vintage locomotive tracks",
        "exclM": (85, 78),
        "fpHalfM": (68, 56),
        "realHeightM": 16,
        "scaledHeightPx": 26,
    },
    # --- North-East Old Xiguan (Enning Rd & Yongqingfang) ---
    {
        "id": "bahe_huiguan",
        "nameZh": "八和会馆",
        "nameEn": "Bahe Huiguan (Cantonese Opera Guildhall)",
        "zone": "old_xiguan",
        "district": "qilou_arcade",
        "osmRef": "way/1466687990",
        "osmLat": 23.11678,
        "osmLon": 113.23408,
        "lat": 23.11677,
        "lon": 113.23409,
        "adjustReason": "Exact OSM guildhall tucked into Enning Rd Qilou arcade",
        "exclM": (30, 26),
        "fpHalfM": (24, 20),
        "realHeightM": 15,
        "scaledHeightPx": 26,
    },
    {
        "id": "yongqingfang_core",
        "nameZh": "永庆坊核心",
        "nameEn": "Yongqingfang Historic Quarter",
        "zone": "old_xiguan",
        "district": "xiguan_courtyard",
        "osmRef": "way/1164896995",
        "osmLat": 23.11727,
        "osmLon": 113.23398,
        "lat": 23.11748,
        "lon": 113.23368,
        "adjustReason": "Centered on Yongqingfang Qilou archway & Zhongshuge plaza, separated cleanly from Opera Museum & Bahe Huiguan",
        "exclM": (44, 38),
        "fpHalfM": (36, 30),
        "realHeightM": 14,
        "scaledHeightPx": 28,
    },
    {
        "id": "bruce_lee_house",
        "nameZh": "李小龙祖居",
        "nameEn": "Bruce Lee Ancestral Home",
        "zone": "old_xiguan",
        "district": "xiguan_courtyard",
        "osmRef": "node/11062004916",
        "osmLat": 23.11794,
        "osmLon": 113.23176,
        "lat": 23.11794,
        "lon": 113.23175,
        "adjustReason": "Exact OSM blue-brick Xiguan grand mansion along Yongqing 1st Alley",
        "exclM": (30, 26),
        "fpHalfM": (22, 18),
        "realHeightM": 12,
        "scaledHeightPx": 24,
    },
    {
        "id": "cantonese_opera_museum",
        "nameZh": "粤剧艺术博物馆与广福台",
        "nameEn": "Cantonese Opera Art Museum & Guangfutai",
        "zone": "old_xiguan",
        "district": "xiguan_courtyard",
        "osmRef": "way/965382977+way/965382982",
        "osmLat": 23.11829,
        "osmLon": 113.23279,
        "lat": 23.11822,
        "lon": 113.23274,
        "adjustReason": "Centered on Lingnan garden pavilions & Guangfutai waterside stage beside pond way/1282349114",
        "exclM": (58, 48),
        "fpHalfM": (48, 38),
        "realHeightM": 18,
        "scaledHeightPx": 32,
    },
    {
        "id": "moon_bridge",
        "nameZh": "叠月桥（月亮桥）",
        "nameEn": "Moon Bridge (Dieyue Bridge)",
        "zone": "old_xiguan",
        "district": "xiguan_courtyard",
        "osmRef": "way/965382969",
        "osmLat": 23.11869,
        "osmLon": 113.23304,
        "lat": 23.11869,
        "lon": 113.23304,
        "adjustReason": "Exact OSM high-arch footbridge spanning Lizhiwan Canal for 19:00 golden full-moon reflection",
        "exclM": (26, 24),
        "fpHalfM": (20, 14),
        "realHeightM": 8,
        "scaledHeightPx": 20,
    },
]


def parse_height_m(tags: dict) -> float | None:
    h = tags.get("height")
    if h:
        s = str(h).strip().lower().replace("m", "").replace("米", "").strip()
        try:
            v = float(s)
            if 2.0 <= v <= 350.0:
                return v
        except ValueError:
            pass
    lv = tags.get("building:levels")
    if lv:
        s = str(lv).strip().split(";")[0].split("-")[0]
        try:
            n = float(s)
            if 1.0 <= n <= 90.0:
                return n * 3.3
        except ValueError:
            pass
    return None


def classify_district_building(
    em: float,
    sm: float,
    lat: float,
    lon: float,
    tags: dict,
    area_m2: float,
    real_h: float | None,
    in_shamian: bool,
    near_qilou_street: bool,
    in_enning_historic: bool,
) -> tuple[str, float, str]:
    """
    Assign one of the 5 authentic Liwan district typologies, scaled pixel height (at K=0.45),
    and roof style:
      - shamian_verandah : 2-4F European verandah villas with terracotta/copper hipped roofs
      - qilou_arcade     : 3-4F continuous street-lining Lingnan Qilou shophouses with parapet crowns
      - xiguan_courtyard : 2-3F traditional blue-brick Xiguan courtyard & bamboo houses with slate pitched/wok-ear roofs
      - huangsha_mixed   : 4-8F Huangsha / Xidi shophouses, port brick warehouses & mixed urban blocks
      - baietan_modern   : Modern Fangcun Baietan terraced residential/commercial towers
    """
    name = tags.get("name", "")
    btype = (tags.get("building") or "yes").lower()
    seed = int(hashlib.md5(f"{em:.0f},{sm:.0f},{name}".encode()).hexdigest()[:6], 16)
    jitter = (seed % 100) / 100.0

    # 1. Shamian Island European Concession Verandah Villas
    if in_shamian:
        h_m = real_h if real_h is not None else (11.5 + jitter * 7.5)
        h_px = max(14.0, min(28.0, 9.0 + h_m * 0.85))
        roof = "cupola" if (jitter > 0.82 and area_m2 > 450) else "hipped"
        return "shamian_verandah", round(h_px, 1), roof

    # 2. Fangcun Baietan Modern South-West Waterfront (south/west of Pearl River)
    # Approximate Pearl River diagonal dividing Fangcun from Huangsha/Shamian:
    # Fangcun sits south of lat ~23.1088 west of Shamian and south of lat ~23.1060 east of MixC
    is_fangcun = (lat < 23.1078 and lon < 113.2415) or (sm > 260 and em < 550)
    if is_fangcun:
        if real_h is not None:
            h_m = real_h
        elif area_m2 > 1400:
            h_m = 28.0 + jitter * 58.0
        else:
            h_m = 18.0 + jitter * 44.0
        # Keep strictly subordinate to White Swan (84px) & GBA Art Center (56px)
        h_px = max(16.0, min(62.0, 10.0 + (h_m ** 0.72) * 1.65))
        roof = "stepped" if h_px >= 34 else ("garden" if jitter > 0.65 else "flat")
        return "baietan_modern", round(h_px, 1), roof

    # 3. Enning Rd / Baohua / Duobao / Conggui / Dishifu / Shibafu / Yanjiang Qilou Arcades
    if near_qilou_street:
        h_m = real_h if real_h is not None else (11.0 + jitter * 6.5)
        # Keep Qilou arcades authentic 3-4 story scale (16..26px) unless OSM explicitly marks tall modern infill
        if real_h is not None and real_h > 30.0:
            h_px = max(24.0, min(42.0, 12.0 + (h_m ** 0.68) * 1.4))
            return "huangsha_mixed", round(h_px, 1), "flat"
        h_px = max(15.0, min(26.0, 11.0 + h_m * 0.78))
        roof = "parapet" if jitter < 0.78 else "pitched"
        return "qilou_arcade", round(h_px, 1), roof

    # 4. Old Xiguan Courtyards & Bamboo Houses (Yongqingfang, Enning historic area, lanes north of lat 23.1140)
    if in_enning_historic or (lat >= 23.1142 and lon >= 113.2288):
        if real_h is not None and real_h > 28.0:
            h_px = max(22.0, min(44.0, 11.0 + (real_h ** 0.70) * 1.45))
            return "huangsha_mixed", round(h_px, 1), "flat"
        h_m = real_h if real_h is not None else (8.0 + jitter * 6.0)
        h_px = max(11.0, min(21.0, 8.0 + h_m * 0.85))
        roof = "wok_ear" if jitter > 0.62 else "pitched"
        return "xiguan_courtyard", round(h_px, 1), roof

    # 5. Huangsha Mixed (Liuersan Rd, Huangsha hub, Railway Museum vicinity, Xidi/Cultural Park transition)
    if real_h is not None:
        h_m = real_h
    elif btype in ("warehouse", "industrial"):
        h_m = 10.0 + jitter * 8.0
    else:
        h_m = 16.0 + jitter * 32.0
    h_px = max(14.0, min(46.0, 9.5 + (h_m ** 0.72) * 1.55))
    roof = "pitched" if (h_px < 20 and jitter < 0.55) else ("stepped" if h_px >= 32 else "flat")
    return "huangsha_mixed", round(h_px, 1), roof


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    raw_path = root / "data" / "osm_baietan_raw.json"
    out_json = root / "data" / "osm_projected.json"
    out_png = root / "proof" / "osm_map_reference.png"
    out_png.parent.mkdir(parents=True, exist_ok=True)

    raw = json.loads(raw_path.read_text(encoding="utf-8"))

    # 1. Sculpted organic city-slice polygon
    island_poly_m = smooth_closed_polygon(ISLAND_POLY_METERS, iterations=1)
    island_poly_w = [(r1(wx), r1(wy)) for em, sm in island_poly_m for wx, wy in [meters_to_world(em, sm)]]

    # Sanity-check canvas bounds of island_poly_w
    cxs = [wx - ORIGIN_X for wx, _ in island_poly_w]
    cys = [wy - ORIGIN_Y for _, wy in island_poly_w]
    print(f"Island canvas bounds: X=[{min(cxs):.1f}, {max(cxs):.1f}], Y=[{min(cys):.1f}, {max(cys):.1f}]")

    # 2. Extract Pearl River / Baietan water polygons, Shamian Island, Shajichong, Lizhiwan Canal, Ponds
    water_polys_m: list[list[tuple[float, float]]] = []
    water_polys_w: list[dict] = []
    island_polys_m: dict[str, list[tuple[float, float]]] = {}
    island_polys_w: list[dict] = []
    canal_lines_m: list[dict] = []
    canal_lines_w: list[dict] = []
    lake_polys_m: list[list[tuple[float, float]]] = []
    lake_polys_w: list[dict] = []

    for el in raw["layers"]["water_and_islands"]:
        eid = el["id"]
        if el["type"] == "relation" and eid == 65143:
            # Main Pearl River / Baietan confluence (stitches into 2 opposing bank chains; connect ends cleanly outside slice)
            outers = [m["geometry"] for m in el["members"] if m["role"] == "outer"]
            chains = stitch_ways(outers, tol=4e-4)
            if len(chains) == 2:
                c0, c1 = chains[0], chains[1]
                # Connect closest outer ends: c0[-1] -> c1[0] or c1[-1]
                d_fwd = math.hypot(c0[-1][0] - c1[0][0], c0[-1][1] - c1[0][1])
                d_rev = math.hypot(c0[-1][0] - c1[-1][0], c0[-1][1] - c1[-1][1])
                ring = (c0 + c1) if d_fwd <= d_rev else (c0 + list(reversed(c1)))
                ring.append(ring[0])
                pm = [latlon_to_meters(p[0], p[1]) for p in ring]
                pw = simplify_rdp([meters_to_world(em, sm) for em, sm in pm], 0.7)
                water_polys_m.append(pm)
                water_polys_w.append({
                    "id": "pearl_river_baietan",
                    "osmId": eid,
                    "kind": "pearl_river",
                    "points": [[r1(x), r1(y)] for x, y in pw],
                })
            else:
                for ch in chains:
                    if len(ch) >= 4:
                        if math.hypot(ch[0][0] - ch[-1][0], ch[0][1] - ch[-1][1]) > 1e-4:
                            ch.append(ch[0])
                        pm = [latlon_to_meters(p[0], p[1]) for p in ch]
                        pw = simplify_rdp([meters_to_world(em, sm) for em, sm in pm], 0.7)
                        water_polys_m.append(pm)
                        water_polys_w.append({
                            "id": f"pearl_river_{eid}",
                            "osmId": eid,
                            "kind": "pearl_river",
                            "points": [[r1(x), r1(y)] for x, y in pw],
                        })

        elif el["type"] == "relation" and eid in (6679656, 6917082):
            outers = [m["geometry"] for m in el["members"] if m["role"] == "outer"]
            chains = stitch_ways(outers, tol=4e-4)
            kind = "pearl_river_front" if eid == 6679656 else "pearl_river_west"
            for ch in chains:
                if len(ch) < 4:
                    continue
                if math.hypot(ch[0][0] - ch[-1][0], ch[0][1] - ch[-1][1]) > 1e-4:
                    ch.append(ch[0])
                pm = [latlon_to_meters(p[0], p[1]) for p in ch]
                pw = simplify_rdp([meters_to_world(em, sm) for em, sm in pm], 0.7)
                water_polys_m.append(pm)
                water_polys_w.append({
                    "id": f"osm_rel_{eid}",
                    "osmId": eid,
                    "kind": kind,
                    "points": [[r1(x), r1(y)] for x, y in pw],
                })

        elif el["type"] == "way" and eid == 9761876:
            # Huadi River mouth entering Baietan SW
            pm = [latlon_to_meters(p[0], p[1]) for p in el["geometry"]]
            pw = simplify_rdp([meters_to_world(em, sm) for em, sm in pm], 0.7)
            water_polys_m.append(pm)
            water_polys_w.append({
                "id": "huadi_river_mouth",
                "osmId": eid,
                "kind": "huadi_river",
                "points": [[r1(x), r1(y)] for x, y in pw],
            })

        elif el["type"] == "relation" and eid == 6679655:
            # Shamian Island exact polygon
            outers = [m["geometry"] for m in el["members"] if m["role"] == "outer"]
            chains = stitch_ways(outers, tol=4e-4)
            if chains:
                ch = chains[0]
                if math.hypot(ch[0][0] - ch[-1][0], ch[0][1] - ch[-1][1]) > 1e-4:
                    ch.append(ch[0])
                pm = [latlon_to_meters(p[0], p[1]) for p in ch]
                pw = simplify_rdp([meters_to_world(em, sm) for em, sm in pm], 0.6)
                island_polys_m["shamian_island"] = pm
                island_polys_w.append({
                    "id": "shamian_island",
                    "osmId": eid,
                    "nameZh": "沙面岛",
                    "nameEn": "Shamian Island",
                    "points": [[r1(x), r1(y)] for x, y in pw],
                })

        elif el["type"] == "way" and eid in (665173709, 329291683, 101390374):
            # Shajichong (665173709) & Lizhiwan Canal (329291683, 101390374)
            pm = [latlon_to_meters(p[0], p[1]) for p in el["geometry"]]
            pw = simplify_rdp([meters_to_world(em, sm) for em, sm in pm], 0.6)
            cid = "shajichong" if eid == 665173709 else f"lizhiwan_canal_{eid}"
            width_px = 12 if eid == 665173709 else 10
            canal_lines_m.append({"id": cid, "pts": pm, "halfWidthM": 13.0 if eid == 665173709 else 11.0})
            canal_lines_w.append({
                "id": cid,
                "osmId": eid,
                "nameZh": el["tags"].get("name", cid),
                "widthPx": width_px,
                "points": [[r1(x), r1(y)] for x, y in pw],
            })

        elif el["type"] == "way" and eid in (1282349114, 240897036, 352610336):
            # Cantonese Opera Museum waterside garden pond (1282349114) & Liwan Park lakes
            pm = [latlon_to_meters(p[0], p[1]) for p in el["geometry"]]
            if any(point_in_poly(p[0], p[1], island_poly_m) for p in pm):
                pw = simplify_rdp([meters_to_world(em, sm) for em, sm in pm], 0.5)
                lake_polys_m.append(pm)
                lake_polys_w.append({
                    "id": "opera_museum_pond" if eid == 1282349114 else f"osm_lake_{eid}",
                    "osmId": eid,
                    "nameZh": "粤剧艺术博物馆荔湾水景" if eid == 1282349114 else el["tags"].get("name", ""),
                    "points": [[r1(x), r1(y)] for x, y in pw],
                    "holes": [],
                })

    # 3. Extract Parks, Plazas & Green Spaces (plus curated Shamian Central Ave banyan lawn & Baietan waterfront park)
    park_polys_w: list[dict] = []
    park_polys_m: list[list[tuple[float, float]]] = []
    enning_historic_poly_m: list[tuple[float, float]] = []

    for el in raw["layers"]["parks_and_green"]:
        t = el["tags"]
        if el["type"] == "way" and el.get("geometry") and len(el["geometry"]) >= 4:
            g = el["geometry"]
            if math.hypot(g[0][0] - g[-1][0], g[0][1] - g[-1][1]) > 0.0015:
                continue
            # Skip buildings accidentally fetched via name filter (e.g. Opera Museum main hall, GBA Art Center)
            if t.get("building") or t.get("landuse") in ("construction", "residential", "commercial"):
                continue
            if not (t.get("leisure") or t.get("landuse") in ("grass", "recreation_ground", "meadow", "forest", "village_green") or t.get("place") == "square" or any(k in t.get("name", "") for k in ("公园", "广场"))):
                continue
            pm = [latlon_to_meters(p[0], p[1]) for p in g]
            area = poly_area(pm)
            if area < 250.0 or area > 220000.0:
                continue
            if not any(point_in_poly(p[0], p[1], island_poly_m) for p in pm):
                continue
            pw = simplify_rdp([meters_to_world(em, sm) for em, sm in pm], 0.7)
            if len(pw) >= 3:
                park_polys_m.append(pm)
                park_polys_w.append({
                    "id": f"osm_park_{el['id']}",
                    "name": t.get("name", ""),
                    "kind": t.get("leisure") or t.get("landuse") or "park",
                    "points": [[r1(x), r1(y)] for x, y in pw],
                })

    # Curated Shamian Central Avenue banyan-lined park promenade strip (沙面大街中央绿道)
    shamian_ave_park_geo = [
        (23.11008, 113.23580),
        (23.10996, 113.24260),
        (23.10970, 113.24260),
        (23.10982, 113.23580),
    ]
    shamian_ave_m = [latlon_to_meters(la, lo) for la, lo in shamian_ave_park_geo]
    park_polys_m.append(shamian_ave_m)
    park_polys_w.append({
        "id": "shamian_central_banyan_mall",
        "name": "沙面大街古榕绿带",
        "kind": "civic_spine",
        "points": [[r1(wx), r1(wy)] for em, sm in shamian_ave_m for wx, wy in [meters_to_world(em, sm)]],
    })

    # Curated Baietan Square / Huadi Riverside Park waterfront lawn (stays strictly on Fangcun land embankment!)
    baietan_plaza_geo = [
        (23.10605, 113.23110),
        (23.10555, 113.23230),
        (23.10455, 113.23360),
        (23.10425, 113.23225),
        (23.10495, 113.23125),
    ]
    baietan_plaza_m = [latlon_to_meters(la, lo) for la, lo in baietan_plaza_geo]
    park_polys_m.append(baietan_plaza_m)
    park_polys_w.append({
        "id": "baietan_huadi_waterfront_park",
        "name": "白鹅潭广场·花地滨江公园",
        "kind": "park",
        "points": [[r1(wx), r1(wy)] for em, sm in baietan_plaza_m for wx, wy in [meters_to_world(em, sm)]],
    })

    # 4. Extract Real Road, Bridge, Tunnel, Pedestrian & Historic Railway Network
    roads_out: list[dict] = []
    road_segs_m: list[tuple[float, float, float, float, float]] = []
    qilou_street_segs_m: list[tuple[float, float, float, float]] = []
    qilou_street_names = ("恩宁路", "宝华路", "多宝路", "丛桂路", "第十甫路", "和平西路", "十八甫", "大同路", "沿江西路", "长堤")

    for el in raw["layers"]["roads_bridges_tunnels"]:
        if el["type"] != "way" or not el.get("geometry") or len(el["geometry"]) < 2:
            continue
        t = el["tags"]
        if el["id"] == 1577769875:
            enning_historic_poly_m = [latlon_to_meters(p[0], p[1]) for p in el["geometry"]]
            continue

        hw = t.get("highway", "")
        rw = t.get("railway", "")
        name = t.get("name", "")
        is_tunnel = (t.get("tunnel") in ("yes", "building_passage") or "珠江隧道" in name and str(t.get("layer", "0")).startswith("-"))
        is_bridge = t.get("bridge") in ("yes", "viaduct") or any(k in name for k in ("人民桥", "沙面东桥", "沙面西桥", "沙面一桥", "沙面北桥", "叠月桥"))

        # Historic railway tracks at Guangzhou Railway Museum (skip underground Metro Line 22)
        if rw:
            if "地铁" in name:
                continue
            if rw in ("disused", "preserved", "abandoned"):
                pm = [latlon_to_meters(p[0], p[1]) for p in el["geometry"]]
                if any(point_in_poly(p[0], p[1], island_poly_m) for p in pm):
                    pw = simplify_rdp([meters_to_world(em, sm) for em, sm in pm], 0.6)
                    if len(pw) >= 2:
                        roads_out.append({
                            "id": f"osm_rail_{el['id']}",
                            "category": "rail",
                            "name": name or "旧黄沙南站铁轨",
                            "isBridge": False,
                            "isTunnel": False,
                            "oneway": False,
                            "points": [[r1(x), r1(y)] for x, y in pw],
                        })
            continue

        # Retain the directed links under MixC and the Arts Centre. They join
        # the surface approaches but never contribute asphalt or building setbacks.
        if (is_tunnel or str(t.get("layer", "0")).startswith("-")) and "珠江隧道" not in name and name != "白鹅潭南路":
            continue

        if is_tunnel:
            cat = "tunnel"
            half_w_m = 14.0
        elif is_bridge:
            cat = "bridge"
            half_w_m = 14.0 if "人民桥" in name else (6.0 if hw == "footway" else 10.0)
        elif hw in ("motorway", "trunk", "motorway_link", "trunk_link"):
            cat = "expressway"
            half_w_m = 16.0
        elif hw in ("primary", "primary_link"):
            cat = "avenue"
            half_w_m = 13.0
        elif hw in ("secondary", "secondary_link", "tertiary", "tertiary_link"):
            cat = "street"
            half_w_m = 9.5
        elif hw in ("residential", "unclassified", "living_street"):
            cat = "street"
            half_w_m = 6.5
        elif hw == "pedestrian" or ("沙面大街" in name or "恩宁路" in name or "永庆" in name):
            cat = "pedestrian"
            half_w_m = 5.5
        else:
            continue

        pm = [latlon_to_meters(p[0], p[1]) for p in el["geometry"]]
        if not any(point_in_poly(p[0], p[1], island_poly_m) for p in pm):
            continue

        # Collect Qilou streetfront segments for district typology classification
        if any(k in name for k in qilou_street_names):
            for i in range(len(pm) - 1):
                qilou_street_segs_m.append((pm[i][0], pm[i][1], pm[i + 1][0], pm[i + 1][1]))

        # Record non-tunnel surface roads for building clearance
        if cat not in ("tunnel",):
            for i in range(len(pm) - 1):
                x1, y1 = pm[i]
                x2, y2 = pm[i + 1]
                if point_in_poly(0.5 * (x1 + x2), 0.5 * (y1 + y2), island_poly_m):
                    road_segs_m.append((x1, y1, x2, y2, half_w_m))

        pw = simplify_rdp([meters_to_world(em, sm) for em, sm in pm], 0.7)
        if len(pw) >= 2:
            roads_out.append({
                "id": f"osm_way_{el['id']}",
                "category": cat,
                "name": name,
                "highway": hw,
                "isBridge": bool(is_bridge),
                "isTunnel": bool(cat == "tunnel"),
                **({"tunnelType": t.get("tunnel", "yes")} if is_tunnel else {}),
                "oneway": t.get("oneway") == "yes",
                "layer": int(t["layer"]) if str(t.get("layer", "")).lstrip("-").isdigit() else 0,
                "points": [[r1(x), r1(y)] for x, y in pw],
            })

    # 5. Match Hero Landmark Footprints from OSM & Project All 23 Hero Landmarks
    ways_by_id = {
        el["id"]: el
        for layer in ("buildings", "water_and_islands", "roads_bridges_tunnels", "parks_and_green")
        for el in raw["layers"][layer]
        if el["type"] == "way" and el.get("geometry")
    }

    hero_out: list[dict] = []
    hero_excl: list[tuple[float, float, float, float]] = []
    hero_fp_polys_m: list[list[tuple[float, float]]] = []
    hero_osm_way_ids: set[int] = {
        982037784,   # White Swan Hotel north podium annex (avoid crowding white_swan_hotel & shamian_church)
        1576338344,  # Tall tower directly occluding fangcun_tunnel_portal
        1576342093,  # Tall tower directly occluding fangcun_tunnel_portal
        1571238132,  # Tall tower directly occluding fangcun_tunnel_portal
        1576338343,  # Tall tower directly occluding fangcun_tunnel_portal
        1242157229,  # Tall tower immediately north of fangcun_tunnel_portal approach
    }

    for h in HERO_SPECS:
        osm_em, osm_sm = latlon_to_meters(h["osmLat"], h["osmLon"])
        osm_wx, osm_wy = meters_to_world(osm_em, osm_sm)
        osm_cx, osm_cy = world_to_canvas(osm_wx, osm_wy)

        em, sm = latlon_to_meters(h["lat"], h["lon"])
        wx, wy = meters_to_world(em, sm)
        cx, cy = world_to_canvas(wx, wy)

        # Find real OSM way polygon if referenced
        fp_m: list[tuple[float, float]] = []
        for token in h["osmRef"].split("+"):
            if token.startswith("way/"):
                wid = int(token.split("/")[1])
                hero_osm_way_ids.add(wid)
                if not fp_m and wid in ways_by_id:
                    g = ways_by_id[wid]["geometry"]
                    if len(g) >= 4 and math.hypot(g[0][0] - g[-1][0], g[0][1] - g[-1][1]) < 3e-4:
                        fp_m = [latlon_to_meters(p[0], p[1]) for p in g]

        if not fp_m:
            hx, hy = h["fpHalfM"]
            fp_m = [
                (em - hx, sm - hy),
                (em + hx, sm - hy),
                (em + hx, sm + hy),
                (em - hx, sm + hy),
                (em - hx, sm - hy),
            ]

        fp_w = simplify_rdp([meters_to_world(x, y) for x, y in fp_m], 0.6)
        hero_fp_polys_m.append(fp_m)
        hero_excl.append((em, sm, h["exclM"][0], h["exclM"][1]))

        # Feet occlusion sortY: slightly below anchor for deep waterfront footprints
        sort_y = r1(wy + (6.0 if h["id"] in ("gba_art_center", "baietan_mixc", "white_swan_hotel") else 2.0))
        excl_rad_px = round(max(h["exclM"]) * ISO_UNITS_PER_METER * 0.85, 1)

        hero_out.append({
            "id": h["id"],
            "nameZh": h["nameZh"],
            "nameEn": h["nameEn"],
            "zone": h["zone"],
            "district": h["district"],
            "osmRef": h["osmRef"],
            "geo": [h["lat"], h["lon"]],
            "meters": [r1(em), r1(sm)],
            "world": [r1(wx), r1(wy)],
            "canvas": [r1(cx), r1(cy)],
            "sortY": sort_y,
            "osmCenter": {
                "geo": [h["osmLat"], h["osmLon"]],
                "meters": [r1(osm_em), r1(osm_sm)],
                "world": [r1(osm_wx), r1(osm_wy)],
                "canvas": [r1(osm_cx), r1(osm_cy)],
            },
            "adjustReason": h["adjustReason"],
            "exclM": list(h["exclM"]),
            "exclRadiusPx": excl_rad_px,
            "footprintWorld": [[r1(x), r1(y)] for x, y in fp_w],
            "realHeightM": h["realHeightM"],
            "scaledHeightPx": h["scaledHeightPx"],
        })

    # Helper: point in water (Pearl River minus Shamian Island, or widened canal, or pond)
    shamian_poly_m = island_polys_m.get("shamian_island", [])

    def in_water_m(em: float, sm: float) -> bool:
        if shamian_poly_m and point_in_poly(em, sm, shamian_poly_m):
            return False
        for wp in water_polys_m:
            if point_in_poly(em, sm, wp):
                return True
        for lp in lake_polys_m:
            if point_in_poly(em, sm, lp):
                return True
        for cl in canal_lines_m:
            pts = cl["pts"]
            hw = cl["halfWidthM"]
            for i in range(len(pts) - 1):
                if point_seg_dist(em, sm, pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1]) < hw:
                    return True
        return False

    # Protected open parks/plazas where context buildings must not appear
    protected_parks_m = [shamian_ave_m, baietan_plaza_m]
    for pk in park_polys_m:
        if poly_area(pk) >= 1800.0:
            protected_parks_m.append(pk)

    # 6. Extract & Curate District-Authentic Real OSM Context Buildings
    candidates: list[dict] = []
    deducted_hero_hits = 0

    for el in raw["layers"]["buildings"]:
        if el["type"] != "way" or not el.get("geometry") or len(el["geometry"]) < 4:
            continue
        if el["id"] in hero_osm_way_ids:
            deducted_hero_hits += 1
            continue
        t = el["tags"]
        if not t.get("building"):
            continue
        if str(t.get("layer", "0")).startswith("-"):
            continue
        if t.get("building") in ("roof", "bridge", "tunnel", "shed", "kiosk", "toilets"):
            continue
        # Allow recently completed Baietan modern towers tagged building=construction on Fangcun side only
        if t.get("building") == "construction":
            g0 = el["geometry"]
            if sum(p[0] for p in g0) / len(g0) >= 23.1080:
                continue

        g = el["geometry"]
        pm = [latlon_to_meters(p[0], p[1]) for p in g]
        area = poly_area(pm)
        xs = [p[0] for p in pm]
        ys = [p[1] for p in pm]
        em = 0.5 * (min(xs) + max(xs))
        sm = 0.5 * (min(ys) + max(ys))
        lat_c = sum(p[0] for p in g) / len(g)
        lon_c = sum(p[1] for p in g) / len(g)

        in_shamian = bool(shamian_poly_m and point_in_poly(em, sm, shamian_poly_m))
        is_old_xiguan = (lat_c >= 23.1140 and lon_c >= 113.2285)
        min_area = 36.0 if is_old_xiguan else (55.0 if in_shamian else 45.0)
        if area < min_area or area > 22000.0:
            continue

        span_e = max(xs) - min(xs)
        span_s = max(ys) - min(ys)
        min_span = 5.0 if is_old_xiguan else 6.0
        if span_e < min_span or span_s < min_span or span_e > 165.0 or span_s > 165.0:
            continue

        # Must sit cleanly inside floating city-slice with rim margin
        if not point_in_poly(em, sm, island_poly_m):
            continue
        if dist_to_poly_edge(em, sm, island_poly_m) < 22.0:
            continue

        # Never overlap water, canals, ponds, or protected open parks/plazas
        if in_water_m(em, sm):
            continue
        if any(point_in_poly(em, sm, pk) for pk in protected_parks_m):
            continue

        # Deduct all 23 hero landmark footprints & exclusion zones
        hit_hero = False
        for hfp in hero_fp_polys_m:
            if point_in_poly(em, sm, hfp):
                hit_hero = True
                break
        if not hit_hero:
            for hem, hsm, rx, ry in hero_excl:
                if abs(em - hem) < rx and abs(sm - hsm) < ry:
                    hit_hero = True
                    break
        if hit_hero:
            deducted_hero_hits += 1
            continue

        # Keep major avenues, expressways, bridges, and Shamian streets unobstructed
        on_road = False
        for x1, y1, x2, y2, hw in road_segs_m:
            if em < min(x1, x2) - hw - 4 or em > max(x1, x2) + hw + 4:
                continue
            if sm < min(y1, y2) - hw - 4 or sm > max(y1, y2) + hw + 4:
                continue
            if point_seg_dist(em, sm, x1, y1, x2, y2) < hw * 0.72:
                on_road = True
                break
        if on_road:
            continue

        # Determine if fronting a Qilou arcade street (within 34m of Enning/Baohua/Duobao/Conggui/Dishifu/Shibafu/Yanjiang)
        near_qilou = False
        if not in_shamian and lat_c >= 23.1095:
            for x1, y1, x2, y2 in qilou_street_segs_m:
                if em < min(x1, x2) - 36 or em > max(x1, x2) + 36:
                    continue
                if sm < min(y1, y2) - 36 or sm > max(y1, y2) + 36:
                    continue
                if point_seg_dist(em, sm, x1, y1, x2, y2) <= 34.0:
                    near_qilou = True
                    break

        in_enning_hist = bool(enning_historic_poly_m and point_in_poly(em, sm, enning_historic_poly_m))
        real_h = parse_height_m(t)
        district, h_px, roof = classify_district_building(
            em, sm, lat_c, lon_c, t, area, real_h, in_shamian, near_qilou, in_enning_hist
        )

        wx, wy = meters_to_world(em, sm)
        # At K=0.45 (2x finer than gz-diorama), footprints scale richly yet stay crisp
        du = max(4.5, min(18.0, 0.5 * span_e * ISO_UNITS_PER_METER * 0.84))
        dv = max(4.5, min(18.0, 0.5 * span_s * ISO_UNITS_PER_METER * 0.84))
        fp_w = simplify_rdp([meters_to_world(x, y) for x, y in pm], 0.8)

        prio = (
            (1000.0 if t.get("name") else 0.0)
            + (350.0 if district in ("shamian_verandah", "qilou_arcade") else 0.0)
            + (250.0 if real_h else 0.0)
            + h_px * 4.0
            + min(area, 2500.0) * 0.03
        )

        candidates.append({
            "osmId": el["id"],
            "name": t.get("name", ""),
            "district": district,
            "em": em,
            "sm": sm,
            "spanE": min(span_e, 90.0),
            "spanS": min(span_s, 90.0),
            "wx": wx,
            "wy": wy,
            "du": du,
            "dv": dv,
            "realHeightM": round(real_h, 1) if real_h else None,
            "hPx": h_px,
            "roof": roof,
            "prio": prio,
            "footprintWorld": [[r1(x), r1(y)] for x, y in fp_w],
        })

    # District-balanced non-overlap selection -> target ~620-780 unmistakable Liwan buildings!
    district_quotas = {
        "shamian_verandah": 115,
        "qilou_arcade": 210,
        "xiguan_courtyard": 210,
        "huangsha_mixed": 150,
        "baietan_modern": 175,
    }
    selected: list[dict] = []
    district_counts: dict[str, int] = {}

    for dname, quota in district_quotas.items():
        cands = [c for c in candidates if c["district"] == dname]
        cands.sort(key=lambda b: b["prio"], reverse=True)
        picked = 0
        # Tighter streetfront rhythm for Qilou arcades & Xiguan alleys; airier garden rhythm on Shamian!
        pad_m = 2.0 if dname in ("qilou_arcade", "xiguan_courtyard") else (4.5 if dname == "shamian_verandah" else 5.0)
        for c in cands:
            if picked >= quota:
                break
            overlaps = False
            hw_c = max(6.5, 0.42 * c["spanE"])
            hd_c = max(6.5, 0.42 * c["spanS"])
            for s in selected:
                hw_s = max(6.5, 0.42 * s["spanE"])
                hd_s = max(6.5, 0.42 * s["spanS"])
                if abs(c["em"] - s["em"]) < (hw_c + hw_s + pad_m) and abs(c["sm"] - s["sm"]) < (hd_c + hd_s + pad_m):
                    overlaps = True
                    break
            if not overlaps:
                selected.append(c)
                picked += 1
        district_counts[dname] = picked

    # Sort back-to-front by isometric depth (wy)
    selected.sort(key=lambda b: (b["wy"], b["wx"]))
    context_out = [
        {
            "id": f"osm_bldg_{b['osmId']}",
            "name": b["name"],
            "district": b["district"],
            "style": b["district"],
            "cx": r1(b["wx"]),
            "cy": r1(b["wy"]),
            "du": r1(b["du"]),
            "dv": r1(b["dv"]),
            "hPx": b["hPx"],
            "realHeightM": b["realHeightM"],
            "roof": b["roof"],
            "footprintWorld": b["footprintWorld"],
        }
        for b in selected
    ]

    # 7. Write osm_projected.json
    projected = {
        "meta": {
            "source": "OpenStreetMap (ODbL) projected for Guangzhou Liwan Baietan-Shamian-Yongqingfang Diorama",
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
                "canalLines": len(canal_lines_w),
                "lakePolygons": len(lake_polys_w),
                "parkPolygons": len(park_polys_w),
                "roads": len(roads_out),
                "heroLandmarks": len(hero_out),
                "contextBuildings": len(context_out),
                "deductedHeroBuildingHits": deducted_hero_hits,
                "districtCounts": district_counts,
            },
        },
        "islandPolygon": [[x, y] for x, y in island_poly_w],
        "waterPolygons": water_polys_w,
        "islandPolygons": island_polys_w,
        "canalLines": canal_lines_w,
        "lakePolygons": lake_polys_w,
        "parkPolygons": park_polys_w,
        "roads": roads_out,
        "heroLandmarks": hero_out,
        "contextBuildings": context_out,
    }

    with out_json.open("w", encoding="utf-8") as f:
        json.dump(projected, f, ensure_ascii=False, separators=(",", ":"))

    # 8. Render verification reference map
    render_reference_map(projected, out_png)

    print(f"Saved {out_json} ({out_json.stat().st_size / 1024:.1f} KB)")
    print(f"Saved {out_png} ({CANVAS_W}x{CANVAS_H})")
    print(f"District building counts: {district_counts} (total={len(context_out)}, deducted_hero_hits={deducted_hero_hits})")
    print(f"Stats: water={len(water_polys_w)}, islands={len(island_polys_w)}, canals={len(canal_lines_w)}, "
          f"lakes={len(lake_polys_w)}, parks={len(park_polys_w)}, roads={len(roads_out)}, heroes={len(hero_out)}")
    return 0


def render_reference_map(proj: dict, out_png: Path) -> None:
    w, h = CANVAS_W, CANVAS_H
    img = Image.new("RGBA", (w, h), (244, 237, 217, 255))
    draw = ImageDraw.Draw(img, "RGBA")

    for gx in range(0, w, 64):
        draw.line([(gx, 0), (gx, h)], fill=(230, 222, 204, 180), width=1)
    for gy in range(0, h, 64):
        draw.line([(0, gy), (w, gy)], fill=(230, 222, 204, 180), width=1)

    island_c = [world_to_canvas(x, y) for x, y in proj["islandPolygon"]]
    mask = Image.new("L", (w, h), 0)
    ImageDraw.Draw(mask).polygon(island_c, fill=255)

    # Floating paper cliff preview
    cliff = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    cd = ImageDraw.Draw(cliff)
    cd.polygon([(x + 8, y + 32) for x, y in island_c], fill=(72, 62, 52, 55))
    for dz in range(24, 0, -2):
        col = (158, 138, 114, 255) if dz > 12 else (196, 178, 152, 255)
        cd.polygon([(x, y + dz) for x, y in island_c], fill=col)
    img.alpha_composite(cliff)

    layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    ld = ImageDraw.Draw(layer, "RGBA")
    ld.polygon(island_c, fill=(228, 220, 204, 255))

    # Water polygons
    for wp in proj["waterPolygons"]:
        pts = [world_to_canvas(x, y) for x, y in wp["points"]]
        if len(pts) >= 3:
            ld.polygon(pts, fill=(71, 153, 181, 255), outline=(54, 123, 152, 255))

    # Widened Shajichong & Lizhiwan Canal
    for cl in proj["canalLines"]:
        pts = [world_to_canvas(x, y) for x, y in cl["points"]]
        if len(pts) >= 2:
            ld.line(pts, fill=(92, 182, 207, 255), width=cl["widthPx"], joint="curve")

    # Shamian Island punched cleanly on top of river!
    for isl in proj["islandPolygons"]:
        pts = [world_to_canvas(x, y) for x, y in isl["points"]]
        if len(pts) >= 3:
            ld.polygon(pts, fill=(214, 208, 186, 255), outline=(120, 112, 96, 255))

    # Lakes / Opera Museum pond
    for lk in proj["lakePolygons"]:
        pts = [world_to_canvas(x, y) for x, y in lk["points"]]
        if len(pts) >= 3:
            ld.polygon(pts, fill=(92, 182, 207, 255), outline=(54, 123, 152, 255))

    # Parks
    for pk in proj["parkPolygons"]:
        pts = [world_to_canvas(x, y) for x, y in pk["points"]]
        if len(pts) >= 3:
            ld.polygon(pts, fill=(149, 179, 86, 230), outline=(90, 122, 54, 200))

    # Roads, tunnels, bridges, historic rail
    road_styles = {
        "pedestrian": ((234, 227, 208, 220), 2),
        "street": ((166, 158, 146, 210), 2),
        "avenue": ((124, 122, 118, 235), 4),
        "expressway": ((96, 94, 92, 245), 6),
        "rail": ((140, 88, 56, 245), 2),
        "tunnel": ((180, 74, 140, 160), 3),
        "bridge": ((248, 242, 224, 255), 5),
    }
    for cat in ("pedestrian", "street", "avenue", "expressway", "rail", "tunnel", "bridge"):
        col, width = road_styles[cat]
        for rd in proj["roads"]:
            if rd["category"] != cat:
                continue
            pts = [world_to_canvas(x, y) for x, y in rd["points"]]
            if len(pts) >= 2:
                ld.line(pts, fill=col, width=width)

    # Context buildings color-coded by 5 district typologies!
    district_colors = {
        "qilou_arcade": ((224, 180, 108), (196, 147, 75), (243, 234, 214)),
        "xiguan_courtyard": ((139, 117, 98), (110, 90, 75), (170, 148, 128)),
        "shamian_verandah": ((223, 123, 87), (169, 84, 57), (243, 234, 214)),
        "huangsha_mixed": ((194, 183, 158), (158, 147, 123), (214, 204, 182)),
        "baietan_modern": ((122, 167, 191), (86, 97, 110), (184, 196, 207)),
    }
    for b in proj["contextBuildings"]:
        cx, cy = world_to_canvas(b["cx"], b["cy"])
        du, dv = b["du"], b["dv"]
        bh = max(4.0, b["hPx"] * 0.45)
        c_left, c_right, c_top = district_colors.get(b["district"], district_colors["huangsha_mixed"])
        pN = (cx - du + dv, cy + 0.5 * (-du - dv))
        pE = (cx + du + dv, cy + 0.5 * (du - dv))
        pS = (cx + du - dv, cy + 0.5 * (du + dv))
        pW = (cx - du - dv, cy + 0.5 * (-du + dv))
        tN, tE, tS, tW = (pN[0], pN[1] - bh), (pE[0], pE[1] - bh), (pS[0], pS[1] - bh), (pW[0], pW[1] - bh)
        ld.polygon([pW, pS, tS, tW], fill=c_left + (245,), outline=(59, 40, 32, 160))
        ld.polygon([pS, pE, tE, tS], fill=c_right + (245,), outline=(59, 40, 32, 170))
        ld.polygon([tN, tE, tS, tW], fill=c_top + (250,), outline=(59, 40, 32, 160))

    clipped = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    clipped.paste(layer, (0, 0), mask)
    img.alpha_composite(clipped)
    draw.line(island_c + [island_c[0]], fill=(59, 40, 32, 240), width=3)

    # Landmark markers & labels
    try:
        font = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 11)
        font_title = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 16)
    except OSError:
        font = ImageFont.load_default()
        font_title = font

    label_offsets = {
        "baietan_mixc": (-98, -26),
        "etanfang": (-86, 8),
        "gba_art_center": (12, -16),
        "art_center_pier": (12, 4),
        "fangcun_tunnel_portal": (-124, 6),
        "xinyi_club": (-74, 12),
        "white_swan_hotel": (-108, 10),
        "shamian_church": (-106, -16),
        "hsbc_shamian": (10, -20),
        "shamian_exhibition": (10, 8),
        "our_lady_lourdes": (10, -14),
        "renmin_bridge": (-92, 12),
        "canton_customs": (12, -16),
        "nanfang_building": (12, 4),
        "link_plaza_huangsha": (12, -16),
        "huangsha_pier": (-96, -16),
        "huangsha_tunnel_portal": (-130, -14),
        "gz_railway_museum": (-110, -24),
        "bahe_huiguan": (12, 6),
        "yongqingfang_core": (14, -4),
        "bruce_lee_house": (-106, -16),
        "cantonese_opera_museum": (-130, -26),
        "moon_bridge": (12, -18),
    }

    for idx, lm in enumerate(proj["heroLandmarks"], 1):
        cx, cy = lm["canvas"]
        r = 5
        draw.ellipse([cx - r, cy - r, cx + r, cy + r], fill=(198, 63, 53, 255), outline=(252, 249, 239, 255), width=2)
        ox, oy = label_offsets.get(lm["id"], (10, -14))
        lbl = f"{idx}.{lm['id']}"
        lx, ly = cx + ox, cy + oy
        bb = draw.textbbox((lx, ly), lbl, font=font)
        draw.rectangle([bb[0] - 2, bb[1] - 1, bb[2] + 2, bb[3] + 1], fill=(252, 249, 239, 220), outline=(94, 72, 60, 180))
        draw.text((lx, ly), lbl, fill=(44, 29, 23, 255), font=font)

    # Title & Legend
    draw.rectangle([16, 14, 710, 96], fill=(252, 249, 239, 230), outline=(94, 72, 60, 200))
    draw.text((26, 22), "Baietan - Shamian - Yongqingfang OSM 2:1 Reference (1792x1152, K=0.45)", fill=(44, 29, 23, 255), font=font_title)
    st = proj["meta"]["stats"]
    dc = st["districtCounts"]
    draw.text(
        (26, 48),
        f"23 Heroes | {st['contextBuildings']} Context Buildings: Qilou={dc['qilou_arcade']} Xiguan={dc['xiguan_courtyard']} Shamian={dc['shamian_verandah']} Huangsha={dc['huangsha_mixed']} Baietan={dc['baietan_modern']}",
        fill=(59, 40, 32, 255),
        font=font,
    )
    draw.text(
        (26, 68),
        "Compass: N=Top-Right, E=Bottom-Right | Purple=Zhujiang Tunnel | Teal=Pearl River/Shajichong/Lizhiwan",
        fill=(94, 72, 60, 255),
        font=font,
    )

    img.save(out_png)


if __name__ == "__main__":
    sys.exit(main())
