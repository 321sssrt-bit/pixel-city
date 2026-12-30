-- gz_lib.lua — Guangzhou Afterbloom 2:1 Isometric Paper Diorama Art SDK
--
-- Shared Lua 5.4 pixel-art library for terrain-artist, landmark-north, and landmark-south.
-- Strict Afterbloom rules:
--   * Locked to aseprite/palettes/gz_paper.gpl (96 classic Afterbloom + 16 Guangzhou accents).
--   * Binary alpha only (0 or 255), zero #000000 or #FFFFFF.
--   * Paired tangent-space normal maps (*_n.png): +X right, +Y UP, +Z toward viewer (B >= 128),
--     1:1 binary alpha parity with albedo (*_day / <id>.png).
--   * Night emissive maps (*_emit.png): strictly inside opaque day pixels, mullion/ink clean.
--   * Fixed upper-left sunlight: top brightest, SW face (v fixed) warm-sunlit, SE face (u fixed) cool-shaded.

local G = {}

G.TRANSPARENT = app.pixelColor.rgba(0, 0, 0, 0)
G.MASK_WHITE  = app.pixelColor.rgba(255, 255, 255, 255)
G.N = nil -- active normal map Image (bound automatically by G.newTriple)

-- ============================================================================
-- Single Source of Truth: Central Axis 48x50 Grid & 1152x768 Canvas Geometry
-- (Matches gz-diorama/data/districts/central_axis.json & web WebGL2 engine)
-- ============================================================================
G.GRID_W   = 48
G.GRID_H   = 50
G.TILE_W   = 32
G.TILE_H   = 16
G.HALF_W   = 16
G.HALF_H   = 8
G.CENTER_X = 23.5
G.CENTER_Y = 24.5

G.CANVAS_W   = 1152
G.CANVAS_H   = 768
G.ORIGIN_X   = -608
G.ORIGIN_Y   = -368
G.ANCHOR_X   = 608
G.ANCHOR_Y   = 368
G.CLIFF_H    = 22
G.RIVER_DROP = 4

-- Orientation A (compass-accurate):
--   +gx = East (Bottom-Right), +gy = South (Bottom-Left), -gy = North (Top-Right)
function G.gridToWorld(gx, gy)
  local dx = gx - G.CENTER_X
  local dy = gy - G.CENTER_Y
  return (dx - dy) * G.HALF_W, (dx + dy) * G.HALF_H
end

function G.worldToGrid(wx, wy)
  local u = wx / G.HALF_W
  local v = wy / G.HALF_H
  return 0.5 * (v + u) + G.CENTER_X, 0.5 * (v - u) + G.CENTER_Y
end

function G.gridToCanvas(gx, gy)
  local wx, wy = G.gridToWorld(gx, gy)
  return wx + G.ANCHOR_X - 0.5, wy + G.ANCHOR_Y - 0.5
end

function G.canvasToGrid(px, py)
  local wx = px - (G.ANCHOR_X - 0.5)
  local wy = py - (G.ANCHOR_Y - 0.5)
  return G.worldToGrid(wx, wy)
end

-- ============================================================================
-- Palette Loader (112 Colors = 96 Classic Afterbloom + 16 Guangzhou Accents)
-- ============================================================================
local PALETTE_KEYS = {
  -- Inks & Archival Paper (1..6)
  "ink_deep", "ink", "ink_sepia", "paper_edge", "paper_cream", "paper_ivory",
  -- Meadow Grass & Crops (7..13)
  "grass_ao", "grass_shade", "grass_mid", "grass_sun", "grass_tip", "crop_deep", "crop_bright",
  -- Soil Strata & Farm Earth (14..18)
  "soil_deep", "soil_dark", "soil_mid", "soil_warm", "soil_hi",
  -- Limestone, Bridge & Cobblestone (19..24)
  "stone_mortar", "stone_shade", "stone_mid", "stone_light", "stone_sun", "stone_crown",
  -- River Water, Foam & Koi (25..31)
  "water_deep", "water_mid", "water_sun", "water_bright", "water_foam", "koi_coral", "koi_peach",
  -- Timber, Windmill & Plaster (32..39)
  "timber_dark", "timber_mid", "timber_warm", "ochre_mid", "ochre_light",
  "plaster_shade", "plaster_mid", "plaster_sun",
  -- Terracotta Roofs & Bakery Brick (40..45)
  "terra_deep", "terra_shade", "terra_mid", "terra_sun", "awning_red", "brick_warm",
  -- Chapel Slate, Conifers, Sakura & Glass (46..57)
  "slate_dark", "slate_mid", "slate_light",
  "pine_deep", "pine_shade", "pine_mid", "pine_sun",
  "sakura_deep", "sakura_mid", "sakura_light", "sakura_hi",
  "window_glass",
  -- Villagers, Mayor Accent & Emissive Gold (58..68)
  "skin_warm", "skin_shade", "tunic_cobalt", "tunic_navy", "mayor_crimson",
  "amber", "emit_orange", "emit_gold", "emit_core", "night_indigo", "night_deep",
  -- Deep Jungle (69..75)
  "jungle_deep", "jungle_shade", "jungle_mid", "jungle_sun", "jungle_hi",
  "jungle_moss", "jungle_blossom",
  -- Stone Canyon (76..81)
  "canyon_deep", "canyon_shade", "canyon_mid", "canyon_sun", "canyon_hi", "canyon_dust",
  -- Wall Minerals: Coal, Copper, Crystal (82..89)
  "coal_deep", "coal_mid", "copper_patina", "copper_mid", "copper_hi",
  "crystal_deep", "crystal_mid", "crystal_hi",
  -- River Delta & Modern Steel/Glass/Wi-Fi (90..96)
  "delta_sand", "delta_shade", "steel_dark", "steel_mid", "steel_light",
  "glass_tint", "wifi_violet",
  -- Guangzhou New Central Axis & Year-End Accents (97..112)
  "citic_teal_dark", "citic_teal_mid", "citic_teal_hi",
  "pearl_jade_deep", "pearl_jade_mid",
  "lacquer_deep", "lacquer_red", "lacquer_trim",
  "opera_charcoal", "opera_silver",
  "neon_magenta", "neon_cyan", "neon_violet",
  "festive_crimson", "festive_gold", "kapok_red",
}

function G.projectRoot()
  local scriptDir = app.fs.filePath(debug.getinfo(1, "S").source:sub(2))
  return app.fs.normalizePath(app.fs.joinPath(scriptDir, "..", ".."))
end

