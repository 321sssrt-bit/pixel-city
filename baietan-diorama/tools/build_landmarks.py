#!/usr/bin/env python3
"""Procedural 2:1 Isometric Pixel-Art Hero Landmark Studio for Baietan-Shamian-Yongqingfang.

Builds all 23 hero landmark triplets (`*_day.png`, `*_normal.png`, `*_emit.png`) and
`baietan-diorama/data/landmarks_manifest.json`, strictly palette-locked to
`.agents/skills/afterbloom-paper-art/assets/afterbloom_iso_paper.gpl`.

Technical Contract:
- Warm espresso ink outlines (#2C1D17 / #3B2820) — NEVER pure #000000.
- Binary alpha only (0 or 255), 1:1 day/normal alpha parity, emit strictly inside opaque day.
- Tangent-space normal RGB encoding (+X right, +Y UP, +Z viewer, B >= 128) matching gz-diorama.
- Scale: ISO_UNITS_PER_METER = 0.45 (LAT0=23.1100, LON0=113.2355).
- Binds real `osm_projected.json` coordinates/anchors when present, with exact locked-projection fallback.
"""
from __future__ import annotations

import argparse
import json
import math
import sys
import time
from pathlib import Path
from typing import Callable, Iterable, Optional

from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
DIORAMA_ROOT = ROOT / "baietan-diorama"
GPL_PATH = ROOT / ".agents/skills/afterbloom-paper-art/assets/afterbloom_iso_paper.gpl"
OSM_PROJ_PATH = DIORAMA_ROOT / "data" / "osm_projected.json"
ASSETS_DIR = DIORAMA_ROOT / "assets" / "landmarks"
MANIFEST_PATH = DIORAMA_ROOT / "data" / "landmarks_manifest.json"

LAT0 = 23.1100
LON0 = 113.2355
M_PER_DEG_LAT = 110751.0
M_PER_DEG_LON = 111320.0 * math.cos(math.radians(LAT0))
ISO_UNITS_PER_METER = 0.45

TRANSPARENT = (0, 0, 0, 0)

# 96 palette keys matching afterbloom_iso_paper.gpl in exact order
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
    # Chapel Slate, Conifers, Sakura & Glass (45-56)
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
    # Wall Minerals: Coal, Copper, Crystal (81-88)
    "coal_deep", "coal_mid", "copper_patina", "copper_mid", "copper_hi",
    "crystal_deep", "crystal_mid", "crystal_hi",
    # River Delta & Modern Steel/Glass/Wi-Fi (89-95)
    "delta_sand", "delta_shade", "steel_dark", "steel_mid", "steel_light",
    "glass_tint", "wifi_violet",
]


def load_palette(gpl_path: Path) -> dict[str, tuple[int, int, int, int]]:
    colors: list[tuple[int, int, int, int]] = []
    for raw in gpl_path.read_text(encoding="utf-8").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or line.startswith(("GIMP", "Name:", "Columns:")):
            continue
        parts = line.split()
        if len(parts) >= 3 and parts[0].isdigit() and parts[1].isdigit() and parts[2].isdigit():
            colors.append((int(parts[0]), int(parts[1]), int(parts[2]), 255))
    if len(colors) != len(PALETTE_KEYS):
        raise ValueError(f"Palette count mismatch: {len(colors)} vs {len(PALETTE_KEYS)}")
    return dict(zip(PALETTE_KEYS, colors))


C = load_palette(GPL_PATH)


# =============================================================================
# Tangent-Space Normal Map Encoding (exact match to gz-diorama WebGL2 shader)
# =============================================================================
def pack_normal(nx: float, ny: float, nz: float) -> tuple[int, int, int, int]:
    if nz < 0.05:
        nz = 0.05
    length = math.sqrt(nx * nx + ny * ny + nz * nz)
    if length < 1e-6:
        nx, ny, nz = 0.0, 0.0, 1.0
    else:
        nx, ny, nz = nx / length, ny / length, nz / length
    r = max(0, min(255, int(math.floor((nx * 0.5 + 0.5) * 255.0 + 0.5))))
    g = max(0, min(255, int(math.floor((ny * 0.5 + 0.5) * 255.0 + 0.5))))
    b = max(128, min(255, int(math.floor((nz * 0.5 + 0.5) * 255.0 + 0.5))))
    return (r, g, b, 255)


NORM_ROOF_SW = pack_normal(-0.48, 0.62, 0.62)
NORM_ROOF_SE = pack_normal(0.48, 0.62, 0.62)
NORM_WALL_SW = pack_normal(-0.66, 0.05, 0.75)
NORM_WALL_SE = pack_normal(0.66, 0.05, 0.75)
NORM_TOP = pack_normal(0.00, 0.78, 0.62)
NORM_CAMERA = pack_normal(0.00, 0.14, 0.99)
NORM_OUTLINE_FALLBACK = (128, 140, 245, 255)


def ihash(x: int, y: int, seed: int = 17) -> int:
    n = (int(x) * 374761393 + int(y) * 668265263 + int(seed) * 1442695041) & 0x7FFFFFFF
    n = ((n * 1103515245) + 12345) & 0x7FFFFFFF
    return n % 10000


def clamp(v: float, lo: float, hi: float) -> float:
    return lo if v < lo else (hi if v > hi else v)


def lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def project_latlon(lat: float, lon: float) -> tuple[float, float]:
    east_m = (lon - LON0) * M_PER_DEG_LON
    south_m = (LAT0 - lat) * M_PER_DEG_LAT
    wx = ISO_UNITS_PER_METER * (east_m - south_m)
    wy = 0.5 * ISO_UNITS_PER_METER * (east_m + south_m)
    return (round(wx, 1), round(wy, 1))


# =============================================================================
# Core 2:1 Isometric Triple-Canvas Rasterizer (Day + Normal + Emit)
# =============================================================================
class IsoTriple:
    """Simultaneous pixel-art buffer for day albedo, tangent normal, and night emit."""

    def __init__(self, w: int, h: int, anchor_x: Optional[int] = None, anchor_y: Optional[int] = None):
        # Add generous scratch headroom during drawing; finish() trims tightly with guaranteed margin
        self._pad_x = 24
        self._pad_top = 48
        self._pad_bot = 16
        self.w = w + self._pad_x * 2
        self.h = h + self._pad_top + self._pad_bot
        base_ax = w // 2 if anchor_x is None else anchor_x
        base_ay = h - 8 if anchor_y is None else anchor_y
        self.anchor_x = base_ax + self._pad_x
        self.anchor_y = base_ay + self._pad_top
        n = self.w * self.h
        self.day: list[tuple[int, int, int, int]] = [TRANSPARENT] * n
        self.norm: list[tuple[int, int, int, int]] = [TRANSPARENT] * n
        self.emit: list[tuple[int, int, int, int]] = [TRANSPARENT] * n
        # Keep ground contacts relative to the anchor, independent of PNG trimming.
        self.bases: list[list[tuple[int, int]]] = []

    def proj(self, ox: float, oy: float, u: float, v: float, z: float = 0.0) -> tuple[int, int]:
        sx = int(math.floor(ox + (u - v) + 0.5))
        sy = int(math.floor(oy + (u + v) * 0.5 - z + 0.5))
        return sx, sy

    def centered_origin(self, span_u: float, span_v: float, ax: Optional[int] = None, ay: Optional[int] = None) -> tuple[int, int]:
        """Origin (ox, oy) so exact footprint center (span_u/2, span_v/2, 0) aligns to (anchor_x, anchor_y)."""
        ax = self.anchor_x if ax is None else ax
        ay = self.anchor_y if ay is None else ay
        ox = int(round(ax - (span_u - span_v) * 0.5))
        oy = int(round(ay - (span_u + span_v) * 0.25))
        return ox, oy

    def put(
        self,
        x: int,
        y: int,
        col: Optional[tuple[int, int, int, int]],
        norm: Optional[tuple[int, int, int, int]] = None,
        emit: Optional[tuple[int, int, int, int]] = None,
        clear_emit: bool = True,
    ) -> None:
        if col is None:
            return
        if 0 <= x < self.w and 0 <= y < self.h:
            idx = y * self.w + x
            self.day[idx] = col
            if norm is not None:
                self.norm[idx] = norm
            if emit is not None:
                self.emit[idx] = emit
            elif clear_emit:
                self.emit[idx] = TRANSPARENT

    def put_emit(self, x: int, y: int, emit: tuple[int, int, int, int]) -> None:
        if 0 <= x < self.w and 0 <= y < self.h:
            idx = y * self.w + x
            dc = self.day[idx]
            if dc[3] > 128 and dc != C["ink"] and dc != C["ink_deep"]:
                self.emit[idx] = emit

    def line(
        self,
        x0: int,
        y0: int,
        x1: int,
        y1: int,
        col: tuple[int, int, int, int],
        norm: Optional[tuple[int, int, int, int]] = NORM_CAMERA,
        emit: Optional[tuple[int, int, int, int]] = None,
        thick: int = 1,
    ) -> None:
        x0, y0, x1, y1 = int(round(x0)), int(round(y0)), int(round(x1)), int(round(y1))
        dx = abs(x1 - x0)
        sx = 1 if x0 < x1 else -1
        dy = -abs(y1 - y0)
        sy = 1 if y0 < y1 else -1
        err = dx + dy
        while True:
            self.put(x0, y0, col, norm, emit)
            if thick >= 2:
                self.put(x0 + 1, y0, col, norm, emit)
                self.put(x0, y0 + 1, col, norm, emit)
            if thick >= 3:
                self.put(x0 - 1, y0, col, norm, emit)
                self.put(x0, y0 - 1, col, norm, emit)
            if x0 == x1 and y0 == y1:
                break
            e2 = 2 * err
            if e2 >= dy:
                err += dy
                x0 += sx
            if e2 <= dx:
                err += dx
                y0 += sy

    def fill_rect(
        self,
        x0: int,
        y0: int,
        w: int,
        h: int,
        col: tuple[int, int, int, int],
        norm: tuple[int, int, int, int] = NORM_CAMERA,
        emit: Optional[tuple[int, int, int, int]] = None,
    ) -> None:
        for py in range(y0, y0 + h):
            for px in range(x0, x0 + w):
                self.put(px, py, col, norm, emit)

    def fill_ellipse(
        self,
        cx: float,
        cy: float,
        rx: float,
        ry: float,
        col: tuple[int, int, int, int],
        norm: Optional[tuple[int, int, int, int]] = NORM_TOP,
        emit: Optional[tuple[int, int, int, int]] = None,
        shader: Optional[Callable] = None,
    ) -> None:
        x0, x1 = int(math.floor(cx - rx - 1)), int(math.ceil(cx + rx + 1))
        y0, y1 = int(math.floor(cy - ry - 1)), int(math.ceil(cy + ry + 1))
        irx = 1.0 / max(rx, 0.5)
        iry = 1.0 / max(ry, 0.5)
        for py in range(y0, y1 + 1):
            for px in range(x0, x1 + 1):
                nx = (px - cx) * irx
                ny = (py - cy) * iry
                if nx * nx + ny * ny <= 1.0:
                    if shader:
                        sc, sn, se = shader(px, py, nx, ny)
                        if sc is not None:
                            self.put(px, py, sc, sn or norm, se)
                    else:
                        self.put(px, py, col, norm, emit)

    def fill_tri(
        self,
        x0: float, y0: float,
        x1: float, y1: float,
        x2: float, y2: float,
        col: tuple[int, int, int, int],
        norm: tuple[int, int, int, int],
        emit: Optional[tuple[int, int, int, int]] = None,
        shader: Optional[Callable] = None,
    ) -> None:
        min_x = max(0, int(math.floor(min(x0, x1, x2))))
        max_x = min(self.w - 1, int(math.ceil(max(x0, x1, x2))))
        min_y = max(0, int(math.floor(min(y0, y1, y2))))
        max_y = min(self.h - 1, int(math.ceil(max(y0, y1, y2))))
        denom = (y1 - y2) * (x0 - x2) + (x2 - x1) * (y0 - y2)
        if abs(denom) < 1e-4:
            return
        inv_d = 1.0 / denom
        for py in range(min_y, max_y + 1):
            for px in range(min_x, max_x + 1):
                w0 = ((y1 - y2) * (px - x2) + (x2 - x1) * (py - y2)) * inv_d
                w1 = ((y2 - y0) * (px - x2) + (x0 - x2) * (py - y2)) * inv_d
                w2 = 1.0 - w0 - w1
                if w0 >= -0.002 and w1 >= -0.002 and w2 >= -0.002:
                    if shader:
                        sc, sn, se = shader(px, py, w0, w1, w2)
                        if sc is not None:
                            self.put(px, py, sc, sn or norm, se)
                    else:
                        self.put(px, py, col, norm, emit)

    def fill_poly(
        self,
        pts: list[tuple[float, float]],
        col: tuple[int, int, int, int],
        norm: tuple[int, int, int, int],
        emit: Optional[tuple[int, int, int, int]] = None,
        shader: Optional[Callable] = None,
    ) -> None:
        if len(pts) < 3:
            return
        p0 = pts[0]
        for i in range(1, len(pts) - 1):
            self.fill_tri(p0[0], p0[1], pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1], col, norm, emit, shader)

    def box(
        self,
        ox: float,
        oy: float,
        u0: int,
        v0: int,
        u1: int,
        v1: int,
        z0: int,
        z1: int,
        sw=None,
        se=None,
        top=None,
        chamfer: int = 0,
        chamfer_face=None,
        corner_col: Optional[tuple[int, int, int, int]] = None,
        roof_rim: Optional[tuple[int, int, int, int]] = None,
    ) -> None:
        """Draw an isometric 3D prism with SW sunlit wall, SE shaded wall, and Top deck."""
        if z0 == 0 and u1 > u0 and v1 > v0:
            self.bases.append([
                self.proj(ox - self.anchor_x, oy - self.anchor_y, u, v)
                for u, v in ((u0, v0), (u1, v0), (u1, v1), (u0, v1))
            ])
        sw = C["plaster_sun"] if sw is None else sw
        se = C["plaster_mid"] if se is None else se
        top = C["stone_crown"] if top is None else top

        def eval_mat(mat, a, b, u, v, z, sx, sy, default_norm):
            if callable(mat):
                res = mat(a, b, u, v, z, sx, sy)
                if res is None:
                    return None, None, default_norm
                if len(res) == 2:
                    return res[0], res[1], default_norm
                return res[0], res[1], (res[2] or default_norm)
            return mat, None, default_norm

        # SW wall (v = v1, u in u0..u1) — sunlit front-left
        for u in range(u0 + chamfer, u1 - chamfer + 1):
            sx, sy0 = self.proj(ox, oy, u, v1, 0)
            for z in range(z0, z1 + 1):
                sy = sy0 - z
                col, em, nm = eval_mat(sw, u - u0, z - z0, u, v1, z, sx, sy, NORM_WALL_SW)
                if col is not None:
                    self.put(sx, sy, col, nm, em)

        # SE wall (u = u1, v in v0..v1) — cool-shaded front-right
        for v in range(v0 + chamfer, v1 - chamfer + 1):
            sx, sy0 = self.proj(ox, oy, u1, v, 0)
            for z in range(z0, z1 + 1):
                sy = sy0 - z
                col, em, nm = eval_mat(se, v - v0, z - z0, u1, v, z, sx, sy, NORM_WALL_SE)
                if col is not None:
                    self.put(sx, sy, col, nm, em)

        # Optional 45-degree South front chamfer
        if chamfer > 0:
            cf = chamfer_face if chamfer_face is not None else sw
            ch_norm = pack_normal(0.0, 0.08, 0.99)
            for i in range(0, chamfer + 1):
                u = u1 - chamfer + i
                v = v1 - i
                sx, sy0 = self.proj(ox, oy, u, v, 0)
                for z in range(z0, z1 + 1):
                    sy = sy0 - z
                    col, em, nm = eval_mat(cf, i, z - z0, u, v, z, sx, sy, ch_norm)
                    if col is not None:
                        self.put(sx, sy, col, nm, em)

        # Top deck (z = z1)
        for u in range(u0, u1 + 1):
            for v in range(v0, v1 + 1):
                if chamfer > 0 and (
                    (u - u0) + (v - v0) < chamfer
                    or (u1 - u) + (v - v0) < chamfer
                    or (u - u0) + (v1 - v) < chamfer
                    or (u1 - u) + (v1 - v) < chamfer
                ):
                    continue
                sx, sy = self.proj(ox, oy, u, v, z1)
                col, em, nm = eval_mat(top, u - u0, v - v0, u, v, z1, sx, sy, NORM_TOP)
                if col is not None:
                    self.put(sx, sy, col, nm, em)

        if corner_col is not None and chamfer == 0:
            sx, sy0 = self.proj(ox, oy, u1, v1, 0)
            for z in range(z0, z1 + 1):
                self.put(sx, sy0 - z, corner_col, NORM_CAMERA, None)

        if roof_rim is not None:
            for u in range(u0 + chamfer, u1 - chamfer + 1):
                sx, sy = self.proj(ox, oy, u, v1, z1)
                self.put(sx, sy, roof_rim, NORM_TOP, None)
            for v in range(v0 + chamfer, v1 - chamfer + 1):
                sx, sy = self.proj(ox, oy, u1, v, z1)
                self.put(sx, sy, roof_rim, NORM_TOP, None)

    def pitched_roof(
        self,
        ox: float,
        oy: float,
        u0: int,
        v0: int,
        u1: int,
        v1: int,
        z_base: int,
        ridge_h: int,
        axis: str = "u",
        lit_col=None,
        shade_col=None,
        ridge_col=None,
        gable_col=None,
        hip: bool = False,
        upturned: bool = False,
        tile_rib: int = 3,
        emit_eaves: Optional[tuple[int, int, int, int]] = None,
    ) -> None:
        """Draw a pitched, hipped, or Lingnan upturned-eave roof with proper slope normals."""
        lit_col = lit_col or C["terra_sun"]
        shade_col = shade_col or C["terra_shade"]
        ridge_col = ridge_col or C["stone_crown"]
        gable_col = gable_col or C["plaster_mid"]
        span_u = max(1, u1 - u0)
        span_v = max(1, v1 - v0)

        # Draw gable end wall first if not hipped
        if not hip:
            if axis == "u":
                # Visible gable on SE end (u = u1)
                mid_v = 0.5 * (v0 + v1)
                half_v = max(0.5, span_v * 0.5)
                for v in range(v0, v1 + 1):
                    t = 1.0 - abs(v - mid_v) / half_v
                    hz = int(round(t * ridge_h))
                    sx, sy0 = self.proj(ox, oy, u1, v, 0)
                    for z in range(z_base, z_base + hz + 1):
                        self.put(sx, sy0 - z, gable_col, NORM_WALL_SE, None)
            else:
                # Visible gable on SW end (v = v1)
                mid_u = 0.5 * (u0 + u1)
                half_u = max(0.5, span_u * 0.5)
                for u in range(u0, u1 + 1):
                    t = 1.0 - abs(u - mid_u) / half_u
                    hz = int(round(t * ridge_h))
                    sx, sy0 = self.proj(ox, oy, u, v1, 0)
                    for z in range(z_base, z_base + hz + 1):
                        self.put(sx, sy0 - z, gable_col, NORM_WALL_SW, None)

        # Paint roof surface back-to-front (increasing u+v)
        coords = [(u, v) for u in range(u0, u1 + 1) for v in range(v0, v1 + 1)]
        coords.sort(key=lambda p: p[0] + p[1])
        mid_u = 0.5 * (u0 + u1)
        mid_v = 0.5 * (v0 + v1)
        half_u = max(0.5, span_u * 0.5)
        half_v = max(0.5, span_v * 0.5)

        for u, v in coords:
            du = abs(u - mid_u) / half_u
            dv = abs(v - mid_v) / half_v
            if hip:
                t = max(0.0, 1.0 - max(du, dv))
            elif axis == "u":
                t = max(0.0, 1.0 - dv)
            else:
                t = max(0.0, 1.0 - du)

            # Lingnan concave sweep + upturned eaves at corners
            if upturned:
                h_curve = (t ** 1.25) * ridge_h
                corner_lift = max(0.0, (du - 0.68) * 3.0) * max(0.0, (dv - 0.68) * 3.0)
                z = int(round(z_base + h_curve + corner_lift * 2.2))
            else:
                z = int(round(z_base + t * ridge_h))

            # Choose slope lighting & normal
            if axis == "u":
                is_front = v >= mid_v
                is_ridge = dv < 0.14 if not hip else (dv < 0.16 and du <= 0.72)
                norm = NORM_ROOF_SW if is_front else NORM_ROOF_SE
                if hip and du > dv:
                    norm = NORM_ROOF_SE if u >= mid_u else NORM_ROOF_SW
                    is_front = u < mid_u
            else:
                is_front = u <= mid_u
                is_ridge = du < 0.14 if not hip else (du < 0.16 and dv <= 0.72)
                norm = NORM_ROOF_SW if is_front else NORM_ROOF_SE
                if hip and dv > du:
                    norm = NORM_ROOF_SW if v >= mid_v else NORM_ROOF_SE
                    is_front = v >= mid_v

            if is_ridge:
                col = ridge_col
                norm = NORM_TOP
            else:
                rib = ((u if axis == "u" else v) % tile_rib) == 0
                if is_front:
                    col = shade_col if rib else lit_col
                else:
                    col = C["ink_sepia"] if (rib and shade_col == C["slate_dark"]) else shade_col

            sx, sy = self.proj(ox, oy, u, v, z)
            em = None
            if emit_eaves is not None and (v == v1 or u == u1):
                em = emit_eaves
            self.put(sx, sy, col, norm, em)
            # Thicken eaves by 1px downward to avoid stair gaps on steep roofs
            if z > z_base:
                self.put(sx, sy + 1, col, norm, em)

    def dome(
        self,
        cx: float,
        cy: float,
        z_base: float,
        rx: float,
        ry: float,
        height: float,
        lit_col=None,
        mid_col=None,
        shade_col=None,
        rib_col=None,
        ribs: int = 6,
    ) -> None:
        """Draw a 3D architectural dome/cupola with smooth spherical normals."""
        lit_col = lit_col or C["copper_patina"]
        mid_col = mid_col or C["slate_mid"]
        shade_col = shade_col or C["slate_dark"]
        rib_col = rib_col or C["stone_sun"]
        steps = max(4, int(round(height * 1.4)))
        for s in range(steps + 1):
            frac = s / steps
            theta = frac * math.pi * 0.5
            r_scale = math.cos(theta)
            z = z_base + math.sin(theta) * height
            crx = max(0.6, rx * r_scale)
            cry = max(0.4, ry * r_scale)
            ny_up = math.sin(theta)
            for dy in range(int(-math.ceil(cry) - 1), int(math.ceil(cry) + 2)):
                for dx in range(int(-math.ceil(crx) - 1), int(math.ceil(crx) + 2)):
                    nx = dx / max(crx, 0.5)
                    ny = dy / max(cry, 0.5)
                    if nx * nx + ny * ny <= 1.0:
                        sx = int(round(cx + dx))
                        sy = int(round(cy + dy - z))
                        ang = math.atan2(ny, nx)
                        rib_hit = ribs > 0 and abs(math.sin(ang * ribs * 0.5)) < 0.14 and frac < 0.92
                        if rib_hit:
                            col = rib_col
                        elif nx < -0.18 or frac > 0.72:
                            col = lit_col
                        elif nx < 0.30:
                            col = mid_col
                        else:
                            col = shade_col
                        nnx = clamp(nx * math.cos(theta), -0.95, 0.95)
                        nnz = math.sqrt(max(0.12, 1.0 - nnx * nnx - ny_up * ny_up * 0.5))
                        self.put(sx, sy, col, pack_normal(nnx, ny_up * 0.85, nnz), None)

    def banyan_tree(
        self,
        cx: float,
        cy: float,
        rx: float,
        ry: float,
        h: float,
        seed: int = 41,
        trunk_h: int = 6,
    ) -> None:
        """Draw a classic Lingnan riverside banyan tree with gnarled trunk and layered sunlit canopy."""
        # Trunk + aerial roots
        for tz in range(0, trunk_h + 2):
            self.put(int(round(cx)), int(round(cy - tz)), C["timber_mid"], NORM_WALL_SW)
            self.put(int(round(cx + 1)), int(round(cy - tz)), C["timber_dark"], NORM_WALL_SE)
            if tz < trunk_h - 1:
                self.put(int(round(cx - 2)), int(round(cy - tz)), C["timber_dark"], NORM_WALL_SW)
                self.put(int(round(cx + 2)), int(round(cy - tz)), C["soil_dark"], NORM_WALL_SE)

        # Layered lush banyan canopy lobes
        lobes = [
            (0.0, 0.0, rx, ry, 0.55),
            (-rx * 0.45, ry * 0.15, rx * 0.65, ry * 0.68, 0.45),
            (rx * 0.45, ry * 0.12, rx * 0.65, ry * 0.65, 0.42),
            (-rx * 0.18, -ry * 0.25, rx * 0.72, ry * 0.65, 0.78),
            (rx * 0.22, -ry * 0.20, rx * 0.60, ry * 0.55, 0.72),
        ]
        for lx, ly, lrx, lry, lh in lobes:
            lcx = cx + lx
            lcy = cy - trunk_h - h * lh + ly
            for py in range(int(math.floor(lcy - lry - 1)), int(math.ceil(lcy + lry + 2))):
                for px in range(int(math.floor(lcx - lrx - 1)), int(math.ceil(lcx + lrx + 2))):
                    nx = (px - lcx) / max(lrx, 0.5)
                    ny = (py - lcy) / max(lry, 0.5)
                    d2 = nx * nx + ny * ny
                    if d2 <= 1.0:
                        jitter = (ihash(px, py, seed) % 100) / 100.0
                        light = -nx * 0.52 - ny * 0.65 + (jitter - 0.5) * 0.35
                        if light > 0.46:
                            col = C["jungle_hi"]
                        elif light > 0.18:
                            col = C["jungle_sun"]
                        elif light > -0.15:
                            col = C["jungle_mid"]
                        elif light > -0.45:
                            col = C["jungle_shade"]
                        else:
                            col = C["jungle_deep"]
                        nz = math.sqrt(max(0.15, 1.0 - min(0.85, d2)))
                        self.put(px, py, col, pack_normal(nx * 0.65, -ny * 0.65 + 0.25, nz), None)

    def add_outline(self, outline_col: Optional[tuple[int, int, int, int]] = None) -> None:
        """Crisp 1px 4-connected exterior outline in warm dark espresso (#3B2820 / #2C1D17)."""
        outline_col = outline_col or C["ink"]
        w, h = self.w, self.h
        day = self.day
        pts: list[int] = []
        for y in range(h):
            row = y * w
            for x in range(w):
                idx = row + x
                if day[idx][3] == 0:
                    if (
                        (x > 0 and day[idx - 1][3] > 128)
                        or (x < w - 1 and day[idx + 1][3] > 128)
                        or (y > 0 and day[idx - w][3] > 128)
                        or (y < h - 1 and day[idx + w][3] > 128)
                    ):
                        pts.append(idx)
        for idx in pts:
            day[idx] = outline_col

    def clean_emit(self) -> None:
        ink = C["ink"]
        ink_deep = C["ink_deep"]
        day = self.day
        emit = self.emit
        for i in range(len(day)):
            if emit[i][3] > 0:
                dc = day[i]
                if dc[3] < 128 or dc == ink or dc == ink_deep:
                    emit[i] = TRANSPARENT

    def finalize_normals(self) -> None:
        """Enforce 1:1 binary alpha parity between day and normal; outline pixels inherit neighbor normals."""
        w, h = self.w, self.h
        day = self.day
        norm = self.norm
        fills: list[tuple[int, tuple[int, int, int, int]]] = []
        dirs4 = ((-1, 0), (1, 0), (0, -1), (0, 1))
        dirs8 = ((-1, -1), (1, -1), (-1, 1), (1, 1))

        for y in range(h):
            row = y * w
            for x in range(w):
                idx = row + x
                if day[idx][3] < 128:
                    norm[idx] = TRANSPARENT
                elif norm[idx][3] < 128:
                    sx = sy = sz = 0.0
                    cnt = 0
                    for dx, dy in dirs4:
                        nx, ny = x + dx, y + dy
                        if 0 <= nx < w and 0 <= ny < h:
                            np = norm[ny * w + nx]
                            if np[3] > 128:
                                sx += (np[0] / 255.0) * 2.0 - 1.0
                                sy += (np[1] / 255.0) * 2.0 - 1.0
                                sz += (np[2] / 255.0) * 2.0 - 1.0
                                cnt += 1
                    if cnt == 0:
                        for dx, dy in dirs8:
                            nx, ny = x + dx, y + dy
                            if 0 <= nx < w and 0 <= ny < h:
                                np = norm[ny * w + nx]
                                if np[3] > 128:
                                    sx += (np[0] / 255.0) * 2.0 - 1.0
                                    sy += (np[1] / 255.0) * 2.0 - 1.0
                                    sz += (np[2] / 255.0) * 2.0 - 1.0
                                    cnt += 1
                    if cnt > 0:
                        fills.append((idx, pack_normal(sx / cnt, sy / cnt, max(0.15, sz / cnt))))
                    else:
                        fills.append((idx, NORM_OUTLINE_FALLBACK))
        for idx, val in fills:
            norm[idx] = val

    def trim(self, pad: int = 3) -> None:
        """Tightly crop transparent margins while keeping exact `pad` px border and exact anchor."""
        w, h = self.w, self.h
        day = self.day
        min_x, min_y = w, h
        max_x, max_y = -1, -1
        for y in range(h):
            row = y * w
            for x in range(w):
                if day[row + x][3] > 0:
                    if x < min_x:
                        min_x = x
                    if x > max_x:
                        max_x = x
                    if y < min_y:
                        min_y = y
                    if y > max_y:
                        max_y = y
        if max_x < min_x:
            return
        x0 = min_x - pad
        y0 = min_y - pad
        nw = (max_x - min_x + 1) + pad * 2
        nh = (max_y - min_y + 1) + pad * 2
        # Keep even dimensions for crisp pixel-art atlas alignment
        if nw % 2 == 1:
            nw += 1
        if nh % 2 == 1:
            nh += 1

        def crop_buf(src: list[tuple[int, int, int, int]]) -> list[tuple[int, int, int, int]]:
            dst = [TRANSPARENT] * (nw * nh)
            for ny in range(nh):
                sy = y0 + ny
                if 0 <= sy < h:
                    srow = sy * w
                    drow = ny * nw
                    for nx in range(nw):
                        sx = x0 + nx
                        if 0 <= sx < w:
                            dst[drow + nx] = src[srow + sx]
            return dst

        self.day = crop_buf(self.day)
        self.norm = crop_buf(self.norm)
        self.emit = crop_buf(self.emit)
        self.w = nw
        self.h = nh
        self.anchor_x -= x0
        self.anchor_y -= y0

    def finish(self, outline_col: Optional[tuple[int, int, int, int]] = None) -> "IsoTriple":
        self.add_outline(outline_col)
        self.clean_emit()
        self.finalize_normals()
        self.trim(pad=3)
        return self

    def to_images(self) -> tuple[Image.Image, Image.Image, Image.Image]:
        def mk(buf: list[tuple[int, int, int, int]]) -> Image.Image:
            raw = bytearray(len(buf) * 4)
            for i, (r, g, b, a) in enumerate(buf):
                o = i * 4
                raw[o] = r
                raw[o + 1] = g
                raw[o + 2] = b
                raw[o + 3] = a
            return Image.frombytes("RGBA", (self.w, self.h), bytes(raw))

        return mk(self.day), mk(self.norm), mk(self.emit)


