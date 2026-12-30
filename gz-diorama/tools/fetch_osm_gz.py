#!/usr/bin/env python3
"""
Fetch real OpenStreetMap vector geometry for Guangzhou's New Central Axis
(bbox: south=23.100, west=113.305, north=23.151, east=113.338) via public Overpass API mirrors.

Outputs compact raw JSON to:
  gz-diorama/data/osm_guangzhou_raw.json
"""

from __future__ import annotations

import json
import os
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

BBOX = (23.100, 113.305, 23.151, 113.338)  # (south, west, north, east)
BBOX_STR = f"{BBOX[0]},{BBOX[1]},{BBOX[2]},{BBOX[3]}"
WATER_CLIP_STR = "23.092,113.290,23.156,113.352"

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
    "sport",
}

QUERIES = {
    "water_and_islands": f"""
[out:json][timeout:90];
(
  way["natural"="water"]({BBOX_STR});
  relation["natural"="water"]({BBOX_STR});
  way["water"="river"]({BBOX_STR});
  relation["water"="river"]({BBOX_STR});
  way["waterway"~"^(riverbank|river|canal|stream)$"]({BBOX_STR});
  relation["waterway"~"^(riverbank|river|canal)$"]({BBOX_STR});
  way["place"~"^(island|islet)$"]({BBOX_STR});
  relation["place"~"^(island|islet)$"]({BBOX_STR});
  way["name"~"二沙岛|海心沙|浮岛湖|珠江"]({BBOX_STR});
  relation["name"~"二沙岛|海心沙|浮岛湖|珠江"]({BBOX_STR});
);
out geom({WATER_CLIP_STR});
""",
    "parks_and_green": f"""
[out:json][timeout:90];
(
  way["leisure"~"^(park|garden|stadium|pitch|sports_centre)$"]({BBOX_STR});
  relation["leisure"~"^(park|garden|stadium|pitch|sports_centre)$"]({BBOX_STR});
  way["landuse"~"^(grass|recreation_ground|meadow|forest|village_green)$"]({BBOX_STR});
  relation["landuse"~"^(grass|recreation_ground|meadow|forest)$"]({BBOX_STR});
  way["name"~"花城广场|天河体育|海心沙|二沙岛|艺术公园|传祺公园|宏城公园|广州塔广场|东站绿化"]({BBOX_STR});
  relation["name"~"花城广场|天河体育|海心沙|二沙岛|艺术公园|传祺公园|宏城公园|广州塔广场|东站绿化"]({BBOX_STR});
);
out geom({BBOX_STR});
""",
    "roads_bridges_tram": f"""
[out:json][timeout:90];
(
  way["highway"~"^(motorway|motorway_link|trunk|trunk_link|primary|primary_link|secondary|secondary_link|tertiary|tertiary_link)$"]({BBOX_STR});
  way["highway"]["bridge"="yes"]({BBOX_STR});
  way["railway"="tram"]({BBOX_STR});
  way["name"~"海心桥|广州大桥|猎德大桥|海心沙.*桥"]({BBOX_STR});
);
out geom({BBOX_STR});
""",
    "buildings": f"""
[out:json][timeout:120];
(
  way["building"]({BBOX_STR});
  relation["building"]({BBOX_STR});
  way["building:part"]["name"]({BBOX_STR});
  way["man_made"="tower"]({BBOX_STR});
  node["man_made"="tower"]["name"~"广州塔|帆屏|桅杆"]({BBOX_STR});
  way["name"~"中信广场|天环|天河城|正佳|国际金融中心|周大福|少年宫|广州图书馆|广州大剧院|广东省博物馆|广州塔|广州艺术博物院|广州美术馆|琶醍|天河体育"]({BBOX_STR});
  relation["name"~"中信广场|天环|天河城|正佳|国际金融中心|周大福|少年宫|广州图书馆|广州大剧院|广东省博物馆|广州塔|广州艺术博物院|广州美术馆|琶醍|天河体育"]({BBOX_STR});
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
                "User-Agent": "PixelCityGuangzhouDiorama/1.0 (local research script)",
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
                print(f"[{label}] OK from {mirror}: {len(elems)} elements ({len(raw)/1024:.1f} KB)", flush=True)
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
    out_path = root / "data" / "osm_guangzhou_raw.json"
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
