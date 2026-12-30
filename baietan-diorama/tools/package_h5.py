#!/usr/bin/env python3
"""Validate both Guangzhou scenes and package the project site or local Baietan previews."""
import argparse
from base64 import b64decode, b64encode
from hashlib import sha256
from pathlib import Path
import re
import subprocess
import sys
from tempfile import NamedTemporaryFile, TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

TOOLS = Path(__file__).resolve().parent
DIORAMA = TOOLS.parent
ROOT = DIORAMA.parent
AXIS = ROOT / "gz-diorama"
SKILL = ROOT / ".agents/skills/pixel-city"
CHECKER = SKILL / "scripts/check.py"
TRACKS = (AXIS / "assets/music/pearl-river-48s.mp3", DIORAMA / "audio/xiguan-tea-48s.mp3")
MAPS = ("gz.json", "xiguan.json")
HOSTED_FILES = {"index.html", "offline.html", *MAPS, *(track.name for track in TRACKS)}


def run(*cmd):
    subprocess.run(cmd, cwd=ROOT, check=True)


def archive(path, entries):
    with ZipFile(path, "w") as z:
        for name, content in sorted(entries.items()):
            info = ZipInfo(name)
            info.create_system = 3
            info.external_attr = 0o100644 << 16
            z.writestr(info, content, compress_type=ZIP_DEFLATED, compresslevel=9)
    with ZipFile(path) as z:
        if {key: z.read(key) for key in z.namelist()} != entries:
            raise ValueError(f"{path.name} 解包内容不一致")


def publish(path, content):
    path.parent.mkdir(parents=True, exist_ok=True)
    with NamedTemporaryFile(dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        f.write(content)
    try:
        temp.chmod(0o644)
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)
    print(f"OK    {path.relative_to(ROOT)}  {len(content):,} bytes")


def check_players(axis_page, page, dual_page):
    # The portable checker inspects city-data. Match both slots to checked standalone
    # exports so a missing, swapped or outdated second scene cannot pass unnoticed.
    scene = re.compile(rb'<script type="application/json" id="(city-data[^"]*)">([^<]+)</script>')
    expected = []
    for name, html in [(b"city-data", axis_page), (b"city-data-baietan", page)]:
        blocks = scene.findall(html)
        if len(blocks) != 1 or blocks[0][0] != b"city-data":
            raise ValueError("单场景导出的 city-data 不完整")
        expected.append((name, blocks[0][1]))
    if scene.findall(dual_page) != expected:
        raise ValueError("双场景地图与新中轴、白鹅潭独立导出不一致")

    # A structurally valid MP3 could be a previous arrangement or the short film edit.
    axis, baietan = (track.read_bytes() for track in TRACKS)
    depth = (DIORAMA / "assets/fabric/facade_depth.png").read_bytes()
    for name, html, tracks in [("白鹅潭", page, [baietan]), ("双场景", dual_page, [axis, baietan])]:
        embedded = re.findall(rb'data-track="data:audio/mpeg;base64,([^"]+)"', html)
        if [b64decode(track, validate=True) for track in embedded] != tracks:
            raise ValueError(f"{name}内嵌配乐与场景音轨不一致")
        masks = re.findall(rb'"facadeDepth":"data:image/png;base64,([^"]+)"', html)
        if len(masks) != 1 or b64decode(masks[0], validate=True) != depth:
            raise ValueError(f"{name}页面的建筑遮挡图缺失或与白鹅潭源文件不一致")
    return expected, (axis, baietan)


def hosted_files(offline, scenes, tracks):
    """Extract the four large payloads from the already verified offline player."""
    files = {"offline.html": offline}
    shell = offline

    def asset(name, data):
        files[name] = data
        return f"./{name}?v={sha256(data).hexdigest()[:12]}".encode()

    for name, (scene_id, data) in zip(MAPS, scenes, strict=True):
        tag = b' id="' + scene_id + b'"'
        embedded = tag + b'>' + data + b'</script>'
        external = tag + b' data-src="' + asset(name, data) + b'"></script>'
        if shell.count(embedded) != 1:
            raise ValueError(f"找不到唯一的地图 {name}")
        shell = shell.replace(embedded, external, 1)

    for path, data in zip(TRACKS, tracks, strict=True):
        embedded = b'data-track="data:audio/mpeg;base64,' + b64encode(data) + b'"'
        if shell.count(embedded) != 1:
            raise ValueError(f"找不到唯一的配乐 {path.name}")
        shell = shell.replace(embedded, b'data-track="' + asset(path.name, data) + b'"', 1)

    if b"data:image/png;base64," in shell or b"data:audio/" in shell:
        raise ValueError("托管入口仍含地图或音频数据")
    files["index.html"] = shell  # Publish the entry point last, after its dependencies.
    if set(files) != HOSTED_FILES:
        raise ValueError("托管版文件清单不完整")
    return files


