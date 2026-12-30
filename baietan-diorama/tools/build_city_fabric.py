#!/usr/bin/env python3
"""Build district-authentic Guangzhou Liwan / Baietan / Shamian / Yongqingfang
background city fabric (`fabricBands`) in crisp 2:1 Afterbloom Paper Diorama pixel art.

5 District Architectural Typologies (strictly 96-color `afterbloom_iso_paper.gpl`,
warm espresso `#3B2820`/`#2C1D17` outlines, NEVER `#000000`):
  1. `qilou_arcade`     — Enning Rd / Baohua Rd / Conggui Rd Lingnan Qilou shop-houses
                          (deep recessed ground-floor arched colonnades, stepped/curved
                          Baroque parapet crowns, warm plaster, shutters & glowing
                          amber/crimson/emerald Manchurian windows)
  2. `xiguan_courtyard` — Yongqingfang / Old Xiguan blue-grey brick & dark small-tile
                          pitched-roof homes, signature wok-ear gables (锅耳墙),
                          timber sliding doors (趟栊门) & warm courtyard lanterns
  3. `shamian_verandah` — Shamian Island European concession verandah villas (alternating
                          cream/ochre plaster & warm red brick, two-story continuous arched
                          verandah colonnades, terracotta hipped roofs, verdigris-copper
                          cupolas/dormers, green louvered shutters & ancient banyan canopies)
  4. `huangsha_mixed`   — Old Canton 4-6F shophouses, warm red-brick former port warehouses,
                          and lively riverfront seafood-restaurant warm window glow
  5. `baietan_modern`   — Fangcun Baietan modern terraced waterfront residential/office towers
                          (ivory limestone cladding + `#7AA7BF` steel-blue glass banding,
                          sky terraces, restrained warm/cool night illumination)

Reads:
  - baietan-diorama/data/osm_projected.json
  - baietan-diorama/data/{landmarks_manifest,traffic_network}.json
  - baietan-diorama/assets/plates/land_clip.png
  - baietan-diorama/assets/plates/water_mask.png
  - .agents/skills/afterbloom-paper-art/assets/afterbloom_iso_paper.gpl

Writes:
  - baietan-diorama/assets/fabric/band_XX_{day,normal,emit}.png
  - baietan-diorama/assets/fabric/facade_depth.png
  - baietan-diorama/data/fabric_manifest.json
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import time
from pathlib import Path
from PIL import Image, ImageChops

from ground_plan import GroundPlan, facade_depth, write_facade_depth

ROOT = Path(__file__).resolve().parents[1]
REPO_ROOT = ROOT.parent
OSM_PATH = ROOT / "data" / "osm_projected.json"
GPL_PATH = REPO_ROOT / ".agents" / "skills" / "afterbloom-paper-art" / "assets" / "afterbloom_iso_paper.gpl"
OUT_DIR = ROOT / "assets" / "fabric"
MANIFEST_PATH = ROOT / "data" / "fabric_manifest.json"
PLATES_DIR = ROOT / "assets" / "plates"

# Exact 96 keys matching `.agents/skills/afterbloom-paper-art/assets/afterbloom_iso_paper.gpl`
PALETTE_KEYS = [
    # Inks & Archival Paper (0..5)
    "ink_deep", "ink", "ink_sepia", "paper_edge", "paper_cream", "paper_ivory",
    # Meadow Grass & Crops (6..12)
    "grass_ao", "grass_shade", "grass_mid", "grass_sun", "grass_tip", "crop_deep", "crop_bright",
    # Soil Strata & Farm Earth (13..17)
    "soil_deep", "soil_dark", "soil_mid", "soil_warm", "soil_hi",
    # Limestone, Bridge & Cobblestone (18..23)
    "stone_mortar", "stone_shade", "stone_mid", "stone_light", "stone_sun", "stone_crown",
    # River Water, Foam & Koi (24..30)
    "water_deep", "water_mid", "water_sun", "water_bright", "water_foam", "koi_coral", "koi_peach",
    # Timber, Windmill & Plaster (31..38)
    "timber_dark", "timber_mid", "timber_warm", "ochre_mid", "ochre_light",
    "plaster_shade", "plaster_mid", "plaster_sun",
    # Terracotta Roofs & Bakery Brick (39..44)
    "terra_deep", "terra_shade", "terra_mid", "terra_sun", "awning_red", "brick_warm",
    # Chapel Slate, Conifers, Sakura & Glass (45..56)
    "slate_dark", "slate_mid", "slate_light",
    "pine_deep", "pine_shade", "pine_mid", "pine_sun",
    "sakura_deep", "sakura_mid", "sakura_light", "sakura_hi",
    "window_glass",
    # Villagers, Mayor Accent & Emissive Gold (57..67)
    "skin_warm", "skin_shade", "tunic_cobalt", "tunic_navy", "mayor_crimson",
    "amber", "emit_orange", "emit_gold", "emit_core", "night_indigo", "night_deep",
    # Deep Jungle (68..74)
    "jungle_deep", "jungle_shade", "jungle_mid", "jungle_sun", "jungle_hi",
    "jungle_moss", "jungle_blossom",
    # Stone Canyon (75..80)
    "canyon_deep", "canyon_shade", "canyon_mid", "canyon_sun", "canyon_hi", "canyon_dust",
    # Wall Minerals: Coal, Copper, Crystal (81..88)
    "coal_deep", "coal_mid", "copper_patina", "copper_mid", "copper_hi",
    "crystal_deep", "crystal_mid", "crystal_hi",
    # River Delta & Modern Steel/Glass/Wi-Fi (89..95)
    "delta_sand", "delta_shade", "steel_dark", "steel_mid", "steel_light",
    "glass_tint", "wifi_violet",
]

TYPOLOGY_ALIASES = {
    "qilou_arcade": "qilou_arcade",
    "qilou": "qilou_arcade",
    "enning_qilou": "qilou_arcade",
    "arcade": "qilou_arcade",
    "xiguan_courtyard": "xiguan_courtyard",
    "xiguan": "xiguan_courtyard",
    "courtyard": "xiguan_courtyard",
    "yongqingfang": "xiguan_courtyard",
    "shamian_verandah": "shamian_verandah",
    "shamian": "shamian_verandah",
    "shamian_villa": "shamian_verandah",
    "european_verandah": "shamian_verandah",
    "huangsha_mixed": "huangsha_mixed",
    "huangsha": "huangsha_mixed",
    "old_canton": "huangsha_mixed",
    "warehouse": "huangsha_mixed",
    "baietan_modern": "baietan_modern",
    "fangcun_modern": "baietan_modern",
    "modern": "baietan_modern",
    "cbd_glass": "baietan_modern",
    "cbd_stone": "baietan_modern",
    "residential": "huangsha_mixed",
    "commercial": "huangsha_mixed",
}

TRANSPARENT = (0, 0, 0, 0)


def load_palette(gpl_path: Path) -> tuple[dict[str, tuple[int, int, int, int]], set[tuple[int, int, int]]]:
    colors: list[tuple[int, int, int]] = []
    for line in gpl_path.read_text(encoding="utf-8").splitlines():
        t = line.strip()
        if not t or t.startswith("#") or t.startswith(("GIMP", "Name:", "Columns:")):
            continue
        parts = t.split()
        if len(parts) >= 3 and parts[0].isdigit():
            colors.append((int(parts[0]), int(parts[1]), int(parts[2])))
    if len(colors) < len(PALETTE_KEYS):
        raise ValueError(f"Palette too short: got {len(colors)}, expected >= {len(PALETTE_KEYS)}")
    base_colors = colors[: len(PALETTE_KEYS)]
    cmap = {k: (r, g, b, 255) for k, (r, g, b) in zip(PALETTE_KEYS, base_colors)}
    return cmap, set(base_colors)


def pack_normal(nx: float, ny: float, nz: float) -> tuple[int, int, int, int]:
    if nz < 0.05:
        nz = 0.05
    inv = 1.0 / math.sqrt(nx * nx + ny * ny + nz * nz)
    nx, ny, nz = nx * inv, ny * inv, nz * inv
    r = max(0, min(255, int(round((nx * 0.5 + 0.5) * 255.0))))
    g = max(0, min(255, int(round((ny * 0.5 + 0.5) * 255.0))))
    b = max(128, min(255, int(round((nz * 0.5 + 0.5) * 255.0))))
    return (r, g, b, 255)


NORM_ROOF_SW = pack_normal(-0.48, 0.62, 0.62)
NORM_ROOF_SE = pack_normal(0.48, 0.62, 0.62)
NORM_ROOF_NW = pack_normal(-0.30, 0.72, 0.62)
NORM_WALL_SW = pack_normal(-0.66, 0.05, 0.75)
NORM_WALL_SE = pack_normal(0.66, 0.05, 0.75)
NORM_TOP = pack_normal(0.00, 0.78, 0.62)
NORM_CAMERA = pack_normal(0.00, 0.14, 0.99)
NORM_FALLBACK = (128, 140, 245, 255)


def det_hash(x: int, y: int, seed: int) -> int:
    n = (x * 374761393 + y * 668265263 + seed * 1442695041) & 0x7FFFFFFF
    n = ((n * 1103515245) + 12345) & 0x7FFFFFFF
    return n % 10000


def seed_from_id(bid: str) -> int:
    digest = hashlib.md5(bid.encode("utf-8")).digest()
    return int.from_bytes(digest[:4], "little") & 0x7FFFFFFF


class TripleBuf:
    """Fast flat RGBA bytearray triple buffer (day, norm, emit)."""

    __slots__ = ("w", "h", "day", "norm", "emit")

    def __init__(self, w: int, h: int) -> None:
        self.w = w
        self.h = h
        sz = w * h * 4
        self.day = bytearray(sz)
        self.norm = bytearray(sz)
        self.emit = bytearray(sz)

    def plot(
        self,
        x: int,
        y: int,
        col: tuple[int, int, int, int],
        norm: tuple[int, int, int, int],
        emit: tuple[int, int, int, int] = TRANSPARENT,
    ) -> None:
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 4
            d = self.day
            d[i], d[i + 1], d[i + 2], d[i + 3] = col
            n = self.norm
            n[i], n[i + 1], n[i + 2], n[i + 3] = norm
            e = self.emit
            e[i], e[i + 1], e[i + 2], e[i + 3] = emit

    def add_outline_and_finalize(
        self,
        ink_col: tuple[int, int, int, int],
        ink_deep: tuple[int, int, int, int],
    ) -> None:
        """Add crisp 1px 4-connected exterior warm espresso outline, neighbor normals, clean emit."""
        w, h = self.w, self.h
        day = self.day
        norm = self.norm
        emit = self.emit

        outline_pts: list[tuple[int, int]] = []
        for y in range(h):
            row = y * w
            for x in range(w):
                idx = (row + x) * 4
                if day[idx + 3] == 0:
                    if (
                        (x > 0 and day[idx - 1] > 128)
                        or (x < w - 1 and day[idx + 7] > 128)
                        or (y > 0 and day[((y - 1) * w + x) * 4 + 3] > 128)
                        or (y < h - 1 and day[((y + 1) * w + x) * 4 + 3] > 128)
                    ):
                        outline_pts.append((x, y))

        ir, ig, ib, ia = ink_col
        for x, y in outline_pts:
            sx = sy = sz = 0.0
            cnt = 0
            for dx, dy in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                nx_, ny_ = x + dx, y + dy
                if 0 <= nx_ < w and 0 <= ny_ < h:
                    ni = (ny_ * w + nx_) * 4
                    if norm[ni + 3] > 128:
                        sx += (norm[ni] / 255.0) * 2.0 - 1.0
                        sy += (norm[ni + 1] / 255.0) * 2.0 - 1.0
                        sz += (norm[ni + 2] / 255.0) * 2.0 - 1.0
                        cnt += 1
            ncol = pack_normal(sx / cnt, sy / cnt, max(0.15, sz / cnt)) if cnt > 0 else NORM_FALLBACK
            i = (y * w + x) * 4
            day[i], day[i + 1], day[i + 2], day[i + 3] = ir, ig, ib, ia
            norm[i], norm[i + 1], norm[i + 2], norm[i + 3] = ncol
            emit[i] = emit[i + 1] = emit[i + 2] = emit[i + 3] = 0

        ik0 = (ink_col[0], ink_col[1], ink_col[2])
        ik1 = (ink_deep[0], ink_deep[1], ink_deep[2])
        for i in range(0, len(day), 4):
            if emit[i + 3] > 0:
                if day[i + 3] == 0 or (day[i], day[i + 1], day[i + 2]) in (ik0, ik1):
                    emit[i] = emit[i + 1] = emit[i + 2] = emit[i + 3] = 0

    def blit_onto(self, dst: TripleBuf, dst_x0: int, dst_y0: int) -> None:
        sw, sh = self.w, self.h
        dw, dh = dst.w, dst.h
        sday, snorm, semit = self.day, self.norm, self.emit
        dday, dnorm, demit = dst.day, dst.norm, dst.emit

        for y in range(sh):
            dy = dst_y0 + y
            if dy < 0 or dy >= dh:
                continue
            srow = y * sw
            drow = dy * dw
            for x in range(sw):
                dx = dst_x0 + x
                if dx < 0 or dx >= dw:
                    continue
                si = (srow + x) * 4
                if sday[si + 3] > 128:
                    di = (drow + dx) * 4
                    dday[di : di + 4] = sday[si : si + 4]
                    dnorm[di : di + 4] = snorm[si : si + 4]
                    demit[di : di + 4] = semit[si : si + 4]

    def to_images(self) -> tuple[Image.Image, Image.Image, Image.Image]:
        d = Image.frombytes("RGBA", (self.w, self.h), bytes(self.day))
        n = Image.frombytes("RGBA", (self.w, self.h), bytes(self.norm))
        e = Image.frombytes("RGBA", (self.w, self.h), bytes(self.emit))
        return d, n, e


def proj(ox: int, oy: int, u: int, v: int, z: int) -> tuple[int, int]:
    return ox + (u - v), oy + ((u + v) >> 1) - z


def draw_iso_box(
    buf: TripleBuf,
    ox: int,
    oy: int,
    u0: int,
    v0: int,
    u1: int,
    v1: int,
    z0: int,
    z1: int,
    sw_fn,
    se_fn,
    top_fn=None,
    chamfer: int = 0,
    ch_fn=None,
    corner_col=None,
    roof_bevel_sw=None,
    roof_bevel_se=None,
) -> None:
    """Gap-free, occlusion-safe 2:1 isometric 3D box painter."""
    if u1 <= u0 or v1 <= v0 or z1 < z0:
        return
    ch = min(chamfer, max(0, (u1 - u0) // 3), max(0, (v1 - v0) // 3))

    # SW wall (v = v1)
    for u in range(u0 + ch, u1 - ch + 1):
        sx, sy0 = proj(ox, oy, u, v1, 0)
        rel_u = u - u0
        for z in range(z0, z1 + 1):
            col, em = sw_fn(rel_u, z - z0, u, v1, z)
            if col is not None:
                buf.plot(sx, sy0 - z, col, NORM_WALL_SW, em)

    # SE wall (u = u1)
    for v in range(v0 + ch, v1 - ch + 1):
        sx, sy0 = proj(ox, oy, u1, v, 0)
        rel_v = v - v0
        for z in range(z0, z1 + 1):
            col, em = se_fn(rel_v, z - z0, u1, v, z)
            if col is not None:
                buf.plot(sx, sy0 - z, col, NORM_WALL_SE, em)

    # Optional front chamfer
    if ch > 0:
        sx_l, sy_ch = proj(ox, oy, u1 - ch, v1, 0)
        sx_r, _ = proj(ox, oy, u1, v1 - ch, 0)
        fn = ch_fn or sw_fn
        for px in range(sx_l, sx_r + 1):
            for z in range(z0, z1 + 1):
                col, em = fn(px - sx_l, z - z0, u1, v1, z)
                if col is not None:
                    buf.plot(px, sy_ch - z, col, NORM_CAMERA, em)

    # Top deck (z = z1)
    if top_fn is not None:
        for u in range(u0, u1 + 1):
            for v in range(v0, v1 + 1):
                if ch > 0 and (
                    (u - u0) + (v - v0) < ch
                    or (u1 - u) + (v - v0) < ch
                    or (u - u0) + (v1 - v) < ch
                    or (u1 - u) + (v1 - v) < ch
                ):
                    continue
                sx, sy = proj(ox, oy, u, v, z1)
                if roof_bevel_sw is not None and v == v1:
                    buf.plot(sx, sy, roof_bevel_sw, NORM_TOP, TRANSPARENT)
                elif roof_bevel_se is not None and u == u1:
                    buf.plot(sx, sy, roof_bevel_se, NORM_TOP, TRANSPARENT)
                else:
                    col, em = top_fn(u - u0, v - v0, u, v, z1)
                    if col is not None:
                        buf.plot(sx, sy, col, NORM_TOP, em)

    # Crisp corner highlight ridge
    if corner_col is not None and ch == 0:
        sx, sy0 = proj(ox, oy, u1, v1, 0)
        for z in range(z0, z1 + 1):
            buf.plot(sx, sy0 - z, corner_col, NORM_CAMERA, TRANSPARENT)


def draw_recessed_colonnade(
    buf: TripleBuf,
    ox: int,
    oy: int,
    u0: int,
    v0: int,
    u1: int,
    v1: int,
    z0: int,
    z1: int,
    pier_sw,
    pier_se,
    trim_sw,
    trim_se,
    inner_sw_fn,
    inner_se_fn,
    bay_w: int = 4,
    balustrade_col=None,
    corner_col=None,
) -> None:
    """Draw a true 3D recessed arched colonnade (Qilou ground arcade or Shamian verandah)."""
    # 1. Recessed shaded back wall (inset by 1 iso unit where footprint allows)
    iu0 = u0 + 1 if (u1 - u0) >= 4 else u0
    iu1 = u1 - 1 if (u1 - u0) >= 4 else u1
    iv0 = v0 + 1 if (v1 - v0) >= 4 else v0
    iv1 = v1 - 1 if (v1 - v0) >= 4 else v1

    for u in range(iu0, iu1 + 1):
        sx, sy0 = proj(ox, oy, u, iv1, 0)
        for z in range(z0, z1 + 1):
            col, em = inner_sw_fn(u - iu0, z - z0, u, iv1, z)
            if col is not None:
                buf.plot(sx, sy0 - z, col, NORM_WALL_SW, em)
    for v in range(iv0, iv1 + 1):
        sx, sy0 = proj(ox, oy, iu1, v, 0)
        for z in range(z0, z1 + 1):
            col, em = inner_se_fn(v - iv0, z - z0, iu1, v, z)
            if col is not None:
                buf.plot(sx, sy0 - z, col, NORM_WALL_SE, em)

    # 2. Outer colonnade piers, arch spandrels & top cornice beam
    span_u = u1 - u0
    span_v = v1 - v0
    h = z1 - z0

    def is_arch_solid(pos: int, span: int, zr: int) -> tuple[bool, bool]:
        """Return (is_solid, is_trim) for outer colonnade facade."""
        if zr == h:
            return True, True  # cornice/architrave header
        if pos == 0 or pos == span:
            return True, False  # corner pier
        if span >= 6 and (pos == 1 or pos == span - 1) and zr >= h - 1:
            return True, False
        # Regular intermediate columns
        mod = pos % bay_w
        if mod == 0:
            return True, False
        # Curved arch spandrel shoulder just under header
        if h >= 4 and zr == h - 1 and (mod == 1 or mod == bay_w - 1):
            return True, False
        # Optional balcony/verandah balustrade rail
        if balustrade_col is not None and h >= 4 and zr == 1:
            return True, False
        return False, False

    for u in range(u0, u1 + 1):
        pos = u - u0
        sx, sy0 = proj(ox, oy, u, v1, 0)
        for z in range(z0, z1 + 1):
            zr = z - z0
            solid, is_trim = is_arch_solid(pos, span_u, zr)
            if solid:
                if balustrade_col is not None and zr == 1 and pos not in (0, span_u) and (pos % bay_w != 0):
                    buf.plot(sx, sy0 - z, balustrade_col, NORM_WALL_SW, TRANSPARENT)
                else:
                    buf.plot(sx, sy0 - z, trim_sw if is_trim else pier_sw, NORM_WALL_SW, TRANSPARENT)

    for v in range(v0, v1 + 1):
        pos = v - v0
        sx, sy0 = proj(ox, oy, u1, v, 0)
        for z in range(z0, z1 + 1):
            zr = z - z0
            solid, is_trim = is_arch_solid(pos, span_v, zr)
            if solid:
                if balustrade_col is not None and zr == 1 and pos not in (0, span_v) and (pos % bay_w != 0):
                    buf.plot(sx, sy0 - z, balustrade_col, NORM_WALL_SE, TRANSPARENT)
                else:
                    buf.plot(sx, sy0 - z, trim_se if is_trim else pier_se, NORM_WALL_SE, TRANSPARENT)

    if corner_col is not None:
        sx, sy0 = proj(ox, oy, u1, v1, 0)
        for z in range(z0, z1 + 1):
            buf.plot(sx, sy0 - z, corner_col, NORM_CAMERA, TRANSPARENT)


def draw_parapet(
    buf: TripleBuf,
    ox: int,
    oy: int,
    u0: int,
    v0: int,
    u1: int,
    v1: int,
    z_roof: int,
    lit,
    shade,
    top_sw,
    top_se,
    emit_top=TRANSPARENT,
    chamfer: int = 0,
) -> None:
    ch = min(chamfer, max(0, (u1 - u0) // 3), max(0, (v1 - v0) // 3))
    z_top = z_roof + 1
    for u in range(u0 + ch, u1 - ch + 1):
        sx, sy = proj(ox, oy, u, v0, z_top)
        buf.plot(sx, sy, top_se, NORM_TOP, TRANSPARENT)
        sx2, sy2 = proj(ox, oy, u, v1, z_top)
        buf.plot(sx2, sy2, top_sw, NORM_TOP, emit_top)
        buf.plot(sx2, sy2 + 1, lit, NORM_WALL_SW, TRANSPARENT)
    for v in range(v0 + ch, v1 - ch + 1):
        sx, sy = proj(ox, oy, u0, v, z_top)
        buf.plot(sx, sy, top_sw, NORM_TOP, TRANSPARENT)
        sx2, sy2 = proj(ox, oy, u1, v, z_top)
        buf.plot(sx2, sy2, top_se, NORM_TOP, emit_top)
        buf.plot(sx2, sy2 + 1, shade, NORM_WALL_SE, TRANSPARENT)
    if ch > 0:
        sx_l, sy_ch = proj(ox, oy, u1 - ch, v1, z_top)
        sx_r, _ = proj(ox, oy, u1, v1 - ch, z_top)
        for px in range(sx_l, sx_r + 1):
            buf.plot(px, sy_ch, top_sw, NORM_TOP, emit_top)
            buf.plot(px, sy_ch + 1, lit, NORM_CAMERA, TRANSPARENT)


def draw_qilou_parapet(
    buf: TripleBuf,
    ox: int,
    oy: int,
    u0: int,
    v0: int,
    u1: int,
    v1: int,
    z_roof: int,
    wall_sw,
    wall_se,
    trim_sw,
    trim_se,
    accent_col,
    profile: int,
    face_sw: bool,
    face_se: bool,
    uplight=TRANSPARENT,
) -> None:
    """Draw ornate Lingnan Qilou parapet crown (女儿墙 / 巴洛克山花) along street-facing front(s)."""
    # Low perimeter coping on non-ornate back edges
    for u in range(u0, u1 + 1):
        sx, sy = proj(ox, oy, u, v0, z_roof + 1)
        buf.plot(sx, sy, trim_se, NORM_TOP, TRANSPARENT)
    for v in range(v0, v1 + 1):
        sx, sy = proj(ox, oy, u0, v, z_roof + 1)
        buf.plot(sx, sy, trim_sw, NORM_TOP, TRANSPARENT)

    def crest_height(pos: int, span: int) -> int:
        if span <= 4:
            return 2 if 1 <= pos <= span - 1 else 1
        t = abs((pos / span) - 0.5) * 2.0  # 0 at center, 1 at ends
        if profile == 0:
            # Baroque curved gable pediment (巴洛克弧形山花)
            if t < 0.36:
                return 4
            if t < 0.68:
                return 3
            return 2
        elif profile == 1:
            # Stepped Lingnan battlement parapet (阶梯女儿墙)
            if t < 0.45:
                return 3
            return 2
        else:
            # Pilastered classical balustrade crown (花瓶柱头女儿墙)
            if pos == 0 or pos == span or pos == span // 2:
                return 3
            return 2

    if face_sw:
        span_u = max(1, u1 - u0)
        for u in range(u0, u1 + 1):
            pos = u - u0
            ph = crest_height(pos, span_u)
            sx, sy0 = proj(ox, oy, u, v1, 0)
            for dz in range(1, ph + 1):
                z = z_roof + dz
                if dz == ph:
                    col = trim_sw
                    em = uplight if (ph >= 3 and abs(pos - span_u // 2) <= 1) else TRANSPARENT
                elif dz == ph - 1 and abs(pos - span_u // 2) <= 1 and ph >= 3:
                    col = accent_col
                    em = TRANSPARENT
                elif profile == 2 and dz == 1 and pos not in (0, span_u, span_u // 2) and pos % 2 == 1:
                    col = accent_col
                    em = TRANSPARENT
                else:
                    col = wall_sw
                    em = TRANSPARENT
                buf.plot(sx, sy0 - z, col, NORM_WALL_SW, em)
    else:
        for u in range(u0, u1 + 1):
            sx, sy = proj(ox, oy, u, v1, z_roof + 1)
            buf.plot(sx, sy, trim_sw, NORM_TOP, TRANSPARENT)

    if face_se:
        span_v = max(1, v1 - v0)
        for v in range(v0, v1 + 1):
            pos = v - v0
            ph = crest_height(pos, span_v)
            sx, sy0 = proj(ox, oy, u1, v, 0)
            for dz in range(1, ph + 1):
                z = z_roof + dz
                if dz == ph:
                    col = trim_se
                    em = uplight if (ph >= 3 and abs(pos - span_v // 2) <= 1) else TRANSPARENT
                elif dz == ph - 1 and abs(pos - span_v // 2) <= 1 and ph >= 3:
                    col = accent_col
                    em = TRANSPARENT
                else:
                    col = wall_se
                    em = TRANSPARENT
                buf.plot(sx, sy0 - z, col, NORM_WALL_SE, em)
    else:
        for v in range(v0, v1 + 1):
            sx, sy = proj(ox, oy, u1, v, z_roof + 1)
            buf.plot(sx, sy, trim_se, NORM_TOP, TRANSPARENT)


def draw_gable_roof(
    buf: TripleBuf,
    ox: int,
    oy: int,
    u0: int,
    v0: int,
    u1: int,
    v1: int,
    z_base: int,
    roof_h: int,
    axis: str,
    tile_lit,
    tile_lit_rib,
    tile_shade,
    tile_shade_rib,
    ridge_col,
    gable_sw,
    gable_se,
    wok_ear: bool = False,
    wok_trim=None,
    wok_fill_sw=None,
    wok_fill_se=None,
) -> None:
    """Gap-free 2-slope pitched tile roof with optional Cantonese wok-ear gables (锅耳墙)."""
    if axis == "u":
        vc = (v0 + v1) * 0.5
        hv = max(1.0, (v1 - v0) * 0.5)
        # Fill SE triangular gable wall at u = u1 first
        for v in range(v0, v1 + 1):
            d = abs(v - vc) / hv
            z_top = z_base + int(round(roof_h * (1.0 - d)))
            sx, sy0 = proj(ox, oy, u1, v, 0)
            for z in range(z_base, z_top + 1):
                buf.plot(sx, sy0 - z, gable_se, NORM_WALL_SE, TRANSPARENT)

        # Draw back-to-front roof surface (increasing u+v)
        for u in range(u0, u1 + 1):
            rib = ((u - u0) % 2 == 0)
            for v in range(v0, v1 + 1):
                d = abs(v - vc) / hv
                z_top = z_base + int(round(roof_h * (1.0 - d)))
                sx, sy0 = proj(ox, oy, u, v, 0)
                if d <= 0.14:
                    col, norm = ridge_col, NORM_TOP
                elif v >= vc:
                    col = tile_lit if rib else tile_lit_rib
                    norm = NORM_ROOF_SW
                else:
                    col = tile_shade if rib else tile_shade_rib
                    norm = NORM_ROOF_NW
                buf.plot(sx, sy0 - z_top, col, norm, TRANSPARENT)
                if z_top > z_base:
                    buf.plot(sx, sy0 - (z_top - 1), col, norm, TRANSPARENT)

        if wok_ear and wok_trim is not None:
            fill_se = wok_fill_se or gable_se
            fill_sw = wok_fill_sw or gable_sw
            # Smooth rounded Cantonese wok-ear crest (锅耳墙: dome/arch top, NOT a sharp spike!)
            for end_u, fill_c, norm_c in ((u0, fill_sw, NORM_WALL_SE), (u1, fill_se, NORM_WALL_SE)):
                for v in range(v0, v1 + 1):
                    d = abs(v - vc) / hv
                    base_roof_z = z_base + int(round(roof_h * (1.0 - d)))
                    if d <= 0.56:
                        dome = int(round(2.4 * math.sqrt(max(0.0, 1.0 - (d / 0.58) ** 2))))
                        z_ear = max(base_roof_z + 1, z_base + roof_h + dome)
                    else:
                        z_ear = base_roof_z + 1
                    sx, sy0 = proj(ox, oy, end_u, v, 0)
                    for z in range(base_roof_z, z_ear + 1):
                        buf.plot(sx, sy0 - z, wok_trim if z == z_ear else fill_c, norm_c, TRANSPARENT)
    else:
        uc = (u0 + u1) * 0.5
        hu = max(1.0, (u1 - u0) * 0.5)
        # Fill SW triangular gable wall at v = v1 first
        for u in range(u0, u1 + 1):
            d = abs(u - uc) / hu
            z_top = z_base + int(round(roof_h * (1.0 - d)))
            sx, sy0 = proj(ox, oy, u, v1, 0)
            for z in range(z_base, z_top + 1):
                buf.plot(sx, sy0 - z, gable_sw, NORM_WALL_SW, TRANSPARENT)

        # Draw back-to-front roof surface
        for u in range(u0, u1 + 1):
            d = abs(u - uc) / hu
            z_top = z_base + int(round(roof_h * (1.0 - d)))
            for v in range(v0, v1 + 1):
                rib = ((v - v0) % 2 == 0)
                sx, sy0 = proj(ox, oy, u, v, 0)
                if d <= 0.14:
                    col, norm = ridge_col, NORM_TOP
                elif u >= uc:
                    col = tile_shade if rib else tile_shade_rib
                    norm = NORM_ROOF_SE
                else:
                    col = tile_lit if rib else tile_lit_rib
                    norm = NORM_ROOF_SW
                buf.plot(sx, sy0 - z_top, col, norm, TRANSPARENT)
                if z_top > z_base:
                    buf.plot(sx, sy0 - (z_top - 1), col, norm, TRANSPARENT)

        if wok_ear and wok_trim is not None:
            fill_sw = wok_fill_sw or gable_sw
            fill_se = wok_fill_se or gable_se
            for end_v, fill_c, norm_c in ((v0, fill_se, NORM_WALL_SW), (v1, fill_sw, NORM_WALL_SW)):
                for u in range(u0, u1 + 1):
                    d = abs(u - uc) / hu
                    base_roof_z = z_base + int(round(roof_h * (1.0 - d)))
                    if d <= 0.56:
                        dome = int(round(2.4 * math.sqrt(max(0.0, 1.0 - (d / 0.58) ** 2))))
                        z_ear = max(base_roof_z + 1, z_base + roof_h + dome)
                    else:
                        z_ear = base_roof_z + 1
                    sx, sy0 = proj(ox, oy, u, end_v, 0)
                    for z in range(base_roof_z, z_ear + 1):
                        buf.plot(sx, sy0 - z, wok_trim if z == z_ear else fill_c, norm_c, TRANSPARENT)


def draw_hip_roof_tiled(
    buf: TripleBuf,
    ox: int,
    oy: int,
    u0: int,
    v0: int,
    u1: int,
    v1: int,
    z_base: int,
    roof_h: int,
    sw_a,
    sw_b,
    se_a,
    se_b,
    ridge_col,
    eave_sw,
    eave_se,
) -> None:
    """Gap-free European terracotta/copper hipped roof with overhanging eaves & tile ribs."""
    uc = (u0 + u1) * 0.5
    vc = (v0 + v1) * 0.5
    hu = max(1.0, (u1 - u0) * 0.5)
    hv = max(1.0, (v1 - v0) * 0.5)

    # Crisp overhanging cornice eave rim at z_base
    for u in range(u0, u1 + 1):
        sx, sy = proj(ox, oy, u, v1, z_base)
        buf.plot(sx, sy, eave_sw, NORM_WALL_SW, TRANSPARENT)
    for v in range(v0, v1 + 1):
        sx, sy = proj(ox, oy, u1, v, z_base)
        buf.plot(sx, sy, eave_se, NORM_WALL_SE, TRANSPARENT)

    for u in range(u0, u1 + 1):
        for v in range(v0, v1 + 1):
            du_n = abs(u - uc) / hu
            dv_n = abs(v - vc) / hv
            d = max(du_n, dv_n)
            z_top = z_base + 1 + int(round(roof_h * (1.0 - d)))
            sx, sy0 = proj(ox, oy, u, v, 0)
            is_ridge = d <= 0.16 or abs(du_n - dv_n) <= 0.08
            if is_ridge and d < 0.88:
                col, norm = ridge_col, NORM_TOP
            elif dv_n >= du_n:
                # Front SW slope (v >= vc) vs back NW slope
                rib = ((u - u0) % 2 == 0)
                if v >= vc:
                    col = sw_a if rib else sw_b
                    norm = NORM_ROOF_SW
                else:
                    col = se_a if rib else se_b
                    norm = NORM_ROOF_NW
            else:
                rib = ((v - v0) % 2 == 0)
                if u >= uc:
                    col = se_a if rib else se_b
                    norm = NORM_ROOF_SE
                else:
                    col = sw_a if rib else sw_b
                    norm = NORM_ROOF_SW
            buf.plot(sx, sy0 - z_top, col, norm, TRANSPARENT)
            if z_top > z_base + 1:
                buf.plot(sx, sy0 - (z_top - 1), col, norm, TRANSPARENT)


def draw_cupola(
    buf: TripleBuf,
    ox: int,
    oy: int,
    cu: int,
    cv: int,
    z_base: int,
    drum_sw,
    drum_se,
    dome_lit,
    dome_mid,
    dome_shade,
    finial_col,
    emit_col=TRANSPARENT,
) -> None:
    """Draw a compact European verdigris-copper cupola turret atop a Shamian villa."""
    r = 2
    # Octagonal/square drum with warm lantern slits
    draw_iso_box(
        buf, ox, oy, cu - r, cv - r, cu + r, cv + r, z_base, z_base + 2,
        lambda ru, zr, u, v, z: (drum_sw, emit_col if (zr == 1 and u == cu) else TRANSPARENT),
        lambda rv, zr, u, v, z: (drum_se, emit_col if (zr == 1 and v == cv) else TRANSPARENT),
        lambda *a: (dome_mid, TRANSPARENT),
    )
    # Domed cap
    cx, cy_base = proj(ox, oy, cu, cv, z_base + 3)
    for dy in range(-3, 2):
        rad = 3 if dy in (0, 1) else (2 if dy == -1 else (1 if dy == -2 else 0))
        for dx in range(-rad, rad + 1):
            px, py = cx + dx, cy_base + dy
            if dx < 0 and dy <= 0:
                col = dome_lit
            elif dx <= 0:
                col = dome_mid
            else:
                col = dome_shade
            norm = pack_normal(dx / 3.5, -dy / 3.5 + 0.35, 0.72)
            buf.plot(px, py, col, norm, TRANSPARENT)
    buf.plot(cx, cy_base - 4, finial_col, NORM_TOP, TRANSPARENT)


def draw_banyan_canopy(
    buf: TripleBuf,
    ox: int,
    oy: int,
    cu: int,
    cv: int,
    z_base: int,
    radius: int,
    C: dict[str, tuple[int, int, int, int]],
    seed: int,
) -> None:
    """Paint a lush Shamian centuries-old banyan tree canopy (百年古榕) with spherical normals."""
    cx, cy = proj(ox, oy, cu, cv, z_base)
    # Short dark trunk + aerial roots
    for ty in range(-2, 1):
        buf.plot(cx, cy + ty, C["timber_dark"], NORM_WALL_SW, TRANSPARENT)
        if radius >= 4:
            buf.plot(cx + 1, cy + ty, C["soil_dark"], NORM_WALL_SE, TRANSPARENT)

    # 3 overlapping foliage lobes for authentic wide banyan crown
    lobes = [
        (0, -radius - 1, radius, max(2, int(radius * 0.78))),
        (-max(2, radius // 2), -radius, max(2, radius - 1), max(2, int(radius * 0.72))),
        (max(2, radius // 2), -radius, max(2, radius - 1), max(2, int(radius * 0.72))),
    ]
    for lx, ly, rx, ry in lobes:
        for dy in range(-ry, ry + 1):
            for dx in range(-rx, rx + 1):
                nx = dx / max(1.0, rx)
                ny = dy / max(1.0, ry)
                dist2 = nx * nx + ny * ny
                jitter = (det_hash(dx + lx + 17, dy + ly + 31, seed) % 100) / 100.0
                if dist2 > 0.96 + (jitter - 0.5) * 0.24:
                    continue
                px, py = cx + lx + dx, cy + ly + dy
                # Directional sunlight from upper-left (SW)
                lit_val = -nx * 0.55 - ny * 0.72 + (jitter - 0.5) * 0.28
                if lit_val > 0.58:
                    col = C["jungle_hi"]
                elif lit_val > 0.22:
                    col = C["jungle_sun"]
                elif lit_val > -0.15:
                    col = C["jungle_mid"]
                elif lit_val > -0.48:
                    col = C["jungle_shade"]
                else:
                    col = C["jungle_deep"]
                nz = math.sqrt(max(0.12, 1.0 - min(0.88, dist2)))
                norm = pack_normal(nx * 0.75, -ny * 0.55 + 0.35, nz)
                buf.plot(px, py, col, norm, TRANSPARENT)


# ==============================================================================
# 5 DISTRICT-AUTHENTIC ARCHITECTURAL PAINTERS
# ==============================================================================

def paint_qilou_arcade(
    buf: TripleBuf,
    ox: int,
    oy: int,
    hu: int,
    hv: int,
    h: int,
    C: dict[str, tuple[int, int, int, int]],
    seed: int,
) -> None:
    """1. Lingnan Qilou Arcade (恩宁路 / 宝华路 / 丛桂路 岭南骑楼群)."""
    variant = seed % 4
    palettes = [
        # (wall_sw, wall_se, trim_sw, trim_se, shutter_sw, shutter_se, roof_c, accent_c)
        (C["paper_cream"], C["plaster_shade"], C["paper_ivory"], C["stone_light"], C["pine_shade"], C["pine_deep"], C["terra_mid"], C["terra_sun"]),
        (C["ochre_light"], C["ochre_mid"], C["paper_ivory"], C["plaster_mid"], C["timber_mid"], C["timber_dark"], C["terra_shade"], C["brick_warm"]),
        (C["canyon_hi"], C["canyon_sun"], C["paper_cream"], C["stone_sun"], C["pine_mid"], C["pine_shade"], C["terra_mid"], C["terra_deep"]),
        (C["plaster_sun"], C["stone_mid"], C["paper_ivory"], C["stone_light"], C["copper_patina"], C["timber_dark"], C["slate_mid"], C["brick_warm"]),
    ]
    w_sw, w_se, tr_sw, tr_se, sh_sw, sh_se, roof_c, accent = palettes[variant]

    # Clamp height to authentic human-scale 3-4 story Enning Rd Qilou proportions
    h = max(14, min(21, int(round(h * 0.85))))
    arcade_h = 5 if h >= 16 else 4
    bay_u = 4 if hu >= 6 else 3
    bay_v = 4 if hv >= 6 else 3

    # Manchurian stained-glass window colors (满洲窗: amber, crimson, emerald, cobalt)
    manchu_day = (C["amber"], C["mayor_crimson"], C["copper_patina"], C["crystal_deep"])
    manchu_emit = (C["emit_gold"], C["mayor_crimson"], C["copper_patina"], C["emit_orange"])

    # 1) Recessed ground-floor Qilou colonnade (骑楼底柱廊) with deep shade & warmly lit shopfronts
    def arcade_inner_sw(ru, zr, u, v, z):
        if zr >= arcade_h - 1:
            return C["soil_deep"], TRANSPARENT  # deep shaded arcade ceiling overhang
        if 1 <= zr <= arcade_h - 3:
            lit = (det_hash(ru // 2, 3, seed) % 100) < 74
            if lit:
                em = C["emit_core"] if zr == 2 else C["emit_gold"]
                return C["amber"], em
        return C["timber_dark"], TRANSPARENT

    def arcade_inner_se(rv, zr, u, v, z):
        if zr >= arcade_h - 1:
            return C["soil_deep"], TRANSPARENT
        if 1 <= zr <= arcade_h - 3:
            lit = (det_hash(rv // 2, 7, seed) % 100) < 64
            if lit:
                return C["timber_warm"], C["emit_orange"]
        return C["soil_dark"], TRANSPARENT

    draw_recessed_colonnade(
        buf, ox, oy, -hu, -hv, hu, hv, 0, arcade_h,
        pier_sw=w_sw, pier_se=w_se, trim_sw=tr_sw, trim_se=tr_se,
        inner_sw_fn=arcade_inner_sw, inner_se_fn=arcade_inner_se,
        bay_w=min(bay_u, bay_v), corner_col=tr_sw,
    )

    # 2) Upper 2-3 stories with pilasters, shutters & colorful Manchurian windows (满洲窗)
    f_step = 4
    narrow_u = (hu * 2) < 9
    narrow_v = (hv * 2) < 9

    def sw_upper(ru, zr, u, v, z):
        if z == h:
            return tr_sw, TRANSPARENT
        if u == -hu or u == hu:
            return tr_sw, TRANSPARENT
        in_flr = zr % f_step
        if in_flr == 0:
            return tr_sw if zr == 0 else w_sw, TRANSPARENT
        # Vertical plaster pilasters separating crisp window bays
        if (not narrow_u) and (ru % bay_u == 0):
            return w_sw, TRANSPARENT
        flr = zr // f_step
        bay = ru // max(2, bay_u)
        pos_in_bay = ru % bay_u
        # Louvered side shutter on wider bays
        if bay_u >= 4 and pos_in_bay == 3:
            return sh_sw, TRANSPARENT
        # Coherent Manchurian stained glass per building/floor (warm amber + crimson + emerald)
        pane_idx = (flr + bay + seed) % 3
        is_lit = (det_hash(bay * 17, flr * 23, seed + 11) % 100) < 58
        if in_flr == f_step - 1:
            col = manchu_day[pane_idx]
            em = manchu_emit[pane_idx] if is_lit else TRANSPARENT
            return col, em
        col = C["window_glass"] if not is_lit else C["amber"]
        em = (C["emit_core"] if (bay + flr) % 3 == 0 else C["emit_gold"]) if is_lit else TRANSPARENT
        return col, em

    def se_upper(rv, zr, u, v, z):
        if z == h:
            return tr_se, TRANSPARENT
        if v == -hv or v == hv:
            return tr_se, TRANSPARENT
        in_flr = zr % f_step
        if in_flr == 0:
            return tr_se if zr == 0 else w_se, TRANSPARENT
        if (not narrow_v) and (rv % bay_v == 0):
            return w_se, TRANSPARENT
        flr = zr // f_step
        bay = rv // max(2, bay_v)
        pos_in_bay = rv % bay_v
        if bay_v >= 4 and pos_in_bay == 3:
            return sh_se, TRANSPARENT
        pane_idx = (flr + bay + seed + 1) % 3
        is_lit = (det_hash(bay * 19, flr * 29, seed + 37) % 100) < 46
        if in_flr == f_step - 1:
            return manchu_day[pane_idx], (manchu_emit[pane_idx] if is_lit else TRANSPARENT)
        return C["steel_dark"], (C["emit_gold"] if is_lit else TRANSPARENT)

    draw_iso_box(
        buf, ox, oy, -hu, -hv, hu, hv, arcade_h + 1, h,
        sw_upper, se_upper,
        lambda ru, rv, u, v, z: (roof_c if (ru + rv) % 2 == 0 else C["terra_shade"], TRANSPARENT),
        corner_col=tr_sw,
        roof_bevel_sw=tr_sw, roof_bevel_se=tr_se,
    )

    # 3) Decorative stepped/curved Lingnan parapet crown (女儿墙 / 山花)
    face_sw = (hu >= hv) or (seed % 3 != 0)
    face_se = (hv >= hu) or (seed % 3 == 0)
    uplight = C["emit_gold"] if (seed % 2 == 0) else TRANSPARENT
    draw_qilou_parapet(
        buf, ox, oy, -hu, -hv, hu, hv, h,
        wall_sw=w_sw, wall_se=w_se, trim_sw=tr_sw, trim_se=tr_se,
        accent_col=accent, profile=(seed // 4) % 3,
        face_sw=face_sw, face_se=face_se, uplight=uplight,
    )


def paint_xiguan_courtyard(
    buf: TripleBuf,
    ox: int,
    oy: int,
    hu: int,
    hv: int,
    h: int,
    C: dict[str, tuple[int, int, int, int]],
    seed: int,
) -> None:
    """2. Xiguan Courtyard & Bamboo-Tube House (永庆坊 / 西关青砖黛瓦大屋与锅耳墙)."""
    variant = seed % 3
    # Authentic blue-grey brick (青砖) + optional warm red-brick accent house
    if variant < 2:
        w_sw, w_sw_b = C["steel_mid"], C["stone_mid"]
        w_se, w_se_b = C["steel_dark"], C["coal_mid"]
        trim_sw, trim_se = C["stone_sun"], C["stone_mid"]
    else:
        # Occasional weathered warm grey-ochre Xiguan brick/plaster house
        w_sw, w_sw_b = C["stone_mid"], C["plaster_shade"]
        w_se, w_se_b = C["slate_dark"], C["steel_dark"]
        trim_sw, trim_se = C["paper_cream"], C["stone_light"]

    wall_h = max(7, min(14, int(round(h * 0.65))))
    roof_h = max(3, min(6, min(hu, hv)))
    axis = "u" if hu >= hv else "v"
    has_wok_ear = (seed % 100) < 62  # ~62% feature signature wok-ear gables (锅耳墙)!

    # Entrance face with dark timber sliding door (趟栊门) + warm courtyard lantern
    door_on_sw = (axis == "u") or (seed % 2 == 0)

    def sw_xiguan(ru, zr, u, v, z):
        # Granite plinth base
        if zr == 0:
            return C["stone_light"], TRANSPARENT
        # Timber sliding door (趟栊门) centered on ground floor
        if door_on_sw and 1 <= zr <= min(4, wall_h - 2) and abs(u) <= 1:
            if zr == min(4, wall_h - 2):
                return C["stone_sun"], TRANSPARENT  # granite lintel
            # Horizontal wooden bars of Tanglong door
            return (C["timber_warm"] if zr % 2 == 1 else C["timber_dark"]), (C["emit_orange"] if (zr == 2 and u == 0) else TRANSPARENT)
        # Warm courtyard lantern beside doorway
        if door_on_sw and zr == min(4, wall_h - 2) and abs(u) == 2 and (seed % 5 != 0):
            return C["mayor_crimson"], C["emit_orange"] if u < 0 else C["emit_gold"]
        # Upper-floor Manchurian wooden lattice window
        if wall_h >= 9 and (wall_h - 3 <= zr <= wall_h - 2) and u > -hu + 1 and u < hu - 1 and (ru % 3 != 0):
            lit = (det_hash(u, zr, seed + 13) % 100) < 48
            em = (C["emit_gold"] if (u + seed) % 2 == 0 else C["copper_patina"]) if lit else TRANSPARENT
            return (C["amber"] if lit else C["timber_dark"]), em
        # Subtle horizontal blue-brick courses
        return (w_sw if zr % 2 == 0 else w_sw_b), TRANSPARENT

    def se_xiguan(rv, zr, u, v, z):
        if zr == 0:
            return C["stone_shade"], TRANSPARENT
        if (not door_on_sw) and 1 <= zr <= min(4, wall_h - 2) and abs(v) <= 1:
            if zr == min(4, wall_h - 2):
                return C["stone_mid"], TRANSPARENT
            return (C["timber_mid"] if zr % 2 == 1 else C["soil_dark"]), (C["emit_orange"] if (zr == 2 and v == 0) else TRANSPARENT)
        if (not door_on_sw) and zr == min(4, wall_h - 2) and abs(v) == 2 and (seed % 5 != 0):
            return C["mayor_crimson"], C["emit_orange"]
        if wall_h >= 9 and (wall_h - 3 <= zr <= wall_h - 2) and v > -hv + 1 and v < hv - 1 and (rv % 3 != 0):
            lit = (det_hash(v, zr, seed + 29) % 100) < 38
            return (C["timber_warm"] if lit else C["coal_mid"]), (C["emit_gold"] if lit else TRANSPARENT)
        return (w_se if zr % 2 == 0 else w_se_b), TRANSPARENT

    draw_iso_box(
        buf, ox, oy, -hu, -hv, hu, hv, 0, wall_h,
        sw_xiguan, se_xiguan,
        top_fn=None,
        corner_col=trim_sw,
    )

    # Dark slate-grey pitched small-tile roof (小青瓦坡顶) + signature Wok-Ear Gables (锅耳墙)
    draw_gable_roof(
        buf, ox, oy, -hu, -hv, hu, hv, wall_h, roof_h, axis,
        tile_lit=C["steel_dark"], tile_lit_rib=C["coal_mid"],
        tile_shade=C["coal_mid"], tile_shade_rib=C["coal_deep"],
        ridge_col=C["steel_light"],
        gable_sw=w_sw, gable_se=w_se,
        wok_ear=has_wok_ear,
        wok_trim=C["paper_cream"],
        wok_fill_sw=C["steel_mid"],
        wok_fill_se=C["steel_dark"],
    )


def paint_shamian_verandah(
    buf: TripleBuf,
    ox: int,
    oy: int,
    hu: int,
    hv: int,
    h: int,
    C: dict[str, tuple[int, int, int, int]],
    seed: int,
) -> None:
    """3. Shamian Island European Verandah Villa + Ancient Banyan (沙面欧陆券廊洋房 + 百年古榕)."""
    variant = seed % 4
    # 4 authentic Shamian concession palettes: cream plaster, red brick + cream quoins, ochre colonial, ivory + verdigris
    palettes = [
        # (wall_sw, wall_se, trim_sw, trim_se, bal_col, roof_sw_a, roof_sw_b, roof_se_a, roof_se_b, ridge, shutter, cupola_lit, cupola_mid, cupola_sh)
        (C["paper_ivory"], C["plaster_mid"], C["paper_ivory"], C["stone_sun"], C["paper_cream"],
         C["terra_sun"], C["terra_mid"], C["terra_shade"], C["terra_deep"], C["canyon_hi"], C["pine_shade"],
         C["jungle_sun"], C["copper_patina"], C["jungle_shade"]),
        (C["brick_warm"], C["terra_shade"], C["paper_cream"], C["stone_sun"], C["paper_ivory"],
         C["terra_mid"], C["terra_shade"], C["terra_deep"], C["canyon_deep"], C["canyon_sun"], C["pine_deep"],
         C["jungle_sun"], C["copper_patina"], C["jungle_shade"]),
        (C["ochre_light"], C["ochre_mid"], C["paper_ivory"], C["plaster_sun"], C["paper_cream"],
         C["terra_sun"], C["terra_mid"], C["terra_shade"], C["terra_deep"], C["canyon_hi"], C["pine_shade"],
         C["copper_hi"], C["copper_mid"], C["canyon_shade"]),
        (C["paper_cream"], C["stone_light"], C["paper_ivory"], C["stone_crown"], C["ink_sepia"],
         C["copper_patina"], C["jungle_mid"], C["jungle_shade"], C["jungle_deep"], C["jungle_sun"], C["timber_mid"],
         C["jungle_hi"], C["copper_patina"], C["jungle_shade"]),
    ]
    (
        w_sw, w_se, tr_sw, tr_se, bal_col,
        r_sw_a, r_sw_b, r_se_a, r_se_b, r_ridge, shutter,
        cup_lit, cup_mid, cup_sh,
    ) = palettes[variant]

    # Stately 2-3 story European proportions
    wall_h = max(10, min(22, int(round(h * 0.72))))
    roof_h = max(4, min(7, min(hu, hv)))
    floors = 3 if wall_h >= 17 else 2
    flr_h = max(4, wall_h // floors)
    bay_w = 4 if min(hu, hv) >= 5 else 3

    # Draw continuous arched verandah colonnades on EVERY floor!
    z_cur = 0
    for f in range(floors):
        z_next = wall_h if f == floors - 1 else min(wall_h - 3, z_cur + flr_h)
        is_upper = f > 0

        def make_inner_sw(flr_idx: int):
            def _fn(ru, zr, u, v, z):
                span = max(1, (z_next - z_cur))
                if zr >= span - 1:
                    return C["soil_dark"], TRANSPARENT  # deep verandah arch shadow!
                if 1 <= zr <= span - 2:
                    # Wooden louvered shutter + warm glowing verandah door
                    if ru % bay_w == 1:
                        return shutter, TRANSPARENT
                    lit = (det_hash(ru // max(2, bay_w), flr_idx * 17 + 3, seed) % 100) < (66 if flr_idx == 0 else 54)
                    if lit:
                        return C["amber"], (C["emit_core"] if (flr_idx == 0 and zr == 2) else C["emit_gold"])
                    return C["window_glass"], TRANSPARENT
                return C["plaster_shade"], TRANSPARENT
            return _fn

        def make_inner_se(flr_idx: int):
            def _fn(rv, zr, u, v, z):
                span = max(1, (z_next - z_cur))
                if zr >= span - 1:
                    return C["soil_deep"], TRANSPARENT
                if 1 <= zr <= span - 2:
                    if rv % bay_w == 1:
                        return C["pine_deep"], TRANSPARENT
                    lit = (det_hash(rv // max(2, bay_w), flr_idx * 19 + 9, seed) % 100) < (56 if flr_idx == 0 else 44)
                    if lit:
                        return C["timber_warm"], C["emit_gold"]
                    return C["steel_dark"], TRANSPARENT
                return C["slate_dark"], TRANSPARENT
            return _fn

        draw_recessed_colonnade(
            buf, ox, oy, -hu, -hv, hu, hv, z_cur, z_next,
            pier_sw=w_sw, pier_se=w_se, trim_sw=tr_sw, trim_se=tr_se,
            inner_sw_fn=make_inner_sw(f), inner_se_fn=make_inner_se(f),
            bay_w=bay_w,
            balustrade_col=bal_col if is_upper else None,
            corner_col=tr_sw,
        )
        z_cur = z_next + 1
        if z_cur >= wall_h:
            break

    # Terracotta or verdigris-copper hipped roof
    draw_hip_roof_tiled(
        buf, ox, oy, -hu, -hv, hu, hv, wall_h, roof_h,
        sw_a=r_sw_a, sw_b=r_sw_b, se_a=r_se_a, se_b=r_se_b,
        ridge_col=r_ridge, eave_sw=tr_sw, eave_se=tr_se,
    )

    # Verdigris-copper cupola or European brick chimneys on distinguished villas
    if hu >= 5 and hv >= 5 and (seed % 5 in (0, 2)):
        draw_cupola(
            buf, ox, oy, 0, 0, wall_h + roof_h - 1,
            drum_sw=tr_sw, drum_se=tr_se,
            dome_lit=cup_lit, dome_mid=cup_mid, dome_shade=cup_sh,
            finial_col=C["paper_ivory"], emit_col=C["emit_gold"],
        )
    elif hu >= 4 and hv >= 4:
        # Twin European chimneys or small attic dormer
        cu = max(-hu + 2, -2)
        cv = max(-hv + 2, -1)
        draw_iso_box(
            buf, ox, oy, cu, cv, cu + 1, cv + 1, wall_h + roof_h - 2, wall_h + roof_h + 1,
            lambda *a: (C["brick_warm"], TRANSPARENT),
            lambda *a: (C["terra_shade"], TRANSPARENT),
            lambda *a: (C["stone_crown"], TRANSPARENT),
        )

    # Interwoven centuries-old Shamian banyan canopy (百年古榕) hugging courtyard edge!
    if (seed % 100) < 70:
        b_rad = 5 if min(hu, hv) >= 6 else 4
        # Nest tightly against front-left or front-right courtyard corner (stays within parcel margin)
        if seed % 2 == 0:
            draw_banyan_canopy(buf, ox, oy, -hu + 1, hv + 1, 0, b_rad, C, seed + 71)
        else:
            draw_banyan_canopy(buf, ox, oy, hu + 1, -hv + 1, 0, b_rad, C, seed + 97)


def paint_huangsha_mixed(
    buf: TripleBuf,
    ox: int,
    oy: int,
    hu: int,
    hv: int,
    h: int,
    C: dict[str, tuple[int, int, int, int]],
    seed: int,
    near_river: bool,
) -> None:
    """4. Huangsha Mixed Old-Canton Shophouses & Red-Brick Port Warehouses."""
    # Larger low/mid footprints -> historic red-brick former port warehouse!
    is_warehouse = (max(hu, hv) >= 7 and h <= 22) or (seed % 4 == 0 and h <= 20)

    if is_warehouse:
        wall_h = max(9, min(17, int(round(h * 0.72))))
        roof_h = max(3, min(6, min(hu, hv) - 1))
        axis = "u" if hu >= hv else "v"

        def sw_wh(ru, zr, u, v, z):
            if zr == 0:
                return C["stone_mid"], TRANSPARENT
            if u == -hu or u == hu or (ru % 4 == 0):
                # Brick buttress pilasters
                return C["terra_mid"], TRANSPARENT
            if wall_h - 4 <= zr <= wall_h - 2:
                # Industrial arched clerestory windows
                lit = (det_hash(ru // 4, 5, seed) % 100) < (64 if near_river else 42)
                return (C["amber"] if lit else C["window_glass"]), (C["emit_gold"] if lit else TRANSPARENT)
            return (C["brick_warm"] if zr % 2 == 0 else C["canyon_shade"]), TRANSPARENT

        def se_wh(rv, zr, u, v, z):
            if zr == 0:
                return C["stone_shade"], TRANSPARENT
            if v == -hv or v == hv or (rv % 4 == 0):
                return C["terra_shade"], TRANSPARENT
            if wall_h - 4 <= zr <= wall_h - 2:
                lit = (det_hash(rv // 4, 9, seed) % 100) < (52 if near_river else 34)
                return (C["timber_warm"] if lit else C["steel_dark"]), (C["emit_orange"] if lit else TRANSPARENT)
            return (C["terra_shade"] if zr % 2 == 0 else C["canyon_deep"]), TRANSPARENT

        draw_iso_box(
            buf, ox, oy, -hu, -hv, hu, hv, 0, wall_h,
            sw_wh, se_wh, top_fn=None, corner_col=C["canyon_sun"],
        )
        draw_gable_roof(
            buf, ox, oy, -hu, -hv, hu, hv, wall_h, roof_h, axis,
            tile_lit=C["terra_sun"], tile_lit_rib=C["terra_mid"],
            tile_shade=C["terra_shade"], tile_shade_rib=C["terra_deep"],
            ridge_col=C["canyon_hi"],
            gable_sw=C["brick_warm"], gable_se=C["terra_shade"],
        )
        return

    # Otherwise: Old Canton 4-6F shophouse / lively Huangsha waterfront restaurant-flat
    variant = seed % 4
    palettes = [
        (C["plaster_sun"], C["plaster_shade"], C["terra_mid"], C["paper_cream"]),
        (C["canyon_hi"], C["canyon_mid"], C["brick_warm"], C["stone_crown"]),
        (C["paper_cream"], C["stone_mid"], C["ochre_mid"], C["paper_ivory"]),
        (C["stone_sun"], C["stone_shade"], C["awning_red"], C["paper_cream"]),
    ]
    w_sw, w_se, accent, roof_c = palettes[variant]
    h = max(13, min(36, h))
    f_step = 4 if h >= 20 else 3
    b_step = 4 if hu >= 6 else 3
    narrow_u = (hu * 2) < 10
    narrow_v = (hv * 2) < 10

    def sw_hs(ru, zr, u, v, z):
        # Lively Huangsha seafood-restaurant / market ground floor with warm awning & glow!
        if z <= 3 and u > -hu and u < hu:
            if z == 3:
                return (C["awning_red"] if (near_river or variant % 2 == 0) else accent), (C["emit_orange"] if near_river else TRANSPARENT)
            if z in (1, 2):
                lit_shop = (det_hash(ru // 2, 1, seed) % 100) < (82 if near_river else 62)
                if lit_shop:
                    return C["amber"], (C["emit_core"] if z == 2 else C["emit_gold"])
                return C["window_glass"], TRANSPARENT
        if zr == h:
            return accent, TRANSPARENT
        if u == -hu or u == hu:
            return w_sw, TRANSPARENT
        in_flr = zr % f_step
        if in_flr == 0 or (f_step == 4 and in_flr == 3):
            return w_sw, TRANSPARENT
        if (not narrow_u) and (ru % b_step == 0):
            return w_sw, TRANSPARENT
        flr, bay = zr // f_step, ru // max(3, b_step)
        hv_ = det_hash(bay * 19, flr * 23, seed) % 100
        if hv_ < (42 if near_river else 34):
            em = C["emit_core"] if hv_ < 14 else (C["emit_gold"] if hv_ < 30 else C["emit_orange"])
            return C["window_glass"], em
        return C["window_glass"], TRANSPARENT

    def se_hs(rv, zr, u, v, z):
        if z <= 3 and v > -hv and v < hv:
            if z == 3:
                return C["terra_shade"], TRANSPARENT
            if z in (1, 2):
                lit_shop = (det_hash(rv // 2, 3, seed) % 100) < (70 if near_river else 50)
                return (C["timber_warm"] if lit_shop else C["steel_dark"]), (C["emit_orange"] if lit_shop else TRANSPARENT)
        if zr == h:
            return C["terra_shade"], TRANSPARENT
        if v == -hv or v == hv:
            return w_se, TRANSPARENT
        in_flr = zr % f_step
        if in_flr == 0 or (f_step == 4 and in_flr == 3):
            return w_se, TRANSPARENT
        if (not narrow_v) and (rv % b_step == 0):
            return w_se, TRANSPARENT
        flr, bay = zr // f_step, rv // max(3, b_step)
        hv_ = det_hash(bay * 13, flr * 17, seed + 31) % 100
        if hv_ < 28:
            em = C["emit_gold"] if hv_ < 18 else C["emit_orange"]
            return C["steel_dark"], em
        return C["steel_dark"], TRANSPARENT

    draw_iso_box(
        buf, ox, oy, -hu, -hv, hu, hv, 0, h,
        sw_hs, se_hs,
        lambda *a: (roof_c, TRANSPARENT),
        corner_col=C["paper_cream"],
        roof_bevel_sw=C["paper_ivory"], roof_bevel_se=C["stone_mid"],
    )
    draw_parapet(buf, ox, oy, -hu, -hv, hu, hv, h, w_sw, w_se, C["paper_ivory"], accent)
    if hu >= 4 and hv >= 4:
        pu, pv = max(2, hu // 2 - 1), max(2, hv // 2 - 1)
        draw_iso_box(
            buf, ox, oy, -pu, -pv, pu, pv, h + 1, h + 3,
            lambda *a: (w_sw, TRANSPARENT),
            lambda *a: (w_se, TRANSPARENT),
            lambda *a: (C["stone_crown"], TRANSPARENT),
        )


def paint_baietan_modern(
    buf: TripleBuf,
    ox: int,
    oy: int,
    hu: int,
    hv: int,
    h: int,
    C: dict[str, tuple[int, int, int, int]],
    seed: int,
    near_river: bool,
) -> None:
    """5. Fangcun Baietan Modern Waterfront Residential/Office Towers (鹅潭1号 / 白鹅潭悦府)."""
    variant = seed % 4
    palettes = [
        # (stone_sw, stone_se, glass_sw, glass_sw_hi, glass_se, roof_c)
        (C["paper_ivory"], C["stone_mid"], C["glass_tint"], C["crystal_mid"], C["window_glass"], C["stone_crown"]),
        (C["paper_cream"], C["stone_shade"], C["crystal_mid"], C["crystal_hi"], C["glass_tint"], C["paper_ivory"]),
        (C["stone_sun"], C["steel_mid"], C["glass_tint"], C["crystal_mid"], C["steel_dark"], C["paper_cream"]),
        (C["paper_ivory"], C["steel_mid"], C["window_glass"], C["glass_tint"], C["steel_dark"], C["stone_crown"]),
    ]
    st_sw, st_se, g_sw, g_sw_hi, g_se, roof_c = palettes[variant]
    h = max(16, min(66, h))
    f_step = 4
    m_step = 6 if hu >= 6 else 4
    narrow_u = (hu * 2) < 12
    narrow_v = (hv * 2) < 12
    ch = 1 if (hu >= 6 and hv >= 6 and seed % 2 == 0) else 0

    # Terraced upper massing for taller riverside towers
    has_terrace = (h >= 30 and hu >= 5 and hv >= 5)
    base_h = int(round(h * 0.68)) if has_terrace else h
    crown_emit = C["emit_gold"] if (near_river and h >= 36 and seed % 2 == 0) else (C["crystal_hi"] if h >= 44 else TRANSPARENT)

    def make_sw_modern(u_half: int, z_off: int):
        def _fn(ru, zr, u, v, z):
            if z <= 3:
                # Double-height warm waterfront lobby
                lit_lob = (z in (1, 2) and u > -u_half + 1 and u < u_half - 1 and ru % 3 != 0)
                return (C["window_glass"] if lit_lob else C["steel_dark"]), (C["emit_gold"] if lit_lob else TRANSPARENT)
            if u == -u_half + ch or u == u_half - ch:
                return st_sw, TRANSPARENT
            in_flr = (zr + z_off) % f_step
            # Crisp horizontal ivory terrace banding
            if in_flr == 0:
                return st_sw, TRANSPARENT
            if (not narrow_u) and (ru % m_step == 0):
                return C["steel_light"], TRANSPARENT
            flr = (zr + z_off) // f_step
            seg = ru // max(3, m_step)
            band_lit = (det_hash(flr * 19, 5, seed) % 100) < 42
            seg_lit = band_lit and ((det_hash(seg * 13, flr * 17, seed + 7) % 100) < 58)
            em = TRANSPARENT
            if seg_lit and in_flr in (1, 2):
                # Restrained warm residential gold + crisp modern cool office light
                em = C["emit_core"] if (flr + seed) % 3 == 0 else (C["crystal_hi"] if (flr + seg) % 4 == 0 else C["emit_gold"])
            col = g_sw_hi if ((ru + z) % 16 < 3) else g_sw
            return col, em
        return _fn

    def make_se_modern(v_half: int, z_off: int):
        def _fn(rv, zr, u, v, z):
            if z <= 3:
                return C["coal_mid"], TRANSPARENT
            if v == -v_half + ch or v == v_half - ch:
                return st_se, TRANSPARENT
            in_flr = (zr + z_off) % f_step
            if in_flr == 0:
                return st_se, TRANSPARENT
            if (not narrow_v) and (rv % m_step == 0):
                return C["steel_mid"], TRANSPARENT
            flr = (zr + z_off) // f_step
            seg = rv // max(3, m_step)
            band_lit = (det_hash(flr * 23, 11, seed) % 100) < 34
            seg_lit = band_lit and ((det_hash(seg * 11, flr * 19, seed + 29) % 100) < 52)
            em = TRANSPARENT
            if seg_lit and in_flr in (1, 2):
                em = C["emit_gold"] if (flr + seed) % 2 == 0 else C["crystal_hi"]
            return g_se, em
        return _fn

    # Base tower body
    def top_base(ru, rv, u, v, z):
        if has_terrace and (abs(u) >= hu - 1 or abs(v) >= hv - 1):
            # Subtle sky-terrace greenery strip on setback ledge!
            return (C["pine_sun"] if (u + v) % 2 == 0 else C["grass_mid"]), TRANSPARENT
        return roof_c, TRANSPARENT

    draw_iso_box(
        buf, ox, oy, -hu, -hv, hu, hv, 0, base_h,
        make_sw_modern(hu, 0), make_se_modern(hv, 0),
        top_base,
        chamfer=ch, corner_col=C["paper_ivory"],
        roof_bevel_sw=C["paper_ivory"], roof_bevel_se=C["stone_light"],
    )

    if has_terrace:
        tu, tv = max(3, hu - 2), max(3, hv - 2)
        draw_iso_box(
            buf, ox, oy, -tu, -tv, tu, tv, base_h, h,
            make_sw_modern(tu, base_h), make_se_modern(tv, base_h),
            lambda ru, rv, u, v, z: (C["steel_light"] if abs(u) <= 1 and abs(v) <= 1 else roof_c, TRANSPARENT),
            chamfer=ch if (tu >= 5 and tv >= 5) else 0,
            corner_col=C["paper_ivory"],
            roof_bevel_sw=C["paper_ivory"], roof_bevel_se=C["steel_light"],
        )
        draw_parapet(
            buf, ox, oy, -tu, -tv, tu, tv, h,
            st_sw, st_se, C["paper_ivory"], C["steel_light"],
            emit_top=crown_emit, chamfer=ch if (tu >= 5 and tv >= 5) else 0,
        )
    else:
        draw_parapet(
            buf, ox, oy, -hu, -hv, hu, hv, h,
            st_sw, st_se, C["paper_ivory"], C["steel_light"],
            emit_top=crown_emit, chamfer=ch,
        )


def resolve_typology(b: dict) -> str:
    raw = (
        b.get("typology")
        or b.get("districtStyle")
        or b.get("style")
        or b.get("district")
        or "huangsha_mixed"
    )
    key = str(raw).strip().lower()
    if key in TYPOLOGY_ALIASES:
        return TYPOLOGY_ALIASES[key]
    for k, v in TYPOLOGY_ALIASES.items():
        if k in key:
            return v
    return "huangsha_mixed"


def render_context_building(
    b: dict,
    C: dict[str, tuple[int, int, int, int]],
    near_river: bool,
) -> tuple[TripleBuf, int, int, str]:
    """Render one real OSM building using its district-authentic Guangzhou typology."""
    bid = str(b.get("id", "bldg"))
    seed = seed_from_id(bid)
    typ = resolve_typology(b)

    hu = max(3, min(18, int(round(float(b.get("du", 5))))))
    hv = max(3, min(18, int(round(float(b.get("dv", 5))))))
    h = max(8, min(68, int(round(float(b.get("hPx", 16))))))

    # Extra headroom for wok-ear gables, hipped roofs + cupolas, parapets & Shamian banyans
    pad_xy = 9 if typ == "shamian_verandah" else 6
    span_x = hu + hv + pad_xy
    span_y_down = (hu + hv) // 2 + (8 if typ == "shamian_verandah" else 4)
    span_y_up = (hu + hv) // 2 + h + 22
    lw = span_x * 2 + 1
    lh = span_y_up + span_y_down + 1
    ox = span_x
    oy = span_y_up

    buf = TripleBuf(lw, lh)

    if typ == "qilou_arcade":
        paint_qilou_arcade(buf, ox, oy, hu, hv, h, C, seed)
    elif typ == "xiguan_courtyard":
        paint_xiguan_courtyard(buf, ox, oy, hu, hv, h, C, seed)
    elif typ == "shamian_verandah":
        paint_shamian_verandah(buf, ox, oy, hu, hv, h, C, seed)
    elif typ == "baietan_modern":
        paint_baietan_modern(buf, ox, oy, hu, hv, h, C, seed, near_river=near_river)
    else:
        paint_huangsha_mixed(buf, ox, oy, hu, hv, h, C, seed, near_river=near_river)

    buf.add_outline_and_finalize(C["ink"], C["ink_deep"])
    return buf, ox, oy, typ


# ==============================================================================
# SPATIAL SAFETY FILTERS, BAND SLICING & VALIDATION
# ==============================================================================

def point_in_poly(x: float, y: float, poly: list[list[float]]) -> bool:
    inside = False
    n = len(poly)
    if n < 3:
        return False
    j = n - 1
    for i in range(n):
        xi, yi = float(poly[i][0]), float(poly[i][1])
        xj, yj = float(poly[j][0]), float(poly[j][1])
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def collect_hero_exclusions(osm: dict) -> tuple[set[str], list[dict]]:
    """Gather explicit blocked IDs and spatial footprint/radius exclusions from heroLandmarks."""
    blocked_ids: set[str] = set()
    exclusions: list[dict] = []
    heroes = list(osm.get("heroLandmarks") or osm.get("landmarks") or [])
    heroes.extend(osm.get("flankLandmarks") or [])

    for h in heroes:
        for bid in h.get("blockedContextIds") or []:
            blocked_ids.add(str(bid))
        poly = h.get("footprint") or h.get("footprintWorld") or h.get("polygon")
        world = h.get("world") or h.get("osmCenter")
        if world is None and "worldX" in h and "worldY" in h:
            world = [h["worldX"], h["worldY"]]
        rad = h.get("excludeRadius") or h.get("clearRadius")
        if rad is None and str(h.get("id", "")).endswith("_tunnel_portal"):
            rad = h.get("exclRadiusPx")
        exclusions.append({
            "id": h.get("id", ""),
            "poly": poly if isinstance(poly, list) and len(poly) >= 3 else None,
            "cx": float(world[0]) if world else None,
            "cy": float(world[1]) if world else None,
            "radius": float(rad) if rad is not None else None,
        })
    return blocked_ids, exclusions


def building_hits_hero(b: dict, blocked_ids: set[str], exclusions: list[dict]) -> bool:
    bid = str(b.get("id", ""))
    if bid in blocked_ids:
        return True
    cx, cy = float(b["cx"]), float(b["cy"])
    for ex in exclusions:
        if ex["poly"] is not None and point_in_poly(cx, cy, ex["poly"]):
            return True
        if ex["cx"] is not None and ex["radius"] is not None and ex["radius"] > 0:
            if math.hypot(cx - ex["cx"], cy - ex["cy"]) < ex["radius"]:
                return True
    return False


def check_plate_clearance(
    b: dict,
    origin_x: int,
    origin_y: int,
    cw: int,
    ch: int,
    clip_px,
    river_px,
) -> dict | None:
    """Verify building stands cleanly inside land_clip and outside water_mask.
    Checks full isometric base perimeter + 2.5px outline/garden margin; shrinks du/dv gently if needed.
    """
    wx, wy = float(b["cx"]), float(b["cy"])
    can_x = int(round(wx - origin_x))
    can_y = int(round(wy - origin_y))
    if not (2 <= can_x < cw - 2 and 2 <= can_y < ch - 2):
        return None
    if clip_px is None or river_px is None:
        return b

    if clip_px[can_x, can_y][3] == 0 or river_px[can_x, can_y][3] > 0:
        return None

    du = float(b.get("du", 5))
    dv = float(b.get("dv", 5))
    margin = 2.5

    def dry_point(kx: float, ky: float) -> bool:
        px = int(round(kx - origin_x))
        py = int(round(ky - origin_y))
        if not (0 <= px < cw and 0 <= py < ch):
            return False
        return clip_px[px, py][3] > 0 and river_px[px, py][3] == 0

    for shrink in (1.0, 0.78, 0.60):
        sdu = max(3.0, du * shrink)
        sdv = max(3.0, dv * shrink)
        cdu = sdu + margin
        cdv = sdv + margin
        corners = [
            (wx + (-cdu + cdv), wy + 0.5 * (-cdu - cdv)),
            (wx + (cdu + cdv), wy + 0.5 * (cdu - cdv)),
            (wx + (cdu - cdv), wy + 0.5 * (cdu + cdv)),
            (wx + (-cdu - cdv), wy + 0.5 * (-cdu + cdv)),
        ]
        ok = True
        for i in range(4):
            x0, y0 = corners[i]
            x1, y1 = corners[(i + 1) % 4]
            for s in range(5):
                t = s * 0.25
                if not dry_point(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t):
                    ok = False
                    break
            if not ok:
                break
        if ok:
            if shrink == 1.0:
                return b
            out = dict(b)
            out["du"] = round(sdu, 1)
            out["dv"] = round(sdv, 1)
            return out
    return None


def sprite_base_is_dry(
    buf: TripleBuf,
    x0: int,
    y0: int,
    cw: int,
    ch: int,
    clip_px,
    river_px,
) -> bool:
    """Exact pixel-level audit: EVERY bottom-most opaque pixel per column must sit on dry land."""
    if clip_px is None or river_px is None:
        return True
    bw, bh = buf.w, buf.h
    day = buf.day
    for x in range(bw):
        for y in range(bh - 1, -1, -1):
            if day[(y * bw + x) * 4 + 3] > 128:
                px, py = x0 + x, y0 + y
                if not (0 <= px < cw and 0 <= py < ch):
                    return False
                if clip_px[px, py][3] == 0 or river_px[px, py][3] > 0:
                    return False
                break
    return True


def is_near_water(can_x: int, can_y: int, cw: int, ch: int, river_px) -> bool:
    """Return True if water lies within ~150px south (larger screen Y) of this building."""
    if river_px is None:
        return -120 <= can_y - ch // 2 <= 260
    for dy in range(6, 156, 10):
        py = can_y + dy
        if py >= ch:
            break
        if river_px[can_x, py][3] > 0:
            return True
    return False


def build_hero_aligned_bands(buildings: list[dict], hero_landmarks: list[dict]) -> list[list[dict]]:
    """Partition buildings into narrow depth-sorted sortY bands cleanly split at hero sortY cuts."""
    sorted_b = sorted(buildings, key=lambda b: (float(b["cy"]), float(b["cx"])))
    if not sorted_b:
        return []

    min_y = float(sorted_b[0]["cy"])
    max_y = float(sorted_b[-1]["cy"])

    raw_cuts: list[float] = []
    for h in hero_landmarks:
        sy = h.get("sortY")
        if sy is None:
            w = h.get("world")
            if isinstance(w, list) and len(w) >= 2:
                sy = w[1]
            elif "worldY" in h:
                sy = h["worldY"]
        if sy is not None:
            raw_cuts.append(float(sy))
    raw_cuts.sort()

    cuts: list[float] = []
    for y in raw_cuts:
        if y <= min_y + 2.0 or y >= max_y - 2.0:
            continue
        if not cuts or (y - cuts[-1]) >= 8.0:
            cuts.append(y)

    edges = [min_y - 1.0] + cuts + [max_y + 1.0]
    refined_edges = [edges[0]]
    for i in range(len(edges) - 1):
        a, b = edges[i], edges[i + 1]
        span = b - a
        if span > 28.0:
            parts = max(2, int(math.ceil(span / 22.0)))
            for k in range(1, parts):
                refined_edges.append(a + span * (k / parts))
        refined_edges.append(b)

    bands: list[list[dict]] = []
    idx = 0
    n = len(sorted_b)
    for i in range(len(refined_edges) - 1):
        hi = refined_edges[i + 1]
        grp: list[dict] = []
        while idx < n and float(sorted_b[idx]["cy"]) < hi:
            grp.append(sorted_b[idx])
            idx += 1
        if grp:
            bands.append(grp)
    if idx < n:
        bands.append(sorted_b[idx:])
    return bands


def validate_band(
    day_img: Image.Image,
    norm_img: Image.Image,
    emit_img: Image.Image,
    pal_set: set[tuple[int, int, int]],
    label: str,
) -> None:
    if day_img.size != norm_img.size or day_img.size != emit_img.size:
        raise ValueError(f"{label}: sheet size mismatch")
    da = day_img.getchannel("A").tobytes()
    na = norm_img.getchannel("A").tobytes()
    ea = emit_img.getchannel("A").tobytes()
    if da != na:
        raise ValueError(f"{label}: day/normal alpha mismatch")
    if any(a not in (0, 255) for a in da) or any(a not in (0, 255) for a in ea):
        raise ValueError(f"{label}: partial alpha detected")
    if any(ea[i] > 0 and da[i] == 0 for i in range(len(da))):
        raise ValueError(f"{label}: emit pixel outside opaque day silhouette")
    bad_d = sum(1 for r, g, b, a in day_img.getdata() if a > 0 and (r, g, b) not in pal_set)
    bad_e = sum(1 for r, g, b, a in emit_img.getdata() if a > 0 and (r, g, b) not in pal_set)
    bad_n = sum(1 for r, g, b, a in norm_img.getdata() if a > 0 and b < 128)
    pure_black = sum(1 for r, g, b, a in day_img.getdata() if a > 0 and (r, g, b) == (0, 0, 0))
    if bad_d or bad_e or bad_n or pure_black:
        raise ValueError(
            f"{label}: palette/normal violation (day={bad_d}, emit={bad_e}, norm={bad_n}, black={pure_black})"
        )


def run_self_test(out_dir: Path) -> int:
    """Render a 3x zoomed day + night typology showcase contact sheet for visual verification."""
    C, pal_set = load_palette(GPL_PATH)
    samples = [
        ("qilou_arcade", [
            {"id": "q1", "du": 7, "dv": 5, "hPx": 20, "style": "qilou_arcade"},
            {"id": "q2", "du": 6, "dv": 6, "hPx": 18, "style": "qilou_arcade"},
            {"id": "q3", "du": 8, "dv": 5, "hPx": 22, "style": "qilou_arcade"},
            {"id": "q4", "du": 5, "dv": 7, "hPx": 17, "style": "qilou_arcade"},
        ]),
        ("xiguan_courtyard", [
            {"id": "x1", "du": 6, "dv": 5, "hPx": 14, "style": "xiguan_courtyard"},
            {"id": "x2", "du": 5, "dv": 7, "hPx": 15, "style": "xiguan_courtyard"},
            {"id": "x3", "du": 7, "dv": 6, "hPx": 16, "style": "xiguan_courtyard"},
            {"id": "x4", "du": 4, "dv": 6, "hPx": 12, "style": "xiguan_courtyard"},
        ]),
        ("shamian_verandah", [
            {"id": "s1", "du": 8, "dv": 6, "hPx": 22, "style": "shamian_verandah"},
            {"id": "s2", "du": 7, "dv": 7, "hPx": 24, "style": "shamian_verandah"},
            {"id": "s3", "du": 6, "dv": 8, "hPx": 20, "style": "shamian_verandah"},
            {"id": "s4", "du": 9, "dv": 6, "hPx": 26, "style": "shamian_verandah"},
        ]),
        ("huangsha_mixed", [
            {"id": "h1", "du": 8, "dv": 6, "hPx": 16, "style": "huangsha_mixed"},
            {"id": "h2", "du": 6, "dv": 6, "hPx": 24, "style": "huangsha_mixed"},
            {"id": "h3", "du": 7, "dv": 5, "hPx": 20, "style": "huangsha_mixed"},
            {"id": "h4", "du": 6, "dv": 7, "hPx": 28, "style": "huangsha_mixed"},
        ]),
        ("baietan_modern", [
            {"id": "m1", "du": 8, "dv": 7, "hPx": 46, "style": "baietan_modern"},
            {"id": "m2", "du": 7, "dv": 8, "hPx": 38, "style": "baietan_modern"},
            {"id": "m3", "du": 9, "dv": 7, "hPx": 52, "style": "baietan_modern"},
            {"id": "m4", "du": 6, "dv": 6, "hPx": 30, "style": "baietan_modern"},
        ]),
    ]

    cell_w, cell_h = 64, 96
    cols = 4
    rows = len(samples)
    sheet_day = Image.new("RGBA", (cols * cell_w, rows * cell_h), (244, 237, 217, 255))
    sheet_night = Image.new("RGBA", (cols * cell_w, rows * cell_h), (23, 29, 46, 255))

    for r_idx, (typ, items) in enumerate(samples):
        for c_idx, b in enumerate(items):
            buf, ox, oy, _ = render_context_building(b, C, near_river=True)
            d_im, n_im, e_im = buf.to_images()
            validate_band(d_im, n_im, e_im, pal_set, f"selftest_{typ}_{c_idx}")
            px = c_idx * cell_w + cell_w // 2 - ox
            py = r_idx * cell_h + cell_h - 14 - oy
            sheet_day.alpha_composite(d_im, (px, py))

            dimmed = d_im.copy()
            dp = dimmed.load()
            for yy in range(d_im.height):
                for xx in range(d_im.width):
                    rr, gg, bb, aa = dp[xx, yy]
                    if aa > 0:
                        dp[xx, yy] = (int(rr * 0.25), int(gg * 0.29), int(bb * 0.44), 255)
            sheet_night.alpha_composite(dimmed, (px, py))
            sheet_night.alpha_composite(e_im, (px, py))

    out_dir.mkdir(parents=True, exist_ok=True)
    # Save 3x nearest-neighbor upscaled sheets for crystal-clear pixel inspection
    day_up = sheet_day.resize((sheet_day.width * 3, sheet_day.height * 3), Image.Resampling.NEAREST)
    night_up = sheet_night.resize((sheet_night.width * 3, sheet_night.height * 3), Image.Resampling.NEAREST)
    day_p = out_dir / "selftest_typologies_day_3x.png"
    night_p = out_dir / "selftest_typologies_night_3x.png"
    day_up.save(day_p)
    night_up.save(night_p)
    print(f"[build_city_fabric --self-test] PASS -> {day_p} & {night_p}")
    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--self-test", type=Path, help="Write 3x typology contact sheets to this directory and exit")
    parser.add_argument("--preview-dir", type=Path, help="Optional directory to write full/crop day & night previews")
    args = parser.parse_args()

    if args.self_test:
        return run_self_test(args.self_test)

    t0 = time.monotonic()
    C, pal_set = load_palette(GPL_PATH)
    if not OSM_PATH.exists():
        raise FileNotFoundError(f"Missing {OSM_PATH} (wait for @map-terrain)")

    osm = json.loads(OSM_PATH.read_text(encoding="utf-8"))
    canvas_meta = osm["meta"]["canvas"]
    cw = int(canvas_meta["width"])
    ch = int(canvas_meta["height"])
    origin_x = int(canvas_meta["origin"][0])
    origin_y = int(canvas_meta["origin"][1])

    hero_landmarks = json.loads((ROOT / "data" / "landmarks_manifest.json").read_text())["landmarks"]
    network = json.loads((ROOT / "data" / "traffic_network.json").read_text())
    raw_buildings = osm["contextBuildings"]
    c_im = Image.open(PLATES_DIR / "land_clip.png").convert("RGBA")
    r_im = Image.open(PLATES_DIR / "water_mask.png").convert("RGBA")
    if c_im.size != (cw, ch) or r_im.size != (cw, ch):
        raise ValueError("Terrain masks do not match projection")
    clip_px, river_px = c_im.load(), r_im.load()
    plan = GroundPlan(ROOT, c_im, r_im, (origin_x, origin_y), hero_landmarks, network, osm["roads"])

    blocked_ids, hero_exclusions = collect_hero_exclusions(osm)

    baked = {}
    variants = {}

    def accept_dry_sprite(candidate):
        # Balconies and banyans may extend past the ground prism. Validate
        # before reserving the parcel, so a retry never puts a facade in traffic.
        x = candidate["cx"] - origin_x
        y = candidate["cy"] - origin_y
        near = is_near_water(x, y, cw, ch, river_px)
        variant = candidate["du"], candidate["dv"], near
        if variant not in variants:
            result = render_context_building(candidate, C, near_river=near)
            buf = result[0]
            alpha = Image.frombytes("L", (buf.w, buf.h), bytes(buf.day[3::4]))
            variants[variant] = (*result, alpha)
        buf, ax, ay, typ, alpha = variants[variant]
        view = plan.sightlines.crop((x - ax, y - ay, x - ax + buf.w, y - ay + buf.h))
        if ImageChops.multiply(alpha, view).getbbox():
            return False
        if not sprite_base_is_dry(buf, x - ax, y - ay, cw, ch, clip_px, river_px):
            return False
        baked[candidate["id"]] = buf, x - ax, y - ay, typ, near, alpha
        return True

    valid_buildings: list[dict] = []
    skipped_hero = 0
    skipped_water_or_out = 0
    for b in raw_buildings:
        if building_hits_hero(b, blocked_ids, hero_exclusions):
            skipped_hero += 1
            continue
        checked = check_plate_clearance(b, origin_x, origin_y, cw, ch, clip_px, river_px)
        if checked is None:
            skipped_water_or_out += 1
            continue
        variants.clear()
        fitted = plan.fit(checked, accept_dry_sprite)
        if fitted is not None:
            valid_buildings.append(fitted)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for old in OUT_DIR.glob("band_*.png"):
        old.unlink()

    bands = build_hero_aligned_bands(valid_buildings, hero_landmarks)

    prev_day = Image.new("RGBA", (cw, ch), (244, 237, 217, 255)) if args.preview_dir else None
    prev_night = Image.new("RGBA", (cw, ch), (23, 29, 46, 255)) if args.preview_dir else None
    if prev_day is not None and (PLATES_DIR / "day.png").exists():
        plate_day = Image.open(PLATES_DIR / "day.png").convert("RGBA")
        if plate_day.size == (cw, ch):
            prev_day.alpha_composite(plate_day)
            # Dimmed night base plate
            dim_plate = plate_day.copy()
            dp = dim_plate.load()
            for yy in range(ch):
                for xx in range(cw):
                    r, g, b_, a = dp[xx, yy]
                    if a > 0:
                        dp[xx, yy] = (int(r * 0.22), int(g * 0.26), int(b_ * 0.42), a)
            prev_night.alpha_composite(dim_plate)

    manifest_bands: list[dict] = []
    ground_buildings: list[dict] = []
    depth_layers = []
    typology_counts: dict[str, int] = {
        "qilou_arcade": 0,
        "xiguan_courtyard": 0,
        "shamian_verandah": 0,
        "huangsha_mixed": 0,
        "baietan_modern": 0,
    }
    total_day_px = 0
    total_emit_px = 0

    for bi, grp in enumerate(bands):
        band_id = f"band_{bi:02d}"
        min_cy = min(float(b["cy"]) for b in grp)
        max_cy = max(float(b["cy"]) for b in grp)
        mid_cy = float(grp[len(grp) // 2]["cy"])

        band_reflect = False
        rendered: list[tuple[TripleBuf, int, int]] = []
        min_x, min_y = cw, ch
        max_x, max_y = 0, 0

        rendered_count = 0
        for b in grp:
            b_buf, x0, y0, typ, near_w, alpha = baked.pop(b["id"])
            ground_buildings.append({k: b[k] for k in ("id", "cx", "cy", "du", "dv")})
            depth_layers.append((mid_cy, (x0, y0), facade_depth(alpha), alpha))
            if near_w:
                band_reflect = True
            typology_counts[typ] = typology_counts.get(typ, 0) + 1
            rendered_count += 1
            rendered.append((b_buf, x0, y0))
            if x0 < min_x:
                min_x = x0
            if y0 < min_y:
                min_y = y0
            if x0 + b_buf.w > max_x:
                max_x = x0 + b_buf.w
            if y0 + b_buf.h > max_y:
                max_y = y0 + b_buf.h

        if not rendered:
            continue

        min_x = max(0, min_x)
        min_y = max(0, min_y)
        max_x = min(cw, max_x)
        max_y = min(ch, max_y)
        bw = max(1, max_x - min_x)
        bh = max(1, max_y - min_y)

        band_buf = TripleBuf(bw, bh)
        for b_buf, x0, y0 in rendered:
            b_buf.blit_onto(band_buf, x0 - min_x, y0 - min_y)

        d_im, n_im, e_im = band_buf.to_images()
        bbox = d_im.getbbox()
        if not bbox:
            continue
        cx0 = max(0, bbox[0] - 1)
        cy0 = max(0, bbox[1] - 1)
        cx1 = min(bw, bbox[2] + 1)
        cy1 = min(bh, bbox[3] + 1)
        d_im = d_im.crop((cx0, cy0, cx1, cy1))
        n_im = n_im.crop((cx0, cy0, cx1, cy1))
        e_im = e_im.crop((cx0, cy0, cx1, cy1))

        validate_band(d_im, n_im, e_im, pal_set, band_id)

        final_can_x = min_x + cx0
        final_can_y = min_y + cy0
        final_w, final_h = d_im.size
        world_x0 = final_can_x + origin_x
        world_y0 = final_can_y + origin_y

        anchor_x = final_w // 2
        anchor_y = max(0, min(final_h, int(round(mid_cy - world_y0))))
        anchor_wx = world_x0 + anchor_x
        anchor_wy = world_y0 + anchor_y

        day_rel = f"assets/fabric/{band_id}_day.png"
        norm_rel = f"assets/fabric/{band_id}_normal.png"
        emit_rel = f"assets/fabric/{band_id}_emit.png"
        d_im.save(ROOT / day_rel, optimize=False)
        n_im.save(ROOT / norm_rel, optimize=False)
        e_im.save(ROOT / emit_rel, optimize=False)

        total_day_px += sum(1 for a in d_im.getchannel("A").getdata() if a > 0)
        total_emit_px += sum(1 for a in e_im.getchannel("A").getdata() if a > 0)

        manifest_bands.append({
            "id": band_id,
            "files": {
                "day": day_rel,
                "normal": norm_rel,
                "emit": emit_rel,
            },
            "day": day_rel,
            "normal": norm_rel,
            "emit": emit_rel,
            "worldX": world_x0,
            "worldY": world_y0,
            "world": [anchor_wx, anchor_wy],
            "anchor": [anchor_x, anchor_y],
            "width": final_w,
            "height": final_h,
            "sortY": round(mid_cy, 2),
            "minSortY": round(min_cy, 2),
            "maxSortY": round(max_cy, 2),
            "reflectInWater": band_reflect,
            "castShadow": True,
            "buildingCount": rendered_count,
        })

        if prev_day is not None and prev_night is not None:
            prev_day.alpha_composite(d_im, (final_can_x, final_can_y))
            dimmed = d_im.copy()
            px_d = dimmed.load()
            for py in range(final_h):
                for px in range(final_w):
                    r, g, b_, a = px_d[px, py]
                    if a > 0:
                        px_d[px, py] = (int(r * 0.24), int(g * 0.28), int(b_ * 0.42), 255)
            prev_night.alpha_composite(dimmed, (final_can_x, final_can_y))
            prev_night.alpha_composite(e_im, (final_can_x, final_can_y))

    total_buildings = sum(b["buildingCount"] for b in manifest_bands)
    depth_path = OUT_DIR / "facade_depth.png"
    write_facade_depth(ROOT, (cw, ch), (origin_x, origin_y), hero_landmarks, depth_layers, depth_path)
    manifest = {
        "version": 1,
        "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "source": "data/osm_projected.json",
        "palette": ".agents/skills/afterbloom-paper-art/assets/afterbloom_iso_paper.gpl",
        "canvas": {"width": cw, "height": ch, "origin": [origin_x, origin_y]},
        "fabricBuildingCount": total_buildings,
        "totalBuildings": total_buildings,
        "bandCount": len(manifest_bands),
        "typologyCounts": typology_counts,
        "groundBuildings": ground_buildings,
        "facadeDepth": str(depth_path.relative_to(ROOT)),
        "fabricBands": manifest_bands,
        "bands": manifest_bands,
    }
    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if prev_day is not None and prev_night is not None and args.preview_dir:
        args.preview_dir.mkdir(parents=True, exist_ok=True)
        prev_day.save(args.preview_dir / "fabric_preview_day.png", optimize=False)
        prev_night.save(args.preview_dir / "fabric_preview_night.png", optimize=False)

    dt = time.monotonic() - t0
    print(
        f"[build_city_fabric] PASS ({dt:.2f}s) -> {total_buildings}/{len(raw_buildings)} buildings "
        f"(skipped hero={skipped_hero}, water/out={skipped_water_or_out}, no room={len(raw_buildings)-total_buildings-skipped_hero-skipped_water_or_out}) "
        f"packed into {len(manifest_bands)} depth bands | "
        f"typologies={typology_counts} | "
        f"day={total_day_px:,} px, emit={total_emit_px:,} px ({100.0 * total_emit_px / max(1, total_day_px):.1f}%) | "
        f"manifest: {MANIFEST_PATH.relative_to(ROOT)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
