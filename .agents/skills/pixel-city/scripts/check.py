#!/usr/bin/env python3
"""Validate a Pixel City skill or single-file site. Python 3.10+, no network or extraction."""
import argparse
import base64
from html.parser import HTMLParser
import json
import math
from pathlib import Path
import posixpath
import re
import stat
import struct
import sys
from zipfile import BadZipFile, ZipFile
import zlib


SKILL_FILES = {
    "SKILL.md", "agents/openai.yaml", "scripts/check.py",
    "references/map.md", "references/simulation.md",
    "references/music.md", "references/h5.md",
}
SITE_FILES = {"index.html"}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def inventory(names, expected):
    diff = (expected - names, names - expected)
    require(not any(diff), f"缺少 {sorted(diff[0])}，多出 {sorted(diff[1])}")


def skill(files):
    inventory(set(files), SKILL_FILES)
    docs = {name: data.decode("utf-8") for name, data in files.items()}
    header = docs["SKILL.md"].split("---\n", 2)
    require(len(header) == 3 and not header[0] and "name: pixel-city" in header[1].splitlines()
            and re.search(r"^description:\s*\S+", header[1], re.M), "SKILL.md 的名称或描述无效")
    ui = docs["agents/openai.yaml"]
    require("$pixel-city " in ui and "short_description:" in ui, "技能入口元数据缺失")
    pending = ["SKILL.md"]
    seen = set()
    while pending:
        name = pending.pop()
        if name in seen:
            continue
        seen.add(name)
        require(docs[name].strip(), f"{name} 为空")
        if not name.endswith(".md"):
            continue
        for dest in re.findall(r"\]\(([^)]+)\)", docs[name]):
            if dest.startswith(("https://", "#")):
                continue
            target = posixpath.normpath(posixpath.join(posixpath.dirname(name), dest.split("#")[0]))
            require(target in files, f"{name} 失效引用 {dest}")
            pending.append(target)
    inventory(seen, SKILL_FILES - {"agents/openai.yaml"})
    compile(docs["scripts/check.py"], "scripts/check.py", "exec")
    return f"技能 {len(files)} 个文件，入口与本地引用完整"


def inline(uri, mime, label):
    require(isinstance(uri, str) and uri.startswith(f"data:{mime};base64,"), f"{label} 未内嵌 {mime}")
    try:
        data = base64.b64decode(uri.split(",", 1)[1], validate=True)
    except ValueError as exc:
        raise ValueError(f"{label} 的 Base64 损坏") from exc
    require(data, f"{label} 为空")
    return data


