#!/usr/bin/env python3
"""
Fetch real OpenStreetMap vector geometry for Guangzhou Liwan:
Baietan - Shamian Island - Huangsha - Enning Rd / Yongqingfang
(bbox: south=23.097, west=113.222, north=23.122, east=113.252) via Overpass API.

Outputs compact raw JSON to:
  baietan-diorama/data/osm_baietan_raw.json
"""

from __future__ import annotations

import json
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BBOX = (23.097, 113.222, 23.122, 113.252)  # (south, west, north, east)
BBOX_STR = f"{BBOX[0]},{BBOX[1]},{BBOX[2]},{BBOX[3]}"
WATER_CLIP_STR = "23.090,113.214,23.128,113.260"

MIRRORS = [
    "https://overpass-api.de/api/interpreter",
    "https://lz4.overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
]

KEEP_TAGS = {
    "name",
    "name:zh",
    "name:en",
    "natural",
    "water",
    "waterway",
    "place",
    "leisure",
    "landuse",
    "highway",
    "railway",
    "route",
    "bridge",
    "tunnel",
    "layer",
    "lanes",
    "oneway",
    "building",
    "building:levels",
    "building:part",
    "height",
    "roof:shape",
    "tourism",
    "amenity",
    "man_made",
    "historic",
    "heritage",
    "addr:street",
    "width",
}

QUERIES = {
    "water_and_islands": f"""
[out:json][timeout:90];
(
  way["natural"="water"]({BBOX_STR});
  relation["natural"="water"]({BBOX_STR});
  way["water"~"^(river|canal|pond|lake|basin)$"]({BBOX_STR});
  relation["water"~"^(river|canal|pond|lake|basin)$"]({BBOX_STR});
  way["waterway"~"^(riverbank|river|canal|stream|ditch)$"]({BBOX_STR});
  relation["waterway"~"^(riverbank|river|canal)$"]({BBOX_STR});
  way["place"~"^(island|islet)$"]({BBOX_STR});
  relation["place"~"^(island|islet)$"]({BBOX_STR});
  way["man_made"="pier"]({BBOX_STR});
  node["amenity"="ferry_terminal"]({BBOX_STR});
  way["amenity"="ferry_terminal"]({BBOX_STR});
  way["name"~"珠江|白鹅潭|沙面|沙基涌|荔枝湾|花地河"]({BBOX_STR});
  relation["name"~"珠江|白鹅潭|沙面|沙基涌|荔枝湾|花地河"]({BBOX_STR});
);
out geom({WATER_CLIP_STR});
""",
    "parks_and_green": f"""
[out:json][timeout:90];
(
  way["leisure"~"^(park|garden|stadium|pitch|sports_centre|playground)$"]({BBOX_STR});
  relation["leisure"~"^(park|garden|stadium|pitch|sports_centre)$"]({BBOX_STR});
  way["landuse"~"^(grass|recreation_ground|meadow|forest|village_green)$"]({BBOX_STR});
  relation["landuse"~"^(grass|recreation_ground|meadow|forest)$"]({BBOX_STR});
  way["place"="square"]({BBOX_STR});
  way["name"~"沙面公园|文化公园|白鹅潭|花地滨江|永庆坊|荔枝湾|粤剧"]({BBOX_STR});
  relation["name"~"沙面公园|文化公园|白鹅潭|花地滨江|永庆坊|荔枝湾|粤剧"]({BBOX_STR});
);
out geom({BBOX_STR});
""",
    "roads_bridges_tunnels": f"""
[out:json][timeout:90];
(
  way["highway"~"^(motorway|motorway_link|trunk|trunk_link|primary|primary_link|secondary|secondary_link|tertiary|tertiary_link|residential|unclassified|pedestrian|living_street)$"]({BBOX_STR});
  way["highway"]["bridge"]({BBOX_STR});
  way["highway"]["tunnel"]({BBOX_STR});
  way["railway"~"^(rail|preserved|abandoned|disused)$"]({BBOX_STR});
  way["name"~"六二三|内环|人民桥|珠江隧道|芳村大道|白鹅潭|恩宁路|黄沙大道|丛桂路|宝华路|多宝路|沙面|叠月桥|月亮桥|沿江西|长堤"]({BBOX_STR});
);
out geom({BBOX_STR});
""",
    "buildings": f"""
[out:json][timeout:120];
(
  way["building"]({BBOX_STR});
  relation["building"]({BBOX_STR});
  way["building:part"]({BBOX_STR});
  node["name"~"白天鹅|沙面堂|汇丰|露德圣母|人民桥|粤海关|南方大厦|领展|西城都荟|黄沙码头|铁路博物馆|八和会馆|永庆坊|李小龙|粤剧艺术博物馆|万象城|鹅潭坊|白鹅潭大湾区艺术中心|信义会馆|芳村"]({BBOX_STR});
  way["name"~"白天鹅|沙面堂|汇丰|露德圣母|人民桥|粤海关|南方大厦|领展|西城都荟|黄沙码头|铁路博物馆|八和会馆|永庆坊|李小龙|粤剧艺术博物馆|万象城|鹅潭坊|白鹅潭大湾区艺术中心|信义会馆|芳村"]({BBOX_STR});
  relation["name"~"白天鹅|沙面堂|汇丰|露德圣母|人民桥|粤海关|南方大厦|领展|西城都荟|黄沙码头|铁路博物馆|八和会馆|永庆坊|李小龙|粤剧艺术博物馆|万象城|鹅潭坊|白鹅潭大湾区艺术中心|信义会馆|芳村"]({BBOX_STR});
);
out geom({BBOX_STR});
""",
}


