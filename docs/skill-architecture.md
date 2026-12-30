# Afterbloom Paper Diorama — Architecture & Adaptation Guide

> **Scope**: Technical breakdown of upstream [`afterbloom-paper-diorama`](../vendor/afterbloom-paper-diorama/) (`v1.2.0`, `examples/PaperTown/`), verified local toolchain results on this Linux `aarch64` host, and concrete blueprints for adapting the pipeline to a **Guangzhou New Central Axis & Pearl River** organic map-slice paper diorama.

---

## 1. Local Environment & Portable Rebuild Verification

### Installed Tooling Audit (Linux `aarch64`, NVIDIA GB10)
| Component | Status on Host | Notes |
| --- | --- | --- |
| **Python / Pillow** | Python `3.12.3` + **Pillow `10.2.0`** | Upstream `BUILD.md` lists Pillow `13.0.0`; **Pillow `10.2.0` works cleanly with zero errors** (only uses `Image.open`, `Image.frombytes`, `.convert("RGBA")`, `.tobytes()`, `.save()`). |
| **Lua / LuaJIT** | CLI `lua5.4` / `lua` / `luajit` **not on PATH**; **`liblua5.4.so.0` (5.4.6) IS installed** | `/lib/aarch64-linux-gnu/liblua5.4.so.0` is present via `liblua5.4-0:arm64`. |
| **Aseprite** | **Not installed** | Not required — `tools/raster.lua` + `tools/rebuild.py` synthesize both runtime PNGs and valid single-frame layered `.aseprite` masters directly. |
| **Godot** | **Not installed** (checked `PATH`, `/usr/bin`, `/usr/local/bin`, `/opt`, `~/apps`, flatpak, snap) | Upstream PaperTown targets Godot `4.7.2` Forward+. See Section 5 for rendering alternatives. |
| **Browser / GPU / Media** | **Google Chrome `151.0.7922.173`**, **Node `v24.22.1`**, **FFmpeg `7.0.2`**, **NVIDIA GB10** (driver `580.173.02`, Vulkan `1.4.328.1`, Mesa EGL/GL/Vulkan) | Ideal for an interactive WebGL2 renderer + headless Chrome capture. (`numpy`, `playwright`, `xvfb-run` are not installed.) |

### Portable Rebuild Test Result (`scratch-test/paper-art`)
- **Upstream `verify.py`**: `PASS 113 listed files and literal resource links`.
- **Direct `rebuild.py`**: Fails only with `FileNotFoundError: 'lua5.4'` because the `lua5.4` CLI executable is absent (the portable runner `tools/raster.lua` requires a Lua 5.4 runtime for `//`, bitwise `& | << >>`, and `string.pack("<I4")`).
- **Zero-install workaround (verified)**: A 35-line Python `ctypes` shim (`scratch-test/lua54_shim.py`) loads system `liblua5.4.so.0`, populates Lua's global `arg` table, and executes `luaL_loadfilex` + `lua_pcallk`.
- Running:
  ```sh
  python3 -B vendor/afterbloom-paper-diorama/examples/PaperTown/tools/rebuild.py \
    scratch-test/paper-art --lua "$PWD/scratch-test/lua54_shim.py"
  python3 -B vendor/afterbloom-paper-diorama/examples/PaperTown/tools/check_masters.py \
    scratch-test/paper-art
  ```
  produced:
  - `PASS  14 editable masters, 28 runtime sheets match in RGBA`
  - `PASS  50 master layers checked against the packaged references`
- **Takeaway**: We can run **100% native upstream Lua 5.4 procedural pixel-art generation** on this machine with zero package installations, outputting bit-exact PNGs and editable `.aseprite` files, and promote `lua54_shim.py` into our project `tools/` when we start authoring Guangzhou builders.

### Skills Installed Locally
Copied the 5 `v1.2.0` skill folders from `vendor/afterbloom-paper-diorama/skills/` into workspace `.agents/skills/` (leaving global `~/.agents/skills/` untouched):
- `afterbloom-paper-art`
- `afterbloom-paper-terrain`
- `afterbloom-paper-ui`
- `afterbloom-paper-construction`
- `afterbloom-paper-music`

---

## 2. Pixel Projection Math, Palette & Triple-Sheet Landmark Authoring

