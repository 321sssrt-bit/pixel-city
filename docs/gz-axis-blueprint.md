# Guangzhou New Central Axis — Miniature Isometric Diorama Blueprint

> **Scope:** Spatial research, organic cutout map layout, grid-scale coordinate table, skyline hierarchy, architectural/lighting pixel-art notes, and curated references for building a miniature isometric pixel-art diorama of **Guangzhou's New Central Axis (广州新中轴线)** from **CITIC Plaza (中信广场)** across the **Pearl River (珠江)** to **Canton Tower (广州塔)** and its waterfront strip.

---

## 1. Real-World Geographic Ground Truth & Compression Strategy

### 1.1 Verified Coordinates & Axis Alignment

Guangzhou's New Central Axis runs almost dead North–South along the **`113.319°E`** meridian (deviation within ±250 m for core axis landmarks). At latitude `23.12°N`, `0.001° lat ≈ 110.75 m` and `0.001° lon ≈ 102.38 m`.

| Zone | Landmark | Verified WGS84 | N–S Distance from CITIC | E–W Offset from Axis (`113.3193°E`) | Real Height |
| :--- | :--- | :--- | ---: | ---: | ---: |
| **North Crown** | Guangzhou East Station Waterfall (东站水景瀑布) | `23.1495°N, 113.3195°E` | −0.56 km (North) | +20 m | ~12 m cascade |
| **North Anchor** | CITIC Plaza (中信广场) | `23.1444°N, 113.3194°E` | **0.00 km** | +10 m | **390.2 m** (roof 322 m + twin spires) |
| **Sports Green** | Tianhe Sports Center (天河体育中心) | `23.1406°N, 113.3193°E` | +0.42 km | 0 m | ~34 m bowl rim |
| **Tianhe Retail** | Parc Central (天环广场) | `23.1353°N, 113.3194°E` | +1.01 km | +10 m | ~16 m koi canopies (sunken) |
| **Tianhe Retail** | Teemall / Tianhe City (天河城) | `23.1326°N, 113.3168°E` | +1.30 km | −255 m (West) | 195 m (Teem Tower) / 45 m mall |
| **Tianhe Retail** | Grandview Mall (正佳广场) | `23.1326°N, 113.3222°E` | +1.30 km | +295 m (East) | 170 m (Marriott) / 48 m mall |
| **CBD Core** | Flower City Square (花城广场) | `23.1275°–23.1155°N, 113.3193°E` | +1.87 to +3.20 km | 0 m (~250 m wide) | Sunken plaza + trees |
| **CBD Twin Towers** | Guangzhou IFC / West Tower (西塔) | `23.1203°N, 113.3179°E` | +2.67 km | −145 m (West) | **438.6 m** (103F) |
| **CBD Twin Towers** | CTF Finance Centre / East Tower (东塔) | `23.1205°N, 113.3208°E` | +2.64 km | +150 m (East) | **530.0 m** (111F) |
| **Cultural Cluster** | Second Children's Palace (第二少年宫) | `23.1185°N, 113.3174°E` | +2.87 km | −195 m (West-N) | ~45 m |
| **Cultural Cluster** | Guangzhou Library (广州图书馆) | `23.1184°N, 113.3208°E` | +2.88 km | +155 m (East-N) | ~50 m |
| **Cultural Cluster** | Guangzhou Opera House (广州大剧院) | `23.1172°N, 113.3177°E` | +3.01 km | −165 m (West-S) | ~43 m (main pebble) |
| **Cultural Cluster** | Guangdong Museum (广东省博物馆) | `23.1174°N, 113.3214°E` | +2.99 km | +215 m (East-S) | ~41 m |
| **Pearl River** | Haixinsha Island (海心沙) | `23.1135°N, 113.3190°E` | +3.42 km | −30 m (Center) | **87 m** (4 LED sail masts) |
| **Pearl River** | Ersha Island East Tip (二沙岛东端艺术公园) | `23.1115°N, 113.3125°E` | +3.64 km | −695 m (West) | Park lawn & trees |
| **River Bridges** | Guangzhou Bridge (广州大桥) | `23.1114°N, 113.3100°E` | +3.65 km | −950 m (Far West) | ~18 m deck clearance |
| **River Bridges** | Haixin Bridge (海心桥) | `23.1109°N, 113.3136°E` | +3.71 km | −580 m (Mid-West) | ~36 m curved arch apex |
| **River Bridges** | Liede Bridge (猎德大桥) | `23.1119°N, 113.3286°E` | +3.60 km | +950 m (East) | **128 m** clam-shell pylon |
| **South Anchor** | Canton Tower (广州塔 / 小蛮腰) | `23.1089°N, 113.3189°E` | +3.93 km | −40 m (Center) | **600.0 m** (454 m body + 146 m mast) |
| **South Waterfront** | Guangzhou Museum of Art New Hall (广州艺术博物院新馆) | `23.1045°N, 113.3200°E` | +4.42 km | +70 m (South-E) | **40 m** (kapok petals) |
| **South Waterfront** | Party Pier (珠江琶醍) & Haizhu Tram (THZ1) | `23.1104°N, 113.3342°E` | +3.76 km | +1,525 m (Far East) | 12–22 m brewery lofts |

