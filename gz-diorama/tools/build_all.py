#!/usr/bin/env python3
"""Master build runner for Guangzhou Afterbloom Paper Diorama (OSM v2 pipeline).

Runs all art generators cleanly in order:
  1. `tools/build_osm_terrain.py`                (--only terrain)      -> 5 1792x1152 terrain plates + diorama_canvas.aseprite
  2. `tools/build_osm_city_fabric.py`            (--only fabric)       -> depth-banded real OSM context buildings + fabric/manifest.json
  3. `aseprite/scripts_iso/build_gz_north.lua`   (--only north)        -> core northern & CBD hero landmarks
  4. `aseprite/scripts_iso/build_gz_south.lua`   (--only south)        -> core southern & Pearl River hero landmarks
  5. `aseprite/scripts_iso/build_gz_flanks_north.lua` (--only flanks_north) -> 15 K3.2 north/west flank landmarks (F01-F15)
  6. `aseprite/scripts_iso/build_gz_flanks_south.lua` (--only flanks_south) -> 10 K3.2 east/south flank landmarks (F16-F25)

Unpacks `.planes` from Lua builders into layered `.aseprite` masters and crisp RGBA PNGs,
validates binary alpha & 1:1 day/normal parity, and merges metadata into `assets/iso/manifest.json`.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
import time
from pathlib import Path
from struct import pack, unpack
from zlib import compress

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS_DIR = ROOT / "aseprite" / "scripts_iso"
TOOLS_DIR = ROOT / "tools"
ASSETS_ISO = ROOT / "assets" / "iso"
ASE_ISO = ROOT / "aseprite" / "iso"
MANIFEST_PATH = ASSETS_ISO / "manifest.json"
RASTER_LUA = TOOLS_DIR / "raster.lua"
DEFAULT_SHIM = TOOLS_DIR / "lua54_runner.py"


def _ase_chunk(code: int, data: bytes) -> bytes:
    return pack("<IH", 6 + len(data), code) + data


def unpack_planes(path: Path) -> Path:
    """Convert `.planes` into a flattened RGBA PNG or single-frame layered .aseprite."""
    target = path.with_suffix("")
    target.parent.mkdir(parents=True, exist_ok=True)
    with path.open("rb") as stream:
        header_bytes = stream.read(6)
        if len(header_bytes) != 6:
            raise ValueError(f"Truncated planes header: {path}")
        w, h, count = unpack("<HHH", header_bytes)
        expected_bytes = w * h * 4
        if count == 0:
            raw = stream.read(expected_bytes)
            if len(raw) != expected_bytes:
                raise ValueError(f"Truncated PNG plane in {path}")
            Image.frombytes("RGBA", (w, h), raw).save(target, optimize=False)
            return target

        layers, cels = [], []
        for idx in range(count):
            visible, name_len = unpack("<BH", stream.read(3))
            name = stream.read(name_len)
            plane = stream.read(expected_bytes)
            if len(plane) != expected_bytes:
                raise ValueError(f"Truncated layer {idx} in {path}")
            layers.append(
                _ase_chunk(
                    0x2004,
                    pack("<6HB3xH", visible | 2, 0, 0, 0, 0, 0, 255, name_len) + name,
                )
            )
            cels.append(
                _ase_chunk(
                    0x2005,
                    pack("<HhhBHh5xHH", idx, 0, 0, 255, 2, 0, w, h) + compress(plane),
                )
            )

    body = b"".join(layers + cels)
    frame = pack("<IHHH2xI", 16 + len(body), 0xF1FA, 2 * count, 100, 2 * count) + body
    header = pack(
        "<I5HIH12xHBB", 128 + len(frame), 0xA5E0, 1, w, h, 32, 1, 100, 256, 1, 1
    )
    target.write_bytes(header.ljust(128, b"\0") + frame)
    return target


def validate_triple(day_path: Path, norm_path: Path, emit_path: Path | None) -> list[str]:
    """Verify binary alpha, day/normal 1:1 alpha parity, and emit-inside-day."""
    errors: list[str] = []
    with Image.open(day_path) as d_im, Image.open(norm_path) as n_im:
        d = d_im.convert("RGBA")
        n = n_im.convert("RGBA")
        if d.size != n.size:
            errors.append(f"{day_path.name}: size mismatch with normal {d.size} vs {n.size}")
            return errors
        da = d.getchannel("A").tobytes()
        na = n.getchannel("A").tobytes()
        if any(a not in (0, 255) for a in da):
            errors.append(f"{day_path.name}: contains partial alpha")
        if da != na:
            errors.append(f"{day_path.name}: alpha mismatch against {norm_path.name}")
        if emit_path and emit_path.exists():
            with Image.open(emit_path) as e_im:
                e = e_im.convert("RGBA")
                if e.size != d.size:
                    errors.append(f"{emit_path.name}: size mismatch with day {e.size} vs {d.size}")
                else:
                    ea = e.getchannel("A").tobytes()
                    if any(a not in (0, 255) for a in ea):
                        errors.append(f"{emit_path.name}: contains partial alpha")
                    if any(ea[i] > 0 and da[i] == 0 for i in range(len(da))):
                        errors.append(f"{emit_path.name}: has glowing pixels outside opaque day silhouette")
    return errors


def _matches_filter(name: str, tokens: list[str]) -> bool:
    low = name.lower()
    short = low.removeprefix("build_")
    core = short.removeprefix("gz_").removeprefix("osm_")
    for tok in tokens:
        if tok in (low, short, core):
            return True
        if tok == "terrain" and "terrain" in short:
            return True
        if tok == "fabric" and "fabric" in short:
            return True
        if tok == "flanks" and "flanks" in short:
            return True
    return False


def resolve_stages(only_filters: list[str] | None, include_smoke: bool) -> tuple[list[Path], list[Path]]:
    osm_terrain = TOOLS_DIR / "build_osm_terrain.py"
    osm_fabric = TOOLS_DIR / "build_osm_city_fabric.py"
    py_candidates = [p for p in (osm_terrain, osm_fabric) if p.exists()]
    lua_candidates = sorted(SCRIPTS_DIR.glob("build_*.lua"))

    if only_filters:
        tokens: list[str] = []
        for item in only_filters:
            for part in item.split(","):
                p = part.strip().lower()
                if p:
                    tokens.append(p)
        py_sel = [p for p in py_candidates if _matches_filter(p.stem, tokens)]
        lua_sel = [
            s for s in lua_candidates
            if _matches_filter(s.stem, tokens)
            and not (s.stem == "build_gz_terrain" and osm_terrain in py_sel)
        ]
        if not py_sel and not lua_sel:
            avail = ", ".join(p.stem for p in [*py_candidates, *lua_candidates])
            raise SystemExit(f"No builders matched --only={tokens}. Available: {avail}")
        return py_sel, lua_sel

    py_sel = list(py_candidates)
    lua_sel = []
    for s in lua_candidates:
        if s.stem == "build_smoke" and not include_smoke:
            continue
        # Prefer real OSM Python terrain generator when present
        if s.stem == "build_gz_terrain" and osm_terrain.exists():
            continue
        lua_sel.append(s)

    def sort_key(p: Path) -> tuple[int, str]:
        name = p.stem.lower()
        if "terrain" in name:
            return (0, name)
        if name == "build_gz_north":
            return (1, name)
        if name == "build_gz_south":
            return (2, name)
        if "flanks_north" in name:
            return (3, name)
        if "flanks_south" in name:
            return (4, name)
        if "smoke" in name:
            return (9, name)
        return (5, name)

    return py_sel, sorted(lua_sel, key=sort_key)


def resolve_lua_command(lua_override: str | None) -> list[str]:
    if lua_override:
        return [lua_override]
    exe = shutil.which("lua5.4")
    if exe:
        return [exe]
    return [sys.executable, "-B", str(DEFAULT_SHIM)]


def load_manifest() -> dict:
    if MANIFEST_PATH.exists():
        try:
            data = json.loads(MANIFEST_PATH.read_text(encoding="utf-8"))
            if isinstance(data, dict):
                data.setdefault("sprites", {})
                data.setdefault("plates", {})
                return data
        except json.JSONDecodeError:
            pass
    return {
        "version": 2,
        "generatedAt": "",
        "palette": "aseprite/palettes/gz_paper.gpl",
        "sprites": {},
        "plates": {},
    }


def merge_metadata(manifest: dict, meta_files: list[Path]) -> list[str]:
    errors: list[str] = []
    for meta_path in sorted(meta_files):
        entry = json.loads(meta_path.read_text(encoding="utf-8"))
        kind = entry.get("kind", "sprite")
        entry_id = entry["id"]
        if kind == "plate":
            manifest["plates"][entry_id] = entry
        else:
            manifest["sprites"][entry_id] = entry
            files = entry.get("files", {})
            day_rel = files.get("day")
            norm_rel = files.get("normal")
            emit_rel = files.get("emit")
            if day_rel and norm_rel:
                day_p = ROOT / day_rel
                norm_p = ROOT / norm_rel
                emit_p = (ROOT / emit_rel) if emit_rel else None
                if day_p.exists() and norm_p.exists():
                    errors.extend(validate_triple(day_p, norm_p, emit_p))
        meta_path.unlink()

    # Register OSM terrain plates if built by build_osm_terrain.py without a .meta.json
    gnd = ASSETS_ISO / "tiles" / "diorama_ground_day.png"
    if gnd.exists():
        with Image.open(gnd) as im:
            pw, ph = im.size
        manifest["plates"]["diorama_canvas"] = {
            "kind": "plate",
            "id": "diorama_canvas",
            "width": pw,
            "height": ph,
            "files": {
                "master": "aseprite/iso/diorama_canvas.aseprite",
                "ground_day": "assets/iso/tiles/diorama_ground_day.png",
                "ground_normal": "assets/iso/tiles/diorama_ground_n.png",
                "river_bed": "assets/iso/tiles/diorama_river_bed.png",
                "river_mask": "assets/iso/tiles/diorama_river_mask.png",
                "island_clip": "assets/iso/tiles/diorama_island_clip.png",
            },
        }

    # Record fabric manifest link if present
    fabric_man = ASSETS_ISO / "fabric" / "manifest.json"
    if fabric_man.exists():
        manifest["fabricManifest"] = "assets/iso/fabric/manifest.json"

    manifest["generatedAt"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    return errors


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--only",
        action="append",
        help="Filter builders by substring/stem (e.g. terrain, fabric, north, south).",
    )
    parser.add_argument("--include-smoke", action="store_true")
    parser.add_argument("--lua", help="Override Lua 5.4 executable path.")
    parser.add_argument("--no-validate", action="store_true")
    args = parser.parse_args(argv)

    for folder in (
        ASE_ISO,
        ASSETS_ISO / "tiles",
        ASSETS_ISO / "landmarks",
        ASSETS_ISO / "fabric",
        ASSETS_ISO / "sprites",
    ):
        folder.mkdir(parents=True, exist_ok=True)

    py_scripts, lua_scripts = resolve_stages(args.only, args.include_smoke)
    t0 = time.monotonic()

    # 1. Python OSM builders (terrain & city fabric)
    for py_script in py_scripts:
        print(f"[build_all] Running Python builder: {py_script.stem}")
        subprocess.run([sys.executable, "-B", str(py_script)], cwd=ROOT, check=True)

    # 2. Lua 5.4 hero landmark builders
    png_count = 0
    ase_count = 0
    if lua_scripts:
        lua_cmd = resolve_lua_command(args.lua)
        rel_scripts = [str(s.relative_to(ROOT)) for s in lua_scripts]
        print(f"[build_all] Running {len(rel_scripts)} Lua builder(s): {', '.join(s.stem for s in lua_scripts)}")
        subprocess.run([*lua_cmd, str(RASTER_LUA), *rel_scripts], cwd=ROOT, check=True)

        for plane_path in sorted(ROOT.rglob("*.planes")):
            out_path = unpack_planes(plane_path)
            plane_path.unlink()
            if out_path.suffix == ".png":
                png_count += 1
            elif out_path.suffix == ".aseprite":
                ase_count += 1

    meta_files = sorted(ASSETS_ISO.rglob("*.meta.json"))
    manifest = load_manifest()
    errors = merge_metadata(manifest, meta_files)

    MANIFEST_PATH.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST_PATH.write_text(
        json.dumps(manifest, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )

    dt = time.monotonic() - t0
    if errors and not args.no_validate:
        for err in errors:
            sys.stderr.write(f"[ERROR] {err}\n")
        return 1

    total_pngs = len(list(ASSETS_ISO.rglob("*.png")))
    print(
        f"[build_all] PASS ({dt:.2f}s) -> {len(py_scripts)} Python + {len(lua_scripts)} Lua stage(s), "
        f"{ase_count} Lua .aseprite, {png_count} Lua PNGs, total {total_pngs} PNGs in assets/iso"
    )
    return 0


if __name__ == "__main__":
    from build_lock import city_build
    with city_build():
        sys.exit(main())