### 2.1 Exact 2:1 Isometric Projection Math
Two tightly synced coordinate spaces exist — **World/Grid space** (`iso_grid_math.gd` + `build_iso_diorama_canvas.lua`) and **Local Building/Voxel space** (`iso_bldg_lib.lua`):

1. **Tile & World Grid (`iso_grid_math.gd`)**:
   - Base tile diamond: **`TILE_W = 32 px`**, **`TILE_H = 16 px`** (`HALF_W = 16`, `HALF_H = 8`), exact 2:1 staircase (`dx = ±2` per `dy = ±1`) with a 4 px apex (`x ∈ [14..17]` at `y = 0`).
   - Grid `(gx, gz)` centered around `cx = (grid_w - 1) / 2`, `cz = (grid_h - 1) / 2`:
     ```text
     world_x = ((gx - cx) - (gz - cz)) * 16.0
     world_y = ((gx - cx) + (gz - cz)) * 8.0
     ```
     - `+gx` moves **SE** `(+16, +8)`; `+gz` moves **SW** `(-16, +8)`; `(0, 0)` is the **North** apex; `(W-1, H-1)` is the **South** front tip.
   - Inverse (`world_to_grid_f`):
     ```text
     u = world_x / 16.0,  v = world_y / 8.0
     gx = 0.5 * (v + u) + cx,  gz = 0.5 * (v - u) + cz
     ```
   - **Elevation**: `ELEV_STEP_PX = 8.0` per discrete tier (`h = 0` recessed river `+8 px`, `h = 1` ground `0 px`, `h ≥ 2` elevated `-8 * (h - 1) px`).
   - **Painter's depth ordering (`z_index`)**:
     - Single cell / continuous prop: `cell_sort_y(gx, gz) = round((rx + rz) * stride)` (`stride = 8`, or `4` when `grid_w + grid_h > 416`).
     - Multi-tile footprint `(origin, footprint)`: `footprint_sort_y = (rx_min + rx_max + rz_min + rz_max) * (stride / 2)`, placing multi-tile buildings on the **exact same sorting scale** as trees, roads, and moving actors.
   - **Bottom-tip anchor**: `footprint_bottom_world` returns the South diamond vertex of the footprint (`south_cell_center + (0, +8)`).

2. **Local Building Space (`iso_bldg_lib.lua`)**:
   - Sub-tile resolution: **16 local units per 1 grid tile** (so a `2 × 2` lot is `u ∈ [0..32], v ∈ [0..32]`).
   - Projection (`L.proj(ox, oy, u, v, z)`):
     ```lua
     sx = ox + (u - v)
     sy = oy + math.floor((u + v) / 2) - (z or 0)
     ```
     - `(ox, oy)` is the **North-top origin** of the base plane (`u = 0, v = 0, z = 0`).
     - For an `N × M` tile footprint (`U = 16*N`, `V = 16*M`), the South bottom tip `(u = U, v = V, z = 0)` projects to:
       ```text
       anchor_x = ox + (U - V)
       anchor_y = oy + floor((U + V) / 2)
       ```
     - Example (`2 × 2` PaperTown cottage, `80 × 80` sprite): `U = V = 32`, bottom anchor `(ax, ay) = (40, 74)` ⇒ `ox = 40`, `oy = 74 - 32 = 42`.
   - **Lighting convention**: Fixed **upper-left directional sun** across all sprites — top surfaces brightest, **SW face** (`v` fixed, facing down-left) sunlit warm, **SE face** (`u` fixed, facing down-right) cool-shaded.