### 1.2 Pearl River S-Bend & Shoreline Geometry

- **Upstream (West — Guangzhou Bridge & Ersha Island):** The Pearl River enters from WNW (`~285°`) and splits around **Ersha Island (二沙岛)** into a narrow north branch (~70 m) and wide southern main channel (~280 m). Guangzhou Bridge crosses vertically across the eastern body of Ersha Island.
- **Central Reach (Haixin Bridge → Haixinsha → Canton Tower):** Immediately east of Ersha Island's pointed Art Park tip sits **ship-shaped Haixinsha Island** (~500 m long × ~200 m wide), separated from Zhujiang New Town's Linjiang Avenue by a narrow ~80 m northern moat-channel. South of Haixinsha, the **main channel widens to ~300–350 m**, with the southern embankment dipping gently southward to cradle **Canton Tower Plaza**. **Haixin Bridge** curves diagonally SE across the western jaw of this channel, linking Ersha Art Park to the west plaza of Canton Tower.
- **Downstream (East — Liede Bridge & Party Pier):** East of Haixinsha and Canton Tower, both banks sweep gracefully **east-northeast (`~70–80°`)** toward **Liede Bridge** (channel ~280–320 m wide) before bending gently back east along **Party Pier** and the **Haizhu Tram (THZ1)** riverside parkway. This produces a natural, picturesque **S-bend** ideal for breaking away from boxy diorama edges.

### 1.3 Cartographic Compression Rules for Miniature Scale

