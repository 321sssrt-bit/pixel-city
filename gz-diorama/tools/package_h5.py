#!/usr/bin/env python3
"""Stage, validate and deliver a standalone H5 site and a separate skill ZIP."""
import argparse
from pathlib import Path
import subprocess
import sys
from tempfile import NamedTemporaryFile, TemporaryDirectory
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

TOOLS = Path(__file__).resolve().parent
ROOT = TOOLS.parents[1]
SKILL = ROOT / ".agents/skills/pixel-city"
CHECKER = SKILL / "scripts/check.py"
SITE = ROOT / "dist"
PROOF = TOOLS.parent / "proof/guangzhou_h5.html"
RELEASE = ROOT / "release"


def run(*cmd):
    subprocess.run(cmd, cwd=ROOT, check=True)


def archive(path, entries):
    with ZipFile(path, "w") as z:
        for name, content in sorted(entries.items()):
            info = ZipInfo(name)  # Fixed timestamp, no local paths or executable bits.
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


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    flags = parser.add_mutually_exclusive_group()
    flags.add_argument("--check", action="store_true", help="Check in a temporary directory only")
    flags.add_argument("--site-only", action="store_true", help="Build only dist/index.html")
    args = parser.parse_args()
    if not args.check and SITE.exists():
        extras = [p.name for p in SITE.iterdir() if p.name != "index.html"]
        if SITE.is_symlink() or extras:
            raise ValueError(f"dist 必须为独立站点目录，未改动已有内容 {extras}")
    for module in sorted((TOOLS.parent / "web/js").glob("*.js")):
        run("node", "--check", module)
    run("node", "--test", *sorted(TOOLS.glob("test_*.mjs")))
    with TemporaryDirectory(prefix="pixel-city-") as folder:
        stage = Path(folder)
        index = stage / "index.html"
        run("node", TOOLS / "export_h5.mjs", index)
        page = index.read_bytes()
        run(sys.executable, "-B", CHECKER, index)
        if not args.site_only:
            run(sys.executable, "-B", CHECKER, SKILL)
            site_zip = stage / "guangzhou-h5.zip"
            skill_zip = stage / "pixel-city.zip"
            archive(site_zip, {"index.html": page})
            archive(skill_zip, {p.relative_to(SKILL.parent).as_posix(): p.read_bytes()
                                for p in SKILL.rglob("*") if p.is_file()})
            run(sys.executable, "-B", CHECKER, skill_zip, site_zip)
            run(sys.executable, "-B", TOOLS / "test_package.py", skill_zip, site_zip)
        if not args.check:
            publish(SITE / "index.html", page)
            if not args.site_only:
                publish(PROOF, page)
                for path in (site_zip, skill_zip):
                    publish(RELEASE / path.name, path.read_bytes())
    print("技术检查通过。人工复核项包括实景辨识度、局部疏密与配乐听感。")


if __name__ == "__main__":
    from build_lock import city_build
    try:
        with city_build():
            main()
    except subprocess.CalledProcessError as exc:
        sys.exit(exc.returncode)
    except (ValueError, OSError) as exc:
        sys.exit(f"FAIL  {exc}")