### 2.2 Locked 96-Color Palette (`afterbloom_iso_paper.gpl`)
- **Strict rules**: Binary alpha only (`0` or `255`), **never `#000000` or `#FFFFFF`**. All exterior ink outlines use warm espresso `#3B2820` (`ink`) or `#2C1D17` (`ink_deep`).
- **Key ramps for Guangzhou modern + subtropical urban diorama** (already built into the 96-color palette!):
  - **Archival paper & ink (0–5)**: `ink_deep #2C1D17`, `ink #3B2820`, `ink_sepia #5E483C`, `paper_edge #F4EDD9`, `paper_cream #FBF7EA`, `paper_ivory #FCF9EF`.
  - **Subtropical foliage (6–12, 48–55, 68–74)**: Meadow grass (`#5A7A36`..`#CAD880`), Pine (`#27442B`..`#6E9C5C`), **Deep Jungle / Banyan** (`#1B3B2E`..`#8CC47A` + `#D984A0` kapok/bougainvillea blossom), Sakura/Bauhinia (`#C46A89`..`#FCE0E8`).
  - **Pearl River & embankments (18–30, 89–90)**: Limestone & granite plazas (`#8A7E6B`..`#EFE9D8`), River water (`#367B98`, `#4799B5`, `#5CB6CF`, `#78CCE0`, `#EDF9FA`), Delta sand/silt (`#DFCCA4`, `#B8A47E`).
  - **Modern Steel, Curtain-Wall Glass & Neon/LED (56, 81–88, 91–95)**:
    - `steel_dark #56616E`, `steel_mid #82909E`, `steel_light #B8C4CF`, `coal_deep #25262E`, `coal_mid #464A57`
    - `window_glass #627D8C`, `glass_tint #7AA7BF`, `crystal_deep #4A8EB8`, `crystal_mid #7BC8E6`, `crystal_hi #D4F3FC`
    - `copper_patina #4E9B87`, `copper_mid #C4733B`, `copper_hi #E6A364`
    - `wifi_violet #8D7AC4` (ideal for Canton Tower night spire / LED accents alongside `emit_orange #F09A36`, `emit_gold #FFD066`, `emit_core #FFF2B2`, `sakura_mid #E68DA9`, `crystal_hi #D4F3FC`).
  - **Critical shader synergy**: `iso_diorama_grade.gdshader` (`architectural_finish = true`) matches exact RGB swatches of `steel`, `copper`, `glass`, `stone`, `timber`, and `tile` to give brushed steel and curtain-wall glass quantized specular sky glints and wet rain highlights automatically!

### 2.3 Triple-Sheet Output Format (`day`, `normal`, `emit`)
Every architectural asset is authored in a single layered `.aseprite` master (`day`, `emit`, `normal`, plus optional `Source *` layers after a finish pass) and exported as three **identically sized, pixel-registered RGBA PNGs**:
1. **`<name>.png` (`day`)**: Palette-locked albedo with binary alpha (`0`/`255`) and 1 px 4-connected `#3B2820` outer outline (`L.addOuterOutline`).
2. **`<name>_n.png` (`normal`)**: Tangent-space normal map (`+X` right, `+Y` UP, `+Z` toward viewer, `B >= 128`), **1:1 binary alpha parity** with `day`. Encoded via `L.packNormal(nx, ny, nz)` (not palette-quantized).
   - Canonical architectural face normals in `iso_bldg_lib.lua`:
     - `VEC_WALL_SW = (-0.66, 0.05, 0.75)`
     - `VEC_WALL_SE = (+0.66, 0.05, 0.75)`
     - `VEC_ROOF_SW = (-0.48, 0.62, 0.62)`
     - `VEC_ROOF_SE = (+0.48, 0.62, 0.62)`
     - `VEC_TOP     = ( 0.00, 0.78, 0.62)`
   - `L.finalizeNormalMap(dayImg, normImg)` enforces strict alpha parity and propagates averaged interior normals to 1 px ink outline pixels.
3. **`<name>_emit.png` (`emit`)**: Self-illuminated night/dusk window & beacon mask (transparent everywhere except glowing pixels; never outside opaque `day` silhouette). At Dusk/Night the shader mixes `emit.rgb * emit_gain` with mullion protection (`outline_protect`) and vertical reveal bounce (`±2 px` Y spill onto adjacent plaster/frames).

### 2.4 Authoring Custom Taller & Wider Landmarks (Guangzhou Icons)
Nothing in `iso_bldg_lib.lua`, `tools/raster.lua`, or the shaders hardcodes `80 × 80` — sprite dimensions and anchors are per-asset! To author Guangzhou landmarks cleanly:
- **Canvas & anchor sizing rule**:
  - For footprint `(N × M)` tiles (`U = 16N`, `V = 16M`) and max pixel height `Z_max` (with 6–10 px headroom + 4 px bottom skirt):
    ```text
    W >= U + V + 16          (even integer; e.g. 96, 128, 160, 192)
    H >= floor((U+V)/2) + Z_max + 16
    anchor_x = floor(W / 2)  (for symmetric N==M; shift by (U-V)/2 if N!=M)
    anchor_y = H - 6
    ox = anchor_x - floor((U - V) / 2)
    oy = anchor_y - floor((U + V) / 2)
    ```
  - Always register `anchor = (anchor_x, anchor_y)` in the scene manifest so visible sprite, shadow caster, and water mirror all pivot on the exact same footprint South tip.
