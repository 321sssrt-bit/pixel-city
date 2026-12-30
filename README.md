# Pixel City

[![Extension of: Afterbloom Paper Diorama](https://img.shields.io/badge/Extension%20of-Afterbloom%20Paper%20Diorama-5c8a72.svg)](https://github.com/d8dzmf5mfn/afterbloom-paper-diorama)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

基于 [Afterbloom Paper Diorama](https://github.com/d8dzmf5mfn/afterbloom-paper-diorama) 拓展的真实城市 2:1 等距像素微缩沙盘 Skill。在保留其纸艺调色板与五通道光影风格的基础上，补齐了 OpenStreetMap 真实地图投影、高密度街区、双向动态车流与隧道、像素循环配乐及静态 H5 展示能力。

## 在线漫游广州

**[打开广州 H5 · 新中轴](https://pixel-guangzhou.monouma.com/)** · **[直达白鹅潭](https://pixel-guangzhou.monouma.com/#baietan)**

沿新中轴从中信广场走到广州塔，听《珠江跳格》。切到白鹅潭，跟着《西关叹茶》的琵琶和高胡，从万象城望向沙面，经过黄沙，再走进永庆坊的骑楼街。

拖动地图、缩放街区，点地标看介绍。点击左上角的片区名或按 `C` 切换场景。按 `T` 开关昼夜循环，48 秒过一天。按 `L` 切换白天、黄昏和夜晚。

页面默认静音。点音符或按 `M` 开启配乐，切换场景时两首曲子会交叉淡入淡出。

| 场景 | 白昼 | 夜色 |
| --- | --- | --- |
| [新中轴](https://pixel-guangzhou.monouma.com/) | ![广州新中轴白昼全景](gz-diorama/proof/overview_day.png) | ![广州新中轴珠江夜色](gz-diorama/proof/overview_night.png) |
| [白鹅潭](https://pixel-guangzhou.monouma.com/#baietan) | ![白鹅潭江面与沙面红屋顶](baietan-diorama/proof/overview_day.png) | ![白鹅潭夜景与永庆坊灯火](baietan-diorama/proof/overview_night.png) |

想离线漫游，可以从[托管仓库](https://github.com/321sssrt-bit/pixel-guangzhou-pages)下载 `index.html`。两个场景和两首配乐都在这一个文件里。

## 从源码构建广州 H5

使用 Node.js 24 和 Python 3.10 以上版本，在仓库根目录运行 `npm run build`，再用 `npm run preview` 本地预览。生成的 `dist/index.html` 默认打开[新中轴](gz-diorama/)，地址后加 `#baietan` 即可直达[白鹅潭](baietan-diorama/)。

运行 `npm run package` 可同时生成双场景网页包和独立技能包。构建检查、托管范围及两片街区的修改入口见 [H5 交付](docs/h5.md)。

## 使用 Skill

`$pixel-city` 依赖上游 [Afterbloom Paper Diorama](https://github.com/d8dzmf5mfn/afterbloom-paper-diorama) 的基础技能。将 [.agents/skills/](.agents/skills/) 下的 `pixel-city` 与 `afterbloom-paper-*` 一并复制到 `~/.agents/skills/` 或目标项目的 `.agents/skills/`（若已装上游技能，仅复制 `pixel-city/`），重启会话后用 `$pixel-city` 调用即可。

## 许可与致谢

- 本项目原创代码与 `$pixel-city` 技能采用 [MIT License](LICENSE)。
- 拓展自 [Afterbloom Paper Diorama](https://github.com/d8dzmf5mfn/afterbloom-paper-diorama) `v1.2.0`（代码 MIT，选定美术与调色板规范 CC BY 4.0）。
- 地理轮廓数据来自 [OpenStreetMap 贡献者](https://www.openstreetmap.org/copyright)（ODbL 1.0）。实景参考图来自 Wikimedia Commons 开放许可作品，署名见 [docs/](docs/)。
- 原创配乐《珠江跳格》和《西关叹茶》的音色由 Sound 合成。
