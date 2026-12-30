#!/usr/bin/env python3
"""Build dense real OpenStreetMap Guangzhou context buildings (~750-950+) into
hero-aligned, high-clarity Afterbloom Paper Diorama triple-sheet bands.

Anti-blur pixel-art craft principles:
  - Distinct 3-value planes (bright top + crisp 1px sunlit SW roof bevel > warm sunlit SW > cool shaded SE)
  - Scale-adaptive facade rhythm: clean horizontal ribbon bands on compact blocks (< 12px face),
    crisp 2px-rhythm curtain-wall & balcony bands on medium/tall towers (zero 1px checker soup!)
  - Per-building C.ink (#3B2820) separation outline before band compositing
  - 100% locked 112-color gz_paper.gpl palette, binary alpha, 1:1 day/normal parity, occlusion-safe emit
  - Hero-aligned narrow depth bands (~32-36) for zero sorting pop-through against all 21 hero landmarks

Reads:
  - gz-diorama/data/osm_projected.json (`contextBuildings`, `heroLandmarks`, `meta.canvas`)
  - gz-diorama/aseprite/palettes/gz_paper.gpl

Writes:
  - gz-diorama/assets/iso/fabric/band_XX{,_n,_emit}.png
  - gz-diorama/assets/iso/fabric/manifest.json
  - gz-diorama/proof/fabric_preview_{day,night}.png (unless --no-preview)
"""
from __future__ import annotations

import argparse
import hashlib
import json
import math
import time
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
OSM_PATH = ROOT / "data" / "osm_projected.json"
GPL_PATH = ROOT / "aseprite" / "palettes" / "gz_paper.gpl"
OUT_DIR = ROOT / "assets" / "iso" / "fabric"
PROOF_DIR = ROOT / "proof"