- **Landmark construction recipes using existing library primitives**:
  1. **Canton Tower (广州塔 — twisted hyperboloid lattice + antenna spire)**:
     - Suggested canvas: e.g., `112 × 240` (or `96 × 224`), footprint `2 × 2` or `3 × 3`, `Z_max ≈ 190–205 px`.
     - Stack rotated elliptical rings along `z = 0..145` using a waist profile `rx(z) = r_min + (r_max - r_min) * ((z - z_waist)/h)^2` and twist angle `θ(z)` (similar to `L.drawOctagonSlice`, generalized to a rotated 2:1 ellipse).
     - Draw diagonal steel diagrid ribs (`steel_light`/`steel_mid`/`steel_dark`) + recessed glass core (`glass_tint`/`window_glass`) + smooth cylindrical/hyperboloid tangent normals `(cos φ, 0.12, sin φ)`.
     - Emit sheet: signature multi-band rainbow/warm-amber+violet+cyan LED ribs (`emit_gold`, `sakura_light`, `crystal_hi`, `wifi_violet`) + blinking aviation beacon at antenna tip (`z_max`).
  2. **CTF Finance Centre (东塔) & Guangzhou IFC (西塔)**:
     - Suggested canvas: `96 × 176` (footprint `2 × 2`, `Z_max ≈ 125–140 px`).
     - **East Tower (CTF)**: Stepped setback rectangular prism (4 receding vertical tiers using `paintWallSW` / `paintWallSE` with terracotta/stone mullion fins `stone_sun`/`stone_mid` + `glass_tint`/`crystal_deep` curtain wall + warm horizontal setback terrace glow in `emit`).
     - **West Tower (IFC)**: Smoothly tapered rounded-triangular prism (`z = 0..130`), authored with stacked horizontal cross-section slices (like `drawOctagonSlice`) and crisp diagrid bracing in `steel_light`/`glass_tint`, with diagonal light bands in `emit`.
  3. **CITIC Plaza (中信广场)**:
     - Suggested canvas: `112 × 160` (footprint `3 × 2` including twin flanking podium/annex towers + central 80-story square tower + twin rooftop spires).
     - Paint with `paintWallSW`/`paintWallSE` in pale champagne-silver (`stone_crown`/`steel_light` sunlit SW, `steel_mid`/`stone_shade` SE) and crisp horizontal curtain-wall floor bands; crown spires in `steel_light` + amber/ivory `emit` vertical stripes.
  4. **Pearl River Bridges (猎德大桥 Liede Bridge / 广州大桥 / 海心桥 Haixin Footbridge)**:
     - Adapt `L.drawArchedBridge` (`iso_bldg_lib.lua:2466`): iterate strictly back-to-front in `sumUV = u + v`, use continuous vertical column fills (`syBot`..`syTop`) to eliminate sawtooth artifacts, and compute analytic normals from the deck/arch derivative.
     - For **Liede Bridge** (iconic shell-arch / single-pylon cable-stayed), paint the deck + piers first, then the parabolic curved steel pylon arch (`stone_ivory`/`steel_light`) and Bresenham fan stay-cables (`L.line` with `steel_mid` + warm cable/arch uplights on `emit`).
     - **Span & sorting note**: Wide bridges spanning 4–8 river tiles should either be placed in the sorted world layer with their river-center `z_index`, OR split into deck-surface (under boats) + upper arch/pylon (sorted at bridge centerline) so water reflections mirror the arch cleanly in `BankMirror`.
- **Tall sprite caveats**:
  - **Water reflection (`BankMirror`)**: A `200 px` Canton Tower reflected vertically at `-0.82×` needs enough vertical room below the river inside the mirror viewport (or an enlarged world-canvas origin/size) so the reflection doesn't clip!
  - **Shadow caster (`Silhouette`)**: Tall towers cast long diagonal shadows (`sweep ≈ (0.76..1.06, 0.36..0.42)`); ensure `Silhouette` viewport bounds cover the full cast extent, and use `island_clip` to cleanly crop shadow overhang off the archival paper margin.
  - **Point lights limit**: Upstream `iso_diorama_grade.gdshader` and `iso_atmosphere_overlay.gdshader` default to `point_lights[8]`. For a dense urban axis (Canton Tower, Huacheng Square, East/West Towers, Haixinsha, bridges), either cluster into 8 major district/landmark glow pools OR expand the uniform array to `16`–`24` in our custom shader.