def package_skill(stage, standalone_zip):
    run(sys.executable, "-B", CHECKER, SKILL)
    skill_zip = stage / "pixel-city.zip"
    archive(skill_zip, {p.relative_to(SKILL.parent).as_posix(): p.read_bytes()
                        for p in SKILL.rglob("*") if p.is_file()})
    run(sys.executable, "-B", CHECKER, skill_zip)
    # The isolated checker's negative fixtures expect the standalone city/main.js entry.
    run(sys.executable, "-B", AXIS / "tools/test_package.py", skill_zip, standalone_zip)
    return skill_zip


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--project", action="store_true", help="Publish the dual player at the repository root")
    flags = parser.add_mutually_exclusive_group()
    flags.add_argument("--check", action="store_true", help="Check in a temporary directory only")
    flags.add_argument("--site-only", action="store_true", help="Update the site without publishing ZIPs")
    args = parser.parse_args()

    base = ROOT if args.project else DIORAMA
    site, release = base / "dist", base / "release"
    allowed = HOSTED_FILES if args.project else {"index.html", "guangzhou-dual.html"}
    if not args.check:
        if site.is_symlink():
            raise ValueError(f"dist 不可为符号链接 {site}")
        if site.exists():
            extras = [p.name for p in site.iterdir() if p.name not in allowed or not p.is_file() or p.is_symlink()]
            if extras:
                raise ValueError(f"dist 必须为独立站点目录，未改动已有内容 {extras}")

    cities = [AXIS, DIORAMA] if args.project else [DIORAMA]
    for city in cities:
        for module in sorted((city / "web").rglob("*.js")):
            run("node", "--check", module)
    tests = [test for city in cities for test in sorted((city / "tools").glob("test_*.mjs"))]
    run("node", "--test", *tests)

    with TemporaryDirectory(prefix="guangzhou-h5-") as folder:
        stage = Path(folder)
        axis = stage / "axis.html"
        index = stage / "baietan.html"
        dual = stage / "guangzhou-dual.html"
        dual_zip = stage / "guangzhou-dual-h5.zip"
        run("node", AXIS / "tools/export_h5.mjs", axis)
        run("node", TOOLS / "export_h5.mjs", index)
        run("node", TOOLS / "export_dual_h5.mjs", dual, dual_zip)
        run(sys.executable, "-B", CHECKER, axis, index, dual, dual_zip)

        page, dual_page = index.read_bytes(), dual.read_bytes()
        scenes, tracks = check_players(axis.read_bytes(), page, dual_page)
        if args.project:
            outputs = {site / name: data for name, data in hosted_files(dual_page, scenes, tracks).items()}
        else:
            outputs = {site / "index.html": page, site / dual.name: dual_page}
        if not args.site_only:
            site_zip = stage / "baietan-h5.zip"
            archive(site_zip, {"index.html": page})
            run(sys.executable, "-B", CHECKER, site_zip)
            if args.project:
                skill_zip = package_skill(stage, site_zip)
                outputs[release / skill_zip.name] = skill_zip.read_bytes()
                outputs[release / "guangzhou-h5.zip"] = dual_zip.read_bytes()
            else:
                outputs[release / site_zip.name] = site_zip.read_bytes()
                outputs[release / dual_zip.name] = dual_zip.read_bytes()
        if not args.check:
            for path, data in outputs.items():
                publish(path, data)

    print("PASS  广州双场景地图、配乐与 H5 校验通过。")


if __name__ == "__main__":
    # Share the original Guangzhou exporter's per-checkout lock.
    sys.path.insert(0, str(AXIS / "tools"))
    from build_lock import city_build

    try:
        with city_build():
            main()
    except subprocess.CalledProcessError as exc:
        sys.exit(exc.returncode)
    except (ValueError, OSError) as exc:
        sys.exit(f"FAIL  {exc}")
