# 西关街区穿模复查

打开[西关 H5](https://pixel-guangzhou.monouma.com/#xiguan)查看两处近景。需要逐帧对照时，按下方步骤在本地导出 30 秒短片。视频仅供本地复查和社交平台发布。

| 短片 | 沙盘时间 | 复查点 |
| --- | --- | --- |
| 16 秒 | 第二天 20:24 | [恩宁路与八和会馆](../proof/enning-night.png)门前的道路连续转弯。行人走在路边，刹车灯和长曝光尾迹沿车道走。 |
| 23 秒 | 第三天 13:12 | [白鹅潭大湾区艺术中心](../proof/arts-centre-day.png)右侧拱窗和左侧屋顶轮廓完整。沿江行人绕过平台，下穿车辆在出口外重新出现。 |

## 地理和画面

保留原始 OSM 经纬度、`osmCenter`、河岸和 2:1 投影。微缩地标比同比例地图上的建筑大，实际绘制使用 `world` 坐标，位移原因见[地标清单](../data/landmarks_manifest.json)的 `adjustReason`。恩宁路的路面、车道和步道共用一条修正后的中心线。白鹅潭南路的两个方向都保留万象城楼下通道和艺术中心下穿段，模型裙楼盖住的短院落一并隐藏。

先预留台基、通行宽度与水边，再给周边楼房选位。保留 528 栋背景建筑，其中沙面外廊建筑 101 栋、骑楼 91 栋。渲染时按每列建筑像素到落地处的距离，判断车轮和人脚在墙前或墙后。这样路人可以自然经过门前，楼后人车也不会穿过窗户。

## 从原始地图快照重建

日常打包直接读取仓库中的贴图。要从[原始快照](../data/osm_baietan_raw.json)重绘，请在装有 Pillow 的 Python 环境下进入 `baietan-diorama/`，本次使用 Python 3.12 和 Pillow 10.2.0。重建会更新两份清单的 `generatedAt` 时间，不影响导出的网页。

第一遍地形提供独立于路网的水陆遮罩。车道生成后再建人民桥，确保桥面和双向车道来自同一批坐标。第二遍地形使用最终的街道、地标和普通建筑位置。

```sh
python3 -B tools/osm_project.py
python3 -B tools/build_osm_terrain.py --base
python3 -B tools/extract_traffic_network.py
python3 -B tools/build_landmarks.py
python3 -B tools/build_city_fabric.py
python3 -B tools/build_osm_terrain.py
python3 -B tools/package_h5.py
```

只做西关回归检查时运行 `python3 -B tools/package_h5.py --check`，网页和 ZIP 均在临时目录生成。更新[双场景在线版和离线包](../../docs/h5.md)时回到仓库根目录运行 `npm run package`。

如需本地短片，在 `baietan-diorama/` 另行运行 `node tools/render_timelapse.mjs`，需要本机 Chrome、WebGL 2 和 FFmpeg。配乐和切场检查见[《西关叹茶》](music_brief.md)。

## 给 Pixel City 的验证记录

- 仅测折线顶点会漏掉长车转弯蹭台阶、并排行人越界等情况。[净空测试](../tools/test_clearance.mjs)沿 12 条步道每 0.25 像素采样，沿 28 条车道每 0.5 像素放置刹车中的公交车。检查脚下范围和实际车身、阴影、灯光、尾迹四边形。高架桥面与地面分层检查。
- 一条车道可多次下穿。每个入口、出口要分别核对车身、尾迹、倒影和路口信号。[交通测试](../tools/test_traffic.mjs)覆盖珠江隧道及白鹅潭南路的两段遮盖。
- 五张地形图和建筑三联图通过检查，仍可能出现楼后行人穿窗。网页另带一张单通道遮挡图，随楼群一起生成。[打包脚本](../tools/package_h5.py)校验单场景和双场景内嵌的遮挡图及配乐与源文件一致。浏览器中固定机位和时间，比较开启与关闭人车后的窗面像素，再看台阶前的近景。