---

## 3. Breaking Out of the Square Slab: Organic Map-Slice Diorama Canvas

### 3.1 How PaperTown's 5 Registered Canvas Layers Work
`build_iso_diorama_canvas.lua` generates 5 pixel-registered `512 × 320` PNGs from one `diorama_canvas.aseprite` sprite (anchor `(256, 144)` = world `(0, 0)`):

| Layer / File | Role in Pipeline | Key Coupling |
| --- | --- | --- |
| `diorama_island_clip.png` | Binary white mask of the **top surface only** (land + open river, excluding cutaway cliff walls and paper margin). | Clips `iso_shadow_composite.gdshader` so cast shadows land on terrain/water with zero spill onto paper or cutaway cliffs. |
| `diorama_river_mask.png` | Binary white mask of **open recessed water** (where `riverSDF(px, py) < 0` AND `riverSDF(px, py - RIVER_DROP) < 0`, plus the front cutaway water meniscus). | Drives `iso_water_reflection.gdshader` (discards where `alpha < 0.5`; checks `±1..3 px` neighbors for shore foam & northern bank overhang shade). |
| `diorama_river_bed.png` | Painted riverbed shoals/pebbles (drawn across open water + `3 px` under-bank bleed to prevent seam gaps). | Rendered beneath `river_mask` (`z = -32`), visible through semi-transparent water (`alpha 0.44–0.83`). |
| `diorama_ground_day.png` | Land top surface (meadow, plazas, roads, parks, exposed vertical back-banks of height `RIVER_DROP = 4 px`) + `CLIFF_H = 22 px` sculptural cutaway rim (limestone ashlar / layered cocoa soil / river cross-section) + 1 px `#3B2820` outer outline. | Transparent wherever `river_mask` is white (`z = -24`, above water `-28`). |
| `diorama_ground_n.png` | Tangent-space normal map matching `ground_day` alpha 1:1 (rolling ground normals, steep bank normals, SW/SE cliff bevel normals). | Bound as `normal_tex` on `ground_day`'s `diorama_grade` material. |

**Why PaperTown looks like a rigid square diamond**:
1. `inIslandTop(px, py)` tests `diamondRowBounds(py)` — a hardcoded `448 × 224` 2:1 diamond.
2. `frontRimY(px)` hardcodes two straight lines forming a `V` at `x = 255`.
3. `renderer.gd:_draw_slab_shadow()` draws two hardcoded 4-vertex diamond polygons underneath the slab (`Grid.slab_diamond_points`).
4. `iso_atmosphere_overlay.gdshader` computes an **analytic diamond SDF** (`abs(x)/half_w + abs(y)/half_h`) instead of sampling `island_clip_tex` (even though `island_clip_tex` is already declared as a uniform on line 11!).

### 3.2 How to Build an Organic Guangzhou Map-Slice Silhouette
Everything in the 5-layer architecture is already **mask-driven** — breaking out of the square diamond requires replacing only the 4 geometric assumptions above with a **general 2D land-slice SDF `islandSDF(gx, gz)`**:

1. **Define an Organic Map-Slice SDF `islandSDF(gx, gz)`**:
   - Instead of `0 <= gx < W && 0 <= gz < H`, define the diorama footprint in continuous map/grid coordinates as a **smooth union (`smin`) of geographic capsules / rounded polygons** tracing the Guangzhou New Central Axis + Pearl River bend:
     - **North corridor**: Tianhe Sports Center → CITIC Plaza → Huacheng Square (Zhujiang New Town) — elongated north–south urban ribbon with subtle rounded district lobes.
     - **Central bend**: Sweeping east–west Pearl River curve wrapping **Ersha Island (二沙岛)** and **Haixinsha Island (海心沙)**, flaring wider along the riverfront promenade and tapering organically at the east/west river entry & exit cuts (like a sculpted cartographic relief cut out of a map).
     - **South promontory**: Canton Tower / Chigang Pagoda peninsula protruding naturally southward along the axis.
   - Add low-frequency `fbm2D` edge wobble (`±0.15–0.35` tiles, suppressed at clean architectural/riverfront cut planes) so the silhouette reads as a bespoke **museum architectural scale-model / map-slice**, never a generic square tile block.
   - Use a larger widescreen canvas suited to the elongated axis + Pearl River sweep (e.g. **`960 × 540`** or **`800 × 520`** at 1× pixel art, zoomed 1.5×–2× into `1280 × 720` / `1920 × 1080`).