The real footprint spans **~5.0 km N–S × ~2.6 km E–W**. Rather than uniform compression (which shrinks plazas and isolates bridges), apply **storytelling compression**:
1. **Preserve 100% West/East parity and sightline order** (IFC West / CTF East; Children's Palace + Opera House West / Library + Museum East; Guangzhou Bridge → Haixin Bridge → Haixinsha → Liede Bridge → Party Pier).
2. **Compress filler stretches by ~35–45%:** Specifically the Tianhe South residential band between Parc Central and Huangpu Avenue (real ~850 m → 3 diorama tiles) and the open river gap between Haixinsha and Liede Bridge (real ~950 m → 8 diorama tiles).
3. **Generously scale hero civic open spaces:** Tianhe Sports Center bowl, Flower City Square green spine, Haixinsha ship deck, and the Pearl River crossing get extra breathing room so pixel-art landmarks read cleanly without crowding.

---

## 2. Organic Cutout Silhouette & Isometric Camera Architecture

### 2.1 Breaking the Square Block: "The Blooming Axis & River S-Bend" Silhouette

Do **NOT** cut this map into a rigid square or rectangular block. Guangzhou's axis naturally forms an **organic flared-cross / sculptural river-slice silhouette** ("中轴江湾剪影"):

- **North Finger (Tianhe Crown, `width: 12–15 tiles`):** Begins with a crisp chamfered civic edge behind **East Station Waterfall & CITIC Plaza**, rounds gently outward around the circular green park of **Tianhe Sports Center**, and steps out asymmetrically to hold **Teemall (W)** and **Grandview Mall (E)** flanking **Parc Central**.
- **Mid-Axis Expansion (Zhujiang New Town CBD, `width: 18–22 tiles`):** Widens across Huangpu Avenue with **stepped, clipped city-block edges** (following street grid setbacks rather than straight lines—half-blocks and corner pocket parks at the cut perimeter) framing **Flower City Square**, the **Twin Towers**, and the **Four Cultural Venues**.
- **Sweeping River Wing (Pearl River S-Bend, `width: 40–44 tiles`):** Flares dramatically West and East along the river!
  - **West Inflow Cutaway (`gx ≈ 3`):** Angled geological + translucent water-column cutaway slice right past **Guangzhou Bridge** and **Ersha Island's green tip**, showing river depth and paper-craft earth strata.
  - **East Outflow Cutaway (`gx ≈ 44`):** Sweeps north-eastward under **Liede Bridge's clam-shell pylon** and tapers along the **Haizhu Tram** greenway past **Party Pier** into an angled river outflow cross-section.
- **South Pendant (Canton Tower & Art Promontory, `width: 14–18 tiles`):** Tapers back southward from the curved embankment around **Canton Tower**, finishing in an organic scalloped park-and-water edge cradling the **Guangzhou Museum of Art New Hall (Kapok Flower)** and its reflecting pool.

### 2.2 Canonical Isometric Camera Orientation (Zero-Occlusion Proof)

Use standard 2:1 isometric projection:
$$\text{screen\_x} = (g_x - g_y) \cdot \frac{W_{\text{tile}}}{2}, \qquad \text{screen\_y} = (g_x + g_y) \cdot \frac{H_{\text{tile}}}{2} - z_{\text{px}}$$

**Recommended Canonical Orientation (Compass-Accurate, Zero Mirroring):**
- **`-gy` = North (Top-Right)**
- **`+gx` = East (Bottom-Right)**
- **`+gy` = South (Bottom-Left)**
- **`-gx` = West (Top-Left)**

**Why this orientation beats every alternative for Guangzhou:**
1. **Zero Tower-on-Tower Occlusion:** A vertical skyscraper rises along `screen_x = const` (`-screen_y`). Along our N–S axis (`gx ≈ 22`, `gy` increasing from `4` to `45`), every hero landmark occupies a distinct horizontal screen lane:
   - **Canton Tower** (`gx=22, gy=41` → `gx-gy = -19`, **Lower-Left foreground**): Its 180 px hyperboloid spire rises cleanly into open sky over Ersha/western water — **completely clear** of Haixinsha (`-11`), Opera House (`-11`), IFC (`-4`), CTF (`+2`), and CITIC (`+18`)!
   - **IFC West Tower** (`gx=19, gy=23` → `-4`) and **CTF East Tower** (`gx=25, gy=23` → `+2`) frame the Flower City Square green corridor (`-1`) side-by-side with zero overlap.
   - **Liede Bridge** (`gx=34, gy=34` → `0`) stands cleanly in the **Lower-Right river foreground** with full water reflections beneath its 128 m clam-shell pylon.
   - **CITIC Plaza** (`gx=22, gy=5` → `+17`) crowns the **Upper-Right horizon**.
2. **Iconic Postcard Framing:** Matches the beloved real-world Southwest-to-Northeast aerial vista of Guangzhou (Canton Tower left-front, Pearl River sweeping upper-left to lower-right, Twin Towers center-stage, CITIC upper-right).
3. **Balanced Widescreen Canvas:** On a `48 × 50` logical grid (where only ~44% of tiles are filled inside the organic cutout), the projected footprint spans ~25 tile-widths horizontally × ~26 tile-heights vertically — at `32×16 px` per tile, roughly `800–900 px` wide × `600–680 px` tall (including Canton Tower & CITIC sky headroom), a crisp miniature postcard aspect ratio.

### 2.3 Canonical `48 × 50` Organic Cutout Grid Map (Plan View: North Up, East Right)

> Legend: `.` empty cutout void | `#` urban fabric/blocks | `=` avenue/road | `G` park/green spine | `~` Pearl River water | `:` narrow river branch/canal | `I` island land (Ersha/Haixinsha) | `B` bridge span | `T` Haizhu Tram greenway | **Uppercase Codes** = Hero Landmarks (see Section 3).

```text
gx: 0         1         2         3         4
    012345678901234567890123456789012345678901234567
gy
01  ...................GGGGGG.......................  <- North chamfered cutout
02  ..................GGWWWWGG......................  <- W: East Station Waterfall Plaza
03  ..................########......................  <- Linhe Middle Rd
04  .................#ccCCCCcc#.....................  <- C: CITIC Plaza + c: Twin Side Towers
05  .................#ccCCCCcc#.....................
06  .................==========.....................  <- Tianhe North Rd
07  ................GGGGGGGGGGGG....................
08  ...............GGGSSSSSSSSGGG...................  <- S: Tianhe Sports Center Bowl
09  ...............GGSSSSSSSSSSGG...................
10  ...............GGSSSSSSSSSSGG...................
11  ...............GGGSSSSSSSSGGG...................
12  ................GGGGGGGGGGGG....................
13  ...............==============...................  <- Tianhe Rd
14  .............####GGPPPPPPGG####.................  <- P: Parc Central (Double Koi)
15  .............TTTTGGPPPPPPGGMMMM.................  <- T: Teemall (W) | M: Grandview Mall (E)
16  .............TTTT#GGPPPPGG#MMMM.................
17  ..............#####==GG==#####..................  <- Tianhe South (compressed strip)
18  ...............####==GG==####...................
19  .............==================.................  <- Huangpu Avenue
20  ............#####GG======GG#####................  <- Flower City Square North
21  ...........######GGG====GGG######...............  <- CBD mid-rises flanking green spine
22  ...........####IIIGGG==GGGEEE####...............  <- I: IFC West Tower | E: CTF East Tower
23  ...........####IIIGGG==GGGEEE####...............
24  ...........####IIIGGG==GGGEEE####...............
25  ...........######GGGG==GGGG######...............
26  ............###KKKGGG==GGGLLL###................  <- K: 2nd Children's Palace | L: GZ Library
27  ............###KKKGGG==GGGLLL###................
28  .............##OOOGGG==GGGDGD##.................  <- O: Opera House | D: Guangdong Museum
29  .............##OOOGGG==GGGDGD##.................
30  ............====================................  <- Linjiang Ave Promenade
31  .......~~~~~::::::::::::::::::::~~~~~~~.........  <- North Branch / Haixinsha Moat
32  ....~~~~IIIIIIIII::HHHHHHHHHH::~~~~~~~~~~~......  <- I: Ersha Tip | H: Haixinsha Ship Island
33  ..~~~B~IIIIIIIIII::HHHHHHHHHH::~~~~~~~B~~~~~~...  <- B(left): GZ Bridge | B(right): Liede Bridge
34  ..~~~B~~IIIIII~~H~~HHHHHHHHHH~~~~~~~~~B~~~~~~~..  <- H(mid): Haixin Bridge diagonal arch
35  ..~~~B~~~~~~~~~~H~~~~~~~~~~~~~~~~~~~~~B~~~~~~~..  <- Pearl River Main Channel (S-bend)
36  ...~~B~~~~~~~~~~~H~~~~~~~~~~~~~~~~~~~~B~~~~~~~..
37  ....~B~~~~~~~~~~~~H~~~~~~~~~~~~~~~~~~~B~~~~~~~..  <- East outflow cutaway at gx=44..45
38  .....=============H==================TTTPPPPPP..  <- Yuejiang W Rd + T: Haizhu Tram + P: Party Pier
39  ..........#########H####====#########TTTPPPPPP..
40  ..............######GGGGAAAA#########TTT######..  <- A: Canton Tower (gx=22, gy=41)
41  ...............#####GGGAAAAAA#######............
42  ................####GGGAAAAAA######.............
43  .................####GGGGGGGG#####..............  <- Canton Tower South Plaza
44  ..................####GGMMGG####................  <- M: Guangzhou Museum of Art (Kapok)
45  ...................###GMMMG###..................
46  ....................###GGGG###..................  <- Reflecting pool & scalloped park rim
47  .....................########...................
48  .......................####.....................  <- South organic taper
```

*(Note: The river sweeps gently north-eastward on the right side (`gy 31–37` curving upward slightly as `gx` increases from `30` to `45`), which can be drawn smoothly in the terrain/water mask using curved bezier shorelines rather than jagged stair-steps!)*

---

## 3. Master Grid-Scale Mapping Table

- **Reference Scale:** `1 tile = 32 × 16 px` diamond (standard isometric paper-diorama tile).
  - If the art pipeline uses `24 × 12 px` tiles, multiply all `Pixel Height` values by **`0.75×`**.
  - If using `16 × 8 px` tiles, multiply by **`0.50×`**.
- **Skyline Hierarchy (Strict):**
  `Canton Tower (180 px) > CTF East Tower (148 px) > IFC West Tower (124 px) > CITIC Plaza (110 px) > CBD Context Towers (48–82 px) > Liede Bridge Pylon (46 px) > Haixinsha Sail Masts (30 px) > Four Cultural Venues & Art Museum (20–24 px) > Sports Center / Haixin Bridge / Mid-rise (10–18 px)`

| # | Landmark | Grid Center `(gx, gy)` | Footprint (`w × d` tiles) | Real Height | Scaled Height (`32×16` ref) | Tier | Daylight Palette (Primary / Accent) | Night Glow / `emit` Signature |
| :-: | :--- | :---: | :---: | ---: | ---: | :--- | :--- | :--- |
| 1 | **East Station Waterfall (东站水景瀑布)** | `(22, 2)` | `4 × 1` | ~12 m | **10 px** | North Feature | Pale limestone `#E6DFD3`, frothy cyan water `#8FD3E8` | Soft cool-white underwater uplights `#D6F6FF` |
| 2 | **CITIC Plaza Main Tower (中信广场)** | `(22, 5)` | `3 × 2` | 390.2 m | **110 px** *(90 body + 20 spires)* | Hero Supertall #4 | Pale aluminum `#DCE4E8`, turquoise-aqua glass `#5CB7B8` | Glowing cyan-white twin spires `#A8F5FF`, vertical chamfer lines `#70D8E8`, warm office band flecks |
| 3 | **CITIC Twin Side Towers (中信东西副楼)** | `(19, 5)` & `(25, 5)` | `1.5 × 1.5` ea | ~142 m | **42 px** | Supporting Tower | Matching pale silver `#CFD8DC` & muted teal `#6CA9AA` | Warm residential amber grid `#FFD28A` |
| 4 | **Tianhe Sports Center (天河体育中心)** | `(22, 10)` | `6 × 5` | ~34 m | **18 px** | Civic Anchor | Warm white concrete rim `#EFECE4`, terracotta track `#C96F53`, lush emerald turf `#589E56` | Ring of warm stadium floodlights `#FFF3C4` glowing upward over green pitch |
| 5 | **Parc Central (天环广场)** | `(22, 15)` | `4 × 3` | ~16 m | **10 px** *(recessed -4 px)* | Civic Retail | Pearly white curved steel `#F5F4EF`, sky-glass `#9BC7D8`, sunken grass `#64A85B` | Curved warm-white outline tracing the "double koi" roofs `#FFF0C8` + sunken plaza glow |
| 6 | **Teemall / Teem Tower (天河城)** | `(15, 15)` | `3 × 3` | 195 m / 45 m | **58 px** tower / **20 px** mall | Context Commercial | Warm sandstone `#D9CBB8`, reflective blue-gray glass `#6E8FA6` | Bright commercial marquee signage `#FF9D5C` & warm office windows |
| 7 | **Grandview Mall (正佳广场)** | `(29, 15)` | `4 × 3` | 170 m / 48 m | **52 px** tower / **22 px** mall | Context Commercial | Cream-beige facade `#E3D7C3`, teal-glass ribbon `#6798A8` | Vibrant retail podium glow `#FFD078` + subtle blue-cyan facade strips |
| 8 | **Flower City Square Spine (花城广场)** | `(22, 20–29)` | `4 × 10` | Ground / -4 m | **0–6 px** trees & kiosks | Civic Spine | Pale granite paving `#E5DEC9`, layered banyan/kapok greens `#4E8C4A` / `#78B362`, tiny red kapok accents `#D94B43` | Warm pedestrian path bollards `#FFE09E`, glowing fountain pools `#7AE2FF`, illuminated sunken subway skylight boxes |
| 9 | **Guangzhou IFC / West Tower (西塔)** | `(19, 23)` | `2.5 × 2.5` | 438.6 m | **124 px** | Hero Supertall #3 | Silvery ice-blue glass `#8BBBD4`, crisp white-silver diagrid `#E3EEF4` | Iconic glowing **icy-cyan / white diamond diagrid lattice** `#8CE8FF` + bright crown ring |
| 10 | **CTF Finance Centre / East Tower (东塔)** | `(25, 23)` | `2.5 × 2.5` | 530.0 m | **148 px** | Hero Supertall #2 | Warm terracotta-ivory vertical ceramic mullions `#D9C2AC` over steel-blue glass `#6E90A8` | Refined **warm champagne-gold** vertical fins & stepped setback crown terraces `#FFE099` |
| 11 | **CBD Supporting Skyline (珠江新城配楼)** | `(13–16, 21–26)` & `(28–31, 21–26)` | `1.5–2 × 2` | 180–350 m | **48–82 px** *(staggered)* | Supporting Skyline | Varied muted slate `#687A8C`, warm taupe `#BFB4A4`, blue-gray `#7B95A8` | Multi-tone office window speckles (warm gold `#FFD88A` & cool white `#D6ECFF`); animated facade media band on 1–2 riverfront towers |
| 12 | **Second Children's Palace (第二少年宫)** | `(17, 27)` | `3 × 2` | ~45 m | **22 px** | Cultural Gem | Clean architectural white `#F0EDE6`, glass oval atrium `#9CC5D9`, gray stone base `#9EA5AB` | Soft pastel cyan/warm-white atrium glow `#CFEFFF` |
| 13 | **Guangzhou Library (广州图书馆)** | `(26, 27)` | `3 × 2` | ~50 m | **24 px** | Cultural Gem | Warm slanted granite `#C7BDAE`, stepped horizontal glass bands `#7BA1B8` | Warm amber reading-terrace bands `#FFD48A` spilling out toward the square |
| 14 | **Guangzhou Opera House (广州大剧院)** | `(18, 29)` | `3.5 × 2.5` | ~43 m | **20 px** *(big)* / **13 px** *(small)* | Cultural Gem | Big pebble: dark charcoal granite `#3C424A` with white triangular seams; Small pebble: pale cream-white granite `#EAE5DA` | Dramatic **warm golden amber interior light** `#FFBE66` bleeding through faceted triangular glass ribs |
| 15 | **Guangdong Museum (广东省博物馆)** | `(26, 29)` | `3.5 × 2.5` | ~41 m | **21 px** | Cultural Gem | Deep lacquered mahogany/bronze `#5C342B`, dark espresso voids `#2C1C19`, warm copper trim `#9E6348` | Glowing **Chinese lantern effect**: rich warm amber/red-gold `#FF9E44` shining through geometric cutout windows |
| 16 | **Haixinsha Island & 4 Sail Masts (海心沙)** | `(22, 33)` | `8 × 3` | 87 m masts | **30 px** masts / **8 px** grandstands | River Hero | Concrete ship deck `#DCD6C8`, tiered cyan-blue seating `#5E8CA8`, turquoise water stage `#57A4B0`, white steel sail frames `#F2F2EE` | **4 brilliant vertical LED sail screens** glowing cyan/magenta/gold `#5CF0FF` / `#FF66B2` / `#FFD566` + water reflection |
| 17 | **Ersha Island East Tip (二沙岛东端)** | `(11, 33)` | `7 × 3` | Parkland | **4–8 px** trees & lawns | River Island | Soft lawn green `#6FAD5E`, dark banyan tree canopies `#3D7040`, sandy stone seawall `#CFC5B2` | Quiet warm park path lamps `#FFE2A6` (serene contrast to CBD neon) |
| 18 | **Guangzhou Bridge (广州大桥)** | `(6, 33–37)` | `1.5 × 6` | ~18 m | **6 px** deck | River Bridge W | Weathered light concrete `#C9C3B8`, asphalt road `#636970` | Steady warm sodium-gold streetlamp dots `#FFCB77` + tiny moving car headlights/taillights |
| 19 | **Haixin Bridge (海心桥)** | `(15, 34)` → `(19, 38)` | `5 × 5` *(diagonal)* | ~36 m apex | **18 px** arch apex | Hero River Bridge | Pure crisp white steel arch `#F7F7F5`, pale wooden/stone pedestrian deck `#DFD4C0` | Continuous glowing **warm-white & ice-cyan curved ribbon** `#F5FAFF` / `#8CEEFF` reflecting cleanly in water |
| 20 | **Liede Bridge (猎德大桥)** | `(34, 32–37)` | `2.5 × 7` | **128 m** pylon | **46 px** shell pylon | Hero River Bridge E | Bright alabaster-white curved shell pylon `#F2F1EC`, taut silver cables `#BFC9D1`, gray roadway `#676E78` | Iconic **luminous white/aqua "Pearl River Seashell"** `#B8F4FF` with shimmering water reflection |
| 21 | **Canton Tower (广州塔 / 小蛮腰)** | `(22, 41)` | `3 × 3` base | **600.0 m** | **180 px** *(134 body + 46 mast)* | Undisputed Hero #1 | Warm silver-gray steel lattice `#B8C0C8`, pale concrete core `#DCD9D0`, glass sky-pod rim `#9AD0E6` | **Signature Rainbow / Magenta-Cyan-Gold Horizontal LED Bands** (`#FF4FA3`, `#52E5FF`, `#FFD25A`, `#A56EFF`) + glowing bubble-tram ring + pulsing red/white spire tip |
| 22 | **Guangzhou Museum of Art (广州艺术博物院新馆)** | `(23, 45)` | `3.5 × 3` | 40 m | **20 px** | South Cultural Hero | Luminous off-white & pale iridescent solar glass petals `#EDF1F2` / `#9EC9D6`, surrounded by shallow turquoise reflecting pool `#6BB8C7` | Glowing white-gold "Kapok Flower in Water" `#FFF1CC` with soft petal rim highlights |
| 23 | **Haizhu Tram (THZ1) & Party Pier (珠江琶醍)** | Tram `(26–43, 38)` / Pier `(40, 38)` | `18 × 1` / `5 × 2` | 12–22 m lofts | **4 px** tram / **14 px** lofts | South Waterfront | Emerald grass track `#57A355`, bright teal/floral tram car `#4CC2B8`; Party Pier red-brick industrial lofts `#A85B49` & steel silos `#8F98A0` | Warm festive **amber bistro string lights** `#FFB85C`, riverside bar reflections, tiny glowing tram windows gliding east–west |

---

## 4. Detailed Architectural & Pixel-Art Sprite Guides

### 4.1 North Anchor: East Station Waterfall & CITIC Plaza
- **East Station Waterfall (东站水景瀑布):** A wide stepped horizontal cascade right across from CITIC Plaza's north face. Render as a crisp 3-tier white-foam-over-teal strip framed by pale granite terraces and low trimmed hedges.
- **CITIC Plaza (中信广场):**
  - **Silhouette key:** Tall square-plan tower with **distinct 45° chamfered corners** and **two symmetrical slender needle spires** rising from the left and right edges of its stepped crown — never a single central spire!
  - **Material feel:** Distinctive late-1990s **bright turquoise-aqua glass** alternating with horizontal pale-aluminum spandrel bands. Flanked on the east and west by two shorter matching 38-story residential side towers that form a classic "mountain / 山" triad.

### 4.2 Tianhe Sports Center & Tianhe Commercial Core
- **Tianhe Sports Center (天河体育中心):** A generous circular/oval white stadium bowl set inside a lush square-cut tree park. Pixel cue: exposed oval roof ring (`#EFECE4`), glimpsed terracotta running track (`#C96F53`) around an emerald-green pitch (`#589E56`), plus two smaller flanking civic halls (gymnasium west, natatorium east).
- **Parc Central (天环广场):** Designed by Benoy as a **low-rise sunken green park** whose sweeping, curved silver-white steel-and-glass canopies curl around each other like **two swimming koi fish ("双鲤戏水")**. Keep it deliberately low (`10 px`) to create a dramatic visual breathing gap between the tall blocks of **Teemall (west)** and **Grandview Mall (east)**.

### 4.3 Flower City Square & Zhujiang New Town Twin Towers
- **Flower City Square (花城广场):** A wide, axial pedestrian green carpet running straight from Huangpu Avenue down to the Pearl River. Include miniature tree rows, geometric stone plazas, shallow blue-tile water fountains, and tiny glass skylight pavilions for the underground mall (Mall of the World).
- **Guangzhou IFC / West Tower (西塔, WilkinsonEyre, 438.6 m):**
  - **Silhouette key:** Smoothly **tapered rounded-triangular (almond/bullet-curved) shaft** with a flat helipad top — NO spire and NO sharp stepped setbacks.
  - **Pixel cue:** Crisp diagonal cross-hatching (**diagrid**) etched across silvery-blue glass. At night, trace that diamond lattice in cool icy-cyan/white emissive pixels!
- **CTF Finance Centre / East Tower (东塔, KPF, 530.0 m):**
  - **Silhouette key:** Tall rectangular-chamfered prism featuring **four clean asymmetric stepped setbacks** climbing upward to a soaring flat top (distinctly taller than West Tower!).
  - **Pixel cue:** Vertical **warm terracotta/ivory ceramic mullions** giving a warm champagne-stone contrast against IFC's cool icy-blue steel-glass. At night, illuminate the setback terrace ledges and vertical edge fins in warm champagne gold.
- **Supporting CBD Skyline Rhythm:** Scatter 6–8 subordinate Zhujiang New Town office towers (`48–82 px`) along the outer flanks of Flower City Square (nodding to **Pearl River Tower's** wind-turbine curve, **Leatop Plaza's** crisp diagrid, and **The Pinnacle's** vertical fins), stepping heights downward toward the organic outer edge of the diorama so the Twin Towers dominate effortlessly.

### 4.4 The Four Cultural Venues ("Four Gems" of South Flower City Square)
Keep exact geographic quadrant placement (**North-West / South-West / North-East / South-East**):
1. **Guangzhou Second Children's Palace (NW):** Dynamic "lying-K" white civic wings joined by a **translucent oval glass drum** facing the square.
2. **Guangzhou Library (NE):** Concept of **"staggered stacked books"** — slanted, slightly tilted granite-and-glass volumes cantilevered over a stepped public terrace.
3. **Guangzhou Opera House (SW, Zaha Hadid):** **Twin faceted river pebbles** — one larger **charcoal-black granite pebble** (`20 px`) and one smaller **warm-white pebble** (`13 px`) sitting side-by-side at organic angles, crisscrossed with folded triangular glass seams that glow warm gold after dark.
4. **Guangdong Museum (SE, Rocco Design):** A bold **cantilevered dark mahogany/bronze cube** inspired by a carved Chinese **lacquer treasure box** — overhanging upper stories above a recessed plaza, punctured by irregular geometric window cutouts that glow like an ornate amber lantern at night.

### 4.5 Pearl River, Islands & Three Signature Bridges
- **Haixinsha Island (海心沙):** Sculpted like a **giant ship hull** moored horizontally in the Pearl River, pointed eastward. Features a semi-circular blue-tiered stadium grandstand on the north/west side, a shimmering waterfront stage, and its **four towering 87 m sail-shaped LED masts** lined up in a crisp row — an unmissable glowing beacon in night mode!
- **Ersha Island Eastern Tip (二沙岛东端):** Quiet, verdant triangular parkland jutting in from the western river cutaway — provides calm green negative space that makes the white curve of Haixin Bridge pop.
- **Guangzhou Bridge (West):** Clean, sturdy twin-span concrete road bridge running N–S across Ersha Island and the river; understated height (`6 px`) so it frames the western cutoff without competing with Haixin Bridge.
- **Haixin Bridge (Center-West, He Jingtang / SCUT):** World's longest curved-beam oblique pedestrian arch bridge (`198 m` span, `488 m` total length). Render as a **sweeping white S-curved ribbon** with a single tilted graceful white arch (`18 px`) spanning diagonally from Ersha Island Art Park to the west plaza of Canton Tower.
- **Liede Bridge (East):** Unmistakable **128 m single curved clam-shell / seashell pylon ("珠江之贝")** straddling the eastern river bend, with symmetrical fan-like suspension cables sweeping outward to the deck. At night, make the white/cyan shell glow brightly with a crisp vertical shimmer reflected in the dark water.

### 4.6 South Anchor: Canton Tower, Art Museum, Tram & Party Pier
- **Canton Tower (广州塔 / 小蛮腰, Mark Hemel / IBA, 600 m):**
  - **Silhouette key:** Iconic **twisted oval hyperboloid steel-lattice hourglass** — wide elliptical base, gracefully pinched "slim waist" around 60% of the main body height (`~82 px` up), flaring gently back out to a slanted elliptical observation deck (`134 px`), topped by a **needle-thin 46 px antenna mast** (total **180 px**).
  - **Pixel craft tip:** Use alternating 1 px diagonal lattice hatching (`#B8C0C8` / `#7C8794`) over a darker recessed core (`#525D6B`) so the tower reads as airy openwork steel rather than a solid cylinder.
  - **Night lighting:** Horizontal multi-color LED rings climbing the lattice (classic magenta → violet → cyan → warm gold bands) plus a bright ring around the Bubble Tram roof deck and a single pulsing beacon pixel at the 180 px mast tip!
- **Guangzhou Museum of Art New Hall (广州艺术博物院新馆):** Positioned just south-southeast of Canton Tower (`40 m` tall → `20 px`). Render as a **layered blooming kapok flower ("水中盛放的英雄花")** — overlapping curved pale-white & iridescent blue-glass petals resting in a serene turquoise reflecting pool.
- **Haizhu Tram (THZ1) & Party Pier (珠江琶醍):** Along the southern river embankment heading east from Canton Tower under Liede Bridge, lay a vibrant **emerald grass-embedded tramway** (`1 tile` wide) with 1–2 tiny bright teal/floral tram cars (`4 px`). At the far eastern bank (`gx 39–43`), cluster **Party Pier's** warm red-brick converted brewery buildings, cylindrical beer-silo silhouettes, waterfront timber deck, and festive **warm amber bistro string lights**.
- **Bonus Diorama Life Details:** 2–3 tiny illuminated **Pearl River Night Cruise boats** gliding slowly between Haixin Bridge, Haixinsha, and Liede Bridge with warm/cyan neon trims and soft water wakes!

---

## 5. Day-to-Night Lighting & Paper-Diorama Craft Notes

- **Diorama Base & Cutaway Rim:** Wrap the entire organic silhouette in a crisp **6–10 px thick layered paper-craft / museum-board cutaway plinth** (warm cream top lip `#EFE8D8`, layered kraft/stone earth strata `#C7B69E` / `#9E8B73`). At the West (`gx ≈ 3`) and East (`gx ≈ 45`) river edges, replace the earth rim with a **translucent deep-jade water cross-section** (`#2D6E7E` → `#4CA3B0` top foam line) so the Pearl River genuinely looks sliced out of living geography.
- **Daylight Palette Harmony:** Keep daytime urban surfaces cohesive in warm southern-China sunlit paper tones (creamy limestone, terracotta-ivory, banyan emerald, sunlit jade-teal water) while letting key signature hues shine (CITIC turquoise, Guangdong Museum dark mahogany-red, Opera House charcoal/ivory contrast, Canton Tower crisp silver).
- **Night Emissive Layer (`emit`):** Contrast **three distinct light temperatures**:
  1. **Cool Architectural Cyan/White:** IFC diagrid, CITIC spires, Haixin Bridge ribbon, Liede Bridge clam-shell pylon.
  2. **Festive Rainbow / Neon Show:** Canton Tower horizontal LED rings, Haixinsha's 4 vertical LED sail screens, Pearl River cruise boats.
  3. **Warm Lingnan Amber/Gold:** CTF setback crowns, Opera House interior seams, Guangdong Museum lantern cutouts, Guangzhou Library reading terraces, Party Pier bistro lights, and residential/streetlamp flecks.

---

## 6. Curated Reference Sources for Art Builders

Use these canonical primary references when authoring custom pixel sprites, proportions, and night-lighting masks:

- **Axis & Master Plan:**
  - Wikipedia — [Zhujiang New Town](https://en.wikipedia.org/wiki/Zhujiang_New_Town) & [Huacheng Square](https://en.wikipedia.org/wiki/Huacheng_Square)
- **North Anchor & Tianhe Core:**
  - Wikipedia — [CITIC Plaza](https://en.wikipedia.org/wiki/CITIC_Plaza) (Dennis Lau & Ng Chun Man; 390.2 m, chamfered corners, twin spires, turquoise curtain wall)
  - Wikipedia — [Tianhe Stadium](https://en.wikipedia.org/wiki/Tianhe_Stadium) (Tianhe Sports Center oval bowl & park)
  - Wikipedia / Benoy — [Parc Central (Guangzhou)](https://en.wikipedia.org/wiki/Parc_Central_(Guangzhou)) & [Archello: Parc Central](https://archello.com/project/parc-central) (double-koi curved canopies & sunken green plaza)
  - Wikipedia — [Teemall](https://en.wikipedia.org/wiki/Teemall) & [Grandview Mall](https://en.wikipedia.org/wiki/Grandview_Mall)
- **CBD Twin Towers:**
  - Wikipedia / WilkinsonEyre — [Guangzhou International Finance Center](https://en.wikipedia.org/wiki/Guangzhou_International_Finance_Center) (438.6 m, rounded-triangular diagrid)
  - Wikipedia / KPF — [Guangzhou CTF Finance Centre](https://en.wikipedia.org/wiki/Guangzhou_CTF_Finance_Centre) (530 m, 4 stepped setbacks, terracotta/white mullions)
- **Four Cultural Venues:**
  - Wikipedia / Zaha Hadid Architects — [Guangzhou Opera House](https://en.wikipedia.org/wiki/Guangzhou_Opera_House) (twin black & white faceted pebbles)
  - Wikipedia / Rocco Design — [Guangdong Museum](https://en.wikipedia.org/wiki/Guangdong_Museum) (cantilevered lacquered openwork treasure box)
  - Wikipedia — [Guangzhou Library](https://en.wikipedia.org/wiki/Guangzhou_Library) (staggered leaning stacked books)
  - Reference search keywords for Guangzhou Second Children's Palace: `"广州市第二少年宫 建筑外观"` (lying-K white volume + central oval glass drum)
- **Pearl River Islands & Bridges:**
  - Wikipedia — [Haixinsha Island (Tianhe District)](https://en.wikipedia.org/wiki/Haixinsha_Island_(Tianhe_District)) (ship-shaped island, 4 × 87 m sail LED masts)
  - Wikipedia — [Ersha Island](https://en.wikipedia.org/wiki/Ersha_Island)
  - Wikipedia / Archello — [Haixin Bridge](https://en.wikipedia.org/wiki/Haixin_Bridge) (curved oblique white pedestrian arch, 198 m span)
  - Wikipedia — [Liede Bridge](https://en.wikipedia.org/wiki/Liede_Bridge) (128 m single clam-shell suspension pylon)
  - Wikipedia — [Guangzhou Bridge](https://en.wikipedia.org/wiki/Guangzhou_Bridge)
- **South Anchor & Waterfront:**
  - Wikipedia / Mark Hemel (IBA) — [Canton Tower](https://en.wikipedia.org/wiki/Canton_Tower) (600 m twisted hyperboloid lattice + 146 m mast + rainbow LED bands)
  - Architecture reference — [Gooood: Guangzhou Museum of Art New Hall](https://www.gooood.cn/) (search `"Guangzhou Museum of Art"` / `"广州艺术博物院新馆"`, 40 m blooming kapok flower with 21,008 solar fish-scale glass petals)
  - Wikipedia — [Haizhu Tram](https://en.wikipedia.org/wiki/Haizhu_Tram) (THZ1 grass-embedded riverside tramway & Party Pier station)

---

## 7. CFM MCP / "K3.2" Tooling Check (Read-Only)

- **Status:** CFM MCP tools (`list_assets`, `get_workflow`, or any CFM MCP server binding) are **not enabled/exposed** in `gz-research`'s current toolset (only standard file/command/web/swarm tools are available).
- **Action Taken:** No paid image generation or external workflow was triggered. If reference-image generation via a `"K3.2"` workflow/asset is desired in a later phase, `@coordinator` (or an agent running in a session with CFM MCP connected) should run the read-only `list_assets` / `get_workflow` check directly.
