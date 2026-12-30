#!/usr/bin/env python3
"""Sync generated Guangzhou diorama data & PNG assets into gz-diorama/godot/.

Copies runtime JSON (`world.json`, `districts/*.json`) and `assets/iso/`
(including `tiles/`, `landmarks/`, `fabric/`, `manifest.json`; excluding
`smoke/` and large raw OSM build-only files) into `gz-diorama/godot/` with
zero symlinks so the Godot project is 100% self-contained on macOS & Linux.
"""
from __future__ import annotations

import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GODOT_DIR = ROOT / "godot"

EXCLUDE_DATA_FILES = {"osm_guangzhou_raw.json", "osm_projected.json", "flank_landmarks_spec.json"}


def sync_tree(
    src: Path,
    dst: Path,
    exclude_dirs: set[str] | None = None,
    exclude_files: set[str] | None = None,
) -> int:
    exclude_dirs = exclude_dirs or set()
    exclude_files = exclude_files or set()
    if not src.exists():
        return 0
    dst.mkdir(parents=True, exist_ok=True)
    copied = 0
    expected: set[Path] = set()

    for path in sorted(src.rglob("*")):
        rel = path.relative_to(src)
        if any(part in exclude_dirs for part in rel.parts):
            continue
        target = dst / rel
        if path.is_dir():
            target.mkdir(parents=True, exist_ok=True)
            continue
        if path.name in exclude_files or path.suffix in (".planes", ".import"):
            continue
        expected.add(rel)
        target.parent.mkdir(parents=True, exist_ok=True)
        if (
            not target.exists()
            or target.stat().st_size != path.stat().st_size
            or target.read_bytes() != path.read_bytes()
        ):
            shutil.copy2(path, target)
            copied += 1

    # Remove stale files in dst (preserve Godot .import and .uid files)
    for path in sorted(dst.rglob("*"), reverse=True):
        if path.is_dir():
            try:
                path.rmdir()
            except OSError:
                pass
            continue
        if path.suffix in (".import", ".uid"):
            continue
        rel = path.relative_to(dst)
        if rel not in expected:
            path.unlink()

    return copied


def main() -> int:
    data_n = sync_tree(
        ROOT / "data",
        GODOT_DIR / "data",
        exclude_files=EXCLUDE_DATA_FILES,
    )
    assets_n = sync_tree(
        ROOT / "assets" / "iso",
        GODOT_DIR / "assets" / "iso",
        exclude_dirs={"smoke"},
    )
    total_pngs = len(list((GODOT_DIR / "assets" / "iso").rglob("*.png")))
    fabric_pngs = len(list((GODOT_DIR / "assets" / "iso" / "fabric").rglob("*.png"))) if (GODOT_DIR / "assets" / "iso" / "fabric").exists() else 0
    print(
        f"[sync_godot_assets] Synced {data_n} data file(s), {assets_n} asset file(s) "
        f"(total {total_pngs} PNGs in godot/assets/iso, incl. {fabric_pngs} fabric PNGs)"
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