2. **Generalized Cutaway Cliff Extrusion (Column Scan — Works for ANY Arbitrary Silhouette!)**:
   - Replace hardcoded `frontRimY(px)` with a **per-column bottom-edge scan** on the boolean `inIslandTop(px, py)` bitmap:
     - For every pixel `(px, py)` where `inIslandTop(px, py)` is `true` AND `inIslandTop(px, py + 1)` is `false`, that pixel is a **front-facing cutaway rim**!
     - Extrude vertically downward for `dy = 1..CLIFF_H` (e.g. `18–26 px`), stopping if another forward lobe of `inIslandTop` begins below it (for concave bays/bends!).
     - Determine **SW vs. SE cliff lighting** directly from the silhouette tangent `d(y_rim)/dx` (or `grad(islandSDF)`):
       - Rim sloping down-right (`dy/dx > 0`) ⇒ **SW sunlit face** (`NORM_WALL_SW`, warm limestone / archival museum plinth / riverfront granite quay + cocoa earth strata).
       - Rim sloping down-left (`dy/dx < 0`) ⇒ **SE cool-shaded face** (`NORM_WALL_SE`, stepped 1 value darker).
     - Where the Pearl River spline exits the organic rim (`riverSDF < 0` at a rim pixel), paint the **recessed 4 px water meniscus + turquoise cutaway cross-section** (just like PaperTown's `isRiverMouth`), giving clean translucent water slices at both the west and east ends of the Pearl River!
     - Add the 1 px `#3B2820` espresso ink outline around the entire exterior perimeter (north edges + cliff side edges + cliff bottom edge).

3. **Multi-Channel River & Island Support (Ersha Island & Haixinsha)**:
   - Represent the Pearl River as a **union of splines** (main channel + north/south bifurcated branches around Ersha Island & Haixinsha), OR `riverSDF = max(mainChannelSDF, -islandLobeSDF)`!
   - Subtracting island lobes (`-islandLobeSDF`) automatically carves **authentic islands inside the river** with continuous 4 px vertical earthen/granite embankments, sandy shoals, foam shorelines, and crisp water reflections — zero special cases needed in the water shader!

4. **Drop Shadow & Atmosphere Clip Fix for Non-Square Silhouettes**:
   - **Floating slab drop shadow**: Instead of drawing 2 hardcoded 4-point diamond polygons (`_draw_slab_shadow`), generate the drop shadow directly from `diorama_island_clip.png` (shifted `+(2, CLIFF_H)` and `+(4, CLIFF_H+3)` and tinted soft archival sepia/indigo at low opacity, or blurred 1–2 px). It will hug every curve of the Pearl River bend and Canton Tower peninsula automatically!
   - **Atmosphere shader (`iso_atmosphere_overlay.gdshader`)**: Replace the analytic `diamond_sdf` on line 43 with a sampled/feathered lookup of `island_clip_tex` (already bound as a uniform!), so diagonal volumetric sunbeams and dusk troughs clip cleanly to the organic map-slice silhouette with zero leakage onto the archival paper.

---

## 4. The Five Godot Shaders & Compositing Pipeline

PaperTown's renderer (`renderer.gd`) uses **two offscreen `SubViewport`s** (`Silhouette` and `BankMirror`, both `512 × 320`, `UPDATE_ONCE` on edits/lighting/animation ticks) and **five `canvas_item` unshaded shaders** composited in strict `z_index` order:

```text
z = -100 (CanvasLayer -10) : [Pass 1] iso_paper_backdrop      (Full-screen archival rice paper / dusk apricot / starry indigo)
z = -50                    :          slab drop shadow         (2 translucent polygons beneath cutaway cliff)
z = -32                    : [Pass 2] diorama_river_bed        (diorama_grade, ground_finish)
z = -28                    : [Pass 3] diorama_river_mask       (iso_water_reflection <- BankMirror SubViewport)
z = -24                    : [Pass 2] diorama_ground_day       (diorama_grade, ground_finish + ground_n)
z = -20                    : [Pass 2] roads (terrain_tiles)    (diorama_grade, ground_finish)
z = -14                    : [Pass 4] diorama_island_clip      (iso_shadow_composite <- Silhouette SubViewport)
z = 0..2000 (depth-sorted) : [Pass 2] plants, buildings, trees (diorama_grade, foliage/architectural_finish + _n + _emit)
z = 2020                   : [Pass 5] diorama_island_clip      (iso_atmosphere_overlay: sunbeams + lantern blooms)
HUD CanvasLayer            :          UI & overlays (ungraded)
```

### Shader-by-Shader Breakdown

1. **Pass 1 — Paper Backdrop (`iso_paper_backdrop.gdshader`)**:
   - Radial vignette across 3 archival presets: Day `#FBF7EA → #F4EDD9`, Dusk `#F2DEC0 → #E6CEAA`, Night `#1E2538 → #171D2E` (with optional `cream_paper_lock`).
   - Subtle procedural woven rice-paper fiber + tooth grain.
   - At Night (`night_amount > 0.15`), renders pixel-snapped twinkling 1 px dot / 3 px plus cream stars (`#FBF4DC`) in the upper 58% sky and a procedural crescent moon with soft halo.

2. **Pass 2 — Surface Grading (`iso_diorama_grade.gdshader`)**:
   - **Editorial calibration**: Pulls raw chroma back by 17% (`mix(luma, rgb, 0.83)`) and protects dark ink outlines (`outline_protect = smoothstep(0.15, 0.32, raw_luma)`) so outlines soften into warm umber/plum/slate instead of harsh black.
   - **Tangent-space normal lighting**: Decodes `normal_tex` (`+X` right, `+Y` up, `+Z` camera), computes `dot(N, sun_dir)` with per-mode sun directions:
     - Day: `normalize(-0.60, 0.72, 0.35)` — warm ivory highlight vs dusty slate-sage shade.
     - Dusk: `normalize(-0.78, 0.48, 0.40)` — terracotta-gold sun `(1.22, 0.86, 0.56)` vs cool plum-indigo shadow `(0.36, 0.34, 0.50)`.
     - Night: `normalize(0.42, 0.72, 0.55)` — deep indigo ambient `(0.21, 0.27, 0.44)` + upper-right moonlight rim.
   - **Material finish branches**:
     - `ground_finish`: Remaps meadow greens across Day/Dusk/Night ramps while preserving stepped albedo shapes.
     - `architectural_finish`: Inspects exact 24-bit palette swatches! Applies recessed-lip sky occlusion (`2 px` upward normal check), matte pore darkening on stone/timber/tile, and **quantized 4-step specular sky glints on `steel`, `copper`, and `glass`**.
   - **Multi-point lantern illumination (`point_lights[8]`, `vec4(world_x, world_y, radius, intensity)`)**: Elliptical 2:1 iso distance (`d_iso = (dx, dy * 1.46)`), normal-modulated warm honey-amber pools with soft-knee Reinhard compression (`L / (1 + 0.8*L)`).
   - **Emissive map (`emit_tex`)**: Activated at Dusk (`0.60×` arch) and Night (`1.04×`), with mullion protection, soft highlight shoulder (preventing blow-out to `#FFFFFF`), and `±2 px` vertical warm interior bounce onto adjacent non-emissive frames.
   - *(Optional unused features built in: 4 seasons, rain wet sheen, staged snow maps, footprint dents, wind micro-flutter.)*

3. **Pass 3 — Water & Reflection (`iso_water_reflection.gdshader`)**:
   - Samples `river_mask` (discards outside water) and detects `1–3 px` shore proximity + northern bank overhang shadow.
   - With `local_river_optics = true` (used in PaperTown):
     - Multi-frequency world-space wave field (`drift`, `swell`, `crest`, `cross_wave`) perturbs lookup into `reflection_tex` (`BankMirror` SubViewport, where every building/tree is rendered vertically flipped at `Transform2D(RIGHT, (0, -0.82), foot + (0, 4))`).
     - Warm emissive lights trail further down-wave at Dusk/Night (`4 px` upstream warm stretch).
     - Adds depth-tinted water body, wave-crest sky scatter, optional vertical golden shimmer pillars (`water_shimmer_anchors[4]`), and moving 1 px sunlit glints.

4. **Pass 4 — Clipped Cast Shadows (`iso_shadow_composite.gdshader`)**:
   - `Silhouette` SubViewport renders every building/tree with a sheared `Transform2D(RIGHT, -sweep, base)`:
     - Day/Dusk: unified directional `sweep = lerp((0.76, 0.36), (1.06, 0.42), dusk)`.
     - Night: radial cast away from the nearest active lamp (`normalize(foot - lamp) * (0.6, 0.32)`).
   - Clips strictly to `island_clip_tex.a >= 0.5`.
   - Quantizes Day/Dusk alpha into crisp pixel-art silhouette steps (`0`, `0.33`, `0.67`, `1.0`) — **eliminating ugly double-alpha overlap blotches** — and tints cool slate-indigo (`#12254C` Day `0.41α`, twilight plum Dusk `0.49α`, deep indigo Night `0.58α`).

5. **Pass 5 — Atmospheric Overlay (`iso_atmosphere_overlay.gdshader`)**:
   - Day & Dusk: 4 diagonal (`~42°` UL→LR) warm-ivory/apricot volumetric sunbeams + subtle cool trough contrast, clipped strictly inside the island boundary.
   - Dusk & Night: 3-tier Gaussian radial lantern glass bloom halos (`core`, `mid`, `outer`) with subtle time flicker and soft-knee alpha cap (`<= 0.72`).
   - **Important adaptation**: Currently clips using an analytic diamond SDF (`slab_half_extents`); for our organic Guangzhou map-slice, switch `strict_island` to sample `island_clip_tex` (with a 4-tap feather).

---

## 5. Rendering Options (Since Godot Is Absent on This Host)

Godot is **not installed** anywhere on this Linux `aarch64` host. We have three clean options — **Option A is strongly recommended** as our primary interactive renderer, with Option B as an optional zero-browser fallback or Option C if the user later authorizes installing Godot:

### Option A (Recommended): Standalone HTML5 + WebGL2 Renderer (`web/` — Zero Installs!)
- **Why it is an almost 1:1 port**: All 5 Godot shaders are pure 2D `canvas_item` GLSL fragment shaders with no 3D/Forward+ dependencies! Porting them to WebGL2 (`#version 300 es`) takes only mechanical uniform/coordinate syntax translation (`TEXTURE` → `u_tex`, `UV` → `v_uv`, `COLOR` → `fragColor`).
- **Two FBOs mirror Godot's exact two `SubViewport`s**:
  - `fboShadow` (`Silhouette`) & `fboMirror` (`BankMirror`) with `NEAREST` filtering, rendered on load / lighting toggle / animation tick.
- **Runs locally today**:
  - Interactive live preview via Node `v24` static server + **Google Chrome 151** with **NVIDIA GB10 hardware WebGL2**.
  - Automated headless screenshot verification (`Day`, `Dusk`, `Night`, close-ups) via `google-chrome --headless --screenshot` (or Chrome DevTools Protocol over Node) — no `xvfb` or Godot needed!
  - Works cross-platform in any browser for sharing/presenting the Guangzhou diorama directly.
- **Plus**: Can still consume the exact same Lua-generated PNG triple-sheets (`day`, `_n`, `_emit`) and 5 canvas plates (`ground_day`, `ground_n`, `river_bed`, `river_mask`, `island_clip`), so the art pipeline remains **100% Godot-compatible** if ever opened in Godot 4.7+ later.

### Option B (Lightweight Verification): Pure Python + Pillow Offline Compositor
- Can composite the 5 canvas layers, sorted landmark sprites, simplified normal-lit Day/Dusk/Night grading, flipped reflections, and clipped cast shadows in pure Python (using `Pillow 10.2.0`) for quick static contact-sheet checks during sprite authoring.
- Much slower for real-time animation/pan/zoom and lacks `numpy` on this host, so best used only for quick sprite QA sheets if needed — not as the final showcase renderer.

### Option C (Requires Explicit User Authorization): Install Godot 4.x Linux `arm64`
- Official Godot 4 Linux `arm64` binaries can run on this machine (NVIDIA GB10 + `libvulkan1` 1.4.328.1 are installed).
- However, installing binaries requires user authorization (and note upstream PaperTown specifies `4.7.2` Forward+, plus headless GUI capture needs either a display or `xvfb`).
- **Recommendation**: Build the **Lua 5.4 art pipeline (using our `liblua5.4.so.0` shim)** + **WebGL2 5-pass shader renderer** right now so the entire Guangzhou diorama runs interactively and renders pixel-crisp screenshots immediately with zero system installs, while keeping the asset directory structure 100% compatible with Godot if the user later wants a Godot export too.
