"""Shared street and building footprints, in the same ground coordinates as the renderer."""
from __future__ import annotations

import math
from functools import lru_cache

from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageOps


def surface_runs(path: dict):
    """Return the visible runs without drawing a line across a pair of portals."""
    start = 0
    pts = path["points"]
    for section in path.get("tunnelSegments", []):
        yield pts[start:section["entryIdx"] + 1]
        start = section["exitIdx"]
    yield pts[start:]


def facade_depth(alpha: Image.Image) -> Image.Image:
    """Encode distance to this sprite's foot in each opaque column, plus one."""
    w, h = alpha.size
    src = alpha.tobytes()
    depth = bytearray(w * h)
    for x in range(w):
        foot = None
        for y in range(h - 1, -1, -1):
            pos = y * w + x
            if src[pos]:
                if foot is None:
                    foot = y
                depth[pos] = min(255, foot - y + 1)
    return Image.frombytes("L", (w, h), bytes(depth))


def write_facade_depth(root, size, origin, landmarks, layers, output):
    """Composite individual facades in the same order as the WebGL painter."""
    ox, oy = origin
    for hero in landmarks:
        alpha = Image.open(root / hero["files"]["day"]).getchannel("A")
        x = round(hero["worldX"] - ox) - hero["anchorX"]
        y = round(hero["worldY"] - oy) - hero["anchorY"]
        # A bridge or portal is a driveable layer with its own deck rules.
        depth = facade_depth(alpha) if hero.get("groundFootprints") else Image.new("L", alpha.size)
        layers.append((hero["sortY"], (x, y), depth, alpha))
    result = Image.new("L", size)
    for _, xy, depth, alpha in sorted(layers, key=lambda item: item[0]):
        result.paste(depth, xy, alpha)
    result.save(output)


def footprint(cx, cy, du, dv):
    """Corners of the exact 2:1 ground prism used by render_context_building."""
    return [(cx + u - v, cy + (u + v) * .5)
            for u, v in ((-du, -dv), (du, -dv), (du, dv), (-du, dv))]


@lru_cache(maxsize=None)
def base_mask(du: int, dv: int):
    w, h = du + dv, (du + dv + 1) // 2
    im = Image.new("L", (w * 2 + 1, h * 2 + 1))
    ImageDraw.Draw(im).polygon(footprint(w, h, du, dv), fill=255)
    return im, w, h


# Candidate offsets favour staying on the original parcel. A one-pixel change
# in a half-span is costlier than a small translation of the complete facade.
OFFSETS = sorted(
    ((math.hypot(dx, dy) + 4 * shrink, dx, dy, shrink)
     for shrink in (0, 1, 2, 3) for dy in range(-30, 31) for dx in range(-30, 31)
     if math.hypot(dx, dy) <= 30),
    key=lambda candidate: candidate[0],
)


class GroundPlan:
    def __init__(self, root, clip, water, origin, landmarks, network, roads):
        self.ox, self.oy = origin
        self.blocked = Image.new("L", clip.size)
        # Ground clearance alone cannot prevent a foreground roof from
        # obscuring the bend or merging into the long white gallery.
        self.sightlines = Image.new("L", clip.size)
        draw = ImageDraw.Draw(self.blocked)
        for hero in landmarks:
            for ring in hero.get("groundFootprints", []):
                draw.polygon(self.canvas(ring), fill=255)
            if hero["id"] in {"gba_art_center", "yongqingfang_core", "bahe_huiguan",
                               "bruce_lee_house", "baietan_mixc", "canton_customs",
                               "etanfang", "fangcun_tunnel_portal"}:
                alpha = Image.open(root / hero["files"]["day"]).getchannel("A")
                # Keep the clock face clear while preserving dense streets
                # behind it. At MixC protect the entrance steps facing the quay.
                if hero["id"] == "canton_customs":
                    alpha.paste(0, (0, 5, alpha.width, alpha.height))
                if hero["id"] == "baietan_mixc":
                    alpha.paste(0, (0, 0, alpha.width, hero["anchorY"] - 8))
                pad = 2 if hero["id"] in {"baietan_mixc", "etanfang", "fangcun_tunnel_portal"} else 5
                edge = ImageOps.expand(alpha, pad).filter(ImageFilter.MaxFilter(pad * 2 + 1))
                x, y = self.canvas([hero["world"]])[0]
                self.sightlines.paste(edge, (x - hero["anchorX"] - pad, y - hero["anchorY"] - pad), edge)
        self.blocked = self.blocked.filter(ImageFilter.MaxFilter(5))
        draw = ImageDraw.Draw(self.blocked)
        # The quiet side streets have no simulated traffic but their pavement
        # must still stay clear when shops are set back from the bus route.
        for road in roads:
            if road["name"] in {"蓬莱正街", "蓬莱路", "明心路", "花地大道北"} and not road["isTunnel"]:
                draw.line(self.canvas(road["points"]), fill=255, width=7, joint="curve")
        for path in network["roadLanes"] + network["pedestrianPaths"]:
            # Reserve the swept width, including bus corners, bags and group spread.
            for run in surface_runs(path):
                pts = self.canvas(run)
                if len(pts) < 2:
                    continue
                if path.get("roadId") == "enning_rd":
                    ImageDraw.Draw(self.sightlines).line(pts, fill=255, width=7, joint="curve")
                draw.line(pts, fill=255, width=11, joint="curve")
                for x, y in (pts[0], pts[-1]):
                    draw.ellipse((x - 5, y - 5, x + 5, y + 5), fill=255)
        dry = ImageChops.subtract(clip.getchannel("A"), water.getchannel("A"))
        self.blocked = ImageChops.lighter(self.blocked, ImageChops.invert(dry.filter(ImageFilter.MinFilter(5))))

    def canvas(self, pts):
        return [(round(x - self.ox), round(y - self.oy)) for x, y in pts]

    def fit(self, b, accepts):
        x, y = round(b["cx"]), round(b["cy"])
        su, sv = (max(3, min(18, round(b[key]))) for key in ("du", "dv"))
        for _, dx, dy, shrink in OFFSETS:
            du, dv = max(3, su - shrink), max(3, sv - shrink)
            if shrink and shrink > max(su, sv) - 3:
                continue
            mask, w, h = base_mask(du, dv)
            left, top = x + dx - self.ox - w, y + dy - self.oy - h
            area = (left, top, left + mask.width, top + mask.height)
            if left < 0 or top < 0 or area[2] > self.blocked.width or area[3] > self.blocked.height:
                continue
            if ImageChops.multiply(mask, self.blocked.crop(area)).getbbox():
                continue
            candidate = dict(b, cx=x + dx, cy=y + dy, du=du, dv=dv)
            if accepts(candidate):
                self.blocked.paste(255, area, mask)
                return candidate
        return None