# =============================================================================
# Reusable Facade Shaders (Windows, Colonnades, Manchurian Glass, Curtains)
# =============================================================================
def colonnade_shader(
    wall_col,
    recess_col,
    trim_col,
    glass_col,
    span_len: int,
    h_total: int,
    floors: int = 3,
    bay_w: int = 5,
    emit_chance: int = 62,
    seed: int = 11,
    ground_arcade: bool = True,
    manchurian: bool = False,
):
    floor_h = max(5, h_total // max(1, floors))

    def shade(pos, z_rel, u, v, z, sx, sy):
        if z_rel == h_total or z_rel == 0:
            return trim_col, None
        fl = z_rel // floor_h
        fz = z_rel % floor_h
        if fz == 0 and fl > 0:
            return trim_col, None
        if pos <= 1 or pos >= span_len - 1:
            return trim_col if (z_rel % 3 == 0) else wall_col, None
        bay = (pos - 1) // bay_w
        bx = (pos - 1) % bay_w
        is_pillar = bx == 0 or bx == bay_w - 1
        if is_pillar:
            return wall_col, None
        # Arch top curve
        arch_top = floor_h - 1
        in_arch = (fz >= 1 and fz < arch_top) or (fz == arch_top and 1 < bx < bay_w - 2)
        if not in_arch:
            return wall_col, None
        # Ground-floor shaded arcade vs upper verandah/window
        h_val = ihash(bay + fl * 13, seed + fl * 7, seed) % 100
        lit = h_val < emit_chance
        if fl == 0 and ground_arcade:
            if fz <= 1:
                return recess_col, (C["emit_orange"] if lit and bx == bay_w // 2 else None)
            em = C["emit_gold"] if (lit and fz == floor_h - 2 and bx == bay_w // 2) else None
            return recess_col, em
        # Upper floors
        if fz == 1:
            return trim_col, None  # balustrade / sill
        if manchurian and (bx == bay_w // 2 or fz == floor_h - 2):
            m_cols = (C["mayor_crimson"], C["amber"], C["copper_patina"], C["crystal_deep"])
            m_emits = (C["emit_orange"], C["emit_gold"], C["copper_patina"], C["crystal_mid"])
            mi = (bay + fl + seed) % len(m_cols)
            return m_cols[mi], (m_emits[mi] if lit else None)
        em = None
        if lit:
            em = C["emit_core"] if (h_val % 3 == 0) else C["emit_gold"]
        return glass_col, em

    return shade


def curtain_wall_shader(
    glass_col,
    mullion_col,
    slab_col,
    floor_h: int = 5,
    bay_w: int = 4,
    emit_chance: int = 48,
    cool_accent: bool = False,
    seed: int = 23,
):
    def shade(pos, z_rel, u, v, z, sx, sy):
        if z_rel % floor_h == 0:
            return slab_col, None
        if pos % bay_w == 0:
            return mullion_col, None
        fl = z_rel // floor_h
        bay = pos // bay_w
        h_val = ihash(bay, fl, seed) % 100
        if h_val < emit_chance:
            if cool_accent and h_val % 4 == 0:
                return glass_col, C["crystal_hi"]
            em = C["emit_core"] if (h_val % 3 == 0) else C["emit_gold"]
            return glass_col, em
        return glass_col, None

    return shade


# =============================================================================
# All 23 Hero Landmark Builders
# =============================================================================

# --- 1. baietan_mixc: 白鹅潭万象城 (KPF "Pearl of the Pearl River") ---
def build_baietan_mixc() -> IsoTriple:
    t = IsoTriple(144, 118, anchor_x=72, anchor_y=104)
    ox, oy = t.centered_origin(68, 42)

    # Waterfront granite plaza base
    t.box(ox, oy, 0, 0, 68, 42, 0, 3, sw=C["stone_sun"], se=C["stone_mid"], top=C["stone_crown"])

    # L1-L3 main retail podium (warm ivory limestone + recessed modern glass)
    t.box(
        ox, oy, 3, 4, 64, 38, 3, 18,
        sw=curtain_wall_shader(C["glass_tint"], C["paper_cream"], C["stone_sun"], floor_h=5, bay_w=4, emit_chance=64, cool_accent=True, seed=101),
        se=curtain_wall_shader(C["window_glass"], C["stone_light"], C["stone_mid"], floor_h=5, bay_w=4, emit_chance=52, cool_accent=False, seed=102),
        top=C["paper_edge"],
        chamfer=5,
        chamfer_face=curtain_wall_shader(C["crystal_mid"], C["paper_ivory"], C["paper_cream"], floor_h=5, bay_w=3, emit_chance=82, cool_accent=False, seed=103),
    )

    # L4-L7 terraced waterfront sky decks (stepped setbacks with lush garden edges + glowing ribbons)
    terraces = [
        (7, 6, 58, 33, 18, 26, 4),
        (12, 8, 52, 29, 26, 34, 3),
        (17, 10, 45, 25, 34, 41, 2),
    ]
    for idx, (u0, v0, u1, v1, z0, z1, ch) in enumerate(terraces):
        t.box(
            ox, oy, u0, v0, u1, v1, z0, z1,
            sw=curtain_wall_shader(C["glass_tint"], C["paper_ivory"], C["paper_cream"], floor_h=4, bay_w=4, emit_chance=70, cool_accent=(idx == 2), seed=110 + idx),
            se=curtain_wall_shader(C["window_glass"], C["stone_light"], C["stone_mid"], floor_h=4, bay_w=4, emit_chance=55, cool_accent=False, seed=120 + idx),
            top=C["paper_cream"],
            chamfer=ch,
            roof_rim=C["paper_ivory"],
        )
        # Warm waterfront terrace glowing LED edge ribbon + greenery accents
        for u in range(u0 + ch, u1 - ch + 1):
            sx, sy = t.proj(ox, oy, u, v1, z0 + 1)
            t.put(sx, sy, C["paper_ivory"], NORM_WALL_SW, C["emit_gold"] if (u % 2 == 0) else C["emit_orange"])
            if u % 5 in (1, 2):
                gx, gy = t.proj(ox, oy, u, v1 + 1, z0 + 1)
                t.put(gx, gy, C["jungle_sun"], NORM_TOP)
        for v in range(v0 + ch, v1 - ch + 1):
            sx, sy = t.proj(ox, oy, u1, v, z0 + 1)
            t.put(sx, sy, C["stone_crown"], NORM_WALL_SE, C["emit_orange"] if (v % 3 == 0) else None)

    # KPF "Pearl of the Pearl River" (珠江之贝) — twin solid overlapping curved shell canopies!
    shells = [
        (33, 18, 25, 12, 40, 14),  # primary grand shell
        (46, 22, 16, 9, 34, 10),   # secondary waterfront shell
    ]
    for su, sv, ru, rv, z_base, lift in shells:
        coords = [(u, v) for u in range(su - ru, su + ru + 1) for v in range(sv - rv, sv + rv + 1)]
        coords.sort(key=lambda p: p[0] + p[1])
        for u, v in coords:
            nu = (u - su) / float(ru)
            nv = (v - sv) / float(rv)
            r2 = nu * nu + nv * nv
            if r2 <= 1.0:
                arch = math.sqrt(max(0.0, 1.0 - r2))
                # Smooth pearl-shell dome + subtle radial scalloping (clamped so never detaches)
                rib = 0.5 * math.cos(nu * math.pi * 4.0) * (1.0 - r2)
                z_top = int(round(z_base + arch * lift + (1.0 - nv) * 1.5 + rib))
                z_bot = max(z_base, z_top - 3)
                is_rim = r2 > 0.78
                nx = clamp(nu * 0.65, -0.75, 0.75)
                ny = clamp(0.60 + arch * 0.34, 0.25, 0.95)
                nz = math.sqrt(max(0.15, 1.0 - nx * nx - ny * ny * 0.35))
                nm = pack_normal(nx, ny, nz)
                # Solid vertical thickness so zero floating pixels or gaps!
                for z in range(z_bot, z_top + 1):
                    sx, sy = t.proj(ox, oy, u, v, z)
                    if z < z_top:
                        col = C["steel_light"] if is_rim else C["stone_light"]
                        em = C["emit_gold"] if (is_rim and z == z_bot and nv > 0.1 and (u % 2 == 0)) else None
                    elif is_rim:
                        col = C["paper_ivory"]
                        em = C["crystal_hi"] if (u + v) % 3 == 0 else C["emit_core"]
                    elif nu < 0.0 and nv < 0.35:
                        col = C["paper_ivory"]
                        em = None
                    elif nu < 0.42:
                        col = C["paper_cream"]
                        em = None
                    else:
                        col = C["stone_sun"]
                        em = None
                    t.put(sx, sy, col, nm, em)

    # Waterfront plaza banyan accent
    bx, by = t.proj(ox, oy, 64, 37, 3)
    t.banyan_tree(bx, by, 7, 5, 6, seed=108, trunk_h=4)
    return t.finish(C["ink"])


# --- 2. etanfang: 鹅潭坊 (100-year Pui Ying Academy red/grey-brick Lingnan courtyard arcade) ---
def build_etanfang() -> IsoTriple:
    t = IsoTriple(82, 66, anchor_x=41, anchor_y=56)
    ox, oy = t.centered_origin(36, 28)

    # Stone courtyard plinth
    t.box(ox, oy, 0, 0, 36, 28, 0, 2, sw=C["stone_light"], se=C["stone_mid"], top=C["stone_sun"])

    # North-West main red-brick Academy hall
    t.box(
        ox, oy, 2, 2, 32, 12, 2, 18,
        sw=colonnade_shader(C["brick_warm"], C["soil_deep"], C["plaster_sun"], C["window_glass"], 30, 16, floors=2, bay_w=5, emit_chance=72, seed=201),
        se=colonnade_shader(C["terra_shade"], C["soil_deep"], C["plaster_mid"], C["window_glass"], 10, 16, floors=2, bay_w=5, emit_chance=60, seed=202),
        top=C["slate_mid"],
    )
    t.pitched_roof(ox, oy, 1, 1, 33, 13, 18, 9, axis="u", lit_col=C["terra_mid"], shade_col=C["terra_deep"], ridge_col=C["stone_crown"], gable_col=C["brick_warm"], upturned=True)

    # West red/grey-brick wing enclosing courtyard
    t.box(
        ox, oy, 2, 12, 12, 26, 2, 14,
        sw=colonnade_shader(C["steel_mid"], C["coal_deep"], C["stone_sun"], C["window_glass"], 10, 12, floors=2, bay_w=4, emit_chance=68, seed=203),
        se=colonnade_shader(C["slate_dark"], C["coal_deep"], C["stone_mid"], C["window_glass"], 14, 12, floors=2, bay_w=4, emit_chance=65, seed=204),
        top=C["slate_mid"],
    )
    t.pitched_roof(ox, oy, 1, 12, 13, 27, 14, 6, axis="v", lit_col=C["slate_light"], shade_col=C["slate_dark"], ridge_col=C["stone_sun"], gable_col=C["steel_mid"])

    # East grey-brick arcade gallery wing
    t.box(
        ox, oy, 24, 12, 34, 26, 2, 14,
        sw=colonnade_shader(C["brick_warm"], C["soil_deep"], C["plaster_sun"], C["window_glass"], 10, 12, floors=2, bay_w=4, emit_chance=72, seed=205),
        se=colonnade_shader(C["terra_shade"], C["soil_deep"], C["plaster_mid"], C["window_glass"], 14, 12, floors=2, bay_w=4, emit_chance=68, seed=206),
        top=C["slate_mid"],
    )
    t.pitched_roof(ox, oy, 23, 12, 35, 27, 14, 6, axis="v", lit_col=C["terra_sun"], shade_col=C["terra_shade"], ridge_col=C["stone_crown"], gable_col=C["terra_shade"])

    # Courtyard tree & glowing courtyard lantern
    cx, cy = t.proj(ox, oy, 18, 20, 2)
    t.banyan_tree(cx, cy, 5, 4, 5, seed=209, trunk_h=3)
    lx, ly = t.proj(ox, oy, 18, 25, 4)
    t.put(lx, ly, C["amber"], NORM_CAMERA, C["emit_core"])
    t.put(lx, ly + 1, C["timber_dark"], NORM_CAMERA)
    return t.finish(C["ink"])


# --- 3. gba_art_center: 白鹅潭大湾区艺术中心 (He Jingtang's 360m white ceramic "Cultural Megaship") ---
def build_gba_art_center() -> IsoTriple:
    t = IsoTriple(180, 118, anchor_x=90, anchor_y=104)
    ox, oy = t.centered_origin(96, 28, ax=t.anchor_x - 12, ay=t.anchor_y)

    # Grand Baietan riverfront granite promenade plinth
    t.box(ox, oy, 0, 0, 96, 28, 0, 4, sw=C["stone_sun"], se=C["stone_mid"], top=C["stone_crown"])

    # Pure-white crackle-glaze ceramic shader with dramatic arched waterfront galleries!
    def ceramic_hull(span_u: int, h_wall: int, arch_start_u: int, arch_end_u: int, is_se: bool = False, seed: int = 301):
        base_col = C["stone_sun"] if is_se else C["paper_ivory"]
        seam_col = C["stone_light"] if is_se else C["paper_edge"]
        rib_col = C["stone_mid"] if is_se else C["paper_cream"]

        def shade(pos, z_rel, u, v, z, sx, sy):
            # Ground & gallery grand luminous arches facing Baietan
            if not is_se and arch_start_u <= u <= arch_end_u and z_rel < 14:
                bay_w = 9
                bx = (u - arch_start_u) % bay_w
                dx = (bx - bay_w * 0.5) / (bay_w * 0.42)
                arch_z = 9 + int(round(math.sqrt(max(0.0, 1.0 - dx * dx)) * 4.0))
                if 1 <= bx <= bay_w - 2 and z_rel <= arch_z:
                    if z_rel >= arch_z - 1:
                        return C["stone_sun"], C["emit_core"]
                    em = C["emit_gold"] if z_rel > 2 else C["emit_orange"]
                    return C["window_glass"], em
                return base_col, None
            if z_rel == h_wall - 1:
                return C["paper_ivory"], (C["emit_core"] if (not is_se and u % 3 == 0) else None)
            if z_rel % 5 == 0:
                return seam_col, None
            if pos % 6 == 0:
                return rib_col, None
            if z_rel > 12 and (pos % 11 == 3) and (z_rel % 10 in (2, 3, 4, 5)):
                lit = (ihash(pos, z_rel, seed) % 100) < 62
                return C["glass_tint"], (C["emit_gold"] if lit else None)
            return base_col, None

        return shade

    # 3 stepped white ceramic pavilions composing the "Cultural Megaship" (文化巨轮):
    # (A) West Prow: Guangdong Art Museum (tallest, solid dramatic cantilevered ship prow!)
    t.box(
        ox, oy, 10, 4, 38, 24, 4, 32,
        sw=ceramic_hull(28, 28, 12, 36, False, 301),
        se=ceramic_hull(20, 28, 0, 0, True, 302),
        top=C["paper_cream"],
        roof_rim=C["stone_light"],
    )
    # Solid cantilevered prow overhang extending west (-u) above the waterfront!
    for z in range(17, 33):
        ext = int(round((z - 17) * 0.55))
        u_start = 10 - ext
        for u in range(u_start, 11):
            for v in range(5, 24):
                sx, sy = t.proj(ox, oy, u, v, z)
                if z == 32:
                    col = C["stone_light"] if (u == u_start or v in (5, 23)) else C["paper_ivory"]
                    t.put(sx, sy, col, NORM_TOP, None)
                elif v == 23:
                    col = C["paper_ivory"] if z % 4 != 0 else C["paper_edge"]
                    em = C["emit_gold"] if (z == 18 and u % 2 == 0) else None
                    t.put(sx, sy, col, NORM_WALL_SW, em)
                elif u == u_start:
                    t.put(sx, sy, C["stone_mid"] if z < 23 else C["stone_light"], NORM_WALL_SW, None)
    for u in range(10, 38):
        sx, sy = t.proj(ox, oy, u, 4, 32)
        t.put(sx, sy, C["stone_light"], NORM_TOP)

    # (B) Center Hull: Intangible Heritage Museum (mid-height sweeping terraced gallery)
    t.box(
        ox, oy, 38, 3, 68, 25, 4, 25,
        sw=ceramic_hull(30, 21, 40, 66, False, 303),
        se=ceramic_hull(22, 21, 0, 0, True, 304),
        top=C["paper_cream"],
        roof_rim=C["paper_ivory"],
    )
    for u in range(40, 66):
        arch_lift = int(round(math.sin(((u - 40) / 26.0) * math.pi) * 6.0))
        for v in range(6, 22):
            sx, sy = t.proj(ox, oy, u, v, 25 + arch_lift)
            col = C["paper_ivory"] if v < 16 else C["paper_cream"]
            t.put(sx, sy, col, NORM_TOP, None)
            if v == 21:
                for dz in range(0, arch_lift + 1):
                    wsx, wsy = t.proj(ox, oy, u, 21, 25 + dz)
                    em = C["emit_core"] if (dz == 2 and u % 3 != 0) else None
                    t.put(wsx, wsy, C["glass_tint"] if dz in (1, 2, 3) else C["paper_ivory"], NORM_WALL_SW, em)

    # (C) East Stern: Guangdong Literature Museum (gracefully stepped stern wing)
    t.box(
        ox, oy, 68, 5, 92, 23, 4, 18,
        sw=ceramic_hull(24, 14, 70, 90, False, 305),
        se=ceramic_hull(18, 14, 0, 0, True, 306),
        top=C["paper_ivory"],
        chamfer=3,
        roof_rim=C["paper_cream"],
    )

    for u in range(6, 90, 8):
        sx, sy = t.proj(ox, oy, u, 26, 5)
        t.put(sx, sy, C["stone_crown"], NORM_CAMERA, C["emit_gold"])
    return t.finish(C["ink"])


# --- 4. art_center_pier: 白鹅潭艺术中心码头 (Sleek modern ferry pier grounded on Fangcun stone quay + pilings) ---
def build_art_center_pier() -> IsoTriple:
    t = IsoTriple(82, 58, anchor_x=41, anchor_y=45)
    ox, oy = t.centered_origin(40, 20)

    # Solid submerged concrete & timber fender pilings grounding the eastern/waterfront pontoon
    for pu in (14, 20, 26, 32, 37):
        for pv in (17, 18):
            for pz in range(-3, 2):
                px, py = t.proj(ox, oy, pu, pv, pz)
                t.put(px, py, C["timber_dark"] if pz < 0 else C["coal_deep"], NORM_WALL_SW)
                t.put(px + 1, py, C["soil_deep"], NORM_WALL_SE)
    for pv in (6, 11, 16):
        for pz in range(-3, 2):
            px, py = t.proj(ox, oy, 38, pv, pz)
            t.put(px, py, C["soil_deep"], NORM_WALL_SE)

    # West landward dressed-granite quay apron & approach ramp connecting seamlessly to Fangcun promenade!
    t.box(ox, oy, 0, 2, 16, 18, 0, 4, sw=C["stone_sun"], se=C["stone_mid"], top=C["stone_crown"])
    # Sturdy timber-and-steel approach gangway bridging stone quay to pontoon deck
    t.box(ox, oy, 7, 6, 18, 14, 3, 6, sw=C["timber_warm"], se=C["timber_mid"], top=C["stone_sun"])
    for gu in range(8, 18, 2):
        gx, gy = t.proj(ox, oy, gu, 14, 7)
        t.put(gx, gy, C["steel_light"], NORM_WALL_SW)

    # Solid granite-and-concrete ferry pontoon deck with dark rubber fenders & mooring edge
    t.box(ox, oy, 14, 3, 38, 17, 0, 4, sw=C["stone_mid"], se=C["coal_deep"], top=C["stone_sun"])
    for u in range(15, 38):
        fx, fy = t.proj(ox, oy, u, 17, 1)
        t.put(fx, fy, C["coal_mid"], NORM_WALL_SW)

    # Sleek glazed waiting pavilion
    t.box(
        ox, oy, 16, 5, 34, 14, 4, 13,
        sw=curtain_wall_shader(C["crystal_mid"], C["paper_ivory"], C["steel_light"], floor_h=4, bay_w=4, emit_chance=90, cool_accent=True, seed=401),
        se=curtain_wall_shader(C["glass_tint"], C["stone_sun"], C["steel_mid"], floor_h=4, bay_w=4, emit_chance=80, cool_accent=True, seed=402),
        top=C["paper_ivory"],
    )

    # Sweeping modern cantilevered wave-wing canopy
    for u in range(11, 38):
        wave = int(round(math.sin(((u - 11) / 26.0) * math.pi) * 3.5))
        for v in range(3, 16):
            sx, sy = t.proj(ox, oy, u, v, 14 + wave)
            is_edge = (v == 15 or u in (11, 37))
            t.put(sx, sy, C["paper_ivory"] if v < 12 else C["paper_cream"], NORM_TOP, C["crystal_hi"] if is_edge else None)
            if v == 15:
                t.put(sx, sy + 1, C["steel_light"], NORM_WALL_SW, C["emit_core"] if u % 3 == 0 else None)

    # Navigation bollards with amber pier-head lamps
    for bu in (15, 36):
        sx, sy = t.proj(ox, oy, bu, 16, 6)
        t.put(sx, sy, C["amber"], NORM_CAMERA, C["emit_orange"])
        t.put(sx, sy + 1, C["steel_dark"], NORM_CAMERA)
    return t.finish(C["ink"])


# --- 5. fangcun_tunnel_portal: 珠江隧道南口 (Concrete portal & toll canopy frame) ---
def build_fangcun_tunnel_portal() -> IsoTriple:
    t = IsoTriple(70, 52, anchor_x=35, anchor_y=42)
    ox, oy = t.centered_origin(32, 24)

    # Sunken roadway apron & retaining side walls
    t.box(ox, oy, 2, 2, 30, 22, 0, 2, sw=C["stone_mid"], se=C["stone_shade"], top=C["steel_dark"])
    # Left & right concrete retaining wing walls
    t.box(ox, oy, 2, 2, 6, 22, 2, 10, sw=C["stone_sun"], se=C["stone_mid"], top=C["stone_crown"])
    t.box(ox, oy, 26, 2, 30, 22, 2, 10, sw=C["stone_sun"], se=C["stone_mid"], top=C["stone_crown"])

    # Heavy concrete tunnel portal headwall at North/back end (v = 2..9)
    t.box(ox, oy, 2, 2, 30, 10, 2, 16, sw=C["stone_light"], se=C["stone_mid"], top=C["stone_sun"])
    # Dual dark recessed tunnel bores on SW face (v = 10)
    for bore_u0, bore_u1 in ((7, 14), (18, 25)):
        for u in range(bore_u0, bore_u1 + 1):
            for z in range(2, 11):
                if z == 10 and u in (bore_u0, bore_u1):
                    continue
                sx, sy = t.proj(ox, oy, u, 10, z)
                col = C["night_deep"] if z < 9 else C["coal_deep"]
                em = C["emit_orange"] if (z == 9 and u in (bore_u0 + 2, bore_u1 - 2)) else None
                t.put(sx, sy, col, NORM_WALL_SW, em)
    # Green/cyan directional gantry sign above bores
    for u in range(8, 25):
        for z in range(12, 15):
            sx, sy = t.proj(ox, oy, u, 10, z)
            em = C["crystal_hi"] if (z == 13 and u % 2 == 0) else None
            t.put(sx, sy, C["copper_patina"], NORM_WALL_SW, em)

    # Roadway lane dashes descending into dual bores
    for v in range(12, 22):
        for lu in (11, 21):
            if v % 3 != 0:
                sx, sy = t.proj(ox, oy, lu, v, 2)
                t.put(sx, sy, C["paper_cream"], NORM_TOP)
    # Overhead steel toll/portal canopy frame spanning forward apron
    t.box(ox, oy, 4, 15, 28, 19, 12, 15, sw=C["paper_cream"], se=C["stone_light"], top=C["paper_ivory"])
    for pu in (5, 16, 27):
        t.box(ox, oy, pu, 16, pu + 1, 18, 2, 12, sw=C["steel_light"], se=C["steel_dark"], top=C["steel_light"])
    for u in range(6, 27, 3):
        sx, sy = t.proj(ox, oy, u, 19, 13)
        t.put(sx, sy, C["emit_gold"], NORM_WALL_SW, C["emit_gold"])
    return t.finish(C["ink"])


# --- 6. xinyi_club: 信义会馆 (Historic red-brick industrial warehouse + riverside banyans) ---
def build_xinyi_club() -> IsoTriple:
    t = IsoTriple(96, 72, anchor_x=48, anchor_y=60)
    ox, oy = t.centered_origin(48, 30)

    # Stone quay plinth
    t.box(ox, oy, 0, 0, 48, 30, 0, 3, sw=C["stone_mid"], se=C["stone_shade"], top=C["stone_light"])

    # Rear red-brick industrial loft hall (tall pitched roof with clerestory)
    t.box(
        ox, oy, 4, 3, 40, 14, 3, 18,
        sw=colonnade_shader(C["brick_warm"], C["soil_deep"], C["canyon_sun"], C["window_glass"], 36, 15, floors=2, bay_w=5, emit_chance=72, seed=601, ground_arcade=False),
        se=colonnade_shader(C["terra_shade"], C["soil_deep"], C["canyon_mid"], C["window_glass"], 11, 15, floors=2, bay_w=4, emit_chance=60, seed=602, ground_arcade=False),
        top=C["terra_mid"],
    )
    t.pitched_roof(ox, oy, 3, 2, 41, 15, 18, 10, axis="u", lit_col=C["terra_sun"], shade_col=C["terra_deep"], ridge_col=C["stone_sun"], gable_col=C["brick_warm"])

    # Front red-brick heritage warehouse pavilion
    t.box(
        ox, oy, 8, 16, 42, 26, 3, 15,
        sw=colonnade_shader(C["terra_mid"], C["soil_deep"], C["brick_warm"], C["window_glass"], 34, 12, floors=2, bay_w=5, emit_chance=76, seed=603),
        se=colonnade_shader(C["terra_deep"], C["soil_deep"], C["terra_shade"], C["window_glass"], 10, 12, floors=2, bay_w=4, emit_chance=64, seed=604),
        top=C["terra_mid"],
    )
    t.pitched_roof(ox, oy, 7, 15, 43, 27, 15, 8, axis="u", lit_col=C["terra_mid"], shade_col=C["terra_deep"], ridge_col=C["stone_crown"], gable_col=C["terra_shade"])

    # Iconic riverside banyan trees framing both ends of the brick warehouses
    bx1, by1 = t.proj(ox, oy, 5, 24, 3)
    t.banyan_tree(bx1, by1, 9, 6, 8, seed=611, trunk_h=6)
    bx2, by2 = t.proj(ox, oy, 44, 22, 3)
    t.banyan_tree(bx2, by2, 8, 5, 7, seed=612, trunk_h=5)
    return t.finish(C["ink"])


# --- 7. white_swan_hotel: 白天鹅宾馆 (Iconic bright-white stepped modernist tower + grounded seawall & curved viaduct) ---
def build_white_swan_hotel() -> IsoTriple:
    t = IsoTriple(126, 118, anchor_x=63, anchor_y=104)
    ox, oy = t.centered_origin(56, 36)

    # Grounded granite Baietan waterfront podium & crisp dressed-masonry seawall terrace
    def seawall_sw(pos, z_rel, u, v, z, sx, sy):
        if z_rel == 5:
            return C["paper_cream"], None
        if z_rel == 0:
            return C["stone_mortar"], None
        if pos % 6 == 0:
            return C["stone_mid"], None
        return (C["stone_sun"] if z_rel >= 3 else C["stone_light"]), None

    t.box(ox, oy, 8, 4, 56, 34, 0, 5, sw=seawall_sw, se=C["stone_mid"], top=C["stone_crown"])
    # Lush Shamian waterfront palms/banyans on podium corners
    for gu, gv, sd in ((13, 31, 701), (51, 30, 702)):
        gx, gy = t.proj(ox, oy, gu, gv, 5)
        t.banyan_tree(gx, gy, 6, 4, 5, seed=sd, trunk_h=3)

    # Glazed waterfront atrium & stepped lobby podium (L1-L3)
    t.box(
        ox, oy, 12, 9, 50, 27, 5, 16,
        sw=curtain_wall_shader(C["glass_tint"], C["paper_ivory"], C["paper_cream"], floor_h=4, bay_w=4, emit_chance=82, seed=710),
        se=curtain_wall_shader(C["window_glass"], C["stone_sun"], C["stone_light"], floor_h=4, bay_w=4, emit_chance=68, seed=711),
        top=C["paper_ivory"],
    )

    # Hotel horizontal white-ribbon shader (unmistakable bright-white modernist balcony bands!)
    def swan_facade(is_se: bool, seed: int):
        slab = C["stone_sun"] if is_se else C["paper_ivory"]
        under = C["stone_mid"] if is_se else C["stone_light"]
        glass = C["window_glass"] if is_se else C["glass_tint"]

        def shade(pos, z_rel, u, v, z, sx, sy):
            fz = z_rel % 4
            if fz == 0:
                return slab, None  # crisp bright-white balcony rail
            if fz == 1:
                return under, None  # subtle balcony shadow line for sculptural depth
            if pos % 4 == 0:
                return slab, None
            h_val = ihash(pos // 4, z_rel // 4, seed) % 100
            if h_val < 58:
                em = C["emit_core"] if (h_val % 3 == 0) else C["emit_gold"]
                return glass, em
            return glass, None

        return shade

    # Lower stepped side wings (west & east)
    t.box(ox, oy, 11, 12, 24, 23, 16, 36, sw=swan_facade(False, 720), se=swan_facade(True, 721), top=C["paper_cream"], roof_rim=C["stone_light"])
    t.box(ox, oy, 38, 12, 51, 23, 16, 40, sw=swan_facade(False, 722), se=swan_facade(True, 723), top=C["paper_cream"], roof_rim=C["stone_light"])

    # Central iconic towering bright-white stepped modernist slab
    t.box(ox, oy, 19, 11, 43, 23, 16, 56, sw=swan_facade(False, 730), se=swan_facade(True, 731), top=C["paper_cream"], chamfer=2, roof_rim=C["stone_light"])
    # Crown penthouse tier + illuminated rooftop logo/beacon band
    t.box(ox, oy, 23, 13, 39, 21, 56, 63, sw=C["paper_ivory"], se=C["stone_sun"], top=C["paper_cream"], roof_rim=C["stone_light"])
    for u in range(25, 38, 2):
        sx, sy = t.proj(ox, oy, u, 21, 60)
        t.put(sx, sy, C["amber"], NORM_WALL_SW, C["emit_core"])

    # ICONIC CURVED ENTRY VIADUCT tucked cleanly onto the podium terrace with sturdy grounded stone piers!
    for step in range(32):
        frac = step / 31.0
        ang = frac * math.pi * 0.92
        vu = 13.0 - math.sin(ang) * 7.5
        vv = 11.0 + (1.0 - math.cos(ang)) * 10.0
        vz = int(round(5 + math.sin(frac * math.pi) * 6.5))
        if step % 6 == 2:
            for pz in range(0, vz):
                px, py = t.proj(ox, oy, vu, vv, pz)
                t.put(px, py, C["stone_mid"], NORM_WALL_SW)
                t.put(px + 1, py, C["stone_shade"], NORM_WALL_SE)
                if pz <= 2:
                    t.put(px - 1, py, C["stone_mortar"], NORM_WALL_SW)
        for dw in (-2, -1, 0, 1, 2):
            sx, sy = t.proj(ox, oy, vu + dw, vv, vz)
            col = C["paper_ivory"] if abs(dw) == 2 else C["stone_mid"]
            em = C["emit_gold"] if (step % 5 == 0 and dw == -2) else None
            t.put(sx, sy, col, NORM_TOP, em)
            t.put(sx, sy + 1, C["stone_light"] if dw <= 0 else C["stone_shade"], NORM_WALL_SW)
    return t.finish(C["ink"])


# --- 8. shamian_church: 基督教沙面堂 (Serene cream-plaster & terracotta European verandah chapel) ---
def build_shamian_church() -> IsoTriple:
    t = IsoTriple(64, 68, anchor_x=32, anchor_y=58)
    ox, oy = t.centered_origin(26, 20)

    t.box(ox, oy, 0, 0, 26, 20, 0, 2, sw=C["stone_light"], se=C["stone_mid"], top=C["stone_sun"])
    # Cream plaster chapel nave with arched verandah colonnade
    t.box(
        ox, oy, 2, 2, 24, 18, 2, 18,
        sw=colonnade_shader(C["plaster_sun"], C["plaster_shade"], C["paper_cream"], C["window_glass"], 22, 16, floors=2, bay_w=5, emit_chance=78, seed=801),
        se=colonnade_shader(C["plaster_mid"], C["stone_shade"], C["plaster_sun"], C["window_glass"], 16, 16, floors=2, bay_w=5, emit_chance=68, seed=802),
        top=C["plaster_sun"],
    )
    # Pitched terracotta roof
    t.pitched_roof(ox, oy, 1, 1, 25, 19, 18, 12, axis="u", lit_col=C["terra_sun"], shade_col=C["terra_shade"], ridge_col=C["paper_cream"], gable_col=C["plaster_mid"])
    # Delicate bell-cote turret & cross finial on western gable peak
    t.box(ox, oy, 3, 8, 7, 12, 28, 36, sw=C["plaster_sun"], se=C["plaster_mid"], top=C["paper_cream"])
    cx, cy = t.proj(ox, oy, 5, 10, 36)
    for dz in range(0, 6):
        t.put(cx, cy - dz, C["amber"], NORM_CAMERA, C["emit_gold"] if dz == 3 else None)
    t.put(cx - 1, cy - 3, C["amber"], NORM_CAMERA)
    t.put(cx + 1, cy - 3, C["amber"], NORM_CAMERA)
    return t.finish(C["ink"])


# --- 9. hsbc_shamian: 汇丰银行旧址 (Grand 4-story classical corner mansion with domed cupola) ---
def build_hsbc_shamian() -> IsoTriple:
    t = IsoTriple(80, 84, anchor_x=40, anchor_y=72)
    ox, oy = t.centered_origin(34, 28)

    # Rusticated granite plinth
    t.box(ox, oy, 0, 0, 34, 28, 0, 4, sw=C["stone_sun"], se=C["stone_mid"], top=C["stone_crown"])
    # 4-story classical corner mansion in warm ochre/ivory stone with rhythmic arched colonnades
    t.box(
        ox, oy, 2, 2, 32, 26, 4, 34,
        sw=colonnade_shader(C["plaster_sun"], C["stone_shade"], C["paper_cream"], C["window_glass"], 30, 30, floors=4, bay_w=5, emit_chance=72, seed=901),
        se=colonnade_shader(C["ochre_light"], C["stone_mortar"], C["plaster_mid"], C["window_glass"], 24, 30, floors=4, bay_w=5, emit_chance=64, seed=902),
        top=C["stone_crown"],
        chamfer=4,
        chamfer_face=colonnade_shader(C["paper_cream"], C["stone_shade"], C["paper_ivory"], C["window_glass"], 5, 30, floors=4, bay_w=4, emit_chance=85, seed=903),
        roof_rim=C["paper_ivory"],
    )
    # Classical rooftop parapet balustrade
    t.box(ox, oy, 3, 3, 31, 25, 34, 37, sw=C["paper_cream"], se=C["plaster_mid"], top=C["stone_sun"], chamfer=3)

    # Signature corner octagonal drum & domed cupola above the chamfered corner!
    dcx, dcy = t.proj(ox, oy, 26, 20, 0)
    t.box(ox, oy, 22, 16, 30, 24, 37, 45, sw=C["plaster_sun"], se=C["plaster_mid"], top=C["paper_cream"], chamfer=2)
    # Illuminated cupola drum windows
    for u in (24, 26, 28):
        sx, sy = t.proj(ox, oy, u, 24, 41)
        t.put(sx, sy, C["window_glass"], NORM_WALL_SW, C["emit_core"])
    t.dome(dcx, dcy, 45, 7.5, 4.5, 11.0, lit_col=C["copper_patina"], mid_col=C["slate_mid"], shade_col=C["slate_dark"], rib_col=C["paper_cream"], ribs=8)
    # Cupola lantern finial
    t.line(dcx, dcy - 56, dcx, dcy - 61, C["ochre_light"], NORM_CAMERA, C["emit_gold"])
    return t.finish(C["ink"])


# --- 10. shamian_exhibition: 沙面展览馆 (Red-brick & cream-trim verandah villa + verdigris copper) ---
def build_shamian_exhibition() -> IsoTriple:
    t = IsoTriple(70, 68, anchor_x=35, anchor_y=58)
    ox, oy = t.centered_origin(28, 24)

    t.box(ox, oy, 0, 0, 28, 24, 0, 3, sw=C["stone_light"], se=C["stone_mid"], top=C["stone_sun"])
    # Red brick & cream plaster pilaster/arch trim
    t.box(
        ox, oy, 2, 2, 26, 22, 3, 24,
        sw=colonnade_shader(C["brick_warm"], C["soil_deep"], C["paper_cream"], C["window_glass"], 24, 21, floors=3, bay_w=5, emit_chance=74, seed=1001),
        se=colonnade_shader(C["terra_shade"], C["soil_deep"], C["plaster_mid"], C["window_glass"], 20, 21, floors=3, bay_w=5, emit_chance=64, seed=1002),
        top=C["slate_mid"],
        roof_rim=C["paper_cream"],
    )
    # Steep European hipped slate/terracotta roof with verdigris copper ridge & corner turret
    t.pitched_roof(ox, oy, 1, 1, 27, 23, 24, 11, axis="u", lit_col=C["terra_mid"], shade_col=C["terra_deep"], ridge_col=C["copper_patina"], hip=True)
    tcx, tcy = t.proj(ox, oy, 22, 18, 0)
    t.dome(tcx, tcy, 29, 4.5, 3.0, 8.0, lit_col=C["copper_patina"], mid_col=C["copper_patina"], shade_col=C["jungle_shade"], rib_col=C["paper_cream"], ribs=6)
    # Shamian banyan accent
    bx, by = t.proj(ox, oy, 3, 21, 3)
    t.banyan_tree(bx, by, 6, 4, 5, seed=1009, trunk_h=4)
    return t.finish(C["ink"])


# --- 11. our_lady_lourdes: 露德圣母堂 (French Gothic yellow-cream chapel + tall pointed spire!) ---
def build_our_lady_lourdes() -> IsoTriple:
    t = IsoTriple(68, 102, anchor_x=34, anchor_y=90)
    ox, oy = t.centered_origin(28, 20)

    t.box(ox, oy, 0, 0, 28, 20, 0, 2, sw=C["stone_sun"], se=C["stone_mid"], top=C["stone_crown"])

    # Gothic nave in pale warm cream/yellow plaster with blue stained-glass lancet windows
    def gothic_wall(span_len: int, is_se: bool):
        wall = C["ochre_light"] if is_se else C["plaster_sun"]
        trim = C["plaster_mid"] if is_se else C["paper_ivory"]
        buttress = C["ochre_mid"] if is_se else C["ochre_light"]

        def shade(pos, z_rel, u, v, z, sx, sy):
            if pos % 6 == 0:
                return buttress, None
            if z_rel == 0 or z_rel == 17:
                return trim, None
            bx = pos % 6
            if bx in (2, 3) and 4 <= z_rel <= 13:
                if z_rel == 13 and bx == 2:
                    return C["crystal_mid"], C["crystal_hi"]
                em = C["emit_gold"] if z_rel < 9 else C["crystal_mid"]
                return C["tunic_cobalt"], em
            return wall, None

        return shade

    t.box(ox, oy, 3, 3, 25, 17, 2, 20, sw=gothic_wall(22, False), se=gothic_wall(14, True), top=C["slate_mid"])
    t.pitched_roof(ox, oy, 2, 2, 26, 18, 20, 12, axis="u", lit_col=C["slate_light"], shade_col=C["slate_dark"], ridge_col=C["paper_ivory"], gable_col=C["plaster_sun"])

    # Front Gothic bell tower at south-east/front-right end (or center-front) with iconic tall pointed spire!
    t.box(ox, oy, 16, 6, 25, 15, 2, 42, sw=C["paper_cream"], se=C["ochre_light"], top=C["paper_ivory"])
    # Blue stained-glass Gothic rose window on SW face of tower
    rx, ry = t.proj(ox, oy, 20, 15, 25)
    t.fill_ellipse(rx, ry, 2.5, 2.5, C["tunic_cobalt"], NORM_WALL_SW, C["crystal_hi"])
    t.put(rx, ry, C["emit_core"], NORM_WALL_SW, C["emit_core"])
    # Pointed belfry lancets
    for bu in (19, 22):
        for bz in range(32, 39):
            sx, sy = t.proj(ox, oy, bu, 15, bz)
            t.put(sx, sy, C["coal_deep"], NORM_WALL_SW, C["emit_gold"] if bz < 36 else None)

    # Tall pointed French Gothic spire rising cleanly above the bell tower!
    scx, scy = t.proj(ox, oy, 20.5, 10.5, 0)
    spire_h = 34
    for dz in range(0, spire_h + 1):
        frac = dz / float(spire_h)
        rad = max(0.0, (1.0 - frac) * 4.8)
        for dx in range(int(-math.ceil(rad)), int(math.ceil(rad)) + 1):
            if abs(dx) <= rad + 0.2:
                sx = int(round(scx + dx))
                sy = int(round(scy - 42 - dz))
                col = C["paper_ivory"] if dx < 0 else (C["plaster_sun"] if dx == 0 else C["ochre_light"])
                nm = pack_normal(clamp(dx / max(rad, 1.0) * 0.75, -0.8, 0.8), 0.35, 0.65)
                em = C["emit_core"] if (dz > spire_h - 8 and dx == 0) else None
                t.put(sx, sy, col, nm, em)
    # Cross finial at pinnacle
    for dz in range(1, 7):
        t.put(scx, scy - 42 - spire_h - dz, C["amber"], NORM_CAMERA, C["emit_gold"] if dz == 4 else None)
    t.put(scx - 1, scy - 42 - spire_h - 4, C["amber"], NORM_CAMERA)
    t.put(scx + 1, scy - 42 - spire_h - 4, C["amber"], NORM_CAMERA)
    return t.finish(C["ink"])


# --- 12. renmin_bridge: 人民桥 (Continuous multi-span Pearl River bridge following exact OSM traffic polyline!) ---
def build_renmin_bridge() -> IsoTriple:
    # Exact anchor world=(367.1, 245.9) matching osm_projected.json / landmarks_manifest.json.
    # Follow the EXACT centerline of traffic_network.json (`renmin_bridge_sb` & `renmin_bridge_nb`),
    # extended seamlessly onto solid North bank (441.5, 166.5 -> Liuersan/Yanjiang West Rd) and
    # solid South Haizhu bank (315.5, 319.5 -> Haizhu approach road) so 0px of water gap exists!
    anchor_wx, anchor_wy = 367.1, 245.9
    t = IsoTriple(220, 230, anchor_x=110, anchor_y=115)
    cx, cy = float(t.anchor_x), float(t.anchor_y)

    # Load exact traffic_network.json centerline when present; fall back to locked stations
    tn_path = DIORAMA_ROOT / "data" / "traffic_network.json"
    sb_pts: list[list[float]] = []
    sb_elev: list[float] = []
    nb_pts: list[list[float]] = []
    nb_elev: list[float] = []
    if tn_path.exists():
        tn_raw = json.loads(tn_path.read_text(encoding="utf-8"))
        for lane in tn_raw.get("roadLanes", []):
            if lane.get("id") == "renmin_bridge_sb":
                sb_pts = lane.get("points", [])
                sb_elev = lane.get("elevPx", [])
            elif lane.get("id") == "renmin_bridge_nb":
                nb_pts = lane.get("points", [])
                nb_elev = lane.get("elevPx", [])

    # Build paired North->South centerline stations (wx, wy, elev)
    stations: list[tuple[float, float, float]] = []
    # 1. North abutment flush ramp onto solid Liuersan / Yanjiang West Rd asphalt (441.5, 166.5)
    stations.append((442.0, 166.0, 0.5))
    stations.append((438.5, 169.8, 2.0))
    if len(sb_pts) >= 16 and len(nb_pts) >= 16:
        nb_rev_pts = list(reversed(nb_pts))
        nb_rev_elev = list(reversed(nb_elev)) if len(nb_elev) == len(nb_pts) else [6.0] * len(nb_pts)
        # Pair along normalized parameter u in [0..1] across both lanes up to station 18 (solid Haizhu road)
        n_samples = 22
        for k in range(n_samples):
            frac = k / float(n_samples - 1)
            # Cover full crossing from north bank (frac=0) onto Haizhu south bank avenue (frac=0.92 -> ~316, 319)
            f_lane = frac * 0.92
            i_sb = min(len(sb_pts) - 2, int(f_lane * (len(sb_pts) - 1)))
            t_sb = f_lane * (len(sb_pts) - 1) - i_sb
            sx = lerp(sb_pts[i_sb][0], sb_pts[i_sb + 1][0], t_sb)
            sy = lerp(sb_pts[i_sb][1], sb_pts[i_sb + 1][1], t_sb)
            se = lerp(sb_elev[i_sb], sb_elev[i_sb + 1], t_sb) if len(sb_elev) == len(sb_pts) else 8.0

            i_nb = min(len(nb_rev_pts) - 2, int(f_lane * (len(nb_rev_pts) - 1)))
            t_nb = f_lane * (len(nb_rev_pts) - 1) - i_nb
            nx = lerp(nb_rev_pts[i_nb][0], nb_rev_pts[i_nb + 1][0], t_nb)
            ny = lerp(nb_rev_pts[i_nb][1], nb_rev_pts[i_nb + 1][1], t_nb)
            ne = lerp(nb_rev_elev[i_nb], nb_rev_elev[i_nb + 1], t_nb)

            mx = 0.5 * (sx + nx)
            my = 0.5 * (sy + ny)
            me = 0.5 * (se + ne)
            stations.append((mx, my, me))
    else:
        # Locked exact OSM fallback centerline
        stations.extend([
            (433.8, 173.8, 3.5), (417.8, 188.6, 6.7), (403.1, 202.2, 8.9),
            (388.4, 215.8, 10.6), (374.6, 230.1, 11.7), (363.6, 246.8, 12.0),
            (352.7, 263.5, 11.5), (341.7, 280.3, 10.2), (335.8, 288.6, 9.4),
            (325.0, 305.2, 7.3), (315.5, 319.5, 5.2),
        ])
    # Smooth flush touchdown onto Haizhu south bank avenue asphalt
    last_x, last_y, last_e = stations[-1]
    stations.append((last_x - 3.0, last_y + 4.6, max(1.8, last_e * 0.45)))
    stations.append((last_x - 5.5, last_y + 8.4, 0.5))

    # Build cumulative arc-length parameterization along the centerline
    cum_s = [0.0]
    for i in range(1, len(stations)):
        ds = math.hypot(stations[i][0] - stations[i - 1][0], stations[i][1] - stations[i - 1][1])
        cum_s.append(cum_s[-1] + ds)
    total_len = cum_s[-1]

    def sample_center(s: float) -> tuple[float, float, float, float, float]:
        """Return (wx, wy, elev, perp_x, perp_y) at arc-length s from north to south."""
        s = clamp(s, 0.0, total_len)
        lo = 0
        for i in range(len(cum_s) - 1):
            if cum_s[i + 1] >= s:
                lo = i
                break
        hi = min(len(stations) - 1, lo + 1)
        seg = max(1e-4, cum_s[hi] - cum_s[lo])
        u = (s - cum_s[lo]) / seg
        wx = lerp(stations[lo][0], stations[hi][0], u)
        wy = lerp(stations[lo][1], stations[hi][1], u)
        ez = lerp(stations[lo][2], stations[hi][2], u)
        # Smooth tangent over a ±8px window so bridge edges bend gracefully with zero kinks
        s_a = max(0.0, s - 8.0)
        s_b = min(total_len, s + 8.0)
        def _pos(sq: float) -> tuple[float, float]:
            for j in range(len(cum_s) - 1):
                if cum_s[j + 1] >= sq:
                    fj = (sq - cum_s[j]) / max(1e-4, cum_s[j + 1] - cum_s[j])
                    return lerp(stations[j][0], stations[j + 1][0], fj), lerp(stations[j][1], stations[j + 1][1], fj)
            return stations[-1][0], stations[-1][1]
        ax, ay = _pos(s_a)
        bx, by = _pos(s_b)
        dx, dy = bx - ax, by - ay
        inv = 1.0 / max(1e-4, math.hypot(dx, dy))
        tx, ty = dx * inv, dy * inv
        # Screen-right / south-east perpendicular vector (+perp_x > 0, +perp_y > 0)
        px, py = -ty, tx
        if px < 0:
            px, py = -px, -py
        return wx, wy, ez, px, py

    def to_px(wx: float, wy: float, z: float) -> tuple[int, int]:
        return int(round(cx + (wx - anchor_wx))), int(round(cy + (wy - anchor_wy) - z))

    # Locate key physical pier stations along the centerline (arc-length s)
    def find_s_near(target_wx: float, target_wy: float) -> float:
        best_s, best_d = 0.0, 1e9
        steps = int(total_len * 2)
        for k in range(steps + 1):
            sq = total_len * k / float(steps)
            wx, wy, _, _, _ = sample_center(sq)
            d = math.hypot(wx - target_wx, wy - target_wy)
            if d < best_d:
                best_d, best_s = d, sq
        return best_s

    s_n_abut = find_s_near(436.0, 172.0)   # North bank abutment (Yanjiang West Rd)
    s_pier1  = find_s_near(405.0, 200.0)   # Shajichong mouth pier
    s_pier2  = find_s_near(374.5, 230.0)   # Yanjiang promontory pier
    s_pier3  = find_s_near(354.5, 261.0)   # Pearl River main channel pier
    s_s_abut = find_s_near(336.0, 289.0)   # Haizhu south bank abutment

    half_road = 5.5   # 11px smooth asphalt roadway covering both sb & nb traffic lanes cleanly!
    half_total = 7.5  # 15px outer width incl. European stone parapets (clears Haizhu east building!)

    # 1. Grounded granite piers with cutwaters (drawn back-to-front along +s)
    for ps in (s_n_abut, s_pier1, s_pier2, s_pier3, s_s_abut):
        wx, wy, ez, px, py = sample_center(ps)
        p_top = max(2, int(round(ez)))
        for ds in (-2.5, -1.5, -0.5, 0.5, 1.5, 2.5):
            swx, swy, _, spx, spy = sample_center(ps + ds)
            for z in range(0, p_top + 1):
                w_lim = 8.8 if z <= 2 else 7.6
                for dw_i in range(int(-math.ceil(w_lim)), int(math.ceil(w_lim)) + 1):
                    if abs(dw_i) > w_lim:
                        continue
                    ix, iy = to_px(swx + dw_i * spx, swy + dw_i * spy, z)
                    is_se = dw_i >= 0
                    if z == 0:
                        col = C["stone_mortar"] if is_se else C["stone_shade"]
                    elif abs(dw_i) >= w_lim - 1.0:
                        col = C["stone_mid"] if is_se else C["stone_sun"]
                    else:
                        col = C["stone_light"] if is_se else C["stone_crown"]
                    t.put(ix, iy, col, NORM_WALL_SE if is_se else NORM_WALL_SW)

    # 2. Solid masonry retaining abutments on north bank (0..s_n_abut) & south approach ramp (s_s_abut..total_len)
    for s0, s1 in ((0.0, s_n_abut), (s_s_abut, total_len)):
        steps = max(8, int(round((s1 - s0) * 2.5)))
        for k in range(steps + 1):
            sq = lerp(s0, s1, k / float(steps))
            wx, wy, ez, px, py = sample_center(sq)
            z_top = int(round(ez))
            if z_top <= 0:
                continue
            for w_side in (-half_total, half_total):
                is_se = w_side > 0
                for z in range(0, z_top + 1):
                    ix, iy = to_px(wx + w_side * px, wy + w_side * py, z)
                    col = C["stone_mid"] if (is_se and z < z_top) else (C["stone_sun"] if not is_se else C["stone_light"])
                    if z == 0:
                        col = C["stone_shade"]
                    t.put(ix, iy, col, NORM_WALL_SE if is_se else NORM_WALL_SW)
                    if is_se:
                        t.put(ix + 1, iy, C["stone_shade"] if z <= 1 else C["stone_mid"], NORM_WALL_SE)

    # 3. Graceful European segmental arches across every water span + subtle amber underside uplights!
    arch_spans = [
        (s_n_abut, s_pier1),
        (s_pier1, s_pier2),
        (s_pier2, s_pier3),
        (s_pier3, s_s_abut),
    ]
    for s0, s1 in arch_spans:
        steps = max(12, int(round((s1 - s0) * 2.4)))
        for k in range(steps + 1):
            frac = k / float(steps)
            sq = lerp(s0, s1, frac)
            wx, wy, ez, px, py = sample_center(sq)
            z_top = int(round(ez))
            arch_rise = min(max(2.5, ez - 3.0), 6.8)
            z_arch = max(1, int(round(2.0 + math.sin(frac * math.pi) * arch_rise)))
            for w_side in (-half_total, half_total):
                is_se = w_side > 0
                for z in range(z_arch, z_top + 1):
                    ix, iy = to_px(wx + w_side * px, wy + w_side * py, z)
                    is_intrados = (z == z_arch)
                    col = C["stone_crown"] if (is_intrados and not is_se) else (C["stone_mid"] if is_se else C["stone_sun"])
                    em = C["emit_orange"] if (is_intrados and is_se and k % 3 == 0 and 0.12 < frac < 0.88) else None
                    t.put(ix, iy, col, NORM_WALL_SE if is_se else NORM_WALL_SW, em)
                    t.put(ix, iy + 1, col, NORM_WALL_SE if is_se else NORM_WALL_SW, em)

    # 4. Continuous elevated asphalt road deck + lane markings + European stone parapets + heritage lamps!
    # CRITICAL SHADER CONTRACT (web/js/shaders.js TRAFFIC_FS):
    #   Roadway asphalt & top parapet caps MUST use NORM_TOP (G >= 0.7) so cars drive cleanly ON TOP!
    #   Front/SE outer parapet face uses NORM_WALL_SE (G < 0.7) to frame cars cleanly inside the bridge!
    steps_deck = int(round(total_len * 2.6))
    for i in range(steps_deck + 1):
        sq = total_len * i / float(steps_deck)
        wx, wy, ez, px, py = sample_center(sq)
        # Taper outer parapet height softly at the very ends so deck merges flush into flat avenues
        end_fade = min(1.0, sq / 12.0, (total_len - sq) / 14.0)
        parapet_h = 2 if end_fade > 0.35 else (1 if end_fade > 0.12 else 0)

        # Back/west stone parapet (w = -half_total..-half_road)
        for dw in (-7.2, -6.4, -5.8):
            ix, iy = to_px(wx + dw * px, wy + dw * py, ez)
            t.put(ix, iy, C["stone_sun"], NORM_TOP)
            if parapet_h >= 1:
                t.put(ix, iy - 1, C["paper_cream"], NORM_TOP)
            if parapet_h >= 2 and dw <= -6.4:
                t.put(ix, iy - 2, C["paper_ivory"], NORM_TOP)

        # Smooth charcoal-slate roadway asphalt (matching build_osm_terrain.py `steel_dark` / `coal_mid`!)
        w_steps = 23
        for wi in range(w_steps):
            dw = lerp(-half_road, half_road, wi / float(w_steps - 1))
            ix, iy = to_px(wx + dw * px, wy + dw * py, ez)
            if abs(dw) <= 0.45:
                # Warm ivory/ochre dashed centerline
                col = C["stone_crown"] if ((i // 4) % 3 != 0) else C["steel_dark"]
            elif abs(dw) >= half_road - 0.65:
                # Subtle granite curb line
                col = C["stone_light"]
            else:
                col = C["coal_mid"] if ((i + wi) % 11 == 0) else C["steel_dark"]
            t.put(ix, iy, col, NORM_TOP)
            # Fill 1px below to guarantee zero stair-step gaps along diagonal curve
            t.put(ix, iy + 1, col, NORM_TOP)

        # Front/east stone parapet (w = +half_road..+half_total)
        for dw in (5.8, 6.5, 7.3):
            ix, iy = to_px(wx + dw * px, wy + dw * py, ez)
            # Outer face uses NORM_WALL_SE; top rail uses NORM_TOP
            t.put(ix, iy + 1, C["stone_mid"], NORM_WALL_SE)
            t.put(ix, iy, C["stone_sun"], NORM_WALL_SE if dw > 6.6 else NORM_TOP)
            if parapet_h >= 1:
                t.put(ix, iy - 1, C["paper_cream"], NORM_TOP)
            if parapet_h >= 2 and dw >= 6.4:
                t.put(ix, iy - 2, C["paper_ivory"], NORM_TOP)

        # Heritage European bridge lamp posts along both parapets (only along elevated river crossing)
        if 14.0 <= sq <= total_len - 18.0 and (i % 46 == 22):
            for lw in (-6.8, 6.8):
                lx, ly = to_px(wx + lw * px, wy + lw * py, ez + 2)
                for dz in range(0, 6):
                    t.put(lx, ly - dz, C["coal_mid"], NORM_TOP if lw < 0 else NORM_WALL_SE)
                t.put(lx, ly - 6, C["emit_core"], NORM_TOP, C["emit_core"])
                t.put(lx - 1, ly - 6, C["emit_gold"], NORM_TOP, C["emit_gold"])
                t.put(lx + 1, ly - 6, C["emit_gold"], NORM_TOP, C["emit_gold"])

    return t.finish(C["ink"])


# --- 13. canton_customs: 粤海关旧址（大钟楼）(Grand neoclassical granite facade + domed clock tower!) ---
def build_canton_customs() -> IsoTriple:
    t = IsoTriple(94, 104, anchor_x=47, anchor_y=90)
    ox, oy = t.centered_origin(42, 28)

    # Grand granite steps & rusticated podium
    t.box(ox, oy, 0, 0, 42, 28, 0, 4, sw=C["stone_light"], se=C["stone_shade"], top=C["stone_crown"])
    # Main 3-story neoclassical granite body
    t.box(
        ox, oy, 2, 2, 40, 26, 4, 28,
        sw=colonnade_shader(C["stone_sun"], C["stone_mortar"], C["paper_cream"], C["window_glass"], 38, 24, floors=3, bay_w=5, emit_chance=72, seed=1301),
        se=colonnade_shader(C["stone_mid"], C["stone_mortar"], C["stone_light"], C["window_glass"], 24, 24, floors=3, bay_w=5, emit_chance=64, seed=1302),
        top=C["stone_sun"],
        roof_rim=C["paper_ivory"],
    )
    # Central projecting portico with classical columns & triangular pediment
    t.box(ox, oy, 13, 25, 29, 28, 4, 26, sw=C["stone_crown"], se=C["stone_light"], top=C["paper_ivory"])
    for cu in (15, 19, 23, 27):
        for cz in range(4, 24):
            sx, sy = t.proj(ox, oy, cu, 28, cz)
            t.put(sx, sy, C["paper_ivory"], NORM_WALL_SW, C["emit_gold"] if cz == 22 else None)
    # Triangular pediment over portico
    for step in range(8):
        for u in range(13 + step, 30 - step):
            sx, sy = t.proj(ox, oy, u, 28, 26 + step // 2)
            t.put(sx, sy, C["paper_ivory"] if step in (0, 7) else C["stone_crown"], NORM_WALL_SW)

    # Mansard roof flanks
    t.pitched_roof(ox, oy, 3, 3, 39, 25, 28, 6, axis="u", lit_col=C["slate_light"], shade_col=C["slate_dark"], ridge_col=C["stone_crown"], hip=True)

    # ICONIC CENTRAL SQUARE CLOCK TOWER!
    t.box(ox, oy, 15, 8, 27, 20, 28, 56, sw=C["stone_crown"], se=C["stone_mid"], top=C["paper_ivory"], roof_rim=C["paper_ivory"])
    # Corner classical pilasters on tower
    for tu, tv in ((15, 20), (27, 20), (27, 8)):
        for tz in range(28, 56):
            sx, sy = t.proj(ox, oy, tu, tv, tz)
            t.put(sx, sy, C["paper_ivory"], NORM_CAMERA)
    # Glowing circular clock faces on BOTH visible faces (SW & SE)!
    csw_x, csw_y = t.proj(ox, oy, 21, 20, 46)
    t.fill_ellipse(csw_x, csw_y, 3.6, 3.6, C["paper_ivory"], NORM_WALL_SW, C["emit_core"])
    t.put(csw_x, csw_y, C["ink_deep"], NORM_WALL_SW)
    t.put(csw_x, csw_y - 2, C["ink_deep"], NORM_WALL_SW)
    t.put(csw_x + 2, csw_y, C["ink_deep"], NORM_WALL_SW)

    cse_x, cse_y = t.proj(ox, oy, 27, 14, 46)
    t.fill_ellipse(cse_x, cse_y, 3.2, 3.4, C["paper_cream"], NORM_WALL_SE, C["emit_gold"])
    t.put(cse_x, cse_y, C["ink_deep"], NORM_WALL_SE)

    # Hemispherical verdigris-copper & stone dome crowning the clock tower + cupola lantern & flagpole!
    dcx, dcy = t.proj(ox, oy, 21, 14, 0)
    t.dome(dcx, dcy, 56, 7.2, 4.6, 11.5, lit_col=C["copper_patina"], mid_col=C["jungle_mid"], shade_col=C["jungle_shade"], rib_col=C["stone_crown"], ribs=4)
    t.line(dcx, dcy - 67, dcx, dcy - 76, C["paper_ivory"], NORM_CAMERA, C["emit_core"])
    return t.finish(C["ink"])


# --- 14. nanfang_building: 南方大厦 (12-story early-modernist arched corner landmark) ---
def build_nanfang_building() -> IsoTriple:
    t = IsoTriple(88, 98, anchor_x=44, anchor_y=86)
    ox, oy = t.centered_origin(36, 32)

    t.box(ox, oy, 0, 0, 36, 32, 0, 3, sw=C["stone_mid"], se=C["stone_shade"], top=C["stone_light"])
    # 12-story early-modernist chamfered corner landmark with Qilou ground arcade & stacked arched bays
    t.box(
        ox, oy, 2, 2, 34, 30, 3, 56,
        sw=colonnade_shader(C["plaster_sun"], C["soil_deep"], C["paper_cream"], C["window_glass"], 32, 53, floors=7, bay_w=4, emit_chance=56, seed=1401),
        se=colonnade_shader(C["plaster_mid"], C["soil_deep"], C["stone_light"], C["window_glass"], 28, 53, floors=7, bay_w=4, emit_chance=48, seed=1402),
        top=C["stone_crown"],
        chamfer=6,
        chamfer_face=colonnade_shader(C["paper_cream"], C["soil_deep"], C["paper_ivory"], C["window_glass"], 7, 53, floors=7, bay_w=3, emit_chance=72, seed=1403),
        roof_rim=C["paper_ivory"],
    )
    # Prominent stepped early-modernist cornice crown & rooftop corner pavilion
    t.box(ox, oy, 1, 1, 35, 31, 56, 59, sw=C["paper_ivory"], se=C["stone_sun"], top=C["stone_crown"], chamfer=6)
    t.box(ox, oy, 14, 12, 28, 24, 59, 68, sw=C["plaster_sun"], se=C["plaster_mid"], top=C["paper_ivory"], chamfer=3)
    for u in range(16, 26, 2):
        sx, sy = t.proj(ox, oy, u, 24, 63)
        t.put(sx, sy, C["window_glass"], NORM_WALL_SW, C["emit_gold"])
    return t.finish(C["ink"])


# --- 15. link_plaza_huangsha: 广州荔湾领展广场 (Modern multi-volume transit shopping mall) ---
def build_link_plaza_huangsha() -> IsoTriple:
    t = IsoTriple(116, 88, anchor_x=58, anchor_y=76)
    ox, oy = t.centered_origin(56, 38)

    t.box(ox, oy, 0, 0, 56, 38, 0, 3, sw=C["stone_sun"], se=C["stone_mid"], top=C["stone_crown"])
    # Main broad modern retail podium
    t.box(
        ox, oy, 3, 4, 53, 34, 3, 22,
        sw=curtain_wall_shader(C["glass_tint"], C["paper_cream"], C["canyon_sun"], floor_h=5, bay_w=4, emit_chance=70, cool_accent=True, seed=1501),
        se=curtain_wall_shader(C["window_glass"], C["stone_sun"], C["canyon_mid"], floor_h=5, bay_w=4, emit_chance=58, cool_accent=False, seed=1502),
        top=C["stone_crown"],
        chamfer=5,
        chamfer_face=curtain_wall_shader(C["crystal_mid"], C["paper_ivory"], C["paper_cream"], floor_h=5, bay_w=3, emit_chance=88, cool_accent=True, seed=1503),
    )
    # Articulated upper modern volumes (west & east retail/office boxes)
    t.box(
        ox, oy, 6, 7, 26, 27, 22, 36,
        sw=curtain_wall_shader(C["glass_tint"], C["paper_ivory"], C["paper_cream"], floor_h=4, bay_w=4, emit_chance=60, seed=1504),
        se=curtain_wall_shader(C["window_glass"], C["stone_light"], C["stone_mid"], floor_h=4, bay_w=4, emit_chance=50, seed=1505),
        top=C["paper_cream"],
        roof_rim=C["paper_ivory"],
    )
    t.box(
        ox, oy, 30, 8, 50, 29, 22, 32,
        sw=curtain_wall_shader(C["crystal_deep"], C["canyon_hi"], C["canyon_sun"], floor_h=4, bay_w=4, emit_chance=68, cool_accent=True, seed=1506),
        se=curtain_wall_shader(C["window_glass"], C["canyon_mid"], C["canyon_shade"], floor_h=4, bay_w=4, emit_chance=55, seed=1507),
        top=C["paper_edge"],
        roof_rim=C["paper_ivory"],
    )
    # Rooftop garden strip & glazed skylight monitors
    t.box(ox, oy, 10, 12, 22, 20, 36, 40, sw=C["crystal_mid"], se=C["glass_tint"], top=C["crystal_hi"])
    for u in range(11, 22, 2):
        sx, sy = t.proj(ox, oy, u, 20, 38)
        t.put(sx, sy, C["crystal_hi"], NORM_WALL_SW, C["emit_core"])
    gx, gy = t.proj(ox, oy, 38, 18, 32)
    t.banyan_tree(gx, gy, 5, 3, 4, seed=1510, trunk_h=2)
    return t.finish(C["ink"])


# --- 16. huangsha_pier: 黄沙码头 (Classic Canton waterfront ferry terminal grounded on stone quay + pilings) ---
def build_huangsha_pier() -> IsoTriple:
    t = IsoTriple(76, 58, anchor_x=38, anchor_y=45)
    ox, oy = t.centered_origin(36, 20)

    # Sturdy vertical timber & stone-jacketed pier pilings grounding the SW riverside deck into the waterline
    for pu in (4, 10, 16, 22, 28, 33):
        for pz in range(-4, 1):
            px, py = t.proj(ox, oy, pu, 18, pz)
            t.put(px, py, C["timber_dark"] if pz < -1 else C["stone_mortar"], NORM_WALL_SW)
            t.put(px + 1, py, C["soil_deep"], NORM_WALL_SE)
            if pz == -4:
                t.put(px - 1, py, C["stone_shade"], NORM_WALL_SW)
    # Cross-bracing timber beam linking the pilings above waterline
    for u in range(4, 34):
        bx, by = t.proj(ox, oy, u, 18, -1)
        t.put(bx, by, C["timber_mid"] if u % 3 else C["timber_dark"], NORM_WALL_SW)

    # Solid stepped dressed-granite embankment deck on landward north-east half + timber quay platform
    t.box(ox, oy, 2, 1, 34, 10, 0, 4, sw=C["stone_sun"], se=C["stone_mid"], top=C["stone_crown"])
    t.box(ox, oy, 2, 9, 34, 18, 0, 4, sw=C["timber_mid"], se=C["timber_dark"], top=C["stone_light"])
    # Crisp limestone quay coping trim along the waterfront deck rim
    for u in range(2, 35):
        cx, cy = t.proj(ox, oy, u, 18, 4)
        t.put(cx, cy, C["stone_sun"], NORM_TOP)

    # Classic Canton ferry waiting hall (cream walls + arched windows + teal/slate trim)
    t.box(
        ox, oy, 6, 4, 30, 15, 4, 15,
        sw=colonnade_shader(C["plaster_sun"], C["coal_deep"], C["copper_patina"], C["window_glass"], 24, 11, floors=1, bay_w=4, emit_chance=90, seed=1601, ground_arcade=False),
        se=colonnade_shader(C["plaster_mid"], C["coal_deep"], C["copper_patina"], C["window_glass"], 11, 11, floors=1, bay_w=4, emit_chance=82, seed=1602, ground_arcade=False),
        top=C["slate_mid"],
    )
    # Pitched green-slate roof with ferry terminal signboard crown
    t.pitched_roof(ox, oy, 4, 3, 32, 16, 15, 7, axis="u", lit_col=C["copper_patina"], shade_col=C["jungle_shade"], ridge_col=C["paper_cream"], gable_col=C["plaster_mid"])
    # Glowing "黄沙码头" signboard band
    for u in range(11, 26):
        sx, sy = t.proj(ox, oy, u, 16, 16)
        t.put(sx, sy, C["paper_ivory"], NORM_WALL_SW, C["emit_core"] if u % 2 == 0 else C["emit_gold"])
    for bu in (4, 32):
        sx, sy = t.proj(ox, oy, bu, 17, 6)
        t.put(sx, sy, C["amber"], NORM_CAMERA, C["emit_orange"])
    return t.finish(C["ink"])


# --- 17. huangsha_tunnel_portal: 珠江隧道北口 (Sunken tunnel mouth beside Liuersan Rd viaduct) ---
def build_huangsha_tunnel_portal() -> IsoTriple:
    t = IsoTriple(70, 52, anchor_x=35, anchor_y=42)
    ox, oy = t.centered_origin(32, 24)

    # Sunken concrete roadway & retaining walls
    t.box(ox, oy, 2, 2, 30, 22, 0, 2, sw=C["stone_mid"], se=C["stone_shade"], top=C["steel_dark"])
    t.box(ox, oy, 2, 2, 6, 22, 2, 11, sw=C["stone_sun"], se=C["stone_mid"], top=C["stone_crown"])
    t.box(ox, oy, 26, 2, 30, 22, 2, 11, sw=C["stone_sun"], se=C["stone_mid"], top=C["stone_crown"])

    # Heavy northern portal arch frame & viaduct abutment (south-facing mouth)
    t.box(ox, oy, 2, 2, 30, 11, 2, 17, sw=C["stone_light"], se=C["stone_mid"], top=C["stone_sun"])
    for bore_u0, bore_u1 in ((7, 14), (18, 25)):
        for u in range(bore_u0, bore_u1 + 1):
            for z in range(2, 11):
                if z == 10 and u in (bore_u0, bore_u1):
                    continue
                sx, sy = t.proj(ox, oy, u, 11, z)
                em = C["emit_orange"] if (z == 9 and u in (bore_u0 + 2, bore_u1 - 2)) else None
                t.put(sx, sy, C["night_deep"], NORM_WALL_SW, em)
    # Overhead blue-green highway signage panel
    for u in range(7, 26):
        for z in range(13, 16):
            sx, sy = t.proj(ox, oy, u, 11, z)
            em = C["crystal_hi"] if (z == 14 and u % 2 == 1) else None
            t.put(sx, sy, C["tunic_cobalt"], NORM_WALL_SW, em)
    # Roadway lane dashes entering northern portal
    for v in range(13, 22):
        for lu in (11, 21):
            if v % 3 != 0:
                sx, sy = t.proj(ox, oy, lu, v, 2)
                t.put(sx, sy, C["paper_cream"], NORM_TOP)
    # Roadside sodium lamps
    for lu in (4, 28):
        lx, ly = t.proj(ox, oy, lu, 20, 11)
        t.line(lx, ly, lx, ly - 6, C["steel_mid"], NORM_CAMERA)
        t.put(lx, ly - 6, C["emit_gold"], NORM_CAMERA, C["emit_gold"])
    return t.finish(C["ink"])


# --- 18. gz_railway_museum: 广州铁路博物馆（旧黄沙南站 + 蒸汽机车与绿皮车厢!） ---
def build_gz_railway_museum() -> IsoTriple:
    t = IsoTriple(148, 90, anchor_x=74, anchor_y=76)
    ox, oy = t.centered_origin(72, 34)

    # Gravel rail yard & platform plinth
    t.box(ox, oy, 0, 0, 72, 34, 0, 2, sw=C["stone_mid"], se=C["stone_shade"], top=C["canyon_dust"])

    # Historic red-brick / yellow-trim Huangsha South Station building (back/north half, v=2..16)
    t.box(
        ox, oy, 4, 2, 48, 16, 2, 20,
        sw=colonnade_shader(C["brick_warm"], C["soil_deep"], C["ochre_light"], C["window_glass"], 44, 18, floors=2, bay_w=5, emit_chance=78, seed=1801),
        se=colonnade_shader(C["terra_shade"], C["soil_deep"], C["ochre_mid"], C["window_glass"], 14, 18, floors=2, bay_w=5, emit_chance=68, seed=1802),
        top=C["terra_mid"],
    )
    t.pitched_roof(ox, oy, 3, 1, 49, 17, 20, 10, axis="u", lit_col=C["terra_sun"], shade_col=C["terra_deep"], ridge_col=C["ochre_light"], gable_col=C["ochre_light"])
    # Central heritage station pediment clock gable
    t.box(ox, oy, 20, 14, 32, 18, 16, 28, sw=C["ochre_light"], se=C["ochre_mid"], top=C["terra_sun"])
    cx, cy = t.proj(ox, oy, 26, 18, 23)
    t.fill_ellipse(cx, cy, 2.2, 2.2, C["paper_ivory"], NORM_WALL_SW, C["emit_core"])

    # Covered vintage station platform canopy (v=17..22)
    t.box(ox, oy, 6, 17, 50, 22, 11, 13, sw=C["slate_light"], se=C["slate_dark"], top=C["slate_mid"])
    for pu in range(8, 50, 8):
        for pz in range(2, 11):
            px, py = t.proj(ox, oy, pu, 21, pz)
            t.put(px, py, C["timber_dark"], NORM_CAMERA)
        lx, ly = t.proj(ox, oy, pu + 3, 21, 10)
        t.put(lx, ly, C["emit_gold"], NORM_CAMERA, C["emit_gold"])

    # Steel rail track + wooden sleepers running across the foreground (v=25..31)
    for u in range(2, 70):
        if u % 3 == 0:
            for rv in range(25, 31):
                sx, sy = t.proj(ox, oy, u, rv, 2)
                t.put(sx, sy, C["timber_dark"], NORM_TOP)
        for rv in (26, 30):
            sx, sy = t.proj(ox, oy, u, rv, 3)
            t.put(sx, sy, C["steel_light"], NORM_TOP)

    # TWO VINTAGE GREEN CANTON PASSENGER CARRIAGES (绿皮火车!) on u=4..42, v=25..30
    for c_u0, c_u1 in ((4, 22), (24, 42)):
        def green_coach(pos, z_rel, u, v, z, sx, sy):
            if z_rel == 0:
                return (C["coal_deep"] if pos % 4 else C["steel_mid"]), None
            if z_rel == 3:
                return C["ochre_light"], None  # classic yellow stripe!
            if z_rel in (4, 5, 6) and (pos % 4 in (1, 2)) and 1 < pos < 17:
                return C["window_glass"], C["emit_gold"]
            return C["pine_mid"], None

        t.box(ox, oy, c_u0, 25, c_u1, 30, 3, 11, sw=green_coach, se=C["pine_deep"], top=C["slate_light"])
        # Rounded coach roof
        for u in range(c_u0 + 1, c_u1):
            for v in range(26, 30):
                sx, sy = t.proj(ox, oy, u, v, 12)
                t.put(sx, sy, C["stone_light"], NORM_TOP)

    # ICONIC PIXEL STEAM LOCOMOTIVE (蒸汽机车!) at u=45..66, v=25..30
    # Cab (rear, u=45..52)
    t.box(ox, oy, 45, 25, 52, 30, 4, 13, sw=C["coal_mid"], se=C["coal_deep"], top=C["slate_mid"])
    for cu in (47, 48, 49):
        for cz in (8, 9, 10):
            sx, sy = t.proj(ox, oy, cu, 30, cz)
            t.put(sx, sy, C["amber"], NORM_WALL_SW, C["emit_orange"])
    # Cylindrical coal-black boiler (u=52..65)
    t.box(ox, oy, 52, 26, 65, 29, 5, 11, sw=C["coal_mid"], se=C["coal_deep"], top=C["steel_dark"])
    # Crimson driving wheels & red buffer beam!
    for wu in (48, 53, 57, 61):
        wx, wy = t.proj(ox, oy, wu, 30, 4)
        t.put(wx, wy, C["mayor_crimson"], NORM_WALL_SW)
        t.put(wx + 1, wy, C["mayor_crimson"], NORM_WALL_SW)
        t.put(wx, wy - 1, C["awning_red"], NORM_WALL_SW)
    # Smokestack + steam dome + gentle ivory steam plume + glowing locomotive headlamp!
    t.box(ox, oy, 61, 27, 63, 28, 11, 16, sw=C["coal_deep"], se=C["coal_deep"], top=C["ochre_light"])
    t.box(ox, oy, 56, 27, 58, 28, 11, 14, sw=C["coal_mid"], se=C["coal_deep"], top=C["steel_light"])
    stx, sty = t.proj(ox, oy, 62, 27.5, 19)
    t.fill_ellipse(stx, sty, 2.2, 1.5, C["paper_cream"], NORM_TOP)
    t.fill_ellipse(stx - 3, sty - 2, 2.8, 1.8, C["paper_ivory"], NORM_TOP)
    hx, hy = t.proj(ox, oy, 65, 27, 9)
    t.put(hx, hy, C["paper_ivory"], NORM_WALL_SE, C["emit_core"])
    t.put(hx, hy + 1, C["mayor_crimson"], NORM_WALL_SE)
    return t.finish(C["ink"])


# --- 19. bahe_huiguan: 八和会馆 (Ornate Lingnan Cantonese Opera guildhall in Enning Rd Qilou) ---
def build_bahe_huiguan() -> IsoTriple:
    t = IsoTriple(64, 60, anchor_x=32, anchor_y=50)
    ox, oy = t.centered_origin(26, 20)

    t.box(ox, oy, 0, 0, 26, 20, 0, 2, sw=C["stone_mid"], se=C["stone_shade"], top=C["stone_light"])
    # Qilou ground arcade + brick Lingnan upper floors with Manchurian stained glass
    t.box(
        ox, oy, 2, 2, 24, 18, 2, 22,
        sw=colonnade_shader(C["brick_warm"], C["soil_deep"], C["plaster_sun"], C["window_glass"], 22, 20, floors=3, bay_w=5, emit_chance=82, seed=1901, ground_arcade=True, manchurian=True),
        se=colonnade_shader(C["steel_mid"], C["coal_deep"], C["stone_sun"], C["window_glass"], 16, 20, floors=3, bay_w=4, emit_chance=70, seed=1902, ground_arcade=True, manchurian=False),
        top=C["slate_mid"],
    )
    # Ornate Lingnan scalloped floral pediment (山花) & gilded "八和会馆" guild plaque!
    for u in range(7, 20):
        lift = int(round(math.sin(((u - 7) / 12.0) * math.pi) * 4.5))
        for dz in range(0, lift + 1):
            sx, sy = t.proj(ox, oy, u, 18, 22 + dz)
            t.put(sx, sy, C["paper_cream"] if dz == lift else C["plaster_sun"], NORM_WALL_SW)
    for u in range(9, 18):
        sx, sy = t.proj(ox, oy, u, 18, 12)
        t.put(sx, sy, C["mayor_crimson"] if u in (9, 17) else C["amber"], NORM_WALL_SW, C["emit_core"])
    # Upturned grey-tile Lingnan roof behind pediment
    t.pitched_roof(ox, oy, 2, 2, 24, 15, 22, 8, axis="u", lit_col=C["slate_light"], shade_col=C["slate_dark"], ridge_col=C["copper_patina"], upturned=True, emit_eaves=C["emit_orange"])
    # Hanging red-gold arcade lanterns
    for lu in (6, 13, 20):
        lx, ly = t.proj(ox, oy, lu, 18, 7)
        t.put(lx, ly, C["mayor_crimson"], NORM_CAMERA, C["emit_orange"])
    return t.finish(C["ink"])


# --- 20. yongqingfang_core: 永庆坊核心 (Qilou arcade gateway + Xiguan mansions + Zhongshuge timber + 满洲窗) ---
def build_yongqingfang_core() -> IsoTriple:
    t = IsoTriple(72, 58, anchor_x=36, anchor_y=48)
    ox, oy = t.centered_origin(30, 20)

    # Compact cobblestone Xiguan lane plinth (strictly inland from Lizhiwan Canal!)
    t.box(ox, oy, 0, 0, 30, 20, 0, 2, sw=C["stone_mid"], se=C["stone_shade"], top=C["stone_light"])

    # Left: Enning Rd Qilou arcade shophouse with stepped parapet & Manchurian glass
    t.box(
        ox, oy, 1, 7, 13, 19, 2, 21,
        sw=colonnade_shader(C["plaster_sun"], C["soil_deep"], C["ochre_light"], C["window_glass"], 12, 19, floors=3, bay_w=4, emit_chance=86, seed=2001, ground_arcade=True, manchurian=True),
        se=colonnade_shader(C["brick_warm"], C["soil_deep"], C["plaster_mid"], C["window_glass"], 12, 19, floors=3, bay_w=4, emit_chance=72, seed=2002, ground_arcade=True, manchurian=True),
        top=C["slate_mid"],
    )
    # Stepped decorative Qilou parapet crown (山花)
    for u in range(2, 13):
        h_p = 3 if 5 <= u <= 10 else 1
        for dz in range(h_p):
            sx, sy = t.proj(ox, oy, u, 19, 21 + dz)
            t.put(sx, sy, C["paper_ivory"] if dz == h_p - 1 else C["ochre_light"], NORM_WALL_SW)

    # Center-back: Blue-brick Xiguan mansion with pitched dark-tile roof
    t.box(ox, oy, 10, 1, 22, 9, 2, 15, sw=C["steel_mid"], se=C["slate_dark"], top=C["slate_mid"])
    t.pitched_roof(ox, oy, 9, 1, 23, 10, 15, 7, axis="u", lit_col=C["slate_light"], shade_col=C["slate_dark"], ridge_col=C["paper_cream"], gable_col=C["steel_mid"])

    # Right: Zhongshuge-inspired warm timber-screen & lantern arcade house
    t.box(
        ox, oy, 18, 7, 29, 19, 2, 19,
        sw=colonnade_shader(C["timber_warm"], C["soil_deep"], C["ochre_light"], C["amber"], 11, 17, floors=3, bay_w=4, emit_chance=92, seed=2003, ground_arcade=True, manchurian=True),
        se=colonnade_shader(C["timber_mid"], C["soil_deep"], C["timber_warm"], C["window_glass"], 12, 17, floors=3, bay_w=4, emit_chance=78, seed=2004, ground_arcade=True, manchurian=False),
        top=C["slate_dark"],
    )
    t.pitched_roof(ox, oy, 17, 6, 30, 20, 19, 6, axis="u", lit_col=C["slate_light"], shade_col=C["slate_dark"], ridge_col=C["stone_crown"], upturned=True)

    # Glowing "永庆坊" entrance archway spanning between left & right arcades!
    for u in range(13, 19):
        sx, sy = t.proj(ox, oy, u, 18, 12)
        t.put(sx, sy, C["mayor_crimson"], NORM_WALL_SW, C["emit_core"])
        t.put(sx, sy - 1, C["timber_dark"], NORM_WALL_SW)
    # Festive street lanterns strung across the lane
    for lu in (4, 10, 15, 21, 26):
        lx, ly = t.proj(ox, oy, lu, 19, 8)
        t.put(lx, ly, C["mayor_crimson"], NORM_CAMERA, C["emit_orange"])
        t.put(lx, ly - 1, C["emit_gold"], NORM_CAMERA, C["emit_core"])
    return t.finish(C["ink"])


# --- 21. bruce_lee_house: 李小龙祖居 (Blue-brick Xiguan grand mansion + wok-ear gable + 趟栊门!) ---
def build_bruce_lee_house() -> IsoTriple:
    t = IsoTriple(64, 58, anchor_x=32, anchor_y=48)
    ox, oy = t.centered_origin(26, 22)

    t.box(ox, oy, 0, 0, 26, 22, 0, 2, sw=C["stone_light"], se=C["stone_mid"], top=C["stone_sun"])

    # Authentic blue-brick Xiguan mansion (青砖西关大屋)
    def blue_brick_sw(pos, z_rel, u, v, z, sx, sy):
        # Central granite doorway + timber sliding bar door (趟栊门) + Manchurian transom!
        if 9 <= pos <= 15 and z_rel <= 12:
            if pos in (9, 15) or z_rel == 12:
                return C["stone_sun"], None  # granite doorframe
            if z_rel in (10, 11):
                # Colorful Manchurian glass transom above doorway
                mcol = C["mayor_crimson"] if pos % 2 == 0 else C["crystal_mid"]
                return mcol, C["emit_gold"]
            # Horizontal wooden sliding bars (趟栊门) with warm interior glow behind!
            if z_rel % 2 == 0:
                return C["timber_dark"], None
            return C["timber_warm"], C["emit_orange"]
        # Side Manchurian windows
        if pos in (4, 5, 19, 20) and z_rel in (7, 8, 9):
            return (C["copper_patina"] if z_rel == 9 else C["amber"]), C["emit_gold"]
        # Crisp blue-grey brick courses
        brick = C["steel_mid"] if ((pos + (z_rel // 2) * 2) % 4 != 0) else C["steel_dark"]
        return brick, None

    t.box(ox, oy, 2, 2, 24, 20, 2, 18, sw=blue_brick_sw, se=C["slate_dark"], top=C["slate_mid"])
    # Pitched small-tile dark grey roof
    t.pitched_roof(ox, oy, 1, 1, 25, 21, 18, 9, axis="u", lit_col=C["slate_light"], shade_col=C["slate_dark"], ridge_col=C["stone_crown"], gable_col=C["steel_mid"])

    # SIGNATURE WOK-EAR GABLES (锅耳墙!) crowning both ends (u=2 and u=24) with authentic curved silhouette!
    for gu in (2, 24):
        for v in range(4, 19):
            dv = abs(v - 11) / 7.0
            ear_h = int(round(math.sqrt(max(0.0, 1.0 - dv * dv)) * 10.5))
            if ear_h < 2:
                continue
            for z in range(18, 18 + ear_h + 1):
                sx, sy = t.proj(ox, oy, gu, v, z)
                is_rim = (z == 18 + ear_h)
                is_in = (z == 18 + ear_h - 1)
                if is_rim:
                    col = C["paper_ivory"]
                elif is_in:
                    col = C["slate_dark"]
                else:
                    col = C["steel_mid"] if gu == 2 else C["steel_dark"]
                t.put(sx, sy, col, NORM_WALL_SE if gu == 24 else NORM_WALL_SW)
    return t.finish(C["ink"])


# --- 22. cantonese_opera_museum: 粤剧艺术博物馆与广福台 (Lingnan garden pavilions + golden waterside stage!) ---
def build_cantonese_opera_museum() -> IsoTriple:
    t = IsoTriple(84, 70, anchor_x=42, anchor_y=56)
    ox, oy = t.centered_origin(40, 30, ax=t.anchor_x - 4, ay=t.anchor_y)

    # Garden courtyard base with turquoise Lingnan reflecting pond in center-south!
    def garden_top(a, b, u, v, z, sx, sy):
        if 11 <= u <= 31 and 13 <= v <= 28:
            return C["water_sun"] if ((u + v) % 4 == 0) else C["water_mid"], None
        return C["stone_sun"], None

    t.box(ox, oy, 0, 0, 40, 30, 0, 3, sw=C["stone_light"], se=C["stone_mid"], top=garden_top)

    # North-West main museum gallery hall (whitewashed wall + blue brick + grand upturned eaves)
    t.box(
        ox, oy, 2, 2, 25, 12, 3, 15,
        sw=colonnade_shader(C["paper_cream"], C["timber_dark"], C["timber_warm"], C["window_glass"], 23, 12, floors=2, bay_w=5, emit_chance=72, seed=2201),
        se=colonnade_shader(C["stone_light"], C["timber_dark"], C["timber_mid"], C["window_glass"], 10, 12, floors=2, bay_w=4, emit_chance=66, seed=2202),
        top=C["slate_mid"],
    )
    t.pitched_roof(ox, oy, 1, 1, 26, 13, 15, 9, axis="u", lit_col=C["slate_light"], shade_col=C["slate_dark"], ridge_col=C["copper_patina"], upturned=True, emit_eaves=C["emit_orange"])

    # East garden pavilion & covered corridor
    t.box(
        ox, oy, 28, 3, 38, 15, 3, 13,
        sw=colonnade_shader(C["plaster_sun"], C["timber_dark"], C["mayor_crimson"], C["window_glass"], 10, 10, floors=1, bay_w=4, emit_chance=78, seed=2203),
        se=colonnade_shader(C["plaster_mid"], C["timber_dark"], C["terra_deep"], C["window_glass"], 12, 10, floors=1, bay_w=4, emit_chance=70, seed=2204),
        top=C["slate_mid"],
    )
    t.pitched_roof(ox, oy, 27, 2, 39, 16, 13, 8, axis="v", lit_col=C["slate_light"], shade_col=C["slate_dark"], ridge_col=C["amber"], hip=True, upturned=True, emit_eaves=C["emit_gold"])

    # West covered lakeside veranda
    t.box(ox, oy, 2, 14, 10, 27, 3, 10, sw=C["timber_warm"], se=C["timber_mid"], top=C["slate_mid"])
    t.pitched_roof(ox, oy, 1, 13, 11, 28, 10, 5, axis="v", lit_col=C["slate_light"], shade_col=C["slate_dark"], ridge_col=C["stone_crown"], upturned=True)

    # ICONIC WATERSIDE STAGE: 广福台 (Guangfu Stage) overhanging the jade pond — glowing golden at night!
    t.box(ox, oy, 14, 14, 28, 25, 3, 6, sw=C["stone_crown"], se=C["stone_light"], top=C["ochre_light"])
    def stage_wall(is_se: bool):
        def shade(pos, z_rel, u, v, z, sx, sy):
            if pos in (0, 1, 11, 12, 9, 10) or z_rel in (0, 1, 10, 11):
                col = C["mayor_crimson"] if not is_se else C["terra_deep"]
                return col, (C["emit_orange"] if z_rel == 10 else None)
            if z_rel >= 8:
                return C["amber"], C["emit_core"]
            return C["ochre_light"], (C["emit_core"] if z_rel > 3 else C["emit_gold"])
        return shade

    t.box(ox, oy, 15, 15, 27, 24, 6, 17, sw=stage_wall(False), se=stage_wall(True), top=C["amber"])
    t.pitched_roof(ox, oy, 13, 13, 29, 26, 17, 8, axis="u", lit_col=C["ochre_mid"], shade_col=C["slate_dark"], ridge_col=C["emit_gold"], hip=True, upturned=True, emit_eaves=C["emit_core"])
    rx, ry = t.proj(ox, oy, 21, 19.5, 26)
    t.put(rx, ry, C["emit_core"], NORM_CAMERA, C["emit_core"])
    t.put(rx - 1, ry, C["amber"], NORM_CAMERA, C["emit_gold"])
    t.put(rx + 1, ry, C["amber"], NORM_CAMERA, C["emit_gold"])

    bx, by = t.proj(ox, oy, 35, 24, 3)
    t.banyan_tree(bx, by, 5, 3.5, 4.5, seed=2210, trunk_h=3)
    return t.finish(C["ink"])


# --- 23. moon_bridge: 叠月桥（月亮桥）(High-arch footbridge aligned straight across Lizhiwan Canal!) ---
def build_moon_bridge() -> IsoTriple:
    # ped_moon_bridge_walk spans horizontally along screen X (296.7..-273 -> 342.3..-273) right over Lizhiwan Canal!
    t = IsoTriple(64, 52, anchor_x=28, anchor_y=36)
    cx, cy = t.anchor_x + 4, t.anchor_y

    # Stone bank abutments left & right of Lizhiwan Canal
    for ax_off in (-20, 15):
        for dy in range(-5, 6):
            for dx in range(0, 6):
                for z in range(0, 6):
                    px = cx + ax_off + dx
                    py = cy + dy - z
                    col = C["stone_crown"] if z == 5 else (C["stone_sun"] if dy >= 0 else C["stone_mid"])
                    t.put(px, py, col, NORM_TOP if z == 5 else NORM_WALL_SW)

    # Semicircular high stone & timber moon arch spanning dx = -16..+16 cleanly facing viewer!
    for dx in range(-16, 17):
        x_norm = dx / 16.0
        arch_curve = math.sqrt(max(0.0, 1.0 - x_norm * x_norm))
        z_under = 2 + int(round(arch_curve * 13.0))
        z_deck = 6 + int(round(arch_curve * 12.5))

        # Back railing (dy = -4)
        bx, by = cx + dx, cy - 4 - z_deck
        t.put(bx, by, C["stone_light"], NORM_TOP)
        t.put(bx, by - 1, C["timber_mid"], NORM_WALL_SW)
        t.put(bx, by - 2, C["ochre_light"], NORM_TOP)

        # Glowing underside soffit reflecting straight down into Lizhiwan Canal to form a FULL GOLDEN MOON!
        for dy in range(-3, 5):
            for dz in (0, 1):
                px, py = cx + dx, cy + dy - (z_under + dz)
                t.put(px, py, C["amber"], NORM_CAMERA, C["emit_orange"] if dy < 3 else C["emit_gold"])

        # Stepped stone walkway deck (dy = -3..+4)
        for dy in range(-3, 5):
            px, py = cx + dx, cy + dy - z_deck
            step_col = C["stone_crown"] if (dx % 2 == 0) else C["stone_light"]
            t.put(px, py, step_col, NORM_TOP)
            t.put(px, py + 1, C["stone_mid"], NORM_TOP)

        # Front arch spandrel & blazing golden moon-rim (dy = +5)
        for z in range(z_under, z_deck + 2):
            px, py = cx + dx, cy + 5 - z
            if z <= z_under + 1:
                t.put(px, py, C["emit_gold"] if z == z_under else C["paper_ivory"], NORM_WALL_SW, C["emit_core"] if z == z_under else C["emit_gold"])
            else:
                t.put(px, py, C["stone_sun"] if (dx + z) % 3 else C["stone_light"], NORM_WALL_SW)
        # Front carved balustrade handrail + golden arch-crest accent lights
        fx, fy = cx + dx, cy + 5 - z_deck
        t.put(fx, fy - 1, C["timber_warm"], NORM_WALL_SW)
        t.put(fx, fy - 2, C["ochre_light"], NORM_TOP, C["emit_gold"] if (dx % 2 == 0) else None)

    # 4 corner stone lantern bollards
    for lx, ly in ((cx - 18, cy + 5), (cx + 18, cy + 5), (cx - 18, cy - 4), (cx + 18, cy - 4)):
        t.put(lx, ly - 6, C["timber_dark"], NORM_CAMERA)
        t.put(lx, ly - 7, C["amber"], NORM_CAMERA, C["emit_core"])
    return t.finish(C["ink"])


# =============================================================================
# Landmark Registry (Metadata + Fallback Coordinates + Builder Mapping)
# =============================================================================
LANDMARK_SPECS = [
    # 1. Fangcun Baietan South Bank
    {
        "id": "baietan_mixc",
        "nameZh": "白鹅潭万象城",
        "nameEn": "Baietan MixC",
        "district": "芳村 · 白鹅潭",
        "zone": "baietan_south",
        "captionZh": "珠江之贝流线壳顶与临江退台商业综合体",
        "lat": 23.10552, "lon": 113.23027,
        "realHeightM": 48,
        "reflectInWater": True, "castShadow": True,
        "builder": build_baietan_mixc,
    },
    {
        "id": "etanfang",
        "nameZh": "鹅潭坊",
        "nameEn": "Etanfang Heritage Quarter",
        "district": "芳村 · 白鹅潭",
        "zone": "baietan_south",
        "captionZh": "百年培英书院红砖青砖岭南合院活化街区",
        "lat": 23.10442, "lon": 113.22935,
        "realHeightM": 16,
        "reflectInWater": False, "castShadow": True,
        "builder": build_etanfang,
    },
    {
        "id": "gba_art_center",
        "nameZh": "白鹅潭大湾区艺术中心",
        "nameEn": "GBA Art Center",
        "district": "芳村 · 白鹅潭",
        "zone": "baietan_south",
        "captionZh": "何镜堂主持设计、长约360米的纯白陶瓷“文化巨轮”",
        "lat": 23.10340, "lon": 113.23513,
        "realHeightM": 38,
        "reflectInWater": True, "castShadow": True,
        "builder": build_gba_art_center,
    },
    {
        "id": "art_center_pier",
        "nameZh": "白鹅潭艺术中心码头",
        "nameEn": "Baietan Art Center Pier",
        "district": "芳村 · 珠江渡口",
        "zone": "baietan_south",
        "captionZh": "水上巴士S06航线南岸流线型现代浮码头",
        "lat": 23.10191, "lon": 113.23801,
        "realHeightM": 10,
        "reflectInWater": True, "castShadow": True,
        "builder": build_art_center_pier,
    },
    {
        "id": "fangcun_tunnel_portal",
        "nameZh": "珠江隧道南口",
        "nameEn": "Zhujiang Tunnel South Portal",
        "district": "芳村 · 珠江隧道",
        "zone": "baietan_south",
        "captionZh": "中国首条大型水下沉管公路隧道芳村出入口",
        "lat": 23.10331, "lon": 113.23114,
        "realHeightM": 12,
        "reflectInWater": False, "castShadow": True,
        "builder": build_fangcun_tunnel_portal,
    },
    {
        "id": "xinyi_club",
        "nameZh": "信义会馆",
        "nameEn": "Xinyi International Club",
        "district": "芳村 · 下市直街",
        "zone": "baietan_south",
        "captionZh": "百年红砖旧厂房坡顶仓库与临江古榕院落",
        "lat": 23.10043, "lon": 113.23734,
        "realHeightM": 16,
        "reflectInWater": True, "castShadow": True,
        "builder": build_xinyi_club,
    },
    # 2. Shamian Island
    {
        "id": "white_swan_hotel",
        "nameZh": "白天鹅宾馆",
        "nameEn": "White Swan Hotel",
        "district": "沙面岛 · 白鹅潭",
        "zone": "shamian",
        "captionZh": "1983年落成的纯白阶梯式现代江景地标与弧形高架入口",
        "lat": 23.10849, "lon": 113.23737,
        "realHeightM": 100,
        "reflectInWater": True, "castShadow": True,
        "builder": build_white_swan_hotel,
    },
    {
        "id": "shamian_church",
        "nameZh": "基督教沙面堂",
        "nameEn": "Our Lady of Shamian / Shamian Christ Church",
        "district": "沙面岛 · 欧陆建筑群",
        "zone": "shamian",
        "captionZh": "1865年始建的米白粉墙红瓦券廊式近代教堂",
        "lat": 23.10964, "lon": 113.23632,
        "realHeightM": 18,
        "reflectInWater": False, "castShadow": True,
        "builder": build_shamian_church,
    },
    {
        "id": "hsbc_shamian",
        "nameZh": "汇丰银行旧址",
        "nameEn": "Former HSBC Building Shamian",
        "district": "沙面岛 · 欧陆建筑群",
        "zone": "shamian",
        "captionZh": "四层新古典主义转角洋楼与标志性八角穹顶塔楼",
        "lat": 23.11020, "lon": 113.23822,
        "realHeightM": 26,
        "reflectInWater": False, "castShadow": True,
        "builder": build_hsbc_shamian,
    },
    {
        "id": "shamian_exhibition",
        "nameZh": "沙面展览馆",
        "nameEn": "Shamian Exhibition Hall",
        "district": "沙面岛 · 欧陆建筑群",
        "zone": "shamian",
        "captionZh": "红砖米白线脚券廊洋房配铜绿角楼与古榕树影",
        "lat": 23.10966, "lon": 113.23752,
        "realHeightM": 20,
        "reflectInWater": False, "castShadow": True,
        "builder": build_shamian_exhibition,
    },
    {
        "id": "our_lady_lourdes",
        "nameZh": "露德圣母堂",
        "nameEn": "Our Lady of Lourdes Chapel",
        "district": "沙面岛 · 沙面大街",
        "zone": "shamian",
        "captionZh": "1890年建成的法式哥特鹅黄教堂与高耸尖塔蓝窗",
        "lat": 23.11006, "lon": 113.24238,
        "realHeightM": 34,
        "reflectInWater": True, "castShadow": True,
        "builder": build_our_lady_lourdes,
    },
    # 3. East Edge Anchor
    {
        "id": "renmin_bridge",
        "nameZh": "人民桥",
        "nameEn": "Renmin Bridge",
        "district": "西堤 · 珠江航道",
        "zone": "east_edge",
        "captionZh": "横跨白鹅潭东口的多孔石拱欧陆风情过江大桥",
        "lat": 23.10950, "lon": 113.24460,
        "realHeightM": 18,
        "reflectInWater": True, "castShadow": False,
        "builder": build_renmin_bridge,
    },
    {
        "id": "canton_customs",
        "nameZh": "粤海关旧址（大钟楼）",
        "nameEn": "Canton Custom House",
        "district": "沿江西路 · 西堤",
        "zone": "east_edge",
        "captionZh": "1916年落成的新古典花岗岩立面与圆顶大钟楼",
        "lat": 23.11000, "lon": 113.24574,
        "realHeightM": 32,
        "reflectInWater": True, "castShadow": True,
        "builder": build_canton_customs,
    },
    {
        "id": "nanfang_building",
        "nameZh": "南方大厦",
        "nameEn": "Nanfang Building",
        "district": "沿江西路 · 西堤",
        "zone": "east_edge",
        "captionZh": "1922年建成的十二层早期现代主义转角商业地标",
        "lat": 23.11079, "lon": 113.24752,
        "realHeightM": 50,
        "reflectInWater": True, "castShadow": True,
        "builder": build_nanfang_building,
    },
    # 4. Huangsha Hub & Industrial Heritage
    {
        "id": "link_plaza_huangsha",
        "nameZh": "广州荔湾领展广场",
        "nameEn": "Link Plaza Guangzhou (Huangsha)",
        "district": "黄沙 · 地铁枢纽",
        "zone": "huangsha",
        "captionZh": "黄沙地铁上盖多体量现代商业综合体与屋顶花园",
        "lat": 23.11320, "lon": 113.23483,
        "realHeightM": 34,
        "reflectInWater": False, "castShadow": True,
        "builder": build_link_plaza_huangsha,
    },
    {
        "id": "huangsha_pier",
        "nameZh": "黄沙码头",
        "nameEn": "Huangsha Ferry Pier",
        "district": "黄沙 · 珠江渡口",
        "zone": "huangsha",
        "captionZh": "连接白鹅潭南岸的水上巴士S06传统珠江轮渡码头",
        "lat": 23.10919, "lon": 113.23489,
        "realHeightM": 11,
        "reflectInWater": True, "castShadow": True,
        "builder": build_huangsha_pier,
    },
    {
        "id": "huangsha_tunnel_portal",
        "nameZh": "珠江隧道北口",
        "nameEn": "Zhujiang Tunnel North Portal",
        "district": "黄沙 · 六二三路",
        "zone": "huangsha",
        "captionZh": "紧邻六二三路高架的珠江隧道黄沙下沉入口",
        "lat": 23.11202, "lon": 113.23360,
        "realHeightM": 12,
        "reflectInWater": False, "castShadow": True,
        "builder": build_huangsha_tunnel_portal,
    },
    {
        "id": "gz_railway_museum",
        "nameZh": "广州铁路博物馆",
        "nameEn": "Guangzhou Railway Museum",
        "district": "黄沙 · 旧黄沙南站",
        "zone": "huangsha",
        "captionZh": "百年粤汉铁路红砖旧站房与室外蒸汽机车、绿皮列车",
        "lat": 23.11418, "lon": 113.22652,
        "realHeightM": 18,
        "reflectInWater": False, "castShadow": True,
        "builder": build_gz_railway_museum,
    },
    # 5. Yongqingfang & Enning Rd (Old Xiguan Soul)
    {
        "id": "bahe_huiguan",
        "nameZh": "八和会馆",
        "nameEn": "Bahe Huiguan Cantonese Opera Guild",
        "district": "恩宁路 · 骑楼街",
        "zone": "yongqingfang",
        "captionZh": "恩宁路骑楼街内的粤剧艺人行会古建与岭南山花门楼",
        "lat": 23.11677, "lon": 113.23409,
        "realHeightM": 14,
        "reflectInWater": False, "castShadow": True,
        "builder": build_bahe_huiguan,
    },
    {
        "id": "yongqingfang_core",
        "nameZh": "永庆坊核心",
        "nameEn": "Yongqingfang Core",
        "district": "恩宁路 · 永庆坊",
        "zone": "yongqingfang",
        "captionZh": "岭南骑楼门廊、西关青砖屋群、钟书阁木格栅与满洲窗灯影",
        "lat": 23.11751, "lon": 113.23353,
        "realHeightM": 15,
        "reflectInWater": False, "castShadow": True,
        "builder": build_yongqingfang_core,
    },
    {
        "id": "bruce_lee_house",
        "nameZh": "李小龙祖居",
        "nameEn": "Bruce Lee Ancestral Home",
        "district": "永庆坊 · 恩宁老街",
        "zone": "yongqingfang",
        "captionZh": "青砖黛瓦、锅耳山墙与木质趟栊门保存完好的西关大屋",
        "lat": 23.11794, "lon": 113.23175,
        "realHeightM": 12,
        "reflectInWater": False, "castShadow": True,
        "builder": build_bruce_lee_house,
    },
    {
        "id": "cantonese_opera_museum",
        "nameZh": "粤剧艺术博物馆",
        "nameEn": "Cantonese Opera Art Museum",
        "district": "恩宁路 · 荔枝湾涌",
        "zone": "yongqingfang",
        "captionZh": "灰瓦飞檐岭南园林院落与夜间金碧辉煌的临水广福台",
        "lat": 23.11816, "lon": 113.23277,
        "realHeightM": 16,
        "reflectInWater": True, "castShadow": True,
        "builder": build_cantonese_opera_museum,
    },
    {
        "id": "moon_bridge",
        "nameZh": "叠月桥（月亮桥）",
        "nameEn": "Moon Bridge (Dieyue Bridge)",
        "district": "永庆坊 · 荔枝湾涌",
        "zone": "yongqingfang",
        "captionZh": "跨荔枝湾涌高拱石桥，晚间拱圈灯光与水影合为满月",
        "lat": 23.11869, "lon": 113.23304,
        "realHeightM": 9,
        "reflectInWater": True, "castShadow": True,
        "specialFx": "moon_bridge_glow",
        "builder": build_moon_bridge,
    },
]


def load_osm_bindings(osm_path: Path) -> dict[str, dict]:
    """Read authoritative landmark world coordinates/anchors from map-terrain's osm_projected.json."""
    if not osm_path.exists():
        return {}
    raw = json.loads(osm_path.read_text(encoding="utf-8"))
    lm_raw = raw.get("heroLandmarks") or raw.get("landmarks") or []
    bindings: dict[str, dict] = {}
    if isinstance(lm_raw, dict):
        for k, v in lm_raw.items():
            if isinstance(v, dict):
                bindings[v.get("id", k)] = v
    elif isinstance(lm_raw, list):
        for item in lm_raw:
            if isinstance(item, dict) and item.get("id"):
                bindings[item["id"]] = item
    return bindings


def validate_triple(day_im: Image.Image, norm_im: Image.Image, emit_im: Image.Image, lid: str) -> list[str]:
    errs: list[str] = []
    if day_im.size != norm_im.size or day_im.size != emit_im.size:
        errs.append(f"{lid}: size mismatch day={day_im.size} norm={norm_im.size} emit={emit_im.size}")
        return errs
    da = day_im.getchannel("A").tobytes()
    na = norm_im.getchannel("A").tobytes()
    ea = emit_im.getchannel("A").tobytes()
    if any(a not in (0, 255) for a in da):
        errs.append(f"{lid}: day has partial alpha")
    if da != na:
        errs.append(f"{lid}: day/normal alpha mismatch")
    if any(a not in (0, 255) for a in ea):
        errs.append(f"{lid}: emit has partial alpha")
    if any(ea[i] > 0 and da[i] == 0 for i in range(len(da))):
        errs.append(f"{lid}: emit pixel outside day silhouette")
    # Ensure no opaque silhouette pixel is clipped against canvas boundaries
    w, h = day_im.size
    if any(da[x] > 0 for x in range(w)):
        errs.append(f"{lid}: clipped at top edge (y=0)")
    if any(da[(h - 1) * w + x] > 0 for x in range(w)):
        errs.append(f"{lid}: clipped at bottom edge (y={h - 1})")
    if any(da[y * w] > 0 for y in range(h)):
        errs.append(f"{lid}: clipped at left edge (x=0)")
    if any(da[y * w + (w - 1)] > 0 for y in range(h)):
        errs.append(f"{lid}: clipped at right edge (x={w - 1})")
    # Ensure ZERO pure #000000 opaque pixels in day
    drgb = day_im.tobytes()
    for i in range(0, len(drgb), 4):
        if drgb[i + 3] > 0 and drgb[i] == 0 and drgb[i + 1] == 0 and drgb[i + 2] == 0:
            errs.append(f"{lid}: contains forbidden pure #000000 pixel")
            break
    # Ensure at least some opaque pixels & normal B >= 128 on opaque pixels
    opaque_cnt = sum(1 for a in da if a == 255)
    if opaque_cnt < 50:
        errs.append(f"{lid}: suspiciously empty sprite ({opaque_cnt} opaque px)")
    nrgb = norm_im.tobytes()
    for i in range(0, len(nrgb), 4):
        if nrgb[i + 3] > 0 and nrgb[i + 2] < 128:
            errs.append(f"{lid}: normal blue channel < 128 ({nrgb[i + 2]})")
            break
    return errs


def render_contact_sheet(rendered: list[tuple[str, str, Image.Image, Image.Image]], out_path: Path, night: bool = False) -> None:
    """Create a 2x-zoomed visual QA contact sheet (day or simulated night) for inspection."""
    cols = 5
    cell_w, cell_h = 260, 210
    rows = (len(rendered) + cols - 1) // cols
    bg = (23, 29, 46, 255) if night else (251, 247, 234, 255)
    sheet = Image.new("RGBA", (cols * cell_w, rows * cell_h), bg)
    draw = ImageDraw.Draw(sheet)

    for idx, (lid, name_zh, day_im, emit_im) in enumerate(rendered):
        r, c = divmod(idx, cols)
        cx0, cy0 = c * cell_w, r * cell_h
        draw.rectangle([cx0 + 4, cy0 + 4, cx0 + cell_w - 5, cy0 + cell_h - 5], outline=(94, 72, 60, 120))
        if night:
            # Simulate crisp Afterbloom night grade + additive emit glow
            base = day_im.copy()
            px = base.load()
            epx = emit_im.load()
            bw, bh = base.size
            for y in range(bh):
                for x in range(bw):
                    rr, gg, bb, aa = px[x, y]
                    if aa > 0:
                        er, eg, eb, ea = epx[x, y]
                        nr = int(rr * 0.28)
                        ng = int(gg * 0.34)
                        nb = int(bb * 0.52)
                        if ea > 0:
                            nr = min(255, int(nr * 0.3 + er * 1.05))
                            ng = min(255, int(ng * 0.3 + eg * 1.05))
                            nb = min(255, int(nb * 0.3 + eb * 1.05))
                        px[x, y] = (nr, ng, nb, 255)
            sprite = base
        else:
            sprite = day_im

        scale = 2 if (sprite.width * 2 <= cell_w - 16 and sprite.height * 2 <= cell_h - 28) else 1
        zoomed = sprite.resize((sprite.width * scale, sprite.height * scale), Image.Resampling.NEAREST)
        px_off = cx0 + (cell_w - zoomed.width) // 2
        py_off = cy0 + (cell_h - 22 - zoomed.height) // 2 + 4
        sheet.alpha_composite(zoomed, (px_off, py_off))
        label_col = (244, 237, 217, 255) if night else (59, 40, 32, 255)
        draw.text((cx0 + 10, cy0 + cell_h - 19), f"{lid} ({sprite.width}x{sprite.height} @{scale}x)", fill=label_col)

    out_path.parent.mkdir(parents=True, exist_ok=True)
    sheet.save(out_path, optimize=False)


def main(argv: Optional[list[str]] = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--contact-sheet-dir", type=Path, default=None, help="Optional dir to emit day/night contact sheets for visual QA.")
    args = parser.parse_args(argv)

    t0 = time.monotonic()
    ASSETS_DIR.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)

    osm_bindings = load_osm_bindings(OSM_PROJ_PATH)
    bound_source = "osm_projected.json" if osm_bindings else "locked_latlon_fallback"

    entries = []
    sprites_map = {}
    all_errors: list[str] = []
    rendered_for_qa: list[tuple[str, str, Image.Image, Image.Image]] = []

    for spec in LANDMARK_SPECS:
        lid = spec["id"]
        triple: IsoTriple = spec["builder"]()
        day_im, norm_im, emit_im = triple.to_images()
        errs = validate_triple(day_im, norm_im, emit_im, lid)
        all_errors.extend(errs)

        day_rel = f"assets/landmarks/{lid}_day.png"
        norm_rel = f"assets/landmarks/{lid}_normal.png"
        emit_rel = f"assets/landmarks/{lid}_emit.png"

        day_im.save(DIORAMA_ROOT / day_rel, optimize=False)
        norm_im.save(DIORAMA_ROOT / norm_rel, optimize=False)
        emit_im.save(DIORAMA_ROOT / emit_rel, optimize=False)
        rendered_for_qa.append((lid, spec["nameZh"], day_im, emit_im))

        # Bind exact OSM projected coordinates when available
        fallback_wx, fallback_wy = project_latlon(spec["lat"], spec["lon"])
        osm = osm_bindings.get(lid, {})

        def _xy(val, default):
            if isinstance(val, (list, tuple)) and len(val) >= 2:
                return [round(float(val[0]), 1), round(float(val[1]), 1)]
            if isinstance(val, dict):
                if isinstance(val.get("world"), (list, tuple)) and len(val["world"]) >= 2:
                    return [round(float(val["world"][0]), 1), round(float(val["world"][1]), 1)]
                if "x" in val and "y" in val:
                    return [round(float(val["x"]), 1), round(float(val["y"]), 1)]
            return list(default)

        osm_center = _xy(osm.get("osmCenter") or osm.get("osm_center"), [fallback_wx, fallback_wy])
        if "world" in osm:
            world_xy = _xy(osm["world"], osm_center)
        elif "worldX" in osm and "worldY" in osm:
            world_xy = [round(float(osm["worldX"]), 1), round(float(osm["worldY"]), 1)]
        else:
            world_xy = list(osm_center)

        sort_y = round(float(osm.get("sortY", osm.get("sort_y", world_xy[1]))), 1)

        # Shoreline grounding adjustments (preserve osmCenter intact; pull waterfront/canal landmarks solidly onto land/quays)
        WORLD_GROUNDING_OVERRIDES: dict[str, tuple[list[float], float, str]] = {
            "art_center_pier": ([-295.0, 257.5], 259.5, "Anchored firmly on Fangcun granite ferry quay apron with gangway & pilings"),
            "huangsha_pier": ([-68.5, 5.5], 7.5, "Anchored firmly on Huangsha granite quay apron with grounded waterfront pilings"),
            "bruce_lee_house": ([240.0, -288.0], -286.0, "Keep the full-scale arcade walk clear of the enlarged ancestral house"),
            "yongqingfang_core": ([246.0, -236.0], -234.0, "Set the arcade back from Enning Road on the dry side of the canal"),
            "bahe_huiguan": ([285.0, -200.0], -198.0, "Leave the Enning Road pavement in front of the guildhall steps"),
            "white_swan_hotel": ([18.5, 75.5], 81.5, "Returned to true OSM center inland on Shamian bank with crisp seawall & grounded viaduct"),
            "gba_art_center": ([-358.0, 161.0], 167.0, "Allow a continuous waterfront walk along the east end above the road tunnel"),
            "shamian_church": ([19.0, 30.0], 32.0, "Keep the church steps beside the avenue"),
            "shamian_exhibition": ([73.0, 60.0], 62.0, "Set the verandah behind the southern edge of Shamian Avenue"),
            "hsbc_shamian": ([138.0, 51.0], 53.0, "Set the colonnade on the north side of the avenue"),
            "our_lady_lourdes": ([322.0, 152.0], 154.0, "Clear the walking route at the east end of Shamian Avenue"),
            "canton_customs": ([471.0, 223.0], 225.0, "Place the clock tower plinth on the landward side of Yanjiang West Road"),
            "nanfang_building": ([593.0, 248.0], 250.0, "Keep the colonnade behind the Yanjiang West Road kerb"),
        }
        adjust_reason = osm.get("adjustReason")
        if lid in WORLD_GROUNDING_OVERRIDES:
            ov_xy, ov_sort_y, ov_reason = WORLD_GROUNDING_OVERRIDES[lid]
            world_xy = list(ov_xy)
            sort_y = ov_sort_y
            adjust_reason = ov_reason

        entry = {
            "id": lid,
            "nameZh": spec["nameZh"],
            "nameEn": spec["nameEn"],
            "district": spec["district"],
            "zone": spec["zone"],
            "captionZh": spec["captionZh"],
            "lat": spec["lat"],
            "lon": spec["lon"],
            "realHeightM": spec["realHeightM"],
            "osmCenter": osm_center,
            "world": world_xy,
            "worldX": world_xy[0],
            "worldY": world_xy[1],
            "sortY": sort_y,
            "width": triple.w,
            "height": triple.h,
            "anchor": [triple.anchor_x, triple.anchor_y],
            "anchorX": triple.anchor_x,
            "anchorY": triple.anchor_y,
            "reflectInWater": spec.get("reflectInWater", True),
            "castShadow": spec.get("castShadow", True),
            "specialFx": spec.get("specialFx", None),
            "files": {
                "day": day_rel,
                "normal": norm_rel,
                "emit": emit_rel,
            },
        }
        if adjust_reason:
            entry["adjustReason"] = adjust_reason
        if triple.bases and not lid.endswith("_tunnel_portal"):
            entry["groundFootprints"] = [
                [[round(world_xy[0] + x, 1), round(world_xy[1] + y, 1)] for x, y in ring]
                for ring in triple.bases
            ]
        entries.append(entry)
        sprites_map[lid] = entry

    entries.sort(key=lambda e: e["sortY"])

    manifest = {
        "version": 1,
        "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "coordinateSource": bound_source,
        "palette": ".agents/skills/afterbloom-paper-art/assets/afterbloom_iso_paper.gpl",
        "projection": {
            "type": "iso_2to1_uniform_metric",
            "lat0": LAT0,
            "lon0": LON0,
            "isoUnitsPerMeter": ISO_UNITS_PER_METER,
        },
        "landmarkCount": len(entries),
        "landmarks": entries,
        "sprites": sprites_map,
    }

    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if args.contact_sheet_dir:
        render_contact_sheet(rendered_for_qa, args.contact_sheet_dir / "landmarks_contact_day.png", night=False)
        render_contact_sheet(rendered_for_qa, args.contact_sheet_dir / "landmarks_contact_night.png", night=True)

    dt = time.monotonic() - t0
    if all_errors:
        for e in all_errors:
            sys.stderr.write(f"[ERROR] {e}\n")
        return 1

    print(
        f"[build_landmarks] PASS ({dt:.2f}s) -> {len(entries)} hero landmarks "
        f"({len(entries) * 3} PNGs) | coord source: {bound_source}"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