def query_overpass(query: str, label: str) -> dict:
    payload = urllib.parse.urlencode({"data": query.strip()}).encode("utf-8")
    last_err = None
    for mirror in MIRRORS:
        print(f"[{label}] Querying {mirror} ...", flush=True)
        req = urllib.request.Request(
            mirror,
            data=payload,
            headers={
                "User-Agent": "PixelCityBaietanDiorama/1.0 (local research script)",
                "Accept": "application/json",
                "Content-Type": "application/x-www-form-urlencoded; charset=UTF-8",
            },
            method="POST",
        )
        try:
            with urllib.request.urlopen(req, timeout=130) as resp:
                raw = resp.read()
                data = json.loads(raw.decode("utf-8"))
                elems = data.get("elements", [])
                print(
                    f"[{label}] OK from {mirror}: {len(elems)} elements ({len(raw)/1024:.1f} KB)",
                    flush=True,
                )
                return data
        except (urllib.error.URLError, urllib.error.HTTPError, TimeoutError, json.JSONDecodeError) as exc:
            print(f"[{label}] Mirror {mirror} failed: {exc}", flush=True)
            last_err = exc
            time.sleep(2.0)
    raise RuntimeError(f"All Overpass mirrors failed for {label}: {last_err}")


def compact_geom(geom: list[dict | None] | None) -> list[list[float]]:
    if not geom:
        return []
    return [
        [round(pt["lat"], 6), round(pt["lon"], 6)]
        for pt in geom
        if isinstance(pt, dict) and "lat" in pt and "lon" in pt
    ]


def compact_element(el: dict) -> dict | None:
    tags = {k: v for k, v in el.get("tags", {}).items() if k in KEEP_TAGS}
    out: dict = {
        "type": el["type"],
        "id": el["id"],
        "tags": tags,
    }
    if el["type"] == "node":
        if "lat" not in el or "lon" not in el:
            return None
        out["lat"] = round(el["lat"], 6)
        out["lon"] = round(el["lon"], 6)
        return out
    if "center" in el and el["center"]:
        out["center"] = [round(el["center"]["lat"], 6), round(el["center"]["lon"], 6)]
    if el["type"] == "way":
        g = compact_geom(el.get("geometry"))
        if not g:
            return None
        out["geometry"] = g
        return out
    if el["type"] == "relation":
        members = []
        for m in el.get("members", []):
            g = compact_geom(m.get("geometry"))
            if g:
                members.append({
                    "role": m.get("role", ""),
                    "type": m.get("type", ""),
                    "ref": m.get("ref"),
                    "geometry": g,
                })
        if not members:
            return None
        out["members"] = members
        return out
    return None


def main() -> int:
    root = Path(__file__).resolve().parents[1]
    out_path = root / "data" / "osm_baietan_raw.json"
    out_path.parent.mkdir(parents=True, exist_ok=True)

    result = {
        "meta": {
            "source": "OpenStreetMap via Overpass API",
            "license": "ODbL (OpenStreetMap contributors)",
            "bbox": {
                "south": BBOX[0],
                "west": BBOX[1],
                "north": BBOX[2],
                "east": BBOX[3],
            },
            "fetchedAtUtc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        },
        "layers": {},
    }

    for layer_name, q in QUERIES.items():
        data = query_overpass(q, layer_name)
        seen: set[tuple[str, int]] = set()
        compacted = []
        for el in data.get("elements", []):
            key = (el.get("type", ""), int(el.get("id", 0)))
            if key in seen:
                continue
            seen.add(key)
            c = compact_element(el)
            if c is not None:
                compacted.append(c)
        result["layers"][layer_name] = compacted
        print(f"[{layer_name}] Stored {len(compacted)} compacted elements", flush=True)
        time.sleep(1.5)

    with out_path.open("w", encoding="utf-8") as f:
        json.dump(result, f, ensure_ascii=False, separators=(",", ":"))

    size_mb = out_path.stat().st_size / (1024 * 1024)
    print(f"\nSaved {out_path} ({size_mb:.2f} MB)")
    for k, v in result["layers"].items():
        print(f"  - {k}: {len(v)} elements")
    return 0


if __name__ == "__main__":
    sys.exit(main())