def png(uri, label):
    data = inline(uri, "image/png", label)
    require(data.startswith(b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"), f"{label} 的 PNG 文件头损坏")
    size = struct.unpack_from(">II", data, 16)
    pos, image = 8, False
    while pos + 12 <= len(data):
        length, kind = struct.unpack_from(">I4s", data, pos)
        end = pos + 8 + length
        require(end + 4 <= len(data) and zlib.crc32(data[pos+4:end]) == struct.unpack_from(">I", data, end)[0],
                f"{label} 的 PNG 数据块损坏")
        image |= kind == b"IDAT" and length > 0
        pos = end + 4
        if kind == b"IEND":
            require(pos == len(data) and image and min(size) > 0, f"{label} PNG 内容异常")
            return size
    raise ValueError(f"{label} 的 PNG 不完整")


def finite(x):
    return type(x) in (int, float) and math.isfinite(x)


def check_scene(scene):
    canvas = scene["canvas"]
    size = (canvas["width"], canvas["height"])
    require(all(type(n) is int and n > 0 for n in size), "画布尺寸无效")
    plates = scene.get("plates", {})
    for label, uri in plates.items():
        require(png(uri, label) == size, f"{label} 图板与画布尺寸不一致")
    landmarks, bands = scene["landmarks"], scene.get("fabricBands", [])
    require(landmarks, "缺少地标")
    ids, images = set(), len(plates)
    for item in landmarks + bands:
        key = item["id"]
        require(isinstance(key, str) and key and key not in ids, f"地标或楼群 ID 重复或为空 {key}")
        ids.add(key)
        require(all(finite(item.get(k)) for k in ("worldX", "worldY")), f"{key} 坐标无效")
        if "files" in item:
            sizes = {png(item["files"].get(k), f"{key}/{k}") for k in ("day", "normal", "emit")}
            require(len(sizes) == 1, f"{key} 日景、法线、发光图尺寸不一致")
            if "width" in item:
                require((item["width"], item["height"]) in sizes, f"{key} 与清单尺寸不一致")
            images += 3
    total = sum(b["buildingCount"] for b in bands)
    require(total == scene.get("fabricBuildingCount", total), "楼群建筑总数不符")
    net = scene.get("trafficNetwork") or {}
    for path in net.get("roadLanes", []) + net.get("pedestrianPaths", []):
        pts = path["points"]
        require(len(pts) >= 2 and all(len(p) == 2 and all(map(finite, p)) for p in pts)
                and all(a != b for a, b in zip(pts, pts[1:])), f"{path['id']} 路径坐标无效或有零长度段")
    return f"{len(landmarks)} 座地标，{total} 栋背景建筑，{images} 张内嵌图"


class Page(HTMLParser):
    def __init__(self):
        super().__init__()
        self.canvas = False
        self.scripts = []
        self.tag = None
        self.tracks = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        self.tag = tag
        self.canvas |= tag == "canvas"
        resources = {"src", "srcset", "poster", "data-track", "data-src"}
        if tag == "link":
            resources.add("href")
        for key in resources:
            if key in a:
                require((a[key] or "").startswith("data:"), f"{tag}.{key} 引用了外部资源 {str(a[key])[:80]}")
        if "data-track" in a:
            uri = a["data-track"]
            mime = uri[5:].split(";", 1)[0]
            require(mime.startswith("audio/"), "音轨媒体类型不正确")
            track = inline(uri, mime, "音轨")
            if mime == "audio/mpeg":
                require(len(track) > 4 and (track.startswith(b"ID3") or track[:2] in (b"\xff\xfb", b"\xff\xf3", b"\xff\xf2")),
                        "MP3 头部损坏")
            self.tracks += 1
        if tag == "script":
            self.scripts.append((a, []))

    def handle_data(self, text):
        if self.tag == "script":
            self.scripts[-1][1].append(text)
        if self.tag == "style":
            require(not re.search(r"""@import\b|url\(\s*['"]?(?!data:)[^'"\s]""", text, re.I), "CSS 有外部资源")

    def handle_endtag(self, tag):
        self.tag = None


def site(data):
    page = Page()
    page.feed(data.decode("utf-8"))
    page.close()
    require(page.canvas, "缺少画布")
    scenes, modules, entries = [], {}, []
    for attrs, chunks in page.scripts:
        body = "".join(chunks)
        if attrs.get("id") == "city-data":
            scenes.append(json.loads(body))
        elif attrs.get("type") == "importmap":
            for key, url in json.loads(body)["imports"].items():
                modules[key] = inline(url, "text/javascript", key).decode("utf-8")
        elif attrs.get("type") in (None, "module", "text/javascript") and body.strip():
            entries.append(body)
    require(len(scenes) == 1 and entries, "需要一个 city-data 场景和内联启动脚本")
    pending = [("index.html", "\n".join(entries))]
    reached = set()
    while pending:
        source, code = pending.pop()
        for dest in re.findall(r"""\b(?:from|import)\s*(?:\(\s*)?['"]([^'"]+)['"]""", code):
            require(dest in modules, f"{source} 依赖未内嵌的模块 {dest}")
            if dest not in reached:
                reached.add(dest)
                pending.append((dest, modules[dest]))
    require(reached == set(modules), f"入口未引用模块 {sorted(set(modules) - reached)}")
    return f"H5 {check_scene(scenes[0])}，{len(modules)} 个模块，{page.tracks} 条音轨"


def check(path):
    if path.is_dir():
        files = {}
        for file in path.rglob("*"):
            require(not file.is_symlink(), f"目录含符号链接 {file}")
            if file.is_file():
                files[file.relative_to(path).as_posix()] = file
        expected = SITE_FILES if "index.html" in files else SKILL_FILES
        inventory(set(files), expected)
        if expected == SITE_FILES:
            return site(files["index.html"].read_bytes())
        return skill({name: file.read_bytes() for name, file in files.items()})
    if path.suffix.lower() == ".html":
        return site(path.read_bytes())
    with ZipFile(path) as z:
        names = set(z.namelist())
        require(len(names) == len(z.infolist()), "ZIP 含重名文件")
        require(sum(i.file_size for i in z.infolist()) <= 128 * 1024 * 1024, "请解包后检查大于 128 MiB 的站点")
        require(not any(stat.S_ISLNK(i.external_attr >> 16) for i in z.infolist()), "ZIP 含符号链接")
        if "index.html" in names:
            inventory(names, SITE_FILES)
            return site(z.read("index.html"))
        inventory(names, {"pixel-city/" + name for name in SKILL_FILES})
        return skill({name: z.read("pixel-city/" + name) for name in SKILL_FILES})


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="*", type=Path, help="Skill / site directory, .html, or .zip")
    args = parser.parse_args()
    failed = False
    for path in args.paths or [Path(__file__).resolve().parents[1]]:
        try:
            print(f"PASS  {path}  {check(path)}")
        except (OSError, ValueError, KeyError, TypeError, AttributeError, SyntaxError, OverflowError,
                BadZipFile, RuntimeError, struct.error, zlib.error) as exc:
            print(f"FAIL  {path}  {str(exc)[:360]}", file=sys.stderr)
            failed = True
    return int(failed)


if __name__ == "__main__":
    sys.exit(main())