function G.loadPalette(gplPath)
  local C = {}
  local order = {}
  local f = assert(io.open(gplPath, "r"), "Cannot open palette: " .. tostring(gplPath))
  local idx = 0
  for line in f:lines() do
    local t = line:match("^%s*(.-)%s*$")
    if t ~= "" and not t:match("^#") and not t:match("^GIMP")
       and not t:match("^Name:") and not t:match("^Columns:") then
      local r, g, b, label = t:match("^(%d+)%s+(%d+)%s+(%d+)%s*(.*)$")
      if r and g and b then
        idx = idx + 1
        r, g, b = tonumber(r), tonumber(g), tonumber(b)
        local pxVal = app.pixelColor.rgba(r, g, b, 255)
        local key = PALETTE_KEYS[idx]
        if key then C[key] = pxVal end
        local hex = string.format("#%02X%02X%02X", r, g, b)
        C[hex] = pxVal
        C[hex:lower()] = pxVal
        table.insert(order, { idx = idx, key = key, r = r, g = g, b = b, hex = hex, label = label, px = pxVal })
      end
    end
  end
  f:close()
  if idx ~= #PALETTE_KEYS then
    error("Palette count mismatch: got " .. tostring(idx) .. ", expected " .. tostring(#PALETTE_KEYS))
  end
  -- Convenient aliases matching iso_bldg_lib.lua
  C.ink_soft    = C.ink_sepia
  C.plaster_shd = C.plaster_shade
  C.terra_shd   = C.terra_shade
  C.glass       = C.window_glass
  C.mayor_red   = C.mayor_crimson

  G.C = C
  G.ORDER = order
  G.GPL_PATH = gplPath
  return C
end

function G.init()
  local root = G.projectRoot()
  local gpl = app.fs.joinPath(root, "aseprite", "palettes", "gz_paper.gpl")
  G.loadPalette(gpl)
  return root, G.C
end

-- ============================================================================
-- Tangent-Space Normal Map Encoding (+X right, +Y UP, +Z toward viewer)
-- ============================================================================
function G.packNormal(nx, ny, nz)
  if nz < 0.05 then nz = 0.05 end
  local len = math.sqrt(nx * nx + ny * ny + nz * nz)
  if len < 1e-6 then
    nx, ny, nz = 0.0, 0.0, 1.0
  else
    nx, ny, nz = nx / len, ny / len, nz / len
  end
  local r = math.max(0, math.min(255, math.floor((nx * 0.5 + 0.5) * 255.0 + 0.5)))
  local g = math.max(0, math.min(255, math.floor((ny * 0.5 + 0.5) * 255.0 + 0.5)))
  local b = math.max(128, math.min(255, math.floor((nz * 0.5 + 0.5) * 255.0 + 0.5)))
  return app.pixelColor.rgba(r, g, b, 255)
end

G.VEC_ROOF_SW = { -0.48,  0.62, 0.62 }
G.VEC_ROOF_SE = {  0.48,  0.62, 0.62 }
G.VEC_WALL_SW = { -0.66,  0.05, 0.75 }
G.VEC_WALL_SE = {  0.66,  0.05, 0.75 }
G.VEC_TOP     = {  0.00,  0.78, 0.62 }

G.NORM_ROOF_SW = G.packNormal(-0.48,  0.62, 0.62)
G.NORM_ROOF_SE = G.packNormal( 0.48,  0.62, 0.62)
G.NORM_WALL_SW = G.packNormal(-0.66,  0.05, 0.75)
G.NORM_WALL_SE = G.packNormal( 0.66,  0.05, 0.75)
G.NORM_TOP     = G.packNormal( 0.00,  0.78, 0.62)
G.NORM_GROUND  = G.NORM_TOP
G.NORM_CAMERA  = G.packNormal( 0.00,  0.14, 0.99)
G.NORM_OUTLINE_FALLBACK = app.pixelColor.rgba(128, 140, 245, 255)

-- ============================================================================
-- Deterministic Math, Hash, Noise & Splines
-- ============================================================================
function G.clamp(v, lo, hi)
  if v < lo then return lo elseif v > hi then return hi else return v end
end

function G.lerp(a, b, t)
  return a + (b - a) * t
end

function G.hash(x, y, seed)
  seed = seed or 17
  local n = (math.floor(x) * 374761393 + math.floor(y) * 668265263 + seed * 1442695041) % 2147483647
  n = ((n * 1103515245) + 12345) % 2147483647
  return math.abs(n) % 10000
end

local function fade(t) return t * t * (3.0 - 2.0 * t) end

function G.valueNoise2D(x, y, seed)
  seed = seed or 31
  local xi, yi = math.floor(x), math.floor(y)
  local xf, yf = fade(x - xi), fade(y - yi)
  local h00 = (G.hash(xi,     yi,     seed) % 1000) / 1000.0
  local h10 = (G.hash(xi + 1, yi,     seed) % 1000) / 1000.0
  local h01 = (G.hash(xi,     yi + 1, seed) % 1000) / 1000.0
  local h11 = (G.hash(xi + 1, yi + 1, seed) % 1000) / 1000.0
  local nx0 = h00 + (h10 - h00) * xf
  local nx1 = h01 + (h11 - h01) * xf
  return nx0 + (nx1 - nx0) * yf
end

function G.fbm2D(x, y, seed)
  seed = seed or 31
  local v1 = G.valueNoise2D(x, y, seed)
  local v2 = G.valueNoise2D(x * 2.03 + 13.7, y * 2.03 + 7.1, seed + 101)
  local v3 = G.valueNoise2D(x * 4.07 + 29.3, y * 4.07 + 19.9, seed + 211)
  return v1 * 0.55 + v2 * 0.30 + v3 * 0.15
end

function G.catmullRom(p0, p1, p2, p3, t)
  local t2 = t * t
  local t3 = t2 * t
  return 0.5 * (
    (2.0 * p1) +
    (-p0 + p2) * t +
    (2.0 * p0 - 5.0 * p1 + 4.0 * p2 - p3) * t2 +
    (-p0 + 3.0 * p1 - 3.0 * p2 + p3) * t3
  )
end

-- ============================================================================
-- Low-Level Pixel & Projection Primitives
-- ============================================================================
function G.px(img, x, y, col)
  if col == nil then return end
  x, y = math.floor(x), math.floor(y)
  if x < 0 or x >= img.width or y < 0 or y >= img.height then return end
  img:drawPixel(x, y, col)
end

function G.getPx(img, x, y)
  x, y = math.floor(x), math.floor(y)
  if x < 0 or x >= img.width or y < 0 or y >= img.height then return G.TRANSPARENT end
  return img:getPixel(x, y)
end

function G.isOpaque(p)
  return app.pixelColor.rgbaA(p) > 128
end

function G.npx(normImg, x, y, nx, ny, nz)
  local target = normImg or G.N
  if not target then return end
  G.px(target, x, y, G.packNormal(nx, ny, nz))
end

function G.npxCol(normImg, x, y, col)
  local target = normImg or G.N
  if not target or col == nil then return end
  G.px(target, x, y, col)
end

-- Plot simultaneously to day, norm, and optional emit on a triple object
function G.setPixel(triple, sx, sy, col, normCol, emitCol)
  if col ~= nil then
    G.px(triple.day, sx, sy, col)
  end
  if normCol ~= nil then
    G.px(triple.norm, sx, sy, normCol)
  end
  if emitCol ~= nil then
    G.px(triple.emit, sx, sy, emitCol)
  end
end

-- Exact 2:1 isometric projection:
--   +u moves SE (+1, +0.5), +v moves SW (-1, +0.5), +z moves straight UP (0, -1).
--   16 local units == 1 grid tile (32x16 px).
function G.proj(ox, oy, u, v, z)
  local sx = ox + (u - v)
  local sy = oy + math.floor((u + v) / 2) - (z or 0)
  return sx, sy
end

-- Given a desired South-tip bottom anchor (anchorX, anchorY) and local lot spans (spanU, spanV),
-- returns the North-top origin (ox, oy) such that proj(ox, oy, spanU, spanV, 0) == (anchorX, anchorY).
function G.anchorOrigin(anchorX, anchorY, spanU, spanV)
  local ox = anchorX - (spanU - spanV)
  local oy = anchorY - math.floor((spanU + spanV) / 2)
  return ox, oy
end

function G.rect(img, x, y, w, h, col)
  for py = y, y + h - 1 do
    for px = x, x + w - 1 do
      G.px(img, px, py, col)
    end
  end
end

function G.hline(img, x0, x1, y, col)
  if x0 > x1 then x0, x1 = x1, x0 end
  for x = x0, x1 do G.px(img, x, y, col) end
end

function G.vline(img, x, y0, y1, col)
  if y0 > y1 then y0, y1 = y1, y0 end
  for y = y0, y1 do G.px(img, x, y, col) end
end

function G.line(img, x0, y0, x1, y1, col, normImg, normCol, emitImg, emitCol)
  x0, y0, x1, y1 = math.floor(x0), math.floor(y0), math.floor(x1), math.floor(y1)
  local dx = math.abs(x1 - x0)
  local sx = x0 < x1 and 1 or -1
  local dy = -math.abs(y1 - y0)
  local sy = y0 < y1 and 1 or -1
  local err = dx + dy
  while true do
    G.px(img, x0, y0, col)
    if normCol and (normImg or G.N) then G.px(normImg or G.N, x0, y0, normCol) end
    if emitImg and emitCol then G.px(emitImg, x0, y0, emitCol) end
    if x0 == x1 and y0 == y1 then break end
    local e2 = 2 * err
    if e2 >= dy then err = err + dy; x0 = x0 + sx end
    if e2 <= dx then err = err + dx; y0 = y0 + sy end
  end
end

function G.ellipse(img, cx, cy, rx, ry, col, normImg, normCol)
  local x0, x1 = math.floor(cx - rx - 1), math.ceil(cx + rx + 1)
  local y0, y1 = math.floor(cy - ry - 1), math.ceil(cy + ry + 1)
  for y = y0, y1 do
    for x = x0, x1 do
      local nx = (x - cx) / math.max(rx, 0.5)
      local ny = (y - cy) / math.max(ry, 0.5)
      if nx * nx + ny * ny <= 1.0 then
        G.px(img, x, y, col)
        if normCol and (normImg or G.N) then G.px(normImg or G.N, x, y, normCol) end
      end
    end
  end
end

-- ============================================================================
-- Minimal JSON Serializer (for per-sprite / per-plate .meta.json sidecars)
-- ============================================================================
local function jsonEscape(s)
  return '"' .. tostring(s):gsub('\\', '\\\\'):gsub('"', '\\"'):gsub('\n', '\\n') .. '"'
end

local function isArray(t)
  local n = 0
  for k in pairs(t) do
    if type(k) ~= "number" or k < 1 or k % 1 ~= 0 then return false end
    if k > n then n = k end
  end
  return n > 0 and n == #t
end

function G.toJson(val)
  local tv = type(val)
  if tv == "nil" then return "null"
  elseif tv == "boolean" then return val and "true" or "false"
  elseif tv == "number" then
    if val ~= val or val == math.huge or val == -math.huge then return "null" end
    if math.type and math.type(val) == "integer" then return tostring(val) end
    return string.format("%.6g", val)
  elseif tv == "string" then return jsonEscape(val)
  elseif tv == "table" then
    if isArray(val) then
      local out = {}
      for i = 1, #val do out[i] = G.toJson(val[i]) end
      return "[" .. table.concat(out, ", ") .. "]"
    else
      local keys = {}
      for k in pairs(val) do table.insert(keys, tostring(k)) end
      table.sort(keys)
      local out = {}
      for _, k in ipairs(keys) do
        local v = val[k]
        if v ~= nil then
          table.insert(out, jsonEscape(k) .. ": " .. G.toJson(v))
        end
      end
      return "{" .. table.concat(out, ", ") .. "}"
    end
  end
  return "null"
end

-- ============================================================================
-- Triple-Sheet Lifecycle: G.newTriple / G.addOutline / G.cleanEmit / G.saveTriple
-- ============================================================================
function G.newTriple(w, h)
  local spr = Sprite(w, h, ColorMode.RGB)
  if G.GPL_PATH then spr:loadPalette(G.GPL_PATH) end
  spr.layers[1].name = "day"
  local emitLayer = spr:newLayer()
  emitLayer.name = "emit"
  emitLayer.isVisible = false
  local normLayer = spr:newLayer()
  normLayer.name = "normal"
  normLayer.isVisible = false

  local dayCel  = spr.layers[1]:cel(1) or spr:newCel(spr.layers[1], 1)
  local emitCel = emitLayer:cel(1)     or spr:newCel(emitLayer, 1)
  local normCel = normLayer:cel(1)     or spr:newCel(normLayer, 1)

  dayCel.image:clear(G.TRANSPARENT)
  emitCel.image:clear(G.TRANSPARENT)
  normCel.image:clear(G.TRANSPARENT)

  G.N = normCel.image
  return {
    spec = spr,
    spr  = spr,
    day  = dayCel.image,
    emit = emitCel.image,
    norm = normCel.image,
    w    = w,
    h    = h,
  }
end

-- Crisp 1px 4-connected exterior outline around opaque day pixels (defaults to #3B2820 ink)
function G.addOutline(triple, outlineCol)
  local day = triple.day or triple
  outlineCol = outlineCol or G.C.ink
  local w, h = day.width, day.height
  local pts = {}
  for y = 0, h - 1 do
    for x = 0, w - 1 do
      if not G.isOpaque(G.getPx(day, x, y)) then
        if (x > 0 and G.isOpaque(G.getPx(day, x - 1, y)))
          or (x < w - 1 and G.isOpaque(G.getPx(day, x + 1, y)))
          or (y > 0 and G.isOpaque(G.getPx(day, x, y - 1)))
          or (y < h - 1 and G.isOpaque(G.getPx(day, x, y + 1))) then
          table.insert(pts, { x, y })
        end
      end
    end
  end
  for _, p in ipairs(pts) do
    G.px(day, p[1], p[2], outlineCol)
  end
end

-- Remove emit pixels that fall outside opaque day silhouette or on ink outlines.
-- Optional predicate(dayCol, emitCol, x, y) -> boolean (return false to strip emit pixel).
function G.cleanEmit(triple, predicate)
  local day, emit = triple.day, triple.emit
  local ink, inkDeep = G.C.ink, G.C.ink_deep
  for y = 0, day.height - 1 do
    for x = 0, day.width - 1 do
      local ec = G.getPx(emit, x, y)
      if G.isOpaque(ec) then
        local dc = G.getPx(day, x, y)
        if not G.isOpaque(dc) or dc == ink or dc == inkDeep then
          G.px(emit, x, y, G.TRANSPARENT)
        elseif predicate and not predicate(dc, ec, x, y) then
          G.px(emit, x, y, G.TRANSPARENT)
        end
      end
    end
  end
end

-- Enforce 100% 1:1 binary alpha parity between day and norm; outline pixels inherit neighbor normals
function G.finalizeNormalMap(dayImg, normImg)
  if not normImg then return end
  local w, h = dayImg.width, dayImg.height
  local fillQueue = {}
  local dirs4 = { { -1, 0 }, { 1, 0 }, { 0, -1 }, { 0, 1 } }
  local dirs8 = { { -1, -1 }, { 1, -1 }, { -1, 1 }, { 1, 1 } }

  for y = 0, h - 1 do
    for x = 0, w - 1 do
      if not G.isOpaque(G.getPx(dayImg, x, y)) then
        G.px(normImg, x, y, G.TRANSPARENT)
      elseif not G.isOpaque(G.getPx(normImg, x, y)) then
        local sx, sy, sz, cnt = 0.0, 0.0, 0.0, 0
        for _, d in ipairs(dirs4) do
          local np = G.getPx(normImg, x + d[1], y + d[2])
          if G.isOpaque(np) then
            sx = sx + (app.pixelColor.rgbaR(np) / 255.0) * 2.0 - 1.0
            sy = sy + (app.pixelColor.rgbaG(np) / 255.0) * 2.0 - 1.0
            sz = sz + (app.pixelColor.rgbaB(np) / 255.0) * 2.0 - 1.0
            cnt = cnt + 1
          end
        end
        if cnt == 0 then
          for _, d in ipairs(dirs8) do
            local np = G.getPx(normImg, x + d[1], y + d[2])
            if G.isOpaque(np) then
              sx = sx + (app.pixelColor.rgbaR(np) / 255.0) * 2.0 - 1.0
              sy = sy + (app.pixelColor.rgbaG(np) / 255.0) * 2.0 - 1.0
              sz = sz + (app.pixelColor.rgbaB(np) / 255.0) * 2.0 - 1.0
              cnt = cnt + 1
            end
          end
        end
        if cnt > 0 then
          table.insert(fillQueue, { x, y, G.packNormal(sx / cnt, sy / cnt, math.max(0.15, sz / cnt)) })
        else
          table.insert(fillQueue, { x, y, G.NORM_OUTLINE_FALLBACK })
        end
      end
    end
  end
  for _, item in ipairs(fillQueue) do
    G.px(normImg, item[1], item[2], item[3])
  end
end

local function exportImagePng(img, outPath)
  local tmp = Sprite(img.width, img.height, ColorMode.RGB)
  local cel = tmp.layers[1]:cel(1) or tmp:newCel(tmp.layers[1], 1)
  cel.image:clear(G.TRANSPARENT)
  cel.image:drawImage(img, Point(0, 0))
  tmp:saveCopyAs(outPath)
  tmp:close()
end

-- Save triple sprite to:
--   aseprite/iso/<subdir>/<id>.aseprite
--   assets/iso/<subdir>/<id>.png, <id>_n.png, <id>_emit.png
--   assets/iso/<subdir>/<id>.meta.json  (merged into assets/iso/manifest.json by build_all.py)
-- `id` may be "canton_tower" (defaults to subdir "landmarks") or "smoke/smoke_tower".
function G.saveTriple(triple, id, anchorX, anchorY, meta)
  meta = meta or {}
  local subdir, stem = id:match("^(.+)/([^/]+)$")
  if not subdir then
    subdir = meta.subdir or "landmarks"
    stem = id
  end
  local root = G.projectRoot()
  G.cleanEmit(triple)
  G.finalizeNormalMap(triple.day, triple.norm)

  local aseRel  = "aseprite/iso/" .. subdir .. "/" .. stem .. ".aseprite"
  local dayRel  = "assets/iso/" .. subdir .. "/" .. stem .. ".png"
  local normRel = "assets/iso/" .. subdir .. "/" .. stem .. "_n.png"
  local emitRel = "assets/iso/" .. subdir .. "/" .. stem .. "_emit.png"
  local metaRel = "assets/iso/" .. subdir .. "/" .. stem .. ".meta.json"

  local asePath  = app.fs.joinPath(root, aseRel)
  local dayPath  = app.fs.joinPath(root, dayRel)
  local normPath = app.fs.joinPath(root, normRel)
  local emitPath = app.fs.joinPath(root, emitRel)
  local metaPath = app.fs.joinPath(root, metaRel)

  app.fs.makeAllDirectories(app.fs.filePath(asePath))
  app.fs.makeAllDirectories(app.fs.filePath(dayPath))

  triple.spr:saveAs(asePath)
  exportImagePng(triple.day, dayPath)
  exportImagePng(triple.norm, normPath)
  exportImagePng(triple.emit, emitPath)

  local record = {
    kind = "sprite",
    id = stem,
    subdir = subdir,
    width = triple.w,
    height = triple.h,
    anchor = { anchorX or math.floor(triple.w / 2), anchorY or (triple.h - 6) },
    footprint = meta.footprint,
    grid = meta.grid,
    files = {
      master = aseRel,
      day = dayRel,
      normal = normRel,
      emit = emitRel,
    },
  }
  local mf = assert(io.open(metaPath, "w"), "Cannot write meta: " .. metaPath)
  mf:write(G.toJson(record) .. "\n")
  mf:close()

  G.N = nil
  triple.spr:close()
  print(string.format("[gz_lib] Saved triple %s/%s (%dx%d, anchor=%d,%d)",
    subdir, stem, triple.w, triple.h, record.anchor[1], record.anchor[2]))
end

-- Save multi-layer terrain plates (e.g. ground_day, ground_n, river_bed, river_mask, island_clip)
function G.savePlate(spr, layerExports, plateId, meta)
  meta = meta or {}
  local root = G.projectRoot()
  local aseRel = "aseprite/iso/" .. plateId .. ".aseprite"
  local asePath = app.fs.joinPath(root, aseRel)
  app.fs.makeAllDirectories(app.fs.filePath(asePath))
  spr:saveAs(asePath)

  local fileMap = { master = aseRel }
  for key, spec in pairs(layerExports) do
    local outRel = spec.path
    local outPath = app.fs.joinPath(root, outRel)
    app.fs.makeAllDirectories(app.fs.filePath(outPath))
    exportImagePng(spec.image, outPath)
    fileMap[key] = outRel
  end

  local metaPath = app.fs.joinPath(root, "assets/iso/tiles/" .. plateId .. ".meta.json")
  app.fs.makeAllDirectories(app.fs.filePath(metaPath))
  local record = {
    kind = "plate",
    id = plateId,
    width = spr.width,
    height = spr.height,
    origin = meta.origin or { G.ORIGIN_X, G.ORIGIN_Y },
    anchor = meta.anchor or { G.ANCHOR_X, G.ANCHOR_Y },
    files = fileMap,
  }
  local mf = assert(io.open(metaPath, "w"), "Cannot write plate meta: " .. metaPath)
  mf:write(G.toJson(record) .. "\n")
  mf:close()
  spr:close()
  print(string.format("[gz_lib] Saved plate %s (%dx%d)", plateId, spr.width, spr.height))
end

-- ============================================================================
-- High-Level Guangzhou Architectural Primitives
-- ============================================================================

-- 1. Isometric 3D Box (SW wall + SE wall + Top roof deck, optional chamfer & shaders)
-- opts:
--   sw, se, top: color OR function(relPos, zRel, u, v, z, sx, sy) -> col [, emitCol, normCol]
--   edgeCol: optional 1px corner ridge highlight/seam
--   chamfer: integer corner bevel in local units (great for CITIC Plaza & CTF!)
function G.box(triple, ox, oy, u0, v0, u1, v1, z0, z1, opts)
  opts = opts or {}
  local C = G.C
  local sw  = opts.sw  or C.plaster_sun
  local se  = opts.se  or C.plaster_mid
  local top = opts.top or C.stone_crown
  local ch  = opts.chamfer or 0

  local function evalMat(mat, a, b, u, v, z, sx, sy, defaultNorm)
    if type(mat) == "function" then
      local col, emitCol, normCol = mat(a, b, u, v, z, sx, sy)
      return col, emitCol, normCol or defaultNorm
    end
    return mat, nil, defaultNorm
  end

  -- SW wall (v = v1, u in u0..u1)
  for u = u0 + ch, u1 - ch do
    local sx, sy0 = G.proj(ox, oy, u, v1, 0)
    for z = z0, z1 do
      local sy = sy0 - z
      local col, emitCol, normCol = evalMat(sw, u - u0, z - z0, u, v1, z, sx, sy, G.NORM_WALL_SW)
      if col then G.setPixel(triple, sx, sy, col, normCol, emitCol) end
    end
  end

  -- SE wall (u = u1, v in v0..v1)
  for v = v0 + ch, v1 - ch do
    local sx, sy0 = G.proj(ox, oy, u1, v, 0)
    for z = z0, z1 do
      local sy = sy0 - z
      local col, emitCol, normCol = evalMat(se, v - v0, z - z0, u1, v, z, sx, sy, G.NORM_WALL_SE)
      if col then G.setPixel(triple, sx, sy, col, normCol, emitCol) end
    end
  end

  -- Optional 45-degree South front chamfer face (connecting SW and SE walls cleanly)
  if ch > 0 then
    local chMat = opts.chamferFace or opts.sw or C.stone_light
    local chNorm = G.packNormal(0.0, 0.08, 0.99)
    for i = 0, ch do
      local u = u1 - ch + i
      local v = v1 - i
      local sx, sy0 = G.proj(ox, oy, u, v, 0)
      for z = z0, z1 do
        local sy = sy0 - z
        local col, emitCol, normCol = evalMat(chMat, i, z - z0, u, v, z, sx, sy, chNorm)
        if col then G.setPixel(triple, sx, sy, col, normCol, emitCol) end
      end
    end
  end

  -- Top deck (z = z1)
  for u = u0, u1 do
    for v = v0, v1 do
      local inChamfer = ch > 0 and (
        ((u - u0) + (v - v0) < ch) or
        ((u1 - u) + (v - v0) < ch) or
        ((u - u0) + (v1 - v) < ch) or
        ((u1 - u) + (v1 - v) < ch)
      )
      if not inChamfer then
        local sx, sy = G.proj(ox, oy, u, v, z1)
        local col, emitCol, normCol = evalMat(top, u - u0, v - v0, u, v, z1, sx, sy, G.NORM_TOP)
        if col then G.setPixel(triple, sx, sy, col, normCol, emitCol) end
      end
    end
  end

  -- Optional vertical corner seam between SW & SE
  if opts.cornerCol and ch == 0 then
    local sx, sy0 = G.proj(ox, oy, u1, v1, 0)
    for z = z0, z1 do
      G.setPixel(triple, sx, sy0 - z, opts.cornerCol, G.NORM_CAMERA, nil)
    end
  end
end

-- 2. Tapered / Setback Tower Painter (ideal for IFC West Tower, CTF East Tower, Library)
-- opts:
--   profile(t) -> halfU, halfV [, shiftU, shiftV, chamfer]   (t in 0..1 from z0..z1)
--   sw, se, top: colors or shader callbacks
function G.taperedBox(triple, ox, oy, uC, vC, z0, z1, opts)
  opts = opts or {}
  local C = G.C
  local spanZ = math.max(1, z1 - z0)
  local profile = opts.profile or function(t)
    local r = G.lerp(opts.rBot or 12, opts.rTop or 8, t)
    return r, r, 0, 0, opts.chamfer or 0
  end
  local sw  = opts.sw  or C.steel_light
  local se  = opts.se  or C.steel_mid
  local top = opts.top or C.stone_crown

  local function evalMat(mat, rel, zRel, u, v, z, sx, sy, defaultNorm)
    if type(mat) == "function" then
      local col, emitCol, normCol = mat(rel, zRel, u, v, z, sx, sy)
      return col, emitCol, normCol or defaultNorm
    end
    return mat, nil, defaultNorm
  end

  local prevU0, prevV0, prevU1, prevV1
  for z = z0, z1 do
    local t = (z - z0) / spanZ
    local hu, hv, su, sv, ch = profile(t, z)
    hu = math.max(1, math.floor(hu + 0.5))
    hv = math.max(1, math.floor((hv or hu) + 0.5))
    su, sv, ch = math.floor((su or 0) + 0.5), math.floor((sv or 0) + 0.5), math.floor((ch or 0) + 0.5)

    local u0, u1 = math.floor(uC + su - hu), math.floor(uC + su + hu)
    local v0, v1 = math.floor(vC + sv - hv), math.floor(vC + sv + hv)

    -- Paint ledge cap wherever footprint shrinks from previous z (creates crisp CTF setbacks!)
    if prevU0 and (u0 > prevU0 or u1 < prevU1 or v0 > prevV0 or v1 < prevV1) then
      for u = prevU0, prevU1 do
        for v = prevV0, prevV1 do
          if u < u0 or u > u1 or v < v0 or v > v1 then
            local sx, sy = G.proj(ox, oy, u, v, z)
            local col, emitCol, normCol = evalMat(top, u - prevU0, v - prevV0, u, v, z, sx, sy, G.NORM_TOP)
            if col then G.setPixel(triple, sx, sy, col, normCol, emitCol) end
          end
        end
      end
    end

    -- SW rim at z
    for u = u0 + ch, u1 - ch do
      local sx, sy = G.proj(ox, oy, u, v1, z)
      local col, emitCol, normCol = evalMat(sw, u - u0, z - z0, u, v1, z, sx, sy, G.NORM_WALL_SW)
      if col then G.setPixel(triple, sx, sy, col, normCol, emitCol) end
    end
    -- SE rim at z
    for v = v0 + ch, v1 - ch do
      local sx, sy = G.proj(ox, oy, u1, v, z)
      local col, emitCol, normCol = evalMat(se, v - v0, z - z0, u1, v, z, sx, sy, G.NORM_WALL_SE)
      if col then G.setPixel(triple, sx, sy, col, normCol, emitCol) end
    end
    -- Front chamfer
    if ch > 0 then
      local chNorm = G.packNormal(0.0, 0.08, 0.99)
      for i = 0, ch do
        local u, v = u1 - ch + i, v1 - i
        local sx, sy = G.proj(ox, oy, u, v, z)
        local col, emitCol, normCol = evalMat(opts.chamferFace or sw, i, z - z0, u, v, z, sx, sy, chNorm)
        if col then G.setPixel(triple, sx, sy, col, normCol, emitCol) end
      end
    end

    prevU0, prevV0, prevU1, prevV1 = u0, v0, u1, v1
  end

  -- Final roof cap at z1
  if prevU0 then
    for u = prevU0, prevU1 do
      for v = prevV0, prevV1 do
        local sx, sy = G.proj(ox, oy, u, v, z1)
        local col, emitCol, normCol = evalMat(top, u - prevU0, v - prevV0, u, v, z1, sx, sy, G.NORM_TOP)
        if col then G.setPixel(triple, sx, sy, col, normCol, emitCol) end
      end
    end
  end
end

-- 3. Elliptical / Twisted Cross-Section Slice (Canton Tower hyperboloid waist & Tianhe Stadium bowl)
-- Draws one horizontal slice centered at (cx, cyBase - z) with radii (rx, ry),
-- optional rotation angle `angle` (radians in ground plane, projected 2:1), optional `hollow` inner ratio,
-- and smooth cylindrical tangent normals!
-- opts:
--   angle: rotation in radians (default 0)
--   hollow: inner radius fraction in (0..1) for open bowls / lattice rings (default nil = solid)
--   shader(dx, dy, ang, radNorm, z, sx, sy) -> col [, emitCol, nx, ny, nz]
--   col: flat fallback color if no shader supplied
function G.ellipticalSlice(triple, cx, cyBase, z, rx, ry, opts)
  opts = opts or {}
  local angle = opts.angle or 0.0
  local ca, sa = math.cos(angle), math.sin(angle)
  local hollow = opts.hollow
  local shader = opts.shader
  local flatCol = opts.col or G.C.steel_mid
  local upBias = opts.upBias or 0.14

  local boundX = math.ceil(math.max(rx, ry * 2.0) + 1)
  local boundY = math.ceil(math.max(ry, rx * 0.5) + 1)

  for dy = -boundY, boundY do
    for dx = -boundX, boundX do
      -- Lift screen (dx, dy) into isotropic ground circle coords (gx, gy = dy*2), then unrotate
      local gx, gy = dx, dy * 2.0
      local lx = gx * ca + gy * sa
      local ly = -gx * sa + gy * ca
      local nx = lx / math.max(rx, 0.5)
      local ny = ly / math.max(ry * 2.0, 0.5)
      local r2 = nx * nx + ny * ny
      if r2 <= 1.0 and (not hollow or r2 >= hollow * hollow) then
        local sx = math.floor(cx + dx + 0.5)
        local sy = math.floor(cyBase + dy - z + 0.5)
        local ang = math.atan(ny, nx)
        local radNorm = math.sqrt(r2)
        if shader then
          local col, emitCol, fnx, fny, fnz = shader(dx, dy, ang, radNorm, z, sx, sy)
          if col then
            local nCol
            if fnx ~= nil then
              nCol = G.packNormal(fnx, fny, fnz)
            else
              local cnx = G.clamp(dx / math.max(rx, 1.0), -1.0, 1.0) * 0.78
              local cnz = math.sqrt(math.max(0.12, 1.0 - cnx * cnx))
              nCol = G.packNormal(cnx, upBias, cnz)
            end
            G.setPixel(triple, sx, sy, col, nCol, emitCol)
          end
        else
          local cnx = G.clamp(dx / math.max(rx, 1.0), -1.0, 1.0) * 0.78
          local cnz = math.sqrt(math.max(0.12, 1.0 - cnx * cnx))
          G.setPixel(triple, sx, sy, flatCol, G.packNormal(cnx, upBias, cnz), nil)
        end
      end
    end
  end
end

-- 4. Modern Curtain Wall Painter (vertical/horizontal/diagrid mullions + night lit window flecks)
-- face: "sw" (v fixed, u in u0..u1) or "se" (u fixed, v in v0..v1)
-- opts:
--   u0, u1, v0, v1, z0, z1
--   glassLit, glassShade, mullionCol, spandrelCol
--   mullionStep (default 3), floorStep (default 4), diagrid (bool), diagPeriod (default 6)
--   emitChance (0..100, default 32), emitColors ({C.emit_gold, C.emit_core, ...}), seed
function G.curtainWall(triple, ox, oy, face, opts)
  opts = opts or {}
  local C = G.C
  local isSW = (face == "sw")
  local baseVec = isSW and G.VEC_WALL_SW or G.VEC_WALL_SE

  local glassCol    = opts.glassCol    or (isSW and C.glass_tint or C.window_glass)
  local glassHi     = opts.glassHi     or (isSW and C.crystal_mid or C.glass_tint)
  local mullionCol  = opts.mullionCol  or (isSW and C.steel_light or C.steel_mid)
  local spandrelCol = opts.spandrelCol or (isSW and C.steel_mid or C.steel_dark)
  local mStep       = opts.mullionStep or 3
  local fStep       = opts.floorStep   or 4
  local diagrid     = opts.diagrid     or false
  local dPer        = opts.diagPeriod  or 6
  local emitChance  = opts.emitChance  or 32
  local emitColors  = opts.emitColors  or { C.emit_gold, C.emit_core, C.emit_orange }
  local seed        = opts.seed        or 101

  local p0 = isSW and opts.u0 or opts.v0
  local p1 = isSW and opts.u1 or opts.v1
  local fixed = isSW and opts.v or opts.u
  local z0, z1 = opts.z0, opts.z1

  for p = p0, p1 do
    local pRel = p - p0
    local u = isSW and p or fixed
    local v = isSW and fixed or p
    local sx, sy0 = G.proj(ox, oy, u, v, 0)

    for z = z0, z1 do
      local zRel = z - z0
      local sy = sy0 - z
      local isMullion = (pRel % mStep == 0) or (p == p0) or (p == p1)
      local isSpandrel = (zRel % fStep == 0)
      local isDiag = diagrid and (((pRel + zRel) % dPer == 0) or ((pRel - zRel) % dPer == 0))

      local col, emitCol, dnx, dny, dnz
      if isDiag or isMullion then
        col = mullionCol
        dnx, dny, dnz = isSW and -0.08 or 0.08, 0.06, 0.14
      elseif isSpandrel then
        col = spandrelCol
        dnx, dny, dnz = 0.0, -0.10, 0.04
      else
        local band = math.floor(zRel / fStep)
        local bay  = math.floor(pRel / mStep)
        local h = G.hash(bay * 13 + (isSW and 1 or 7), band * 19, seed) % 100
        -- Subtle diagonal daytime sky reflection sheen across glass panes
        local skyRefl = ((pRel + zRel * 2) % 17 < 3)
        col = skyRefl and glassHi or glassCol
        dnx, dny, dnz = 0.0, 0.04, 0.0
        if h < emitChance then
          emitCol = emitColors[(h % #emitColors) + 1]
        end
      end

      local nCol = G.packNormal(baseVec[1] + dnx, baseVec[2] + dny, baseVec[3] + dnz)
      G.setPixel(triple, sx, sy, col, nCol, emitCol)
    end
  end
end

-- 5. Parametric Curved / Arch / Cable-Stayed Bridge Painter (Haixin / Liede / Guangzhou Bridges)
-- Uses exact back-to-front painter's order (sumUV) + continuous vertical column fill (zero sawtooth!).
-- opts:
--   orientation: "SW_NE" (default) or "NW_SE"
--   halfSpan (Smax, default 24), halfWidth (Wmax, default 6)
--   deckZ(s): float deck elevation above waterline (default gentle parabolic arch)
--   voidZ(s): float underside clearance arch (default -1 = solid or simple clearance)
--   curveOffset(s): optional lateral S-curve shift in `w` (great for Haixin Bridge!)
--   deckCol, parapetLit, parapetShade, underCol, emitRibbonCol
--   parapetH (default 3), deckThick (default 3)
function G.curvedBridge(triple, cx, cy, opts)
  opts = opts or {}
  local C = G.C
  local isSWNE   = (opts.orientation ~= "NW_SE")
  local Smax     = opts.halfSpan or 24
  local Wmax     = opts.halfWidth or 6
  local pH       = opts.parapetH or 3
  local dThick   = opts.deckThick or 3
  local deckZ    = opts.deckZ or function(s)
    local t = s / math.max(1, Smax)
    return 4.0 + 7.0 * math.max(0.0, 1.0 - t * t)
  end
  local curveOff = opts.curveOffset or function() return 0.0 end
  local deckCol  = opts.deckCol or C.stone_light
  local roadCol  = opts.roadCol or C.steel_mid
  local parLit   = opts.parapetLit or C.paper_ivory
  local parShade = opts.parapetShade or C.stone_mid
  local underCol = opts.underCol or C.stone_shade
  local ribbonEmit = opts.emitRibbonCol

  local frontVec = isSWNE and G.VEC_WALL_SE or G.VEC_WALL_SW
  local endVec   = isSWNE and G.VEC_WALL_SW or G.VEC_WALL_SE
  local archSign = isSWNE and 1.0 or -1.0

  local function projB(s, w, zF)
    local wShifted = w + curveOff(s)
    local u = isSWNE and wShifted or s
    local v = isSWNE and s or wShifted
    local sx = math.floor(cx + (u - v) + 0.5)
    local sy = math.floor(cy + (u + v) * 0.5 - zF + 0.5)
    return sx, sy, u, v
  end

  for sumUV = -Smax - Wmax, Smax + Wmax do
    for s = -Smax, Smax do
      local w = sumUV - s
      if w >= -Wmax and w <= Wmax then
        local zD = deckZ(s)
        local slope = (deckZ(s + 0.5) - deckZ(s - 0.5))
        local isParapet = (math.abs(w) >= Wmax - 1)
        local isFront   = (w == Wmax)
        local isEnd     = (math.abs(s) == Smax)
        local zTop = isParapet and (zD + pH) or zD
        local zBot = math.max(0.0, zD - dThick)
        if opts.voidZ then
          local vz = opts.voidZ(s)
          if vz >= 0.0 then zBot = vz end
        end

        local sx, syTop, u, v = projB(s, w, zTop)
        local _, syBot        = projB(s, w, zBot)
        if syBot < syTop then syBot = syTop end

        for sy = syBot, syTop, -1 do
          local z = (cy + (u + v) * 0.5) - sy
          local col, emitCol, nCol
          if sy == syTop then
            if isParapet then
              col = (w < 0) and parLit or parShade
            else
              col = (math.abs(w) <= Wmax - 2) and roadCol or deckCol
            end
            nCol = G.packNormal(archSign * slope * 0.5, 0.78, 0.62)
          else
            if isFront then
              col = (z >= zD) and parShade or underCol
              nCol = G.packNormal(frontVec[1], frontVec[2], frontVec[3])
              if ribbonEmit and math.abs(z - zD) <= 0.75 then
                emitCol = ribbonEmit
              end
            elseif isEnd then
              col = underCol
              nCol = G.packNormal(endVec[1], endVec[2], endVec[3])
            else
              col = (z >= zD) and parLit or underCol
              nCol = G.NORM_WALL_SW
            end
          end
          G.setPixel(triple, sx, sy, col, nCol, emitCol)
        end
      end
    end
  end
end

-- 6. Subtropical Guangzhou Tree Helper ("banyan", "kapok", "palm")
function G.tropicalTree(triple, cx, cy, kind, opts)
  opts = opts or {}
  local C = G.C
  local scale = opts.scale or 1.0
  local seed  = opts.seed or 41
  kind = kind or "banyan"

  local function puff(px, py, rx, ry, ramp, pSeed)
    local x0, x1 = math.floor(px - rx - 1), math.ceil(px + rx + 1)
    local y0, y1 = math.floor(py - ry - 1), math.ceil(py + ry + 1)
    for y = y0, y1 do
      for x = x0, x1 do
        local dx = (x - px) / math.max(rx, 0.5)
        local dy = (y - py) / math.max(ry, 0.5)
        local n = ((G.hash(math.floor(x / 2), math.floor(y / 2), pSeed) % 100) / 100.0 - 0.5) * 0.16
        if dx * dx + dy * dy + n <= 1.0 then
          local lit = -(dx * 0.56 + dy * 0.80) + n * 0.45
          local col
          if lit > 0.42 then col = ramp[4]
          elseif lit > 0.02 then col = ramp[3]
          elseif lit > -0.36 then col = ramp[2]
          else col = ramp[1] end
          local r2 = math.min(0.92, dx * dx + dy * dy)
          local nz = math.sqrt(math.max(0.08, 1.0 - r2))
          local nCol = G.packNormal(dx * 0.85, -dy * 0.85 + 0.24, nz)
          G.setPixel(triple, x, y, col, nCol, nil)
        end
      end
    end
  end

  if kind == "palm" then
    -- Slender curved subtropical royal palm
    local h = math.floor(14 * scale + 0.5)
    for i = 0, h do
      local tx = cx + math.floor(math.sin(i * 0.18) * 1.4 + 0.5)
      local ty = cy - i
      local col = (i % 2 == 0) and C.stone_mid or C.timber_mid
      G.setPixel(triple, tx, ty, col, G.NORM_WALL_SW, nil)
      G.setPixel(triple, tx + 1, ty, C.timber_dark, G.NORM_WALL_SE, nil)
    end
    local topX = cx + math.floor(math.sin(h * 0.18) * 1.4 + 0.5)
    local topY = cy - h
    local fronds = {
      { -6, -2, -2, -4 }, { 6, -2, 2, -4 }, { -5, 2, -2, -1 }, { 5, 2, 2, -1 }, { 0, -5, 0, -2 }
    }
    for idx, f in ipairs(fronds) do
      local fx, fy = math.floor(f[1] * scale), math.floor(f[2] * scale)
      local col = (idx <= 2 or idx == 5) and C.jungle_sun or C.jungle_mid
      G.line(triple.day, topX, topY, topX + fx, topY + fy, col, triple.norm, G.NORM_TOP)
    end
    return
  end

  -- Banyan (wide spreading umbrella + aerial roots) or Kapok (taller + crimson spring blossoms)
  local trunkH = math.floor((kind == "kapok" and 10 or 7) * scale + 0.5)
  for y = 0, trunkH do
    G.setPixel(triple, cx - 1, cy - y, C.timber_warm, G.NORM_WALL_SW, nil)
    G.setPixel(triple, cx,     cy - y, C.timber_mid,  G.NORM_CAMERA,  nil)
    G.setPixel(triple, cx + 1, cy - y, C.timber_dark, G.NORM_WALL_SE, nil)
  end
  if kind == "banyan" then
    -- Subtle hanging aerial roots
    G.vline(triple.day, cx - 4, cy - trunkH, cy - 1, C.timber_dark)
    G.vline(triple.day, cx + 4, cy - trunkH + 1, cy - 1, C.timber_dark)
  end

  local ramp = (kind == "kapok")
    and { C.pine_deep, C.jungle_mid, C.grass_mid, C.grass_sun }
    or  { C.jungle_deep, C.jungle_shade, C.jungle_mid, C.jungle_sun }

  local lobes = (kind == "kapok") and {
    { -4, -trunkH - 2, 5, 3.5 },
    {  4, -trunkH - 2, 5, 3.5 },
    {  0, -trunkH - 5, 6, 4.0 },
  } or {
    { -5, -trunkH - 1, 6, 3.5 },
    {  5, -trunkH - 1, 6, 3.5 },
    {  0, -trunkH - 4, 7.5, 4.5 },
  }
  for i, l in ipairs(lobes) do
    puff(cx + l[1] * scale, cy + l[2] * scale, l[3] * scale, l[4] * scale, ramp, seed + i * 31)
  end

  if kind == "kapok" or opts.blossoms then
    local spots = { { -3, -trunkH - 3 }, { 2, -trunkH - 5 }, { 4, -trunkH - 2 }, { -1, -trunkH - 7 } }
    for _, s in ipairs(spots) do
      local bx = math.floor(cx + s[1] * scale + 0.5)
      local by = math.floor(cy + s[2] * scale + 0.5)
      G.setPixel(triple, bx, by, C.kapok_red, G.NORM_TOP, nil)
      G.setPixel(triple, bx + 1, by, C.awning_red, G.NORM_TOP, nil)
    end
  end
end

return G
