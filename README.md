# Pixel City

[![Extension of: Afterbloom Paper Diorama](https://img.shields.io/badge/Extension%20of-Afterbloom%20Paper%20Diorama-5c8a72.svg)](https://github.com/d8dzmf5mfn/afterbloom-paper-diorama)
[![License: MIT](https://img.shields.io/badge/License-MIT-blue.svg)](LICENSE)

基于 [Afterbloom Paper Diorama](https://github.com/d8dzmf5mfn/afterbloom-paper-diorama) 拓展的真实城市 2:1 等距像素微缩沙盘 Skill。在保留其纸艺调色板与五通道光影风格的基础上，补齐了 OpenStreetMap 真实地图投影、高密度街区、双向动态车流与隧道、像素循环配乐及静态 H5 展示能力。

## 在线体验：广州 · 新中轴

👉 **[pixel-guangzhou.monouma.com](https://pixel-guangzhou.monouma.com)**（支持拖拽平移、缩放、点击地标，按 `T` 自动昼夜循环、`L` 切昼/暮/夜、`M` 开关配乐《珠江跳格》）

也可查看仓库内的 [30 秒三昼夜延时视频](gz-diorama/proof/guangzhou_72h_timelapse_30s.mp4)。

| 白昼 | 夜色 |
| --- | --- |
| ![广州新中轴白昼全景](gz-diorama/proof/overview_day.png) | ![广州新中轴珠江夜色](gz-diorama/proof/overview_night.png) |

## 使用 Skill

`$pixel-city` 依赖上游 [Afterbloom Paper Diorama](https://github.com/d8dzmf5mfn/afterbloom-paper-diorama) 的基础技能。将 [.agents/skills/](.agents/skills/) 下的 `pixel-city` 与 `afterbloom-paper-*` 一并复制到 `~/.agents/skills/` 或目标项目的 `.agents/skills/`（若已装上游技能，仅复制 `pixel-city/`），重启会话后用 `$pixel-city` 调用即可。

## 许可与致谢

- 本项目原创代码与 `$pixel-city` 技能采用 [MIT License](LICENSE)。
- 拓展自 [Afterbloom Paper Diorama](https://github.com/d8dzmf5mfn/afterbloom-paper-diorama) `v1.2.0`（代码 MIT，选定美术与调色板规范 CC BY 4.0）。
- 地理轮廓数据来自 [OpenStreetMap](https://www.openstreetmap.org/)（ODbL 1.0）；实景参考图来自 Wikimedia Commons 开放许可作品（署名见 `docs/`）；配乐《珠江跳格》音色由 Sound 合成。
