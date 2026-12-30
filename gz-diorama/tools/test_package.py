"""Exercise the installed checker away from the repository with intentionally broken copies."""
from pathlib import Path
import re
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile


def main(skill_zip, site_zip):
    with TemporaryDirectory(prefix="pixel-city-isolated-") as tmp:
        root = Path(tmp)
        # Both input archives have already passed their allowlists.
        with ZipFile(skill_zip) as z:
            z.extractall(root)
        with ZipFile(site_zip) as z:
            html = z.read("index.html").decode("utf-8")
        checker = root / "pixel-city/scripts/check.py"

        def expect(hint, *args):
            result = subprocess.run([sys.executable, "-IB", checker, *args], cwd=root,
                                    capture_output=True, text=True, encoding="utf-8")
            if hint is None:
                if result.returncode or "PASS" not in result.stdout:
                    raise ValueError(result.stderr or "独立检查器启动失败")
            elif result.returncode != 1 or hint not in result.stderr:
                raise ValueError(f"未按预期拦截 {hint} {result.stderr[:150]}")

        expect(None)
        expect(None, skill_zip, site_zip)
        page = root / "index.html"
        page.write_text(re.sub(r'"emit":"data:image/png;base64,[^"]+"', '"emit":null', html, count=1))
        expect("/emit", page)
        page.write_text(html.replace("data:audio/mpeg;base64,", "/local/", 1))
        expect("data-track", page)
        page.write_text(html.replace('"city/main.js":', '"city/missing.js":', 1))
        expect("city/main.js", page)
        page.write_text(html.replace('import "city/main.js"', '', 1))
        expect("入口未引用", page)
        with ZipFile(root / "extra.zip", "w") as z:
            z.writestr("index.html", html)
            z.writestr("extra.txt", "unexpected")
        expect("extra.txt", root / "extra.zip")
        with ZipFile(root / "broken.zip", "w") as z:
            z.writestr("index.html", html)
        archive = root / "broken.zip"
        archive.write_bytes(archive.read_bytes()[:-25])
        expect("FAIL", archive)
        doc = root / "pixel-city/references/map.md"
        doc.write_text(doc.read_text() + "\n[missing](lost.md)\n")
        expect("lost.md")
        print("PASS  独立检查器拦截缺图、外链音轨、缺模块、缺入口、夹带文件、损坏 ZIP 与断链")


if __name__ == "__main__":
    main(*map(Path, sys.argv[1:]))