PALETTE_KEYS = [
    # Inks & Archival Paper (1..6)
    "ink_deep", "ink", "ink_sepia", "paper_edge", "paper_cream", "paper_ivory",
    # Meadow Grass & Crops (7..13)
    "grass_ao", "grass_shade", "grass_mid", "grass_sun", "grass_tip", "crop_deep", "crop_bright",
    # Soil Strata & Farm Earth (14..18)
    "soil_deep", "soil_dark", "soil_mid", "soil_warm", "soil_hi",
    # Limestone, Bridge & Cobblestone (19..24)
    "stone_mortar", "stone_shade", "stone_mid", "stone_light", "stone_sun", "stone_crown",
    # River Water, Foam & Koi (25..31)
    "water_deep", "water_mid", "water_sun", "water_bright", "water_foam", "koi_coral", "koi_peach",
    # Timber, Windmill & Plaster (32..39)
    "timber_dark", "timber_mid", "timber_warm", "ochre_mid", "ochre_light",
    "plaster_shade", "plaster_mid", "plaster_sun",
    # Terracotta Roofs & Bakery Brick (40..45)
    "terra_deep", "terra_shade", "terra_mid", "terra_sun", "awning_red", "brick_warm",
    # Chapel Slate, Conifers, Sakura & Glass (46..57)
    "slate_dark", "slate_mid", "slate_light",
    "pine_deep", "pine_shade", "pine_mid", "pine_sun",
    "sakura_deep", "sakura_mid", "sakura_light", "sakura_hi",
    "window_glass",
    # Villagers, Mayor Accent & Emissive Gold (58..68)
    "skin_warm", "skin_shade", "tunic_cobalt", "tunic_navy", "mayor_crimson",
    "amber", "emit_orange", "emit_gold", "emit_core", "night_indigo", "night_deep",
    # Deep Jungle (69..75)
    "jungle_deep", "jungle_shade", "jungle_mid", "jungle_sun", "jungle_hi",
    "jungle_moss", "jungle_blossom",
    # Stone Canyon (76..81)
    "canyon_deep", "canyon_shade", "canyon_mid", "canyon_sun", "canyon_hi", "canyon_dust",
    # Wall Minerals: Coal, Copper, Crystal (82..89)
    "coal_deep", "coal_mid", "copper_patina", "copper_mid", "copper_hi",
    "crystal_deep", "crystal_mid", "crystal_hi",
    # River Delta & Modern Steel/Glass/Wi-Fi (90..96)
    "delta_sand", "delta_shade", "steel_dark", "steel_mid", "steel_light",
    "glass_tint", "wifi_violet",
    # Guangzhou New Central Axis & Year-End Accents (97..112)
    "citic_teal_dark", "citic_teal_mid", "citic_teal_hi",
    "pearl_jade_deep", "pearl_jade_mid",
    "lacquer_deep", "lacquer_red", "lacquer_trim",
    "opera_charcoal", "opera_silver",
    "neon_magenta", "neon_cyan", "neon_violet",
    "festive_crimson", "festive_gold", "kapok_red",
]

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
    if len(colors) != len(PALETTE_KEYS):
        raise ValueError(f"Palette mismatch: got {len(colors)}, expected {len(PALETTE_KEYS)}")
    cmap = {k: (r, g, b, 255) for k, (r, g, b) in zip(PALETTE_KEYS, colors)}
    return cmap, set(colors)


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

    def add_outline_and_finalize(self, ink_col: tuple[int, int, int, int], ink_deep: tuple[int, int, int, int]) -> None:
        """Add crisp 1px 4-connected exterior C.ink outline, fill neighbor normals, clean emit."""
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
    top_fn,
    chamfer: int = 0,
    ch_fn=None,
    corner_col=None,
    roof_bevel_sw=None,
    roof_bevel_se=None,
) -> None:
    """Gap-free, occlusion-safe 2:1 isometric 3D box painter with crisp sunlit roof bevels."""
    if u1 <= u0 or v1 <= v0 or z1 < z0:
        return
    ch = min(chamfer, max(0, (u1 - u0) // 3), max(0, (v1 - v0) // 3))

    # SW wall (v = v1, u in u0+ch..u1-ch)
    for u in range(u0 + ch, u1 - ch + 1):
        sx, sy0 = proj(ox, oy, u, v1, 0)
        rel_u = u - u0
        for z in range(z0, z1 + 1):
            col, em = sw_fn(rel_u, z - z0, u, v1, z)
            if col is not None:
                buf.plot(sx, sy0 - z, col, NORM_WALL_SW, em)

    # SE wall (u = u1, v in v0+ch..v1-ch)
    for v in range(v0 + ch, v1 - ch + 1):
        sx, sy0 = proj(ox, oy, u1, v, 0)
        rel_v = v - v0
        for z in range(z0, z1 + 1):
            col, em = se_fn(rel_v, z - z0, u1, v, z)
            if col is not None:
                buf.plot(sx, sy0 - z, col, NORM_WALL_SE, em)

    # Continuous pixel-by-pixel front chamfer (zero vertical gaps!)
    if ch > 0:
        sx_l, sy_ch = proj(ox, oy, u1 - ch, v1, 0)
        sx_r, _ = proj(ox, oy, u1, v1 - ch, 0)
        fn = ch_fn or sw_fn
        for px in range(sx_l, sx_r + 1):
            for z in range(z0, z1 + 1):
                col, em = fn(px - sx_l, z - z0, u1, v1, z)
                if col is not None:
                    buf.plot(px, sy_ch - z, col, NORM_CAMERA, em)

    # Top deck (z = z1) with crisp 1px leading sunlit SW bevel & cool SE bevel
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

    # Crisp sunlit vertical corner highlight ridge between SW & SE planes
    if corner_col is not None and ch == 0:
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


def draw_hip_roof(
    buf: TripleBuf,
    ox: int,
    oy: int,
    u0: int,
    v0: int,
    u1: int,
    v1: int,
    z_base: int,
    roof_h: int,
    sw_col,
    se_col,
    ridge_col,
) -> None:
    hu = (u1 - u0) / 2.0
    hv = (v1 - v0) / 2.0
    uc = (u0 + u1) / 2.0
    vc = (v0 + v1) / 2.0
    for step in range(roof_h + 1):
        t = step / max(1, roof_h)
        ru = max(0, int(round(hu * (1.0 - t * 0.88))))
        rv = max(0, int(round(hv * (1.0 - t * 0.88))))
        cu0, cu1 = int(round(uc - ru)), int(round(uc + ru))
        cv0, cv1 = int(round(vc - rv)), int(round(vc + rv))
        z = z_base + step
        is_ridge = step == roof_h
        for u in range(cu0, cu1 + 1):
            for v in range(cv0, cv1 + 1):
                if step < roof_h and cu0 < u < cu1 and cv0 < v < cv1:
                    continue
                sx, sy = proj(ox, oy, u, v, z)
                if is_ridge:
                    buf.plot(sx, sy, ridge_col, NORM_TOP, TRANSPARENT)
                elif v >= cv1 - 1 and u <= cu1 - 1:
                    buf.plot(sx, sy, sw_col, NORM_ROOF_SW, TRANSPARENT)
                elif u >= cu1 - 1:
                    buf.plot(sx, sy, se_col, NORM_ROOF_SE, TRANSPARENT)
                else:
                    buf.plot(sx, sy, sw_col, NORM_ROOF_SW, TRANSPARENT)


def render_context_building(
    b: dict,
    C: dict[str, tuple[int, int, int, int]],
    near_river: bool,
) -> tuple[TripleBuf, int, int]:
    """Render one real OSM context building with razor-sharp, anti-blur pixel craft."""
    seed = seed_from_id(b["id"])
    style = b.get("style", "residential")
    roof = b.get("roof", "flat")

    hu = max(3, min(14, int(round(b["du"]))))
    hv = max(3, min(14, int(round(b["dv"]))))
    h = max(7, min(78, int(round(b["hPx"]))))

    # Determine face compactness so narrow blocks stay ultra-crisp (zero 1px noise soup!)
    narrow_u = (hu * 2) < 11
    narrow_v = (hv * 2) < 11

    span_x = hu + hv + 5
    span_y_down = (hu + hv) // 2 + 4
    span_y_up = (hu + hv) // 2 + h + 14
    lw = span_x * 2 + 1
    lh = span_y_up + span_y_down + 1
    ox = span_x
    oy = span_y_up

    buf = TripleBuf(lw, lh)
    variant = seed % 4

    # ------------------------------------------------------------------
    # STYLE 1: cbd_glass (Sleek cool steel/cyan/crystal Zhujiang CBD towers)
    # ------------------------------------------------------------------
    if style == "cbd_glass":
        palettes = [
            # (glass_sw, glass_sw_hi, glass_se, spandrel_sw, spandrel_se, mull_sw, mull_se)
            (C["crystal_mid"], C["crystal_hi"], C["crystal_deep"], C["steel_light"], C["steel_mid"], C["paper_ivory"], C["steel_light"]),
            (C["glass_tint"], C["crystal_mid"], C["window_glass"], C["paper_cream"], C["steel_mid"], C["paper_ivory"], C["steel_light"]),
            (C["citic_teal_mid"], C["citic_teal_hi"], C["citic_teal_dark"], C["paper_cream"], C["steel_mid"], C["paper_ivory"], C["steel_light"]),
            (C["crystal_hi"], C["paper_ivory"], C["glass_tint"], C["steel_light"], C["steel_mid"], C["paper_ivory"], C["steel_light"]),
        ]
        g_sw, g_sw_hi, g_se, sp_sw, sp_se, m_sw, m_se = palettes[variant]
        f_step = 4
        m_step = 4 if hu >= 7 else 3
        refuge = 20 if h >= 38 else 0
        ch = 1 if (hu >= 6 and hv >= 6 and (seed % 3 == 0)) else 0
        crown_emit = (
            C["festive_gold"]
            if (near_river or h >= 44) and (seed % 2 == 0)
            else (C["neon_cyan"] if h >= 36 else TRANSPARENT)
        )

        def sw_glass(ru, zr, u, v, z):
            # Clean dark lobby base with subtle warm lobby light
            if z <= 2:
                lit_bay = (z == 1 and u > -hu + 1 and u < hu - 1 and ru % 3 != 0)
                return (C["window_glass"] if lit_bay else C["steel_dark"]), (C["emit_gold"] if lit_bay else TRANSPARENT)
            if refuge and zr > 5 and zr % refuge <= 1:
                return C["coal_mid"], TRANSPARENT
            # Clean vertical outer frame & crisp 2px-rhythm horizontal curtain bands (no 1px checker soup!)
            if u == -hu + ch or u == hu - ch:
                return m_sw, TRANSPARENT
            in_flr = zr % f_step
            if in_flr == 0:
                return sp_sw, TRANSPARENT
            if (not narrow_u) and (ru % m_step == 0):
                return m_sw, TRANSPARENT
            flr = zr // f_step
            band_lit = (det_hash(flr * 19, 3, seed) % 100) < 42
            seg = ru // max(3, m_step)
            seg_lit = band_lit and ((det_hash(seg * 13, flr * 17, seed + 7) % 100) < 62)
            em = TRANSPARENT
            if seg_lit and in_flr in (1, 2):
                em = C["emit_core"] if (flr + seed) % 3 == 0 else (C["crystal_hi"] if (flr + seg) % 4 == 0 else C["emit_gold"])
            # Broad smooth diagonal sky sheen across glass
            col = g_sw_hi if ((ru + zr) % 18 < 4) else g_sw
            return col, em

        def se_glass(rv, zr, u, v, z):
            if z <= 2:
                return C["coal_mid"], TRANSPARENT
            if refuge and zr > 5 and zr % refuge <= 1:
                return C["coal_deep"], TRANSPARENT
            if v == -hv + ch or v == hv - ch:
                return m_se, TRANSPARENT
            in_flr = zr % f_step
            if in_flr == 0:
                return sp_se, TRANSPARENT
            if (not narrow_v) and (rv % m_step == 0):
                return m_se, TRANSPARENT
            flr = zr // f_step
            band_lit = (det_hash(flr * 19, 11, seed) % 100) < 36
            seg = rv // max(3, m_step)
            seg_lit = band_lit and ((det_hash(seg * 11, flr * 23, seed + 29) % 100) < 55)
            em = TRANSPARENT
            if seg_lit and in_flr in (1, 2):
                em = C["emit_gold"] if (flr + seed) % 2 == 0 else C["crystal_hi"]
            return g_se, em

        draw_iso_box(
            buf, ox, oy, -hu, -hv, hu, hv, 0, h,
            sw_glass, se_glass,
            lambda ru, rv, u, v, z: (C["steel_light"], TRANSPARENT),
            chamfer=ch, corner_col=C["paper_ivory"],
            roof_bevel_sw=C["paper_ivory"], roof_bevel_se=C["steel_mid"],
        )
        draw_parapet(buf, ox, oy, -hu, -hv, hu, hv, h, m_sw, m_se, C["paper_ivory"], C["steel_light"], emit_top=crown_emit, chamfer=ch)

        if (roof == "stepped" or h >= 32) and hu >= 5 and hv >= 5:
            pu, pv = max(2, hu - 2), max(2, hv - 2)
            ph = max(3, min(7, h // 9))
            draw_iso_box(
                buf, ox, oy, -pu, -pv, pu, pv, h + 1, h + ph,
                lambda ru, zr, u, v, z: (C["paper_ivory"] if z == h + ph else m_sw, crown_emit if z == h + ph else TRANSPARENT),
                lambda rv, zr, u, v, z: (C["steel_light"] if z == h + ph else m_se, crown_emit if z == h + ph else TRANSPARENT),
                lambda ru, rv, u, v, z: (C["steel_dark"] if abs(u) <= 1 and abs(v) <= 1 else C["stone_crown"], TRANSPARENT),
                chamfer=ch, roof_bevel_sw=C["paper_ivory"], roof_bevel_se=C["steel_mid"],
            )

    # ------------------------------------------------------------------
    # STYLE 2: cbd_stone (Bright ivory/champagne limestone CBD high-rises)
    # ------------------------------------------------------------------
    elif style == "cbd_stone":
        wall_sw, wall_se, roof_c = [
            (C["paper_ivory"], C["stone_mid"], C["paper_ivory"]),
            (C["paper_cream"], C["stone_shade"], C["stone_crown"]),
            (C["plaster_sun"], C["plaster_shade"], C["paper_ivory"]),
            (C["stone_sun"], C["stone_shade"], C["paper_cream"]),
        ][variant]
        ch = 1 if (hu >= 6 and hv >= 6) else 0
        f_step = 4

        def sw_stone(ru, zr, u, v, z):
            if z <= 2:
                lit_bay = (z == 1 and u > -hu + 1 and u < hu - 1)
                return (C["window_glass"] if lit_bay else C["stone_mid"]), (C["emit_gold"] if lit_bay else TRANSPARENT)
            if u == -hu + ch or u == hu - ch:
                return wall_sw, TRANSPARENT
            in_flr = zr % f_step
            if in_flr in (0, 3):
                return wall_sw, TRANSPARENT
            if (not narrow_u) and (ru % 4 == 0):
                return wall_sw, TRANSPARENT
            flr, seg = zr // f_step, ru // 4
            band_lit = (det_hash(flr * 23, 5, seed) % 100) < 46
            em = (C["emit_core"] if (flr + seg) % 2 == 0 else C["emit_gold"]) if (band_lit and (det_hash(seg * 17, flr * 29, seed) % 100) < 62) else TRANSPARENT
            return C["glass_tint"], em

        def se_stone(rv, zr, u, v, z):
            if z <= 2:
                return C["stone_shade"], TRANSPARENT
            if v == -hv + ch or v == hv - ch:
                return wall_se, TRANSPARENT
            in_flr = zr % f_step
            if in_flr in (0, 3):
                return wall_se, TRANSPARENT
            if (not narrow_v) and (rv % 4 == 0):
                return wall_se, TRANSPARENT
            flr, seg = zr // f_step, rv // 4
            band_lit = (det_hash(flr * 23, 13, seed) % 100) < 38
            em = C["emit_gold"] if (band_lit and (det_hash(seg * 13, flr * 19, seed + 41) % 100) < 55) else TRANSPARENT
            return C["window_glass"], em

        draw_iso_box(
            buf, ox, oy, -hu, -hv, hu, hv, 0, h,
            sw_stone, se_stone,
            lambda *a: (roof_c, TRANSPARENT),
            chamfer=ch, corner_col=C["paper_ivory"],
            roof_bevel_sw=C["paper_ivory"], roof_bevel_se=C["stone_mid"],
        )
        draw_parapet(buf, ox, oy, -hu, -hv, hu, hv, h, wall_sw, wall_se, C["paper_ivory"], C["stone_light"], emit_top=(C["festive_gold"] if h >= 36 else TRANSPARENT), chamfer=ch)
        if hu >= 5 and hv >= 5 and h >= 22:
            pu, pv = max(2, hu - 2), max(2, hv - 2)
            draw_iso_box(
                buf, ox, oy, -pu, -pv, pu, pv, h + 1, h + 4,
                lambda *a: (wall_sw, TRANSPARENT),
                lambda *a: (wall_se, TRANSPARENT),
                lambda *a: (C["paper_ivory"], TRANSPARENT),
            )

    # ------------------------------------------------------------------
    # STYLE 3: commercial (Tianhe/CBD retail podium + crisp office tower)
    # ------------------------------------------------------------------
    elif style == "commercial":
        podium_h = min(h, 8 if h >= 18 else h)
        pod_sw, pod_se, sign_col = [
            (C["paper_cream"], C["stone_mid"], C["festive_gold"]),
            (C["plaster_sun"], C["plaster_shade"], C["festive_crimson"]),
            (C["stone_sun"], C["stone_shade"], C["emit_orange"]),
            (C["paper_ivory"], C["stone_mid"], C["festive_gold"]),
        ][variant]

        def sw_pod(ru, zr, u, v, z):
            if z == podium_h:
                return C["paper_ivory"], TRANSPARENT
            if z == podium_h - 1 and (u > -hu + 1 and u < hu - 1):
                return sign_col, sign_col
            if 1 <= z <= podium_h - 2 and (u > -hu + 1 and u < hu - 1):
                if (not narrow_u) and ru % 4 == 0:
                    return pod_sw, TRANSPARENT
                return C["glass_tint"], (C["emit_core"] if z == podium_h - 3 else C["emit_gold"])
            return pod_sw, TRANSPARENT

        def se_pod(rv, zr, u, v, z):
            if z == podium_h:
                return C["stone_light"], TRANSPARENT
            if z == podium_h - 1 and (v > -hv + 1 and v < hv - 1):
                return (C["awning_red"] if sign_col == C["festive_crimson"] else C["ochre_light"]), (C["emit_gold"] if rv % 2 == 0 else TRANSPARENT)
            if 1 <= z <= podium_h - 2 and (v > -hv + 1 and v < hv - 1):
                if (not narrow_v) and rv % 4 == 0:
                    return pod_se, TRANSPARENT
                return C["window_glass"], C["emit_gold"]
            return pod_se, TRANSPARENT

        draw_iso_box(
            buf, ox, oy, -hu, -hv, hu, hv, 0, podium_h,
            sw_pod, se_pod,
            lambda *a: (C["stone_crown"], TRANSPARENT),
            chamfer=1 if (hu >= 6 and hv >= 6) else 0,
            corner_col=C["paper_ivory"],
            roof_bevel_sw=C["paper_ivory"], roof_bevel_se=C["stone_mid"],
        )

        if h > podium_h + 3:
            tu, tv = max(3, hu - 2), max(3, hv - 2)
            g_sw = C["crystal_mid"] if variant % 2 == 0 else C["citic_teal_mid"]
            g_se = C["window_glass"] if variant % 2 == 0 else C["citic_teal_dark"]
            t_narrow_u = (tu * 2) < 11
            t_narrow_v = (tv * 2) < 11

            def sw_twr(ru, zr, u, v, z):
                if u == -tu or u == tu or zr % 4 in (0, 3):
                    return pod_sw, TRANSPARENT
                if (not t_narrow_u) and ru % 4 == 0:
                    return pod_sw, TRANSPARENT
                flr, seg = zr // 4, ru // 4
                lit = (det_hash(flr * 23, 7, seed + 5) % 100) < 46 and (det_hash(seg * 17, flr * 19, seed + 5) % 100) < 62
                return g_sw, ((C["emit_core"] if flr % 2 == 0 else C["emit_gold"]) if lit else TRANSPARENT)

            def se_twr(rv, zr, u, v, z):
                if v == -tv or v == tv or zr % 4 in (0, 3):
                    return pod_se, TRANSPARENT
                if (not t_narrow_v) and rv % 4 == 0:
                    return pod_se, TRANSPARENT
                flr, seg = zr // 4, rv // 4
                lit = (det_hash(flr * 23, 13, seed + 17) % 100) < 38 and (det_hash(seg * 13, flr * 19, seed + 17) % 100) < 55
                return g_se, (C["emit_gold"] if lit else TRANSPARENT)

            draw_iso_box(
                buf, ox, oy, -tu, -tv, tu, tv, podium_h, h,
                sw_twr, se_twr,
                lambda *a: (C["paper_cream"], TRANSPARENT),
                corner_col=C["paper_ivory"],
                roof_bevel_sw=C["paper_ivory"], roof_bevel_se=C["stone_mid"],
            )
            draw_parapet(buf, ox, oy, -tu, -tv, tu, tv, h, pod_sw, pod_se, C["paper_ivory"], C["stone_light"], emit_top=(C["festive_gold"] if h >= 28 else TRANSPARENT))

    # ------------------------------------------------------------------
    # STYLE 4: er_sha_villa (Crisp white/terracotta pitched-roof Ersha villas)
    # ------------------------------------------------------------------
    elif style == "er_sha_villa":
        wall_h = max(5, min(11, h - 4))
        roof_h = max(3, min(6, min(hu, hv) - 1))
        r_sw, r_se, r_top = (
            (C["terra_sun"], C["terra_shade"], C["terra_mid"])
            if variant % 2 == 0
            else (C["slate_light"], C["slate_dark"], C["slate_mid"])
        )

        def sw_v(ru, zr, u, v, z):
            if 2 <= zr <= wall_h - 2 and u > -hu + 1 and u < hu - 1 and (ru % 3 != 0):
                return C["window_glass"], (C["emit_core"] if (ru + seed) % 2 == 0 else C["emit_gold"])
            return C["paper_ivory"], TRANSPARENT

        def se_v(rv, zr, u, v, z):
            if 2 <= zr <= wall_h - 2 and v > -hv + 1 and v < hv - 1 and (rv % 3 != 0):
                return C["steel_dark"], (C["emit_gold"] if rv % 2 == 0 else TRANSPARENT)
            return C["stone_mid"], TRANSPARENT

        draw_iso_box(buf, ox, oy, -hu, -hv, hu, hv, 0, wall_h, sw_v, se_v, lambda *a: (r_top, TRANSPARENT), corner_col=C["paper_ivory"])
        draw_hip_roof(buf, ox, oy, -hu, -hv, hu, hv, wall_h, roof_h, r_sw, r_se, r_top)

    # ------------------------------------------------------------------
    # STYLE 5 & 6: residential & haizhu_block (Crisp Guangzhou apartments & south-bank blocks)
    # ------------------------------------------------------------------
    else:
        is_haizhu = style == "haizhu_block"
        if is_haizhu:
            palettes = [
                (C["paper_cream"], C["stone_mid"], C["terra_mid"], C["paper_ivory"]),
                (C["plaster_sun"], C["plaster_shade"], C["brick_warm"], C["stone_crown"]),
                (C["canyon_hi"], C["canyon_mid"], C["terra_sun"], C["paper_cream"]),
                (C["stone_sun"], C["stone_shade"], C["slate_mid"], C["paper_ivory"]),
            ]
        else:
            palettes = [
                (C["paper_ivory"], C["stone_mid"], C["stone_sun"], C["paper_ivory"]),
                (C["paper_cream"], C["plaster_shade"], C["ochre_light"], C["paper_ivory"]),
                (C["plaster_sun"], C["stone_shade"], C["stone_light"], C["stone_crown"]),
                (C["stone_sun"], C["stone_shade"], C["terra_sun"], C["paper_cream"]),
            ]
        w_sw, w_se, accent, roof_c = palettes[variant]
        f_step = 4 if h >= 18 else 3
        b_step = 4 if hu >= 7 else 3

        def sw_res(ru, zr, u, v, z):
            if z <= 2 and is_haizhu and u > -hu + 1 and u < hu - 1:
                lit_shop = (z == 1 and (det_hash(ru // 2, 1, seed) % 10) < 6)
                return (C["window_glass"] if lit_shop else C["stone_mid"]), (C["emit_gold"] if lit_shop else TRANSPARENT)
            if zr == h:
                return accent, TRANSPARENT
            if u == -hu or u == hu:
                return w_sw, TRANSPARENT
            in_flr = zr % f_step
            # Crisp 2px-rhythm horizontal window/balcony bands — ZERO noisy 1px speckle!
            if in_flr == 0 or (f_step == 4 and in_flr == 3):
                return w_sw, TRANSPARENT
            if (not narrow_u) and (ru % b_step == 0):
                return w_sw, TRANSPARENT
            flr = zr // f_step
            bay = ru // max(3, b_step)
            hv_ = det_hash(bay * 19, flr * 23, seed) % 100
            if hv_ < 30:
                em = C["emit_core"] if hv_ < 10 else (C["emit_gold"] if hv_ < 22 else C["emit_orange"])
                return C["window_glass"], em
            return C["window_glass"], TRANSPARENT

        def se_res(rv, zr, u, v, z):
            if z <= 2 and is_haizhu and v > -hv + 1 and v < hv - 1:
                lit_shop = (z == 1 and (det_hash(rv // 2, 3, seed) % 10) < 5)
                return (C["steel_dark"] if lit_shop else C["stone_shade"]), (C["emit_orange"] if lit_shop else TRANSPARENT)
            if zr == h:
                return (C["terra_shade"] if is_haizhu else w_se), TRANSPARENT
            if v == -hv or v == hv:
                return w_se, TRANSPARENT
            in_flr = zr % f_step
            if in_flr == 0 or (f_step == 4 and in_flr == 3):
                return w_se, TRANSPARENT
            if (not narrow_v) and (rv % b_step == 0):
                return w_se, TRANSPARENT
            flr = zr // f_step
            bay = rv // max(3, b_step)
            hv_ = det_hash(bay * 13, flr * 17, seed + 31) % 100
            if hv_ < 24:
                em = C["emit_gold"] if hv_ < 15 else C["emit_orange"]
                return C["steel_dark"], em
            return C["steel_dark"], TRANSPARENT

        draw_iso_box(
            buf, ox, oy, -hu, -hv, hu, hv, 0, h,
            sw_res, se_res,
            lambda *a: (roof_c, TRANSPARENT),
            corner_col=C["paper_ivory"] if not is_haizhu else C["paper_cream"],
            roof_bevel_sw=C["paper_ivory"], roof_bevel_se=C["stone_mid"],
        )
        draw_parapet(buf, ox, oy, -hu, -hv, hu, hv, h, w_sw, w_se, C["paper_ivory"], accent)

        if roof == "pitched" and hu <= 6 and hv <= 6:
            draw_hip_roof(buf, ox, oy, -hu, -hv, hu, hv, h + 1, 3, C["terra_sun"], C["terra_shade"], C["terra_mid"])
        elif hu >= 5 and hv >= 5:
            pu = max(2, hu // 2 - 1)
            pv = max(2, hv // 2 - 1)
            ph = 3 if h >= 22 else 2
            draw_iso_box(
                buf, ox, oy, -pu, -pv, pu, pv, h + 1, h + ph,
                lambda *a: (w_sw, TRANSPARENT),
                lambda *a: (w_se, TRANSPARENT),
                lambda *a: (C["paper_ivory"], TRANSPARENT),
            )

    buf.add_outline_and_finalize(C["ink"], C["ink_deep"])
    return buf, ox, oy


def point_in_poly(x: float, y: float, poly: list[list[float]]) -> bool:
    inside = False
    n = len(poly)
    j = n - 1
    for i in range(n):
        xi, yi = poly[i][0], poly[i][1]
        xj, yj = poly[j][0], poly[j][1]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / ((yj - yi) or 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def build_hero_aligned_bands(buildings: list[dict], hero_landmarks: list[dict]) -> list[list[dict]]:
    """Partition ~750-950 buildings into ~32-36 narrow sortY bands split cleanly at hero sortY cuts."""
    sorted_b = sorted(buildings, key=lambda b: (b["cy"], b["cx"]))
    if not sorted_b:
        return []

    min_y = sorted_b[0]["cy"]
    max_y = sorted_b[-1]["cy"]

    raw_cuts = sorted(float(h["world"][1]) for h in hero_landmarks)
    cuts: list[float] = []
    for y in raw_cuts:
        if y <= min_y + 2 or y >= max_y - 2:
            continue
        if not cuts or (y - cuts[-1]) >= 8.0:
            cuts.append(y)

    edges = [min_y - 1.0] + cuts + [max_y + 1.0]
    refined_edges = [edges[0]]
    for i in range(len(edges) - 1):
        a, b = edges[i], edges[i + 1]
        span = b - a
        if span > 30.0:
            parts = max(2, int(math.ceil(span / 24.0)))
            for k in range(1, parts):
                refined_edges.append(a + span * (k / parts))
        refined_edges.append(b)

    bands: list[list[dict]] = []
    idx = 0
    n = len(sorted_b)
    for i in range(len(refined_edges) - 1):
        hi = refined_edges[i + 1]
        grp: list[dict] = []
        while idx < n and sorted_b[idx]["cy"] < hi:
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
    if bad_d or bad_e or bad_n:
        raise ValueError(f"{label}: palette/normal violation (day={bad_d}, emit={bad_e}, norm={bad_n})")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--no-preview", action="store_true", help="Skip writing debug composite preview PNGs")
    args = parser.parse_args()

    t0 = time.monotonic()
    C, pal_set = load_palette(GPL_PATH)
    osm = json.loads(OSM_PATH.read_text(encoding="utf-8"))

    canvas_meta = osm["meta"]["canvas"]
    cw = int(canvas_meta["width"])
    ch = int(canvas_meta["height"])
    origin_x = int(canvas_meta["origin"][0])
    origin_y = int(canvas_meta["origin"][1])

    island_poly = osm["islandPolygon"]
    water_polys = osm.get("waterPolygons", [])
    island_polys = osm.get("islandPolygons", [])
    hero_landmarks = osm["heroLandmarks"]
    raw_buildings = osm["contextBuildings"]

    # Optional terrain raster cross-check (guarantees 0 buildings outside island_clip or inside river_mask!)
    clip_path = ROOT / "assets" / "iso" / "tiles" / "diorama_island_clip.png"
    river_path = ROOT / "assets" / "iso" / "tiles" / "diorama_river_mask.png"
    clip_px = None
    river_px = None
    if clip_path.exists() and river_path.exists():
        c_im = Image.open(clip_path).convert("RGBA")
        r_im = Image.open(river_path).convert("RGBA")
        if c_im.size == (cw, ch) and r_im.size == (cw, ch):
            clip_px = c_im.load()
            river_px = r_im.load()

    valid_buildings: list[dict] = []
    skipped_water = 0
    skipped_out = 0
    for b in raw_buildings:
        wx, wy = float(b["cx"]), float(b["cy"])
        can_x = int(round(wx - origin_x))
        can_y = int(round(wy - origin_y))
        if not (0 <= can_x < cw and 0 <= can_y < ch):
            skipped_out += 1
            continue
        if clip_px is not None:
            if clip_px[can_x, can_y][3] == 0:
                skipped_out += 1
                continue
            if river_px[can_x, can_y][3] > 0:
                skipped_water += 1
                continue
        else:
            if not point_in_poly(wx, wy, island_poly):
                skipped_out += 1
                continue
            in_river = any(point_in_poly(wx, wy, wp["points"]) for wp in water_polys)
            on_island = any(point_in_poly(wx, wy, ip["points"]) for ip in island_polys)
            if in_river and not on_island:
                skipped_water += 1
                continue
        valid_buildings.append(b)

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for old in OUT_DIR.glob("band_*.png"):
        old.unlink()

    bands = build_hero_aligned_bands(valid_buildings, hero_landmarks)

    prev_day = Image.new("RGBA", (cw, ch), (244, 237, 217, 255)) if not args.no_preview else None
    prev_night = Image.new("RGBA", (cw, ch), (23, 29, 46, 255)) if not args.no_preview else None

    manifest_bands: list[dict] = []
    total_day_px = 0
    total_emit_px = 0

    for bi, grp in enumerate(bands):
        band_id = f"band_{bi:02d}"
        min_cy = min(b["cy"] for b in grp)
        max_cy = max(b["cy"] for b in grp)
        mid_cy = grp[len(grp) // 2]["cy"]
        reflect_in_water = (-30.0 <= mid_cy <= 340.0)

        rendered: list[tuple[TripleBuf, int, int]] = []
        min_x, min_y = cw, ch
        max_x, max_y = 0, 0
        for b in grp:
            b_buf, b_ox, b_oy = render_context_building(b, C, near_river=reflect_in_water)
            can_x = int(round(b["cx"] - origin_x))
            can_y = int(round(b["cy"] - origin_y))
            x0 = can_x - b_ox
            y0 = can_y - b_oy
            rendered.append((b_buf, x0, y0))
            if x0 < min_x:
                min_x = x0
            if y0 < min_y:
                min_y = y0
            if x0 + b_buf.w > max_x:
                max_x = x0 + b_buf.w
            if y0 + b_buf.h > max_y:
                max_y = y0 + b_buf.h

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

        day_rel = f"assets/iso/fabric/{band_id}.png"
        norm_rel = f"assets/iso/fabric/{band_id}_n.png"
        emit_rel = f"assets/iso/fabric/{band_id}_emit.png"
        d_im.save(ROOT / day_rel, optimize=False)
        n_im.save(ROOT / norm_rel, optimize=False)
        e_im.save(ROOT / emit_rel, optimize=False)

        total_day_px += sum(1 for a in d_im.getchannel("A").getdata() if a > 0)
        total_emit_px += sum(1 for a in e_im.getchannel("A").getdata() if a > 0)

        manifest_bands.append({
            "id": band_id,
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
            "reflectInWater": reflect_in_water,
            "castShadow": True,
            "buildingCount": len(grp),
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

    manifest = {
        "version": 1,
        "generatedAt": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "source": "data/osm_projected.json",
        "palette": "aseprite/palettes/gz_paper.gpl",
        "canvas": {"width": cw, "height": ch, "origin": [origin_x, origin_y]},
        "totalBuildings": len(valid_buildings),
        "bandCount": len(manifest_bands),
        "bands": manifest_bands,
    }
    manifest_path = OUT_DIR / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    if prev_day is not None and prev_night is not None:
        PROOF_DIR.mkdir(parents=True, exist_ok=True)
        prev_day.save(PROOF_DIR / "fabric_preview_day.png", optimize=False)
        prev_night.save(PROOF_DIR / "fabric_preview_night.png", optimize=False)

    outside_clip = 0
    in_river_final = 0
    if clip_px is not None:
        for b in valid_buildings:
            cx_ = int(round(b["cx"] - origin_x))
            cy_ = int(round(b["cy"] - origin_y))
            if clip_px[cx_, cy_][3] == 0:
                outside_clip += 1
            if river_px[cx_, cy_][3] > 0:
                in_river_final += 1

    dt = time.monotonic() - t0
    print(
        f"[build_osm_city_fabric] PASS ({dt:.2f}s) -> {len(valid_buildings)}/{len(raw_buildings)} buildings "
        f"(skipped out={skipped_out}, river={skipped_water} | final outside_island_clip={outside_clip}, inside_river_mask={in_river_final}) "
        f"packed into {len(manifest_bands)} depth bands | "
        f"day={total_day_px:,} px, emit={total_emit_px:,} px ({100.0 * total_emit_px / max(1, total_day_px):.1f}%) | "
        f"manifest: {manifest_path.relative_to(ROOT)}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
